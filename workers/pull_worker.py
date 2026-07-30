"""带进度反馈的批量文件拉取 Worker（在后台线程运行，通过信号回传主线程）。"""
from __future__ import annotations

import os
import time
from typing import List

from PySide6.QtCore import QObject, Signal

from core.device_backend import DeviceBackend, DeviceError
from core.models import Device


class PullWorkerSignals(QObject):
    scan_status = Signal(str)
    file_started = Signal(str, int, int)          # remote_path, index, total
    progress = Signal(int, int, float, float)      # overall_pct, current_pct, speed_Bps, elapsed_s
    file_finished = Signal(str, bool, str)         # remote_path, success, message
    finished = Signal(int, int, int, float, str)   # total, success, fail, elapsed, local_root
    failed = Signal(str)


class PullWorker:
    def __init__(
        self,
        backend: DeviceBackend,
        device: Device,
        remote_paths: List[str],
        local_root: str,
        bundle_id: str = "",
    ):
        self.backend = backend
        self.device = device
        self.serial = device.serial
        self.remote_paths = remote_paths
        self.local_root = local_root
        self.bundle_id = bundle_id
        self.signals = PullWorkerSignals()
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            self.signals.scan_status.emit("正在扫描远程文件，请稍候...")
            files = self.backend.expand_remote_paths(
                self.serial,
                self.remote_paths,
                progress_cb=lambda msg: self.signals.scan_status.emit(msg),
                bundle_id=self.bundle_id,
            )
        except DeviceError as exc:
            self.signals.failed.emit(str(exc))
            return

        if not files:
            self.signals.failed.emit("未找到可提取的文件（路径为空或不存在）。")
            return

        total_files = len(files)
        total_bytes = sum(f.size or 0 for f in files) or 1
        completed_bytes = 0
        success = 0
        fail = 0
        start_time = time.time()

        try:
            os.makedirs(self.local_root, exist_ok=True)
        except OSError as exc:
            self.signals.failed.emit(f"无法创建保存目录：{exc}")
            return

        for idx, f in enumerate(files, start=1):
            if self._stop:
                break
            local_path = os.path.join(self.local_root, f.rel_path.replace("/", os.sep))
            try:
                os.makedirs(os.path.dirname(local_path) or ".", exist_ok=True)
            except OSError:
                pass
            self.signals.file_started.emit(f.remote_path, idx, total_files)

            try:
                self.backend.pull_file_blocking(
                    self.serial, f.remote_path, local_path, bundle_id=f.bundle_id or self.bundle_id
                )
                ok = os.path.exists(local_path)
            except DeviceError as exc:
                ok = False
                err_msg = str(exc)
            else:
                err_msg = ""

            if ok:
                success += 1
                try:
                    completed_bytes += os.path.getsize(local_path)
                except OSError:
                    completed_bytes += f.size or 0
                self.signals.file_finished.emit(f.remote_path, True, "")
            else:
                fail += 1
                self.signals.file_finished.emit(f.remote_path, False, err_msg or "拉取失败")

            elapsed = time.time() - start_time
            overall_pct = max(0, min(int(completed_bytes / total_bytes * 100), 99))
            speed = completed_bytes / elapsed if elapsed > 0.2 else 0.0
            self.signals.progress.emit(overall_pct, 100 if ok else 0, speed, elapsed)

        elapsed = time.time() - start_time
        overall_pct = 100 if not self._stop else int(completed_bytes / total_bytes * 100)
        self.signals.progress.emit(overall_pct, 100, 0.0, elapsed)
        self.signals.finished.emit(total_files, success, fail, elapsed, self.local_root)
