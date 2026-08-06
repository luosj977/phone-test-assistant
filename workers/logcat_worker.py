"""按应用包名（PID 过滤）实时抓取 logcat 并落盘的 Worker。"""
from __future__ import annotations

import os
import time
from typing import Optional

from PySide6.QtCore import QObject, Signal

from core.device_backend import DeviceBackend
from workers.log_capture_limits import LogCaptureLimits


class LogcatWorkerSignals(QObject):
    line = Signal(str)
    status = Signal(str)
    finished = Signal(int, float, str, str)
    failed = Signal(str)


class LogcatWorker:
    def __init__(
        self,
        backend: DeviceBackend,
        serial: str,
        pid: Optional[str],
        level: str,
        local_path: str,
        max_duration_sec: int = 0,
        max_file_mb: int = 0,
    ):
        self.backend = backend
        self.serial = serial
        self.pid = pid
        self.level = level
        self.local_path = local_path
        self.max_duration_sec = max_duration_sec
        self.max_file_mb = max_file_mb
        self.signals = LogcatWorkerSignals()
        self._stop = False
        self._proc = None

    def stop(self):
        self._stop = True
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    def run(self):
        try:
            os.makedirs(os.path.dirname(self.local_path) or ".", exist_ok=True)
        except OSError as exc:
            self.signals.failed.emit(f"无法创建日志文件目录：{exc}")
            return

        try:
            self._proc = self.backend.build_live_log_popen(self.serial, self.pid, self.level)
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(f"启动 logcat 失败：{exc}")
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
        self.signals.status.emit("正在捕获日志...")
        stdout = self._proc.stdout
        if stdout is None:
            self.signals.failed.emit("logcat 进程未提供输出流。")
            return
        try:
            with open(self.local_path, "w", encoding="utf-8", errors="replace") as f:
                for raw_line in stdout:
                    if limits.should_stop():
                        stop_reason = limits.stop_reason or stop_reason
                        break
                    line = raw_line.rstrip("\n")
                    f.write(line + "\n")
                    f.flush()
                    line_count += 1
                    self.signals.line.emit(line)
                    hit, reason = limits.check_after_line()
                    if hit:
                        stop_reason = reason
                        break
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(f"日志写入异常：{exc}")
            return
        finally:
            if self._proc and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                    self._proc.wait(timeout=3)
                except Exception:
                    try:
                        self._proc.kill()
                    except Exception:
                        pass

        elapsed = time.time() - start_time
        self.signals.finished.emit(line_count, elapsed, self.local_path, stop_reason)
