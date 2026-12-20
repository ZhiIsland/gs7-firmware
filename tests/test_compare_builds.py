"""Synthetic comparator tests. No Docker, vendor data, or external services needed."""
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

import compare_builds as compare
import check_delivery as delivery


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

    def test_wrong_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'GS7.trx'
            p.write_bytes(sample())
            for paths in ([p], [p] * 5):
                with self.assertRaises(ValueError):
                    delivery.identify(paths)


if __name__ == '__main__':
    unittest.main()
