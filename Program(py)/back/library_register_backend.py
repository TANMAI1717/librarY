
"""
This file is part of librarY.

librarY is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3 of
the License, or (at your option) any later version.

librarY is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
See the LICENSE file for details.
"""
from __future__ import annotations
"""Backend for the Library Register application.
 
This module contains Bluetooth SPP communication, CSV synchronization,
Excel conversion, and date-range visitor statistics. It intentionally contains
no GUI code; the existing CustomTkinter UI can continue importing its API.
"""



import csv
import io
import re
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import serial
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo


# ---------------------------------------------------------------------------
# Device identity and local folders
# ---------------------------------------------------------------------------

DEVICE_NAME = "LibraryRegister-ESP32"
EXPECTED_PONG = f"PONG|{DEVICE_NAME}|1"

BASE_DIR = Path(__file__).resolve().parent / "LibraryRegisterData"
RAW_DIR = BASE_DIR / "raw_csv_files"
EXCEL_DIR = BASE_DIR / "excel_sheet"
RECORD_DIR = BASE_DIR / "record"

for _folder in (RAW_DIR, EXCEL_DIR, RECORD_DIR):
    _folder.mkdir(parents=True, exist_ok=True)


# Canonical CSV layout used by the current ESP32 firmware and Excel exports.
# Eight required columns on every generation of reader.
CSV_FIELDS = [
    "roll no/usn no",
    "name",
    "department",
    "year",
    "visitor_type",
    "date",
    "in_time",
    "out_time",
]
VISIT_FIELDS = CSV_FIELDS + ["section"]


# Department/type layout used by the library's daily report.
REPORT_GROUPS: list[tuple[str, tuple[str, ...]]] = [
    ("CS&E", ("FA", "ST")),
    ("CV", ("FA", "ST")),
    ("EC&E", ("FA", "ST")),
    ("EEE", ("FA", "ST")),
    ("ME", ("FA", "ST")),
    ("ICBS", ("FA",)),
    ("AIML", ("ST",)),
    ("CSDS", ("FA", "ST")),
    ("CSBS", ("FA", "ST")),
    ("VLS", ("ST",)),
    ("BS", ("FA",)),
    ("HUM", ("FA",)),
    ("NON TEACH", ("NT",)),
    ("TOTAL", ("FA", "ST")),
    ("MCA", ("FA", "ST")),
    ("MBA", ("FA", "ST")),
]


# ---------------------------------------------------------------------------
# Normalization and CSV compatibility
# ---------------------------------------------------------------------------

def _compact(value: str) -> str:
    return re.sub(r"[^A-Z0-9&]", "", (value or "").strip().upper())


DEPARTMENT_ALIASES = {
    "CSE": "CS&E",
    "CS&E": "CS&E",
    "COMPUTERSCIENCE": "CS&E",
    "COMPUTERSCIENCEANDENGINEERING": "CS&E",
    "CV": "CV",
    "CIVIL": "CV",
    "CIVILENGINEERING": "CV",
    "ECE": "EC&E",
    "EC&E": "EC&E",
    "ELECTRONICS": "EC&E",
    "ELECTRONICSANDCOMMUNICATION": "EC&E",
    "EEE": "EEE",
    "ELECTRICAL": "EEE",
    "ELECTRICALANDELECTRONICS": "EEE",
    "ME": "ME",
    "MECHANICAL": "ME",
    "MECHANICALENGINEERING": "ME",
    "ICBS": "ICBS",
    "AIML": "AIML",
    "AI&ML": "AIML",
    "AIANDML": "AIML",
    "CSDS": "CSDS",
    "DATASCIENCE": "CSDS",
    "COMPUTERSCIENCEANDDESIGN": "CSDS",
    "CSBS": "CSBS",
    "BUSINESSSYSTEMS": "CSBS",
    "VLS": "VLS",
    "VLSI": "VLS",
    "VLSIDESIGN": "VLS",
    "BS": "BS",
    "BASICSCIENCES": "BS",
    "HUM": "HUM",
    "HUMANITIES": "HUM",
    "NONTEACH": "NON TEACH",
    "NONTEACHING": "NON TEACH",
    "NT": "NON TEACH",
    "MCA": "MCA",
    "MBA": "MBA",
}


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


def _canonical_csv_header(header: str) -> str:
    """Convert supported old/new header spellings to canonical field names."""
    key = re.sub(r"[^a-z0-9]", "", (header or "").strip().lower())

    aliases = {
        # Canonical identity and older identity labels.
        "rollnousnno": "roll no/usn no",
        "rollnousn": "roll no/usn no",
        "rollno": "roll no/usn no",
        "rollnumber": "roll no/usn no",
        "usn": "roll no/usn no",
        "usnno": "roll no/usn no",
        "usnnumber": "roll no/usn no",
        "visitorid": "roll no/usn no",
        "visitoridno": "roll no/usn no",
        "studentid": "roll no/usn no",
        "registrationnumber": "roll no/usn no",

        "name": "name",
        "department": "department",
        "dept": "department",
        "year": "year",
        "visitortype": "visitor_type",
        "type": "visitor_type",
        "date": "date",
        "intime": "in_time",
        "checkintime": "in_time",
        "outtime": "out_time",
        "checkouttime": "out_time",
    }
    return aliases.get(key, key)


