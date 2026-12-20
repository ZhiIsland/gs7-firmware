"""Synthetic archive checks, no network or upstream files required."""
import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import check_smart_runtime as audit


class RuntimeTest(unittest.TestCase):
    def test_library_selection(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(audit, 'SIZES', {'libc.so': 3}):
            path = Path(directory) / 'fixture.tar.gz'

            def build(entries):
                with tarfile.open(path, 'w:gz') as archive:
                    for name, content in entries:
                        info = tarfile.TarInfo(name)
                        if content is None:
                            info.type = tarfile.SYMTYPE
                            info.linkname = 'dummy'
                            archive.addfile(info)
                        else:
                            info.size = len(content)
                            archive.addfile(info, io.BytesIO(content))
                return path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest(), 'lib/'

            item = ('lib/libc.so', b'abc')
            ref = build([item, ('other/libc.so', b'xyz')])
            self.assertEqual(audit.libraries(path, ref), {'libc.so': b'abc'})
            with self.assertRaises(ValueError):
                audit.libraries(path, (ref[0], '0'*64, ref[2]))
            for entries in ([], [item, item], [(item[0], None)], [(item[0], b'ab')]):
                with self.subTest(entries=entries), self.assertRaises(ValueError):
                    audit.libraries(path, build(entries))


if __name__ == '__main__':
    unittest.main()
