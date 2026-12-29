import unittest

from picostudio import keys, macro
from picostudio.recording import Recording, describe

ENTER, TAB, BACKSPACE, DOWN, W = 0x28, 0x2B, 0x2A, 0x51, 0x1A


def press(*strokes, **settings):
    return {**macro.new_step("keys"), "strokes": [list(s) for s in strokes], **settings}


def text(value):
    return {"type": "text", "text": value}


def wait(ms):
    return {"type": "wait", "ms": ms}


class Recorder(unittest.TestCase):
    def setUp(self):
        self.time = 5000
        self.rec = Recording()
        self.rec.now = lambda: self.time
        self.rec.start("us")

    def key(self, code, mods=0, typed="", after=100, hold=60):
        """A real key: after ms since the last one came up, held for hold ms."""
        self.time += after
        self.rec.press(("key", code), mods, typed, real=("key", code))
        self.time += hold
        self.rec.release(("key", code))

    def type(self, value, **timing):
        for c in value:
            mods, code = keys.layout("us").chars[c][0]
            self.key(code, mods, "\r" if c == "\n" else c, **timing)

    def finish(self):
        """The steps, checked to be ones that can be saved."""
        steps = self.rec.finish()
        script = macro.new_macro(layout=self.rec.layout, steps=steps)
        self.assertEqual(macro.loads(macro.dumps(script)), script)
        self.assertEqual([p for p in macro.problems(script) if p[0] >= 0], [])
        self.assertFalse(self.rec.open)
        return steps

    def test_text_becomes_one_step(self):
        self.type("Hello, World!\n")
        self.assertEqual(self.finish(), [text("Hello, World!\n")])

    def test_pauses_become_waits(self):
        self.type("ab")
        self.type("c", after=1440)
        self.type("d", after=300)
        self.assertEqual(self.finish(), [text("ab"), wait(1500), text("cd")])

    def test_without_pauses(self):
        self.rec.pauses = False
        self.type("ab")
        self.type("c", after=1440)
        self.assertEqual(self.finish(), [text("abc")])
        self.rec.pauses = True

    def test_waiting_before_the_first_and_after_the_last_key_does_not_count(self):
        self.time += 9000
        self.type("a")
        self.time += 9000
        self.assertEqual(self.finish(), [text("a")])

    def test_shortcuts_and_other_keys(self):
        self.type("hi")
        self.key(4, 1, "\x01")
        self.key(6, 1, "\x03")
        for _ in range(2):
            self.key(DOWN)
        self.key(ENTER, typed="\r")
        self.type("x")
        self.key(TAB, typed="\t")
        self.type("y")
        self.key(TAB, 2, "\t")
        self.key(ENTER, 2, "\r")
        self.assertEqual(self.finish(), [
            text("hi"), press((1, 4), (1, 6), (0, DOWN), (0, DOWN), (0, ENTER)), text("x\ty"),
            press((2, TAB), (2, ENTER))])

    def test_holding_a_key(self):
        self.key(W, typed="w", hold=2004)
        self.key(BACKSPACE, hold=1200)
        self.type("ok")
        self.key(DOWN, hold=900)
        self.key(DOWN)
        self.assertEqual(self.finish(), [
            press((0, W), hold=2000), press((0, BACKSPACE), hold=1200), text("ok"),
            press((0, DOWN), hold=900), press((0, DOWN))])

    def test_keys_that_overlap(self):
        self.rec.press(("key", W), 0, "w", real="w")     # held for three seconds
        self.time += 1000
        self.rec.press(("key", 4), 0, "a", real="a")     # meanwhile
        self.time += 60
        self.rec.release("a")
        self.time += 1940
        self.rec.release("w")
        self.time += 100
        self.type("b")
        self.assertEqual(self.finish(), [press((0, W), hold=3000), text("ab")])

    def test_still_holding_when_it_stops(self):
        self.rec.press(("key", W), 0, "w", real="w")
        self.time += 800
        self.assertEqual(self.finish(), [press((0, W), hold=800)])

    def test_typing_mistakes(self):
        self.type("helo")
        self.key(BACKSPACE, typed="\b")
        self.type("lo")
        self.assertEqual(self.finish(), [text("hello")])
        self.rec.start("us")
        self.type("a\n")
        self.key(BACKSPACE, typed="\b")     # this one isn't taking back a letter
        self.assertEqual(self.finish(), [text("a\n"), press((0, BACKSPACE))])
        self.rec.start("us")
        self.type("a")
        self.type("b", after=1000)
        self.key(BACKSPACE, typed="\b")
        self.type("c", after=2000)
        self.assertEqual([s["type"] for s in self.finish()], ["text", "wait", "text"])

    def test_nothing(self):
        self.assertEqual(self.finish(), [])
        self.rec.start("us")
        self.type("a")
        self.key(BACKSPACE, typed="\b")
        self.assertEqual(self.finish(), [])

    def test_caps_lock_shows_in_the_letters(self):
        self.key(0x39)
        self.key(4, typed="A")
        self.key(5, 2, "b")
        self.key(0x39)
        self.key(4, typed="a")
        self.assertEqual(self.finish(), [text("Aba")])

    def test_modifiers_on_their_own_and_media_keys(self):
        self.rec.tap(8)
        self.time += 700
        self.type("fire")
        self.rec.press(("media", 0xE9), 0)
        self.assertEqual(self.finish(), [press((8, 0)), wait(800), text("fire"),
                                         press((0, macro.MEDIA + 0xE9))])

    def test_clicking_on_screen(self):
        self.rec.click("mod", 8)
        self.assertEqual(self.rec.waitingMods, 8)
        self.time += 900
        self.type("a")          # a real key, so Super was pressed on its own
        self.assertEqual(self.rec.waitingMods, 0)
        self.rec.click("mod", 1)
        self.rec.click("mod", 4)
        self.rec.click("key", 23)
        self.rec.click("mod", 2)
        self.rec.click("key", 4)
        self.rec.click("key", 0x2C)
        self.rec.click("mod", 1)
        self.rec.click("mod", 1)
        self.rec.click("key", 0x39)     # clicking Caps Lock is on purpose
        self.rec.click("mod", 8)
        self.assertEqual(self.finish(), [
            press((8, 0)), wait(1000), text("a"), press((5, 23)), text("A "),
            press((1, 0), (0, 0x39), (8, 0))])

    def test_accents(self):
        self.rec.start("dk")
        lang = keys.layout("dk")
        for char in "éÅñ":
            for i, (mods, code) in enumerate(lang.chars[char]):
                self.key(code, mods, char if len(lang.chars[char]) == 1 else "")
        self.key(4, typed="a")
        self.assertEqual(self.finish(), [text("éÅña")])

    def test_every_character_of_every_layout(self):
        for ident, _ in keys.layout_names():
            lang = keys.layout(ident)
            for with_text in (True, False):
                self.rec.start(ident)
                wanted = "a" + "".join(c for c in lang.chars if len(lang.chars[c]) == 1 or not with_text)
                for c in wanted:
                    for mods, code in lang.chars.get(c, ()):
                        self.key(code, mods, c if with_text and c not in "\n\t" else "")
                got = "".join(s["text"] for s in self.finish())
                if "a" not in lang.chars:
                    wanted = wanted[1:]
                self.assertEqual(got, wanted, (ident, with_text))

    def test_right_alt_is_a_shortcut_where_there_is_no_altgr(self):
        self.key(4, 0x40, "a")
        self.assertEqual(self.finish(), [press((0x40, 4))])

    def test_long_recordings_are_split(self):
        self.type("a" * (macro.MAX_TEXT + 5))
        for _ in range(macro.MAX_STROKES + 5):
            self.key(DOWN)
        steps = self.finish()
        self.assertEqual([len(s.get("text", s.get("strokes"))) for s in steps],
                         [macro.MAX_TEXT, 5, macro.MAX_STROKES, 5])

    def test_what_is_shown_while_recording(self):
        self.type("hi\n")
        self.key(6, 1, after=1440)
        self.key(DOWN, hold=1500)
        self.rec.tap(8)
        self.assertEqual(self.rec.text, "hi[Enter][Wait 1.5 s][Ctrl+C][Down for 1.5 s][Super]")
        self.assertEqual(describe([], "us"), "")

    def test_throwing_it_away(self):
        self.type("secret")
        self.rec.cancel()
        self.assertEqual((self.rec.open, self.rec.text), (False, ""))
        self.rec.start("us")
        self.assertEqual(self.finish(), [])


if __name__ == "__main__":
    unittest.main()
