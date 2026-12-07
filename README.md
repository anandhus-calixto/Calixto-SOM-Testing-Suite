# Calixto-SOM-Testing-Suite

Python based software to automate the testing of SOMs.

Desktop app (Windows/Linux) for testing embedded board peripherals over the
debug UART. Open it, pick an evaluation board from the catalog, connect
to its debug UART, and run one-click pass/fail checks for each peripheral.

**Current version: 1.1.0.** The version is set in `app/version.py`, and
the changes in each version are listed in [CHANGELOG.md](CHANGELOG.md).
When you change the app, bump the version and add a changelog entry.
The top of CHANGELOG.md explains which number to raise for which kind of
change, with examples.

## Supported boards

- **AM62L-STAMP-EVB** — eMMC, USB Host, USB OTG, RTC, Ethernet, CAN, RS485 (fully tested; MIPI DSI / Parallel RGB via DTBO)
- **AM64X-OPTIMA-EVB** — eMMC, USB Host, RTC, Ethernet 0/1/2, CAN, RS485
  (no display). CAN and RS485 check both directions, and log what the PC
  adapter received. RS485 needs the pad 0x0238 pinmux workaround until
  the DTS is fixed (see CHANGELOG 1.1.0).
- **RZG2L-OPTIMA-EVB** — eMMC, USB Host, USB OTG, RTC, Ethernet, CAN*,
  RS485*, MIPI CSI, MIPI DSI*
- **RZG2L-VERSA-EVB** — same set as OPTIMA, plus a second Ethernet port
  (Ethernet 0 / Ethernet 1)

\* CAN, RS485, and MIPI DSI are placeholders — shown as **SOON** in the
panel and disabled until their test steps are defined. Swap in a real
test function for them in the board's `tests.py` + `config.py` when
ready.

## Project layout

```
main.py                     entry point
app/                        shared UI + serial code (board-agnostic)
  assets/                   shared logos / splash images
Boards/
  registry.py               auto-discovers boards, builds BOARDS
  models/
    am62l_stamp/            fully tested
      config.py             peripherals, controls, DTBO options, image paths
      tests.py              board-specific test logic
      assets/               board photo + pre-test checklist image
    rzg2l_optima/           same structure
    rzg2l_versa/
tools/usb_can_adapter_v1.py standalone USB-CAN adapter script (not imported by the app)
```

## Adding a new board

1. Copy an existing folder in `Boards/models/` to `Boards/models/<new_board>/`.
2. Edit `config.py` (peripherals, `BOARD` dict) and `tests.py`, drop images in `assets/`.
3. Run the app - the board appears automatically. Set `"enabled": False` to hide it, `"order"` to sort it.


## How it works

1. Pick the COM port your board's debug UART enumerates as, set the baud
   rate (default 115200), click **Connect**.
2. The board's boot log and shell prompt appear live in the terminal pane.
   You can type commands directly (e.g. log in, `ls`, anything) using the
   input box at the bottom — it's a real interactive terminal.
3. Click any peripheral button to run its test, or **Run All Tests** to
   go through all of them in sequence. Run All first sends `root` and
   waits for the shell prompt, so it works straight after a reboot.
   **Cancel Tests** stops the running test and skips the rest. Each
   peripheral shows a status pill:
   `IDLE` → `RUNNING` → `PASS` / `FAIL` (or `STOPPED` if cancelled).

## Test logic

| Peripheral | Command(s) sent | Pass condition |
|---|---|---|
| Ethernet | `ifconfig`, then `ping -c 10 8.8.8.8` | Non-loopback IP found **and** all 10 ping replies received |
| USB Host | `lsusb` | A device is listed besides the standard Linux root hub |
| eMMC | `lsblk` | An `mmcblk*` device line is found, size captured |
| RTC | `hwclock` (x5, 1.5s apart) | At least 2 of 5 timestamps differ (clock is ticking) |
| Camera Detect | `dmesg \| grep "ov"` | Output contains a registered/detected keyword |

## Notes / things to tune for your board

- All tests assume you're already logged into a Linux shell on the debug
  UART. If your board needs a login sequence, do that once manually in the
  terminal pane after connecting — the shell session stays open for all
  subsequent tests.
- Timeouts are generous but fixed (no prompt-detection). If a command on
  your board is slower than the built-in wait, edit the `wait_seconds`
  value for that test in the board's `tests.py`.
- USB root-hub filtering assumes the standard Linux `1d6b:000x` vendor:product
  IDs — adjust `ROOT_HUB_IDS` in the board's `tests.py` if your kernel's hub
  IDs differ.
- Camera sensor name pattern (`"ov"`) matches OmniVision-style sensor
  driver names (ov5640, ov2640, etc.) as specified — change the grep
  pattern in `test_camera()` if your sensor uses a different prefix.
