# pico-studio firmware 4
# Plays /macro.json as USB keyboard and mouse input when the Pico is plugged in.
# Written by Pico Studio, which replaces this file when it changes. Edit scripts there.
import json
import time

import microcontroller
import supervisor
import usb_hid

TEST_COUNTDOWN = 3  # seconds to click into another window after "Save and test"
ID_LENGTH = 8
# Places in the memory that survives unplugging
TEST_SLOT = 0       # the last test played
SKIP_SLOT = 8       # the last "don't run next time" used up
CAPS_SLOT = 16      # whether Caps Lock was on when last heard: 0, 1, or 255 for unknown

# Characters by USB key code, starting at code 4 (US layout). "\0" marks keys with none.
PLAIN = "abcdefghijklmnopqrstuvwxyz1234567890\n\0\0\t -=[]\\\0;'`,./"
SHIFTED = "ABCDEFGHIJKLMNOPQRSTUVWXYZ!@#$%^&*()\0\0\0\0\0_+{}|\0:\"~<>?"
LEFT_SHIFT = 0x02
CAPS_LOCK = 0x39
CAPS_LIGHT = 0x02   # its bit in the lights report the computer sends
MEDIA = 0x10000     # marks a media key

MOUSE_SETTLE_MS = 20        # the computer sees the keyboard and mouse as separate devices
MOUSE_CLICK_GAP_MS = 30
MOUSE_SCROLL_GAP_MS = 10


def find_device(usage_page, usage):
    for device in usb_hid.devices:
        if device.usage_page == usage_page and device.usage == usage:
            return device
    raise RuntimeError("USB device missing; unplug the Pico and plug it back in")


def send(device, report):
    # send_report raises while the computer is busy; that report was not sent, so retry.
    deadline = time.monotonic() + 5
    while True:
        try:
            device.send_report(report)
            return
        except (OSError, RuntimeError):
            if time.monotonic() > deadline:
                raise
            time.sleep(0.002)


def pause(ms):
    if ms > 0:
        time.sleep(ms / 1000)


def us_strokes(ch):
    if ch != "\0":
        code = PLAIN.find(ch)
        if code >= 0:
            return ((0, code + 4),)
        code = SHIFTED.find(ch)
        if code >= 0:
            return ((LEFT_SHIFT, code + 4),)
    return ()


class Player:
    def __init__(self, macro, caps):
        self.macro = macro
        self.key_delay = macro.get("key_delay", 0)
        self.keymap = macro.get("keymap", {})
        self.keyboard = find_device(0x01, 0x06)
        self.mouse = find_device(0x01, 0x02)
        self.consumer = find_device(0x0C, 0x01)
        self.report = bytearray(8)  # modifiers, reserved, six keys
        self.caps = caps            # Caps Lock on the computer: True, False or None (unknown)
        self.caps_wanted = False    # what the script expects: off, until it presses Caps Lock
        self.caps_flipped = False   # whether to put it back at the end

    def press(self, mods, codes):
        self.report[0] = mods
        for i in range(6):
            self.report[2 + i] = codes[i] if i < len(codes) else 0
        send(self.keyboard, self.report)

    def release(self):
        self.press(0, ())

    # Caps Lock would swap capitals and small letters, so it's switched off while typing.

    def hear_caps(self):
        lights = self.keyboard.get_last_received_report()
        if lights:
            self.caps = bool(lights[0] & CAPS_LIGHT)

    def flip_caps(self):
        self.release()
        self.press(0, (CAPS_LOCK,))
        pause(20)
        self.release()
        self.caps_flipped = not self.caps_flipped

    def fix_caps(self):
        """Switch Caps Lock to what the script expects. True if that pressed a key."""
        self.hear_caps()
        if self.caps is None or self.caps == self.caps_wanted:
            return False
        self.flip_caps()
        for _ in range(60):
            pause(5)
            self.hear_caps()
            if self.caps == self.caps_wanted:
                return True
        self.caps = None  # no answer, so stop guessing
        return True

    def text(self, text):
        last_mods = last_code = 0
        for ch in text:
            for mods, code in self.keymap.get(ch) or us_strokes(ch):
                if self.fix_caps():
                    last_code = 0
                # Going straight from one key to the next is fastest. A repeated letter, or a
                # change of Shift, needs a release in between to come out right.
                if last_code and (code == last_code or mods != last_mods):
                    self.release()
                self.press(mods, (code,))
                last_mods, last_code = mods, code
                if self.key_delay:
                    self.release()
                    last_code = 0
            pause(self.key_delay)
        self.release()

    def stroke(self, mods, codes, hold):
        self.fix_caps()
        media = codes[0] - MEDIA if codes and codes[0] >= MEDIA else 0
        self.press(mods, () if media else codes)
        if media:
            send(self.consumer, bytes((media & 0xFF, media >> 8)))
        pause(hold)
        if media:
            send(self.consumer, b"\0\0")
        self.release()
        if CAPS_LOCK in codes:
            # The script did this on purpose. Wait to hear about it before checking again.
            self.caps_wanted = not self.caps_wanted
            self.caps = None
        pause(self.key_delay)

    def keys(self, step):
        strokes = [(mods, (code,) if code else ()) for mods, code in step["strokes"]]
        if step.get("together"):
            all_mods, all_codes = 0, ()
            for mods, codes in strokes:
                all_mods |= mods
                all_codes += codes
            strokes = [(all_mods, all_codes)]
        for _ in range(step.get("repeat", 1)):
            for mods, codes in strokes:
                self.stroke(mods, codes, step.get("hold", 0))

    def use_mouse(self, step):
        pause(MOUSE_SETTLE_MS)
        action = step["action"]
        if action == "move":
            pointer = find_device(0x01, 0x01)
            x = step["x"] * 32767 // 10000
            y = step["y"] * 32767 // 10000
            # Computers ignore a position they've already been told, even if the pointer
            # has moved since, so start one unit away.
            for px in (x - 1 if x else 1, x):
                send(pointer, bytes((0, px & 0xFF, px >> 8, y & 0xFF, y >> 8)))
        elif action == "click":
            for _ in range(step.get("repeat", 1)):
                send(self.mouse, bytes((step["button"], 0, 0, 0)))
                pause(step.get("hold", 0))
                send(self.mouse, b"\0\0\0\0")
                pause(max(self.key_delay, MOUSE_CLICK_GAP_MS))
        elif action == "scroll":
            for _ in range(step["amount"]):
                send(self.mouse, b"\0\0\0\x01" if step["up"] else b"\0\0\0\xff")
                pause(max(self.key_delay, MOUSE_SCROLL_GAP_MS))
        pause(MOUSE_SETTLE_MS)

    def play_steps(self, steps):
        i = loop = left = 0
        while i < len(steps):
            step = steps[i]
            kind = step["type"]
            if kind == "text":
                self.text(step["text"])
            elif kind == "keys":
                self.keys(step)
            elif kind == "mouse":
                self.use_mouse(step)
            elif kind == "wait":
                pause(step["ms"])
            elif kind == "loop":    # what follows, up to "end", is played this many times
                loop, left = i, step["repeat"]
            elif kind == "end":
                left -= 1
                if left > 0:
                    i = loop
            i += 1

    def play(self):
        try:
            for _ in range(self.macro.get("repeat", 1)):
                self.play_steps(self.macro["steps"])
        finally:
            # Never leave a key or button held down, whatever went wrong.
            if self.caps_flipped:
                self.flip_caps()
                if self.caps is not None:
                    self.caps = not self.caps
            self.release()
            send(self.consumer, b"\0\0")
            send(self.mouse, b"\0\0\0\0")
            if self.caps_wanted:
                # The script ended with Caps Lock switched. Hear the answer before leaving.
                for _ in range(100):
                    if self.caps is not None:
                        break
                    pause(5)
                    self.hear_caps()


