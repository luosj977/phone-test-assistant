"""实时日志捕获子页：Android logcat / iOS 沙盒日志或 syslog，滚动显示并保存到本地。"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from datetime import datetime
from typing import Callable, Optional

from PySide6.QtCore import Qt, QTimer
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
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core.app_profiles import AppProfile
from core.config import normalize_ios_bundle_id
from core.state import AppState
from ui.ios_pairing_wizard import open_ios_pairing_wizard
from workers.async_task import run_async
from workers.logcat_worker import LogcatWorker
from workers.syslog_worker import HbLogsWorker, IosSyslogWorker

LEVELS = ["V (全部)", "D (调试)", "I (信息)", "W (警告)", "E (错误)"]
LEVEL_CODES = ["V", "D", "I", "W", "E"]
IOS_LOG_SOURCES = ["App 沙盒日志（推荐）", "系统 syslog（备用）"]


class LiveLogPanel(QWidget):
    def __init__(
        self,
        state: AppState,
        get_package: Callable[[], str],
        get_profile: Callable[[], AppProfile | None] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("liveLogPanel")
        self.state = state
        self.get_package = get_package
        self.get_profile = get_profile
        self._tasks = []
        self.worker: LogcatWorker | HbLogsWorker | IosSyslogWorker | None = None
        self.capturing = False
        self._start_time = 0
        self._line_count = 0
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self._build_ui()
        self.state.current_device_changed.connect(self._on_device_changed)

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(3)
        outer.addWidget(splitter, 1)

        # ------------------------------------------------------------
        # 左侧：日志形式选择 + 各项配置（窄列，纵向堆叠，超高时可滚动）
        # ------------------------------------------------------------
        left_scroll = QScrollArea()
        left_scroll.setObjectName("logOptionsScroll")
        left_scroll.viewport().setObjectName("logOptionsViewport")
        left_scroll.setWidgetResizable(True)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        left_content = QWidget()
        left_content.setObjectName("logPanelColumn")
        layout = QVBoxLayout(left_content)
        layout.setContentsMargins(0, 0, 10, 0)
        layout.setSpacing(10)
        left_scroll.setWidget(left_content)

        def _label(text: str) -> QLabel:
            lab = QLabel(text)
            lab.setObjectName("sectionTitle")
            return lab

        # Android：运行中 PID / 日志级别 / 清空缓冲区（作为一个整体随平台隐藏）
        self.android_group = QWidget()
        android_layout = QVBoxLayout(self.android_group)
        android_layout.setContentsMargins(0, 0, 0, 0)
        android_layout.setSpacing(8)

        pid_row = QHBoxLayout()
        pid_row.addWidget(_label("运行中 PID"))
        self.pid_label = QLabel("未检测")
        self.pid_label.setObjectName("hint")
        pid_row.addWidget(self.pid_label, 1)
        self.refresh_pid_btn = QPushButton("刷新 PID")
        self.refresh_pid_btn.setObjectName("secondary")
        self.refresh_pid_btn.clicked.connect(self.refresh_pid)
        pid_row.addWidget(self.refresh_pid_btn)
        android_layout.addLayout(pid_row)

        level_row = QHBoxLayout()
        level_row.addWidget(_label("日志级别"))
        self.level_combo = QComboBox()
        self.level_combo.addItems(LEVELS)
        level_row.addWidget(self.level_combo, 1)
        android_layout.addLayout(level_row)

        self.clear_before_check = QCheckBox("开始前清空设备日志缓冲区")
        self.clear_before_check.setChecked(True)
        android_layout.addWidget(self.clear_before_check)
        layout.addWidget(self.android_group)

        # iOS：日志来源 / 内容过滤（作为一个整体随平台隐藏）
        self.ios_group = QWidget()
        ios_layout = QVBoxLayout(self.ios_group)
        ios_layout.setContentsMargins(0, 0, 0, 0)
        ios_layout.setSpacing(8)
        ios_layout.addWidget(_label("iOS 日志来源"))
        self.ios_source_combo = QComboBox()
        self.ios_source_combo.addItems(IOS_LOG_SOURCES)
        saved_src = self.state.config.get("ios_log_source", "sandbox")
        if saved_src == "hblogs":
            saved_src = "sandbox"
        self.ios_source_combo.setCurrentIndex(1 if saved_src == "syslog" else 0)
        ios_layout.addWidget(self.ios_source_combo)
        ios_layout.addWidget(_label("内容过滤（可选）"))
        self.ios_filter_edit = QLineEdit()
        self.ios_filter_edit.setPlaceholderText("可选，仅显示包含该关键词的日志行")
        ios_layout.addWidget(self.ios_filter_edit)
        layout.addWidget(self.ios_group)

        # 捕获上限：各占一行，窄列里更好排布
        layout.addWidget(_label("最长捕获"))
        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(1, 720)
        self.duration_spin.setSuffix(" 分钟")
        self.duration_spin.setValue(max(1, int(self.state.config.get("log_max_duration_sec", 1800)) // 60))
        layout.addWidget(self.duration_spin)

        layout.addWidget(_label("文件上限"))
        self.size_spin = QSpinBox()
        self.size_spin.setRange(1, 500)
        self.size_spin.setSuffix(" MB")
        self.size_spin.setValue(int(self.state.config.get("log_max_file_mb", 50) or 50))
        layout.addWidget(self.size_spin)

        # 保存目录：路径 + 紧凑的文件夹图标按钮同一行，不占太多宽度避免重叠
        layout.addWidget(_label("捕获保存到"))
        save_row = QHBoxLayout()
        save_row.setSpacing(6)
        self.save_dir_edit = QLineEdit(self.state.get_platform_save_dir())
        save_row.addWidget(self.save_dir_edit, 1)
        browse_btn = QPushButton("…")
        browse_btn.setObjectName("iconButton")
        browse_btn.setFixedWidth(32)
        browse_btn.setToolTip("浏览...")
        browse_btn.clicked.connect(self._choose_save_dir)
        save_row.addWidget(browse_btn)
        layout.addLayout(save_row)

        # 开始/停止 + 自动滚动
        action_row = QHBoxLayout()
        self.start_btn = QPushButton("开始捕获")
        self.start_btn.setObjectName("primary")
        self.start_btn.clicked.connect(self._start_capture)
        self.stop_btn = QPushButton("停止捕获")
        self.stop_btn.setObjectName("ghost")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_capture)
        action_row.addWidget(self.start_btn, 1)
        action_row.addWidget(self.stop_btn, 1)
        layout.addLayout(action_row)

        self.autoscroll_check = QCheckBox("自动滚动")
        self.autoscroll_check.setChecked(True)
        layout.addWidget(self.autoscroll_check)

        self.status_label = QLabel("选择应用包名后点击「刷新 PID」，再开始捕获实时 logcat。")
        self.status_label.setObjectName("hint")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setFormat("未在捕获")
        layout.addWidget(self.progress)

        self.last_file_label = QLabel("")
        self.last_file_label.setObjectName("hint")
        self.last_file_label.setWordWrap(True)
        layout.addWidget(self.last_file_label)
        self.open_dir_btn = QPushButton("打开日志所在目录")
        self.open_dir_btn.setObjectName("secondary")
        self.open_dir_btn.setEnabled(False)
        self.open_dir_btn.clicked.connect(self._open_last_dir)
        layout.addWidget(self.open_dir_btn)

        layout.addStretch(1)

        # ------------------------------------------------------------
        # 右侧：展示区——仿 Markdown 代码块风格，不再是一块纯黑
        # ------------------------------------------------------------
        right_panel = QWidget()
        right_panel.setObjectName("logPanelOutput")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(10, 0, 0, 0)
        right_layout.setSpacing(6)
        right_layout.addWidget(_label("实时输出"))

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(20000)
        self.log_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        right_layout.addWidget(self.log_view, 1)

        splitter.addWidget(left_scroll)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([340, 760])
        left_scroll.setMinimumWidth(280)
        left_scroll.setMaximumWidth(440)

        self._update_platform_ui()

    def _log_limits(self) -> tuple[int, int]:
        return self.duration_spin.value() * 60, self.size_spin.value()

    def _ios_use_syslog(self) -> bool:
        return self.ios_source_combo.currentIndex() == 1

    def on_platform_save_dir(self):
        self.save_dir_edit.setText(self.state.get_platform_save_dir())

    def _on_device_changed(self, _serial):
        self.on_platform_save_dir()
        self.on_package_changed()
        self._update_platform_ui()

    def _update_platform_ui(self):
        ios = self.state.is_ios()
        self.android_group.setVisible(not ios)
        self.ios_group.setVisible(ios)
        if ios:
            self.status_label.setText(
                "iOS 默认读取 App 沙盒日志。若需系统级日志可切换为「系统 syslog」。"
            )
        else:
            self.status_label.setText("选择应用包名后点击「刷新 PID」，再开始捕获实时 logcat。")

    def on_package_changed(self):
        self.pid_label.setText("未检测")
        self.pid_label.setObjectName("hint")
        self._restyle_pid()
        if self.state.is_ios():
            pkg = self.get_package().strip()
            if pkg:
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
            self.state.set_platform_save_dir(d)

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
        max_dur, max_mb = self._log_limits()
        self.state.config.set("log_max_duration_sec", max_dur)
        self.state.config.set("log_max_file_mb", max_mb)

        if self.state.is_ios():
            bundle_id = pkg
            if not bundle_id:
                QMessageBox.warning(self, "提示", "请先在顶部填写 Bundle ID（例如 com.example.app）。")
                return
            bundle_id = normalize_ios_bundle_id(bundle_id)
            keyword = self.ios_filter_edit.text().strip()
            self.state.config.set("last_ios_bundle_id", bundle_id)
            src = "syslog" if self._ios_use_syslog() else "sandbox"
            self.state.config.set("ios_log_source", src)
            if self._ios_use_syslog():
                self._begin_ios_syslog(bundle_id, keyword, max_dur, max_mb)
            else:
                log_dirs = None
                profile = self.get_profile() if self.get_profile else None
                if profile:
                    log_dirs = profile.ios_log_dirs
                self._begin_ios_hblogs(bundle_id, keyword, log_dirs, max_dur, max_mb)
            return

        if not pkg:
            QMessageBox.warning(self, "提示", "请先在顶部选择或输入应用包名。")
            return
        self.state.config.set("last_android_package", pkg)
        save_dir = self.save_dir_edit.text().strip()
        if not save_dir:
            QMessageBox.warning(self, "提示", "请先选择日志保存目录。")
            return
        self.state.set_platform_save_dir(save_dir)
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
            self._begin_logcat(serial, pkg, pid, max_dur, max_mb)

        def on_err(err):
            self.start_btn.setEnabled(True)
            self.status_label.setText(f"准备失败：{err}")

        task = run_async(prepare, on_success=on_pid, on_error=on_err)
        self._tasks.append(task)

    def _log_filename(self, identifier: str) -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe = identifier.replace("/", "_").replace(":", "_") or "app"
        return os.path.join(self.save_dir_edit.text().strip(), f"{safe}_{ts}.log")

    def _begin_logcat(
        self, serial: str, pkg: str, pid: Optional[str], max_dur: int, max_mb: int
    ):
        level = LEVEL_CODES[self.level_combo.currentIndex()]
        local_path = self._log_filename(pkg)
        backend = self.state.get_backend()
        self._prepare_capture_ui(local_path)

        self.worker = LogcatWorker(
            backend, serial, pid, level, local_path, max_dur, max_mb
        )
        self._wire_worker()

    def _begin_ios_hblogs(
        self,
        bundle_id: str,
        keyword: str,
        log_dirs: list[str] | None,
        max_dur: int,
        max_mb: int,
    ):
        save_dir = self.save_dir_edit.text().strip()
        if not save_dir:
            QMessageBox.warning(self, "提示", "请先选择日志保存目录。")
            return
        self.state.set_platform_save_dir(save_dir)
        serial = self.state.current_serial
        backend = self.state.get_backend()
        local_path = self._log_filename(bundle_id)
        self._prepare_capture_ui(local_path)

        self.worker = HbLogsWorker(
            backend,
            serial,
            bundle_id,
            keyword,
            local_path,
            log_dirs=log_dirs,
            max_duration_sec=max_dur,
            max_file_mb=max_mb,
        )
        self._wire_worker()

    def _begin_ios_syslog(
        self, filter_text: str, keyword: str, max_dur: int, max_mb: int
    ):
        save_dir = self.save_dir_edit.text().strip()
        if not save_dir:
            QMessageBox.warning(self, "提示", "请先选择日志保存目录。")
            return
        self.state.set_platform_save_dir(save_dir)
        serial = self.state.current_serial
        backend = self.state.get_backend()
        local_path = self._log_filename(filter_text + "_syslog")
        self._prepare_capture_ui(local_path)

        self.worker = IosSyslogWorker(
            backend,
            serial,
            keyword or filter_text,
            local_path,
            max_duration_sec=max_dur,
            max_file_mb=max_mb,
        )
        self._wire_worker()

    def _set_stop_active(self, active: bool):
        """开始捕获后停止按钮同步变红，提示随时可点击终止；
        未在捕获时保持灰色的 ghost 样式，看起来就是不可用。"""
        self.stop_btn.setEnabled(active)
        self.stop_btn.setObjectName("danger" if active else "ghost")
        self.stop_btn.style().unpolish(self.stop_btn)
        self.stop_btn.style().polish(self.stop_btn)

    def _prepare_capture_ui(self, local_path: str):
        self.log_view.clear()
        self._line_count = 0
        self._start_time = time.time()
        self.timer.start()
        self.progress.setRange(0, 0)
        self.progress.setFormat("捕获中...")
        self._set_stop_active(True)
        self.open_dir_btn.setEnabled(False)
        self._last_local_path = local_path
        self.capturing = True

    def _wire_worker(self):
        s = self.worker.signals
        s.line.connect(self._on_log_line)
        s.status.connect(self.status_label.setText)
        s.finished.connect(self._on_capture_finished)
        s.failed.connect(self._on_capture_failed)
        self.start_btn.setEnabled(False)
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
        max_mins = self.duration_spin.value()
        remain = max(0, max_mins * 60 - elapsed)
        rm, rs = divmod(remain, 60)
        size_mb = 0
        path = getattr(self, "_last_local_path", "")
        if path and os.path.isfile(path):
            size_mb = os.path.getsize(path) / (1024 * 1024)
        self.status_label.setText(
            f"捕获中 {mins:02d}:{secs:02d}，剩余 {rm:02d}:{rs:02d}，"
            f"文件 {size_mb:.1f}/{self.size_spin.value()} MB，{self._line_count} 行"
        )

    def _stop_capture(self):
        if self.worker:
            self._set_stop_active(False)
            self.status_label.setText("正在停止...")
            self.worker.stop()

    def _on_capture_finished(
        self, line_count: int, elapsed: float, local_path: str, stop_reason: str = ""
    ):
        self.capturing = False
        self.timer.stop()
        self.start_btn.setEnabled(True)
        self._set_stop_active(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        self.progress.setFormat("已完成")
        self.open_dir_btn.setEnabled(True)
        reason = f"（{stop_reason}）" if stop_reason and stop_reason != "用户停止" else ""
        self.status_label.setText(
            f"捕获结束{reason}，共 {line_count} 行，用时 {elapsed:.1f} 秒。"
        )
        self.last_file_label.setText(f"日志文件：{local_path}")

    def _on_capture_failed(self, message: str):
        self.capturing = False
        self.timer.stop()
        self.start_btn.setEnabled(True)
        self._set_stop_active(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setFormat("出错")
        self.status_label.setText(f"错误：{message}")
        if "配对" in message or "183" in message or "信任" in message:
            reply = QMessageBox.question(
                self,
                "捕获失败",
                f"{message}\n\n是否打开 iOS 配对引导向导？",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                open_ios_pairing_wizard(
                    self.state, self.state.current_serial or "", self
                )
        else:
            QMessageBox.warning(self, "捕获失败", message)

    def _open_last_dir(self):
        path = getattr(self, "_last_local_path", None)
        if path and os.path.exists(path):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
