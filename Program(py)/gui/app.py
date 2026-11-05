import os
import ctypes
from datetime import datetime, timedelta
from tkinter import font as tkfont
import pandas as pd
import customtkinter as ctk

# ==========================================
# SETTINGS & CONFIGURATION
# ==========================================
VISIT_LOG_FILE = "visit_log.csv"
LOOKUP_FILE = "lookup.csv"
WINDOW_WIDTH = 1100
WINDOW_HEIGHT = 700
COUNT_ONE_VISIT_PER_PERSON = False

DEPARTMENTS = [
    "CS&E", "CV", "EC&E", "EEE", "ME", "ICBS", "AIML", "CSDS",
    "CSBS", "VLS", "BS", "HUM", "NON-TEACH", "MCA", "MBA"
]

# Preferred Google Fonts in order (falls back to Segoe UI if none are installed)
GOOGLE_FONTS = ["Inter", "Plus Jakarta Sans", "DM Sans", "Outfit", "Roboto", "Open Sans"]
FONT_FILES = ["Inter-Regular.ttf", "Inter-Bold.ttf", "PlusJakartaSans-Regular.ttf", "PlusJakartaSans-Bold.ttf"]

# ==========================================
# COLORS & FONTS (VSHA dark style)
# ==========================================
COLORS = {
    "bg": "#09090B",
    "card": "#121215",
    "border": "#27272A",
    "text": "#FAFAFA",
    "muted": "#A1A1AA",
    "accent": "#D4F839",
    "primary_bg": "#FAFAFA",
    "primary_fg": "#09090B",
    "primary_hover": "#E4E4E7",
    "ghost_hover": "#18181B",
}

FONT_FAMILY = "Inter"
FONTS = {
    "title": (FONT_FAMILY, 20, "bold"),
    "sidebar_title": (FONT_FAMILY, 16, "bold"),
    "stat_val": (FONT_FAMILY, 26, "bold"),
    "stat_lbl": (FONT_FAMILY, 12, "normal"),
    "header": (FONT_FAMILY, 11, "bold"),
    "body": (FONT_FAMILY, 13, "normal"),
    "bold": (FONT_FAMILY, 13, "bold"),
}


# ==========================================
# FONT & DATA HELPER FUNCTIONS
# ==========================================

# Load local .ttf Google Font files on Windows and pick the best installed Google Font
def setup_google_fonts():
    if os.name == "nt":
        for ttf in FONT_FILES:
            if os.path.exists(ttf):
                ctypes.windll.gdi32.AddFontResourceExW(os.path.abspath(ttf), 0x10, 0)
    installed = set(tkfont.families())
    chosen = "Segoe UI"
    for name in GOOGLE_FONTS:
        if name in installed:
            chosen = name
            break
    for key in FONTS:
        _, size, weight = FONTS[key]
        FONTS[key] = (chosen, size, weight)


# Read lookup.csv and visit_log.csv safely; return DataFrames and an error string if any
def load_csv_files():
    if not os.path.exists(LOOKUP_FILE):
        return None, None, f"Missing file: {LOOKUP_FILE}. Run make_sample_data.py first."
    if not os.path.exists(VISIT_LOG_FILE):
        return None, None, f"Missing file: {VISIT_LOG_FILE}. Run make_sample_data.py first."
    try:
        lookup_df = pd.read_csv(LOOKUP_FILE, dtype=str).fillna("")
        log_df = pd.read_csv(VISIT_LOG_FILE, dtype=str).fillna("")
    except Exception as e:
        return None, None, f"Error reading CSV files: {e}"
    if lookup_df.empty or log_df.empty:
        return None, None, "One of the CSV files is empty."
    return lookup_df, log_df, ""


