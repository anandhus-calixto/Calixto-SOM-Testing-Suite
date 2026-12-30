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
RS485_BOARD_MSG = "Hello from AM62L RS485 test"
RS485_HOST_MSG = "Reply from receiver"
RS485_COUNT = 5


class _HostListener:
    """Reads the PC's RS485 adapter on a background thread while the board
    transmits, so the test checks what the PC actually received."""

    def __init__(self, ser, on_bytes):
        self.ser = ser
        self.on_bytes = on_bytes
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.is_set():
            try:
                data = self.ser.read(256)
            except (serial.SerialException, OSError, TypeError):
                break
            if data:
                self.on_bytes(data)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=1.0)


def _send_host_rs485_replies(hs, log_fn):
    """Runs on a background thread: writes the replies on the already-open
    host port while the board's microcom (step 5) blocks the console."""
    try:
        time.sleep(0.5)  # let board finish switching to RX before we write
        for i in range(1, RS485_COUNT + 1):
            msg = f"{RS485_HOST_MSG} {i}\r\n"
            hs.write(msg.encode("utf-8"))
            hs.flush()
            log_fn(f"[RS485] Host TX: '{msg.strip()}'")
            time.sleep(0.2)
    except (serial.SerialException, OSError) as e:
        log_fn(f"[RS485] ERROR writing host port: {e}")


def test_rs485(session, log_fn, tty_dev="/dev/ttyS1", baud=115200, gpio_pin="595", host_port=None):
    """Both directions must work: the PC adapter must receive all board
    messages (board TX) and the board all PC replies (board RX). Before,
    only board RX was checked, so a board that could not transmit passed."""
    log_fn(f"[RS485] Configuring {tty_dev} (Host port: {host_port or 'N/A'}) ...")

    hs = None
    host_lines = []
    line_buf = bytearray()

    def on_host_bytes(data):
        line_buf.extend(data)
        while b"\n" in line_buf:
            raw, _, rest = line_buf.partition(b"\n")
            line_buf[:] = rest
            line = raw.decode("utf-8", errors="replace").strip()
            # Ignore our own replies in case the adapter echoes its TX
            if line and not line.startswith(RS485_HOST_MSG):
                host_lines.append(line)
                log_fn(f"[RS485] Host RX: '{line}'")

    if host_port:
        try:
            hs = serial.Serial(host_port, baudrate=baud, timeout=0.2)
            hs.reset_input_buffer()
        except serial.SerialException as e:
            log_fn(f"[RS485] ERROR opening host port {host_port}: {e}")
            return False, f"Could not open RS485 adapter on {host_port}."
    else:
        log_fn("[RS485] WARNING: no host_port given, no reply will be sent, test will fail.")

    host_ok = 0
    try:
        # 1. Export GPIO and set direction HIGH for Transmission (TX)
        session.run_command_capture(f"echo {gpio_pin} > /sys/class/gpio/export", wait_seconds=0.5)
        session.run_command_capture(f"echo out > /sys/class/gpio/gpio{gpio_pin}/direction", wait_seconds=0.5)
        session.run_command_capture(f"echo 1 > /sys/class/gpio/gpio{gpio_pin}/value", wait_seconds=0.5)

        # 2. Configure serial port parameters matching EVB script
        session.run_command_capture(
            f"stty -F {tty_dev} {baud} cs8 -cstopb -parenb -echo -icanon -ixon",
            wait_seconds=1.0
        )

        # 3. Transmit test messages while the PC adapter listens
        listener = _HostListener(hs, on_host_bytes).start() if hs else None
        log_fn(f"[RS485] Transmitting {RS485_COUNT} test messages on {tty_dev} ...")
        send_cmd = (
            f"i=1; while [ \"$i\" -le {RS485_COUNT} ]; do "
            f"echo \"{RS485_BOARD_MSG} $i\" > {tty_dev}; "
            f"sleep 0.5; "
            f"i=$(expr $i + 1); "
            f"done"
        )
        session.run_command_capture(send_cmd, wait_seconds=3.5)
        if listener:
            time.sleep(0.3)
            listener.stop()
        host_ok = sum(1 for l in host_lines if l.startswith(RS485_BOARD_MSG))
        log_fn(f"[RS485] PC adapter received {host_ok}/{RS485_COUNT} messages from the board.")

        # 4. Set GPIO LOW for Receive (RX) mode
        log_fn(f"[RS485] Switching GPIO {gpio_pin} to RX mode ...")
        session.run_command_capture(f"echo 0 > /sys/class/gpio/gpio{gpio_pin}/value", wait_seconds=0.5)

        # 4b. Fire host-side reply TX in parallel, board's microcom (step 5) blocks
        reply_thread = None
        if hs:
            reply_thread = threading.Thread(
                target=_send_host_rs485_replies, args=(hs, log_fn), daemon=True)
            reply_thread.start()

        # 5. Capture incoming reply lines using microcom
        log_fn(f"[RS485] Listening for replies from host ...")
        rx_out = session.run_command_capture(f"microcom -t 3000 -s {baud} -X {tty_dev}", wait_seconds=4.0)

        if reply_thread:
            reply_thread.join(timeout=2.0)

        # 6. Clean up GPIO pin
        session.run_command_capture(f"echo {gpio_pin} > /sys/class/gpio/unexport", wait_seconds=0.5)
    finally:
        if hs:
            hs.close()

    replies_found = len(re.findall(RS485_HOST_MSG, rx_out, re.I))
    log_fn(f"[RS485] Board received {replies_found}/{RS485_COUNT} reply messages.")

    n = RS485_COUNT
    summary = f"board->PC {host_ok}/{n}, PC->board {replies_found}/{n} on {tty_dev}"
    if host_ok >= n and replies_found >= n:
        return True, f"RS485 test passed: {summary}."
    return False, f"RS485 test failed: {summary}."


# ----------------------------------------------------------------------
# Placeholder function for unconfigured tests
# ----------------------------------------------------------------------
def test_not_configured(session, log_fn, name="This peripheral"):
    log_fn(f"[{name}] Test steps not configured yet.")
    return False, "Test not configured yet."
