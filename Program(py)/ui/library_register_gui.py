"""CustomTkinter frontend for the Library Register application.

Keep this file focused on widgets, callbacks, and user interaction.
Business logic and file/serial operations are imported from the backend module.
Run with: py library_register_gui.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path
from typing import Callable

import customtkinter as ctk
import serial
from serial.tools import list_ports

# The backend lives in ../back; make it importable regardless of the working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "back"))

from library_register_backend import (
    DEVICE_NAME,
    EXCEL_DIR,
    EXPECTED_PONG,
    RAW_DIR,
    RECORD_DIR,
    DeviceProtocol,
    build_statistics_report,
    convert_all_daily_csvs,
    parse_daily_filename,
    sync_remote_csvs,
)

# ---------------------------------------------------------------------------
# Design System Tokens (Light, Dark) — WCAG >= 4.5:1 text contrast
# ---------------------------------------------------------------------------
TOKENS: dict[str, tuple[str, str]] = {
    "bg_app": ("#F4F6F9", "#0F172A"),
    "bg_surface": ("#FFFFFF", "#1E293B"),
    "bg_subtle": ("#F8FAFC", "#162032"),
    "bg_input": ("#FFFFFF", "#0F172A"),
    "border": ("#CBD5E1", "#334155"),
    "border_focus": ("#1D4ED8", "#60A5FA"),
    "text_primary": ("#0F172A", "#F8FAFC"),
    "text_secondary": ("#475569", "#CBD5E1"),
    "text_muted": ("#64748B", "#94A3B8"),
    "primary": ("#1D4ED8", "#3B82F6"),
    "primary_hover": ("#1E40AF", "#2563EB"),
    "primary_text": ("#FFFFFF", "#FFFFFF"),
    "secondary_bg": ("#E2E8F0", "#334155"),
    "secondary_hover": ("#CBD5E1", "#475569"),
    "secondary_text": ("#0F172A", "#F8FAFC"),
    "success_bg": ("#DCFCE7", "#14532D"),
    "success_text": ("#166534", "#86EFAC"),
    "success_border": ("#86EFAC", "#22C55E"),
    "warning_bg": ("#FEF3C7", "#78350F"),
    "warning_text": ("#92400E", "#FDE68A"),
    "warning_border": ("#FCD34D", "#F59E0B"),
    "error_bg": ("#FEE2E2", "#7F1D1D"),
    "error_text": ("#991B1B", "#FCA5A5"),
    "error_border": ("#FCA5A5", "#EF4444"),
    "info_bg": ("#DBEAFE", "#1E3A8A"),
    "info_text": ("#1E40AF", "#BFDBFE"),
    "info_border": ("#93C5FD", "#3B82F6"),
}

WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def _ui_font_family() -> str:
    if sys.platform.startswith("win"):
        return "Segoe UI"
    if sys.platform == "darwin":
        return "SF Pro Display"
    return "DejaVu Sans"


def _mono_font_family() -> str:
    if sys.platform.startswith("win"):
        return "Consolas"
    if sys.platform == "darwin":
        return "Menlo"
    return "DejaVu Sans Mono"


def _open_directory(path: Path) -> None:
    """Open a local folder in the OS file manager without blocking."""
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("win"):
        os.startfile(str(target))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])


class ReportDialog(ctk.CTkToplevel):
    """Modal dialog for date-range selection and report filename validation."""

    def __init__(
        self,
        master: LibraryRegisterApp,
        start_default: str,
        end_default: str,
        on_submit: Callable[[date, date, Path], None],
    ) -> None:
        super().__init__(master)
        self.app = master
        self.on_submit = on_submit

        self.title("Create Date-Range Report")
        self.geometry("520x460")
        self.minsize(480, 440)
        self.resizable(False, False)
        self.configure(fg_color=TOKENS["bg_app"])

        # Modal behavior + keyboard accessibility
        self.transient(master)
        self.grab_set()
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self._handle_submit())

        font_family = _ui_font_family()
        self.font_title = ctk.CTkFont(family=font_family, size=17, weight="bold")
        self.font_label = ctk.CTkFont(family=font_family, size=13, weight="bold")
        self.font_body = ctk.CTkFont(family=font_family, size=13)
        self.font_helper = ctk.CTkFont(family=font_family, size=12)

        self._build_layout(start_default, end_default)
        self.after(50, self._focus_first_input)

    def _focus_first_input(self) -> None:
        self.lift()
        self.start_entry.focus_set()

    def _build_layout(self, start_default: str, end_default: str) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        card = ctk.CTkFrame(
            self,
            fg_color=TOKENS["bg_surface"],
            border_color=TOKENS["border"],
            border_width=1,
            corner_radius=12,
        )
        card.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")
        card.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            card,
            text="Create Statistics Record",
            font=self.font_title,
            text_color=TOKENS["text_primary"],
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, padx=20, pady=(20, 4), sticky="ew")

        ctk.CTkLabel(
            card,
            text="Choose the inclusive date range and output filename for the Excel report.",
            font=self.font_body,
            text_color=TOKENS["text_secondary"],
            anchor="w",
            wraplength=440,
            justify="left",
        ).grid(row=1, column=0, columnspan=2, padx=20, pady=(0, 16), sticky="ew")

        # Start date (visible label + helper)
        ctk.CTkLabel(
            card,
            text="Start Date",
            font=self.font_label,
            text_color=TOKENS["text_primary"],
            anchor="w",
        ).grid(row=2, column=0, padx=(20, 8), pady=(0, 4), sticky="w")

        ctk.CTkLabel(
            card,
            text="End Date",
            font=self.font_label,
            text_color=TOKENS["text_primary"],
            anchor="w",
        ).grid(row=2, column=1, padx=(8, 20), pady=(0, 4), sticky="w")

        self.start_var = ctk.StringVar(value=start_default)
        self.end_var = ctk.StringVar(value=end_default)
        self.name_var = ctk.StringVar(value=f"Library_Statistics_{start_default}_to_{end_default}")

        self.start_entry = ctk.CTkEntry(
            card,
            textvariable=self.start_var,
            height=40,
            font=self.font_body,
            fg_color=TOKENS["bg_input"],
            border_color=TOKENS["border"],
            text_color=TOKENS["text_primary"],
            placeholder_text="YYYY-MM-DD",
        )
        self.start_entry.grid(row=3, column=0, padx=(20, 8), pady=(0, 4), sticky="ew")

        self.end_entry = ctk.CTkEntry(
            card,
            textvariable=self.end_var,
            height=40,
            font=self.font_body,
            fg_color=TOKENS["bg_input"],
            border_color=TOKENS["border"],
            text_color=TOKENS["text_primary"],
            placeholder_text="YYYY-MM-DD",
        )
        self.end_entry.grid(row=3, column=1, padx=(8, 20), pady=(0, 4), sticky="ew")

        ctk.CTkLabel(
            card,
            text="Format: YYYY-MM-DD",
            font=self.font_helper,
            text_color=TOKENS["text_muted"],
            anchor="w",
        ).grid(row=4, column=0, columnspan=2, padx=20, pady=(0, 14), sticky="w")

        # Filename field
        ctk.CTkLabel(
            card,
            text="Report Filename",
            font=self.font_label,
            text_color=TOKENS["text_primary"],
            anchor="w",
        ).grid(row=5, column=0, columnspan=2, padx=20, pady=(0, 4), sticky="w")

        self.name_entry = ctk.CTkEntry(
            card,
            textvariable=self.name_var,
            height=40,
            font=self.font_body,
            fg_color=TOKENS["bg_input"],
            border_color=TOKENS["border"],
            text_color=TOKENS["text_primary"],
            placeholder_text="Library_Statistics_YYYY-MM-DD",
        )
        self.name_entry.grid(row=6, column=0, columnspan=2, padx=20, pady=(0, 4), sticky="ew")

        ctk.CTkLabel(
            card,
            text="Saved in the record folder. The .xlsx extension is added automatically.",
            font=self.font_helper,
            text_color=TOKENS["text_muted"],
            anchor="w",
        ).grid(row=7, column=0, columnspan=2, padx=20, pady=(0, 12), sticky="w")

        # Inline error banner (cleared on edit)
        self.error_label = ctk.CTkLabel(
            card,
            text="",
            font=self.font_helper,
            text_color=TOKENS["error_text"],
            anchor="w",
            wraplength=440,
            justify="left",
        )
        self.error_label.grid(row=8, column=0, columnspan=2, padx=20, pady=(0, 12), sticky="ew")

        # Clear inline errors as soon as user edits any field
        for var in (self.start_var, self.end_var, self.name_var):
            var.trace_add("write", lambda *_args: self._clear_error())

        # Action row (min 44px height, 8px+ gap)
        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.grid(row=9, column=0, columnspan=2, padx=20, pady=(4, 20), sticky="ew")
        btn_row.grid_columnconfigure(0, weight=1)

        ctk.CTkButton(
            btn_row,
            text="Cancel",
            height=44,
            width=110,
            font=self.font_label,
            fg_color=TOKENS["secondary_bg"],
            hover_color=TOKENS["secondary_hover"],
            text_color=TOKENS["secondary_text"],
            command=self.destroy,
        ).grid(row=0, column=1, padx=(0, 10))

        self.submit_btn = ctk.CTkButton(
            btn_row,
            text="Create Report",
            height=44,
            width=160,
            font=self.font_label,
            fg_color=TOKENS["primary"],
            hover_color=TOKENS["primary_hover"],
            text_color=TOKENS["primary_text"],
            command=self._handle_submit,
        )
        self.submit_btn.grid(row=0, column=2)

    def _clear_error(self) -> None:
        self.error_label.configure(text="")
        for entry in (self.start_entry, self.end_entry, self.name_entry):
            entry.configure(border_color=TOKENS["border"])

    def _show_error(self, message: str, *invalid_entries: ctk.CTkEntry) -> None:
        self.error_label.configure(text=message)
        for entry in invalid_entries:
            entry.configure(border_color=TOKENS["error_border"])
        if invalid_entries:
            invalid_entries[0].focus_set()

    def _handle_submit(self) -> None:
        start_raw = self.start_var.get().strip()
        end_raw = self.end_var.get().strip()
        raw_name = self.name_var.get().strip()

        try:
            start_date = date.fromisoformat(start_raw)
        except ValueError:
            self._show_error("Enter a valid Start Date in YYYY-MM-DD format.", self.start_entry)
            return

        try:
            end_date = date.fromisoformat(end_raw)
        except ValueError:
            self._show_error("Enter a valid End Date in YYYY-MM-DD format.", self.end_entry)
            return

        if start_date > end_date:
            self._show_error(
                "Start Date cannot be later than End Date.",
                self.start_entry,
                self.end_entry,
            )
            return

        if not raw_name:
            self._show_error("Enter a filename for the report.", self.name_entry)
            return

        if any(ch in raw_name for ch in '<>:/\\|?*"'):
            self._show_error(
                "Filename contains characters that Windows does not allow (< > : / \\ | ? * \").",
                self.name_entry,
            )
            return

        if raw_name in {".", ".."} or raw_name.endswith((" ", ".")):
            self._show_error(
                "Choose a valid filename without trailing spaces or periods.",
                self.name_entry,
            )
            return

        if raw_name.split(".", 1)[0].upper() in WINDOWS_RESERVED_NAMES:
            self._show_error(
                "That filename is reserved by Windows. Choose another name.",
                self.name_entry,
            )
            return

        if not raw_name.lower().endswith(".xlsx"):
            raw_name += ".xlsx"

        output_path = RECORD_DIR / raw_name
        if output_path.exists():
            self._show_error(
                "That filename already exists. Change the filename and try again.",
                self.name_entry,
            )
            return

        self.destroy()
        self.on_submit(start_date, end_date, output_path)


class LibraryRegisterApp(ctk.CTk):
    """Main CustomTkinter application window for the Library Register workflow."""

    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        self.title("Library Register System")
        self.geometry("940x680")
        self.minsize(820, 620)
        self.configure(fg_color=TOKENS["bg_app"])
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Application state
        self.connection: serial.Serial | None = None
        self.protocol_client: DeviceProtocol | None = None
        self.device_port: str | None = None
        self.synced = False
        self.converted = False
        self.current_step = 1
        self.is_busy = False

        # Typography
        ui_family = _ui_font_family()
        mono_family = _mono_font_family()
        self.font_header = ctk.CTkFont(family=ui_family, size=20, weight="bold")
        self.font_subtitle = ctk.CTkFont(family=ui_family, size=13)
        self.font_step_title = ctk.CTkFont(family=ui_family, size=16, weight="bold")
        self.font_section = ctk.CTkFont(family=ui_family, size=13, weight="bold")
        self.font_body = ctk.CTkFont(family=ui_family, size=13)
        self.font_helper = ctk.CTkFont(family=ui_family, size=12)
        self.font_mono = ctk.CTkFont(family=mono_family, size=12)

        self.step_buttons: dict[int, ctk.CTkButton] = {}
        self.pages: dict[int, ctk.CTkFrame] = {}
        self.action_buttons: list[ctk.CTkButton] = []

        self._build_ui()
        self.show_page(1)
        self.set_status(
            "Ready. Pair 'LibraryRegister-ESP32' in Windows Bluetooth settings, then click Search Device.",
            level="info",
        )

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_header()
        self._build_stepper()
        self._build_pages_container()
        self._build_status_bar()

    def _build_header(self) -> None:
        header = ctk.CTkFrame(
            self,
            fg_color=TOKENS["bg_surface"],
            border_color=TOKENS["border"],
            border_width=1,
            corner_radius=12,
        )
        header.grid(row=0, column=0, padx=20, pady=(18, 10), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        title_block = ctk.CTkFrame(header, fg_color="transparent")
        title_block.grid(row=0, column=0, padx=20, pady=14, sticky="w")

        ctk.CTkLabel(
            title_block,
            text="Library Register System",
            font=self.font_header,
            text_color=TOKENS["text_primary"],
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            title_block,
            text="ESP32 NFC check-in/out  |  Windows 11 report generator",
            font=self.font_subtitle,
            text_color=TOKENS["text_secondary"],
            anchor="w",
        ).grid(row=1, column=0, pady=(2, 0), sticky="w")

        controls = ctk.CTkFrame(header, fg_color="transparent")
        controls.grid(row=0, column=1, padx=20, pady=14, sticky="e")

        self.conn_badge = ctk.CTkLabel(
            controls,
            text="Disconnected",
            font=self.font_helper,
            fg_color=TOKENS["secondary_bg"],
            text_color=TOKENS["secondary_text"],
            corner_radius=8,
            padx=12,
            pady=6,
        )
        self.conn_badge.grid(row=0, column=0, padx=(0, 12))

        self.theme_switch = ctk.CTkSegmentedButton(
            controls,
            values=["System", "Light", "Dark"],
            font=self.font_helper,
            height=34,
            command=ctk.set_appearance_mode,
        )
        self.theme_switch.set("System")
        self.theme_switch.grid(row=0, column=1)

    def _build_stepper(self) -> None:
        stepper = ctk.CTkFrame(self, fg_color="transparent")
        stepper.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="ew")
        stepper.grid_columnconfigure((0, 1, 2), weight=1)

        steps = [
            (1, "1. Connect & Sync"),
            (2, "2. Convert to Excel"),
            (3, "3. Statistics Record"),
        ]
        for idx, (step_num, label) in enumerate(steps):
            pad_left = 0 if idx == 0 else 6
            pad_right = 0 if idx == 2 else 6
            btn = ctk.CTkButton(
                stepper,
                text=label,
                height=44,
                font=self.font_section,
                corner_radius=10,
                border_width=1,
                command=lambda n=step_num: self._on_step_clicked(n),
            )
            btn.grid(row=0, column=idx, padx=(pad_left, pad_right), sticky="ew")
            self.step_buttons[step_num] = btn

    def _build_pages_container(self) -> None:
        container = ctk.CTkFrame(
            self,
            fg_color=TOKENS["bg_surface"],
            border_color=TOKENS["border"],
            border_width=1,
            corner_radius=12,
        )
        container.grid(row=2, column=0, padx=20, pady=(0, 10), sticky="nsew")
        container.grid_columnconfigure(0, weight=1)
        container.grid_rowconfigure(0, weight=1)

        self.pages[1] = self._build_page_1(container)
        self.pages[2] = self._build_page_2(container)
        self.pages[3] = self._build_page_3(container)

    def _build_page_1(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            page,
            text="Step 1 — Connect to the Library Device",
            font=self.font_step_title,
            text_color=TOKENS["text_primary"],
            anchor="w",
        ).grid(row=0, column=0, padx=24, pady=(24, 6), sticky="w")

        ctk.CTkLabel(
            page,
            text=(
                "First-time setup: pair 'LibraryRegister-ESP32' in Windows Bluetooth settings. "
                "The app scans paired Bluetooth serial COM ports, verifies the ESP32 handshake, "
                "and automatically synchronizes daily CSV files."
            ),
            font=self.font_body,
            text_color=TOKENS["text_secondary"],
            anchor="w",
            justify="left",
            wraplength=760,
        ).grid(row=1, column=0, padx=24, pady=(0, 18), sticky="ew")

        info_box = self._build_path_card(
            page,
            title="Raw CSV Destination",
            path=RAW_DIR,
            note="Downloaded daily attendance CSVs are stored here.",
        )
        info_box.grid(row=2, column=0, padx=24, pady=(0, 22), sticky="ew")

        actions = ctk.CTkFrame(page, fg_color="transparent")
        actions.grid(row=3, column=0, padx=24, pady=(0, 24), sticky="w")

        search_btn = ctk.CTkButton(
            actions,
            text="Search Device & Sync",
            height=44,
            width=220,
            font=self.font_section,
            fg_color=TOKENS["primary"],
            hover_color=TOKENS["primary_hover"],
            text_color=TOKENS["primary_text"],
            command=self.search_and_sync,
        )
        search_btn.grid(row=0, column=0, padx=(0, 10))
        self.action_buttons.append(search_btn)

        return page

    def _build_page_2(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            page,
            text="Step 2 — Convert Daily CSVs to Excel",
            font=self.font_step_title,
            text_color=TOKENS["text_primary"],
            anchor="w",
        ).grid(row=0, column=0, padx=24, pady=(24, 6), sticky="w")

        ctk.CTkLabel(
            page,
            text=(
                "Missing older CSVs are downloaded while existing older files remain untouched. "
                "The latest three dates are checked and refreshed when their contents differ."
            ),
            font=self.font_body,
            text_color=TOKENS["text_secondary"],
            anchor="w",
            justify="left",
            wraplength=760,
        ).grid(row=1, column=0, padx=24, pady=(0, 16), sticky="ew")

        self._build_path_card(
            page,
            title="Raw CSV Folder",
            path=RAW_DIR,
        ).grid(row=2, column=0, padx=24, pady=(0, 10), sticky="ew")

        self._build_path_card(
            page,
            title="Daily Excel Output Folder",
            path=EXCEL_DIR,
        ).grid(row=3, column=0, padx=24, pady=(0, 20), sticky="ew")

        actions = ctk.CTkFrame(page, fg_color="transparent")
        actions.grid(row=4, column=0, padx=24, pady=(0, 24), sticky="w")

        convert_btn = ctk.CTkButton(
            actions,
            text="Convert to Excel (.xlsx)",
            height=44,
            width=220,
            font=self.font_section,
            fg_color=TOKENS["primary"],
            hover_color=TOKENS["primary_hover"],
            text_color=TOKENS["primary_text"],
            command=self.convert_files,
        )
        convert_btn.grid(row=0, column=0, padx=(0, 10))

        resync_btn = ctk.CTkButton(
            actions,
            text="Rescan / Sync Again",
            height=44,
            width=180,
            font=self.font_section,
            fg_color=TOKENS["secondary_bg"],
            hover_color=TOKENS["secondary_hover"],
            text_color=TOKENS["secondary_text"],
            command=self.retry_sync,
        )
        resync_btn.grid(row=0, column=1, padx=(0, 10))

        back_btn = ctk.CTkButton(
            actions,
            text="Back",
            height=44,
            width=100,
            font=self.font_section,
            fg_color=TOKENS["secondary_bg"],
            hover_color=TOKENS["secondary_hover"],
            text_color=TOKENS["secondary_text"],
            command=lambda: self.show_page(1),
        )
        back_btn.grid(row=0, column=2)

        self.action_buttons.extend([convert_btn, resync_btn, back_btn])
        return page

    def _build_page_3(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        page = ctk.CTkFrame(parent, fg_color="transparent")
        page.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            page,
            text="Step 3 — Create the Statistics Record",
            font=self.font_step_title,
            text_color=TOKENS["text_primary"],
            anchor="w",
        ).grid(row=0, column=0, padx=24, pady=(24, 6), sticky="w")

        ctk.CTkLabel(
            page,
            text=(
                "Generate a date-range report with department and FA/ST columns from the supplied "
                "library statistics sheet. Reports are saved directly in the record folder."
            ),
            font=self.font_body,
            text_color=TOKENS["text_secondary"],
            anchor="w",
            justify="left",
            wraplength=760,
        ).grid(row=1, column=0, padx=24, pady=(0, 18), sticky="ew")

        self._build_path_card(
            page,
            title="Report Output Folder",
            path=RECORD_DIR,
            note="Compiled Excel statistics workbooks are saved here.",
        ).grid(row=2, column=0, padx=24, pady=(0, 22), sticky="ew")

        actions = ctk.CTkFrame(page, fg_color="transparent")
        actions.grid(row=3, column=0, padx=24, pady=(0, 24), sticky="w")

        record_btn = ctk.CTkButton(
            actions,
            text="Create Statistics Record",
            height=44,
            width=220,
            font=self.font_section,
            fg_color=TOKENS["primary"],
            hover_color=TOKENS["primary_hover"],
            text_color=TOKENS["primary_text"],
            command=self.open_report_popup,
        )
        record_btn.grid(row=0, column=0, padx=(0, 10))

        back_btn = ctk.CTkButton(
            actions,
            text="Back to Device / Sync",
            height=44,
            width=190,
            font=self.font_section,
            fg_color=TOKENS["secondary_bg"],
            hover_color=TOKENS["secondary_hover"],
            text_color=TOKENS["secondary_text"],
            command=lambda: self.show_page(1),
        )
        back_btn.grid(row=0, column=1)

        self.action_buttons.extend([record_btn, back_btn])
        return page

    def _build_path_card(
        self,
        parent: ctk.CTkFrame,
        title: str,
        path: Path,
        note: str | None = None,
    ) -> ctk.CTkFrame:
        card = ctk.CTkFrame(
            parent,
            fg_color=TOKENS["bg_subtle"],
            border_color=TOKENS["border"],
            border_width=1,
            corner_radius=10,
        )
        card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card,
            text=title,
            font=self.font_section,
            text_color=TOKENS["text_primary"],
            anchor="w",
        ).grid(row=0, column=0, padx=14, pady=(10, 2), sticky="w")

        ctk.CTkLabel(
            card,
            text=str(path),
            font=self.font_mono,
            text_color=TOKENS["text_secondary"],
            anchor="w",
            wraplength=610,
            justify="left",
        ).grid(row=1, column=0, padx=14, pady=(0, 4 if note else 10), sticky="ew")

        if note:
            ctk.CTkLabel(
                card,
                text=note,
                font=self.font_helper,
                text_color=TOKENS["text_muted"],
                anchor="w",
            ).grid(row=2, column=0, padx=14, pady=(0, 10), sticky="w")

        ctk.CTkButton(
            card,
            text="Open Folder",
            height=36,
            width=110,
            font=self.font_helper,
            fg_color=TOKENS["secondary_bg"],
            hover_color=TOKENS["secondary_hover"],
            text_color=TOKENS["secondary_text"],
            command=lambda p=path: _open_directory(p),
        ).grid(row=0, column=1, rowspan=3 if note else 2, padx=14, pady=10, sticky="e")

        return card

    def _build_status_bar(self) -> None:
        status_card = ctk.CTkFrame(
            self,
            fg_color=TOKENS["bg_surface"],
            border_color=TOKENS["border"],
            border_width=1,
            corner_radius=12,
        )
        status_card.grid(row=3, column=0, padx=20, pady=(0, 18), sticky="ew")
        status_card.grid_columnconfigure(1, weight=1)

        self.status_badge = ctk.CTkLabel(
            status_card,
            text="INFO",
            font=self.font_helper,
            fg_color=TOKENS["info_bg"],
            text_color=TOKENS["info_text"],
            corner_radius=6,
            padx=10,
            pady=4,
            width=84,
        )
        self.status_badge.grid(row=0, column=0, padx=(16, 12), pady=(14, 6), sticky="nw")

        self.status_label = ctk.CTkLabel(
            status_card,
            text="",
            font=self.font_body,
            text_color=TOKENS["text_primary"],
            anchor="w",
            justify="left",
            wraplength=740,
        )
        self.status_label.grid(row=0, column=1, padx=(0, 16), pady=(12, 6), sticky="ew")

        self.progress_bar = ctk.CTkProgressBar(
            status_card,
            mode="indeterminate",
            height=6,
            progress_color=TOKENS["primary"],
        )
        self.progress_bar.grid(row=1, column=0, columnspan=2, padx=16, pady=(4, 14), sticky="ew")
        self.progress_bar.set(0)

    # ------------------------------------------------------------------
    # State & Navigation Helpers
    # ------------------------------------------------------------------
    def _set_busy(self, busy: bool) -> None:
        self.is_busy = busy
        state = "disabled" if busy else "normal"
        for btn in self.action_buttons:
            btn.configure(state=state)
        self._refresh_stepper_styles()
        if busy:
            self.progress_bar.start()
        else:
            self.progress_bar.stop()
            self.progress_bar.set(0)

    def set_status(self, message: str, level: str = "info") -> None:
        badge_map = {
            "info": ("INFO", TOKENS["info_bg"], TOKENS["info_text"]),
            "working": ("WORKING", TOKENS["info_bg"], TOKENS["info_text"]),
            "success": ("SUCCESS", TOKENS["success_bg"], TOKENS["success_text"]),
            "warning": ("WARNING", TOKENS["warning_bg"], TOKENS["warning_text"]),
            "error": ("ERROR", TOKENS["error_bg"], TOKENS["error_text"]),
        }
        label, bg, fg = badge_map.get(level, badge_map["info"])
        self.status_badge.configure(text=label, fg_color=bg, text_color=fg)
        self.status_label.configure(text=message)

    def _update_connection_badge(self) -> None:
        if self.connection is not None and self.connection.is_open and self.device_port:
            self.conn_badge.configure(
                text=f"Connected: {self.device_port}",
                fg_color=TOKENS["success_bg"],
                text_color=TOKENS["success_text"],
            )
        else:
            self.conn_badge.configure(
                text="Disconnected",
                fg_color=TOKENS["secondary_bg"],
                text_color=TOKENS["secondary_text"],
            )

    def _on_step_clicked(self, step_num: int) -> None:
        if self.is_busy:
            return
        if step_num == 2 and not self.synced:
            self.set_status("Connect to the ESP32 and sync CSV files before Step 2.", level="warning")
            return
        if step_num == 3 and not self.converted:
            self.set_status("Convert daily CSV files to Excel before Step 3.", level="warning")
            return
        self.show_page(step_num)

    def show_page(self, page_number: int) -> None:
        self.current_step = page_number
        for num, frame in self.pages.items():
            if num == page_number:
                frame.grid(row=0, column=0, sticky="nsew")
            else:
                frame.grid_forget()
        self._refresh_stepper_styles()

    def _refresh_stepper_styles(self) -> None:
        unlocked = {
            1: True,
            2: self.synced,
            3: self.converted,
        }
        completed = {
            1: self.synced,
            2: self.converted,
            3: False,
        }
        for step_num, btn in self.step_buttons.items():
            is_active = step_num == self.current_step
            is_done = completed[step_num]
            is_unlocked = unlocked[step_num] and not self.is_busy

            if is_active:
                btn.configure(
                    fg_color=TOKENS["primary"],
                    hover_color=TOKENS["primary_hover"],
                    text_color=TOKENS["primary_text"],
                    border_color=TOKENS["primary"],
                    state="normal" if not self.is_busy else "disabled",
                )
            elif is_done:
                btn.configure(
                    fg_color=TOKENS["success_bg"],
                    hover_color=TOKENS["success_bg"],
                    text_color=TOKENS["success_text"],
                    border_color=TOKENS["success_border"],
                    state="normal" if is_unlocked else "disabled",
                )
            else:
                btn.configure(
                    fg_color=TOKENS["bg_surface"],
                    hover_color=TOKENS["secondary_bg"],
                    text_color=TOKENS["text_secondary"] if is_unlocked else TOKENS["text_muted"],
                    border_color=TOKENS["border"],
                    state="normal" if is_unlocked else "disabled",
                )

    # ------------------------------------------------------------------
    # Serial & Backend Operations (Background Threaded)
    # ------------------------------------------------------------------
    def close_connection(self) -> None:
        if self.connection is not None:
            try:
                self.connection.close()
            except Exception:
                pass
        self.connection = None
        self.protocol_client = None
        self.device_port = None
        self._update_connection_badge()

    def _find_device(self) -> tuple[serial.Serial | None, str | None]:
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
        if self.is_busy:
            return
        self._set_busy(True)
        self.set_status("Searching paired Bluetooth serial ports...", level="working")
        self.close_connection()

        def worker() -> None:
            connection, port = self._find_device()
            if connection is None or port is None:
                self.after(0, self._on_device_not_found)
                return

            protocol = DeviceProtocol(connection)
            self.after(
                0,
                lambda: self.set_status(
                    f"Found {DEVICE_NAME} on {port}. Syncing daily CSV files...",
                    level="working",
                ),
            )
            try:
                downloaded, refreshed, unchanged, failed = sync_remote_csvs(protocol)
                self.after(
                    0,
                    lambda: self._on_sync_success(
                        connection, port, protocol, downloaded, refreshed, unchanged, failed
                    ),
                )
            except Exception as exc:
                self.after(0, lambda err=exc: self._on_sync_error(connection, port, protocol, err))

        threading.Thread(target=worker, daemon=True).start()

    def _on_device_not_found(self) -> None:
        self._set_busy(False)
        self.show_page(1)
        self.set_status(
            "Device not found. Pair 'LibraryRegister-ESP32' in Windows Settings -> "
            "Bluetooth & devices, then click Search Device & Sync again.",
            level="warning",
        )

    def _on_sync_success(
        self,
        connection: serial.Serial,
        port: str,
        protocol: DeviceProtocol,
        downloaded: int,
        refreshed: int,
        unchanged: int,
        failed: list[str],
    ) -> None:
        self.connection = connection
        self.device_port = port
        self.protocol_client = protocol
        self.synced = True
        self.converted = False
        self._update_connection_badge()
        self._set_busy(False)
        self.show_page(2)
        self.set_status(
            f"Connected on {port}. CSV sync successful: {downloaded} new, "
            f"{refreshed} refreshed (latest 3 checked), {unchanged} unchanged/skipped.\n"
            f"Saved in: {RAW_DIR}" + self._failure_note(failed),
            level="warning" if failed else "success",
        )

    def _on_sync_error(
        self,
        connection: serial.Serial,
        port: str,
        protocol: DeviceProtocol,
        exc: Exception,
    ) -> None:
        self.connection = connection
        self.device_port = port
        self.protocol_client = protocol
        self._update_connection_badge()
        self._set_busy(False)
        self.show_page(1)
        self.set_status(
            f"Device found on {port}, but CSV sync failed: {exc}\nClick Search Device & Sync to retry.",
            level="error",
        )

    def retry_sync(self) -> None:
        if self.is_busy:
            return
        if self.protocol_client is None or self.connection is None or not self.connection.is_open:
            self.search_and_sync()
            return

        self._set_busy(True)
        self.set_status("Syncing CSV files from the connected ESP32...", level="working")
        protocol = self.protocol_client

        def worker() -> None:
            try:
                downloaded, refreshed, unchanged, failed = sync_remote_csvs(protocol)
                self.after(0, lambda: self._on_retry_success(downloaded, refreshed, unchanged, failed))
            except Exception as exc:
                self.after(0, lambda err=exc: self._on_retry_error(err))

        threading.Thread(target=worker, daemon=True).start()

    def _on_retry_success(
        self, downloaded: int, refreshed: int, unchanged: int, failed: list[str]
    ) -> None:
        self.synced = True
        self.converted = False
        self._set_busy(False)
        self._refresh_stepper_styles()
        self.set_status(
            f"CSV sync successful: {downloaded} new, {refreshed} refreshed, "
            f"{unchanged} unchanged/skipped.\nSaved in: {RAW_DIR}" + self._failure_note(failed),
            level="warning" if failed else "success",
        )

    @staticmethod
    def _failure_note(failed: list[str]) -> str:
        if not failed:
            return ""
        return f"\nSkipped {len(failed)} bad file(s): " + "; ".join(failed)

    def _on_retry_error(self, exc: Exception) -> None:
        self._set_busy(False)
        self.set_status(f"CSV sync failed: {exc}", level="error")

    def convert_files(self) -> None:
        if self.is_busy:
            return
        if not self.synced:
            self.set_status("Please connect to the ESP32 and sync the CSV files first.", level="warning")
            return

        self._set_busy(True)
        self.set_status("Converting CSV files to Excel workbooks...", level="working")

        def worker() -> None:
            try:
                created, refreshed, skipped, failed = convert_all_daily_csvs()
                self.after(
                    0,
                    lambda: self._on_convert_success(created, refreshed, len(skipped), failed),
                )
            except Exception as exc:
                self.after(0, lambda err=exc: self._on_convert_error(err))

        threading.Thread(target=worker, daemon=True).start()

    def _on_convert_success(
        self, created: int, refreshed: int, skipped_count: int, failed: list[str]
    ) -> None:
        if failed and not (created or refreshed or skipped_count):
            self._on_convert_error(RuntimeError("; ".join(failed)))
            return
        self.converted = True
        self._set_busy(False)
        self.show_page(3)
        self.set_status(
            f"Excel conversion successful. Created: {created}; refreshed (latest 3): {refreshed}; "
            f"older existing workbooks kept: {skipped_count}.\nSaved in: {EXCEL_DIR}"
            + self._failure_note(failed),
            level="warning" if failed else "success",
        )

    def _on_convert_error(self, exc: Exception) -> None:
        self.converted = False
        self._set_busy(False)
        self._refresh_stepper_styles()
        self.set_status(f"Excel conversion FAILED: {exc}", level="error")

    def open_report_popup(self) -> None:
        if self.is_busy:
            return
        if not self.converted:
            self.set_status("Convert the daily CSV files successfully before creating a report.", level="warning")
            return

        dates = sorted(
            day
            for path in RAW_DIR.glob("*.csv")
            if (day := parse_daily_filename(path.name)) is not None
        )
        start_value = dates[0].isoformat() if dates else date.today().isoformat()
        end_value = dates[-1].isoformat() if dates else date.today().isoformat()
        ReportDialog(self, start_value, end_value, self._create_report)

    def _create_report(self, start_date: date, end_date: date, output_path: Path) -> None:
        self._set_busy(True)
        self.set_status("Creating statistics report...", level="working")

        def worker() -> None:
            try:
                visits, unmapped, missing = build_statistics_report(start_date, end_date, output_path)
                self.after(0, lambda: self._on_report_success(output_path, visits, unmapped, missing))
            except Exception as exc:
                self.after(0, lambda err=exc: self._on_report_error(err))

        threading.Thread(target=worker, daemon=True).start()

    def _on_report_success(
        self,
        output_path: Path,
        visits: int,
        unmapped: int,
        missing: list[str],
    ) -> None:
        self._set_busy(False)
        details = f"Report created: {output_path}\nVisits counted: {visits}; unmapped rows: {unmapped}."
        if missing:
            details += f"\nMissing daily source CSVs: {', '.join(missing)}"
        self.set_status(details, level="success")

    def _on_report_error(self, exc: Exception) -> None:
        self._set_busy(False)
        self.set_status(f"Report creation FAILED: {exc}", level="error")

    def _on_close(self) -> None:
        self.close_connection()
        self.destroy()


def main() -> None:
    app = LibraryRegisterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
