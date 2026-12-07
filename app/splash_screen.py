# splash_screen.py
import os
from app.version import APP_VERSION
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QProgressBar

class SplashScreen(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        # Build absolute paths to the assets folder
        base_dir = os.path.dirname(os.path.abspath(__file__))
        assets_dir = os.path.join(base_dir, "assets")
        
        bg_path = os.path.join(assets_dir, "background.png").replace("\\", "/")
        logo_path = os.path.join(assets_dir, "calixto_systems_logo_splash.png")

        # 1. Set Background Image via Qt Stylesheet
        self.setStyleSheet(f"""
            SplashScreen {{
                border-image: url("{bg_path}") 0 0 0 0 stretch stretch;
            }}
        """)

        # Main Layout
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(20)

        # 2. Add Center PNG Logo from Assets
        self.logo_label = QLabel()
        logo_pixmap = QPixmap(logo_path)
        
        if not logo_pixmap.isNull():
            scaled_logo = logo_pixmap.scaledToWidth(200, Qt.SmoothTransformation)
            self.logo_label.setPixmap(scaled_logo)
        else:
            self.logo_label.setText("[ Logo Not Found ]")
            self.logo_label.setStyleSheet("color: #e35b5b; font-weight: bold; background: transparent;")
            
        self.logo_label.setAlignment(Qt.AlignCenter)

        # 3. Text Labels
        title = QLabel("CALIXTO SYSTEMS EMBEDDED TESTING SUITE")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #ffffff; background: transparent;")
        
        subtitle = QLabel(f"Version {APP_VERSION}  ·  Initializing system drivers & scanning ports...")
        subtitle.setStyleSheet("font-size: 13px; color: #cbd5e0; background: transparent;")

        # 4. Animated Progress Bar
        progress = QProgressBar()
        progress.setFixedWidth(280)
        progress.setFixedHeight(6)
        progress.setTextVisible(False)
        progress.setRange(0, 0)
        progress.setStyleSheet("""
            QProgressBar {
                background-color: rgba(27, 34, 44, 0.8);
                border: 1px solid #4a5568;
                border-radius: 3px;
            }
            QProgressBar::chunk {
                background-color: #3182ce;
                border-radius: 3px;
            }
        """)

        # Assemble Widgets
        layout.addWidget(self.logo_label, 0, Qt.AlignCenter)
        layout.addWidget(title, 0, Qt.AlignCenter)
        layout.addWidget(subtitle, 0, Qt.AlignCenter)
        layout.addSpacing(10)
        layout.addWidget(progress, 0, Qt.AlignCenter)