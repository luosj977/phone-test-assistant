"""应用配置的持久化存储，保存于 %APPDATA%\\AdbWirelessTool\\config.json。"""
from __future__ import annotations

import json
import os
import shutil
from typing import Any, Dict, List, Optional

from .media_shortcuts import (
    DEFAULT_ANDROID_MEDIA_SHORTCUTS,
    DEFAULT_IOS_MEDIA_SHORTCUTS,
    default_media_shortcuts,
    media_dirs_for_role,
    media_shortcuts_config_key,
    normalize_media_shortcuts,
)

APP_DIR_NAME = "AdbWirelessTool"

DEFAULTS: Dict[str, Any] = {
    "adb_path": "adb",
    "save_dir": "",
    "save_dir_android": "",
    "save_dir_ios": "",
    "third_party_only": True,
    "auto_refresh_devices": True,
    "recent_media_limit": 10,
    "last_android_package": "",
    "last_ios_bundle_id": "",
    "last_selected_profile": "示例 App",
    "app_profiles": None,
    "log_max_duration_sec": 1800,
    "log_max_file_mb": 50,
    "ios_log_source": "sandbox",
    "android_media_shortcuts": [dict(item) for item in DEFAULT_ANDROID_MEDIA_SHORTCUTS],
    "ios_media_shortcuts": [dict(item) for item in DEFAULT_IOS_MEDIA_SHORTCUTS],
    "theme": "light",
    "video_codec": "h264",
    "transcode_quality": "balanced",
}


def _config_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_DIR_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def _config_path() -> str:
    return os.path.join(_config_dir(), "config.json")


def normalize_ios_bundle_id(bundle_id: str) -> str:
    return (bundle_id or "").strip()


def default_save_dir() -> str:
    docs = os.path.join(os.path.expanduser("~"), "Documents", "AdbWirelessTool_导出")
    return docs


def autodetect_adb() -> Optional[str]:
    """尝试在 PATH 及常见 Android SDK 安装位置自动寻找 adb.exe。"""
    found = shutil.which("adb")
    if found:
        return found
    candidates = [
        os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"),
        os.path.expandvars(r"%ANDROID_HOME%\platform-tools\adb.exe"),
        os.path.expandvars(r"%ANDROID_SDK_ROOT%\platform-tools\adb.exe"),
        r"C:\platform-tools\adb.exe",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def read_app_version() -> str:
    try:
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        path = os.path.join(root, "version.txt")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                return f.read().strip()
    except OSError:
        pass
    return "dev"


class Config:
    def __init__(self):
        self._data: Dict[str, Any] = dict(DEFAULTS)
        self.load()

    def load(self):
        path = _config_path()
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for key in DEFAULTS:
                    if key in data:
                        self._data[key] = data[key]
            except (json.JSONDecodeError, OSError):
                pass
        if not self._data.get("adb_path"):
            self._data["adb_path"] = autodetect_adb() or "adb"
        if not self._data.get("save_dir"):
            self._data["save_dir"] = default_save_dir()
        ios_bundle = self._data.get("last_ios_bundle_id", "")
        fixed = normalize_ios_bundle_id(ios_bundle)
        if fixed != ios_bundle:
            self._data["last_ios_bundle_id"] = fixed
            self.save()
        if not self._data.get("app_profiles"):
            from .app_profiles import DEFAULT_PROFILES

            self._data["app_profiles"] = list(DEFAULT_PROFILES)
        for platform in ("android", "ios"):
            key = media_shortcuts_config_key(platform)
            self._data[key] = normalize_media_shortcuts(self._data.get(key), platform)

    def save(self):
        try:
            with open(_config_path(), "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key: str, default=None):
        return self._data.get(key, default)

    def set(self, key: str, value: Any):
        self._data[key] = value
        self.save()

    def get_profiles(self):
        from .app_profiles import normalize_profiles

        return normalize_profiles(self._data.get("app_profiles"))

    def set_profiles(self, profiles):
        self._data["app_profiles"] = [p.to_dict() for p in profiles]
        self.save()

    def get_selected_profile(self):
        from .app_profiles import find_profile

        name = self._data.get("last_selected_profile", "")
        profile = find_profile(self.get_profiles(), name)
        if profile:
            return profile
        profiles = self.get_profiles()
        return profiles[0] if profiles else None

    def save_dir_for_platform(self, platform: str) -> str:
        key = "save_dir_ios" if platform == "ios" else "save_dir_android"
        specific = (self._data.get(key) or "").strip()
        if specific:
            return specific
        return (self._data.get("save_dir") or "").strip() or default_save_dir()

    def set_save_dir_for_platform(self, platform: str, path: str):
        key = "save_dir_ios" if platform == "ios" else "save_dir_android"
        self._data[key] = path
        if not self._data.get("save_dir"):
            self._data["save_dir"] = path
        self.save()

    def get_media_shortcuts(self, platform: str) -> List[Dict[str, str]]:
        key = media_shortcuts_config_key(platform)
        return normalize_media_shortcuts(self._data.get(key), platform)

    def set_media_shortcuts(self, platform: str, items: List[Dict[str, str]]):
        key = media_shortcuts_config_key(platform)
        self._data[key] = normalize_media_shortcuts(items, platform)
        self.save()

    def reset_media_shortcuts(self, platform: str) -> List[Dict[str, str]]:
        items = default_media_shortcuts(platform)
        self.set_media_shortcuts(platform, items)
        return items

    def media_dirs_for_role(self, platform: str, role: str) -> List[str]:
        return media_dirs_for_role(self.get_media_shortcuts(platform), role)
