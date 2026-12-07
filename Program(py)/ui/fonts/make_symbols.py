"""Rebuild MaterialSymbolsRounded-Filled.ttf with the icons the app uses.

The app ships a 2 KB cut of Google's Material Symbols Rounded variable font
(15 MB): pinned to the filled style and keeping only the listed icons.
To add an icon, look up its codepoint at https://fonts.google.com/icons
(select the icon, then the "Code point" field), add it to ICONS here and to
SYMBOLS in ../library_register_gui.py, and run:

    pip install fonttools
    py make_symbols.py "MaterialSymbolsRounded[FILL,GRAD,opsz,wght].ttf"

Download the variable font from
https://github.com/google/material-design-icons/tree/master/variablefont
(Apache License 2.0, see LICENSE-MaterialSymbols.txt).
"""

import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

FAMILY = "Material Symbols Rounded Filled"
STYLE = {"FILL": 1, "wght": 500, "GRAD": 0, "opsz": 24}
ICONS = {  # name: codepoint
    "sync": 0xE627,
    "table": 0xF191,
    "bar_chart": 0xE26B,
    "check": 0xE668,
    "settings": 0xE8B8,
    "bluetooth_off": 0xE1A9,
    "inbox": 0xE156,
    "lock": 0xE897,
    "warning": 0xE002,
    "error": 0xE000,
    "event_busy": 0xE615,
    "groups": 0xF233,
    "chevron_left": 0xE5CB,
    "chevron_right": 0xE5CC,
}
OUTPUT = Path(__file__).resolve().parent / "MaterialSymbolsRounded-Filled.ttf"


def main(source: str) -> None:
    font = TTFont(source)

    options = subset.Options()
    options.layout_features = []  # icons are used by codepoint, not by ligature names
    options.name_IDs = ["*"]
    options.notdef_outline = True
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=ICONS.values())
    subsetter.subset(font)

    font = instancer.instantiateVariableFont(font, STYLE)

    # A new family name, so a full Material Symbols install cannot shadow it,
    # and a notice of the changes (Apache 2.0, section 4b).
    name = font["name"]
    name.names = [record for record in name.names if record.nameID != 25]
    for name_id, value in (
        (1, FAMILY),
        (2, "Regular"),
        (3, FAMILY.replace(" ", "") + "-Regular"),
        (4, FAMILY),
        (6, FAMILY.replace(" ", "")),
        (16, FAMILY),
        (17, "Regular"),
    ):
        for record in name.names:
            if record.nameID == name_id:
                record.string = value
    name.setName(
        "Modified from Material Symbols Rounded (Google, Apache 2.0): "
        "pinned to FILL 1, wght 500, GRAD 0, opsz 24; subset; renamed.",
        10, 3, 1, 0x409,
    )
    font.save(OUTPUT)
    print(f"Wrote {OUTPUT.name} with {len(ICONS)} icons.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