def _csv_header_map(fieldnames: list[str] | None) -> dict[str, str]:
    """Return canonical field -> actual header, rejecting duplicate aliases."""
    mapped: dict[str, str] = {}

    for original in fieldnames or []:
        canonical = _canonical_csv_header(original)
        if canonical not in VISIT_FIELDS:
            continue

        if canonical in mapped:
            raise ValueError(
                f"CSV has multiple columns representing {canonical!r}: "
                f"{mapped[canonical]!r} and {original!r}."
            )

        mapped[canonical] = original

    return mapped


def parse_daily_filename(filename: str) -> date | None:
    """Parse the ESP32 daily filename format: DD_MM_YYYY.csv."""
    match = re.fullmatch(
        r"(\d{2})_(\d{2})_(\d{4})\.csv",
        filename,
        flags=re.IGNORECASE,
    )
    if not match:
        return None

    try:
        day, month, year = map(int, match.groups())
        return date(year, month, day)
    except ValueError:
        return None


def load_student_sections(path: Path) -> dict[str, str]:
    """Read optional desktop roster assignments without touching reader files."""
    sections: dict[str, str] = {}
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, strict=True)
            if not {"usn", "section"}.issubset(reader.fieldnames or []):
                raise ValueError("The section roster needs usn and section columns.")
            for row in reader:
                usn = (row["usn"] or "").strip().casefold()
                section = (row["section"] or "").strip().upper()
                if not usn or not section:
                    continue
                if sections.setdefault(usn, section) != section:
                    raise ValueError(f"The section roster has conflicting assignments on line {reader.line_num}.")
    except FileNotFoundError:
        pass
    return sections


def _check_single_line(row: dict[str, str], filename: str, line: int) -> None:
    # The reader never produces multiline fields. A stray quote can otherwise
    # turn two physical visits into one syntactically valid CSV row.
    if any("\r" in value or "\n" in value for value in row.values()):
        raise ValueError(f"{filename}: unexpected line break in CSV row ending at line {line}.")


def safe_csv_rows(
    path: Path,
    skipped: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    """Read a daily CSV and normalize supported legacy identity headers.

    A row with no roll no/USN raises ValueError. If ``skipped`` is given, such
    rows, and rows with too few or too many columns, are appended to it (with a
    ``reason``) and the other rows are kept.
    """
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)

        if not reader.fieldnames:
            return []

        header_map = _csv_header_map(reader.fieldnames)
        missing = [field for field in CSV_FIELDS if field not in header_map]

        if missing:
            raise ValueError(
                f"{path.name}: required column(s) missing: {', '.join(missing)}"
            )

        rows: list[dict[str, str]] = []

        for line_number, raw in enumerate(reader, start=2):
            row = {
                field: (raw.get(header_map[field]) or "").strip()
                for field in header_map
            }

            if None in raw or any(value is None for value in raw.values()):
                reason = f"wrong number of columns on CSV line {line_number}"
                if skipped is None:
                    raise ValueError(f"{path.name}: {reason}.")
                skipped.append({**row, "file": path.name, "reason": reason})
                continue

            _check_single_line(raw, path.name, reader.line_num)
            if not row["roll no/usn no"]:
                reason = f"roll no/USN is empty on CSV line {line_number}"
                if skipped is None:
                    raise ValueError(f"{path.name}: {reason}.")
                skipped.append({**row, "file": path.name, "reason": reason})
                continue

            rows.append(row)

        return rows


# ---------------------------------------------------------------------------
# Excel formatting helpers
# ---------------------------------------------------------------------------

def style_header(cell, *, fill="34495E", font_color="FFFFFF", size=10):
    cell.fill = PatternFill("solid", fgColor=fill)
    cell.font = Font(name="Calibri", size=size, bold=True, color=font_color)
    cell.alignment = Alignment(
        horizontal="center",
        vertical="center",
        wrap_text=True,
    )


def append_text_row(sheet, values) -> None:
    """Append CSV values as plain text.

    openpyxl turns any string starting with "=" into a formula, so a name
    like "=SUM(1)" would run in Excel. Force such cells back to text.
    """
    sheet.append(values)
    for cell in sheet[sheet.max_row]:
        if cell.data_type == "f":
            cell.data_type = "s"


def style_grid(cell, *, bold=False, fill=None, horizontal="center"):
    thin = Side(style="thin", color="8A8A8A")
    cell.border = Border(
        left=thin,
        right=thin,
        top=thin,
        bottom=thin,
    )
    cell.alignment = Alignment(
        horizontal=horizontal,
        vertical="center",
        wrap_text=True,
    )
    cell.font = Font(name="Calibri", size=10, bold=bold)

    if fill:
        cell.fill = PatternFill("solid", fgColor=fill)


# ---------------------------------------------------------------------------
# Class attendance export
# ---------------------------------------------------------------------------

def apply_student_sections(rows: list[dict[str, str]], roster: Path | None) -> None:
    """Keep the section at check-in. Only legacy or blank student rows need a roster."""
    sections = None
    for row in rows:
        section = row.get("section", "").strip().upper()
        if normalise_type(row["visitor_type"]) != "ST":
            section = ""
        elif not section and roster is not None:
            if sections is None:
                sections = load_student_sections(roster)
            section = sections.get(row["roll no/usn no"].casefold(), "")
        row["section"] = section


def class_export_rows(path: Path, roster: Path) -> list[dict[str, str]]:
    """Read the current source files and reject malformed rows before sharing."""
    skipped = []
    rows = safe_csv_rows(path, skipped)
    if skipped:
        raise ValueError("Incomplete visit data. Check the daily CSV and sync again.")
    apply_student_sections(rows, roster)
    return sorted(rows, key=lambda row: row["in_time"], reverse=True)


