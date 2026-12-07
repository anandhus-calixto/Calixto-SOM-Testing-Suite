import sys
from PySide6.QtWidgets import QApplication
from app.app_window import AppWindow
from app.styles import DARK_QSS


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(DARK_QSS)
    window = AppWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