def is_new(ident, slot):
    """True for a request that hasn't been dealt with yet."""
    return len(ident) == ID_LENGTH and \
        bytes(microcontroller.nvm[slot:slot + ID_LENGTH]) != ident


def remember_caps(caps):
    value = 255 if caps is None else int(caps)
    if microcontroller.nvm[CAPS_SLOT] != value:
        microcontroller.nvm[CAPS_SLOT] = value


def play(macro, caps):
    player = Player(macro, caps)
    try:
        player.play()
    finally:
        if player.caps is not None:
            remember_caps(player.caps)


def wait_for_changes():
    """Keep track of Caps Lock until a new file arrives, which restarts this program.

    CircuitPython forgets the computer's last lights report on every restart, and the
    computer only sends one when something changes.
    """
    supervisor.runtime.autoreload = True
    keyboard = find_device(0x01, 0x06)
    while True:
        lights = keyboard.get_last_received_report()
        if lights:
            remember_caps(bool(lights[0] & CAPS_LIGHT))
        time.sleep(0.05)


def main():
    plugged_in = supervisor.runtime.run_reason == supervisor.RunReason.STARTUP
    # Computers often write to the drive just after it appears, and that would restart
    # this program halfway through typing.
    supervisor.runtime.autoreload = not plugged_in
    played = False
    try:
        if plugged_in:
            remember_caps(None)  # this may be another computer
        with open("/macro.json") as f:
            macro = json.load(f)
        test, skip = macro.get("test", "").encode(), macro.get("skip", "").encode()
        new_test = is_new(test, TEST_SLOT)
        if plugged_in:
            if new_test:
                microcontroller.nvm[TEST_SLOT:TEST_SLOT + ID_LENGTH] = test
            skipping = is_new(skip, SKIP_SLOT)
            if skipping:
                microcontroller.nvm[SKIP_SLOT:SKIP_SLOT + ID_LENGTH] = skip
            if macro.get("enabled", True) and not skipping:
                while not supervisor.runtime.usb_connected:
                    time.sleep(0.01)
                pause(macro.get("start_delay", 0))
                played = True
                play(macro, None)
        elif new_test:
            time.sleep(TEST_COUNTDOWN)
            supervisor.runtime.autoreload = False
            microcontroller.nvm[TEST_SLOT:TEST_SLOT + ID_LENGTH] = test
            caps = microcontroller.nvm[CAPS_SLOT]
            played = True
            play(macro, None if caps == 255 else bool(caps))
    except Exception as e:
        print("Pico Studio:", repr(e))
    if played:
        # Start over to pick up anything saved while typing. The run reason is no longer
        # STARTUP, so this doesn't type again.
        supervisor.reload()
    wait_for_changes()


main()
