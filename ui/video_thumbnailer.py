"""通过 QtMultimedia 异步抓取视频首帧，作为历史记录中的预览缩略图。"""
from __future__ import annotations

from collections import deque
from typing import Optional

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink


class VideoThumbnailer(QObject):
    thumbnail_ready = Signal(str, QPixmap)
    thumbnail_failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._player = QMediaPlayer(self)
        self._sink = QVideoSink(self)
        self._player.setVideoSink(self._sink)
        self._sink.videoFrameChanged.connect(self._on_frame)
        self._player.errorOccurred.connect(self._on_error)
        self._queue: deque[str] = deque()
        self._current: Optional[str] = None
        self._timeout_timer = QTimer(self)
        self._timeout_timer.setSingleShot(True)
        self._timeout_timer.timeout.connect(self._on_timeout)

    def request(self, path: str):
        self._queue.append(path)
        if self._current is None:
            self._process_next()

    def _process_next(self):
        if not self._queue:
            self._current = None
            return
        self._current = self._queue.popleft()
        try:
            self._player.setSource(QUrl.fromLocalFile(self._current))
            self._player.play()
            self._timeout_timer.start(4000)
        except Exception:
            failed = self._current
            self._current = None
            self.thumbnail_failed.emit(failed)
            self._process_next()

    def _on_frame(self, frame):
        if not self._current or not frame.isValid():
            return
        image = frame.toImage()
        if image.isNull():
            return
        pixmap = QPixmap.fromImage(image)
        self._timeout_timer.stop()
        self._player.pause()
        path = self._current
        self._current = None
        self.thumbnail_ready.emit(path, pixmap)
        self._process_next()

    def _on_error(self, *_args):
        if self._current:
            self._timeout_timer.stop()
            failed = self._current
            self._current = None
            self._player.stop()
            self.thumbnail_failed.emit(failed)
            self._process_next()

    def _on_timeout(self):
        if self._current:
            failed = self._current
            self._current = None
            self._player.stop()
            self.thumbnail_failed.emit(failed)
            self._process_next()
