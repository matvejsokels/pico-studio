"""The script the Pico plays: defaults, validation, and conversion to and from JSON.

    {"version": 1, "name": "Say hello", "layout": "us", "enabled": true,
     "start_delay": 500, "key_delay": 0, "repeat": 1,
     "steps": [{"type": "text", "text": "hello"},
               {"type": "keys", "strokes": [[1, 6], [0, 40]], "together": false,
                "hold": 20, "repeat": 1},
               {"type": "mouse", "action": "move", "x": 5000, "y": 5000, "button": 1,
                "up": false, "amount": 3, "hold": 20, "repeat": 1},
               {"type": "loop", "repeat": 10}, {"type": "wait", "ms": 500}, {"type": "end"}]}

A stroke is [modifiers, key]. The key is a USB key code, MEDIA plus a media key's code, or
0 for modifiers on their own. Strokes are pressed in order, or all at once if "together".
Mouse positions are in hundredths of a percent of the whole desktop.
The steps between a "loop" and its "end" are played "repeat" times. Loops can't be nested.

On the Pico the file also has "keymap" (how to type each character that isn't where a US
keyboard has it), "test" (an id: play once now) and "skip" (an id: don't play next time).
"""
import json
import unicodedata

from . import keys
from .keys import SHIFTS

VERSION = 1
MAX_STEPS = 100
MAX_NAME = 60
MAX_TEXT = 4000         # characters in one text step
MAX_FILE = 24 * 1024    # what the Pico can comfortably load into memory
MAX_STROKES = 200       # keys in one key press step
MAX_TOGETHER = 6        # a USB keyboard report holds six keys plus modifiers
MEDIA = 0x10000         # marks a stroke's key as a media key
REPORT_MS = 8           # the Pico sends at most one report every 8 ms
MOUSE_SETTLE_MS = 20    # these three are the same in the firmware
MOUSE_CLICK_GAP_MS = 30
MOUSE_SCROLL_GAP_MS = 10
BUTTONS = {1: "Left", 2: "Right", 4: "Middle"}

# setting -> (default, lowest, highest)
SETTINGS = {
    "start_delay": (500, 0, 60_000),
    "key_delay": (0, 0, 2_000),
    "repeat": (1, 1, 100),
}
STEP_NUMBERS = {
    "hold": (20, 0, 60_000),
    "repeat": (1, 1, 1_000),
    "ms": (500, 0, 600_000),
    "x": (5_000, 0, 10_000),
    "y": (5_000, 0, 10_000),
    "amount": (3, 1, 100),
}


class MacroError(ValueError):
    """The data isn't a script this program understands."""


def _defaults(*names):
    return {name: STEP_NUMBERS[name][0] for name in names}


def new_step(kind):
    if kind == "text":
        return {"type": "text", "text": ""}
    if kind == "keys":
        return {"type": "keys", "strokes": [], "together": False, **_defaults("hold", "repeat")}
    if kind == "mouse":
        return {"type": "mouse", "action": "click", "button": 1, "up": False,
                **_defaults("x", "y", "amount", "hold", "repeat")}
    if kind == "wait":
        return {"type": "wait", **_defaults("ms")}
    if kind == "loop":
        return {"type": "loop", "repeat": 2}
    if kind == "end":
        return {"type": "end"}
    raise MacroError(f"unknown step type {kind!r}")


def new_macro(name="My script", layout="us", steps=()):
    return {"version": VERSION, "name": name, "layout": layout, "enabled": True,
            **{setting: spec[0] for setting, spec in SETTINGS.items()}, "steps": list(steps)}


def default_macro():
    return new_macro(steps=[{"type": "text", "text": "hello"}])


def same(a, b):
    """Whether two scripts do the same thing, whatever they're called."""
    return a is not None and b is not None and {**a, "name": ""} == {**b, "name": ""}


def clean_text(text):
    """Text with each accented letter as one character, the way keyboards type them."""
    return unicodedata.normalize("NFC", text)


def _number(source, name, spec):
    default, low, high = spec
    value = source.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise MacroError(f"{name} must be a whole number from {low} to {high}")
    return value


def _flag(source, name, default):
    value = source.get(name, default)
    if not isinstance(value, bool):
        raise MacroError(f"{name} must be true or false")
    return value


def _old_strokes(raw):
    """Strokes from a step saved before keys could repeat."""
    mods, codes, media = raw.get("mods", 0), raw.get("codes", []), raw.get("media", 0)
    if not isinstance(codes, list) or type(media) is not int:
        raise MacroError("codes must be a list")
    if media:
        return [[mods, MEDIA + media]]
    return [[mods, code] for code in codes] or ([[mods, 0]] if mods else [])


def _stroke(raw):
    if not isinstance(raw, list) or len(raw) != 2 or any(type(n) is not int for n in raw):
        raise MacroError("a stroke must be [modifiers, key]")
    mods, code = raw
    known = code in keys.KEYS or code - MEDIA in keys.MEDIA or (code == 0 and mods)
    if not 0 <= mods <= 255 or not known:
        raise MacroError("a stroke has a key that doesn't exist")
    return [mods, code]


