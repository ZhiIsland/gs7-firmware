"""Read-only classification of local GS7 58624 baseline differences.

No firmware executables are run. Only report metadata for the known comparison
set. Normalizing a field is a comparison aid, not a reproducible-build proof.
"""
import argparse
import json
import lzma
from pathlib import Path
import re
import struct
import subprocess
import sys

MONTH = rb'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) +\d{1,2}'
DAY = rb'(?:Sun|Mon|Tue|Wed|Thu|Fri|Sat) '
CLOCK = rb'\d\d:\d\d:\d\d'
DATE = re.compile(b'|'.join((
    DAY + MONTH + b' ' + CLOCK + rb' (?:UTC 20\d\d|20\d\d UTC)',
    MONTH + rb' 20\d\d(?: ' + CLOCK + b')?',
    rb'20\d\d-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?',
    rb'(?<!\d)20\d{2}(?:0[1-9]|1[012])(?:0[1-9]|[12]\d|3[01])(?!\d)',
)))
HOST_TAG = re.compile(rb'[a-f0-9]{12}\x00(?=' + MONTH + rb' 20\d\d)')
# A little-endian GNU build ID note and the c_mtime field of a newc header.
NOTE = re.compile(rb'(?<=\x04\x00{3}\x14\x00{3}\x03\x00{3}GNU\x00).{20}', re.S)
MTIME = re.compile(rb'(?<=070701[0-9a-fA-F]{40})[0-9a-fA-F]{8}(?=[0-9a-fA-F]{56})')

TIMED = {
    'bin/busybox', 'usr/lib/libcrypto.so.1.1', 'usr/lib/libgcrypt.so.11.8.0',
    'usr/lib/libgdbm.so.3.0.0', 'usr/lib/liblldpctl.so.4.8.0', 'usr/lib/libshared.so',
    'usr/sbin/lighttpd', 'usr/sbin/lldpcli', 'usr/sbin/lldpd', 'usr/sbin/miniupnpd',
    'usr/sbin/openvpn', 'usr/sbin/socat', 'usr/sbin/stubby',
}
DEPS = 'lib/modules/5.4.281/modules.dep'
KNOWN = TIMED | {DEPS, 'rom/dh2048.pem', 'usr/bin/jq', 'usr/sbin/rdisc6'}


def mask(left, right, fields):
    """Only ignore changes inside same-offset, equal-length matches on both sides."""
    if len(left) != len(right):
        return {'same_size': False}
    a, b = bytearray(left), bytearray(right)
    counts = {}
    for field, pattern in fields.items():
        counts[field] = 0
        positions = {m.span() for m in pattern.finditer(right)}
        for match in pattern.finditer(left):
            i, j = match.span()
            if (i, j) in positions and a[i:j] != b[i:j]:
                counts[field] += 1
                a[i:j] = b[i:j]
    return {'bytes': len(a), 'changed_fields': counts, 'equal_after_masking': a == b}


def dependencies(data):
    lines = data.splitlines()
    deps = {}
    for line in lines:
        name, sep, names = line.partition(b':')
        if not sep or not name or name in deps:
            raise ValueError('invalid modules.dep')
        deps[name] = names.split()
    return deps


def module_order(rows):
    """Check each flat depmod list in reverse, starting with no loaded modules."""
    missing = duplicates = incomplete = late = 0
    for deps in rows.values():
        loaded = set()
        for item in reversed(deps):
            duplicates += item in loaded
            if item not in rows:
                missing += 1
            else:
                for prerequisite in rows[item]:
                    if prerequisite not in deps:
                        incomplete += 1
                    elif prerequisite not in loaded:
                        late += 1
            loaded.add(item)
    return {'missing_entries': missing, 'duplicate_dependencies': duplicates,
            'omitted_prerequisites': incomplete, 'order_violations': late}


def jq_metadata(data):
    # ELF64 section table. Compare section bytes without dumping strings or code.
    if data[:6] != b'\x7fELF\x02\x01':
        raise ValueError('expected little-endian ELF64')
    offset, = struct.unpack_from('<Q', data, 40)
    stride, count, index = struct.unpack_from('<HHH', data, 58)
    if stride != 64 or index >= count or offset + stride * count > len(data):
        raise ValueError('invalid section table')
    table = list(struct.iter_unpack('<IIQQQQIIQQ', data[offset:offset + stride * count]))
    start = table[index][4]
    sections = {}
    for name, kind, _, _, pos, size, *_ in table:
        if kind != 8:  # SHT_NOBITS has no bytes in the file.
            key = data[start + name:data.index(b'\0', start + name)]
            sections[key] = data[pos:pos + size]
    strings = set(re.findall(rb'[ -~]{8,}', sections[b'.rodata']))
    flags, = [s for s in strings if b'--host=' in s and b'CFLAGS' in s]
    return flags, sections


