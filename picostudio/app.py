"""Starts the Pico Studio window."""
import signal
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QTimer, QUrl
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication

from .backend import Studio
from .icons import IconProvider

HERE = Path(__file__).parent


def pick_font(*names, fallback):
    available = set(QFontDatabase.families())
    return next((n for n in names if n in available), fallback)


def create(studio):
    """Load the window. The engine must outlive it."""
    engine = QQmlApplicationEngine()
    engine.addImageProvider("icon", IconProvider())
    mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
    engine.setInitialProperties({
        "studio": studio,
        "monoFont": pick_font("JetBrains Mono", "Adwaita Mono", "Cascadia Mono", "Consolas",
                              fallback=mono)})
    engine.load(QUrl.fromLocalFile(str(HERE / "qml" / "Main.qml")))
    return engine


def setup():
    QQuickStyle.setStyle("Basic")
    app = QApplication(sys.argv)     # rather than QGuiApplication, to get the desktop's file dialogs
    app.setApplicationName("pico-studio")
    app.setApplicationDisplayName("Pico Studio")
    app.setDesktopFileName("pico-studio")
    app.setWindowIcon(QIcon(str(HERE / "icon.svg")))
    font = QFont(pick_font("Inter", "Adwaita Sans", "Segoe UI", "Noto Sans", fallback=app.font().family()))
    font.setPixelSize(14)
    app.setFont(font)
    return app


def main():
    app = setup()
    data = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    studio = Studio(data)
    app.aboutToQuit.connect(studio.shutdown)
    engine = create(studio)
    if not engine.rootObjects():
        return 1
    # Let Ctrl+C in the terminal close the app; Python only sees it between Qt events.
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    tick = QTimer(interval=300)
    tick.timeout.connect(lambda: None)
    tick.start()
    status = app.exec()
    del engine  # before studio, which its bindings use
    return status
