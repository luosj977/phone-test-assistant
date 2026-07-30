"""应用配置的持久化存储，保存于 %APPDATA%\\AdbWirelessTool\\config.json。"""
from __future__ import annotations

import json
import os
import shutil
from typing import Any, Dict, Optional

APP_DIR_NAME = "AdbWirelessTool"

DEFAULTS: Dict[str, Any] = {
    "adb_path": "adb",
    "save_dir": "",
    "third_party_only": True,
    "auto_refresh_devices": True,
    "recent_media_limit": 10,
    "last_android_package": "",
    "last_ios_bundle_id": "com.hb.jackery",
}


def _config_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_DIR_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def _config_path() -> str:
    return os.path.join(_config_dir(), "config.json")


IOS_BUNDLE_ALIASES = {
    "com.hbxn.jackery": "com.hb.jackery",
}


def normalize_ios_bundle_id(bundle_id: str) -> str:
    bundle_id = (bundle_id or "").strip()
    return IOS_BUNDLE_ALIASES.get(bundle_id, bundle_id)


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
                self._data.update({k: v for k, v in data.items() if k in DEFAULTS})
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
