import json
import string
import unittest
from unittest import mock

from fake_pico import Pico, as_text
from picostudio import keys, macro


def script(*steps, **settings):
    m = macro.default_macro()
    m.update(settings, steps=[{**macro.new_step(s["type"]), **s} for s in steps])
    return m


def reports(log):
    return [(e.device, e.value) for e in log if e.device != "sleep"]


def sleeps(log):
    return [e.value for e in log if e.device == "sleep"]


class Typing(unittest.TestCase):
    def test_every_printable_character(self):
        text = string.digits + string.ascii_letters + string.punctuation + " \t\n"
        for delay in (0, 5):
            m = script({"type": "text", "text": text}, key_delay=delay)
            self.assertEqual(as_text(Pico().run(macro.dumps(m).decode())), text)

    def test_awkward_sequences(self):
        for text in ("hello", "aAaA", "AAaa!!11", "Hello, World!\n\n", '""\'\'', "aa  bb"):
            m = script({"type": "text", "text": text})
            self.assertEqual(as_text(Pico().run(macro.dumps(m).decode())), text)

    def test_every_pair_of_characters(self):
        chars = [c for c in string.printable if c in keys.layout("us").chars]
        text = "".join(a + b for a in chars for b in chars)
        m = script(*[{"type": "text", "text": text[i:i + 4000]} for i in range(0, len(text), 4000)])
        self.assertEqual(as_text(Pico().run(json.dumps(m))), text)

    def test_shift_never_changes_in_the_same_report_as_a_held_key(self):
        log = reports(Pico().run(macro.dumps(script({"type": "text", "text": "aBcD!1"})).decode()))
        for (_, a), (_, b) in zip(log, log[1:]):
            if a[0] != b[0]:
                self.assertTrue(not any(a[2:]) or not any(b[2:]))

    def test_everything_released_at_the_end(self):
        log = reports(Pico().run(macro.dumps(script({"type": "keys", "strokes": [[9, 4]]})).decode()))
        self.assertEqual(dict(log), {"kbd": bytes(8), "media": bytes(2), "mouse": bytes(4)})

    def test_busy_usb_loses_nothing(self):
        m = macro.dumps(script({"type": "text", "text": "hello"})).decode()
        self.assertEqual(as_text(Pico().run(m, failures=20)), "hello")


class Keys(unittest.TestCase):
    def test_combo_hold_and_repeat(self):
        m = script({"type": "keys", "strokes": [[5, 0x4C], [0, 0x3A]], "together": True,
                    "hold": 30, "repeat": 2},
                   start_delay=0)
        log = Pico().run(macro.dumps(m).decode())
        down = ("kbd", bytes([5, 0, 0x4C, 0x3A, 0, 0, 0, 0]))
        up = ("kbd", bytes(8))
        self.assertEqual([(e.device, e.value) for e in log[:6]], [down, ("sleep", 0.03), up] * 2)

    def test_a_word_with_repeats_in_one_step(self):
        word = [[0, 4 + keys.PLAIN.index(c)] for c in "firefoxx"] + [[2, 4], [0, 0x28]]
        for hold in (0, 20):
            m = script({"type": "keys", "strokes": word, "hold": hold, "repeat": 2})
            self.assertEqual(as_text(Pico().run(macro.dumps(m).decode())), "firefoxxA\n" * 2)

    def test_modifiers_on_their_own_and_with_media(self):
        m = script({"type": "keys", "strokes": [[8, 0], [2, macro.MEDIA + 0xE9], [1, 6]], "hold": 0})
        log = reports(Pico().run(macro.dumps(m).decode()))
        up = ("kbd", bytes(8))
        self.assertEqual(log[:9], [
            ("kbd", bytes([8] + [0] * 7)), up,
            ("kbd", bytes([2] + [0] * 7)), ("media", b"\xe9\0"), ("media", b"\0\0"), up,
            ("kbd", bytes([1, 0, 6, 0, 0, 0, 0, 0])), up, up])

    def test_media(self):
        for code in keys.MEDIA:
            step = {"type": "keys", "strokes": [[0, macro.MEDIA + code]]}
            log = [r for r in reports(Pico().run(macro.dumps(script(step)).decode()))
                   if r[0] == "media"]
            self.assertEqual(log[0], ("media", code.to_bytes(2, "little")))
            self.assertEqual(log[1], ("media", bytes(2)))

    def test_order_wait_and_repeat(self):
        m = script({"type": "text", "text": "a"}, {"type": "wait", "ms": 700},
                   {"type": "text", "text": "b"}, repeat=2, start_delay=250)
        log = Pico().run(macro.dumps(m).decode())
        self.assertEqual(sleeps(log), [0.25, 0.7, 0.7])
        self.assertEqual(as_text(log), "abab")


