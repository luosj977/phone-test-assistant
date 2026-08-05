"""兼容入口：样式已迁移至 ui.theme.ThemeManager。"""
from ui.theme.theme_manager import _build_qss
from ui.theme.tokens import LIGHT

# 保留旧符号，避免外部引用报错；实际入口应使用 ThemeManager.apply()
APP_QSS = _build_qss(LIGHT)
