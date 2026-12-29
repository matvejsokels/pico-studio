"""Writes picostudio/layouts.json from the keyboard layouts installed on this computer."""
import json
import unicodedata
from pathlib import Path

import xkb

LAYOUTS = [  # id (layout or layout:variant), name in the app
    ("us", "English (US)"), ("us:intl", "English (US, international)"), ("gb", "English (UK)"),
    ("be", "Belgian"), ("bg", "Bulgarian"), ("ca", "Canadian French"), ("hr", "Croatian"),
    ("cz", "Czech"), ("dk", "Danish"), ("nl", "Dutch"), ("ee", "Estonian"), ("fi", "Finnish"),
    ("fr", "French"), ("de", "German"), ("gr", "Greek"), ("hu", "Hungarian"), ("is", "Icelandic"),
    ("it", "Italian"), ("lv", "Latvian"), ("lv:apostrophe", "Latvian (apostrophe)"),
    ("lt", "Lithuanian"), ("no", "Norwegian"), ("pl", "Polish"), ("pt", "Portuguese"),
    ("br", "Portuguese (Brazil)"), ("ro", "Romanian"), ("ru", "Russian"), ("sk", "Slovak"),
    ("si", "Slovenian"), ("es", "Spanish"), ("latam", "Spanish (Latin America)"),
    ("se", "Swedish"), ("ch", "Swiss German"), ("ch:fr", "Swiss French"), ("tr", "Turkish"),
    ("ua", "Ukrainian"), ("us:colemak", "Colemak"), ("us:dvorak", "Dvorak"),
]
CODES = [*range(0x04, 0x28), *range(0x2D, 0x32), *range(0x33, 0x39)]
ISO = 0x64  # the key next to left Shift that US keyboards don't have
LEVELS = (0x00, 0x02, 0x40, 0x42)  # plain, Shift, AltGr, Shift+AltGr
# Where a character is on several keys, the first of these wins.
SEARCH = [(CODES, LEVELS[:2]), ([ISO], LEVELS[:2]), ([*CODES, ISO], LEVELS[2:])]
DEAD = {"grave": "`", "acute": "´", "circumflex": "^", "tilde": "~", "macron": "¯", "breve": "˘",
        "abovedot": "˙", "diaeresis": "¨", "abovering": "°", "doubleacute": "˝", "caron": "ˇ",
        "cedilla": "¸", "ogonek": "˛", "belowcomma": ",", "stroke": "/"}


def usable(text):
    return len(text) == 1 and ord(text) < 0x10000 and text.isprintable() and not text.isspace() \
        and not unicodedata.combining(text) and unicodedata.is_normalized("NFC", text) and not "\ue000" <= text <= "\uf8ff"


def make(ident, name):
    pc = xkb.Computer(*ident.split(":"))
    altgr = pc.sym_of_altgr() == xkb.LEVEL3
    iso = not ident.startswith("us")
    legends, direct, dead = {}, {}, []
    for codes, levels in SEARCH:
        for mods in levels if altgr or levels[0] == 0 else ():
            pc.restart()
            pc.modifiers(mods)
            for code in codes:
                if code == ISO and not iso:
                    continue
                sym, legend = pc.sym(code), ""
                symbol = xkb.name(sym)
                if symbol.startswith("dead_"):
                    legend = DEAD.get(symbol[5:], "")
                    dead.append((sym, [mods, code]))
                else:
                    char = pc.feed(sym)
                    if usable(char):
                        legend = char
                        direct.setdefault(char, [[mods, code]])
                legends.setdefault(code, []).append(legend)
    chars = dict(direct)
    for sym, stroke in dead:
        for base, strokes in [(" ", [[0, 0x2C]]), *direct.items()]:
            if strokes[0][0] & 0x40:
                continue
            pc.restart()
            pc.feed(sym)
            char = pc.feed(ord(base) if ord(base) < 0x100 else 0x1000000 + ord(base))
            if usable(char) and (char.isalpha() or base == " "):
                chars.setdefault(char, [stroke, *strokes])
    return {"name": name, "iso": iso, "altgr": altgr,
            "keys": {str(c): legends[c] for c in [*CODES, ISO] if any(legends.get(c, ()))},
            "dead": [stroke for _, stroke in dead], "chars": dict(sorted(chars.items()))}


def main():
    out = Path(__file__).parent.parent / "picostudio" / "layouts.json"
    rows = [f"{json.dumps(i)}: {json.dumps(make(i, n), ensure_ascii=False, separators=(',', ':'))}"
            for i, n in LAYOUTS]
    out.write_text("{\n" + ",\n".join(rows) + "\n}\n")
    print(out, out.stat().st_size, "bytes,", len(rows), "layouts")


if __name__ == "__main__":
    main()
