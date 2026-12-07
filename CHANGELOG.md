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

(Only 1.0.0 and 1.1.0 are real so far. The rest is an example.)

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
