# Changelog

All changes to the Calixto Systems Embedded Testing Suite, newest first.

The version lives in `app/version.py` (`APP_VERSION`). It is shown in the
window title, on the splash screen and in the test-page header.

The test station launches the app with `run.sh` from this folder
(desktop launcher `calixto-test-suite.desktop` in `~/Desktop` and
`~/.local/share/applications`). Every change here is live the next time
the app starts.

## How the version number works

The version has three numbers: **MAJOR.MINOR.PATCH** (e.g. `1.1.0`).
Every time you change the app, you raise one of them, depending on the
kind of change:

| Kind of change | Raise | Reset | Example |
|---|---|---|---|
| **Bug fix only.** Nothing new, something works better. | PATCH | nothing | 1.1.0 -> **1.1.1** |
| **New feature or new board.** | MINOR | PATCH to 0 | 1.1.1 -> **1.2.0** |
| **Big change that breaks old things.** Old board folders or setups no longer work without changes. | MAJOR | MINOR and PATCH to 0 | 1.4.2 -> **2.0.0** |

After a fix the last number goes up. After a new feature the middle
number goes up and the last one goes back to 0. The first number only
changes for something very big, which is rare.

Example of how it might go:

| Version | What changed |
|---|---|
| 1.0.0 | The original app (AM62L, RZG2L-OPTIMA, RZG2L-VERSA) |
| 1.1.0 | AM64X-OPTIMA added, plus fixes |
| 1.1.1 | The CAN test timeout is fixed |
| 1.1.2 | A typo in the report is fixed |
| 1.2.0 | An AM62x board is added |
| 1.2.1 | An eMMC test fix for the new board |
| 1.3.0 | A "Save log to file" button is added |
| 2.0.0 | The board config format is redesigned; old board folders must be updated |

(Only 1.0.0 to 1.3.0 are real so far, with different contents from this
example. The real list is below.)

### Each time you change the app

1. Change `APP_VERSION` in `app/version.py`, e.g. `"1.1.0"` -> `"1.1.1"`.
2. Add an entry at the **top** of the list below (newest first):

   ```markdown
   ## [1.1.1] - 2026-12-10

   ### Fixed
   - CAN test: increased the timeout from X to Y because ... (what and why)
   ```

   Use the headings that apply: **Added** (new things), **Changed**
   (existing behaviour works differently), **Fixed** (bugs),
   **Removed**, **Notes / known issues**. Be specific: name the board,
   the test, the file, and the reason, so anyone can tell later what
   changed.
3. Start the app and check that the title shows the new version. The
   version on screen tells you which entry below a station is running.

---

## [1.3.0] - 2026-12-07

### Added

#### Power & Visual Inspection section (AM64X-OPTIMA)
- A new **Power & Visual Inspection** box on the test page, above
  **Peripheral Tests**, with a tick box for each item. The operator ticks
  an item after checking it is OK.
  - **Visual Inspection:** "No Component Missing" and "No Damage". Each
    also has a red **Missing...** / **Damaged...** button. It opens a box
    where the operator lists the faults (e.g. `R12, C45, U3`; one per line
    or comma-separated). The list is shown in red under the item and the
    item becomes `FAIL: R12, C45, U3`. Ticking the item as OK afterwards
    clears the report. Submitting an empty box also clears it.
  - **Power Section:** VDD_3V3_IN, VDD_3V3, VDD_1V8, VDD_0V75, VDD_1V1,
    VDDA_0V85, VDD_2V5.
  - The items match the "VISUAL INSPECTION OF SOM" and "POWER SECTION"
    columns of the paper report `AM64X_Test_Report.xlsx`.
  - Each group has an **All OK** button that ticks every item in it,
    except items with a fault reported.
  - Each tick or untick is logged in the terminal, e.g.
    `[PASS] Power Section: VDD_3V3 checked OK by operator.`
- The box folds open and closed like **CONNECTIONS** (click
  **POWER & VISUAL INSPECTION ▼/▶**). It starts open. The header shows
  a summary: `0/9 OK` (grey), `5/9 OK` (amber), `9/9 OK` (green) or
  `1 FAULT` (red), so the state is visible even when folded.
- **Next SOM** clears all the tick boxes, like the test results.

