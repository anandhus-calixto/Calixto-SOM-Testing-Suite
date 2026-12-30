# Contributing: adding a new board

A board is one folder under `Boards/models/`. The app finds it by itself
(`Boards/registry.py`), so you don't edit any app code to add one. The
Windows exe also picks it up: the build includes every board package and
every `assets/` folder.

Contents:
1. [How to send your board (patch)](#1-how-to-send-your-board-patch)
2. [Folder layout](#2-folder-layout)
3. [`__init__.py`](#3-__init__py)
4. [`config.py`: the board definition](#4-configpy-the-board-definition)
5. [`tests.py`: the test functions](#5-testspy-the-test-functions)
6. [Writing tests that can't pass by mistake](#6-writing-tests-that-cant-pass-by-mistake)
7. [Photos](#7-photos)
8. [Run and check it](#8-run-and-check-it)
9. [Checklist before sending the patch](#9-checklist-before-sending-the-patch)
10. [For maintainers: applying a patch](#10-for-maintainers-applying-a-patch)

---

## 1. How to send your board (patch)

Engineers don't push to this repository and don't fork it. You build and
test the board on your own copy, then send it to the maintainers as a
**git patch** by email. The maintainers review it, apply it and release
it (see section 10).

### One-time setup

```bash
git clone https://github.com/anandhus-calixto/Calixto-SOM-Testing-Suite.git
cd Calixto-SOM-Testing-Suite
git config user.name  "Your Name"
git config user.email "you@calixto.co.in"
```

Your name and email go into the patch, so the board is credited to you
when it's applied. If you can't clone the repository, ask the
maintainers for a copy. They can send a `git bundle` file, which you
clone the same way: `git clone Calixto-SOM-Testing-Suite.bundle`.

### Each new board

1. **Start from the latest release tag.** Ask the maintainers which one
   it is, or list them with `git tag`:
   ```bash
   git fetch --tags
   git checkout -b board/imx93-optima v1.3.0
   ```
2. **Add the board** (sections 2-7) and **test it on real hardware**
   (section 8).
3. **Commit only the board folder:**
   ```bash
   git add Boards/models/imx93_optima
   git commit -m "Add IMX93-OPTIMA board"
   ```
   It can be more than one commit. Write a clear message for each, not
   "fix".
4. **Create the patch**, with every commit since the tag you started from:
   ```bash
   git format-patch v1.3.0..HEAD -o patches/
   ```
   This writes one file per commit, e.g.
   `patches/0001-Add-IMX93-OPTIMA-board.patch`. The photos are included
   (as binary data).
5. **Email the patch files** to the maintainers, zipped if there are
   several, with:
   - the board name and SoC, and the tag you started from (e.g. `v1.3.0`)
   - the list of peripherals and their settings (interfaces, bitrates,
     GPIOs, tty devices)
   - a **Run All** log copied from the app's terminal, showing every result
   - anything not tested yet, or known problems

**Don't edit** `app/version.py`, `CHANGELOG.md` or `README.md`. The
maintainers update those when they apply the patch, so patches from
different engineers don't clash.

Send one board per patch set. If your board needs a change in `app/`,
talk to the maintainers first and send that as a separate patch.

### Changes after review

If the maintainers ask for changes, fix them on the same branch, commit,
and run `git format-patch v1.3.0..HEAD -o patches-v2/`. Send all of
`patches-v2/`, not only the new commit.

---

## 2. Folder layout

Copy the closest existing board and rename it. `am64x_optima` is the most
complete example (CAN and RS485 with PC adapters, three Ethernet ports,
power and visual inspection).

```
Boards/models/imx93_optima/        <- lowercase, underscores, no leading "_"
├── __init__.py                    <- exposes BOARD
├── config.py                      <- name, photos, peripherals, options
├── tests.py                       <- one function per peripheral test
└── assets/
    ├── imx93_optima.png           <- board photo (board list)
    └── imx93_optima_warning.png   <- what to connect (popup before testing)
```

The folder name is the board's internal key. A folder starting with `_`
is ignored, so you can use that to switch a board off while you work.

---

## 3. `__init__.py`

Always the same two lines:

```python
from .config import BOARD

__all__ = ["BOARD"]
```

---

## 4. `config.py`: the board definition

```python
"""IMX93-OPTIMA board definition."""
import os
from functools import partial

from .tests import test_emmc, test_ethernet, test_rtc, test_usb_host, test_can, test_rs485

BOARD_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BOARD_DIR, "assets")

# (key, name shown on the button and in the report, test function)
PERIPHERALS = [
    ("emmc", "eMMC", test_emmc),
    ("usb_host", "USB Host", test_usb_host),
    ("rtc", "RTC", test_rtc),
    ("ethernet0", "Ethernet 0", partial(test_ethernet, iface="eth0")),
    ("ethernet1", "Ethernet 1", partial(test_ethernet, iface="eth1")),
    ("can", "CAN", partial(test_can, iface="can0", bitrate=500000)),
    ("rs485", "RS485", partial(test_rs485, tty_dev="/dev/ttymxc2")),
    ("mipi_csi", "MIPI CSI", None),          # None = shown as SOON, disabled
]

BOARD = {
    "display_name": "IMX93-OPTIMA",
    "subtitle": "8 peripherals · Dual Ethernet · eMMC · USB · RTC · CAN · RS485",
    "image_path": os.path.join(ASSETS_DIR, "imx93_optima.png"),
    "warning_image": os.path.join(ASSETS_DIR, "imx93_optima_warning.png"),
    "warning_notes": [
        "Set the boot switch to SD boot before powering on.",
    ],
    "peripherals": PERIPHERALS,
    "controls": {
        "show_login": True,
        "show_reboot": True,
        "dtbo_options": [],
    },
    "displays": [],
    "inspection": [
        ("Visual Inspection", [
            ("Component Missing", "Missing", "List the missing components (e.g. R12, C45, U3):"),
            ("Damage", "Damaged", "Describe the damage (component and what is wrong):"),
        ]),
        ("Power Section", ["VDD_3V3", "VDD_1V8", "VDD_0V8"]),
    ],
    "order": 40,
    "enabled": True,
}
```

### Keys

| Key | Required | What it does |
|---|---|---|
| `display_name` | yes | Board name in the board list, the test page title and the Excel report title (`<name> SOM`). |
| `subtitle` | yes | One line under the name in the board list. |
| `image_path` | no | Board photo in the board list. It's skipped if the file is missing. |
| `warning_image` | no | Picture in the "connect these peripherals" popup shown before the test page opens. |
| `warning_notes` | no | List of text lines shown under that picture, each with a ⚠. Use it for boot switch settings, jumpers and similar. |
| `peripherals` | yes | List of `(key, name, function)`. Each one becomes a test button and a report column, in this order. **Run All** runs them in this order too. A function of `None` shows the row as **SOON** and disables it (a placeholder until the test is written). |
| `controls.show_login` / `show_reboot` | no (default `True`) | Show the **Login (root)** and **Reboot Board** buttons. |
| `controls.dtbo_options` | no | List of `(label, overlay path)` for the DTBO dropdown. It also needs `dtbo_runner` (see `am62l_stamp`). |
| `displays` | no | Display names checked by eye (a Yes/No dropdown each). |
| `inspection` | no | **Power & Visual Inspection** tick boxes, as a list of `(group, [items])`. An item can be a plain string (a tick box, e.g. a voltage rail) or `(name, fault word, dialog prompt)` (a "No <name>" tick box plus a button that opens a box to list faults). When this key is set, the Excel report has a "Power & Visual Inspection" sheet. |
| `order` | no (default 100) | Position in the board list, lowest first. The current boards use 10-30, so use 40 or higher. |
| `enabled` | no (default `True`) | `False` hides the board. |

### Peripheral keys with a special meaning

The test page gives extra arguments to two keys. Keep these exact keys
for these peripherals:

| Key | Extra argument | Comes from |
|---|---|---|
| `can` | `can_port="/dev/ttyUSB2"` | **USB CAN Adapter** port in CONNECTIONS |
| `rs485` | `host_port="/dev/ttyUSB1"` | **RS485 Adapter** port in CONNECTIONS |

If the port isn't selected, the test isn't started. It's marked FAIL with
a reason, and **Run All** goes on to the next test.

Every other key is free. Use short lowercase keys (`ethernet0`,
`usb_otg`, `mipi_csi`) and keep them unique within the board.

---

## 5. `tests.py`: the test functions

### The contract

```python
def test_something(session, log_fn, **kwargs) -> tuple[bool, str]:
    ...
    return True, "Short result shown in the log and in the report remarks"
```

- `session.run_command_capture(cmd, wait_seconds)` sends `cmd` to the
  board's console and returns everything the console printed during the
  next `wait_seconds`. That includes the echo of the command itself and
  the shell prompt.
- `log_fn("text")` writes a line to the app's terminal. Log what you
  found, not only the verdict, so a failure can be understood from the
  log.
- Return `(passed, detail)`. `detail` is one line. For failures it's
  copied into the REMARKS column of the report.
- Tests run on a background thread. Don't touch Qt widgets from a test
  (except through `QMetaObject.invokeMethod`, as in
  `am62l_stamp/tests.py: test_visual_display`).
- **Cancel Tests** works by making `run_command_capture` raise
  `TestCancelled`. Don't catch every exception around it. If you open
  serial ports or other resources, close them in a `finally:` block.
- If the test raises an exception, the app marks it FAIL with the
  exception text, so the app doesn't crash.
- The user is already logged in when a test runs. **Run All** sends
  `root` and waits for the shell prompt first.

Board-specific values (interface names, GPIO numbers, bitrates, tty
devices) should be function arguments, set with `functools.partial` in
`config.py`, as in the example above.

### Reusing existing tests

Each board has its own `tests.py`, so a change for one board can't break
another. Copy the functions you need from an existing board. These are
the current versions with all the checks from section 6:

| Peripheral | Copy from |
|---|---|
| eMMC, Ethernet, USB Host, RTC | any board (identical everywhere) |
| CAN with the CH340 USB-CAN adapter | `am64x_optima/tests.py` (`test_can` and its helpers) |
| RS485 with a USB-RS485 adapter | `am64x_optima/tests.py` (`test_rs485`) or `am62l_stamp` |
| USB OTG (gadget state) | `am64x_optima/tests.py` (`test_usb_otg`) |
| Camera (OmniVision sensor) | `rzg2l_optima/tests.py` (`test_camera`) |
| Display checked by eye | `am62l_stamp/tests.py` (`test_visual_display`) |

---

## 6. Writing tests that can't pass by mistake

A test that passes on a broken board is worse than no test. These are
real mistakes found in this project. Check your tests against each one.

1. **Find the specific device, not something similar.**
   - An SD card is also `mmcblkN`, so the eMMC test checks
     `/sys/block/mmcblkN/device/type` = `MMC`. The device numbers change
     between boards and boots.
   - A USB hub chip on the board is a USB device too, so the USB test
     ignores hubs (class `09`).
   - `dmesg | grep "ov"` matches "remove", "overlay" and others, so the
     camera test looks for `ov` plus 4 digits.
2. **Test each port on its own.** On a board with several Ethernet ports,
   a plain `ping` uses the default route, so one good port makes every
   port pass. Use `ping -I <iface>` and check
   `/sys/class/net/<iface>/carrier`.
3. **Check both directions.** For CAN and RS485, check that the PC
   adapter received what the board sent (log it as `Host RX: ...`) **and**
   that the board received what the PC sent.
4. **Don't match your own command.** The captured text starts with the
   echo of the command you sent. If the pass pattern appears in the
   command, it always matches. Print a marker at the start of the line
   and match it with `^` and `re.MULTILINE`:
   ```python
   out = session.run_command_capture(
       'echo "CARRIER $(cat /sys/class/net/eth0/carrier)"', wait_seconds=1.0)
   m = re.search(r"^CARRIER (\d)\s*$", out, re.MULTILINE)
   ```
   In the echoed command line, the marker comes after the prompt, so `^`
   doesn't match it.
5. **Require the full count.** If 10 frames are sent, require 10, not
   "more than 0".
6. **Give `wait_seconds` enough time** for the slowest normal case (e.g.
   ping x10 takes about 10 s, so use 13). If output arrives after the
   wait, it ends up in the next test's capture.
7. **Fail with a reason a technician can act on**, e.g. "No link on
   eth1: cable unplugged or PHY not working", not "failed".
8. **Prove the failure case.** Before sending the patch, unplug the
   cable, remove the SD card or disconnect the adapter, and check that
   the test **fails**.

---

## 7. Photos

| File | Shown | Size |
|---|---|---|
| `<board>.png` | Board list (scaled to 88x88) | about 400-800 px wide, PNG |
| `<board>_warning.png` | Popup before testing (scaled to fit 400x250) | about 1000-1200 px wide, showing which cables and adapters to connect |

- Use PNG, and keep each file under about 1 MB. The exe includes every
  image.
- Make the brightness similar to the other boards' photos.
- Files with `_original` in the name are **not** included in the exe. Use
  that to keep a full-size camera original next to the resized photo,
  but don't commit large originals unless they're needed.

---

## 8. Run and check it

```bash
pip install -r requirements.txt
python3 main.py          # or ./run.sh
```

1. The board appears in the list, in the right position, with its photo.
2. The popup shows the warning picture and notes.
3. On a real board, run each test on its own, then **Run All**. Each test
   should PASS and the log should show what was found.
4. Break each peripheral (section 6.8) and check that its test FAILs with
   a clear reason.
5. Click **Export Results** and open the `.xlsx`. Check the column names
   and, if you set `inspection`, the inspection sheet.
6. Optional: on Windows, run `build_windows.bat` and check the board in
   the exe (see `BUILD.md`).

To check that all boards load without the GUI:
```bash
python3 -c "from Boards.registry import BOARDS; print(list(BOARDS))"
```

---

## 9. Checklist before sending the patch

- [ ] Branch started from the latest release tag (`git checkout -b
      board/<name> v1.3.0`).
- [ ] Only `Boards/models/<board>/` changed: `__init__.py`, `config.py`,
      `tests.py` and `assets/`. No changes to `app/`, `app/version.py`,
      `CHANGELOG.md` or `README.md`.
- [ ] The `can` / `rs485` keys are used for those peripherals.
- [ ] Each test checked against section 6, and each one seen to FAIL with
      its peripheral disconnected.
- [ ] Photos added, PNG, under about 1 MB each.
- [ ] Clear commit messages, and `git config user.name` / `user.email`
      set to your own name and email.
- [ ] Patch created with `git format-patch <tag>..HEAD -o patches/`.
- [ ] Email includes the board name and SoC, the start tag, the
      peripherals and their settings, a **Run All** log, and anything not
      tested.
- [ ] No passwords, IP addresses of internal servers, or customer data in
      the code, photos or logs.

---

## 10. For maintainers: applying a patch

1. **Check that it applies**, on a branch from the tag the engineer
   started from:
   ```bash
   git checkout -b board/imx93-optima v1.3.0
   git apply --check patches/*.patch
   ```
2. **Apply it.** This keeps the engineer as the author:
   ```bash
   git am --3way patches/*.patch
   ```
   If it stops on a conflict, fix the files, `git add` them and run
   `git am --continue`. To give up and go back, run `git am --abort`.
3. **Review it:**
   ```bash
   git log --stat v1.3.0..HEAD           # only Boards/models/<board>/ should change
   git diff v1.3.0..HEAD -- Boards/models/imx93_optima/tests.py
   ```
   Check the tests against section 6, the Run All log from the email,
   and the photos.
4. **Run it**: `python3 main.py`, with a real board if possible
   (section 8).
5. **Release it:**
   - Raise MINOR in `app/version.py` (e.g. `1.3.0` -> `1.4.0`).
   - Add the board to `CHANGELOG.md`, using the notes from the email,
     and to the board list in `README.md`.
   - Commit, merge into the main development branch, then tag and push:
     ```bash
     git commit -am "1.4.0: add IMX93-OPTIMA board"
     git tag -a v1.4.0 -m "v1.4.0: IMX93-OPTIMA board"
     git push && git push origin v1.4.0
     ```
   - Tell the engineers the new tag, so the next board starts from it.

**If the engineer sends a folder instead of a patch** (no git): copy it to
`Boards/models/<board>/`, then review, run and release it as above. Use
`git commit --author="Name <email>"` to credit them.
