"""PyInstaller runtime hook：在导入 pymobiledevice3 前注入最小 IPython stub。

pymobiledevice3.utils 在模块顶层 import IPython，但 GUI 仅用 AFC/lockdown，
不需要 IPython 交互 shell。打包时 excludes 会去掉 IPython，导致误报「未安装 pymobiledevice3」。
"""
import sys
import types

if getattr(sys, "frozen", False) and "IPython" not in sys.modules:
    _ipython = types.ModuleType("IPython")

    def _start_ipython(*_args, **_kwargs):
        raise RuntimeError("IPython 交互 shell 在打包版中不可用")

    _ipython.start_ipython = _start_ipython  # type: ignore[attr-defined]
    sys.modules["IPython"] = _ipython
