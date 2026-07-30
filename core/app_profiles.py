"""可配置的 App 测试 Profile（包名 / Bundle ID / 日志路径）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

DEFAULT_IOS_LOG_DIRS = ["/Library/Caches/Logs"]


def normalize_ios_bundle_id(bundle_id: str) -> str:
    return (bundle_id or "").strip()


@dataclass
class AppProfile:
    name: str
    android_package: str = ""
    ios_bundle_id: str = ""
    ios_log_dirs: List[str] = field(default_factory=lambda: list(DEFAULT_IOS_LOG_DIRS))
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
            ios_log_dirs=list(data.get("ios_log_dirs") or list(DEFAULT_IOS_LOG_DIRS)),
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
        name="示例 App",
        android_package="com.example.app",
        ios_bundle_id="com.example.app",
        ios_log_dirs=list(DEFAULT_IOS_LOG_DIRS),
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
