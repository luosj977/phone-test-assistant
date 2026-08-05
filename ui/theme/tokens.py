"""语义化色卡：参照 Cursor IDE 产品界面（非营销站橙配色）。

浅色：暖白/浅灰底 + 清晰蓝强调
深色：近黑底 + Accent Blue #4D9EFF
全部使用实色，避免 rgba（Qt QSS 兼容性差）。
"""
from __future__ import annotations

from typing import Dict

# Cursor Light / VS Code Light Modern 取向
LIGHT: Dict[str, str] = {
    "bg_primary": "#f3f3f3",
    "bg_secondary": "#ffffff",
    "bg_tertiary": "#ececec",
    "border_default": "#e5e5e5",
    "border_focus": "#0066b8",
    "text_primary": "#333333",
    "text_secondary": "#616161",
    "text_muted": "#8b8b8b",
    "text_on_accent": "#ffffff",
    "accent": "#0066b8",
    "accent_hover": "#005a9e",
    "accent_muted": "#e5f1fb",
    "selection_bg": "#9ecbf0",
    "selection_fg": "#1a1a1a",
    "success": "#388a34",
    "warning": "#bf8803",
    "error": "#c72e2e",
    "error_hover": "#a82525",
    "disabled_bg": "#d4d4d4",
    "disabled_text": "#f0f0f0",
    "log_bg": "#f6f8fa",
    "log_fg": "#24292f",
    "log_border": "#d7dbe0",
    "progress_track": "#ececec",
    "badge_bg": "#ececec",
    "badge_fg": "#616161",
    "card_radius": "6px",
    "ctrl_radius": "5px",
}

# Cursor Dark：近黑 + Accent Blue #4D9EFF
DARK: Dict[str, str] = {
    "bg_primary": "#181818",
    "bg_secondary": "#1f1f1f",
    "bg_tertiary": "#2a2a2a",
    "border_default": "#3c3c3c",
    "border_focus": "#4d9eff",
    "text_primary": "#cccccc",
    "text_secondary": "#9d9d9d",
    "text_muted": "#6e6e6e",
    "text_on_accent": "#ffffff",
    "accent": "#4d9eff",
    "accent_hover": "#3d8eef",
    "accent_muted": "#1a2a3d",
    "selection_bg": "#264f78",
    "selection_fg": "#ffffff",
    "success": "#3dd68c",
    "warning": "#f5a623",
    "error": "#f14c4c",
    "error_hover": "#e03e3e",
    "disabled_bg": "#3c3c3c",
    "disabled_text": "#6e6e6e",
    "log_bg": "#22272e",
    "log_fg": "#c9d1d9",
    "log_border": "#3c3c3c",
    "progress_track": "#2a2a2a",
    "badge_bg": "#2a2a2a",
    "badge_fg": "#9d9d9d",
    "card_radius": "6px",
    "ctrl_radius": "5px",
}


def tokens_for(theme: str) -> Dict[str, str]:
    return DARK if theme == "dark" else LIGHT
