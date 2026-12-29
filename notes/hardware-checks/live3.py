import glob, json, subprocess, sys, time
from pathlib import Path
P=str(Path(__file__).resolve().parents[2]); sys.path.insert(0,P)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPlainTextEdit
from picostudio import device, keys, macro
OUT=Path(sys.argv[1]); OUT.mkdir(exist_ok=True)
def caps_led(): return [open(f).read().strip() for f in sorted(glob.glob("/sys/class/leds/*capslock/brightness"))]
app=QApplication(sys.argv); seen=[]; MODE=sys.argv[2]; T0=time.monotonic()
def log(*a): print("%5.1fs"%(time.monotonic()-T0),*a,flush=True)
app.focusWindowChanged.connect(lambda f: log("focus:",f.title() if f else "some other program"))
class Box(QPlainTextEdit):
    def __init__(s): super().__init__(); s.setMouseTracking(True); s.viewport().setMouseTracking(True); s.setPlainText(""); s.setWindowTitle("Pico hardware test, closes by itself")
    def mouseMoveEvent(s,e): seen.append(("at",round(e.globalPosition().x()),round(e.globalPosition().y())))
    def mousePressEvent(s,e): seen.append(("press",e.button().name,round(e.position().x()),round(e.position().y())))
    def mouseDoubleClickEvent(s,e): seen.append(("double",e.button().name))
    def mouseReleaseEvent(s,e): pass
    def contextMenuEvent(s,e): pass
    def wheelEvent(s,e): seen.append(("wheel",e.angleDelta().y()))
w=Box(); w.showFullScreen(); w.activateWindow()
for _ in range(100):
    QTest.qWait(100)
    if w.isActiveWindow(): break
else: sys.exit("window never got focus; nothing was sent")
QTest.qWait(500)
state,dev=device.detect(); assert state=="ready"
PRE=b'''
import microcontroller as _m, supervisor as _s, time as _t
try:
    with open("/reset.txt") as _f: _r=_f.read().encode()
except OSError: _r=b""
if len(_r)==8 and _s.runtime.run_reason!=_s.RunReason.STARTUP and bytes(_m.nvm[40:48])!=_r:
    _t.sleep(2); _m.nvm[40:48]=_r; _m.reset()
'''
first,rest=device.OURS["code.py"].split(b"\n",1); PATCHED=first+PRE+rest
saved={}
with device.mounted(dev,read_only=True) as root:
    for n in ("macro.json","code.py","boot.py"): saved[n]=(root/n).read_bytes(); (OUT/n).write_bytes(saved[n])
print("saved your files:",{n:len(d) for n,d in saved.items()}, "caps lights before", caps_led(), flush=True)
n=int(time.time())
def put(m,**kw):
    global dev
    dev=device.detect()[1]
    with device.mounted(dev) as root:
        files={"macro.json":macro.dumps(m,**{k:v for k,v in kw.items() if k!="reset"}),"code.py":PATCHED,"boot.py":device.OURS["boot.py"]}
        if kw.get("reset"): files["reset.txt"]=kw["reset"].encode()
        for name,d in files.items():
            if not (root/name).exists() or (root/name).read_bytes()!=d: device._replace(root/name,d)
        subprocess.run(["sync","-f",str(root)],check=True)
def ident():
    global n; n+=1; return "%08x"%n
def text(): return w.toPlainText()
def wait(cond,sec):
    end=time.monotonic()+sec
    while time.monotonic()<end and not cond(): QTest.qWait(50)
    return cond()
def check(name,got,want):
    print("OK  " if got==want else "BAD ",name,"" if got==want else f"got {got!r} wanted {want!r}",flush=True)
def restart(m,label,**kw):
    old=device.plug_id(dev); put(m,reset=ident(),**kw)
    def back():
        s,d=device.detect()
        try: return s=="ready" and device.plug_id(d)!=old
        except OSError: return False
    ok=wait(back,20); print("    restarted" if ok else "    NO RESTART",label,flush=True)
def m_(*steps): 
    m=macro.new_macro("test",steps=[{**macro.new_step(s["type"]),**s} for s in steps]); m["start_delay"]=1500; return m
def focus():
    if not w.isActiveWindow(): w.activateWindow(); wait(w.isActiveWindow,2)
    if not w.isActiveWindow(): raise SystemExit("lost focus, stopping")
def run_test(m,done):
    focus(); m["start_delay"]=0; put(m,test=ident()); ok=wait(done,9); QTest.qWait(350); log("played" if ok else "NOTHING SEEN")
