"""ADB 无线调试助手 - 程序入口。"""
import sys

from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow
from ui.styles import APP_QSS


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(APP_QSS)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
