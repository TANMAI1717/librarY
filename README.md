<p align="center">
  <img src="Program(py)/ui/icons/app_icon.png"
       alt="librarY Logo"
       width="120">
</p>

<h1 align="center">librarY</h1>

<p align="center">
  A Smart Unified Library Visitor Management System also applicable for any venue with check in and check out
</p>

# Unified Check in/out system (Library Register)

**A visitor register for a library: tap a card in, tap it out.**

A desk reader saves each visit. A desktop app collects the visits and turns
them into Excel files and reports.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![ESP32](https://img.shields.io/badge/Reader-ESP32-E7352C?logo=espressif&logoColor=white)
![Excel](https://img.shields.io/badge/Exports-Excel-217346)

[How it works](#how-it-works) •
[Get started](#get-started) •
[Downloads](#downloads) •
[Desk reader](#desk-reader) •
[Project layout](#project-layout) •
[Authors](#authors)

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="Documents/preview-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="Documents/preview-light.png">
  <img src="Documents/preview-light.png" alt="Library Register desktop app on the Sync Visits screen" width="760">
</picture>

</div>

## How it works

| Step | What happens |
| :--- | :--- |
| **Tap in, tap out** | Visitors tap their card on the desk reader when they arrive and again when they leave. The reader saves each day's visits to its SD card. |
| **Sync visits** | The app copies each day's file to the PC over Bluetooth. |
| **Make Excel files** | Each day becomes a workbook with a visits sheet and a summary by department. |
| **Make a report** | The app counts faculty and student visits per department for any range of dates. |

## Get started

### Downloads

<div align="center">

[![Download for Windows](https://img.shields.io/badge/Windows-Download(exe)-0078D4?logo=data:image/svg%2bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI+PHBhdGggZmlsbD0iI2ZmZiIgZD0iTTEgNC4yIDEwLjYgMi45djguM0gxVjQuMlptMTAuOC0xLjVMMjMgMXYxMC4ySDExLjhWMi43Wk0xIDEyLjRoOS42djguM0wxIDE5LjN2LTYuOVptMTAuOCAwSDIzdjEwLjJsLTExLjItMS42VjEyLjRaIi8+PC9zdmc+)](https://github.com/lyashwith/librarY/releases/download/v1.0.1/librarY_Setup.exe)

</div>

### Windows app

1. Download `LibraryRegister.exe` with the button above and run it.
2. Pair `LibraryRegister-ESP32` in your Windows Bluetooth settings.
3. Open Library Register and connect to your reader.

> [!NOTE]
> The app is standalone, so you don't need Python.

> [!WARNING]
> Antivirus software may flag `LibraryRegister.exe` by mistake, because it is an unsigned PyInstaller app. Download it only from this repository, and don't switch your antivirus off to run it.

### Ubuntu app (unstable)

1. Download the `librarY` executable using the Ubuntu button above.
2. Open a terminal in the directory where the file was downloaded.
3. Make the executable runnable and launch it:

   ```sh
   chmod +x librarY
   ./librarY
   ```

### From source

**1. Install the requirements** (Python 3.10 or later):

```sh
pip install customtkinter pyserial openpyxl pillow
```

**2. Pair the reader.** Pair `LibraryRegister-ESP32` in your computer's
Bluetooth settings.

**3. Run the app:**

```sh
cd "Program(py)/ui"
python library_register_gui.py
```

> [!TIP]
> Open **Settings** in the bottom-left corner of the app to change:
> - **Display:** Larger Text, Default or More Space
> - **Appearance:** Light, Dark or Auto
> - **Animations:** On, Off or Auto
>
> Your choices are saved for next time.

### Automatic reader clock sync

Upload the matching sketch once and check the time zone and local time on the
staff PC. **Sync Visits** checks the DS3231 over the same Bluetooth connection
as the visit files, even before the first visit. While connected, the app checks
again every minute. No browser or internet access is needed.

- Within two seconds of the PC, the reader leaves the clock alone.
- For small differences on the same date (up to two minutes), the app allows
  for Bluetooth latency, sets the clock and checks that the seconds advance.
  A stopped or invalid clock can also be initialised from the PC.
- The reader defers automatic corrections that would precede the last visit
  saved since startup or repeat a correction within ten minutes. A slow link
  also defers correction. Previous CSV rows are never retimed.
- Use a trusted staff PC. A connected Bluetooth client can request a bounded
  adjustment or initialise a stopped clock. Older firmware still syncs files
  without this clock feature.

For a larger change or different date, check the PC time, pause scans, connect
the USB data cable and close Serial Monitor. In **Sync visits → Reader clock…**
choose the USB port and click **Set clock**. Wait for **Verified**, then close
the dialog. Some boards restart when a USB port opens.

A fresh build can initialise a stopped clock with approximate compile time.
If the clock repeatedly stops when unplugged, check the backup battery.
For a read error check power, common ground, SDA on GPIO 21 and SCL on GPIO 26.
USB Serial Monitor at 115200 baud with Newline accepts `STATUS`, `TIME`,
`TIME|YYYY-MM-DD HH:MM:SS`, `LIVE OFF` and `LIVE ON`.

### Checking visit records

**Sync Visits** downloads missing days and checks the reader’s three newest files.
While the app stays open and connected, it repeats this check every minute.
It skips a check during another task or an open dialog. If the reader disconnects,
click **Sync Visits** to reconnect. Auto-sync checks the clock and visit files. Generate Excel files separately.

Use **Full resync** to check every day on the reader, including older checkouts.
This takes longer over Bluetooth. **Sync Again** repeats the selected mode.
Run **Make Excel Files** after a correction to update the daily workbooks.

**Visits → Today** shows a sync time only when today’s file was verified.
Otherwise the page identifies the saved copy. Under **History**, choose a past
day and click **No tap-out** to show visits without a recorded departure.
The button appears only when needed. **Show all visits** clears the filter.
Search stays within the selected day. Neither filter changes class exports.

### Restoring a daily CSV

Each checked day keeps up to three versions on this PC. For an initial backup
of older days still on the reader, run **Full resync**. On **Sync visits**,
click **Open Folder** and open `backups/DD_MM_YYYY/`. The highest numbered
CSV is the newest. Keep the backups private along with the original records.

To restore a file, close the app, move any existing daily CSV somewhere safe,
then copy the desired version into `raw_csv_files` and name it `DD_MM_YYYY.csv`.
Reopen the app and check **Visits → History** before syncing again.
These local copies cannot protect against losing the PC or its drive.

### If sync skips a day

The app accepts appended visits and newly completed checkouts. If the reader
changes a previously saved visit or sends rows for another date, the app
keeps the local file and reports the conflict. Compare both copies before
sharing a report. To download a replacement, first move the saved CSV to a
safe location outside `raw_csv_files`, then sync again.

### Student sections

Add the section as the last field when registering a student sticker. The reader
records it at check-in in the ninth CSV column, `section`. **Visits**, daily Excel
files and **Export class** use that recorded value. Checkout keeps it unchanged.

Existing stickers and eight-column files still work. For students whose visits
have no section, **Visits** and **Export class** can look up the current assignment
in `LibraryRegisterData/student_sections.csv` (columns `usn,section`). Daily
workbooks preserve the raw visit data, leaving missing sections blank.

Update the desktop app and flash the new sketch before writing section cards.
The 96-byte version 2 cards use previously reserved space. Older firmware cannot
read them. On the first successful scan after an upgrade, the reader updates an
existing eight-column file for that day, leaving prior sections blank. Older days
are untouched. Avoid downgrading the reader with a nine-column file in use.

To try the layout with synthetic data, run `python library_register_guiDEV.py`
from `Program(py)/ui` and open **Visits → History**.

## Desk reader

The firmware is [`esp32_codes_1/esp32_codes_1.ino`](esp32_codes_1/esp32_codes_1.ino).

| Part | Job |
| :--- | :--- |
| ESP32-WROOM | Runs the reader and sends files over Bluetooth |
| RC522 NFC reader | Reads visitor cards (NTAG213 stickers) |
| DS3231 clock | Keeps the time of each visit |
| microSD module | Stores one CSV file per day |

<details>
<summary><b>Wiring</b></summary>

<br>

| Connection | ESP32 pin |
| :--- | :---: |
| RC522 SDA (SS) | 5 |
| RC522 RST | 22 |
| SD card CS | 4 |
| SPI SCK / MISO / MOSI (shared) | 18 / 19 / 23 |
| DS3231 SDA / SCL | 21 / 26 |

</details>

<details>
<summary><b>Writing a visitor card</b></summary>

<br>

1. Open Serial Monitor at 115200 baud and set the line ending to **Newline**.
2. Send the registration command while the card is away from the reader.

   ```text
   WRITE|USN|Name|Department|Year|VisitorType|Section
   ```

   For example:

   ```text
   WRITE|DEMO01|Student 01|CSE|2|STUDENT|A
   ```

   Use 1–8 letters (A–Z), digits, hyphens or underscores. Lowercase letters
   are converted to uppercase. Omit the final `|Section` entirely for a card
   without a section, including staff cards.

3. When prompted, hold the writable sticker on the reader within 10 seconds.
   Wait for `Card registration successful.` This replaces existing sticker data.

The reader starts a 10-second cooldown for each card after a visit is saved.
It tracks up to 256 active cooldowns. If all slots are in use, wait for one to
expire and tap again. A busy warning means the visit was not recorded.

</details>
## Hardware Circuit

Explore the interactive circuit schematic,
including pin mappings and communication buses.

[**View Interactive Circuit →**](Documents/librarY_Circuit_Schematic.html)
## Project layout

```text
Program(py)/
├── ui/                       Desktop app and its fonts
└── back/                     Bluetooth sync, Excel files and reports
    └── LibraryRegisterData/  Synced CSVs, Excel files and saved reports
esp32_codes_1/                Desk reader firmware
Documents/                    Screenshots
```

## Authors

<table align="center">
  <tr>
    <td align="center" width="180">
      <a href="https://github.com/lyashwith">
        <img src="Documents/authors/lyashwith.svg" width="88" height="88" alt="@lyashwith"><br>
        <strong>@lyashwith</strong>
      </a>
    </td>
    <td align="center" width="180">
      <a href="https://github.com/vaibuworks">
        <img src="Documents/authors/vaibuworks.svg" width="88" height="88" alt="@vaibuworks"><br>
        <strong>@vaibuworks</strong>
      </a>
    </td>
  </tr>
</table>

# License

#### This project is licensed under the GNU Affero General Public License v3.0. See "LICENSE" (LICENSE) for details.
