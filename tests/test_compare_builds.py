"""Synthetic comparator tests. No Docker, vendor data, or external services needed."""
import hashlib
import json
import lzma
import os
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

import compare_builds as compare
import check_delivery as delivery
from kernel_delivery import compare_kernels, unpack
from module_sections import compare_modules


def sample(timestamp=1, fit_size=40):
    fit = struct.pack('>II', 0xd00dfeed, fit_size) + bytes(32)
    body = fit + b'trailer'
    data = bytearray(struct.pack('>7I4B32s', 0x27051956, 0, timestamp, len(body),
                                 0, 0, zlib.crc32(body), 5, 22, 2, 3, bytes(4) + b'GS7'))
    struct.pack_into('>I', data, 4, zlib.crc32(data))
    return data + body


class ComparisonTests(unittest.TestCase):
    def test_timestamp_and_fit_boundaries(self):
        a, fit, trailer = compare.header(sample())
        b, later, _ = compare.header(sample(2))
        self.assertEqual(len(fit), 40)
        self.assertEqual(trailer, b'trailer')
        self.assertEqual(fit, later)
        self.assertEqual({k for k in a if a[k] != b[k]}, {'timestamp', 'header_crc32'})

    def test_rejects_bad_crc_and_bounds(self):
        for index in [9, 65, -1]:
            damaged = sample()
            damaged[index] ^= 1
            with self.assertRaisesRegex(ValueError, 'CRC'):
                compare.header(damaged)
        for data in [sample()[:-1], b'', sample(fit_size=100), sample(fit_size=10)]:
            with self.assertRaises(ValueError):
                compare.header(data)

    def test_fit_hash(self):
        part = b'test'
        answers = {'/images/test': 'hash-1', 'algo': 'sha256',
                   'value': hashlib.sha256(part).digest().hex(' ')}
        get = lambda *args: answers[args[-1]]
        self.assertEqual(compare.verify_hashes(get, '/images/test', part), ['sha256'])
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            compare.verify_hashes(get, '/images/test', b'damaged')
        with self.assertRaisesRegex(ValueError, 'missing'):
            compare.verify_hashes(lambda *args: '', '/images/test', part)

    def test_filesystem_changes_and_redaction(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ['time', 'mode', 'value', 'remove']:
                (root / name).write_bytes(b'private-data')
                (root / name).chmod(0o644)
            (root / 'link').symlink_to('private-destination')
            before = compare.inventory(root)
            (root / 'link').unlink()
            (root / 'link').symlink_to('other-destination')
            (root / 'remove').rename(root / 'added')
            (root / 'mode').chmod(0o600)
            (root / 'value').write_bytes(b'changed-data')
            os.utime(root / 'time', (123, 123))
            os.utime(root, ns=(before['.'][2], before['.'][2]))
            actual = compare.filesystem_diff(before, compare.inventory(root))
            self.assertEqual(actual['mtime_only']['sample_paths'], ['time'])
            self.assertEqual(actual['permissions_or_owner']['sample_paths'], ['mode'])
            self.assertEqual(actual['content_or_type']['sample_paths'], ['link', 'value'])
            self.assertEqual(actual['added']['sample_paths'], ['added'])
            self.assertEqual(actual['removed']['sample_paths'], ['remove'])
            self.assertNotIn('private', json.dumps(actual))
            self.assertNotIn('destination', json.dumps(actual))
            self.assertNotIn('changed-data', json.dumps(actual))
            self.assertTrue(all(row['count'] == 0 for row in
                                compare.filesystem_diff(before, before).values()))


def kernel_fixture(mtime=1):
    data = bytearray(64)
    data[56:60] = b'ARM\x64'
    data.extend(b'Linux version 5.4.281 test\x00\x00')
    for name in (b'dev', b'dev/console', b'root', b'TRAILER!!!'):
        fields = [0] * 13
        fields[5] = 0 if name == b'TRAILER!!!' else mtime
        fields[11] = len(name) + 1
        data.extend(b'070701' + b''.join(b'%08X' % val for val in fields) + name + b'\x00')
        data.extend(bytes(-len(data) % 4))
    return bytes(data)


class KernelTests(unittest.TestCase):
    def test_raw_differences_and_archive_timestamps(self):
        before, after = kernel_fixture(), kernel_fixture(2)
        comparison = compare_kernels(before, after)
        self.assertEqual(comparison['newc_time_changes'], 3)
        self.assertEqual(comparison['different_bytes_same_offset'], 3)
        changed = after.replace(b'test', b'best')
        self.assertEqual(compare_kernels(before, changed)['different_bytes_same_offset'], 4)

    def test_header_archive_and_release(self):
        raw = kernel_fixture()
        for altered in (raw[:8] + b'1' + raw[9:], raw[:-1], raw.replace(b'281', b'282'),
                        raw.replace(b'dev/console', b'dev/other00'),
                        raw.replace(b'07070100', b'07070101')):
            with self.assertRaises(ValueError):
                compare_kernels(raw, altered)

    def test_stream_bounds_and_padding(self):
        raw = kernel_fixture()
        stream = lzma.compress(raw, format=lzma.FORMAT_ALONE)
        padded = stream + b'\xff' * (-len(stream) % 64)
        self.assertEqual(unpack(padded, len(raw)), raw)
        for data, length in ((stream[:-2], len(raw)), (padded, len(raw) - 1),
                             (padded, len(raw) + 1), (padded + bytes(64), len(raw)),
                             (padded + b'\xff' * 64, len(raw))):
            with self.assertRaises(ValueError):
                unpack(data, length)


def module_fixture(code=b'abcd', symbol=b'example', addend=0, prefix=b'/repo/'):
    names = ['', '.shstrtab', '.text', '.strtab', '.symtab', '.rela.text',
             '.rodata.str1.8', '.note.GNU-stack', '.note.GNU-stack']
    table = ('\0'.join(names) + '\0').encode()
    symbols = bytes(24) + struct.pack('<IBBHQQ', 1, 16, 0, 0, 0, 0)
    refs = struct.pack('<QQq', 0, (1 << 32) | 283, addend)
    parts = [b'', table, code, b'\0' + symbol + b'\0', symbols, refs,
             prefix + b'asuswrt/release/src-mtk-7988_7990/test.c\0', b'', b'']
    data = bytearray(64 + 64 * len(parts))
    data[:7] = b'\x7fELF\x02\x01\x01'
    struct.pack_into('<HH', data, 16, 1, 183)
    struct.pack_into('<Q', data, 40, 64)
    struct.pack_into('<HHH', data, 58, 64, len(parts), 1)
    for i, part in enumerate(parts):
        struct.pack_into('<IIQQQQIIQQ', data, 64 + i * 64,
                         table.index(names[i].encode() + b'\0'), [0,3,1,3,2,4,1,1,1][i],
                         4 if i == 2 else 0, 0, len(data), len(part),
                         4 if i == 5 else 0, 2 if i == 5 else 0, 1, 0)
        data.extend(part)
    return bytes(data)


class ModuleTests(unittest.TestCase):
    def test_only_known_source_prefix(self):
        self.assertEqual(compare_modules(module_fixture(), module_fixture(prefix=b'/work/src/')),
                         ['.rodata.str1.8'])
        with self.assertRaises(ValueError):
            compare_modules(module_fixture(), module_fixture(prefix=b'/elsewhere/'))

    def test_code_and_reference_changes(self):
        for changed in (module_fixture(code=b'efgh'), module_fixture(symbol=b'other'),
                        module_fixture(addend=1), module_fixture()[:100]):
            with self.assertRaises(ValueError):
                compare_modules(module_fixture(), changed)


class DeliveryTests(unittest.TestCase):
    def test_limit(self):
        delivery.check_size(72376319)
        for size in (0, 72376320, 72376321):
            with self.assertRaises(ValueError):
                delivery.check_size(size)

    def test_dependency_order(self):
        deps = delivery.dependencies(b'a: b c\nb:\nc:\n')
        self.assertEqual(delivery.order_changes(deps, dict(deps, a=['c', 'b'])), ['a'])
        for other in ({}, dict(deps, a=['b']), dict(deps, a=['b', 'b', 'c'])):
            with self.assertRaises(ValueError):
                delivery.order_changes(deps, other)
        with self.assertRaises(ValueError):
            delivery.dependencies(b'a: b\na: c\n')

    def test_no_cross_batch_mixing(self):
        from itertools import combinations
        for batch in delivery.BATCHES.values():
            self.assertEqual(len(batch), 4)
            self.assertEqual(delivery.batch_samples([delivery.TRX.digest, *batch]), batch)
        for a, b in combinations(delivery.BATCHES.values(), 2):
            for split in (1, 2, 3):
                with self.assertRaises(ValueError):
                    delivery.batch_samples([delivery.TRX.digest, *list(a)[:split], *list(b)[split:]])

    def test_wrong_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'GS7.trx'
            p.write_bytes(sample())
            for paths in ([p], [p] * 5):
                with self.assertRaises(ValueError):
                    delivery.identify(paths)


if __name__ == '__main__':
    unittest.main()
