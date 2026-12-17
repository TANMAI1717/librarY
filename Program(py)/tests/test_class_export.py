"""Run with python -m unittest discover -s tests from Program(py)."""
import sys
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "back"))
import library_register_backend as backend


DAY = date(2026, 12, 5)
GROUP = ("CSE", "1", "A")


def visit(usn, arrival, **changes):
    return {"roll no/usn no": usn, "name": "Example", "department": "cse", "year": "1",
            "section": "A", "date": DAY.isoformat(), "visitor_type": "STUDENT",
            "in_time": arrival, "out_time": "", **changes}


class ClassExportTests(unittest.TestCase):
    def test_boundaries_and_first_per_usn(self):
        rows = [visit("abc", "11:43"), visit("ABC", "11:00:00"), visit("B", "11:59:59"),
                visit("early", "10:59:59", out_time="11:30"), visit("late", "12:00:00")]
        students, missing = backend.class_arrivals(rows, DAY, GROUP, "11:00", "12:00")
        self.assertEqual(students, rows[1:3])
        self.assertEqual(missing, 0)

    def test_filter_and_workbook_privacy(self):
        rows = [visit("001", "11:02", name="=1+1"), visit("other", "11:03", section="B"),
                visit("faculty", "11:04", visitor_type="FA"), visit("otherdept", "11:05", department="ECE"),
                visit("senior", "11:06", year="2"), visit("unknown", "11:07", section=""),
                visit("UNKNOWN", "11:45", section="")]
        students, missing = backend.class_arrivals(rows, DAY, GROUP, "11:00", "12:00")
        self.assertEqual(students, rows[:1])
        self.assertEqual(missing, 1)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "attendance.xlsx"
            backend.save_class_attendance(path, rows, DAY, GROUP, "11:00", "12:00")
            book = load_workbook(path)
            self.assertEqual(book.sheetnames, ["Class attendance"])
            sheet = book.active
            self.assertIn("Unique students: 1", sheet["A3"].value)
            self.assertIn("excluded", sheet["A4"].value)
            self.assertEqual(sheet.max_row, 6)
            self.assertEqual(list(sheet.values)[-1], ("001", "=1+1", "11:02"))
            self.assertEqual(sheet["B6"].data_type, "s")
            book.close()

    def test_invalid_times_and_date(self):
        for start, end in [("11:00", "11:00"), ("13:00", "12:00"), ("9:60", "11:00"), ("11:00", "25:00")]:
            with self.assertRaises(ValueError):
                backend.class_arrivals([], DAY, GROUP, start, end)
        for row in [visit("A", "11:99"), visit("A", "11:10", date="2026-12-04")]:
            with self.assertRaises(ValueError):
                backend.class_arrivals([row], DAY, GROUP, "11:00", "12:00")

    def test_last_minute_of_day(self):
        rows = [visit("A", "23:59:59")]
        self.assertEqual(backend.class_arrivals(rows, DAY, GROUP, "23:59", "24:00"), (rows, 0))
        with self.assertRaises(ValueError):
            backend.class_arrivals(rows, DAY, GROUP, "23:59", "24:01")

    def test_conflicting_class_for_same_student(self):
        rows = [visit("abc", "11:01"), visit("ABC", "11:30", year="2")]
        for group in (GROUP, ("CSE", "2", "A")):
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                backend.class_arrivals(rows, DAY, group, "11:00", "12:00")

    def test_roster_reload_and_truncated_rows(self):
        with TemporaryDirectory() as folder:
            roster = Path(folder) / "student_sections.csv"
            path = Path(folder) / "05_12_2026.csv"
            header = ",".join(backend.CSV_FIELDS) + "\n"
            path.write_text(header + "abc,Example,CSE,1,STUDENT,2026-12-05,11:01,\n")
            self.assertEqual(backend.class_export_rows(path, roster)[0]["section"], "")
            for section in ("A", "B"):
                roster.write_text(f"usn,section\nABC,{section}\n")
                self.assertEqual(backend.class_export_rows(path, roster)[0]["section"], section)
            path.write_text(header + "abc,Example,CSE,1,STUDENT,2026-12-05,11:01\n")
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                backend.class_export_rows(path, roster)

    def test_literal_excel_errors_and_failed_overwrite(self):
        from unittest.mock import patch
        with TemporaryDirectory() as folder:
            path = Path(folder) / "class.xlsx"
            args = (path, [visit("#N/A", "11:02", name="#REF!")], DAY, GROUP, "11:00", "12:00")
            backend.save_class_attendance(*args)
            book = load_workbook(path)
            self.assertEqual([(c.value, c.data_type) for c in book.active[5][:2]], [("#N/A", "s"), ("#REF!", "s")])
            book.close()
            original = path.read_bytes()
            with patch.object(Path, "replace", side_effect=PermissionError), self.assertRaises(PermissionError):
                backend.save_class_attendance(*args)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_recorded_section_precedes_roster_and_survives_excel(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "05_12_2026.csv"
            roster = Path(folder) / "student_sections.csv"
            header = ",".join(backend.VISIT_FIELDS) + "\n"
            path.write_text(header + "abc,Example,CSE,1,STUDENT,2026-12-05,11:01,,A\n")
            rows = backend.class_export_rows(path, roster)
            self.assertEqual(backend.student_class(rows[0]), GROUP)
            roster.write_text("usn,section\nabc,B\nold,B\n")
            with path.open("a") as handle:
                handle.write("old,Legacy,CSE,1,STUDENT,2026-12-05,11:02,,\n")
            rows = backend.class_export_rows(path, roster)
            self.assertEqual([row["section"] for row in rows], ["B", "A"])
            target = Path(folder) / "daily.xlsx"
            backend.build_daily_workbook(path, target)
            self.assertTrue(backend.daily_workbook_matches(path, target))
            book = load_workbook(target)
            self.assertEqual(book["Visits"]["I1"].value, "section")
            self.assertEqual(book["Visits"]["I2"].value, "A")
            book.close()
            backend.save_class_attendance(target, rows, DAY, GROUP, "11:00", "12:00")
            book = load_workbook(target)
            self.assertEqual(list(book.active.values)[4:], [("abc", "Example", "11:01")])
            book.close()

    def test_section_sync_upgrade_and_conflicts(self):
        name = "05_12_2026.csv"
        old = ",".join(backend.CSV_FIELDS)
        row = "abc,Example,CSE,1,STUDENT,2026-12-05,11:01,"
        legacy = f"{old}\n{row}\n".encode()
        upgraded = f"{old},section\n{row}11:05,\n{row},A\n".encode()
        backend.validate_daily_csv(upgraded, name, saved=legacy)
        closed = upgraded.replace(b",,A", b",11:30,A")
        backend.validate_daily_csv(closed, name, saved=upgraded)
        for changed in (b"B", b""):
            with self.assertRaisesRegex(ValueError, "conflicts"):
                backend.validate_daily_csv(closed.replace(b",A", b"," + changed), name, saved=upgraded)

    def test_no_matches(self):
        self.assertEqual(backend.class_arrivals([visit("A", "10:00")], DAY, GROUP, "11:00", "12:00"), ([], 0))


if __name__ == "__main__":
    unittest.main()