def can_be_together(step):
    """Whether a step's keys fit in a single keyboard report."""
    codes = [code for _, code in step["strokes"] if code]
    return 2 <= len(codes) <= MAX_TOGETHER and len(set(codes)) == len(codes) \
        and max(codes) < MEDIA


def _step(raw):
    if not isinstance(raw, dict):
        raise MacroError("a step isn't an object")
    step = new_step(raw.get("type"))
    if step["type"] == "text":
        text = raw.get("text", "")
        if not isinstance(text, str):
            raise MacroError("text must be a string")
        step["text"] = clean_text(text)
    elif step["type"] == "keys":
        strokes = raw["strokes"] if "strokes" in raw else _old_strokes(raw)
        if not isinstance(strokes, list) or len(strokes) > MAX_STROKES:
            raise MacroError(f"strokes must be a list of up to {MAX_STROKES} keys")
        step["strokes"] = [_stroke(s) for s in strokes]
        step["together"] = _flag(raw, "together", False)
        if step["together"] and not can_be_together(step):
            raise MacroError("these keys can't be pressed together")
    elif step["type"] == "mouse":
        step["action"], step["button"] = raw.get("action"), raw.get("button", 1)
        if step["action"] not in ("move", "click", "scroll"):
            raise MacroError("a mouse step must move, click or scroll")
        if type(step["button"]) is not int or step["button"] not in BUTTONS:
            raise MacroError("there's no such mouse button")
        step["up"] = _flag(raw, "up", False)
    for name in step.keys() & STEP_NUMBERS.keys():
        step[name] = _number(raw, name, STEP_NUMBERS[name])
    return step


def loop_of(steps, row):
    """(first, last) rows of the loop a row is part of, from "loop" to "end", or None."""
    first = None
    for i, step in enumerate(steps):
        if step["type"] == "loop":
            first = i
        if i >= row and first is None:
            return None
        if step["type"] == "end":
            if i >= row:
                return first, i
            first = None
    return None


def moves_with(steps, row):
    """(first, last) rows that move together: a loop takes along everything in it."""
    return loop_of(steps, row) if steps[row]["type"] == "loop" else (row, row)


def passes(steps, row, by):
    """(first, last) rows a step changes places with when it moves up (-1) or down (1).

    None if it can't. Steps go in and out of loops, loops go around each other, and the end
    of a loop stays below its start and out of other loops.
    """
    first, last = moves_with(steps, row)
    other = first - 1 if by < 0 else last + 1
    if not 0 <= other < len(steps):
        return None
    if steps[other]["type"] in ("loop", "end"):
        if steps[row]["type"] == "loop":
            return loop_of(steps, other)
        if steps[row]["type"] == "end":
            return None
    return other, other


def number(steps, row):
    """A step's number as shown to the person. The end of a loop isn't a step to them."""
    return 1 + sum(step["type"] != "end" for step in steps[:row])


def _check_loops(steps):
    inside = False
    for step in steps:
        if step["type"] in ("loop", "end"):
            if inside == (step["type"] == "loop"):
                raise MacroError("a loop doesn't start or end where it should")
            inside = not inside
    if inside:
        raise MacroError("a loop has no end")


def normalise(raw):
    """Return a clean copy of a script, or raise MacroError."""
    if not isinstance(raw, dict) or raw.get("version") != VERSION:
        raise MacroError("not a Pico Studio script")
    name, layout, steps = raw.get("name", "My script"), raw.get("layout", "us"), raw.get("steps")
    if not isinstance(name, str) or not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise MacroError("not a Pico Studio script")
    try:
        keys.layout(layout)
    except (KeyError, TypeError):
        raise MacroError("unknown keyboard layout") from None
    macro = new_macro(name.strip()[:MAX_NAME] or "My script", layout, [_step(s) for s in steps])
    _check_loops(macro["steps"])
    macro["enabled"] = _flag(raw, "enabled", True)
    macro.update({setting: _number(raw, setting, spec) for setting, spec in SETTINGS.items()})
    return macro


def loads(data):
    try:
        return normalise(json.loads(data))
    except MacroError:
        raise
    except (ValueError, RecursionError, TypeError) as e:
        raise MacroError(f"not a Pico Studio script ({e})") from e


def _keymap(macro):
    """How to type each character the firmware's own US table would get wrong."""
    lang, us = keys.layout(macro["layout"]), keys.layout("us")
    used = {c for s in macro["steps"] if s["type"] == "text" for c in s["text"]}
    return {c: lang.chars[c] for c in sorted(used)
            if c in lang.chars and lang.chars[c] != us.chars.get(c)}


def dumps(macro, **extra):
    """The file for the Pico. extra: "test", "skip" and so on, left out when empty."""
    macro = normalise(macro)
    keymap = _keymap(macro)
    if keymap:
        macro["keymap"] = keymap
    macro.update({name: value for name, value in extra.items() if value})
    return json.dumps(macro, separators=(",", ":")).encode("ascii")


