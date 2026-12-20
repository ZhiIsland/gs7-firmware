"""Optional SquashFS layout for a trusted, already assembled GS7 staging tree."""
import argparse
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import tempfile


def manifest(root):
    """Compare filesystem semantics preserved by the existing all-root build."""
    result = {}
    links = {}
    for path in [root, *sorted(root.rglob('*'))]:
        name = path.relative_to(root).as_posix()
        st = path.lstat()
        if st.st_uid or st.st_gid:
            raise ValueError(f'expected root ownership: {name}')
        entry = (st.st_mode, st.st_uid, st.st_gid, st.st_mtime_ns // 10**9)
        if stat.S_ISREG(st.st_mode):
            digest = hashlib.sha256()
            with path.open('rb') as data:
                for chunk in iter(lambda: data.read(131072), b''):
                    digest.update(chunk)
            first = links.setdefault((st.st_dev, st.st_ino), name)
            entry += (st.st_size, digest.digest(), first, st.st_nlink)
        elif stat.S_ISLNK(st.st_mode):
            entry += (os.readlink(path),)
        elif not stat.S_ISDIR(st.st_mode):
            raise ValueError(f'unsupported file type: {name}')
        result[name] = entry
    return result


def compare(expected, actual):
    if expected != actual:
        changed = sorted(k for k in expected.keys() | actual.keys()
                         if expected.get(k) != actual.get(k))
        raise ValueError(f'{len(changed)} paths differ, first: {changed[0]}')


def sort_order(entries):
    # Relative to the source tree. Reject ambiguous sort-file syntax.
    names = [n for n, entry in entries.items() if stat.S_ISREG(entry[0])]
    if len(names) > 32767:
        raise ValueError('too many files for unique sort priorities')
    order = []
    for index, name in enumerate(sorted(names, key=lambda n: (Path(n).suffix, n))):
        if (name.startswith(('#', '/')) or '\\' in name or '..' in Path(name).parts
                or any(c.isspace() or not c.isprintable() for c in name)):
            raise ValueError(f'unsupported sort path: {name!r}')
        order.append(f'{name} {30000-index}\n')
    return ''.join(order)


def unpack(image, target):
    subprocess.run(['unsquashfs', '-no-progress', '-processors', '4',
                    '-d', target, image], stdout=subprocess.DEVNULL, check=True)


def pack(root, output, profile):
    if root.is_symlink() or not root.is_dir():
        raise ValueError('expected staging directory')
    root = root.resolve(strict=True)
    output = output.parent.resolve(strict=True) / output.name
    if output == root or root in output.parents or output.is_symlink() or output.exists():
        raise ValueError('output must be new and outside staging directory')
    expected = manifest(root)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        work = Path(folder)
        image = work / 'candidate.sqfs'
        args = ['mksquashfs', '.', image, '-noappend', '-all-root', '-no-xattrs',
                '-nopad', '-comp', 'xz', '-b', '131072', '-processors', '6',
                '-no-progress', '-quiet']
        if profile == 'compact':
            order = work / 'order'
            order.write_text(sort_order(expected), encoding='utf-8')
            args += ['-tailends', '-sort', order]
        elif profile != 'standard':
            raise ValueError('unsupported profile')
        subprocess.run(args, cwd=root, check=True)
        with tempfile.TemporaryDirectory(dir='/tmp') as scratch:
            target = Path(scratch) / 'readback'
            unpack(image, target)
            compare(expected, manifest(target))
        compare(expected, manifest(root))
        # Never replace an existing output, including concurrent writers.
        os.link(image, output)
    print(f'{profile}: {len(expected)} paths verified, {output.stat().st_size} bytes')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root', type=Path)
    cli.add_argument('output', type=Path)
    cli.add_argument('--profile', choices=('standard', 'compact'), default='standard')
    args = cli.parse_args()
    try:
        pack(args.root, args.output, args.profile)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        cli.error(str(error))
