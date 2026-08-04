"""设置标签页：配置 adb、iOS 环境、App Profile、默认保存目录等。"""
from __future__ import annotations

import os

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.config import autodetect_adb, read_app_version
from core.ios_manager import check_ios_wireless_tunnel_hint, ios_dependency_hint
from core.media_shortcuts import role_display_name
from core.state import AppState
from ui.ios_pairing_wizard import open_ios_pairing_wizard
from ui.media_shortcut_edit_dialog import MediaShortcutEditDialog
from ui.profile_edit_dialog import ProfileEditDialog
from workers.async_task import run_async


class SettingsTab(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self._tasks = []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        adb_box = QGroupBox("Android / ADB 配置")
        adb_form = QFormLayout(adb_box)
        row = QHBoxLayout()
        self.adb_path_edit = QLineEdit(self.state.registry.adb.adb.adb_path)
        row.addWidget(self.adb_path_edit, 1)
        browse_btn = QPushButton("浏览...")
        browse_btn.setObjectName("secondary")
        browse_btn.clicked.connect(self._browse_adb)
        row.addWidget(browse_btn)
        autodetect_btn = QPushButton("自动检测")
        autodetect_btn.setObjectName("secondary")
        autodetect_btn.clicked.connect(self._autodetect)
        row.addWidget(autodetect_btn)
        adb_form.addRow("adb.exe 路径：", row)

        test_row = QHBoxLayout()
        test_btn = QPushButton("测试 / 保存")
        test_btn.clicked.connect(self._test_and_save)
        test_row.addWidget(test_btn)
        self.adb_status_label = QLabel("")
        test_row.addWidget(self.adb_status_label, 1)
        adb_form.addRow("", test_row)
        layout.addWidget(adb_box)

        ios_box = QGroupBox("iOS 配置")
        ios_form = QFormLayout(ios_box)
        ios_test_row = QHBoxLayout()
        ios_test_btn = QPushButton("检测 iOS 环境")
        ios_test_btn.clicked.connect(self._test_ios)
        ios_test_row.addWidget(ios_test_btn)
        wizard_btn = QPushButton("配对引导向导")
        wizard_btn.setObjectName("secondary")
        wizard_btn.clicked.connect(self._open_pairing_wizard)
        ios_test_row.addWidget(wizard_btn)
        self.ios_status_label = QLabel(ios_dependency_hint())
        self.ios_status_label.setWordWrap(True)
        ios_test_row.addWidget(self.ios_status_label, 1)
        ios_form.addRow("", ios_test_row)
        wireless_hint = QLabel(check_ios_wireless_tunnel_hint())
        wireless_hint.setObjectName("hint")
        wireless_hint.setWordWrap(True)
        ios_form.addRow("无线（实验）：", wireless_hint)
        layout.addWidget(ios_box)

        profile_box = QGroupBox("测试 App Profile")
        profile_layout = QVBoxLayout(profile_box)
        self.profile_list = QListWidget()
        self.profile_list.setMaximumHeight(120)
        profile_layout.addWidget(self.profile_list)
        profile_btn_row = QHBoxLayout()
        add_btn = QPushButton("新增")
        add_btn.clicked.connect(self._add_profile)
        edit_btn = QPushButton("编辑")
        edit_btn.setObjectName("secondary")
        edit_btn.clicked.connect(self._edit_profile)
        del_btn = QPushButton("删除")
        del_btn.setObjectName("danger")
        del_btn.clicked.connect(self._delete_profile)
        profile_btn_row.addWidget(add_btn)
        profile_btn_row.addWidget(edit_btn)
        profile_btn_row.addWidget(del_btn)
        profile_btn_row.addStretch(1)
        profile_layout.addLayout(profile_btn_row)
        layout.addWidget(profile_box)
        self._reload_profile_list()

        media_box = QGroupBox("媒体快捷目录")
        media_layout = QVBoxLayout(media_box)
        media_hint = QLabel(
            "控制「截图 / 录屏」页的快捷位置按钮；用途设为「截图」或「录屏」的目录会用于一键提取。"
        )
        media_hint.setObjectName("hint")
        media_hint.setWordWrap(True)
        media_layout.addWidget(media_hint)
        platform_row = QHBoxLayout()
        platform_row.addWidget(QLabel("平台："))
        self.media_platform_combo = QComboBox()
        self.media_platform_combo.addItem("Android", "android")
        self.media_platform_combo.addItem("iOS", "ios")
        self.media_platform_combo.currentIndexChanged.connect(self._reload_media_shortcut_list)
        platform_row.addWidget(self.media_platform_combo)
        platform_row.addStretch(1)
        media_layout.addLayout(platform_row)
        self.media_shortcut_list = QListWidget()
        self.media_shortcut_list.setMaximumHeight(140)
        media_layout.addWidget(self.media_shortcut_list)
        media_btn_row = QHBoxLayout()
        media_add_btn = QPushButton("新增")
        media_add_btn.clicked.connect(self._add_media_shortcut)
        media_edit_btn = QPushButton("编辑")
        media_edit_btn.setObjectName("secondary")
        media_edit_btn.clicked.connect(self._edit_media_shortcut)
        media_del_btn = QPushButton("删除")
        media_del_btn.setObjectName("danger")
        media_del_btn.clicked.connect(self._delete_media_shortcut)
        media_reset_btn = QPushButton("恢复默认")
        media_reset_btn.setObjectName("secondary")
        media_reset_btn.clicked.connect(self._reset_media_shortcuts)
        media_btn_row.addWidget(media_add_btn)
        media_btn_row.addWidget(media_edit_btn)
        media_btn_row.addWidget(media_del_btn)
        media_btn_row.addWidget(media_reset_btn)
        media_btn_row.addStretch(1)
        media_layout.addLayout(media_btn_row)
        layout.addWidget(media_box)
        self._reload_media_shortcut_list()

        save_box = QGroupBox("默认保存目录")
        save_form = QFormLayout(save_box)
        save_row = QHBoxLayout()
        self.save_dir_edit = QLineEdit(self.state.config.get("save_dir", ""))
        save_row.addWidget(self.save_dir_edit, 1)
        save_browse_btn = QPushButton("浏览...")
        save_browse_btn.setObjectName("secondary")
        save_browse_btn.clicked.connect(self._browse_save_dir)
        save_row.addWidget(save_browse_btn)
        save_apply_btn = QPushButton("保存")
        save_apply_btn.clicked.connect(self._save_default_dir)
        save_row.addWidget(save_apply_btn)
        save_form.addRow("通用目录：", save_row)

        self.recent_limit_spin = QSpinBox()
        self.recent_limit_spin.setRange(1, 100)
        self.recent_limit_spin.setValue(int(self.state.config.get("recent_media_limit", 10) or 10))
        apply_limit_btn = QPushButton("保存")
        apply_limit_btn.setObjectName("secondary")
        apply_limit_btn.clicked.connect(self._save_recent_limit)
        limit_row = QHBoxLayout()
        limit_row.addWidget(self.recent_limit_spin)
        limit_row.addWidget(apply_limit_btn)
        limit_row.addStretch(1)
        save_form.addRow("一键提取最新文件数量：", limit_row)

        self.log_duration_spin = QSpinBox()
        self.log_duration_spin.setRange(1, 720)
        self.log_duration_spin.setSuffix(" 分钟")
        self.log_duration_spin.setValue(
            max(1, int(self.state.config.get("log_max_duration_sec", 1800)) // 60)
        )
        self.log_size_spin = QSpinBox()
        self.log_size_spin.setRange(1, 500)
        self.log_size_spin.setSuffix(" MB")
        self.log_size_spin.setValue(int(self.state.config.get("log_max_file_mb", 50) or 50))
        log_limit_btn = QPushButton("保存")
        log_limit_btn.setObjectName("secondary")
        log_limit_btn.clicked.connect(self._save_log_limits)
        log_row = QHBoxLayout()
        log_row.addWidget(QLabel("最长"))
        log_row.addWidget(self.log_duration_spin)
        log_row.addWidget(QLabel("文件"))
        log_row.addWidget(self.log_size_spin)
        log_row.addWidget(log_limit_btn)
        log_row.addStretch(1)
        save_form.addRow("实时日志默认上限：", log_row)
        layout.addWidget(save_box)

        about_box = QGroupBox("关于 / 使用说明")
        about_layout = QVBoxLayout(about_box)
        version = read_app_version()
        about_text = QLabel(
            f"手机测试助手 v{version}\n\n"
            "面向 IoT 项目 App 功能测试，支持 Android 与 iOS 手机：\n"
            "1. 『截图 / 录屏』：浏览或一键提取最新截图、录屏到电脑。\n"
            "2. 『应用日志』：Android logcat；iOS 默认 App 沙盒日志，可切换 syslog。\n"
            "3. Android 无线连接请在顶部『无线连接管理』中配置。\n\n"
            "exe 下载：GitHub Releases\n"
            "https://github.com/luosj977/phone-test-assistant/releases"
        )
        about_text.setWordWrap(True)
        about_layout.addWidget(about_text)
        layout.addWidget(about_box)

        layout.addStretch(1)

    def _reload_profile_list(self):
        self.profile_list.clear()
        for p in self.state.config.get_profiles():
            self.profile_list.addItem(
                f"{p.name}  ·  Android: {p.android_package or '-'}  ·  iOS: {p.ios_bundle_id or '-'}"
            )

    def _notify_log_tab(self):
        win = self.window()
        if win and hasattr(win, "log_tab"):
            win.log_tab.refresh_profiles_from_settings()

    def _notify_media_tab(self):
        win = self.window()
        if win and hasattr(win, "media_tab"):
            win.media_tab.refresh_shortcuts_from_settings()

    def _current_media_platform(self) -> str:
        return self.media_platform_combo.currentData() or "android"

    def _reload_media_shortcut_list(self):
        platform = self._current_media_platform()
        items = self.state.config.get_media_shortcuts(platform)
        self.media_shortcut_list.clear()
        for item in items:
            role_text = role_display_name(item.get("role", ""))
            self.media_shortcut_list.addItem(
                f"{item['label']}  ·  {item['path']}  ·  {role_text}"
            )

    def _add_media_shortcut(self):
        dlg = MediaShortcutEditDialog(parent=self)
        if not dlg.exec():
            return
        item = dlg.get_item()
        if not item:
            QMessageBox.warning(self, "提示", "请填写显示名称与手机目录。")
            return
        platform = self._current_media_platform()
        items = self.state.config.get_media_shortcuts(platform)
        items.append(item)
        self.state.config.set_media_shortcuts(platform, items)
        self._reload_media_shortcut_list()
        self._notify_media_tab()

    def _edit_media_shortcut(self):
        idx = self.media_shortcut_list.currentRow()
        platform = self._current_media_platform()
        items = self.state.config.get_media_shortcuts(platform)
        if idx < 0 or idx >= len(items):
            QMessageBox.information(self, "提示", "请先选择一条快捷目录。")
            return
        dlg = MediaShortcutEditDialog(items[idx], parent=self)
        if not dlg.exec():
            return
        item = dlg.get_item()
        if not item:
            QMessageBox.warning(self, "提示", "请填写显示名称与手机目录。")
            return
        items[idx] = item
        self.state.config.set_media_shortcuts(platform, items)
        self._reload_media_shortcut_list()
        self._notify_media_tab()

    def _delete_media_shortcut(self):
        idx = self.media_shortcut_list.currentRow()
        platform = self._current_media_platform()
        items = self.state.config.get_media_shortcuts(platform)
        if idx < 0 or idx >= len(items):
            return
        if len(items) <= 1:
            QMessageBox.warning(self, "提示", "至少保留一条快捷目录。")
            return
        name = items[idx]["label"]
        if QMessageBox.question(self, "确认", f"删除快捷目录「{name}」？") != QMessageBox.Yes:
            return
        items.pop(idx)
        self.state.config.set_media_shortcuts(platform, items)
        self._reload_media_shortcut_list()
        self._notify_media_tab()

    def _reset_media_shortcuts(self):
        platform = self._current_media_platform()
        label = "iOS" if platform == "ios" else "Android"
        if (
            QMessageBox.question(self, "确认", f"将 {label} 媒体快捷目录恢复为默认？")
            != QMessageBox.Yes
        ):
            return
        self.state.config.reset_media_shortcuts(platform)
        self._reload_media_shortcut_list()
        self._notify_media_tab()

    def _add_profile(self):
        dlg = ProfileEditDialog(parent=self)
        if dlg.exec():
            profiles = self.state.config.get_profiles()
            profiles.append(dlg.get_profile())
            self.state.config.set_profiles(profiles)
            self._reload_profile_list()
            self._notify_log_tab()

    def _edit_profile(self):
        idx = self.profile_list.currentRow()
        profiles = self.state.config.get_profiles()
        if idx < 0 or idx >= len(profiles):
            QMessageBox.information(self, "提示", "请先选择一个 Profile。")
            return
        dlg = ProfileEditDialog(profiles[idx], parent=self)
        if dlg.exec():
            profiles[idx] = dlg.get_profile()
            self.state.config.set_profiles(profiles)
            self._reload_profile_list()
            self._notify_log_tab()

    def _delete_profile(self):
        idx = self.profile_list.currentRow()
        profiles = self.state.config.get_profiles()
        if idx < 0 or idx >= len(profiles):
            return
        if len(profiles) <= 1:
            QMessageBox.warning(self, "提示", "至少保留一个 Profile。")
            return
        name = profiles[idx].name
        if QMessageBox.question(self, "确认", f"删除 Profile「{name}」？") != QMessageBox.Yes:
            return
        profiles.pop(idx)
        self.state.config.set_profiles(profiles)
        self._reload_profile_list()
        self._notify_log_tab()

    def _open_pairing_wizard(self):
        serial = self.state.current_serial if self.state.is_ios() else ""
        open_ios_pairing_wizard(self.state, serial, self)

    def _browse_adb(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择 adb.exe", "", "adb.exe (adb.exe);;所有文件 (*.*)")
        if path:
            self.adb_path_edit.setText(path)

    def _autodetect(self):
        found = autodetect_adb()
        if found:
            self.adb_path_edit.setText(found)
        else:
            QMessageBox.information(self, "自动检测", "未能自动找到 adb.exe，请手动浏览选择或安装 Platform-Tools。")

    def _test_and_save(self):
        path = self.adb_path_edit.text().strip() or "adb"

        def work():
            from core.adb_backend import AdbBackend

            return AdbBackend(path).check_ready()

        def on_ok(version: str):
            self.state.set_adb_path(path)
            self.adb_status_label.setText(f"可用：{version}")
            self.adb_status_label.setObjectName("statusOk")
            self._restyle(self.adb_status_label)

        def on_err(err):
            self.adb_status_label.setText(f"不可用：{err}")
            self.adb_status_label.setObjectName("statusErr")
            self._restyle(self.adb_status_label)

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)

    def _test_ios(self):
        def work():
            msg = self.state.registry.check_ios()
            ios_devs = [d for d in self.state.registry.ios.list_devices() if d.state == "device"]
            if ios_devs:
                dev = ios_devs[0]
                backend = self.state.registry.ios
                backend.list_dir(dev.serial, "/DCIM")
                msg += f"；已连接 {dev.model or dev.serial}，相册访问正常"
            return msg

        def on_ok(msg: str):
            self.ios_status_label.setText(msg)
            self.ios_status_label.setObjectName("statusOk")
            self._restyle(self.ios_status_label)

        def on_err(err: str):
            self.ios_status_label.setText(str(err))
            self.ios_status_label.setObjectName("statusErr")
            self._restyle(self.ios_status_label)
            reply = QMessageBox.question(
                self,
                "iOS 检测失败",
                f"{err}\n\n是否打开配对引导向导？",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                self._open_pairing_wizard()

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)

    def _restyle(self, label: QLabel):
        label.style().unpolish(label)
        label.style().polish(label)

    def _browse_save_dir(self):
        d = QFileDialog.getExistingDirectory(
            self, "选择默认保存目录", self.save_dir_edit.text() or os.path.expanduser("~")
        )
        if d:
            self.save_dir_edit.setText(d)

    def _save_default_dir(self):
        d = self.save_dir_edit.text().strip()
        if d:
            os.makedirs(d, exist_ok=True)
            self.state.config.set("save_dir", d)
            QMessageBox.information(self, "已保存", "默认保存目录已更新。")

    def _save_recent_limit(self):
        self.state.config.set("recent_media_limit", self.recent_limit_spin.value())
        QMessageBox.information(self, "已保存", "一键提取数量已更新。")

    def _save_log_limits(self):
        self.state.config.set("log_max_duration_sec", self.log_duration_spin.value() * 60)
        self.state.config.set("log_max_file_mb", self.log_size_spin.value())
        QMessageBox.information(self, "已保存", "实时日志默认上限已更新。")
