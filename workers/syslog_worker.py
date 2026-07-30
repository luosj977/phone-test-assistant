"""iOS 实时日志 Worker：HbLogs 沙盒 tail 与系统 syslog。"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QObject, Signal

from core.ios_manager import IosBackend
from workers.log_capture_limits import LogCaptureLimits


class LiveLogWorkerSignals(QObject):
    line = Signal(str)
    status = Signal(str)
    finished = Signal(int, float, str, str)  # lines, elapsed, path, stop_reason
    failed = Signal(str)


class HbLogsWorker:
    """App 沙盒 HbLogs 实时 tail。"""

    def __init__(
        self,
        backend: IosBackend,
        serial: str,
        bundle_id: str,
        filter_text: str,
        local_path: str,
        log_dirs: list[str] | None = None,
        max_duration_sec: int = 0,
        max_file_mb: int = 0,
    ):
        self.backend = backend
        self.serial = serial
        self.bundle_id = bundle_id
        self.filter_text = filter_text
        self.local_path = local_path
        self.log_dirs = log_dirs
        self.max_duration_sec = max_duration_sec
        self.max_file_mb = max_file_mb
        self.signals = LiveLogWorkerSignals()
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            os.makedirs(os.path.dirname(self.local_path) or ".", exist_ok=True)
        except OSError as exc:
            self.signals.failed.emit(f"无法创建日志文件目录：{exc}")
            return

        line_count = 0
        start_time = time.time()
        stop_reason = "用户停止"
        limits = LogCaptureLimits(
            self.max_duration_sec,
            self.max_file_mb,
            lambda: self._stop,
            self.local_path,
        )
        self.signals.status.emit(f"正在实时读取 {self.bundle_id} 的 HbLogs...")

        try:
            with open(self.local_path, "w", encoding="utf-8", errors="replace") as f:
                def on_line(line: str):
                    nonlocal line_count, stop_reason
                    f.write(line + "\n")
                    f.flush()
                    line_count += 1
                    self.signals.line.emit(line)
                    hit, reason = limits.check_after_line()
                    if hit:
                        stop_reason = reason
                        self._stop = True

                def should_stop():
                    return limits.should_stop()

                self.backend.capture_app_logs(
                    self.serial,
                    self.bundle_id,
                    self.filter_text or None,
                    on_line,
                    should_stop,
                    log_dirs=self.log_dirs,
                )
                if limits.stop_reason:
                    stop_reason = limits.stop_reason
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(f"App 沙盒日志捕获失败：{exc}")
            return

        elapsed = time.time() - start_time
        self.signals.finished.emit(line_count, elapsed, self.local_path, stop_reason)


class IosSyslogWorker:
    """iOS 系统 syslog 实时捕获（备用通道）。"""

    def __init__(
        self,
        backend: IosBackend,
        serial: str,
        filter_text: str,
        local_path: str,
        max_duration_sec: int = 0,
        max_file_mb: int = 0,
    ):
        self.backend = backend
        self.serial = serial
        self.filter_text = filter_text
        self.local_path = local_path
        self.max_duration_sec = max_duration_sec
        self.max_file_mb = max_file_mb
        self.signals = LiveLogWorkerSignals()
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            os.makedirs(os.path.dirname(self.local_path) or ".", exist_ok=True)
        except OSError as exc:
            self.signals.failed.emit(f"无法创建日志文件目录：{exc}")
            return

        line_count = 0
        start_time = time.time()
        stop_reason = "用户停止"
        limits = LogCaptureLimits(
            self.max_duration_sec,
            self.max_file_mb,
            lambda: self._stop,
            self.local_path,
        )
        self.signals.status.emit("正在捕获 iOS 系统 syslog...")

        try:
            with open(self.local_path, "w", encoding="utf-8", errors="replace") as f:
                def on_line(line: str):
                    nonlocal line_count, stop_reason
                    f.write(line + "\n")
                    f.flush()
                    line_count += 1
                    self.signals.line.emit(line)
                    hit, reason = limits.check_after_line()
                    if hit:
                        stop_reason = reason
                        self._stop = True

                self.backend.capture_syslog(
                    self.serial,
                    self.filter_text or None,
                    on_line,
                    limits.should_stop,
                )
                if limits.stop_reason:
                    stop_reason = limits.stop_reason
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(f"syslog 捕获失败：{exc}")
            return

        elapsed = time.time() - start_time
        self.signals.finished.emit(line_count, elapsed, self.local_path, stop_reason)


# 向后兼容旧名称
SyslogWorker = HbLogsWorker
