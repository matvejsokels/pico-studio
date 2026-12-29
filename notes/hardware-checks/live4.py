# No window and no text: watches the Caps Lock light while the Pico restarts.
import glob, subprocess, sys, time
from pathlib import Path
src=open(str(Path(__file__).with_name("live3.py"))).read()
P=str(Path(__file__).resolve().parents[2]); sys.path.insert(0,P)
from picostudio import device, macro
pre=src[src.index("PRE=b'''"):src.index("saved={}")]; exec(pre)
def light(): return max([int(open(f).read()) for f in glob.glob("/sys/class/leds/*capslock/brightness")] or [0])
def safe():
    try: return light()
    except OSError: return None
T0=time.monotonic()
def log(*a): print("%5.1fs"%(time.monotonic()-T0),*a,flush=True)
def check(n,g,w): log("OK  " if g==w else "BAD ",n,"" if g==w else f"got {g!r} wanted {w!r}")
state,dev=device.detect(); assert state=="ready"
start=light(); saved={}
with device.mounted(dev,read_only=True) as root:
    for n in ("macro.json","code.py","boot.py"): saved[n]=(root/n).read_bytes()
import json; print("Pico has",[s["type"] for s in json.loads(saved["macro.json"])["steps"]],"light",start)
CAPS={**macro.new_step("keys"),"strokes":[[0,0x39]]}; SHIFT={**macro.new_step("keys"),"strokes":[[2,0]],"repeat":20,"hold":10}
num=int(time.time())
def put(m,**kw):
    d=device.detect()[1]; reset=kw.pop("reset",None)
    with device.mounted(d) as root:
        files={"macro.json":macro.dumps(m,**kw),"code.py":PATCHED}
        if reset: files["reset.txt"]=reset.encode()
        for name,b in files.items():
            if not (root/name).exists() or (root/name).read_bytes()!=b: device._replace(root/name,b)
        subprocess.run(["sync","-f",str(root)],check=True)
def restart(m,watch,**kw):
    """Changes of the light from the restart until watch seconds after it's back."""
    global num; num+=1; old=device.plug_id(device.detect()[1]); put(m,reset="%08x"%num,**kw)
    seen=[]; back=None; end=time.monotonic()+20
    while time.monotonic()<end:
        v=safe()
        if v is not None and (not seen or seen[-1]!=v): seen.append(v)
        if back is None:
            try:
                s,d=device.detect()
                if s=="ready" and device.plug_id(d)!=old: back=time.monotonic(); end=back+watch
            except OSError: pass
        time.sleep(.004)
    assert back,"didn't restart"; return seen
def script(*steps,delay=300): m=macro.new_macro("test",steps=list(steps)); m["start_delay"]=delay; return m
try:
    p=device.plug_id(device.detect()[1]); m=script(CAPS)
    check("runs when plugged in",restart(m,2.5),[start,1-start])
    p=device.plug_id(device.detect()[1]); num+=1; skip="%08x"%num
    check("skips one time",restart(m,3,skip=skip,skip_plug=p),[1-start])
    check("the app sees it as used up",device.read(device.detect()[1]).skipping,False)
    check("runs again after that",restart(m,2.5,skip=skip,skip_plug=p),[1-start,start])
    if start==0:
        num+=1; put(m,test="%08x"%num); t=time.monotonic()
        while light()==0 and time.monotonic()-t<9: time.sleep(.02)
        time.sleep(1)
        check("Caps Lock on at plug-in, no delay: off while typing, then back on",restart(script(SHIFT,delay=0),3),[1,0,1])
finally:
    if light()!=start:
        num+=1; put(script(CAPS),test="%08x"%num); t=time.monotonic()
        while light()!=start and time.monotonic()-t<9: time.sleep(.05)
        time.sleep(.5)
    with device.mounted(device.detect()[1]) as root:
        (root/"reset.txt").unlink(missing_ok=True)
        for name in ("macro.json","boot.py","code.py"): device._replace(root/name,saved[name])
        subprocess.run(["sync","-f",str(root)],check=True)
        log("your files are back:",all((root/k).read_bytes()==d for k,d in saved.items()),"| light as before:",light()==start)
