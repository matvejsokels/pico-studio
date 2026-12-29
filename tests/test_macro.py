import json
import random
import re
import tempfile
import unittest
from pathlib import Path

from picostudio import keys, library, macro, preview, settings, simulate


class Format(unittest.TestCase):
    def test_round_trip(self):
        m = macro.default_macro()
        m["steps"] += [{"type": "keys", "strokes": [[1, 6], [0, 6], [0, 6]], "together": False, "hold": 5,
                        "repeat": 2},
                       {"type": "wait", "ms": 9}, {**macro.new_step("mouse"), "action": "move", "x": 7}]
        m.update(name="Æble", layout="dk")
        self.assertEqual(macro.loads(macro.dumps(m, test="abcd1234", skip="1", skip_plug="2")), m)

    def test_rejects_nonsense(self):
        good = macro.default_macro()
        bad = [None, [], {}, {**good, "version": 2}, {**good, "steps": 3}, {**good, "repeat": 0},
               {**good, "repeat": True}, {**good, "enabled": 1}, {**good, "key_delay": 1.5},
               {**good, "steps": [5]}, {**good, "steps": [{"type": "x"}]},
               {**good, "steps": [{"type": ["x"]}]}, {**good, "steps": [{"type": "text", "text": 4}]},
               *({**good, "steps": [{"type": "keys", **step}]} for step in (
                   {"codes": [1]}, {"codes": [[4]]}, {"codes": 4}, {"media": 1}, {"mods": 256},
                   {"strokes": 4}, {"strokes": [4]}, {"strokes": [[0, 0]]}, {"strokes": [[0, 1]]},
                   {"strokes": [[0, 4.0]]}, {"strokes": [[True, 4]]}, {"strokes": [[256, 4]]},
                   {"strokes": [[0, 4, 5]]}, {"strokes": [[0, macro.MEDIA + 1]]},
                   {"strokes": [[0, 4]] * 201}, {"strokes": [[0, 4]], "together": True},
                   {"strokes": [[0, 4], [0, 4]], "together": True},
                   {"strokes": [[0, 4], [0, macro.MEDIA + 0xE2]], "together": True},
                   {"strokes": [[0, 4], [0, 5]], "together": 1})),
               {**good, "layout": "xx"}, {**good, "layout": []}, {**good, "name": 4},
               *({**good, "steps": [{"type": "mouse", "action": "click", **step}]} for step in (
                   {"action": "jump"}, {"action": None}, {"button": 3}, {"button": True}, {"up": 1},
                   {"x": 10001}, {"y": -1}, {"amount": 0}, {"button": [1]})),
               {**good, "steps": [{"type": "wait", "ms": -1}]},
               *({**good, "steps": [{"type": t} for t in kinds.split()]} for kinds in (
                   "loop", "end", "end loop", "loop loop end end", "loop end end", "loop end loop")),
               {**good, "steps": [{"type": "loop", "repeat": 0}, {"type": "end"}]}]
        for value in bad:
            with self.subTest(value), self.assertRaises(macro.MacroError):
                macro.loads(json.dumps(value))
        for data in (b"", b"\xff\xfe", b"{", b"9" * 5000, b"[" * 100_000):
            with self.assertRaises(macro.MacroError):
                macro.loads(data)

    def test_scripts_from_before_keys_could_repeat(self):
        def strokes(**old):
            m = {**macro.default_macro(), "steps": [{"type": "keys", "hold": 20, "repeat": 1, **old}]}
            step = macro.loads(json.dumps(m))["steps"][0]
            self.assertEqual(set(step), set(macro.new_step("keys")))
            return step["strokes"]
        self.assertEqual(strokes(mods=0, codes=[9, 12, 21, 8], media=0), [[0, 9], [0, 12], [0, 21], [0, 8]])
        self.assertEqual(strokes(mods=8, codes=[], media=0), [[8, 0]])
        self.assertEqual(strokes(mods=5, codes=[23], media=0), [[5, 23]])
        self.assertEqual(strokes(mods=0, codes=[], media=0xE9), [[0, macro.MEDIA + 0xE9]])
        self.assertEqual(strokes(mods=0, codes=[], media=0), [])

    lang = "us"

    def test_keycaps_in_other_layouts(self):
        self.lang = "de"
        step = {**macro.new_step("keys"), "strokes": [[0, 0x1C], [1, 0x1C], [0, 0x2D], [64, 0x14], [2, 0x1F]]}
        self.assertEqual([c["label"] for c in macro.caps(step, "de")], ["z", "Ctrl", "Z", "ß", "@", '"'])
        self.assertEqual([c["label"] for c in macro.caps(step, "us")],
                         ["y", "Ctrl", "Y", "-", "Right Alt", "Q", "@"])

    def test_switching_layout_keeps_what_is_typed(self):
        m = macro.default_macro()
        m["steps"] = [{**macro.new_step("keys"), "strokes": [[0, 0x1D], [1, 0x1D], [32, 0x1D], [2, 0x1F],
                                                             [0, 0x28], [8, 0], [0, macro.MEDIA + 0xE9]]}]
        before = [c["label"] for c in macro.caps(m["steps"][0], "us")]
        strokes = [list(s) for s in m["steps"][0]["strokes"]]
        macro.relayout(m, "de")
        self.assertEqual(before, ["z", "Ctrl", "Z", "Z", "@", "Enter", "Super", "Volume Up"])
        self.assertEqual([c["label"] for c in macro.caps(m["steps"][0], "de")], before)
        self.assertEqual(m["steps"][0]["strokes"][:4], [[0, 0x1C], [1, 0x1C], [32, 0x1C], [64, 0x14]])
        macro.relayout(m, "us")
        self.assertEqual(m["steps"][0]["strokes"], strokes)

    def test_only_characters_that_differ_are_sent(self):
        m = {**macro.new_macro(layout="de"), "steps": [{"type": "text", "text": "Zoo äz"}]}
        sent = json.loads(macro.dumps(m))
        self.assertEqual({c: sent["keymap"].get(c) for c in "Zzäo "},
                         {"Z": [[2, 28]], "z": [[0, 28]], "ä": [[0, 52]], "o": None, " ": None})
        m["layout"] = "us"
        self.assertNotIn("keymap", json.loads(macro.dumps(m)))

    def test_accents_typed_as_two_characters(self):
        m = {**macro.new_macro(layout="dk"), "steps": [{"type": "text", "text": "a\u030a e\u0301"}]}
        self.assertEqual(macro.loads(macro.dumps(m))["steps"][0]["text"], "å é")

    def test_keycaps(self):
        def shown(together, *strokes):
            step = {**macro.new_step("keys"), "strokes": [list(s) for s in strokes], "together": together}
            return "".join(c["label"] + ("+" if c["joined"] else " ") for c in macro.caps(step, self.lang)).strip()
        self.assertEqual(shown(False, (0, 9), (0, 9), (2, 9), (32, 0x1E), (0, 0x28)), "f f F ! Enter")
        self.assertEqual(shown(False, (5, 23), (2, 0x2B), (8, 0)), "Ctrl+Alt+T Shift+Tab Super")
        self.assertEqual(shown(False, (2, macro.MEDIA + 0xE9), (0, 0x2C)), "Shift+Volume Up Space")
        self.assertEqual(shown(True, (1, 4), (0, 0x2C)), "Ctrl+A+Space")

    def test_problems(self):
        m = macro.default_macro()
        self.assertEqual(macro.problems(m), [])
        m["steps"] = [{"type": "text", "text": "labrīt 🙂"}, macro.new_step("keys"),
                      macro.new_step("text"), macro.new_step("wait")]
        found = dict(macro.problems(m))
        self.assertEqual(set(found), {0, 1, 2})
        self.assertIn("ī", found[0])
        self.assertIn("ī", dict(macro.problems({**m, "layout": "dk"}))[0])
        self.assertNotIn("ī", dict(macro.problems({**m, "layout": "lv"}))[0])
        m["steps"] = []
        self.assertEqual(macro.problems(m)[0][0], -1)
        m["steps"] = [{"type": "text", "text": "x" * 4000}] * 7
        self.assertIn("too long", macro.problems(m)[0][1])


