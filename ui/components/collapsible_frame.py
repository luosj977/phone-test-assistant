"""可折叠内容框：点击标题展开，支持高度动画。"""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

_QWIDGETSIZE_MAX = 16777215


class _HeaderBar(QWidget):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("collapsibleHeader")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(36)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class CollapsibleFrame(QFrame):
    """手风琴单元：标题栏始终可见，正文可展开/折叠。"""

    activated = Signal()

    def __init__(self, title: str, content: QWidget, parent=None):
        super().__init__(parent)
        self.setObjectName("collapsibleFrame")
        self._title = title
        self._expanded = False
        self._content = content
        self._anim: QPropertyAnimation | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = _HeaderBar(self)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 0, 10, 0)
        header_layout.setSpacing(8)

        self.chevron = QLabel("▸")
        self.chevron.setObjectName("collapsibleChevron")
        self.chevron.setFixedWidth(14)
        header_layout.addWidget(self.chevron)

        self.title_label = QLabel(title)
        self.title_label.setObjectName("collapsibleTitle")
        header_layout.addWidget(self.title_label, 1)

        self.count_label = QLabel("")
        self.count_label.setObjectName("hint")
        header_layout.addWidget(self.count_label)

        self.actions_host = QWidget()
        self.actions_layout = QHBoxLayout(self.actions_host)
        self.actions_layout.setContentsMargins(0, 0, 0, 0)
        self.actions_layout.setSpacing(4)
        header_layout.addWidget(self.actions_host)

        self.header.clicked.connect(self.activated.emit)
        root.addWidget(self.header)

        self.body = QWidget()
        self.body.setObjectName("collapsibleBody")
        self.body.setMaximumHeight(0)
        self.body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(12, 8, 12, 10)
        body_layout.setSpacing(0)
        body_layout.addWidget(content, 1)
        root.addWidget(self.body, 1)

        self.setProperty("expanded", False)

    def is_expanded(self) -> bool:
        return self._expanded

    def set_count(self, count: int) -> None:
        self.count_label.setText(str(count) if count else "")

    def set_header_actions(self, widgets: list[QWidget]) -> None:
        """在标题栏右侧放入操作控件（点击不会误触展开）。"""
        while self.actions_layout.count():
            item = self.actions_layout.takeAt(0)
            w = item.widget()
            if w:
                w.setParent(None)
        for w in widgets:
            self.actions_layout.addWidget(w)

    def set_expanded(self, expanded: bool, animate: bool = True) -> None:
        was = self._expanded
        self._expanded = expanded
        self._apply_chrome(expanded)

        if self._anim is not None:
            self._anim.stop()

        if expanded:
            target = max(180, self._content.sizeHint().height(), 240)
            self.body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        else:
            target = 0
            self.body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        start = self.body.maximumHeight()
        if start >= _QWIDGETSIZE_MAX // 2:
            start = max(0, self.body.height())

        if not animate or (was == expanded and start == (target if not expanded else start)):
            self.body.setMaximumHeight(_QWIDGETSIZE_MAX if expanded else 0)
            return

        # 折叠前若已放开高度上限，先钉到当前高度再动画
        if start >= _QWIDGETSIZE_MAX // 2:
            self.body.setMaximumHeight(max(0, self.body.height()))
            start = self.body.maximumHeight()

        anim = QPropertyAnimation(self.body, b"maximumHeight", self)
        anim.setDuration(220)
        anim.setStartValue(max(0, start if not expanded else 0 if start == 0 else start))
        if expanded and start == 0:
            anim.setStartValue(0)
        anim.setEndValue(0 if not expanded else target)
        anim.setEasingCurve(QEasingCurve.Type.InOutCubic)

        def _on_finished():
            if self._expanded:
                self.body.setMaximumHeight(_QWIDGETSIZE_MAX)
            else:
                self.body.setMaximumHeight(0)

        anim.finished.connect(_on_finished)
        self._anim = anim
        anim.start()

    def _apply_chrome(self, expanded: bool) -> None:
        self.chevron.setText("▾" if expanded else "▸")
        self.setProperty("expanded", expanded)
        self.header.setProperty("expanded", expanded)
        for w in (self, self.header):
            w.style().unpolish(w)
            w.style().polish(w)
            w.update()
