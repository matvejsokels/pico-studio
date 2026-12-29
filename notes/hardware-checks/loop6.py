# No text: plays a repeat of Caps Lock presses on the real Pico and watches the light.
import glob, subprocess, sys, tempfile, time
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parents[2]))
from picostudio import device, macro
def light(): return max([int(open(f).read()) for f in glob.glob("/sys/class/leds/*capslock/brightness")] or [0])
state, dev = device.detect(); assert state == "ready"
saved = {}
with device.mounted(dev, read_only=True) as root:
    for n in ("macro.json", "code.py", "boot.py"):
        if (root / n).exists(): saved[n] = (root / n).read_bytes()
assert b'"test"' not in saved["macro.json"], "putting this back would play it"
start = light()
CAPS = {**macro.new_step("keys"), "strokes": [[0, 0x39]]}
def wait(ms): return {"type": "wait", "ms": ms}
script = macro.new_macro("test", steps=[
    {"type": "loop", "repeat": 5}, CAPS, wait(250), {"type": "end"}, wait(900),
    {"type": "loop", "repeat": 1}, CAPS, {"type": "end"}])
script["start_delay"] = 0
def play(m, seconds):
    with tempfile.TemporaryDirectory() as t: device.write(dev, m, Path(t), test=True)
    seen, now, end = [], light(), time.monotonic() + seconds
    while time.monotonic() < end:
        if light() != now: now = light(); seen.append(time.monotonic())
        time.sleep(.004)
    return seen
try:
    seen = play(script, 11)
    gaps = [round((b - a) * 1000) for a, b in zip(seen, seen[1:])]
    print("light changed", len(seen), "times (6 wanted), ms between:", gaps)
    print("OK" if len(seen) == 6 and all(240 < g < 400 for g in gaps[:4]) and 1100 < gaps[4] < 1400 else "BAD")
finally:
    if light() != start: play(macro.new_macro("back", steps=[CAPS]), 8)
    with device.mounted(dev) as root:
        for name in ("macro.json", "boot.py", "code.py"):
            if name in saved: device._replace(root / name, saved[name])
        subprocess.run(["sync", "-f", str(root)], check=True)
        print("your files are back:", all((root / k).read_bytes() == d for k, d in saved.items()),
              "| light as before:", light() == start)
