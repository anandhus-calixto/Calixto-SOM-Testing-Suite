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
    cmd = f"ifconfig {iface}" if iface else "ifconfig"
    tag = f"ETH:{iface}" if iface else "ETH"
    log_fn(f"[{tag}] Running '{cmd}' ...")
    out = session.run_command_capture(cmd, wait_seconds=2.0)

    ip_matches = re.findall(r"inet (?:addr:)?(\d+\.\d+\.\d+\.\d+)", out)
    ip_matches = [ip for ip in ip_matches if not ip.startswith("127.")]

    if not ip_matches:
        return False, f"No IP address detected via '{cmd}'."

    ip_found = ip_matches[0]
    log_fn(f"[{tag}] IP detected: {ip_found}")
    log_fn(f"[{tag}] Pinging 8.8.8.8 x10 ...")

    out = session.run_command_capture("ping -c 10 8.8.8.8", wait_seconds=13.0)
    replies = len(re.findall(r"bytes from", out))

    if replies >= 10:
        return True, f"IP={ip_found}, ping 10/10 replies received."
    elif replies > 0:
        return False, f"IP={ip_found}, only {replies}/10 ping replies received."
    else:
        return False, f"IP={ip_found}, but no ping replies from 8.8.8.8."


ROOT_HUB_IDS = {"1d6b:0001", "1d6b:0002", "1d6b:0003"}  # standard Linux root hubs


def test_usb_host(session, log_fn):
    log_fn("[USB] Running 'lsusb' ...")
    out = session.run_command_capture("lsusb", wait_seconds=2.0)

    devices = re.findall(
        r"Bus (\d+) Device (\d+): ID ([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\s*(.*)", out
    )
    if not devices:
        return False, "lsusb returned no devices."

    real_devices = [d for d in devices if d[2].lower() not in ROOT_HUB_IDS]

    if real_devices:
        names = ", ".join(f"{d[2]} {d[3]}".strip() for d in real_devices)
        return True, f"USB device(s) detected: {names}"
    else:
        return False, "Only root hub present, no external USB device detected."


# ----------------------------------------------------------------------
# 4. eMMC: lsblk -> find mmcblk0 and its size
# ----------------------------------------------------------------------
def test_emmc(session, log_fn):
    log_fn("[eMMC] Running 'lsblk' ...")
    out = session.run_command_capture("lsblk", wait_seconds=2.0)

    match = re.search(r"(mmcblk\d+)\s+\S+\s+\d+\s+(\S+)\s+\d+\s+disk", out)
    if not match:
        # fall back to a looser match in case column layout differs
        match = re.search(r"(mmcblk\d+)\D+([\d.]+[KMGT])", out)

    if match:
        return True, f"{match.group(1)} detected, size={match.group(2)}"
    return False, "No mmcblk device found in lsblk output."


# ----------------------------------------------------------------------
# 5. RTC: hwclock x5 in a loop, verify seconds are advancing
# ----------------------------------------------------------------------
def test_rtc(session, log_fn):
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
# 6. Camera Detect: dmesg | grep "ov" -> look for registered/detected
# ----------------------------------------------------------------------
def test_camera(session, log_fn):
    log_fn('[CAM] Running \'dmesg | grep "ov"\' ...')
    out = session.run_command_capture('dmesg | grep "ov"', wait_seconds=2.0)

    if re.search(r"registered|detected|probe(d)? successful|found @", out, re.I):
        line = next((l for l in out.splitlines() if l.strip()), "").strip()
        return True, f"Camera sensor found: {line}"
    if out.strip():
        return False, "Camera-related dmesg lines found but no success keyword."
    return False, "No 'ov*' camera sensor entries in dmesg."


# ----------------------------------------------------------------------
# Placeholder function for unconfigured tests
# ----------------------------------------------------------------------
def test_not_configured(session, log_fn, name="This peripheral"):
    log_fn(f"[{name}] Test steps not configured yet.")
    return False, "Test not configured yet."