class Loops(unittest.TestCase):
    A, B, C = ({"type": "text", "text": c} for c in "abc")
    END = {"type": "end"}

    def test_playing_steps_again(self):
        def loop(times):
            return {"type": "loop", "repeat": times}
        for steps, wanted in (
                ([self.A, loop(3), self.B, self.END, self.C], "abbbc"),
                ([loop(1), self.A, self.END], "a"),
                ([loop(2), self.A, self.B, self.END, loop(3), self.C, self.END], "ababccc"),
                ([loop(5), self.END, self.A], "a")):
            for repeat in (1, 2):
                log = Pico().run(macro.dumps(script(*steps, repeat=repeat)))
                self.assertEqual(as_text(log), wanted * repeat)

    def test_every_event_knows_its_step(self):
        log = Pico().run(macro.dumps(script(self.A, {"type": "loop", "repeat": 2}, self.B, self.END, self.C)))
        seen = [e.step for e in log if e.device == "kbd" and any(e.value[2:])]
        self.assertEqual(seen, [0, 2, 2, 4])
        self.assertEqual(log[-1].step, -1)

    def test_caps_lock_in_a_loop(self):
        caps = {"type": "keys", "strokes": [[0, 0x39]]}
        for on in (False, True):
            pico = Pico(caps=on)
            log = pico.run(macro.dumps(script({"type": "loop", "repeat": 4}, self.A, caps, self.END)))
            self.assertEqual((as_text(log, on), pico.caps), ("aAaA", on))


class WhenItRuns(unittest.TestCase):
    def setUp(self):
        self.pico = Pico()
        self.macro = script({"type": "text", "text": "hi"})

    def go(self, reason, test_id="", skip="", **changes):
        return as_text(self.pico.run(
            macro.dumps({**self.macro, **changes}, test=test_id, skip=skip), reason))

    def test_plugging_in_types_and_saving_does_not(self):
        self.assertEqual(self.go("STARTUP"), "hi")
        self.assertTrue(self.pico.reloaded)
        self.assertEqual(self.go("SUPERVISOR_RELOAD"), "")
        self.assertFalse(self.pico.reloaded)
        self.assertEqual(self.go("AUTO_RELOAD"), "")
        self.assertTrue(self.pico.autoreload)

    def test_a_test_plays_exactly_once(self):
        self.assertEqual(self.go("AUTO_RELOAD", "abcd1234"), "hi")
        self.assertEqual(self.go("SUPERVISOR_RELOAD", "abcd1234"), "")
        self.assertEqual(self.go("AUTO_RELOAD", "abcd1234"), "")
        self.assertEqual(self.go("AUTO_RELOAD", "ffff0000"), "hi")

    def test_test_id_seen_at_plug_in_does_not_play_again(self):
        self.assertEqual(self.go("STARTUP", "abcd1234"), "hi")
        self.assertEqual(self.go("AUTO_RELOAD", "abcd1234"), "")

    def test_switched_off(self):
        self.assertEqual(self.go("STARTUP", enabled=False), "")
        self.assertEqual(self.go("AUTO_RELOAD", "abcd1234", enabled=False), "hi")

    def test_bad_or_missing_file_types_nothing(self):
        for data in (None, "", "{", "[]", '{"steps":5}', '{"test":7}'):
            for reason in ("STARTUP", "AUTO_RELOAD"):
                self.assertEqual(as_text(self.pico.run(data, reason)), "")


    def test_skipping_the_next_time_only(self):
        self.assertEqual(self.go("AUTO_RELOAD", skip="5555aaaa"), "")   # just saved: nothing yet
        self.assertEqual(self.go("AUTO_RELOAD", "abcd1234", skip="5555aaaa"), "hi")     # tests still work
        self.assertEqual(self.go("STARTUP", skip="5555aaaa"), "")
        self.assertTrue(self.pico.autoreload)
        self.assertEqual(self.go("STARTUP", skip="5555aaaa"), "hi")
        self.assertEqual(self.go("STARTUP", skip="5555aaaa"), "hi")
        self.assertEqual(self.go("STARTUP", skip="6666bbbb"), "")       # asked for again
        self.assertEqual(self.go("STARTUP"), "hi")

    def test_memory_is_only_written_when_something_changes(self):
        class Counting(bytearray):
            writes = 0

            def __setitem__(self, key, value):
                Counting.writes += 1
                super().__setitem__(key, value)
        self.pico.nvm = Counting(self.pico.nvm)
        for _ in range(5):
            self.go("STARTUP", "abcd1234", skip="5555aaaa")
            self.go("SUPERVISOR_RELOAD", "abcd1234", skip="5555aaaa")
        self.assertEqual(Counting.writes, 2)


