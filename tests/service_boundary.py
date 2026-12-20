"""Static GS7 no-USB service checks for trusted, pinned SquashFS inputs only."""
import stat
import struct

ENTRIES = (
    'sbin/init', 'sbin/hotplug', 'sbin/watchdog', 'sbin/service', 'sbin/wanduck',
    'sbin/udhcpc', 'sbin/mdev', 'bin/sh', 'bin/mount', 'usr/sbin/dnsmasq',
    'usr/sbin/pppd', 'usr/sbin/ntp', 'usr/sbin/ntpclient', 'usr/sbin/httpd',
    'usr/sbin/iptables', 'usr/sbin/wpa_supplicant', 'usr/sbin/networkmap',
)
LOADER = '/lib/ld-musl-aarch64.so.1'
HELPERS = ('usr/sbin/gs7-ddns-install', 'usr/sbin/gs7-volume')
STAGING = {prefix + '/asuswrt/release/src-mtk-7988_7990/router/aarch64-musl/stage/usr/lib'
           for prefix in ('/repo', '/work/src')}
LIB_DIRS = ('lib', 'usr/local/lib', 'usr/lib')


def elf_links(blob):
    """Read PT_INTERP and DT_NEEDED, without invoking ldd or the target loader."""
    if len(blob) < 64 or blob[:7] != b'\x7fELF\x02\x01\x01' or struct.unpack_from('<H', blob, 18)[0] != 183:
        raise ValueError('expected a little-endian AArch64 ELF')
    offset, = struct.unpack_from('<Q', blob, 32)
    stride, count = struct.unpack_from('<HH', blob, 54)
    if stride != 56 or offset + count * stride > len(blob):
        raise ValueError('unexpected program header layout')
    loads, interpreter, dynamic = [], None, None
    for kind, _, start, addr, _, size, _, _ in struct.iter_unpack(
            '<IIQQQQQQ', blob[offset:offset + count * stride]):
        if start + size > len(blob):
            raise ValueError('truncated segment')
        if kind == 1:
            loads.append((addr, start, size))
        elif kind == 2:
            dynamic = blob[start:start + size]
        elif kind == 3:
            interpreter = blob[start:start + size].rstrip(b'\0').decode('ascii')
    if dynamic is None:
        raise ValueError('missing dynamic table')
    strings, length, needed, search = None, None, [], []
    for tag, value in struct.iter_unpack('<QQ', dynamic):
        if tag == 0:
            break
        if tag == 1:
            needed.append(value)
        elif tag == 5:
            strings = value
        elif tag == 10:
            length = value
        elif tag in (15, 29):
            search.append(value)
    else:
        raise ValueError('unterminated dynamic table')
    if strings is None or not length:
        raise ValueError('missing dynamic strings')
    for addr, start, size in loads:
        if addr <= strings and strings + length <= addr + size:
            pos = start + strings - addr
            table = blob[pos:pos + length]

            def string(i):
                return table[i:table.index(b'\0', i)].decode('ascii')

            names = [string(i) for i in needed]
            if any(not n or '/' in n or n in ('.', '..') for n in names):
                raise ValueError('unexpected dependency path')
            return interpreter, tuple(names), tuple(string(i) for i in search)
    raise ValueError('unmapped dynamic strings')


def local(root, name):
    # No links outside the extracted system or into writable mount points.
    path = (root / name).resolve(strict=True)
    relative = path.relative_to(root)
    if not path.is_file() or relative.parts[0] not in ('sbin', 'bin', 'usr', 'lib'):
        raise ValueError('dependency outside built-in directories')
    return path


def closure(root, entries=ENTRIES):
    graph = {}
    programs = {local(root, name) for name in entries}
    pending = list(programs)
    while pending:
        path = pending.pop()
        key = str(path.relative_to(root))
        if key in graph:
            continue
        interpreter, names, search = elf_links(path.read_bytes())
        if search:
            # This shared library carries a build directory absent from both images.
            if (key != 'usr/lib/liblldpctl.so.4.8.0' or len(search) != 1 or search[0] not in STAGING
                    or (root / search[0][1:].split('/')[0]).exists()):
                raise ValueError('unexpected RPATH/RUNPATH: ' + key)
        if path in programs and (interpreter != LOADER or not path.stat().st_mode & stat.S_IXUSR):
            raise ValueError('unexpected service interpreter or mode: ' + key)
        if interpreter and interpreter != LOADER:
            raise ValueError('unexpected library interpreter: ' + key)
        links = []
        if interpreter:
            links.append(local(root, interpreter[1:]))
        for name in names:
            for subdir in LIB_DIRS:
                candidate = root / subdir / name
                if candidate.is_file():
                    links.append(local(root, subdir + '/' + name))
                    break
            else:
                raise ValueError('unresolved library: ' + name)
        graph[key] = (interpreter, names, tuple(str(p.relative_to(root)) for p in links))
        pending.extend(links)
    return graph


def scripts(root, tree):
    result = set()
    for key, ((kind, _), _, _) in tree.items():
        if kind == stat.S_IFREG:
            with (root / key).open('rb') as stream:
                if key.endswith('.sh') or stream.read(2) == b'#!':
                    result.add(key)
    return result


def changes(left, right):
    return {p for p in left.keys() | right.keys() if left.get(p, ())[:2] != right.get(p, ())[:2]}


def boundary(base, sample, off, programs, helpers=HELPERS):
    """Limit edits outside www. Check UU binary provenance even for the stock build."""
    expected = {'usr/sbin/httpd', *helpers}
    for _, _, key, stock_hash, off_hash in programs.values():
        if off:
            expected.add(key)
        if (base[key][0] != (stat.S_IFREG, stock_hash) or
                sample[key][0] != (stat.S_IFREG, off_hash if off else stock_hash)):
            raise ValueError('unexpected service binary: ' + key)
    if {p for p in changes(base, sample) if not p.startswith('www/')} != expected:
        raise ValueError('unexpected system changes')
    for key in expected:
        if key in helpers:
            if key in base or sample[key][1] != (0o500, 0, 0):
                raise ValueError('unexpected helper permissions')
        elif base[key][1] != sample[key][1]:
            raise ValueError('changed service permissions')
        if sample[key][0][0] != stat.S_IFREG:
            raise ValueError('unexpected service file type')
