"""手机日志文件子页：扫描、查看、删除、提取 App 存储中的 .log/.txt 文件。"""
from __future__ import annotations

import os
import subprocess
import threading
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core.config import normalize_ios_bundle_id
from core.models import RemoteEntry
from core.state import AppState
from ui.remote_file_row import _format_size
from workers.async_task import run_async
from workers.pull_worker import PullWorker


class LogFileRow(QWidget):
    double_clicked = Signal(object)

    def __init__(self, entry: RemoteEntry, parent=None):
        super().__init__(parent)
        self.entry = entry
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        self.check = QCheckBox()
        layout.addWidget(self.check)
        info = QVBoxLayout()
        name = QLabel(entry.name)
        name.setStyleSheet("font-weight:600;")
        name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        meta = QLabel(f"{_format_size(entry.size)}  ·  {entry.full_path}")
        meta.setObjectName("hint")
        meta.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        info.addWidget(name)
        info.addWidget(meta)
        layout.addLayout(info, 1)
        self.setToolTip("双击查看日志内容")

    def is_checked(self) -> bool:
        return self.check.isChecked()

    def set_checked(self, checked: bool):
        self.check.setChecked(checked)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit(self.entry)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class PhoneLogPanel(QWidget):
    def __init__(
        self,
        state: AppState,
        get_package: Callable[[], str],
        get_profile: Callable[[], object] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("phoneLogPanel")
        self.state = state
        self.get_package = get_package
        self.get_profile = get_profile
        self._tasks = []
        self._rows: dict[str, LogFileRow] = {}
        self.worker: PullWorker | None = None
        self._build_ui()
        self.state.current_device_changed.connect(self._on_device_changed)

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # 左：扫描/筛选/文件列表/提取操作；右：日志内容展示区。
        # 与「实时日志」页对齐，风格参考 VSCode 这类编辑器：左窄栏 + 右侧大展示区。
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(3)
        outer.addWidget(splitter, 1)

        left = QWidget()
        left.setObjectName("logPanelColumn")
        layout = QVBoxLayout(left)
        layout.setContentsMargins(0, 0, 10, 0)
        layout.setSpacing(10)

        def _label(text: str) -> QLabel:
            lab = QLabel(text)
            lab.setObjectName("sectionTitle")
            return lab

        layout.addWidget(_label("额外扫描路径（可选，逗号分隔）"))
        self.extra_paths_edit = QLineEdit()
        self.extra_paths_edit.setPlaceholderText("例如 /sdcard/MyApp/logs")
        layout.addWidget(self.extra_paths_edit)

        self.refresh_logs_btn = QPushButton("刷新日志列表")
        self.refresh_logs_btn.clicked.connect(self._refresh_logs)
        layout.addWidget(self.refresh_logs_btn)

        layout.addWidget(_label("日志文件列表"))
        self.list_widget = QListWidget()
        self.list_widget.setMinimumHeight(140)
        self.list_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.list_widget, 1)

        self.delete_btn = QPushButton("删除选中")
        self.delete_btn.setObjectName("danger")
        self.delete_btn.clicked.connect(self._delete_selected)
        layout.addWidget(self.delete_btn)

        self.extract_btn = QPushButton("提取到电脑")
        self.extract_btn.clicked.connect(self._extract_selected)
        layout.addWidget(self.extract_btn)

        layout.addWidget(_label("提取保存到"))
        save_row = QHBoxLayout()
        save_row.setSpacing(6)
        self.save_dir_edit = QLineEdit(self.state.config.get("save_dir", ""))
        save_row.addWidget(self.save_dir_edit, 1)
        browse_btn = QPushButton("…")
        browse_btn.setObjectName("iconButton")
        browse_btn.setFixedWidth(32)
        browse_btn.setToolTip("浏览...")
        browse_btn.clicked.connect(self._choose_save_dir)
        save_row.addWidget(browse_btn)
        layout.addLayout(save_row)

        self.status_label = QLabel("选择应用包名后点击「刷新日志列表」扫描手机上的 .log / .txt 文件。")
        self.status_label.setObjectName("hint")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self.progress = QProgressBar()
        self.progress.setFormat("提取进度 %p%")
        layout.addWidget(self.progress)

        # 右：日志内容展示区，和「实时日志」共享同一套代码块风格（logView）
        right = QWidget()
        right.setObjectName("logPanelOutput")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(10, 0, 0, 0)
        right_layout.setSpacing(6)
        right_layout.addWidget(_label("日志内容"))

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setPlaceholderText("选中日志文件后点击「查看选中」，内容将从手机读取并显示在此处。")
        self.log_view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        right_layout.addWidget(self.log_view, 1)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([340, 760])
        left.setMinimumWidth(280)
        left.setMaximumWidth(440)

    def _on_device_changed(self, _serial):
        ios = self.state.is_ios()
        if ios:
            self.extra_paths_edit.setPlaceholderText("可选，例如 /Library/Caches/Logs")
            self.status_label.setText(
                "iOS 通过 App 沙盒读取日志。请在 Profile 或上方填写 Bundle ID 与日志目录。"
            )
        else:
            self.extra_paths_edit.setPlaceholderText("例如 /sdcard/MyApp/logs")
            self.status_label.setText("选择应用包名后点击「刷新日志列表」扫描手机上的 .log / .txt 文件。")

    def _current_bundle_id(self, entry: RemoteEntry | None = None) -> str:
        if entry and entry.bundle_id:
            return normalize_ios_bundle_id(entry.bundle_id)
        raw = self.get_package().strip() if self.state.is_ios() else ""
        return normalize_ios_bundle_id(raw) if raw else ""

    def set_extra_paths(self, paths: list[str]):
        self.extra_paths_edit.setText(",".join(paths))

    def on_package_changed(self):
        pass

    def _choose_save_dir(self):
        d = QFileDialog.getExistingDirectory(
            self, "选择保存目录", self.save_dir_edit.text() or os.path.expanduser("~")
        )
        if d:
            self.save_dir_edit.setText(d)
            self.state.config.set("save_dir", d)

    def _extra_paths(self) -> list[str]:
        raw = self.extra_paths_edit.text().strip()
        if not raw:
            return []
        return [p.strip() for p in raw.replace(";", ",").split(",") if p.strip()]

    def _refresh_logs(self):
        if not self.state.is_current_ready():
            QMessageBox.warning(self, "提示", "当前没有可用设备。")
            return
        pkg = self.get_package().strip()
        if not pkg:
            QMessageBox.warning(self, "提示", "请先在顶部选择或输入应用包名。")
            return
        serial = self.state.current_serial
        extra = self._extra_paths()
        profile = self.get_profile() if self.get_profile else None
        if profile and self.state.is_ios():
            ios_dirs = profile.extra_log_paths_for_platform("ios")
            extra = list(dict.fromkeys(ios_dirs + extra))
        self.refresh_logs_btn.setEnabled(False)
        self.status_label.setText(f"正在扫描 {pkg} 的日志文件...")
        task = run_async(
            self.state.get_backend().find_app_log_files,
            on_success=self._on_logs_loaded,
            on_error=self._on_logs_error,
            args=(serial, pkg, extra),
        )
        self._tasks.append(task)

    def _on_logs_loaded(self, entries: list[RemoteEntry]):
        self.refresh_logs_btn.setEnabled(True)
        self.list_widget.clear()
        self._rows.clear()
        for e in entries:
            row = LogFileRow(e)
            row.double_clicked.connect(self._view_entry)
            item = QListWidgetItem()
            item.setSizeHint(row.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, row)
            self._rows[e.full_path] = row
        self.status_label.setText(f"找到 {len(entries)} 个日志文件。")

    def _on_logs_error(self, err: str):
        self.refresh_logs_btn.setEnabled(True)
        self.status_label.setText(f"扫描失败：{err}")
        QMessageBox.warning(self, "扫描失败", err)

    def _selected_entries(self) -> list[RemoteEntry]:
        selected = []
        for _path, row in self._rows.items():
            if row.is_checked():
                selected.append(row.entry)
        if not selected and self.list_widget.currentRow() >= 0:
            idx = self.list_widget.currentRow()
            item = self.list_widget.item(idx)
            widget = self.list_widget.itemWidget(item)
            if widget:
                selected = [widget.entry]
        return selected

    def _view_entry(self, entry: RemoteEntry):
        serial = self.state.current_serial or ""
        if not serial:
            QMessageBox.warning(self, "提示", "当前没有可用设备。")
            return
        self.status_label.setText(f"正在读取：{entry.name}...")

        def work():
            bundle = self._current_bundle_id(entry)
            return self.state.get_backend().read_remote_text(
                serial, entry.full_path, bundle_id=bundle
            )

        def on_ok(text: str):
            self.log_view.setPlainText(text)
            self.status_label.setText(f"已加载：{entry.full_path}")

        def on_err(err: str):
            self.status_label.setText(f"读取失败：{err}")
            QMessageBox.warning(self, "读取失败", err)

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)

    def _delete_selected(self):
        entries = self._selected_entries()
        if not entries:
            QMessageBox.information(self, "提示", "请先勾选要删除的日志文件。")
            return
        paths = [e.full_path for e in entries]
        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除手机上选中的 {len(paths)} 个日志文件吗？\n此操作不可撤销。",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        serial = self.state.current_serial or ""
        if not serial:
            QMessageBox.warning(self, "提示", "当前没有可用设备。")
            return
        self.delete_btn.setEnabled(False)

        bundle = self._current_bundle_id(entries[0])

        def work():
            self.state.get_backend().delete_remote_files(serial, paths, bundle_id=bundle)

        def on_ok(_res):
            self.delete_btn.setEnabled(True)
            self.status_label.setText(f"已删除 {len(paths)} 个文件。")
            self._refresh_logs()

        def on_err(err: str):
            self.delete_btn.setEnabled(True)
            QMessageBox.warning(self, "删除失败", err)

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)

    def _extract_selected(self):
        entries = self._selected_entries()
        if not entries:
            QMessageBox.information(self, "提示", "请先勾选要提取的日志文件。")
            return
        save_dir = self.save_dir_edit.text().strip()
        if not save_dir:
            QMessageBox.warning(self, "提示", "请先选择本地保存目录。")
            return
        os.makedirs(save_dir, exist_ok=True)
        self.state.config.set("save_dir", save_dir)
        bundle = self._current_bundle_id(entries[0])
        paths = [e.full_path for e in entries]
        self._start_pull(paths, save_dir, bundle)

    def _start_pull(self, paths: list[str], save_dir: str, bundle_id: str = ""):
        if not self.state.is_current_ready():
            return
        self.worker = PullWorker(
            self.state.get_backend(),
            self.state.get_current_device(),
            paths,
            save_dir,
            bundle_id=bundle_id,
        )
        s = self.worker.signals
        s.scan_status.connect(self.status_label.setText)
        s.progress.connect(lambda overall, _cur, _speed, _elapsed: self.progress.setValue(overall))
        s.finished.connect(self._on_pull_finished)
        s.failed.connect(self._on_pull_failed)
        self.extract_btn.setEnabled(False)
        self.progress.setValue(0)
        threading.Thread(target=self.worker.run, daemon=True).start()

    def _on_pull_finished(self, total: int, success: int, fail: int, elapsed: float, local_root: str):
        self.extract_btn.setEnabled(True)
        self.progress.setValue(100)
        self.status_label.setText(
            f"提取完成：成功 {success}/{total}，失败 {fail}，用时 {elapsed:.1f} 秒。"
        )
        if success > 0:
            reply = QMessageBox.information(
                self,
                "提取完成",
                f"日志已保存到：\n{local_root}\n\n是否打开目录？",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                subprocess.Popen(["explorer", os.path.normpath(local_root)])

    def _on_pull_failed(self, err: str):
        self.extract_btn.setEnabled(True)
        QMessageBox.warning(self, "提取失败", err)
