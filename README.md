# Pico Studio

Choose what a Raspberry Pi Pico types, presses and clicks when you plug it into a computer. Build the
script in a window with an on-screen keyboard, save it to the Pico, and it plays every time it's plugged in.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dark.webp">
  <img src="docs/light.webp" alt="The Pico Studio window: a list of scripts, the steps of one script, its settings, and an on-screen keyboard">
</picture>

**[Download Pico-Studio.zip](https://github.com/matvejsokels/pico-studio/releases/latest/download/Pico-Studio.zip)**
for Windows and Linux · **[Install guide with every step](https://matvejsokels.github.io/pico-studio/)**

## What it can do

- **Type** text in 38 keyboard layouts, **press** any key or shortcut, move and click the **mouse**, and **wait**.
- **Repeat** a group of steps, or **record** what you do on your own keyboard.
- **Preview** a script on the on-screen keyboard, without the Pico.
- **Don't run next time** makes the Pico skip its script once.
- Caps Lock is turned off while the Pico types, and put back afterwards.
- Keep several scripts, and export or import them as files.
- Dark and light themes, with six accent colours.

## Install it

You need a Raspberry Pi Pico, a USB cable that carries data, and internet for the first start, which
downloads about 100 MB.

### Windows 10 or 11

1. Install Python from [python.org/downloads](https://www.python.org/downloads/). If you see a box that says
   **Add python.exe to PATH**, tick it first.
2. Open the Start menu, type `python` and press Enter. If it asks something, type `y` and press Enter. When
   you see `>>>`, it works, and you can close the window.
3. Right-click `Pico-Studio.zip` and choose **Extract All**. Avoid folders that OneDrive copies, which often
   includes Documents and Desktop.
4. Open the `Pico-Studio` folder, then the one inside it, and double-click **Pico Studio**, the one listed as
   a Windows Batch File.

### Linux

1. Install what it needs:

   ```sh
   sudo apt install python3-venv udisks2 libegl1 libxcb-cursor0   # Ubuntu, Debian or Mint
   sudo dnf install python3 udisks2 xcb-util-cursor               # Fedora
   sudo pacman -S --needed python udisks2 xcb-util-cursor         # Arch or Manjaro
   ```

2. Extract `Pico-Studio.zip`, open a terminal in the `Pico-Studio` folder and run:

   ```sh
   python3 pico-studio
   ```

### Get the Pico ready

Do this once. Skip it if a drive called `CIRCUITPY` appears when you plug the Pico in.

1. Download the `.uf2` file from
   [circuitpython.org/board/raspberry_pi_pico](https://circuitpython.org/board/raspberry_pi_pico/).
2. Unplug the Pico, hold its **BOOTSEL** button, plug it in, and let go once a drive called `RPI-RP2` appears.
3. Drag the `.uf2` file onto that drive. After a few seconds, a drive called `CIRCUITPY` takes its place.

### Try it

1. Change the text in the first step, and set **Layout** to the layout of the computer you'll plug the Pico into.
2. Press **Save to Pico**.
3. Click into a text editor, unplug the Pico, and plug it back in. It types your text.

The Pico types into whichever window is active, so be careful with keys such as Enter and Delete. If something
goes wrong, the [install guide](https://matvejsokels.github.io/pico-studio/) has the common problems and their fixes.

## What has been tested

It's used on Arch Linux with a real Pico running CircuitPython 11. Every change is also tested automatically on
Ubuntu and Windows with a pretend Pico, and it was started once on Fedora. The window needs a screen with room
for 1120 by 760 points. **On Windows, nobody has tried it with a real Pico yet.** If you do,
please [say how it went](https://github.com/matvejsokels/pico-studio/issues).

## Where things are

- `picostudio/` is the app. `device.py` finds the Pico and saves to it, with `windows.py` for Windows.
- `picostudio/firmware/code.py` runs on the Pico and plays `macro.json`. `boot.py` is only put on
  the Pico for scripts that move the mouse, and takes effect the next time it's plugged in.
- `picostudio/layouts.json` has the keyboard layouts. `tools/make_layouts.py` makes it from the
  computer's own layout definitions (libxkbcommon).
- `docs/` is the website with the install guide. `tools/make_zip.py` packs the download.
- `tests/run` runs the tests. `tests/shot.py` saves a picture of the window.
- `notes/` has the chat this was first built in and the checks for a real Pico. `CLAUDE.md` has the notes for
  Claude Code, which wrote the app.
- `pico-backup/` holds the files that were on the Pico before (pico-ducky, with its own licence).

To run it from a copy of this repository, use `./pico-studio` on Linux or `Pico Studio.bat` on Windows. If
PySide6 is missing, the first start downloads it into the folder `.venv` here.

Your scripts are in `~/.local/share/pico-studio/scripts.json` (`%APPDATA%\pico-studio` on Windows), and the
colours you chose are in `settings.json` next to it. An exported script has the same format as `macro.json` on
the Pico, so that one can be imported too.
