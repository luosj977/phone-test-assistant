"""对 adb 命令行工具的封装，兼容 USB 有线与 Wi-Fi 无线连接。"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
from typing import Callable, List, Optional

from .models import AppPackage, Device, RemoteEntry, RemoteFile

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class AdbError(Exception):
    """adb 命令执行失败时抛出。"""


_LS_RE = re.compile(
    r"^([\-dlcbps][r\-][w\-][xsS\-][r\-][w\-][xsS\-][r\-][w\-][xtT\-])\s+"
    r"\S+\s+\S+\s+\S+\s+(\d+)\s+\S+\s+\S+\s+(.*)$"
)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic"}
VIDEO_EXTS = {".mp4", ".mkv", ".3gp", ".mov", ".avi", ".webm", ".ts"}


LOG_EXTS = {".log", ".txt"}


def _cache_root() -> str:
    base = os.path.join(tempfile.gettempdir(), "AdbWirelessTool", "cache")
    os.makedirs(base, exist_ok=True)
    return base


def _serial_cache_dir(serial: str) -> str:
    h = hashlib.md5(serial.encode("utf-8")).hexdigest()[:12]
    path = os.path.join(_cache_root(), h)
    os.makedirs(path, exist_ok=True)
    return path


def _quote(path: str) -> str:
    """把远程路径安全地包裹为 POSIX shell 单引号字符串。"""
    return "'" + path.replace("'", "'\\''") + "'"


class AdbManager:
    def __init__(self, adb_path: str = "adb"):
        self.adb_path = adb_path

    # ------------------------------------------------------------------
    # 基础执行
    # ------------------------------------------------------------------
    def _run(self, args: List[str], timeout: Optional[float] = 20) -> subprocess.CompletedProcess:
        cmd = [self.adb_path] + args
        try:
            return subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
                encoding="utf-8",
                errors="replace",
            )
        except FileNotFoundError as exc:
            raise AdbError(
                f"未找到 adb 可执行文件：{self.adb_path}\n"
                "请安装 Android SDK Platform-Tools，或在设置中指定 adb.exe 的完整路径。"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise AdbError("adb 命令执行超时，请检查设备连接状态。") from exc

    def _run_bytes(self, args: List[str], timeout: Optional[float] = 20) -> bytes:
        """二进制输出（用于缩略图前缀拉取）。"""
        cmd = [self.adb_path] + args
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
            )
        except FileNotFoundError as exc:
            raise AdbError(
                f"未找到 adb 可执行文件：{self.adb_path}\n"
                "请安装 Android SDK Platform-Tools，或在设置中指定 adb.exe 的完整路径。"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise AdbError("adb 命令执行超时，请检查设备连接状态。") from exc
        if proc.returncode != 0 and not proc.stdout:
            err = (proc.stderr or b"").decode("utf-8", "replace").strip()
            raise AdbError(err or "adb 二进制读取失败")
        return proc.stdout or b""

    def _shell_raw(self, serial: str, args: List[str], timeout: Optional[float] = 20):
        return self._run(["-s", serial, "shell"] + args, timeout=timeout)

    def _shell_cmd(self, serial: str, remote_cmd: str, timeout: Optional[float] = 30):
        """执行一条拼接好的远程 shell 命令字符串（内部已做好引号转义）。"""
        return self._run(["-s", serial, "shell", remote_cmd], timeout=timeout)

    # ------------------------------------------------------------------
    # 基础检测
    # ------------------------------------------------------------------
    def check_adb(self) -> str:
        proc = self._run(["version"], timeout=10)
        if proc.returncode != 0:
            raise AdbError(proc.stderr.strip() or "adb 无法运行")
        return proc.stdout.strip().splitlines()[0] if proc.stdout.strip() else "adb"

    def start_server(self):
        self._run(["start-server"], timeout=15)

    # ------------------------------------------------------------------
    # 设备发现 / 连接管理
    # ------------------------------------------------------------------
    def list_devices(self) -> List[Device]:
        proc = self._run(["devices", "-l"], timeout=10)
        devices: List[Device] = []
        for line in proc.stdout.splitlines()[1:]:
            line = line.strip()
            if not line or line.startswith("*"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            model = ""
            transport_id = ""
            for token in parts[2:]:
                if token.startswith("model:"):
                    model = token.split(":", 1)[1]
                elif token.startswith("transport_id:"):
                    transport_id = token.split(":", 1)[1]
            devices.append(Device(serial=serial, state=state, model=model, transport_id=transport_id))
        return devices

    def connect(self, address: str) -> str:
        proc = self._run(["connect", address], timeout=12)
        out = (proc.stdout + proc.stderr).strip()
        if "connected to" not in out.lower() and "already connected" not in out.lower():
            raise AdbError(out or "连接失败，请检查 IP 地址、端口以及网络连通性。")
        return out

    def pair(self, address: str, code: str) -> str:
        proc = self._run(["pair", address, code], timeout=15)
        out = (proc.stdout + proc.stderr).strip()
        if "successfully paired" not in out.lower():
            raise AdbError(out or "配对失败，请检查配对码与地址是否正确、是否已过期。")
        return out

    def disconnect(self, address: Optional[str] = None) -> str:
        args = ["disconnect"]
        if address:
            args.append(address)
        proc = self._run(args, timeout=10)
        return (proc.stdout + proc.stderr).strip()

    def enable_tcpip(self, serial: str, port: int = 5555) -> str:
        proc = self._run(["-s", serial, "tcpip", str(port)], timeout=10)
        out = (proc.stdout + proc.stderr).strip()
        if "restarting" not in out.lower():
            raise AdbError(out or "切换到 TCP/IP 模式失败。")
        return out

    def get_device_ip(self, serial: str) -> Optional[str]:
        for iface_cmd in ("ip -f inet addr show wlan0", "ip route"):
            proc = self._shell_cmd(serial, iface_cmd, timeout=10)
            m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", proc.stdout)
            if m:
                return m.group(1)
            m = re.search(r"src (\d+\.\d+\.\d+\.\d+)", proc.stdout)
            if m:
                return m.group(1)
        return None

    def get_device_model(self, serial: str) -> str:
        proc = self._shell_raw(serial, ["getprop", "ro.product.model"], timeout=8)
        return proc.stdout.strip()

    # ------------------------------------------------------------------
    # 文件系统浏览
    # ------------------------------------------------------------------
    def list_dir(self, serial: str, path: str) -> List[RemoteEntry]:
        cmd = f"ls -la {_quote(path)} 2>/dev/null"
        proc = self._shell_cmd(serial, cmd, timeout=20)
        entries: List[RemoteEntry] = []
        base = path.rstrip("/")
        for line in proc.stdout.splitlines():
            line = line.rstrip()
            if not line or line.startswith("total"):
                continue
            m = _LS_RE.match(line)
            if not m:
                continue
            perm, size_s, name = m.group(1), m.group(2), m.group(3)
            if perm[0] == "l" and " -> " in name:
                name = name.split(" -> ", 1)[0]
            if name in (".", ".."):
                continue
            is_dir = perm[0] == "d"
            try:
                size = int(size_s)
            except ValueError:
                size = 0
            entries.append(RemoteEntry(name=name, full_path=f"{base}/{name}", is_dir=is_dir, size=size))
        entries.sort(key=lambda e: (not e.is_dir, e.name.lower()))
        return entries

    def is_dir(self, serial: str, path: str) -> bool:
        cmd = f"[ -d {_quote(path)} ] && echo D || echo F"
        proc = self._shell_cmd(serial, cmd, timeout=10)
        return proc.stdout.strip().startswith("D")

    def stat_size(self, serial: str, path: str) -> Optional[int]:
        cmd = f"stat -c %s {_quote(path)} 2>/dev/null"
        proc = self._shell_cmd(serial, cmd, timeout=10)
        try:
            return int(proc.stdout.strip().splitlines()[0])
        except (ValueError, IndexError):
            return None

    def find_files(self, serial: str, path: str) -> List[str]:
        cmd = f"find {_quote(path)} -type f 2>/dev/null"
        proc = self._shell_cmd(serial, cmd, timeout=120)
        return [line.strip() for line in proc.stdout.splitlines() if line.strip()]

    def expand_remote_paths(
        self,
        serial: str,
        remote_paths: List[str],
        progress_cb: Optional[Callable[[str], None]] = None,
    ) -> List[RemoteFile]:
        """把文件/目录混合列表展开为具体文件列表，并记录相对路径以保留目录结构。"""
        results: List[RemoteFile] = []
        for raw in remote_paths:
            base = raw.rstrip("/") or raw
            if progress_cb:
                progress_cb(f"正在扫描: {base}")
            if self.is_dir(serial, base):
                parent = base.rsplit("/", 1)[0] if "/" in base else ""
                files = self.find_files(serial, base)
                for i, fp in enumerate(files):
                    if progress_cb and i % 20 == 0:
                        progress_cb(f"正在扫描 {base} ... ({i + 1}/{len(files)})")
                    size = self.stat_size(serial, fp) or 0
                    rel = fp[len(parent) + 1 :] if parent and fp.startswith(parent + "/") else fp.lstrip("/")
                    results.append(RemoteFile(remote_path=fp, rel_path=rel, size=size))
            else:
                size = self.stat_size(serial, base) or 0
                name = base.rsplit("/", 1)[-1]
                results.append(RemoteFile(remote_path=base, rel_path=name, size=size))
        return results

    # ------------------------------------------------------------------
    # 应用包 / 日志
    # ------------------------------------------------------------------
    def list_packages(self, serial: str, third_party_only: bool = True) -> List[AppPackage]:
        args = ["pm", "list", "packages"]
        if third_party_only:
            args.append("-3")
        proc = self._shell_raw(serial, args, timeout=20)
        pkgs = []
        for line in proc.stdout.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                pkgs.append(AppPackage(package_name=line.split(":", 1)[1].strip(), is_system=not third_party_only))
        pkgs.sort(key=lambda p: p.package_name)
        return pkgs

    def get_pid(self, serial: str, package: str) -> Optional[str]:
        proc = self._shell_raw(serial, ["pidof", package], timeout=8)
        text = proc.stdout.strip()
        if text:
            return text.split()[0]
        return None

    def clear_logcat(self, serial: str):
        self._run(["-s", serial, "logcat", "-c"], timeout=10)

    def build_logcat_popen(self, serial: str, pid: Optional[str], level: str = "V") -> subprocess.Popen:
        args = [self.adb_path, "-s", serial, "logcat", "-v", "threadtime"]
        if pid:
            args += ["--pid", str(pid)]
        args.append(f"*:{level}")
        return subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=CREATE_NO_WINDOW,
        )

    def remove_remote_file(self, serial: str, remote_path: str):
        cmd = f"rm -f {_quote(remote_path)}"
        self._shell_cmd(serial, cmd, timeout=10)

    def delete_remote_files(self, serial: str, paths: List[str]):
        for path in paths:
            self.remove_remote_file(serial, path)

    def pull_file_blocking(self, serial: str, remote_path: str, local_path: str, timeout: Optional[float] = None):
        proc = self._run(["-s", serial, "pull", remote_path, local_path], timeout=timeout)
        if proc.returncode != 0:
            raise AdbError((proc.stdout + proc.stderr).strip() or "拉取文件失败")

    def pull_to_cache(self, serial: str, remote_path: str) -> str:
        """将远程文件拉到本地缓存目录，供预览/缩略图复用。"""
        cache_dir = _serial_cache_dir(serial)
        name = remote_path.rsplit("/", 1)[-1] or "file"
        local_path = os.path.join(cache_dir, name)
        if os.path.isfile(local_path):
            remote_mtime = self._remote_mtime(serial, remote_path)
            if remote_mtime is not None and os.path.getmtime(local_path) >= remote_mtime:
                return local_path
        self.pull_file_blocking(serial, remote_path, local_path, timeout=None)
        return local_path

    def read_remote_prefix(self, serial: str, remote_path: str, max_bytes: int = 384 * 1024) -> bytes:
        """只读文件前缀（相册缩略图用），避免全量 pull。"""
        # exec-out + head：二进制通路，比完整 pull 轻一个数量级
        remote_cmd = f"head -c {int(max_bytes)} {_quote(remote_path)} 2>/dev/null"
        data = self._run_bytes(["-s", serial, "exec-out", remote_cmd], timeout=20)
        if not data:
            raise AdbError("读取图片前缀失败")
        return data

    def thumb_cache_path(self, serial: str, remote_path: str) -> str:
        cache_dir = _serial_cache_dir(serial)
        digest = hashlib.md5(remote_path.encode("utf-8")).hexdigest()[:16]
        return os.path.join(cache_dir, f"thumb_{digest}.jpg")

    def remote_mtime(self, serial: str, path: str) -> Optional[float]:
        cmd = f"stat -c %Y {_quote(path)} 2>/dev/null"
        proc = self._shell_cmd(serial, cmd, timeout=10)
        try:
            return float(proc.stdout.strip().splitlines()[0])
        except (ValueError, IndexError):
            return None

    def _remote_mtime(self, serial: str, path: str) -> Optional[float]:
        return self.remote_mtime(serial, path)

    def read_remote_text(self, serial: str, path: str, max_bytes: int = 512 * 1024) -> str:
        """读取远程文本文件内容（大文件仅返回前 max_bytes 字节）。"""
        size = self.stat_size(serial, path)
        truncated = size is not None and size > max_bytes
        cmd = f"head -c {max_bytes} {_quote(path)} 2>/dev/null"
        proc = self._shell_cmd(serial, cmd, timeout=30)
        if proc.returncode != 0 and not proc.stdout:
            raise AdbError(proc.stderr.strip() or "读取远程文件失败")
        text = proc.stdout
        if truncated:
            text += f"\n\n--- 文件共 {size} 字节，仅显示前 {max_bytes} 字节 ---"
        return text

    def find_app_log_files(self, serial: str, package: str, extra_paths: Optional[List[str]] = None) -> List[RemoteEntry]:
        """在常见 App 目录递归查找 .log / .txt 文件。"""
        roots = [
            f"/sdcard/Android/data/{package}/files",
            f"/sdcard/Android/data/{package}/cache",
            f"/sdcard/{package}",
        ]
        if extra_paths:
            roots.extend(extra_paths)
        seen: set[str] = set()
        entries: List[RemoteEntry] = []
        for root in roots:
            if not self.is_dir(serial, root):
                continue
            cmd = (
                f"find {_quote(root)} -type f \\( -name '*.log' -o -name '*.txt' \\) 2>/dev/null"
            )
            proc = self._shell_cmd(serial, cmd, timeout=120)
            for line in proc.stdout.splitlines():
                fp = line.strip()
                if not fp or fp in seen:
                    continue
                seen.add(fp)
                size = self.stat_size(serial, fp) or 0
                name = fp.rsplit("/", 1)[-1]
                entries.append(RemoteEntry(name=name, full_path=fp, is_dir=False, size=size))
        entries.sort(key=lambda e: e.full_path.lower())
        return entries

    def push_file(self, serial: str, local_path: str, remote_path: str) -> str:
        proc = self._run(["-s", serial, "push", local_path, remote_path], timeout=None)
        out = (proc.stdout + proc.stderr).strip()
        if proc.returncode != 0:
            raise AdbError(out or "上传到手机失败")
        return out


def guess_file_type(name: str) -> str:
    ext = os.path.splitext(name)[1].lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    return "other"
