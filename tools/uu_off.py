"""GS7 58624 P1-01 only. Rebuild two call sites and trim a disposable staging tree."""
import hashlib
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tempfile

BASE = Path('/work/src/asuswrt/release/src-mtk-7988_7990/router')
STAGE = Path('/build')
CROSS = '/opt/openwrt-gcc840_musl.aarch64/bin/aarch64-openwrt-linux-musl-'
# Source digest, feature guard, installed path, stock digest, rebuilt digest.
PROGRAMS = {
    'rc': ('ce25f17186ed142c99ada2892246d94d19c12ea849d94a8d15fc5e9b86351ac2',
           b'#if RTCONFIG_UUPLUGIN', 'sbin/rc',
           '54fe057925183e8be803ccc25a2d68a900933294a7ad4dbf65aa8abc38f94143',
           '96c22ae9d6e7bd971995951547b0891fdbd16876e067edc8fe0d9eb38bb862a6'),
    'ntp': ('b2e27945cca333a17e41e5b7022e77e19d50b6ee29906ccc4dc1876845c4c52e',
            b'#ifdef RTCONFIG_UUPLUGIN', 'usr/sbin/ntp',
            'b8aacf954ebf1c35eb5ca8556a2ecb45a027a55245a53d158190da379377df98',
            '272d95639c17aeb261dd10b1bfc1995f5af4d418a0897027748a11e978c5fb3e'),
}
# Only these reviewed bytes are eligible for editing. Ranges are one-based,
# inclusive, and refer to the original extracted files before center injection.
WEB = {
    'GameDashboard.asp': ('9522f3fe2b52ff6baeaf3a910203df73146b853d6ce75c023b1693b2ffe818b3',
                          [(356, 358), (998, 1001), (1339, 1354)]),
    'state.js': ('be1b6e653df363841028ffc1d8accb69f460c8653ed966e5c55f1f7747265d07', [(630, 630)]),
    'index_style.css': ('5db7871d40fdc2f561f8062536603a26b12d7b6ca15e8690c565e8edba991167', [(1019, 1023)]),
    'css/triLvGameAcceleration.css': ('a4dd5d852b430d2eb02318a7df2457aa81c9195bc5f8064039005c5880b2f8c3', [(131, 133)]),
    'require/modules/menuTree.js': ('bc00d416d7d7dcb9684d9ac42691979b9b3a80df990fe17cf6f31a9dbb1f0884',
                                    [(96, 103), (389, 391)]),
    'UUAccelerator.asp': ('7a723dd456e693bbe6de4b4bfb4b81bfc9b6f93c684d0f8d22521ebc856748ac', []),
    'images/UU_Logo_RGB.svg': ('36f783f2ddced2a899c41e23b550c223932f52a188c2df6464cd78557eb57a9b', []),
    'images/New_ui/icon_UU.png': ('eef0e983f49255251dfcab8264badcd21e2e62b48eefc1daad8d6555e2fe9543', []),
}


def checked(path, digest):
    if not path.is_file() or path.resolve(strict=True) != path or path.stat().st_nlink != 1:
        raise ValueError(f'not a standalone file: {path}')
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f'unsupported input or output: {path}')
    return data


def needed(path):
    dynamic = subprocess.check_output([CROSS+'readelf', '-d', path]).splitlines()
    return [line.split(b'[',1)[1] for line in dynamic if b'(NEEDED)' in line]


def rebuild(name):
    src_hash, guard, dest, stock_hash, off_hash = PROGRAMS[name]
    src = (BASE / name).resolve(strict=True)
    file = name + '.c'
    original = checked(src / file, src_hash)
    if original.count(guard) != 1:
        raise ValueError('unexpected guard')
    stock = (BASE / 'aarch64-musl/target' / dest).resolve(strict=True)
    checked(stock, stock_hash)
    plan = subprocess.check_output(['make', '-n', '-W', file, name], cwd=src,
                                  env=dict(os.environ, SRCBASE=str(BASE.parent))).decode()
    commands = [shlex.split(line) for line in plan.splitlines() if line.startswith(CROSS+'gcc ')]
    if len(commands) != 2 or commands[0][-2:] != ['-c', file] or ('-o '+name+' ') not in ' '.join(commands[1]):
        raise ValueError('unexpected SDK build plan')
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        for item in src.iterdir():
            if item.name not in (name, file, name+'.o'):
                (root / item.name).symlink_to(item)
        binary = root / name
        for off in (False, True):
            (root / file).write_bytes(original.replace(guard, b'#if 0') if off else original)
            for args in commands:
                subprocess.run(args, cwd=root, check=True)
            if not off and (root / (name+'.o')).read_bytes() != (src / (name+'.o')).read_bytes():
                raise ValueError('control object mismatch')
            if off and b'exec_uu' in subprocess.check_output([CROSS+'nm', binary]):
                raise ValueError('UU symbol remains')
            subprocess.run([CROSS+'strip', '-R', '.comment', binary], check=True)
            data = checked(binary, off_hash if off else stock_hash)
            if off:
                if needed(binary) != needed(stock):
                    raise ValueError('dynamic dependencies changed')
                if any(word in data for word in (b'exec_uu', b'uuplugin', b'uu_plugin', b'uu.163.com')):
                    raise ValueError('UU implementation remains')
                with (STAGE / ('off-'+name)).open('xb') as output:
                    output.write(data)
        print(f'{name}: stock object and executable identical, opt-out digest verified')


def changes(root):
    edits = {}
    for name, (_, _, dest, stock_hash, off_hash) in PROGRAMS.items():
        checked(root / dest, stock_hash)
        edits[root / dest] = checked(STAGE / ('off-'+name), off_hash)
    for name, (digest, ranges) in WEB.items():
        path = root / 'www' / name
        before = checked(path, digest)
        if not ranges:
            edits[path] = None
            continue
        lines = before.splitlines(keepends=True)
        for start, end in reversed(ranges):
            del lines[start-1:end]
        data = b''.join(lines)
        if any(x in data.lower() for x in (b'uu_support', b'uu_accel', b'uu_field', b'uuregister',
                                           b'uuaccelerator', b'uu.163.com', b'menu_uu', b'icon_uu', b'uu_logo')):
            raise ValueError(f'unexpected UI reference: {name}')
        edits[path] = data
    return edits


def apply(root):
    # Validate everything before changing even one file. Discard staging on error.
    for path, data in changes(root).items():
        mode = stat.S_IMODE(path.stat().st_mode)
        path.unlink()
        if data is not None:
            with path.open('xb') as out:
                out.write(data)
            path.chmod(mode)
    print('UU opt-out: 2 programs rebuilt, 5 UI files edited, 3 dedicated resources removed')


if __name__ == '__main__':
    if sys.argv[1:] == ['native']:
        for name in PROGRAMS:
            rebuild(name)
    elif sys.argv[1:] == ['apply']:
        apply(Path('/tmp/root'))
    else:
        sys.exit('expected native or apply')