try:
    if MODE=="restart":
        a=m_({"type":"text","text":"Plugged in. "})
        restart(a,"normal"); wait(lambda:len(text())>=12,8); check("runs when plugged in",text(),"Plugged in. ")
        p=device.plug_id(device.detect()[1]); skip=ident()
        focus(); restart(a,"with skip",skip=skip,skip_plug=p); QTest.qWait(3500); check("skips one time",text(),"Plugged in. ")
        c=device.read(device.detect()[1]); check("app sees the skip as used, mouse ready",(c.skipping,c.pointer_ready),(False,True))
        CAPS={"type":"keys","strokes":[[0,0x39]]}; before=caps_led(); w.clear()
        run_test(m_(CAPS),lambda:caps_led()!=before); print("    lights",caps_led())
        a["start_delay"]=0; a["steps"][0]["text"]="Hello aBc"
        focus(); restart(a,"again, Caps Lock on, no delay",skip=skip,skip_plug=p); wait(lambda:len(text())>=9,8); QTest.qWait(400); check("runs again after that, right case",text(),"Hello aBc")
        check("Caps Lock put back on",caps_led()!=before,True)
    else:
        CAPS={"type":"keys","strokes":[[0,0x39]]}
        before=caps_led()
        run_test(m_(CAPS),lambda:caps_led()!=before); on=caps_led(); check("Caps Lock is now on",set(on)-set(before)!=set() or on!=before,True); print("    lights",before,on)
        run_test(m_({"type":"text","text":"Hello aBc 1!"}),lambda:len(text())>=12); check("text right with Caps Lock on",text(),"Hello aBc 1!"); check("Caps Lock put back on",caps_led(),on)
        run_test(m_({"type":"text","text":" Again"},CAPS),lambda:len(text())>=18 and caps_led()==before); check("and a second time",text(),"Hello aBc 1! Again"); check("Caps Lock off, by the script",caps_led(),before)
        g,v=w.screen().geometry(),w.screen().virtualGeometry(); print("    window on",g.getRect(),"of",v.getRect())
        pts=[(.25,.25),(.75,.6),(.5,.5)]; mv=[]
        want=[(g.x()+g.width()*x,g.y()+g.height()*y) for x,y in pts]
        for X,Y in want: mv+=[{"type":"mouse","action":"move","x":round((X-v.x())/v.width()*10000),"y":round((Y-v.y())/v.height()*10000)},{"type":"wait","ms":250}]
        seen.clear()
        run_test(m_(*mv),lambda:any(s[0]=="at" and abs(s[1]-want[2][0])<=2 and abs(s[2]-want[2][1])<=2 for s in seen)); at=[s for s in seen if s[0]=="at"]; got=[min(at,key=lambda s:abs(s[1]-X)+abs(s[2]-Y),default=None) for X,Y in want]
        print("    wanted",want,"got",got); check("mouse lands within 2 pixels",all(q and abs(q[1]-X)<=2 and abs(q[2]-Y)<=2 for q,(X,Y) in zip(got,want)),True)
        last=at[-1] if at else None
        if last and abs(last[1]-want[-1][0])<=2 and w.isActiveWindow():
            seen.clear(); run_test(m_(mv[-2],{"type":"mouse","action":"click","repeat":2},{"type":"mouse","action":"click","button":2},{"type":"mouse","action":"scroll","amount":3},{"type":"mouse","action":"scroll","amount":2,"up":True}),lambda:sum(s[0]=="wheel" and s[1]>0 for s in seen)>=2)
            ev=[s for s in seen if s[0]!="at"]; print("    ",ev)
            check("clicks",[s[:2] for s in ev if s[0]!="wheel"],[("press","LeftButton"),("double","LeftButton"),("press","RightButton")])
            check("scroll directions",(sum(s[1] for s in ev if s[0]=="wheel" and s[1]<0),sum(s[1] for s in ev if s[0]=="wheel" and s[1]>0)),(-360,240))
finally:
    if caps_led() and "before" in dir() and caps_led()!=before: run_test(m_(CAPS),lambda:caps_led()==before); print("caps lights reset",caps_led())
    dev=device.detect()[1]
    with device.mounted(dev) as root:
        (root/"reset.txt").unlink(missing_ok=True)
        for name in ("macro.json","boot.py","code.py"): device._replace(root/name,saved[name])
        subprocess.run(["sync","-f",str(root)],check=True)
        print("your files are back:",all((root/k).read_bytes()==d for k,d in saved.items()))
    w.close()
