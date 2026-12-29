"""USB keyboard codes, the layouts computers use, and the on-screen keyboard."""
import json
import sys
from functools import cache
from pathlib import Path

# Characters by USB key code on a US layout, starting at code 4. "\0" marks keys with none.
PLAIN = "abcdefghijklmnopqrstuvwxyz1234567890\n\0\0\t -=[]\\\0;'`,./"
SHIFTED = "ABCDEFGHIJKLMNOPQRSTUVWXYZ!@#$%^&*()\0\0\0\0\0_+{}|\0:\"~<>?"

SHIFTS = 0x22   # either Shift
ALTGR = 0x40

# bit in the report's modifier byte -> name
MODS = {
    0x01: "Ctrl",
    0x02: "Shift",
    0x04: "Alt",
    0x08: "Super",
    0x10: "Right Ctrl",
    0x20: "Right Shift",
    0x40: "Right Alt",
    0x80: "Right Super",
}

KEYS = {4 + i: c.upper() for i, c in enumerate(PLAIN) if c not in "\0\n\t "}
KEYS.update({
    0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Space",
    0x39: "Caps Lock",
    0x46: "Print Screen", 0x47: "Scroll Lock", 0x48: "Pause",
    0x49: "Insert", 0x4A: "Home", 0x4B: "Page Up",
    0x4C: "Delete", 0x4D: "End", 0x4E: "Page Down",
    0x4F: "Right", 0x50: "Left", 0x51: "Down", 0x52: "Up",
    0x53: "Num Lock", 0x54: "Num /", 0x55: "Num *", 0x56: "Num -", 0x57: "Num +",
    0x58: "Num Enter", 0x62: "Num 0", 0x63: "Num .",
    0x64: "ISO \\", 0x65: "Menu",
})
KEYS.update({0x3A + i: f"F{i + 1}" for i in range(12)})
KEYS.update({0x68 + i: f"F{i + 13}" for i in range(12)})
KEYS.update({0x59 + i: f"Num {i + 1}" for i in range(9)})

# consumer-control codes -> name
MEDIA = {
    0xE2: "Mute", 0xEA: "Volume Down", 0xE9: "Volume Up",
    0xCD: "Play / Pause", 0xB6: "Previous Track", 0xB5: "Next Track", 0xB7: "Stop",
    0x70: "Brightness Down", 0x6F: "Brightness Up",
    0x192: "Calculator", 0x223: "Browser Home",
}

# Linux key numbers (linux/input-event-codes.h) -> (kind, code), for recording real key presses
SCAN = {
    29: ("mod", 0x01), 42: ("mod", 0x02), 56: ("mod", 0x04), 125: ("mod", 0x08),
    97: ("mod", 0x10), 54: ("mod", 0x20), 100: ("mod", 0x40), 126: ("mod", 0x80),
    113: ("media", 0xE2), 114: ("media", 0xEA), 115: ("media", 0xE9),
    164: ("media", 0xCD), 165: ("media", 0xB6), 163: ("media", 0xB5), 166: ("media", 0xB7),
    224: ("media", 0x70), 225: ("media", 0x6F), 140: ("media", 0x192), 172: ("media", 0x223),
}
for _first, _codes in (
        (1, [0x29, *range(0x1E, 0x28), 0x2D, 0x2E, 0x2A, 0x2B]),       # Esc 1..0 - = Bksp Tab
        (16, [4 + PLAIN.index(c) for c in "qwertyuiop[]\n"]),
        (30, [4 + PLAIN.index(c) for c in "asdfghjkl;'`"]),
        (43, [4 + PLAIN.index(c) for c in "\\zxcvbnm,./"]),
        (55, [0x55]), (57, [0x2C, 0x39, *range(0x3A, 0x44)]),          # Num *, Space Caps F1..F10
        (69, [0x53, 0x47, 0x5F, 0x60, 0x61, 0x56, 0x5C, 0x5D, 0x5E, 0x57,
              0x59, 0x5A, 0x5B, 0x62, 0x63]),                          # number pad
        (86, [0x64, 0x44, 0x45]), (96, [0x58]), (98, [0x54, 0x46]),
        (102, [0x4A, 0x52, 0x4B, 0x50, 0x4F, 0x4D, 0x51, 0x4E, 0x49, 0x4C]),
        (119, [0x48]), (127, [0x65]), (183, range(0x68, 0x74))):       # Pause, Menu, F13..F24
    SCAN.update({_first + i: ("key", c) for i, c in enumerate(_codes)})


