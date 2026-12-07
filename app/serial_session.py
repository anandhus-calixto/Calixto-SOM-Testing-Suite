"""
serial_session.py
Handles UART connection to the board: port discovery, connect/disconnect,
a background reader thread, and helper methods used by peripheral tests
to send a command and capture whatever the board prints back within a
time window.
"""

import threading
import time
import serial
import serial.tools.list_ports
from PySide6.QtCore import QObject, Signal


class TestCancelled(Exception):
    """Raised inside a running test when the operator presses Cancel."""


class SerialSession(QObject):
    # Signals emitted back to the GUI thread
    data_received = Signal(str)            # Raw text arriving from the board
    connection_changed = Signal(bool, str) # Connected? (True/False), status message

    def __init__(self):
        super().__init__()
        self.ser: serial.Serial | None = None
        self._reader_thread: threading.Thread | None = None
        self._stop_flag = threading.Event()

        # Rolling capture buffer + lock, used by tests to inspect
        # everything the board has said since a command was sent.
        self._buffer = ""
        self._buffer_lock = threading.Lock()

        # Set by the GUI's Cancel button; run_command_capture() checks it so
        # a running test stops at its next command instead of finishing.
        self.cancel_event = threading.Event()

    # ---------- port discovery ----------
    @staticmethod
    def list_ports():
        """Raw device paths only (e.g. 'COM6' / '/dev/ttyUSB0')."""
        return [p.device for p in serial.tools.list_ports.comports()]

    @staticmethod
    def list_ports_detailed():
        """Returns (device, label) pairs - label is the friendly
        Device-Manager-style name for display, device is the actual path
        that must be passed to serial.Serial() to open the port. Keeping
        these separate is what lets the combo box show 'USB Serial Port
        (COM6)' while still opening 'COM6' underneath."""
        result = []
        for p in serial.tools.list_ports.comports():
            if p.description and p.description != "n/a":
                if f"({p.device})" in p.description:
                    label = p.description
                else:
                    label = f"{p.device} - {p.description}"
            else:
                label = p.device
            result.append((p.device, label))
        return result

    # ---------- connection lifecycle ----------
    def connect(self, port: str, baud: int = 115200):
        try:
            self.ser = serial.Serial(port, baudrate=baud, timeout=0.2)
        except Exception as e:
            self.connection_changed.emit(False, f"Failed to open {port}: {e}")
            return False

        self._stop_flag.clear()
        self._reader_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._reader_thread.start()
        self.connection_changed.emit(True, f"Connected to {port} @ {baud} baud")
        return True

    def disconnect(self, reason_msg: str = "Disconnected"):
        self._stop_flag.set()
        if self.ser and self.ser.is_open:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None

        if self._reader_thread and threading.current_thread() != self._reader_thread:
            self._reader_thread.join(timeout=1.0)
        self._reader_thread = None

        self.connection_changed.emit(False, reason_msg)

    def is_connected(self):
        return self.ser is not None and self.ser.is_open

    # ---------- reading ----------
    def _read_loop(self):
        while not self._stop_flag.is_set():
            try:
                if self.ser and self.ser.is_open and self.ser.in_waiting:
                    chunk = self.ser.read(self.ser.in_waiting)
                    text = chunk.decode(errors="replace")
                    with self._buffer_lock:
                        self._buffer += text
                        # Keep buffer from growing unbounded
                        if len(self._buffer) > 200_000:
                            self._buffer = self._buffer[-100_000:]
                    self.data_received.emit(text)
                else:
                    time.sleep(0.03)
            except (serial.SerialException, OSError) as e:
                # Triggers automatically when USB cable is pulled or serial hardware drops
                self._stop_flag.set()
                if self.ser:
                    try:
                        self.ser.close()
                    except Exception:
                        pass
                    self.ser = None
                self.data_received.emit(f"\n[Connection lost unexpectedly: {e}]\n")
                self.connection_changed.emit(False, f"Connection lost unexpectedly: {e}")
                break
            except Exception as e:
                self.data_received.emit(f"\n[serial read error: {e}]\n")
                time.sleep(0.5)

    # ---------- writing ----------
    def write_line(self, cmd: str):
        if self.is_connected():
            try:
                self.ser.write((cmd + "\n").encode())
            except (serial.SerialException, OSError) as e:
                self.data_received.emit(f"\n[serial write error: {e}]\n")

    def write_raw(self, data: str):
        if self.is_connected():
            try:
                self.ser.write(data.encode())
            except (serial.SerialException, OSError) as e:
                self.data_received.emit(f"\n[serial write error: {e}]\n")

    # ---------- test helper: send command, capture reply window ----------
    def snapshot_len(self):
        with self._buffer_lock:
            return len(self._buffer)

    def capture_since(self, start_len: int):
        with self._buffer_lock:
            return self._buffer[start_len:]

    def run_command_capture(self, cmd: str, wait_seconds: float) -> str:
        """Send a command, wait, and return everything the board printed
        during that window. Blocking - call from a worker thread, not the
        GUI thread. Raises TestCancelled if Cancel is pressed."""
        if self.cancel_event.is_set():
            raise TestCancelled()
        start = self.snapshot_len()
        self.write_line(cmd)
        if self.cancel_event.wait(wait_seconds):
            raise TestCancelled()
        return self.capture_since(start)