def student_class(row: dict[str, str]) -> tuple[str, str, str] | None:
    """Use the same roster-enriched rows as Visits. Never group blank sections."""
    if normalise_type(row["visitor_type"]) != "ST":
        return None
    department, year, section = (row[key].strip().upper() for key in ("department", "year", "section"))
    if department and year and section:
        return department, year, section
    return None


_VISIT_TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?")


def class_arrivals(rows, day: date, group: tuple[str, str, str], start: str, end: str):
    """First arrival per USN in [start, end), plus incomplete class data in that window."""
    clock = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
    if not clock.fullmatch(start) or (end != "24:00" and not clock.fullmatch(end)):
        raise ValueError("Use 24-hour times in HH:MM format.")
    if start >= end:
        raise ValueError("Choose an end time after the start time.")
    first = {}
    assignments = defaultdict(set)
    missing = set()
    for row in rows:
        if normalise_type(row["visitor_type"]) != "ST":
            continue
        if row["date"] != day.isoformat():
            raise ValueError("Visit dates do not match this day. Check the synced file.")
        arrival = row["in_time"]
        if not _VISIT_TIME.fullmatch(arrival):
            raise ValueError("Invalid arrival time. Check the synced file.")
        if not start <= arrival[:5] < end:
            continue
        key = row["roll no/usn no"].strip().casefold()
        assigned = student_class(row)
        if assigned is None:
            missing.add(key)
            continue
        assignments[key].add(assigned)
        if group in assignments[key] and len(assignments[key]) > 1:
            raise ValueError("Conflicting classes for one USN. Check the visit file.")
        if assigned == group and (key not in first or arrival < first[key]["in_time"]):
            first[key] = row
    return sorted(first.values(), key=lambda row: row["in_time"]), len(missing)


def save_class_attendance(path: Path, rows, day: date, group, start: str, end: str) -> None:
    """Build a fresh workbook containing only the selected class."""
    students, missing = class_arrivals(rows, day, group, start, end)
    department, year, section = group
    book = Workbook()
    sheet = book.active
    sheet.title = "Class attendance"
    for line in (
        f"{department}   /   Year {year}   /   Section {section}",
        f"{day:%d %b %Y}    •    Arrivals from {start} until before {end}",
        f"Unique students: {len(students)}    •    First arrival per student",
    ):
        append_text_row(sheet, [line])
        sheet.merge_cells(start_row=sheet.max_row, end_row=sheet.max_row, start_column=1, end_column=3)
        cell = sheet.cell(sheet.max_row, 1)
        style_header(cell, fill="234566", size=12 if cell.row == 1 else 10)
        sheet.row_dimensions[cell.row].height = 24
    if missing:
        sheet.append(["Incomplete class data excluded. Verify the section roster."])
        sheet.merge_cells("A4:C4")
        style_header(sheet["A4"], fill="894A12")
    sheet.append(["USN / roll no", "Name", "First arrival"])
    header = sheet.max_row
    for cell, width in zip(sheet[header], (24, 36, 20)):
        style_header(cell)
        sheet.column_dimensions[cell.column_letter].width = width
    sheet.freeze_panes = f"A{header + 1}"
    for row in students:
        append_text_row(sheet, [row["roll no/usn no"], row["name"], row["in_time"]])
        for cell in sheet[sheet.max_row]:
            cell.data_type = "s"  # Excel error literals such as #N/A are still visitor text.
            style_grid(cell, horizontal="left" if cell.column == 2 else "center")
    sheet.auto_filter.ref = f"A{header}:C{sheet.max_row}"
    with TemporaryDirectory(dir=path.parent) as folder:
        temporary = Path(folder) / "attendance.xlsx"
        book.save(temporary)
        temporary.replace(path)


def build_daily_workbook(csv_path: Path, output_path: Path) -> None:
    rows = safe_csv_rows(csv_path, skipped=[])

    wb = Workbook()
    visits = wb.active
    visits.title = "Visits"
    visits.append(VISIT_FIELDS)

    for row in rows:
        append_text_row(visits, [row.get(field, "") for field in VISIT_FIELDS])

    for cell in visits[1]:
        style_header(cell)

    visits.freeze_panes = "A2"

    widths = [22, 24, 18, 10, 15, 14, 13, 13, 12]
    for index, width in enumerate(widths, start=1):
        visits.column_dimensions[get_column_letter(index)].width = width

    for row in visits.iter_rows(min_row=2):
        for cell in row:
            style_grid(
                cell,
                horizontal="left" if cell.column in (1, 2, 3) else "center",
            )

    if rows:
        last_col = get_column_letter(len(VISIT_FIELDS))
        table = Table(
            displayName="LibraryVisits",
            ref=f"A1:{last_col}{len(rows) + 1}",
        )
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        visits.add_table(table)

    summary = wb.create_sheet("Summary")
    summary.append([
        "Department",
        "Faculty (FA)",
        "Students (ST)",
        "Non-teaching (NT)",
        "Total visits",
    ])

    counts: dict[str, Counter[str]] = defaultdict(Counter)
    not_counted = 0

    for row in rows:
        dept = normalise_department(row["department"])
        kind = normalise_type(row["visitor_type"])

        if kind == "NT" or dept == "NON TEACH":
            dept, kind = "NON TEACH", "NT"

        if dept and kind:
            counts[dept][kind] += 1
        else:
            not_counted += 1

    for dept in sorted(counts):
        counter = counts[dept]
        summary.append([
            dept,
            counter["FA"],
            counter["ST"],
            counter["NT"],
            counter["FA"] + counter["ST"] + counter["NT"],
        ])

    if not_counted:
        summary.append([
            "Not counted (unknown department or type)",
            "",
            "",
            "",
            not_counted,
        ])

    for cell in summary[1]:
        style_header(cell)

    summary.freeze_panes = "A2"

    for col, width in enumerate((22, 18, 18, 22, 18), start=1):
        summary.column_dimensions[get_column_letter(col)].width = width

    for row in summary.iter_rows(min_row=2):
        for cell in row:
            style_grid(
                cell,
                horizontal="left" if cell.column == 1 else "center",
            )

    wb.properties.title = f"Library visits - {csv_path.stem}"
    wb.properties.subject = "Daily library visitor register"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(output_path.stem + ".tmp.xlsx")
    wb.save(temporary)
    temporary.replace(output_path)


