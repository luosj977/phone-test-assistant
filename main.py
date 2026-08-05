"""ADB 无线调试助手 - 程序入口。"""
import sys

from PySide6.QtWidgets import QApplication

from core.config import Config
from ui.main_window import MainWindow
from ui.theme import get_theme_manager


def main():
    app = QApplication(sys.argv)
    # 先读取并应用上次保存的主题，避免窗口先以默认浅色渲染再切换
    config = Config()
    theme = get_theme_manager()
    theme.bind_config(config)
    theme.apply()

    window = MainWindow()
    theme.bind_config(window.state.config)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
