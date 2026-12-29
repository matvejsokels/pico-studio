"""The scripts kept on this computer, and script files to keep or share."""
import json
import os
import re
from pathlib import Path

from . import macro as macros

MAX_FILE = 4 * 1024 * 1024      # far more than any script; don't read a film by accident


def file_name(name):
    """A script's name as a file name that works on every system."""
    return (re.sub(r'[\x00-\x1f<>:"/\\|?*]', "-", name).strip(". ") or "Script") + ".json"


def export_file(path, macro):
    path.write_text(json.dumps(macros.normalise(macro), indent=2) + "\n")


def import_file(path):
    """The script in a file; OSError or MacroError if that doesn't work."""
    with open(path, "rb") as f:
        data = f.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise macros.MacroError("too big to be a Pico Studio script")
    macro = macros.loads(data)
    macro["name"] = " ".join(macro["name"].split())
    return macro


class Library:
    """All scripts and which one is open, in a single file."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.path = self.folder / "scripts.json"
        self.scripts, self.current = [], 0
        self.fresh = False      # nothing of the user's to lose yet
        self._load()
        if not self.scripts:
            self.scripts, self.fresh = [macros.default_macro()], True
        self.current = max(0, min(self.current, len(self.scripts) - 1))

    def _load(self):
        try:
            raw = json.loads(self.path.read_bytes())
            entries, self.current = raw["scripts"], int(raw["current"])
            if not isinstance(entries, list):
                raise TypeError("scripts isn't a list")
        except FileNotFoundError:
            self._load_old_draft()
            return
        except (OSError, ValueError, KeyError, TypeError):
            self._keep_aside(self.path, ".damaged.json")
            return
        damaged = False
        for entry in entries:
            try:
                self.scripts.append(macros.normalise(entry))
            except macros.MacroError:
                damaged = True
        if damaged:     # go on with the good ones, but don't throw the rest away
            self._keep_aside(self.path, ".damaged.json")

    def _load_old_draft(self):
        """Earlier versions kept a single script in draft.json."""
        old = self.folder / "draft.json"
        try:
            self.scripts = [macros.loads(old.read_bytes())]
        except FileNotFoundError:
            return
        except (OSError, macros.MacroError):
            self._keep_aside(old, ".damaged.json")
            return
        self.save()
        self._keep_aside(old, ".old.json")

    @staticmethod
    def _keep_aside(path, suffix):
        try:
            path.replace(path.with_suffix(suffix))
        except OSError:
            pass

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps({"current": self.current, "scripts": self.scripts}))
        os.replace(temp, self.path)

    def free_name(self, wanted):
        """wanted, or wanted with a number if it's taken."""
        taken, name, n = {s["name"] for s in self.scripts}, wanted, 2
        while name in taken:
            tail = f" {n}"
            name, n = wanted[:macros.MAX_NAME - len(tail)] + tail, n + 1
        return name
