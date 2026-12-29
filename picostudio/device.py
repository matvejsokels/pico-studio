"""Finds the Pico's drive and copies scripts to and from it."""
import json
import os
import re
import secrets
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from . import macro as macros, windows

WINDOWS = sys.platform == "win32"
BY_LABEL = Path("/dev/disk/by-label")
OURS = {name: (Path(__file__).parent / "firmware" / name).read_bytes()
        for name in ("code.py", "boot.py")}
MARKS = {"code.py": b"# pico-studio firmware", "boot.py": b"# pico-studio boot"}
BOOT_MESSAGE = OURS["boot.py"].splitlines()[0].lstrip(b"# ")    # what boot.py prints
MACRO_NAME = "macro.json"


class DeviceError(Exception):
    """Something went wrong with the Pico, described for the user."""


class Contents(NamedTuple):
    """What's on a Pico."""
    macro: dict | None = None
    code: str = "missing"           # code.py: missing, current, outdated (ours) or foreign
    boot: str = "missing"           # boot.py, likewise
    pointer_ready: bool = False     # it started with our boot.py, so it can move the mouse
    skipping: bool = False          # it won't run the next time it's plugged in


def detect():
    """("ready", device), ("bootloader", device) or ("none", "").

    A device is a path such as /dev/sda1, or a drive such as E:\\ on Windows.
    """
    for label, state in (("CIRCUITPY", "ready"), ("RPI-RP2", "bootloader")):
        if WINDOWS:
            drive = windows.drive(label)
            if drive:
                return state, drive
            continue
        link = BY_LABEL / label
        if link.exists():
            return state, str(link.resolve())
    return "none", ""


def plug_id(device):
    """Text that's different every time the Pico is plugged in."""
    if WINDOWS:
        return f"win-{windows.plugged_in():x}"
    number = os.stat(device).st_rdev
    record = Path(f"/run/udev/data/b{os.major(number)}:{os.minor(number)}").read_text()
    when = re.search(r"^I:(\d+)$", record, re.M)
    boot = Path("/proc/sys/kernel/random/boot_id").read_text()[:8]
    return f"{boot}-{when[1] if when else '?'}"


def _mount_point(device):
    for line in Path("/proc/self/mounts").read_text().splitlines():
        source, target = line.split(" ")[:2]
        if source == device:
            return Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), target))
    return None


def _udisks(action, device, *options):
    try:
        done = subprocess.run(
            ["udisksctl", action, "-b", device, "--no-user-interaction", *options],
            capture_output=True, text=True, timeout=20)
    except FileNotFoundError:
        raise DeviceError("udisksctl is missing. Install the udisks2 package.") from None
    except subprocess.TimeoutExpired:
        raise DeviceError("The Pico isn't responding. Unplug it and plug it back in.") from None
    return done.returncode, done.stderr.strip()


@contextmanager
def mounted(device, read_only=False):
    """The drive's folder. Unmounts afterwards if it wasn't mounted to begin with."""
    root, ours = Path(device) if WINDOWS else _mount_point(device), False
    if root is None:
        code, error = _udisks("mount", device, *(["-o", "ro"] if read_only else []))
        root, ours = _mount_point(device), code == 0
        if root is None:
            raise DeviceError(f"Couldn't open the Pico's drive. {error}")
    try:
        yield root
    except OSError as e:
        raise DeviceError(f"Couldn't use the Pico's drive: {e.strerror or e}") from e
    finally:
        if ours:
            for _ in range(5):  # a file manager may be looking at it for a moment
                if _udisks("unmount", device)[0] == 0 or _mount_point(device) is None:
                    break
                time.sleep(0.3)


def _replace(path, data):
    temp = path.with_name(path.name + ".new")
    try:
        with open(temp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _state(root, name):
    try:
        data = (root / name).read_bytes()
    except FileNotFoundError:
        return "missing"
    if data == OURS[name]:
        return "current"
    return "outdated" if data.startswith(MARKS[name]) else "foreign"


def _pending_skip(root, plug):
    """The "don't run next time" request on the Pico, unless it has been used up.

    A request counts for the first plug-in after it was made, and the Pico can't write to
    its own drive to say so. If it has been replugged since, the request is spent.
    """
    try:
        raw = json.loads((root / MACRO_NAME).read_bytes())
        return raw["skip"] if raw["skip_plug"] == plug and isinstance(raw["skip"], str) else ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def _contents(root, plug):
    try:
        found = macros.loads((root / MACRO_NAME).read_bytes())
    except (FileNotFoundError, macros.MacroError):
        found = None
    try:
        booted = (root / "boot_out.txt").read_bytes()
    except FileNotFoundError:
        booted = b""
    boot = _state(root, "boot.py")
    return Contents(found, _state(root, "code.py"), boot,
                    boot == "current" and BOOT_MESSAGE in booted, bool(_pending_skip(root, plug)))


def read(device):
    with mounted(device, read_only=True) as root:
        return _contents(root, plug_id(device))


def _finish_writing(root, names):
    """Wait until everything is really on the drive."""
    if WINDOWS:     # this also writes down where each file is, now that it has its real name
        for name in names:
            with open(root / name, "r+b") as f:
                os.fsync(f.fileno())
    elif subprocess.run(["sync", "-f", str(root)], capture_output=True).returncode:
        raise DeviceError("The Pico was unplugged before saving finished.")


def files_needed(macro):
    """The programs that have to be on the Pico for a script to work."""
    return ("code.py", "boot.py") if macros.needs_pointer(macro) else ("code.py",)


def _save(root, macro, plug, skip, test=""):
    data = macros.dumps(macro, test=test, skip=skip, skip_plug=skip and plug)
    _replace(root / MACRO_NAME, data)
    for name in files_needed(macro):
        if _state(root, name) != "current":
            _replace(root / name, OURS[name])
    _finish_writing(root, (MACRO_NAME, *files_needed(macro)))
    return _contents(root, plug)


def write(device, macro, backup_dir, test=False, replace_foreign=False):
    """Save a script, and our programs if needed. Returns (contents now, backups made).

    With test, the Pico also plays it once, a few seconds later. Someone else's program is
    only replaced when replace_foreign is set, and is copied to backup_dir first.
    """
    with mounted(device) as root:
        plug = plug_id(device)
        foreign = [n for n in files_needed(macro) if _state(root, n) == "foreign"]
        if foreign and not replace_foreign:
            raise DeviceError(f"There's a different {foreign[0]} on this Pico.")
        backups = []
        for name in foreign:
            backup_dir.mkdir(parents=True, exist_ok=True)
            backups.append(backup_dir / time.strftime(f"{Path(name).stem}-%Y%m%d-%H%M%S.py"))
            backups[-1].write_bytes((root / name).read_bytes())
        test_id = secrets.token_hex(4) if test else ""
        return _save(root, macro, plug, _pending_skip(root, plug), test_id), backups


def set_skip(device, skip):
    """Make the Pico do nothing the next time it's plugged in, or take that back."""
    with mounted(device) as root:
        plug = plug_id(device)
        now = _contents(root, plug)
        if now.macro is None or now.code not in ("current", "outdated"):
            raise DeviceError("There's no Pico Studio script on this Pico.")
        return _save(root, now.macro, plug, secrets.token_hex(4) if skip else "")
