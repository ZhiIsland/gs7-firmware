"""Synthetic records, no vendor artifacts."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from batch_report import VARIANTS, report
import acceptance


class Report(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for version in VARIANTS:
            folder = self.root / version
            folder.mkdir()
            profile, uu = version.split('-')
            filename = 'GS7-58624-center-aaaaaaaaaaaa-OFFLINE-ONLY'
            if profile == 'compact':
                filename += '-compact'
            if uu == 'off':
                filename += '-uu-off'
            image = folder / (filename + '.trx')
            image.write_bytes(version.encode())
            checksum = sha256(image.read_bytes()).hexdigest() + '  ' + image.name + '\n'
            (folder / 'SHA256SUMS').write_text(checksum)
            (folder / 'build-record.txt').write_text(
                f'firmware_commit={"f"*40}\ncenter_commit={"a"*40}\nbase_sha256={"b"*64}\n'
                f'build_script_sha256={"c"*64}\nprofile={profile}\nuu={uu}\n'
                'model=GS7\nbase=3.0.0.6.102_58624\n' + checksum)
        self.folder = self.root / 'compact-stock'

    def test_blank_worksheet(self):
        sheet = acceptance.template(self.root, 'standard-off')
        self.assertEqual(len(acceptance.review(self.root, 'standard-off', sheet)), 15)
        with self.assertRaises(ValueError):
            acceptance.review(self.root, 'standard-stock', sheet)

    def test_invalid_evidence(self):
        sheet = acceptance.template(self.root, 'compact-stock')
        for invalid in (sheet.replace('M02', 'M01'), sheet.replace('待测 |', '通过 |'),
                        sheet.replace('待测 |  |  |', '通过 | 2026-02-30 | A |'),
                        sheet.replace('待测 |  |  |', '通过 | 2026-02-10 | /tmp/test |'),
                        sheet[:sheet.rindex('| M12')]):
            with self.assertRaises(ValueError):
                acceptance.review(self.root, 'compact-stock', invalid)

    def test_results_need_review(self):
        sheet = acceptance.template(self.root, 'standard-off')
        sheet = sheet.replace('待测 |  |  |', '通过 | 2026-01-02 | sample |')
        self.assertEqual(acceptance.review(self.root, 'standard-off', sheet), [])
        with self.assertRaises(ValueError):
            acceptance.review(self.root, 'standard-off', sheet.replace('| 通过 |','| 失败 |',1))
        with self.assertRaises(ValueError):
            acceptance.review(self.root, 'standard-off', sheet.replace('| 通过 |', '| 不适用 |', 1))
        declined = sheet.replace('兼容性核对 | 通过', '兼容性核对 | 不适用')
        self.assertEqual(acceptance.review(self.root, 'standard-off', declined), ['M10 不适用'])

    def test_acceptance_stages(self):
        blank = acceptance.template(self.root, 'compact-off')

        def review(results):
            rows = blank.splitlines()
            for idx, row in enumerate(rows):
                for code, result in results.items():
                    if row.startswith('| ' + code + ' |'):
                        state, day = result
                        rows[idx] = row.replace('待测 |  |  |', f'{state} | 2026-01-{day:02} | sample |')
            return acceptance.review(self.root, 'compact-off', '\n'.join(rows))

        early = {'M01': ('通过', 2), 'M03': ('通过', 3)}
        base = dict(early, M02=('通过', 4))
        for case in [dict(early, M01=('失败', 2)), dict(early, M04=('通过', 5)),
                     dict(base, M03=('通过', 1)), dict(base, M15=('通过', 3)),
                     dict(dict.fromkeys(acceptance.ORDER, ('通过', 5)), M12=('通过', 4))]:
            with self.subTest(case=case), self.assertRaises(ValueError):
                review(case)
        self.assertEqual(len(review(dict(base, M04=('通过', 6), M05=('通过', 4)))), 10)
        self.assertEqual(len(review({'M01': ('失败', 1), 'M02': ('阻塞', 1)})), 15)

    def test_report(self):
        self.assertIn('紧凑关闭 UU', report(self.root))
        self.assertEqual(report(self.root, self.root).count('| +0 |'), 4)

    def test_wrong_batch(self):
        path = self.folder / 'build-record.txt'
        original = path.read_text()
        for old, new in [('f'*40, 'a'*40), ('b'*64, 'd'*64), ('uu=stock', 'uu=off'),
                         ('profile=compact', 'profile=standard'), ('model=GS7', 'model=GS7\nmodel=GS7')]:
            path.write_text(original.replace(old, new))
            with self.assertRaises(ValueError):
                report(self.root)

    def test_modified(self):
        image, = self.folder.glob('*.trx')
        image.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            report(self.root)

    def test_extra_or_linked(self):
        link = self.folder / 'other.trx'
        link.symlink_to(next(self.folder.glob('*.trx')))
        with self.assertRaises(ValueError):
            report(self.root)
        link.unlink()
        record = self.folder / 'SHA256SUMS'
        record.unlink()
        record.symlink_to(self.root / 'standard-stock' / record.name)
        with self.assertRaises(ValueError):
            report(self.root)


if __name__ == '__main__':
    unittest.main()
