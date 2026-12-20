"""Compare sections of the three pinned GS7 ARM64 modules, without loading them."""
import struct


def cstring(data, offset):
    if not 0 <= offset < len(data):
        raise ValueError('invalid string offset')
    return data[offset:data.index(b'\0', offset)]


def source_path(value):
    for prefix in (b'/repo/', b'/work/src/'):
        if value.startswith(prefix + b'asuswrt/release/src-mtk-7988_7990/'):
            return value[len(prefix):]
    return value


def sections(data):
    if data[:7] != b'\x7fELF\x02\x01\x01' or struct.unpack_from('<HH', data, 16) != (1, 183):
        raise ValueError('expected ARM64 ELF relocatable module')
    offset, = struct.unpack_from('<Q', data, 40)
    size, count, names = struct.unpack_from('<HHH', data, 58)
    if size != 64 or not 0 < names < count or offset + count * size > len(data):
        raise ValueError('invalid section table')
    rows = list(struct.iter_unpack('<IIQQQQIIQQ', data[offset:offset + count * size]))

    def contents(row):
        if row[1] == 8:  # SHT_NOBITS
            return b''
        start, length = row[4:6]
        if start + length > len(data):
            raise ValueError('truncated section')
        return data[start:start + length]

    strings = contents(rows[names])
    labels = [cstring(strings, r[0]).decode('ascii') for r in rows]
    # The vendor linker may emit two empty stack markers.
    for i, name in enumerate(labels):
        if name == '.note.GNU-stack' and name in labels[:i] and rows[i][5] == 0:
            labels[i] += '#2'
    if len(set(labels)) != count:
        raise ValueError('ambiguous section names')
    parts = {k: contents(r) for k, r in zip(labels, rows)}
    if not parts['.text']:
        raise ValueError('no executable code')
    symbols = list(struct.iter_unpack('<IBBHQQ', parts['.symtab']))

    def target(index, addend):
        name, info, other, section, value, length = symbols[index]
        label = labels[section] if section < count else section
        if label == '.rodata.str1.8' and info == 3:  # local section symbol
            addend = source_path(cstring(parts[label], value + addend))
        return cstring(parts['.strtab'], name), info, other, label, value, length, addend

    code, relocations = {}, {}
    for k, row in zip(labels, rows):
        if row[2] & 4:  # SHF_EXECINSTR
            code[k] = parts[k]
        if row[1] == 9:
            raise ValueError('unexpected REL relocation')
        if row[1] == 4:  # SHT_RELA
            if labels[row[6]] != '.symtab':
                raise ValueError('unexpected symbol table')
            relocations[k] = (labels[row[7]], [
                (pos, info & 0xffffffff, target(info >> 32, addend))
                for pos, info, addend in struct.iter_unpack('<QQq', parts[k])])
    if not code or not relocations:
        raise ValueError('missing code or relocation entries')
    return parts, code, relocations


def compare_modules(stock, sample):
    left, code, refs = sections(stock)
    right, other_code, other_refs = sections(sample)
    if code != other_code or refs != other_refs:
        raise ValueError('executable bytes or resolved relocation records differ')
    key = '.rodata.str1.8'

    def strings(parts):
        return [source_path(s) for s in parts.get(key, b'').split(b'\0') if s]

    if strings(left) != strings(right):
        raise ValueError('unexpected read-only strings')
    return sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
