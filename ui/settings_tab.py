"""设置标签页：配置 adb、iOS 环境、默认保存目录等。"""
from __future__ import annotations

import os

from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.config import autodetect_adb
from core.ios_manager import ios_dependency_hint
from core.state import AppState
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
        self.ios_status_label = QLabel(ios_dependency_hint())
        self.ios_status_label.setWordWrap(True)
        ios_test_row.addWidget(self.ios_status_label, 1)
        ios_form.addRow("", ios_test_row)
        ios_hint = QLabel(
            "若首次连接失败：请解锁 iPhone → 点「信任此电脑」→ 开启「开发者模式」。"
            "配对记录保存在用户目录 ~/.pymobiledevice3/。"
        )
        ios_hint.setObjectName("hint")
        ios_hint.setWordWrap(True)
        ios_form.addRow("", ios_hint)
        layout.addWidget(ios_box)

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
        save_form.addRow("目录：", save_row)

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
        layout.addWidget(save_box)

        about_box = QGroupBox("关于 / 使用说明")
        about_layout = QVBoxLayout(about_box)
        about_text = QLabel(
            "面向 IoT 项目 App 功能测试，支持 Android 与 iOS 手机：\n"
            "1. 『截图 / 录屏』：浏览或一键提取最新截图、录屏到电脑。\n"
            "2. 『应用日志』：Android 支持 logcat 与手机日志文件；iOS 实时读取 App 沙盒 HbLogs。\n"
            "3. Android 无线连接请在顶部『无线连接管理』中配置。\n\n"
            "依赖：\n"
            "· Android：Android SDK Platform-Tools (adb)\n"
            "· iOS：pip install pymobiledevice3，并安装 iTunes / Apple 移动设备驱动；手机需 USB 连接并信任此电脑。"
        )
        about_text.setWordWrap(True)
        about_layout.addWidget(about_text)
        layout.addWidget(about_box)

        layout.addStretch(1)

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

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)

    def _restyle(self, label: QLabel):
        label.style().unpolish(label)
        label.style().polish(label)

    def _browse_save_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择默认保存目录", self.save_dir_edit.text() or os.path.expanduser("~"))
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
