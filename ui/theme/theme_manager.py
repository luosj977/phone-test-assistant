"""主题管理：生成 QSS、切换浅/深色、持久化。"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from ui.theme.tokens import tokens_for


def _build_qss(t: dict[str, str]) -> str:
    return f"""
QWidget {{
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 14px;
    color: {t["text_primary"]};
    selection-background-color: {t["selection_bg"]};
    selection-color: {t["selection_fg"]};
}}

QMainWindow {{
    background: transparent;
}}
QWidget#centralWidget {{
    background: transparent;
}}
QWidget#windowSurface {{
    background: {t["bg_primary"]};
    border: 1px solid {t["border_default"]};
    border-radius: 6px;
}}
QWidget#windowContent,
QWidget#logTab,
QWidget#settingsTab,
QWidget#settingsContent,
QWidget#logPanelColumn,
QWidget#logPanelOutput,
QStackedWidget#logStack,
QWidget#settingsViewport,
QWidget#logOptionsViewport {{
    background: transparent;
}}

QMenuBar {{
    background: {t["bg_primary"]};
    color: {t["text_primary"]};
    border-bottom: 1px solid {t["border_default"]};
    padding: 2px 4px;
}}
QMenuBar::item {{
    background: transparent;
    padding: 4px 10px;
    border-radius: 4px;
}}
QMenuBar::item:selected {{
    background: {t["bg_tertiary"]};
}}
QMenu {{
    background: {t["bg_secondary"]};
    border: 1px solid {t["border_default"]};
    color: {t["text_primary"]};
    padding: 4px;
}}
QMenu::item {{
    padding: 6px 24px 6px 12px;
    border-radius: 4px;
}}
QMenu::item:selected {{
    background: {t["accent_muted"]};
}}

/* 自绘标题栏：替代系统默认标题栏，仿现代桌面应用（如 VS Code）风格 */
QWidget#customTitleBar {{
    background: {t["bg_secondary"]};
    border-bottom: 1px solid {t["border_default"]};
}}
QLabel#titleBarText {{
    color: {t["text_primary"]};
    font-weight: 600;
    font-size: 13px;
}}
QPushButton#titleBarButton {{
    background: transparent;
    color: {t["text_secondary"]};
    border: none;
    border-radius: {t["ctrl_radius"]};
    padding: 5px 12px;
    font-weight: 500;
}}
QPushButton#titleBarButton:hover {{
    background: {t["bg_tertiary"]};
    color: {t["text_primary"]};
}}
QPushButton#titleBarMinButton, QPushButton#titleBarMaxButton {{
    background: transparent;
    color: {t["text_secondary"]};
    border: none;
    border-radius: 0;
    font-size: 14px;
    font-weight: 500;
    padding: 0;
}}
QPushButton#titleBarMinButton:hover, QPushButton#titleBarMaxButton:hover {{
    background: {t["bg_tertiary"]};
    color: {t["text_primary"]};
}}
QPushButton#titleBarCloseButton {{
    background: transparent;
    color: {t["text_secondary"]};
    border: none;
    border-radius: 0;
    font-size: 13px;
    padding: 0;
}}
QPushButton#titleBarCloseButton:hover {{
    background: {t["error"]};
    color: {t["text_on_accent"]};
}}

QTabWidget::pane {{
    border: 1px solid {t["border_default"]};
    border-radius: {t["card_radius"]};
    background: {t["bg_secondary"]};
    top: -1px;
}}

QTabBar::tab {{
    background: transparent;
    padding: 9px 20px;
    margin-right: 4px;
    border-top-left-radius: {t["card_radius"]};
    border-top-right-radius: {t["card_radius"]};
    color: {t["text_secondary"]};
}}

QTabBar::tab:selected {{
    background: {t["bg_secondary"]};
    color: {t["accent"]};
    font-weight: 600;
    border: 1px solid {t["border_default"]};
    border-bottom: 2px solid {t["accent"]};
}}

QTabBar::tab:hover:!selected {{
    color: {t["text_primary"]};
    background: {t["bg_tertiary"]};
}}

