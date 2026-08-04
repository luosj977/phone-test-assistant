"""文件夹 / 文件单行（含图片文件名展示）。"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from core.adb_manager import guess_file_type
from core.models import RemoteEntry


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / 1024 / 1024:.1f} MB"


def _icon_for(entry: RemoteEntry) -> str:
    if entry.is_dir:
        return "📁"
    kind = guess_file_type(entry.name)
    return {"image": "🖼", "video": "🎬"}.get(kind, "📄")


def _meta_for(entry: RemoteEntry) -> str:
    if entry.is_dir:
        return "文件夹"
    kind = guess_file_type(entry.name)
    size = format_size(entry.size)
    if kind == "image":
        return f"图片 · {size}"
    if kind == "video":
        return f"视频 · {size}"
    return size


class FileListRow(QWidget):
    clicked = Signal(object)
    double_clicked = Signal(object)

    def __init__(self, entry: RemoteEntry, parent=None):
        super().__init__(parent)
        self.entry = entry
        self._selected = False
        self.setObjectName("fileListRow")
        self.setProperty("selected", False)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(10)

        icon = QLabel(_icon_for(entry))
        icon.setFixedWidth(20)
        layout.addWidget(icon)

        self.name_label = QLabel(entry.name)
        layout.addWidget(self.name_label, 1)

        meta = QLabel(_meta_for(entry))
        meta.setObjectName("hint")
        layout.addWidget(meta)

        if entry.is_dir:
            arrow = QLabel("›")
            arrow.setObjectName("hint")
            layout.addWidget(arrow)

    def sizeHint(self) -> QSize:
        return QSize(200, 36)

    def is_selected(self) -> bool:
        return self._selected

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.entry)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.double_clicked.emit(self.entry)
        super().mouseDoubleClickEvent(event)
