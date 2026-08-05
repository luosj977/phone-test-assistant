"""DeviceBar 一键主题切换按钮。"""
from __future__ import annotations

from PySide6.QtWidgets import QPushButton

from ui.theme import get_theme_manager


class ThemeToggleButton(QPushButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("iconButton")
        self.setFixedWidth(36)
        self.clicked.connect(self._toggle)
        tm = get_theme_manager()
        tm.theme_changed.connect(self._sync)
        self._sync(tm.theme)

    def _toggle(self) -> None:
        get_theme_manager().toggle()

    def _sync(self, theme: str) -> None:
        if theme == "dark":
            self.setText("☀")
            self.setToolTip("切换为浅色主题")
        else:
            self.setText("☾")
            self.setToolTip("切换为深色主题")
