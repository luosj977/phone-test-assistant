"""文件管理标签页：左侧目录树 + 右侧媒体相册 / 文件列表。"""
from __future__ import annotations

import os
import subprocess
import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
    QCheckBox,
)

from core.adb_manager import guess_file_type
from core.browse_roots import browse_roots, resolve_default_root
from core.device_backend import MediaKind
from core.models import RemoteEntry
from core.state import AppState
from ui.components.animated_progress_panel import AnimatedProgressPanel
from ui.components.collapsible_frame import CollapsibleFrame
from ui.components.file_list_panel import FileListPanel
from ui.components.file_tree_panel import FileTreePanel
from ui.components.media_gallery import MediaGallery
from ui.components.save_dir_picker import SaveDirPicker
from ui.components.side_nav_rail import SideNavRail
from ui.preview_dialogs import ImagePreviewDialog, VideoPreviewDialog
from ui.remote_thumbnail_loader import RemoteThumbnailLoader
from workers.async_task import run_async
from workers.pull_worker import PullWorker

ANDROID_PATH_PREFIXES = ("/sdcard", "/storage", "/mnt")
IOS_DCIM_ROOT = "/DCIM"


class MediaTab(QWidget):
    """文件管理工作区（类名保留 MediaTab 以兼容 MainWindow 引用）。"""

    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self._pending_listing: list[RemoteEntry] = []
        self.state = state
        self._tasks = []
        self.current_path = ""
        self.work_root = ""
        self.worker: PullWorker | None = None
        self._view_mode = "images"  # images | folders
        self._last_entries: list[RemoteEntry] = []
        self._last_device_key: tuple | None = None
        self._navigating_default = False
        self._nav_expanded = True
        self._nav_expanded_width = 240
        self._build_ui()
        self.state.current_device_changed.connect(self._on_device_changed)
        self.state.devices_updated.connect(self._on_devices_updated)

    def _platform_key(self) -> str:
        return "ios" if self.state.is_ios() else "android"

    def _device_model(self) -> str:
        dev = self.state.get_current_device()
        return (dev.model if dev else "") or ""

    def refresh_shortcuts_from_settings(self):
        """设置页修改媒体快捷目录后的回调；新 UI 无快捷按钮，一键提取会即时读配置。"""
        return
    def _default_path(self) -> str:
        return resolve_default_root(self._platform_key(), self._device_model())

    @staticmethod
    def _is_android_path(path: str) -> bool:
        norm = (path or "").strip()
        return any(norm.startswith(prefix) for prefix in ANDROID_PATH_PREFIXES)

    def _resolve_browse_path(self, serial: str, preferred: str = "") -> str:
        backend = self.state.get_backend()
        path = (preferred or self._default_path()).strip() or self._default_path()
        if self.state.is_ios():
            if self._is_android_path(path):
                path = IOS_DCIM_ROOT
            try:
                entries = backend.list_dir(serial, IOS_DCIM_ROOT)
            except Exception:
                return path
            if path.rstrip("/") == IOS_DCIM_ROOT:
                for entry in entries:
                    if entry.is_dir and not entry.name.startswith("."):
                        return entry.full_path
        return path

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 6)
        layout.setSpacing(6)

        # 工具栏（右上角：折叠目录）——默认无强调色
        toolbar = QHBoxLayout()
        self.latest_shot_btn = QPushButton("一键提取最新截图")
        self.latest_shot_btn.setObjectName("ghost")
        self.latest_shot_btn.clicked.connect(lambda: self._pull_recent("screenshot"))
        toolbar.addWidget(self.latest_shot_btn)
        self.latest_rec_btn = QPushButton("一键提取最新录屏")
        self.latest_rec_btn.setObjectName("ghost")
        self.latest_rec_btn.clicked.connect(lambda: self._pull_recent("recording"))
        toolbar.addWidget(self.latest_rec_btn)
        toolbar.addSpacing(12)
        refresh_btn = QPushButton("刷新")
        refresh_btn.setObjectName("ghost")
        refresh_btn.clicked.connect(self._refresh_current)
        toolbar.addWidget(refresh_btn)
        toolbar.addStretch(1)
        self.nav_toggle_btn = QPushButton("‹ 折叠目录")
        self.nav_toggle_btn.setObjectName("ghost")
        self.nav_toggle_btn.setToolTip("折叠左侧根目录与目录树")
        self.nav_toggle_btn.clicked.connect(self._toggle_nav)
        toolbar.addWidget(self.nav_toggle_btn)
        layout.addLayout(toolbar)

        # 主分割：树 / 竖条 | 右侧内容
        self.main_split = QSplitter(Qt.Horizontal)
        self.tree_panel = FileTreePanel(self._list_dirs_for_tree)
        self.tree_panel.setMinimumWidth(180)
        self.tree_panel.setMaximumWidth(380)
        self.tree_panel.directory_selected.connect(self._on_tree_directory)

        self.nav_rail = SideNavRail()
        self.nav_rail.expand_clicked.connect(lambda: self._set_nav_expanded(True))
        self.nav_rail.hide()

        self.nav_host = QWidget()
        self.nav_host_layout = QVBoxLayout(self.nav_host)
        self.nav_host_layout.setContentsMargins(0, 0, 0, 0)
        self.nav_host_layout.setSpacing(0)
        self.nav_host_layout.addWidget(self.tree_panel, 1)
        self.nav_host_layout.addWidget(self.nav_rail, 1)
        self.main_split.addWidget(self.nav_host)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        # 与左侧分割线拉开间距，避免文字贴边
        right_layout.setContentsMargins(14, 0, 4, 0)
        right_layout.setSpacing(8)

        self.path_label = QLabel("当前目录：—")
        self.path_label.setObjectName("hint")
        right_layout.addWidget(self.path_label)

        self.gallery = MediaGallery()
        self.gallery.selection_changed.connect(self._update_batch_label)
        self.gallery.preview_requested.connect(self._on_preview)
        self.gallery.thumbs_needed.connect(self._on_thumbs_needed)
        self.images_frame = CollapsibleFrame("图片", self.gallery)
        self.images_frame.activated.connect(lambda: self._set_view_mode("images"))
        self.images_sel_label = QLabel("")
        self.images_sel_label.setObjectName("hint")
        self.images_frame.set_header_actions(self._make_select_actions("images"))
        right_layout.addWidget(self.images_frame, 1)

        self.file_list = FileListPanel()
        self.file_list.selection_changed.connect(self._update_batch_label)
        self.file_list.open_directory.connect(self.navigate_to)
        self.file_list.extract_requested.connect(self._on_extract_one)
        self.file_list.preview_requested.connect(self._on_preview)
        self.folders_frame = CollapsibleFrame("文件夹", self.file_list)
        self.folders_frame.activated.connect(lambda: self._set_view_mode("folders"))
        self.folders_sel_label = QLabel("")
        self.folders_sel_label.setObjectName("hint")
        self.folders_frame.set_header_actions(self._make_select_actions("folders"))
        right_layout.addWidget(self.folders_frame, 0)

        self.main_split.addWidget(right)
        self.main_split.setStretchFactor(0, 0)
        self.main_split.setStretchFactor(1, 1)
        self.main_split.setSizes([240, 760])
        self.main_split.setHandleWidth(3)
        layout.addWidget(self.main_split, 1)

        self.images_frame.set_expanded(True, animate=False)
        self.folders_frame.set_expanded(False, animate=False)

        # 提取 Frame：仅「提取选中项」使用强调色
        extract_frame = QFrame()
        extract_frame.setObjectName("extractFrame")
        extract_layout = QVBoxLayout(extract_frame)
        extract_layout.setContentsMargins(10, 8, 10, 8)
        extract_layout.setSpacing(6)

        extract_title_row = QHBoxLayout()
        extract_title_row.setSpacing(12)
        extract_title = QLabel("提取文件")
        extract_title.setObjectName("extractFrameTitle")
        extract_title_row.addWidget(extract_title)
        self.batch_label = QLabel("未选择")
        self.batch_label.setObjectName("hint")
        extract_title_row.addWidget(self.batch_label)
        extract_title_row.addStretch(1)
        extract_layout.addLayout(extract_title_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.extract_btn = QPushButton("提取选中项")
        self.extract_btn.setObjectName("primary")
        self.extract_btn.clicked.connect(self._start_pull_selected)
        action_row.addWidget(self.extract_btn)
        self.extract_folder_btn = QPushButton("提取当前目录")
        self.extract_folder_btn.setObjectName("ghost")
        self.extract_folder_btn.clicked.connect(self._start_pull_current_folder)
        action_row.addWidget(self.extract_folder_btn)
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setObjectName("ghost")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_pull)
        action_row.addWidget(self.stop_btn)
        self.chk_transcode = QCheckBox("视频自动转码")
        self.chk_transcode.setChecked(True)
        action_row.addWidget(self.chk_transcode)
        action_row.addStretch(1)
        extract_layout.addLayout(action_row)

        self.save_picker = SaveDirPicker("保存到本地：", self.state.get_platform_save_dir())
        self.save_picker.path_changed.connect(self.state.set_platform_save_dir)
        extract_layout.addWidget(self.save_picker)

        self.transfer = AnimatedProgressPanel()
        extract_layout.addWidget(self.transfer)
        layout.addWidget(extract_frame)

        backend = self.state.registry.android
        serial = self.state.current_serial or ""
        self.thumb_loader = RemoteThumbnailLoader(backend, serial, self)
        self.thumb_loader.images_only = False
        self.thumb_loader.thumbnail_ready.connect(self._on_thumb_ready)
        self.thumb_loader.thumbnail_failed.connect(self._on_thumb_failed)

    def _toggle_nav(self):
        self._set_nav_expanded(not self._nav_expanded)

    def _set_nav_expanded(self, expanded: bool):
        self._nav_expanded = expanded
        sizes = self.main_split.sizes()
        total = sum(sizes) or 1000
        if expanded:
            self.nav_rail.hide()
            self.tree_panel.show()
            self.nav_host.setMinimumWidth(180)
            self.nav_host.setMaximumWidth(380)
            width = max(180, min(self._nav_expanded_width, 380))
            self.main_split.setSizes([width, max(400, total - width)])
            self.nav_toggle_btn.setText("‹ 折叠目录")
            self.nav_toggle_btn.setToolTip("折叠左侧根目录与目录树")
        else:
            if sizes[0] > 50:
                self._nav_expanded_width = sizes[0]
            self.tree_panel.hide()
            self.nav_rail.show()
            self.nav_host.setMinimumWidth(36)
            self.nav_host.setMaximumWidth(36)
            self.main_split.setSizes([36, max(400, total - 36)])
            self.nav_toggle_btn.setText("› 展开目录")
            self.nav_toggle_btn.setToolTip("展开左侧根目录与目录树")

    def _list_dirs_for_tree(self, path: str) -> list[RemoteEntry]:
        if not self.state.is_current_ready():
            return []
        dev = self.state.get_current_device()
        return self.state.get_backend().list_dir(dev.serial, path)

    def _make_select_actions(self, which: str) -> list[QWidget]:
        """展示 Frame 标题栏：全选 / 取消（融入列表，不与提取同级）。"""
        sel_label = self.images_sel_label if which == "images" else self.folders_sel_label
        select_btn = QPushButton("全选")
        select_btn.setObjectName("ghost")
        select_btn.setFixedHeight(24)
        select_btn.clicked.connect(lambda: self._select_in(which, True))
        clear_btn = QPushButton("取消")
        clear_btn.setObjectName("ghost")
        clear_btn.setFixedHeight(24)
        clear_btn.clicked.connect(lambda: self._select_in(which, False))
        return [sel_label, select_btn, clear_btn]

    def _select_in(self, which: str, checked: bool):
        if which == "folders":
            self.file_list.set_all_selected(checked)
        else:
            self.gallery.set_all_selected(checked)

    def _set_view_mode(self, mode: str, animate: bool = True):
        """手风琴切换：展开一侧时自动收起另一侧。"""
        if mode not in ("images", "folders"):
            return
        if mode == self._view_mode and (
            (mode == "images" and self.images_frame.is_expanded())
            or (mode == "folders" and self.folders_frame.is_expanded())
        ):
            return
        self._view_mode = mode
        images_on = mode == "images"
        self.images_frame.set_expanded(images_on, animate=animate)
        self.folders_frame.set_expanded(not images_on, animate=animate)

        # 布局 stretch：展开的框吃掉剩余高度
        parent_layout = self.images_frame.parentWidget().layout()
        if isinstance(parent_layout, QVBoxLayout):
            parent_layout.setStretchFactor(self.images_frame, 1 if images_on else 0)
            parent_layout.setStretchFactor(self.folders_frame, 0 if images_on else 1)

        if images_on:
            self.file_list.clear_selection()
        else:
            self.gallery.clear_selection()
            pending = getattr(self, "_pending_listing", None)
            if pending is not None and self.file_list.list_widget.count() == 0:
                self.file_list.set_entries(pending)
        self._update_batch_label()

    def _on_devices_updated(self, devices: list):
        if devices and self.state.is_current_ready() and not self.current_path:
            self._navigate_default()

    def _on_device_changed(self, _serial):
        dev = self.state.get_current_device()
        key = (dev.platform, dev.serial) if dev else None
        if key == self._last_device_key:
            # 同一台设备的重复通知（多来自设备轮询抖动），不要清空相册重载
            return
        self._last_device_key = key

        self.tree_panel.clear_cache()
        if self.state.is_current_ready():
            self.thumb_loader.set_backend(self.state.get_backend(), dev.serial)
            self.save_picker.set_path(self.state.get_platform_save_dir())
            self._navigate_default()
        else:
            self.current_path = ""
            self.work_root = ""
            self.gallery.clear()
            self.file_list.clear()
            self._reset_media_counts()
            self.path_label.setText("当前目录：—")
            self.transfer.set_status("请先连接设备")

    def _navigate_default(self):
        """默认进入相册根目录，左侧根目录下拉可切换。"""
        if not self.state.is_current_ready():
            return
        if self._navigating_default:
            # 防止递归死循环：下面 tree_panel.set_roots(...) 会选中并 emit
            # directory_selected("/DCIM")，这会被 navigate_to() 判定为裸的
            # iOS 相册根目录，从而再次调用本方法。如果不挡住，就会
            # set_roots -> navigate_to -> _navigate_default -> set_roots -> ...
            # 无限循环下去，表现为目录树/相册持续闪烁刷新。
            return
        self._navigating_default = True
        platform = self._platform_key()
        model = self._device_model()
        roots = browse_roots(platform, model)
        preferred = resolve_default_root(platform, model)
        self.transfer.set_status("正在定位相册目录...")

        def work():
            serial = self.state.current_serial or ""
            return self._resolve_browse_path(serial, preferred)

        def on_ok(resolved: str):
            try:
                self.work_root = resolved
                # iOS 可能落到 DCIM 子卷；同步到根列表
                root_paths = [p for _, p in roots]
                if resolved not in root_paths and platform == "ios":
                    # 仍用配置的相册根作为树根，导航到 resolved
                    self.tree_panel.set_roots(roots, preferred)
                    self.navigate_to(resolved, sync_tree=False)
                else:
                    self.tree_panel.set_roots(roots, resolved if resolved in root_paths else preferred)
            finally:
                self._navigating_default = False

        def on_err(err: str):
            self.transfer.set_status(f"加载失败：{err}")
            self.tree_panel.set_roots(roots, preferred)
            self._navigating_default = False

        self._tasks.append(run_async(work, on_success=on_ok, on_error=on_err))

    def _on_tree_directory(self, path: str):
        self.navigate_to(path, sync_tree=False)

    def navigate_to(self, path: str, sync_tree: bool = True):
        if not path:
            return
        if not self.state.is_current_ready():
            QMessageBox.warning(self, "提示", "当前没有可用设备，请先连接手机。")
            return
        if self.state.is_ios() and self._is_android_path(path):
            self._navigate_default()
            return
        norm = path.rstrip("/") or "/"
        if self.state.is_ios() and norm == IOS_DCIM_ROOT:
            self._navigate_default()
            return
        self.current_path = norm
        self.path_label.setText(f"当前目录：{self.current_path}")
        if sync_tree:
            self.tree_panel.select_path(norm)
        self._reload_current()

    def _refresh_current(self):
        if self.current_path:
            self.tree_panel.invalidate(self.current_path)
            self._reload_current()

    def _reload_current(self):
        dev = self.state.get_current_device()
        if not dev or not self.current_path:
            return
        self.gallery.clear()
        self.file_list.clear()
        self._reset_media_counts()
        self.thumb_loader.reset_cache()
        self.transfer.set_status("正在加载目录...")
        backend = self.state.get_backend()
        self._tasks.append(
            run_async(
                backend.list_dir,
                on_success=self._populate,
                on_error=self._on_list_dir_error,
                args=(dev.serial, self.current_path),
            )
        )

    def _on_list_dir_error(self, err: str):
        if self.state.is_ios() and self._is_android_path(self.current_path):
            self._navigate_default()
            return
        self.transfer.set_status(f"加载失败：{err}")
        QMessageBox.warning(self, "加载失败", err)

    def _populate(self, entries: list[RemoteEntry]):
        self._last_entries = [e for e in entries if not e.name.startswith(".")]
        media: list[RemoteEntry] = []
        listing: list[RemoteEntry] = []
        for e in self._last_entries:
            listing.append(e)
            if not e.is_dir and guess_file_type(e.name) in ("image", "video"):
                media.append(e)
        # 按文件名倒序：设备相册命名一般随时间递增（IMG_xxx/序号），
        # 倒序即最新拍摄/截图的内容排在最前面。
        media.sort(key=lambda e: e.name.lower(), reverse=True)
        listing.sort(key=lambda e: (not e.is_dir, e.name.lower()))

        self._pending_listing = listing
        self.gallery.set_entries(media)
        # 图片模式下不创建文件行（118+ 行控件会卡主线程）；切到文件夹时再填充
        if self._view_mode == "folders":
            self.file_list.set_entries(listing)
        else:
            self.file_list.clear()
        self.images_frame.set_count(len(media))
        self.folders_frame.set_count(len(listing))
        self._update_batch_label()
        self.transfer.set_status(
            f"当前目录：{self.current_path}  ·  图片 {len(media)}  ·  条目 {len(listing)}"
        )

    def _on_thumbs_needed(self, paths: list):
        """仅可见区缩略图；loader 内串行且丢弃滚走的任务。"""
        if self._view_mode != "images":
            return
        self.thumb_loader.prioritize(paths)

    def _on_thumb_ready(self, remote_path: str, pixmap):
        self.gallery.set_pixmap(remote_path, pixmap)

    def _on_thumb_failed(self, remote_path: str):
        pass

    def _selected_entries(self) -> list[RemoteEntry]:
        if self._view_mode == "folders":
            return list(self.file_list.selected_entries())
        return list(self.gallery.selected_entries())

    def _reset_media_counts(self):
        """清空相册/文件列表时，标题栏上的总数与"已选 N"提示要同步清零，
        否则会残留上一个目录的数字，和"请先连接设备/正在加载"的状态矛盾。"""
        self.images_frame.set_count(0)
        self.folders_frame.set_count(0)
        self._update_batch_label()

    def _update_batch_label(self):
        img_n = len(self.gallery.selected_entries())
        folder_n = len(self.file_list.selected_entries())
        self.images_sel_label.setText(f"已选 {img_n}" if img_n else "")
        self.folders_sel_label.setText(f"已选 {folder_n}" if folder_n else "")

        selected = self._selected_entries()
        n = len(selected)
        if n == 0:
            self.batch_label.setText("未选择可提取项")
        else:
            self.batch_label.setText(f"将提取 {n} 项")

    def _on_preview(self, entry: RemoteEntry):
        if not self.state.is_current_ready():
            return
        dev = self.state.get_current_device()
        backend = self.state.get_backend()
        self.transfer.set_status(f"正在加载预览：{entry.name}...")

        def work():
            return backend.pull_to_cache(dev.serial, entry.full_path)

        def on_ok(local_path: str):
            self.transfer.set_status("就绪")
            kind = guess_file_type(entry.name)
            if kind == "image":
                ImagePreviewDialog(local_path, self).exec()
            elif kind == "video":
                VideoPreviewDialog(local_path, self).exec()
            else:
                QMessageBox.information(self, "预览", f"已下载到：{local_path}")

        def on_err(err: str):
            self.transfer.set_status(f"预览失败：{err}")
            QMessageBox.warning(self, "预览失败", err)

        self._tasks.append(run_async(work, on_success=on_ok, on_error=on_err))

    def _on_extract_one(self, entry: RemoteEntry):
        self._start_pull([entry.full_path])

    def _recent_limit(self) -> int:
        return int(self.state.config.get("recent_media_limit", 10) or 10)

    def _pull_recent(self, kind: MediaKind):
        if not self.state.is_current_ready():
            QMessageBox.warning(self, "提示", "当前没有可用设备。")
            return
        save_dir = self.save_picker.path()
        if not save_dir:
            QMessageBox.warning(self, "提示", "请先选择本地保存目录。")
            return
        dev = self.state.get_current_device()
        backend = self.state.get_backend()
        limit = self._recent_limit()
        label = "截图" if kind == "screenshot" else "录屏"
        self.transfer.set_status(f"正在查找最新{label}...")

        def work():
            roots = self.state.config.media_dirs_for_role(self._platform_key(), kind)
            return backend.list_recent_media(dev.serial, kind, limit, roots=roots or None)

        def on_ok(entries: list[RemoteEntry]):
            if not entries:
                self.transfer.set_status(f"未找到{label}文件")
                QMessageBox.information(self, "提示", f"未在手机上找到最近的{label}文件。")
                return
            paths = [e.full_path for e in entries]
            self.transfer.set_status(f"找到 {len(paths)} 个{label}，开始提取...")
            self._start_pull(paths)

        def on_err(err: str):
            self.transfer.set_status(f"查找失败：{err}")
            QMessageBox.warning(self, "查找失败", err)

        self._tasks.append(run_async(work, on_success=on_ok, on_error=on_err))

    def _start_pull_selected(self):
        entries = self._selected_entries()
        if not entries:
            QMessageBox.information(self, "提示", "请先选择要提取的文件或文件夹。")
            return
        self._start_pull([e.full_path for e in entries])

    def _start_pull_current_folder(self):
        if not self.current_path:
            return
        self._start_pull([self.current_path])

    def _start_pull(self, paths: list[str]):
        if not self.state.is_current_ready():
            QMessageBox.warning(self, "提示", "当前没有可用设备。")
            return
        save_dir = self.save_picker.path()
        if not save_dir:
            QMessageBox.warning(self, "提示", "请先选择本地保存目录。")
            return
        os.makedirs(save_dir, exist_ok=True)
        self.state.set_platform_save_dir(save_dir)
        dev = self.state.get_current_device()
        auto_transcode = self.chk_transcode.isChecked()
        video_codec = str(self.state.config.get("video_codec") or "h264")
        transcode_quality = str(self.state.config.get("transcode_quality") or "balanced")

        self.worker = PullWorker(
            self.state.get_backend(), dev, paths, save_dir,
            auto_transcode=auto_transcode,
            video_codec=video_codec,
            transcode_quality=transcode_quality,
        )
        s = self.worker.signals
        s.scan_status.connect(self.transfer.set_status)
        s.file_started.connect(self._on_file_started)
        s.progress.connect(self._on_progress)
        s.file_finished.connect(self._on_file_finished)
        s.finished.connect(self._on_finished)
        s.failed.connect(self._on_failed)
        s.phase_changed.connect(self._on_phase_changed)
        s.transcode_progress.connect(self._on_transcode_progress)

        self.extract_btn.setEnabled(False)
        self.extract_folder_btn.setEnabled(False)
        self.latest_shot_btn.setEnabled(False)
        self.latest_rec_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.transfer.start_transfer()

        threading.Thread(target=self.worker.run, daemon=True).start()

    def _on_file_started(self, remote_path: str, idx: int, total: int):
        name = remote_path.rsplit("/", 1)[-1]
        self.transfer.set_current_file(f"({idx}/{total}) {name}")

    def _on_progress(self, overall_pct: int, cur_pct: int, speed: float, elapsed: float):
        self.transfer.set_progress(overall_pct, cur_pct)
        speed_str = (
            f"{speed / 1024 / 1024:.2f} MB/s"
            if speed > 1024 * 1024
            else f"{speed / 1024:.1f} KB/s"
        )
        self.transfer.set_status(f"正在提取... 用时 {elapsed:.0f} 秒，速度 {speed_str}")

    def _on_phase_changed(self, phase: str):
        if phase == "transcode":
            self.transfer.set_status("正在转码视频，请稍候...")
            self.transfer.set_current_file("")
        elif phase == "done":
            self.transfer.set_status("处理完成")

    def _on_transcode_progress(self, remote_path: str, pct: float):
        name = remote_path.rsplit("/", 1)[-1]
        self.transfer.set_current_file(f"转码: {name}")
        self.transfer.set_progress(
            self.transfer.overall.value(),
            int(pct * 100),
        )

    def _on_file_finished(self, remote_path: str, ok: bool, message: str):
        if not ok:
            self.transfer.set_status(
                f"文件失败：{remote_path.rsplit('/', 1)[-1]} - {message}"
            )

    def _on_finished(self, total: int, success: int, fail: int, elapsed: float, local_root: str):
        self._reset_buttons()
        self.transfer.finish_transfer(success=success > 0)
        self.transfer.set_status(
            f"完成：共 {total} 个文件，成功 {success}，失败 {fail}，用时 {elapsed:.1f} 秒。"
        )
        if success > 0:
            reply = QMessageBox.information(
                self,
                "提取完成",
                f"成功提取 {success}/{total} 个文件到：\n{local_root}\n\n是否打开保存目录？",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                subprocess.Popen(["explorer", os.path.normpath(local_root)])

    def _on_failed(self, message: str):
        self._reset_buttons()
        self.transfer.finish_transfer(success=False)
        self.transfer.set_status(f"错误：{message}")
        QMessageBox.warning(self, "提取失败", message)

    def _reset_buttons(self):
        self.extract_btn.setEnabled(True)
        self.extract_folder_btn.setEnabled(True)
        self.latest_shot_btn.setEnabled(True)
        self.latest_rec_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)

    def _stop_pull(self):
        if self.worker:
            self.worker.stop()
            self.transfer.set_status("正在停止...")

