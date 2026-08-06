"""媒体快捷目录：截图/录屏页按钮与一键提取搜索路径。"""
from __future__ import annotations

from typing import Any, Dict, List, Literal

MediaRole = Literal["", "screenshot", "recording"]

DEFAULT_ANDROID_MEDIA_SHORTCUTS: List[Dict[str, str]] = [
    {"label": "截图", "path": "/sdcard/Pictures/Screenshots", "role": "screenshot"},
    {"label": "录屏", "path": "/sdcard/DCIM/ScreenRecords", "role": "recording"},
    {"label": "相机", "path": "/sdcard/DCIM/Camera", "role": ""},
    {"label": "下载", "path": "/sdcard/Download", "role": ""},
    {"label": "截图(备用)", "path": "/sdcard/DCIM/Screenshots", "role": "screenshot"},
    {"label": "录屏(备用)", "path": "/sdcard/Movies/ScreenRecords", "role": "recording"},
]

DEFAULT_IOS_MEDIA_SHORTCUTS: List[Dict[str, str]] = [
    {"label": "截图", "path": "/DCIM", "role": "screenshot"},
    {"label": "录屏", "path": "/DCIM", "role": "recording"},
    {"label": "相册", "path": "/DCIM", "role": ""},
]

_VALID_ROLES = {"", "screenshot", "recording"}


def media_shortcuts_config_key(platform: str) -> str:
    return "ios_media_shortcuts" if platform == "ios" else "android_media_shortcuts"


def default_media_shortcuts(platform: str) -> List[Dict[str, str]]:
    raw = DEFAULT_IOS_MEDIA_SHORTCUTS if platform == "ios" else DEFAULT_ANDROID_MEDIA_SHORTCUTS
    return [dict(item) for item in raw]


def normalize_media_shortcut(item: Any) -> Dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    label = str(item.get("label", "") or "").strip()
    path = str(item.get("path", "") or "").strip()
    if not label or not path:
        return None
    role = str(item.get("role", "") or "").strip()
    if role not in _VALID_ROLES:
        role = ""
    return {"label": label, "path": path, "role": role}


def normalize_media_shortcuts(raw: Any, platform: str) -> List[Dict[str, str]]:
    if not raw or not isinstance(raw, list):
        return default_media_shortcuts(platform)
    items: List[Dict[str, str]] = []
    for entry in raw:
        normalized = normalize_media_shortcut(entry)
        if normalized:
            items.append(normalized)
    return items or default_media_shortcuts(platform)


def media_dirs_for_role(items: List[Dict[str, str]], role: str) -> List[str]:
    paths: List[str] = []
    seen: set[str] = set()
    for item in items:
        if item.get("role") != role:
            continue
        path = item.get("path", "").strip()
        if not path or path in seen:
            continue
        seen.add(path)
        paths.append(path)
    return paths


def role_display_name(role: str) -> str:
    return {"screenshot": "截图", "recording": "录屏"}.get(role, "无")
