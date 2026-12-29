"""Connects the interface (QML) to the script being edited and to the Pico."""
import copy
from pathlib import Path

from PySide6.QtCore import (Property, QAbstractListModel, QByteArray, QModelIndex, QObject,
                            QRunnable, QStandardPaths, Qt, QThreadPool, QTimer, QUrl, Signal, Slot)
from PySide6.QtGui import QGuiApplication

from . import device, keys, library, macro
from .library import Library
from .preview import Preview
from .recording import Recording
from .settings import Settings


class StepsModel(QAbstractListModel):
    """The list of steps, as rows for QML."""

    ROLES = ("kind", "text", "hold", "repeat", "ms", "caps", "together", "canBeTogether",
             "mouse", "problem", "number", "inLoop")
    PLACE_ROLES = ("problem", "number", "inLoop")   # these depend on the steps around it

    def __init__(self, script, parent=None):
        super().__init__(parent)
        self.script = script

    @property
    def steps(self):
        return self.script["steps"]

    def roleNames(self):
        return {Qt.ItemDataRole.UserRole + i: QByteArray(n.encode())
                for i, n in enumerate(self.ROLES)}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.steps)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        name = role - Qt.ItemDataRole.UserRole
        if not index.isValid() or not 0 <= name < len(self.ROLES):
            return None
        row, name = index.row(), self.ROLES[name]
        step = self.steps[row]
        if name == "kind":
            return step["type"]
        if name == "caps":
            return macro.caps(step, self.script["layout"]) if step["type"] == "keys" else []
        if name == "canBeTogether":
            return step["type"] == "keys" and macro.can_be_together(step)
        if name == "problem":
            return macro.step_problem(self.script, row)
        if name == "number":
            return macro.number(self.steps, row)
        if name == "inLoop":
            return step["type"] not in ("loop", "end") and macro.loop_of(self.steps, row) is not None
        if name == "mouse":
            return step if step["type"] == "mouse" else {}
        return step.get(name, {"text": "", "together": False}.get(name, 0))

    def reset(self, script):
        self.beginResetModel()
        self.script = script
        self.endResetModel()

    def insert(self, row, step):
        self.beginInsertRows(QModelIndex(), row, row)
        self.steps.insert(row, step)
        self.endInsertRows()
        self._places_changed()

    def remove(self, row):
        self.beginRemoveRows(QModelIndex(), row, row)
        del self.steps[row]
        self.endRemoveRows()
        self._places_changed()

    def move(self, first, last, before):
        """Put rows first to last in front of the row that's now at before."""
        self.beginMoveRows(QModelIndex(), first, last, QModelIndex(), before)
        moved = self.steps[first:last + 1]
        self.steps[before:before] = moved
        gone = first + (len(moved) if before < first else 0)
        del self.steps[gone:gone + len(moved)]
        self.endMoveRows()
        self._places_changed()

    def _places_changed(self):
        if self.steps:
            self.dataChanged.emit(self.index(0), self.index(len(self.steps) - 1), [
                Qt.ItemDataRole.UserRole + self.ROLES.index(name) for name in self.PLACE_ROLES])

    def touch(self, row):
        self.dataChanged.emit(self.index(row), self.index(row))

    def touch_all(self):
        if self.steps:
            self.dataChanged.emit(self.index(0), self.index(len(self.steps) - 1))


class _Job(QRunnable):
    def __init__(self, work, done):
        super().__init__()
        self.work, self.done = work, done

    def run(self):
        try:
            result, error = self.work(), ""
        except device.DeviceError as e:
            result, error = None, str(e)
        except Exception as e:  # a bug, but the person still needs to hear about it
            result, error = None, f"Something unexpected went wrong: {e!r}"
        self.done.emit(result, error)


def _setting(name, kind, notify):
    """A QML property for one of the script's settings."""
    def read(studio):
        return studio._macro[name]

    def change(studio, value):
        if name in macro.SETTINGS:
            _, low, high = macro.SETTINGS[name]
            value = max(low, min(high, value))
        if studio._macro[name] != value:
            studio._macro[name] = value
            studio._edited()
    return Property(kind, read, change, notify=notify)


