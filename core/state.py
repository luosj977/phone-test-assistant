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
        self.registry = DeviceRegistry(self.config.get("adb_path", "adb"))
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

    def set_devices(self, devices: List[Device]):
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
            self.current_device_changed.emit(self.current_serial)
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
