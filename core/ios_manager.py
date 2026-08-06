"""iOS 设备后端：基于 pymobiledevice3 的 AFC 文件访问与 syslog。"""
from __future__ import annotations

import asyncio
import hashlib
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, List, Literal, Optional

from .adb_manager import IMAGE_EXTS, LOG_EXTS, VIDEO_EXTS, guess_file_type
from .app_profiles import DEFAULT_IOS_LOG_DIRS
from .config import normalize_ios_bundle_id
from .device_backend import DeviceError, MediaKind
from .models import AppPackage, Device, RemoteEntry, RemoteFile

IOS_AVAILABLE = False
IOS_IMPORT_ERROR = ""
_IOS_DEPS: Any = None  # SimpleNamespace | False | None
_IOS_PULL_LOCK = threading.Lock()


def _package_installed(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None


def _load_ios_deps():
    """按需加载 pymobiledevice3。lockdown 子模块极慢，启动阶段不应 import。"""
    global _IOS_DEPS, IOS_AVAILABLE, IOS_IMPORT_ERROR
    if _IOS_DEPS is False:
        return None
    if _IOS_DEPS is not None:
        return _IOS_DEPS
    try:
        from pymobiledevice3.exceptions import MuxException, NotPairedError
        from pymobiledevice3.lockdown import LockdownClient, create_using_usbmux
        from pymobiledevice3.services.afc import AfcService
        from pymobiledevice3.services.house_arrest import HouseArrestService
        from pymobiledevice3.usbmux import list_devices as usbmux_list_devices

        _IOS_DEPS = SimpleNamespace(
            MuxException=MuxException,
            NotPairedError=NotPairedError,
            LockdownClient=LockdownClient,
            create_using_usbmux=create_using_usbmux,
            AfcService=AfcService,
            HouseArrestService=HouseArrestService,
            usbmux_list_devices=usbmux_list_devices,
        )
        IOS_AVAILABLE = True
        IOS_IMPORT_ERROR = ""
    except ImportError as exc:  # pragma: no cover
        _IOS_DEPS = False
        IOS_AVAILABLE = False
        IOS_IMPORT_ERROR = str(exc)
        return None
    return _IOS_DEPS


def _require_ios_deps():
    deps = _load_ios_deps()
    if deps is None:
        raise DeviceError(ios_dependency_hint())
    return deps


def ios_dependency_hint() -> str:
    if _load_ios_deps():
        return "pymobiledevice3 已安装"
    if _package_installed("pymobiledevice3"):
        return "pymobiledevice3 已安装，iOS 功能将在首次连接设备时初始化"
    err = IOS_IMPORT_ERROR or "未知"
    if getattr(sys, "frozen", False):
        if "IPython" in err:
            return (
                "打包版缺少 iOS 依赖模块（IPython），请更新到最新 Release 后重试。\n"
                f"导入错误：{err}"
            )
        return f"打包版 iOS 模块加载失败：{err}"
    return (
        "未安装 pymobiledevice3，请运行：pip install \"pymobiledevice3>=4.0\"\n"
        f"导入错误：{err}"
    )


def _pair_record_dir() -> Path:
    return Path.home() / ".pymobiledevice3"


def _pair_record_path(serial: str) -> Path:
    return _pair_record_dir() / f"{serial}.plist"


def _load_local_pair_record(serial: str) -> Optional[dict]:
    path = _pair_record_path(serial)
    if not path.is_file():
        return None
    try:
        return plistlib.loads(path.read_bytes())
    except (OSError, plistlib.InvalidFileException):
        return None


def _save_local_pair_record(serial: str, record: dict) -> None:
    folder = _pair_record_dir()
    folder.mkdir(parents=True, exist_ok=True)
    _pair_record_path(serial).write_bytes(plistlib.dumps(record))


def _run_async(coro):
    return asyncio.run(coro)


def _cache_root() -> str:
    base = os.path.join(tempfile.gettempdir(), "AdbWirelessTool", "cache")
    os.makedirs(base, exist_ok=True)
    return base


def _serial_cache_dir(serial: str) -> str:
    h = hashlib.md5(serial.encode("utf-8")).hexdigest()[:12]
    path = os.path.join(_cache_root(), h)
    os.makedirs(path, exist_ok=True)
    return path


def _mtime_from_stat(info: dict) -> float:
    raw = info.get("st_mtime")
    if isinstance(raw, datetime):
        return raw.timestamp()
    if raw is None:
        return 0.0
    try:
        value = float(raw)
        if value > 10**12:
            return value / (10**9)
        return value
    except (TypeError, ValueError):
        return 0.0


def _size_from_stat(info: dict) -> int:
    try:
        return int(info.get("st_size", 0))
    except (TypeError, ValueError):
        return 0


def _format_syslog_entry(entry) -> str:
    ts = entry.timestamp.strftime("%Y-%m-%d %H:%M:%S") if hasattr(entry, "timestamp") else ""
    level = getattr(getattr(entry, "level", ""), "name", str(getattr(entry, "level", "")))
    filename = getattr(entry, "filename", "") or ""
    pid = getattr(entry, "pid", getattr(entry, "procid", ""))
    message = getattr(entry, "message", str(entry))
    return f"{ts} [{level}] {filename}({pid}): {message}"


def _translate_ios_error(exc: Exception) -> DeviceError:
    text = str(exc)
    if "183" in text:
        return DeviceError(
            "iOS 配对记录无法写入系统目录（Mux 183）。已尝试保存到用户目录。\n"
            "若仍失败，请：1) 解锁 iPhone 并点「信任此电脑」；2) 开启开发者模式；"
            "3) 以管理员身份运行本程序后重试。"
        )
    deps = _load_ios_deps()
    if deps and isinstance(exc, deps.NotPairedError):
        return DeviceError(
            "iPhone 尚未配对。请解锁手机，在弹出的「信任此电脑」对话框中点信任，然后点击刷新设备。"
        )
    return DeviceError(text)


IOS_DEFAULT_LOG_DIRS = list(DEFAULT_IOS_LOG_DIRS)
IOS_APP_LOG_POLL_INTERVAL = 0.8
IOS_APP_LOG_INITIAL_TAIL_BYTES = 64 * 1024
IOS_LOG_DIR_NAME_RE = re.compile(
    r"^logs?$|(?:^|[_\-.])logs?(?:$|[_\-.])|"
    r"^(?:hb|app|crash|debug|trace|runtime)[_\-.]?logs?$",
    re.IGNORECASE,
)
IOS_CAMEL_LOG_DIR_RE = re.compile(r"(?:Log|Logs|LOG|LOGS)$")
IOS_LOG_DISCOVERY_BASES = [
    "/Library/Caches",
    "/Library/Application Support",
    "/Documents",
    "/Library",
    "/tmp",
]
IOS_LOG_DISCOVERY_MAX_DEPTH = 4
IOS_LOG_DISCOVERY_MAX_DIRS = 500


def _is_log_dir_name(name: str) -> bool:
    """识别 log/logs、app_logs、HbLogs、CrashLogs 等目录名。"""
    return bool(
        IOS_LOG_DIR_NAME_RE.search(name)
        or IOS_CAMEL_LOG_DIR_RE.search(name)
    )


def _feed_log_bytes(
    path: str,
    data: bytes,
    buffers: dict[str, str],
    line_cb: Callable[[str], None],
    needle: str,
) -> int:
    text = buffers.get(path, "") + data.decode("utf-8", errors="replace")
    parts = text.split("\n")
    if text and not text.endswith("\n"):
        buffers[path] = parts.pop()
    else:
        buffers[path] = ""
    count = 0
    for line in parts:
        if not line.strip():
            continue
        if needle and needle not in line.lower():
            continue
        line_cb(line)
        count += 1
    return count


async def _tail_app_log_files(
    ha,
    bundle_id: str,
    roots: List[str],
    offsets: dict[str, int],
    buffers: dict[str, str],
    active_path: Optional[str],
    line_cb: Callable[[str], None],
    needle: str,
) -> tuple[int, Optional[str]]:
    entries = await _scan_app_log_files(ha, bundle_id, roots)
    if not entries:
        return 0, active_path

    count = 0
    target = entries[0]
    if active_path != target.full_path:
        line_cb(f"--- 监听沙盒日志: {target.full_path} ---")
        active_path = target.full_path

    for entry in entries[:2]:
        path = entry.full_path
        try:
            data = await ha.get_file_contents(path)
        except Exception:  # noqa: BLE001
            continue
        size = len(data)
        if path not in offsets:
            offsets[path] = max(0, size - IOS_APP_LOG_INITIAL_TAIL_BYTES)
        off = offsets[path]
        if size < off:
            off = 0
            buffers.pop(path, None)
            line_cb(f"--- 日志已轮转: {path} ---")
        if size <= off:
            offsets[path] = off
            continue
        count += _feed_log_bytes(path, data[off:size], buffers, line_cb, needle)
        offsets[path] = size

    return count, active_path


async def _discover_app_log_roots(ha) -> List[str]:
    """在 App 沙盒中发现可能的日志目录。

    常见目录名包括 Log、Logs、HbLogs、app_logs 等。搜索范围限制在 App
    常用可写目录，并设置深度/数量上限，避免递归整个沙盒导致界面长时间无响应。
    """
    found: list[str] = []
    visited: set[str] = set()
    queue = [(path, 0) for path in IOS_LOG_DISCOVERY_BASES]

    while queue and len(visited) < IOS_LOG_DISCOVERY_MAX_DIRS:
        path, depth = queue.pop(0)
        norm = path.rstrip("/") or "/"
        if norm in visited:
            continue
        visited.add(norm)
        try:
            names = await ha.listdir(norm)
        except Exception:  # noqa: BLE001
            continue

        for name in names:
            if name in (".", ".."):
                continue
            full = f"{norm}/{name}".replace("//", "/")
            try:
                if not await ha.isdir(full):
                    continue
            except Exception:  # noqa: BLE001
                continue

            if _is_log_dir_name(name):
                if full not in found:
                    found.append(full)
                # 后续文件扫描会递归此目录，无需在发现阶段继续深入。
                continue
            if depth < IOS_LOG_DISCOVERY_MAX_DEPTH:
                queue.append((full, depth + 1))

    return found


async def _resolve_app_log_roots(ha, configured_roots: List[str]) -> List[str]:
    """合并有效配置目录与自动发现目录，并保持顺序去重。"""
    resolved: list[str] = []
    for root in configured_roots:
        norm = root if root.startswith("/") else f"/{root}"
        try:
            if await ha.isdir(norm):
                resolved.append(norm)
        except Exception:  # noqa: BLE001
            continue

    for root in await _discover_app_log_roots(ha):
        if root not in resolved:
            resolved.append(root)
    return resolved


async def _open_house_arrest(serial: str, bundle_id: str):
    bundle_id = normalize_ios_bundle_id(bundle_id)
    lockdown = await _connect_lockdown(serial)
    try:
        return await _require_ios_deps().HouseArrestService.create(
            lockdown=lockdown, bundle_id=bundle_id
        )
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        if "No app with bundle id" in msg or "not found" in msg.lower():
            hint = f"未找到 Bundle ID「{bundle_id}」。请确认 App 已安装且 Bundle ID 与 Xcode/安装包一致。"
            raise DeviceError(hint) from exc
        raise


async def _scan_app_log_files(ha, bundle_id: str, roots: List[str]) -> List[RemoteEntry]:
    collected: list[tuple[float, RemoteEntry]] = []

    async def walk(path: str, depth: int = 0):
        if depth > 6:
            return
        try:
            names = await ha.listdir(path)
        except Exception:  # noqa: BLE001
            return
        for name in names:
            if name in (".", ".."):
                continue
            full = f"{path.rstrip('/')}/{name}".replace("//", "/")
            if path == "/":
                full = f"/{name}"
            try:
                if await ha.isdir(full):
                    await walk(full, depth + 1)
                    continue
                ext = os.path.splitext(name)[1].lower()
                if ext not in LOG_EXTS:
                    continue
                info = await ha.stat(full)
                size = _size_from_stat(info)
                mtime = _mtime_from_stat(info)
            except Exception:  # noqa: BLE001
                continue
            collected.append(
                (
                    mtime,
                    RemoteEntry(
                        name=name,
                        full_path=full,
                        is_dir=False,
                        size=size,
                        bundle_id=bundle_id,
                    ),
                )
            )

    for root in roots:
        norm = root if root.startswith("/") else f"/{root}"
        try:
            if await ha.isdir(norm):
                await walk(norm)
        except Exception:  # noqa: BLE001
            continue
    collected.sort(key=lambda item: item[0], reverse=True)
    return [entry for _, entry in collected]


async def _connect_lockdown(serial: str):
    deps = _require_ios_deps()

    record = _load_local_pair_record(serial)
    if record:
        client = await deps.create_using_usbmux(
            serial=serial, autopair=False, pair_record=record
        )
        if client.paired:
            return client

    client = await deps.create_using_usbmux(serial=serial, autopair=False)
    if not client.paired:
        try:
            await client.pair()
        except deps.MuxException:
            if client.pair_record:
                _save_local_pair_record(serial, client.pair_record)
                client.paired = True
            else:
                raise
        if client.pair_record:
            _save_local_pair_record(serial, client.pair_record)

    if not client.paired:
        raise DeviceError(
            "无法与 iPhone 完成配对。请解锁手机并点「信任此电脑」，"
            "然后在 设置 → 隐私与安全性 中开启「开发者模式」（iOS 16+）。"
        )
    return client


class IosBackend:
    platform: Literal["android", "ios"] = "ios"

    def check_ready(self) -> str:
        _require_ios_deps()
        devices = self.list_devices()
        return f"pymobiledevice3 可用（当前 USB 设备 {len(devices)} 台）"

    def _with_afc(self, serial: str):
        async def inner():
            lockdown = await _connect_lockdown(serial)
            return _require_ios_deps().AfcService(lockdown), lockdown

        afc, _lockdown = _run_async(inner())
        return afc

    def list_devices(self) -> List[Device]:
        deps = _load_ios_deps()
        if deps is None:
            return []

        async def inner():
            result: List[Device] = []
            for dev in await deps.usbmux_list_devices():
                udid = dev.serial
                model = ""
                try:
                    lockdown = await _connect_lockdown(udid)
                    product = await lockdown.get_value(key="ProductType") or ""
                    name = await lockdown.get_value(key="DeviceName") or ""
                    if name and product:
                        model = f"{name} ({product})"
                    elif name:
                        model = name
                    elif product:
                        model = product
                except Exception:  # noqa: BLE001
                    pass
                result.append(Device(serial=udid, platform="ios", state="device", model=model))
            return result

        try:
            return _run_async(inner())
        except Exception as exc:  # noqa: BLE001
            raise DeviceError(f"枚举 iOS 设备失败：{exc}") from exc

    def list_dir(self, serial: str, path: str) -> List[RemoteEntry]:
        async def inner():
            lockdown = await _connect_lockdown(serial)
            afc = _require_ios_deps().AfcService(lockdown)
            norm = path.rstrip("/") or "/"
            names = await afc.listdir(norm)
            entries: List[RemoteEntry] = []
            for name in names:
                if name in (".", ".."):
                    continue
                full_path = f"{norm}/{name}".replace("//", "/")
                if norm == "/":
                    full_path = f"/{name}"
                try:
                    info = await afc.stat(full_path)
                    size = _size_from_stat(info)
                    is_dir = await afc.isdir(full_path)
                except Exception:  # noqa: BLE001
                    is_dir = not os.path.splitext(name)[1]
                    size = 0
                entries.append(RemoteEntry(name=name, full_path=full_path, is_dir=is_dir, size=size))
            entries.sort(key=lambda e: (not e.is_dir, e.name.lower()))
            return entries

        try:
            return _run_async(inner())
        except Exception as exc:  # noqa: BLE001
            raise _translate_ios_error(exc) from exc

    async def _walk_media_files_async(
        self,
        afc,
        root: str,
        allowed_exts: set[str],
        max_depth: int = 6,
    ) -> list[tuple[float, RemoteEntry]]:
        collected: list[tuple[float, RemoteEntry]] = []

        async def walk(path: str, depth: int):
            if depth > max_depth:
                return
            try:
                names = await afc.listdir(path)
            except Exception:  # noqa: BLE001
                return
            for name in names:
                if name in (".", ".."):
                    continue
                full = f"{path.rstrip('/')}/{name}".replace("//", "/")
                if path == "/":
                    full = f"/{name}"
                try:
                    if await afc.isdir(full):
                        await walk(full, depth + 1)
                        continue
                    info = await afc.stat(full)
                    size = _size_from_stat(info)
                    mtime = _mtime_from_stat(info)
                except Exception:  # noqa: BLE001
                    continue
                ext = os.path.splitext(name)[1].lower()
                if ext in allowed_exts:
                    collected.append(
                        (mtime, RemoteEntry(name=name, full_path=full, is_dir=False, size=size))
                    )

        await walk(root, 0)
        return collected

    def list_recent_media(
        self,
        serial: str,
        kind: MediaKind,
        limit: int = 10,
        roots: Optional[List[str]] = None,
    ) -> List[RemoteEntry]:
        async def inner():
            lockdown = await _connect_lockdown(serial)
            afc = _require_ios_deps().AfcService(lockdown)
            allowed = IMAGE_EXTS if kind == "screenshot" else VIDEO_EXTS
            search_roots = [p.strip() for p in (roots or []) if p and p.strip()] or ["/DCIM"]
            collected: list[tuple[float, RemoteEntry]] = []
            seen_paths: set[str] = set()
            for root in search_roots:
                for item in await self._walk_media_files_async(afc, root, allowed):
                    path = item[1].full_path
                    if path in seen_paths:
                        continue
                    seen_paths.add(path)
                    collected.append(item)
            if kind == "screenshot":
                collected = [item for item in collected if guess_file_type(item[1].name) == "image"]
            else:
                collected = [item for item in collected if guess_file_type(item[1].name) == "video"]
            collected.sort(key=lambda item: item[0], reverse=True)
            return [entry for _, entry in collected[:limit]]

        try:
            return _run_async(inner())
        except Exception as exc:  # noqa: BLE001
            raise _translate_ios_error(exc) from exc

    def expand_remote_paths(
        self,
        serial: str,
        remote_paths: List[str],
        progress_cb: Optional[Callable[[str], None]] = None,
        bundle_id: str = "",
    ) -> List[RemoteFile]:
        async def inner():
            if bundle_id:
                async with await _open_house_arrest(serial, bundle_id) as ha:
                    return await self._expand_paths_on_ha(ha, remote_paths, progress_cb, bundle_id)
            lockdown = await _connect_lockdown(serial)
            afc = _require_ios_deps().AfcService(lockdown)
            return await self._expand_paths_on_ha(afc, remote_paths, progress_cb, "")

        try:
            return _run_async(inner())
        except Exception as exc:  # noqa: BLE001
            raise _translate_ios_error(exc) from exc

    async def _expand_paths_on_ha(
        self,
        ha,
        remote_paths: List[str],
        progress_cb: Optional[Callable[[str], None]],
        bundle_id: str,
    ) -> List[RemoteFile]:
        results: List[RemoteFile] = []
        for raw in remote_paths:
            base = raw.rstrip("/") or raw
            if progress_cb:
                progress_cb(f"正在扫描: {base}")
            if await ha.isdir(base):
                files = await self._collect_files_async(ha, base, progress_cb)
                parent = base.rsplit("/", 1)[0] if "/" in base else ""
                for fp, size in files:
                    rel = fp[len(parent) + 1 :] if parent and fp.startswith(parent + "/") else fp.lstrip("/")
                    results.append(
                        RemoteFile(remote_path=fp, rel_path=rel, size=size, bundle_id=bundle_id)
                    )
            else:
                try:
                    info = await ha.stat(base)
                    size = _size_from_stat(info)
                except Exception:  # noqa: BLE001
                    size = 0
                rel = base.lstrip("/")
                results.append(
                    RemoteFile(remote_path=base, rel_path=rel, size=size, bundle_id=bundle_id)
                )
        return results

    async def _collect_files_async(
        self,
        afc,
        root: str,
        progress_cb: Optional[Callable[[str], None]] = None,
    ) -> list[tuple[str, int]]:
        files: list[tuple[str, int]] = []

        async def walk(path: str, depth: int = 0):
            if depth > 8:
                return
            try:
                names = await afc.listdir(path)
            except Exception:  # noqa: BLE001
                return
            for name in names:
                if name in (".", ".."):
                    continue
                full = f"{path.rstrip('/')}/{name}".replace("//", "/")
                if path == "/":
                    full = f"/{name}"
                try:
                    if await afc.isdir(full):
                        if progress_cb:
                            progress_cb(f"正在扫描 {full} ...")
                        await walk(full, depth + 1)
                    else:
                        info = await afc.stat(full)
                        files.append((full, _size_from_stat(info)))
                except Exception:  # noqa: BLE001
                    continue

        await walk(root)
        return files

    def pull_file_blocking(
        self,
        serial: str,
        remote_path: str,
        local_path: str,
        timeout: Optional[float] = None,
        bundle_id: str = "",
    ) -> None:
        del timeout

        async def inner():
            os.makedirs(os.path.dirname(local_path) or ".", exist_ok=True)
            if bundle_id:
                async with await _open_house_arrest(serial, bundle_id) as ha:
                    data = await ha.get_file_contents(remote_path)
            else:
                lockdown = await _connect_lockdown(serial)
                afc = _require_ios_deps().AfcService(lockdown)
                data = await afc.get_file_contents(remote_path)
            with open(local_path, "wb") as f:
                f.write(data)

        try:
            with _IOS_PULL_LOCK:
                _run_async(inner())
        except Exception as exc:  # noqa: BLE001
            raise _translate_ios_error(exc) from exc

    def pull_to_cache(self, serial: str, remote_path: str) -> str:
        cache_dir = _serial_cache_dir(serial)
        name = remote_path.rsplit("/", 1)[-1] or "file"
        local_path = os.path.join(cache_dir, name)
        if not os.path.isfile(local_path):
            self.pull_file_blocking(serial, remote_path, local_path)
        return local_path

    def thumb_cache_path(self, serial: str, remote_path: str) -> str:
        cache_dir = _serial_cache_dir(serial)
        digest = hashlib.md5(remote_path.encode("utf-8")).hexdigest()[:16]
        return os.path.join(cache_dir, f"thumb_{digest}.jpg")

    def read_remote_prefix(
        self,
        serial: str,
        remote_path: str,
        max_bytes: int = 384 * 1024,
        bundle_id: str = "",
    ) -> bytes:
        """AFC 部分读取：相册缩略图用，避免整图传输。"""

        async def inner() -> bytes:
            n = max(1, int(max_bytes))
            if bundle_id:
                async with await _open_house_arrest(serial, bundle_id) as ha:
                    handle = await ha.fopen(remote_path, "r")
                    try:
                        return await ha.fread(handle, n)
                    finally:
                        await ha.fclose(handle)
            lockdown = await _connect_lockdown(serial)
            afc = _require_ios_deps().AfcService(lockdown)
            handle = await afc.fopen(remote_path, "r")
            try:
                return await afc.fread(handle, n)
            finally:
                await afc.fclose(handle)

        try:
            data = _run_async(inner())
        except Exception as exc:  # noqa: BLE001
            raise _translate_ios_error(exc) from exc
        if not data:
            raise DeviceError("读取图片前缀失败")
        return data

    def remove_remote_file(self, serial: str, remote_path: str, bundle_id: str = "") -> None:
        async def inner():
            if bundle_id:
                async with await _open_house_arrest(serial, bundle_id) as ha:
                    await ha.rm(remote_path)
                return
            lockdown = await _connect_lockdown(serial)
            afc = _require_ios_deps().AfcService(lockdown)
            await afc.rm(remote_path)

        try:
            _run_async(inner())
        except Exception as exc:  # noqa: BLE001
            raise _translate_ios_error(exc) from exc

    def delete_remote_files(self, serial: str, paths: List[str], bundle_id: str = "") -> None:
        for path in paths:
            self.remove_remote_file(serial, path, bundle_id=bundle_id)

    def list_packages(self, serial: str, third_party_only: bool = True) -> List[AppPackage]:
        del serial, third_party_only
        return []

    def get_pid(self, serial: str, package: str) -> Optional[str]:
        del serial, package
        return None

    def clear_live_log_buffer(self, serial: str) -> None:
        del serial

    def build_live_log_popen(self, serial: str, filter_text: Optional[str], level: str = "V") -> subprocess.Popen:
        del level, serial, filter_text
        raise DeviceError("iOS 请使用 capture_app_logs() 捕获 App 沙盒日志。")

    def capture_app_logs(
        self,
        serial: str,
        bundle_id: str,
        filter_text: Optional[str],
        line_cb: Callable[[str], None],
        should_stop: Callable[[], bool],
        log_dirs: Optional[List[str]] = None,
    ) -> int:
        bundle_id = normalize_ios_bundle_id(bundle_id)
        if not bundle_id:
            raise DeviceError("请填写 Bundle ID（例如 com.example.app）。")

        async def inner():
            configured_roots = list(log_dirs or IOS_DEFAULT_LOG_DIRS)
            offsets: dict[str, int] = {}
            buffers: dict[str, str] = {}
            active_path: Optional[str] = None
            resolved_roots: Optional[List[str]] = None
            needle = (filter_text or "").lower()
            total = 0

            while not should_stop():
                try:
                    async with await _open_house_arrest(serial, bundle_id) as ha:
                        if resolved_roots is None:
                            resolved_roots = await _resolve_app_log_roots(
                                ha, configured_roots
                            )
                            if resolved_roots:
                                line_cb(
                                    "--- 日志目录: "
                                    + ", ".join(resolved_roots)
                                    + " ---"
                                )
                            else:
                                line_cb(
                                    "[未发现日志目录，请确认 App 已生成文件日志]"
                                )
                        while not should_stop():
                            added, active_path = await _tail_app_log_files(
                                ha,
                                bundle_id,
                                resolved_roots,
                                offsets,
                                buffers,
                                active_path,
                                line_cb,
                                needle,
                            )
                            total += added
                            await asyncio.sleep(IOS_APP_LOG_POLL_INTERVAL)
                except Exception as exc:  # noqa: BLE001
                    if should_stop():
                        break
                    line_cb(f"[沙盒连接中断，正在重连: {exc}]")
                    await asyncio.sleep(2.0)
            return total

        try:
            return _run_async(inner())
        except Exception as exc:  # noqa: BLE001
            raise _translate_ios_error(exc) from exc

    def capture_syslog(
        self,
        serial: str,
        filter_text: Optional[str],
        line_cb: Callable[[str], None],
        should_stop: Callable[[], bool],
    ) -> int:
        async def inner():
            from pymobiledevice3.services.os_trace import OsTraceService

            lockdown = await _connect_lockdown(serial)
            svc = OsTraceService(lockdown=lockdown)
            count = 0
            needle = (filter_text or "").lower()
            async for entry in svc.syslog():
                if should_stop():
                    break
                text = _format_syslog_entry(entry)
                if needle and needle not in text.lower():
                    continue
                line_cb(text)
                count += 1
            return count

        try:
            return _run_async(inner())
        except Exception as exc:  # noqa: BLE001
            raise _translate_ios_error(exc) from exc

    def find_app_log_files(
        self,
        serial: str,
        package: str,
        extra_paths: Optional[List[str]] = None,
    ) -> List[RemoteEntry]:
        if not package:
            return []

        async def inner():
            configured_roots = (
                list(extra_paths) if extra_paths else list(IOS_DEFAULT_LOG_DIRS)
            )
            async with await _open_house_arrest(serial, package) as ha:
                roots = await _resolve_app_log_roots(ha, configured_roots)
                return await _scan_app_log_files(ha, package, roots)

        try:
            return _run_async(inner())
        except Exception as exc:  # noqa: BLE001
            raise _translate_ios_error(exc) from exc

    def read_remote_text(
        self, serial: str, path: str, max_bytes: int = 512 * 1024, bundle_id: str = ""
    ) -> str:
        cache = self.pull_to_cache(serial, path) if not bundle_id else None
        if bundle_id:
            import tempfile as tf

            fd, cache = tf.mkstemp(suffix=os.path.splitext(path)[1] or ".log")
            os.close(fd)
            self.pull_file_blocking(serial, path, cache, bundle_id=bundle_id)
        with open(cache, "rb") as f:
            data = f.read(max_bytes)
        text = data.decode("utf-8", errors="replace")

        async def size_inner():
            if bundle_id:
                async with await _open_house_arrest(serial, bundle_id) as ha:
                    info = await ha.stat(path)
                    return _size_from_stat(info)
            lockdown = await _connect_lockdown(serial)
            afc = _require_ios_deps().AfcService(lockdown)
            info = await afc.stat(path)
            return _size_from_stat(info)

        try:
            size = _run_async(size_inner())
        except Exception:  # noqa: BLE001
            size = len(data)
        if size > max_bytes:
            text += f"\n\n--- 文件共 {size} 字节，仅显示前 {max_bytes} 字节 ---"
        return text


IOS_USB_PAIRING_HINT = (
    "iPhone 已插线但未完成配对。请依次：\n"
    "1) 解锁 iPhone 并保持亮屏\n"
    "2) 拔掉 USB 线再插入\n"
    "3) 在弹窗点「信任此电脑」并输入锁屏密码\n"
    "4) 设置 → 隐私与安全性 → 开发者模式 → 开启（需重启手机）\n"
    "5) 打开 Microsoft Store 的「Apple Devices」完成首次配对\n"
    "完成后点「刷新设备」"
)


def ios_usb_pairing_hint() -> str:
    """无 iOS 设备枚举时返回配对提示；正常或有 Android 设备时可为空。"""
    deps = _load_ios_deps()
    if deps is None:
        return ""
    try:
        devs = _run_async(deps.usbmux_list_devices())
        if devs:
            return ""
        return IOS_USB_PAIRING_HINT
    except Exception as exc:  # noqa: BLE001
        return (
            f"iOS 驱动通信失败：{exc}\n"
            "请安装 Apple Mobile Device Support，详见 docs/setup.md"
        )


def run_ios_pairing_step(step: str, serial: str = "") -> tuple[bool, str]:
    """配对向导单步检测，返回 (成功, 说明)。"""
    if step == "dependency":
        deps = _load_ios_deps()
        if deps:
            return True, ios_dependency_hint()
        return False, ios_dependency_hint()

    deps = _require_ios_deps()

    async def list_step():
        return await deps.usbmux_list_devices()

    if step == "usb":
        try:
            devs = _run_async(list_step())
            if not devs:
                return False, IOS_USB_PAIRING_HINT
            names = ", ".join(d.serial for d in devs[:3])
            return True, f"已检测到 {len(devs)} 台设备：{names}"
        except Exception as exc:  # noqa: BLE001
            return False, f"usbmux 枚举失败：{exc}"

    if step == "pair":
        target = serial
        if not target:
            try:
                devs = _run_async(list_step())
                if not devs:
                    return False, "无可用设备，请先完成 USB 检测。"
                target = devs[0].serial
            except Exception as exc:  # noqa: BLE001
                return False, str(exc)
        try:
            async def pair_step():
                client = await _connect_lockdown(target)
                name = await client.get_value(key="DeviceName") or target
                return str(name)

            name = _run_async(pair_step())
            return True, f"配对成功：{name}"
        except DeviceError as exc:
            return False, str(exc)
        except Exception as exc:  # noqa: BLE001
            return False, _translate_ios_error(exc).args[0]

    if step == "afc":
        target = serial
        if not target:
            try:
                devs = _run_async(list_step())
                target = devs[0].serial if devs else ""
            except Exception:  # noqa: BLE001
                target = ""
        if not target:
            return False, "无可用设备。"
        try:
            backend = IosBackend()
            backend.list_dir(target, "/DCIM")
            return True, "相册 /DCIM 访问正常，截图/录屏功能可用。"
        except Exception as exc:  # noqa: BLE001
            return False, str(_translate_ios_error(exc))

    return False, f"未知步骤：{step}"


def check_ios_wireless_tunnel_hint() -> str:
    """iOS 无线连接（实验）：说明与当前环境提示。"""
    if not _package_installed("pymobiledevice3"):
        return "需先安装 pymobiledevice3。"
    return (
        "实验功能：iOS 17+ 无线调试需在 Windows 上以管理员身份运行 "
        "`pymobiledevice3 remote start-tunnel`，并开启 iPhone 开发者模式。"
        "当前版本仅 USB 稳定支持；无线能力后续迭代。"
    )

