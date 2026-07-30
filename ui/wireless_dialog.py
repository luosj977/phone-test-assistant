"""无线连接管理弹窗：配对(Android 11+)、直接连接、USB 转无线一键切换。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from core.state import AppState
from workers.async_task import run_async


class WirelessDialog(QDialog):
    def __init__(self, state: AppState, parent=None):
        super().__init__(parent)
        self.state = state
        self._tasks = []
        self.setWindowTitle("无线连接管理")
        self.setMinimumWidth(460)
        self._build_ui()
        self._refresh_usb_devices()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        hint = QLabel(
            "提示：手机与电脑需处于同一局域网。\n"
            "· Android 11 及以上：手机『开发者选项 → 无线调试』中查看配对信息。\n"
            "· Android 10 及以下：需先用数据线连接一次，点击下方『一键切换为无线』。"
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # 配对（Android 11+）
        pair_box = QGroupBox("方式一：配对连接 (Android 11+)")
        pair_form = QFormLayout(pair_box)
        self.pair_addr_edit = QLineEdit()
        self.pair_addr_edit.setPlaceholderText("例如 192.168.1.5:39871 (配对界面显示的 IP:端口)")
        self.pair_code_edit = QLineEdit()
        self.pair_code_edit.setPlaceholderText("6 位配对码")
        pair_btn = QPushButton("配对")
        pair_btn.clicked.connect(self._on_pair)
        pair_form.addRow("配对地址：", self.pair_addr_edit)
        pair_form.addRow("配对码：", self.pair_code_edit)
        pair_form.addRow("", pair_btn)
        layout.addWidget(pair_box)

        # 直接连接
        conn_box = QGroupBox("方式二：直接连接")
        conn_form = QFormLayout(conn_box)
        self.connect_addr_edit = QLineEdit()
        self.connect_addr_edit.setPlaceholderText("例如 192.168.1.5:5555")
        row = QHBoxLayout()
        connect_btn = QPushButton("连接")
        connect_btn.clicked.connect(self._on_connect)
        disconnect_btn = QPushButton("断开")
        disconnect_btn.setObjectName("secondary")
        disconnect_btn.clicked.connect(self._on_disconnect)
        row.addWidget(connect_btn)
        row.addWidget(disconnect_btn)
        conn_form.addRow("设备地址：", self.connect_addr_edit)
        conn_form.addRow("", row)
        layout.addWidget(conn_box)

        # USB 转无线
        usb_box = QGroupBox("方式三：USB 一键切换为无线 (Android 10 及以下适用)")
        usb_layout = QVBoxLayout(usb_box)
        usb_row = QHBoxLayout()
        self.usb_device_combo = QComboBox()
        refresh_usb_btn = QPushButton("刷新")
        refresh_usb_btn.setObjectName("secondary")
        refresh_usb_btn.clicked.connect(self._refresh_usb_devices)
        usb_row.addWidget(self.usb_device_combo, 1)
        usb_row.addWidget(refresh_usb_btn)
        usb_layout.addLayout(usb_row)

        port_row = QHBoxLayout()
        port_row.addWidget(QLabel("端口："))
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setValue(5555)
        port_row.addWidget(self.port_spin)
        port_row.addStretch(1)
        usb_layout.addLayout(port_row)

        self.switch_btn = QPushButton("获取 IP 并切换到无线模式")
        self.switch_btn.clicked.connect(self._on_switch_wireless)
        usb_layout.addWidget(self.switch_btn)
        layout.addWidget(usb_box)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        close_btn = QPushButton("关闭")
        close_btn.setObjectName("secondary")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=Qt.AlignRight)

    def _set_status(self, text: str, obj_name: str = ""):
        self.status_label.setText(text)
        self.status_label.setObjectName(obj_name)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _refresh_usb_devices(self):
        self.usb_device_combo.clear()
        usb_devices = [d for d in self.state.devices if not d.is_wireless]
        if not usb_devices:
            self.usb_device_combo.addItem("(未检测到 USB 设备，请先用数据线连接)", None)
            return
        for d in usb_devices:
            label = f"{d.serial} {d.model} ({d.state_label})"
            self.usb_device_combo.addItem(label, d.serial)

    # ------------------------------------------------------------------
    def _on_pair(self):
        addr = self.pair_addr_edit.text().strip()
        code = self.pair_code_edit.text().strip()
        if not addr or not code:
            QMessageBox.warning(self, "提示", "请填写配对地址与配对码")
            return
        self._set_status("正在配对...")
        task = run_async(
            self.state.adb.pair,
            on_success=lambda out: self._set_status(f"配对成功：{out}", "statusOk"),
            on_error=lambda err: self._set_status(f"配对失败：{err}", "statusErr"),
            args=(addr, code),
        )
        self._tasks.append(task)

    def _on_connect(self):
        addr = self.connect_addr_edit.text().strip()
        if not addr:
            QMessageBox.warning(self, "提示", "请填写设备地址 (IP:端口)")
            return
        if ":" not in addr:
            addr += ":5555"
        self._set_status("正在连接...")
        task = run_async(
            self.state.adb.connect,
            on_success=self._on_connect_success,
            on_error=lambda err: self._set_status(f"连接失败：{err}", "statusErr"),
            args=(addr,),
        )
        self._tasks.append(task)

    def _on_connect_success(self, out: str):
        self._set_status(f"连接成功：{out}", "statusOk")
        if self.parent() and hasattr(self.parent(), "refresh_devices"):
            self.parent().refresh_devices()

    def _on_disconnect(self):
        addr = self.connect_addr_edit.text().strip() or None
        task = run_async(
            self.state.adb.disconnect,
            on_success=lambda out: self._set_status(f"已断开：{out or '完成'}", "statusOk"),
            on_error=lambda err: self._set_status(f"断开失败：{err}", "statusErr"),
            args=(addr,),
        )
        self._tasks.append(task)
        if self.parent() and hasattr(self.parent(), "refresh_devices"):
            self.parent().refresh_devices()

    def _on_switch_wireless(self):
        serial = self.usb_device_combo.currentData()
        if not serial:
            QMessageBox.warning(self, "提示", "请先通过 USB 连接手机并选择设备")
            return
        port = self.port_spin.value()
        self.switch_btn.setEnabled(False)
        self._set_status("正在获取设备 IP 并开启 TCP/IP 模式...")

        def work():
            ip = self.state.adb.get_device_ip(serial)
            if not ip:
                raise RuntimeError("无法获取设备 IP，请确认手机已连接 Wi-Fi。")
            self.state.adb.enable_tcpip(serial, port)
            return ip, port

        def on_ok(result):
            ip, p = result
            addr = f"{ip}:{p}"
            self.connect_addr_edit.setText(addr)
            self.switch_btn.setEnabled(True)
            self._set_status(f"已获取地址 {addr}，正在尝试连接...")
            task2 = run_async(
                self.state.adb.connect,
                on_success=self._on_connect_success,
                on_error=lambda err: self._set_status(f"自动连接失败，请手动点击连接：{err}", "statusWarn"),
                args=(addr,),
            )
            self._tasks.append(task2)

        def on_err(err):
            self.switch_btn.setEnabled(True)
            self._set_status(f"切换失败：{err}", "statusErr")

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)