# Pair each IN tap with the next OUT tap of the same USN on the selected date
def get_paired_visits(date_str, lookup_df, log_df):
    day_log = log_df[log_df["Date"] == date_str].sort_values("Time")
    lookup_map = lookup_df.set_index("USN").to_dict("index")
    visits = []
    open_visit_index = {}

    for _, row in day_log.iterrows():
        usn = row["USN"].strip()
        event = row["Event"].strip().upper()
        time_str = row["Time"].strip()
        info = lookup_map.get(usn, {
            "Name": "Unknown", "Department": "Unknown", "Class": "-", "Category": "Student"
        })

        if event == "IN":
            visits.append({
                "USN": usn,
                "Name": info["Name"],
                "Department": info["Department"],
                "Class": info["Class"],
                "Category": info["Category"],
                "In": time_str,
                "Out": "-"
            })
            open_visit_index[usn] = len(visits) - 1
        elif event == "OUT":
            if usn in open_visit_index:
                idx = open_visit_index.pop(usn)
                visits[idx]["Out"] = time_str
    return visits


# Count Faculty and Student visits per department for the Daily sheet
def calculate_daily_counts(visits):
    if COUNT_ONE_VISIT_PER_PERSON:
        seen = set()
        filtered = []
        for v in visits:
            if v["USN"] not in seen:
                seen.add(v["USN"])
                filtered.append(v)
        visits = filtered

    counts = {dept: {"Faculty": 0, "Student": 0, "Total": 0} for dept in DEPARTMENTS}
    for v in visits:
        dept = v["Department"]
        cat = "Faculty" if v["Category"].lower() == "faculty" else "Student"
        if dept not in counts:
            counts[dept] = {"Faculty": 0, "Student": 0, "Total": 0}
        counts[dept][cat] += 1
        counts[dept]["Total"] += 1

    rows = []
    tot_f, tot_s = 0, 0
    for dept in DEPARTMENTS:
        f_cnt = counts[dept]["Faculty"]
        s_cnt = counts[dept]["Student"]
        tot_f += f_cnt
        tot_s += s_cnt
        rows.append({"Department": dept, "Faculty": f_cnt, "Student": s_cnt, "Total": f_cnt + s_cnt})

    totals = {"Faculty": tot_f, "Student": tot_s, "Total": tot_f + tot_s}
    return rows, totals


# Build a clean table header and rows inside a CTkScrollableFrame using CTkLabel grid
def populate_table(scroll_frame, headers, rows, bold_last_row=False):
    for widget in scroll_frame.winfo_children():
        widget.destroy()

    for col_idx, text in enumerate(headers):
        scroll_frame.grid_columnconfigure(col_idx, weight=1)
        lbl = ctk.CTkLabel(
            scroll_frame, text=text.upper(), font=FONTS["header"],
            text_color=COLORS["muted"], anchor="w", padx=12, pady=8
        )
        lbl.grid(row=0, column=col_idx, sticky="ew")

    sep = ctk.CTkFrame(scroll_frame, height=1, fg_color=COLORS["border"])
    sep.grid(row=1, column=0, columnspan=len(headers), sticky="ew")

    if not rows:
        empty_lbl = ctk.CTkLabel(
            scroll_frame, text="No records found for this date.",
            font=FONTS["body"], text_color=COLORS["muted"], pady=24
        )
        empty_lbl.grid(row=2, column=0, columnspan=len(headers))
        return

    for row_idx, row_data in enumerate(rows):
        is_last = bold_last_row and (row_idx == len(rows) - 1)
        row_font = FONTS["bold"] if is_last else FONTS["body"]
        row_color = COLORS["accent"] if is_last else COLORS["text"]
        grid_r = 2 + row_idx * 2

        for col_idx, cell_value in enumerate(row_data):
            lbl = ctk.CTkLabel(
                scroll_frame, text=str(cell_value), font=row_font,
                text_color=row_color, anchor="w", padx=12, pady=8
            )
            lbl.grid(row=grid_r, column=col_idx, sticky="ew")

        line = ctk.CTkFrame(scroll_frame, height=1, fg_color=COLORS["border"])
        line.grid(row=grid_r + 1, column=0, columnspan=len(headers), sticky="ew")