def workbook_is_readable(xlsx_path: Path) -> bool:
    """Check that Excel data can be read without comparing it to the source."""
    try:
        workbook = load_workbook(xlsx_path, read_only=True, data_only=True)
        try:
            if not workbook.worksheets:
                return False
            # Read-only loading defers parsing the worksheet rows.
            for sheet in workbook.worksheets:
                sheet.reset_dimensions()
                for _ in sheet.iter_rows(values_only=True):
                    pass
            return True
        finally:
            workbook.close()
    except Exception:
        return False


def daily_workbook_matches(csv_path: Path, xlsx_path: Path) -> bool:
    """Check whether an existing Visits sheet matches the current source CSV."""
    try:
        expected_rows = safe_csv_rows(csv_path, skipped=[])
        workbook = load_workbook(
            xlsx_path,
            read_only=True,
            data_only=True,
        )

        try:
            if "Visits" not in workbook.sheetnames:
                return False

            sheet = workbook["Visits"]
            header_values = next(
                sheet.iter_rows(
                    min_row=1,
                    max_row=1,
                    values_only=True,
                )
            )
            headers = [
                str(value or "").strip().lower()
                for value in header_values
            ]

            if headers[:len(VISIT_FIELDS)] != VISIT_FIELDS:
                return False

            actual_rows = []
            for values in sheet.iter_rows(
                min_row=2,
                max_col=len(VISIT_FIELDS),
                values_only=True,
            ):
                actual_rows.append([
                    "" if value is None else str(value)
                    for value in values
                ])

            expected_values = [
                [row.get(field, "") for field in VISIT_FIELDS]
                for row in expected_rows
            ]

            return actual_rows == expected_values

        finally:
            workbook.close()

    except Exception:
        return False


def convert_all_daily_csvs() -> tuple[int, int, list[str], list[str]]:
    """Refresh recent workbooks and older ones whose source CSV has changed.

    Returns:
        (created_count, refreshed_count, skipped_names, failed)
        ``failed`` lists "file: reason" for CSVs that could not be converted;
        one bad file does not stop the others from being converted.
    """
    csv_files = []

    for path in RAW_DIR.glob("*.csv"):
        file_date = parse_daily_filename(path.name)
        if file_date:
            csv_files.append((file_date, path))

    csv_files.sort(key=lambda item: item[0])

    if not csv_files:
        raise ValueError(
            "No dated daily CSV files were found in raw_csv_files."
        )

    newest_three = {path.name for _, path in csv_files[-3:]}
    created = 0
    refreshed = 0
    skipped: list[str] = []
    failed: list[str] = []

    for _, csv_path in csv_files:
        xlsx_path = EXCEL_DIR / f"{csv_path.stem}.xlsx"

        try:
            existed = xlsx_path.exists()
            if existed:
                # A full sync can update a day outside the usual three-day window.
                compare_rows = (csv_path.name in newest_three
                                or csv_path.stat().st_mtime_ns >= xlsx_path.stat().st_mtime_ns)
                current = (daily_workbook_matches(csv_path, xlsx_path) if compare_rows
                           else workbook_is_readable(xlsx_path))
                if current:
                    skipped.append(xlsx_path.name)
                    continue
            build_daily_workbook(csv_path, xlsx_path)
        except Exception as exc:
            reason = str(exc)
            failed.append(
                reason
                if reason.startswith(csv_path.name)
                else f"{csv_path.name}: {reason}"
            )
            continue

        if existed:
            refreshed += 1
        else:
            created += 1

    return created, refreshed, skipped, failed


# ---------------------------------------------------------------------------
# Date-range statistics report
# ---------------------------------------------------------------------------

def _resolve_report_bucket(
    row: dict[str, str],
) -> tuple[str, str, str]:
    dept_raw = row.get("department", "")
    type_raw = row.get("visitor_type", "")

    dept = normalise_department(dept_raw)
    kind = normalise_type(type_raw)

    if kind == "NT" or dept == "NON TEACH":
        return "NON TEACH", "NT", ""

    if not dept:
        return (
            "",
            kind,
            f"Department not in the report layout: {dept_raw or '(blank)'}",
        )

    if not kind:
        return (
            dept,
            "",
            f"Visitor type is not FA/ST: {type_raw or '(blank)'}",
        )

    available_types = dict(REPORT_GROUPS).get(dept, ())
    if kind not in available_types:
        return dept, kind, (
            f"The supplied report layout has no {kind} column for {dept}"
        )

    return dept, kind, ""


