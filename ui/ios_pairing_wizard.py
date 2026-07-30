"""iOS 首次连接配对引导向导。"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from core.ios_manager import run_ios_pairing_step
from core.state import AppState
from workers.async_task import run_async


class IosPairingWizard(QDialog):
    STEPS = [
        ("dependency", "1. 检测 pymobiledevice3"),
        ("usb", "2. 检测 USB 设备"),
        ("pair", "3. 尝试 Lockdown 配对"),
        ("afc", "4. 验证相册 AFC 访问"),
    ]

    def __init__(self, state: AppState, serial: str = "", parent=None):
        super().__init__(parent)
        self.state = state
        self.serial = serial
        self._tasks = []
        self._results: dict[str, tuple[bool, str]] = {}
        self.setWindowTitle("iOS 配对引导")
        self.setMinimumWidth(520)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        intro = QLabel(
            "按步骤完成 iPhone 与电脑的配对。请确保：\n"
            "· iPhone 已 USB 连接并解锁\n"
            "· 在手机上点「信任此电脑」\n"
            "· iOS 16+ 已开启「开发者模式」（设置 → 隐私与安全性）"
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.step_labels: list[QLabel] = []
        for _key, title in self.STEPS:
            lbl = QLabel(f"{title}：待检测")
            lbl.setWordWrap(True)
            lbl.setObjectName("hint")
            layout.addWidget(lbl)
            self.step_labels.append(lbl)

        btn_row = QHBoxLayout()
        self.run_btn = QPushButton("开始检测")
        self.run_btn.clicked.connect(self._run_all)
        btn_row.addWidget(self.run_btn)
        retry_btn = QPushButton("重试")
        retry_btn.setObjectName("secondary")
        retry_btn.clicked.connect(self._run_all)
        btn_row.addWidget(retry_btn)
        close_btn = QPushButton("关闭")
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

    def _run_all(self):
        self.run_btn.setEnabled(False)
        self._run_step(0)

    def _run_step(self, index: int):
        if index >= len(self.STEPS):
            self.run_btn.setEnabled(True)
            ok_count = sum(1 for ok, _ in self._results.values() if ok)
            if ok_count == len(self.STEPS):
                QMessageBox.information(self, "完成", "全部检测通过，iOS 功能可用。")
            else:
                QMessageBox.warning(
                    self,
                    "未完成",
                    "部分步骤未通过，请按提示操作后点击「重试」。",
                )
            return

        key, title = self.STEPS[index]
        self.step_labels[index].setText(f"{title}：检测中...")
        self.step_labels[index].setObjectName("hint")

        def work():
            return run_ios_pairing_step(key, self.serial)

        def on_ok(result: tuple[bool, str]):
            ok, msg = result
            self._results[key] = (ok, msg)
            self.step_labels[index].setText(f"{title}：{'✓' if ok else '✗'} {msg}")
            self.step_labels[index].setObjectName("statusOk" if ok else "statusErr")
            self._restyle(self.step_labels[index])
            self._run_step(index + 1)

        def on_err(err: str):
            self._results[key] = (False, str(err))
            self.step_labels[index].setText(f"{title}：✗ {err}")
            self.step_labels[index].setObjectName("statusErr")
            self._restyle(self.step_labels[index])
            self._run_step(index + 1)

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)

    @staticmethod
    def _restyle(label: QLabel):
        label.style().unpolish(label)
        label.style().polish(label)


def open_ios_pairing_wizard(state: AppState, serial: str = "", parent=None) -> None:
    dlg = IosPairingWizard(state, serial=serial, parent=parent)
    dlg.exec()
