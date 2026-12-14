"""Mouse navigation, folder tabs and relative filtered-path interactions."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
from contextlib import ExitStack
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QEvent, QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTabBar, QToolButton

from triexplorer.ui.explorer import Explorer
from triexplorer.ui.panels import PATH_ROLE, relative_display_path
from tests.test_explorer import wait_for

app = QApplication.instance() or QApplication([])


class NavigationTabsTests(unittest.TestCase):
    def create_window(self, base, temp):
        settings = QSettings(str(temp / "settings.ini"), QSettings.IniFormat)
        settings.setValue("location", str(base))
        settings.setValue("cache/sqlite_path", str(temp / "sizes.sqlite3"))
        settings.setValue("watcher/enabled", False)
        window = Explorer(settings)
        window.show()
        wait_for(lambda: window.current == str(base) and not window.workers)
        return window

    @staticmethod
    def close_window(window):
        window.close()
        window.pool.waitForDone(5000)
        app.processEvents()

    def test_tab_close_button_inset_and_reordered_tabs(self):
        with tempfile.TemporaryDirectory() as tempdir, ExitStack() as cleanup:
            base = Path(tempdir) / "root"
            base.mkdir()
            window = self.create_window(base, Path(tempdir))
            cleanup.callback(self.close_window, window)
            bar = window.tab_bar
            for name in ("Alpha", "Beta", "Gamma"):
                window.open_new_tab(str(base / name))
            app.processEvents()
            self.assertEqual(bar.count(), 4)
            # Inset must be physical, rather than relying on a platform-
            # dependent native close glyph stylesheet.
            for index in range(bar.count()):
                holder = bar.tabButton(index, QTabBar.RightSide)
                self.assertIsNotNone(holder)
                close = holder.findChild(QToolButton, "folderTabClose")
                self.assertIsNotNone(close)
                self.assertEqual(close.text(), "\u00d7")
                rightmost = close.mapTo(bar, QPoint(close.width()-1, close.height()//2)).x()
                right_margin = bar.tabRect(index).right() - rightmost
                self.assertGreaterEqual(right_margin, 14)
                self.assertEqual(close.toolTip(), "Close tab (Ctrl+W)")
            # Mouse-dragging tabs reorders them; the X must close whichever
            # tab it belongs to rather than a stale captured array index.
            bar.moveTab(3, 1)
            app.processEvents()
            self.assertEqual(bar.tabText(1), "Gamma")
            close = bar.tabButton(1, QTabBar.RightSide).findChild(QToolButton, "folderTabClose")
            QTest.mouseClick(close, Qt.LeftButton)
            app.processEvents()
            self.assertEqual(bar.count(), 3)
            self.assertNotIn("Gamma", [bar.tabText(i) for i in range(bar.count())])
            self.assertIn("Beta", [bar.tabText(i) for i in range(bar.count())])

    def test_relative_path_column_context_copy(self):
        with tempfile.TemporaryDirectory() as tempdir, ExitStack() as cleanup:
            base = Path(tempdir) / "search-root"
            base.mkdir()
            path = base / "really-long-file-name-1234567890.txt"
            path.write_text("contents")
            window = self.create_window(base, Path(tempdir))
            cleanup.callback(self.close_window, window)
            view = window.views[0]
            proxy = view.model()
            self.assertTrue(view.isColumnHidden(5))
            window.search.setText("really-long")
            app.processEvents()
            self.assertFalse(view.isColumnHidden(5))
            index = proxy.index(0, 5)
            self.assertTrue(index.isValid())
            self.assertEqual(index.data(), path.name)
            self.assertEqual(index.data(PATH_ROLE), str(path))
            self.assertEqual(index.data(Qt.ToolTipRole), str(path))
            self.assertEqual(window.model.headers[5], "Path")
            self.assertEqual(relative_display_path(str(base / "nested" / "item.txt"), str(base)),
                             os.path.join("nested", "item.txt"))
            self.assertEqual(relative_display_path(str(base.parent / "other.txt"), str(base)),
                             str(base.parent / "other.txt"))
            menu = window.build_context_menu(view, view.visualRect(index).center())
            captured = {action.text(): action for action in menu.actions() if action.text()}
            for text, expected in (("Copy full path", str(path)),
                                   ("Copy folder path", str(base)),
                                   ("Copy relative path", path.name),
                                   ("Copy path", str(path))):
                self.assertIn(text, captured)
                captured[text].trigger()
                self.assertEqual(QApplication.clipboard().text(), expected)
            window.search.clear()
            self.assertTrue(view.isColumnHidden(5))

    def test_mouse_back_forward_from_children(self):
        with tempfile.TemporaryDirectory() as tempdir, ExitStack() as cleanup:
            base = Path(tempdir) / "root"
            child = base / "child"
            child.mkdir(parents=True)
            window = self.create_window(base, Path(tempdir))
            cleanup.callback(self.close_window, window)
            window.navigate(str(child))
            self.assertEqual(window.history_index, 1)
            def click(target, button):
                event = QMouseEvent(QEvent.MouseButtonPress, QPointF(5, 5),
                                    button, button, Qt.NoModifier)
                QApplication.sendEvent(target, event)
                self.assertTrue(event.isAccepted())
                release = QMouseEvent(QEvent.MouseButtonRelease, QPointF(5, 5),
                                      button, Qt.NoButton, Qt.NoModifier)
                QApplication.sendEvent(target, release)
            click(window.views[0].viewport(), Qt.BackButton)
            self.assertEqual(window.current, str(base))
            click(window.tree.viewport(), Qt.ForwardButton)
            self.assertEqual(window.current, str(child))
            self.assertEqual(window.history_index, 1)
            self.assertEqual(window.tab_bar.count(), 1)

    def test_quick_access_and_tree_modifier_double_click(self):
        with tempfile.TemporaryDirectory() as tempdir, ExitStack() as cleanup:
            base = Path(tempdir) / "root"
            folder = base / "Folder"
            folder.mkdir(parents=True)
            window = self.create_window(base, Path(tempdir))
            cleanup.callback(self.close_window, window)
            window.add_pin(str(folder))
            quick = window.quick
            item = next(quick.topLevelItem(i) for i in range(quick.topLevelItemCount())
                        if quick.topLevelItem(i).data(0, PATH_ROLE) == str(folder))
            quick.scrollToItem(item)
            app.processEvents()
            point = quick.visualItemRect(item).center()
            QTest.mouseDClick(quick.viewport(), Qt.LeftButton, Qt.ShiftModifier, point)
            self.assertEqual(window.tab_bar.count(), 2)
            self.assertEqual(window.current, str(folder))
            window.tab_bar.setCurrentIndex(0)
            self.assertEqual(window.current, str(base))
            with patch("triexplorer.controllers.tabs.QDesktopServices.openUrl",
                       return_value=True) as external:
                QTest.mouseDClick(quick.viewport(), Qt.LeftButton, Qt.AltModifier, point)
                self.assertEqual(external.call_count, 1)
                self.assertEqual(Path(external.call_args.args[0].toLocalFile()), folder)
            self.assertEqual(window.tab_bar.count(), 2)
            self.assertEqual(window.current, str(base))

            tree = window.tree
            tree.scrollToItem(window.pc_item)
            app.processEvents()
            QTest.mouseDClick(tree.viewport(), Qt.LeftButton, Qt.ShiftModifier,
                             tree.visualItemRect(window.pc_item).center())
            self.assertEqual(window.tab_bar.count(), 3)
            self.assertEqual(window.current, "")
            self.assertEqual(window.tab_bar.tabText(window.tab_bar.currentIndex()), "This PC")

    def test_shift_new_tab_alt_external_and_per_tab_history(self):
        with tempfile.TemporaryDirectory() as tempdir, ExitStack() as cleanup:
            base = Path(tempdir) / "root"
            folder = base / "Alpha"
            nested = folder / "nested"
            other = base / "Beta"
            nested.mkdir(parents=True)
            other.mkdir()
            window = self.create_window(base, Path(tempdir))
            cleanup.callback(self.close_window, window)
            view = window.views[0]
            window.search.setText("alpha")
            app.processEvents()
            self.assertEqual(view.model().rowCount(), 1)
            index = view.model().index(0, 0)
            view.setFocus()
            QTest.mouseDClick(view.viewport(), Qt.LeftButton, Qt.ShiftModifier,
                             view.visualRect(index).center())
            app.processEvents()
            self.assertEqual(window.tab_bar.count(), 2)
            self.assertEqual(window.current, str(folder))
            self.assertEqual(window.history, [str(folder)])
            self.assertEqual(window.search.text(), "")
            self.assertEqual(window.tab_bar.tabText(window.tab_bar.currentIndex()), "Alpha")
            wait_for(lambda: view.model().rowCount() == 1)
            external_index = view.model().index(0, 0)
            with patch("triexplorer.controllers.file_actions.QDesktopServices.openUrl",
                       return_value=True) as open_external:
                QTest.mouseDClick(view.viewport(), Qt.LeftButton, Qt.AltModifier,
                                 view.visualRect(external_index).center())
                app.processEvents()
                self.assertEqual(open_external.call_count, 1)
                self.assertEqual(Path(open_external.call_args.args[0].toLocalFile()), nested)
            self.assertEqual(window.tab_bar.count(), 2)
            self.assertEqual(window.current, str(folder))
            window.navigate(str(nested))
            self.assertEqual(window.history, [str(folder), str(nested)])
            window.tab_bar.setCurrentIndex(0)
            self.assertEqual(window.current, str(base))
            self.assertEqual(window.search.text(), "alpha")
            self.assertEqual(window.history, [str(base)])
            window.tab_bar.setCurrentIndex(1)
            self.assertEqual(window.current, str(nested))
            self.assertEqual(window.history_index, 1)
            window.back()
            self.assertEqual(window.current, str(folder))
            window.forward()
            self.assertEqual(window.current, str(nested))
            window.close_tab(1)
            self.assertEqual(window.tab_bar.count(), 1)
            self.assertEqual(window.current, str(base))
            self.assertEqual(window.search.text(), "alpha")
            # Opening a new tab without a path duplicates the current directory.
            window.open_new_tab()
            self.assertEqual(window.tab_bar.count(), 2)
            self.assertEqual(window.current, str(base))
            window.previous_tab()
            self.assertEqual(window.search.text(), "alpha")
            window.next_tab()
            self.assertEqual(window.search.text(), "")


if __name__ == "__main__":
    unittest.main()
