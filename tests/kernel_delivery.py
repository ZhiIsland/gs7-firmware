"""Read-only GS7 58624 ARM64 Image comparison for the pinned delivery."""
import lzma
import re
import struct


IMAGE_BYTES = 10_237_960
NEWC = re.compile(rb'070701[0-9A-Fa-f]{104}')
ENTRIES = (b'dev', b'dev/console', b'root', b'TRAILER!!!')


def unpack(data, expected=IMAGE_BYTES):
    decoder = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE, memlimit=64 << 20)
    raw = decoder.decompress(data, max_length=expected + 1)
    if len(raw) != expected or not decoder.eof:
        raise ValueError('unexpected kernel length or incomplete stream')
    # These FIT parts have an LZMA stream padded with FF to a 64-byte boundary.
    if len(data) % 64 or len(decoder.unused_data) >= 64 or decoder.unused_data.strip(b'\xff'):
        raise ValueError('unexpected kernel padding')
    return raw


def archive(image):
    """Locate the four contiguous, empty newc entries. Ignore only their three mtimes."""
    entries = list(NEWC.finditer(image))
    if len(entries) != len(ENTRIES):
        raise ValueError('unexpected early archive entry count')
    start = pos = entries[0].start()
    timestamps = []
    raw = bytearray()
    for match, name in zip(entries, ENTRIES):
        if match.start() != pos:
            raise ValueError('discontinuous early archive')
        header = match.group()
        size = int(header[54:62], 16)
        namesize = int(header[94:102], 16)
        end = match.end() + namesize
        if size or image[match.end():end] != name + b'\0':
            raise ValueError('unexpected early archive entry')
        pos = (end + 3) & ~3
        if pos > len(image):
            raise ValueError('truncated early archive')
        if name != b'TRAILER!!!':
            timestamps.append(int(header[46:54], 16))
            header = header[:46] + b'00000000' + header[54:]
        raw.extend(header + image[match.end():pos])
    return (start, raw), timestamps


def compare_kernels(stock, sample):
    if len(stock) != len(sample) or len(stock) < 64:
        raise ValueError('kernel size mismatch')
    if stock[56:60] != b'ARM\x64' or stock[:64] != sample[:64]:
        raise ValueError('ARM64 Image header mismatch')
    if any(blob.count(b'Linux version 5.4.281 ') != 1 for blob in (stock, sample)):
        raise ValueError('unexpected kernel release')
    original, old_times = archive(stock)
    current, new_times = archive(sample)
    if current != original:
        raise ValueError('early archive changed beyond timestamps')
    offset, footprint, flags = struct.unpack_from('<QQQ', stock, 8)
    return {
        'bytes': len(stock), 'text_offset': offset, 'image_size': footprint, 'flags': flags,
        'newc_time_changes': sum(x != y for x, y in zip(old_times, new_times)),
        'different_bytes_same_offset': sum(x != y for x, y in zip(stock, sample)),
    }