QGroupBox {{
    border: 1px solid {t["border_default"]};
    border-radius: {t["card_radius"]};
    margin-top: 20px;
    padding: 18px 12px 12px 12px;
    background: {t["bg_secondary"]};
    font-weight: 600;
    color: {t["text_primary"]};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    top: 2px;
    padding: 0 6px;
    color: {t["text_secondary"]};
    background: {t["bg_secondary"]};
}}

QPushButton {{
    background: {t["bg_tertiary"]};
    color: {t["text_primary"]};
    border: 1px solid {t["border_default"]};
    border-radius: {t["ctrl_radius"]};
    padding: 6px 12px;
    font-weight: 500;
}}

QPushButton:hover {{ background: {t["border_default"]}; }}
QPushButton:pressed {{ background: {t["border_default"]}; }}
QPushButton:disabled {{ background: {t["bg_tertiary"]}; color: {t["text_muted"]}; }}

QPushButton#primary {{
    background: {t["accent"]};
    color: {t["text_on_accent"]};
    border: none;
    font-weight: 600;
}}
QPushButton#primary:hover {{ background: {t["accent_hover"]}; }}
QPushButton#primary:disabled {{
    background: {t["disabled_bg"]};
    color: {t["disabled_text"]};
}}

QPushButton#secondary {{
    background: {t["bg_secondary"]};
    color: {t["text_primary"]};
    border: 1px solid {t["border_default"]};
}}
QPushButton#secondary:hover {{ background: {t["bg_tertiary"]}; }}
QPushButton#secondary:disabled {{
    background: {t["bg_tertiary"]};
    color: {t["text_muted"]};
    border-color: {t["border_default"]};
}}

QPushButton#ghost {{
    background: transparent;
    color: {t["text_secondary"]};
    border: 1px solid {t["border_default"]};
    padding: 4px 10px;
    font-weight: 400;
}}
QPushButton#ghost:hover {{
    background: {t["bg_tertiary"]};
    color: {t["text_primary"]};
}}
QPushButton#ghost:disabled {{
    color: {t["text_muted"]};
}}

QPushButton#danger {{
    background: transparent;
    color: {t["error"]};
    border: 1px solid {t["error"]};
}}
QPushButton#danger:hover {{
    background: {t["error"]};
    color: {t["text_on_accent"]};
}}

QPushButton#iconButton {{
    background: transparent;
    color: {t["text_secondary"]};
    border: 1px solid {t["border_default"]};
    border-radius: {t["ctrl_radius"]};
    padding: 6px 10px;
    min-width: 32px;
}}
QPushButton#iconButton:hover {{
    background: {t["bg_tertiary"]};
    color: {t["text_primary"]};
}}

QLineEdit, QComboBox, QSpinBox {{
    border: 1px solid {t["border_default"]};
    border-radius: {t["ctrl_radius"]};
    padding: 5px 8px;
    background: {t["bg_secondary"]};
    color: {t["text_primary"]};
    selection-background-color: {t["selection_bg"]};
    selection-color: {t["selection_fg"]};
}}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border: 1px solid {t["border_focus"]};
}}

QComboBox::drop-down {{
    border: none;
    width: 20px;
}}
QComboBox QAbstractItemView {{
    background: {t["bg_secondary"]};
    border: 1px solid {t["border_default"]};
    selection-background-color: {t["selection_bg"]};
    selection-color: {t["selection_fg"]};
    color: {t["text_primary"]};
}}

QComboBox#logModeCombo {{
    background: {t["bg_secondary"]};
    border: 1px solid {t["border_focus"]};
    border-top-right-radius: 0;
    border-bottom-right-radius: 0;
    color: {t["text_primary"]};
    font-weight: 600;
    padding: 6px 10px;
}}
QComboBox#logModeCombo::drop-down {{
    width: 0;
    border: none;
}}
QToolButton#logModeArrow {{
    background: {t["bg_secondary"]};
    color: {t["text_secondary"]};
    border: 1px solid {t["border_focus"]};
    border-left: none;
    border-top-right-radius: {t["ctrl_radius"]};
    border-bottom-right-radius: {t["ctrl_radius"]};
    font-size: 10px;
}}
QToolButton#logModeArrow:hover {{
    background: {t["accent_muted"]};
    color: {t["text_primary"]};
}}

