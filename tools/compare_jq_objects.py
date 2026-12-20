"""Compare trusted local GS7 jq-1.7.1 build trees, without running binaries.
Mount both directories read-only. Only aggregate metrics are printed.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

FLAG = b'-DGS7 '
MAIN = Path('src/main.o')


def read(root, relative):
    path = root / relative
    if path.is_symlink() or not path.is_file() or root not in path.resolve().parents:
        raise ValueError
    return path.read_bytes()


def sections(data):
    # Little-endian AArch64 ELF64 relocatable object, standard section table.
    if data[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<HH', data, 16) != (1, 183):
        raise ValueError
    offset, = struct.unpack_from('<Q', data, 40)
    size, count, index = struct.unpack_from('<HHH', data, 58)
    end = offset + size * count
    if size != 64 or index >= count or end > len(data):
        raise ValueError
    table = list(struct.iter_unpack('<IIQQQQIIQQ', data[offset:end]))
    base, length = table[index][4:6]
    names = data[base:base + length]
    result = {}
    for name, kind, _, _, pos, length, *_ in table:
        if kind == 8:  # SHT_NOBITS
            continue
        key = names[name:names.index(b'\0', name)]
        if key in result or pos + length > len(data):
            raise ValueError
        result[key] = data[pos:pos + length]
    return result


def metadata(root, rodata):
    settings = read(root, 'src/config_opts.inc')
    prefix = b'#define JQ_CONFIG "'
    if not settings.startswith(prefix) or not settings.endswith(b'"\n'):
        raise ValueError
    config = settings[len(prefix):-2]
    if not config or rodata.count(config + b'\0') != 1:
        raise ValueError
    start = rodata.index(config + b'\0')
    end = start + len(config)
    rest = rodata[end:].lstrip(b'\0')
    cflags, = [line for line in read(root, 'config.log').splitlines()
               if line.startswith(b'ac_cv_env_CFLAGS_value=')]
    stats = {
        'cflags_model_defines': cflags.count(FLAG),
        'embedded_model_defines': config.count(FLAG),
        'config_offset': start,
        'config_bytes': len(config),
        'following_zeros': len(rodata) - end - len(rest),
    }
    return stats, config.replace(FLAG, b''), (rodata[:start], rest)


def compare(left, right):
    trees = (left, right)
    a, b = [{p.relative_to(root) for p in root.rglob('*.o')} for root in trees]
    changed = {name for name in a & b if read(left, name) != read(right, name)}
    u, v = [sections(read(root, MAIN)) for root in trees]
    delta = {k for k in u.keys() | v.keys() if u.get(k) != v.get(k)}
    x, y = [metadata(root, elf[b'.rodata']) for root, elf in zip(trees, (u, v))]
    r, s = [list(struct.iter_unpack('<QQq', elf[b'.rela.text'])) for elf in (u, v)]
    edits = [(i, j) for i, j in zip(r, s) if i != j]
    shift = len(v[b'.rodata']) - len(u[b'.rodata'])

    def same(path):
        return read(left, path) == read(right, path)

    return {
        'object_counts': [len(a), len(b)],
        'object_path_changes': len(a ^ b),
        'changed_objects': len(changed),
        'only_main_object_changed': a == b and changed == {MAIN},
        'main_source_equal': same('src/main.c'),
        'version_header_equal': same('src/version.h'),
        'shared_library_equal': same('.libs/libjq.so.1.0.4'),
        'main_text_equal': u[b'.text'] == v[b'.text'],
        'main_only_rodata_and_rela_text_changed': delta == {b'.rodata', b'.rela.text'},
        'configuration': [x[0], y[0]],
        'same_config_without_model_defines': x[1] == y[1],
        'same_rodata_outside_config_and_zeros': x[2] == y[2],
        'rodata_bytes_delta': shift,
        'relocation_counts': [len(r), len(s)],
        'changed_relocation_pairs': len(edits),
        'only_addends_shifted_by_rodata_delta': (
            len(r) == len(s) and bool(edits) and
            all(i[:2] == j[:2] and j[2] - i[2] == shift for i, j in edits)),
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('left', type=Path)
    parser.add_argument('right', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.left.resolve(strict=True), args.right.resolve(strict=True)),
                         indent=2))
    except (OSError, ValueError, KeyError, struct.error, RuntimeError):
        sys.exit('Expected two complete local GS7 jq-1.7.1 build directories with ELF64 objects')
