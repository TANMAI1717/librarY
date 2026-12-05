"""Dear PyGui frontend for the Library Register application.

Keep this file focused on widgets, callbacks, and user interaction.
Business logic and file/serial operations are imported from the backend module.
Run with: py library_register_gui.py
"""

from __future__ import annotations

import sys
import time
from datetime import date
from pathlib import Path

import dearpygui.dearpygui as dpg
import serial
from serial.tools import list_ports

# The backend lives in ../back; make it importable regardless of the working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "back"))

from library_register_backend import (
    DEVICE_NAME,
    EXPECTED_PONG,
    RAW_DIR,
    EXCEL_DIR,
    RECORD_DIR,
    DeviceProtocol,
    sync_remote_csvs,
    convert_all_daily_csvs,
    parse_daily_filename,
    build_statistics_report,
)

# TEST MODE: skips the Bluetooth screen and opens Step 2 directly.
# Put your test CSV files in RAW_DIR (shown on the Step 2 screen), then click
# "Convert to Excel". Set to False to use the real ESP32.
TEST_MODE = True


class LibraryRegisterApp:
    def __init__(self) -> None:
        self.connection: serial.Serial | None = None
        self.protocol: DeviceProtocol | None = None
        self.device_port: str | None = None
        self.converted = False
        self.synced = False

    def set_status(self, message: str) -> None:
        dpg.set_value("status_text", message)

    @staticmethod
    def failure_note(failed: list[str]) -> str:
        if not failed:
            return ""
        return f"\nSkipped {len(failed)} bad file(s): " + "; ".join(failed)

    def show_page(self, page_number: int) -> None:
        for number in (1, 2, 3):
            dpg.configure_item(f"page_{number}", show=(number == page_number))

    def close_connection(self) -> None:
        if self.connection is not None:
            try:
                self.connection.close()
            except Exception:
                pass
        self.connection = None
        self.protocol = None
        self.device_port = None

    def find_device(self) -> tuple[serial.Serial | None, str | None]:
        ports = list(list_ports.comports())
        if not ports:
            return None, None
        for info in ports:
            candidate = None
            try:
                candidate = serial.Serial(
                    port=info.device,
                    baudrate=115200,
                    timeout=0.65,
                    write_timeout=1.0,
                )
                time.sleep(0.15)
                candidate.reset_input_buffer()
                candidate.write(b"PING\n")
                candidate.flush()
                deadline = time.monotonic() + 2.5
                while time.monotonic() < deadline:
                    response = candidate.readline().decode("utf-8", errors="replace").strip()
                    if response == EXPECTED_PONG:
                        candidate.timeout = 2.0
                        return candidate, info.device
                candidate.close()
            except (serial.SerialException, OSError):
                if candidate is not None and candidate.is_open:
                    candidate.close()
        return None, None

    def search_and_sync(self) -> None:
        self.set_status("Searching paired Bluetooth serial ports...")
        self.close_connection()
        connection, port = self.find_device()
        if connection is None:
            self.set_status(
                "Device not found. Pair 'LibraryRegister-ESP32' in Windows Settings → "
                "Bluetooth & devices, then click Search Device again."
            )
            self.show_page(1)
            return

        self.connection = connection
        self.device_port = port
        self.protocol = DeviceProtocol(connection)
        self.set_status(f"Found {DEVICE_NAME} on {port}. Syncing daily CSV files...")
        try:
            downloaded, refreshed, unchanged, failed = sync_remote_csvs(self.protocol)
            self.synced = True
            self.converted = False
            self.set_status(
                f"Connected on {port}. CSV sync successful: {downloaded} new, "
                f"{refreshed} refreshed (latest 3 checked), {unchanged} unchanged/skipped.\n"
                f"Saved in: {RAW_DIR}" + self.failure_note(failed)
            )
            self.show_page(2)
        except Exception as exc:
            self.set_status(f"Device found on {port}, but CSV sync failed: {exc}\nClick Rescan / Sync to retry.")
            self.show_page(1)

    def local_csv_status(self) -> None:
        files = [p for p in RAW_DIR.glob("*.csv") if parse_daily_filename(p.name)]
        if files:
            self.set_status(f"TEST MODE: found {len(files)} daily CSV file(s) in:\n{RAW_DIR}")
        else:
            self.set_status(
                "TEST MODE: no valid CSV files found (names must look like 02_11_2026.csv).\n"
                f"Copy them into: {RAW_DIR}\nthen click Rescan / Sync Again."
            )

    def retry_sync(self) -> None:
        if TEST_MODE:
            self.local_csv_status()
            return
        if self.protocol is None or self.connection is None or not self.connection.is_open:
            self.search_and_sync()
            return
        self.set_status("Syncing CSV files from the connected ESP32...")
        try:
            downloaded, refreshed, unchanged, failed = sync_remote_csvs(self.protocol)
            self.synced = True
            self.converted = False
            self.set_status(
                f"CSV sync successful: {downloaded} new, {refreshed} refreshed, "
                f"{unchanged} unchanged/skipped.\nSaved in: {RAW_DIR}" + self.failure_note(failed)
            )
        except Exception as exc:
            self.set_status(f"CSV sync failed: {exc}")

    def convert_files(self) -> None:
        if not self.synced:
            self.set_status("Please connect to the ESP32 and sync the CSV files first.")
            return
        self.set_status("Converting CSV files to Excel workbooks...")
        try:
            created, refreshed, skipped, failed = convert_all_daily_csvs()
            if failed and not (created or refreshed or skipped):
                raise RuntimeError("; ".join(failed))
            self.converted = True
            self.show_page(3)
            self.set_status(
                f"Excel conversion successful. Created: {created}; refreshed (latest 3): {refreshed}; "
                f"older existing workbooks kept: {len(skipped)}.\nSaved in: {EXCEL_DIR}"
                + self.failure_note(failed)
            )
        except Exception as exc:
            self.converted = False
            self.set_status(f"Excel conversion FAILED: {exc}")

    def open_report_popup(self) -> None:
        if not self.converted:
            self.set_status("Convert the daily CSV files successfully before creating a report.")
            return
        dates = sorted(
            day for path in RAW_DIR.glob("*.csv")
            if (day := parse_daily_filename(path.name)) is not None
        )
        start_value = dates[0].isoformat() if dates else date.today().isoformat()
        end_value = dates[-1].isoformat() if dates else date.today().isoformat()
        dpg.set_value("report_start", start_value)
        dpg.set_value("report_end", end_value)
        dpg.set_value("report_name", f"Library_Statistics_{start_value}_to_{end_value}")
        dpg.set_value("popup_status", "Enter dates as YYYY-MM-DD and choose a new filename.")
        dpg.configure_item("report_popup", show=True)

    def create_report(self) -> None:
        try:
            start_date = date.fromisoformat(dpg.get_value("report_start").strip())
            end_date = date.fromisoformat(dpg.get_value("report_end").strip())
            if start_date > end_date:
                raise ValueError("Start date cannot be later than end date.")
            raw_name = dpg.get_value("report_name").strip()
            if not raw_name:
                raise ValueError("Enter a filename for the report.")
            if any(character in raw_name for character in '<>:/\\|?*"'):
                raise ValueError("Filename contains characters that Windows does not allow.")
            if raw_name in {".", ".."} or raw_name.endswith((" ", ".")):
                raise ValueError("Choose a valid filename (no trailing spaces or periods).")
            windows_reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
            if raw_name.split(".", 1)[0].upper() in windows_reserved:
                raise ValueError("That filename is reserved by Windows. Choose another name.")
            if not raw_name.lower().endswith(".xlsx"):
                raw_name += ".xlsx"
            output_path = RECORD_DIR / raw_name
            if output_path.exists():
                dpg.set_value("popup_status", "That filename already exists. Change the filename and try again.")
                return

            dpg.set_value("popup_status", "Creating report...")
            visits, unmapped, missing = build_statistics_report(start_date, end_date, output_path)
            details = f"Report created: {output_path}\nVisits counted: {visits}; unmapped rows: {unmapped}."
            if missing:
                details += f"\nMissing daily source CSVs: {', '.join(missing)}"
            self.set_status(details)
            dpg.configure_item("report_popup", show=False)
        except Exception as exc:
            dpg.set_value("popup_status", f"Report creation FAILED: {exc}")

    def build_ui(self) -> None:
        with dpg.window(
            label="Library Register System",
            tag="main_window",
            width=900,
            height=640,
            no_close=True,
            no_collapse=True,
        ):
            dpg.add_text("LIBRARY REGISTER", color=(38, 100, 150))
            dpg.add_text("ESP32 NFC check-in/out  |  Windows 11 report generator")
            dpg.add_separator()

            with dpg.group(tag="page_1", show=True):
                dpg.add_text("STEP 1 — CONNECT TO THE LIBRARY DEVICE")
                dpg.add_text(
                    "First-time setup: pair LibraryRegister-ESP32 in Windows Bluetooth settings. "
                    "The app searches paired Bluetooth serial COM ports and verifies the ESP32 handshake."
                , wrap=820)
                dpg.add_button(label="Search Device", width=220, height=42, callback=lambda *_args: self.search_and_sync())
                dpg.add_spacer(height=8)
                dpg.add_text("If found, the app automatically synchronizes the daily CSV files.")

            with dpg.group(tag="page_2", show=False):
                dpg.add_text("STEP 2 — DAILY CSV TO EXCEL")
                dpg.add_text(f"Raw CSV folder: {RAW_DIR}", wrap=820)
                dpg.add_text(
                    "Missing older CSVs are downloaded. Existing older files are left alone. "
                    "The latest three dates are checked and refreshed when their contents differ."
                , wrap=820)
                dpg.add_button(label="Rescan / Sync Again", width=220, callback=lambda *_args: self.retry_sync())
                dpg.add_button(label="Convert to Excel (.xlsx)", width=220, height=42, callback=lambda *_args: self.convert_files())
                dpg.add_text(f"Daily Excel folder: {EXCEL_DIR}", wrap=820)

            with dpg.group(tag="page_3", show=False):
                dpg.add_text("STEP 3 — CREATE THE STATISTICS RECORD")
                dpg.add_text(
                    "Create a date-range report with the department and FA/ST columns from the supplied "
                    "library statistics sheet. The output is saved in the record folder."
                , wrap=820)
                dpg.add_button(label="Record", width=220, height=42, callback=lambda *_args: self.open_report_popup())
                dpg.add_text(f"Report folder: {RECORD_DIR}", wrap=820)
                dpg.add_button(label="Back to Device / Sync", width=220, callback=lambda *_args: self.show_page(1))

            dpg.add_separator()
            dpg.add_text("STATUS", color=(38, 100, 150))
            dpg.add_text("Ready. Pair the ESP32 in Windows Bluetooth settings, then search.", tag="status_text", wrap=840)

        with dpg.window(
            label="Create date-range report",
            tag="report_popup",
            modal=True,
            show=False,
            width=480,
            height=330,
            no_resize=True,
        ):
            dpg.add_text("Choose the date range to include in this report.")
            dpg.add_input_text(label="Start date (YYYY-MM-DD)", tag="report_start", width=260)
            dpg.add_input_text(label="End date (YYYY-MM-DD)", tag="report_end", width=260)
            dpg.add_input_text(label="New filename", tag="report_name", width=390)
            dpg.add_text("The .xlsx extension is added automatically.")
            dpg.add_text("", tag="popup_status", wrap=430)
            with dpg.group(horizontal=True):
                dpg.add_button(label="Create report", width=140, callback=lambda *_args: self.create_report())
                dpg.add_button(label="Cancel", width=100, callback=lambda *_args: dpg.configure_item("report_popup", show=False))

    def run(self) -> None:
        dpg.create_context()
        self.build_ui()
        dpg.create_viewport(title="Library Register System", width=940, height=700, min_width=780, min_height=580)
        dpg.setup_dearpygui()
        dpg.set_primary_window("main_window", True)
        dpg.show_viewport()
        if TEST_MODE:
            self.synced = True
            self.show_page(2)
            self.local_csv_status()
        try:
            dpg.start_dearpygui()
        finally:
            self.close_connection()
            dpg.destroy_context()


def main() -> None:
    app = LibraryRegisterApp()
    app.run()


if __name__ == "__main__":
    main()