def steps(letters):
    """Steps from a drawing: "a(bc)" is a, then a loop with b and c in it."""
    return [{"type": "loop", "repeat": 3} if c == "(" else {"type": "end"} if c == ")"
            else {"type": "text", "text": c} for c in letters]


def drawn(steps):
    return "".join({"loop": "(", "end": ")"}.get(s["type"]) or s["text"] for s in steps)


class Loops(unittest.TestCase):
    def moved(self, letters, row, by):
        """The same drawing after moving one step, or None if it can't move that way."""
        s = steps(letters)
        other = macro.passes(s, row, by)
        if other is None:
            return None
        first, last = macro.moves_with(s, row)
        block, there = s[first:last + 1], s[other[0]:other[1] + 1]
        start, end = min(first, other[0]), max(last, other[1])
        return drawn(s[:start] + (there + block if by > 0 else block + there) + s[end + 1:])

    def test_which_loop_a_step_is_in(self):
        s = steps("a(bc)d()")
        self.assertEqual([macro.loop_of(s, i) for i in range(len(s))],
                         [None, (1, 4), (1, 4), (1, 4), (1, 4), None, (6, 7), (6, 7)])
        self.assertEqual([macro.number(s, i) for i in range(len(s))], [1, 2, 3, 4, 5, 5, 6, 7])

    def test_steps_go_in_and_out(self):
        self.assertEqual(self.moved("a(b)c", 0, 1), "(ab)c")
        self.assertEqual(self.moved("(ab)c", 1, -1), "a(b)c")
        self.assertEqual(self.moved("(ab)c", 2, 1), "(a)bc")
        self.assertEqual(self.moved("(a)bc", 3, -1), "(ab)c")
        self.assertEqual((self.moved("ab", 0, -1), self.moved("ab", 1, 1)), (None, None))

    def test_a_loop_moves_as_a_whole(self):
        self.assertEqual(self.moved("(ab)c", 0, 1), "c(ab)")
        self.assertEqual(self.moved("c(ab)", 1, -1), "(ab)c")
        self.assertEqual(self.moved("(ab)(cd)e", 0, 1), "(cd)(ab)e")
        self.assertEqual(self.moved("(ab)(cd)e", 4, -1), "(cd)(ab)e")
        self.assertEqual((self.moved("(ab)", 0, -1), self.moved("(ab)", 0, 1)), (None, None))

    def test_the_end_changes_what_is_in_it(self):
        self.assertEqual(self.moved("(a)bc", 2, 1), "(ab)c")
        self.assertEqual(self.moved("(ab)c", 3, -1), "(a)bc")
        self.assertEqual((self.moved("()", 1, -1), self.moved("(a)(b)", 2, 1)), (None, None))

    def test_no_series_of_moves_breaks_anything(self):
        rng = random.Random(1)
        for start in ("ab(cd)e(f)", "()()a", "(abc)", "(a)(b)(c)"):
            now = start
            for _ in range(400):
                row, by = rng.randrange(len(now)), rng.choice((-1, 1))
                then = self.moved(now, row, by)
                if then is None:
                    continue
                self.assertEqual(sorted(then), sorted(now))
                macro._check_loops(steps(then))
                now = then

    def test_an_empty_loop_is_a_problem(self):
        m = {**macro.new_macro(), "steps": steps("a(b)()")}
        self.assertEqual([row for row, _ in macro.problems(m)], [4])
        self.assertEqual(macro.loads(json.dumps(m)), m)     # but it can be kept

    def test_time(self):
        m = {**macro.new_macro(), "start_delay": 0, "repeat": 2, "steps": [
            {"type": "wait", "ms": 1}, {"type": "loop", "repeat": 10}, {"type": "wait", "ms": 100},
            {"type": "end"}, {"type": "wait", "ms": 5}]}
        self.assertEqual(macro.estimate_ms(m), 2 * (1 + 10 * 100 + 5))


