"""相册网格：自绘紧密瓦片，仅展示图片本体。

放弃 QListView::IconMode 实现：Qt 在该模式下对 dataChanged 的处理会牵动
整个视口重新布局/重绘，缩略图一张张到达时表现为持续闪烁。改为自行管理
几何与绘制的 QAbstractScrollArea：
  - 网格几何只在 resize / 数据变化时计算一次，缩略图到达从不触发重排；
  - 缩略图到达只 update() 对应瓦片的矩形，不牵动整视口；
  - 缩略图在到达时一次性裁剪缩放为定长瓦片，绘制时只 drawPixmap，不再
    每帧重新缩放，避免滚动时的重绘抖动。
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea, QFrame, QLabel, QSizePolicy

from core.adb_manager import guess_file_type
from core.models import RemoteEntry
from ui.theme import get_theme_manager
from ui.theme.tokens import tokens_for

# 仅展示图片本体：正方形瓦片，间距很小，近似「挨在一起」
TILE = 108
GAP = 2
_PREFETCH_ROWS = 1


class MediaGallery(QAbstractScrollArea):
    selection_changed = Signal()
    preview_requested = Signal(object)
    # 当前视口内尚未出图的图片路径（按可见顺序，通常很少）
    thumbs_needed = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # 隐藏纵向滚动条：之前贴着最后一列瓦片，看起来像是把内容挡住了一截；
        # 滚轮滚动依旧可用（QAbstractScrollArea 的滚动条对象仍在，只是不绘制）。
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

        self._entries: list[RemoteEntry] = []
        self._index_of: dict[str, int] = {}
        # 已就位的瓦片图（裁剪缩放到位，绘制时只 drawPixmap）
        self._tiles: dict[str, QPixmap] = {}
        self._selected: set[str] = set()
        self._cols = 1
        self._last_needed: list[str] = []

        self._empty_label = QLabel("此目录无图片或视频", self.viewport())
        self._empty_label.setObjectName("hint")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.hide()

        self._thumb_timer = QTimer(self)
        self._thumb_timer.setSingleShot(True)
        self._thumb_timer.setInterval(60)
        self._thumb_timer.timeout.connect(self._emit_visible_thumbs)

        self._theme_mgr = get_theme_manager()
        self._theme_mgr.theme_changed.connect(self._on_theme_changed)
        self._tokens = tokens_for(self._theme_mgr.theme)

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(160)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(480, 320)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(200, 160)

    # ------------------------------------------------------------------
    # 对外 API（与旧组件保持一致，media_tab 无需改动）
    # ------------------------------------------------------------------
    def clear(self) -> None:
        self._thumb_timer.stop()
        self._last_needed = []
        self._entries = []
        self._index_of = {}
        self._tiles.clear()
        self._selected.clear()
        self._empty_label.hide()
        self.verticalScrollBar().setRange(0, 0)
        self.viewport().update()

    def set_entries(self, entries: list[RemoteEntry]) -> None:
        self._thumb_timer.stop()
        self._last_needed = []
        self._tiles.clear()
        self._selected.clear()
        self._entries = list(entries)
        self._index_of = {e.full_path: i for i, e in enumerate(self._entries)}
        if not self._entries:
            self._empty_label.show()
            self._empty_label.setGeometry(self.viewport().rect())
            self.verticalScrollBar().setRange(0, 0)
            self.viewport().update()
            return
        self._empty_label.hide()
        self._relayout_geometry()
        self.viewport().update()
        QTimer.singleShot(0, self._schedule_thumbs)

    def set_pixmap(self, remote_path: str, pixmap: QPixmap) -> None:
        """缩略图到达：只烘焙一次、只刷新这一格，绝不整视口重绘。"""
        if pixmap.isNull():
            return
        if remote_path in self._tiles:
            return
        self._tiles[remote_path] = self._bake_tile(pixmap)
        row = self._index_of.get(remote_path)
        if row is None:
            return
        rect = self._tile_viewport_rect(row)
        if rect is not None:
            self.viewport().update(rect)

    def selected_entries(self) -> list[RemoteEntry]:
        return [e for e in self._entries if e.full_path in self._selected]

    def set_all_selected(self, selected: bool) -> None:
        if selected:
            self._selected = {e.full_path for e in self._entries}
        else:
            self._selected.clear()
        self.viewport().update()
        self.selection_changed.emit()

    def clear_selection(self) -> None:
        self.set_all_selected(False)

    # ------------------------------------------------------------------
    # 几何：只在数据/尺寸变化时计算，缩略图到达不触发
    # ------------------------------------------------------------------
    @staticmethod
    def _cell() -> int:
        return TILE + GAP

    def _relayout_geometry(self) -> None:
        cell = self._cell()
        width = max(self.viewport().width(), cell)
        self._cols = max(1, (width + GAP) // cell)
        n = len(self._entries)
        rows = (n + self._cols - 1) // self._cols if n else 0
        total_h = rows * cell
        vp_h = self.viewport().height()
        vbar = self.verticalScrollBar()
        vbar.setRange(0, max(0, total_h - vp_h))
        vbar.setSingleStep(cell)
        vbar.setPageStep(max(cell, vp_h))

    def _tile_rect_in_content(self, row: int) -> QRect:
        cell = self._cell()
        r, c = divmod(row, max(1, self._cols))
        return QRect(c * cell, r * cell, TILE, TILE)

    def _tile_viewport_rect(self, row: int) -> QRect | None:
        rect = self._tile_rect_in_content(row)
        y_off = self.verticalScrollBar().value()
        vp_rect = QRect(rect.x(), rect.y() - y_off, rect.width(), rect.height())
        if vp_rect.bottom() < 0 or vp_rect.top() > self.viewport().height():
            return None
        return vp_rect

    def _visible_row_range(self) -> tuple[int, int]:
        if not self._entries:
            return 0, 0
        cell = self._cell()
        cols = max(1, self._cols)
        y = self.verticalScrollBar().value()
        vp_h = max(self.viewport().height(), 1)
        first_row = max(0, y // cell - _PREFETCH_ROWS)
        last_row = (y + vp_h) // cell + _PREFETCH_ROWS
        start = first_row * cols
        end = min(len(self._entries), (last_row + 1) * cols)
        return start, end

    def _row_at(self, pos: QPoint) -> int | None:
        cell = self._cell()
        cols = max(1, self._cols)
        y = pos.y() + self.verticalScrollBar().value()
        x = pos.x()
        col = x // cell
        r = y // cell
        if col < 0 or col >= cols:
            return None
        if x - col * cell >= TILE or y - r * cell >= TILE:
            return None
        row = r * cols + col
        if 0 <= row < len(self._entries):
            return row
        return None

    # ------------------------------------------------------------------
    # 事件
    # ------------------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        old_cols = self._cols
        self._relayout_geometry()
        self._empty_label.setGeometry(self.viewport().rect())
        if self._cols != old_cols:
            self.viewport().update()
        self._schedule_thumbs()

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802
        super().scrollContentsBy(dx, dy)
        self._schedule_thumbs()

    def _schedule_thumbs(self, *_args) -> None:
        self._thumb_timer.start()

    def _emit_visible_thumbs(self) -> None:
        start, end = self._visible_row_range()
        needed: list[str] = []
        for row in range(start, end):
            entry = self._entries[row]
            path = entry.full_path
            if path in self._tiles:
                continue
            if guess_file_type(entry.name) not in ("image", "video"):
                continue
            needed.append(path)
        if needed == self._last_needed:
            return
        self._last_needed = needed
        self.thumbs_needed.emit(needed)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        row = self._row_at(event.position().toPoint() if hasattr(event, "position") else event.pos())
        if row is None:
            return
        path = self._entries[row].full_path
        if path in self._selected:
            self._selected.discard(path)
        else:
            self._selected.add(path)
        rect = self._tile_viewport_rect(row)
        if rect is not None:
            self.viewport().update(rect)
        self.selection_changed.emit()

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            super().mouseDoubleClickEvent(event)
            return
        row = self._row_at(event.position().toPoint() if hasattr(event, "position") else event.pos())
        if row is None:
            return
        self.preview_requested.emit(self._entries[row])

    def _on_theme_changed(self, _name: str) -> None:
        self._tokens = tokens_for(self._theme_mgr.theme)
        self.viewport().update()

    # ------------------------------------------------------------------
    # 绘制：只 drawPixmap，不做任何缩放/裁剪计算
    # ------------------------------------------------------------------
    def _bake_tile(self, pixmap: QPixmap) -> QPixmap:
        dpr = self.devicePixelRatioF()
        edge = max(1, int(TILE * dpr))
        scaled = pixmap.scaled(
            edge,
            edge,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = max(0, (scaled.width() - edge) // 2)
        y = max(0, (scaled.height() - edge) // 2)
        cropped = scaled.copy(x, y, edge, edge)
        cropped.setDevicePixelRatio(dpr)
        return cropped

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self.viewport())
        t = self._tokens
        painter.fillRect(event.rect(), QColor(t["bg_secondary"]))
        if not self._entries:
            painter.end()
            return

        y_off = self.verticalScrollBar().value()
        clip = event.rect()
        cell = self._cell()
        cols = max(1, self._cols)
        first_row = max(0, (clip.top() + y_off) // cell)
        last_row = (clip.bottom() + y_off) // cell
        start = first_row * cols
        end = min(len(self._entries), (last_row + 1) * cols)

        placeholder = QColor(t["bg_tertiary"])
        muted = QColor(t["text_muted"])
        accent = QColor(t["accent"])
        focus = QColor(t["border_focus"])
        on_accent = QColor(t["text_on_accent"])

        for row in range(start, end):
            entry = self._entries[row]
            content_rect = self._tile_rect_in_content(row)
            rect = QRect(content_rect.x(), content_rect.y() - y_off, TILE, TILE)
            if not rect.intersects(clip):
                continue
            tile = self._tiles.get(entry.full_path)
            if tile is not None:
                painter.drawPixmap(rect.topLeft(), tile)
                if guess_file_type(entry.name) == "video":
                    overlay = QColor(0, 0, 0, 80)
                    painter.fillRect(rect, overlay)
                    cx, cy = rect.center().x(), rect.center().y()
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(255, 255, 255, 200))
                    painter.drawEllipse(cx - 12, cy - 12, 24, 24)
                    painter.setBrush(QColor(0, 0, 0, 180))
                    tri = QPainterPath()
                    tri.moveTo(cx - 4, cy - 7)
                    tri.lineTo(cx - 4, cy + 7)
                    tri.lineTo(cx + 9, cy)
                    tri.closeSubpath()
                    painter.drawPath(tri)
            else:
                painter.fillRect(rect, placeholder)
                if guess_file_type(entry.name) == "video":
                    painter.setPen(muted)
                    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "▶")

            if entry.full_path in self._selected:
                overlay = QColor(accent)
                overlay.setAlpha(70)
                painter.fillRect(rect, overlay)
                painter.setPen(focus)
                painter.drawRect(rect.adjusted(0, 0, -1, -1))
                badge = QRect(rect.right() - 18, rect.top() + 2, 16, 16)
                painter.setBrush(accent)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(badge)
                painter.setPen(on_accent)
                painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, "✓")

        painter.end()

