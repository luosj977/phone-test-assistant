"""iOS usbmux 枚举自检，供 verify_setup.ps1 调用。"""
import asyncio
import sys

try:
    from pymobiledevice3.usbmux import list_devices
except ImportError:
    print("ERR:ImportError")
    sys.exit(0)

try:
    devs = asyncio.run(list_devices())
    print(len(devs))
    for d in devs:
        print("SERIAL:" + d.serial)
except Exception as exc:
    print("ERR:" + type(exc).__name__)
