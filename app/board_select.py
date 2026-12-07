"""
board_select.py
Landing page: shows the catalog of evaluation boards as cards. Selecting
one hands off to the test platform for that board.
"""
import os
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QScrollArea, QDialog
)
from Boards.registry import BOARDS


class PeripheralWarningDialog(QDialog):
    """Modal dialog prompting user to check hardware connections before entering test platform."""
    def __init__(self, board_info, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Pre-Test Checklist")
        self.setFixedWidth(460)
        self.setModal(True)

        self.setStyleSheet("""
            QDialog {
                background-color: #161a23;
            }
            QLabel {
                background: transparent;
                color: #ffffff;
            }
            QLabel#WarningHeader {
                font-size: 15px;
                font-weight: bold;
                color: #f59e0b; /* Warning yellow accent */
            }
            QLabel#WarningNote {
                background-color: #2a2110;
                border: 1px solid #f59e0b;
                border-radius: 6px;
                padding: 8px 10px;
                color: #fcd34d;
                font-size: 13px;
            }
            QPushButton#OkBtn {
                background-color: #3b82f6;
                color: #ffffff;
                font-weight: bold;
                border: none;
                border-radius: 6px;
                padding: 10px 24px;
            }
            QPushButton#OkBtn:hover {
                background-color: #2563eb;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Header Warning Text
        warning_text = QLabel("Make sure the following peripherals are connected to the board:")
        warning_text.setObjectName("WarningHeader")
        warning_text.setWordWrap(True)
        warning_text.setAlignment(Qt.AlignCenter)
        layout.addWidget(warning_text)

        # Diagram / Warning Image
        warning_img_path = board_info.get("warning_image")
        if warning_img_path and os.path.exists(warning_img_path):
            pixmap = QPixmap(warning_img_path)
            if not pixmap.isNull():
                img_label = QLabel()
                # Scales cleanly to fit inside popup while maintaining ratio
                img_label.setPixmap(pixmap.scaled(400, 250, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                img_label.setAlignment(Qt.AlignCenter)
                layout.addWidget(img_label)

        # Board-specific notes (BOARD["warning_notes"] in config.py)
        for note in board_info.get("warning_notes", []):
            note_label = QLabel(f"⚠  {note}")
            note_label.setObjectName("WarningNote")
            note_label.setWordWrap(True)
            layout.addWidget(note_label)

        # OK Action Button
        ok_btn = QPushButton("OK")
        ok_btn.setObjectName("OkBtn")
        ok_btn.setCursor(Qt.PointingHandCursor)
        ok_btn.clicked.connect(self.accept)

        btn_container = QHBoxLayout()
        btn_container.addStretch()
        btn_container.addWidget(ok_btn)
        btn_container.addStretch()

        layout.addLayout(btn_container)


class BoardCard(QFrame):
    def __init__(self, board_key, board_info, on_select):
        super().__init__()
        self.setObjectName("BoardCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(120)

        self.setStyleSheet("""
            QFrame#BoardCard {
                background-color: #161a23;
                border: 1px solid #232936;
                border-radius: 8px;
            }
            QFrame#BoardCard:hover {
                border-color: #3b82f6;
            }
            QFrame#BoardCard QLabel {
                background: transparent !important;
                background-color: transparent !important;
                border: none !important;
            }
            QLabel#BoardName {
                color: #ffffff;
                font-size: 16px;
                font-weight: bold;
            }
            QLabel#BoardSubtitle {
                color: #8a94a6;
                font-size: 12px;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(16)

        image_path = board_info.get("image_path")
        if image_path and os.path.exists(image_path):
            pixmap = QPixmap(image_path)
            if not pixmap.isNull():
                img_label = QLabel()
                img_label.setFixedSize(88, 88)
                img_label.setPixmap(
                    pixmap.scaled(88, 88, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                )
                img_label.setAlignment(Qt.AlignCenter)
                layout.addWidget(img_label, 0, Qt.AlignVCenter)

        text_box = QVBoxLayout()
        name = QLabel(board_info["display_name"])
        name.setObjectName("BoardName")
        sub = QLabel(board_info["subtitle"])
        sub.setObjectName("BoardSubtitle")
        sub.setWordWrap(True)
        text_box.addWidget(name)
        text_box.addWidget(sub)
        text_box.addStretch(1)

        open_btn = QPushButton("Open Test Suite  →")
        open_btn.setObjectName("OpenBoardBtn")
        open_btn.setCursor(Qt.PointingHandCursor)
        open_btn.setFixedWidth(170)
        
        # Intercept click to show popup before proceeding
        open_btn.clicked.connect(lambda: self.handle_select(board_key, board_info, on_select))

        layout.addLayout(text_box, 1)
        layout.addWidget(open_btn, 0, Qt.AlignVCenter)

    def handle_select(self, board_key, board_info, on_select):
        dialog = PeripheralWarningDialog(board_info, parent=self)
        if dialog.exec() == QDialog.Accepted:
            on_select(board_key)


class BoardSelectPage(QWidget):
    board_selected = Signal(str)

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(50, 40, 50, 40)
        layout.setSpacing(40)

        header = QLabel("Select an Evaluation Board")
        header.setObjectName("PageHeader")
        subheader = QLabel("Choose a board to open its peripheral test platform.")
        subheader.setObjectName("PageSubheader")
        layout.addWidget(header)
        layout.addWidget(subheader)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        container = QWidget()
        card_layout = QVBoxLayout(container)
        card_layout.setSpacing(20)
        for key, info in BOARDS.items():
            card_layout.addWidget(BoardCard(key, info, self.board_selected.emit))
        card_layout.addStretch(1)

        scroll.setWidget(container)
        layout.addWidget(scroll, 1)
