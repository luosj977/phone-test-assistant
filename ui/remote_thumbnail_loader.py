"""远程文件缩略图异步加载：从手机 pull 到缓存后生成预览图。"""
from __future__ import annotations

import threading
from collections import deque
from typing import Optional, Set

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QPixmap

from core.adb_manager import guess_file_type
from core.device_backend import DeviceBackend
from ui.video_thumbnailer import VideoThumbnailer


class RemoteThumbnailLoader(QObject):
    thumbnail_ready = Signal(str, QPixmap)   # remote_path, pixmap
    thumbnail_failed = Signal(str)           # remote_path

    def __init__(self, backend: DeviceBackend, serial: str, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.serial = serial
        self._queue: deque[str] = deque()
        self._pending: Set[str] = set()
        self._lock = threading.Lock()
        self._video_thumb = VideoThumbnailer(self)
        self._video_thumb.thumbnail_ready.connect(self._on_video_thumb)
        self._video_thumb.thumbnail_failed.connect(self._on_video_failed)
        self._video_remote: dict[str, str] = {}

    def set_backend(self, backend: DeviceBackend, serial: str):
        self.backend = backend
        self.serial = serial
        with self._lock:
            self._queue.clear()
            self._pending.clear()
        self._video_remote.clear()

    def request(self, remote_path: str):
        with self._lock:
            if remote_path in self._pending:
                return
            self._pending.add(remote_path)
            self._queue.append(remote_path)
        if len(self._queue) == 1:
            self._process_next()

    def cancel_all(self):
        with self._lock:
            self._queue.clear()
            self._pending.clear()

    def _process_next(self):
        with self._lock:
            if not self._queue:
                return
            remote_path = self._queue.popleft()

        def work():
            try:
                local_path = self.backend.pull_to_cache(self.serial, remote_path)
                kind = guess_file_type(remote_path)
                if kind == "image":
                    pixmap = QPixmap(local_path)
                    if pixmap.isNull():
                        raise RuntimeError("无法加载图片")
                    return remote_path, pixmap, None
                if kind == "video":
                    return remote_path, None, local_path
                raise RuntimeError("非媒体文件")
            except Exception as exc:  # noqa: BLE001
                return remote_path, None, exc

        threading.Thread(target=self._run_work, args=(work,), daemon=True).start()

    def _run_work(self, work):
        remote_path, pixmap, extra = work()
        if isinstance(extra, Exception):
            with self._lock:
                self._pending.discard(remote_path)
            self.thumbnail_failed.emit(remote_path)
            self._schedule_next()
            return
        if pixmap is not None:
            with self._lock:
                self._pending.discard(remote_path)
            self.thumbnail_ready.emit(remote_path, pixmap)
            self._schedule_next()
            return
        if isinstance(extra, str):
            self._video_remote[extra] = remote_path
            self._video_thumb.request(extra)

    def _on_video_thumb(self, local_path: str, pixmap: QPixmap):
        remote_path = self._video_remote.pop(local_path, "")
        if remote_path:
            with self._lock:
                self._pending.discard(remote_path)
            self.thumbnail_ready.emit(remote_path, pixmap)
        self._schedule_next()

    def _on_video_failed(self, local_path: str):
        remote_path = self._video_remote.pop(local_path, "")
        if remote_path:
            with self._lock:
                self._pending.discard(remote_path)
            self.thumbnail_failed.emit(remote_path)
        self._schedule_next()

    def _schedule_next(self):
        with self._lock:
            has_more = bool(self._queue)
        if has_more:
            self._process_next()
