"""
am64x_optima/tests.py
Board-specific test logic for AM64X-OPTIMA-EVB.
Pass/fail logic for each peripheral test. Each function takes a
SerialSession, sends the required command(s) over UART, and returns
(passed: bool, detail: str).

Started from am62l_stamp/tests.py. Interfaces: eth0/eth1/eth2,
main_mcan0 @ 200 kbit/s, RS485 on /dev/ttyS1 with GPIO1_54 direction pin.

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


# ----------------------------------------------------------------------
# 1. Ethernet: ifconfig [iface] -> find an IP, then ping 8.8.8.8 x10
#    iface=None targets whatever ifconfig shows by default. Pass
#    iface="eth0" / "eth1" for each port on multi-port boards.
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
# 3. USB OTG: check the state of the first UDC under /sys/class/udc
#    (AM62L hard-codes its UDC name; here we take whatever exists so the
#    test doesn't depend on the AM64x controller address.)
# ----------------------------------------------------------------------
def test_usb_otg(session, log_fn, udc=None):
    if udc:
        state_path = f"/sys/class/udc/{udc}/state"
        cmd = (
            "echo '===START==='; "
            f"if [ -f {state_path} ]; then echo {udc}; cat {state_path}; "
            "else echo 'No UDC'; fi; "
            "echo '===END==='"
        )
    else:
        cmd = (
            "echo '===START==='; "
            "u=$(ls /sys/class/udc 2>/dev/null | head -n 1); "
            "if [ -n \"$u\" ]; then echo $u; cat /sys/class/udc/$u/state; "
            "else echo 'No UDC'; fi; "
            "echo '===END==='"
        )
    log_fn("[USB OTG] Checking UDC state ...")
    out = session.run_command_capture(cmd, wait_seconds=1.5)

    # Take the LAST ===START=== to skip the terminal's command echo
    if "===START===" in out and "===END===" in out:
        after_start = out.rsplit("===START===", 1)[-1]
        clean_out = after_start.split("===END===")[0].strip()
    else:
        clean_out = out.strip()

    log_fn(f"[USB OTG] Filtered output: '{clean_out}'")

    if "No UDC" in clean_out:
        return False, "No USB device controller found under /sys/class/udc."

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
# 7. CAN: Setup main_mcan0, transmit 10 frames, verify the PC adapter receives them
# ----------------------------------------------------------------------
# USB-CAN adapter (CH340, "AA 55" serial protocol - same as
# tools/usb_can_adapter_v1.py). The board only sees its own frames in
# candump once another node ACKs them, so the adapter must run at the
# same bitrate. It keeps whatever speed it was last given, so the test
# sets it every time instead of relying on its current state.
CAN_ADAPTER_SERIAL_BAUD = 2000000
CAN_ADAPTER_SPEED_CODES = {
    1000000: 0x01, 800000: 0x02, 500000: 0x03, 400000: 0x04,
    250000: 0x05, 200000: 0x06, 125000: 0x07, 100000: 0x08,
    50000: 0x09, 20000: 0x0A, 10000: 0x0B, 5000: 0x0C,
}


class _HostListener:
    """Reads a host-side serial port on a background thread while the board
    transmits, handing each chunk of bytes to `on_bytes`. Lets the test log
    what the PC adapter actually received instead of sending blind."""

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


def _open_can_adapter(can_port, bitrate, log_fn):
    """Open the USB-CAN adapter and set it to `bitrate`, standard IDs,
    normal mode. Returns the open serial port, or None on failure."""
    code = CAN_ADAPTER_SPEED_CODES.get(bitrate)
    if code is None:
        log_fn(f"[CAN] Adapter has no speed setting for {bitrate} bit/s.")
        return None
    cfg = bytearray([0xAA, 0x55, 0x12, code, 0x01] + [0] * 8 + [0x00, 0x01, 0, 0, 0, 0])
    cfg.append(sum(cfg[2:]) & 0xFF)
    try:
        a = serial.Serial(can_port, CAN_ADAPTER_SERIAL_BAUD,
                          stopbits=serial.STOPBITS_TWO, timeout=0.1)
        a.write(cfg)
        a.flush()
        time.sleep(0.3)
        a.reset_input_buffer()
    except serial.SerialException as e:
        log_fn(f"[CAN] ERROR configuring adapter on {can_port}: {e}")
        return None
    log_fn(f"[CAN] Adapter on {can_port} set to {bitrate} bit/s, standard IDs.")
    return a


def _parse_adapter_frames(buf):
    """Pull complete data frames out of `buf` (bytearray, consumed in
    place). Frame: AA, 0xC0|DLC (+0x20 for extended ID), ID (2 or 4 bytes,
    little-endian), data, 55. Returns [(can_id, data_bytes), ...]."""
    frames = []
    while True:
        i = buf.find(0xAA)
        if i < 0:
            buf.clear()
            return frames
        del buf[:i]
        if len(buf) < 2:
            return frames
        t = buf[1]
        if (t & 0xC0) != 0xC0:
            del buf[0]
            continue
        id_len = 4 if t & 0x20 else 2
        dlc = t & 0x0F
        end = 2 + id_len + dlc
        if dlc > 8:
            del buf[0]
            continue
        if len(buf) <= end:
            return frames
        if buf[end] != 0x55:
            del buf[0]
            continue
        frames.append((int.from_bytes(buf[2:2 + id_len], "little"), bytes(buf[2 + id_len:end])))
        del buf[:end + 1]


CAN_TEST_ID = 0x123
CAN_TEST_DATA = bytes.fromhex("11111111")
CAN_TEST_COUNT = 10


def test_can(session, log_fn, iface="main_mcan0", bitrate=200000, can_port=None):
    adapter = None
    if can_port:
        adapter = _open_can_adapter(can_port, bitrate, log_fn)
        if adapter is None:
            return False, f"Could not configure USB-CAN adapter on {can_port}."
    else:
        log_fn("[CAN] WARNING: no adapter port given, nothing will ACK the frames.")

    host_frames = []
    rx_buf = bytearray()

    def on_adapter_bytes(data):
        rx_buf.extend(data)
        for can_id, payload in _parse_adapter_frames(rx_buf):
            host_frames.append((can_id, payload))
            log_fn(f"[CAN] Host RX: {can_id:03X}#{payload.hex().upper()}")

    try:
        log_fn(f"[CAN] Initializing {iface} at bitrate {bitrate} ...")

        # 1. Bring interface down to avoid resource busy errors, then set bitrate & bring up
        session.run_command_capture(f"ip link set {iface} down", wait_seconds=1.0)
        session.run_command_capture(f"ip link set {iface} type can bitrate {bitrate}", wait_seconds=1.0)
        session.run_command_capture(f"ip link set {iface} up", wait_seconds=1.0)

        # 2. Clean old log file and start candump in the BACKGROUND before transmitting
        log_fn(f"[CAN] Starting candump background listener on {iface} ...")
        session.run_command_capture("rm -f /tmp/can_test.log", wait_seconds=0.5)
        session.run_command_capture(f"candump {iface} -t a > /tmp/can_test.log &", wait_seconds=1.0)

        # 3. Transmit frames while the PC adapter listens
        listener = _HostListener(adapter, on_adapter_bytes).start() if adapter else None
        log_fn(f"[CAN] Sending {CAN_TEST_COUNT} outgoing frames ...")
        send_cmd = (
            f"i=1; while [ \"$i\" -le {CAN_TEST_COUNT} ]; do "
            f"cansend {iface} {CAN_TEST_ID:03X}#{CAN_TEST_DATA.hex().upper()}; "
            f"sleep 0.2; "
            f"i=$(expr $i + 1); "
            f"done"
        )
        session.run_command_capture(send_cmd, wait_seconds=3.0)
        if listener:
            time.sleep(0.3)
            listener.stop()

        # 4. Kill candump background process and read captured log file
        session.run_command_capture("killall candump", wait_seconds=1.0)
        dump_out = session.run_command_capture("cat /tmp/can_test.log", wait_seconds=1.0)

        # 5. Clean up interface
        session.run_command_capture(f"ip link set {iface} down", wait_seconds=1.0)
    finally:
        if adapter:
            adapter.close()

    board_frames = len(re.findall(r"\b" + re.escape(iface) + r"\b", dump_out))
    host_ok = sum(1 for cid, d in host_frames if cid == CAN_TEST_ID and d == CAN_TEST_DATA)
    log_fn(f"[CAN] Board candump captured {board_frames} frames; "
           f"PC adapter received {host_ok}/{CAN_TEST_COUNT} test frames.")

    n = CAN_TEST_COUNT
    if host_ok >= n and board_frames >= n:
        return True, f"CAN test passed: PC adapter received {host_ok}/{n} frames from {iface}."
    if not adapter:
        return False, f"CAN test failed: no adapter port, board captured {board_frames}/{n}."
    return False, (f"CAN test failed: PC adapter received {host_ok}/{n} frames, "
                   f"board candump captured {board_frames}/{n}.")


# ----------------------------------------------------------------------
# 8. RS485: Setup ttyS1 (GPIO1_54 direction pin), board->PC 5 lines, PC->board 5 replies
# ----------------------------------------------------------------------
RS485_BOARD_MSG = "Hello from AM64x RS485 test"
RS485_HOST_MSG = "Reply from receiver"
RS485_COUNT = 5


def _send_host_rs485_replies(hs, log_fn):
    """Runs on a background thread: writes the replies on the already-open
    host port while the board's cat (step 5) blocks the console."""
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


