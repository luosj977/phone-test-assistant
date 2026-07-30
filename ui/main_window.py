"""应用主窗口：顶部设备栏 + 功能标签页。"""
from __future__ import annotations

from PySide6.QtWidgets import QMainWindow, QTabWidget, QVBoxLayout, QWidget

from core.state import AppState
from ui.device_bar import DeviceBar
from ui.log_tab import LogTab
from ui.media_tab import MediaTab
from ui.settings_tab import SettingsTab


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("手机测试助手")
        self.resize(1080, 760)

        self.state = AppState()

        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        self.device_bar = DeviceBar(self.state, self)
        layout.addWidget(self.device_bar)

        self.tabs = QTabWidget()
        self.media_tab = MediaTab(self.state)
        self.log_tab = LogTab(self.state)
        self.settings_tab = SettingsTab(self.state)
        self.tabs.addTab(self.media_tab, "截图 / 录屏")
        self.tabs.addTab(self.log_tab, "应用日志")
        self.tabs.addTab(self.settings_tab, "设置")
        layout.addWidget(self.tabs, 1)

    def refresh_devices(self):
        self.device_bar.refresh_devices()
