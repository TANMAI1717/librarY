import os
import dearpygui.dearpygui as dpg

dpg.create_context()


# --- 1. OPTIONAL: AUTO-LOAD CLEAN SYSTEM FONT ---
# DearPyGui's built-in font is pixelated. This checks for a clean system font automatically.
def load_clean_font():
    font_candidates = [
        "C:/Windows/Fonts/segoeui.ttf",  # Windows
        "/System/Library/Fonts/SFNS.ttf",  # macOS
        "/System/Library/Fonts/Helvetica.ttc",  # macOS fallback
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",  # Linux
    ]
    for path in font_candidates:
        if os.path.exists(path):
            with dpg.font_registry():
                default_font = dpg.add_font(path, 16)
            dpg.bind_font(default_font)
            break


# --- 2. VERCEL / GEIST MONOCHROME THEME ---
def setup_vercel_themes():
    # Global Base Theme (Pitch Black + Hairline #262626 Borders)
    with dpg.theme() as vercel_global_theme:
        with dpg.theme_component(dpg.mvAll):
            # Sharp-ish modern radius (Vercel uses 6px-8px, not bubbly 20px)
            dpg.add_theme_style(dpg.mvStyleVar_WindowRounding, 0)
            dpg.add_theme_style(dpg.mvStyleVar_ChildRounding, 8)
            dpg.add_theme_style(dpg.mvStyleVar_FrameRounding, 6)
            dpg.add_theme_style(dpg.mvStyleVar_GrabRounding, 4)
            dpg.add_theme_style(dpg.mvStyleVar_PopupRounding, 6)

            # Minimalist Spacing & Breathing Room
            dpg.add_theme_style(dpg.mvStyleVar_WindowPadding, 32, 28)
            dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 12, 8)
            dpg.add_theme_style(dpg.mvStyleVar_ItemSpacing, 8, 8)
            dpg.add_theme_style(dpg.mvStyleVar_GrabMinSize, 12)

            # 1px Hairline Borders Everywhere (The Vercel Signature)
            dpg.add_theme_style(dpg.mvStyleVar_WindowBorderSize, 0)
            dpg.add_theme_style(dpg.mvStyleVar_ChildBorderSize, 1)
            dpg.add_theme_style(dpg.mvStyleVar_FrameBorderSize, 1)

            # Monochrome Palette
            dpg.add_theme_color(
                dpg.mvThemeCol_WindowBg, (0, 0, 0, 255)
            )  # #000000 Pure Black
            dpg.add_theme_color(
                dpg.mvThemeCol_ChildBg, (10, 10, 10, 255)
            )  # #0A0A0A Card Surface
            dpg.add_theme_color(
                dpg.mvThemeCol_Border, (38, 38, 38, 255)
            )  # #262626 Subtle Border
            dpg.add_theme_color(dpg.mvThemeCol_BorderShadow, (0, 0, 0, 0))

            # Inputs & Sliders
            dpg.add_theme_color(
                dpg.mvThemeCol_FrameBg, (15, 15, 15, 255)
            )  # #0F0F0F Input Bg
            dpg.add_theme_color(
                dpg.mvThemeCol_FrameBgHovered, (24, 24, 24, 255)
            )  # #181818 Hover
            dpg.add_theme_color(
                dpg.mvThemeCol_FrameBgActive, (30, 30, 30, 255)
            )  # #1E1E1E Focus

            # Text
            dpg.add_theme_color(
                dpg.mvThemeCol_Text, (237, 237, 237, 255)
            )  # #EDEDED Crisp White
            dpg.add_theme_color(
                dpg.mvThemeCol_TextDisabled, (115, 115, 115, 255)
            )  # #737373 Muted

            # Secondary / Ghost Buttons (Default button style)
            dpg.add_theme_color(dpg.mvThemeCol_Button, (18, 18, 18, 255))
            dpg.add_theme_color(dpg.mvThemeCol_ButtonHovered, (34, 34, 34, 255))
            dpg.add_theme_color(dpg.mvThemeCol_ButtonActive, (45, 45, 45, 255))

            # Minimal Monochrome Slider Grab
            dpg.add_theme_color(
                dpg.mvThemeCol_SliderGrab, (237, 237, 237, 255)
            )  # White thumb
            dpg.add_theme_color(
                dpg.mvThemeCol_SliderGrabActive, (180, 180, 180, 255)
            )

    # Inverted Primary Action Button Theme (Pure White BG + Black Text)
    with dpg.theme() as primary_btn_theme:
        with dpg.theme_component(dpg.mvButton):
            dpg.add_theme_color(
                dpg.mvThemeCol_Button, (255, 255, 255, 255)
            )  # #FFFFFF
            dpg.add_theme_color(
                dpg.mvThemeCol_ButtonHovered, (212, 212, 212, 255)
            )  # #D4D4D4
            dpg.add_theme_color(
                dpg.mvThemeCol_ButtonActive, (170, 170, 170, 255)
            )  # #AAAAAA
            dpg.add_theme_color(
                dpg.mvThemeCol_Text, (0, 0, 0, 255)
            )  # #000000 Text
            dpg.add_theme_color(
                dpg.mvThemeCol_Border, (255, 255, 255, 255)
            )  # Match border

    dpg.bind_theme(vercel_global_theme)
    return primary_btn_theme


load_clean_font()
primary_btn_theme = setup_vercel_themes()

dpg.create_viewport(title="Vercel Minimal UI", width=540, height=410)

# --- 3. UI LAYOUT ---
with dpg.window(tag="PrimaryWindow"):
    # Top Header (Title + Muted Subtitle)
    dpg.add_text("Project Configuration", color=(245, 245, 245))
    dpg.add_text(
        "Manage your deployment parameters and runtime thresholds.",
        color=(136, 136, 136),
    )
    dpg.add_spacer(height=12)

    # Vercel-style Card Container (#0A0A0A with 1px #262626 border)
    with dpg.child_window(height=255, border=True):
        # Stacked Label + Full-Width Input (Instead of DearPyGui's default side-label)
        dpg.add_text("STRING IDENTIFIER", color=(136, 136, 136))
        dpg.add_input_text(
            label="", default_value="Quick brown fox", width=-1
        )  # width=-1 stretches full width

        dpg.add_spacer(height=8)

        # Stacked Label + Full-Width Slider
        dpg.add_text("FLOAT THRESHOLD", color=(136, 136, 136))
        dpg.add_slider_float(
            label="",
            default_value=0.273,
            max_value=1.0,
            format="%.3f",
            width=-1,
        )

        dpg.add_spacer(height=14)
        dpg.add_separator()  # Subtle hairline divider before footer actions
        dpg.add_spacer(height=10)

        # Card Footer Row (Secondary + Inverted Primary Button)
        with dpg.group(horizontal=True):
            dpg.add_button(label="Reset", width=85, height=34)
            save_btn = dpg.add_button(label="Save", width=95, height=34)
            dpg.bind_item_theme(save_btn, primary_btn_theme)

dpg.setup_dearpygui()
dpg.show_viewport()
dpg.set_primary_window("PrimaryWindow", True)
dpg.start_dearpygui()
dpg.destroy_context()