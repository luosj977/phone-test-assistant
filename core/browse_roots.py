"""文件管理可切换的浏览根目录（后续可按机型扩展）。"""
from __future__ import annotations

from typing import List, Tuple

RootItem = Tuple[str, str]  # (显示名, 远程路径)


def default_album_root(platform: str) -> str:
    if platform == "ios":
        return "/DCIM"
    return "/sdcard/DCIM"


def browse_roots(platform: str, model: str = "") -> List[RootItem]:
    """
    返回当前平台可用的根目录列表。
    model 预留给厂商定制路径（华为/小米/三星等）。
    """
    _ = model  # 后续按机型分支
    if platform == "ios":
        return [
            ("相册", "/DCIM"),
        ]
    # Android 通用路径；机型特有路径可在此追加/调整顺序
    return [
        ("相册 DCIM", "/sdcard/DCIM"),
        ("截图", "/sdcard/Pictures/Screenshots"),
        ("内部存储", "/sdcard"),
        ("下载", "/sdcard/Download"),
    ]


def resolve_default_root(platform: str, model: str = "") -> str:
    roots = browse_roots(platform, model)
    album = default_album_root(platform)
    for _label, path in roots:
        if path.rstrip("/") == album.rstrip("/"):
            return path
    return roots[0][1] if roots else album
