"""全局共享状态：设备注册表、设备列表、当前选中设备。"""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QObject, Signal

from .config import Config
from .device_backend import DeviceBackend
from .device_registry import DeviceRegistry
from .models import Device


class AppState(QObject):
    devices_updated = Signal(list)          # List[Device]
    current_device_changed = Signal(object)  # Optional[str] serial

    def __init__(self):
        super().__init__()
        self.config = Config()
        adb_path = str(self.config.get("adb_path") or "adb")
        self.registry = DeviceRegistry(adb_path)
        self.devices: List[Device] = []
        self.current_serial: Optional[str] = None
        self.current_platform: Optional[str] = None

    @property
    def adb(self):
        """向后兼容：Android 专用操作仍可通过 registry.adb.adb 访问 AdbManager。"""
        return self.registry.adb.adb

    def set_adb_path(self, path: str):
        self.registry.set_adb_path(path)
        self.config.set("adb_path", path)

    @staticmethod
    def _snapshot(devices: List[Device]) -> tuple:
        return tuple((d.platform, d.serial, d.state, d.model, d.transport_id) for d in devices)

    def set_devices(self, devices: List[Device]):
        """更新设备列表。

        轮询（DeviceBar 每 4 秒一次）经常返回与上次完全相同的结果，此时
        绝不应该广播信号——否则每个订阅者（设备栏下拉框、文件管理相册等）
        都会做一次无意义的重建/重载，表现为周期性闪烁。
        """
        prev_snapshot = self._snapshot(self.devices)
        prev_serial, prev_platform = self.current_serial, self.current_platform

        self.devices = devices
        keys = [(d.platform, d.serial) for d in devices]
        current_key = (self.current_platform, self.current_serial)
        if current_key not in keys:
            usable = [d for d in devices if d.state == "device"]
            if usable:
                self.current_serial = usable[0].serial
                self.current_platform = usable[0].platform
            elif devices:
                self.current_serial = devices[0].serial
                self.current_platform = devices[0].platform
            else:
                self.current_serial = None
                self.current_platform = None

        # 只有真正切换了当前设备才通知订阅者；避免因单次轮询抖动
        # （adb/pymobiledevice3 偶发慢一拍）导致相册被无谓清空重载。
        if (self.current_serial, self.current_platform) != (prev_serial, prev_platform):
            self.current_device_changed.emit(self.current_serial)

        if self._snapshot(devices) != prev_snapshot:
            self.devices_updated.emit(devices)

    def set_current_device(self, serial: Optional[str], platform: Optional[str] = None):
        if platform is None and serial:
            dev = self.find_device(serial)
            platform = dev.platform if dev else "android"
        if serial != self.current_serial or platform != self.current_platform:
            self.current_serial = serial
            self.current_platform = platform
            self.current_device_changed.emit(serial)

    def set_current_serial(self, serial: Optional[str]):
        dev = self.find_device(serial) if serial else None
        self.set_current_device(serial, dev.platform if dev else self.current_platform)

    def find_device(self, serial: Optional[str]) -> Optional[Device]:
        return DeviceRegistry.find_device(serial, self.devices)

    def get_current_device(self) -> Optional[Device]:
        for d in self.devices:
            if d.serial == self.current_serial and d.platform == (self.current_platform or d.platform):
                return d
        return self.find_device(self.current_serial)

    def get_backend(self) -> DeviceBackend:
        return self.registry.backend_for(self.get_current_device())

    def is_current_ready(self) -> bool:
        dev = self.get_current_device()
        return dev is not None and dev.state == "device"

    def is_android(self) -> bool:
        dev = self.get_current_device()
        return dev is None or dev.platform == "android"

    def is_ios(self) -> bool:
        dev = self.get_current_device()
        return dev is not None and dev.platform == "ios"

    def package_config_key(self) -> str:
        return "last_ios_bundle_id" if self.is_ios() else "last_android_package"

    def current_platform_key(self) -> str:
        return self.current_platform or "android"

    def get_platform_save_dir(self) -> str:
        return self.config.save_dir_for_platform(self.current_platform_key())

    def set_platform_save_dir(self, path: str):
        self.config.set_save_dir_for_platform(self.current_platform_key(), path)
