"""通用的"后台线程执行 + 主线程回调"辅助函数，避免阻塞 UI。"""
from __future__ import annotations

import threading
import traceback
from typing import Any, Callable, Optional

from PySide6.QtCore import QObject, Qt, Signal


class _Bridge(QObject):
    success = Signal(object)
    error = Signal(str)


class AsyncTask:
    """持有 bridge/thread 引用，防止在信号发出前被垃圾回收。"""

    def __init__(
        self,
        func: Callable,
        on_success: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
        args: tuple = (),
        kwargs: Optional[dict] = None,
    ):
        self.bridge = _Bridge()
        # 显式排队到接收者线程，避免后台线程直接进 UI 槽
        if on_success:
            self.bridge.success.connect(on_success, Qt.ConnectionType.QueuedConnection)
        if on_error:
            self.bridge.error.connect(on_error, Qt.ConnectionType.QueuedConnection)
        self._func = func
        self._args = args
        self._kwargs = kwargs or {}
        self._thread = threading.Thread(target=self._target, daemon=True)

    def _target(self):
        try:
            result = self._func(*self._args, **self._kwargs)
        except Exception as exc:  # noqa: BLE001 - 需要把任意异常都反馈到 UI
            self.bridge.error.emit(str(exc))
        else:
            self.bridge.success.emit(result)

    def start(self) -> "AsyncTask":
        self._thread.start()
        return self


def run_async(
    func: Callable,
    on_success: Optional[Callable[[Any], None]] = None,
    on_error: Optional[Callable[[str], None]] = None,
    args: tuple = (),
    kwargs: Optional[dict] = None,
) -> AsyncTask:
    task = AsyncTask(func, on_success, on_error, args, kwargs)
    task.start()
    return task
