"""
am62l_stamp/tests.py
Board-specific test logic for AM62L-STAMP-EVB.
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
import threading
import serial

from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import QMetaObject, Qt, QCoreApplication, QThread, Signal

# ----------------------------------------------------------------------
# AM62L DTBO Overlay Runner Thread
# ----------------------------------------------------------------------
class DtboApplyRunner(QThread):
    finished_dtbo = Signal(bool, str)
    log_line = Signal(str)

    def __init__(self, overlay_file, session):
        super().__init__()
        self.overlay_file = overlay_file
        self.session = session

    def _exec(self, cmd, delay=0.5):
        self.session.write_raw(f"{cmd}\n")
        time.sleep(delay)

    def run(self):
        try:
            target_file = "/run/media/boot-mmcblk1p1/uEnv.txt"
            cmd_entry = f"name_overlays={self.overlay_file}"

            self.log_line.emit("Ensuring boot partition is mounted...")
            self._exec("mkdir -p /run/media/boot-mmcblk1p1")
            self._exec("mount /dev/mmcblk1p1 /run/media/boot-mmcblk1p1 2>/dev/null")

            self.log_line.emit(f"Updating {target_file} with overlay entry...")

            script = (
                f"if grep -q '^name_overlays=' {target_file}; then "
                f"sed -i 's|^name_overlays=.*|{cmd_entry}|' {target_file}; "
                f"else echo '{cmd_entry}' >> {target_file}; fi"
            )

            self._exec(script, delay=1.0)
            self._exec("sync", delay=0.5)

            self.finished_dtbo.emit(True, f"Successfully set {self.overlay_file} in uEnv.txt")
        except Exception as e:
            self.finished_dtbo.emit(False, f"Failed to apply DTBO overlay: {e}")


# ----------------------------------------------------------------------
# 0. Manual Visual Inspection Helper for Displays
# ----------------------------------------------------------------------
def test_visual_display(session, log_fn, display_name="Display"):
    log_fn(f"[{display_name}] Outputting visual test command on display...")

    # Send command over UART to draw pattern/test output to framebuffer or terminal
    session.run_command_capture("echo 'Display Test Pattern' > /dev/tty0", wait_seconds=0.5)

    log_fn(f"[{display_name}] Awaiting operator visual inspection...")

    user_passed = [False]

    def ask_user():
        msg_box = QMessageBox()
        msg_box.setWindowTitle("Visual Inspection Required")
        msg_box.setText(f"Is the {display_name} output working correctly on the connected screen?")
        msg_box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        msg_box.setDefaultButton(QMessageBox.Yes)
        
        # Ensure modal prompt renders on top of the main window
        msg_box.setWindowFlags(msg_box.windowFlags() | Qt.WindowStaysOnTopHint)

        result = msg_box.exec()
        user_passed[0] = (result == QMessageBox.Yes)

    # Safely block background test thread while displaying modal on UI thread
    QMetaObject.invokeMethod(
        QCoreApplication.instance(),
        ask_user,
        Qt.BlockingQueuedConnection
    )

    if user_passed[0]:
        return True, f"{display_name} visually verified by operator."
    else:
        return False, f"{display_name} failed visual inspection by operator."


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
# 3. USB OTG: Check UDC state
# ----------------------------------------------------------------------
def test_usb_otg(session, log_fn):
    # Use distinct boundaries and fix the path typo (sys/class)
    cmd = (
        "echo '===START==='; "
        "if [ -f /sys/class/udc/31000000.usb/state ]; then "
        "cat /sys/class/udc/31000000.usb/state; "
        "else echo 'No UDC'; fi; "
        "echo '===END==='"
    )
    log_fn("[USB OTG] Checking UDC state ...")
    out = session.run_command_capture(cmd, wait_seconds=1.5)

    # 1. Take the LAST occurrence of ===START=== to skip the terminal's command echo
    if "===START===" in out and "===END===" in out:
        after_start = out.rsplit("===START===", 1)[-1]
        clean_out = after_start.split("===END===")[0].strip()
    else:
        clean_out = out.strip()

    log_fn(f"[USB OTG] Filtered output: '{clean_out}'")

    # 2. Evaluate output
    if "No UDC" in clean_out:
        return False, "UDC path /sys/class/udc/31000000.usb/state not found."

    if re.search(r"\bconfigured\b", clean_out, re.IGNORECASE):
        return True, "USB OTG state: configured (Cable connected & active)"
    elif re.search(r"\bnot attached\b|\bnot_attached\b", clean_out, re.IGNORECASE):
        return False, "USB OTG state: not attached (Cable disconnected)"
    elif re.search(r"\battached\b", clean_out, re.IGNORECASE):
        return True, "USB OTG state: attached"

    return False, f"Could not parse valid UDC state from output: '{clean_out}'"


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
# 7. CAN: Setup main_mcan0, transmit 10 frames, capture 10 response frames
# ----------------------------------------------------------------------
def test_can(session, log_fn, iface="main_mcan0", bitrate=200000, can_port=None):
    log_fn(f"[CAN] Initializing {iface} at bitrate {bitrate} ...")
    
    # 1. Bring interface down to avoid resource busy errors, then set bitrate & bring up
    session.run_command_capture(f"ip link set {iface} down", wait_seconds=1.0)
    session.run_command_capture(f"ip link set {iface} type can bitrate {bitrate}", wait_seconds=1.0)
    session.run_command_capture(f"ip link set {iface} up", wait_seconds=1.0)

    # 2. Clean old log file and start candump in the BACKGROUND before transmitting
    log_fn(f"[CAN] Starting candump background listener on {iface} ...")
    session.run_command_capture("rm -f /tmp/can_test.log", wait_seconds=0.5)
    session.run_command_capture(f"candump {iface} -t a > /tmp/can_test.log &", wait_seconds=1.0)

    # 3. Transmit 10 outgoing frames
    log_fn("[CAN] Sending 10 outgoing frames ...")
    send_cmd = (
        f"i=1; while [ \"$i\" -le 10 ]; do "
        f"cansend {iface} 123#11111111; "
        f"sleep 0.2; "
        f"i=$(expr $i + 1); "
        f"done"
    )
    session.run_command_capture(send_cmd, wait_seconds=3.0)

    # 4. Kill candump background process and read captured log file
    session.run_command_capture("killall candump", wait_seconds=1.0)
    dump_out = session.run_command_capture("cat /tmp/can_test.log", wait_seconds=1.0)

    # 5. Clean up interface
    session.run_command_capture(f"ip link set {iface} down", wait_seconds=1.0)

    # Parse received frames from log output
    received_frames = len(re.findall(r"\b" + re.escape(iface) + r"\b", dump_out))
    log_fn(f"[CAN] Captured {received_frames} frames from log.")

    if received_frames >= 10:
        return True, f"CAN test passed: Captured {received_frames}/10 frames on {iface}."
    elif received_frames > 0:
        return False, f"CAN test failed: Only captured {received_frames}/10 frames on {iface}."
    else:
        return False, f"CAN test failed: No frames captured on {iface}."


# ----------------------------------------------------------------------
# 8. RS485: Setup ttyS1, transmit 5 frames, capture 5 response frames
# ----------------------------------------------------------------------
def _send_host_rs485_replies(host_port, baud, log_fn):
    """Runs on a background thread: opens host_port and plays the
    responder role that rs485-test.py used to do standalone."""
    try:
        with serial.Serial(host_port, baudrate=baud, timeout=1.0) as hs:
            time.sleep(0.5)  # let board finish switching to RX before we write
            for i in range(1, 6):
                msg = f"Reply from receiver {i}\r\n"
                hs.write(msg.encode("utf-8"))
                hs.flush()
                log_fn(f"[RS485] Host TX: '{msg.strip()}'")
                time.sleep(0.2)
    except serial.SerialException as e:
        log_fn(f"[RS485] ERROR opening/writing host_port {host_port}: {e}")


def test_rs485(session, log_fn, tty_dev="/dev/ttyS1", baud=115200, gpio_pin="595", host_port=None):
    log_fn(f"[RS485] Configuring {tty_dev} (Host port: {host_port or 'N/A'}) ...")

    if not host_port:
        log_fn("[RS485] WARNING: no host_port given, no reply will be sent, test will fail.")

    # 1. Export GPIO and set direction HIGH for Transmission (TX)
    session.run_command_capture(f"echo {gpio_pin} > /sys/class/gpio/export", wait_seconds=0.5)
    session.run_command_capture(f"echo out > /sys/class/gpio/gpio{gpio_pin}/direction", wait_seconds=0.5)
    session.run_command_capture(f"echo 1 > /sys/class/gpio/gpio{gpio_pin}/value", wait_seconds=0.5)

    # 2. Configure serial port parameters matching EVB script
    session.run_command_capture(
        f"stty -F {tty_dev} {baud} cs8 -cstopb -parenb -echo -icanon -ixon",
        wait_seconds=1.0
    )

    # 3. Transmit 5 test messages matching host responder expectation
    log_fn(f"[RS485] Transmitting 5 test messages on {tty_dev} ...")
    send_cmd = (
        f"i=1; while [ \"$i\" -le 5 ]; do "
        f"echo \"Hello from AM62L RS485 test $i\" > {tty_dev}; "
        f"sleep 0.5; "
        f"i=$(expr $i + 1); "
        f"done"
    )
    session.run_command_capture(send_cmd, wait_seconds=3.5)

    # 4. Set GPIO LOW for Receive (RX) mode
    log_fn(f"[RS485] Switching GPIO {gpio_pin} to RX mode ...")
    session.run_command_capture(f"echo 0 > /sys/class/gpio/gpio{gpio_pin}/value", wait_seconds=0.5)

    # 4b. Fire host-side reply TX in parallel, board's microcom (step 5) blocks
    reply_thread = None
    if host_port:
        reply_thread = threading.Thread(
            target=_send_host_rs485_replies,
            args=(host_port, baud, log_fn),
            daemon=True,
        )
        reply_thread.start()

    # 5. Capture incoming reply lines using microcom
    log_fn(f"[RS485] Listening for replies from host ...")
    rx_out = session.run_command_capture(f"microcom -t 3000 -s {baud} -X {tty_dev}", wait_seconds=4.0)

    if reply_thread:
        reply_thread.join(timeout=2.0)

    # 6. Clean up GPIO pin
    session.run_command_capture(f"echo {gpio_pin} > /sys/class/gpio/unexport", wait_seconds=0.5)

    replies_found = len(re.findall(r"Reply from receiver", rx_out, re.I))
    log_fn(f"[RS485] Captured {replies_found}/5 reply messages.")

    if replies_found >= 5:
        return True, f"RS485 test passed: Received {replies_found}/5 reply lines on {tty_dev}."
    elif replies_found > 0:
        return False, f"RS485 test failed: Only received {replies_found}/5 reply lines."
    else:
        return False, f"RS485 test failed: No replies received on {tty_dev}."


# ----------------------------------------------------------------------
# Placeholder function for unconfigured tests
# ----------------------------------------------------------------------
def test_not_configured(session, log_fn, name="This peripheral"):
    log_fn(f"[{name}] Test steps not configured yet.")
    return False, "Test not configured yet."
