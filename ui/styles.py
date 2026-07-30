"""统一的浅色扁平化 QSS 样式。"""

APP_QSS = """
QWidget {
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 14px;
    color: #202124;
}

QMainWindow, QWidget#centralWidget {
    background: #f5f6f8;
}

QTabWidget::pane {
    border: 1px solid #dcdfe4;
    border-radius: 8px;
    background: #ffffff;
    top: -1px;
}

QTabBar::tab {
    background: transparent;
    padding: 9px 20px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    color: #5f6368;
}

QTabBar::tab:selected {
    background: #ffffff;
    color: #1a73e8;
    font-weight: 600;
    border: 1px solid #dcdfe4;
    border-bottom: none;
}

QGroupBox {
    border: 1px solid #e0e2e6;
    border-radius: 8px;
    margin-top: 14px;
    padding-top: 10px;
    background: #fbfbfc;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #3c4043;
}

QPushButton {
    background: #1a73e8;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 7px 16px;
    font-weight: 500;
}

QPushButton:hover { background: #1765cc; }
QPushButton:pressed { background: #135cb8; }
QPushButton:disabled { background: #c8ccd1; color: #f0f0f0; }

QPushButton#secondary {
    background: #ffffff;
    color: #1a73e8;
    border: 1px solid #1a73e8;
}
QPushButton#secondary:hover { background: #eaf1fd; }
QPushButton#secondary:disabled { background: #f0f0f0; color: #b0b3b8; border-color: #d0d3d8; }

QPushButton#danger {
    background: #d93025;
}
QPushButton#danger:hover { background: #c5221f; }

QLineEdit, QComboBox, QSpinBox {
    border: 1px solid #dcdfe4;
    border-radius: 6px;
    padding: 5px 8px;
    background: white;
    selection-background-color: #1a73e8;
}

QLineEdit:focus, QComboBox:focus { border: 1px solid #1a73e8; }

QListWidget, QTreeWidget, QPlainTextEdit, QTextEdit {
    border: 1px solid #dcdfe4;
    border-radius: 6px;
    background: white;
}

QPlainTextEdit#logView {
    background: #1e1f22;
    color: #d7dade;
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: 12px;
}

QProgressBar {
    border: 1px solid #dcdfe4;
    border-radius: 6px;
    background: #eef0f3;
    text-align: center;
    height: 18px;
}

QProgressBar::chunk {
    background-color: #1a73e8;
    border-radius: 5px;
}

QLabel#statusOk { color: #188038; font-weight: 600; }
QLabel#statusWarn { color: #e37400; font-weight: 600; }
QLabel#statusErr { color: #d93025; font-weight: 600; }
QLabel#hint { color: #5f6368; font-size: 12px; }

QLabel#platformBadge {
    font-weight: 700;
    font-size: 12px;
    padding: 4px 8px;
    border-radius: 4px;
    qproperty-alignment: AlignCenter;
}
QLabel#platformBadge[platform="android"] {
    background: #e6f4ea;
    color: #188038;
}
QLabel#platformBadge[platform="ios"] {
    background: #e8f0fe;
    color: #1a73e8;
}

QCheckBox { spacing: 6px; }
"""
