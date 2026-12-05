"""Developer build of the Library Register window.

All three steps are open from the start, so Make Excel files and Make a
report can be used without syncing from the reader. Put day files
(DD_MM_YYYY.csv) in the raw CSV folder shown on the Sync visits page first.

Run with: py library_register_guiDEV.py
"""

from __future__ import annotations

from contextlib import contextmanager

import library_register_gui as gui


class DevLibraryRegisterApp(gui.LibraryRegisterApp):
    def __init__(self) -> None:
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

    def convert_files(self) -> None:
        with self._steps_open():
            super().convert_files()

    def open_report_popup(self) -> None:
        with self._steps_open():
            super().open_report_popup()


def main() -> None:
    gui._load_bundled_fonts()
    app = DevLibraryRegisterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