#### Excel report in the paper-report layout (`app/report_excel.py`)
- **Export Results** (`.xlsx`) now writes the same layout as
  `AM64X_Test_Report.xlsx`, as two sheets:
  1. **Power & Visual Inspection**: COMPONENT MISSING and DAMAGE under
     VISUAL INSPECTION, the rails under POWER SECTION, and REMARKS.
     Values: `NIL` (no fault), the fault list (e.g. `R12, C45`, red),
     `OK` per rail, `-` if not checked. REMARKS lists unchecked items.
  2. **Peripheral Test**: one column per test (`PASS` green, `FAIL` red,
     `-` not tested). REMARKS gives the first line of each failure reason
     and the EVB serial number.
- Both sheets have:
  - the Calixto logo, "Test Report / <BOARD> SOM", and Doc no. /
    Customer / Part no. (filled from the SOM Part No field)
  - SL. NO, BOARD NO. (SOM serial) and at least 25 numbered rows
  - Tested By (tester name), Verified By and Approved By, each with a Date
  - A4 landscape print setup, one page wide
- Boards without `"inspection"` get only the Peripheral Test sheet.
- CSV export is unchanged: one flat table with every column.
- New dependency **Pillow** (`requirements.txt`) puts the logo into the
  sheet. Without it the report is written without the logo. Logo file:
  `app/assets/report_logo.png`. The exe spec adds `PIL.Image` and
  `app.report_excel` as hidden imports.
- New optional board config key `"inspection"`: a list of
  `(group name, [items])`. An item is a rail name (plain tick box) or
  `(name, fault word, dialog prompt)` (tick box plus fault report button). Boards without it show no inspection box, so
  AM62L and the RZG2L boards are unchanged.
  - Code: `InspectionGroup`, `inspection_key()` and
    `TestPage.on_inspection_changed()` in `app/main_window.py`.
  - Config: `Boards/models/am64x_optima/config.py`.

#### CONTRIBUTING.md
- A guide for adding a new board. Engineers send a board as a git patch
  (`git format-patch` from the latest release tag, by email). The
  maintainers apply it with `git am`, review it, then raise the version
  and tag the release. No forks or direct pushes. It covers:
  - folder layout, `__init__.py`, and every `config.py` key, including
    `inspection` and the special `can` / `rs485` keys
  - the test function contract (`session`, `log_fn`, return value,
    cancel, threads) and which existing test to copy for each peripheral
  - rules for tests that can't pass by mistake, from the problems fixed
    in this version
  - photo sizes, how to run and check the board, a checklist before
    sending the patch, and the steps for maintainers to apply it
- Linked from `README.md` under "Supported boards".

### Changed
- Tick boxes everywhere (including **Same EVB**) now have a visible
  border on the dark theme and show a green tick mark when ticked
  (`app/styles.py`, image `app/assets/check_green.png`).

### Fixed
- **eMMC test could pass on the SD card (all four boards).** The old
  check took any `mmcblk*` line from `lsblk`. An SD card is also an
  `mmcblkN` device, so a board booted from SD with a dead or missing eMMC
  showed eMMC PASS with the SD card's size.
  - The test now reads the kernel's card type for each
    `/sys/block/mmcblkN`: `MMC` = eMMC, `SD` = SD card. It passes only if
    an `MMC` device with a size above 0 exists.
  - Every device found is logged, e.g. `[eMMC] mmcblk0: type=MMC,
    size=14.7G` and `[eMMC] mmcblk1: type=SD, size=29.7G`.
  - If only an SD card is found, the test fails with
    `No eMMC found, only: mmcblk1 (SD)`.
  - Files: `test_emmc()` in `Boards/models/{am64x_optima,am62l_stamp,
    rzg2l_optima,rzg2l_versa}/tests.py`.

