"""Developer build of the Library Register window.

All three steps are open from the start, so Make Excel files and Make a
report can be used without syncing from the reader. Day files are read from
sample_visits/, which holds two weeks of made-up visits; run
sample_visits/make_sample_visits.py to date them up to today.

Run with: py library_register_guiDEV.py
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import library_register_gui as gui
import library_register_backend as backend  # importable once the GUI module has loaded

SAMPLE_DIR = Path(__file__).resolve().parent / "sample_visits"


class DevLibraryRegisterApp(gui.LibraryRegisterApp):
    def __init__(self) -> None:
        gui.VisitsPage.SECTION_ROSTER = SAMPLE_DIR.parent / "sample_student_sections.csv"
        super().__init__()
        self.title("Library register (developer)")
        self.set_status(
            f"Developer build: all steps are open. Day files are read from {gui.RAW_DIR}",
            level="warning",
        )

    @contextmanager
    def _steps_open(self):
        """Treat earlier steps as done while an action runs."""
        synced, converted = self.synced, self.converted
        self.synced = self.converted = True
        try:
            yield
        finally:
            self.synced, self.converted = synced, converted
            self._refresh_stepper_styles()

    def _on_step_clicked(self, step_num: int) -> None:
        if not self.is_busy:
            self.show_page(step_num)

    def _refresh_stepper_styles(self) -> None:
        done = {1: self.synced, 2: self.converted, 3: self.reported}
        for step, item in self.sidebar_items.items():
            item.set_state(
                enabled=not self.is_busy,
                unlocked=True,
                selected=step == self.current_step,
                done=done[step],
            )
        self._refresh_visits_item()

    def convert_files(self) -> None:
        with self._steps_open():
            super().convert_files()

    def open_report_popup(self) -> None:
        with self._steps_open():
            super().open_report_popup()


def main() -> None:
    gui.RAW_DIR = backend.RAW_DIR = SAMPLE_DIR
    gui._load_bundled_fonts()
    app = DevLibraryRegisterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
