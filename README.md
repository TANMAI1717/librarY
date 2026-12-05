# Library Register

A tap-in, tap-out visitor register for a library. Visitors tap their card on a
desk reader. The reader saves each visit, and a desktop app collects the visits
and turns them into Excel files and reports.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="Documents/preview-dark.png">
  <img alt="Library Register app: the Sync visits step" src="Documents/preview-light.png" width="720">
</picture>

## How it works

1. **Desk reader:** an ESP32 with an NFC reader, a clock and a microSD card.
   Visitors tap their card once on the way in and again on the way out. Each
   day's visits are saved as a CSV file on the SD card.
2. **Sync visits:** the app copies each day's file to the PC over Bluetooth.
3. **Make Excel files:** each day becomes a workbook with a visits sheet and a
   summary by department.
4. **Make a report:** counts faculty and student visits per department for any
   range of dates.

## Run the app

You need Python 3.10 or later.

```sh
pip install customtkinter pyserial openpyxl pillow
cd "Program(py)/ui"
python library_register_gui.py
```

Pillow is optional. Before the first sync, pair `LibraryRegister-ESP32` in your
computer's Bluetooth settings.

Settings, in the bottom-left corner of the app, has these options:
- **Display:** Larger Text, Default or More Space.
- **Appearance:** Light, Dark or Auto.
- **Animations:** On, Off or Auto.

## Desk reader

The firmware is `esp32_codes_1/esp32_registrar_code.cpp`. It needs these parts:
- an ESP32-WROOM
- an RC522 NFC reader
- a DS3231 clock
- a microSD module

The comment at the top of that file lists the pins, the libraries to install,
and the USB command that writes a visitor's details to a card.

## Folders

| Path | Contents |
| --- | --- |
| `Program(py)/ui` | Desktop app and its fonts |
| `Program(py)/back` | Bluetooth sync, Excel files and reports |
| `Program(py)/back/LibraryRegisterData` | Synced CSVs, Excel files and saved reports |
| `esp32_codes_1` | Desk reader firmware |

## Licences

The app bundles Inter (SIL Open Font License) and Material Symbols (Apache
2.0). Their licence files are in `Program(py)/ui/fonts`.
