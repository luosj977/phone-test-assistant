"""Android ADB 后端：包装 AdbManager 并实现 DeviceBackend 协议。"""
from __future__ import annotations

import os
import subprocess
from typing import Callable, List, Literal, Optional

from .adb_manager import IMAGE_EXTS, VIDEO_EXTS, AdbError, AdbManager, guess_file_type
from .device_backend import DeviceBackend, DeviceError, MediaKind
from .models import AppPackage, Device, RemoteEntry, RemoteFile

SCREENSHOT_DIRS = [
    "/sdcard/Pictures/Screenshots",
    "/sdcard/DCIM/Screenshots",
]
RECORDING_DIRS = [
    "/sdcard/DCIM/ScreenRecords",
    "/sdcard/Movies/ScreenRecords",
]


class AdbBackend:
    platform: Literal["android", "ios"] = "android"

    def __init__(self, adb_path: str = "adb"):
        self._adb = AdbManager(adb_path)

    @property
    def adb(self) -> AdbManager:
        return self._adb

    def check_ready(self) -> str:
        try:
            return self._adb.check_adb()
        except AdbError as exc:
            raise DeviceError(str(exc)) from exc

    def start_server(self):
        self._adb.start_server()

    def list_devices(self) -> List[Device]:
        return self._adb.list_devices()

    def connect(self, address: str) -> str:
        return self._adb.connect(address)

    def pair(self, address: str, code: str) -> str:
        return self._adb.pair(address, code)

    def disconnect(self, address: Optional[str] = None) -> str:
        return self._adb.disconnect(address)

    def enable_tcpip(self, serial: str, port: int = 5555) -> str:
        return self._adb.enable_tcpip(serial, port)

    def get_device_ip(self, serial: str) -> Optional[str]:
        return self._adb.get_device_ip(serial)

    def list_dir(self, serial: str, path: str) -> List[RemoteEntry]:
        return self._adb.list_dir(serial, path)

    def list_recent_media(
        self,
        serial: str,
        kind: MediaKind,
        limit: int = 10,
        roots: Optional[List[str]] = None,
    ) -> List[RemoteEntry]:
        if roots:
            search_roots = [p.strip() for p in roots if p and p.strip()]
        else:
            search_roots = list(SCREENSHOT_DIRS if kind == "screenshot" else RECORDING_DIRS)
        allowed_exts = IMAGE_EXTS if kind == "screenshot" else VIDEO_EXTS
        collected: list[tuple[float, RemoteEntry]] = []

        for root in search_roots:
            if not self._adb.is_dir(serial, root):
                continue
            files = self._adb.find_files(serial, root)
            for fp in files:
                ext = os.path.splitext(fp)[1].lower()
                if ext not in allowed_exts:
                    continue
                mtime = self._adb.remote_mtime(serial, fp)
                if mtime is None:
                    mtime = 0.0
                size = self._adb.stat_size(serial, fp) or 0
                name = fp.rsplit("/", 1)[-1]
                collected.append((mtime, RemoteEntry(name=name, full_path=fp, is_dir=False, size=size)))

        collected.sort(key=lambda item: item[0], reverse=True)
        return [entry for _, entry in collected[:limit]]

    def expand_remote_paths(
        self,
        serial: str,
        remote_paths: List[str],
        progress_cb: Optional[Callable[[str], None]] = None,
        bundle_id: str = "",
    ) -> List[RemoteFile]:
        del bundle_id
        try:
            return self._adb.expand_remote_paths(serial, remote_paths, progress_cb=progress_cb)
        except AdbError as exc:
            raise DeviceError(str(exc)) from exc

    def pull_file_blocking(
        self,
        serial: str,
        remote_path: str,
        local_path: str,
        timeout: Optional[float] = None,
        bundle_id: str = "",
    ) -> None:
        del bundle_id
        try:
            self._adb.pull_file_blocking(serial, remote_path, local_path, timeout=timeout)
        except AdbError as exc:
            raise DeviceError(str(exc)) from exc

    def pull_to_cache(self, serial: str, remote_path: str) -> str:
        try:
            return self._adb.pull_to_cache(serial, remote_path)
        except AdbError as exc:
            raise DeviceError(str(exc)) from exc

    def read_remote_prefix(self, serial: str, remote_path: str, max_bytes: int = 384 * 1024) -> bytes:
        try:
            return self._adb.read_remote_prefix(serial, remote_path, max_bytes=max_bytes)
        except AdbError as exc:
            raise DeviceError(str(exc)) from exc

    def thumb_cache_path(self, serial: str, remote_path: str) -> str:
        return self._adb.thumb_cache_path(serial, remote_path)

    def remove_remote_file(self, serial: str, remote_path: str, bundle_id: str = "") -> None:
        del bundle_id
        self._adb.remove_remote_file(serial, remote_path)

    def delete_remote_files(self, serial: str, paths: List[str], bundle_id: str = "") -> None:
        del bundle_id
        self._adb.delete_remote_files(serial, paths)

    def list_packages(self, serial: str, third_party_only: bool = True) -> List[AppPackage]:
        return self._adb.list_packages(serial, third_party_only=third_party_only)

    def get_pid(self, serial: str, package: str) -> Optional[str]:
        return self._adb.get_pid(serial, package)

    def clear_live_log_buffer(self, serial: str) -> None:
        self._adb.clear_logcat(serial)

    def build_live_log_popen(self, serial: str, filter_text: Optional[str], level: str = "V") -> subprocess.Popen:
        pid = filter_text if filter_text and filter_text.isdigit() else None
        if filter_text and not pid:
            pid = self.get_pid(serial, filter_text)
        return self._adb.build_logcat_popen(serial, pid, level)

    def find_app_log_files(
        self,
        serial: str,
        package: str,
        extra_paths: Optional[List[str]] = None,
    ) -> List[RemoteEntry]:
        return self._adb.find_app_log_files(serial, package, extra_paths=extra_paths)

    def read_remote_text(
        self, serial: str, path: str, max_bytes: int = 512 * 1024, bundle_id: str = ""
    ) -> str:
        del bundle_id
        try:
            return self._adb.read_remote_text(serial, path, max_bytes=max_bytes)
        except AdbError as exc:
            raise DeviceError(str(exc)) from exc