# RS485 direction pin is GPIO1_54 on the 601000.gpio controller. Its sysfs
# number is chip base + 54 (676 when the base is 622). The base depends on
# probe order, so look it up on the board and only fall back to 676.
RS485_GPIO_CHIP = "601000.gpio"
RS485_GPIO_OFFSET = 54
RS485_GPIO_FALLBACK = "676"


def _resolve_rs485_gpio(session, log_fn):
    cmd = (
        "for c in /sys/class/gpio/gpiochip*; do "
        f"if [ \"$(cat $c/label)\" = \"{RS485_GPIO_CHIP}\" ]; then "
        "echo GPIOBASE:$(cat $c/base); fi; done"
    )
    out = session.run_command_capture(cmd, wait_seconds=1.0)
    m = re.search(r"GPIOBASE:(\d+)", out)
    if m:
        pin = str(int(m.group(1)) + RS485_GPIO_OFFSET)
        log_fn(f"[RS485] {RS485_GPIO_CHIP} base={m.group(1)} -> GPIO1_{RS485_GPIO_OFFSET} = {pin}")
        return pin
    log_fn(f"[RS485] Could not find {RS485_GPIO_CHIP} base, using fallback GPIO {RS485_GPIO_FALLBACK}")
    return RS485_GPIO_FALLBACK


