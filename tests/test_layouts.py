"""Types with the Pico's firmware into the same keyboard library Linux desktops use."""
import json
import os
import unittest
from pathlib import Path

try:
    import make_layouts
    import xkb
except OSError:
    xkb = None
from picostudio import keys, macro, simulate


TABLES = Path(keys.__file__).with_name("layouts.json")


def moved(ident, name):
    """Characters this computer has on other keys, because its layout definitions are another version."""
    ours, here = json.loads(TABLES.read_text("utf-8"))[ident]["chars"], make_layouts.make(ident, name)["chars"]
    return {char for char, strokes in ours.items() if here.get(char) != strokes}


@unittest.skipIf(xkb is None, "libxkbcommon isn't installed")
class Layouts(unittest.TestCase):
    def typed(self, ident, text, **settings):
        steps = [{"type": "text", "text": text[i:i + 4000]} for i in range(0, len(text), 4000)]
        computer = xkb.Computer(*ident.split(":"))
        for event in simulate.Pico().run(macro.dumps({**macro.new_macro("x", ident, steps), **settings})):
            if event.device == "kbd":
                computer.report(event.value)
        computer.close()
        return computer.text

    def test_every_character_of_every_layout(self):
        """OTHER_DEFINITIONS=1 is for computers with an older or newer version of the layouts."""
        left_out = 0
        for ident, name in keys.layout_names():
            skip = moved(ident, name) if os.environ.get("OTHER_DEFINITIONS") else ()
            left_out += len(skip)
            text = "".join(c for c in keys.layout(ident).chars if c not in skip)
            for settings in ({}, {"key_delay": 5}):
                for part in (text, text[::-1], "".join(c * 2 for c in text)):
                    self.assertEqual(self.typed(ident, part, **settings), part, name)
        self.assertLess(left_out, 100)

    def test_ordinary_sentences(self):
        for ident, text in {
                "dk": "Rødgrød med fløde på Ærø, 100 % @ {æøå} \\ | ~ é\n", "lv": "Labrīt! Šodien ēdīšu ķiršus, žāvētas ņemšanas čūļģ.",
                "de": "Größe: Zypern & Übermut \"ß\" @ € \\ {x} [y]", "fr": "C'était très drôle, où êtes-vous ? Ça, naïve @ # €".replace("Ça", "ça"),
                "us:intl": "it's \"quoted\" ~ ` ^ café ñandú", "ru": "Привет, мир! Ёлка.", "pl": "Zażółć gęślą jaźń",
                "cz": "Příliš žluťoučký kůň úpěl ďábelské ódy", "tr": "Pijamalı hasta yağız şoföre çabucak güvendi"}.items():
            self.assertEqual(macro.problems(macro.new_macro("x", ident, [{"type": "text", "text": text}])), [])
            self.assertEqual(self.typed(ident, text), text, ident)

    def test_the_tables_match_this_computer(self):
        for ident, name in keys.layout_names():
            lang, computer = keys.layout(ident), xkb.Computer(*ident.split(":"))
            self.assertEqual(lang.altgr, computer.sym_of_altgr() == xkb.LEVEL3, name)
            computer.close()


if __name__ == "__main__":
    unittest.main()
