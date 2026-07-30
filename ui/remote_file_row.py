"""媒体提取页中的远程文件/目录行组件。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from core.adb_manager import guess_file_type
from core.models import RemoteEntry


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / 1024 / 1024:.1f} MB"


class RemoteFileRow(QWidget):
    preview_clicked = Signal(object)   # RemoteEntry
    delete_clicked = Signal(object)
    extract_clicked = Signal(object)
    open_dir_clicked = Signal(object)
    check_changed = Signal(object, bool)

    def __init__(self, entry: RemoteEntry, parent=None):
        super().__init__(parent)
        self.entry = entry
        self._build_ui()

    def _build_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)

        self.check = QCheckBox()
        self.check.stateChanged.connect(lambda state: self.check_changed.emit(self.entry, state == Qt.Checked))
        layout.addWidget(self.check)

        self.thumb_label = QLabel()
        self.thumb_label.setFixedSize(72, 54)
        self.thumb_label.setAlignment(Qt.AlignCenter)
        self.thumb_label.setStyleSheet(
            "background:#eef0f3;border-radius:4px;border:1px solid #dcdfe4;font-size:22px;"
        )
        if self.entry.is_dir:
            self.thumb_label.setText("📁")
        else:
            kind = guess_file_type(self.entry.name)
            self.thumb_label.setText({"image": "🖼", "video": "🎬"}.get(kind, "📄"))
        layout.addWidget(self.thumb_label)

        info = QVBoxLayout()
        name_label = QLabel(self.entry.name)
        name_label.setStyleSheet("font-weight:600;")
        meta = QLabel(_format_size(self.entry.size) if not self.entry.is_dir else "文件夹")
        meta.setObjectName("hint")
        info.addWidget(name_label)
        info.addWidget(meta)
        layout.addLayout(info, 1)

        if self.entry.is_dir:
            open_btn = QPushButton("打开")
            open_btn.setObjectName("secondary")
            open_btn.clicked.connect(lambda: self.open_dir_clicked.emit(self.entry))
            layout.addWidget(open_btn)
        else:
            preview_btn = QPushButton("预览")
            preview_btn.setObjectName("secondary")
            preview_btn.clicked.connect(lambda: self.preview_clicked.emit(self.entry))
            layout.addWidget(preview_btn)

            extract_btn = QPushButton("提取")
            extract_btn.clicked.connect(lambda: self.extract_clicked.emit(self.entry))
            layout.addWidget(extract_btn)

            delete_btn = QPushButton("删除")
            delete_btn.setObjectName("danger")
            delete_btn.clicked.connect(lambda: self.delete_clicked.emit(self.entry))
            layout.addWidget(delete_btn)

    def set_pixmap(self, pixmap: QPixmap):
        if pixmap.isNull():
            return
        scaled = pixmap.scaled(68, 50, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.thumb_label.setPixmap(scaled)
        self.thumb_label.setText("")

    def is_checked(self) -> bool:
        return self.check.isChecked()

    def set_checked(self, checked: bool):
        self.check.setChecked(checked)
