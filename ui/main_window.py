"""应用主窗口：自绘标题栏 + 顶部设备栏 + 功能标签页。

参照现代桌面应用的做法去除系统自带标题栏（含默认「手机测试助手」文字与系统按钮），
改为自绘 TitleBar；窗口的移动/缩放/最小化/最大化/关闭均由本文件与 TitleBar 协同实现。
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QMainWindow,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.state import AppState
from ui.about_page import open_about_page
from ui.components.title_bar import TitleBar
from ui.device_bar import DeviceBar
from ui.log_tab import LogTab
from ui.media_tab import MediaTab
from ui.settings_tab import SettingsTab

_RESIZE_MARGIN = 6  # 无边框窗口边缘可拖拽缩放的判定宽度（像素）
_SHADOW_MARGIN = 10


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("手机测试助手")
        # 去掉系统标题栏/边框，改为自绘 TitleBar + 全局事件过滤实现的边缘缩放
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(1080, 760)
        self.setMinimumSize(900, 600)

        self._restore_geometry: QRect | None = None
        self._pseudo_maximized = False

        self.state = AppState()

        outer = QWidget()
        outer.setObjectName("centralWidget")
        self.setCentralWidget(outer)
        self._outer_layout = QVBoxLayout(outer)
        self._outer_layout.setContentsMargins(
            _SHADOW_MARGIN, _SHADOW_MARGIN, _SHADOW_MARGIN, _SHADOW_MARGIN
        )
        self._outer_layout.setSpacing(0)

        surface = QWidget()
        surface.setObjectName("windowSurface")
        self._outer_layout.addWidget(surface)

        self._window_shadow = QGraphicsDropShadowEffect(self)
        self._window_shadow.setBlurRadius(24)
        self._window_shadow.setOffset(0, 3)
        self._window_shadow.setColor(QColor(65, 65, 65, 105))
        surface.setGraphicsEffect(self._window_shadow)

        surface_layout = QVBoxLayout(surface)
        surface_layout.setContentsMargins(0, 0, 0, 0)
        surface_layout.setSpacing(0)

        self.title_bar = TitleBar(self, "手机测试助手")
        self.title_bar.help_requested.connect(lambda: open_about_page(self))
        surface_layout.addWidget(self.title_bar)

        # content 单独承载原有内边距，边缘空白区域用于鼠标悬停时判定缩放
        content = QWidget()
        content.setObjectName("windowContent")
        content.setMouseTracking(True)
        surface_layout.addWidget(content, 1)

        layout = QVBoxLayout(content)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)

        self.device_bar = DeviceBar(self.state, self)
        layout.addWidget(self.device_bar)

        self.tabs = QTabWidget()
        self.media_tab = MediaTab(self.state)
        self.log_tab = LogTab(self.state)
        self.settings_tab = SettingsTab(self.state)
        self.tabs.addTab(self.media_tab, "文件管理")
        self.tabs.addTab(self.log_tab, "应用日志")
        self.tabs.addTab(self.settings_tab, "设置")
        layout.addWidget(self.tabs, 1)

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def refresh_devices(self):
        self.device_bar.refresh_devices()

    # ---- 窗口控制：最大化改为手动铺满"可用区域"而非调用系统 showMaximized， ----
    # ---- 否则无边框窗口在 Windows 上最大化会盖住任务栏。 ----
    def is_effectively_maximized(self) -> bool:
        return self._pseudo_maximized

    def toggle_maximize(self) -> None:
        if self._pseudo_maximized:
            if self._restore_geometry is not None:
                self.setGeometry(self._restore_geometry)
            self._pseudo_maximized = False
        else:
            self._restore_geometry = self.geometry()
            screen = self.screen() or QApplication.primaryScreen()
            if screen is not None:
                self.setGeometry(screen.availableGeometry())
            self._pseudo_maximized = True
        self._sync_window_shadow()
        self.title_bar.set_maximized(self._pseudo_maximized)

    def _sync_window_shadow(self) -> None:
        margin = 0 if self._pseudo_maximized else _SHADOW_MARGIN
        self._outer_layout.setContentsMargins(margin, margin, margin, margin)
        self._window_shadow.setEnabled(not self._pseudo_maximized)

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.WindowStateChange and self.isMaximized():
            # 系统级最大化（如双击任务栏图标）也纳入伪最大化状态跟踪
            self._pseudo_maximized = True
            self._sync_window_shadow()
            self.title_bar.set_maximized(True)
        super().changeEvent(event)

    # ---- 无边框窗口的边缘拖拽缩放：全局事件过滤，仅在贴边窄带内响应鼠标按下 ----
    def eventFilter(self, obj, event):
        if (
            event.type() == QEvent.Type.MouseButtonPress
            and isinstance(obj, QWidget)
            and obj.window() is self
            and event.button() == Qt.MouseButton.LeftButton
            and not self._pseudo_maximized
            and not self.isMaximized()
        ):
            edges = self._edge_at(event.globalPosition().toPoint())
            if edges:
                handle = self.windowHandle()
                if handle is not None:
                    handle.startSystemResize(edges)
                    return True
        return super().eventFilter(obj, event)

    def _edge_at(self, global_pos: QPoint) -> Qt.Edge:
        geo = self.geometry()
        m = _RESIZE_MARGIN
        edges = Qt.Edge(0)
        if global_pos.x() <= geo.left() + m:
            edges |= Qt.Edge.LeftEdge
        if global_pos.x() >= geo.right() - m:
            edges |= Qt.Edge.RightEdge
        if global_pos.y() <= geo.top() + m:
            edges |= Qt.Edge.TopEdge
        if global_pos.y() >= geo.bottom() - m:
            edges |= Qt.Edge.BottomEdge
        return edges
