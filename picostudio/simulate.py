"""Runs the Pico's real firmware on this computer, against pretend hardware and time.

The preview uses this, so what it shows is what the Pico will do, and so do the tests.
"""
import builtins
import io
import json
import types
from pathlib import Path
from typing import NamedTuple

FIRMWARE = Path(__file__).parent / "firmware" / "code.py"
_code = compile(FIRMWARE.read_text("utf-8"), "code.py", "exec")
CAPS_LOCK = 0x39


class Event(NamedTuple):
    device: str     # "kbd", "media", "mouse", "pointer", or "sleep"
    value: object   # the report's bytes, or the seconds slept
    ms: float       # when it was sent
    step: int       # which step it came from, or -1


class Reloaded(BaseException):
    """The firmware asked to be started again."""


class _Idle(BaseException):
    """The firmware has nothing left to do."""


class _Enough(Exception):
    pass


class _Device:
    def __init__(self, pico, name, usage_page, usage):
        self.pico, self.name, self.usage_page, self.usage = pico, name, usage_page, usage

    def send_report(self, report):
        self.pico.sent(self.name, bytes(report))

    def get_last_received_report(self):
        return self.pico.lights()


class _Steps(list):
    """Notes which step is being played.

    The firmware checks the length before it takes each step, and once more when it's done.
    """

    def __init__(self, steps, pico):
        super().__init__(steps)
        self.pico = pico

    def __len__(self):
        self.pico.step = -1
        return super().__len__()

    def __getitem__(self, i):
        self.pico.step = i
        return super().__getitem__(i)


class Pico:
    """One Pico and the computer it's in. nvm and Caps Lock last between boots."""

    def __init__(self, caps=False, has_lights=True, pointer=True):
        self.nvm = bytearray(b"\xff" * 64)
        self.caps, self.has_lights, self.pointer = caps, has_lights, pointer
        self._lights = []       # (when it arrives, report)
        self._toggles = []      # when the person at the computer presses Caps Lock
        self.messages = []

    # ---- what the firmware talks to

    def sent(self, name, report):
        if self.failures:
            self.failures -= 1
            raise OSError("USB busy")
        if len(self.events) >= self.limit:
            self.cut_short = True
            raise _Enough
        self.events.append(Event(name, report, self.now, self.step))
        self.now += 8
        self._sleeps = 0
        if name == "kbd":
            down = CAPS_LOCK in report[2:]
            if down and not self._caps_down:
                self.caps = not self.caps
                self._tell_lights(30)
            self._caps_down = down

    def _tell_lights(self, delay):
        if self.has_lights:
            self._lights.append((self.now + delay, bytes((2 if self.caps else 0,))))

    def lights(self):
        """The newest lights report that has arrived, once."""
        newest = None
        while self._lights and self._lights[0][0] <= self.now:
            newest = self._lights.pop(0)[1]
        return newest

    def _sleep(self, seconds):
        self.events.append(Event("sleep", seconds, self.now, self.step))
        self.now += seconds * 1000
        while self._toggles and self._toggles[0] <= self.now:
            self._toggles.pop(0)
            self.caps = not self.caps
            self._tell_lights(0)
        self._sleeps += 1
        if self._sleeps > 3000 and self.step < 0:   # it's waiting for the next save
            raise _Idle

    # ---- running it

    def run(self, data, reason="STARTUP", failures=0, limit=10_000_000, toggles=()):
        """Start the firmware once with this macro.json (None for no file).

        toggles says when, in ms, someone presses Caps Lock on the computer's own keyboard.
        """
        self.events, self.failures, self.limit, self.cut_short = [], failures, limit, False
        self.now, self.step, self._caps_down, self.reloaded = 0.0, -1, False, False
        self._sleeps, self._toggles = 0, sorted(toggles)
        self._lights = []   # CircuitPython forgets these whenever the program restarts
        if reason == "STARTUP" and self.caps:
            self._tell_lights(5)    # computers send a new keyboard its lights
        runtime = types.SimpleNamespace(run_reason=reason, usb_connected=True, autoreload=True)

        def reload():
            raise Reloaded

        def load(file):
            loaded = json.load(file)
            if isinstance(loaded, dict) and isinstance(loaded.get("steps"), list):
                loaded["steps"] = _Steps(loaded["steps"], self)
            return loaded

        devices = [_Device(self, "kbd", 1, 6), _Device(self, "mouse", 1, 2),
                   _Device(self, "media", 12, 1)]
        if self.pointer:
            devices.append(_Device(self, "pointer", 1, 1))
        modules = {
            "json": types.SimpleNamespace(load=load),
            "microcontroller": types.SimpleNamespace(nvm=self.nvm),
            "supervisor": types.SimpleNamespace(
                runtime=runtime, reload=reload,
                RunReason=types.SimpleNamespace(STARTUP="STARTUP", AUTO_RELOAD="AUTO_RELOAD")),
            "time": types.SimpleNamespace(monotonic=lambda: self.now / 1000, sleep=self._sleep),
            "usb_hid": types.SimpleNamespace(devices=tuple(devices)),
        }

        def fake_open(name):
            if name != "/macro.json" or data is None:
                raise OSError(2, "No such file")
            return io.StringIO(data if isinstance(data, str) else data.decode())

        scope = {"__name__": "__main__", "__builtins__": {
            **vars(builtins), "open": fake_open, "print": lambda *a: self.messages.append(a),
            "__import__": lambda name, *rest: modules[name]}}
        try:
            exec(_code, scope)
        except Reloaded:
            self.reloaded = True
        except _Idle:
            pass
        self.autoreload = runtime.autoreload
        return self.events


def play(data, limit):
    """What a script sends when the Pico is plugged in, and whether the limit cut it short."""
    pico = Pico()
    return [e for e in pico.run(data, limit=limit) if e.device != "sleep"], pico.cut_short
