"""
app_window.py
Top-level window: hosts a QStackedWidget that switches between the splash screen,
the board selection screen, and the test platform for whichever board was picked.
"""

import os

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMainWindow, QStackedWidget

from app.board_select import BoardSelectPage
from Boards.registry import BOARDS
from app.main_window import TestPage, APP_NAME, APP_VERSION
from app.splash_screen import SplashScreen


class AppWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setWindowIcon(QIcon(os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "assets", "calixto.ico")))
        # Opens the application in full window mode
        self.showMaximized()
        #self.resize(1180, 720)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        # 1. Instantiate the splash screen and add it to the stack (Index 0)
        self.splash_page = SplashScreen()
        self.stack.addWidget(self.splash_page)

        # 2. Instantiate board selection page and add it to the stack (Index 1)
        self.select_page = BoardSelectPage()
        self.select_page.board_selected.connect(self.open_board)
        self.stack.addWidget(self.select_page)

        self._test_pages = {}

        # 3. Start at splash screen
        self.stack.setCurrentWidget(self.splash_page)

        # 4. Switch to board select screen after 2000ms (2 seconds)
        QTimer.singleShot(2000, self.show_board_select)

    def open_board(self, board_key):
        if board_key not in self._test_pages:
            info = BOARDS[board_key]
            page = TestPage(
                board_key=board_key,
                board_info=info,  # Pass the complete dictionary
                on_back=self.show_board_select,
            )
            self._test_pages[board_key] = page
            self.stack.addWidget(page)
        self.stack.setCurrentWidget(self._test_pages[board_key])

    def show_board_select(self):
        self.stack.setCurrentWidget(self.select_page)