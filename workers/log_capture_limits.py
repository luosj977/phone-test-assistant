"""实时日志捕获的时长与文件大小限制。"""
from __future__ import annotations

import os
import time
from typing import Callable, Optional, Tuple


class LogCaptureLimits:
    def __init__(
        self,
        max_duration_sec: int,
        max_file_mb: int,
        manual_stop: Callable[[], bool],
        local_path: str,
    ):
        self.max_duration_sec = max(0, int(max_duration_sec))
        self.max_file_bytes = max(0, int(max_file_mb)) * 1024 * 1024
        self.manual_stop = manual_stop
        self.local_path = local_path
        self.start_time = time.time()
        self.stop_reason = ""

    def should_stop(self) -> bool:
        if self.manual_stop():
            self.stop_reason = "用户停止"
            return True
        if self.max_duration_sec > 0:
            elapsed = time.time() - self.start_time
            if elapsed >= self.max_duration_sec:
                self.stop_reason = f"已达最长捕获时长 {self.max_duration_sec // 60} 分钟"
                return True
        if self.max_file_bytes > 0 and self.local_path and os.path.isfile(self.local_path):
            try:
                if os.path.getsize(self.local_path) >= self.max_file_bytes:
                    mb = self.max_file_bytes // (1024 * 1024)
                    self.stop_reason = f"日志文件已达 {mb} MB 上限"
                    return True
            except OSError:
                pass
        return False

    def check_after_line(self) -> Tuple[bool, str]:
        if self.should_stop():
            return True, self.stop_reason
        return False, ""
