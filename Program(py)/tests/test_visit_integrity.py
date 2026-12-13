"""Exercise refreshes against isolated local CSVs, without a Bluetooth reader."""
import csv
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "back"))
import library_register_backend as backend


HEADER = b"roll no/usn no,name,department,year,visitor_type,date,in_time,out_time\n"
OPEN = b'A,"Test, Student",CSE,1,STUDENT,2026-12-12,11:00:00,\n'
CLOSED = OPEN[:-1] + b"11:30:00\n"
OTHER = OPEN.replace(b"A,", b"B,", 1)


class VisitIntegrityTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "12_12_2026.csv"
        override = patch.object(backend, "RAW_DIR", self.root)
        override.start()
        self.addCleanup(override.stop)

    def sync(self, data, **extra):
        files = {self.path.name: data, **extra}
        reader = Mock()
        reader.list_files.return_value = [(name, len(content)) for name, content in files.items()]
        reader.download_file.side_effect = lambda name, size: files[name]
        return backend.sync_remote_csvs(reader)

    def test_preserve_history_even_when_file_grows(self):
        original = HEADER + CLOSED
        self.path.write_bytes(original)
        for replacement in (OPEN, OTHER, OTHER + CLOSED, CLOSED.replace(b"11:30", b"11:35"),
                            CLOSED.replace(b"11:00", b"10:00"), CLOSED.replace(b"CSE", b"ECE")):
            with self.subTest(replacement=replacement):
                new, updated, unchanged, failures = self.sync(HEADER + replacement)
                self.assertEqual((new, updated, unchanged, len(failures)), (0, 0, 0, 1))
                self.assertEqual(self.path.read_bytes(), original)

    def test_count_visits_even_without_final_newline(self):
        original = HEADER + CLOSED + OTHER.rstrip()
        self.path.write_bytes(original)
        self.assertTrue(self.sync(HEADER + CLOSED + b"\n")[3])
        self.assertEqual(self.path.read_bytes(), original)

    def test_allow_checkout_and_append_with_legacy_headers(self):
        legacy = (HEADER.replace(b"roll no/usn no", b"usn") + OPEN + OTHER).replace(b"\n", b"\r\n")
        self.path.write_bytes(legacy)
        incoming = HEADER + CLOSED + OTHER + OPEN.replace(b"11:00", b"12:00")
        self.assertEqual(self.sync(incoming), (0, 1, 0, []))
        self.assertEqual(self.path.read_bytes(), incoming)
        self.assertEqual(self.sync(incoming), (0, 0, 1, []))

    def test_wrong_day_does_not_block_other_files(self):
        tomorrow = OPEN.replace(b"2026-12-12", b"2026-12-13")
        other_name = "13_12_2026.csv"
        result = self.sync(HEADER + OPEN + tomorrow, **{other_name: HEADER + tomorrow})
        self.assertEqual(result[:3], (1, 0, 0))
        self.assertEqual(len(result[3]), 1)
        self.assertFalse(self.path.exists())
        self.assertEqual((self.root / other_name).read_bytes(), HEADER + tomorrow)

    def test_reject_bad_fields_and_preserve_good_copy(self):
        original = HEADER + OPEN
        self.path.write_bytes(original)
        for bad in (CLOSED.replace(b"11:30:00", b"11:3"), OPEN.replace(b"A,", b"   ", 1),
                    OPEN.replace(b"11:00", b"24:01"), OPEN.replace(b"2026-12-12", b"2026-12-11")):
            self.assertTrue(self.sync(HEADER + bad)[3])
            self.assertEqual(self.path.read_bytes(), original)

    def test_broken_quotes_never_swallow_another_visit(self):
        for suffix in (b"", b'"'):
            bad = HEADER + OPEN[:-1] + b'"\n' + OTHER.replace(b'"Test, Student"', b"Sample").rstrip() + suffix
            self.assertTrue(self.sync(bad)[3])
            self.path.write_bytes(bad)
            with self.assertRaises((ValueError, csv.Error)):
                backend.class_export_rows(self.path, self.root / "student_sections.csv")
            self.assertTrue(self.sync(HEADER + OPEN)[3])
            self.assertEqual(self.path.read_bytes(), bad)


if __name__ == "__main__":
    unittest.main()
