# Pico Studio

PySide6/QML desktop app for Linux and Windows that sets what a Raspberry Pi Pico (RP2040, CircuitPython 11.0.1) types,
presses and clicks as a USB keyboard and mouse when it's plugged in. See README.md for the files.

## What the user asked for

- The Pico runs its script when plugged in, really fast.
- The app must be really pretty and have a virtual keyboard. "Make no mistakes."
- Press steps: letters can repeat, the real keyboard can add keys, and a key is removed by clicking
  it in the step, never on the virtual keyboard.
- Several named scripts, Caps Lock handling, a "Don't run next time" button (works once), preview
  without the Pico, mouse steps, more keyboard layouts.
- Repeating a group of steps, recording from the keyboard, exporting and importing scripts, a light
  theme and accent colours.
- A step-by-step install guide for Windows and Linux, and an app that works on both.

## Commands

- `./pico-studio` starts the app.
- `tests/run` runs every suite in parallel (about 10 s). Names of window tests can't contain digits.
- `python3 tests/shot.py out.png <scene>` renders the window off-screen. Look at it after UI changes,
  in both themes (`LOOK="light blue"`) and at the smallest size (`1120x760`).
- `python3 tools/make_layouts.py` regenerates `picostudio/layouts.json`.
- `python3 tools/make_zip.py` packs `Pico-Studio.zip` for other people. It leaves out notes and backups.

## GitHub

- The repo is `matvejsokels/pico-studio` (public). `docs/index.html` is the install guide: it's the
  website (GitHub Pages) and also goes in the zip.
- People download the zip from the latest release, so app changes reach them only with a new one:
  `python3 tools/make_zip.py && gh release create vX.Y Pico-Studio.zip`.
- Each push runs the tests on Linux and on real Windows (`.github/workflows/tests.yml`).
- `.gitignore` keeps private files out, above all `pico-backup/secrets.py` (Wi-Fi password).

## How it works

- `firmware/code.py` runs the script only when `run_reason` is STARTUP. A save causes an
  auto-reload, which plays only if `macro.json` has a new `test` id.
- `microcontroller.nvm`: bytes 0-7 last test id, 8-15 last used skip id, 16 Caps Lock state.
- "Don't run next time" is a `skip` id plus `skip_plug` in `macro.json`. The Pico can't write to its
  own drive, so the app treats the skip as used once `device.plug_id()` has changed.
- CircuitPython forgets the computer's lights report on every restart, so the firmware keeps
  watching Caps Lock while it waits and stores it in nvm.
- A repeat is a "loop" step and an "end" step in the flat list, never nested. `macro.passes` says
  what a step may move past; the end isn't counted in step numbers (`macro.number`).
- `recording.py` keeps every press with its time and turns them into steps at the end. Only keys
  pressed in our own window can be recorded, and the desktop keeps some, such as Super.
- Colours only come from `Theme.qml`. Text needs a contrast of 4.5 in both themes.
- In the list of steps, don't animate a card's `x`: the list's move transition puts an old one back.
- It's a `QApplication` because KDE's own file dialog needs that.
- "Move to" needs our `boot.py` (absolute pointer) and one replug after it's first installed.
- Windows: `device.WINDOWS` picks the other way in `device.py`, `windows.py` asks Windows about drives
  and when the Pico was plugged in, and `keys.WINDOWS_SCAN` has its key numbers. Always give
  `read_text`/`write_text` an encoding. Checked under Wine and on GitHub's Windows machines, never
  with a real Pico on Windows.
- `pico-studio` uses the computer's PySide6 if there is one, otherwise its own `.venv`.
- `simulate.py` runs the real firmware against pretend hardware; the preview and tests use it.
- Bump the number in the first line of `firmware/code.py` or `boot.py` when changing it, and keep
  the start of that line: it's how the app recognises its own files.

## Working with the real Pico

- The drive is CIRCUITPY, mounted with `udisksctl`. There's no access to `/dev/ttyACM0` or `/dev/input`.
- Read the user's `macro.json`, `code.py` and `boot.py` first, put them back afterwards and compare.
- A restarting Pico types into whatever window has focus, and restarting it can take focus away
  from a test window. Prefer watching the Caps Lock light (`notes/hardware-checks/live4.py`), or not
  typing at all (`app5.py`). `live3.py inputs` types into its own window; its `restart` mode is the
  one that lost focus. These are raw one-off scripts: `live4.py` loads part of `live3.py`, and
  `app5.py` expects the old `draft.json`. `loop6.py` checks a repeat with only the Caps Lock light.
- Before putting back a `macro.json` that has a "test" id, take that out, or the Pico plays it.
- `~/.local/share/pico-studio/` is the user's data. Test with a copy.
- `pico-backup/` is the only full copy of the original pico-ducky files. Keep it.
