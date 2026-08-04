"""关于与使用说明：静态只读页，与业务逻辑解耦。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.config import read_app_version


class AboutPage(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("关于与使用说明")
        self.setModal(True)
        self.resize(480, 520)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setSpacing(14)

        version = read_app_version()
        title = QLabel(f"手机测试助手\nv{version}")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size:18px;font-weight:700;")
        body_layout.addWidget(title)

        slogan = QLabel("面向移动 App 功能测试：从 Android / iOS 手机提取日志、截图与录屏。")
        slogan.setObjectName("hint")
        slogan.setWordWrap(True)
        slogan.setAlignment(Qt.AlignCenter)
        body_layout.addWidget(slogan)

        body_layout.addWidget(self._section(
            "功能概览",
            "• 文件管理：浏览手机目录，相册式查看图片/视频，批量提取到电脑。\n"
            "• 应用日志：Android logcat；iOS App 沙盒日志或系统 syslog。\n"
            "• 设备连接：USB / Android 无线；iOS 配对引导向导。",
        ))
        body_layout.addWidget(self._section(
            "快速上手",
            "1. 连接手机并确认设备出现在顶部设备栏。\n"
            "2. 在「文件管理」选择工作目录，勾选媒体或文件后提取。\n"
            "3. 在「应用日志」选择测试 App，开始实时捕获或扫描日志文件。\n"
            "4. Android 需安装 Platform-Tools；iOS 需 Apple Mobile Device 驱动。",
        ))
        body_layout.addWidget(self._section(
            "下载与链接",
            "GitHub Releases：\n"
            "https://github.com/luosj977/phone-test-assistant/releases",
        ))
        body_layout.addWidget(self._section(
            "版权",
            "© 手机测试助手\n"
            "作者邮箱：luosj977@users.noreply.github.com\n"
            "联系邮箱：baigeifish@gmail.com\n"
            "本软件仅供测试辅助使用。",
        ))
        body_layout.addStretch(1)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        close_btn = buttons.button(QDialogButtonBox.Close)
        if close_btn:
            close_btn.setText("关闭")
            close_btn.setObjectName("secondary")
        root.addWidget(buttons)

    @staticmethod
    def _section(title: str, body: str) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        t = QLabel(title)
        t.setObjectName("sectionTitle")
        layout.addWidget(t)
        b = QLabel(body)
        b.setWordWrap(True)
        layout.addWidget(b)
        return box


def open_about_page(parent=None) -> None:
    AboutPage(parent).exec()
