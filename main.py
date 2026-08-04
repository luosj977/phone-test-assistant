"""ADB 无线调试助手 - 程序入口。"""
import sys

from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow
from ui.theme import get_theme_manager


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    theme = get_theme_manager()
    theme.bind_config(window.state.config)
    theme.apply()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
