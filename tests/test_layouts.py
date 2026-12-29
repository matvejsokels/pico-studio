"""Types with the Pico's firmware into the same keyboard library Linux desktops use."""
import unittest

try:
    import xkb
except OSError:
    xkb = None
from picostudio import keys, macro, simulate


def same_mu(text):
    """Older layout definitions give the Greek letter for the micro sign, which looks the same."""
    return text.replace("\u03bc", "\u00b5")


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
        for ident, name in keys.layout_names():
            text = "".join(keys.layout(ident).chars)
            for settings in ({}, {"key_delay": 5}):
                for part in (text, text[::-1], "".join(c * 2 for c in text)):
                    self.assertEqual(same_mu(self.typed(ident, part, **settings)), same_mu(part), name)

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
