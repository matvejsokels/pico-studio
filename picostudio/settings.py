"""How the person likes the app to look. Kept apart from the scripts."""
import json
import os
from pathlib import Path

DEFAULTS = {"light": False, "accent": "raspberry"}


class Settings:
    def __init__(self, folder):
        self.path = Path(folder) / "settings.json"
        self.values = dict(DEFAULTS)
        try:
            saved = json.loads(self.path.read_bytes())
        except (OSError, ValueError):
            return      # the defaults will do
        if isinstance(saved, dict):
            self.values.update({name: value for name, value in saved.items()
                                if type(value) is type(DEFAULTS.get(name))})

    def set(self, name, value):
        self.values[name] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.values))
        os.replace(temp, self.path)
