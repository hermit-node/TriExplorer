"""TriExplorer application entry point.

Run this file directly or import Explorer from triexplorer.ui.explorer for embedding/tests.
"""
from triexplorer.ui.explorer import Explorer
import sys
from triexplorer.ui import app_icons
from PySide6.QtWidgets import QApplication
from triexplorer.core.appcore import APP
from triexplorer.ui import stylesheet

if __name__ == "__main__":
    app_icons.register_taskbar_identity()
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    app.setOrganizationName("KHzz")
    app.setWindowIcon(app_icons.app_icon())
    app.setStyle("Fusion")
    palette = stylesheet.import_palette()
    app.setPalette(palette)
    app.setStyleSheet(stylesheet.STYLE)
    window = Explorer()
    window.show()
    sys.exit(app.exec())