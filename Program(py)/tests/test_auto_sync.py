"""Exercise the real Tk timer and worker against a simulated reader."""
import os
import subprocess
import sys
import time
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ui"))


@unittest.skipUnless(sys.platform != "linux" or os.environ.get("DISPLAY"), "needs a desktop display")
class AutoSyncTests(unittest.TestCase):
    def test_empty_reader_then_visits_then_disconnect(self):
        self.run_scenario("empty_reader")

    def test_no_overlap_or_full_resync(self):
        self.run_scenario("slow_reader")

    def test_manual_sync_calibrates_empty_reader(self):
        self.run_scenario("calibrate_empty")

    def run_scenario(self, scenario):
        # CustomTkinter caches images bound to one Tcl interpreter per process.
        subprocess.run([sys.executable, __file__, scenario], check=True, timeout=20)


class ReaderScenario(unittest.TestCase):
    def setUp(self):
        import library_register_gui as gui
        import library_register_backend as backend

        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raw = Path(temp.name)
        for module in (gui, backend):
            folders = patch.object(module, "RAW_DIR", self.raw)
            folders.start()
            self.addCleanup(folders.stop)
        self.app = gui.LibraryRegisterApp()
        self.addCleanup(self.app._on_close)
        self.app._finish_launch()
        self.reader = Mock()
        self.connection = Mock(is_open=True)
        self.today = date.today()
        self.name = self.today.strftime("%d_%m_%Y.csv")
        self.data = (",".join(backend.CSV_FIELDS) + "\n"
                     f"TEST001,Sample 01,CSE,1,STUDENT,{self.today},11:00:00,\n").encode()
        self.reader.list_files.return_value = [(self.name, len(self.data))]
        self.reader.download_file.return_value = self.data

    def tick(self):
        self.assertIsNotNone(self.app._sync_timer)
        self.app.after_cancel(self.app._sync_timer)
        self.app._auto_sync()

    def wait(self):
        end = time.monotonic() + 4
        while self.app.is_busy and time.monotonic() < end:
            self.app.update()
            time.sleep(.01)
        self.assertFalse(self.app.is_busy)

    def calibrate_empty(self):
        from datetime import datetime
        import library_register_backend as backend

        def reply(*_):
            request = self.connection.write.call_args.args[0]
            if request == b"LIST\n":
                return b"END\n"
            if request.startswith(b"CLOCK SYNC|"):
                return b"RTC|SET|OK\n"
            self.assertEqual(request, b"CLOCK READ\n")
            stamp = b"STOPPED" if self.connection.write.call_count == 2 else (
                datetime.now().strftime("%Y-%m-%d %H:%M:%S").encode())
            return backend._CLOCK_PREFIX + stamp + b"\n"

        self.connection.readline.side_effect = reply
        with patch.object(self.app, "_find_device", return_value=(self.connection, "COM6")):
            self.app.search_and_sync()
            self.wait()
        self.assertIn("verified", self.app.status_label.cget("text"))
        self.assertIsNotNone(self.app._sync_timer)
        self.tick()
        self.wait()
        writes = [c.args[0] for c in self.connection.write.call_args_list]
        self.assertEqual(sum(w.startswith(b"CLOCK SYNC|") for w in writes), 1)
        self.assertEqual(writes[-2:], [b"LIST\n", b"CLOCK READ\n"])

    def empty_reader(self):
        from library_register_backend import NoVisitFiles
        app = self.app
        self.assertIsNone(app._sync_timer)
        app._begin_sync(full=True)
        app._on_sync_error(self.connection, "test", self.reader, NoVisitFiles())
        app.open_visits()
        app.visits.search.insert(0, "TEST001")
        self.tick()
        self.wait()
        self.assertEqual(app.current_step, app.VISITS)
        self.assertEqual(app.visits.search.get(), "TEST001")
        self.assertEqual(app.visits.table.rows[0][-1], "In library")
        self.assertTrue(app.full_sync)
        self.assertIsNotNone(app.last_synced)
        self.assertNotIn(1, app._notices)
        app.converted = True
        self.tick()
        self.wait()
        self.assertTrue(app.converted)
        checkout = self.data[:-1] + b"11:42:00\n"
        self.reader.list_files.return_value = [(self.name, len(checkout))]
        self.reader.download_file.return_value = checkout
        self.tick()
        self.wait()
        self.assertFalse(app.converted)
        self.assertEqual((self.raw / self.name).read_bytes(), checkout)
        self.reader.list_files.side_effect = TimeoutError()
        self.tick()
        self.wait()
        self.assertIsNone(app._sync_timer)
        self.assertIsNone(app.last_synced)
        self.assertNotEqual(app.visits.table.rows[0][-1], "In library")
        self.connection.close.assert_called_once()
        self.assertEqual((self.raw / self.name).read_bytes(), checkout)

    def slow_reader(self):
        import library_register_gui as gui
        app = self.app
        app._begin_sync(full=True)
        app._on_sync_success(self.connection, "test", self.reader, 1, 0, 0, [], {self.today})
        for field in ("is_busy", "settings_sheet", "report_sheet", "day_sheet", "class_sheet"):
            with patch.object(app, field, True):
                self.tick()
        self.reader.list_files.assert_not_called()
        release = Event()
        with patch.object(gui, "sync_remote_csvs") as sync:
            def slow(protocol, *, full, verified):
                release.wait(3)
                return 0, 0, 0, ["bad file"]
            sync.side_effect = slow
            try:
                self.tick()
                self.assertTrue(app.is_busy)
                self.tick()
                app.search_and_sync(full=True)
                app.retry_sync()
                app.convert_files()
                app.open_report_popup()
                app.open_settings()
                self.assertIsNone(app.settings_sheet)
                self.assertIsNone(app.report_sheet)
            finally:
                release.set()
            self.wait()
            sync.assert_called_once_with(self.reader, full=False, verified=set())
        self.assertIsNone(app.last_synced)
        self.assertEqual(app.status_level, "warning")
        app.close_connection()
        self.assertIsNone(app._sync_timer)


if __name__ == "__main__":
    ReaderScenario(sys.argv[1]).debug()
