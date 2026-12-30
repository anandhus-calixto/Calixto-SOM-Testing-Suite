"""
styles.py
App-wide dark, professional stylesheet applied once at QApplication level.
"""

DARK_QSS = """
QWidget {
    background-color: #12161c;
    color: #d7dde5;
    font-family: 'Segoe UI', 'Cantarell', sans-serif;
    font-size: 13px;
}
QMainWindow {
    background-color: #0d1015;
}
#TitleBar {
    background-color: #171c24;
    border-bottom: 2px solid #2a90ff;
}
#TitleLabel {
    color: #ffffff;
    font-size: 19px;
    font-weight: 600;
    letter-spacing: 0.5px;
}
#SubtitleLabel {
    color: #6e7a8a;
    font-size: 11px;
}
QGroupBox {
    border: 1px solid #232a35;
    border-radius: 8px;
    margin-top: 14px;
    padding: 10px;
    font-weight: 600;
    color: #9fb3c8;
}
QCheckBox {
    spacing: 6px;
}
QCheckBox::indicator {
    width: 14px;
    height: 14px;
    border: 1px solid #4a5a70;
    border-radius: 3px;
    background-color: #10151c;
}
QCheckBox::indicator:hover {
    border: 1px solid #2a90ff;
}
QCheckBox::indicator:checked {
    background-color: #10151c;
    border: 1px solid #3ddc6e;
    image: url(@CHECK_ICON@);
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #6e7a8a;
    font-size: 11px;
    text-transform: uppercase;
}
QPushButton {
    background-color: #1c2531;
    border: 1px solid #2c3849;
    border-radius: 6px;
    padding: 8px 14px;
    color: #d7dde5;
}
QPushButton:hover {
    background-color: #23303f;
    border: 1px solid #2a90ff;
}
QPushButton:pressed {
    background-color: #16202c;
}
QPushButton:disabled {
    color: #4b5563;
    background-color: #171b21;
    border: 1px solid #232a35;
}
QPushButton#ConnectBtn {
    background-color: #1b3a2c;
    border: 1px solid #2fae66;
    color: #7fe3a6;
    font-weight: 600;
}
QPushButton#ConnectBtn:hover {
    background-color: #204a36;
}
QPushButton#ConnectBtn[connected="true"] {
    background-color: #3a1b1b;
    border: 1px solid #ae2f2f;
    color: #e37f7f;
}
QComboBox, QLineEdit {
    background-color: #171c24;
    border: 1px solid #2c3849;
    border-radius: 6px;
    padding: 6px 8px;
    color: #d7dde5;
}
QComboBox:focus, QLineEdit:focus {
    border: 1px solid #2a90ff;
}
QTextEdit#Terminal {
    background-color: #0a0d11;
    border: 1px solid #232a35;
    border-radius: 8px;
    color: #baf5c8;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 12px;
    padding: 8px;
}
QLabel#StatusPill {
    border-radius: 8px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
}

/* ---- Board select page ---- */
QLabel#PageHeader {
    font-size: 22px;
    font-weight: 700;
    color: #ffffff;
}
QLabel#PageSubheader {
    font-size: 12px;
    color: #6e7a8a;
}
QFrame#BoardCard {
    background-color: #171c24;
    border: 1px solid #232a35;
    border-radius: 10px;
}
QFrame#BoardCard:hover {
    border: 1px solid #2a90ff;
    background-color: #1a212c;
}
QLabel#BoardName {
    font-size: 16px;
    font-weight: 700;
    color: #ffffff;
}
QLabel#BoardSubtitle {
    font-size: 11px;
    color: #6e7a8a;
}
QPushButton#CancelTestsBtn {
    background-color: #3a1b1b;
    border: 1px solid #ae2f2f;
    color: #e37f7f;
    font-weight: 600;
}
QPushButton#CancelTestsBtn:hover {
    background-color: #4a2222;
}
QPushButton#CancelTestsBtn:disabled {
    color: #4b5563;
    background-color: #171b21;
    border: 1px solid #232a35;
}
QPushButton#OpenBoardBtn {
    background-color: #16202c;
    border: 1px solid #2a90ff;
    color: #7fb8ff;
    font-weight: 600;
}
QPushButton#OpenBoardBtn:hover {
    background-color: #1c3352;
}
"""

# Green tick image for checked QCheckBoxes. Qt style sheets need an
# absolute path with forward slashes (also on Windows / in the exe).
import os as _os
_CHECK_ICON = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "assets", "check_green.png")
DARK_QSS = DARK_QSS.replace("@CHECK_ICON@", _CHECK_ICON.replace("\\", "/"))
