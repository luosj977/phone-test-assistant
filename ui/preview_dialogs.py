"""图片 / 视频预览对话框。"""
from __future__ import annotations

import os
import threading

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ui.remote_thumbnail_loader import RemoteThumbnailLoader


class ImagePreviewDialog(QDialog):
    def __init__(self, path: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(os.path.basename(path))
        layout = QVBoxLayout(self)

        label = QLabel()
        label.setAlignment(Qt.AlignCenter)
        try:
            pixmap = RemoteThumbnailLoader._load_image_pixmap(path)
        except Exception:
            pixmap = QPixmap()
        if not pixmap.isNull():
            screen = self.screen()
            max_w = int(screen.availableSize().width() * 0.7) if screen else 900
            max_h = int(screen.availableSize().height() * 0.7) if screen else 700
            if pixmap.width() > max_w or pixmap.height() > max_h:
                pixmap = pixmap.scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            label.setPixmap(pixmap)
        else:
            label.setText("无法加载图片预览")
        layout.addWidget(label)

        close_btn = QPushButton("关闭")
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


class VideoPreviewDialog(QDialog):
    """视频预览对话框。自动检测 iOS HEVC 编码并用 ffmpeg 转码为 H.264 后播放。"""

    def __init__(self, path: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(os.path.basename(path))
        self.resize(760, 500)
        self._original_path = path
        self._transcoded_path = None
        self._worker_thread = None
        layout = QVBoxLayout(self)

        self.video_widget = QVideoWidget()
        layout.addWidget(self.video_widget, 1)

        # 转码状态覆盖层（半透明背景 + 提示文字 + 进度条）
        self.status_overlay = QWidget(self.video_widget)
        self.status_overlay.setStyleSheet("background-color: rgba(0, 0, 0, 180);")
        overlay_layout = QVBoxLayout(self.status_overlay)
        overlay_layout.setAlignment(Qt.AlignCenter)
        overlay_layout.setSpacing(12)
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: white; font-size: 16px; background: transparent;")
        self.status_label.setAlignment(Qt.AlignCenter)
        overlay_layout.addWidget(self.status_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedSize(300, 24)
        self.progress_bar.setStyleSheet(
            "QProgressBar { background: #444; border: none; border-radius: 4px;"
            " text-align: center; color: white; font-size: 13px; }"
            "QProgressBar::chunk { background: #4caf50; border-radius: 4px; }"
        )
        overlay_layout.addWidget(self.progress_bar, 0, Qt.AlignCenter)
        self.status_overlay.hide()

        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.player.setVideoOutput(self.video_widget)

        controls = QHBoxLayout()
        self.play_btn = QPushButton("暂停")
        self.play_btn.setObjectName("secondary")
        self.play_btn.clicked.connect(self._toggle_play)
        controls.addWidget(self.play_btn)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.sliderMoved.connect(self.player.setPosition)
        controls.addWidget(self.slider, 1)
        layout.addLayout(controls)

        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(lambda d: self.slider.setRange(0, d))
        self.player.playbackStateChanged.connect(self._on_state_changed)
        self.player.errorOccurred.connect(self._on_error)

        close_btn = QPushButton("关闭")
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

        self._prepare_video(path)

    def _prepare_video(self, path: str):
        """后台检测编码；若需要转码则先转码再播放，否则直接播放。"""
        self.status_label.setText("正在检测视频编码...")
        self.progress_bar.setRange(0, 0)  # 不确定模式
        self.status_overlay.show()
        self._run_worker(self._detect_and_transcode, path)

    def _run_worker(self, target, arg):
        if self._worker_thread and self._worker_thread.is_alive():
            return
        self._worker_thread = threading.Thread(target=target, args=(arg,), daemon=True)
        self._worker_thread.start()

    def _detect_and_transcode(self, path: str):
        """后台线程：检测编码 → 如需转码则转码 → 通知 UI 播放。"""
        try:
            from core.video_transcoder import (
                find_ffmpeg,
                find_ffprobe,
                get_transcoded_path,
                is_cache_valid,
                needs_transcoding,
                transcode_sync,
            )

            if find_ffmpeg() is None or find_ffprobe() is None:
                self._play_direct(path)
                return

            need = needs_transcoding(path)
            if need is not True:
                self._play_direct(path)
                return

            cache_path = get_transcoded_path(path)
            if is_cache_valid(cache_path, path):
                self._play_transcoded(cache_path)
                return

            self._do_transcode(path, cache_path)
        except Exception:
            self._play_direct(path)

    def _do_transcode(self, input_path: str, output_path: str):
        """后台线程：执行转码，通过回调更新进度。"""
        from core.video_transcoder import transcode_sync

        self._progress_callback(0.0)
        ok = transcode_sync(input_path, output_path, self._progress_callback)
        if ok:
            self._play_transcoded(output_path)
        else:
            self._play_direct(input_path)

    def _progress_callback(self, pct: float):
        """从后台线程调用，更新 UI 进度。"""
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(int(pct * 100))
        self.status_label.setText(f"正在转码视频... {int(pct * 100)}%")

    def _play_direct(self, path: str):
        """直接播放原始文件（编码已支持或 ffmpeg 不可用）。"""
        self.status_overlay.hide()
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()

    def _play_transcoded(self, path: str):
        """播放转码后的文件。"""
        self._transcoded_path = path
        self.status_overlay.hide()
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()

    def resizeEvent(self, event):
        """让覆盖层与视频区大小同步。"""
        super().resizeEvent(event)
        self.status_overlay.setGeometry(0, 0, self.video_widget.width(), self.video_widget.height())

    def _toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _on_state_changed(self, state):
        self.play_btn.setText("暂停" if state == QMediaPlayer.PlaybackState.PlayingState else "播放")

    def _on_position(self, pos: int):
        if not self.slider.isSliderDown():
            self.slider.setValue(pos)

    def _on_error(self, *_args):
        self.play_btn.setText("播放失败")
        self.play_btn.setEnabled(False)

    def closeEvent(self, event):
        self.player.stop()
        if self._transcoded_path and os.path.isfile(self._transcoded_path):
            try:
                os.unlink(self._transcoded_path)
            except OSError:
                pass
        super().closeEvent(event)
