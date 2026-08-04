"""自绘标题栏：替代系统默认标题栏。

现代桌面应用风格——左侧应用名，右侧「帮助」+ 最小化/最大化/关闭按钮。
拖动空白区域可移动窗口，双击可最大化/还原；真正的边缘拖拽缩放逻辑由
`MainWindow` 通过全局事件过滤实现（见 ui/main_window.py）。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


class TitleBar(QWidget):
    help_requested = Signal()

    def __init__(self, window, title: str, parent=None):
        super().__init__(parent)
        self._window = window
        self.setObjectName("customTitleBar")
        self.setFixedHeight(36)
        self.setMouseTracking(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 0, 0)
        layout.setSpacing(4)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("titleBarText")
        layout.addWidget(self.title_label)
        layout.addStretch(1)

        self.help_btn = QPushButton("帮助")
        self.help_btn.setObjectName("titleBarButton")
        self.help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.help_btn.setToolTip("关于与使用说明")
        self.help_btn.clicked.connect(self.help_requested.emit)
        layout.addWidget(self.help_btn)

        layout.addSpacing(6)

        self.min_btn = self._make_ctrl_button("−", "titleBarMinButton", "最小化", window.showMinimized)
        layout.addWidget(self.min_btn)

        self.max_btn = self._make_ctrl_button("□", "titleBarMaxButton", "最大化", self._toggle_max)
        layout.addWidget(self.max_btn)

        self.close_btn = self._make_ctrl_button("✕", "titleBarCloseButton", "关闭", window.close)
        layout.addWidget(self.close_btn)

    @staticmethod
    def _make_ctrl_button(text: str, object_name: str, tooltip: str, slot) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName(object_name)
        btn.setFixedSize(44, 36)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.ArrowCursor)
        btn.clicked.connect(slot)
        return btn

    def _toggle_max(self):
        self._window.toggle_maximize()

    def set_maximized(self, maximized: bool) -> None:
        self.max_btn.setText("❐" if maximized else "□")
        self.max_btn.setToolTip("向下还原" if maximized else "最大化")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            window = self._window
            if window.is_effectively_maximized():
                ratio_x = event.position().x() / max(self.width(), 1)
                window.toggle_maximize()
                new_x = int(event.globalPosition().x() - ratio_x * window.width())
                window.move(new_x, window.y())
            handle = window.windowHandle()
            if handle is not None:
                handle.startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_max()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)
