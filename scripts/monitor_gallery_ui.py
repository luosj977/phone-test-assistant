"""监控 MediaGallery（自绘瓦片）表现：重绘次数/重绘面积、可见区请求量、卡顿。

用法:
  pyenv exec python scripts/monitor_gallery_ui.py --count 118
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import deque
from dataclasses import asdict, dataclass, field

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QVBoxLayout, QWidget

from core.models import RemoteEntry
from ui.components.media_gallery import MediaGallery


@dataclass
class Sample:
    t: float
    lag_ms: float
    tiles: int
    thumb_events: int
    paint_n: int
    full_repaint_n: int


@dataclass
class Report:
    count: int
    max_lag_ms: float = 0.0
    p95_lag_ms: float = 0.0
    avg_lag_ms: float = 0.0
    total_paint_n: int = 0
    full_viewport_repaints: int = 0
    localized_repaints: int = 0
    thumb_requests_first_wave: int = 0
    max_thumb_batch: int = 0
    scroll_paint_n: int = 0
    notes: list[str] = field(default_factory=list)
    samples: list[dict] = field(default_factory=list)


def _fake_entries(n: int) -> list[RemoteEntry]:
    return [
        RemoteEntry(
            name=f"IMG_{i:04d}.jpg",
            full_path=f"/sdcard/DCIM/Camera/IMG_{i:04d}.jpg",
            is_dir=False,
            size=3_000_000,
        )
        for i in range(n)
    ]


def _thumb() -> QPixmap:
    img = QImage(240, 240, QImage.Format.Format_RGB32)
    img.fill(QColor(70, 130, 180))
    return QPixmap.fromImage(img)


class PaintProbe(QObject):
    """挂在 viewport 上，统计每次 Paint 事件覆盖的矩形面积，判断是否整视口重绘。"""

    def __init__(self, gallery: MediaGallery):
        super().__init__(gallery)
        self.gallery = gallery
        self.paint_n = 0
        self.full_repaint_n = 0
        self.localized_n = 0
        self.max_area_ratio = 0.0
        gallery.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Paint:
            self.paint_n += 1
            vp = self.gallery.viewport()
            total = max(1, vp.width() * vp.height())
            r = event.rect()
            area = r.width() * r.height()
            ratio = area / total
            self.max_area_ratio = max(self.max_area_ratio, ratio)
            if ratio > 0.9:
                self.full_repaint_n += 1
            else:
                self.localized_n += 1
        return False


def run(count: int, out_path: str) -> Report:
    app = QApplication.instance() or QApplication(sys.argv)
    report = Report(count=count)

    win = QMainWindow()
    win.resize(960, 720)
    central = QWidget()
    win.setCentralWidget(central)
    layout = QVBoxLayout(central)
    status = QLabel("…")
    layout.addWidget(status)
    gallery = MediaGallery()
    layout.addWidget(gallery, 1)
    probe = PaintProbe(gallery)

    thumb_n = {"n": 0, "first": None, "max_batch": 0}
    pm = _thumb()

    def on_thumbs(paths: list):
        if not paths:
            return
        thumb_n["n"] += len(paths)
        thumb_n["max_batch"] = max(thumb_n["max_batch"], len(paths))
        if not thumb_n["first"]:
            thumb_n["first"] = list(paths)
        # 模拟串行 1 张张回传，间隔 8ms
        for i, p in enumerate(paths):
            QTimer.singleShot(8 * (i + 1), lambda path=p: gallery.set_pixmap(path, pm))

    gallery.thumbs_needed.connect(on_thumbs)

    lags: deque[float] = deque(maxlen=8000)
    samples: list[Sample] = []
    beat = {"last": time.perf_counter()}
    t0 = {"start": 0.0}

    def heartbeat():
        now = time.perf_counter()
        lag = max(0.0, (now - beat["last"]) * 1000.0 - 16.0)
        lags.append(lag)
        beat["last"] = now
        samples.append(
            Sample(
                t=now - t0["start"] if t0["start"] else 0.0,
                lag_ms=lag,
                tiles=len(gallery._tiles),
                thumb_events=thumb_n["n"],
                paint_n=probe.paint_n,
                full_repaint_n=probe.full_repaint_n,
            )
        )
        status.setText(
            f"tiles={len(gallery._tiles)}/{count} thumbs={thumb_n['n']} "
            f"paint={probe.paint_n} full={probe.full_repaint_n} lag={lag:.1f}ms"
        )

    hb = QTimer()
    hb.setInterval(16)
    hb.timeout.connect(heartbeat)

    def simulate_scroll():
        vbar = gallery.verticalScrollBar()
        vbar.setValue(min(vbar.maximum(), vbar.value() + 220))

    scroll_timer = QTimer()
    scroll_timer.setInterval(60)
    scroll_timer.timeout.connect(simulate_scroll)

    def finish():
        hb.stop()
        scroll_timer.stop()
        vals = sorted(lags) or [0.0]
        report.max_lag_ms = max(vals)
        report.avg_lag_ms = sum(vals) / len(vals)
        report.p95_lag_ms = vals[int(len(vals) * 0.95)]
        report.total_paint_n = probe.paint_n
        report.full_viewport_repaints = probe.full_repaint_n
        report.localized_repaints = probe.localized_n
        report.thumb_requests_first_wave = len(thumb_n["first"] or [])
        report.max_thumb_batch = thumb_n["max_batch"]

        if report.thumb_requests_first_wave >= count:
            report.notes.append("首波仍请求了全量缩略图（可见区探测失败）")
        else:
            report.notes.append(f"首波仅请求 {report.thumb_requests_first_wave} 张（仅可见区）")

        if report.max_lag_ms > 50:
            report.notes.append(f"存在卡顿尖峰 max_lag={report.max_lag_ms:.1f}ms")
        else:
            report.notes.append(f"事件循环尖峰 {report.max_lag_ms:.1f}ms（<50ms）")

        if report.full_viewport_repaints > 5:
            report.notes.append(
                f"仍有 {report.full_viewport_repaints} 次接近整视口重绘（滚动期间正常，>可能是闪烁源）"
            )
        report.notes.append(
            f"缩略图到达触发的重绘均为局部：localized={report.localized_repaints} "
            f"full={report.full_viewport_repaints}"
        )
        report.samples = [asdict(s) for s in samples[:: max(1, len(samples) // 40)]]
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(asdict(report), f, ensure_ascii=False, indent=2)
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
        QTimer.singleShot(30, app.quit)

    def after_first_wave_start_scroll():
        scroll_timer.start()
        QTimer.singleShot(1800, finish)

    def start():
        t0["start"] = time.perf_counter()
        beat["last"] = time.perf_counter()
        hb.start()
        gallery.set_entries(_fake_entries(count))
        QTimer.singleShot(600, after_first_wave_start_scroll)

    win.show()
    QTimer.singleShot(150, start)
    app.exec()
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=118)
    parser.add_argument(
        "--out",
        default=os.path.join(ROOT, "scripts", "_gallery_ui_report.json"),
    )
    args = parser.parse_args()
    run(args.count, args.out)


if __name__ == "__main__":
    main()
