import os
import ctypes
from datetime import datetime, timedelta
from tkinter import font as tkfont
import pandas as pd
import customtkinter as ctk


# ==============================================================================
# 1. SETTINGS, TYPOGRAPHY & THEME CONFIGURATION (WHITE / BLACK / ELECTRIC LIME)
# ==============================================================================
VISIT_LOG_FILE = "visit_log.csv"
LOOKUP_FILE = "lookup.csv"
WINDOW_WIDTH = 1160
WINDOW_HEIGHT = 740
COUNT_ONE_VISIT_PER_PERSON = False

DEPARTMENTS = [
    "CS&E", "CV", "EC&E", "EEE", "ME", "ICBS", "AIML", "CSDS",
    "CSBS", "VLS", "BS", "HUM", "NON-TEACH", "MCA", "MBA"
]

# Prioritized modern UI and tabular monospace fonts
POPULAR_UI_FONTS = [
    "Plus Jakarta Sans", "Inter", "SF Pro Display", "Geist",
    "Outfit", "DM Sans", "Segoe UI Variable Display", "Segoe UI"
]
POPULAR_MONO_FONTS = [
    "JetBrains Mono", "SF Mono", "Fira Code", "Cascadia Code", "Consolas"
]
FONT_FILES = [
    "PlusJakartaSans-Regular.ttf", "PlusJakartaSans-Medium.ttf",
    "PlusJakartaSans-Bold.ttf", "Inter-Regular.ttf", "Inter-Bold.ttf",
    "JetBrainsMono-Regular.ttf"
]

# High-Contrast Obsidian Black / Crisp White / Electric Lime Palette
COLORS = {
    "bg": "#060608",              # Deepest obsidian canvas
    "sidebar": "#0B0B0E",         # Slightly elevated obsidian sidebar
    "card": "#101014",            # Primary surface card
    "card_hover": "#16161C",      # Elevated card state
    "row_even": "#101014",        # Table even row surface
    "row_odd": "#131318",         # Subtle zebra striping for readability
    "row_hover": "#1B1C17",       # Subtle lime-tinted charcoal on row hover
    "border": "#222228",          # Hairline structural border
    "border_focus": "#CCFF00",    # Electric lime active border
    "text": "#FFFFFF",            # Pure crisp white primary text
    "text_secondary": "#E4E4E7",  # High-legibility off-white
    "muted": "#71717A",           # Neutral zinc muted text
    "accent": "#CCFF00",          # Pure Electric Lime
    "accent_hover": "#D9FF33",    # Brightened lime for hover states
    "accent_soft": "#1E240B",     # Deep translucent-style lime tint surface
    "accent_fg": "#050505",       # Pitch black text on electric lime buttons
    "white_btn": "#FFFFFF",       # Pure white secondary CTA
    "white_btn_hover": "#E4E4E7", # Softened white hover
    "ghost_hover": "#18181F",     # Subtle dark button hover
    "danger": "#FF453A",          # Apple HIG system red for errors
}

FONT_FAMILY = "Plus Jakarta Sans"
MONO_FAMILY = "Consolas"

FONTS = {
    "title": (FONT_FAMILY, 24, "bold"),
    "subtitle": (FONT_FAMILY, 12, "normal"),
    "sidebar_brand": (FONT_FAMILY, 18, "bold"),
    "sidebar_tag": (FONT_FAMILY, 10, "bold"),
    "nav": (FONT_FAMILY, 13, "normal"),
    "nav_active": (FONT_FAMILY, 13, "bold"),
    "stat_val": (FONT_FAMILY, 32, "bold"),
    "stat_lbl": (FONT_FAMILY, 11, "bold"),
    "header": (FONT_FAMILY, 11, "bold"),
    "body": (FONT_FAMILY, 13, "normal"),
    "bold": (FONT_FAMILY, 13, "bold"),
    "mono": (MONO_FAMILY, 12, "normal"),
    "mono_bold": (MONO_FAMILY, 12, "bold"),
}


# ==============================================================================
# ==============================================================================
#
# 2. APPLE-STYLE PHYSICS & ANIMATION ENGINE (DECOUPLED FROM MAIN APPLICATION)
#
#    This module implements:
#      - 60 FPS non-blocking frame scheduler via Tkinter's native `.after()`
#      - Damped harmonic spring oscillator (Apple CASpringAnimation model)
#      - Quintic & Cubic Bezier easing functions
#      - Real-time RGB Hex color space linear interpolation
#      - Numeric counter roll-up animations & staggered table cascades
#      - Interactive micro-interaction bindings (hover glow, press feedback)
#
# ==============================================================================
# ==============================================================================