# Pad config register for the DE/RE pin (GPIO1_54, ball B16). In the DTB
# currently on the board the 0x0238 pinmux entry is commented out, so the
# pad stays at its reset value 0x00214007: mode 7 but TX_DIS (bit 21) set,
# output driver off. GPIO writes never reach the transceiver, so the board
# can transmit but never receive. Fix: restore the entry in the DTS, e.g.
# AM64X_IOPAD(0x0238, PIN_INPUT_PULLDOWN, 7) - any PIN_* value clears
# TX_DIS. Until then the test clears it at runtime (lost on reboot).
RS485_PADCONFIG_ADDR = "0x000F4238"
PADCONFIG_TX_DIS = 1 << 21
PADCONFIG_RXACTIVE = 1 << 18


def _ensure_rs485_pad_output(session, log_fn):
    out = session.run_command_capture(f"devmem2 {RS485_PADCONFIG_ADDR} w", wait_seconds=1.0)
    m = re.search(r"Read at address\s+\S+\s+\([^)]*\):\s*(0x[0-9a-fA-F]+)", out)
    if not m:
        log_fn(f"[RS485] WARNING: could not read pad config {RS485_PADCONFIG_ADDR} (devmem2 missing?)")
        return
    val = int(m.group(1), 16)
    if not val & PADCONFIG_TX_DIS:
        log_fn(f"[RS485] Pad config {RS485_PADCONFIG_ADDR} = 0x{val:08X}, output enabled.")
        return
    new = (val & ~PADCONFIG_TX_DIS) | PADCONFIG_RXACTIVE
    log_fn(f"[RS485] WARNING: pad config 0x{val:08X} has TX_DIS set (no 0x0238 pinmux entry in DTB). "
           f"Writing 0x{new:08X} for this boot - restore the 0x0238 entry in the DTS.")
    session.run_command_capture(f"devmem2 {RS485_PADCONFIG_ADDR} w 0x{new:08X}", wait_seconds=1.0)


def test_rs485(session, log_fn, tty_dev="/dev/ttyS1", baud=115200, gpio_pin=None, host_port=None):
    log_fn(f"[RS485] Configuring {tty_dev} (Host port: {host_port or 'N/A'}) ...")

    if gpio_pin is None:
        gpio_pin = _resolve_rs485_gpio(session, log_fn)
    _ensure_rs485_pad_output(session, log_fn)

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

    try:
        # 1. Export GPIO and set direction HIGH for Transmission (TX)
        session.run_command_capture(f"echo {gpio_pin} > /sys/class/gpio/export", wait_seconds=0.5)
        session.run_command_capture(f"echo out > /sys/class/gpio/gpio{gpio_pin}/direction", wait_seconds=0.5)
        session.run_command_capture(f"echo 1 > /sys/class/gpio/gpio{gpio_pin}/value", wait_seconds=0.5)

        # 2. Configure serial port parameters matching EVB script
        session.run_command_capture(
            f"stty -F {tty_dev} {baud} cs8 -cstopb -parenb -echo raw",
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

        # 4b. Fire host-side reply TX in parallel, board's cat (step 5) blocks
        reply_thread = None
        if hs:
            reply_thread = threading.Thread(
                target=_send_host_rs485_replies, args=(hs, log_fn), daemon=True)
            reply_thread.start()

        # 5. Capture incoming reply lines for 3 s
        log_fn(f"[RS485] Listening for replies from host ...")
        rx_out = session.run_command_capture(f"timeout 3 cat {tty_dev}", wait_seconds=4.0)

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