def build_statistics_report(
    start_date: date,
    end_date: date,
    output_path: Path,
) -> tuple[int, int, list[str]]:
    """
    Create the date-range department report.

    Returns:
        (classified_visit_count, unmapped_row_count, missing_csv_dates)
    """
    if end_date < start_date:
        raise ValueError("End date cannot be earlier than start date.")

    by_day: dict[date, Counter[tuple[str, str]]] = defaultdict(Counter)
    unmapped_rows: list[dict[str, str]] = []
    found_dates: set[date] = set()
    total_rows_seen = 0
    classified_rows = 0
    unreadable_files = 0

    for csv_path in RAW_DIR.glob("*.csv"):
        file_date = parse_daily_filename(csv_path.name)

        if file_date is None or not (start_date <= file_date <= end_date):
            continue

        found_dates.add(file_date)

        try:
            skipped_rows: list[dict[str, str]] = []
            rows = safe_csv_rows(csv_path, skipped=skipped_rows)
            unmapped_rows.extend(skipped_rows)
            total_rows_seen += len(skipped_rows)
        except Exception as exc:
            unreadable_files += 1
            unmapped_rows.append({
                "file": csv_path.name,
                "roll no/usn no": "",
                "name": "",
                "department": "",
                "visitor_type": "",
                "reason": str(exc),
            })
            continue

        for row in rows:
            total_rows_seen += 1
            dept, kind, reason = _resolve_report_bucket(row)

            if reason:
                unmapped_rows.append({
                    "file": csv_path.name,
                    "roll no/usn no": row.get("roll no/usn no", ""),
                    "name": row.get("name", ""),
                    "department": row.get("department", ""),
                    "visitor_type": row.get("visitor_type", ""),
                    "reason": reason,
                })
                continue

            by_day[file_date][(dept, kind)] += 1
            classified_rows += 1

            # MCA/MBA and NON TEACH are separate from the report's TOTAL.
            if (
                dept not in {"MCA", "MBA", "NON TEACH"}
                and kind in {"FA", "ST"}
            ):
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

    total_columns = 1 + sum(
        len(types) for _, types in REPORT_GROUPS
    )

    title = (
        "Statistics of Visitors Daily - "
        f"{start_date.strftime('%d.%m.%Y')} to "
        f"{end_date.strftime('%d.%m.%Y')}"
    )

    ws.merge_cells(
        start_row=1,
        start_column=1,
        end_row=1,
        end_column=total_columns,
    )
    ws.cell(1, 1, title)
    ws.cell(1, 1).font = Font(
        name="Calibri",
        size=14,
        bold=True,
    )
    ws.cell(1, 1).alignment = Alignment(
        horizontal="center",
        vertical="center",
    )
    ws.row_dimensions[1].height = 26

    ws.merge_cells(
        start_row=2,
        start_column=1,
        end_row=3,
        end_column=1,
    )
    ws.cell(2, 1, "DATE")
    style_header(ws.cell(2, 1), size=10)

    column_map: dict[tuple[str, str], int] = {}
    col = 2

    for dept, types in REPORT_GROUPS:
        group_start = col

        if len(types) == 1:
            ws.merge_cells(
                start_row=2,
                start_column=col,
                end_row=3,
                end_column=col,
            )
            ws.cell(2, col, dept)
            style_header(ws.cell(2, col))
            column_map[(dept, types[0])] = col
            col += 1
        else:
            group_end = col + len(types) - 1
            ws.merge_cells(
                start_row=2,
                start_column=group_start,
                end_row=2,
                end_column=group_end,
            )
            ws.cell(2, group_start, dept)
            style_header(ws.cell(2, group_start))

            for kind in types:
                ws.cell(3, col, kind)
                style_header(ws.cell(3, col))
                column_map[(dept, kind)] = col
                col += 1

    for day in all_days:
        row_index = 4 + (day - start_date).days
        date_cell = ws.cell(
            row_index,
            1,
            day.strftime("%d.%m.%Y"),
        )
        style_grid(date_cell)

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
    style_header(
        ws.cell(total_row, 1),
        fill="D9E2F3",
        font_color="000000",
    )

    for column in range(2, total_columns + 1):
        value = sum(
            int(ws.cell(row_index, column).value or 0)
            for row_index in range(4, total_row)
        )
        cell = ws.cell(total_row, column, value)
        cell.number_format = '0;-0;"-"'
        style_header(
            cell,
            fill="D9E2F3",
            font_color="000000",
        )

    days_row = total_row + 1
    ws.cell(days_row, 1, "No. of Days")
    ws.merge_cells(
        start_row=days_row,
        start_column=2,
        end_row=days_row,
        end_column=total_columns,
    )
    ws.cell(
        days_row,
        2,
        f"{len(all_days)} calendar days in the selected range",
    )
    style_header(
        ws.cell(days_row, 1),
        fill="E2F0D9",
        font_color="000000",
    )
    style_grid(
        ws.cell(days_row, 2),
        bold=True,
        fill="E2F0D9",
    )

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

    missing_dates = [
        day for day in all_days
        if day not in found_dates
    ]

    notes.append([
        "Counting rule",
        "One CSV row equals one visit; counts are based on the check-in date.",
    ])
    notes.append([
        "Checkout rule",
        "A blank out_time does not remove a visit from the daily count.",
    ])
    notes.append([
        "MCA/MBA totals",
        "MCA and MBA are shown separately; they are not included in TOTAL FA/ST.",
    ])
    notes.append([
        "Missing source dates",
        ", ".join(
            day.strftime("%d_%m_%Y.csv")
            for day in missing_dates
        ) or "None",
    ])
    notes.append(["Source visit rows", str(total_rows_seen)])
    notes.append(["Classified visits", str(classified_rows)])
    notes.append([
        "Unmapped rows",
        f"{len(unmapped_rows) - unreadable_files} row(s) require department/type mapping review.",
    ])
    if unreadable_files:
        notes.append([
            "Unreadable files",
            f"{unreadable_files} file(s) could not be read; see the Unmapped sheet.",
        ])
    notes.append([
        "No. of Days",
        f"{len(all_days)} calendar days, including Sundays and holidays.",
    ])

    notes.column_dimensions["A"].width = 24
    notes.column_dimensions["B"].width = 100

    for row in notes.iter_rows(min_row=2):
        for cell in row:
            style_grid(cell, horizontal="left")

    if unmapped_rows:
        unmapped = wb.create_sheet("Unmapped")
        headers = [
            "file",
            "roll no/usn no",
            "name",
            "department",
            "visitor_type",
            "reason",
        ]
        unmapped.append(headers)

        for cell in unmapped[1]:
            style_header(cell, fill="9C5700")

        for item in unmapped_rows:
            append_text_row(unmapped, [
                item.get(key, "")
                for key in headers
            ])

        for row in unmapped.iter_rows(min_row=2):
            for cell in row:
                style_grid(cell, horizontal="left")

        for index, width in enumerate(
            (18, 24, 24, 22, 16, 55),
            start=1,
        ):
            unmapped.column_dimensions[
                get_column_letter(index)
            ].width = width

        unmapped.freeze_panes = "A2"
        unmapped.auto_filter.ref = unmapped.dimensions

    wb.properties.title = "Library Daily Visitor Statistics"
    wb.properties.subject = (
        "Department-wise Faculty and Student library visits"
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(
        output_path.stem + ".tmp.xlsx"
    )
    wb.save(temporary)
    temporary.replace(output_path)

    return (
        classified_rows,
        len(unmapped_rows),
        [
            day.strftime("%d_%m_%Y.csv")
            for day in missing_dates
        ],
    )


# Both transports use the same clock responses. Only USB allows unrestricted setting.
_CLOCK_PREFIX = b"LibraryRegister-ESP32|RTC|2|"


def _clock_reply(link, command: str, prefix: bytes, timeout: float = 1.0) -> str:
    link.write((command + "\n").encode("ascii"))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        line = link.readline(128)
        if line.strip() == b"ERROR|UNKNOWN_COMMAND":
            raise NotImplementedError("Update the reader firmware to set its clock.")
        # Ignore boot messages, NFC events and live time ticks.
        if line.startswith(prefix) and line.endswith(b"\n"):
            return line[len(prefix):].decode("ascii", errors="replace").strip()
    raise TimeoutError("Reader did not respond. Check the USB port and reader firmware.")


def _read_reader_clock(link, *, probing: bool = False) -> datetime | None:
    # Opening a USB serial port can reset the ESP32. Retry only the read request.
    deadline = time.monotonic() + (6 if probing else 1)
    while True:
        try:
            answer = _clock_reply(link, "CLOCK READ", _CLOCK_PREFIX)
            break
        except TimeoutError:
            if time.monotonic() >= deadline:
                raise
    if answer == "NO_DEVICE":
        raise RuntimeError("Clock unavailable. Check DS3231 power, SDA 21 and SCL 26.")
    if answer in ("STOPPED", "INVALID"):
        return None
    try:
        return datetime.strptime(answer, "%Y-%m-%d %H:%M:%S")
    except ValueError as exc:
        raise RuntimeError("Unexpected reader clock response. Check the firmware.") from exc


def calibrate_reader_clock(port: str) -> datetime:
    """Set local civil time at a second boundary and verify two independent reads."""
    # Keep USB reset/boot lines inactive before opening the port.
    link = serial.Serial(port=None, baudrate=115200, timeout=0.15, write_timeout=1)
    link.dtr = link.rts = False
    link.port = port
    with link:
        link.reset_input_buffer()
        _read_reader_clock(link, probing=True)
        # Timestamp after opening and identifying the reader, never before boot.
        time.sleep(1 - datetime.now().microsecond / 1_000_000)
        target = datetime.now()
        if not 2000 <= target.year <= 2099:
            raise ValueError("Check the date and time on this PC.")
        result = _clock_reply(link, f"TIME|{target:%Y-%m-%d %H:%M:%S}", b"RTC|SET|", 2)
        if result != "OK":
            raise RuntimeError("Clock write failed. Check the DS3231 and try again.")
        first = _read_reader_clock(link)
        if first is None or first != target.replace(microsecond=0):
            raise RuntimeError("Could not verify the time written to the reader. Try again.")
        time.sleep(1.15)
        second = _read_reader_clock(link)
        if second is None or second <= first:
            raise RuntimeError("Clock did not advance. Check the DS3231 and its battery.")
        if abs((second - datetime.now()).total_seconds()) > 1:
            raise RuntimeError("Reader time differs from the PC. Check the PC clock and retry.")
        return second


# ---------------------------------------------------------------------------
# Bluetooth Classic SPP protocol
# ---------------------------------------------------------------------------

class DeviceProtocol:
    """Implements the serial text/binary protocol used by the Python UI."""

    def __init__(self, connection: serial.Serial):
        self.connection = connection
        self._legacy_clock = False
        self.clock_updated = False
        self.clock_warning = ""

    def sync_clock(self) -> None:
        """Check once per visit sync, including an empty reader. Never disrupt CSV transfers."""
        self.clock_updated = False
        self.clock_warning = ""
        if self._legacy_clock:
            return
        try:
            self._check_clock()
        except NotImplementedError:
            self._legacy_clock = True
        except RuntimeError as exc:
            self.clock_warning = str(exc)
        except (OSError, ValueError):
            self.clock_warning = "Clock check failed. Retrying at the next sync."

    def _check_clock(self) -> None:
        link = self.connection
        started = time.monotonic()
        current = _read_reader_clock(link)
        elapsed = time.monotonic() - started
        if elapsed > 0.5:
            raise RuntimeError("Clock check delayed. Retrying at the next sync.")
        pc = datetime.now()
        if current is not None:
            drift = abs((pc.replace(microsecond=0) - current).total_seconds())
            if drift <= 2:
                return
            if drift > 120 or current.date() != pc.date():
                raise RuntimeError("Check PC time, then use Reader clock on Sync visits for a large correction.")

        # Aim for the next second boundary, allowing half the measured round trip.
        wait = 1 - pc.microsecond / 1_000_000 - elapsed / 2
        time.sleep(wait if wait > 0 else wait + 1)
        target = datetime.now() + timedelta(seconds=elapsed / 2 + .02)
        if not 2000 <= target.year <= 2099:
            raise RuntimeError("Check the date on this PC.")
        result = _clock_reply(link, f"CLOCK SYNC|{target:%Y-%m-%d %H:%M:%S}", b"RTC|SET|")
        if result == "DEFERRED":
            raise RuntimeError("Clock adjustment deferred. Retrying at the next sync.")
        if result != "OK":
            raise RuntimeError("Reader clock update failed. Check the DS3231.")
        # Firmware verifies the write immediately. Confirm that time advances too.
        time.sleep(1.15)
        actual = _read_reader_clock(link)
        if (actual is None or actual <= target.replace(microsecond=0)
                or abs((actual - datetime.now()).total_seconds()) > 1):
            raise RuntimeError("Could not verify reader time. Check the clock and its battery.")
        self.clock_updated = True


    def command(self, text: str) -> None:
        self.connection.write((text + "\n").encode("ascii"))
        self.connection.flush()

    def list_files(self) -> list[tuple[str, int]]:
        self.connection.reset_input_buffer()
        self.command("LIST")

        files: list[tuple[str, int]] = []
        deadline = time.monotonic() + 12

        while time.monotonic() < deadline:
            line = (
                self.connection.readline()
                .decode("utf-8", errors="replace")
                .strip()
            )

            if not line:
                continue

            if line == "END":
                return files

            if line.startswith("ERROR|"):
                raise RuntimeError(f"ESP32 responded: {line}")

            if line.startswith("FILE|"):
                parts = line.split("|")

                if len(parts) != 3:
                    continue

                name = parts[1].strip()

                try:
                    size = int(parts[2])
                except ValueError:
                    continue

                if parse_daily_filename(name) is not None and size >= 0:
                    files.append((name, size))

        raise TimeoutError(
            "Timed out while receiving the ESP32 file list."
        )

    def download_file(
        self,
        filename: str,
        expected_size: int,
    ) -> bytes:
        # Filenames are generated by the device in DD_MM_YYYY.csv format.
        if parse_daily_filename(filename) is None:
            raise ValueError(f"Invalid daily CSV filename: {filename!r}")

        self.connection.reset_input_buffer()
        self.command(f"GET|{filename}")

        header = (
            self.connection.readline()
            .decode("utf-8", errors="replace")
            .strip()
        )

        if header.startswith("ERROR|"):
            raise RuntimeError(
                f"ESP32 could not send {filename}: {header}"
            )

        parts = header.split("|")

        if (
            len(parts) != 3
            or parts[0] != "DATA"
            or parts[1] != filename
        ):
            raise RuntimeError(
                f"Unexpected file-transfer header: {header!r}"
            )

        try:
            size = int(parts[2])
        except ValueError as exc:
            raise RuntimeError(
                f"Invalid file size in transfer header: {header!r}"
            ) from exc

        if size < 0:
            raise RuntimeError(
                f"Invalid file size in transfer header: {header!r}"
            )

        # The ESP32 handles one command at a time, so the size in the DATA
        # header is authoritative. It may legitimately differ from the LIST
        # size if a card was scanned between LIST and GET; expected_size is
        # only a hint and is not enforced.

        received = bytearray()
        deadline = time.monotonic() + max(15.0, size / 2500.0)

        while len(received) < size:
            chunk = self.connection.read(
                min(4096, size - len(received))
            )

            if chunk:
                received.extend(chunk)
            elif time.monotonic() > deadline:
                raise TimeoutError(
                    f"Timed out receiving {filename}: "
                    f"{len(received)}/{size} bytes."
                )

        return bytes(received)


def _validated_visits(data: bytes, filename: str) -> list[tuple[str, ...]]:
    """Read canonical visit values, independent of CSV quoting and legacy headers."""
    day = parse_daily_filename(filename)
    if day is None:
        raise ValueError(f"Invalid daily CSV filename: {filename!r}")
    visits = []
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"{filename} is not valid UTF-8 CSV data."
        ) from exc

    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)

        if not reader.fieldnames:
            raise ValueError(f"{filename}: CSV is empty or has no header row.")

        header_map = _csv_header_map(reader.fieldnames)
        missing = [
            field for field in CSV_FIELDS
            if field not in header_map
        ]

        if missing:
            raise ValueError(
                f"{filename} is missing required CSV column(s): "
                f"{', '.join(missing)}"
            )

        for row in reader:
            location = f"{filename}: CSV line {reader.line_num}"
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{location} has the wrong number of columns.")

            _check_single_line(row, filename, reader.line_num)
            for field in ("roll no/usn no", "date", "in_time"):
                if not row[header_map[field]].strip():
                    raise ValueError(f"{location} has an empty {field} field.")
            if row[header_map["date"]].strip() != day.isoformat():
                raise ValueError(f"{location} has a date that does not match the filename.")
            for field in ("in_time", "out_time"):
                value = row[header_map[field]].strip()
                if value and not _VISIT_TIME.fullmatch(value):
                    raise ValueError(f"{location} has an invalid {field}.")
            # Compare section as immutable visit data, even across an eight-column upgrade.
            visits.append(tuple(row[header_map[field]].strip() if field in header_map else ""
                                for field in VISIT_FIELDS))
        return visits

    except csv.Error as exc:
        raise ValueError(
            f"{filename} contains malformed CSV data: {exc}"
        ) from exc


