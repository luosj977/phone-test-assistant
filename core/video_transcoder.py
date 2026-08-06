# -*- coding: utf-8 -*-
"""iOS 视频转码工具：检测编码格式，用 ffmpeg 转码为 Windows 可播放的 H.264+AAC。"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
from typing import Callable, Optional

CODEC_MAP = {
    "h264": ("libx264", ".mp4"),
    "hevc": ("libx265", ".mp4"),
    "original": None,
}
PRESET_MAP = {
    "fast": "fast",
    "balanced": "medium",
    "high": "slow",
}

NATIVE_CODECS = {"h264", "h.264", "avc1", "mp4v"}
TRANSCODE_CODECS = {"hevc", "h.265", "h265", "prores"}

_FFMPEG_CACHE: Optional[str] = None
_FFPROBE_CACHE: Optional[str] = None

_EXTRA_BIN_DIRS = [
    r"D:\ffmpeg\bin",
    os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links"),
    os.path.expandvars(r"%ProgramFiles%\ffmpeg\bin"),
    os.path.expandvars(r"%ProgramFiles(x86)%\ffmpeg\bin"),
]


def _find_executable(name: str) -> Optional[str]:
    path_exts = os.environ.get("PATHEXT", "").split(os.pathsep) if os.name == "nt" else [""]
    for dir_path in os.environ.get("PATH", "").split(os.pathsep):
        if not dir_path:
            continue
        for ext in path_exts:
            full = os.path.join(dir_path, name + ext)
            if os.path.isfile(full):
                return full
    exe = name + (".exe" if os.name == "nt" else "")
    for dir_path in _EXTRA_BIN_DIRS:
        if not dir_path:
            continue
        full = os.path.join(dir_path, exe)
        if os.path.isfile(full):
            return full
    return None


def find_ffmpeg() -> Optional[str]:
    global _FFMPEG_CACHE
    if _FFMPEG_CACHE is None:
        _FFMPEG_CACHE = _find_executable("ffmpeg")
    return _FFMPEG_CACHE


def find_ffprobe() -> Optional[str]:
    global _FFPROBE_CACHE
    if _FFPROBE_CACHE is None:
        _FFPROBE_CACHE = _find_executable("ffprobe")
    return _FFPROBE_CACHE


def get_video_codec(video_path: str) -> Optional[str]:
    ffprobe = find_ffprobe()
    if not ffprobe:
        return None
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_name",
             "-of", "default=noprint_wrappers=1:nokey=1", video_path],
            capture_output=True, text=True, timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        codec = proc.stdout.strip().lower()
        return codec if codec else None
    except (subprocess.TimeoutExpired, OSError):
        return None


def needs_transcoding(video_path: str) -> Optional[bool]:
    codec = get_video_codec(video_path)
    if codec is None:
        return None
    if codec in NATIVE_CODECS:
        return False
    if codec in TRANSCODE_CODECS:
        return True
    return True


def is_windows_compatible_h264(video_path: str) -> bool:
    """导出文件是否为 Windows 自带播放器可播的 H.264 MP4。"""
    ext = os.path.splitext(video_path)[1].lower()
    if ext not in (".mp4", ".m4v"):
        return False
    codec = get_video_codec(video_path)
    return codec in NATIVE_CODECS if codec else False


def _parse_ffmpeg_time(line: str) -> Optional[float]:
    m = re.search(r"time=(\d+):(\d+):(\d+\.\d+)", line)
    if m:
        h, m_, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
        return h * 3600 + m_ * 60 + s
    return None


def _get_duration(video_path: str) -> Optional[float]:
    ffprobe = find_ffprobe()
    if not ffprobe:
        return None
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", video_path],
            capture_output=True, text=True, timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return float(proc.stdout.strip())
    except (ValueError, subprocess.TimeoutExpired, OSError):
        return None


def transcode_sync(
    input_path: str,
    output_path: str,
    progress_callback: Optional[Callable[[float], None]] = None,
    codec: str = "h264",
    preset: str = "balanced",
) -> bool:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return False
    duration = _get_duration(input_path)

    codec_info = CODEC_MAP.get(codec)
    if codec_info is None:
        return False
    codec_name, target_ext = codec_info
    preset_name = PRESET_MAP.get(preset, "medium")

    if not output_path.lower().endswith(target_ext):
        output_path = os.path.splitext(output_path)[0] + target_ext

    temp_output = output_path + ".part"
    cmd = [
        ffmpeg, "-y", "-i", input_path,
        "-map", "0:v:0",
        "-map", "0:a:0?",
        "-c:v", codec_name,
        "-preset", preset_name,
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-profile:v", "main",
        "-level", "4.0",
        "-tag:v", "avc1",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "48000",
        "-ac", "2",
        "-movflags", "+faststart",
        "-f", "mp4",
        temp_output,
    ]
    try:
        proc = subprocess.Popen(
            cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        last_progress = 0.0
        for line in proc.stderr or []:
            if progress_callback and duration and duration > 0:
                current = _parse_ffmpeg_time(line)
                if current is not None:
                    pct = min(current / duration, 0.99)
                    if pct > last_progress:
                        last_progress = pct
                        progress_callback(pct)
        proc.wait(timeout=3600)
        success = proc.returncode == 0 and os.path.isfile(temp_output) and os.path.getsize(temp_output) > 0
        if success:
            os.replace(temp_output, output_path)
            if progress_callback:
                progress_callback(1.0)
        else:
            try:
                os.remove(temp_output)
            except OSError:
                pass
        return success
    except (OSError, subprocess.TimeoutExpired):
        try:
            os.remove(temp_output)
        except OSError:
            pass
        return False


def get_export_transcode_path(source_path: str) -> str:
    """导出目录内的转码目标路径（避免 Windows 下 .MP4/.mp4 同名冲突）。"""
    root, _ = os.path.splitext(source_path)
    return f"{root}_h264.mp4"


def get_transcoded_path(source_path: str) -> str:
    """预览缓存用的转码路径（临时目录）。"""
    cache_dir = os.path.join(tempfile.gettempdir(), "phone-test-assistant", "transcoded")
    os.makedirs(cache_dir, exist_ok=True)
    digest = hashlib.md5(source_path.encode("utf-8")).hexdigest()[:16]
    return os.path.join(cache_dir, f"{digest}.mp4")


def extract_video_frame(input_path: str, output_path: str, time_offset: str = '00:00:01', edge: int = 240) -> bool:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return False
    cmd = [ffmpeg, '-y', '-i', input_path, '-ss', time_offset,
           '-vframes', '1', '-vf', f'scale={edge}:-1',
           '-q:v', '3', output_path]
    try:
        subprocess.run(cmd, capture_output=True, timeout=60,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        return os.path.isfile(output_path) and os.path.getsize(output_path) > 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def is_cache_valid(cache_path: str, source_path: str) -> bool:
    if not os.path.isfile(cache_path):
        return False
    try:
        return os.path.getmtime(cache_path) >= os.path.getmtime(source_path)
    except OSError:
        return False

