"""实时日志捕获子页：Android logcat / iOS App 沙盒 HbLogs，滚动显示并保存到本地。"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from datetime import datetime
from typing import Callable, Optional

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.state import AppState
from workers.async_task import run_async
from workers.logcat_worker import LogcatWorker
from workers.syslog_worker import SyslogWorker

LEVELS = ["V (全部)", "D (调试)", "I (信息)", "W (警告)", "E (错误)"]
LEVEL_CODES = ["V", "D", "I", "W", "E"]


class LiveLogPanel(QWidget):
    def __init__(self, state: AppState, get_package: Callable[[], str], parent=None):
        super().__init__(parent)
        self.state = state
        self.get_package = get_package
        self._tasks = []
        self.worker: LogcatWorker | SyslogWorker | None = None
        self.capturing = False
        self._start_time = 0
        self._line_count = 0
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self._build_ui()
        self.state.current_device_changed.connect(self._on_device_changed)

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.pid_row = QHBoxLayout()
        self.pid_label_title = QLabel("运行中 PID：")
        self.pid_row.addWidget(self.pid_label_title)
        self.pid_label = QLabel("未检测")
        self.pid_label.setObjectName("hint")
        self.pid_row.addWidget(self.pid_label)
        self.refresh_pid_btn = QPushButton("刷新 PID")
        self.refresh_pid_btn.setObjectName("secondary")
        self.refresh_pid_btn.clicked.connect(self.refresh_pid)
        self.pid_row.addWidget(self.refresh_pid_btn)
        self.pid_row.addWidget(QLabel("日志级别："))
        self.level_combo = QComboBox()
        self.level_combo.addItems(LEVELS)
        self.pid_row.addWidget(self.level_combo)
        self.clear_before_check = QCheckBox("开始前清空设备日志缓冲区")
        self.clear_before_check.setChecked(True)
        self.pid_row.addWidget(self.clear_before_check)
        self.pid_row.addStretch(1)
        layout.addLayout(self.pid_row)

        self.ios_filter_row = QHBoxLayout()
        self.ios_filter_row.addWidget(QLabel("内容过滤（可选）："))
        self.ios_filter_edit = QLineEdit()
        self.ios_filter_edit.setPlaceholderText("可选，仅显示包含该关键词的 HbLogs 行")
        self.ios_filter_row.addWidget(self.ios_filter_edit, 1)
        layout.addLayout(self.ios_filter_row)

        save_row = QHBoxLayout()
        save_row.addWidget(QLabel("捕获保存到："))
        self.save_dir_edit = QLineEdit(self.state.config.get("save_dir", ""))
        save_row.addWidget(self.save_dir_edit, 1)
        browse_btn = QPushButton("浏览...")
        browse_btn.setObjectName("secondary")
        browse_btn.clicked.connect(self._choose_save_dir)
        save_row.addWidget(browse_btn)
        layout.addLayout(save_row)

        action_row = QHBoxLayout()
        self.start_btn = QPushButton("开始捕获")
        self.start_btn.clicked.connect(self._start_capture)
        self.stop_btn = QPushButton("停止捕获")
        self.stop_btn.setObjectName("danger")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_capture)
        self.autoscroll_check = QCheckBox("自动滚动")
        self.autoscroll_check.setChecked(True)
        action_row.addWidget(self.start_btn)
        action_row.addWidget(self.stop_btn)
        action_row.addStretch(1)
        action_row.addWidget(self.autoscroll_check)
        layout.addLayout(action_row)

        self.status_label = QLabel("选择应用包名后点击「刷新 PID」，再开始捕获实时 logcat。")
        self.status_label.setObjectName("hint")
        layout.addWidget(self.status_label)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setFormat("未在捕获")
        layout.addWidget(self.progress)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(20000)
        layout.addWidget(self.log_view, 1)

        bottom_row = QHBoxLayout()
        self.last_file_label = QLabel("")
        self.last_file_label.setObjectName("hint")
        bottom_row.addWidget(self.last_file_label, 1)
        self.open_dir_btn = QPushButton("打开日志所在目录")
        self.open_dir_btn.setObjectName("secondary")
        self.open_dir_btn.setEnabled(False)
        self.open_dir_btn.clicked.connect(self._open_last_dir)
        bottom_row.addWidget(self.open_dir_btn)
        layout.addLayout(bottom_row)

        self._update_platform_ui()

    def _on_device_changed(self, _serial):
        self.on_package_changed()
        self._update_platform_ui()

    def _update_platform_ui(self):
        ios = self.state.is_ios()
        self._set_row_visible(self.pid_row, not ios)
        self._set_row_visible(self.ios_filter_row, ios)
        if ios:
            self.status_label.setText(
                "iOS 实时读取 App 沙盒 HbLogs（与「App 沙盒日志」同源）。"
                "请在顶部填写 Bundle ID（如 com.hb.jackery），然后点击「开始捕获」。"
            )
        else:
            self.status_label.setText("选择应用包名后点击「刷新 PID」，再开始捕获实时 logcat。")

    @staticmethod
    def _set_row_visible(row_layout: QHBoxLayout, visible: bool):
        for i in range(row_layout.count()):
            item = row_layout.itemAt(i)
            widget = item.widget()
            if widget:
                widget.setVisible(visible)

    def on_package_changed(self):
        self.pid_label.setText("未检测")
        self.pid_label.setObjectName("hint")
        self._restyle_pid()
        if self.state.is_ios():
            pkg = self.get_package().strip()
            if pkg:
                from core.config import normalize_ios_bundle_id
                self.ios_filter_edit.setPlaceholderText(
                    f"可选关键词过滤（当前 App: {normalize_ios_bundle_id(pkg)}）"
                )

    def _restyle_pid(self):
        self.pid_label.style().unpolish(self.pid_label)
        self.pid_label.style().polish(self.pid_label)

    def _choose_save_dir(self):
        d = QFileDialog.getExistingDirectory(
            self, "选择保存目录", self.save_dir_edit.text() or os.path.expanduser("~")
        )
        if d:
            self.save_dir_edit.setText(d)
            self.state.config.set("save_dir", d)

    def refresh_pid(self):
        if not self.state.is_current_ready() or self.state.is_ios():
            return
        pkg = self.get_package().strip()
        if not pkg:
            return
        backend = self.state.get_backend()
        task = run_async(
            backend.get_pid,
            on_success=self._on_pid_result,
            on_error=lambda _err: self.pid_label.setText("获取失败"),
            args=(self.state.current_serial, pkg),
        )
        self._tasks.append(task)

    def _on_pid_result(self, pid: Optional[str]):
        if pid:
            self.pid_label.setText(pid)
            self.pid_label.setObjectName("statusOk")
        else:
            self.pid_label.setText("未运行 (请先在手机上打开该应用)")
            self.pid_label.setObjectName("statusWarn")
        self._restyle_pid()

    def _start_capture(self):
        if not self.state.is_current_ready():
            QMessageBox.warning(self, "提示", "当前没有可用设备。")
            return
        pkg = self.get_package().strip()
        if self.state.is_ios():
            bundle_id = pkg
            if not bundle_id:
                QMessageBox.warning(self, "提示", "请先在顶部填写 Bundle ID（例如 com.hb.jackery）。")
                return
            from core.config import normalize_ios_bundle_id

            bundle_id = normalize_ios_bundle_id(bundle_id)
            keyword = self.ios_filter_edit.text().strip()
            self.state.config.set("last_ios_bundle_id", bundle_id)
            self._begin_ios_app_log(bundle_id, keyword)
            return

        if not pkg:
            QMessageBox.warning(self, "提示", "请先在顶部选择或输入应用包名。")
            return
        self.state.config.set("last_android_package", pkg)
        save_dir = self.save_dir_edit.text().strip()
        if not save_dir:
            QMessageBox.warning(self, "提示", "请先选择日志保存目录。")
            return
        self.state.config.set("save_dir", save_dir)
        serial = self.state.current_serial
        backend = self.state.get_backend()

        self.start_btn.setEnabled(False)
        self.status_label.setText("正在获取应用 PID...")

        def prepare():
            pid = backend.get_pid(serial, pkg)
            if self.clear_before_check.isChecked():
                backend.clear_live_log_buffer(serial)
            return pid

        def on_pid(pid):
            self._on_pid_result(pid)
            if not pid:
                reply = QMessageBox.question(
                    self,
                    "应用未运行",
                    f"未检测到 {pkg} 正在运行，是否仍要开始抓取全部 logcat（不按 PID 过滤）？\n"
                    "建议先在手机上打开该应用后再点击「刷新 PID」。",
                    QMessageBox.Yes | QMessageBox.No,
                )
                if reply != QMessageBox.Yes:
                    self.start_btn.setEnabled(True)
                    self.status_label.setText("已取消。")
                    return
            self._begin_logcat(serial, pkg, pid)

        def on_err(err):
            self.start_btn.setEnabled(True)
            self.status_label.setText(f"准备失败：{err}")

        task = run_async(prepare, on_success=on_pid, on_error=on_err)
        self._tasks.append(task)

    def _log_filename(self, identifier: str) -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe = identifier.replace("/", "_").replace(":", "_") or "app"
        return os.path.join(self.save_dir_edit.text().strip(), f"{safe}_{ts}.log")

    def _begin_logcat(self, serial: str, pkg: str, pid: Optional[str]):
        level = LEVEL_CODES[self.level_combo.currentIndex()]
        local_path = self._log_filename(pkg)
        backend = self.state.get_backend()

        self.log_view.clear()
        self._line_count = 0
        self._start_time = time.time()
        self.timer.start()
        self.progress.setRange(0, 0)
        self.progress.setFormat("捕获中...")
        self.stop_btn.setEnabled(True)
        self.open_dir_btn.setEnabled(False)
        self._last_local_path = local_path

        self.worker = LogcatWorker(backend, serial, pid, level, local_path)
        s = self.worker.signals
        s.line.connect(self._on_log_line)
        s.status.connect(self.status_label.setText)
        s.finished.connect(self._on_capture_finished)
        s.failed.connect(self._on_capture_failed)
        self.capturing = True
        threading.Thread(target=self.worker.run, daemon=True).start()

    def _begin_ios_app_log(self, bundle_id: str, keyword: str):
        save_dir = self.save_dir_edit.text().strip()
        if not save_dir:
            QMessageBox.warning(self, "提示", "请先选择日志保存目录。")
            return
        self.state.config.set("save_dir", save_dir)
        serial = self.state.current_serial
        backend = self.state.get_backend()
        local_path = self._log_filename(bundle_id)

        self.log_view.clear()
        self._line_count = 0
        self._start_time = time.time()
        self.timer.start()
        self.progress.setRange(0, 0)
        self.progress.setFormat("捕获中...")
        self.stop_btn.setEnabled(True)
        self.open_dir_btn.setEnabled(False)
        self._last_local_path = local_path

        self.worker = SyslogWorker(backend, serial, bundle_id, keyword, local_path)
        s = self.worker.signals
        s.line.connect(self._on_log_line)
        s.status.connect(self.status_label.setText)
        s.finished.connect(self._on_capture_finished)
        s.failed.connect(self._on_capture_failed)
        self.capturing = True
        threading.Thread(target=self.worker.run, daemon=True).start()

    def _on_log_line(self, line: str):
        self._line_count += 1
        self.log_view.appendPlainText(line)
        if self.autoscroll_check.isChecked():
            sb = self.log_view.verticalScrollBar()
            sb.setValue(sb.maximum())

    def _tick(self):
        if not self.capturing:
            return
        elapsed = int(time.time() - self._start_time)
        mins, secs = divmod(elapsed, 60)
        self.status_label.setText(f"捕获中... {mins:02d}:{secs:02d}，已捕获 {self._line_count} 行")

    def _stop_capture(self):
        if self.worker:
            self.stop_btn.setEnabled(False)
            self.status_label.setText("正在停止...")
            self.worker.stop()

    def _on_capture_finished(self, line_count: int, elapsed: float, local_path: str):
        self.capturing = False
        self.timer.stop()
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        self.progress.setFormat("已完成")
        self.open_dir_btn.setEnabled(True)
        self.status_label.setText(f"捕获结束，共 {line_count} 行，用时 {elapsed:.1f} 秒。")
        self.last_file_label.setText(f"日志文件：{local_path}")

    def _on_capture_failed(self, message: str):
        self.capturing = False
        self.timer.stop()
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setFormat("出错")
        self.status_label.setText(f"错误：{message}")
        QMessageBox.warning(self, "捕获失败", message)

    def _open_last_dir(self):
        path = getattr(self, "_last_local_path", None)
        if path and os.path.exists(path):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