- **Other tests that could pass with a broken peripheral.** Every test
  was checked for the same kind of problem as the eMMC test:
  - **Ethernet (all boards):** the ping used the default route, so on a
    multi-port board (AM64x eth0/1/2, RZG2L-VERSA eth0/1) one working
    port made every port that had an IP pass. With an interface set, the
    test now:
    1. checks the link: `/sys/class/net/<iface>/carrier` must be 1. It
       fails with "No link on eth1" or "Interface eth3 does not exist".
    2. pings through that port: `ping -I <iface> -c 10 8.8.8.8`. It
       fails with "unreachable through eth1" if the port has no gateway.

    Replies are counted from the ping summary line. Boards with no
    interface name set (AM62L, RZG2L-OPTIMA) still ping through the
    default route, with no link check.
  - **USB Host (all boards):** `lsusb` only skipped root hubs, so a hub
    chip on the board passed with nothing plugged in. The test now reads
    `/sys/bus/usb/devices/*` and skips root hubs (`usbN`) and every hub
    (class `09`). Each device is logged.
  - **RTC (all boards):** first lists `/sys/class/rtc/rtc*` with driver
    names and marks the one `hwclock` reads (rtc0). Fails if there is no
    RTC. Warns if there is more than one, since a working SoC RTC could
    hide a dead external RTC chip.
  - **Camera (RZG2L-OPTIMA, RZG2L-VERSA):** `dmesg | grep "ov"` matched
    any line containing "ov" (remove, overlay, provider, governor...),
    so an unrelated "registered" line could pass with no camera fitted.
    Only lines naming an `ovNNNN` sensor count now. Any of those lines
    with fail / error / not found / timeout / wrong chip / invalid makes
    the test fail.
  - **RS485 (AM62L):** only PC->board was checked, so a board that could
    not transmit passed. It now also checks that the PC adapter receives
    all 5 board messages (`Host RX` lines), like AM64x.

### Notes / known issues
- **Not fixed, need board details:**
  - RZG2L-OPTIMA and RZG2L-VERSA use the USB Host test for **USB OTG**
    too. One USB stick in either port passes both rows. To fix this, the
    test needs to know which USB controller each port is on.
  - AM62L **USB OTG** also passes on UDC state `attached` (cable
    detected but not enumerated by the PC), not only `configured`.
  - AM62L **CAN** counts only the board's own candump frames. These need
    an ACK from another node, so the bus is exercised, but the frame
    content at the PC is not checked as on AM64x.
- The Ethernet, USB, RTC and camera changes were tested with simulated
  board output. Check them on a real board.
- The rail list comes from the "POWER SECTION" sheet of
  `AM64X_Test_Report.xlsx`. That sheet is still titled
  "AM62L STAMP SOM", so check the rails against the AM64X-OPTIMA
  schematic and edit `"inspection"` in its `config.py` if they differ.
- 1.2.0 (Windows exe build) was never released on its own. 1.3.0 is the
  first version to build as an exe.

## [1.2.0] - 2026-12-07

### Added

#### Windows exe build (see `BUILD.md`)
- `Calixto-SOM-Testing-Suite.spec` (PyInstaller):
  - builds one exe file with no console window
  - Python, Qt, pyserial, openpyxl, all board packages and all images are
    built in
  - board packages are listed explicitly (`collect_submodules("Boards")`),
    because `Boards/registry.py` finds them at runtime and PyInstaller
    can't see them through imports
  - images are kept at the same relative paths, so the code finds them
    unchanged. The full-size `*_original.*` photos (8 MB) are left out.
  - Windows file properties (company, product, file and product version)
    are read from `app/version.py` at build time
  - not bundled, to keep the exe small: tkinter, numpy, pandas, PyQt5/6,
    `tools/`
