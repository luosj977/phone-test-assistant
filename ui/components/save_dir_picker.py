"""统一的保存目录选择器（紧凑单行）。"""
from __future__ import annotations

import os

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QWidget


class SaveDirPicker(QWidget):
    path_changed = Signal(str)

    def __init__(self, label: str = "保存到本地：", path: str = "", parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        lab = QLabel(label)
        lab.setObjectName("hint")
        layout.addWidget(lab)
        self.edit = QLineEdit(path or "")
        self.edit.setMinimumHeight(28)
        self.edit.editingFinished.connect(self._emit_path)
        layout.addWidget(self.edit, 1)
        browse = QPushButton("浏览")
        browse.setObjectName("ghost")
        browse.setMinimumWidth(56)
        browse.setMinimumHeight(28)
        browse.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        browse.clicked.connect(self._browse)
        layout.addWidget(browse)

    def path(self) -> str:
        return self.edit.text().strip()

    def set_path(self, path: str) -> None:
        self.edit.setText(path or "")

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(
            self, "选择保存目录", self.path() or os.path.expanduser("~")
        )
        if d:
            self.set_path(d)
            self.path_changed.emit(d)

    def _emit_path(self) -> None:
        self.path_changed.emit(self.path())
