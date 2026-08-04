"""截图 / 录屏标签页：浏览手机文件，缩略图预览，一键提取最新截图与录屏。"""
from __future__ import annotations

import os
import subprocess
import threading

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.adb_manager import guess_file_type
from core.models import RemoteEntry
from core.state import AppState
from ui.preview_dialogs import ImagePreviewDialog, VideoPreviewDialog
from ui.remote_file_row import RemoteFileRow
from ui.remote_thumbnail_loader import RemoteThumbnailLoader
from workers.async_task import run_async
from workers.pull_worker import PullWorker


class MediaTab(QWidget):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self._tasks = []
        self.current_path = "/sdcard/Pictures/Screenshots"
        self.worker: PullWorker | None = None
        self._rows: dict[str, RemoteFileRow] = {}
        self._quick_buttons: list[QPushButton] = []
        self._build_ui()
        self.state.current_device_changed.connect(self._on_device_changed)

    def _media_platform(self) -> str:
        return "ios" if self.state.is_ios() else "android"

    def _quick_paths(self) -> list[tuple[str, str]]:
        items = self.state.config.get_media_shortcuts(self._media_platform())
        # 同路径只显示一条；标签含「(备用)」的仅参与一键提取，不占快捷按钮
        seen: set[str] = set()
        result: list[tuple[str, str]] = []
        for item in items:
            if "(备用)" in item["label"]:
                continue
            path = item["path"]
            if path in seen:
                continue
            seen.add(path)
            result.append((item["label"], path))
        return result

    def refresh_shortcuts_from_settings(self):
        self._rebuild_quick_buttons()
        paths = self._quick_paths()
        if paths and self.state.is_current_ready():
            # 配置变更后保持当前浏览路径；若为空则跳到第一条快捷目录
            if not self.current_path:
                self.navigate_to(paths[0][1])

    def _default_path(self) -> str:
        paths = self._quick_paths()
        return paths[0][1]

    def _build_ui(self):
        layout = QVBoxLayout(self)

        quick_extract_row = QHBoxLayout()
        self.latest_shot_btn = QPushButton("一键提取最新截图")
        self.latest_shot_btn.clicked.connect(lambda: self._pull_recent("screenshot"))
        quick_extract_row.addWidget(self.latest_shot_btn)
        self.latest_rec_btn = QPushButton("一键提取最新录屏")
        self.latest_rec_btn.setObjectName("secondary")
        self.latest_rec_btn.clicked.connect(lambda: self._pull_recent("recording"))
        quick_extract_row.addWidget(self.latest_rec_btn)
        quick_extract_row.addStretch(1)
        layout.addLayout(quick_extract_row)

        quick_row = QHBoxLayout()
        quick_row.addWidget(QLabel("快捷位置："))
        self.quick_row_layout = quick_row
        layout.addLayout(quick_row)
        self._rebuild_quick_buttons()

        path_row = QHBoxLayout()
        up_btn = QPushButton("上级目录")
        up_btn.setObjectName("secondary")
        up_btn.clicked.connect(self._go_up)
        path_row.addWidget(up_btn)
        self.path_edit = QLineEdit(self.current_path)
        self.path_edit.returnPressed.connect(lambda: self.navigate_to(self.path_edit.text().strip()))
        path_row.addWidget(self.path_edit, 1)
        go_btn = QPushButton("前往")
        go_btn.clicked.connect(lambda: self.navigate_to(self.path_edit.text().strip()))
        path_row.addWidget(go_btn)
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["全部文件", "仅图片", "仅视频"])
        self.filter_combo.currentIndexChanged.connect(lambda _i: self._reload_current())
        path_row.addWidget(self.filter_combo)
        layout.addLayout(path_row)

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(3)
        layout.addWidget(self.list_widget, 1)

        select_row = QHBoxLayout()
        check_all_btn = QPushButton("全选")
        check_all_btn.setObjectName("secondary")
        check_all_btn.clicked.connect(lambda: self._set_all_checked(True))
        uncheck_all_btn = QPushButton("全不选")
        uncheck_all_btn.setObjectName("secondary")
        uncheck_all_btn.clicked.connect(lambda: self._set_all_checked(False))
        select_row.addWidget(check_all_btn)
        select_row.addWidget(uncheck_all_btn)
        select_row.addStretch(1)
        layout.addLayout(select_row)

        save_row = QHBoxLayout()
        save_row.addWidget(QLabel("保存到本地："))
        self.save_dir_edit = QLineEdit(self.state.get_platform_save_dir())
        save_row.addWidget(self.save_dir_edit, 1)
        browse_btn = QPushButton("浏览...")
        browse_btn.setObjectName("secondary")
        browse_btn.clicked.connect(self._choose_save_dir)
        save_row.addWidget(browse_btn)
        layout.addLayout(save_row)

        action_row = QHBoxLayout()
        self.extract_btn = QPushButton("提取选中项")
        self.extract_btn.clicked.connect(self._start_pull_selected)
        self.extract_folder_btn = QPushButton("提取整个当前目录")
        self.extract_folder_btn.setObjectName("secondary")
        self.extract_folder_btn.clicked.connect(self._start_pull_current_folder)
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setObjectName("danger")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._stop_pull)
        action_row.addWidget(self.extract_btn)
        action_row.addWidget(self.extract_folder_btn)
        action_row.addWidget(self.stop_btn)
        layout.addLayout(action_row)

        self.status_label = QLabel("就绪")
        self.status_label.setObjectName("hint")
        layout.addWidget(self.status_label)

        self.overall_progress = QProgressBar()
        self.overall_progress.setFormat("总进度 %p%")
        layout.addWidget(self.overall_progress)

        self.current_file_label = QLabel("")
        self.current_file_label.setObjectName("hint")
        layout.addWidget(self.current_file_label)
        self.current_progress = QProgressBar()
        self.current_progress.setFormat("当前文件 %p%")
        layout.addWidget(self.current_progress)

        backend = self.state.get_backend() if self.state.is_current_ready() else self.state.registry.android
        serial = self.state.current_serial or ""
        self.thumb_loader = RemoteThumbnailLoader(backend, serial, self)
        self.thumb_loader.thumbnail_ready.connect(self._on_thumb_ready)

        self.current_path = self._default_path()
        self.navigate_to(self.current_path)

    def _rebuild_quick_buttons(self):
        for btn in self._quick_buttons:
            self.quick_row_layout.removeWidget(btn)
            btn.deleteLater()
        self._quick_buttons.clear()
        for label, path in self._quick_paths():
            btn = QPushButton(label)
            btn.setObjectName("secondary")
            btn.clicked.connect(lambda _=False, p=path: self.navigate_to(p))
            self.quick_row_layout.addWidget(btn)
            self._quick_buttons.append(btn)
        self.quick_row_layout.addStretch(1)

    def _on_device_changed(self, _serial):
        dev = self.state.get_current_device()
        if dev and self.state.is_current_ready():
            self.thumb_loader.set_backend(self.state.get_backend(), dev.serial)
            self._rebuild_quick_buttons()
            self.current_path = self._default_path()
            self.save_dir_edit.setText(self.state.get_platform_save_dir())
            self.navigate_to(self.current_path)

    def _current_type_filter(self):
        idx = self.filter_combo.currentIndex()
        return {0: None, 1: "image", 2: "video"}.get(idx)

    def navigate_to(self, path: str):
        if not path:
            return
        if not self.state.is_current_ready():
            QMessageBox.warning(self, "提示", "当前没有可用设备，请先连接手机。")
            return
        self.current_path = path.rstrip("/") or "/"
        self.path_edit.setText(self.current_path)
        self._reload_current()

    def _go_up(self):
        if self.current_path in ("/", ""):
            return
        parent = self.current_path.rsplit("/", 1)[0]
        self.navigate_to(parent or "/")

    def _reload_current(self):
        dev = self.state.get_current_device()
        if not dev:
            return
        self.list_widget.clear()
        self._rows.clear()
        self.thumb_loader.cancel_all()
        self.status_label.setText("正在加载目录...")
        backend = self.state.get_backend()
        task = run_async(
            backend.list_dir,
            on_success=self._populate_list,
            on_error=lambda err: self.status_label.setText(f"加载失败：{err}"),
            args=(dev.serial, self.current_path),
        )
        self._tasks.append(task)

    def _populate_list(self, entries: list[RemoteEntry]):
        self.list_widget.clear()
        self._rows.clear()
        type_filter = self._current_type_filter()
        shown = 0
        dev = self.state.get_current_device()
        for e in entries:
            if not e.is_dir and type_filter:
                if guess_file_type(e.name) != type_filter:
                    continue
            shown += 1
            row = RemoteFileRow(e)
            row.preview_clicked.connect(self._on_preview)
            row.delete_clicked.connect(self._on_delete)
            row.extract_clicked.connect(self._on_extract_one)
            row.open_dir_clicked.connect(lambda entry: self.navigate_to(entry.full_path))
            item = QListWidgetItem()
            item.setSizeHint(row.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, row)
            self._rows[e.full_path] = row
            if not e.is_dir and guess_file_type(e.name) in ("image", "video") and dev:
                self.thumb_loader.request(e.full_path)
        self.status_label.setText(f"当前目录：{self.current_path}  (共 {shown} 项)")

    def _on_thumb_ready(self, remote_path: str, pixmap):
        row = self._rows.get(remote_path)
        if row:
            row.set_pixmap(pixmap)

    def _on_preview(self, entry: RemoteEntry):
        if not self.state.is_current_ready():
            return
        dev = self.state.get_current_device()
        backend = self.state.get_backend()
        self.status_label.setText(f"正在加载预览：{entry.name}...")

        def work():
            return backend.pull_to_cache(dev.serial, entry.full_path)

        def on_ok(local_path: str):
            self.status_label.setText("就绪")
            kind = guess_file_type(entry.name)
            if kind == "image":
                ImagePreviewDialog(local_path, self).exec()
            elif kind == "video":
                VideoPreviewDialog(local_path, self).exec()
            else:
                QMessageBox.information(self, "预览", f"已下载到：{local_path}")

        def on_err(err: str):
            self.status_label.setText(f"预览失败：{err}")
            QMessageBox.warning(self, "预览失败", err)

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)

    def _on_delete(self, entry: RemoteEntry):
        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除手机上的文件吗？\n{entry.full_path}",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        dev = self.state.get_current_device()
        backend = self.state.get_backend()

        def work():
            backend.remove_remote_file(dev.serial, entry.full_path)

        def on_ok(_res):
            self.status_label.setText(f"已删除：{entry.name}")
            self._reload_current()

        def on_err(err: str):
            QMessageBox.warning(self, "删除失败", err)

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)

    def _on_extract_one(self, entry: RemoteEntry):
        self._start_pull([entry.full_path])

    def _set_all_checked(self, checked: bool):
        for row in self._rows.values():
            row.set_checked(checked)

    def _choose_save_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择保存目录", self.save_dir_edit.text() or os.path.expanduser("~"))
        if d:
            self.save_dir_edit.setText(d)
            self.state.set_platform_save_dir(d)

    def _checked_paths(self) -> list[str]:
        paths = []
        for path, row in self._rows.items():
            if row.is_checked():
                paths.append(path)
        return paths

    def _recent_limit(self) -> int:
        return int(self.state.config.get("recent_media_limit", 10) or 10)

    def _pull_recent(self, kind: str):
        if not self.state.is_current_ready():
            QMessageBox.warning(self, "提示", "当前没有可用设备。")
            return
        save_dir = self.save_dir_edit.text().strip()
        if not save_dir:
            QMessageBox.warning(self, "提示", "请先选择本地保存目录。")
            return
        dev = self.state.get_current_device()
        backend = self.state.get_backend()
        limit = self._recent_limit()
        label = "截图" if kind == "screenshot" else "录屏"
        self.status_label.setText(f"正在查找最新{label}...")

        def work():
            roots = self.state.config.media_dirs_for_role(self._media_platform(), kind)
            return backend.list_recent_media(dev.serial, kind, limit, roots=roots or None)

        def on_ok(entries: list[RemoteEntry]):
            if not entries:
                self.status_label.setText(f"未找到{label}文件")
                QMessageBox.information(self, "提示", f"未在手机上找到最近的{label}文件。")
                return
            paths = [e.full_path for e in entries]
            self.status_label.setText(f"找到 {len(paths)} 个{label}，开始提取...")
            self._start_pull(paths)

        def on_err(err: str):
            self.status_label.setText(f"查找失败：{err}")
            QMessageBox.warning(self, "查找失败", err)

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)

    def _start_pull_selected(self):
        paths = self._checked_paths()
        if not paths:
            QMessageBox.information(self, "提示", "请先勾选要提取的文件或文件夹。")
            return
        self._start_pull(paths)

    def _start_pull_current_folder(self):
        self._start_pull([self.current_path])

    def _start_pull(self, paths: list[str]):
        if not self.state.is_current_ready():
            QMessageBox.warning(self, "提示", "当前没有可用设备。")
            return
        save_dir = self.save_dir_edit.text().strip()
        if not save_dir:
            QMessageBox.warning(self, "提示", "请先选择本地保存目录。")
            return
        os.makedirs(save_dir, exist_ok=True)
        self.state.set_platform_save_dir(save_dir)
        dev = self.state.get_current_device()

        self.worker = PullWorker(self.state.get_backend(), dev, paths, save_dir)
        s = self.worker.signals
        s.scan_status.connect(self.status_label.setText)
        s.file_started.connect(self._on_file_started)
        s.progress.connect(self._on_progress)
        s.file_finished.connect(self._on_file_finished)
        s.finished.connect(self._on_finished)
        s.failed.connect(self._on_failed)

        self.extract_btn.setEnabled(False)
        self.extract_folder_btn.setEnabled(False)
        self.latest_shot_btn.setEnabled(False)
        self.latest_rec_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.overall_progress.setValue(0)
        self.current_progress.setValue(0)

        threading.Thread(target=self.worker.run, daemon=True).start()

    def _on_file_started(self, remote_path: str, idx: int, total: int):
        name = remote_path.rsplit("/", 1)[-1]
        self.current_file_label.setText(f"({idx}/{total}) {name}")

    def _on_progress(self, overall_pct: int, cur_pct: int, speed: float, elapsed: float):
        self.overall_progress.setValue(overall_pct)
        self.current_progress.setValue(cur_pct)
        speed_str = f"{speed / 1024 / 1024:.2f} MB/s" if speed > 1024 * 1024 else f"{speed / 1024:.1f} KB/s"
        self.status_label.setText(f"正在提取... 用时 {elapsed:.0f} 秒，速度 {speed_str}")

    def _on_file_finished(self, remote_path: str, ok: bool, message: str):
        if not ok:
            self.status_label.setText(f"文件失败：{remote_path.rsplit('/', 1)[-1]} - {message}")

    def _on_finished(self, total: int, success: int, fail: int, elapsed: float, local_root: str):
        self._reset_buttons()
        self.status_label.setText(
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
        self.status_label.setText(f"错误：{message}")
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
            self.status_label.setText("正在停止...")