- `build_windows.bat`: one-click build
  - creates `.venv-build\`, installs `requirements.txt` +
    `requirements-build.txt`, runs PyInstaller
  - output: `dist\Calixto-SOM-Testing-Suite-v<version>.exe`
- `requirements-build.txt`: `pyinstaller>=6.10`.
- `app/assets/calixto.ico`: Calixto logo icon (16–256 px), used for the
  exe and the window/taskbar.
- `BUILD.md`: one-time Windows setup, build steps, checks before release,
  release checklist, troubleshooting (SmartScreen, antivirus, COM port
  drivers, crash messages).
- `INSTALL_WINDOWS.md`: installing the exe on a Windows test PC
  - USB-serial drivers: CP210x console, FTDI RS485, CH340 USB-CAN
  - folder, first start with the SmartScreen / antivirus warning,
    shortcuts
  - checking the install, updating to a new version, uninstalling,
    troubleshooting
- `.gitattributes`: `*.bat` files keep Windows (CRLF) line endings.
  `cmd` can mishandle `goto` labels in batch files with Linux line
  endings.
- The window now has the Calixto icon (`app/app_window.py`).

### Changed
- Excel report export (`app/main_window.py`, `export_report`) now uses
  only `openpyxl`, without `pandas`:
  - the same coloured PASS/FAIL cells
  - plus a bold header row and column widths fitted to the content
  - Why: bundling pandas (and numpy) would add about 50 MB to the exe just
    to write one sheet
  - If openpyxl is missing, the export still falls back to CSV, as before.
- `requirements.txt`: added `openpyxl>=3.1`.
  - Before, neither pandas nor openpyxl was listed, so on a PC without
    them the `.xlsx` export quietly saved a `.csv` instead.
  - On the Linux station run `pip install -r requirements.txt` once, so
    Excel export works there too.
- `.gitignore`: added `build/`, `dist/`, `.venv-build/`.

### Notes
- The exe can only be built on Windows. PyInstaller doesn't build for
  another operating system.
- Tested on Linux with the same spec: the packaged build starts, shows
  v1.2.0, lists all 4 boards with their photos, and contains every board
  module, `serial.tools.list_ports` and openpyxl.
  - The first Windows build should still be checked with the "Check the
    exe" steps in `BUILD.md`.
- The exe isn't code-signed, so Windows SmartScreen warns on first start
  ("More info" > "Run anyway").

---

## [1.1.0] - 2026-12-07

### Added

#### New board: AM64X-OPTIMA (`Boards/models/am64x_optima/`)
- Peripherals:
  - eMMC
  - USB Host
  - RTC
  - Ethernet 0/1/2 (`eth0`, `eth1`, `eth2`)
  - CAN (`main_mcan0`, 200 kbit/s)
  - RS485 (`/dev/ttyS1`)
- No display, DTBO or USB OTG sections. AM64x has no display subsystem.
- Board photo `assets/am64x_optima.png`: a 400 px copy of the full-size
  photo, brightened (gamma 0.7) to match the other board cards.
  `am64x_optima_original.png` / `.jpg` hold the full-size camera files and
  are not loaded by the app.
- Pre-test checklist image `assets/am64x_optima_warning.png`.
- Checklist note: "Keep the boot mode switch at 0001 for SD boot."
- Listed second on the board-select page (`order: 15`).

#### Per-board checklist notes
- A board's `config.py` can now set `"warning_notes": [...]` in its
  `BOARD` dict.
- Each note shows as a highlighted line under the image in the pre-test
  checklist popup (`app/board_select.py`).

#### AM64X-OPTIMA CAN test
- The USB-CAN adapter (CH340, serial "AA 55" protocol, 2 Mbaud, 2 stop
  bits) is set to the board's bitrate (standard IDs, normal mode) at the
  start of every run.
  - Before, the app never configured the adapter. If the adapter's
    bitrate differed from the board's, nothing ACKed the frames and the
    test failed.
- The PC keeps the adapter port open while the board sends.
  - Every frame the adapter actually receives is logged as
    `[CAN] Host RX: 123#11111111`.
- Pass now needs both:
  - the PC adapter received 10/10 test frames
  - the board's `candump` captured 10/10 frames

#### AM64X-OPTIMA RS485 test
- GPIO number of the DE/RE pin (GPIO1_54): read from the `601000.gpio`
  chip base at runtime (base + 54, normally 676). Falls back to 676.
- Interim fix for the DE/RE pin's pinmux: at the start of the test, the
  test reads pad config `0x000F4238`.
  - If TX_DIS (bit 21) is set, it clears it and enables input by writing
    `0x00054007` with `devmem2`, and logs a warning.
  - If the pad is already correct, it writes nothing.
- The PC keeps the RS485 adapter port open while the board transmits.
  - Every line the PC actually receives is logged as
    `[RS485] Host RX: 'Hello from AM64x RS485 test N'`.
  - The PC's own replies are ignored if the adapter echoes them.
- The board reads replies with `timeout 3 cat /dev/ttyS1` (`microcom` is
  not needed). The port is set up with `stty ... -echo raw`.
- Pass now needs both:
  - board -> PC: 5/5 lines
  - PC -> board: 5/5 replies
- The result shows both counts, e.g.
  `board->PC 5/5, PC->board 5/5 on /dev/ttyS1`.

#### Cancel Tests button
- A red button under **Run All Tests**. It can only be clicked while tests
  are running or queued.
- What it does:
  - stops the running test at its next board command
    (`SerialSession.cancel_event` / `TestCancelled`)
  - sends Ctrl-C to the board
  - skips the rest of the queue
- The stopped test shows **STOPPED** and is not saved, so it appears as
  NOT TESTED in the report.
- A cancelled test skips its own cleanup on the board, e.g. GPIO 676 may
  stay exported. The next run still works.

#### Version number and changelog
- `app/version.py`, shown in the window title, splash screen and
  test-page header.
