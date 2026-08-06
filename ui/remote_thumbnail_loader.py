"""远程图片缩略图：可见区优先、串行 1 in-flight；前缀/缓存优先于整图 pull。"""
from __future__ import annotations

import io
import os
import threading
from collections import deque
from typing import Set

from PySide6.QtCore import QObject, QSize, Qt, Signal, Slot
from PySide6.QtGui import QImage, QImageReader, QPixmap

from core.adb_manager import guess_file_type
from core.device_backend import DeviceBackend

_THUMB_EDGE = 240
_PREFIX_BYTES = 384 * 1024


def _save_jpeg(image: QImage, path: str) -> None:
    image.save(path, "JPEG", quality=80)  # type: ignore[call-arg]


class RemoteThumbnailLoader(QObject):
    thumbnail_ready = Signal(str, QPixmap)
    thumbnail_failed = Signal(str)
    _image_ready = Signal(str, QImage)
    _work_failed = Signal(str)

    def __init__(self, backend: DeviceBackend, serial: str, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.serial = serial
        self._queue: deque[str] = deque()
        self._pending: Set[str] = set()
        self._done: Set[str] = set()
        self._lock = threading.Lock()
        self._busy = False
        self.images_only = True
        self._generation = 0

        self._image_ready.connect(self._on_image_ready, Qt.ConnectionType.QueuedConnection)
        self._work_failed.connect(self._on_work_failed, Qt.ConnectionType.QueuedConnection)

    def set_backend(self, backend: DeviceBackend, serial: str):
        self.backend = backend
        self.serial = serial
        self.cancel_all()

    def request(self, remote_path: str):
        self.prioritize([remote_path])

    def request_many(self, paths: list[str]):
        self.prioritize(paths)

    def prioritize(self, paths: list[str]):
        """只保留当前可见路径；串行一张张加载。滚走的任务直接丢弃。"""
        if self.images_only:
            paths = [p for p in paths if guess_file_type(p) == "image"]
        else:
            paths = [p for p in paths if guess_file_type(p) in ("image", "video")]
        with self._lock:
            keep = set(paths)
            in_flight = {p for p in self._pending if p not in self._queue}
            new_q: deque[str] = deque()
            seen: Set[str] = set()
            for p in self._queue:
                if p in keep and p not in seen:
                    new_q.append(p)
                    seen.add(p)
                else:
                    self._pending.discard(p)
            for p in paths:
                if p in self._done or p in seen or p in in_flight:
                    continue
                self._pending.add(p)
                new_q.append(p)
                seen.add(p)
            self._queue = new_q
            should_start = not self._busy and bool(self._queue)
            if should_start:
                self._busy = True
        if should_start:
            self._process_next()

    def cancel_all(self):
        with self._lock:
            self._generation += 1
            self._queue.clear()
            self._pending.clear()

    def reset_cache(self):
        with self._lock:
            self._generation += 1
            self._queue.clear()
            self._pending.clear()
            self._done.clear()

    @staticmethod
    def _qimage_from_pillow(img) -> QImage:
        rgb = img.convert("RGB")
        return QImage(
            rgb.tobytes(),
            rgb.width,
            rgb.height,
            rgb.width * 3,
            QImage.Format.Format_RGB888,
        ).copy()

    @staticmethod
    def _is_truncated_thumb(image: QImage) -> bool:
        """检查缩略图底部是否因截断而大量填充黑色像素。"""
        w, h = image.width(), image.height()
        if w <= 0 or h <= 0:
            return True
        # 从底部向上采样 3 行，跳过纯黑列
        black_count = 0
        total = 0
        for y in range(max(0, h - 3), h):
            for x in range(0, w, max(1, w // 10)):
                rgb = image.pixel(x, y)
                r = (rgb >> 16) & 0xFF
                g = (rgb >> 8) & 0xFF
                b = rgb & 0xFF
                if r < 5 and g < 5 and b < 5:
                    black_count += 1
                total += 1
        return black_count >= total * 0.8 if total > 0 else True

    @classmethod
    def _decode_thumb_from_bytes(cls, data: bytes) -> QImage:
        from PIL import Image, ImageFile

        ImageFile.LOAD_TRUNCATED_IMAGES = True
        img = Image.open(io.BytesIO(data))
        try:
            raw = getattr(img, "info", {}).get("thumbnail")
            if raw:
                thumb = Image.open(io.BytesIO(raw))
                thumb.thumbnail((_THUMB_EDGE, _THUMB_EDGE), Image.Resampling.LANCZOS)
                return cls._qimage_from_pillow(thumb)
        except Exception:
            pass

        # 如果图像尺寸很大而前缀数据很小，截断概率极高 → 直接回退完整 pull
        if img.width * img.height > 1_000_000 and len(data) < 500 * 1024:
            return QImage()

        img.thumbnail((_THUMB_EDGE, _THUMB_EDGE), Image.Resampling.LANCZOS)
        qimg = cls._qimage_from_pillow(img)
        if cls._is_truncated_thumb(qimg):
            return QImage()
        return qimg

    @classmethod
    def _decode_thumb_from_file(cls, local_path: str) -> QImage:
        reader = QImageReader(local_path)
        size = reader.size()
        if size.isValid() and (size.width() > _THUMB_EDGE or size.height() > _THUMB_EDGE):
            if size.width() >= size.height():
                scaled = QSize(
                    _THUMB_EDGE,
                    max(1, int(_THUMB_EDGE * size.height() / size.width())),
                )
            else:
                scaled = QSize(
                    max(1, int(_THUMB_EDGE * size.width() / size.height())),
                    _THUMB_EDGE,
                )
            reader.setScaledSize(scaled)
        image = reader.read()
        if not image.isNull():
            return image

        ext = os.path.splitext(local_path)[1].lower()
        if ext in (".heic", ".heif"):
            try:
                import pillow_heif
                pillow_heif.register_heif_opener()
            except ImportError as exc:
                raise RuntimeError("HEIC 缩略图需要安装 pillow-heif") from exc
        from PIL import Image

        img = Image.open(local_path)
        img.thumbnail((_THUMB_EDGE, _THUMB_EDGE), Image.Resampling.LANCZOS)
        return cls._qimage_from_pillow(img)

    @classmethod
    def _load_image_via_pillow(cls, local_path: str, max_edge: int | None) -> QImage:
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except ImportError:
            pass
        from PIL import Image

        img = Image.open(local_path).convert("RGB")
        if max_edge:
            img.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
        return cls._qimage_from_pillow(img)

    @classmethod
    def _load_image_pixmap(cls, local_path: str) -> QPixmap:
        image = QImage(local_path)
        if image.isNull():
            image = cls._load_image_via_pillow(local_path, max_edge=None)
        if image.isNull():
            return QPixmap()
        return QPixmap.fromImage(image)

    def _load_video_thumb(self, remote_path: str) -> QImage:
        from core.video_transcoder import find_ffmpeg, extract_video_frame

        if find_ffmpeg() is None:
            raise RuntimeError("视频缩略图需要 ffmpeg")

        backend = self.backend
        serial = self.serial

        # 检查缓存
        thumb_path = None
        if hasattr(backend, "thumb_cache_path"):
            thumb_path = backend.thumb_cache_path(serial, remote_path)
            if thumb_path and os.path.isfile(thumb_path) and os.path.getsize(thumb_path) > 0:
                image = self._decode_thumb_from_file(thumb_path)
                if not image.isNull():
                    return image

        # 拉取视频到本地缓存
        local_path = backend.pull_to_cache(serial, remote_path)

        # 用 ffmpeg 提取帧

        frame_path = os.path.join(
            os.path.dirname(local_path),
            f"_vf_{os.path.splitext(os.path.basename(remote_path))[0]}.jpg",
        )
        if extract_video_frame(local_path, frame_path, edge=_THUMB_EDGE):
            image = QImage(frame_path)
            if image.isNull():
                image = self._decode_thumb_from_file(frame_path)
            if not image.isNull():
                if thumb_path:
                    _save_jpeg(image, thumb_path)
                # 清理临时帧文件
                try:
                    os.unlink(frame_path)
                except OSError:
                    pass
                return image
            try:
                os.unlink(frame_path)
            except OSError:
                pass

        raise RuntimeError("视频缩略图生成失败")

    def _load_one(self, remote_path: str) -> QImage:
        backend = self.backend
        serial = self.serial
        ext = os.path.splitext(remote_path)[1].lower()

        # 视频缩略图走 ffmpeg 路径
        if guess_file_type(remote_path) == "video":
            return self._load_video_thumb(remote_path)

        # 图片缩略图
        thumb_path = None
        if hasattr(backend, "thumb_cache_path"):
            thumb_path = backend.thumb_cache_path(serial, remote_path)
            if thumb_path and os.path.isfile(thumb_path) and os.path.getsize(thumb_path) > 0:
                image = self._decode_thumb_from_file(thumb_path)
                if not image.isNull():
                    return image

        # HEIC/HEIF 前缀通常无法解码，直接整文件（仍缩放到 thumb）
        use_prefix = ext not in (".heic", ".heif") and hasattr(backend, "read_remote_prefix")
        if use_prefix:
            try:
                data = backend.read_remote_prefix(serial, remote_path, _PREFIX_BYTES)
                image = self._decode_thumb_from_bytes(data)
                if not image.isNull():
                    if thumb_path:
                        _save_jpeg(image, thumb_path)
                    return image
            except Exception:
                pass

        local_path = backend.pull_to_cache(serial, remote_path)
        image = self._decode_thumb_from_file(local_path)
        if image.isNull():
            raise RuntimeError("图片解码失败")
        if thumb_path:
            _save_jpeg(image, thumb_path)
        return image

    def _process_next(self):
        with self._lock:
            if not self._queue:
                self._busy = False
                return
            remote_path = self._queue.popleft()
            self._busy = True
            gen = self._generation

        def work():
            try:
                ftype = guess_file_type(remote_path)
                if ftype not in ("image", "video"):
                    raise RuntimeError("仅支持图片/视频缩略图")
                image = self._load_one(remote_path)
                with self._lock:
                    stale = gen != self._generation
                if stale:
                    self._work_failed.emit(remote_path)
                    return
                self._image_ready.emit(remote_path, image)
            except Exception:
                self._work_failed.emit(remote_path)

        threading.Thread(target=work, daemon=True).start()

    @Slot(str, QImage)
    def _on_image_ready(self, remote_path: str, image: QImage):
        with self._lock:
            self._pending.discard(remote_path)
            self._done.add(remote_path)
        if not image.isNull():
            self.thumbnail_ready.emit(remote_path, QPixmap.fromImage(image))
        else:
            self.thumbnail_failed.emit(remote_path)
        self._process_next()

    @Slot(str)
    def _on_work_failed(self, remote_path: str):
        with self._lock:
            self._pending.discard(remote_path)
        self.thumbnail_failed.emit(remote_path)
        self._process_next()