class Studio(QObject):
    macroChanged = Signal()       # anything in the script
    selectionChanged = Signal()   # which step is selected, or the keys in it
    deviceChanged = Signal()      # connection, busy, or what's on the Pico
    canUndoChanged = Signal()
    scriptsChanged = Signal()     # the list of scripts
    layoutChanged = Signal()
    heldChanged = Signal()        # keys physically held down while recording
    lookChanged = Signal()
    toast = Signal(str, bool)     # message, is it an error
    confirmReplace = Signal(bool)  # is it for a test
    testStarted = Signal()
    _inspected = Signal(object, str)
    _saved = Signal(object, str)
    _skip_set = Signal(object, str)

    def __init__(self, data_dir, poll=True, parent=None):
        super().__init__(parent)
        self._data_dir = Path(data_dir)
        self._library = Library(data_dir)
        self._settings = Settings(data_dir)
        self._macro = self._library.scripts[self._library.current]
        self._model = StepsModel(self._macro, self)
        self._selected = 0 if self._macro["steps"] else -1
        self._undo = None               # a function that takes back the last removal
        self._preview = Preview(self)
        self._recording = Recording(self)
        self._held = []                 # (kind, code) of real keys being held
        self._lone_mods = False         # only modifiers pressed so far

        self._state, self._device = "none", ""
        self._busy = ""
        self._pico = device.Contents()  # what was last seen on the Pico
        self._shown_scripts = self._list_scripts()

        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._inspected.connect(self._on_inspected)
        self._saved.connect(self._on_saved)
        self._skip_set.connect(self._on_skip_set)
        self.macroChanged.connect(self.deviceChanged)  # "up to date" depends on both
        self.macroChanged.connect(self._preview.close)
        self.deviceChanged.connect(self._refresh_scripts)

        self._save_timer = QTimer(self, singleShot=True, interval=600)
        self._save_timer.timeout.connect(self.saveLibrary)
        self._poll_timer = QTimer(self, interval=1000)
        self._poll_timer.timeout.connect(self.poll)
        if poll:
            self._poll_timer.start()
            QTimer.singleShot(0, self.poll)

    # ---- the scripts kept on this computer

    @Slot()
    def saveLibrary(self):
        self._save_timer.stop()
        if self._library.fresh:
            return
        try:
            self._library.save()
        except OSError as e:
            self.toast.emit(f"Couldn't save your scripts on this computer: {e.strerror}", True)

    def _list_scripts(self):
        return [{"name": s["name"], "onPico": macro.same(s, self._pico.macro)}
                for s in self._library.scripts]

    def _refresh_scripts(self):
        now = self._list_scripts()
        if now != self._shown_scripts:
            self._shown_scripts = now
            self.scriptsChanged.emit()

    def _open(self, index, selected=0):
        """Show a script for editing."""
        self._library.current = index
        self._macro = self._library.scripts[index]
        self._selected = min(selected, len(self._macro["steps"]) - 1)
        self._model.reset(self._macro)
        self.layoutChanged.emit()
        self._library_changed()

    def _library_changed(self):
        self._save_timer.start()
        self.macroChanged.emit()
        self.selectionChanged.emit()
        self._refresh_scripts()
        self.scriptsChanged.emit()

    def _add_script(self, script, index=None):
        self._library.fresh = False
        self._set_undo(None)
        index = len(self._library.scripts) if index is None else index
        self._library.scripts.insert(index, script)
        self._open(index)

    def _has_script(self, index):
        return 0 <= index < len(self._library.scripts)

    @Slot(int)
    def openScript(self, index):
        if self._has_script(index) and index != self._library.current:
            self._set_undo(None)
            self._open(index)

    @Slot()
    def newScript(self):
        self._add_script(macro.new_macro(self._library.free_name("New script"),
                                         self._macro["layout"], [macro.new_step("text")]))

    @Slot(int)
    def duplicateScript(self, index):
        if self._has_script(index):
            twin = copy.deepcopy(self._library.scripts[index])
            twin["name"] = self._library.free_name(twin["name"])
            self._add_script(twin, index + 1)

    @Slot(int, str)
    def renameScript(self, index, name):
        name = " ".join(name.split())[:macro.MAX_NAME]
        if self._has_script(index) and name and name != self._library.scripts[index]["name"]:
            self._library.fresh = False
            self._library.scripts[index]["name"] = ""   # so its own name isn't taken
            self._library.scripts[index]["name"] = self._library.free_name(name)
            self._save_timer.start()
            self._refresh_scripts()

    @Slot(int)
    def deleteScript(self, index):
        if not self._has_script(index):
            return
        self._library.fresh = False
        before, current = list(self._library.scripts), self._library.current
        removed = self._library.scripts.pop(index)
        if not self._library.scripts:
            self._library.scripts.append(macro.new_macro("New script", removed["layout"],
                                                         [macro.new_step("text")]))
        self._open(min(current - (index < current), len(self._library.scripts) - 1))

        def put_back():
            self._library.scripts[:] = before
            self._open(index)
        self._set_undo(put_back)
        self.toast.emit(f"Deleted “{removed['name']}”", False)

    # ---- script files

    @Slot(int, result=QUrl)
    def exportPlace(self, index):
        """Where to suggest saving a script."""
        place = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        return QUrl.fromLocalFile(
            str(Path(place) / library.file_name(self._library.scripts[index]["name"])))

    @Slot(int, QUrl)
    def exportScript(self, index, url):
        if not self._has_script(index):
            return
        if not url.isLocalFile():
            self.toast.emit("Choose a folder on this computer.", True)
            return
        path = Path(url.toLocalFile())
        try:
            library.export_file(path, self._library.scripts[index])
        except OSError as e:
            self.toast.emit(f"Couldn't save “{path.name}”: {e.strerror}", True)
        else:
            self.toast.emit(f"Exported to {path}", False)

    @Slot("QVariantList")
    def importScripts(self, urls):
        """Add the scripts in these files to the ones on this computer."""
        added, trouble = [], ""
        for url in urls:
            path = Path(url.toLocalFile())
            try:
                script = library.import_file(path)
            except macro.MacroError:
                trouble = f"“{path.name}” isn't a Pico Studio script."
            except OSError as e:
                trouble = f"Couldn't open “{path.name}”: {e.strerror}"
            else:
                script["name"] = self._library.free_name(script["name"])
                self._add_script(script)
                added.append(script["name"])
        names = f"“{added[0]}”" if len(added) == 1 else f"{len(added)} scripts"
        if trouble:
            self.toast.emit(trouble + (f" Added {names}." if added else ""), True)
        elif added:
            self.toast.emit(f"Added {names}. If someone else made {'it' if len(added) == 1 else 'them'}, "
                            "look through the steps before you save to your Pico.", False)

    @Property("QVariantList", notify=scriptsChanged)
    def scripts(self):
        return self._shown_scripts

    @Property(int, notify=scriptsChanged)
    def currentScript(self):
        return self._library.current

    @Property(str, notify=scriptsChanged)
    def scriptName(self):
        return self._macro["name"]

    @Slot()
    def shutdown(self):
        self._poll_timer.stop()
        if self._save_timer.isActive():
            self.saveLibrary()
        self._pool.waitForDone()

    # ---- editing

    def _edited(self, row=None, undo=None):
        self._library.fresh = False
        self._set_undo(undo)
        if row is not None:
            self._model.touch(row)
        self._save_timer.start()
        self.macroChanged.emit()
        self.selectionChanged.emit()

    def _set_undo(self, value):
        changed = (self._undo is None) != (value is None)
        self._undo = value
        if changed:
            self.canUndoChanged.emit()

    def _step(self, row, kind=None):
        if 0 <= row < len(self._macro["steps"]):
            step = self._macro["steps"][row]
            if kind in (None, step["type"]):
                return step
        return None

    @Slot(int)
    def select(self, row):
        if row != self._selected and self._step(row):
            self._selected = row
            self.selectionChanged.emit()

    @Slot(str)
    def addStep(self, kind):
        """Add a step after the selected one and select it."""
        if not self._room_for(1):
            return
        row = self._selected + 1
        self._model.insert(row, macro.new_step(kind))
        self._selected = row
        self._edited()

    def _room_for(self, count):
        if len(self._macro["steps"]) + count <= macro.MAX_STEPS:
            return True
        self.toast.emit(f"A script can have up to {macro.MAX_STEPS} steps.", True)
        return False

    @Slot()
    def addLoop(self):
        """Repeat the selected step. Next to a loop, start an empty one, as they can't be nested."""
        if not self._room_for(2):
            return
        row, inside = self._selected, 1
        around = macro.loop_of(self._macro["steps"], row) if row >= 0 else None
        if around or row < 0:
            row, inside = around[1] + 1 if around else 0, 0
        self._model.insert(row, macro.new_step("loop"))
        self._model.insert(row + 1 + inside, macro.new_step("end"))
        self._selected = row
        self._edited()

    @Slot(int)
    def duplicateStep(self, row):
        if self._step(row) is None:
            return
        first, last = macro.moves_with(self._macro["steps"], row)
        if not self._room_for(last - first + 1):
            return
        for i, step in enumerate(copy.deepcopy(self._macro["steps"][first:last + 1])):
            self._model.insert(last + 1 + i, step)
        self._selected = last + 1
        self._edited()

    @Slot(int)
    def removeStep(self, row):
        step, selected = self._step(row), self._selected
        if step is None or step["type"] == "end":
            return
        gone = [(row, step)]
        if step["type"] == "loop":      # only the loop goes, not the steps in it
            last = macro.loop_of(self._macro["steps"], row)[1]
            gone.append((last, self._macro["steps"][last]))
        for i, _ in reversed(gone):
            self._model.remove(i)
        self._selected -= sum(i < selected for i, _ in gone)
        self._selected = min(self._selected, len(self._macro["steps"]) - 1)

        def put_back():
            for i, step in gone:
                self._model.insert(i, step)
            self._selected = selected
            self._edited()
        self._edited(undo=put_back)
        self.toast.emit("Step deleted" if len(gone) == 1 else
                        "Repeat deleted. The steps that were in it are still here.", False)

    @Slot(int, result="QVariantList")
    def movesWith(self, row):
        """The first and last row that move when this step does."""
        return list(macro.moves_with(self._macro["steps"], row)) if self._step(row) else []

    @Slot(int, int, result="QVariantList")
    def passes(self, row, by):
        """The first and last row a step goes past when it moves up (-1) or down (1), if it can."""
        return list(macro.passes(self._macro["steps"], row, by) or ()) if self._step(row) else []

    @Slot(int, int)
    def moveStep(self, row, by):
        other = self.passes(row, by)
        if not other:
            return
        chosen = self._macro["steps"][self._selected]
        self._model.move(*self.movesWith(row), other[0] if by < 0 else other[1] + 1)
        self._selected = next(i for i, s in enumerate(self._macro["steps"]) if s is chosen)
        self._edited()

    @Slot(int, str)
    def setText(self, row, text):
        step, text = self._step(row, "text"), macro.clean_text(text)
        if step is not None and step["text"] != text:
            step["text"] = text
            self._edited(row)

    @Slot(int, str, int)
    def setNumber(self, row, name, value):
        step = self._step(row)
        if step is None or name not in step or name not in macro.STEP_NUMBERS:
            return
        _, low, high = macro.STEP_NUMBERS[name]
        value = max(low, min(high, value))
        if step[name] != value:
            step[name] = value
            self._edited(row)

    @Slot(int, str, "QVariant")
    def setMouse(self, row, name, value):
        """Change what a mouse step does: its action, button, or scroll direction."""
        step = self._step(row, "mouse")
        allowed = {"action": ("move", "click", "scroll"), "button": macro.BUTTONS,
                   "up": (True, False)}
        if step is not None and value in allowed.get(name, ()) and step[name] != value:
            step[name] = value
            self._edited(row)

    @Slot(int, float, float)
    def setPlace(self, row, x, y):
        """Where a mouse step goes, as fractions of the whole desktop."""
        step = self._step(row, "mouse")
        if step is not None:
            place = {"x": round(max(0, min(1, x)) * 10_000), "y": round(max(0, min(1, y)) * 10_000)}
            if place.items() - step.items():
                step.update(place)
                self._edited(row)

    @Slot(int, QObject, float, float)
    def setPlaceInWindow(self, row, window, x, y):
        """Like setPlace, for a point in a window that fills one of the screens."""
        screen, desktop = window.screen().geometry(), window.screen().virtualGeometry()
        self.setPlace(row, (screen.x() - desktop.x() + x) / desktop.width(),
                      (screen.y() - desktop.y() + y) / desktop.height())

    @Property("QVariantList", constant=True)
    def screens(self):
        """Each screen's outline as fractions of the whole desktop, which comes first in pixels."""
        whole = QGuiApplication.primaryScreen().virtualGeometry()
        return [{"x": 0, "y": 0, "w": whole.width(), "h": whole.height()}] + [
            {"x": (g.x() - whole.x()) / whole.width(), "y": (g.y() - whole.y()) / whole.height(),
             "w": g.width() / whole.width(), "h": g.height() / whole.height()}
            for g in (s.geometry() for s in QGuiApplication.screens())]

    @Slot(str, int)
    def addKey(self, kind, code, held=0):
        """Add a key to the end of the selected key-press step.

        A modifier on its own waits for the next key, so Ctrl then C gives Ctrl+C.
        """
        step = self._step(self._selected, "keys")
        if step is None:
            return
        strokes = step["strokes"]
        waiting = strokes[-1] if strokes and strokes[-1][1] == 0 else None
        if kind == "mod":
            held |= code
            value = 0
            if waiting and waiting[0] & held:
                waiting = None  # the same modifier again: a second press of it
        else:
            value = code + (macro.MEDIA if kind == "media" else 0)
        if waiting:
            waiting[0] |= held
            waiting[1] = value
        elif len(strokes) >= macro.MAX_STROKES:
            self.toast.emit(f"A Press step can have up to {macro.MAX_STROKES} keys.", True)
            return
        else:
            strokes.append([held, value])
        self._strokes_changed(self._selected, step)

    def _strokes_changed(self, row, step):
        if step["together"] and not macro.can_be_together(step):
            step["together"] = False
            if len(step["strokes"]) > 1:
                self.toast.emit("These keys can't all be held at once, so they're pressed in order.",
                                False)
        self._edited(row)

    @Slot(int, int, int)
    def removeKey(self, row, index, bit):
        """Take out one keycap: a modifier (bit) or a stroke's main key (bit 0)."""
        step = self._step(row, "keys")
        if step is None or not 0 <= index < len(step["strokes"]):
            return
        stroke = step["strokes"][index]
        if bit:
            stroke[0] &= ~bit
        elif macro.shown_as_character(stroke, self._macro["layout"]):
            stroke[:] = [0, 0]
        else:
            stroke[1] = 0
        if stroke == [0, 0]:
            del step["strokes"][index]
        self._strokes_changed(row, step)

    @Slot(int, bool)
    def setTogether(self, row, value):
        step = self._step(row, "keys")
        if step and step["together"] != value and (not value or macro.can_be_together(step)):
            step["together"] = value
            self._edited(row)

    # ---- recording real key presses into a key-press step

    def _held_mods(self):
        return sum(code for kind, code in self._held if kind == "mod")

    @staticmethod
    def _as_typed(layout, key, held, text, qt_key):
        """The key and modifiers that give, in the script's layout, what was typed here.

        The two layouts can differ: on a US keyboard, the key for z is y on a German one.
        """
        lang, (kind, code) = keys.layout(layout), key
        if kind != "key" or code not in lang.legends:
            return key, held
        if held & ~(macro.SHIFTS | keys.ALTGR):     # a shortcut: only the key matters
            char = chr(qt_key).lower() if 0x21 <= qt_key < 0x7F else ""
            there = lang.chars.get(char, ())
            if len(there) == 1 and there[0][0] == 0 and lang.legend(code) != char:
                return ("key", there[0][1]), held
            return key, held
        there = lang.chars.get(text, ())
        if len(there) == 1 and lang.legend(code, held).casefold() != text.casefold():
            return ("key", there[0][1]), there[0][0]
        return key, held

    @Slot(int, result=bool)
    @Slot(int, str, int, result=bool)
    def keyPressed(self, scan, text="", qt_key=0):
        """A real key went down. False if it should do what it normally does."""
        key, recording = keys.real_key(scan), self._recording.open
        step = self._step(self._selected, "keys")
        if key is None or not (recording or step):
            return False
        if key == ("mod", keys.ALTGR) and device.WINDOWS and ("mod", 0x01) in self._held:
            self._held.remove(("mod", 0x01))    # Windows presses Ctrl too when it's AltGr
        held = self._held_mods()
        if not recording and key == ("key", 0x2B) and not held & ~macro.SHIFTS:
            self._lone_mods = False
            return False  # Tab moves to the next control
        if key not in self._held:
            self._held.append(key)
            self.heldChanged.emit()
        self._lone_mods = key[0] == "mod"
        if recording:
            if key[0] != "mod":
                self._recording.press(*self._as_typed(self._recording.layout, key, held, text, qt_key),
                                      text, real=key)
        elif key == ("key", 0x2A) and not held:
            if step["strokes"]:
                step["strokes"].pop()
                self._strokes_changed(self._selected, step)
        elif key[0] != "mod":
            key, held = self._as_typed(self._macro["layout"], key, held, text, qt_key)
            self.addKey(*key, held)
        return True

    @Slot(int)
    def keyReleased(self, scan):
        key = keys.real_key(scan)
        if key not in self._held:
            return
        if key[0] == "mod" and self._lone_mods:
            self._lone_mods = False
            if self._recording.open:
                self._recording.tap(self._held_mods())
            else:
                self.addKey("mod", 0, self._held_mods())
        self._recording.release(key)
        self._held.remove(key)
        self.heldChanged.emit()

    @Slot()
    def releaseKeys(self):
        """Forget what's held: key releases may go to another window from here on."""
        self._lone_mods = False
        self._recording.release_all()
        if self._held:
            self._held = []
            self.heldChanged.emit()

    @Property("QVariantList", notify=heldChanged)
    def heldKeys(self):
        return [f"{kind}{code}" for kind, code in self._held]

    # ---- recording new steps

    @Property(QObject, constant=True)
    def recording(self):
        return self._recording

    @Slot()
    def startRecording(self):
        if self._room_for(1):
            self._preview.close()
            self.releaseKeys()
            self._recording.start(self._macro["layout"])

    @Slot(str, int)
    def recordClick(self, kind, code):
        """A key on the on-screen keyboard was clicked while recording."""
        self._lone_mods = False
        self._recording.click(kind, code, self._held_mods())

    @Slot()
    def stopRecording(self):
        """Add what was recorded after the selected step, or in place of it if it's empty."""
        made = macro.new_macro(layout=self._recording.layout, steps=self._recording.finish())
        self.releaseKeys()
        if not made["steps"]:
            self.toast.emit("Nothing was recorded.", False)
            return
        if made["layout"] != self._macro["layout"]:     # it was changed in the meantime
            macro.relayout(made, self._macro["layout"])
        steps, before, selected = self._macro["steps"], list(self._macro["steps"]), self._selected
        row, now = selected + 1, self._step(selected)
        if now and not now.get("text", now.get("strokes", True)):
            row = selected
            self._model.remove(row)
        added = made["steps"][:macro.MAX_STEPS - len(steps)]
        for i, step in enumerate(added):
            self._model.insert(row + i, step)
        self._selected = row + len(added) - 1

        def put_back():
            steps[:] = before
            self._selected = selected
            self._model.reset(self._macro)
            self._edited()
        self._edited(undo=put_back)
        if len(added) < len(made["steps"]):
            self.toast.emit(f"A script can have up to {macro.MAX_STEPS} steps, so only the first "
                            f"{len(added)} that were recorded fit.", True)
        else:
            self.toast.emit(f"Recorded {len(added)} step{'s' * (len(added) > 1)}", False)

    @Slot()
    def undo(self):
        if self._undo is not None:
            put_back = self._undo
            self._set_undo(None)
            put_back()

    enabled = _setting("enabled", bool, macroChanged)
    startDelay = _setting("start_delay", int, macroChanged)
    keyDelay = _setting("key_delay", int, macroChanged)
    repeat = _setting("repeat", int, macroChanged)

    @Property(str, notify=layoutChanged)
    def layout(self):
        return self._macro["layout"]

    @Slot(str)
    def setLayout(self, ident):
        if ident != self._macro["layout"] and ident in dict(keys.layout_names()):
            macro.relayout(self._macro, ident)
            self.layoutChanged.emit()
            self._model.touch_all()
            self._edited()

    @Property("QVariantList", constant=True)
    def layouts(self):
        return [{"id": ident, "name": name} for ident, name in keys.layout_names()]

    # ---- what the interface shows

    def _change_look(self, name, value):
        if self._settings.values[name] != value:
            try:
                self._settings.set(name, value)
            except OSError as e:
                self.toast.emit(f"Couldn't save your settings on this computer: {e.strerror}", True)
            self.lookChanged.emit()

    light = Property(bool, lambda self: self._settings.values["light"],
                     lambda self, value: self._change_look("light", value), notify=lookChanged)
    accent = Property(str, lambda self: self._settings.values["accent"],
                      lambda self, value: self._change_look("accent", value), notify=lookChanged)

    @Property(QObject, constant=True)
    def steps(self):
        return self._model

    @Property("QVariantList", notify=layoutChanged)
    def keyboard(self):
        return keys.board(self._macro["layout"])

    @Property(float, constant=True)
    def keyboardWidth(self):
        return keys.BOARD_WIDTH

    @Property(int, notify=selectionChanged)
    def selected(self):
        return self._selected

    @Property(int, notify=selectionChanged)
    def selectedNumber(self):
        return macro.number(self._macro["steps"], self._selected)

    def _selected_value(self, name, default):
        step = self._step(self._selected)
        return step.get(name, default) if step else default

    @Property(str, notify=selectionChanged)
    def selectedKind(self):
        return self._selected_value("type", "")

    @Property(int, notify=selectionChanged)
    def waitingMods(self):
        """Modifiers at the end of the selected step that will join the next key."""
        strokes = self._selected_value("strokes", [])
        return strokes[-1][0] if strokes and strokes[-1][1] == 0 else 0

    @Property(bool, notify=canUndoChanged)
    def canUndo(self):
        return self._undo is not None

    @Property(str, notify=macroChanged)
    def problem(self):
        """The first thing to fix before saving, or ""."""
        found = macro.problems(self._macro)
        if not found:
            return ""
        row, message = found[0]
        return message if row < 0 else f"Step {macro.number(self._macro['steps'], row)}: {message}"

    @Property(str, notify=macroChanged)
    def duration(self):
        seconds = macro.estimate_ms(self._macro) / 1000
        if seconds < 10:
            return f"{seconds:.1f} s"
        if seconds < 60:
            return f"{seconds:.0f} s"
        minutes, seconds = divmod(round(seconds), 60)
        if minutes < 60:
            return f"{minutes} min {seconds} s"
        return f"{minutes // 60} h {minutes % 60} min"

    @Property(QObject, constant=True)
    def preview(self):
        return self._preview

    @Slot()
    def startPreview(self):
        if not self.problem:
            self.releaseKeys()
            self._preview.start(copy.deepcopy(self._macro))

    @Property(str, notify=deviceChanged)
    def deviceState(self):
        return self._state

    @Property(bool, notify=deviceChanged)
    def busy(self):
        return bool(self._busy)

    @Property(bool, notify=deviceChanged)
    def canLoad(self):
        """Whether the Pico has a script that isn't on this computer."""
        return self._ready() and self._pico.macro is not None \
            and not any(macro.same(s, self._pico.macro) for s in self._library.scripts)

    @Property(bool, notify=deviceChanged)
    def inSync(self):
        """Whether the Pico has this script, and the programs that play it, as they are here."""
        return self._state == "ready" and macro.same(self._pico.macro, self._macro) \
            and self._programs_current()

    def _programs_current(self):
        states = {"code.py": self._pico.code, "boot.py": self._pico.boot}
        return all(states[n] == "current" for n in device.files_needed(self._macro))

    def _ready(self):
        return self._state == "ready" and not self._busy

    @Property(bool, notify=deviceChanged)
    def canSkip(self):
        return self._ready() and self._pico.macro is not None \
            and self._pico.code in ("current", "outdated")

    @Property(bool, notify=deviceChanged)
    def skipping(self):
        """Whether the Pico will do nothing the next time it's plugged in."""
        return self._state == "ready" and self._pico.skipping

    @Property(str, notify=deviceChanged)
    def deviceTitle(self):
        return {"none": "No Pico connected", "bootloader": "Pico is in setup mode",
                "ready": "Pico connected"}[self._state]

    @Property(str, notify=deviceChanged)
    def deviceDetail(self):
        if self._state == "none":
            return "Plug it in with a USB cable"
        if self._state == "bootloader":
            return "Replug it without holding BOOTSEL"
        if self._busy:
            return self._busy
        if self._pico.code == "foreign":
            return "It's running a different program"
        if self._pico.macro is None:
            return "Nothing saved on it yet"
        if self.inSync:
            if macro.needs_pointer(self._macro) and not self._pico.pointer_ready:
                return "Replug it once, so it can move the mouse"
            return "Up to date"
        if macro.same(self._pico.macro, self._macro):
            return "Save to Pico once to update it"
        other = next((s["name"] for s in self._library.scripts
                      if macro.same(s, self._pico.macro)), "")
        return f"It has “{other}” on it" if other else "Your changes aren't on it yet"

    # ---- the Pico

    @Slot()
    def poll(self):
        found = device.detect()
        if found != (self._state, self._device):
            self._state, self._device = found
            self._pico = device.Contents()
            if self._state == "ready" and not self._busy:
                self._inspect()
            self.deviceChanged.emit()

    def _start(self, label, work, done):
        self._busy = label
        self.deviceChanged.emit()
        self._pool.start(_Job(work, done))

    def _inspect(self):
        dev = self._device
        self._start("Reading…", lambda: (dev, device.read(dev)), self._inspected)

    def _finish(self, error):
        self._busy = ""
        if error and device.detect()[0] == "ready":
            self.toast.emit(error, True)
        elif error:
            self.toast.emit("The Pico was unplugged.", True)

    def _on_inspected(self, result, error):
        self._finish(error)
        if result:
            dev, found = result
            if dev != self._device:     # swapped for another one in the meantime
                if self._state == "ready":
                    self._inspect()
            else:
                self._pico = found
                if self._library.fresh and found.macro is not None:
                    self._library.scripts[0] = copy.deepcopy(found.macro)
                    self._open(0)
        self.deviceChanged.emit()

    @Slot()
    def loadFromPico(self):
        """Add the Pico's script to the ones on this computer."""
        if self.canLoad:
            script = copy.deepcopy(self._pico.macro)
            script["name"] = self._library.free_name(script["name"])
            self._add_script(script)
            self.toast.emit(f"Added “{script['name']}” from your Pico", False)

    @Slot(bool)
    @Slot(bool, bool)
    def save(self, test, replace=False):
        """Send the script to the Pico; with test, it also plays it after a countdown."""
        if not self._ready() or self.problem:
            return
        states = {"code.py": self._pico.code, "boot.py": self._pico.boot}
        if not replace and any(states[n] == "foreign" for n in device.files_needed(self._macro)):
            self.confirmReplace.emit(test)
            return
        sent, dev, backups = copy.deepcopy(self._macro), self._device, self._data_dir / "backups"
        # A Pico that wasn't running our program may not restart by itself on a save, and
        # one that hasn't started with our boot.py can't move the mouse yet.
        replug = ""
        if self._pico.code not in ("current", "outdated"):
            replug = "to start"
        elif macro.needs_pointer(sent) and not self._pico.pointer_ready:
            replug = "once, so it can move the mouse"

        def work():
            return *device.write(dev, sent, backups, test and not replug, replace), test, replug
        self._start("Saving…", work, self._saved)

    def _on_saved(self, result, error):
        self._finish(error)
        if result:
            now, backups, test, replug = result
            self._library.fresh = False
            self.saveLibrary()
            if self._state == "ready":
                self._pico = now
            kept = f" What was on it is kept in {backups[0].parent}." if backups else ""
            if replug:
                self.toast.emit(f"Saved. Unplug the Pico and plug it back in {replug}.{kept}", False)
            elif test:
                self.testStarted.emit()
            else:
                self.toast.emit("Saved to your Pico" + (", but it won't run next time"
                                                        if now.skipping else ""), False)
        elif self._state == "ready":
            self._inspect()
        self.deviceChanged.emit()

    @Slot(bool)
    def setSkip(self, skip):
        """Have the Pico do nothing the next time it's plugged in, or take that back."""
        if self.canSkip and skip != self.skipping:
            dev = self._device
            self._start("Saving…", lambda: device.set_skip(dev, skip), self._skip_set)

    def _on_skip_set(self, result, error):
        self._finish(error)
        if result:
            if self._state == "ready":
                self._pico = result
            self.toast.emit("Your Pico won't run its script the next time it's plugged in. After "
                            "that it runs as usual." if result.skipping else
                            "Your Pico will run its script the next time it's plugged in", False)
        elif self._state == "ready":
            self._inspect()
        self.deviceChanged.emit()
