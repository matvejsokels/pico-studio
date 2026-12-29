"""Drives the real window with a real mouse and keyboard, off screen, with a pretend Pico."""
import os
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")

from PySide6.QtCore import (QEvent, QObject, QPoint, QPointF, Qt, QtMsgType, QUrl,
                            qInstallMessageHandler)
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest

import fake_pico
from picostudio import app as application, device, keys, macro
from picostudio.backend import Studio

app = application.setup()
messages = []
qInstallMessageHandler(lambda kind, ctx, text: messages.append(text) if kind != QtMsgType.QtDebugMsg else None)


class Window(unittest.TestCase):
    def setUp(self):
        messages.clear()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data, self.drive = Path(temp.name) / "data", Path(temp.name) / "drive"
        self.drive.mkdir()
        self.pico = fake_pico.Pico()
        self.found, self.plug = ("none", ""), 1

        @contextmanager
        def mounted(dev, read_only=False):
            yield self.drive
        for name, value in (("mounted", mounted), ("detect", lambda: self.found),
                            ("plug_id", lambda dev: self.plug)):
            patch = mock.patch.object(device, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.open()

    def open(self):
        self.studio = Studio(self.data, poll=False)
        self.engine = application.create(self.studio)
        self.assertTrue(self.engine.rootObjects(), messages)
        self.win = self.engine.rootObjects()[0]
        self.win.requestActivate()
        QTest.qWaitForWindowExposed(self.win)
        QTest.qWait(30)

    def close(self):
        self.studio.shutdown()
        self.win.close()
        del self.win, self.engine

    def tearDown(self):
        self.close()
        self.assertEqual(messages, [])

    # ---- helpers

    def item(self, name, parent=None):
        """Find by objectName in the visual tree, which includes repeated items."""
        queue = [parent or self.win.contentItem()]
        while queue:
            node = queue.pop(0)
            if node.objectName() == name and node.isVisible():
                return node
            queue += node.childItems()
        self.fail(f"no visible {name}")

    def click(self, item, wait=20):
        if isinstance(item, str):
            item = self.item(item)
        at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(self.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        QTest.qWait(wait)

    def type(self, text):
        for c in text:
            if c == "\n":
                QTest.keyClick(self.win, Qt.Key.Key_Return)
            else:
                QTest.keyClick(self.win, c)

    def replace_number(self, field, digits):
        self.click(field)
        QTest.keyClick(self.win, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        self.type(digits)
        QTest.qWait(10)

    def steps(self):
        return self.studio._macro["steps"]

    def wait_idle(self):
        for _ in range(300):
            if not self.studio.busy:
                break
            QTest.qWait(10)
        self.assertFalse(self.studio.busy)
        QTest.qWait(20)

    def plug_in(self):
        self.found = ("ready", "/dev/fake")
        self.studio.poll()
        self.wait_idle()

    def message(self):
        return self.win.findChild(QObject, "toast").property("message")

    def replug(self):
        """Unplug the Pico and plug it back in; returns what it types."""
        self.found = ("none", "")
        self.studio.poll()
        self.plug += 1
        typed = fake_pico.as_text(self.pico.run((self.drive / "macro.json").read_text()))
        self.plug_in()
        return typed

    # ---- editing

    def test_first_start(self):
        self.assertEqual(self.steps(), [{"type": "text", "text": "hello"}])
        self.assertFalse(self.item("save").isEnabled())
        self.assertEqual(self.item("deviceTitle").property("text"), "No Pico connected")

    def test_typing_text_with_both_keyboards(self):
        editor = self.item("editor")
        self.click(editor)
        QTest.keyClick(self.win, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        self.type("Hey 1")
        for key in ("mod2", "key4", "key4", "key57", "key5", "key57", "key44", "mod32", "key30",
                    "key40", "key43", "key6", "key42", "key7"):
            self.click(key)
        self.assertEqual(self.steps()[0]["text"], "Hey 1AaB !\n\td")
        self.type("z")  # focus is still in the editor
        self.assertEqual(self.steps()[0]["text"], "Hey 1AaB !\n\tdz")
        for key in ("key74", "key76", "key79", "key4", "key80", "key80", "key5", "key77", "key42"):
            self.click(key)
        self.assertEqual(self.steps()[0]["text"], "beay 1AaB !\n\td")

    def test_every_on_screen_character(self):
        for ident, altgr in (("us", ()), ("dk", (2, 3))):
            self.studio.setLayout(ident)
            self.item("editor").setProperty("text", "")
            QTest.qWait(60)
            expected = ""
            for key in keys.board(ident):
                for level in (0, 1, *altgr):
                    if key["typeable"] and key["typeable"][level] and not key["extra"]:
                        if level & 2:
                            self.click("mod64", 0)
                        if level & 1:
                            self.click("mod2", 0)
                        self.click(f"key{key['code']}", 0)
                        expected += key["levels"][level]
            self.assertEqual(self.steps()[0]["text"], expected)
            single = {c for c, strokes in keys.layout(ident).chars.items() if len(strokes) == 1}
            self.assertLessEqual(single, set(expected))

    def test_emoji_is_refused_and_deleted_whole(self):
        self.click("editor")
        self.item("editor").setProperty("text", "a🙂")
        self.item("editor").setProperty("cursorPosition", 3)
        self.assertIn("🙂", self.studio.problem)
        self.click("key42")
        self.assertEqual(self.steps()[0]["text"], "a")
        self.assertEqual(self.studio.problem, "")

    def caps(self, row):
        """A Press step as shown: "Ctrl+C f f"."""
        return "".join(c["label"] + ("+" if c["joined"] else " ")
                       for c in macro.caps(self.steps()[row], self.studio.layout)).strip()

    def click_cap(self, row, n):
        field, caps = self.item("recorder", self.item(f"card{row}")), []
        queue = [field]
        while queue:
            node = queue.pop(0)
            if node.objectName() == "cap":
                caps.append(node)
            queue += node.childItems()
        self.click(caps[n])

    def real_key(self, name, down=True, up=True, repeat=False, text=""):
        """Press a physical key, with the hardware key number a real one has."""
        names = {"key": keys.KEYS, "mod": keys.MODS, "media": keys.MEDIA}
        scan = next(n for n in range(0x200) if (key := keys.real_key(n)) and names[key[0]][key[1]] == name)
        qt = {"Tab": Qt.Key.Key_Tab, "S": Qt.Key.Key_S, "Up": Qt.Key.Key_Up,
              "Backspace": Qt.Key.Key_Backspace}.get(name, Qt.Key.Key_unknown)
        mods = Qt.KeyboardModifier.NoModifier
        for held, flag in (("mod1", Qt.KeyboardModifier.ControlModifier),
                           ("mod4", Qt.KeyboardModifier.AltModifier)):
            if held in self.studio.heldKeys:
                mods |= flag
        for kind, wanted in ((QEvent.Type.KeyPress, down), (QEvent.Type.KeyRelease, up)):
            if wanted:
                app.sendEvent(self.win, QKeyEvent(kind, qt, mods, scan, 0, 0, text, repeat))
        QTest.qWait(5)

    def test_building_a_word_and_shortcuts_by_clicking(self):
        self.click("addKeys")
        self.assertIn("Type or click", self.studio.problem)
        for key in ("key9", "key12", "key21", "key8", "key9", "key9", "key18", "key27", "key40"):
            self.click(key)
        self.assertEqual(self.caps(1), "f i r e f f o x Enter")
        for key in ("mod1", "mod4", "key76", "mod2", "key4", "media233", "media233", "mod8"):
            self.click(key)
        self.assertEqual(self.caps(1),
                         "f i r e f f o x Enter Ctrl+Alt+Delete A Volume Up Volume Up Super")
        self.assertTrue(self.item("mod8").property("chosen"))
        self.click("mod8")
        self.assertEqual(self.caps(1)[-11:], "Super Super")
        self.assertEqual(self.steps()[0]["text"], "hello")
        self.assertEqual(self.studio.problem, "")

    def test_clicking_a_key_in_the_step_removes_just_that_one(self):
        self.click("addKeys")
        for key in ("key9", "key12", "key9", "mod2", "key9", "mod1", "mod4", "key6", "key9"):
            self.click(key)
        self.assertEqual(self.caps(1), "f i f F Ctrl+Alt+C f")
        self.click_cap(1, 2)
        self.assertEqual(self.caps(1), "f i F Ctrl+Alt+C f")
        self.click_cap(1, 0)
        self.assertEqual(self.caps(1), "i F Ctrl+Alt+C f")
        self.click_cap(1, 1)
        self.assertEqual(self.caps(1), "i Ctrl+Alt+C f")
        self.click_cap(1, 2)
        self.assertEqual(self.caps(1), "i Ctrl+C f")
        self.click_cap(1, 2)
        self.assertEqual(self.caps(1), "i Ctrl f")
        for _ in range(3):
            self.click_cap(1, 0)
        self.assertEqual(self.caps(1), "")
        self.click("key4")
        self.assertEqual(self.caps(1), "a")

    def test_recording_from_the_real_keyboard(self):
        self.click("addKeys")
        self.real_key("Shift", up=False)
        self.real_key("H", up=False)
        self.assertTrue(self.item("key11").property("down"))
        self.real_key("H", down=False)
        self.assertFalse(self.item("key11").property("down"))
        self.real_key("Shift", down=False)
        for name in "ELLO1":
            self.real_key(name)
        self.assertEqual(self.caps(1), "H e l l o 1")
        self.real_key("O", up=False)
        for _ in range(5):
            self.real_key("O", up=False, repeat=True)   # holding a key down
        self.real_key("O", down=False)
        self.real_key("Backspace")
        self.real_key("Backspace")
        self.assertEqual(self.caps(1), "H e l l o")
        self.real_key("Ctrl", up=False)
        self.real_key("Right Shift", up=False)
        self.real_key("Up")
        self.real_key("S")      # recorded, not "save"
        self.real_key("Backspace")
        self.real_key("Right Shift", down=False)
        self.real_key("Ctrl", down=False)
        self.real_key("Super")  # on its own
        self.assertEqual(self.caps(1), "H e l l o Ctrl+Right Shift+Up Ctrl+Right Shift+S "
                                       "Ctrl+Right Shift+Backspace Super")
        self.assertEqual(self.studio.heldKeys, [])
        self.click("mod1")
        self.real_key("C")      # clicking and typing mix
        self.assertTrue(self.caps(1).endswith("Super+Ctrl+C") or self.caps(1).endswith("Ctrl+Super+C"))

    def test_recording_stops_when_focus_leaves(self):
        self.click("addKeys")
        self.real_key("Alt", up=False)
        self.click("editor")
        self.assertEqual((self.studio.heldKeys, self.caps(1)), ([], ""))
        self.click("recorder")
        self.assertEqual(self.studio.selected, 1)
        self.real_key("A")
        self.assertEqual(self.caps(1), "a")
        self.real_key("Tab")    # moves on instead of being recorded
        self.assertEqual(self.caps(1), "a")
        self.assertFalse(self.item("recorder").hasActiveFocus())
        self.real_key("B")
        self.assertEqual(self.caps(1), "a")

    def test_all_at_once(self):
        self.click("addKeys")
        self.click("key4")
        self.click("key22")
        self.click("together")
        self.assertEqual((self.caps(1), self.steps()[1]["together"]), ("a+s", True))
        self.click("key7")
        self.assertEqual(self.caps(1), "a+s+d")
        self.click("key4")      # a second A can't be held at the same time
        self.assertEqual((self.caps(1), self.steps()[1]["together"]), ("a s d a", False))

    def test_every_key_can_be_added_and_removed(self):
        self.click("addKeys")
        self.click("moreKeys", 60)
        for key in keys.board("us"):
            self.click(f"{key['kind']}{key['code']}", 1)
            label = key["levels"][0] if key["levels"][0].strip() else key["name"]
            self.assertEqual(self.caps(1), label)
            self.click_cap(1, 0)
            self.assertEqual(self.caps(1), "")

    def test_a_long_word_wraps_inside_the_step(self):
        self.click("addKeys")
        for _ in range(60):
            self.studio.addKey("key", 9)
        QTest.qWait(60)
        field = self.item("recorder")
        self.assertGreater(field.height(), 100)
        self.click_cap(1, 59)
        self.assertEqual(len(self.steps()[1]["strokes"]), 59)

    def test_numbers(self):
        self.click("addKeys")
        self.replace_number(self.item("hold", self.item("card1")), "150")
        self.replace_number(self.item("repeat", self.item("card1")), "7")
        self.assertEqual((self.steps()[1]["hold"], self.steps()[1]["repeat"]), (150, 7))
        self.click("addWait")
        self.replace_number(self.item("ms", self.item("card2")), "2500")
        self.assertEqual(self.steps()[2]["ms"], 2500)
        field = self.item("ms", self.item("card2"))
        for digits, value in (("7", 7), ("1000", 1000), ("98765", 98765), ("600000", 600000)):
            self.replace_number(field, digits)
            self.assertEqual(self.steps()[2]["ms"], value)
            self.assertEqual(field.property("contentItem").property("text"), digits)
        for left in ("60000", "6000", "600", "60"):
            QTest.keyClick(self.win, Qt.Key.Key_Backspace)
            self.assertEqual(self.steps()[2]["ms"], int(left))
        self.replace_number(field, "")
        QTest.keyClick(self.win, Qt.Key.Key_Backspace)
        self.type("45")
        self.assertEqual(self.steps()[2]["ms"], 45)
        self.replace_number("startDelay", "900")
        self.replace_number("keyDelay", "12")
        self.replace_number("repeatAll", "3")
        self.click("enabled")
        m = self.studio._macro
        self.assertEqual((m["start_delay"], m["key_delay"], m["repeat"], m["enabled"]),
                         (900, 12, 3, False))
        field = self.item("keyDelay")
        at = field.mapToScene(QPointF(field.width() - 15, field.height() / 2)).toPoint()
        QTest.mouseClick(self.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        self.assertEqual(m["key_delay"], 17)
        self.replace_number("repeatAll", "0")
        self.click("editor")
        self.assertEqual((m["repeat"], self.item("repeatAll").property("value")), (1, 1))

    def test_delete_undo_duplicate_reorder(self):
        self.click("addWait")
        self.click("addText")
        self.type("two")
        self.assertEqual([s["type"] for s in self.steps()], ["text", "wait", "text"])
        self.click(self.item("delete", self.item("card0")))
        self.assertEqual([s["type"] for s in self.steps()], ["wait", "text"])
        self.assertEqual(self.studio.selected, 1)
        self.click("undo", 250)
        self.assertEqual([s.get("text") for s in self.steps()], ["hello", None, "two"])
        self.click(self.item("copy", self.item("card2")))
        self.assertEqual([s.get("text") for s in self.steps()], ["hello", None, "two", "two"])
        self.click("key4")
        self.assertEqual([s.get("text") for s in self.steps()][2:], ["two", "twoa"])
        QTest.keyClick(self.win, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
        QTest.qWait(200)
        self.assertEqual([s.get("text") for s in self.steps()][2:], ["twoa", "two"])
        self.click("key5")
        self.assertEqual(self.steps()[2]["text"], "twoab")
        while self.steps():
            self.click(self.item("delete", self.item("card0")))
        self.assertIn("at least one", self.studio.problem)
        self.click("key4")
        self.click("addText")
        self.click("key4")
        self.assertEqual(self.steps(), [{"type": "text", "text": "a"}])

    def test_drag_to_reorder(self):
        self.studio.addStep("wait")
        self.studio.addStep("wait")
        QTest.qWait(200)
        grip = self.item("grip", self.item("card0"))
        start = grip.mapToScene(QPointF(10, 15)).toPoint()
        QTest.mousePress(self.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        for dy in range(0, 171, 10):
            QTest.mouseMove(self.win, start + QPoint(0, dy))
            QTest.qWait(12)
        QTest.mouseRelease(self.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           start + QPoint(0, 170))
        QTest.qWait(200)
        self.assertEqual([s["type"] for s in self.steps()], ["wait", "wait", "text"])
        self.assertEqual(self.studio.selected, 2)
        self.click("key4")
        self.assertIn("a", self.steps()[2]["text"])

    def press_button(self, window, text):
        queue = [window.contentItem()]
        while queue:
            node = queue.pop(0)
            if node.property("text") == text and "Button" in node.metaObject().className():
                middle = node.mapToScene(QPointF(node.width() / 2, node.height() / 2)).toPoint()
                QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, middle)
                return
            queue += node.childItems()
        self.fail(f"no {text} button")

    def drag(self, row, dy):
        """Drag a step by its grip, in small moves like a hand would."""
        grip = self.item("grip", self.item(f"card{row}"))
        start = grip.mapToScene(QPointF(10, 12)).toPoint()
        QTest.mousePress(self.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        for part in range(1, 21):
            QTest.mouseMove(self.win, start + QPoint(0, dy * part // 20))
            QTest.qWait(12)
        QTest.mouseRelease(self.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                           start + QPoint(0, dy))
        QTest.qWait(200)

    # ---- repeating a group of steps

    def drawn(self):
        """The steps in short: "a (b wait) c"."""
        short = " ".join({"loop": "(", "end": ")"}.get(s["type"]) or s.get("text", s["type"])
                         for s in self.steps())
        return short.replace("( ", "(").replace(" )", ")")

    def test_repeating_steps(self):
        self.win.setHeight(1300)
        self.click("addLoop", 60)
        self.assertEqual((self.drawn(), self.studio.selected), ("(hello)", 0))
        self.replace_number("times", "12")
        self.assertEqual(self.steps()[0]["repeat"], 12)
        self.click("addWait", 200)      # goes into the loop, as the loop is selected
        self.assertEqual(self.drawn(), "(wait hello)")
        self.click(self.item("card3"))
        self.assertEqual(self.studio.selected, 3)
        self.click("addText", 60)       # after the end, as that is selected
        self.type("x")
        QTest.qWait(200)
        self.assertEqual(self.drawn(), "(wait hello) x")
        first, inside, last = (self.item("plate", self.item(f"card{i}")) for i in (0, 1, 4))
        self.assertGreater(inside.x(), first.x())
        self.assertEqual((last.x(), last.width()), (first.x(), first.width()))
        self.assertEqual(inside.x() + inside.width(), first.width())
        self.assertEqual([self.item(f"card{i}").property("number") for i in range(5)], [1, 2, 3, 4, 4])
        self.assertIn("step 4", self.item("keyboardHint").property("text"))
        self.assertEqual(self.studio.problem, "")
        self.click(self.item("delete", self.item("card0")), 200)
        self.assertEqual(self.drawn(), "wait hello x")
        self.assertEqual([self.item("plate", self.item(f"card{i}")).x() for i in range(3)], [0, 0, 0])
        self.click("undo", 250)
        self.assertEqual((self.drawn(), self.steps()[0]["repeat"]), ("(wait hello) x", 12))
        self.click(self.item("copy", self.item("card0")), 200)
        self.assertEqual((self.drawn(), self.studio.selected), ("(wait hello) (wait hello) x", 4))

    def test_an_empty_repeat(self):
        self.click("addLoop", 60)
        self.click("addLoop", 60)       # they can't be nested, so this one comes after
        self.assertEqual((self.drawn(), self.studio.selected), ("(hello) ()", 3))
        self.assertIn("Step 3: Drag the steps", self.studio.problem)
        self.assertFalse(self.item("preview").isEnabled())
        for row in (3, 0, 0):
            self.studio.removeStep(row)
        self.assertEqual(self.steps(), [])
        self.click("addLoop", 60)
        self.assertEqual(self.drawn(), "()")
        self.click("addText", 60)
        self.type("in")
        self.assertEqual((self.drawn(), self.studio.problem), ("(in)", ""))

    def test_dragging_steps_in_and_out_of_a_repeat(self):
        self.win.setHeight(1300)
        self.studio.setText(0, "a")
        for c in "bcd":
            self.studio.addStep("text")
            self.studio.setText(self.studio.selected, c)
        self.studio.select(1)
        self.studio.addLoop()
        QTest.qWait(250)
        self.assertEqual(self.drawn(), "a (b) c d")
        self.drag(3, 60)        # the end, past c
        self.assertEqual((self.drawn(), self.studio.selected), ("a (b c) d", 4))
        self.drag(0, 80)        # a, past the top of the loop
        self.assertEqual(self.drawn(), "(a b c) d")
        self.drag(2, 130)       # b, past c and out
        self.assertEqual(self.drawn(), "(a c) b d")
        self.drag(0, 80)        # the whole loop, past b
        self.assertEqual(self.drawn(), "b (a c) d")
        self.drag(1, 400)       # and to the bottom
        self.assertEqual(self.drawn(), "b d (a c)")
        self.drag(2, -400)
        self.assertEqual((self.drawn(), self.studio.selected), ("(a c) b d", 0))
        self.drag(3, -400)      # the end can't go above its start
        self.assertEqual(self.drawn(), "() a c b d")

    def test_moving_a_repeat_with_the_keyboard(self):
        self.click("addLoop", 60)
        self.studio.select(2)
        self.click("addWait", 100)
        self.assertEqual(self.drawn(), "(hello) wait")
        for key, wanted in ((Qt.Key.Key_Up, "(hello wait)"), (Qt.Key.Key_Down, "(hello) wait")):
            QTest.keyClick(self.win, key, Qt.KeyboardModifier.AltModifier)
            QTest.qWait(200)
            self.assertEqual(self.drawn(), wanted)
        self.studio.select(0)
        QTest.keyClick(self.win, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
        QTest.qWait(200)
        self.assertEqual((self.drawn(), self.studio.selected), ("wait (hello)", 1))

    def test_dragging_scrolls_along(self):
        for _ in range(9):
            self.studio.addStep("wait")
        self.studio.select(0)
        self.studio.addLoop()
        QTest.qWait(250)
        view = self.item("scroller")
        view.setProperty("contentY", 0)
        top = self.item("card2").mapToItem(view, QPointF(0, 0)).y()
        self.drag(2, int(view.height() - top + 30))     # just below the edge
        self.assertGreater(view.property("contentY"), 0)
        self.assertEqual(self.drawn()[:18], "(hello wait wait w")
        shown = self.item(f"card{self.studio.selected}").mapToItem(view, QPointF(0, 0)).y()
        self.assertTrue(0 <= shown <= view.height() - 30, shown)

    # ---- recording

    def test_recording_steps(self):
        now = [0]
        self.studio.recording.now = lambda: now[0]
        self.click("record", 40)
        self.assertTrue(self.item("catcher").hasActiveFocus())
        self.assertIn("Type now", self.item("recordedText").property("text"))
        self.real_key("H", text="h", up=False)
        self.assertTrue(self.item("key11").property("down"))
        self.real_key("H", down=False)
        self.real_key("I", text="i")
        self.real_key("Tab", text="\t")         # recorded too here
        self.real_key("Shift", up=False)
        self.real_key("A", text="A")
        self.real_key("Shift", down=False)
        now[0] += 1200
        self.real_key("Ctrl", up=False)
        self.real_key("S")                      # not "save"
        self.real_key("Ctrl", down=False)
        self.click("mod8")
        self.assertTrue(self.item("mod8").property("chosen"))
        self.click("key21")
        self.real_key("Super")
        self.assertEqual(self.item("recordedText").property("text"),
                         "hi[Tab]A[Wait 1.2 s][Ctrl+S][Super+R][Super]")
        self.assertEqual(self.steps(), [{"type": "text", "text": "hello"}])
        self.click("stopRecording", 60)
        self.assertEqual([s.get("text", s.get("ms")) for s in self.steps()], ["hello", "hi\tA", 1200, None])
        self.assertEqual(self.caps(3), "Ctrl+S Super+R Super")
        self.assertEqual((self.studio.selected, self.message()), (3, "Recorded 3 steps"))
        self.assertFalse(self.studio.recording.open)
        self.click("undo", 250)
        self.assertEqual(self.steps(), [{"type": "text", "text": "hello"}])
        QTest.qWait(50)
        self.assertEqual(self.item("editor").property("text"), "hello")

    def test_recording_into_an_empty_step(self):
        self.click("newScript", 60)
        self.click("record", 40)
        self.click("pauses")
        self.assertFalse(self.studio.recording.pauses)
        self.assertTrue(self.item("catcher").hasActiveFocus())
        self.real_key("A", text="a")
        self.click("stopRecording", 60)
        self.assertEqual(self.steps(), [{"type": "text", "text": "a"}])
        self.click("undo", 250)
        self.assertEqual(self.steps(), [{"type": "text", "text": ""}])

    def test_a_recording_can_be_left_and_thrown_away(self):
        self.click("record", 40)
        self.real_key("A", text="a")
        self.real_key("Alt", up=False)          # as in Alt+Tab
        self.click("editor", 40)
        self.assertEqual(self.studio.heldKeys, [])
        self.assertIn("Click here", self.item("recordedText").property("text"))
        self.click("recordedField", 40)
        self.real_key("B", text="b")
        self.assertEqual(self.item("recordedText").property("text"), "ab")
        self.click("cancelRecording", 60)
        self.assertEqual(self.steps(), [{"type": "text", "text": "hello"}])
        self.click("editor")
        QTest.keyClick(self.win, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
        self.type("!")      # the keyboard is back to normal
        self.assertEqual(self.steps()[0]["text"], "hello!")
        self.click("record", 40)
        self.click("stopRecording", 60)
        self.assertEqual((self.message(), len(self.steps())), ("Nothing was recorded.", 1))

    def test_recording_when_the_script_is_nearly_full(self):
        for _ in range(macro.MAX_STEPS - 2):
            self.studio.addStep("wait")
        self.studio.startRecording()
        for code in (4, 0x51, 4):
            self.studio.recordClick("key", code)
        self.studio.stopRecording()
        self.assertEqual(len(self.steps()), macro.MAX_STEPS)
        self.assertIn("only the first 1", self.message())
        self.studio.startRecording()
        self.assertFalse(self.studio.recording.open)
        self.assertIn("up to 100", self.message())

    def test_changing_the_layout_while_recording(self):
        self.studio.startRecording()
        for kind, code in (("key", 0x1D), ("mod", 1), ("key", 0x1D)):
            self.studio.recordClick(kind, code)
        self.studio.setLayout("de")
        self.studio.stopRecording()
        self.assertEqual((self.steps()[1]["text"], self.caps(2)), ("z", "Ctrl+Z"))
        self.assertEqual(self.steps()[2]["strokes"], [[1, 0x1C]])

    # ---- colours

    def test_choosing_colours(self):
        def back():
            return self.win.property("color").name()
        dark = back()
        self.click("look", 250)
        overlay = self.win.contentItem().parentItem()
        self.click(self.item("optionLight", overlay), 60)
        self.assertNotEqual(back(), dark)
        self.click(self.item("accent-blue", overlay), 60)
        self.assertTrue(self.item("accent-blue", overlay).property("checked"))
        QTest.keyClick(self.win, Qt.Key.Key_Escape)
        QTest.qWait(250)
        light = back()
        self.close()
        self.open()
        self.assertEqual((back(), self.studio.accent), (light, "blue"))
        self.studio.accent = "made up"      # from another version, say
        self.studio.light = False
        QTest.qWait(30)
        self.assertEqual(back(), dark)

    # ---- script files

    def test_exporting_and_importing(self):
        self.studio.renameScript(0, "Mine: 1/2")
        self.menu(0, "menuExport")
        dialog = self.win.findChild(QObject, "exportDialog")
        self.assertEqual(Path(dialog.property("selectedFile").toLocalFile()).name, "Mine- 1-2.json")
        file = self.data.parent / "Labā mape" / "a b#1.json"
        file.parent.mkdir()
        dialog.setProperty("selectedFile", QUrl.fromLocalFile(str(file)))
        dialog.accepted.emit()
        self.assertEqual(self.message(), f"Exported to {file}")
        dialog.close()
        QTest.qWait(100)
        self.assertEqual(macro.loads(file.read_bytes()), self.studio._macro)
        self.studio.importScripts([QUrl.fromLocalFile(str(file))])
        self.assertEqual((self.names(), self.studio.currentScript), (["Mine: 1/2", "Mine: 1/2 2"], 1))
        self.assertEqual(self.steps(), [{"type": "text", "text": "hello"}])
        self.assertIn("look through the steps", self.message())
        self.close()
        self.open()
        self.assertEqual(self.names(), ["Mine: 1/2", "Mine: 1/2 2"])

    def test_the_import_dialog(self):
        folder = self.data.parent / "files"
        folder.mkdir()
        for name in ("One", "Two"):
            (folder / f"{name}.json").write_bytes(
                macro.dumps(macro.new_macro(name, steps=[macro.new_step("wait")])))
        self.win.findChild(QObject, "importDialog").setProperty("currentFolder", QUrl.fromLocalFile(str(folder)))
        self.click("import", 400)
        window = next(w for w in app.allWindows() if w.title() == "Import scripts" and w.isVisible())
        file = self.item("fileDialogDelegate1", window.contentItem())
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         file.mapToScene(QPointF(60, file.height() / 2)).toPoint())
        QTest.qWait(50)
        self.press_button(window, "Open")
        QTest.qWait(200)
        self.assertEqual(self.names(), ["My script", "Two"])
        self.assertIn("Added “Two”", self.message())
        self.studio.importScripts([QUrl.fromLocalFile(str(p)) for p in sorted(folder.iterdir())])
        self.assertEqual(self.names(), ["My script", "Two", "One", "Two 2"])
        self.assertIn("Added 2 scripts", self.message())

    def test_files_that_cannot_be_used(self):
        bad, good = self.data.parent / "bad.json", self.data.parent / "good.json"
        bad.write_text("{}")
        good.write_bytes(macro.dumps(macro.new_macro("Good", steps=[macro.new_step("wait")])))
        urls = [QUrl.fromLocalFile(str(p)) for p in (bad, good)]
        self.studio.importScripts(urls)
        self.assertEqual(self.message(), "“bad.json” isn't a Pico Studio script. Added “Good”.")
        self.studio.importScripts([QUrl.fromLocalFile(str(self.data.parent / "gone.json"))])
        self.assertIn("Couldn't open “gone.json”: No such file", self.message())
        self.assertEqual(self.names(), ["My script", "Good"])
        self.studio.exportScript(0, QUrl.fromLocalFile("/nowhere/x.json"))
        self.assertIn("Couldn't save “x.json”", self.message())
        self.studio.exportScript(0, QUrl("https://example.com/x.json"))
        self.assertIn("on this computer", self.message())

    def test_altgr_on_windows(self):
        self.studio.setLayout("de")
        self.click("addKeys")
        with mock.patch.object(device, "WINDOWS", True):
            self.real_key("Ctrl", up=False)     # Windows adds this one by itself
            self.real_key("Right Alt", up=False)
            self.real_key("Q", text="@")
            self.real_key("Ctrl", down=False)
            self.real_key("Right Alt", down=False)
        self.assertEqual((self.caps(1), self.steps()[1]["strokes"]), ("@", [[0x40, 20]]))
        self.assertEqual(self.studio.heldKeys, [])

    def test_long_script_scrolls_to_the_new_step(self):
        for _ in range(12):
            self.click("addWait", 30)
        QTest.qWait(100)
        card, view = self.item("card12"), self.item("scroller")
        y = card.mapToItem(view, QPointF(0, 0)).y()
        self.assertTrue(0 <= y and y + card.height() <= view.height() + 1, y)

    def test_draft_survives_a_restart(self):
        self.click("editor")
        QTest.keyClick(self.win, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
        self.type("!!")
        self.close()
        self.open()
        self.assertEqual(self.steps()[0]["text"], "hello!!")

    # ---- several scripts

    def names(self):
        return [s["name"] for s in self.studio.scripts]

    def menu(self, row, choice):
        self.click(self.item("scriptMenu", self.item(f"script{row}")), 80)
        entry = self.win.findChild(QObject, choice)
        self.click(entry, 200)

    def test_several_scripts(self):
        self.click("newScript", 60)
        self.click("editor")
        self.type("second")
        self.assertEqual(self.names(), ["My script", "New script"])
        self.click("script0", 60)
        self.assertEqual(self.item("editor").property("text"), "hello")
        self.click("editor")
        QTest.keyClick(self.win, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
        self.type("!")
        self.click("script1", 60)
        self.assertEqual((self.steps()[0]["text"], self.item("editor").property("text")),
                         ("second", "second"))
        self.assertEqual(self.item("scriptTitle").property("text"), "New script")
        self.close()
        self.open()
        self.assertEqual([x["steps"][0]["text"] for x in self.studio._library.scripts],
                         ["hello!", "second"])
        self.assertEqual(self.studio.currentScript, 1)

    def test_renaming(self):
        self.click("newScript", 60)
        row = self.item("script1")
        at = row.mapToScene(QPointF(60, 20)).toPoint()
        QTest.mouseDClick(self.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        QTest.qWait(40)
        self.type("Homework\n")
        QTest.qWait(40)     # the list is redrawn with the new name
        self.assertEqual(self.names(), ["My script", "Homework"])
        self.menu(0, "menuRename")
        self.type("Homework\n")
        QTest.qWait(40)     # the list is redrawn with the new name
        self.assertEqual(self.names(), ["Homework 2", "Homework"])
        self.menu(0, "menuRename")
        self.type("nope")
        QTest.keyClick(self.win, Qt.Key.Key_Escape)
        QTest.qWait(30)
        QTest.qWait(40)     # the list is redrawn with the new name
        self.assertEqual(self.names(), ["Homework 2", "Homework"])
        self.menu(0, "menuRename")
        QTest.keyClick(self.win, Qt.Key.Key_Backspace)
        self.type("\n")
        QTest.qWait(40)     # the list is redrawn with the new name
        self.assertEqual(self.names(), ["Homework 2", "Homework"])  # an empty name is ignored

    def test_duplicating_and_deleting(self):
        self.menu(0, "menuDuplicate")
        self.assertEqual((self.names(), self.studio.currentScript), (["My script", "My script 2"], 1))
        self.click("key4")
        self.assertEqual([x["steps"][0]["text"] for x in self.studio._library.scripts], ["hello", "helloa"])
        self.menu(1, "menuDelete")
        self.assertEqual((self.names(), self.steps()[0]["text"]), (["My script"], "hello"))
        self.click("undo", 250)
        self.assertEqual((self.names(), self.steps()[0]["text"]), (["My script", "My script 2"], "helloa"))
        self.click("script0", 40)
        self.menu(1, "menuDelete")
        self.menu(0, "menuDelete")
        self.assertEqual((self.names(), self.steps()), (["New script"], [{"type": "text", "text": ""}]))
        self.click("undo", 250)
        self.assertEqual(self.steps()[0]["text"], "hello")

    # ---- layouts

    def test_choosing_a_layout(self):
        self.click("addKeys")
        for key in ("key29", "mod1", "key29"):
            self.click(key)
        self.click("layout", 200)
        self.click(self.item("layout-dk", self.win.contentItem().parentItem()), 200)
        self.assertEqual((self.studio.layout, self.item("layout").property("displayText")), ("dk", "Danish"))
        self.assertEqual(self.caps(1), "z Ctrl+Z")
        self.click("key51")
        self.assertEqual(self.caps(1), "z Ctrl+Z æ")
        self.click("editor")
        QTest.keyClick(self.win, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
        for key in ("mod2", "key52", "mod64", "key31", "key47"):
            self.click(key)
        self.assertEqual(self.steps()[0]["text"], "helloØ@å")
        self.assertEqual(self.studio.problem, "")
        self.studio.setLayout("us")
        self.assertIn("English (US) layout can't type: Ø å", self.studio.problem)

    def test_recording_for_a_computer_with_another_layout(self):
        self.studio.setLayout("de")
        self.click("addKeys")
        self.real_key("Z", text="z")
        self.real_key("Y", text="y")
        self.real_key("Num 1", text="1")
        self.real_key("Shift", up=False)
        self.real_key("2", text="@")
        self.real_key("Shift", down=False)
        self.assertEqual(self.caps(1), "z y Num 1 @")
        self.assertEqual(self.steps()[1]["strokes"], [[0, 28], [0, 29], [0, 0x59], [64, 20]])

    # ---- the mouse

    def test_mouse_steps(self):
        self.click("addMouse", 60)
        step = self.steps()[1]
        self.assertEqual((step["action"], step["button"], step["repeat"]), ("click", 1, 1))
        self.click("optionRight")
        self.replace_number("clicks", "2")
        self.assertEqual((step["button"], step["repeat"]), (2, 2))
        self.click("optionScroll", 60)
        self.click("optionUp")
        self.replace_number("amount", "12")
        self.assertEqual((step["action"], step["up"], step["amount"]), ("scroll", True, 12))
        self.click("optionMove to", 60)
        area = self.item("map")
        at = area.mapToScene(QPointF(area.width() * 0.25, area.height() * 0.5)).toPoint()
        QTest.mouseClick(self.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at)
        QTest.qWait(20)
        self.assertAlmostEqual(step["x"], 2500, delta=80)
        self.assertAlmostEqual(step["y"], 5000, delta=80)
        fine = step["y"]
        self.replace_number("placeX", "80")
        self.assertEqual((step["x"], step["y"]), (8000, fine))
        self.assertEqual(self.studio.problem, "")

    def test_picking_a_place_on_the_screen(self):
        self.click("addMouse", 60)
        self.click("optionMove to", 60)
        self.click("pick", 150)
        picker = self.win.findChild(QObject, "picker")
        self.assertTrue(picker.isVisible())
        size = picker.size()
        QTest.mouseClick(picker, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(size.width() // 4, size.height() * 3 // 4))
        QTest.qWait(30)
        self.assertFalse(picker.isVisible())
        self.assertAlmostEqual(self.steps()[1]["x"], 2500, delta=30)
        self.assertAlmostEqual(self.steps()[1]["y"], 7500, delta=30)
        self.click("pick", 150)
        QTest.keyClick(picker, Qt.Key.Key_Escape)
        QTest.qWait(30)
        self.assertFalse(picker.isVisible())
        self.assertAlmostEqual(self.steps()[1]["x"], 2500, delta=30)

    def test_moving_the_mouse_needs_one_replug(self):
        (self.drive / "code.py").write_bytes(device.OURS["code.py"])
        self.plug_in()
        self.click("addMouse", 60)
        self.click("optionMove to", 60)
        self.click("test")
        self.wait_idle()
        self.assertIn("so it can move the mouse", self.message())
        self.assertNotIn("test", json.loads((self.drive / "macro.json").read_text()))
        self.assertIn("Replug it once", self.item("deviceDetail").property("text"))
        (self.drive / "boot_out.txt").write_text("boot.py output:\npico-studio boot 1\n")
        self.replug()
        self.click("test")
        self.wait_idle()
        self.assertTrue(self.win.findChild(QObject, "testDialog").property("visible"))

    # ---- the preview

    def test_preview(self):
        self.studio.setText(0, "Hi you")
        self.click("addKeys")
        self.click("mod1")
        self.click("key6")
        self.studio.startDelay = 0
        self.click("preview", 0)
        seen, steps = set(), set()
        for _ in range(60):
            QTest.qWait(8)
            seen |= {k for k in ("key11", "key12", "key44", "mod2", "mod1", "key6")
                     if self.item(k).property("down")}
            steps.add(self.studio.preview.step)
        self.assertEqual(self.item("previewText").property("text"), "Hi you[Ctrl+C]")
        self.assertEqual(seen, {"key11", "key12", "key44", "mod2", "mod1", "key6"})
        self.assertEqual(steps, {-1, 0, 1})
        self.assertEqual((self.studio.preview.playing, self.studio.preview.keysDown), (False, []))
        self.click("replay", 300)
        self.assertEqual(self.item("previewText").property("text"), "Hi you[Ctrl+C]")
        self.click("slow", 200)
        self.assertTrue(self.studio.preview.playing)
        self.assertIn(self.item("previewText").property("text"), ("", "H", "Hi"))
        self.click("closePreview")
        self.assertFalse(self.studio.preview.open)
        self.assertEqual(self.steps()[1]["strokes"], [[1, 6]])

    def test_editing_ends_the_preview(self):
        self.click("preview", 30)
        self.assertTrue(self.studio.preview.open)
        self.click("key4")
        self.assertFalse(self.studio.preview.open)
        self.assertEqual(self.steps()[0]["text"], "helloa")
        self.click("addKeys")
        self.assertFalse(self.item("preview").isEnabled())

    # ---- the Pico

    def test_save_then_the_firmware_types_it(self):
        (self.drive / "code.py").write_bytes(device.OURS["code.py"])
        self.plug_in()
        self.click("editor")
        QTest.keyClick(self.win, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
        self.type(" World?")
        self.assertIn("Nothing saved", self.item("deviceDetail").property("text"))
        QTest.keyClick(self.win, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        self.wait_idle()
        self.assertTrue(self.studio.inSync)
        self.studio.repeat = 2
        self.assertIn("aren't", self.item("deviceDetail").property("text"))
        self.studio.repeat = 1
        self.assertIn("Up to date", self.item("deviceDetail").property("text"))
        pico = fake_pico.Pico()
        self.assertEqual(fake_pico.as_text(pico.run((self.drive / "macro.json").read_text())),
                         "hello World?")

    def test_save_and_test(self):
        (self.drive / "code.py").write_bytes(device.OURS["code.py"])
        self.plug_in()
        pico = fake_pico.Pico()
        for _ in range(2):  # testing the same script again must play again
            self.click("test")
            self.wait_idle()
            self.assertTrue(self.win.findChild(QObject, "testDialog").property("visible"))
            log = pico.run((self.drive / "macro.json").read_text(), "AUTO_RELOAD")
            self.assertEqual(fake_pico.as_text(log), "hello")
            self.assertTrue(self.studio.inSync)
            self.win.findChild(QObject, "testDialog").close()
            QTest.qWait(300)

    def test_foreign_program_needs_a_yes(self):
        (self.drive / "code.py").write_text("print('mine')")
        self.plug_in()
        self.click("save")
        QTest.qWait(300)
        self.assertEqual((self.drive / "code.py").read_text(), "print('mine')")
        overlay = self.win.contentItem().parentItem() or self.win.contentItem()
        self.click(self.item("confirmReplace", overlay))
        self.wait_idle()
        self.assertEqual((self.drive / "code.py").read_bytes(), device.OURS["code.py"])
        kept = list((self.data / "backups").iterdir())
        self.assertEqual([p.read_text() for p in kept], ["print('mine')"])

    def test_first_start_shows_what_is_on_the_pico(self):
        there = macro.default_macro()
        there["steps"] = [{"type": "wait", "ms": 5}]
        device.write("x", there, self.data)
        self.plug_in()
        self.assertEqual(self.studio._macro, there)
        self.assertTrue(self.studio.inSync)

    def test_a_script_from_the_pico_is_added_not_swapped_in(self):
        there = macro.new_macro("My script", steps=[{"type": "text", "text": "from the pico"}])
        device.write("x", there, self.data)
        self.click("key4")
        self.plug_in()
        self.assertEqual(self.steps()[0]["text"], "helloa")
        self.click("load", 60)
        self.assertEqual((self.names(), self.steps()[0]["text"]),
                         (["My script", "My script 2"], "from the pico"))
        self.assertTrue(self.studio.inSync)
        self.assertEqual([x["onPico"] for x in self.studio.scripts], [False, True])
        self.assertFalse(self.studio.canLoad)
        self.click("script0", 60)
        self.assertIn("It has “My script 2” on it", self.item("deviceDetail").property("text"))

    def test_a_pico_with_an_older_program_says_so(self):
        device.write("x", self.studio._macro, self.data)
        (self.drive / "code.py").write_bytes(device.MARKS["code.py"] + b" 2\n")
        self.plug_in()
        self.assertFalse(self.studio.inSync)
        self.assertEqual(self.item("deviceDetail").property("text"), "Save to Pico once to update it")
        self.click("save")
        self.wait_idle()
        self.assertEqual((self.drive / "code.py").read_bytes(), device.OURS["code.py"])
        self.assertTrue(self.studio.inSync)
        self.assertEqual(self.item("deviceDetail").property("text"), "Up to date")

    def test_not_running_next_time(self):
        self.assertFalse(self.item("skip").isEnabled())
        self.plug_in()
        self.assertFalse(self.item("skip").isEnabled())     # nothing on it yet
        self.click("save")
        self.wait_idle()
        self.assertEqual(self.replug(), "hello")
        self.click("key4")      # an unsaved change stays unsaved
        self.click("skip")
        self.wait_idle()
        self.assertTrue(self.studio.skipping)
        self.assertIn("won't run", self.message())
        self.assertFalse(self.studio.inSync)
        self.close()
        self.open()
        self.plug_in()
        self.assertTrue(self.studio.skipping)       # the app remembers, or rather the Pico does
        self.assertEqual(self.replug(), "")
        self.assertFalse(self.studio.skipping)
        self.assertEqual(self.replug(), "hello")
        self.click("skip")
        self.wait_idle()
        self.click("skip")      # changed my mind
        self.wait_idle()
        self.assertEqual((self.studio.skipping, self.replug()), (False, "hello"))

    def test_unplugging(self):
        self.plug_in()
        self.assertTrue(self.item("save").isEnabled())
        self.found = ("bootloader", "/dev/fake")
        self.studio.poll()
        self.assertFalse(self.item("save").isEnabled())
        self.assertIn("BOOTSEL", self.item("deviceDetail").property("text"))
        self.found = ("none", "")
        self.studio.poll()
        self.assertFalse(self.item("save").isEnabled())

    def test_a_failed_save_says_so(self):
        self.plug_in()
        with mock.patch.object(device, "write", side_effect=device.DeviceError("The drive is full")):
            self.click("save")
            self.wait_idle()
        self.assertEqual(self.win.findChild(QObject, "toast").property("message"), "The drive is full")
        self.assertFalse(self.studio.inSync)


if __name__ == "__main__":
    unittest.main()
