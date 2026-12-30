"""
main_window.py
The peripheral test platform for a single board. Embedded as a page in
app_window.py's QStackedWidget - takes a board_key + its configuration dictionary
from the board package (Boards/models/<board>/config.py) and dynamically builds the connection bar / board controls /
test panel / display controls / terminal for that board.
"""

import os
import re
import time
from datetime import datetime
from PySide6.QtCore import QTimer, Qt, QThread, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QTextEdit, QFrame, QGroupBox, QScrollArea, QLineEdit,
    QFileDialog, QMessageBox, QCheckBox, QGridLayout, QInputDialog
)

from app.serial_session import SerialSession, TestCancelled

from app.version import APP_VERSION

APP_NAME = "Calixto Systems Embedded Testing Suite"
# Run All Tests logs in first and waits for the shell prompt. On AM64x the
# first login after boot takes ~10 s (systemd login, terminal-size query,
# GPL notice), so a fixed delay is not enough.
LOGIN_TIMEOUT_MS = 30000   # start the tests anyway after this long
LOGIN_POLL_MS = 250

PILL_IDLE = "background-color:#232a35; color:#8a97a8;"
PILL_RUNNING = "background-color:#3a2f14; color:#e3b34a;"
PILL_PASS = "background-color:#123a24; color:#5be18c;"
PILL_FAIL = "background-color:#3a1414; color:#e35b5b;"
PILL_SOON = "background-color:#1c2531; color:#5b7ae3;"
PILL_STOPPED = "background-color:#2e2414; color:#d08a3a;"

# Terminal escape sequences: CSI (ESC [ ... final), OSC (ESC ] ... BEL or
# ESC \\), DCS/PM/APC/SOS (ESC P ... ESC \\), charset selects (ESC ( B) and
# two-byte escapes (ESC 7, ESC M...).
TERM_ESCAPE_RE = re.compile(
    r"\x1b(?:\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[P^_X][^\x1b]*\x1b\\|[()][0-9A-Za-z]|[@-OQ-WYZ\\0-9=>])"
)
# A sequence cut off at the end of a serial read; held until the rest arrives.
TERM_ESCAPE_PARTIAL_RE = re.compile(r"\x1b(?:\[[0-9;?]*[ -/]*|\][^\x07\x1b]*\x1b?|[P^_X][^\x1b]*\x1b?|[()])?$")
SHELL_PROMPT_RE = re.compile(r"\S+[#$]$")
LOGIN_PROMPT_RE = re.compile(r"login:$")


class InteractiveTerminal(QTextEdit):
    def __init__(self, session_getter, parent=None):
        super().__init__(parent)
        self.setObjectName("Terminal")
        self.setReadOnly(True)
        # Read-only hides the caret; keyboard-selectable brings back Qt's
        # blinking cursor. Keys still go to the board (keyPressEvent below).
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.setCursorWidth(8)  # block cursor
        self._get_session = session_getter
        self._pending = ""        # escape sequence split across reads
        self._pending_cr = False  # CR seen; next char decides CR-LF vs overwrite
        self._col = None          # overwrite column after a bare CR

    def feed(self, text):
        """Render board output. Handles a bare CR (return to line start, the
        following text overwrites - U-Boot's countdown) and ESC[K (erase to
        end of line); every other escape sequence is dropped."""
        text = self._pending + text
        self._pending = ""
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.End)
        if self._col is not None:
            # A previous CR left us mid-line: resume overwriting there
            cursor.movePosition(QTextCursor.StartOfBlock)
            cursor.movePosition(QTextCursor.Right, QTextCursor.MoveAnchor,
                                min(self._col, cursor.block().length() - 1))

        i, n = 0, len(text)
        while i < n:
            ch = text[i]
            if self._pending_cr:
                self._pending_cr = False
                if ch != "\n":
                    cursor.movePosition(QTextCursor.StartOfBlock)
            if ch == "\x1b":
                m = TERM_ESCAPE_RE.match(text, i)
                if m:
                    if m.group(0) in ("\x1b[K", "\x1b[0K"):
                        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
                        cursor.removeSelectedText()
                    i = m.end()
                    continue
                if TERM_ESCAPE_PARTIAL_RE.match(text, i):
                    self._pending = text[i:]
                    break
                i += 1  # stray ESC
                continue
            if ch == "\r":
                self._pending_cr = True
            elif ch == "\n":
                cursor.movePosition(QTextCursor.EndOfBlock)
                cursor.insertText("\n")
            elif ch in ("\x08", "\x7f"):
                cursor.deletePreviousChar()
            elif ch == "\t" or ch >= " ":
                if not cursor.atBlockEnd():
                    cursor.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
                cursor.insertText(ch)
            # other control characters (BEL, NUL...) are dropped
            i += 1

        self._col = None if cursor.atEnd() else cursor.positionInBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def append_local(self, text):
        """App messages ([*], [PASS] ...) go at the end, on a line of their
        own if the board left a partial line (e.g. a shell prompt)."""
        self._col = None
        self._pending_cr = False
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.End)
        if cursor.positionInBlock() > 0 and not text.startswith("\n"):
            text = "\n" + text
        cursor.insertText(text)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def keyPressEvent(self, event):
        session = self._get_session()
        if session is None or not session.is_connected():
            event.accept()
            return

        key = event.key()
        mods = event.modifiers()
        data = None

        if key in (Qt.Key_Return, Qt.Key_Enter):
            data = "\r"
        elif key == Qt.Key_Backspace:
            data = "\x7f"
        elif key == Qt.Key_Tab:
            data = "\t"
        elif key == Qt.Key_Up:
            data = "\x1b[A"
        elif key == Qt.Key_Down:
            data = "\x1b[B"
        elif key == Qt.Key_Right:
            data = "\x1b[C"
        elif key == Qt.Key_Left:
            data = "\x1b[D"
        elif (mods & Qt.ControlModifier) and key == Qt.Key_C:
            data = "\x03"
        elif event.text():
            data = event.text()

        if data:
            session.write_raw(data)
        event.accept()


class TestRunner(QThread):
    finished_test = Signal(str, bool, str)
    log_line = Signal(str)

    def __init__(self, key, name, fn, session):
        super().__init__()
        self.key = key
        self.name = name
        self.fn = fn
        self.session = session

    def run(self):
        try:
            passed, detail = self.fn(self.session, lambda s: self.log_line.emit(s))
        except TestCancelled:
            passed, detail = False, "Cancelled by operator."
        except Exception as e:
            passed, detail = False, f"Test raised an exception: {e}"
        self.finished_test.emit(self.key, passed, detail)