class RealKeys(unittest.TestCase):
    NAMES = {  # names in linux/input-event-codes.h that differ from ours
        "Backspace": "BACKSPACE", "Caps Lock": "CAPSLOCK", "Print Screen": "SYSRQ",
        "Scroll Lock": "SCROLLLOCK", "Page Up": "PAGEUP", "Page Down": "PAGEDOWN",
        "Num Lock": "NUMLOCK", "Num /": "KPSLASH", "Num *": "KPASTERISK", "Num -": "KPMINUS",
        "Num +": "KPPLUS", "Num Enter": "KPENTER", "Num .": "KPDOT", "ISO \\": "102ND",
        "Menu": "COMPOSE", "`": "GRAVE", "-": "MINUS", "=": "EQUAL", "[": "LEFTBRACE",
        "]": "RIGHTBRACE", "\\": "BACKSLASH", ";": "SEMICOLON", "'": "APOSTROPHE", ",": "COMMA",
        ".": "DOT", "/": "SLASH", "Ctrl": "LEFTCTRL", "Shift": "LEFTSHIFT", "Alt": "LEFTALT",
        "Super": "LEFTMETA", "Right Ctrl": "RIGHTCTRL", "Right Shift": "RIGHTSHIFT",
        "Right Alt": "RIGHTALT", "Right Super": "RIGHTMETA", "Volume Down": "VOLUMEDOWN",
        "Volume Up": "VOLUMEUP", "Play / Pause": "PLAYPAUSE", "Previous Track": "PREVIOUSSONG",
        "Next Track": "NEXTSONG", "Stop": "STOPCD", "Brightness Down": "BRIGHTNESSDOWN",
        "Brightness Up": "BRIGHTNESSUP", "Calculator": "CALC", "Browser Home": "HOMEPAGE"}

    def test_every_key_matches_the_linux_header(self):
        header = Path("/usr/include/linux/input-event-codes.h")
        if not header.exists():
            self.skipTest("Linux headers aren't installed")
        numbers = {n: int(v) for n, v in re.findall(r"^#define KEY_(\w+)\s+(\d+)\b", header.read_text(), re.M)}
        expected = {}
        for kind, names in (("key", keys.KEYS), ("mod", keys.MODS), ("media", keys.MEDIA)):
            for code, name in names.items():
                known = self.NAMES.get(name) or re.sub(r"^Num (?=\d)", "KP", name).upper()
                expected[numbers[known]] = (kind, code)
        self.assertEqual(keys.SCAN, expected)


    def test_windows_numbers(self):
        """Its numbers are the ones keyboards send (set 1), plus 0x100 for keys sent with E0."""
        some = {0x01: "Esc", 0x10: "Q", 0x1C: "Enter", 0x2A: "Shift", 0x36: "Right Shift", 0x39: "Space",
                0x3A: "Caps Lock", 0x3B: "F1", 0x44: "F10", 0x57: "F11", 0x58: "F12", 0x56: "ISO \\",
                0x45: "Pause", 0x145: "Num Lock", 0x46: "Scroll Lock", 0x137: "Print Screen",
                0x47: "Num 7", 0x147: "Home", 0x52: "Num 0", 0x152: "Insert", 0x53: "Num .", 0x153: "Delete",
                0x4B: "Num 4", 0x14B: "Left", 0x35: "/", 0x135: "Num /", 0x11C: "Num Enter",
                0x1D: "Ctrl", 0x11D: "Right Ctrl", 0x38: "Alt", 0x138: "Right Alt", 0x15B: "Super",
                0x15C: "Right Super", 0x15D: "Menu", 0x64: "F13", 0x6E: "F23", 0x76: "F24",
                0x120: "Mute", 0x130: "Volume Up", 0x12E: "Volume Down", 0x122: "Play / Pause"}
        names = {"key": keys.KEYS, "mod": keys.MODS, "media": keys.MEDIA}
        for number, name in some.items():
            kind, code = keys.real_key(number, windows=True)
            self.assertEqual(names[kind][code], name, hex(number))
        found = [k for n in range(0x200) if (k := keys.real_key(n, windows=True)) and n != 0x136]
        self.assertEqual(len(found), len(set(found)))
        missing = {names[kind][code] for kind, code in set(keys.SCAN.values()) - set(found)}
        self.assertEqual(missing, {"Brightness Down", "Brightness Up"})     # not sent as keys there
        self.assertIsNone(keys.real_key(0, windows=True))


