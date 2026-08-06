# -*- coding: utf-8 -*-
"""带进度反馈的批量文件拉取 Worker，支持并行拉取 + 并行转码。"""
from __future__ import annotations

import concurrent.futures
import os
import time
from typing import List

from PySide6.QtCore import QObject, Signal

from core.device_backend import DeviceBackend, DeviceError
from core.models import Device, RemoteFile


class PullWorkerSignals(QObject):
    scan_status = Signal(str)
    file_started = Signal(str, int, int)
    progress = Signal(int, int, float, float)
    file_finished = Signal(str, bool, str)
    finished = Signal(int, int, int, float, str)
    failed = Signal(str)
    phase_changed = Signal(str)
    transcode_progress = Signal(str, float)


class PullWorker:
    def __init__(self, backend, device, remote_paths, local_root, bundle_id="", auto_transcode=True, video_codec="h264", transcode_quality="balanced"):
        self.backend = backend
        self.device = device
        self.serial = device.serial
        self.remote_paths = remote_paths
        self.local_root = local_root
        self.bundle_id = bundle_id
        self.auto_transcode = auto_transcode
        self.video_codec = video_codec
        self.transcode_quality = transcode_quality
        self.signals = PullWorkerSignals()
        self._stop = False
        self._pull_results = []

    def stop(self):
        self._stop = True

    def _local_export_path(self, f: RemoteFile) -> str:
        """导出到目标目录根下，仅保留文件名（不保留远程目录结构）。"""
        name = os.path.basename(f.rel_path.replace("/", os.sep))
        base, ext = os.path.splitext(name)
        candidate = os.path.join(self.local_root, name)
        if not os.path.exists(candidate):
            return candidate
        n = 1
        while True:
            candidate = os.path.join(self.local_root, f"{base}_{n}{ext}")
            if not os.path.exists(candidate):
                return candidate
            n += 1

    def _pull_one(self, f, idx, total):
        local_path = self._local_export_path(f)
        self.signals.file_started.emit(f.remote_path, idx, total)
        try:
            self.backend.pull_file_blocking(self.serial, f.remote_path, local_path, bundle_id=f.bundle_id or self.bundle_id)
            ok = os.path.exists(local_path) and os.path.getsize(local_path) > 0
        except DeviceError as exc:
            return False, str(exc), local_path
        if ok and self.device.platform == "ios":
            ok, local_path, err = self._maybe_convert_heic(local_path)
            if not ok:
                return False, err, local_path
        return ok, "", local_path

    @staticmethod
    def _maybe_convert_heic(local_path: str):
        ext = os.path.splitext(local_path)[1].lower()
        if ext not in (".heic", ".heif"):
            return True, local_path, ""
        jpg_path = os.path.splitext(local_path)[0] + ".jpg"
        try:
            import pillow_heif
            from PIL import Image

            pillow_heif.register_heif_opener()
            with Image.open(local_path) as img:
                img.convert("RGB").save(jpg_path, "JPEG", quality=92)
            try:
                os.remove(local_path)
            except OSError:
                pass
            return True, jpg_path, ""
        except Exception as exc:
            return True, local_path, str(exc)

    @staticmethod
    def _finalize_transcoded_export(original_path: str, transcoded_path: str) -> str:
        """转码成功后用 Windows 可播放的 .mp4 替换原始 HEVC 文件。"""
        try:
            os.remove(original_path)
        except OSError:
            pass
        final_path = os.path.splitext(original_path)[0] + ".mp4"
        if os.path.normcase(transcoded_path) == os.path.normcase(final_path):
            return final_path
        try:
            os.replace(transcoded_path, final_path)
            return final_path
        except OSError:
            return transcoded_path

    def _should_transcode_export(self, local_path: str) -> bool:
        from core.video_transcoder import is_windows_compatible_h264, needs_transcoding

        if self.video_codec == "original":
            return False
        if self.device.platform == "ios":
            return not is_windows_compatible_h264(local_path)
        need = needs_transcoding(local_path)
        return need is not False

    def _transcode_one(self, f, local_path):
        from core.adb_manager import guess_file_type
        from core.video_transcoder import (
            find_ffmpeg,
            get_export_transcode_path,
            is_cache_valid,
            is_windows_compatible_h264,
            transcode_sync,
        )
        if guess_file_type(f.remote_path) != "video":
            return True, local_path, ""
        if not self._should_transcode_export(local_path):
            return True, local_path, ""
        if find_ffmpeg() is None:
            return False, local_path, "未找到 ffmpeg，HEVC 视频无法转码为 H.264"
        export_codec = "h264" if self.device.platform == "ios" else self.video_codec
        if export_codec == "original":
            return True, local_path, ""
        export_path = get_export_transcode_path(local_path)
        if is_cache_valid(export_path, local_path) and is_windows_compatible_h264(export_path):
            final_path = self._finalize_transcoded_export(local_path, export_path)
            return True, final_path, ""

        def progress_cb(pct):
            self.signals.transcode_progress.emit(f.remote_path, pct)

        ok = transcode_sync(
            local_path,
            export_path,
            progress_cb,
            codec=export_codec,
            preset=self.transcode_quality,
        )
        if ok and is_windows_compatible_h264(export_path):
            final_path = self._finalize_transcoded_export(local_path, export_path)
            return True, final_path, ""
        if ok:
            try:
                os.remove(export_path)
            except OSError:
                pass
        return False, local_path, "转码失败，保留原始 HEVC 文件"

    def run(self):
        try:
            self.signals.scan_status.emit("正在扫描远程文件，请稍候...")
            files = self.backend.expand_remote_paths(self.serial, self.remote_paths, progress_cb=lambda msg: self.signals.scan_status.emit(msg), bundle_id=self.bundle_id)
        except DeviceError as exc:
            self.signals.failed.emit(str(exc))
            return
        if not files:
            self.signals.failed.emit("未找到可提取的文件。")
            return
        total_files = len(files)
        total_bytes = sum(f.size or 0 for f in files) or 1
        success = 0
        fail = 0
        start_time = time.time()
        try:
            os.makedirs(self.local_root, exist_ok=True)
        except OSError as exc:
            self.signals.failed.emit(f"无法创建保存目录：{exc}")
            return
        pull_workers = 1 if self.device.platform == "ios" else 4
        # Phase 1: 拉取（iOS AFC 串行，Android 并行）
        self.signals.phase_changed.emit("pull")
        completed_bytes = 0
        self._pull_results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=pull_workers) as pool:
            fut_to_f = {pool.submit(self._pull_one, f, i + 1, total_files): f for i, f in enumerate(files)}
            for fut in concurrent.futures.as_completed(fut_to_f):
                if self._stop:
                    pool.shutdown(wait=False, cancel_futures=True)
                    break
                f = fut_to_f[fut]
                try:
                    ok, err_msg, local_path = fut.result()
                except Exception as exc:
                    ok, err_msg, local_path = False, str(exc), ""
                if ok:
                    success += 1
                    self._pull_results.append((f, local_path))
                    try:
                        completed_bytes += os.path.getsize(local_path)
                    except OSError:
                        completed_bytes += f.size or 0
                    self.signals.file_finished.emit(f.remote_path, True, "")
                else:
                    fail += 1
                    self.signals.file_finished.emit(f.remote_path, False, err_msg or "拉取失败")
                elapsed = time.time() - start_time
                overall_pct = max(0, min(int(completed_bytes / total_bytes * 50), 49))
                speed = completed_bytes / elapsed if elapsed > 0.2 else 0.0
                self.signals.progress.emit(overall_pct, 100 if ok else 0, speed, elapsed)
        if self._stop:
            elapsed = time.time() - start_time
            pct = int(completed_bytes / total_bytes * 50) if total_bytes else 0
            self.signals.progress.emit(pct, 100, 0.0, elapsed)
            self.signals.finished.emit(total_files, success, fail, elapsed, self.local_root)
            return
        # Phase 2: 并行转码
        if not self.auto_transcode:
            elapsed = time.time() - start_time
            self.signals.progress.emit(100, 100, 0.0, elapsed)
            self.signals.finished.emit(total_files, success, fail, elapsed, self.local_root)
            return
        video_files = [(f, lp) for f, lp in self._pull_results if self._is_video(f.remote_path)]
        if not video_files:
            elapsed = time.time() - start_time
            self.signals.progress.emit(100, 100, 0.0, elapsed)
            self.signals.finished.emit(total_files, success, fail, elapsed, self.local_root)
            return
        self.signals.phase_changed.emit("transcode")
        transcode_count = len(video_files)
        transcode_done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            fut_map = {pool.submit(self._transcode_one, f, lp): (f, lp) for f, lp in video_files}
            for fut in concurrent.futures.as_completed(fut_map):
                if self._stop:
                    pool.shutdown(wait=False, cancel_futures=True)
                    break
                f, local_path = fut_map[fut]
                try:
                    ok, new_path, err_msg = fut.result()
                except Exception as exc:
                    ok, new_path, err_msg = False, local_path, str(exc)
                transcode_done += 1
                if ok:
                    self.signals.file_finished.emit(f.remote_path, True, "")
                else:
                    fail += 1
                    self.signals.file_finished.emit(f.remote_path, False, err_msg or "转码失败")
                elapsed = time.time() - start_time
                pct = 50 + int(transcode_done / max(transcode_count, 1) * 50)
                self.signals.progress.emit(min(pct, 99), int(transcode_done / max(transcode_count, 1) * 100), 0.0, elapsed)
        self.signals.phase_changed.emit("done")
        elapsed = time.time() - start_time
        self.signals.progress.emit(100, 100, 0.0, elapsed)
        self.signals.finished.emit(total_files, success, fail, elapsed, self.local_root)

    @staticmethod
    def _is_video(remote_path):
        from core.adb_manager import guess_file_type
        return guess_file_type(remote_path) == "video"
