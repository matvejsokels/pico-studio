"""What a computer makes of the reports the Pico sends."""
from picostudio.simulate import Pico    # noqa: F401 - the tests take it from here

# A US keymap written out by hand rather than shared with the program.
US = {0x28: "\n\n", 0x2B: "\t\t", 0x2C: "  ", 0x2D: "-_", 0x2E: "=+", 0x2F: "[{", 0x30: "]}",
      0x31: "\\|", 0x33: ";:", 0x34: "'\"", 0x35: "`~", 0x36: ",<", 0x37: ".>", 0x38: "/?",
      0x1E: "1!", 0x1F: "2@", 0x20: "3#", 0x21: "4$", 0x22: "5%", 0x23: "6^", 0x24: "7&",
      0x25: "8*", 0x26: "9(", 0x27: "0)"}
US.update({4 + i: chr(97 + i) + chr(65 + i) for i in range(26)})


def as_text(events, caps=False):
    """A character for each key that goes from up to down, with Caps Lock like Linux and Windows."""
    out, held = "", set()
    for event in events:
        if event.device != "kbd":
            continue
        report = event.value
        now = {c for c in report[2:] if c}
        for code in now - held:
            if code == 0x39:
                caps = not caps
                continue
            char = US[code][1 if report[0] & 0x22 else 0]
            out += char.swapcase() if caps and char.isalpha() else char
        held = now
    return out