class EasingMath:
    """Pure mathematical easing and color interpolation utilities."""

    @staticmethod
    def ease_out_quint(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return 1.0 - pow(1.0 - t, 5)

    @staticmethod
    def ease_out_cubic(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return 1.0 - pow(1.0 - t, 3)

    @staticmethod
    def ease_in_out_cubic(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return 4.0 * t * t * t if t < 0.5 else 1.0 - pow(-2.0 * t + 2.0, 3) / 2.0

    @staticmethod
    def hex_to_rgb(hex_str: str) -> tuple:
        h = hex_str.lstrip("#")
        if len(h) != 6:
            return (16, 16, 20)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

    @staticmethod
    def rgb_to_hex(rgb: tuple) -> str:
        r, g, b = [max(0, min(255, int(round(c)))) for c in rgb]
        return f"#{r:02x}{g:02x}{b:02x}"

    @classmethod
    def lerp_color(cls, hex_start: str, hex_end: str, t: float) -> str:
        t = max(0.0, min(1.0, t))
        r1, g1, b1 = cls.hex_to_rgb(hex_start)
        r2, g2, b2 = cls.hex_to_rgb(hex_end)
        return cls.rgb_to_hex((
            r1 + (r2 - r1) * t,
            g1 + (g2 - g1) * t,
            b1 + (b2 - b1) * t
        ))


class SpringSimulator:
    """
    Second-order damped harmonic oscillator modeling Apple's SwiftUI spring().
    Integrates position and velocity using semi-implicit Euler steps.
    """

    def __init__(self, initial_value: float, stiffness: float = 320.0, damping: float = 26.0):
        self.position = float(initial_value)
        self.target = float(initial_value)
        self.velocity = 0.0
        self.stiffness = float(stiffness)
        self.damping = float(damping)

    def set_target(self, new_target: float):
        self.target = float(new_target)

    def step(self, dt: float = 0.016) -> tuple:
        displacement = self.position - self.target
        spring_force = -self.stiffness * displacement
        damping_force = -self.damping * self.velocity
        acceleration = spring_force + damping_force

        self.velocity += acceleration * dt
        self.position += self.velocity * dt

        is_at_rest = abs(displacement) < 0.35 and abs(self.velocity) < 1.5
        if is_at_rest:
            self.position = self.target
            self.velocity = 0.0
        return self.position, is_at_rest


class AppleMotionEngine:
    """
    Centralized non-blocking animation coordinator for CustomTkinter widgets.
    Safely manages active tweens, spring physics loops, and widget lifecycles.
    """

    FRAME_MS = 16  # ~60 FPS

    def __init__(self, root_widget: ctk.CTk):
        self.root = root_widget
        self._active_jobs = {}
        self._springs = {}
        self._widget_colors = {}

    def cancel_job(self, key: str):
        """Cancel a scheduled animation loop by its unique key."""
        job_id = self._active_jobs.pop(key, None)
        if job_id is not None:
            try:
                self.root.after_cancel(job_id)
            except Exception:
                pass

    def cancel_prefix(self, prefix: str):
        """Cancel all running animations whose keys start with `prefix`."""
        keys = [k for k in list(self._active_jobs.keys()) if k.startswith(prefix)]
        for k in keys:
            self.cancel_job(k)

    @staticmethod
    def _widget_alive(widget) -> bool:
        try:
            return bool(widget and widget.winfo_exists())
        except Exception:
            return False

    def tween_color(
        self,
        widget,
        attribute: str,
        start_hex: str,
        end_hex: str,
        duration_ms: int = 220,
        easing=EasingMath.ease_out_cubic,
        job_key: str = None
    ):
        """Smoothly interpolate any color property (`fg_color`, `border_color`, `text_color`)."""
        if not self._widget_alive(widget):
            return

        key = job_key or f"color_{id(widget)}_{attribute}"
        self.cancel_job(key)

        current_tracked = self._widget_colors.get((id(widget), attribute), start_hex)
        start_color = current_tracked if current_tracked.startswith("#") else start_hex

        steps = max(1, duration_ms // self.FRAME_MS)
        step_idx = 0

        def _tick():
            nonlocal step_idx
            if not self._widget_alive(widget):
                self._active_jobs.pop(key, None)
                return

            step_idx += 1
            progress = easing(step_idx / steps)
            blended = EasingMath.lerp_color(start_color, end_hex, progress)
            self._widget_colors[(id(widget), attribute)] = blended

            try:
                widget.configure(**{attribute: blended})
            except Exception:
                self._active_jobs.pop(key, None)
                return

            if step_idx < steps:
                self._active_jobs[key] = self.root.after(self.FRAME_MS, _tick)
            else:
                self._active_jobs.pop(key, None)

        _tick()

    def spring_place_y(
        self,
        widget,
        target_y: float,
        x_pos: float = 6.0,
        stiffness: float = 340.0,
        damping: float = 26.0,
        job_key: str = "sidebar_pill_spring"
    ):
        """Drive a widget's vertical `.place(y=...)` coordinate via damped spring physics."""
        if not self._widget_alive(widget):
            return

        self.cancel_job(job_key)
        spring = self._springs.get(job_key)
        if spring is None:
            spring = SpringSimulator(target_y, stiffness=stiffness, damping=damping)
            self._springs[job_key] = spring
        else:
            spring.stiffness = stiffness
            spring.damping = damping
            spring.set_target(target_y)

        def _physics_tick():
            if not self._widget_alive(widget):
                self._active_jobs.pop(job_key, None)
                return

            pos_y, settled = spring.step(self.FRAME_MS / 1000.0)
            try:
                widget.place(x=x_pos, y=round(pos_y, 1))
            except Exception:
                self._active_jobs.pop(job_key, None)
                return

            if not settled:
                self._active_jobs[job_key] = self.root.after(self.FRAME_MS, _physics_tick)
            else:
                self._active_jobs.pop(job_key, None)

        _physics_tick()

    def animate_counter(
        self,
        label_widget,
        target_value: int,
        duration_ms: int = 580,
        job_key: str = None
    ):
        """Roll a numeric CTkLabel smoothly from 0 up to `target_value` with quintic ease-out."""
        if not self._widget_alive(label_widget):
            return

        key = job_key or f"counter_{id(label_widget)}"
        self.cancel_job(key)

        steps = max(1, duration_ms // self.FRAME_MS)
        step_idx = 0

        def _tick():
            nonlocal step_idx
            if not self._widget_alive(label_widget):
                self._active_jobs.pop(key, None)
                return

            step_idx += 1
            eased = EasingMath.ease_out_quint(step_idx / steps)
            current_num = int(round(target_value * eased))
            try:
                label_widget.configure(text=f"{current_num:,}")
            except Exception:
                self._active_jobs.pop(key, None)
                return

            if step_idx < steps:
                self._active_jobs[key] = self.root.after(self.FRAME_MS, _tick)
            else:
                label_widget.configure(text=f"{target_value:,}")
                self._active_jobs.pop(key, None)

        _tick()

    def cascade_labels_fade_in(
        self,
        row_label_groups: list,
        start_hex: str,
        stagger_ms: int = 18,
        fade_ms: int = 240,
        prefix: str = "table_cascade"
    ):
        """
        Stagger-fade rows of CTkLabels from background obsidian into their target text color.
        Caps animated rows at 28 so massive datasets remain instantaneous and responsive.
        """
        self.cancel_prefix(prefix)
        max_animated_rows = 28

        for r_idx, (labels, target_hex) in enumerate(row_label_groups):
            if r_idx >= max_animated_rows:
                for lbl in labels:
                    if self._widget_alive(lbl):
                        lbl.configure(text_color=target_hex)
                continue

            for lbl in labels:
                if self._widget_alive(lbl):
                    lbl.configure(text_color=start_hex)

            delay = r_idx * stagger_ms
            sched_key = f"{prefix}_sched_{r_idx}"

            def _launch_row(lbl_list=labels, end_c=target_hex, row_i=r_idx):
                steps = max(1, fade_ms // self.FRAME_MS)
                step_i = 0
                anim_key = f"{prefix}_row_{row_i}"

                def _step_row():
                    nonlocal step_i
                    step_i += 1
                    t = EasingMath.ease_out_cubic(step_i / steps)
                    c = EasingMath.lerp_color(start_hex, end_c, t)
                    alive_any = False
                    for w in lbl_list:
                        if self._widget_alive(w):
                            alive_any = True
                            w.configure(text_color=c)
                    if alive_any and step_i < steps:
                        self._active_jobs[anim_key] = self.root.after(self.FRAME_MS, _step_row)
                    else:
                        self._active_jobs.pop(anim_key, None)

                _step_row()

            self._active_jobs[sched_key] = self.root.after(delay, _launch_row)

    def bind_card_elevation(
        self,
        card_frame,
        base_bg: str = COLORS["card"],
        hover_bg: str = COLORS["card_hover"],
        base_border: str = COLORS["border"],
        hover_border: str = COLORS["border_focus"]
    ):
        """Attach smooth Apple-like surface & border glow transitions when hovering a card."""
        def _on_enter(_event=None):
            self.tween_color(card_frame, "fg_color", base_bg, hover_bg, duration_ms=200)
            self.tween_color(card_frame, "border_color", base_border, hover_border, duration_ms=220)

        def _on_leave(_event=None):
            self.tween_color(card_frame, "fg_color", hover_bg, base_bg, duration_ms=260)
            self.tween_color(card_frame, "border_color", hover_border, base_border, duration_ms=280)

        card_frame.bind("<Enter>", _on_enter)
        card_frame.bind("<Leave>", _on_leave)
        for child in card_frame.winfo_children():
            child.bind("<Enter>", _on_enter)

    def bind_button_glide(
        self,
        button_widget,
        base_bg: str,
        hover_bg: str,
        base_border: str = None,
        hover_border: str = None
    ):
        """Attach smooth color interpolation to CTkButtons on pointer enter/leave/press."""
        def _enter(_e=None):
            self.tween_color(button_widget, "fg_color", base_bg, hover_bg, duration_ms=170)
            if base_border and hover_border:
                self.tween_color(button_widget, "border_color", base_border, hover_border, duration_ms=170)

        def _leave(_e=None):
            self.tween_color(button_widget, "fg_color", hover_bg, base_bg, duration_ms=220)
            if base_border and hover_border:
                self.tween_color(button_widget, "border_color", hover_border, base_border, duration_ms=220)

        button_widget.bind("<Enter>", _enter, add="+")
        button_widget.bind("<Leave>", _leave, add="+")


# ==============================================================================
# ==============================================================================
#
# 3. FONT LOADER & DATA PROCESSING HELPER FUNCTIONS
#
# ==============================================================================
# ==============================================================================

def setup_google_fonts():
    """Load local .ttf files on Windows and select the best installed geometric UI & Mono fonts."""
    if os.name == "nt":
        for ttf in FONT_FILES:
            if os.path.exists(ttf):
                try:
                    ctypes.windll.gdi32.AddFontResourceExW(os.path.abspath(ttf), 0x10, 0)
                except Exception:
                    pass

    installed = set(tkfont.families())

    chosen_ui = "Segoe UI"
    for name in POPULAR_UI_FONTS:
        if name in installed:
            chosen_ui = name
            break

    chosen_mono = "Consolas"
    for name in POPULAR_MONO_FONTS:
        if name in installed:
            chosen_mono = name
            break

    for key, (fam, size, weight) in list(FONTS.items()):
        target_fam = chosen_mono if "mono" in key else chosen_ui
        FONTS[key] = (target_fam, size, weight)


def load_csv_files():
    """Read lookup.csv and visit_log.csv safely; return DataFrames and an error string if any."""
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


def get_paired_visits(date_str, lookup_df, log_df):
    """Pair each IN tap with the next OUT tap of the same USN on the selected date."""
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


def calculate_daily_counts(visits):
    """Count Faculty and Student visits per department for the Daily sheet."""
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


def populate_table(scroll_frame, headers, rows, motion: AppleMotionEngine, bold_last_row=False, mono_cols=None):
    """
    Build a high-contrast table inside a CTkScrollableFrame with interactive row hover
    highlights and staggered cascade fade-in animations via `AppleMotionEngine`.
    """
    mono_cols = mono_cols or set()
    for widget in scroll_frame.winfo_children():
        widget.destroy()

    scroll_frame.grid_columnconfigure(0, weight=1)

    # Header bar
    header_bar = ctk.CTkFrame(scroll_frame, fg_color=COLORS["sidebar"], corner_radius=6)
    header_bar.grid(row=0, column=0, sticky="ew", padx=4, pady=(2, 6))

    for col_idx, text in enumerate(headers):
        header_bar.grid_columnconfigure(col_idx, weight=1, uniform="table_col")
        lbl = ctk.CTkLabel(
            header_bar, text=text.upper(), font=FONTS["header"],
            text_color=COLORS["muted"], anchor="w", padx=14, pady=10
        )
        lbl.grid(row=0, column=col_idx, sticky="ew")

    if not rows:
        empty_lbl = ctk.CTkLabel(
            scroll_frame, text="No records found for this date.",
            font=FONTS["body"], text_color=COLORS["muted"], pady=36
        )
        empty_lbl.grid(row=1, column=0, sticky="ew")
        return

    cascade_groups = []

    for row_idx, row_data in enumerate(rows):
        is_last = bold_last_row and (row_idx == len(rows) - 1)
        base_row_bg = COLORS["accent_soft"] if is_last else (
            COLORS["row_even"] if row_idx % 2 == 0 else COLORS["row_odd"]
        )
        target_text_color = COLORS["accent"] if is_last else COLORS["text"]

        row_frame = ctk.CTkFrame(
            scroll_frame,
            fg_color=base_row_bg,
            corner_radius=6,
            border_width=1 if is_last else 0,
            border_color=COLORS["accent"] if is_last else base_row_bg
        )
        row_frame.grid(row=row_idx + 1, column=0, sticky="ew", padx=4, pady=2)

        row_labels = []
        for col_idx, cell_value in enumerate(row_data):
            row_frame.grid_columnconfigure(col_idx, weight=1, uniform="table_col")
            if is_last:
                cell_font = FONTS["mono_bold"] if col_idx in mono_cols else FONTS["bold"]
            else:
                cell_font = FONTS["mono"] if col_idx in mono_cols else FONTS["body"]

            lbl = ctk.CTkLabel(
                row_frame, text=str(cell_value), font=cell_font,
                text_color=COLORS["card"], anchor="w", padx=14, pady=9
            )
            lbl.grid(row=0, column=col_idx, sticky="ew")
            row_labels.append(lbl)

        if not is_last:
            def _bind_row_hover(rf=row_frame, bg0=base_row_bg):
                def _on_in(_e=None):
                    motion.tween_color(rf, "fg_color", bg0, COLORS["row_hover"], duration_ms=150)

                def _on_out(_e=None):
                    motion.tween_color(rf, "fg_color", COLORS["row_hover"], bg0, duration_ms=210)

                rf.bind("<Enter>", _on_in)
                rf.bind("<Leave>", _on_out)
                for ch in rf.winfo_children():
                    ch.bind("<Enter>", _on_in)
                    ch.bind("<Leave>", _on_out)

            _bind_row_hover()

        cascade_groups.append((row_labels, target_text_color))

    motion.cascade_labels_fade_in(cascade_groups, start_hex=COLORS["card"], stagger_ms=16, fade_ms=240)


def export_to_excel(date_str, lookup_df, log_df):
    """Write the 3-sheet Excel report (Daily sheet, Register, Class lists) for the given date."""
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


# ==============================================================================
# ==============================================================================
#
# 4. MAIN APPLICATION WINDOW & UI LAYOUT
#
# ==============================================================================
# ==============================================================================

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        setup_google_fonts()
        ctk.set_appearance_mode("dark")
        self.title("Library Log")
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.minsize(960, 620)
        self.configure(fg_color=COLORS["bg"])

        # Initialize the decoupled Apple Physics & Motion Engine
        self.motion = AppleMotionEngine(self)

        self.current_page = "Daily sheet"
        self.selected_class = None

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ----------------------------------------------------------------------
        # Sidebar Navigation (Obsidian Surface + Spring-Animated Lime Indicator)
        # ----------------------------------------------------------------------
        self.sidebar = ctk.CTkFrame(
            self, width=230, corner_radius=0,
            fg_color=COLORS["sidebar"], border_width=1, border_color=COLORS["border"]
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        brand_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand_frame.pack(fill="x", padx=20, pady=(28, 22))

        lime_dot = ctk.CTkFrame(
            brand_frame, width=10, height=10, corner_radius=5, fg_color=COLORS["accent"]
        )
        lime_dot.pack(side="left", padx=(0, 10))

        title_lbl = ctk.CTkLabel(
            brand_frame, text="LIBRARY LOG",
            font=FONTS["sidebar_brand"], text_color=COLORS["text"], anchor="w"
        )
        title_lbl.pack(side="left")

        nav_section_lbl = ctk.CTkLabel(
            self.sidebar, text="WORKSPACE",
            font=FONTS["sidebar_tag"], text_color=COLORS["muted"], anchor="w"
        )
        nav_section_lbl.pack(fill="x", padx=22, pady=(4, 8))

        self.nav_container = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.nav_container.pack(fill="x", padx=12)

        # Spring-driven vertical Electric Lime active pill indicator
        self.active_pill = ctk.CTkFrame(
            self.nav_container, width=4, height=22, corner_radius=2, fg_color=COLORS["accent"]
        )
        self.active_pill.place(x=4, y=10)

        self.nav_buttons = {}
        self.nav_pages = ["Daily sheet", "Register", "Class lists"]
        for idx, page_name in enumerate(self.nav_pages):
            btn = ctk.CTkButton(
                self.nav_container, text=f"   {page_name}", font=FONTS["nav"], anchor="w",
                height=42, corner_radius=8, fg_color="transparent",
                text_color=COLORS["muted"], hover_color=COLORS["ghost_hover"],
                command=lambda p=page_name: self.switch_page(p)
            )
            btn.pack(fill="x", padx=(10, 4), pady=3)
            self.nav_buttons[page_name] = btn

        self.active_pill.lift()

        # ----------------------------------------------------------------------
        # Right-Side Main Area
        # ----------------------------------------------------------------------
        self.main_area = ctk.CTkFrame(self, fg_color=COLORS["bg"], corner_radius=0)
        self.main_area.grid(row=0, column=1, sticky="nsew", padx=32, pady=28)
        self.main_area.grid_columnconfigure(0, weight=1)
        self.main_area.grid_rowconfigure(2, weight=1)

        # Top Bar (Title + Date Controls + Lime Export Button)
        self.topbar = ctk.CTkFrame(self.main_area, fg_color="transparent")
        self.topbar.grid(row=0, column=0, sticky="ew")
        self.topbar.grid_columnconfigure(0, weight=1)

        title_stack = ctk.CTkFrame(self.topbar, fg_color="transparent")
        title_stack.grid(row=0, column=0, sticky="w")

        self.page_title_lbl = ctk.CTkLabel(
            title_stack, text="", font=FONTS["title"], text_color=COLORS["text"], anchor="w"
        )
        self.page_title_lbl.pack(anchor="w")

        self.page_sub_lbl = ctk.CTkLabel(
            title_stack, text="Real-time attendance & check-in telemetry",
            font=FONTS["subtitle"], text_color=COLORS["muted"], anchor="w"
        )
        self.page_sub_lbl.pack(anchor="w", pady=(2, 0))

        controls = ctk.CTkFrame(self.topbar, fg_color="transparent")
        controls.grid(row=0, column=1, sticky="e")

        self.prev_btn = ctk.CTkButton(
            controls, text="‹", width=36, height=36, corner_radius=8,
            fg_color=COLORS["card"], border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], hover_color=COLORS["ghost_hover"],
            font=FONTS["bold"], command=lambda: self.shift_date(-1)
        )
        self.prev_btn.pack(side="left", padx=3)
        self.motion.bind_button_glide(
            self.prev_btn, COLORS["card"], COLORS["ghost_hover"],
            COLORS["border"], COLORS["accent"]
        )

        self.date_entry = ctk.CTkEntry(
            controls, width=122, height=36, corner_radius=8,
            fg_color=COLORS["card"], border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], font=FONTS["mono_bold"], justify="center"
        )
        self.date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        self.date_entry.bind("<Return>", lambda event: self.refresh_page())
        self.date_entry.bind(
            "<FocusIn>",
            lambda _e: self.motion.tween_color(
                self.date_entry, "border_color", COLORS["border"], COLORS["accent"], 180
            )
        )
        self.date_entry.bind(
            "<FocusOut>",
            lambda _e: self.motion.tween_color(
                self.date_entry, "border_color", COLORS["accent"], COLORS["border"], 220
            )
        )
        self.date_entry.pack(side="left", padx=4)

        self.next_btn = ctk.CTkButton(
            controls, text="›", width=36, height=36, corner_radius=8,
            fg_color=COLORS["card"], border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], hover_color=COLORS["ghost_hover"],
            font=FONTS["bold"], command=lambda: self.shift_date(1)
        )
        self.next_btn.pack(side="left", padx=3)
        self.motion.bind_button_glide(
            self.next_btn, COLORS["card"], COLORS["ghost_hover"],
            COLORS["border"], COLORS["accent"]
        )

        self.today_btn = ctk.CTkButton(
            controls, text="Today", width=74, height=36, corner_radius=8,
            fg_color=COLORS["card"], border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], hover_color=COLORS["ghost_hover"],
            font=FONTS["bold"], command=self.set_today
        )
        self.today_btn.pack(side="left", padx=6)
        self.motion.bind_button_glide(
            self.today_btn, COLORS["card"], COLORS["ghost_hover"],
            COLORS["border"], COLORS["accent"]
        )

        self.export_btn = ctk.CTkButton(
            controls, text="Export Excel", width=126, height=36, corner_radius=8,
            fg_color=COLORS["accent"], text_color=COLORS["accent_fg"],
            hover_color=COLORS["accent_hover"], font=FONTS["bold"],
            command=self.handle_export
        )
        self.export_btn.pack(side="left", padx=(6, 0))
        self.motion.bind_button_glide(
            self.export_btn, COLORS["accent"], COLORS["accent_hover"]
        )

        # Status Banner Label
        self.status_lbl = ctk.CTkLabel(
            self.main_area, text="", font=FONTS["bold"], text_color=COLORS["accent"], anchor="w"
        )
        self.status_lbl.grid(row=1, column=0, sticky="ew", pady=(8, 6))

        # Dynamic Page Content Container
        self.content = ctk.CTkFrame(self.main_area, fg_color="transparent")
        self.content.grid(row=2, column=0, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(1, weight=1)

        self.switch_page("Daily sheet")

    def switch_page(self, page_name):
        """Switch active page, animate the sidebar spring indicator, and cross-fade nav tabs."""
        self.current_page = page_name
        self.status_lbl.configure(text="")

        page_idx = self.nav_pages.index(page_name) if page_name in self.nav_pages else 0
        target_pill_y = 3 + page_idx * 48 + 10
        self.motion.spring_place_y(
            self.active_pill, target_y=target_pill_y, x_pos=4.0, stiffness=340.0, damping=25.0
        )
        self.active_pill.lift()

        for name, btn in self.nav_buttons.items():
            if name == page_name:
                btn.configure(font=FONTS["nav_active"])
                self.motion.tween_color(btn, "fg_color", COLORS["sidebar"], COLORS["ghost_hover"], 200)
                self.motion.tween_color(btn, "text_color", COLORS["muted"], COLORS["accent"], 200)
            else:
                btn.configure(font=FONTS["nav"])
                self.motion.tween_color(btn, "fg_color", COLORS["ghost_hover"], COLORS["sidebar"], 200)
                self.motion.tween_color(btn, "text_color", COLORS["accent"], COLORS["muted"], 200)

        self.refresh_page()

    def shift_date(self, days):
        """Move the date field backward or forward by the given number of days."""
        try:
            current = datetime.strptime(self.date_entry.get().strip(), "%Y-%m-%d")
        except ValueError:
            current = datetime.now()
        new_date = (current + timedelta(days=days)).strftime("%Y-%m-%d")
        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, new_date)
        self.status_lbl.configure(text="")
        self.refresh_page()

    def set_today(self):
        """Reset the date field to today's date."""
        self.date_entry.delete(0, "end")
        self.date_entry.insert(0, datetime.now().strftime("%Y-%m-%d"))
        self.status_lbl.configure(text="")
        self.refresh_page()

    def handle_export(self):
        """Export the Excel report and animate the status confirmation message."""
        lookup_df, log_df, err = load_csv_files()
        if err:
            self.status_lbl.configure(text=err, text_color=COLORS["danger"])
            return
        date_str = self.date_entry.get().strip()
        try:
            filename = export_to_excel(date_str, lookup_df, log_df)
            self.status_lbl.configure(text=f"✓ Saved Excel report: {filename}", text_color=COLORS["card"])
            self.motion.tween_color(
                self.status_lbl, "text_color", COLORS["card"], COLORS["accent"], duration_ms=320
            )
        except Exception as e:
            self.status_lbl.configure(text=f"Export failed: {e}", text_color=COLORS["danger"])

    def refresh_page(self):
        """Rebuild the current page with animated counters, interactive cards, and staggered rows."""
        for w in self.content.winfo_children():
            w.destroy()

        # Smooth title fade-in
        self.page_title_lbl.configure(text=self.current_page, text_color=COLORS["muted"])
        self.motion.tween_color(
            self.page_title_lbl, "text_color", COLORS["muted"], COLORS["text"], duration_ms=260
        )

        date_str = self.date_entry.get().strip()
        lookup_df, log_df, err = load_csv_files()

        if err:
            msg = ctk.CTkLabel(
                self.content, text=err, font=FONTS["body"], text_color=COLORS["danger"], pady=40
            )
            msg.grid(row=0, column=0)
            return

        visits = get_paired_visits(date_str, lookup_df, log_df)

        if self.current_page == "Daily sheet":
            dept_rows, totals = calculate_daily_counts(visits)
            cards_frame = ctk.CTkFrame(self.content, fg_color="transparent")
            cards_frame.grid(row=0, column=0, sticky="ew", pady=(0, 16))

            metrics = [
                ("TOTAL VISITS", totals["Total"], True),
                ("STUDENTS", totals["Student"], False),
                ("FACULTY", totals["Faculty"], False),
            ]
            for i, (label, val, is_hero) in enumerate(metrics):
                cards_frame.grid_columnconfigure(i, weight=1)
                card = ctk.CTkFrame(
                    cards_frame,
                    fg_color=COLORS["card"],
                    corner_radius=10,
                    border_width=1,
                    border_color=COLORS["accent"] if is_hero else COLORS["border"]
                )
                card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 10, 0))

                top_row = ctk.CTkFrame(card, fg_color="transparent")
                top_row.pack(fill="x", padx=18, pady=(14, 2))

                ctk.CTkLabel(
                    top_row, text=label, font=FONTS["stat_lbl"],
                    text_color=COLORS["accent"] if is_hero else COLORS["muted"]
                ).pack(side="left")

                val_lbl = ctk.CTkLabel(
                    card, text="0", font=FONTS["stat_val"],
                    text_color=COLORS["accent"] if is_hero else COLORS["text"]
                )
                val_lbl.pack(anchor="w", padx=18, pady=(0, 14))

                # Animate counter roll-up and bind card hover elevation
                self.motion.animate_counter(val_lbl, int(val), duration_ms=560, job_key=f"stat_cnt_{i}")
                self.motion.bind_card_elevation(
                    card,
                    base_bg=COLORS["card"],
                    hover_bg=COLORS["card_hover"],
                    base_border=COLORS["accent"] if is_hero else COLORS["border"],
                    hover_border=COLORS["accent"]
                )

            table = ctk.CTkScrollableFrame(
                self.content, fg_color=COLORS["card"], corner_radius=10,
                border_width=1, border_color=COLORS["border"]
            )
            table.grid(row=1, column=0, sticky="nsew")
            t_rows = [[r["Department"], r["Faculty"], r["Student"], r["Total"]] for r in dept_rows]
            t_rows.append(["Total", totals["Faculty"], totals["Student"], totals["Total"]])
            populate_table(
                table, ["Department", "Faculty", "Student", "Total"],
                t_rows, self.motion, bold_last_row=True, mono_cols={1, 2, 3}
            )

        elif self.current_page == "Register":
            table = ctk.CTkScrollableFrame(
                self.content, fg_color=COLORS["card"], corner_radius=10,
                border_width=1, border_color=COLORS["border"]
            )
            table.grid(row=1, column=0, sticky="nsew")
            t_rows = [
                [v["Name"], v["USN"], v["Department"], v["Class"], v["In"], v["Out"]]
                for v in visits
            ]
            populate_table(
                table, ["Name", "USN", "Department", "Class", "In", "Out"],
                t_rows, self.motion, mono_cols={1, 4, 5}
            )

        elif self.current_page == "Class lists":
            classes = sorted([c for c in lookup_df["Class"].unique() if c and c != "-"])
            if not classes:
                classes = ["No classes"]
            if self.selected_class not in classes:
                self.selected_class = classes[0]

            bar = ctk.CTkFrame(self.content, fg_color="transparent")
            bar.grid(row=0, column=0, sticky="ew", pady=(0, 14))
            ctk.CTkLabel(
                bar, text="SELECT CLASS", font=FONTS["header"], text_color=COLORS["muted"]
            ).pack(side="left", padx=(0, 12))

            dropdown = ctk.CTkOptionMenu(
                bar, values=classes, width=170, height=36, corner_radius=8,
                fg_color=COLORS["card"], button_color=COLORS["accent"],
                button_hover_color=COLORS["accent_hover"], text_color=COLORS["text"],
                dropdown_fg_color=COLORS["card"], dropdown_hover_color=COLORS["ghost_hover"],
                dropdown_text_color=COLORS["text"],
                font=FONTS["bold"], command=self.on_class_change
            )
            dropdown.set(self.selected_class)
            dropdown.pack(side="left")

            table = ctk.CTkScrollableFrame(
                self.content, fg_color=COLORS["card"], corner_radius=10,
                border_width=1, border_color=COLORS["border"]
            )
            table.grid(row=1, column=0, sticky="nsew")
            filtered = [
                [v["Name"], v["USN"], v["In"], v["Out"]]
                for v in visits
                if v["Class"] == self.selected_class and v["Category"].lower() == "student"
            ]
            populate_table(
                table, ["Name", "USN", "In", "Out"],
                filtered, self.motion, mono_cols={1, 2, 3}
            )

    def on_class_change(self, choice):
        """Update the selected class from the dropdown and redraw the Class lists table."""
        self.selected_class = choice
        self.refresh_page()


if __name__ == "__main__":
    app = App()
    app.mainloop()
