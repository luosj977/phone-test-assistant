"""日志标签页：共享包名选择 + 实时日志 / App 沙盒日志文件。"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.state import AppState
from ui.live_log_panel import LiveLogPanel
from ui.phone_log_panel import PhoneLogPanel
from workers.async_task import run_async

JACKERY_IOS_BUNDLE = "com.hb.jackery"


class LogTab(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self._tasks = []
        self._build_ui()
        self.state.current_device_changed.connect(self._on_device_changed)

    def _build_ui(self):
        layout = QVBoxLayout(self)

        self.pkg_row = QHBoxLayout()
        self.pkg_label = QLabel("应用包名：")
        self.pkg_row.addWidget(self.pkg_label)
        self.pkg_combo = QComboBox()
        self.pkg_combo.setEditable(True)
        self.pkg_combo.setMinimumWidth(280)
        self.pkg_combo.currentTextChanged.connect(self._on_package_changed)
        self.pkg_row.addWidget(self.pkg_combo, 1)
        self.third_party_check = QCheckBox("仅第三方应用")
        self.third_party_check.setChecked(self.state.config.get("third_party_only", True))
        self.third_party_check.stateChanged.connect(self._on_third_party_toggled)
        self.pkg_row.addWidget(self.third_party_check)
        self.refresh_pkg_btn = QPushButton("刷新应用列表")
        self.refresh_pkg_btn.setObjectName("secondary")
        self.refresh_pkg_btn.clicked.connect(self._refresh_packages)
        self.pkg_row.addWidget(self.refresh_pkg_btn)
        layout.addLayout(self.pkg_row)

        self.tabs = QTabWidget()
        self.live_panel = LiveLogPanel(self.state, self.get_package, self)
        self.phone_panel = PhoneLogPanel(self.state, self.get_package, self)
        self.tabs.addTab(self.live_panel, "实时日志")
        self.phone_tab_index = self.tabs.addTab(self.phone_panel, "手机日志文件")
        layout.addWidget(self.tabs, 1)

        self._restore_package()
        self._on_device_changed(None)

    def get_package(self) -> str:
        return self.pkg_combo.currentText().strip()

    def _restore_package(self):
        key = self.state.package_config_key()
        saved = self.state.config.get(key, "")
        if saved:
            self.pkg_combo.setEditText(saved)
        elif self.state.is_ios() and not self.pkg_combo.currentText().strip():
            self.pkg_combo.setEditText(JACKERY_IOS_BUNDLE)

    def _on_device_changed(self, _serial):
        ios = self.state.is_ios()
        self.pkg_label.setText("Bundle ID：" if ios else "应用包名：")
        self.third_party_check.setVisible(not ios)
        self.refresh_pkg_btn.setVisible(not ios)
        self.tabs.setTabText(self.phone_tab_index, "App 沙盒日志" if ios else "手机日志文件")
        self.tabs.setTabVisible(self.phone_tab_index, True)
        self._restore_package()
        if ios:
            self.phone_panel._on_device_changed(None)
        else:
            self._refresh_packages()

    def _on_package_changed(self, text: str):
        text = text.strip()
        if text:
            from core.config import normalize_ios_bundle_id
            if self.state.is_ios():
                text = normalize_ios_bundle_id(text)
            self.state.config.set(self.state.package_config_key(), text)
        self.live_panel.on_package_changed()
        self.phone_panel.on_package_changed()

    def _on_third_party_toggled(self, _state):
        self.state.config.set("third_party_only", self.third_party_check.isChecked())
        self._refresh_packages()

    def _refresh_packages(self):
        if not self.state.is_current_ready() or self.state.is_ios():
            return
        dev = self.state.get_current_device()
        only3rd = self.third_party_check.isChecked()
        self.pkg_combo.setEnabled(False)
        backend = self.state.get_backend()
        task = run_async(
            backend.list_packages,
            on_success=self._on_packages_loaded,
            on_error=lambda _err: self.pkg_combo.setEnabled(True),
            args=(dev.serial, only3rd),
        )
        self._tasks.append(task)

    def _on_packages_loaded(self, pkgs):
        current = self.pkg_combo.currentText()
        self.pkg_combo.clear()
        for p in pkgs:
            self.pkg_combo.addItem(p.package_name)
        if current:
            idx = self.pkg_combo.findText(current)
            if idx >= 0:
                self.pkg_combo.setCurrentIndex(idx)
            else:
                self.pkg_combo.setEditText(current)
        self.pkg_combo.setEnabled(True)
