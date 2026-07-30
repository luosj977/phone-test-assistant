"""顶部设备选择栏：展示当前所有 USB / 无线设备，支持切换与刷新。"""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QWidget

from core.models import Device
from core.state import AppState
from ui.wireless_dialog import WirelessDialog
from workers.async_task import run_async


class DeviceBar(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self._tasks = []
        self._refreshing = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(QLabel("当前设备："))
        self.platform_badge = QLabel("")
        self.platform_badge.setObjectName("platformBadge")
        self.platform_badge.setFixedWidth(72)
        layout.addWidget(self.platform_badge)
        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(420)
        self.device_combo.currentIndexChanged.connect(self._on_combo_changed)
        layout.addWidget(self.device_combo, 1)

        self.status_label = QLabel("未连接任何设备")
        self.status_label.setObjectName("statusWarn")
        layout.addWidget(self.status_label)

        refresh_btn = QPushButton("刷新设备")
        refresh_btn.setObjectName("secondary")
        refresh_btn.clicked.connect(self.refresh_devices)
        layout.addWidget(refresh_btn)

        self.wireless_btn = QPushButton("无线连接管理")
        self.wireless_btn.clicked.connect(self._open_wireless_dialog)
        layout.addWidget(self.wireless_btn)

        self.timer = QTimer(self)
        self.timer.setInterval(4000)
        self.timer.timeout.connect(self.refresh_devices)
        self.timer.start()

        self.state.devices_updated.connect(self._populate_combo)

        self.refresh_devices()

    def refresh_devices(self):
        if self._refreshing:
            return
        self._refreshing = True

        def work():
            return self.state.registry.refresh_all()

        def on_ok(devices):
            self._refreshing = False
            self.state.set_devices(devices)

        def on_err(err):
            self._refreshing = False
            self.status_label.setText(f"设备刷新失败：{err}")
            self.status_label.setObjectName("statusErr")
            self._restyle()

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)
        if len(self._tasks) > 20:
            self._tasks = self._tasks[-10:]

    def _populate_combo(self, devices: list[Device]):
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        for d in devices:
            self.device_combo.addItem(d.display_name, d.device_key)
        current = self.state.get_current_device()
        if current:
            idx = self.device_combo.findData(current.device_key)
            if idx >= 0:
                self.device_combo.setCurrentIndex(idx)
        self.device_combo.blockSignals(False)

        self.wireless_btn.setEnabled(not self.state.is_ios())
        self._update_platform_badge()

        if not devices:
            self.status_label.setText("未检测到设备，请检查 USB 连接或使用无线连接")
            self.status_label.setObjectName("statusWarn")
        else:
            dev = self.state.get_current_device()
            if dev and dev.state == "device":
                self.status_label.setText(f"已就绪 ({dev.platform_label} · {dev.conn_type_label})")
                self.status_label.setObjectName("statusOk")
            elif dev:
                self.status_label.setText(dev.state_label)
                self.status_label.setObjectName("statusWarn")
        self._restyle()

    def _restyle(self):
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _on_combo_changed(self, index: int):
        device_key = self.device_combo.itemData(index)
        if not device_key:
            return
        platform, serial = device_key.split(":", 1)
        self.state.set_current_device(serial, platform)
        dev = self.state.get_current_device()
        self.wireless_btn.setEnabled(not self.state.is_ios())
        self._update_platform_badge()
        if dev:
            if dev.state == "device":
                self.status_label.setText(f"已就绪 ({dev.platform_label} · {dev.conn_type_label})")
                self.status_label.setObjectName("statusOk")
            else:
                self.status_label.setText(dev.state_label)
                self.status_label.setObjectName("statusWarn")
            self._restyle()

    def _update_platform_badge(self):
        dev = self.state.get_current_device()
        if not dev:
            self.platform_badge.setText("")
            self.platform_badge.setProperty("platform", "")
        elif dev.platform == "ios":
            self.platform_badge.setText("iOS")
            self.platform_badge.setProperty("platform", "ios")
        else:
            self.platform_badge.setText("Android")
            self.platform_badge.setProperty("platform", "android")
        self.platform_badge.style().unpolish(self.platform_badge)
        self.platform_badge.style().polish(self.platform_badge)

    def _open_wireless_dialog(self):
        dlg = WirelessDialog(self.state, self)
        dlg.exec()
        self.refresh_devices()
