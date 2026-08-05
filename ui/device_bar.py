"""顶部设备选择栏：展示当前所有 USB / 无线设备，支持切换与刷新。"""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from core.models import Device
from core.state import AppState
from ui.components.theme_toggle_button import ThemeToggleButton
from ui.wireless_dialog import WirelessDialog
from workers.async_task import run_async


class DeviceBar(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.setObjectName("deviceBar")
        self.state = state
        self._tasks = []
        self._refreshing = False
        self._detecting = False
        self._change_pending = False
        self._applied_snapshot: tuple = ()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        layout.addWidget(QLabel("当前设备："))
        self.platform_badge = QLabel("")
        self.platform_badge.setObjectName("platformBadge")
        self.platform_badge.setFixedWidth(72)
        layout.addWidget(self.platform_badge)

        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(160)
        self.device_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.device_combo.currentIndexChanged.connect(self._on_combo_changed)
        layout.addWidget(self.device_combo, 1)

        self.status_label = QLabel("未连接任何设备")
        self.status_label.setObjectName("statusWarn")
        self.status_label.setMinimumWidth(80)
        layout.addWidget(self.status_label)

        self.refresh_btn = QPushButton("刷新设备")
        self.refresh_btn.setObjectName("secondary")
        self.refresh_btn.clicked.connect(self.refresh_devices)
        layout.addWidget(self.refresh_btn)

        self.wireless_btn = QPushButton("无线连接")
        self.wireless_btn.setObjectName("ghost")
        self.wireless_btn.clicked.connect(self._open_wireless_dialog)
        layout.addWidget(self.wireless_btn)

        self.theme_btn = ThemeToggleButton(self)
        layout.addWidget(self.theme_btn)

        self.timer = QTimer(self)
        self.timer.setInterval(4000)
        self.timer.timeout.connect(self._detect_devices)
        self.timer.start()

        self.state.devices_updated.connect(self._populate_combo)
        QTimer.singleShot(0, self.refresh_devices)

    @staticmethod
    def _snapshot(devices: list[Device]) -> tuple:
        return tuple((d.platform, d.serial, d.state, d.model, d.transport_id) for d in devices)

    def _detect_devices(self):
        """后台静默检测：只比对设备列表是否变化，不修改任何应用状态/UI（除了
        刷新按钮上的提示）。真正应用变化（会导致相册/日志等重新加载）必须
        由用户手动点击"刷新设备"触发，避免自动轮询引起界面反复闪烁刷新。"""
        if self._detecting or self._refreshing:
            return
        self._detecting = True

        def work():
            return self.state.registry.refresh_all()

        def on_ok(devices):
            self._detecting = False
            self._set_change_pending(self._snapshot(devices) != self._applied_snapshot)

        def on_err(_err):
            self._detecting = False

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)
        if len(self._tasks) > 20:
            self._tasks = self._tasks[-10:]

    def _set_change_pending(self, pending: bool):
        if pending == self._change_pending:
            return
        self._change_pending = pending
        if pending:
            self.refresh_btn.setText("刷新设备 •")
            self.refresh_btn.setToolTip("检测到设备变化，点击应用")
        else:
            self.refresh_btn.setText("刷新设备")
            self.refresh_btn.setToolTip("")

    def refresh_devices(self):
        """手动（或首次启动时）真正拉取并应用设备列表。"""
        if self._refreshing:
            return
        self._refreshing = True
        self._change_pending = False
        self.refresh_btn.setEnabled(False)
        self.refresh_btn.setText("刷新中…")
        self.refresh_btn.setToolTip("")

        def work():
            return self.state.registry.refresh_all()

        def on_ok(devices):
            self._refreshing = False
            self.refresh_btn.setEnabled(True)
            self.refresh_btn.setText("刷新设备")
            self._applied_snapshot = self._snapshot(devices)
            self.state.set_devices(devices)

        def on_err(err):
            self._refreshing = False
            self.refresh_btn.setEnabled(True)
            self.refresh_btn.setText("刷新设备")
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
            self.status_label.setText("未检测到设备")
            self.status_label.setToolTip("请检查 USB 连接或使用无线连接")
            self.status_label.setObjectName("statusWarn")
        else:
            dev = self.state.get_current_device()
            if dev and dev.state == "device":
                self.status_label.setText(f"已就绪 · {dev.conn_type_label}")
                self.status_label.setToolTip(dev.display_name)
                self.status_label.setObjectName("statusOk")
            elif dev:
                self.status_label.setText(dev.state_label)
                self.status_label.setToolTip(dev.display_name)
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
                self.status_label.setText(f"已就绪 · {dev.conn_type_label}")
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
