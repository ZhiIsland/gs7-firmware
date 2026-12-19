"""Offline in-memory regression tests. Run with python3 -B tools/test_check_recovery.py."""

import hashlib
import io
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import check_recovery as check


def reference(name, data):
    return check.Reference(name, len(data), hashlib.sha256(data).hexdigest())


def package(names, data):
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.writestr(name, data)
    return result.getvalue()


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.trx = b"official sample"
        self.rescue = b"rescue sample"
        self.firmware = package([check.TRX.name], self.trx)
        self.refs = {
            "FIRMWARE": reference(check.FIRMWARE.name, self.firmware),
            "RESCUE": reference(check.RESCUE.name, self.rescue),
            "TRX": reference(check.TRX.name, self.trx),
        }

    def cli(self, files):
        output = io.StringIO()

        def read_only(path, mode, opener):
            self.assertEqual(mode, "rb")
            self.assertIs(opener, check.open_regular)
            return io.BytesIO(files[path])

        with patch.multiple(check, **self.refs), patch("builtins.open", read_only), \
                redirect_stderr(output), redirect_stdout(output):
            args = ["fw", "rescue"]
            if check.TRX.name in files:
                args.extend(["--trx", check.TRX.name])
            result = check.main(args)
        return result, output.getvalue()

    def test_documented_references(self):
        docs = Path(__file__).resolve().parents[1] / "docs"
        recovery = (docs / "recovery.md").read_text(encoding="utf-8")
        for item in (check.FIRMWARE, check.RESCUE, check.TRX):
            self.assertIn(item.name, recovery)
            self.assertIn(f"{item.size:,}", recovery)
            self.assertIn(item.digest, recovery)
        validation = (docs / "validation.md").read_text(encoding="utf-8")
        for digest in check.LOCAL_BUILDS:
            self.assertIn(digest, validation)

    def test_valid_with_and_without_extra_image(self):
        files = {"fw": self.firmware, "rescue": self.rescue}
        self.assertEqual(self.cli(files)[0], 0)
        files[check.TRX.name] = self.trx
        self.assertEqual(self.cli(files)[0], 0)

    def test_wrong_zip_size_or_hash(self):
        for key, original in (("fw", self.firmware), ("rescue", self.rescue)):
            for data in (original[:-1], original + b"x", b"!" + original[1:]):
                with self.subTest(key=key, size=len(data)):
                    files = {"fw": self.firmware, "rescue": self.rescue}
                    files[key] = data
                    self.assertEqual(self.cli(files)[0], 1)

    def test_invalid_inner_image_or_layout(self):
        for data in (b"invalid zip", package(["other.trx"], self.trx),
                     package([check.TRX.name, "extra"], self.trx),
                     package([check.TRX.name], b"!" + self.trx[1:])):
            with self.subTest(size=len(data)):
                self.refs["FIRMWARE"] = reference(check.FIRMWARE.name, data)
                self.assertEqual(self.cli({"fw": data, "rescue": self.rescue})[0], 1)

    def test_local_build_under_official_name(self):
        data = b"local"
        files = {"fw": self.firmware, "rescue": self.rescue, check.TRX.name: data}
        with patch.dict(check.LOCAL_BUILDS, {hashlib.sha256(data).hexdigest(): "本地 GPL 基线"}):
            code, message = self.cli(files)
        self.assertEqual(code, 1)
        self.assertIn("本地 GPL 基线", message)
        files[check.TRX.name] = b"!" + self.trx[1:]
        self.assertEqual(self.cli(files)[0], 1)

    def test_reject_non_regular_input(self):
        with self.assertRaises(ValueError):
            with open(check.os.devnull, "rb", opener=check.open_regular):
                self.fail("device accepted")


if __name__ == "__main__":
    unittest.main()
