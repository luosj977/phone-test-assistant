"""数据模型定义。"""
from dataclasses import dataclass, field
from typing import Literal


@dataclass
class Device:
    """一台已连接的手机设备（Android USB/无线 或 iOS USB）。"""

    serial: str
    platform: Literal["android", "ios"] = "android"
    state: str = "unknown"          # device / offline / unauthorized
    model: str = ""
    transport_id: str = ""

    @property
    def device_key(self) -> str:
        return f"{self.platform}:{self.serial}"

    @property
    def platform_label(self) -> str:
        return "Android" if self.platform == "android" else "iOS"

    @property
    def is_wireless(self) -> bool:
        return self.platform == "android" and ":" in self.serial

    @property
    def conn_type_label(self) -> str:
        if self.platform == "ios":
            return "USB"
        return "无线" if self.is_wireless else "USB"

    @property
    def state_label(self) -> str:
        if self.platform == "ios":
            return {
                "device": "已连接",
                "offline": "离线",
            }.get(self.state, self.state or "未知")
        return {
            "device": "已连接",
            "offline": "离线",
            "unauthorized": "未授权(请在手机上确认调试授权)",
        }.get(self.state, self.state or "未知")

    @property
    def display_name(self) -> str:
        model = f" {self.model}" if self.model else ""
        return f"[{self.platform_label}] {self.serial}{model} [{self.conn_type_label}] - {self.state_label}"


@dataclass
class RemoteEntry:
    """远程文件系统中的一个条目（文件或目录），用于文件浏览器。"""

    name: str
    full_path: str
    is_dir: bool
    size: int = 0
    bundle_id: str = ""          # iOS App 沙盒：HouseArrest 目标 Bundle ID


@dataclass
class RemoteFile:
    """待拉取的单个远程文件（目录已展开为文件列表）。"""

    remote_path: str
    rel_path: str
    size: int = 0
    bundle_id: str = ""


@dataclass
class AppPackage:
    """已安装应用包信息。"""

    package_name: str
    is_system: bool = False
