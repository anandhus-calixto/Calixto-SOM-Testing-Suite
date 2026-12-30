# Calixto-SOM-Testing-Suite

Python based software to automate the testing of SOMs.

Desktop app (Windows/Linux) for testing embedded board peripherals over the
debug UART. Open it, pick an evaluation board from the catalog, connect
to its debug UART, and run one-click pass/fail checks for each peripheral.

**Current version: 1.3.0.** The version is set in `app/version.py`, and
the changes in each version are listed in [CHANGELOG.md](CHANGELOG.md).
When you change the app, bump the version and add a changelog entry.
The top of CHANGELOG.md explains which number to raise for which kind of
change, with examples.

**Windows exe:** see [BUILD.md](BUILD.md). On a Windows PC, run
`build_windows.bat` to get `dist\Calixto-SOM-Testing-Suite-v<version>.exe`.
It has the same version number as the Linux app. To set it up on a
Windows test PC (drivers, folder, shortcut, updates), see
[INSTALL_WINDOWS.md](INSTALL_WINDOWS.md).

## Supported boards

To add a board, see [CONTRIBUTING.md](CONTRIBUTING.md): folder layout,
config keys, how to write tests that can't pass by mistake, how engineers
send a board as a git patch, and how maintainers apply it.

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
3. Boards with a **Power & Visual Inspection** section (AM64X-OPTIMA):
   check the SOM and measure each voltage rail, then tick each item that
   is OK (**All OK** ticks a whole group). If components are missing or
   damaged, click **Missing...** / **Damaged...** and list them. Ticked
   items are exported as `PASS`, reported faults as `FAIL: <list>`, and
   unticked items as `NOT CHECKED`. The box folds like CONNECTIONS.
   **Export Results** (.xlsx) writes the paper-report layout: a
   "Power & Visual Inspection" sheet and a "Peripheral Test" sheet. The items are set per board in
   `config.py` under `"inspection"`.
4. Click any peripheral button to run its test, or **Run All Tests** to
   go through all of them in sequence. Run All first sends `root` and
   waits for the shell prompt, so it works straight after a reboot.
   **Cancel Tests** stops the running test and skips the rest. Each
   peripheral shows a status pill:
   `IDLE` → `RUNNING` → `PASS` / `FAIL` (or `STOPPED` if cancelled).

## Test logic

| Peripheral | Command(s) sent | Pass condition |
|---|---|---|
| Ethernet | `/sys/class/net/<iface>/carrier`, `ifconfig <iface>`, then `ping -I <iface> -c 10 8.8.8.8` | Link up (carrier 1), non-loopback IP **and** 10/10 ping replies **through that port**. Boards with no interface name set skip the link check and ping through the default route |
| USB Host | reads `/sys/bus/usb/devices/*` (vendor:product, class, name) | A device other than a root hub (`usbN`) or a hub chip (class `09`) is plugged in |
| eMMC | reads `/sys/block/mmcblk*/device/type` and `size` | An mmcblk device of type `MMC` (eMMC) is found, size captured. An SD card (type `SD`) does **not** count |
| RTC | lists `/sys/class/rtc/rtc*`, then `hwclock` (x5, 1.5s apart) | An RTC exists and at least 2 of 5 timestamps differ (clock is ticking). Logs which RTC `hwclock` reads (rtc0) |
| Camera Detect | `dmesg \| grep -iE "ov[0-9]{4}"` | A line naming an `ovNNNN` sensor says registered/detected, and no sensor line reports an error |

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