def needs_pointer(macro):
    """Whether the Pico must act as a mouse that can go to a place on the screen."""
    return any(s["type"] == "mouse" and s["action"] == "move" for s in macro["steps"])


def step_problem(macro, row):
    """Why a step can't be sent to the Pico, in plain words; "" if it's fine."""
    step = macro["steps"][row]
    if step["type"] == "text":
        text, lang = step["text"], keys.layout(macro["layout"])
        if not text:
            return "Type some text here, or delete this step."
        if len(text) > MAX_TEXT:
            return f"Too long: {len(text)} characters, and the limit is {MAX_TEXT}."
        bad = list(dict.fromkeys(c for c in text if c not in lang.chars))
        if bad:
            shown = " ".join(c if c.isprintable() and not c.isspace() else f"U+{ord(c):04X}"
                             for c in bad[:6])
            return f"The {lang.name} layout can't type: {shown}"
    elif step["type"] == "keys" and not step["strokes"]:
        return "Type or click the keys to press."
    elif step["type"] == "loop" and loop_of(macro["steps"], row) == (row, row + 1):
        return "Drag the steps to repeat in here, or delete this."
    return ""


def problems(macro):
    """[(step index or -1, message)] for everything that stops this script being saved."""
    found = [(i, p) for i in range(len(macro["steps"])) if (p := step_problem(macro, i))]
    if not macro["steps"]:
        found.append((-1, "Add at least one step."))
    elif not found and len(dumps(macro)) > MAX_FILE:
        found.append((-1, "The whole script is too long for the Pico. Shorten the text."))
    return found


def shown_as_character(stroke, layout):
    """The character a stroke types, if that says it all: f, F or !, but not Ctrl+F or Enter."""
    mods, code = stroke
    return keys.layout(layout).legend(code, mods)


def caps(step, layout="us"):
    """The keycaps to draw for a step, in order.

    Each has a label, its stroke's position, the modifier bit it stands for (0 for the
    main key), and whether it's held down together with the next one.
    """
    out = []
    for i, stroke in enumerate(step["strokes"]):
        mods, code = stroke
        char = shown_as_character(stroke, layout)
        parts = [] if char else [(name, bit) for bit, name in keys.MODS.items() if mods & bit]
        if code >= MEDIA:
            parts.append((keys.MEDIA[code - MEDIA], 0))
        elif code:
            parts.append((char or keys.layout(layout).key_name(code), 0))
        last = i == len(step["strokes"]) - 1
        out += [{"label": label, "stroke": i, "bit": bit,
                 "joined": n < len(parts) - 1 or (step["together"] and not last)}
                for n, (label, bit) in enumerate(parts)]
    return out


def relayout(macro, new):
    """Switch layout, moving key presses so they still type the same characters."""
    old, lang = keys.layout(macro["layout"]), keys.layout(new)
    for step in macro["steps"]:
        if step["type"] != "keys":
            continue
        for stroke in step["strokes"]:
            mods, code = stroke
            char = old.legend(code, mods)
            there = lang.chars.get(char or old.legend(code), ())
            if len(there) != 1:
                continue
            if char:
                stroke[:] = there[0]
                if mods & 0x20 and stroke[0] == 0x02:
                    stroke[0] = 0x20    # keep a right Shift a right Shift
            elif there[0][0] == 0:
                stroke[1] = there[0][1]     # a shortcut such as Ctrl+Z
        if step["together"] and not can_be_together(step):
            step["together"] = False
    macro["layout"] = new


def text_presses(text, layout):
    """The (modifier, code) presses for each character that can be typed."""
    chars = keys.layout(layout).chars
    return [chars[c] for c in text if c in chars]


def _step_ms(step, gap, layout):
    """Roughly how long one step takes. gap is the pause after each key."""
    if step["type"] == "wait":
        return step["ms"]
    if step["type"] == "keys":
        strokes = 1 if step["together"] else len(step["strokes"])
        return step["repeat"] * strokes * (step["hold"] + 2 * REPORT_MS + gap)
    if step["type"] == "mouse":
        if step["action"] == "move":
            took = 2 * REPORT_MS
        elif step["action"] == "click":
            took = step["repeat"] * (step["hold"] + 2 * REPORT_MS + max(gap, MOUSE_CLICK_GAP_MS))
        else:
            took = step["amount"] * (REPORT_MS + max(gap, MOUSE_SCROLL_GAP_MS))
        return 2 * MOUSE_SETTLE_MS + took
    if step["type"] == "text":
        took, last = REPORT_MS * (2 if gap else 1), None    # letting go at the end
        for strokes in text_presses(step["text"], layout):
            for press in strokes:
                release = last and (gap or press[0] != last[0] or press[1] == last[1])
                took += (2 if release else 1) * REPORT_MS
                last = press
            took += gap
        return took
    return 0


def estimate_ms(macro):
    """Roughly how long the script takes, including the pause before it starts."""
    total, times = 0, 1
    for step in macro["steps"]:
        if step["type"] in ("loop", "end"):
            times = step.get("repeat", 1)
        total += times * _step_ms(step, macro["key_delay"], macro["layout"])
    return macro["start_delay"] + macro["repeat"] * total