# Write the 3-sheet Excel report (Daily sheet, Register, Class lists) for the given date
def export_to_excel(date_str, lookup_df, log_df):
    visits = get_paired_visits(date_str, lookup_df, log_df)
    dept_rows, totals = calculate_daily_counts(visits)

    wide_row = {"Date": date_str}
    for r in dept_rows:
        d = r["Department"]
        wide_row[f"{d} Faculty"] = r["Faculty"]
        wide_row[f"{d} Student"] = r["Student"]
    wide_row["Total Faculty"] = totals["Faculty"]
    wide_row["Total Student"] = totals["Student"]
    wide_row["Total"] = totals["Total"]
    df_daily = pd.DataFrame([wide_row])

    reg_list = [
        {
            "Name": v["Name"], "USN": v["USN"], "Department": v["Department"],
            "Class": v["Class"], "In": v["In"], "Out": v["Out"]
        }
        for v in visits
    ]
    df_reg = pd.DataFrame(reg_list, columns=["Name", "USN", "Department", "Class", "In", "Out"])

    classes = sorted([c for c in lookup_df["Class"].unique() if c and c != "-"])
    class_sheet_rows = []
    for cls_name in classes:
        class_sheet_rows.append({"Name": f"=== Class: {cls_name} ===", "USN": "", "In": "", "Out": ""})
        class_sheet_rows.append({"Name": "Name", "USN": "USN", "In": "In", "Out": "Out"})
        cls_visits = [
            v for v in visits
            if v["Class"] == cls_name and v["Category"].lower() == "student"
        ]
        if cls_visits:
            for v in cls_visits:
                class_sheet_rows.append({"Name": v["Name"], "USN": v["USN"], "In": v["In"], "Out": v["Out"]})
        else:
            class_sheet_rows.append({"Name": "(No visits)", "USN": "", "In": "", "Out": ""})
        class_sheet_rows.append({"Name": "", "USN": "", "In": "", "Out": ""})
    df_classes = pd.DataFrame(class_sheet_rows)

    filename = f"library_report_{date_str}.xlsx"
    with pd.ExcelWriter(filename, engine="openpyxl") as writer:
        df_daily.to_excel(writer, sheet_name="Daily sheet", index=False)
        df_reg.to_excel(writer, sheet_name="Register", index=False)
        df_classes.to_excel(writer, sheet_name="Class lists", index=False, header=False)
    return filename


