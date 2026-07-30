"""按应用包名（PID 过滤）实时抓取 logcat 并落盘的 Worker。"""
from __future__ import annotations

import os
import time
from typing import Optional

from PySide6.QtCore import QObject, Signal

from core.device_backend import DeviceBackend


class LogcatWorkerSignals(QObject):
    line = Signal(str)
    status = Signal(str)
    finished = Signal(int, float, str)   # line_count, elapsed_s, local_path
    failed = Signal(str)


class LogcatWorker:
    def __init__(
        self,
        backend: DeviceBackend,
        serial: str,
        pid: Optional[str],
        level: str,
        local_path: str,
    ):
        self.backend = backend
        self.serial = serial
        self.pid = pid
        self.level = level
        self.local_path = local_path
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
        self.signals.status.emit("正在捕获日志...")
        try:
            with open(self.local_path, "w", encoding="utf-8", errors="replace") as f:
                for raw_line in self._proc.stdout:
                    if self._stop:
                        break
                    line = raw_line.rstrip("\n")
                    f.write(line + "\n")
                    f.flush()
                    line_count += 1
                    self.signals.line.emit(line)
        except Exception as exc:  # noqa: BLE001
            self.signals.failed.emit(f"日志写入异常：{exc}")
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
        self.signals.finished.emit(line_count, elapsed, self.local_path)
