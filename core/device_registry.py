"""聚合 Android / iOS 设备后端，统一发现与路由。"""
from __future__ import annotations

from typing import List, Optional

from .adb_backend import AdbBackend
from .device_backend import DeviceBackend, DeviceError
from .ios_manager import IosBackend
from .models import Device


class DeviceRegistry:
    def __init__(self, adb_path: str = "adb"):
        self.android = AdbBackend(adb_path)
        self.ios = IosBackend()

    @property
    def adb(self) -> AdbBackend:
        """向后兼容：无线连接等仍直接使用 Android 后端。"""
        return self.android

    def set_adb_path(self, path: str):
        self.android = AdbBackend(path)

    def refresh_all(self) -> List[Device]:
        try:
            self.android.start_server()
        except DeviceError:
            pass
        devices: List[Device] = []
        try:
            devices.extend(self.android.list_devices())
        except DeviceError:
            pass
        try:
            devices.extend(self.ios.list_devices())
        except DeviceError:
            pass
        return devices

    def backend_for(self, device: Optional[Device]) -> DeviceBackend:
        if device is None:
            raise DeviceError("未选择设备")
        if device.platform == "ios":
            return self.ios
        return self.android

    def backend_for_serial(self, serial: Optional[str], devices: List[Device]) -> DeviceBackend:
        device = self.find_device(serial, devices)
        return self.backend_for(device)

    @staticmethod
    def find_device(serial: Optional[str], devices: List[Device]) -> Optional[Device]:
        if not serial:
            return None
        for dev in devices:
            if dev.serial == serial:
                return dev
        return None

    def check_android(self) -> str:
        return self.android.check_ready()

    def check_ios(self) -> str:
        return self.ios.check_ready()