def classify(path, a, b):
    if path == DEPS:
        x, y = dependencies(a), dependencies(b)
        reordered = sorted(k for k in x.keys() & y.keys()
                           if x[k] != y[k] and sorted(x[k]) == sorted(y[k]))
        return {'reverse_order_checks': [module_order(x), module_order(y)],
                'reordered_modules': [k.split(b'/')[-1].decode('ascii') for k in reordered],
                'rows': [len(x), len(y)], 'same_key_order': list(x) == list(y),
                'same_dependencies': (x.keys() == y.keys() and
                                      all(sorted(x[k]) == sorted(y[k]) for k in x)),
                'changed_rows': sum(x[k] != y[k] for k in x.keys() & y.keys())}
    if path == 'usr/bin/jq':
        (x, u), (y, v) = map(jq_metadata, (a, b))
        return {'flags_bytes': [len(x), len(y)],
                'rodata_bytes': [len(u[b'.rodata']), len(v[b'.rodata'])],
                'GS7_define_counts': [x.count(b'-DGS7'), y.count(b'-DGS7')],
                'same_flags_without_GS7': x.replace(b'-DGS7 ', b'') == y.replace(b'-DGS7 ', b''),
                'text_changed': u[b'.text'] != v[b'.text'],
                'changed_sections': sum(u.get(k) != v.get(k) for k in u.keys() | v.keys())}
    fields = {'date': DATE}
    if path == 'usr/sbin/rdisc6':
        fields['hex_tag'] = HOST_TAG
    return mask(a, b, fields)


def unpack(label):
    import compare_builds as cb
    data = Path('/' + label + '.trx').read_bytes()
    _, fit, _ = cb.header(data)
    image = Path(label + '.img')
    image.write_bytes(fit)
    root = Path(label)

    def get(*args):
        return cb.tool('fdtget', image, *args).decode('ascii').strip()

    names = get('-l', '/images').split()
    if sorted(names) != ['fdt-1', 'kernel-1', 'rootfs-1']:
        raise ValueError('unexpected FIT component list')
    for index, name in enumerate(names):
        dst = Path(label + name)
        cb.tool('dumpimage', '-T', 'flat_dt', '-p', str(index), '-o', dst, image)
        part = dst.read_bytes()
        cb.verify_hashes(get, '/images/' + name, part)
        if name == 'kernel-1':
            kernel = lzma.decompress(part, format=lzma.FORMAT_ALONE, memlimit=128 << 20)
        elif name == 'rootfs-1':
            cb.tool('unsquashfs', '-processors', '2', '-no-progress', '-d', root, dst)
    return cb.digest(data), kernel, cb.inventory(root)


def worker():
    left, kernel_a, a = unpack('left')
    right, kernel_b, b = unpack('right')
    delta = {n for n in a.keys() & b.keys() if a[n][0] != b[n][0]}
    changes = {}
    for path in sorted(delta & KNOWN):
        if path == 'rom/dh2048.pem':
            changes[path] = 'opaque change, not inspected'
            continue
        changes[path] = classify(path, (Path('left') / path).read_bytes(),
                                 (Path('right') / path).read_bytes())
    return {'sha256': [left, right],
            'kernel': mask(kernel_a, kernel_b, {'date': DATE, 'build_id': NOTE, 'cpio_mtime': MTIME}),
            'files': changes, 'unclassified_paths': len(delta - KNOWN),
            'added_or_removed': len(a.keys() ^ b.keys())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('left', type=Path)
    parser.add_argument('right', type=Path)
    args = parser.parse_args()
    script = Path(__file__).resolve()
    cmd = ['docker', 'run', '--rm', '--pull=never', '--network=none', '--read-only',
           '--cap-drop=ALL', '--security-opt=no-new-privileges', '--memory=2g',
           '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=768m', '-w', '/tmp']
    for src, dest in [(script, 'classify.py'), (script.parents[1] / 'tests/compare_builds.py',
                       'compare_builds.py'), (args.left, 'left.trx'), (args.right, 'right.trx')]:
        src = src.resolve(strict=True)
        if not src.is_file() or ',' in str(src):
            parser.error('expected regular files with comma-free paths')
        cmd.extend(['--mount', f'type=bind,src={src},dst=/{dest},readonly'])
    return subprocess.run(cmd + ['gs7-58624:audit', 'python3', '-B', '/classify.py']).returncode


if __name__ == '__main__':
    if Path(__file__) == Path('/classify.py'):
        print(json.dumps(worker(), indent=2))
    else:
        sys.exit(main())
