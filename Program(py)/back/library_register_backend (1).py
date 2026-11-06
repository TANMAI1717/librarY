"""Backend for the Library Register application.

Contains Bluetooth/serial communication, CSV synchronisation, Excel conversion,
and department-wise report generation. No GUI code belongs in this module.
"""

from __future__ import annotations

import csv
import re
import time
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import serial
from serial.tools import list_ports
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

DEVICE_NAME = "LibraryRegister-ESP32"
EXPECTED_PONG = f"PONG|{DEVICE_NAME}|1"

# ---------------------------------------------------------------------------
# Folders and report layout
# ---------------------------------------------------------------------------
BASE_DIR = Path.home() / "Documents" / "LibraryRegisterData"
RAW_DIR = BASE_DIR / "raw_csv_files"
EXCEL_DIR = BASE_DIR / "excel_sheet"
RECORD_DIR = BASE_DIR / "record"
for _folder in (RAW_DIR, EXCEL_DIR, RECORD_DIR):
    _folder.mkdir(parents=True, exist_ok=True)

# The eight columns written by the ESP32 firmware. Extra columns (for example an
# optional borrower id or book number) are ignored; header case and extra spaces
# are tolerated. CSV validation, Excel conversion and report generation all use
# this single list.
CSV_FIELDS = [
    "roll no/usn no", "name", "department", "year", "visitor_type",
    "date", "in_time", "out_time",
]
ROLL_FIELD = CSV_FIELDS[0]

# Report columns, in order. Every programme has FA (faculty) and ST (student)
# columns. NON TEACH has a single NT column. TOTAL is the FA/ST sum of the
# engineering departments only (MCA/BCA/BBA/MBA are shown separately).
REPORT_GROUPS: list[tuple[str, tuple[str, ...]]] = [
    ("CS&E", ("FA", "ST")),
    ("CV", ("FA", "ST")),
    ("EC&E", ("FA", "ST")),
    ("EEE", ("FA", "ST")),
    ("ME", ("FA", "ST")),
    ("AIML", ("FA", "ST")),
    ("CSDS", ("FA", "ST")),
    ("CSBS", ("FA", "ST")),
    ("VLS", ("FA", "ST")),
    ("NON TEACH", ("NT",)),
    ("TOTAL", ("FA", "ST")),
    ("MCA", ("FA", "ST")),
    ("BCA", ("FA", "ST")),
    ("BBA", ("FA", "ST")),
    ("MBA", ("FA", "ST")),
]
NOT_IN_TOTAL = {"MCA", "BCA", "BBA", "MBA", "NON TEACH"}


def _compact(value: str) -> str:
    return re.sub(r"[^A-Z0-9&]", "", (value or "").strip().upper())


def _header_key(value: str) -> str:
    return " ".join((value or "").strip().lower().split())


def _build_aliases() -> dict[str, str]:
    groups = {
        "CS&E": ["CSE", "CS&E", "COMPUTERSCIENCEANDENGINEERING", "COMPUTERSCIENCE&ENGINEERING"],
        "AIML": ["AIML", "AI&ML", "AIANDML", "ARTIFICIALINTELLIGENCEANDML",
                 "ARTIFICIALINTELLIGENCEANDMACHINELEARNING"],
        "CSDS": ["CSDS", "CSD", "COMPUTERSCIENCEANDDESIGN"],
        "CSBS": ["CSBS", "COMPUTERSCIENCEANDBUSINESSSYSTEMS"],
        "ME": ["ME", "MECH", "MECHANICAL", "MECHANICALENGINEERING"],
        "EC&E": ["ECE", "EC&E", "ELECTRONICSANDCOMMUNICATION",
                 "ELECTRONICSANDCOMMUNICATIONENGINEERING"],
        "EEE": ["EEE", "ELECTRICALANDELECTRONICS", "ELECTRICALANDELECTRONICSENGINEERING"],
        "VLS": ["VLS", "VLSI"],
        "CV": ["CV", "CIVIL", "CIVILENGINEERING"],
        "MCA": ["MCA"],
        "BCA": ["BCA"],
        "BBA": ["BBA"],
        "MBA": ["MBA"],
        "NON TEACH": ["NONTEACH", "NONTEACHING", "NONTEACHINGSTAFF", "NT"],
    }
    return {alias: canonical for canonical, aliases in groups.items() for alias in aliases}


