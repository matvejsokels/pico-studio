"""Plays a script on the on-screen keyboard, without a Pico."""
from PySide6.QtCore import Property, QElapsedTimer, QObject, Qt, QTimer, Signal, Slot

from . import keys, macro as macros, simulate

LIMIT = 60_000          # USB reports; at full speed that's eight minutes
SLOW_MS = 110           # how long each report lasts in slow motion
SHOWN = 400             # characters of output kept on screen


class _Reader:
    """Turns USB reports into what the person would see happen."""

    def __init__(self, layout):
        self.layout = keys.layout(layout)
        self.held, self.mods, self.lone, self.dead, self.caps = set(), 0, False, None, False

    def _key(self, mods, code):
        stroke = (0x02 if mods == 0x20 else mods, code)     # either Shift will do
        if code == 0x39:
            self.caps = not self.caps
        if self.dead and (self.dead, stroke) in self.layout.typed:
            text, self.dead = self.layout.typed[self.dead, stroke], None
            return text
        self.dead = None
        if stroke in self.layout.dead:
            self.dead = stroke      # shows up together with the next key
            return ""
        text = self.layout.legend(code, mods) or (" " if stroke == (0, 0x2C) else "")
        if text:
            return text.swapcase() if self.caps and text.isalpha() else text
        names = [name for bit, name in keys.MODS.items() if mods & bit]
        return f"[{'+'.join([*names, self.layout.key_name(code)])}]"

    def read(self, event):
        """(names of the on-screen keys now down, text to add) for one report."""
        report, text = event.value, ""
        if event.device == "kbd":
            down = {c for c in report[2:] if c}
            before = {c for k, c in self.held if k == "key"}
            for code in report[2:]:
                if code and code not in before:
                    text += self._key(report[0], code)
                    self.lone = False
            if self.mods and not report[0] and self.lone:
                text += f"[{'+'.join(n for b, n in keys.MODS.items() if self.mods & b)}]"
            if report[0] and not down and not before:
                self.lone = True
            if not report[0]:
                self.lone = False
            self.mods = report[0]
            self.held = {h for h in self.held if h[0] == "media"} | {("key", c) for c in down} \
                | {("mod", b) for b in keys.MODS if report[0] & b}
        elif event.device == "media":
            code = int.from_bytes(report, "little")
            self.held = {h for h in self.held if h[0] != "media"}
            self.lone = False
            if code:
                self.held.add(("media", code))
                text = f"[{keys.MEDIA[code]}]"
        elif event.device == "mouse":
            if report[0]:
                text = f"[{macros.BUTTONS[report[0]]} click]"
            elif report[3]:
                text = "[Scroll up]" if report[3] == 1 else "[Scroll down]"
        return frozenset(f"{kind}{code}" for kind, code in self.held), text


def timeline(macro):
    """[(real ms, slow ms, step, keys down, text)] and whether it was cut short."""
    events, cut = simulate.play(macros.dumps(macro), LIMIT)
    reader, out, slow, last = _Reader(macro["layout"]), [], 0.0, 0.0
    for i, event in enumerate(events):
        slow += max(event.ms - last, SLOW_MS if i else 0)
        last = event.ms
        held, text = reader.read(event)
        if event.device == "pointer" and i and events[i - 1].device == "pointer":
            step = macro["steps"][event.step]
            text = f"[Mouse to {step['x'] / 100:.0f}%, {step['y'] / 100:.0f}%]"
        out.append((event.ms, slow, event.step, held, text))
    return out, cut


class Preview(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._events, self._next, self._macro = [], 0, None
        self._open = self._slow = self._cut = False
        self._keys, self._text, self._step = frozenset(), "", -1
        self._clock = QElapsedTimer()
        self._timer = QTimer(self, interval=16, timerType=Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)

    def start(self, macro):
        self._macro, self._open = macro, True
        self._events, self._cut = timeline(macro)
        self.replay()

    @Slot()
    def replay(self):
        if not self._open:
            return
        self._next, self._keys, self._text, self._step = 0, frozenset(), "", -1
        self._clock.start()
        self._timer.start()
        self.changed.emit()

    @Slot()
    def close(self):
        if self._open:
            self._timer.stop()
            self._open, self._keys, self._step = False, frozenset(), -1
            self.changed.emit()

    def _tick(self):
        now, column = self._clock.elapsed(), 1 if self._slow else 0
        seen, start = set(self._events[self._next - 1][3] if self._next else ()), self._next
        text = ""
        while self._next < len(self._events) and self._events[self._next][column] <= now:
            _, _, step, held, more = self._events[self._next]
            seen |= held    # keys tapped between two frames still light up
            text += more
            if step >= 0:
                self._step = step
            self._next += 1
        if self._next >= len(self._events):
            self._timer.stop()
            if start == self._next:
                seen, self._step = set(), -1
            else:
                QTimer.singleShot(200, self._settle)
        if self._next != start or seen != self._keys or not self._timer.isActive():
            self._keys = frozenset(seen)
            self._text = (self._text + text)[-SHOWN:]
            self.changed.emit()

    def _settle(self):
        """Let go of the last key once it has been seen."""
        if self._open and not self._timer.isActive():
            self._keys, self._step = frozenset(), -1
            self.changed.emit()

    @Property(bool, notify=changed)
    def open(self):
        return self._open

    @Property(bool, notify=changed)
    def playing(self):
        return self._timer.isActive()

    @Property(bool, notify=changed)
    def cutShort(self):
        return self._cut

    @Property("QVariantList", notify=changed)
    def keysDown(self):
        return sorted(self._keys)

    @Property(str, notify=changed)
    def text(self):
        return self._text

    @Property(int, notify=changed)
    def step(self):
        return self._step

    def _get_slow(self):
        return self._slow

    def _set_slow(self, value):
        if value != self._slow:
            self._slow = value
            self.changed.emit()
            self.replay()

    slow = Property(bool, _get_slow, _set_slow, notify=changed)
