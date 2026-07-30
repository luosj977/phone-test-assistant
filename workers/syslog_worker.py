"""iOS App 沙盒 HbLogs 实时 tail Worker。"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QObject, Signal

from core.ios_manager import IosBackend


class SyslogWorkerSignals(QObject):
    line = Signal(str)
    status = Signal(str)
    finished = Signal(int, float, str)
    failed = Signal(str)


class SyslogWorker:
    def __init__(
        self,
        backend: IosBackend,
        serial: str,
        bundle_id: str,
        filter_text: str,
        local_path: str,
    ):
        self.backend = backend
        self.serial = serial
        self.bundle_id = bundle_id
        self.filter_text = filter_text
        self.local_path = local_path
        self.signals = SyslogWorkerSignals()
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
        self.signals.status.emit(f"正在实时读取 {self.bundle_id} 的 HbLogs...")

        try:
            with open(self.local_path, "w", encoding="utf-8", errors="replace") as f:
                def on_line(line: str):
                    nonlocal line_count
                    f.write(line + "\n")
                    f.flush()
                    line_count += 1
                    self.signals.line.emit(line)

                self.backend.capture_app_logs(
                    self.serial,
                    self.bundle_id,
                    self.filter_text or None,
                    on_line,
                    lambda: self._stop,
                )
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(f"App 沙盒日志捕获失败：{exc}")
            return

        elapsed = time.time() - start_time
        self.signals.finished.emit(line_count, elapsed, self.local_path)
