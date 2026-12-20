"""Compare two local GS7 builds in the offline audit container. Differences are not errors.

Prints JSON on success, never prints file contents or symlink targets. Rootfs comparison
covers path, type, mode, owner, file bytes, link destination and mtime, not xattrs or
hardlink topology. Use only with locally built images. This is not a signature check.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import zlib


def digest(data):
    return hashlib.sha256(data).hexdigest()


def header(data):
    if len(data) < 72:
        raise ValueError('truncated TRX')
    magic, hcrc, stamp, size, load, entry, dcrc, os_id, arch, kind, comp, name = (
        struct.unpack_from('>7I4B32s', data))
    body = memoryview(data)[64:]
    if magic != 0x27051956 or name[4:8] != b'GS7\0' or len(body) != size:
        raise ValueError('unexpected U-Boot header or size')
    if zlib.crc32(data[:4] + bytes(4) + data[8:64]) != hcrc or zlib.crc32(body) != dcrc:
        raise ValueError('U-Boot CRC mismatch')
    fit_magic, length = struct.unpack_from('>II', body)
    if fit_magic != 0xd00dfeed or not 40 <= length <= size:
        raise ValueError('invalid FIT bounds')
    return {
        'timestamp': stamp, 'payload_bytes': size, 'load': load, 'entry': entry,
        'os': os_id, 'arch': arch, 'type': kind, 'compression': comp,
        'name_sha256': digest(name), 'header_crc32': hcrc, 'payload_crc32': dcrc,
    }, body[:length], body[length:]


def inventory(root):
    result = {}
    for path in [root, *root.rglob('*')]:
        st = path.lstat()
        if stat.S_ISLNK(st.st_mode):
            value = digest(os.fsencode(os.readlink(path)))
        elif stat.S_ISREG(st.st_mode):
            value = digest(path.read_bytes())
        elif stat.S_ISDIR(st.st_mode):
            value = None
        else:
            raise ValueError('unexpected special file in rootfs')
        result[str(path.relative_to(root))] = (
            (stat.S_IFMT(st.st_mode), value),
            (stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid), st.st_mtime_ns)
    return result


def filesystem_diff(left, right):
    common = left.keys() & right.keys()
    groups = {'added': right.keys() - left.keys(), 'removed': left.keys() - right.keys(),
              'content_or_type': {p for p in common if left[p][0] != right[p][0]},
              'permissions_or_owner': {p for p in common if left[p][1] != right[p][1]},
              'mtime_only': {p for p in common if left[p][:2] == right[p][:2]
                             and left[p][2] != right[p][2]}}
    return {group: {'count': len(paths), 'sample_paths': sorted(paths)[:25]}
            for group, paths in groups.items()}


def tool(*args):
    # Do not forward diagnostic output from tools inspecting vendor data.
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=120)


def verify_hashes(get, node, part):
    hashes = set()
    for child in get('-l', node).split():
        if not child.startswith('hash'):
            continue
        path = node + '/' + child
        algo = get(path, 'algo')
        if algo not in {'crc32', 'sha1', 'sha256'}:
            raise ValueError('unsupported FIT hash')
        expected = bytes(int(x, 16) for x in get('-t', 'bx', path, 'value').split())
        actual = (struct.pack('>I', zlib.crc32(part)) if algo == 'crc32'
                  else hashlib.new(algo, part).digest())
        if expected != actual:
            raise ValueError('FIT component hash mismatch')
        hashes.add(algo)
    if not {'sha1', 'sha256'} & hashes:
        raise ValueError('missing FIT component digest')
    return sorted(hashes)


def inspect(trx, check_root=None):
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        data = trx.read_bytes()
        uboot, fit, tail = header(data)
        image = base / 'fit.img'
        image.write_bytes(fit)

        def get(*args):
            return tool('fdtget', image, *args).decode('ascii').strip()

        names = get('-l', '/images').split()
        if sorted(names) != ['fdt-1', 'kernel-1', 'rootfs-1']:
            raise ValueError('unexpected GS7 FIT image list')
        parts = {}
        for index, name in enumerate(names):
            dst = base / str(index)
            tool('dumpimage', '-T', 'flat_dt', '-p', str(index), '-o', dst, image)
            part = dst.read_bytes()
            parts[name] = {'bytes': len(part), 'sha256': digest(part),
                           'verified': verify_hashes(get, '/images/' + name, part)}
            if name == 'rootfs-1':
                if not part.startswith(b'hsqs'):
                    raise ValueError('expected SquashFS rootfs')
                parts[name]['timestamp'] = struct.unpack_from('<I', part, 8)[0]
                tool('unsquashfs', '-processors', '2', '-no-progress', '-d', base / 'root', dst)
                tree = inventory(base / 'root')
                if check_root is not None:
                    check_root(base / 'root', tree)
        return {
            'bytes': len(data), 'sha256': digest(data), 'uboot': uboot,
            'fit_timestamp': int(get('-t', 'u', '/', 'timestamp')),
            'fit_sha256': digest(fit), 'tail_sha256': digest(tail),
            'components': parts, 'rootfs_paths': len(tree)
        }, tree


def compare(left, right):
    a, old = inspect(left)
    b, new = inspect(right)
    return {
        'left': a, 'right': b, 'identical': a['sha256'] == b['sha256'],
        'changed_header_fields': sorted(k for k, v in a['uboot'].items() if b['uboot'][k] != v),
        'fit_timestamp_changed': a['fit_timestamp'] != b['fit_timestamp'],
        'tail_changed': a['tail_sha256'] != b['tail_sha256'],
        'changed_components': sorted(k for k, v in a['components'].items()
                                     if b['components'][k]['sha256'] != v['sha256']),
        'rootfs': filesystem_diff(old, new)
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('left', type=Path)
    parser.add_argument('right', type=Path)
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        if args.worker:
            print(json.dumps(compare(args.left, args.right), indent=2))
            return 0
        cmd = ['docker', 'run', '--rm', '--pull=never', '--network=none', '--read-only',
               '--cap-drop=ALL', '--security-opt=no-new-privileges', '--memory=2g',
               '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=768m']
        for path, dest in [(Path(__file__), '/compare.py'), (args.left, '/left.trx'),
                           (args.right, '/right.trx')]:
            path = path.resolve(strict=True)
            if not path.is_file() or ',' in str(path):
                raise ValueError('expected regular files with comma-free paths')
            cmd.extend(['--mount', f'type=bind,src={path},dst={dest},readonly'])
        return subprocess.run(cmd + ['gs7-58624:audit', 'python3', '-B', '/compare.py',
                                     '--worker', '/left.trx', '/right.trx']).returncode
    except (OSError, subprocess.SubprocessError, ValueError, struct.error) as error:
        parser.error(str(error) if type(error) is ValueError else type(error).__name__)


if __name__ == '__main__':
    sys.exit(main())