DEPARTMENT_ALIASES = _build_aliases()


def normalise_department(value: str) -> str:
    return DEPARTMENT_ALIASES.get(_compact(value), "")


def normalise_type(value: str) -> str:
    key = _compact(value)
    if key in {"FA", "FACULTY", "TEACHINGSTAFF", "STAFF"}:
        return "FA"
    if key in {"ST", "STUDENT", "STUDENTS"}:
        return "ST"
    if key in {"NT", "NONTEACH", "NONTEACHING", "NONTEACHINGSTAFF"}:
        return "NT"
    return ""


def parse_daily_filename(filename: str) -> date | None:
    match = re.fullmatch(r"(\d{2})_(\d{2})_(\d{4})\.csv", filename, flags=re.IGNORECASE)
    if not match:
        return None
    try:
        day, month, year = map(int, match.groups())
        return date(year, month, day)
    except ValueError:
        return None


def safe_csv_rows(path: Path) -> list[dict[str, str]]:
    """Read a day's CSV with a tolerant UTF-8 parser."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            return []
        normalised_headers = {_header_key(h): h for h in reader.fieldnames if h}
        missing = [field for field in CSV_FIELDS if field not in normalised_headers]
        if missing:
            raise ValueError(f"{path.name}: required column(s) missing: {', '.join(missing)}")
        rows: list[dict[str, str]] = []
        for raw in reader:
            row = {}
            for field in CSV_FIELDS:
                original_header = normalised_headers[field]
                row[field] = (raw.get(original_header) or "").strip()
            rows.append(row)
        return rows


def style_header(cell, *, fill="34495E", font_color="FFFFFF", size=10):
    cell.fill = PatternFill("solid", fgColor=fill)
    cell.font = Font(name="Calibri", size=size, bold=True, color=font_color)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def style_grid(cell, *, bold=False, fill=None, horizontal="center"):
    thin = Side(style="thin", color="8A8A8A")
    cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
    cell.alignment = Alignment(horizontal=horizontal, vertical="center", wrap_text=True)
    cell.font = Font(name="Calibri", size=10, bold=bold)
    if fill:
        cell.fill = PatternFill("solid", fgColor=fill)


# ---------------------------------------------------------------------------
# XLSX conversion
# ---------------------------------------------------------------------------
def build_daily_workbook(csv_path: Path, output_path: Path) -> None:
    rows = safe_csv_rows(csv_path)
    wb = Workbook()
    visits = wb.active
    visits.title = "Visits"
    visits.append(CSV_FIELDS)
    for row in rows:
        visits.append([row.get(field, "") for field in CSV_FIELDS])

    for cell in visits[1]:
        style_header(cell)
    visits.freeze_panes = "A2"
    visits.auto_filter.ref = visits.dimensions
    widths = [20, 26, 22, 8, 15, 13, 11, 11]
    for index, width in enumerate(widths, start=1):
        visits.column_dimensions[get_column_letter(index)].width = width
    for row in visits.iter_rows(min_row=2):
        for cell in row:
            style_grid(cell, horizontal="left" if cell.column in (2, 3) else "center")
    if rows:
        last_col = get_column_letter(len(CSV_FIELDS))
        table = Table(displayName="LibraryVisits", ref=f"A1:{last_col}{len(rows) + 1}")
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2", showFirstColumn=False, showLastColumn=False,
            showRowStripes=True, showColumnStripes=False,
        )
        visits.add_table(table)

    summary = wb.create_sheet("Summary")
    summary.append(["Department", "Faculty (FA)", "Students (ST)", "Non-teaching (NT)", "Total visits"])
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        dept = normalise_department(row["department"])
        kind = normalise_type(row["visitor_type"])
        if kind == "NT" or dept == "NON TEACH":
            dept, kind = "NON TEACH", "NT"
        if dept and kind:
            counts[dept][kind] += 1
        else:
            counts["Unclassified"]["UNK"] += 1
    for dept in sorted(counts):
        counter = counts[dept]
        summary.append([dept, counter["FA"], counter["ST"], counter["NT"],
                        counter["FA"] + counter["ST"] + counter["NT"] + counter["UNK"]])
    for cell in summary[1]:
        style_header(cell)
    summary.freeze_panes = "A2"
    for col, width in enumerate((22, 18, 18, 22, 18), start=1):
        summary.column_dimensions[get_column_letter(col)].width = width
    for row in summary.iter_rows(min_row=2):
        for cell in row:
            style_grid(cell, horizontal="left" if cell.column == 1 else "center")

    wb.properties.title = f"Library visits - {csv_path.stem}"
    wb.properties.subject = "Daily library visitor register"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(output_path.stem + ".tmp.xlsx")
    wb.save(temporary)
    temporary.replace(output_path)


def daily_workbook_matches(csv_path: Path, xlsx_path: Path) -> bool:
    """Return True only when the Visits sheet has exactly the same rows as the source CSV."""
    try:
        expected_rows = safe_csv_rows(csv_path)
        workbook = load_workbook(xlsx_path, read_only=True, data_only=True)
        try:
            if "Visits" not in workbook.sheetnames:
                return False
            sheet = workbook["Visits"]
            headers = [str(value or "").strip().lower() for value in next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))]
            if headers[:len(CSV_FIELDS)] != CSV_FIELDS:
                return False
            actual_rows = []
            for values in sheet.iter_rows(min_row=2, max_col=len(CSV_FIELDS), values_only=True):
                actual_rows.append(["" if value is None else str(value) for value in values])
            expected_values = [[row.get(field, "") for field in CSV_FIELDS] for row in expected_rows]
            return actual_rows == expected_values
        finally:
            workbook.close()
    except Exception:
        return False


def convert_all_daily_csvs() -> tuple[int, int, list[str]]:
    csv_files = []
    for path in RAW_DIR.glob("*.csv"):
        file_date = parse_daily_filename(path.name)
        if file_date:
            csv_files.append((file_date, path))
    csv_files.sort(key=lambda item: item[0])
    if not csv_files:
        raise ValueError("No dated daily CSV files were found in raw_csv_files.")

    newest_three = {path.name for _, path in csv_files[-3:]}
    created = refreshed = 0
    skipped = []
    for _, csv_path in csv_files:
        xlsx_path = EXCEL_DIR / f"{csv_path.stem}.xlsx"
        if xlsx_path.exists() and csv_path.name not in newest_three:
            skipped.append(xlsx_path.name)
            continue
        existed = xlsx_path.exists()
        if existed and csv_path.name in newest_three and daily_workbook_matches(csv_path, xlsx_path):
            skipped.append(xlsx_path.name)
            continue
        build_daily_workbook(csv_path, xlsx_path)
        if existed:
            refreshed += 1
        else:
            created += 1
    return created, refreshed, skipped


# ---------------------------------------------------------------------------
# Daily statistics workbook (report layout from the supplied photograph)
# ---------------------------------------------------------------------------
def _resolve_report_bucket(row: dict[str, str]) -> tuple[str, str, str]:
    dept_raw = row.get("department", "")
    type_raw = row.get("visitor_type", "")
    dept = normalise_department(dept_raw)
    kind = normalise_type(type_raw)

    if kind == "NT" or dept == "NON TEACH":
        return "NON TEACH", "NT", ""
    if not dept:
        return "", kind, f"Department not in the report layout: {dept_raw or '(blank)'}"
    if not kind:
        return dept, "", f"Visitor type is not FA/ST: {type_raw or '(blank)'}"

    available_types = dict(REPORT_GROUPS).get(dept, ())
    if kind not in available_types:
        return dept, kind, f"The supplied report layout has no {kind} column for {dept}"
    return dept, kind, ""


def build_statistics_report(start_date: date, end_date: date, output_path: Path) -> tuple[int, int, list[str]]:
    """Create the date-range department report. Returns visits, unmapped rows, missing CSV dates."""
    by_day: dict[date, Counter[tuple[str, str]]] = defaultdict(Counter)
    unmapped_rows: list[dict[str, str]] = []
    found_dates: set[date] = set()
    total_rows_seen = 0
    classified_rows = 0

    for csv_path in RAW_DIR.glob("*.csv"):
        file_date = parse_daily_filename(csv_path.name)
        if file_date is None or not (start_date <= file_date <= end_date):
            continue
        found_dates.add(file_date)
        try:
            rows = safe_csv_rows(csv_path)
        except Exception as exc:
            unmapped_rows.append({
                "file": csv_path.name, ROLL_FIELD: "", "name": "",
                "department": "", "visitor_type": "", "reason": str(exc),
            })
            continue
        for row in rows:
            total_rows_seen += 1
            dept, kind, reason = _resolve_report_bucket(row)
            if reason:
                unmapped_rows.append({
                    "file": csv_path.name,
                    ROLL_FIELD: row.get(ROLL_FIELD, ""),
                    "name": row.get("name", ""),
                    "department": row.get("department", ""),
                    "visitor_type": row.get("visitor_type", ""),
                    "reason": reason,
                })
                continue
            by_day[file_date][(dept, kind)] += 1
            classified_rows += 1
            # The TOTAL columns in the photographed layout are separate from the MCA/MBA columns.
            if dept not in NOT_IN_TOTAL and kind in {"FA", "ST"}:
                by_day[file_date][("TOTAL", kind)] += 1

    all_days: list[date] = []
    cursor = start_date
    while cursor <= end_date:
        all_days.append(cursor)
        cursor += timedelta(days=1)

    wb = Workbook()
    ws = wb.active
    ws.title = "Daily Statistics"
    ws.sheet_view.showGridLines = False

    total_columns = 1 + sum(len(types) for _, types in REPORT_GROUPS)
    title = f"Statistics of Visitors Daily - {start_date.strftime('%d.%m.%Y')} to {end_date.strftime('%d.%m.%Y')}"
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=total_columns)
    ws.cell(1, 1, title)
    ws.cell(1, 1).font = Font(name="Calibri", size=14, bold=True)
    ws.cell(1, 1).alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 26

    ws.merge_cells(start_row=2, start_column=1, end_row=3, end_column=1)
    ws.cell(2, 1, "DATE")
    style_header(ws.cell(2, 1), size=10)

    column_map: dict[tuple[str, str], int] = {}
    col = 2
    for dept, types in REPORT_GROUPS:
        group_start = col
        if len(types) == 1:
            ws.merge_cells(start_row=2, start_column=col, end_row=3, end_column=col)
            ws.cell(2, col, dept)
            style_header(ws.cell(2, col))
            column_map[(dept, types[0])] = col
            col += 1
        else:
            group_end = col + len(types) - 1
            ws.merge_cells(start_row=2, start_column=group_start, end_row=2, end_column=group_end)
            ws.cell(2, group_start, dept)
            style_header(ws.cell(2, group_start))
            for kind in types:
                ws.cell(3, col, kind)
                style_header(ws.cell(3, col))
                column_map[(dept, kind)] = col
                col += 1

    for day in all_days:
        row_index = 4 + (day - start_date).days
        date_cell = ws.cell(row_index, 1, day.strftime("%d.%m.%Y"))
        style_grid(date_cell, horizontal="center")
        day_counts = by_day.get(day, Counter())
        for key, column in column_map.items():
            value = int(day_counts.get(key, 0))
            cell = ws.cell(row_index, column, value)
            cell.number_format = '0;-0;"-"'
            style_grid(cell)
        if day.weekday() == 6:
            for cell in ws[row_index][:total_columns]:
                cell.fill = PatternFill("solid", fgColor="E8E8E8")
        elif day.weekday() == 5:
            for cell in ws[row_index][:total_columns]:
                cell.fill = PatternFill("solid", fgColor="F4F4F4")

    total_row = 4 + len(all_days)
    ws.cell(total_row, 1, "Total")
    style_header(ws.cell(total_row, 1), fill="D9E2F3", font_color="000000")
    for column in range(2, total_columns + 1):
        value = sum(int(ws.cell(r, column).value or 0) for r in range(4, total_row))
        cell = ws.cell(total_row, column, value)
        cell.number_format = '0;-0;"-"'
        style_header(cell, fill="D9E2F3", font_color="000000")

    days_row = total_row + 1
    ws.cell(days_row, 1, "No. of Days")
    ws.merge_cells(start_row=days_row, start_column=2, end_row=days_row, end_column=total_columns)
    ws.cell(days_row, 2, f"{len(all_days)} calendar days in the selected range")
    style_header(ws.cell(days_row, 1), fill="E2F0D9", font_color="000000")
    style_grid(ws.cell(days_row, 2), bold=True, fill="E2F0D9")

    ws.column_dimensions["A"].width = 14
    for column in range(2, total_columns + 1):
        ws.column_dimensions[get_column_letter(column)].width = 7.5
    ws.freeze_panes = "B4"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:3"
    ws.sheet_properties.pageSetUpPr.autoPageBreaks = False

    notes = wb.create_sheet("Notes")
    notes.append(["Item", "Details"])
    for cell in notes[1]:
        style_header(cell)
    missing_dates = [day for day in all_days if day not in found_dates]
    notes.append(["Counting rule", "One CSV row equals one visit; counts are based on the check-in date."])
    notes.append(["Checkout rule", "A blank out_time does not remove a visit from the daily count."])
    notes.append(["MCA/BCA/BBA/MBA totals", "MCA, BCA, BBA and MBA are shown in their own columns and are not included in TOTAL FA/ST."])
    notes.append(["Missing source dates", ", ".join(day.strftime("%d_%m_%Y.csv") for day in missing_dates) or "None"])
    notes.append(["Source visit rows", str(total_rows_seen)])
    notes.append(["Classified visits", str(classified_rows)])
    notes.append(["Unmapped rows", f"{len(unmapped_rows)} row(s) require department/type mapping review."])
    notes.append(["No. of Days", f"{len(all_days)} calendar days (including Sundays and holidays) in the selected range."])
    notes.column_dimensions["A"].width = 24
    notes.column_dimensions["B"].width = 100
    for row in notes.iter_rows(min_row=2):
        for cell in row:
            style_grid(cell, horizontal="left")

    if unmapped_rows:
        unmapped = wb.create_sheet("Unmapped")
        headers = ["file", ROLL_FIELD, "name", "department", "visitor_type", "reason"]
        unmapped.append(headers)
        for cell in unmapped[1]:
            style_header(cell, fill="9C5700")
        for item in unmapped_rows:
            unmapped.append([item.get(key, "") for key in headers])
        for row in unmapped.iter_rows(min_row=2):
            for cell in row:
                style_grid(cell, horizontal="left")
        for index, width in enumerate((18, 20, 26, 22, 16, 55), start=1):
            unmapped.column_dimensions[get_column_letter(index)].width = width
        unmapped.freeze_panes = "A2"
        unmapped.auto_filter.ref = unmapped.dimensions

    wb.properties.title = "Library Daily Visitor Statistics"
    wb.properties.subject = "Department-wise Faculty and Student library visits"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(output_path.stem + ".tmp.xlsx")
    wb.save(temporary)
    temporary.replace(output_path)

    # Return only successfully classified visits as the report's counted-visit total.
    return classified_rows, len(unmapped_rows), [day.strftime("%d_%m_%Y.csv") for day in missing_dates]


# ---------------------------------------------------------------------------
# Bluetooth SPP device communication
# ---------------------------------------------------------------------------
class DeviceProtocol:
    def __init__(self, connection: serial.Serial):
        self.connection = connection

    def command(self, text: str) -> None:
        self.connection.write((text + "\n").encode("ascii"))
        self.connection.flush()

    def list_files(self) -> list[tuple[str, int]]:
        self.connection.reset_input_buffer()
        self.command("LIST")
        files: list[tuple[str, int]] = []
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            line = self.connection.readline().decode("utf-8", errors="replace").strip()
            if not line:
                continue
            if line == "END":
                return files
            if line.startswith("ERROR|"):
                raise RuntimeError(f"ESP32 responded: {line}")
            if line.startswith("FILE|"):
                parts = line.split("|")
                if len(parts) == 3:
                    name = parts[1].strip()
                    try:
                        size = int(parts[2])
                    except ValueError:
                        continue
                    if parse_daily_filename(name) is not None and size >= 0:
                        files.append((name, size))
        raise TimeoutError("Timed out while receiving the ESP32 file list.")

    def download_file(self, filename: str, expected_size: int) -> bytes:
        self.connection.reset_input_buffer()
        self.command(f"GET|{filename}")
        header = self.connection.readline().decode("utf-8", errors="replace").strip()
        if header.startswith("ERROR|"):
            raise RuntimeError(f"ESP32 could not send {filename}: {header}")
        parts = header.split("|")
        if len(parts) != 3 or parts[0] != "DATA" or parts[1] != filename:
            raise RuntimeError(f"Unexpected file-transfer header: {header!r}")
        try:
            size = int(parts[2])
        except ValueError as exc:
            raise RuntimeError(f"Invalid file size in transfer header: {header!r}") from exc
        if size != expected_size:
            raise RuntimeError(f"File size changed during transfer for {filename}; retry the sync.")

        received = bytearray()
        deadline = time.monotonic() + max(15.0, size / 2500.0)
        while len(received) < size:
            chunk = self.connection.read(min(4096, size - len(received)))
            if chunk:
                received.extend(chunk)
            elif time.monotonic() > deadline:
                raise TimeoutError(f"Timed out receiving {filename}: {len(received)}/{size} bytes.")
        return bytes(received)


def validate_daily_csv(data: bytes, filename: str) -> None:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{filename} is not valid UTF-8 CSV data.") from exc
    first_line = text.splitlines()[0] if text.splitlines() else ""
    headers = {_header_key(value) for value in next(csv.reader([first_line]), [])}
    missing = [field for field in CSV_FIELDS if field not in headers]
    if missing:
        raise ValueError(
            f"{filename} is missing required CSV column(s): {', '.join(missing)}"
        )


def sync_remote_csvs(protocol: DeviceProtocol) -> tuple[int, int, int]:
    """Download missing historic files and always refresh the latest three daily files."""
    remote_files = protocol.list_files()
    if not remote_files:
        raise ValueError("The ESP32 did not report any daily CSV files.")
    sorted_remote = sorted(
        remote_files,
        key=lambda item: parse_daily_filename(item[0]) or date.min,
    )
    newest_three = {name for name, _ in sorted_remote[-3:]}
    downloaded = unchanged = refreshed = 0

    for filename, size in sorted_remote:
        destination = RAW_DIR / filename
        must_check = (not destination.exists()) or (filename in newest_three)
        if not must_check:
            unchanged += 1
            continue
        data = protocol.download_file(filename, size)
        validate_daily_csv(data, filename)
        if destination.exists() and destination.read_bytes() == data:
            unchanged += 1
            continue
        was_existing = destination.exists()
        temporary = destination.with_suffix(".part")
        temporary.write_bytes(data)
        temporary.replace(destination)
        if was_existing:
            refreshed += 1
        else:
            downloaded += 1

    return downloaded, refreshed, unchanged


# ---------------------------------------------------------------------------
