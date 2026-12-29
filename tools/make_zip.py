"""Packs Pico Studio to send to someone: python3 tools/make_zip.py [out.zip]

Only the app, its two starters and the install guide go in, none of the notes or backups.
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "docs" / "index.html"        # also the website
STARTERS = ("Pico Studio.bat", "pico-studio")


def files():
    """(name in the zip, file) for everything that goes in."""
    yield "Install guide.html", GUIDE
    yield from ((name, ROOT / name) for name in STARTERS)
    yield from sorted((p.relative_to(ROOT).as_posix(), p) for p in (ROOT / "picostudio").rglob("*")
                      if p.is_file() and "__pycache__" not in p.parts)


def pack(out):
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, path in files():
            info = zipfile.ZipInfo.from_file(path, f"Pico-Studio/{name}")
            # Linux runs a file only if it's marked as a program
            info.external_attr = (0o100755 if path.name in STARTERS else 0o100644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, path.read_bytes())


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Pico-Studio.zip"
    pack(out)
    print(out, f"{out.stat().st_size / 1024:.0f} KB")
