"""日志标签页：App Profile + 实时日志 / 沙盒或手机日志文件。"""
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

from core.app_profiles import AppProfile
from core.config import normalize_ios_bundle_id
from core.state import AppState
from ui.live_log_panel import LiveLogPanel
from ui.phone_log_panel import PhoneLogPanel
from workers.async_task import run_async


class LogTab(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self._tasks = []
        self._applying_profile = False
        self._build_ui()
        self.state.current_device_changed.connect(self._on_device_changed)

    def _build_ui(self):
        layout = QVBoxLayout(self)

        profile_row = QHBoxLayout()
        profile_row.addWidget(QLabel("测试 App："))
        self.profile_combo = QComboBox()
        self.profile_combo.setMinimumWidth(160)
        self.profile_combo.currentTextChanged.connect(self._on_profile_changed)
        profile_row.addWidget(self.profile_combo)
        profile_row.addStretch(1)
        layout.addLayout(profile_row)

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
        self.live_panel = LiveLogPanel(
            self.state, self.get_package, self.get_profile, self
        )
        self.phone_panel = PhoneLogPanel(
            self.state, self.get_package, self.get_profile, self
        )
        self.tabs.addTab(self.live_panel, "实时日志")
        self.phone_tab_index = self.tabs.addTab(self.phone_panel, "手机日志文件")
        layout.addWidget(self.tabs, 1)

        self._reload_profiles()
        self._on_device_changed(None)

    def get_package(self) -> str:
        return self.pkg_combo.currentText().strip()

    def get_profile(self) -> AppProfile | None:
        name = self.profile_combo.currentText().strip()
        if not name:
            return self.state.config.get_selected_profile()
        from core.app_profiles import find_profile

        return find_profile(self.state.config.get_profiles(), name)

    def _reload_profiles(self):
        profiles = self.state.config.get_profiles()
        current = self.state.config.get("last_selected_profile", "")
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for p in profiles:
            self.profile_combo.addItem(p.name)
        if current:
            idx = self.profile_combo.findText(current)
            if idx >= 0:
                self.profile_combo.setCurrentIndex(idx)
        self.profile_combo.blockSignals(False)
        if self.profile_combo.count() and self.profile_combo.currentIndex() < 0:
            self.profile_combo.setCurrentIndex(0)

    def _apply_profile(self, profile: AppProfile | None):
        if not profile:
            return
        self._applying_profile = True
        pkg = profile.package_for_platform("ios" if self.state.is_ios() else "android")
        if pkg:
            self.pkg_combo.setEditText(pkg)
        extra = profile.extra_log_paths_for_platform(
            "ios" if self.state.is_ios() else "android"
        )
        self.phone_panel.set_extra_paths(extra)
        self._applying_profile = False

    def _on_profile_changed(self, name: str):
        if not name:
            return
        self.state.config.set("last_selected_profile", name)
        self._apply_profile(self.get_profile())

    def _restore_package(self):
        key = self.state.package_config_key()
        saved = self.state.config.get(key, "")
        profile = self.get_profile()
        if saved:
            self.pkg_combo.setEditText(saved)
        elif profile:
            pkg = profile.package_for_platform("ios" if self.state.is_ios() else "android")
            if pkg:
                self.pkg_combo.setEditText(pkg)
        if profile:
            self.phone_panel.set_extra_paths(
                profile.extra_log_paths_for_platform(
                    "ios" if self.state.is_ios() else "android"
                )
            )

    def _on_device_changed(self, _serial):
        ios = self.state.is_ios()
        self.pkg_label.setText("Bundle ID：" if ios else "应用包名：")
        self.third_party_check.setVisible(not ios)
        self.refresh_pkg_btn.setVisible(not ios)
        self.tabs.setTabText(self.phone_tab_index, "App 沙盒日志" if ios else "手机日志文件")
        self.tabs.setTabVisible(self.phone_tab_index, True)
        self._restore_package()
        self.live_panel.on_platform_save_dir()
        if ios:
            self.phone_panel._on_device_changed(None)
        else:
            self._refresh_packages()

    def _on_package_changed(self, text: str):
        if self._applying_profile:
            return
        text = text.strip()
        if text:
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

    def refresh_profiles_from_settings(self):
        self._reload_profiles()
        self._apply_profile(self.get_profile())