class CapsLock(unittest.TestCase):
    TEXT = "Hello, World! aAbB 1!"

    def play(self, *steps, caps=True, reason="STARTUP", pico=None, toggles=(), **settings):
        pico = pico or Pico(caps=caps)
        before = pico.caps
        self.tests = getattr(self, "tests", 0) + 1
        test = "" if reason == "STARTUP" else f"{self.tests:08x}"
        data = macro.dumps(script(*steps, **settings), test=test)
        log = pico.run(data, reason)
        self.assertTrue(pico.reloaded)
        self.took = pico.now
        pico.run(data, "SUPERVISOR_RELOAD", toggles=toggles)    # it restarts, then waits
        self.assertFalse(pico.reloaded)
        return as_text(log, before), pico

    def test_text_is_right_and_caps_lock_is_put_back(self):
        for settings in ({}, {"key_delay": 10}, {"repeat": 3}, {"start_delay": 0}):
            for caps in (False, True):
                text, pico = self.play({"type": "wait", "ms": 20}, {"type": "text", "text": self.TEXT},
                                       caps=caps, **settings)
                self.assertEqual((text, pico.caps), (self.TEXT * settings.get("repeat", 1), caps))

    def test_press_steps_too(self):
        word = [[2, 11], [0, 12]]
        text, pico = self.play({"type": "keys", "strokes": word, "repeat": 3})
        self.assertEqual((text, pico.caps), ("Hi" * 3, True))

    def test_scripts_that_press_caps_lock_themselves(self):
        caps_key = {"type": "keys", "strokes": [[0, 0x39]]}
        for caps in (False, True):
            text, pico = self.play({"type": "text", "text": "ab"}, caps_key, {"type": "text", "text": "ab"},
                                   caps_key, {"type": "text", "text": "ab"}, caps=caps)
            self.assertEqual((text, pico.caps), ("abABab", caps))
            text, pico = self.play({"type": "text", "text": "ab"}, caps_key, caps=caps)
            self.assertEqual((text, pico.caps), ("ab", not caps))

    def test_computers_that_never_mention_caps_lock(self):
        pico = Pico(has_lights=False)
        text, _ = self.play({"type": "text", "text": self.TEXT}, pico=pico)
        self.assertEqual((text, sum(0x39 in e.value[2:] for e in pico.events if e.device == "kbd")),
                         (self.TEXT, 0))

    def test_a_computer_that_ignores_the_key_does_not_hang_it(self):
        pico = Pico(caps=True)
        with mock.patch.object(pico, "lights", lambda: b"\x02"):
            text, _ = self.play({"type": "text", "text": "ab"}, pico=pico)
        self.assertLess(self.took, 3000)

    def test_caps_lock_pressed_while_the_pico_waits(self):
        pico, on = Pico(caps=False), False
        for i, toggles in enumerate(((900,), (100, 3000), (2000,), (5, 6, 7), ())):
            text, _ = self.play({"type": "text", "text": self.TEXT}, pico=pico, toggles=toggles,
                                reason="AUTO_RELOAD" if i else "STARTUP")
            self.assertEqual(text, self.TEXT)
            on ^= len(toggles) % 2 == 1
            self.assertEqual(pico.caps, on)

    def test_a_script_that_ends_by_pressing_caps_lock(self):
        pico, caps_key = Pico(caps=False), {"type": "keys", "strokes": [[0, 0x39]]}
        for caps in (True, False, True):    # each run leaves it the other way round
            text, _ = self.play({"type": "text", "text": self.TEXT}, caps_key, pico=pico,
                                reason="AUTO_RELOAD")
            self.assertEqual((text, pico.caps), (self.TEXT, caps))

    def test_remembered_between_tests_but_not_between_computers(self):
        pico = Pico(caps=True)
        for reason in ("STARTUP", "AUTO_RELOAD", "AUTO_RELOAD"):
            text, _ = self.play({"type": "text", "text": self.TEXT}, pico=pico, reason=reason)
            self.assertEqual((text, pico.caps), (self.TEXT, True))
        pico.caps = False   # moved to a computer where it's off, which therefore says nothing
        for reason in ("STARTUP", "AUTO_RELOAD"):
            text, _ = self.play({"type": "text", "text": self.TEXT}, pico=pico, reason=reason)
            self.assertEqual((text, pico.caps), (self.TEXT, False))


