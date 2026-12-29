"""Saves a picture of the window without showing it: python3 tests/shot.py OUT.png [scene] [WxH]

LOOK="light blue" in the environment chooses the theme and accent.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
if "GPU" not in os.environ:
    os.environ["QT_QUICK_BACKEND"] = "software"
sys.path.insert(0, str(Path(__file__).parent.parent))

from PySide6.QtCore import QObject, QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from picostudio import app as application, device, macro  # noqa: E402
from picostudio.backend import Studio  # noqa: E402

out, scene = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "demo"
app = application.setup()
with tempfile.TemporaryDirectory() as temp:
    studio = Studio(temp, poll=False)
    if scene != "first":
        press = macro.new_step("keys")
        mouse = macro.new_step("mouse")
        demo = macro.new_macro("Open the homework page", steps=[
            {**press, "strokes": [[8, 0]]}, {"type": "wait", "ms": 500},
            {"type": "text", "text": "firefox\n"},
            {**mouse, "action": "move", "x": 7200, "y": 3100}, {**mouse, "repeat": 2},
            {**mouse, "action": "scroll"}, {**press, "strokes": [[5, 23], [2, 9], [1, 0]]}])
        if scene in ("loop", "empty-loop"):
            inside = [{**press, "strokes": [[0, 43], [0, 43]]}, {"type": "text", "text": "yes"}]
            demo["steps"] = [{"type": "loop", "repeat": 10}, *(inside if scene == "loop" else []),
                             {"type": "end"}, {**press, "strokes": [[1, 22]]}]
        studio._library.scripts = [macro.new_macro("Say hello"), demo, macro.new_macro("Volume up")]
        studio._state = "ready"
        studio._pico = device.Contents(demo, "current", "current", True, scene == "skip")
        studio._open(1, {"mouse": 3, "text": 2, "danish": 2, "loop": 3}.get(scene, 0))
    for word in os.environ.get("LOOK", "").split():
        if word in ("light", "dark"):
            studio.light = word == "light"
        else:
            studio.accent = word
    engine = application.create(studio)
    win = engine.rootObjects()[0]
    if scene == "danish":
        studio.setLayout("dk")
    if scene == "preview":
        studio.startPreview()
    if len(sys.argv) > 3:
        win.setWidth(int(sys.argv[3].split("x")[0]))
        win.setHeight(int(sys.argv[3].split("x")[1]))
    if scene == "mouse":
        QTimer.singleShot(100, lambda: win.showSelected(False))
    if scene == "more":
        win.findChild(QObject, "moreKeys").click()
    if scene == "layouts":
        QTimer.singleShot(100, lambda: QTest.mouseClick(
            win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(1240, 264)))
    if scene == "menu":
        QTimer.singleShot(100, lambda: win.findChild(QObject, "scriptPopup").setProperty("visible", True))
    if scene == "look":
        win.findChild(QObject, "lookPopup").open()
    if scene in ("record", "recorded"):
        studio.startRecording()
        now = [0]
        studio.recording.now = lambda: now[0]
        for wait, key in ((0, 9), (90, 12), (90, 21), (90, 8), (80, 40), (1400, 23), (90, 11), (90, 40)):
            now[0] += wait
            studio.recordClick("key", key)
        studio.recordClick("mod", 1)
        if scene == "recorded":
            studio.stopRecording()
    if scene == "test":
        studio.testStarted.emit()
    if scene == "toast":
        studio.removeStep(1)

    def grab():
        print(out, win.grabWindow().save(out))
        app.quit()
    QTimer.singleShot(850 if scene == "preview" else 700, grab)
    app.exec()
    del engine