def validate_daily_csv(data: bytes, filename: str, *, saved: bytes | None = None) -> None:
    """The reader only appends visits or completes an existing checkout in place."""
    incoming = _validated_visits(data, filename)
    if not saved or saved == data:
        return
    try:
        previous = _validated_visits(saved, filename)
    except ValueError as exc:
        raise ValueError(f"{filename}: cannot verify the saved copy. Check it before syncing. {exc}") from exc

    if len(incoming) < len(previous):
        raise ValueError(f"{filename}: the reader has fewer visits. Kept the saved copy.")
    for number, (old, new) in enumerate(zip(previous, incoming), start=1):
        if any(a != b and not (field == "out_time" and not a)
               for field, a, b in zip(VISIT_FIELDS, old, new)):
            raise ValueError(f"{filename}: visit {number} conflicts with the saved copy. Kept the saved copy.")


BACKUP_LIMIT = 3


def _save_visit_versions(destination: Path, saved: bytes | None, data: bytes) -> None:
    """Keep three validated versions per day outside the daily CSV scan."""
    folder = destination.parent / "backups" / destination.stem
    folder.mkdir(parents=True, exist_ok=True)
    versions = sorted(folder.glob("[0-9]" * 10 + ".csv"))
    number = int(versions[-1].stem) if versions else 0
    latest = versions[-1].read_bytes() if versions else None
    # A previous attempt may have saved the backup but failed to replace the live file.
    # Avoid rotating the same two versions again on each retry.
    pending = () if latest == data else (saved, data)
    for content in pending:
        if not content or latest == content:
            continue
        number += 1
        target = folder / f"{number:010d}.csv"
        with TemporaryDirectory(dir=folder) as staging:
            temporary = Path(staging) / target.name
            temporary.write_bytes(content)
            temporary.replace(target)
        versions.append(target)
        latest = content
    for old in versions[:-BACKUP_LIMIT]:
        old.unlink()