class Mouse(unittest.TestCase):
    def mouse(self, device="mouse", **step):
        log = Pico().run(macro.dumps(script({"type": "mouse", **step}, key_delay=0)))
        return [e.value for e in log if e.device == device]

    def test_clicks(self):
        up = bytes(4)
        self.assertEqual(self.mouse(action="click"), [bytes((1, 0, 0, 0)), up, up])
        self.assertEqual(self.mouse(action="click", button=2, repeat=2), [bytes((2, 0, 0, 0)), up] * 2 + [up])

    def test_scrolling(self):
        self.assertEqual(self.mouse(action="scroll", amount=2), [bytes((0, 0, 0, 255))] * 2 + [bytes(4)])
        self.assertEqual(self.mouse(action="scroll", amount=1, up=True), [bytes((0, 0, 0, 1)), bytes(4)])

    def test_moving_always_changes_the_position(self):
        for x, y in ((0, 0), (5000, 2500), (10000, 10000), (1, 9999)):
            first, last = self.mouse("pointer", action="move", x=x, y=y)
            self.assertNotEqual(first, last)
            self.assertEqual(last[0], 0)
            for got, wanted in ((last[1:3], x), (last[3:5], y)):
                self.assertAlmostEqual(int.from_bytes(got, "little") / 32767, wanted / 10000, delta=0.0001)

    def test_nothing_is_clicked_if_it_cannot_move(self):
        pico = Pico(pointer=False)
        log = pico.run(macro.dumps(script({"type": "text", "text": "a"}, {"type": "mouse", "action": "move"},
                                          {"type": "mouse", "action": "click"})))
        self.assertEqual({e.value for e in log if e.device == "mouse"}, {bytes(4)})
        self.assertIn("plug it back in", str(pico.messages))


class Estimate(unittest.TestCase):
    def test_matches_what_the_firmware_does(self):
        for delay in (0, 10):
            m = script({"type": "text", "text": "Hello, World! aab"}, {"type": "wait", "ms": 300},
                       {"type": "keys", "strokes": [[1, 4], [0, 4]], "hold": 20, "repeat": 3},
                       {"type": "mouse", "action": "click", "repeat": 2},
                       {"type": "mouse", "action": "move"}, {"type": "loop", "repeat": 3},
                       {"type": "mouse", "action": "scroll"}, {"type": "text", "text": "Aa"}, {"type": "end"},
                       key_delay=delay, repeat=2)
            log = Pico().run(macro.dumps(m).decode())
            real = sum(1000 * e.value if e.device == "sleep" else 8 for e in log)
            self.assertAlmostEqual(macro.estimate_ms(m), real, delta=80)


if __name__ == "__main__":
    unittest.main()
