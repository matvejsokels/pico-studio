"""Turns what someone does on the keyboard into steps."""
import time
from dataclasses import dataclass

from PySide6.QtCore import Property, QObject, Signal, Slot

from . import keys, macro as macros

PAUSE_MS = 500      # waiting this long between keys was on purpose
HOLD_MS = 500       # and so was staying on a key this long
SHOWN = 400         # characters of the description kept on screen
CAPS_LOCK, BACKSPACE, SPACE = 0x39, 0x2A, 0x2C
AS_TEXT = {0x28: "\n", 0x2B: "\t"}


@dataclass
class Press:
    at: float               # when it went down and came up, in ms
    until: float
    stroke: tuple | None    # None if it takes more than one stroke, like an accented letter
    char: str = ""          # what it types, if anything


def _add(steps, press, hold):
    last = steps[-1] if steps else {"type": ""}
    after_text = last["type"] == "text"
    if hold:
        steps.append({**macros.new_step("keys"), "strokes": [list(press.stroke)], "hold": hold})
    elif press.char and (after_text or press.char not in "\n\t"):
        if after_text and len(last["text"]) < macros.MAX_TEXT:
            last["text"] += press.char
        else:
            steps.append({"type": "text", "text": press.char})
    elif press.stroke == (0, BACKSPACE) and after_text and last["text"][-1] not in "\n\t":
        last["text"] = last["text"][:-1]    # a typing mistake doesn't have to be repeated
        if not last["text"]:
            steps.pop()
    elif last["type"] == "keys" and last["hold"] < HOLD_MS \
            and len(last["strokes"]) < macros.MAX_STROKES:
        last["strokes"].append(list(press.stroke))
    else:
        steps.append({**macros.new_step("keys"), "strokes": [list(press.stroke)]})


def steps_from(presses, pauses=True):
    """The steps that repeat these presses, with the pauses in between if wanted."""
    steps, done = [], 0
    for press in presses:
        gap = round(press.at - done, -1)
        if pauses and steps and gap >= PAUSE_MS:
            if steps[-1]["type"] == "wait":     # what was typed in between is gone again
                gap += steps.pop()["ms"]
            steps.append({"type": "wait", "ms": int(min(gap, macros.STEP_NUMBERS["ms"][2]))})
        hold = min(round(press.until - press.at, -1), macros.STEP_NUMBERS["hold"][2])
        if hold < HOLD_MS or press.stroke is None:
            hold = 0
        _add(steps, press, int(hold))
        done = max(done, press.until if hold else press.at)
    while steps and steps[-1]["type"] == "wait":
        steps.pop()
    return steps


def describe(steps, layout):
    """Steps on one line: "hello[Enter][Wait 1.5 s][Ctrl+C]"."""
    out = ""
    for step in steps:
        if step["type"] == "text":
            out += step["text"].replace("\n", "[Enter]").replace("\t", "[Tab]")
        elif step["type"] == "wait":
            out += f"[Wait {step['ms'] / 1000:.1f} s]"
        else:
            word = "["
            for cap in macros.caps(step, layout):
                word += cap["label"] + ("+" if cap["joined"] else "][")
            out += word[:-1] if step["hold"] < HOLD_MS else \
                f"{word[:-2]} for {step['hold'] / 1000:.1f} s]"
    return out


class Recording(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = "us"
        self.now = lambda: time.monotonic() * 1000
        self._open, self._pauses = False, True
        self._forget()

    def _forget(self):
        self._presses, self._down = [], {}
        self._dead = None               # an accent waiting for its letter
        self._waiting = 0               # modifiers clicked on screen, for the next click
        self._waiting_since = 0

    def start(self, layout):
        self.layout, self._open = layout, True
        self._forget()
        self.changed.emit()

    def press(self, key, mods, text="", real=None):
        """A key went down. real is the key on the real keyboard, whose release will follow."""
        self._settle()
        lang, (kind, code) = keys.layout(self.layout), key
        if real and code == CAPS_LOCK and not mods:
            return      # it shows in the letters that follow
        stroke, char = (mods, code + (macros.MEDIA if kind == "media" else 0)), ""
        if kind == "key" and not mods & ~(macros.SHIFTS | keys.ALTGR):
            typed = (0x02 if mods == 0x20 else mods, code)      # either Shift will do
            if mods & keys.ALTGR and text == lang.legend(code, mods & ~keys.ALTGR):
                text = ""       # AltGr changed nothing, so it was meant as Alt
            if not text and typed in lang.dead and not self._dead:
                self._dead = typed
                return
            if code in AS_TEXT:
                char = "" if mods else AS_TEXT[code]
            elif text in lang.chars:
                char = text
            else:
                char = " " if code == SPACE else lang.legend(code, mods)
            char = lang.typed.get((self._dead, typed), char)
            if char not in lang.chars:
                char = ""
            elif len(lang.chars[char]) == 1:
                stroke = lang.chars[char][0]
            else:
                stroke = None
        self._dead = None
        now = self.now()
        self._presses.append(Press(now, now, stroke, char))
        if real:
            self._down[real] = self._presses[-1]
        self.changed.emit()

    def release(self, real):
        press = self._down.pop(real, None)
        if press:
            press.until = self.now()
            self.changed.emit()

    def release_all(self):
        for real in list(self._down):
            self.release(real)

    def tap(self, mods, at=None):
        """Modifiers pressed on their own, such as Super for the menu."""
        at = self.now() if at is None else at
        self._presses.append(Press(at, at, (mods, 0)))
        self.changed.emit()

    def _settle(self):
        """A modifier that was clicked, but not followed by a click on another key."""
        if self._waiting:
            mods, self._waiting = self._waiting, 0
            self.tap(mods, self._waiting_since)

    def click(self, kind, code, held=0):
        """A key on the on-screen keyboard. A modifier waits for the key that goes with it."""
        if kind != "mod":
            mods, self._waiting = self._waiting | held, 0
            self.press((kind, code), mods)
        elif self._waiting & code:
            self._settle()
        else:
            self._waiting, self._waiting_since = self._waiting | code, self.now()
            self.changed.emit()

    def finish(self):
        """Stop, and return the steps."""
        self._settle()
        self.release_all()
        steps = steps_from(self._presses, self._pauses)
        self.cancel()
        return steps

    @Slot()
    def cancel(self):
        self._open = False
        self._forget()
        self.changed.emit()

    @Property(bool, notify=changed)
    def open(self):
        return self._open

    @Property(int, notify=changed)
    def waitingMods(self):
        return self._waiting

    @Property(str, notify=changed)
    def text(self):
        """What has been recorded so far, the way it will be played."""
        return describe(steps_from(self._presses, self._pauses), self.layout)[-SHOWN:]

    def _get_pauses(self):
        return self._pauses

    def _set_pauses(self, value):
        if value != self._pauses:
            self._pauses = value
            self.changed.emit()

    pauses = Property(bool, _get_pauses, _set_pauses, notify=changed)
