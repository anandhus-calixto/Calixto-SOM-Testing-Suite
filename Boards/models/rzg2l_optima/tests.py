"""
rzg2l_optima/tests.py
Board-specific test logic for RZG2L-OPTIMA.
Pass/fail logic for each peripheral test. Each function takes a
SerialSession, sends the required command(s) over UART, and returns
(passed: bool, detail: str).

NOTE ON SHELL PROMPTS:
This assumes a standard Linux shell is reachable on the debug UART (i.e.
you are already logged in). No prompt-string matching is used - instead
each test waits a fixed, generous duration and pattern-matches the
captured text. If your board's shell echoes commands or has a distinct
prompt, that text is harmless noise to the regexes below.
"""

import re
import time


# ----------------------------------------------------------------------
# 1. Ethernet: ifconfig [iface] -> find an IP, then ping 8.8.8.8 x10
#    iface=None targets whatever ifconfig shows by default (single-eth
#    boards). Pass iface="eth0" / "eth1" for boards with more than one
#    Ethernet port.
# ----------------------------------------------------------------------
def test_ethernet(session, log_fn, iface=None):
    """With iface set, the port itself must have a link (carrier), an IP
    and answer the ping on its own: `ping -I <iface>`. A plain ping takes
    the default route, so on a multi-port board one good port made every
    port pass."""
    cmd = f"ifconfig {iface}" if iface else "ifconfig"
    tag = f"ETH:{iface}" if iface else "ETH"

    if iface:
        out = session.run_command_capture(
            f"echo \"CARRIER {iface} $(cat /sys/class/net/{iface}/carrier 2>/dev/null || echo none)\"",
            wait_seconds=1.0)
        m = re.search(r"^CARRIER \S+ (\w+)\s*$", out, re.MULTILINE)
        carrier = m.group(1) if m else "?"
        log_fn(f"[{tag}] Link (carrier): {carrier}")
        if carrier == "none":
            return False, f"Interface {iface} does not exist."
        if carrier != "1":
            return False, f"No link on {iface}: cable unplugged or PHY/port not working."

    log_fn(f"[{tag}] Running '{cmd}' ...")
    out = session.run_command_capture(cmd, wait_seconds=2.0)

    ip_matches = re.findall(r"inet (?:addr:)?(\d+\.\d+\.\d+\.\d+)", out)
    ip_matches = [ip for ip in ip_matches if not ip.startswith("127.")]

    if not ip_matches:
        return False, f"No IP address detected via '{cmd}'."

    ip_found = ip_matches[0]
    log_fn(f"[{tag}] IP detected: {ip_found}")

    ping_cmd = f"ping -I {iface} -c 10 8.8.8.8" if iface else "ping -c 10 8.8.8.8"
    log_fn(f"[{tag}] Running '{ping_cmd}' ...")
    out = session.run_command_capture(ping_cmd, wait_seconds=13.0)

    m = re.search(r"(\d+) packets transmitted, (\d+) (?:packets )?received", out)
    replies = int(m.group(2)) if m else len(re.findall(r"bytes from", out))

    if replies >= 10:
        return True, f"IP={ip_found}, ping 10/10 replies received" + (f" through {iface}." if iface else ".")
    if re.search(r"unreachable", out, re.I):
        return False, f"IP={ip_found}, but 8.8.8.8 is unreachable through {iface or 'the default route'} (no gateway on this port?)."
    elif replies > 0:
        return False, f"IP={ip_found}, only {replies}/10 ping replies received."
    else:
        return False, f"IP={ip_found}, but no ping replies from 8.8.8.8."


ROOT_HUB_IDS = {"1d6b:0001", "1d6b:0002", "1d6b:0003"}  # standard Linux root hubs
USB_LIST_CMD = (
    "for d in /sys/bus/usb/devices/*; do "
    "[ -r $d/idVendor ] && "
    "echo \"USBDEV ${d##*/} $(cat $d/idVendor):$(cat $d/idProduct) "
    "$(cat $d/bDeviceClass) $(cat $d/product 2>/dev/null)\"; "
    "done"
)
USB_LINE_RE = re.compile(r"^USBDEV (\S+) ([0-9a-fA-F]{4}:[0-9a-fA-F]{4}) ([0-9a-fA-F]{2}) ?(.*?)\s*$", re.MULTILINE)


def test_usb_host(session, log_fn):
    """Passes only for a real device plugged in: root hubs (usbN) and hub
    chips (class 09) are skipped, so a hub on the board can't pass the
    test on its own."""
    log_fn("[USB] Listing USB devices ...")
    out = session.run_command_capture(USB_LIST_CMD, wait_seconds=2.0)

    devices = USB_LINE_RE.findall(out)   # [(sysfs name, vid:pid, class, product)]
    if not devices:
        return False, "No USB devices listed (USB host controller not running?)."

    real = []
    for name, vidpid, cls, product in devices:
        hub = name.startswith("usb") or cls.lower() == "09" or vidpid.lower() in ROOT_HUB_IDS
        if not name.startswith("usb"):
            log_fn(f"[USB] {name}: {vidpid} {product.strip()}" + ("  (hub, ignored)" if hub else ""))
        if not hub:
            real.append(f"{vidpid} {product.strip()}".strip())

    if real:
        return True, f"USB device(s) detected: {', '.join(real)}"
    return False, "No USB device plugged in (only root hub / hub chips found)."