class Board(unittest.TestCase):
    def test_every_key_is_on_the_keyboard_once(self):
        for ident, _ in keys.layout_names():
            for kind, names in (("key", keys.KEYS), ("mod", keys.MODS), ("media", keys.MEDIA)):
                codes = [k["code"] for k in keys.board(ident) if k["kind"] == kind]
                self.assertEqual(sorted(codes), sorted(names))

    def test_keys_do_not_overlap_or_stick_out(self):
        for board in (keys.board("us"), keys.board("dk")):
            for i, a in enumerate(board):
                self.assertLessEqual(a["x"] + a["w"], keys.BOARD_WIDTH + 1e-6)
                for b in board[i + 1:]:
                    apart = (a["x"] + a["w"] <= b["x"] + 1e-6 or b["x"] + b["w"] <= a["x"] + 1e-6
                             or a["y"] + a["h"] <= b["y"] + 1e-6 or b["y"] + b["h"] <= a["y"] + 1e-6)
                    self.assertTrue(apart, (a["name"], b["name"]))

    def test_plain_text_can_be_clicked(self):
        for ident, _ in keys.layout_names():
            lang = keys.layout(ident)
            reachable = {c for k in keys.board(ident) for c, ok in zip(k["levels"], k["typeable"]) if ok}
            single = {c for c, strokes in lang.chars.items() if len(strokes) == 1}
            self.assertLessEqual(single, reachable, ident)

    def test_firmware_uses_the_same_characters(self):
        space = {}
        exec("\n".join(line for line in simulate.FIRMWARE.read_text().splitlines()
                       if line.startswith(("PLAIN", "SHIFTED"))), space)
        self.assertEqual((space["PLAIN"], space["SHIFTED"]), (keys.PLAIN, keys.SHIFTED))
        us = {c: ((mods, 4 + i),) for mods, row in ((0, keys.PLAIN), (2, keys.SHIFTED))
              for i, c in enumerate(row) if c != "\0"}
        self.assertEqual(keys.layout("us").chars, us)