class NoVisitFiles(ValueError):
    """The reader replied successfully but has no daily files yet."""


def sync_remote_csvs(
    protocol: DeviceProtocol, *, full: bool = False, verified: set[date] | None = None,
) -> tuple[int, int, int, list[str]]:
    """
    Download missing files and recheck the newest three, or every file in full mode.
    If provided, verified records only days actually checked and saved this run.

    A file whose content fails validation is not saved and does not stop the
    remaining files from syncing. Connection errors still abort the sync.

    Returns:
        (downloaded_count, refreshed_count, unchanged_count, failed)
        ``failed`` lists "file: reason" for files rejected by validation.
    """
    if verified is not None:
        verified.clear()
    remote_files = protocol.list_files()
    if isinstance(protocol, DeviceProtocol):
        protocol.sync_clock()

    if not remote_files:
        raise NoVisitFiles(
            "The ESP32 did not report any daily CSV files."
        )

    sorted_remote = sorted(
        remote_files,
        key=lambda item: parse_daily_filename(item[0]) or date.min,
    )

    newest_three = {
        name for name, _ in sorted_remote[-3:]
    }

    downloaded = 0
    unchanged = 0
    refreshed = 0
    failed: list[str] = []

    for filename, size in sorted_remote:
        destination = RAW_DIR / filename

        day = parse_daily_filename(filename)
        if day is None:
            failed.append(f"Invalid daily CSV filename: {filename!r}")
            continue

        must_check = (
            full
            or not destination.exists()
            or filename in newest_three
        )

        if not must_check:
            unchanged += 1
            continue

        data = protocol.download_file(filename, size)

        try:
            saved = destination.read_bytes() if destination.exists() else None
            validate_daily_csv(data, filename, saved=saved)
        except (OSError, ValueError) as exc:
            failed.append(str(exc))
            continue

        try:
            _save_visit_versions(destination, saved, data)
        except OSError as exc:
            failed.append(f"{filename}: backup failed. Check free space and folder permissions "
                          f"({exc.strerror or exc}).")
            continue

        if saved != data:
            try:
                with TemporaryDirectory(dir=destination.parent) as staging:
                    temporary = Path(staging) / filename
                    temporary.write_bytes(data)
                    temporary.replace(destination)
            except OSError as exc:
                failed.append(f"{filename}: could not be saved ({exc.strerror or exc})")
                continue

        if verified is not None:
            verified.add(day)
        if saved == data:
            unchanged += 1
        elif saved is not None:
            refreshed += 1
        else:
            downloaded += 1

    return downloaded, refreshed, unchanged, failed
