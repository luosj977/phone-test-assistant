"""设置标签页：配置 adb、iOS 环境、App Profile、默认保存目录、外观。"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.config import autodetect_adb
from core.media_shortcuts import role_display_name
from core.state import AppState
from ui.ios_pairing_wizard import open_ios_pairing_wizard
from ui.media_shortcut_edit_dialog import MediaShortcutEditDialog
from ui.profile_edit_dialog import ProfileEditDialog
from ui.theme import get_theme_manager
from workers.async_task import run_async


class SettingsTab(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsTab")
        self.state = state
        self._tasks = []
        self._build_ui()
        get_theme_manager().theme_changed.connect(self._sync_theme_combo)

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.viewport().setObjectName("settingsViewport")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)

        content = QWidget()
        content.setObjectName("settingsContent")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 8, 12, 12)
        layout.setSpacing(12)

        def _section_label(text: str) -> QLabel:
            lab = QLabel(text)
            lab.setObjectName("sectionTitle")
            return lab

        def _hint(text: str) -> QLabel:
            lab = QLabel(text)
            lab.setObjectName("hint")
            lab.setWordWrap(True)
            return lab

        # —— 外观 ——
        appearance_box = QGroupBox("外观")
        appearance_layout = QVBoxLayout(appearance_box)
        appearance_layout.setSpacing(8)
        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("主题"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("浅色", "light")
        self.theme_combo.addItem("深色", "dark")
        self.theme_combo.setMinimumWidth(160)
        self._sync_theme_combo(get_theme_manager().theme)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_combo)
        theme_row.addWidget(self.theme_combo)
        theme_row.addStretch(1)
        appearance_layout.addLayout(theme_row)
        appearance_layout.addWidget(_hint("也可使用顶部设备栏右侧的主题按钮一键切换。"))
        layout.addWidget(appearance_box)

        # —— ADB ——
        adb_box = QGroupBox("Android / ADB 配置")
        adb_layout = QVBoxLayout(adb_box)
        adb_layout.setSpacing(8)
        adb_layout.addWidget(_section_label("adb.exe 路径"))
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
        adb_layout.addLayout(row)
        test_row = QHBoxLayout()
        test_btn = QPushButton("测试 / 保存")
        test_btn.setObjectName("primary")
        test_btn.clicked.connect(self._test_and_save)
        test_row.addWidget(test_btn)
        self.adb_status_label = QLabel("")
        self.adb_status_label.setWordWrap(True)
        test_row.addWidget(self.adb_status_label, 1)
        adb_layout.addLayout(test_row)
        layout.addWidget(adb_box)

        # —— iOS ——
        ios_box = QGroupBox("iOS 配置")
        ios_layout = QVBoxLayout(ios_box)
        ios_layout.setSpacing(8)
        ios_btn_row = QHBoxLayout()
        ios_test_btn = QPushButton("检测 iOS 环境")
        ios_test_btn.clicked.connect(self._test_ios)
        ios_btn_row.addWidget(ios_test_btn)
        wizard_btn = QPushButton("配对引导向导")
        wizard_btn.setObjectName("secondary")
        wizard_btn.clicked.connect(self._open_pairing_wizard)
        ios_btn_row.addWidget(wizard_btn)
        ios_btn_row.addStretch(1)
        ios_layout.addLayout(ios_btn_row)
        self.ios_status_label = QLabel("点击「检测 iOS 环境」查看 pymobiledevice3 与设备配对状态。")
        self.ios_status_label.setWordWrap(True)
        ios_layout.addWidget(self.ios_status_label)
        ios_layout.addWidget(_section_label("无线（实验）"))
        wireless_hint = QLabel(
            "实验功能：iOS 17+ 无线调试需在 Windows 上以管理员身份运行 "
            "`pymobiledevice3 remote start-tunnel`，并开启 iPhone 开发者模式。"
            "当前版本仅 USB 稳定支持；无线能力后续迭代。"
        )
        wireless_hint.setObjectName("hint")
        wireless_hint.setWordWrap(True)
        ios_layout.addWidget(wireless_hint)
        layout.addWidget(ios_box)

        # —— 视频导出 ——
        video_box = QGroupBox("视频导出")
        video_layout = QVBoxLayout(video_box)
        video_layout.setSpacing(8)
        ffmpeg_row = QHBoxLayout()
        ffmpeg_row.addWidget(QLabel("ffmpeg 状态:"))
        self.ffmpeg_status_label = QLabel("")
        self.ffmpeg_status_label.setObjectName("hint")
        ffmpeg_row.addWidget(self.ffmpeg_status_label, 1)
        ffmpeg_check_btn = QPushButton("检测")
        ffmpeg_check_btn.setObjectName("secondary")
        ffmpeg_check_btn.clicked.connect(self._check_ffmpeg)
        ffmpeg_row.addWidget(ffmpeg_check_btn)
        ffmpeg_row.addStretch(1)
        video_layout.addLayout(ffmpeg_row)
        codec_row = QHBoxLayout()
        codec_row.addWidget(QLabel("导出编码格式:"))
        self.codec_combo = QComboBox()
        self.codec_combo.addItem("H.264 (兼容性最佳)", "h264")
        self.codec_combo.addItem("H.265 (体积更小)", "hevc")
        self.codec_combo.addItem("不转码 (原始格式)", "original")
        self.codec_combo.setMinimumWidth(180)
        idx = self.codec_combo.findData(self.state.config.get("video_codec", "h264"))
        if idx >= 0: self.codec_combo.setCurrentIndex(idx)
        self.codec_combo.currentIndexChanged.connect(self._save_codec)
        codec_row.addWidget(self.codec_combo)
        codec_row.addStretch(1)
        video_layout.addLayout(codec_row)
        quality_row = QHBoxLayout()
        quality_row.addWidget(QLabel("转码质量预设:"))
        self.quality_combo = QComboBox()
        self.quality_combo.addItem("快速 (preset fast)", "fast")
        self.quality_combo.addItem("均衡 (preset medium)", "balanced")
        self.quality_combo.addItem("高质量 (preset slow)", "high")
        self.quality_combo.setMinimumWidth(180)
        idx = self.quality_combo.findData(self.state.config.get("transcode_quality", "balanced"))
        if idx >= 0: self.quality_combo.setCurrentIndex(idx)
        self.quality_combo.currentIndexChanged.connect(self._save_quality)
        quality_row.addWidget(self.quality_combo)
        quality_row.addStretch(1)
        video_layout.addLayout(quality_row)
        video_layout.addWidget(QLabel("提示: 转码后文件自动保存为 .mp4 格式，原始文件不会被覆盖。"))
        layout.addWidget(video_box)
        # —— Profile ——
        profile_box = QGroupBox("测试 App Profile")
        profile_layout = QVBoxLayout(profile_box)
        profile_layout.setSpacing(8)
        self.profile_list = QListWidget()
        self.profile_list.setMinimumHeight(140)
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
            "控制一键提取最新截图/录屏的搜索路径；用途设为「截图」或「录屏」的目录会参与扫描。"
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

        # —— 保存目录 ——
        save_box = QGroupBox("默认保存目录")
        save_layout = QVBoxLayout(save_box)
        save_layout.setSpacing(10)
        save_layout.addWidget(_section_label("通用目录"))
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
        save_layout.addLayout(save_row)

        save_layout.addWidget(_section_label("一键提取最新文件数量"))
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
        save_layout.addLayout(limit_row)

        save_layout.addWidget(_section_label("实时日志默认上限"))
        self.log_duration_spin = QSpinBox()
        self.log_duration_spin.setRange(1, 720)
        self.log_duration_spin.setSuffix(" 分钟")
        self.log_duration_spin.setValue(
            max(1, int(self.state.config.get("log_max_duration_sec") or 1800) // 60)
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
        save_layout.addLayout(log_row)
        layout.addWidget(save_box)

        layout.addStretch(1)
        scroll.setWidget(content)

    def _sync_theme_combo(self, theme: str):
        self.theme_combo.blockSignals(True)
        idx = self.theme_combo.findData(theme)
        if idx >= 0:
            self.theme_combo.setCurrentIndex(idx)
        self.theme_combo.blockSignals(False)

    def _on_theme_combo(self, _index: int):
        theme = self.theme_combo.currentData()
        if theme:
            get_theme_manager().apply(theme)

    def _check_ffmpeg(self):
        from core.video_transcoder import find_ffmpeg
        ffmpeg = find_ffmpeg()
        if ffmpeg:
            self.ffmpeg_status_label.setText(f"已找到: {ffmpeg}")
            self.ffmpeg_status_label.setObjectName("statusOk")
        else:
            self.ffmpeg_status_label.setText("未安装，视频将以原始格式导出")
            self.ffmpeg_status_label.setObjectName("statusErr")
        self._restyle(self.ffmpeg_status_label)

    def _save_codec(self):
        codec = self.codec_combo.currentData()
        self.state.config.set("video_codec", codec)

    def _save_quality(self):
        quality = self.quality_combo.currentData()
        self.state.config.set("transcode_quality", quality)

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
        serial = (self.state.current_serial or "") if self.state.is_ios() else ""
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
