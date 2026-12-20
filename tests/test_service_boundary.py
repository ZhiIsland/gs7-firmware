"""Synthetic P9-03 tests. No firmware or ARM64 runtime required."""
from pathlib import Path
import stat
import struct
import tempfile
import unittest

from service_boundary import HELPERS, LOADER, boundary, closure, elf_links, scripts
from compare_builds import inventory


def binary(interpreter='', needed='', runpath=''):
    elf = bytearray(640)
    elf[:7] = b'\x7fELF\x02\x01\x01'
    struct.pack_into('<H', elf, 18, 183)
    struct.pack_into('<Q', elf, 32, 64)
    struct.pack_into('<HH', elf, 54, 56, 3 if interpreter else 2)
    strings = b'\0' + needed.encode() + b'\0' + runpath.encode() + b'\0'
    elf[400:400 + len(strings)] = strings
    tags = [(5, 4096 + 400), (10, len(strings))]
    if needed:
        tags.append((1, 1))
    if runpath:
        tags.append((29, len(needed) + 2))
    tags.append((0, 0))
    for i, pair in enumerate(tags):
        struct.pack_into('<QQ', elf, 256 + i * 16, *pair)
    struct.pack_into('<IIQQQQQQ', elf, 64, 1, 0, 0, 4096, 0, len(elf), len(elf), 0)
    struct.pack_into('<IIQQQQQQ', elf, 120, 2, 0, 256, 4352, 0, len(tags) * 16, 0, 0)
    if interpreter:
        elf[512:512 + len(interpreter)] = interpreter.encode()
        struct.pack_into('<IIQQQQQQ', elf, 176, 3, 0, 512, 4608, 0, len(interpreter) + 1, 0, 0)
    return bytes(elf)


class ServiceTests(unittest.TestCase):
    def test_parser(self):
        data = binary(LOADER, 'libc.so')
        self.assertEqual(elf_links(data), (LOADER, ('libc.so',), ()))
        for invalid in (b'', data[:64], data[:-1], binary(LOADER, '/mnt/usb/lib.so')):
            with self.assertRaises(ValueError):
                elf_links(invalid)

    def test_no_external_dependency(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for folder in ('lib', 'sbin', 'mnt'):
                (root / folder).mkdir()
            (root / 'sbin/init').symlink_to('rc')
            rc = root / 'sbin/rc'
            rc.write_bytes(binary(LOADER, 'libc.so'))
            rc.chmod(0o700)
            loader = root / LOADER[1:]
            loader.symlink_to('libc.so')
            libc = root / 'lib/libc.so'
            libc.write_bytes(binary())
            self.assertEqual(set(closure(root, ['sbin/init'])), {'sbin/rc', 'lib/libc.so'})
            for data in (binary(LOADER, 'not-found.so'), binary('/mnt/ld.so'),
                         binary(LOADER, 'libc.so', '/mnt'), binary()):
                rc.write_bytes(data)
                with self.assertRaises(ValueError):
                    closure(root, ['sbin/init'])
            rc.write_bytes(binary(LOADER, 'libc.so'))
            libc.rename(root / 'mnt/libc.so')
            libc.symlink_to('../mnt/libc.so')
            with self.assertRaises(ValueError):
                closure(root, ['sbin/init'])

    def test_script_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'boot').write_bytes(b'#!/bin/sh')
            (root / 'net.sh').write_bytes(b'')
            (root / 'binary').write_bytes(binary())
            self.assertEqual(scripts(root, inventory(root)), {'boot', 'net.sh'})

    def test_only_approved_system_changes(self):
        def file(value, mode=0o500):
            return ((stat.S_IFREG, value), (mode, 0, 0), 0)

        programs = {'rc': (None, None, 'sbin/rc', 'stock', 'off')}
        base = {'sbin/rc': file('stock'), 'usr/sbin/httpd': file('upstream')}
        sample = {**base, 'usr/sbin/httpd': file('center'), **{k: file(k) for k in HELPERS}}
        boundary(base, sample, False, programs)
        sample['sbin/rc'] = file('off')
        boundary(base, sample, True, programs)
        for key, value in (('sbin/rc', file('stock')), ('usr/sbin/httpd', file('center', 0o777)),
                           ('rom/etc/resolv.conf', file('changed')), (HELPERS[0], file('x', 0o755))):
            with self.assertRaises(ValueError):
                boundary(base, {**sample, key: value}, True, programs)


if __name__ == '__main__':
    unittest.main()
