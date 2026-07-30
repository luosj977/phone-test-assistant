"""可配置的 IoT App 测试 Profile（包名 / Bundle ID / 日志路径）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

_IOS_BUNDLE_ALIASES = {
    "com.hbxn.jackery": "com.hb.jackery",
}


def normalize_ios_bundle_id(bundle_id: str) -> str:
    bundle_id = (bundle_id or "").strip()
    return _IOS_BUNDLE_ALIASES.get(bundle_id, bundle_id)


@dataclass
class AppProfile:
    name: str
    android_package: str = ""
    ios_bundle_id: str = ""
    ios_log_dirs: List[str] = field(default_factory=lambda: ["/Library/Caches/HbLogs"])
    android_extra_log_paths: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "android_package": self.android_package,
            "ios_bundle_id": self.ios_bundle_id,
            "ios_log_dirs": list(self.ios_log_dirs),
            "android_extra_log_paths": list(self.android_extra_log_paths),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppProfile":
        return cls(
            name=str(data.get("name", "") or "未命名"),
            android_package=str(data.get("android_package", "") or ""),
            ios_bundle_id=normalize_ios_bundle_id(str(data.get("ios_bundle_id", "") or "")),
            ios_log_dirs=list(data.get("ios_log_dirs") or ["/Library/Caches/HbLogs"]),
            android_extra_log_paths=list(data.get("android_extra_log_paths") or []),
        )

    def package_for_platform(self, platform: str) -> str:
        if platform == "ios":
            return self.ios_bundle_id
        return self.android_package

    def extra_log_paths_for_platform(self, platform: str) -> List[str]:
        if platform == "ios":
            return list(self.ios_log_dirs)
        return list(self.android_extra_log_paths)


DEFAULT_PROFILES: List[Dict[str, Any]] = [
    AppProfile(
        name="Jackery",
        ios_bundle_id="com.hb.jackery",
        ios_log_dirs=["/Library/Caches/HbLogs"],
    ).to_dict(),
]


def normalize_profiles(raw: Any) -> List[AppProfile]:
    if not raw or not isinstance(raw, list):
        return [AppProfile.from_dict(p) for p in DEFAULT_PROFILES]
    profiles = [AppProfile.from_dict(p) for p in raw if isinstance(p, dict) and p.get("name")]
    return profiles or [AppProfile.from_dict(p) for p in DEFAULT_PROFILES]


def find_profile(profiles: List[AppProfile], name: str) -> AppProfile | None:
    for p in profiles:
        if p.name == name:
            return p
    return None
