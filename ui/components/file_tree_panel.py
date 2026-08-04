"""懒加载目录树：顶部可切换根目录，树内仅文件夹节点。"""
from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QLabel,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

try:
    from shiboken6 import isValid as _is_valid
except Exception:  # noqa: BLE001
    def _is_valid(obj) -> bool:  # type: ignore[misc]
        return obj is not None

from core.models import RemoteEntry
from workers.async_task import run_async

RootItem = Tuple[str, str]


class FileTreePanel(QWidget):
    directory_selected = Signal(str)
    root_changed = Signal(str)

    def __init__(
        self,
        list_dirs: Callable[[str], list[RemoteEntry]],
        parent=None,
    ):
        super().__init__(parent)
        self._list_dirs = list_dirs
        self._cache: dict[str, list[RemoteEntry]] = {}
        self._root_path = ""
        self._tasks = []
        self._loading: set[str] = set()
        self._updating_roots = False
        self._generation = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        title = QLabel("根目录")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)

        self.root_combo = QComboBox()
        self.root_combo.setToolTip("切换浏览根目录（后续可按机型扩展）")
        self.root_combo.currentIndexChanged.connect(self._on_root_combo)
        layout.addWidget(self.root_combo)

        tree_title = QLabel("目录树")
        tree_title.setObjectName("sectionTitle")
        layout.addWidget(tree_title)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setAnimated(True)
        self.tree.setIndentation(16)
        self.tree.itemExpanded.connect(self._on_expanded)
        self.tree.itemClicked.connect(self._on_clicked)
        layout.addWidget(self.tree, 1)

    def clear_cache(self) -> None:
        self._cache.clear()
        self._generation += 1
        self._loading.clear()

    def set_roots(self, roots: List[RootItem], preferred: str = "") -> None:
        self._updating_roots = True
        self.root_combo.clear()
        preferred_norm = (preferred or "").rstrip("/") or ""
        select_idx = 0
        for i, (label, path) in enumerate(roots):
            self.root_combo.addItem(label, path)
            if preferred_norm and path.rstrip("/") == preferred_norm:
                select_idx = i
        if self.root_combo.count():
            self.root_combo.setCurrentIndex(select_idx)
        self._updating_roots = False
        if self.root_combo.count():
            path = self.root_combo.currentData()
            self.set_root(path, select=True)
            self.root_changed.emit(path)

    def current_root(self) -> str:
        return self._root_path

    def set_root(self, root_path: str, select: bool = True) -> None:
        root_path = (root_path or "").rstrip("/") or "/"
        self._generation += 1
        self._loading.clear()
        self._root_path = root_path
        self.tree.clear()
        root_item = QTreeWidgetItem([self._display_name(root_path)])
        root_item.setData(0, Qt.UserRole, root_path)
        root_item.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
        placeholder = QTreeWidgetItem(["加载中..."])
        placeholder.setData(0, Qt.UserRole, "__placeholder__")
        root_item.addChild(placeholder)
        self.tree.addTopLevelItem(root_item)
        root_item.setExpanded(True)
        if select:
            self.tree.setCurrentItem(root_item)
            self.directory_selected.emit(root_path)

    def select_path(self, path: str) -> None:
        path = (path or "").rstrip("/") or "/"
        item = self._find_item(path)
        if item and _is_valid(item):
            self.tree.setCurrentItem(item)
            parent = item.parent()
            while parent and _is_valid(parent):
                parent.setExpanded(True)
                parent = parent.parent()

    def invalidate(self, path: Optional[str] = None) -> None:
        if path is None:
            self._cache.clear()
        else:
            self._cache.pop(path.rstrip("/") or "/", None)

    def _on_root_combo(self, _index: int) -> None:
        if self._updating_roots:
            return
        path = self.root_combo.currentData()
        if not path:
            return
        self.clear_cache()
        self.set_root(path, select=True)
        self.root_changed.emit(path)

    def _display_name(self, path: str) -> str:
        if path in ("/", ""):
            return "/"
        return path.rsplit("/", 1)[-1] or path

    def _on_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if not _is_valid(item):
            return
        path = item.data(0, Qt.UserRole)
        if not path or path == "__placeholder__":
            return
        self.directory_selected.emit(path)

    def _on_expanded(self, item: QTreeWidgetItem) -> None:
        if not _is_valid(item):
            return
        path = item.data(0, Qt.UserRole)
        if not path or path == "__placeholder__":
            return
        if item.childCount() == 1:
            child = item.child(0)
            if _is_valid(child) and child.data(0, Qt.UserRole) == "__placeholder__":
                self._load_children(item, path)

    def _load_children(self, item: QTreeWidgetItem, path: str) -> None:
        if path in self._loading:
            return
        if path in self._cache:
            self._populate_children(item, self._cache[path])
            return
        self._loading.add(path)
        gen = self._generation

        def work():
            return self._list_dirs(path)

        def on_ok(entries: list[RemoteEntry]):
            self._loading.discard(path)
            if gen != self._generation or not _is_valid(item):
                return
            dirs = [e for e in entries if e.is_dir and not e.name.startswith(".")]
            dirs.sort(key=lambda e: e.name.lower())
            self._cache[path] = dirs
            self._populate_children(item, dirs)

        def on_err(_err: str):
            self._loading.discard(path)
            if gen != self._generation or not _is_valid(item):
                return
            item.takeChildren()
            err_item = QTreeWidgetItem(["加载失败"])
            err_item.setDisabled(True)
            item.addChild(err_item)

        task = run_async(work, on_success=on_ok, on_error=on_err)
        self._tasks.append(task)

    def _populate_children(self, item: QTreeWidgetItem, dirs: list[RemoteEntry]) -> None:
        if not _is_valid(item):
            return
        item.takeChildren()
        for entry in dirs:
            child = QTreeWidgetItem([entry.name])
            child.setData(0, Qt.UserRole, entry.full_path)
            child.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
            placeholder = QTreeWidgetItem(["加载中..."])
            placeholder.setData(0, Qt.UserRole, "__placeholder__")
            child.addChild(placeholder)
            item.addChild(child)

    def _find_item(self, path: str, parent: Optional[QTreeWidgetItem] = None) -> Optional[QTreeWidgetItem]:
        if parent is None:
            for i in range(self.tree.topLevelItemCount()):
                found = self._find_item(path, self.tree.topLevelItem(i))
                if found:
                    return found
            return None
        if not _is_valid(parent):
            return None
        if parent.data(0, Qt.UserRole) == path:
            return parent
        for i in range(parent.childCount()):
            found = self._find_item(path, parent.child(i))
            if found:
                return found
        return None
