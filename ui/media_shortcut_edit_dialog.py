"""媒体快捷目录编辑对话框。"""
from __future__ import annotations

from typing import Dict

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
)


class MediaShortcutEditDialog(QDialog):
    def __init__(self, item: Dict[str, str] | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("编辑媒体快捷目录")
        self.setMinimumWidth(440)
        item = item or {"label": "", "path": "", "role": ""}
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.label_edit = QLineEdit(item.get("label", ""))
        self.label_edit.setPlaceholderText("例如 截图")
        self.path_edit = QLineEdit(item.get("path", ""))
        self.path_edit.setPlaceholderText("例如 /sdcard/Pictures/Screenshots")
        self.role_combo = QComboBox()
        self.role_combo.addItem("无（仅快捷浏览）", "")
        self.role_combo.addItem("截图（一键提取）", "screenshot")
        self.role_combo.addItem("录屏（一键提取）", "recording")
        role = item.get("role", "") or ""
        idx = self.role_combo.findData(role)
        self.role_combo.setCurrentIndex(idx if idx >= 0 else 0)

        form.addRow("显示名称：", self.label_edit)
        form.addRow("手机目录：", self.path_edit)
        form.addRow("用途：", self.role_combo)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_item(self) -> Dict[str, str] | None:
        label = self.label_edit.text().strip()
        path = self.path_edit.text().strip()
        if not label or not path:
            return None
        role = self.role_combo.currentData() or ""
        return {"label": label, "path": path, "role": role}
