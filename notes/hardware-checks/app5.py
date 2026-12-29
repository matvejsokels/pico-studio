# The real app, with a copy of the user's data, against the real Pico. Nothing gets typed.
import json, shutil, subprocess, sys, tempfile, time; P=__import__("os").path.abspath(__file__).rsplit("/", 3)[0]; sys.path.insert(0,P)
from pathlib import Path
from PySide6.QtTest import QTest
from picostudio import app as a, device
from picostudio.backend import Studio
dev=device.detect()[1]; names=("macro.json","code.py","boot.py")
with device.mounted(dev,read_only=True) as r: saved={n:(r/n).read_bytes() for n in names}
j=json.loads(saved["macro.json"]); print("ids in the user's file:",{k:j.get(k) for k in ("test","skip","skip_plug")})
app=a.setup(); tmp=tempfile.TemporaryDirectory(); d=Path(tmp.name); shutil.copy(Path.home()/".local/share/pico-studio/draft.json",d)
st=Studio(d); e=a.create(st); st.toast.connect(lambda t,bad: print("   toast:",t,"(error)" if bad else ""))
def idle():
    end=time.monotonic()+15; QTest.qWait(100)
    while st.busy and time.monotonic()<end: QTest.qWait(30)
    return f"{st.deviceDetail} | in sync {st.inSync} | skipping {st.skipping} | code {st._pico.code} boot {st._pico.boot}"
try:
    QTest.qWait(1200); print("start  :",idle())
    st.save(False); print("saved  :",idle())
    st.setSkip(True); print("skip   :",idle())
    st.setSkip(False); print("undone :",idle())
finally:
    st.shutdown()
    with device.mounted(device.detect()[1]) as r:
        for n in names:
            if (r/n).read_bytes()!=saved[n]: device._replace(r/n,saved[n])
        subprocess.run(["sync","-f",str(r)],check=True)
        print("your files are back:",all((r/n).read_bytes()==saved[n] for n in names),"| on the drive:",sorted(x.name for x in r.iterdir()))