class Preview(unittest.TestCase):
    def shown(self, *steps, **settings):
        events, cut = preview.timeline({**macro.new_macro(steps=steps), **settings})
        self.assertFalse(cut)
        self.assertEqual(events[-1][3], frozenset())
        self.assertEqual([e[0] for e in events], sorted(e[0] for e in events))
        self.assertEqual([e[1] for e in events], sorted(e[1] for e in events))
        return "".join(e[4] for e in events)

    def test_shows_what_will_be_typed(self):
        press, mouse = macro.new_step("keys"), macro.new_step("mouse")
        self.assertEqual(self.shown(
            {"type": "text", "text": "Hi there!!\n"},
            {**press, "strokes": [[8, 0], [5, 23], [2, 9], [0, 0x28], [0, macro.MEDIA + 0xE9], [2, 0]]},
            {**mouse, "repeat": 2}, {**mouse, "action": "move", "x": 2500},
            {**mouse, "action": "scroll", "amount": 1, "up": True}),
            "Hi there!![Enter][Super][Ctrl+Alt+T]F[Enter][Volume Up][Shift]"
            "[Left click][Left click][Mouse to 25%, 50%][Scroll up]")

    def test_loops(self):
        self.assertEqual(self.shown(*steps("a(bc)d")), "abcbcbcd")
        many = [{"type": "loop", "repeat": 1000}, *[{"type": "wait", "ms": 1}] * 5, {"type": "end"}]
        self.assertEqual(self.shown(*many, {"type": "text", "text": "x"}), "x")

    def test_every_character_of_every_layout(self):
        for ident, _ in keys.layout_names():
            text = "".join(c for c in keys.layout(ident).chars if c not in "\n\t")
            for part in (text, text[::-1]):
                self.assertEqual(self.shown({"type": "text", "text": part}, layout=ident), part, ident)

    def test_a_huge_script_is_cut_short_quickly(self):
        events, cut = preview.timeline({**macro.new_macro(steps=[
            {**macro.new_step("keys"), "strokes": [[0, 4]] * 200, "repeat": 1000}]), "repeat": 100})
        self.assertTrue(cut)
        self.assertGreater(len(events), preview.LIMIT / 3)


