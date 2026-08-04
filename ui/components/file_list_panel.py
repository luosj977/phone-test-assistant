"""当前目录内容列表（文件夹 + 文件名，含图片/视频）。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.adb_manager import guess_file_type
from core.models import RemoteEntry
from ui.components.file_list_row import FileListRow


class FileListPanel(QWidget):
    selection_changed = Signal()
    open_directory = Signal(str)
    extract_requested = Signal(object)
    preview_requested = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: dict[str, FileListRow] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(2)
        layout.addWidget(self.list_widget, 1)

        self.empty_label = QLabel("此目录为空")
        self.empty_label.setObjectName("hint")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.hide()
        layout.addWidget(self.empty_label)

    def clear(self) -> None:
        self.list_widget.clear()
        self._rows.clear()
        self.empty_label.hide()

    def set_entries(self, entries: list[RemoteEntry]) -> None:
        self.clear()
        if not entries:
            self.empty_label.show()
            return
        for entry in entries:
            row = FileListRow(entry)
            row.clicked.connect(self._on_row_clicked)
            row.double_clicked.connect(self._on_row_double)
            item = QListWidgetItem()
            item.setSizeHint(row.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, row)
            self._rows[entry.full_path] = row

    def selected_entries(self) -> list[RemoteEntry]:
        return [r.entry for r in self._rows.values() if r.is_selected()]

    def set_all_selected(self, selected: bool) -> None:
        for row in self._rows.values():
            row.set_selected(selected)
        self.selection_changed.emit()

    def clear_selection(self) -> None:
        self.set_all_selected(False)

    def _on_row_clicked(self, entry: RemoteEntry) -> None:
        row = self._rows.get(entry.full_path)
        if not row:
            return
        row.set_selected(not row.is_selected())
        self.selection_changed.emit()

    def _on_row_double(self, entry: RemoteEntry) -> None:
        if entry.is_dir:
            self.open_directory.emit(entry.full_path)
            return
        if guess_file_type(entry.name) in ("image", "video"):
            self.preview_requested.emit(entry)
        else:
            self.extract_requested.emit(entry)