class PeripheralRow(QFrame):
    def __init__(self, key, name, configured, on_click):
        super().__init__()
        self.key = key
        self.configured = configured
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.btn = QPushButton(f"Test {name}")
        self.btn.setCursor(Qt.PointingHandCursor)
        if configured:
            self.btn.clicked.connect(lambda: on_click(self.key))
        else:
            self.btn.setEnabled(False)
            self.btn.setToolTip("Test steps not configured yet")

        self.pill = QLabel("IDLE" if configured else "SOON")
        self.pill.setObjectName("StatusPill")
        self.pill.setAlignment(Qt.AlignCenter)
        self.pill.setStyleSheet(PILL_IDLE if configured else PILL_SOON)
        self.pill.setFixedWidth(70)

        layout.addWidget(self.btn, 1)
        layout.addWidget(self.pill, 0)

    def set_state(self, state):
        if state == "running":
            self.pill.setText("RUNNING")
            self.pill.setStyleSheet(PILL_RUNNING)
        elif state == "pass":
            self.pill.setText("PASS")
            self.pill.setStyleSheet(PILL_PASS)
        elif state == "fail":
            self.pill.setText("FAIL")
            self.pill.setStyleSheet(PILL_FAIL)
        elif state == "stopped":
            self.pill.setText("STOPPED")
            self.pill.setStyleSheet(PILL_STOPPED)
        elif state == "soon":
            self.pill.setText("SOON")
            self.pill.setStyleSheet(PILL_SOON)
        else:
            self.pill.setText("IDLE")
            self.pill.setStyleSheet(PILL_IDLE)


class DisplayDropdownRow(QFrame):
    def __init__(self, name, on_change_callback):
        super().__init__()
        self.name = name
        self.on_change_callback = on_change_callback

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        label = QLabel(name)

        self.combo = QComboBox()
        self.combo.addItems(["Select Status", "Yes (Pass)", "No (Fail)"])
        self.combo.currentIndexChanged.connect(self._on_selection_changed)

        self.pill = QLabel("IDLE")
        self.pill.setObjectName("StatusPill")
        self.pill.setAlignment(Qt.AlignCenter)
        self.pill.setStyleSheet(PILL_IDLE)
        self.pill.setFixedWidth(70)

        layout.addWidget(label, 1)
        layout.addWidget(self.combo, 0)
        layout.addWidget(self.pill, 0)

    def _on_selection_changed(self, index):
        if index == 1:
            self.pill.setText("PASS")
            self.pill.setStyleSheet(PILL_PASS)
            self.on_change_callback(self.name, True)
        elif index == 2:
            self.pill.setText("FAIL")
            self.pill.setStyleSheet(PILL_FAIL)
            self.on_change_callback(self.name, False)
        else:
            self.pill.setText("IDLE")
            self.pill.setStyleSheet(PILL_IDLE)

    def reset(self):
        self.combo.blockSignals(True)
        self.combo.setCurrentIndex(0)
        self.combo.blockSignals(False)
        self.pill.setText("IDLE")
        self.pill.setStyleSheet(PILL_IDLE)


def inspection_key(group, item):
    """test_results key of one manual inspection item."""
    slug = lambda t: re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_")
    return f"inspect_{slug(group)}_{slug(item)}"