# ----------------------------------------------------------------------
# 4. eMMC: the mmcblk device whose card type is "MMC"
# ----------------------------------------------------------------------
# An SD card is also an mmcblkN device, so the name alone can't tell
# eMMC from SD: a board booted from SD with a dead eMMC would pass.
# The kernel's card type (/sys/block/mmcblkN/device/type) is "MMC" for
# eMMC and "SD" for an SD card. size is in 512-byte sectors.
EMMC_LIST_CMD = (
    "for d in /sys/block/mmcblk*; do "
    "[ -r $d/device/type ] && "
    "echo \"MMCDEV ${d##*/} $(cat $d/device/type) $(cat $d/size)\"; "
    "done"
)
EMMC_LINE_RE = re.compile(r"^MMCDEV (mmcblk\d+) (\w+) (\d+)\s*$", re.MULTILINE)


def _fmt_sectors(sectors):
    size = int(sectors) * 512
    for unit in ("B", "K", "M", "G", "T"):
        if size < 1024 or unit == "T":
            return f"{size:.1f}{unit}" if unit != "B" else f"{size}B"
        size /= 1024.0


def test_emmc(session, log_fn):
    log_fn("[eMMC] Listing mmcblk devices and their card type (MMC = eMMC, SD = SD card) ...")
    out = session.run_command_capture(EMMC_LIST_CMD, wait_seconds=2.0)

    devices = EMMC_LINE_RE.findall(out)   # [(name, type, sectors)]
    for name, ctype, sectors in devices:
        log_fn(f"[eMMC] {name}: type={ctype}, size={_fmt_sectors(sectors)}")

    emmc = [(n, s) for n, t, s in devices if t.upper() == "MMC" and int(s) > 0]
    if emmc:
        name, sectors = emmc[0]
        return True, f"{name} is eMMC, size={_fmt_sectors(sectors)}"

    if devices:
        found = ", ".join(f"{n} ({t})" for n, t, _s in devices)
        return False, f"No eMMC found, only: {found}. The eMMC is missing or not detected."
    return False, "No mmcblk device found (no eMMC, no SD card)."


# ----------------------------------------------------------------------
# 5. RTC: hwclock x5 in a loop, verify seconds are advancing
# ----------------------------------------------------------------------
def test_rtc(session, log_fn):
    # Log which RTC hwclock reads (/dev/rtc -> rtc0). If the board has
    # more than one (SoC RTC + external chip), rtc0 may not be the chip
    # you mean to test.
    out = session.run_command_capture(
        "for r in /sys/class/rtc/rtc*; do echo \"RTCDEV ${r##*/} $(cat $r/name)\"; done",
        wait_seconds=1.0)
    rtcs = re.findall(r"^RTCDEV (rtc\d+) (.*?)\s*$", out, re.MULTILINE)
    for dev, name in rtcs:
        log_fn(f"[RTC] {dev}: {name}" + ("  <- used by hwclock" if dev == "rtc0" else ""))
    if not rtcs:
        return False, "No RTC device found under /sys/class/rtc."
    if len(rtcs) > 1:
        log_fn("[RTC] WARNING: more than one RTC, the test checks rtc0 only.")

    log_fn("[RTC] Reading 'hwclock' x5 ...")
    readings = []
    for i in range(5):
        out = session.run_command_capture("hwclock", wait_seconds=1.5)
        m = re.search(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", out)
        if not m:
            m = re.search(r"(\d{2}:\d{2}:\d{2})", out)
        if m:
            readings.append(m.group(1))
            log_fn(f"[RTC] Reading {i+1}: {m.group(1)}")
        else:
            log_fn(f"[RTC] Reading {i+1}: no timestamp parsed")

    if len(readings) < 2:
        return False, "Could not parse enough hwclock readings."

    unique = len(set(readings))
    if unique >= 2:
        return True, f"RTC advancing, {unique}/{len(readings)} unique readings."
    return False, "RTC time did not change across 5 reads."


# ----------------------------------------------------------------------
# 6. Camera Detect: OmniVision sensor (ov5645, ov5640, ...) probed OK in dmesg
# ----------------------------------------------------------------------
# Only lines naming an ovNNNN sensor count. The old `grep "ov"` matched
# any line with "ov" in it (remove, overlay, provider, governor...), so an
# unrelated "registered" line could pass with no camera fitted.
CAM_SENSOR_RE = re.compile(r"\bov\d{4}\w*", re.I)
CAM_OK_RE = re.compile(r"registered|detected|probe(d)? successful|found @", re.I)
CAM_BAD_RE = re.compile(r"fail|error|not found|timeout|wrong chip|invalid", re.I)


def test_camera(session, log_fn):
    log_fn("[CAM] Running 'dmesg | grep -iE \"ov[0-9]{4}\"' ...")
    out = session.run_command_capture('dmesg | grep -iE "ov[0-9]{4}"', wait_seconds=2.0)

    lines = [l.strip() for l in out.splitlines()
             if CAM_SENSOR_RE.search(l) and "grep" not in l]
    for l in lines[:10]:
        log_fn(f"[CAM] {l}")

    bad = [l for l in lines if CAM_BAD_RE.search(l)]
    good = [l for l in lines if CAM_OK_RE.search(l) and not CAM_BAD_RE.search(l)]
    if bad:
        return False, f"Camera sensor reported an error: {bad[0]}"
    if good:
        return True, f"Camera sensor found: {good[0]}"
    if lines:
        return False, "Camera sensor lines in dmesg, but none says it was detected/registered."
    return False, "No ovNNNN camera sensor entries in dmesg."


# ----------------------------------------------------------------------
# Placeholder function for unconfigured tests
# ----------------------------------------------------------------------
def test_not_configured(session, log_fn, name="This peripheral"):
    log_fn(f"[{name}] Test steps not configured yet.")
    return False, "Test not configured yet."
