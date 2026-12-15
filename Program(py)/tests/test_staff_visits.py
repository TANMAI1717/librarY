"""Smoke tests for the staff controls. Use a virtual display on headless Linux."""
import os
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui"))


@unittest.skipUnless(sys.platform != "linux" or os.environ.get("DISPLAY"), "needs a desktop display")
class StaffVisitsTests(unittest.TestCase):
    def test_freshness_and_history_filter(self):
        import library_register_gui as gui
        from library_register_backend import CSV_FIELDS

        today = date.today()
        yesterday = today - timedelta(days=1)
        with TemporaryDirectory() as folder, patch.object(gui, "RAW_DIR", Path(folder)), \
                patch.object(gui.VisitsPage, "SECTION_ROSTER", Path(folder) / "roster.csv"):
            for day in (today, yesterday):
                (Path(folder) / day.strftime("%d_%m_%Y.csv")).write_text(
                    ",".join(CSV_FIELDS) + "\n"
                    f"TEST001,Sample 01,CSE,1,STUDENT,{day},11:00:00,\n"
                    f"TEST002,Sample 02,CSE,1,STUDENT,{day},11:05:00,11:33:00\n"
                )
            app = gui.LibraryRegisterApp()
            self.addCleanup(app._on_close)
            app._begin_sync(full=True)
            app._on_sync_success(None, "test", None, 0, 0, 1, ["Today failed"], {yesterday})
            app.open_visits()
            page = app.visits
            self.assertIsNone(app.last_synced)
            self.assertIn("not verified", page.summary.cget("text"))
            self.assertEqual(page.table.rows[-1][-1], "No tap-out")
            self.assertFalse(page.missing.winfo_manager())

            app._begin_sync(full=True)
            app._on_retry_success(0, 0, 2, [], {yesterday, today})
            page.refresh()
            self.assertIn("Last synced", page.summary.cget("text"))
            self.assertEqual(page.table.rows[-1][-1], "In library")

            page.tabs.set("History")
            page._show_day(yesterday)
            page.missing.invoke()
            self.assertEqual([row[1] for row in page.table.rows], ["TEST001"])
            self.assertEqual(len(page.export_rows), 2)
            page.search.insert(0, "TEST002")
            page._search_changed()
            self.assertEqual(page.table.rows, [])
            page.missing.invoke()
            self.assertEqual([row[1] for row in page.table.rows], ["TEST002"])
            page.missing.invoke()
            page._move(1)
            self.assertIsNone(page.missing_day)
            self.assertFalse(page.missing.winfo_manager())

            app._begin_sync(full=False)
            app._on_retry_success(0, 0, 1, ["All checked files failed"], set())
            self.assertIsNone(app.last_synced)
            self.assertIn(2, app._notices)
