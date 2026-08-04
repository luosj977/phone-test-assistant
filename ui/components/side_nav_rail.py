"""左侧导航：展开为目录树，折叠为竖向窄条。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


def _vertical_label(text: str) -> str:
    """将文字拆成竖排（每字一行）。"""
    return "\n".join(ch for ch in text if not ch.isspace())


class SideNavRail(QWidget):
    """折叠态竖条：顶部展开按钮 + 竖排「目录/目录树」。"""

    expand_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sideNavRail")
        self.setFixedWidth(36)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(10)

        self.expand_btn = QPushButton("›")
        self.expand_btn.setObjectName("iconButton")
        self.expand_btn.setFixedSize(28, 28)
        self.expand_btn.setToolTip("展开目录树")
        self.expand_btn.clicked.connect(self.expand_clicked.emit)
        layout.addWidget(self.expand_btn, 0, Qt.AlignHCenter)

        self.text_label = QLabel(_vertical_label("目录/目录树"))
        self.text_label.setObjectName("sideNavRailText")
        self.text_label.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.text_label.setWordWrap(False)
        layout.addWidget(self.text_label, 0, Qt.AlignHCenter)
        layout.addStretch(1)
