"""Exercise ordinary and full Bluetooth sync using isolated, synthetic daily files."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "back"))
import library_register_backend as backend


def daily(day, checkout=""):
    header = ",".join(backend.CSV_FIELDS)
    return f"{header}\nTEST001,Sample 01,CSE,1,STUDENT,{day},11:00:00,{checkout}\n".encode()


class StaffSyncTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.raw = Path(temporary.name) / "visits"
        self.raw.mkdir()
        folders = patch.multiple(backend, RAW_DIR=self.raw, EXCEL_DIR=self.raw.parent / "workbooks")
        folders.start()
        self.addCleanup(folders.stop)
        self.today = date.today()
        self.days = [self.today - timedelta(days=n) for n in range(4)]
        self.names = [day.strftime("%d_%m_%Y.csv") for day in self.days]
        self.files = {name: daily(day) for name, day in zip(self.names, self.days)}
        self.reader = Mock()
        self.reader.list_files.side_effect = lambda: [(k, len(v)) for k, v in self.files.items()]
        self.reader.download_file.side_effect = lambda name, size: self.files[name]
        self.verified = set()

    def sync(self, full=False):
        return backend.sync_remote_csvs(self.reader, full=full, verified=self.verified)

    def test_verified_excludes_failed_absent_and_unchecked_days(self):
        self.assertEqual(self.sync(), (4, 0, 0, []))
        self.assertEqual(self.verified, set(self.days))
        self.files[self.names[0]] = b"broken"
        self.assertEqual(len(self.sync()[3]), 1)
        self.assertEqual(self.verified, set(self.days[1:3]))
        del self.files[self.names[0]]
        self.sync()
        self.assertNotIn(self.today, self.verified)
        self.files[self.names[0]] = daily(self.today)
        self.files[self.names[1]] = b"broken"
        self.sync()
        self.assertIn(self.today, self.verified)

    def test_full_sync_updates_old_csv_and_excel_but_rejects_rewrites(self):
        self.sync()
        self.assertEqual(backend.convert_all_daily_csvs()[:2], (4, 0))
        oldest = self.raw / self.names[-1]
        closed = daily(self.days[-1], "12:00:00")
        self.files[oldest.name] = closed
        self.reader.download_file.reset_mock()
        self.assertEqual(self.sync(), (0, 0, 4, []))
        self.assertEqual(self.reader.download_file.call_count, 3)
        self.assertNotEqual(oldest.read_bytes(), closed)
        self.assertEqual(self.sync(full=True), (0, 1, 3, []))
        self.assertEqual(oldest.read_bytes(), closed)
        self.assertEqual(backend.convert_all_daily_csvs()[:2], (0, 1))
        self.assertTrue(backend.daily_workbook_matches(oldest, backend.EXCEL_DIR / (oldest.stem + ".xlsx")))
        self.files[oldest.name] = closed.replace(b"12:00", b"12:30")
        self.assertEqual(len(self.sync(full=True)[3]), 1)
        self.assertEqual(oldest.read_bytes(), closed)

    def test_backup_rotation_and_manual_restore(self):
        name = self.names[0]
        source = self.raw / name
        source.write_bytes(daily(self.today))
        data = daily(self.today, "11:30:00")
        self.files = {name: data}
        self.sync()
        folder = self.raw / "backups" / source.stem
        def copies():
            return [path.read_bytes() for path in sorted(folder.glob("*.csv"))]
        self.assertEqual(copies(), [daily(self.today), data])
        self.sync()
        self.assertEqual(len(copies()), 2)
        versions = [data]
        for n in range(2, 6):
            versions.append(versions[-1] + data.splitlines(True)[1].replace(b"TEST001", f"TEST00{n}".encode()))
            self.files[name] = versions[-1]
            self.assertFalse(self.sync()[3])
        self.files[name] = b"broken"
        self.assertTrue(self.sync()[3])
        self.assertEqual(copies(), versions[-3:])
        source.unlink()
        source.write_bytes(copies()[-1])
        self.assertEqual(len(backend.safe_csv_rows(source)), 5)

    def test_backup_failure_preserves_original_and_other_dates_sync(self):
        source = self.raw / self.names[0]
        source.write_bytes(daily(self.today))
        self.files[source.name] = daily(self.today, "12:00:00")
        folder = self.raw / "backups"
        folder.mkdir()
        (folder / source.stem).touch()
        new, updated, _, failures = self.sync()
        self.assertEqual((new, updated), (3, 0))
        self.assertIn("backup failed", failures[0])
        self.assertNotIn(self.today, self.verified)
        self.assertEqual(source.read_bytes(), daily(self.today))
