"""设备后端抽象：统一 Android / iOS 的文件浏览、拉取与日志接口。"""
from __future__ import annotations

import subprocess
from typing import Callable, List, Literal, Optional, Protocol

from .models import AppPackage, Device, RemoteEntry, RemoteFile

MediaKind = Literal["screenshot", "recording"]


class DeviceError(Exception):
    """设备操作失败。"""


class DeviceBackend(Protocol):
    platform: Literal["android", "ios"]

    def check_ready(self) -> str:
        """检测后端是否可用，返回版本或状态描述。"""
        ...

    def list_devices(self) -> List[Device]:
        ...

    def list_dir(self, serial: str, path: str) -> List[RemoteEntry]:
        ...

    def list_recent_media(
        self,
        serial: str,
        kind: MediaKind,
        limit: int = 10,
        roots: Optional[List[str]] = None,
    ) -> List[RemoteEntry]:
        ...

    def expand_remote_paths(
        self,
        serial: str,
        remote_paths: List[str],
        progress_cb: Optional[Callable[[str], None]] = None,
        bundle_id: str = "",
    ) -> List[RemoteFile]:
        ...

    def pull_file_blocking(
        self,
        serial: str,
        remote_path: str,
        local_path: str,
        timeout: Optional[float] = None,
        bundle_id: str = "",
    ) -> None:
        ...

    def pull_to_cache(self, serial: str, remote_path: str) -> str:
        ...

    def thumb_cache_path(self, serial: str, remote_path: str) -> str:
        ...

    def read_remote_prefix(
        self, serial: str, remote_path: str, max_bytes: int = 384 * 1024
    ) -> bytes:
        ...

    def remove_remote_file(self, serial: str, remote_path: str, bundle_id: str = "") -> None:
        ...

    def delete_remote_files(self, serial: str, paths: List[str], bundle_id: str = "") -> None:
        ...

    def list_packages(self, serial: str, third_party_only: bool = True) -> List[AppPackage]:
        ...

    def get_pid(self, serial: str, package: str) -> Optional[str]:
        ...

    def clear_live_log_buffer(self, serial: str) -> None:
        ...

    def build_live_log_popen(self, serial: str, filter_text: Optional[str], level: str = "V") -> subprocess.Popen:
        ...

    def find_app_log_files(
        self,
        serial: str,
        package: str,
        extra_paths: Optional[List[str]] = None,
    ) -> List[RemoteEntry]:
        ...

    def read_remote_text(
        self, serial: str, path: str, max_bytes: int = 512 * 1024, bundle_id: str = ""
    ) -> str:
        ...