# Windows numbers most keys the same. These are the others: its number -> Linux's.
WINDOWS_SCAN = {
    0x45: 119, 0x145: 69, 0x136: 54, 0x11C: 96, 0x11D: 97, 0x135: 98, 0x137: 99, 0x138: 100,
    0x147: 102, 0x148: 103, 0x149: 104, 0x14B: 105, 0x14D: 106, 0x14F: 107, 0x150: 108,
    0x151: 109, 0x152: 110, 0x153: 111, 0x15B: 125, 0x15C: 126, 0x15D: 127,
    0x120: 113, 0x12E: 114, 0x130: 115, 0x122: 164, 0x110: 165, 0x119: 163, 0x124: 166,
    0x121: 140, 0x132: 172, 0x76: 194, **{0x64 + i: 183 + i for i in range(11)},
}


def real_key(number, windows=sys.platform == "win32"):
    """(kind, code) for the number Qt gives a key on the real keyboard, or None."""
    if windows:
        return SCAN.get(WINDOWS_SCAN.get(number, number if number <= 0x58 else 0))
    return SCAN.get(number - 8)     # Wayland and X11 both count keys from 8


class Layout:
    """Which characters a computer set to some keyboard layout makes of our key presses."""

    def __init__(self, ident, data):
        self.id, self.name = ident, data["name"]
        self.iso, self.altgr = data["iso"], data["altgr"]
        self.legends = {int(code): levels for code, levels in data["keys"].items()}
        # character -> the (modifiers, key) presses that type it, more than one for dead keys
        self.chars = {c: tuple(map(tuple, s)) for c, s in data["chars"].items()}
        self.chars.update({"\n": ((0, 0x28),), "\t": ((0, 0x2B),), " ": ((0, 0x2C),)})
        self.dead = set(map(tuple, data["dead"]))   # presses that wait for the next key
        self.typed = {strokes: c for c, strokes in reversed(self.chars.items())}

    def legend(self, code, mods=0):
        """What's printed on a key for these modifiers, or "" if it types nothing."""
        levels = self.legends.get(code, ())
        level = (1 if mods & SHIFTS else 0) + (2 if mods & ALTGR else 0)
        if mods & ~(SHIFTS | (ALTGR if self.altgr else 0)) or level >= len(levels):
            return ""
        return levels[level]

    def key_name(self, code):
        """A key's name in shortcuts, such as the Z in Ctrl+Z."""
        legend = self.legend(code)
        upper = legend.upper()
        return (upper if len(upper) == 1 else legend) or KEYS[code]


@cache
def _layout_data():
    return json.loads((Path(__file__).parent / "layouts.json").read_text("utf-8"))


@cache
def layout(ident):
    """A layout by its id; KeyError if there's no such layout."""
    return Layout(ident, _layout_data()[ident])


def layout_names():
    """[(id, name)] with US first and the rest by name."""
    names = [(ident, data["name"]) for ident, data in _layout_data().items()]
    return names[:1] + sorted(names[1:], key=lambda n: n[1])


BOARD_WIDTH = 22.5


