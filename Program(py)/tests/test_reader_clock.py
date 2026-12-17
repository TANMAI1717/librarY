"""USB calibration against a simulated serial link. No hardware or sleep needed."""
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "back"))
import library_register_backend as backend


class ClockTests(unittest.TestCase):
    def setUp(self):
        self.port = MagicMock()
        self.port.__enter__.return_value = self.port
        self.target = datetime(2028, 2, 29, 23, 59, 59)
        self.now = self.target - timedelta(milliseconds=500)
        serial = patch.object(backend.serial, "Serial", return_value=self.port)
        clock = patch.object(backend, "datetime", wraps=datetime)
        wait = patch.object(backend.time, "sleep", side_effect=self.advance)
        for item in (serial, wait, clock):
            self.addCleanup(item.stop)
        serial.start()
        wait.start()
        clock.start().now.side_effect = lambda: self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)

    def run_link(self, *lines):
        self.port.readline.side_effect = [line + b"\r\n" for line in lines]
        try:
            return backend.calibrate_reader_clock("COM6")
        finally:
            self.port.__exit__.assert_called_once()

    def test_stopped_clock_and_midnight(self):
        result = self.run_link(
            b"boot", backend._CLOCK_PREFIX + b"STOPPED", b"RTC|SET|OK",
            b"RTC local time: 2028-02-29 23:59:59",
            backend._CLOCK_PREFIX + b"2028-02-29 23:59:59",
            backend._CLOCK_PREFIX + b"2028-03-01 00:00:00")
        self.assertEqual(result, datetime(2028, 3, 1))
        self.assertEqual([c.args[0] for c in self.port.write.call_args_list],
                         [b"CLOCK READ\n", b"TIME|2028-02-29 23:59:59\n",
                          b"CLOCK READ\n", b"CLOCK READ\n"])

    def test_missing_clock_never_sets_time(self):
        with self.assertRaisesRegex(RuntimeError, "DS3231"):
            self.run_link(backend._CLOCK_PREFIX + b"NO_DEVICE")
        self.port.write.assert_called_once_with(b"CLOCK READ\n")

    def test_old_firmware_times_out_without_write(self):
        with patch.object(backend.time, "monotonic", side_effect=[0, 0, 2, 7]):
            with self.assertRaises(TimeoutError):
                self.run_link()
        self.port.write.assert_called_once_with(b"CLOCK READ\n")

    def test_failed_adjustment(self):
        with self.assertRaisesRegex(RuntimeError, "write failed"):
            self.run_link(backend._CLOCK_PREFIX + b"INVALID", b"RTC|SET|FAILED")

    def test_frozen_or_inaccurate_clock(self):
        for last, message in [(b"2028-02-29 23:59:59", "advance"),
                              (b"2028-03-01 00:00:04", "differs")]:
            with self.subTest(last=last):
                self.now = self.target - timedelta(milliseconds=500)
                self.port.reset_mock()
                with self.assertRaisesRegex(RuntimeError, message):
                    self.run_link(backend._CLOCK_PREFIX + b"2027-01-01 00:00:00",
                                  b"RTC|SET|OK", backend._CLOCK_PREFIX + b"2028-02-29 23:59:59",
                                  backend._CLOCK_PREFIX + last)

    def wireless(self, *lines):
        self.port.readline.side_effect = [line + b"\r\n" for line in lines]
        reader = backend.DeviceProtocol(self.port)
        reader.sync_clock()
        return reader

    def test_bluetooth_in_sync_read_only(self):
        reader = self.wireless(backend._CLOCK_PREFIX + b"2028-02-29 23:59:57")
        self.assertFalse(reader.clock_updated)
        self.assertFalse(reader.clock_warning)
        self.port.write.assert_called_once_with(b"CLOCK READ\n")

    def test_bluetooth_stopped_before_first_visit(self):
        self.port.readline.side_effect = [
            b"END\r\n", backend._CLOCK_PREFIX + b"STOPPED\r\n",
            b"RTC|SET|OK\r\n", backend._CLOCK_PREFIX + b"2028-03-01 00:00:00\r\n"]
        reader = backend.DeviceProtocol(self.port)
        with self.assertRaises(backend.NoVisitFiles):
            backend.sync_remote_csvs(reader)
        self.assertTrue(reader.clock_updated)
        self.assertEqual([c.args[0] for c in self.port.write.call_args_list],
                         [b"LIST\n", b"CLOCK READ\n", b"CLOCK SYNC|2028-02-29 23:59:59\n",
                          b"CLOCK READ\n"])

    def test_correct_drift(self):
        reader = self.wireless(backend._CLOCK_PREFIX + b"2028-02-29 23:59:20",
                               b"RTC|SET|OK", backend._CLOCK_PREFIX + b"2028-03-01 00:00:00")
        self.assertTrue(reader.clock_updated)
        self.assertFalse(reader.clock_warning)

    def test_legacy_reader_only_probed_once(self):
        reader = self.wireless(b"ERROR|UNKNOWN_COMMAND")
        reader.sync_clock()
        self.port.write.assert_called_once_with(b"CLOCK READ\n")
        self.assertFalse(reader.clock_warning)

    def test_skip_large_or_cross_date_changes(self):
        for stamp in (b"2028-02-29 23:40:00", b"2028-03-01 00:00:10", b"NO_DEVICE"):
            self.port.reset_mock()
            reader = self.wireless(backend._CLOCK_PREFIX + stamp)
            self.assertTrue(reader.clock_warning)
            self.port.write.assert_called_once_with(b"CLOCK READ\n")

    def test_slow_link(self):
        with patch.object(backend.time, "monotonic", side_effect=[0, 0, 0, 0, .7]):
            reader = self.wireless(backend._CLOCK_PREFIX + b"STOPPED")
        self.assertIn("delayed", reader.clock_warning)
        self.port.write.assert_called_once_with(b"CLOCK READ\n")

    def test_failed_verification_does_not_report_success(self):
        reader = self.wireless(backend._CLOCK_PREFIX + b"STOPPED", b"RTC|SET|OK",
                               backend._CLOCK_PREFIX + b"2028-02-29 23:59:59")
        self.assertFalse(reader.clock_updated)
        self.assertIn("verify", reader.clock_warning)
