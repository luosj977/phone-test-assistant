# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 配置：生成免安装单文件 exe。"""
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = [
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "pillow_heif",
    "pymobiledevice3.exceptions",
    "pymobiledevice3.lockdown",
    "pymobiledevice3.services.afc",
    "pymobiledevice3.services.house_arrest",
    "pymobiledevice3.usbmux",
]
hiddenimports += collect_submodules("ui")
hiddenimports += collect_submodules("core")
hiddenimports += collect_submodules("workers")

excludes = [
    "IPython",
    "pytest",
    "uvicorn",
    "av",
    "tkinter",
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["pyi_rth_ipython_stub.py"],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="手机测试助手",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
