"""App Profile 编辑对话框。"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QVBoxLayout,
)

from core.app_profiles import AppProfile, DEFAULT_IOS_LOG_DIRS


class ProfileEditDialog(QDialog):
    def __init__(self, profile: AppProfile | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("编辑 App Profile")
        self.setMinimumWidth(420)
        profile = profile or AppProfile(name="新 App")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit(profile.name)
        self.android_pkg_edit = QLineEdit(profile.android_package)
        self.ios_bundle_edit = QLineEdit(profile.ios_bundle_id)
        self.ios_dirs_edit = QLineEdit(",".join(profile.ios_log_dirs))
        self.android_paths_edit = QLineEdit(",".join(profile.android_extra_log_paths))
        form.addRow("显示名称：", self.name_edit)
        form.addRow("Android 包名：", self.android_pkg_edit)
        form.addRow("iOS Bundle ID：", self.ios_bundle_edit)
        form.addRow("iOS 日志目录：", self.ios_dirs_edit)
        form.addRow("Android 额外日志路径：", self.android_paths_edit)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_profile(self) -> AppProfile:
        def split_paths(text: str) -> list[str]:
            return [p.strip() for p in text.replace(";", ",").split(",") if p.strip()]

        return AppProfile(
            name=self.name_edit.text().strip() or "未命名",
            android_package=self.android_pkg_edit.text().strip(),
            ios_bundle_id=self.ios_bundle_edit.text().strip(),
            ios_log_dirs=split_paths(self.ios_dirs_edit.text()) or list(DEFAULT_IOS_LOG_DIRS),
            android_extra_log_paths=split_paths(self.android_paths_edit.text()),
        )
