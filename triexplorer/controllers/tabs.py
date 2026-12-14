"""Folder tabs: independent navigation history and filter state on one shared pane UI."""
from __future__ import annotations

import os
from PySide6.QtWidgets import QHBoxLayout, QTabBar, QToolButton, QWidget
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl, Qt
from triexplorer.core.file_types import PC


def tab_title(path):
    if not path:
        return "This PC"
    return os.path.basename(os.path.normpath(path)) or path


class TabsMixin:
    def build_tab_bar(self, root_layout):
        self._tab_states = {}
        self._active_tab_key = 1
        self._tab_next_key = 2
        self.tab_bar = QTabBar()
        self.tab_bar.setObjectName("folderTabs")
        # The stock close button sits flush against the tab edge on Windows.
        # Use a padded, explicitly positioned close control instead.
        self.tab_bar.setTabsClosable(False)
        self.tab_bar.setMovable(True)
        self.tab_bar.setExpanding(False)
        self.tab_bar.setUsesScrollButtons(True)
        self.tab_bar.setDocumentMode(True)
        # Set up the initial tab before connecting signals.
        index = self.tab_bar.addTab("This PC")
        self.tab_bar.setTabData(index, 1)
        self._install_tab_close(index)
        self._tab_states[1] = dict(path=PC, history=[], history_index=-1, query="")
        self.tab_bar.setTabToolTip(index, "This PC")
        self.tab_bar.currentChanged.connect(self.switch_tab)
        self.tab_bar.tabCloseRequested.connect(self.close_tab)
        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(3)
        controls.addWidget(self.tab_bar, 1)
        new_button = QToolButton()
        new_button.setObjectName("newFolderTab")
        new_button.setText("+")
        new_button.setToolTip("New tab (Ctrl+T)")
        new_button.clicked.connect(self.open_new_tab)
        controls.addWidget(new_button)
        root_layout.addLayout(controls)

    def _install_tab_close(self, index):
        """Keep the close glyph visibly inset from the tab's right border.

        A holder with an explicit right margin is independent of Windows
        QStyle's close-button geometry. Find the current index at click time
        because users can reorder tabs by dragging.
        """
        holder = QWidget(self.tab_bar)
        holder.setObjectName("folderTabCloseHolder")
        holder.setFixedSize(36, 24)
        layout = QHBoxLayout(holder)
        layout.setContentsMargins(1, 0, 15, 0)
        layout.setSpacing(0)
        close = QToolButton(holder)
        close.setObjectName("folderTabClose")
        close.setText("\u00d7")
        close.setFixedSize(20, 20)
        close.setFocusPolicy(Qt.NoFocus)
        close.setCursor(Qt.PointingHandCursor)
        close.setToolTip("Close tab (Ctrl+W)")
        layout.addWidget(close)
        close.clicked.connect(
            lambda _checked=False, widget=holder: self._request_tab_close(widget))
        self.tab_bar.setTabButton(index, QTabBar.RightSide, holder)

    def _request_tab_close(self, holder):
        for index in range(self.tab_bar.count()):
            if self.tab_bar.tabButton(index, QTabBar.RightSide) is holder:
                self.tab_bar.tabCloseRequested.emit(index)
                break

    def save_tab_state(self):
        key = self._active_tab_key
        state = self._tab_states.get(key)
        if state is None:
            return
        if self.current is not None:
            state["path"] = self.current
        state["history"] = list(self.history)
        state["history_index"] = self.history_index
        state["query"] = self.search.text()
        for index in range(self.tab_bar.count()):
            if self.tab_bar.tabData(index) == key:
                path = state["path"]
                self.tab_bar.setTabText(index, tab_title(path))
                self.tab_bar.setTabToolTip(index, path or "This PC")
                break

    def open_new_tab(self, path=None):
        if self.rename_busy:
            return
        self.save_tab_state()
        path = (self.current if self.current is not None else PC) if path is None or isinstance(path, bool) else path
        key = self._tab_next_key
        self._tab_next_key += 1
        self._tab_states[key] = dict(path=path, history=[path], history_index=0, query="")
        index = self.tab_bar.addTab(tab_title(path))
        self.tab_bar.setTabData(index, key)
        self._install_tab_close(index)
        self.tab_bar.setTabToolTip(index, path or "This PC")
        self.tab_bar.setCurrentIndex(index)
        return index

    def switch_tab(self, index):
        if index < 0:
            return
        key = self.tab_bar.tabData(index)
        if key == self._active_tab_key or key not in self._tab_states:
            return
        if self.rename_busy:
            # No navigation while filesystem rename is in progress.
            previous = next((i for i in range(self.tab_bar.count())
                             if self.tab_bar.tabData(i) == self._active_tab_key), -1)
            if previous >= 0:
                self.tab_bar.blockSignals(True)
                self.tab_bar.setCurrentIndex(previous)
                self.tab_bar.blockSignals(False)
            return
        self.save_tab_state()
        state = self._tab_states[key]
        target, query = state["path"], state["query"]
        self._active_tab_key = key
        self.history = list(state["history"])
        self.history_index = state["history_index"]
        self.navigate(target, record=False)
        if query:
            self.search.setText(query)
        self.save_tab_state()

    def close_tab(self, index=None):
        if self.rename_busy:
            return
        if index is None or isinstance(index, bool):
            index = self.tab_bar.currentIndex()
        if not 0 <= index < self.tab_bar.count():
            return
        if self.tab_bar.count() == 1:
            self.go_home()
            return
        key = self.tab_bar.tabData(index)
        if key == self._active_tab_key:
            self._active_tab_key = None  # Do not save into the tab being closed.
        self.tab_bar.removeTab(index)
        self._tab_states.pop(key, None)
        if self._active_tab_key is None:
            self.switch_tab(self.tab_bar.currentIndex())

    def open_modifier_folder(self, path, external):
        if external:
            if path:
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        else:
            self.open_new_tab(path)

    def next_tab(self):
        count = self.tab_bar.count()
        if count > 1:
            self.tab_bar.setCurrentIndex((self.tab_bar.currentIndex() + 1) % count)

    def previous_tab(self):
        count = self.tab_bar.count()
        if count > 1:
            self.tab_bar.setCurrentIndex((self.tab_bar.currentIndex() - 1) % count)