/* 扁平下拉/输入：去掉方框边框，看起来像纯文本，仍可点击选择/编辑 */
QComboBox#flatCombo {{
    border: 1px solid transparent;
    border-radius: {t["ctrl_radius"]};
    background: transparent;
    padding: 4px 6px;
    color: {t["text_primary"]};
    font-weight: 600;
}}
QComboBox#flatCombo:hover {{
    background: {t["bg_tertiary"]};
    border: 1px solid {t["border_default"]};
}}
QComboBox#flatCombo:focus {{
    background: {t["bg_secondary"]};
    border: 1px solid {t["border_focus"]};
}}
QComboBox#flatCombo::drop-down {{
    border: none;
    width: 16px;
}}
QComboBox#flatCombo QLineEdit {{
    border: none;
    background: transparent;
    padding: 0;
    font-weight: 600;
}}

/* 只读可复制字段：选中复制包名 / Bundle ID */
QLineEdit#copyableField {{
    border: 1px solid transparent;
    border-radius: {t["ctrl_radius"]};
    background: transparent;
    padding: 4px 8px;
    color: {t["text_primary"]};
    selection-background-color: {t["selection_bg"]};
    selection-color: {t["selection_fg"]};
}}
QLineEdit#copyableField:hover {{
    background: {t["bg_tertiary"]};
    border: 1px solid {t["border_default"]};
}}

QListWidget, QTreeWidget, QPlainTextEdit, QTextEdit, QTreeView {{
    border: 1px solid {t["border_default"]};
    border-radius: {t["ctrl_radius"]};
    background: {t["bg_secondary"]};
    color: {t["text_primary"]};
    outline: none;
}}

QTreeWidget::item, QTreeView::item, QListWidget::item {{
    padding: 4px 6px;
    border-radius: 4px;
}}
QTreeWidget::item:selected, QTreeView::item:selected, QListWidget::item:selected {{
    background: {t["selection_bg"]};
    color: {t["selection_fg"]};
}}
QTreeWidget::item:hover, QTreeView::item:hover, QListWidget::item:hover {{
    background: {t["bg_tertiary"]};
}}

/* 日志展示区：仿 Markdown 代码块——浅底深字/深底浅字 + 圆角，而不是一块纯黑 */
QPlainTextEdit#logView {{
    background: {t["log_bg"]};
    color: {t["log_fg"]};
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: 12px;
    border: 1px solid {t["log_border"]};
    border-radius: {t["card_radius"]};
    padding: 10px 12px;
    selection-background-color: {t["selection_bg"]};
    selection-color: {t["selection_fg"]};
}}

QProgressBar {{
    border: 1px solid {t["border_default"]};
    border-radius: 3px;
    background: {t["progress_track"]};
    text-align: center;
    min-height: 10px;
    max-height: 14px;
    color: {t["text_muted"]};
    font-size: 11px;
}}

QProgressBar::chunk {{
    background-color: {t["accent"]};
    border-radius: 2px;
}}

QProgressBar#progressSuccess::chunk {{
    background-color: {t["success"]};
}}

QLabel#statusOk {{ color: {t["success"]}; font-weight: 600; }}
QLabel#statusWarn {{ color: {t["warning"]}; font-weight: 600; }}
QLabel#statusErr {{ color: {t["error"]}; font-weight: 600; }}
QLabel#hint {{ color: {t["text_muted"]}; font-size: 12px; }}
QLabel#sectionTitle {{
    color: {t["text_secondary"]};
    font-size: 12px;
    font-weight: 600;
}}

QLabel#platformBadge {{
    font-weight: 600;
    font-size: 12px;
    padding: 4px 8px;
    border-radius: 4px;
    background: {t["badge_bg"]};
    color: {t["badge_fg"]};
    qproperty-alignment: AlignCenter;
}}

QCheckBox {{
    spacing: 6px;
    color: {t["text_primary"]};
}}
QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {t["border_default"]};
    border-radius: 3px;
    background: {t["bg_secondary"]};
}}
QCheckBox::indicator:checked {{
    background: {t["accent"]};
    border-color: {t["accent"]};
}}

QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {t["border_default"]};
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {t["text_muted"]};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {t["border_default"]};
    border-radius: 4px;
    min-width: 24px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

QSplitter::handle {{
    background: {t["border_default"]};
}}
QSplitter::handle:horizontal {{
    width: 3px;
}}
QSplitter::handle:vertical {{
    height: 3px;
}}

/* 相册（MediaGallery）为自绘 QAbstractScrollArea，颜色直接取 tokens 绘制，无需 QSS */

QWidget#fileListRow {{
    background: transparent;
    border-left: 2px solid transparent;
    border-radius: 4px;
}}
QWidget#fileListRow[selected="true"] {{
    background: {t["accent_muted"]};
    border-left: 2px solid {t["accent"]};
}}

QWidget#segmentedBar {{
    background: {t["bg_tertiary"]};
    border-radius: {t["ctrl_radius"]};
    padding: 2px;
}}
QPushButton#segmentBtn {{
    background: transparent;
    color: {t["text_secondary"]};
    border: none;
    border-radius: 4px;
    padding: 6px 14px;
    font-weight: 500;
}}
QPushButton#segmentBtn:hover {{
    color: {t["text_primary"]};
}}
QPushButton#segmentBtn[active="true"] {{
    background: {t["bg_secondary"]};
    color: {t["text_primary"]};
    font-weight: 600;
}}

QWidget#deviceBar {{
    background: {t["bg_primary"]};
}}

QWidget#transferPanel {{
    background: transparent;
    border: none;
    max-height: 48px;
}}

QFrame#collapsibleFrame {{
    background: {t["bg_secondary"]};
    border: 1px solid {t["border_default"]};
    border-radius: {t["card_radius"]};
}}
QWidget#collapsibleHeader {{
    background: {t["bg_secondary"]};
    border-bottom: 1px solid {t["border_default"]};
    border-top-left-radius: {t["card_radius"]};
    border-top-right-radius: {t["card_radius"]};
}}
QWidget#collapsibleHeader[expanded="true"] {{
    background: {t["bg_secondary"]};
}}
QLabel#collapsibleTitle {{
    font-weight: 600;
    color: {t["text_primary"]};
}}
QLabel#collapsibleChevron {{
    color: {t["text_muted"]};
    font-weight: 700;
}}
QWidget#collapsibleBody {{
    background: {t["bg_secondary"]};
}}

QFrame#extractFrame {{
    background: {t["bg_secondary"]};
    border: 1px solid {t["border_default"]};
    border-radius: {t["card_radius"]};
}}
QLabel#extractFrameTitle {{
    font-weight: 600;
    color: {t["text_primary"]};
}}


QWidget#sideNavRail {{
    background: {t["bg_tertiary"]};
    border: 1px solid {t["border_default"]};
    border-radius: {t["card_radius"]};
}}
QLabel#sideNavRailText {{
    color: {t["text_secondary"]};
    font-size: 12px;
    font-weight: 600;
}}
"""


class ThemeManager(QObject):
    theme_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._theme = "light"
        self._config = None

    def bind_config(self, config) -> None:
        self._config = config
        saved = (config.get("theme") or "light").strip().lower()
        self._theme = "dark" if saved == "dark" else "light"

    @property
    def theme(self) -> str:
        return self._theme

    def is_dark(self) -> bool:
        return self._theme == "dark"

    def apply(self, theme: Optional[str] = None) -> None:
        if theme is not None:
            self._theme = "dark" if theme == "dark" else "light"
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.setStyleSheet(_build_qss(tokens_for(self._theme)))
        if self._config is not None:
            self._config.set("theme", self._theme)
        self.theme_changed.emit(self._theme)

    def toggle(self) -> str:
        nxt = "light" if self._theme == "dark" else "dark"
        self.apply(nxt)
        return nxt


_manager: Optional[ThemeManager] = None


def get_theme_manager() -> ThemeManager:
    global _manager
    if _manager is None:
        _manager = ThemeManager()
    return _manager