class InspectionGroup(QWidget):
    """One titled list of inspection items plus an "All OK" shortcut.

    An item is either
      - "VDD_3V3"                        a plain tick box (tick = OK), or
      - ("Component Missing", "Missing", "prompt text")
                                         a fault item: tick box "No Component
                                         Missing" plus a "Missing..." button
                                         that opens a dialog to list the
                                         faults (e.g. R12, C45).
    on_change(group, item, status, detail) fires on every change, with
    status "PASS", "FAIL" or None (not checked).
    """

    def __init__(self, group, items, on_change):
        super().__init__()
        self.group = group
        self.on_change = on_change
        self.boxes = {}
        self.faults = {}      # item -> (fault word, prompt, detail label)
        self.reports = {}     # item -> fault text entered by the operator

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.setSpacing(4)

        header = QHBoxLayout()
        title = QLabel(group)
        title.setStyleSheet("color: #63b3ed; font-weight: bold;")
        all_btn = QPushButton("All OK")
        all_btn.setCursor(Qt.PointingHandCursor)
        all_btn.setStyleSheet("padding: 2px 10px; font-size: 11px;")
        all_btn.setToolTip(f"Tick every item in {group} that has no fault reported")
        all_btn.clicked.connect(self.tick_all)
        header.addWidget(title, 1)
        header.addWidget(all_btn, 0)
        layout.addLayout(header)

        plain = [it for it in items if isinstance(it, str)]
        fault_items = [it for it in items if not isinstance(it, str)]

        for name, word, prompt in fault_items:
            row = QHBoxLayout()
            row.setContentsMargins(8, 0, 0, 0)
            box = QCheckBox(f"No {name}")
            box.setCursor(Qt.PointingHandCursor)
            box.toggled.connect(lambda checked, it=name: self._on_toggled(it, checked))
            btn = QPushButton(f"{word}...")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { padding: 2px 10px; font-size: 11px; color: #e35b5b; border: 1px solid #5a2a2a; }"
                "QPushButton:hover { background-color: #3a1414; border: 1px solid #e35b5b; }"
            )
            btn.setToolTip(f"Report {name.lower()}: opens a box to list them")
            btn.clicked.connect(lambda _=False, it=name: self.report_fault(it))
            row.addWidget(box, 1)
            row.addWidget(btn, 0)
            layout.addLayout(row)

            detail = QLabel("")
            detail.setWordWrap(True)
            detail.setStyleSheet("color: #e35b5b; font-size: 11px; padding-left: 30px;")
            detail.hide()
            layout.addWidget(detail)

            self.boxes[name] = box
            self.faults[name] = (word, prompt, detail)

        if plain:
            grid = QGridLayout()
            grid.setContentsMargins(8, 0, 0, 0)
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(4)
            columns = 2
            for i, item in enumerate(plain):
                box = QCheckBox(item)
                box.setCursor(Qt.PointingHandCursor)
                box.toggled.connect(lambda checked, it=item: self._on_toggled(it, checked))
                self.boxes[item] = box
                grid.addWidget(box, i // columns, i % columns)
            layout.addLayout(grid)

    @staticmethod
    def item_name(item):
        return item if isinstance(item, str) else item[0]

    def _set_box(self, item, checked):
        box = self.boxes[item]
        box.blockSignals(True)
        box.setChecked(checked)
        box.blockSignals(False)

    def _set_report(self, item, text):
        word, _prompt, detail = self.faults[item]
        if text:
            self.reports[item] = text
            detail.setText(f"{word}: {text}")
            detail.show()
        else:
            self.reports.pop(item, None)
            detail.clear()
            detail.hide()

    def _on_toggled(self, item, checked):
        if checked and item in self.reports:
            # Ticked as OK: the earlier fault report no longer applies
            self._set_report(item, "")
        self.on_change(self.group, item, "PASS" if checked else None, "")

    def report_fault(self, item):
        word, prompt, _detail = self.faults[item]
        text, ok = QInputDialog.getMultiLineText(
            self, f"{self.group}: {item}", prompt, self.reports.get(item, "")
        )
        if not ok:
            return
        text = ", ".join(part.strip() for part in re.split(r"[\n,]+", text) if part.strip())
        if text:
            self._set_box(item, False)
            self._set_report(item, text)
            self.on_change(self.group, item, "FAIL", text)
        elif item in self.reports:
            self._set_report(item, "")
            self.on_change(self.group, item, None, "")

    def tick_all(self):
        for item, box in self.boxes.items():
            if item not in self.reports:
                box.setChecked(True)

    def reset(self):
        for item in self.boxes:
            self._set_box(item, False)
            if item in self.faults:
                self._set_report(item, "")


class TestPage(QWidget):
    def __init__(self, board_key, board_info, on_back):
        super().__init__()
        self.board_key = board_key
        self.board_info = board_info
        self.board_display_name = board_info.get("display_name", board_key.upper())
        self.peripherals = board_info.get("peripherals", [])
        self.controls_cfg = board_info.get("controls", {})
        self.displays_cfg = board_info.get("displays", [])
        self.inspection_cfg = board_info.get("inspection", [])
        self.on_back = on_back

        self.session = SerialSession()
        self.session.data_received.connect(self.on_data_received)
        self.session.connection_changed.connect(self.on_connection_changed)

        self.rows = {}
        self.display_rows = {}
        self.inspection_groups = []
        self.active_runner = None
        self.dtbo_runner = None
        self._queue = []
        self._running_all = False
        self._test_active = False
        self._login_timer = None
        self.test_results = {}
        self.saved_sessions = {}

        self._build_ui()
        self.refresh_ports()

        self.port_watchdog = QTimer(self)
        self.port_watchdog.setInterval(2000)
        self.port_watchdog.timeout.connect(self.refresh_ports)
        self.port_watchdog.start()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_titlebar())
        root.addWidget(self._build_meta_bar())

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(16, 16, 16, 16)
        body_layout.setSpacing(16)
        root.addWidget(body, 1)

        body_layout.addWidget(self._build_left_panel(), 0)
        body_layout.addWidget(self._build_right_panel(), 1)

    def _build_titlebar(self):
        bar = QFrame()
        bar.setObjectName("TitleBar")
        bar.setFixedHeight(64)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(20, 8, 20, 8)

        back_btn = QPushButton("←  Boards")
        back_btn.setCursor(Qt.PointingHandCursor)
        back_btn.clicked.connect(self._handle_back)
        layout.addWidget(back_btn)

        text_box = QVBoxLayout()
        title = QLabel(self.board_display_name.upper())
        title.setObjectName("TitleLabel")
        subtitle = QLabel(f"{APP_NAME} v{APP_VERSION}  ·  UART Debug Console  ·  Automated Peripheral Verification")
        subtitle.setObjectName("SubtitleLabel")
        text_box.addWidget(title)
        text_box.addWidget(subtitle)
        layout.addSpacing(12)
        layout.addLayout(text_box)
        layout.addStretch(1)
        return bar

    def _build_meta_bar(self):
        bar = QFrame()
        bar.setStyleSheet("background-color: #1b222c; border-bottom: 1px solid #2d3748;")
        main_layout = QVBoxLayout(bar)
        main_layout.setContentsMargins(15, 8, 15, 8)
        main_layout.setSpacing(6)

        som_layout = QHBoxLayout()
        som_layout.setSpacing(10)
        som_layout.addWidget(QLabel("<b style='color:#63b3ed;'>SOM Details:</b>"))
        
        som_layout.addWidget(QLabel("Part No:"))
        self.som_part_input = QLineEdit("789-0019-244")
        self.som_part_input.setFixedWidth(120)
        som_layout.addWidget(self.som_part_input)

        som_layout.addWidget(QLabel("Wk/Yr:"))
        self.som_wkyr_input = QLineEdit("1226")
        self.som_wkyr_input.setFixedWidth(60)
        som_layout.addWidget(self.som_wkyr_input)

        som_layout.addWidget(QLabel("Sl.No:"))
        self.som_sl_input = QLineEdit("0000")
        self.som_sl_input.setFixedWidth(60)
        som_layout.addWidget(self.som_sl_input)

        som_layout.addSpacing(15)

        som_layout.addWidget(QLabel("<b>Tester:</b>"))
        self.tester_input = QLineEdit()
        self.tester_input.setPlaceholderText("Engineer Assigned")
        self.tester_input.setFixedWidth(160)
        som_layout.addWidget(self.tester_input)

        som_layout.addStretch()

        save_btn = QPushButton("💾 Save Test Details")
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.setStyleSheet("background-color: #2b6cb0; color: white; font-weight: bold; padding: 4px 8px;")
        save_btn.clicked.connect(self.save_test_details)
        som_layout.addWidget(save_btn)

        next_som_btn = QPushButton("➡️ Next SOM")
        next_som_btn.setCursor(Qt.PointingHandCursor)
        next_som_btn.setStyleSheet("background-color: #2f855a; color: white; font-weight: bold; padding: 4px 8px;")
        next_som_btn.clicked.connect(self.next_som)
        som_layout.addWidget(next_som_btn)

        export_btn = QPushButton("📊 Export Results")
        export_btn.setCursor(Qt.PointingHandCursor)
        export_btn.setStyleSheet("background-color: #4a5568; color: white; font-weight: bold; padding: 4px 8px;")
        export_btn.clicked.connect(self.export_report)
        som_layout.addWidget(export_btn)

        evb_layout = QHBoxLayout()
        evb_layout.setSpacing(10)
        evb_layout.addWidget(QLabel("<b style='color:#63b3ed;'>EVB Details:</b>"))

        evb_layout.addWidget(QLabel("Part No:"))
        self.evb_part_input = QLineEdit("789-0020-100")
        self.evb_part_input.setFixedWidth(120)
        evb_layout.addWidget(self.evb_part_input)

        evb_layout.addWidget(QLabel("Wk/Yr:"))
        self.evb_wkyr_input = QLineEdit("1226")
        self.evb_wkyr_input.setFixedWidth(60)
        evb_layout.addWidget(self.evb_wkyr_input)

        evb_layout.addWidget(QLabel("Sl.No:"))
        self.evb_sl_input = QLineEdit("0000")
        self.evb_sl_input.setFixedWidth(60)
        evb_layout.addWidget(self.evb_sl_input)

        self.same_evb_checkbox = QCheckBox("Same EVB")
        self.same_evb_checkbox.setToolTip("When checked, EVB serial number will remain constant when clicking Next SOM")
        self.same_evb_checkbox.setStyleSheet("color: #e2e8f0; font-weight: bold;")
        evb_layout.addWidget(self.same_evb_checkbox)

        evb_layout.addStretch()

        main_layout.addLayout(som_layout)
        main_layout.addLayout(evb_layout)
        return bar

    def _build_left_panel(self):
        panel = QWidget()
        panel.setFixedWidth(380)
        layout = QVBoxLayout(panel)
        layout.setSpacing(14)

        conn_group = QGroupBox()
        conn_layout = QVBoxLayout(conn_group)
        conn_layout.setContentsMargins(10, 10, 10, 10)
        conn_layout.setSpacing(8)

        toggle_bar = QHBoxLayout()
        toggle_bar.setSpacing(6)

        self.conn_toggle_btn = QPushButton("CONNECTIONS  ▶")
        self.conn_toggle_btn.setCheckable(True)
        self.conn_toggle_btn.setChecked(False)
        self.conn_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.conn_toggle_btn.setStyleSheet(
            "QPushButton { text-align: left; font-weight: bold; border: none; padding: 4px; color: #63b3ed; }"
            "QPushButton:hover { color: #90cdf4; }"
        )
        self.conn_toggle_btn.clicked.connect(self._toggle_connections_panel)
        toggle_bar.addWidget(self.conn_toggle_btn, 1)

        self.hdr_console_lbl = QLabel("CONSOLE ●")
        self.hdr_console_lbl.setStyleSheet("color: #e35b5b; font-weight: bold; font-size: 10px;")

        self.hdr_rs485_lbl = QLabel("RS485 ●")
        self.hdr_rs485_lbl.setStyleSheet("color: #e35b5b; font-weight: bold; font-size: 10px;")

        self.hdr_can_lbl = QLabel("CAN ●")
        self.hdr_can_lbl.setStyleSheet("color: #e35b5b; font-weight: bold; font-size: 10px;")

        toggle_bar.addWidget(self.hdr_console_lbl, 0)
        toggle_bar.addWidget(self.hdr_rs485_lbl, 0)
        toggle_bar.addWidget(self.hdr_can_lbl, 0)
        conn_layout.addLayout(toggle_bar)

        self.conn_content_widget = QWidget()
        content_layout = QVBoxLayout(self.conn_content_widget)
        content_layout.setContentsMargins(0, 4, 0, 0)
        content_layout.setSpacing(6)

        def create_port_header(title):
            row = QHBoxLayout()
            lbl = QLabel(title)
            status = QLabel("● DISCONNECTED")
            status.setStyleSheet("color: #e35b5b; font-size: 11px;")
            row.addWidget(lbl)
            row.addStretch()
            row.addWidget(status)
            return row, status

        console_hdr, self.console_status_lbl = create_port_header("Board Console Port")
        self.port_combo = QComboBox()
        content_layout.addLayout(console_hdr)
        content_layout.addWidget(self.port_combo)

        content_layout.addWidget(QLabel("Baud Rate"))
        self.baud_combo = QComboBox()
        self.baud_combo.addItems(["9600", "19200", "38400", "57600", "115200", "230400"])
        self.baud_combo.setCurrentText("115200")
        content_layout.addWidget(self.baud_combo)

        can_hdr, self.can_status_lbl = create_port_header("CAN Adapter Port")
        self.can_port_combo = QComboBox()
        self.can_port_combo.currentIndexChanged.connect(self._update_adapter_statuses)
        content_layout.addLayout(can_hdr)
        content_layout.addWidget(self.can_port_combo)

        rs485_hdr, self.rs485_status_lbl = create_port_header("RS485 Adapter Port")
        self.rs485_port_combo = QComboBox()
        self.rs485_port_combo.currentIndexChanged.connect(self._update_adapter_statuses)
        content_layout.addLayout(rs485_hdr)
        content_layout.addWidget(self.rs485_port_combo)

        refresh_btn = QPushButton("Refresh All Ports")
        refresh_btn.clicked.connect(self.refresh_ports)
        content_layout.addWidget(refresh_btn)

        self.connect_btn = QPushButton("Connect")
        self.connect_btn.setObjectName("ConnectBtn")
        self.connect_btn.clicked.connect(self.toggle_connection)
        content_layout.addWidget(self.connect_btn)

        self.conn_content_widget.setVisible(False)
        conn_layout.addWidget(self.conn_content_widget)

        scroll_container = QWidget()
        scroll_layout = QVBoxLayout(scroll_container)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        scroll_layout.setSpacing(10)

        # -------------------------------------------------------------
        # 1. DYNAMIC BOARD CONTROLS
        # -------------------------------------------------------------
        ctrl_group = QGroupBox("Board Controls")
        ctrl_layout = QVBoxLayout(ctrl_group)
        ctrl_layout.setSpacing(6)

        if self.controls_cfg.get("show_login", True):
            login_btn = QPushButton("Login (root)")
            login_btn.setCursor(Qt.PointingHandCursor)
            login_btn.clicked.connect(self.send_login)
            ctrl_layout.addWidget(login_btn)

        if self.controls_cfg.get("show_reboot", True):
            reboot_btn = QPushButton("Reboot Board")
            reboot_btn.setCursor(Qt.PointingHandCursor)
            reboot_btn.clicked.connect(self.send_reboot)
            ctrl_layout.addWidget(reboot_btn)

        if ctrl_layout.count() > 0:
            scroll_layout.addWidget(ctrl_group)

        # -------------------------------------------------------------
        # 2. SEPARATE DTBO OVERLAY BOX
        # -------------------------------------------------------------
        dtbo_opts = self.controls_cfg.get("dtbo_options", [])
        if dtbo_opts:
            dtbo_group = QGroupBox("DTBO Overlay Configuration")
            dtbo_layout = QVBoxLayout(dtbo_group)
            dtbo_layout.setSpacing(6)

            dtbo_label = QLabel("DTBO Overlay Option")
            self.dtbo_combo = QComboBox()
            for label, overlay_path in dtbo_opts:
                self.dtbo_combo.addItem(label, userData=overlay_path)

            apply_dtbo_btn = QPushButton("Apply DTBO to uEnv.txt")
            apply_dtbo_btn.setCursor(Qt.PointingHandCursor)
            apply_dtbo_btn.clicked.connect(self.apply_dtbo_overlay)

            dtbo_layout.addWidget(dtbo_label)
            dtbo_layout.addWidget(self.dtbo_combo)
            dtbo_layout.addWidget(apply_dtbo_btn)
            scroll_layout.addWidget(dtbo_group)

        # -------------------------------------------------------------
        # 3. POWER & VISUAL INSPECTION (manual tick boxes)
        # -------------------------------------------------------------
        if self.inspection_cfg:
            # Collapsible like CONNECTIONS; open by default as it is the
            # first step for every SOM. The header shows "<ok>/<total> OK".
            inspect_group = QGroupBox()
            inspect_layout = QVBoxLayout(inspect_group)
            inspect_layout.setContentsMargins(10, 10, 10, 10)
            inspect_layout.setSpacing(8)

            inspect_bar = QHBoxLayout()
            inspect_bar.setSpacing(6)
            self.inspect_toggle_btn = QPushButton()
            self.inspect_toggle_btn.setCheckable(True)
            self.inspect_toggle_btn.setChecked(True)
            self.inspect_toggle_btn.setCursor(Qt.PointingHandCursor)
            self.inspect_toggle_btn.setStyleSheet(
                "QPushButton { text-align: left; font-weight: bold; border: none; padding: 4px; color: #63b3ed; }"
                "QPushButton:hover { color: #90cdf4; }"
            )
            self.inspect_toggle_btn.clicked.connect(self._toggle_inspection_panel)
            self.inspect_summary_lbl = QLabel()
            inspect_bar.addWidget(self.inspect_toggle_btn, 1)
            inspect_bar.addWidget(self.inspect_summary_lbl, 0)
            inspect_layout.addLayout(inspect_bar)

            self.inspect_content_widget = QWidget()
            content = QVBoxLayout(self.inspect_content_widget)
            content.setContentsMargins(0, 0, 0, 0)
            content.setSpacing(6)
            hint = QLabel("Tick each item once it is checked OK.")
            hint.setStyleSheet("color: #8a97a8; font-size: 11px; font-weight: normal;")
            content.addWidget(hint)
            for group_name, items in self.inspection_cfg:
                grp = InspectionGroup(group_name, items, self.on_inspection_changed)
                self.inspection_groups.append(grp)
                content.addWidget(grp)
            inspect_layout.addWidget(self.inspect_content_widget)
            scroll_layout.addWidget(inspect_group)
            self._toggle_inspection_panel(True)
            self._update_inspection_summary()

        # -------------------------------------------------------------
        # 4. DYNAMIC PERIPHERAL TESTS
        # -------------------------------------------------------------
        periph_group = QGroupBox("Peripheral Tests")
        periph_layout = QVBoxLayout(periph_group)
        for key, name, fn in self.peripherals:
            row = PeripheralRow(key, name, fn is not None, self.run_test)
            self.rows[key] = row
            periph_layout.addWidget(row)

        run_all_btn = QPushButton("Run All Tests")
        run_all_btn.clicked.connect(self.run_all_tests)
        periph_layout.addWidget(run_all_btn)

        self.cancel_btn = QPushButton("Cancel Tests")
        self.cancel_btn.setObjectName("CancelTestsBtn")
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.setToolTip("Stop the running test and skip the rest of the queue")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel_tests)
        periph_layout.addWidget(self.cancel_btn)
        scroll_layout.addWidget(periph_group)

        # -------------------------------------------------------------
        # 5. DYNAMIC DISPLAYS
        # -------------------------------------------------------------
        if self.displays_cfg:
            display_group = QGroupBox("Displays")
            display_layout = QVBoxLayout(display_group)
            display_layout.setSpacing(6)

            for display_name in self.displays_cfg:
                row = DisplayDropdownRow(display_name, self.on_display_verified)
                self.display_rows[display_name] = row
                display_layout.addWidget(row)

            scroll_layout.addWidget(display_group)

        periph_scroll = QScrollArea()
        periph_scroll.setWidgetResizable(True)
        periph_scroll.setFrameShape(QFrame.NoFrame)
        periph_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        periph_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        periph_scroll.setWidget(scroll_container)

        layout.addWidget(conn_group)
        layout.addWidget(periph_scroll, 1)
        return panel

    def _toggle_inspection_panel(self, checked):
        self.inspect_content_widget.setVisible(checked)
        self.inspect_toggle_btn.setText(
            # "&&" shows a literal "&" (a single "&" marks a shortcut key)
            "POWER && VISUAL INSPECTION  ▼" if checked else "POWER && VISUAL INSPECTION  ▶"
        )

    def _update_inspection_summary(self):
        if not self.inspection_groups:
            return
        total = ok = failed = 0
        for grp in self.inspection_groups:
            for item, box in grp.boxes.items():
                total += 1
                ok += box.isChecked()
                failed += item in grp.reports
        if failed:
            color, text = "#e35b5b", f"{failed} FAULT" + ("S" if failed > 1 else "")
        elif ok == total:
            color, text = "#5be18c", f"{ok}/{total} OK"
        elif ok:
            color, text = "#e3b34a", f"{ok}/{total} OK"
        else:
            color, text = "#8a97a8", f"{ok}/{total} OK"
        self.inspect_summary_lbl.setText(text)
        self.inspect_summary_lbl.setStyleSheet(f"color: {color}; font-weight: bold; font-size: 10px;")

    def _toggle_connections_panel(self, checked):
        self.conn_content_widget.setVisible(checked)
        self.conn_toggle_btn.setText("CONNECTIONS  ▼" if checked else "CONNECTIONS  ▶")

    def _update_adapter_statuses(self):
        can_data = self.can_port_combo.currentData()
        can_text = self.can_port_combo.currentText()

        if can_data and "(DISCONNECTED)" in can_text:
            self.hdr_can_lbl.setStyleSheet("color: #e35b5b; font-weight: bold; font-size: 10px;")
            self.can_status_lbl.setText("● DISCONNECTED")
            self.can_status_lbl.setStyleSheet("color: #e35b5b; font-size: 11px;")
        elif can_data:
            self.hdr_can_lbl.setStyleSheet("color: #5be18c; font-weight: bold; font-size: 10px;")
            self.can_status_lbl.setText("● READY")
            self.can_status_lbl.setStyleSheet("color: #5be18c; font-size: 11px;")
        else:
            self.hdr_can_lbl.setStyleSheet("color: #8a97a8; font-weight: bold; font-size: 10px;")
            self.can_status_lbl.setText("● NOT CONNECTED")
            self.can_status_lbl.setStyleSheet("color: #8a97a8; font-size: 11px;")

        rs485_data = self.rs485_port_combo.currentData()
        rs485_text = self.rs485_port_combo.currentText()

        if rs485_data and "(DISCONNECTED)" in rs485_text:
            self.hdr_rs485_lbl.setStyleSheet("color: #e35b5b; font-weight: bold; font-size: 10px;")
            self.rs485_status_lbl.setText("● DISCONNECTED")
            self.rs485_status_lbl.setStyleSheet("color: #e35b5b; font-size: 11px;")
        elif rs485_data:
            self.hdr_rs485_lbl.setStyleSheet("color: #5be18c; font-weight: bold; font-size: 10px;")
            self.rs485_status_lbl.setText("● READY")
            self.rs485_status_lbl.setStyleSheet("color: #5be18c; font-size: 11px;")
        else:
            self.hdr_rs485_lbl.setStyleSheet("color: #8a97a8; font-weight: bold; font-size: 10px;")
            self.rs485_status_lbl.setText("● NOT CONNECTED")
            self.rs485_status_lbl.setStyleSheet("color: #8a97a8; font-size: 11px;")

    def _build_right_panel(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setSpacing(8)

        layout.addWidget(QLabel("Board Terminal  (click in and type — live pass-through)"))

        self.terminal = InteractiveTerminal(lambda: self.session)
        layout.addWidget(self.terminal, 1)

        return panel

    def get_full_serials(self):
        som_part = self.som_part_input.text().strip()
        som_wkyr = self.som_wkyr_input.text().strip()
        som_sl = self.som_sl_input.text().strip()
        som_serial = f"{som_part} {som_wkyr} Sl.No.{som_sl}".strip()

        evb_part = self.evb_part_input.text().strip()
        evb_wkyr = self.evb_wkyr_input.text().strip()
        evb_sl = self.evb_sl_input.text().strip()

        if evb_part or evb_wkyr or evb_sl:
            evb_serial = f"{evb_part} {evb_wkyr} Sl.No.{evb_sl}".strip()
        else:
            evb_serial = "N/A"

        return som_serial, evb_serial

    def save_test_details(self):
        som_serial, evb_serial = self.get_full_serials()

        self.saved_sessions[som_serial] = {
            "som_serial": som_serial,
            "evb_serial": evb_serial,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "tester": self.tester_input.text().strip() or "N/A",
            "results": dict(self.test_results)
        }
        self.append_terminal(f"[✔] Saved details for SOM: {som_serial} | EVB: {evb_serial}\n")
        QMessageBox.information(self, "Saved", f"Test details for {som_serial} saved to session.")

    def next_som(self):
        if self.test_results:
            self.save_test_details()

        som_sl_text = self.som_sl_input.text().strip()
        if som_sl_text:
            try:
                length = len(som_sl_text)
                next_num = int(som_sl_text) + 1
                self.som_sl_input.setText(str(next_num).zfill(length))
            except ValueError:
                self.som_sl_input.setText("0001")

        if not self.same_evb_checkbox.isChecked():
            evb_sl_text = self.evb_sl_input.text().strip()
            if evb_sl_text:
                try:
                    length = len(evb_sl_text)
                    next_num = int(evb_sl_text) + 1
                    self.evb_sl_input.setText(str(next_num).zfill(length))
                except ValueError:
                    pass

        self.test_results.clear()

        for row in self.rows.values():
            if row.configured:
                row.set_state("idle")

        for display_row in self.display_rows.values():
            display_row.reset()

        for grp in self.inspection_groups:
            grp.reset()
        self._update_inspection_summary()

        som_serial, evb_serial = self.get_full_serials()
        self.append_terminal(f"\n[▶] Ready for Next SOM. SOM Serial: {som_serial} | EVB Serial: {evb_serial}\n")

    def export_report(self):
        if self.test_results:
            self.save_test_details()

        if not self.saved_sessions:
            QMessageBox.warning(self, "No Saved Data", "No saved test sessions available to export.")
            return

        default_filename = f"TestReport_{self.board_display_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Results", default_filename, "Excel Files (*.xlsx);;CSV Files (*.csv)"
        )
        if not path:
            return

        # One column per inspection item and per peripheral defined in the
        # board's config.py. Inspection first, as it is done first.
        field_mapping = {}
        for group_name, items in self.inspection_cfg:
            for item in items:
                name = InspectionGroup.item_name(item)
                field_mapping[inspection_key(group_name, name)] = f"{group_name} - {name}"
        for key, name, _fn in self.peripherals:
            field_mapping[key] = name
        for d_name in self.displays_cfg:
            field_mapping[f"display_{d_name}"] = d_name

        report_rows = []
        for key_serial, session in self.saved_sessions.items():
            results = session["results"]
            
            row = {
                "SOM Serial Number": session["som_serial"],
                "EVB Serial Number": session["evb_serial"],
                "Tester": session["tester"],
                "Timestamp": session["timestamp"]
            }

            for test_key, col_header in field_mapping.items():
                res = results.get(test_key, {})
                default = "NOT CHECKED" if test_key.startswith("inspect_") else "NOT TESTED"
                row[col_header] = res.get("status", default)

            report_rows.append(row)

        try:
            if path.endswith(".xlsx"):
                try:
                    # Same layout as the paper report (AM64X_Test_Report.xlsx):
                    # "Power & Visual Inspection" + "Peripheral Test" sheets
                    from app.report_excel import write_report

                    periph_cols = [(key, name) for key, name, _fn in self.peripherals]
                    periph_cols += [(f"display_{d}", d) for d in self.displays_cfg]
                    write_report(
                        path,
                        self.board_display_name,
                        self.som_part_input.text().strip(),
                        list(self.saved_sessions.values()),
                        self.inspection_cfg,
                        periph_cols,
                        inspection_key,
                        InspectionGroup.item_name,
                    )

                except ImportError:
                    path = path.replace(".xlsx", ".csv")
                    import csv
                    with open(path, mode='w', newline='', encoding='utf-8') as f:
                        writer = csv.DictWriter(f, fieldnames=report_rows[0].keys())
                        writer.writeheader()
                        writer.writerows(report_rows)
            else:
                import csv
                with open(path, mode='w', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=report_rows[0].keys())
                    writer.writeheader()
                    writer.writerows(report_rows)

            QMessageBox.information(self, "Export Successful", f"All saved board results exported to:\n{path}")
        except Exception as e:
            QMessageBox.critical(self, "Export Error", f"Failed to export report: {e}")

    def send_login(self):
        if not self.session.is_connected():
            self.append_terminal("[!] Connect to the board before sending commands.\n")
            return
        self.append_terminal("[*] Sending 'root' login command over serial...\n")
        self.session.write_raw("root\n")

    def send_reboot(self):
        if not self.session.is_connected():
            self.append_terminal("[!] Connect to the board before sending commands.\n")
            return
        self.append_terminal("[*] Sending 'reboot' command over serial...\n")
        self.session.write_raw("reboot\n")

    def apply_dtbo_overlay(self):
        if not hasattr(self, 'dtbo_combo'):
            return
        if not self.session.is_connected():
            self.append_terminal("[!] Connect to the board before applying DTBO overlay.\n")
            return
        if self.dtbo_runner is not None and self.dtbo_runner.isRunning():
            self.append_terminal("[!] DTBO overlay update is already in progress...\n")
            return

        runner_cls = self.board_info.get("dtbo_runner")
        if runner_cls is None:
            self.append_terminal("[!] This board has no DTBO runner configured.\n")
            return

        selected_overlay = self.dtbo_combo.currentData()
        display_name = self.dtbo_combo.currentText()

        self.append_terminal(f"\n[*] Applying {display_name} DTBO overlay configuration...\n")

        self.dtbo_runner = runner_cls(selected_overlay, self.session)
        self.dtbo_runner.log_line.connect(lambda msg: self.append_terminal(f"    {msg}\n"))
        self.dtbo_runner.finished_dtbo.connect(self.on_dtbo_finished)
        self.dtbo_runner.start()

    def on_dtbo_finished(self, success, message):
        tag = "PASS" if success else "FAIL"
        self.test_results["dtbo_overlay"] = {
            "status": tag,
            "detail": message
        }
        self.append_terminal(f"[{tag}] {message}\n\n")

    def on_display_verified(self, display_name, passed):
        status = "PASS" if passed else "FAIL"
        self.test_results[f"display_{display_name}"] = {
            "status": status,
            "detail": f"Manual visual inspection set to {'PASS' if passed else 'FAIL'}"
        }
        self.append_terminal(f"[{status}] Visual inspection for {display_name}: set to {status} by operator.\n")

    def on_inspection_changed(self, group, item, status, detail):
        key = inspection_key(group, item)
        if status == "PASS":
            self.test_results[key] = {"status": "PASS", "detail": f"{group}: {item} ticked OK by operator"}
            self.append_terminal(f"[PASS] {group}: {item} checked OK by operator.\n")
        elif status == "FAIL":
            self.test_results[key] = {"status": f"FAIL: {detail}", "detail": f"{group}: {item} - {detail}"}
            self.append_terminal(f"[FAIL] {group}: {item} - {detail}\n")
        else:
            self.test_results.pop(key, None)
            self.append_terminal(f"[--] {group}: {item} not checked.\n")
        self._update_inspection_summary()

    def _handle_back(self):
        if self.session.is_connected():
            self.session.disconnect()
        self.on_back()

    def refresh_ports(self):
        prev_console = self.port_combo.currentData()
        prev_can = self.can_port_combo.currentData()
        prev_rs485 = self.rs485_port_combo.currentData()

        current_ports = self.session.list_ports_detailed()
        available_devices = [device for device, label in current_ports]

        self.port_combo.blockSignals(True)
        self.can_port_combo.blockSignals(True)
        self.rs485_port_combo.blockSignals(True)

        self.port_combo.clear()
        self.can_port_combo.clear()
        self.rs485_port_combo.clear()

        self.can_port_combo.addItem("-- Select CAN Adapter --", userData=None)
        self.rs485_port_combo.addItem("-- Select RS485 Adapter --", userData=None)

        for device, label in current_ports:
            self.port_combo.addItem(label, userData=device)
            self.can_port_combo.addItem(label, userData=device)
            self.rs485_port_combo.addItem(label, userData=device)

        def apply_port_state(combo, prev_device):
            red_style = """
                QComboBox {
                    background-color: #3d1c1c;
                    color: #ff6b6b;
                    border: 1px solid #e35b5b;
                    font-weight: bold;
                }
            """
            if prev_device and prev_device not in available_devices:
                combo.addItem(f"{prev_device} (DISCONNECTED)", userData=prev_device)
                idx = combo.findData(prev_device)
                combo.setCurrentIndex(idx)
                combo.setStyleSheet(red_style)
            elif prev_device and prev_device in available_devices:
                idx = combo.findData(prev_device)
                combo.setCurrentIndex(idx)
                combo.setStyleSheet("")
            else:
                combo.setStyleSheet("")

        apply_port_state(self.port_combo, prev_console)
        apply_port_state(self.can_port_combo, prev_can)
        apply_port_state(self.rs485_port_combo, prev_rs485)

        self.port_combo.blockSignals(False)
        self.can_port_combo.blockSignals(False)
        self.rs485_port_combo.blockSignals(False)

        self._update_adapter_statuses()

    def toggle_connection(self):
        if self.session.is_connected():
            self.session.disconnect()
        else:
            device = self.port_combo.currentData()
            label = self.port_combo.currentText()
            baud = int(self.baud_combo.currentText())
            if not device:
                self.append_terminal("[!] No serial port selected.\n")
                return
            self.append_terminal(f"[*] Connecting to {label} @ {baud} ...\n")
            self.session.connect(device, baud)

    def on_connection_changed(self, connected, message):
        self.append_terminal(f"[*] {message}\n")

        self.connect_btn.setText("Disconnect" if connected else "Connect")
        self.connect_btn.setProperty("connected", "true" if connected else "false")
        self.connect_btn.style().unpolish(self.connect_btn)
        self.connect_btn.style().polish(self.connect_btn)

        if connected:
            self.hdr_console_lbl.setStyleSheet("color: #5be18c; font-weight: bold; font-size: 10px;")
            self.console_status_lbl.setText("● CONNECTED")
            self.console_status_lbl.setStyleSheet("color: #5be18c; font-size: 11px;")
            self.terminal.setFocus()
        else:
            self.hdr_console_lbl.setStyleSheet("color: #e35b5b; font-weight: bold; font-size: 10px;")
            self.console_status_lbl.setText("● DISCONNECTED")
            self.console_status_lbl.setStyleSheet("color: #e35b5b; font-size: 11px;")

            self.refresh_ports()

        self._update_adapter_statuses()

    def populate_peripheral_dropdowns(self):
        if hasattr(self, 'can_combo'):
            self.can_combo.blockSignals(True)
            self.can_combo.clear()
            self.can_combo.addItems(["can0", "can1", "vcan0"])
            self.can_combo.blockSignals(False)

        if hasattr(self, 'rs485_combo'):
            self.rs485_combo.blockSignals(True)
            self.rs485_combo.clear()
            self.rs485_combo.addItems(["/dev/ttyS1", "/dev/ttyS2", "/dev/ttyUSB1", "/dev/ttyAMA1"])
            self.rs485_combo.blockSignals(False)

    def on_data_received(self, text):
        self.terminal.feed(text)

    def append_terminal(self, text):
        self.terminal.append_local(text)

    def _lookup(self, key):
        for k, name, fn in self.peripherals:
            if k == key:
                return name, fn
        return key, None

    def run_test(self, key):
        name, fn = self._lookup(key)
        if fn is None:
            self.append_terminal(f"[!] {name}: test steps not configured yet.\n")
            return
        if not self.session.is_connected():
            self.append_terminal("[!] Connect to the board before running tests.\n")
            return
        if self.active_runner is not None and self.active_runner.isRunning():
            self.append_terminal("[!] A test is already running, please wait.\n")
            return

        kwargs = {}
        if key == "can":
            can_port = self.can_port_combo.currentData()
            if not can_port:
                self._cannot_start(key, name, "CAN test requires a valid USB CAN Adapter Port selected.")
                return
            kwargs["can_port"] = can_port
        elif key == "rs485":
            rs485_port = self.rs485_port_combo.currentData()
            if not rs485_port:
                self._cannot_start(key, name, "RS485 test requires a valid RS485 Adapter Port selected.")
                return
            kwargs["host_port"] = rs485_port

        self.rows[key].set_state("running")
        self.append_terminal(f"\n===== Starting test: {name} =====\n")

        target_fn = lambda sess, log_fn: fn(sess, log_fn, **kwargs)
        self.session.cancel_event.clear()
        self._test_active = True
        self._update_cancel_btn()

        runner = TestRunner(key, name, target_fn, self.session)
        runner.log_line.connect(lambda s: self.append_terminal(f"    {s}\n"))
        runner.finished_test.connect(self.on_test_finished)
        self.active_runner = runner
        runner.start()

    def _cannot_start(self, key, name, reason):
        """A test can't start (e.g. no adapter port chosen). Clicked on its
        own: just warn. During Run All: record FAIL and move on, otherwise
        the queue would stall here and later tests would never run."""
        self.append_terminal(f"[!] {reason}\n")
        if not self._running_all:
            return
        self.rows[key].set_state("fail")
        self.test_results[key] = {"status": "FAIL", "detail": f"Not run: {reason}"}
        self.append_terminal(f"[FAIL] {name}: not run, adapter port not selected.\n")
        self._run_next_queued()

    def on_test_finished(self, key, passed, detail):
        name, _fn = self._lookup(key)
        self._test_active = False
        if self.session.cancel_event.is_set():
            self.session.cancel_event.clear()
            self.rows[key].set_state("stopped")
            self.append_terminal(f"[STOPPED] {name}: cancelled by operator, result not saved.\n")
            self.append_terminal(f"===== Cancelled test: {name} =====\n")
            self._run_next_queued()
            return
        status_str = "PASS" if passed else "FAIL"
        self.rows[key].set_state("pass" if passed else "fail")

        self.test_results[key] = {
            "status": status_str,
            "detail": detail
        }

        self.append_terminal(f"[{status_str}] {name}: {detail}\n")
        self.append_terminal(f"===== Finished test: {name} =====\n")
        self._run_next_queued()

    def run_all_tests(self):
        if not self.session.is_connected():
            self.append_terminal("[!] Connect to the board before running tests.\n")
            return
        if self._queue or (self.active_runner is not None and self.active_runner.isRunning()):
            self.append_terminal("[!] Tests are already running, please wait.\n")
            return
        self._queue = [k for k, _n, fn in self.peripherals if fn is not None]
        if not self._queue:
            return
        self._running_all = True
        self._update_cancel_btn()

        # Log in first in case the operator hasn't, then wait for the shell
        # prompt. If a shell is already open this just prints
        # "root: command not found" followed by the prompt.
        self.append_terminal("[*] Sending 'root' login, waiting for the shell prompt...\n")
        self._login_mark = self.session.snapshot_len()
        self._login_answered = self._login_mark
        self._login_last_len = -1
        self._login_started = time.monotonic()
        self.session.write_raw("root\n")
        if self._login_timer is None:
            self._login_timer = QTimer(self)
            self._login_timer.setInterval(LOGIN_POLL_MS)
            self._login_timer.timeout.connect(self._poll_login)
        self._login_timer.start()

    def _poll_login(self):
        if not self._queue or not self.session.is_connected():
            # Cancelled, or board gone (_run_next_queued reports that)
            self._login_timer.stop()
            self._run_next_queued()
            return
        out = self.session.capture_since(self._login_mark)
        last = TERM_ESCAPE_RE.sub("", out).replace("\r", "\n").rstrip().rsplit("\n", 1)[-1].strip()
        settled = len(out) == self._login_last_len  # nothing new since last poll
        self._login_last_len = len(out)
        elapsed = time.monotonic() - self._login_started

        if settled and LOGIN_PROMPT_RE.search(last) and self._login_mark + len(out) > self._login_answered:
            # Our first 'root' was typed before getty was ready; answer the prompt now
            self.append_terminal("[*] Login prompt seen, sending 'root' again...\n")
            self._login_answered = self._login_mark + len(out)
            self.session.write_raw("root\n")
            return
        if settled and SHELL_PROMPT_RE.search(last):
            self._login_timer.stop()
            self.append_terminal(f"[*] Shell ready after {elapsed:.1f}s, starting tests.\n")
            self._run_next_queued()
            return
        if elapsed * 1000 >= LOGIN_TIMEOUT_MS:
            self._login_timer.stop()
            self.append_terminal(f"[!] No shell prompt after {elapsed:.0f}s, starting tests anyway.\n")
            self._run_next_queued()

    def _run_next_queued(self):
        if self._queue and not self.session.is_connected():
            self.append_terminal(f"[!] Board disconnected, {len(self._queue)} remaining test(s) cancelled.\n")
            self._queue = []
        if not self._queue:
            self._running_all = False
            self._update_cancel_btn()
            return
        key = self._queue.pop(0)
        self.run_test(key)

    def _update_cancel_btn(self):
        busy = bool(self._queue) or self._running_all or self._test_active
        self.cancel_btn.setEnabled(busy)

    def cancel_tests(self):
        skipped = len(self._queue)
        self._queue = []
        self._running_all = False
        if self._test_active:
            # Running test stops at its next board command (TestCancelled);
            # Ctrl-C breaks whatever the board is executing right now.
            self.session.cancel_event.set()
            self.session.write_raw("\x03")
            self.append_terminal("\n[!] Cancel requested, stopping the current test...\n")
        if skipped:
            self.append_terminal(f"[!] {skipped} queued test(s) skipped.\n")
        self._update_cancel_btn()