- This `CHANGELOG.md`.

### Changed

#### Run All Tests logs in first and waits for the shell
- Run All sends `root` to the console, then waits for the shell prompt
  (a line ending in `#` or `$`, with the board no longer printing) before
  the first test starts.
- If a `login:` prompt appears while it waits, it sends `root` again.
  This covers a board that was still booting when Run All was clicked.
- After 30 s (`LOGIN_TIMEOUT_MS`) it starts the tests anyway, with a
  warning.
- The console shows `[*] Shell ready after X s, starting tests.`
- Why it waits for the prompt instead of a fixed delay: on AM64x the first
  login after boot takes about 10 s before the shell accepts commands
  (systemd login, a terminal-size query the shell waits ~2 s on, GPL
  notice). With fixed 2 s / 3 s delays, eMMC (the first test) failed
  after every reboot.
- If a shell is already open, `root` just prints
  `root: command not found` and the tests start within about 0.5 s.

#### Run All Tests no longer stalls on a missing adapter port
- Before, if no CAN adapter port was selected, Run All stopped at CAN and
  never reached RS485.
- Now a CAN or RS485 test without a port is marked **FAIL** ("Not run:
  ... port selected") and the run continues.
- Clicking one of those tests on its own still only shows the warning.
- If the board disconnects in the middle of Run All, the remaining tests
  are cancelled with a message. Run All can be started again.

#### Report export: columns follow the board
- The Excel/CSV report has one column per peripheral in the board's
  `config.py`, plus displays.
- Before, the columns were a fixed list of seven. Results for
  `ethernet0/1/2`, `mipi_csi` etc. were missing from the report (also on
  RZG2L-VERSA).

#### Console rendering
- A bare carriage return goes back to the start of the line, and the text
  after it overwrites the line. `ESC[K` erases to the end of the line.
  - The U-Boot countdown (`Hit any key to stop autoboot: 2 -> 1 -> 0`) now
    updates in place instead of printing a new line each second.
- These escape sequences are now removed completely:
  - OSC, e.g. systemd's `ESC]3008;start=...;type=session ESC\`, which
    showed up as `]3008;start=...` junk after login
  - DCS/PM/APC, e.g. `ESC P+q6E616D65 ESC\`
  - charset selects and two-byte escapes (`ESC 7`, `ESC M`, ...)
- An escape sequence split across two serial reads is held until the rest
  arrives, so it never leaks into the console.
- App messages (`[*]`, `[PASS]`, test logs) always start on a new line.
  Before, they were appended to the shell prompt, e.g.
  `root@am64x-optima-1gb:~#     [RS485] Transmitting`.
- Blinking block cursor at the end of the console output. It shows while
  the console has focus.

### Notes / known issues
- **AM64X-OPTIMA DTS:** the pinmux entry for pad `0x0238` (ball B16,
  GPIO1_54, RS485 DE/RE) is commented out in
  `k3-am64x-calixto-optima_1GB.dts` in the build currently on the SD card.
  - Without it the pad stays at its reset value `0x00214007` (TX_DIS set,
    output driver off). The board can send on RS485 but never receive.
  - Fix: restore the entry, e.g.
    `AM64X_IOPAD(0x0238, PIN_INPUT_PULLDOWN, 7)`.
  - Until then the RS485 test applies the `devmem2` workaround on each
    run.
- `tools/usb_can_adapter_v1.py` (standalone, not used by the app): inject
  mode is broken (`inject_data_frame` never sends a frame). The app uses
  its own adapter code in `Boards/models/am64x_optima/tests.py`.
- AM62L-STAMP still has its own copy of the CAN/RS485 tests. It does not
  configure the CAN adapter and does not log host-side RX.

---

## [1.0.0] - before 2026-12-05

Baseline: the app as it was before the changes above. It had no version
number at the time.

- Boards:
  - AM62L-STAMP: eMMC, USB Host, USB OTG, RTC, Ethernet, CAN, RS485,
    MIPI DSI / Parallel RGB display checks, DTBO overlay selection
  - RZG2L-OPTIMA
  - RZG2L-VERSA
- RZG2L boards: CAN, RS485 and MIPI DSI shown as SOON.
- Boards are found automatically from the folders in `Boards/models/`.
- Serial console with interactive input, Login / Reboot buttons, per-test
  PASS/FAIL pills, Run All Tests, SOM/EVB serial entry and Excel/CSV
  report export.