@cache
def board(ident):
    """Every on-screen key as a dict; x, y, w and h are in key widths."""
    lang, out = layout(ident), []

    def add(kind, code, x, y, w=1.0, h=1.0, label=None, extra=False):
        name = {"mod": MODS, "key": KEYS, "media": MEDIA}[kind][code]
        levels = [lang.legend(code, m) for m in (0, 2, ALTGR, ALTGR | 2)] if kind == "key" else []
        if kind == "key" and code in (0x28, 0x2B, 0x2C):
            levels = [{0x28: "\n", 0x2B: "\t", 0x2C: " "}[code]] * 2 + ["", ""]
        plain, shifted, alt, alt_shifted = levels or [""] * 4
        letter = plain != shifted and plain.upper() == shifted
        out.append({
            "kind": kind, "code": code, "x": x, "y": y, "w": w, "h": h, "name": name,
            "label": label or (plain.strip() or name), "letter": letter, "extra": extra,
            "sub": "" if letter or not shifted.strip() else shifted,
            "levels": [plain, shifted, alt, alt_shifted],
            # False for dead keys, which only make a character together with the next key
            "typeable": [c != "" and c in lang.chars for c in (plain, shifted, alt, alt_shifted)],
        })

    def row(us_chars, x, y):
        for i, c in enumerate(us_chars):
            add("key", 4 + PLAIN.index(c), x + i, y)

    # Function row
    add("key", 0x29, 0, 0)
    for i in range(12):
        add("key", 0x3A + i, 2 + i + 0.5 * (i // 4), 0)
    # Main block
    row("`1234567890-=", 0, 1.25)
    add("key", 0x2A, 13, 1.25, 2)
    add("key", 0x2B, 0, 2.25, 1.5)
    row("qwertyuiop[]", 1.5, 2.25)
    add("key", 0x31, 13.5, 2.25, 1.5)
    add("key", 0x39, 0, 3.25, 1.75, label="Caps")
    row("asdfghjkl;'", 1.75, 3.25)
    add("key", 0x28, 12.75, 3.25, 2.25)
    add("mod", 0x02, 0, 4.25, 1.25 if lang.iso else 2.25)
    if lang.iso:
        add("key", 0x64, 1.25, 4.25)
    row("zxcvbnm,./", 2.25, 4.25)
    add("mod", 0x20, 12.25, 4.25, 2.75, label="Shift")
    for i, bit in enumerate((0x01, 0x08, 0x04)):
        add("mod", bit, 1.25 * i, 5.25, 1.25)
    add("key", 0x2C, 3.75, 5.25, 6.25)
    add("mod", 0x40, 10, 5.25, 1.25, label="AltGr" if lang.altgr else "Alt")
    add("mod", 0x80, 11.25, 5.25, 1.25, label="Super")
    add("key", 0x65, 12.5, 5.25, 1.25)
    add("mod", 0x10, 13.75, 5.25, 1.25, label="Ctrl")
    # Navigation block
    nav = 15.25
    for i, (code, label) in enumerate(((0x46, "PrtSc"), (0x47, "ScrLk"), (0x48, "Pause"))):
        add("key", code, nav + i, 0, label=label)
    for i, (code, label) in enumerate(((0x49, "Ins"), (0x4A, "Home"), (0x4B, "PgUp"),
                                       (0x4C, "Del"), (0x4D, "End"), (0x4E, "PgDn"))):
        add("key", code, nav + i % 3, 1.25 + i // 3, label=label)
    add("key", 0x52, nav + 1, 4.25, label="↑")
    for i, (code, label) in enumerate(((0x50, "←"), (0x51, "↓"), (0x4F, "→"))):
        add("key", code, nav + i, 5.25, label=label)
    # Number pad, with the common media keys above it
    pad = 18.5
    for i, (code, label) in enumerate(((0xE2, "Mute"), (0xEA, "Vol−"), (0xE9, "Vol+"),
                                       (0xCD, "Play"))):
        add("media", code, pad + i, 0, label=label)
    for i, (code, label) in enumerate(((0x53, "Num"), (0x54, "/"), (0x55, "*"), (0x56, "-"))):
        add("key", code, pad + i, 1.25, label=label)
    for i in range(9):
        add("key", 0x59 + i, pad + i % 3, 4.25 - i // 3, label=str(i + 1))
    add("key", 0x57, pad + 3, 2.25, h=2, label="+")
    add("key", 0x58, pad + 3, 4.25, h=2, label="Enter")
    add("key", 0x62, pad, 5.25, 2, label="0")
    add("key", 0x63, pad + 2, 5.25, label=".")
    # Extra row, hidden until asked for
    for i in range(12):
        add("key", 0x68 + i, i, -1.25, extra=True)
    if not lang.iso:
        add("key", 0x64, 12, -1.25, extra=True, label="ISO \\")
    for i, (code, label) in enumerate(((0xB6, "Prev"), (0xB5, "Next"), (0xB7, "Stop"),
                                       (0x70, "Dim"), (0x6F, "Bright"), (0x192, "Calc"),
                                       (0x223, "Web"))):
        add("media", code, 13.5 + i * 9 / 7, -1.25, 9 / 7, extra=True, label=label)
    return out
