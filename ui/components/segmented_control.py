"""分段控件：替代嵌套子 Tab。"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget


class SegmentedControl(QWidget):
    current_changed = Signal(int)

    def __init__(self, labels: list[str], parent=None):
        super().__init__(parent)
        self.setObjectName("segmentedBar")
        self._buttons: list[QPushButton] = []
        self._index = 0

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)

        for i, label in enumerate(labels):
            btn = QPushButton(label)
            btn.setObjectName("segmentBtn")
            btn.setCursor(btn.cursor())
            btn.setProperty("active", i == 0)
            btn.clicked.connect(lambda _=False, idx=i: self.set_current(idx))
            layout.addWidget(btn, 1)
            self._buttons.append(btn)

    def current_index(self) -> int:
        return self._index

    def set_current(self, index: int) -> None:
        if index < 0 or index >= len(self._buttons):
            return
        if index == self._index and self._buttons[index].property("active"):
            return
        self._index = index
        for i, btn in enumerate(self._buttons):
            btn.setProperty("active", i == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.current_changed.emit(index)

    def set_label(self, index: int, text: str) -> None:
        if 0 <= index < len(self._buttons):
            self._buttons[index].setText(text)
