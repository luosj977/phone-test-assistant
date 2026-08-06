"""传输状态区（紧凑）：单行状态 + 细进度条。"""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget


class AnimatedProgressPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("transferPanel")
        self._breath_up = True
        self._running = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.status_label = QLabel("就绪")
        self.status_label.setObjectName("hint")
        top.addWidget(self.status_label, 1)
        self.current_file_label = QLabel("")
        self.current_file_label.setObjectName("hint")
        top.addWidget(self.current_file_label, 1)
        layout.addLayout(top)

        bars = QVBoxLayout()
        bars.setSpacing(8)
        self.overall = QProgressBar()
        self.overall.setFormat("总进度 %p%")
        self.overall.setValue(0)
        self.overall.setFixedHeight(12)
        self.overall.setTextVisible(True)
        bars.addWidget(self.overall, 1)

        self.current = QProgressBar()
        self.current.setFormat("当前 %p%")
        self.current.setValue(0)
        self.current.setFixedHeight(12)
        bars.addWidget(self.current, 1)
        layout.addLayout(bars)

        self.setMaximumHeight(64)

        self._overall_anim = QPropertyAnimation(self.overall, b"value", self)
        self._overall_anim.setDuration(200)
        self._overall_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._current_anim = QPropertyAnimation(self.current, b"value", self)
        self._current_anim.setDuration(200)
        self._current_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._breath_timer = QTimer(self)
        self._breath_timer.setInterval(750)
        self._breath_timer.timeout.connect(self._breathe)

        self._success_timer = QTimer(self)
        self._success_timer.setSingleShot(True)
        self._success_timer.timeout.connect(self._clear_success)

    def set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def set_current_file(self, text: str) -> None:
        self.current_file_label.setText(text)

    def set_progress(self, overall_pct: int, current_pct: int) -> None:
        self._animate(self._overall_anim, self.overall, max(0, min(100, int(overall_pct))))
        self._animate(self._current_anim, self.current, max(0, min(100, int(current_pct))))

    def start_transfer(self) -> None:
        self._running = True
        self.overall.setObjectName("")
        self._restyle(self.overall)
        self.overall.setValue(0)
        self.current.setValue(0)
        self._breath_timer.start()

    def finish_transfer(self, success: bool = True) -> None:
        self._running = False
        self._breath_timer.stop()
        self.overall.setWindowOpacity(1.0)
        if success:
            self.overall.setObjectName("progressSuccess")
            self._restyle(self.overall)
            self._success_timer.start(400)
        else:
            self._clear_success()

    def reset(self) -> None:
        self._running = False
        self._breath_timer.stop()
        self.overall.setValue(0)
        self.current.setValue(0)
        self.current_file_label.setText("")
        self.status_label.setText("就绪")
        self._clear_success()

    def _animate(self, anim: QPropertyAnimation, bar: QProgressBar, value: int) -> None:
        anim.stop()
        anim.setStartValue(bar.value())
        anim.setEndValue(value)
        anim.start()

    def _breathe(self) -> None:
        if not self._running:
            return
        opacity = 0.92 if self._breath_up else 1.0
        self._breath_up = not self._breath_up
        self.overall.setWindowOpacity(opacity)

    def _clear_success(self) -> None:
        self.overall.setObjectName("")
        self._restyle(self.overall)
        self.overall.setWindowOpacity(1.0)

    @staticmethod
    def _restyle(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()