class Files(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "x.json"

    def test_there_and_back(self):
        m = {**macro.new_macro("Labrīt", "lv"), "steps": steps("ā(b)")}
        library.export_file(self.path, m)
        self.assertEqual(library.import_file(self.path), m)

    def test_the_file_on_the_pico_works_too(self):
        m = {**macro.new_macro("On it", "de"), "steps": steps("zy")}
        self.path.write_bytes(macro.dumps(m, test="abcd1234", skip="abcd1234", skip_plug="1"))
        self.assertEqual(library.import_file(self.path), m)

    def test_other_files_are_refused(self):
        for data in (b"", b"hello", b"{}", b"\x89PNG\r\n", b"[" * 100_000, b" " * (library.MAX_FILE + 1)):
            self.path.write_bytes(data)
            with self.assertRaises(macro.MacroError):
                library.import_file(self.path)

    def test_strange_names(self):
        self.path.write_text(json.dumps({**macro.new_macro(), "name": " a\n\tb " + "x" * 90}))
        self.assertEqual(library.import_file(self.path)["name"], "a b " + "x" * 55)
        for name, file in (("Say hello", "Say hello.json"), ("a/b\\c: d?", "a-b-c- d-.json"),
                           ("..", "Script.json"), ("Æ", "Æ.json"), ("../../x", "-..-x.json")):
            self.assertEqual(library.file_name(name), file)


class HowItLooks(unittest.TestCase):
    def test_remembered_and_forgiving(self):
        with tempfile.TemporaryDirectory() as folder:
            now = settings.Settings(folder)
            self.assertEqual(now.values, settings.DEFAULTS)
            now.set("light", True)
            now.set("accent", "blue")
            self.assertEqual(settings.Settings(folder).values, {"light": True, "accent": "blue"})
            for text, values in (("{", {}), ("[]", {}), ('{"light": 1, "accent": null, "x": 2}', {}),
                                 ('{"light": 5, "accent": "teal"}', {"accent": "teal"})):
                now.path.write_text(text)
                self.assertEqual(settings.Settings(folder).values, {**settings.DEFAULTS, **values})


class Scripts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "data"

    def test_save_and_load(self):
        lib = library.Library(self.folder)
        self.assertTrue(lib.fresh)
        lib.scripts = [macro.new_macro("One"), macro.new_macro("To", "dk")]
        lib.current = 1
        lib.save()
        again = library.Library(self.folder)
        self.assertEqual((again.scripts, again.current, again.fresh), (lib.scripts, 1, False))

    def test_the_old_single_draft_is_taken_over(self):
        self.folder.mkdir()
        old = {**macro.default_macro(), "steps": [{"type": "text", "text": "mine"}]}
        del old["name"], old["layout"]
        (self.folder / "draft.json").write_text(json.dumps(old))
        for _ in range(2):
            lib = library.Library(self.folder)
            self.assertEqual([s["steps"][0]["text"] for s in lib.scripts], ["mine"])
            self.assertFalse(lib.fresh)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["draft.old.json", "scripts.json"])

    def test_damage_costs_as_little_as_possible(self):
        self.folder.mkdir()
        path = self.folder / "scripts.json"
        good = macro.new_macro("Good")
        for text, names in (("{oops", ["My script"]), ("[]", ["My script"]), ('{"scripts":4,"current":0}', ["My script"]),
                            (json.dumps({"scripts": [{"bad": 1}, good], "current": 9}), ["Good"])):
            path.write_text(text)
            self.assertEqual([s["name"] for s in library.Library(self.folder).scripts], names)
            self.assertEqual((self.folder / "scripts.damaged.json").read_text(), text)

    def test_names(self):
        lib = library.Library(self.folder)
        lib.scripts = [macro.new_macro(n) for n in ("A", "A 2", "x" * 60)]
        self.assertEqual((lib.free_name("B"), lib.free_name("A")), ("B", "A 3"))
        self.assertEqual(lib.free_name("x" * 60), "x" * 58 + " 2")


if __name__ == "__main__":
    unittest.main()
