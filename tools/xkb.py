"""The Linux desktop's own keyboard handling (libxkbcommon), as far as we need it."""
import ctypes
from ctypes import POINTER, Structure, byref, c_char_p, c_int, c_size_t, c_uint32, c_void_p

SCANS = {4 + i: n for i, n in enumerate(  # USB key code -> Linux key number
    (30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50, 49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45,
     21, 44, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 28, 1, 14, 15, 57, 12, 13, 26, 27, 43, 43, 39, 40, 41,
     51, 52, 53, 58))}
SCANS[0x64] = 86
MOD_SCANS = {0x01: 29, 0x02: 42, 0x04: 56, 0x08: 125, 0x10: 97, 0x20: 54, 0x40: 100, 0x80: 126}
LEVEL3 = 0xFE03  # ISO_Level3_Shift, better known as AltGr
CANCELLED, COMPOSING, COMPOSED = 3, 1, 2

lib = ctypes.CDLL("libxkbcommon.so.0")


class Names(Structure):
    _fields_ = [(n, c_char_p) for n in ("rules", "model", "layout", "variant", "options")]


def _function(name, result, *args):
    f = getattr(lib, name)
    f.restype, f.argtypes = result, args
    return f


_context = _function("xkb_context_new", c_void_p, c_int)(0)
_keymap_new = _function("xkb_keymap_new_from_names", c_void_p, c_void_p, POINTER(Names), c_int)
_state_new = _function("xkb_state_new", c_void_p, c_void_p)
_state_unref = _function("xkb_state_unref", None, c_void_p)
_update = _function("xkb_state_update_key", c_int, c_void_p, c_uint32, c_int)
_sym = _function("xkb_state_key_get_one_sym", c_uint32, c_void_p, c_uint32)
_utf32 = _function("xkb_keysym_to_utf32", c_uint32, c_uint32)
_sym_name = _function("xkb_keysym_get_name", c_int, c_uint32, c_char_p, c_size_t)
_table = _function("xkb_compose_table_new_from_locale", c_void_p, c_void_p, c_char_p, c_int)(
    _context, b"en_US.UTF-8", 0)
_compose_new = _function("xkb_compose_state_new", c_void_p, c_void_p, c_int)
_compose_unref = _function("xkb_compose_state_unref", None, c_void_p)
_feed = _function("xkb_compose_state_feed", c_int, c_void_p, c_uint32)
_status = _function("xkb_compose_state_get_status", c_int, c_void_p)
_composed = _function("xkb_compose_state_get_utf8", c_int, c_void_p, c_char_p, c_size_t)
_reset = _function("xkb_compose_state_reset", None, c_void_p)


def name(sym):
    buffer = ctypes.create_string_buffer(64)
    _sym_name(sym, buffer, 64)
    return buffer.value.decode()


class Computer:
    """What a computer set to a layout types when it gets USB keyboard reports."""

    def __init__(self, layout, variant=""):
        names = Names(b"evdev", b"pc105", layout.encode(), variant.encode(), b"")
        self.keymap = _keymap_new(_context, byref(names), 0)
        if not self.keymap:
            raise ValueError(f"no layout {layout}({variant})")
        self.restart()

    def restart(self):
        self.state, self.compose = _state_new(self.keymap), _compose_new(_table, 0)
        self.held, self.text = bytes(8), ""

    def close(self):
        _state_unref(self.state)
        _compose_unref(self.compose)

    def sym(self, code):
        return _sym(self.state, 8 + SCANS[code])

    def sym_of_altgr(self):
        return _sym(self.state, 8 + MOD_SCANS[0x40])

    def modifiers(self, mods, down=True):
        for bit, scan in MOD_SCANS.items():
            if mods & bit:
                _update(self.state, 8 + scan, int(down))

    def feed(self, sym):
        """Text from one key symbol, going through dead keys."""
        _feed(self.compose, sym)
        status = _status(self.compose)
        if status == COMPOSING:
            return ""
        if status == COMPOSED:
            buffer = ctypes.create_string_buffer(32)
            _composed(self.compose, buffer, 32)
            _reset(self.compose)
            return buffer.value.decode()
        if status == CANCELLED:
            _reset(self.compose)
            return "\ufffd"
        value = _utf32(sym)
        return chr(value).replace("\r", "\n") if value else ""

    def report(self, report):
        """Take a USB report the way Linux does: modifiers, then releases, then presses."""
        for bit, scan in MOD_SCANS.items():
            if (report[0] ^ self.held[0]) & bit:
                _update(self.state, 8 + scan, int(bool(report[0] & bit)))
        before, after = set(self.held[2:]) - {0}, [c for c in report[2:] if c]
        for code in before - set(after):
            _update(self.state, 8 + SCANS[code], 0)
        for code in after:
            if code not in before:
                self.text += self.feed(self.sym(code))
                _update(self.state, 8 + SCANS[code], 1)
        self.held = bytes(report)