# ==========================================
# MAIN APPLICATION WINDOW
# ==========================================
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        setup_google_fonts()
        ctk.set_appearance_mode("dark")
        self.title("Library Log")
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.configure(fg_color=COLORS["bg"])

        self.current_page = "Daily sheet"
        self.selected_class = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        self.sidebar = ctk.CTkFrame(
            self, width=210, corner_radius=0,
            fg_color=COLORS["card"], border_width=1, border_color=COLORS["border"]
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        title_lbl = ctk.CTkLabel(
            self.sidebar, text="Library Log",
            font=FONTS["sidebar_title"], text_color=COLORS["text"], anchor="w"
        )
        title_lbl.pack(fill="x", padx=20, pady=(24, 20))

        self.nav_buttons = {}
        for page_name in ["Daily sheet", "Register", "Class lists"]:
            btn = ctk.CTkButton(
                self.sidebar, text=page_name, font=FONTS["body"], anchor="w",
                height=38, corner_radius=8, fg_color="transparent",
                text_color=COLORS["muted"], hover_color=COLORS["ghost_hover"],
                command=lambda p=page_name: self.switch_page(p)
            )
            btn.pack(fill="x", padx=12, pady=3)
            self.nav_buttons[page_name] = btn

        # Right side container
        self.main_area = ctk.CTkFrame(self, fg_color=COLORS["bg"], corner_radius=0)
        self.main_area.grid(row=0, column=1, sticky="nsew", padx=28, pady=24)
        self.main_area.grid_columnconfigure(0, weight=1)
        self.main_area.grid_rowconfigure(2, weight=1)

        # Top bar (Page Title + Date controls + Export)
        self.topbar = ctk.CTkFrame(self.main_area, fg_color="transparent")
        self.topbar.grid(row=0, column=0, sticky="ew")
        self.topbar.grid_columnconfigure(0, weight=1)

        self.page_title_lbl = ctk.CTkLabel(
            self.topbar, text="", font=FONTS["title"], text_color=COLORS["text"]
        )
        self.page_title_lbl.grid(row=0, column=0, sticky="w")

        controls = ctk.CTkFrame(self.topbar, fg_color="transparent")
        controls.grid(row=0, column=1, sticky="e")

        self.prev_btn = ctk.CTkButton(
            controls, text="<", width=34, height=34, corner_radius=8,
            fg_color="transparent", border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], hover_color=COLORS["ghost_hover"],
            command=lambda: self.shift_date(-1)
        )
        self.prev_btn.pack(side="left", padx=3)

        self.date_entry = ctk.CTkEntry(
            controls, width=115, height=34, corner_radius=8,
            fg_color=COLORS["card"], border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], font=FONTS["body"], justify="center"
        )
        self.date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        self.date_entry.bind("<Return>", lambda event: self.refresh_page())
        self.date_entry.pack(side="left", padx=3)

        self.next_btn = ctk.CTkButton(
            controls, text=">", width=34, height=34, corner_radius=8,
            fg_color="transparent", border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], hover_color=COLORS["ghost_hover"],
            command=lambda: self.shift_date(1)
        )
        self.next_btn.pack(side="left", padx=3)

        self.today_btn = ctk.CTkButton(
            controls, text="Today", width=68, height=34, corner_radius=8,
            fg_color="transparent", border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], hover_color=COLORS["ghost_hover"],
            font=FONTS["body"], command=self.set_today
        )
        self.today_btn.pack(side="left", padx=6)

        self.export_btn = ctk.CTkButton(
            controls, text="Export Excel", width=115, height=34, corner_radius=8,
            fg_color=COLORS["primary_bg"], text_color=COLORS["primary_fg"],
            hover_color=COLORS["primary_hover"], font=FONTS["bold"],
            command=self.handle_export
        )
        self.export_btn.pack(side="left", padx=(6, 0))

        # Status message label
        self.status_lbl = ctk.CTkLabel(
            self.main_area, text="", font=FONTS["body"], text_color=COLORS["accent"], anchor="w"
        )
        self.status_lbl.grid(row=1, column=0, sticky="ew", pady=(6, 6))

        # Dynamic page content frame
        self.content = ctk.CTkFrame(self.main_area, fg_color="transparent")
        self.content.grid(row=2, column=0, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(1, weight=1)

        self.switch_page("Daily sheet")

    # Change active page and highlight its sidebar button
    def switch_page(self, page_name):
        self.current_page = page_name
        self.status_lbl.configure(text="")
        for name, btn in self.nav_buttons.items():
            if name == page_name:
                btn.configure(fg_color=COLORS["ghost_hover"], text_color=COLORS["accent"], font=FONTS["bold"])
            else:
                btn.configure(fg_color="transparent", text_color=COLORS["muted"], font=FONTS["body"])
        self.refresh_page()

    # Move the date field backward or forward by the given number of days
    def shift_date(self, days):
        try:
            current = datetime.strptime(self.date_entry.get().strip(), "%Y-%m-%d")
        except ValueError:
            current = datetime.now()
        new_date = (current + timedelta(days=days)).strftime("%Y-%m-%d")
        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, new_date)
        self.status_lbl.configure(text="")
        self.refresh_page()

    # Reset the date field to today's date
    def set_today(self):
        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        self.status_lbl.configure(text="")
        self.refresh_page()

    # Export the Excel report and display the saved filename
    def handle_export(self):
        lookup_df, log_df, err = load_csv_files()
        if err:
            self.status_lbl.configure(text=err)
            return
        date_str = self.date_entry.get().strip()
        try:
            filename = export_to_excel(date_str, lookup_df, log_df)
            self.status_lbl.configure(text=f"Saved Excel report: {filename}")
        except Exception as e:
            self.status_lbl.configure(text=f"Export failed: {e}")

    # Rebuild the current page with data for the selected date
    def refresh_page(self):
        for w in self.content.winfo_children():
            w.destroy()

        self.page_title_lbl.configure(text=self.current_page)
        date_str = self.date_entry.get().strip()
        lookup_df, log_df, err = load_csv_files()

        if err:
            msg = ctk.CTkLabel(self.content, text=err, font=FONTS["body"], text_color=COLORS["muted"], pady=40)
            msg.grid(row=0, column=0)
            return

        visits = get_paired_visits(date_str, lookup_df, log_df)

        if self.current_page == "Daily sheet":
            dept_rows, totals = calculate_daily_counts(visits)
            cards_frame = ctk.CTkFrame(self.content, fg_color="transparent")
            cards_frame.grid(row=0, column=0, sticky="ew", pady=(0, 14))
            for i, (label, val) in enumerate([
                ("Total visits", totals["Total"]),
                ("Students", totals["Student"]),
                ("Faculty", totals["Faculty"])
            ]):
                cards_frame.grid_columnconfigure(i, weight=1)
                card = ctk.CTkFrame(
                    cards_frame, fg_color=COLORS["card"], corner_radius=8,
                    border_width=1, border_color=COLORS["border"]
                )
                card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 8, 0))
                ctk.CTkLabel(card, text=label, font=FONTS["stat_lbl"], text_color=COLORS["muted"]).pack(anchor="w", padx=16, pady=(12, 2))
                ctk.CTkLabel(card, text=str(val), font=FONTS["stat_val"], text_color=COLORS["text"]).pack(anchor="w", padx=16, pady=(0, 12))

            table = ctk.CTkScrollableFrame(
                self.content, fg_color=COLORS["card"], corner_radius=8,
                border_width=1, border_color=COLORS["border"]
            )
            table.grid(row=1, column=0, sticky="nsew")
            t_rows = [[r["Department"], r["Faculty"], r["Student"], r["Total"]] for r in dept_rows]
            t_rows.append(["Total", totals["Faculty"], totals["Student"], totals["Total"]])
            populate_table(table, ["Department", "Faculty", "Student", "Total"], t_rows, bold_last_row=True)

        elif self.current_page == "Register":
            table = ctk.CTkScrollableFrame(
                self.content, fg_color=COLORS["card"], corner_radius=8,
                border_width=1, border_color=COLORS["border"]
            )
            table.grid(row=1, column=0, sticky="nsew")
            t_rows = [[v["Name"], v["USN"], v["Department"], v["Class"], v["In"], v["Out"]] for v in visits]
            populate_table(table, ["Name", "USN", "Department", "Class", "In", "Out"], t_rows)

        elif self.current_page == "Class lists":
            classes = sorted([c for c in lookup_df["Class"].unique() if c and c != "-"])
            if not classes:
                classes = ["No classes"]
            if self.selected_class not in classes:
                self.selected_class = classes[0]

            bar = ctk.CTkFrame(self.content, fg_color="transparent")
            bar.grid(row=0, column=0, sticky="ew", pady=(0, 14))
            ctk.CTkLabel(bar, text="Select Class:", font=FONTS["body"], text_color=COLORS["muted"]).pack(side="left", padx=(0, 10))

            dropdown = ctk.CTkOptionMenu(
                bar, values=classes, width=160, height=34, corner_radius=8,
                fg_color=COLORS["card"], button_color=COLORS["border"],
                button_hover_color=COLORS["ghost_hover"], text_color=COLORS["text"],
                font=FONTS["body"], command=self.on_class_change
            )
            dropdown.set(self.selected_class)
            dropdown.pack(side="left")

            table = ctk.CTkScrollableFrame(
                self.content, fg_color=COLORS["card"], corner_radius=8,
                border_width=1, border_color=COLORS["border"]
            )
            table.grid(row=1, column=0, sticky="nsew")
            filtered = [
                [v["Name"], v["USN"], v["In"], v["Out"]]
                for v in visits
                if v["Class"] == self.selected_class and v["Category"].lower() == "student"
            ]
            populate_table(table, ["Name", "USN", "In", "Out"], filtered)

    # Update the selected class from the dropdown and redraw the Class lists table
    def on_class_change(self, choice):
        self.selected_class = choice
        self.refresh_page()


if __name__ == "__main__":
    app = App()
    app.mainloop()
