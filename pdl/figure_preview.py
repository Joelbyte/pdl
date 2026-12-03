"""A preview sheet of figures (pdl/figure.py, pdl/views/figure.view): each figure large, in a
molten-like colouring (the depth inside a segment as its heat: thin parts come out dark red, thick
ones white-hot, as the page's molten look draws them), and at 48 px - about a map tile - both
molten and flat, and at 28 px flat. To check that a figure reads at a glance.

    python -m pdl.figure preview FILE.view [NAME ...] [--out SHEET.png] [--size 256]

NAME picks the figure NAME and its poses (NAME_*); with none, every figure in the file. The
figures are computed here (NumPy); the sheet is drawn with Pillow (pip install pdl[art]). If this
Python has no Pillow, the drawing is handed to one that does: $PDL_PIL_PYTHON, else a python3 found
on the PATH or in the usual places.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

GROUND = (12, 6, 3)
FLAT = (255, 154, 31)


def compute(path: Path, names=(), size: int = 256) -> dict:
    """name -> rows ('#' lit) of the figures the view file holds, size x size: those named and
    their poses (NAME_*), or all of them; in name order."""
    from pdl.figure import load, render
    figs = load(Path(path))
    if names:
        pick = sorted(n for n in figs if any(n == k or n.startswith(k + "_") for k in names))
        missing = [k for k in names if not any(n == k or n.startswith(k + "_") for n in figs)]
        if missing:
            raise SystemExit(f"{path}: no figure {', '.join(missing)}")
    else:
        pick = sorted(figs)
    return {n: render(figs[n], size) for n in pick}


def draw(data: dict, out: Path):
    """The sheet of the figures' rows (name -> rows), written to out (Pillow)."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    names = list(data)
    W = 220 if len(names) <= 6 else 150
    f = ImageFont.load_default(size=13)
    cols = min(len(names), 6) or 1
    nrows = (len(names) + cols - 1) // cols
    CH = W + 110
    img = Image.new("RGB", (cols * (W + 10) + 10, nrows * CH), GROUND)
    d = ImageDraw.Draw(img)

    def heat_rgb(m):
        h = m
        for _ in range(3):
            h = h.filter(ImageFilter.MinFilter(5))
        h = h.filter(ImageFilter.GaussianBlur(4))
        r = Image.eval(h, lambda x: int(140 + 115 * x / 255))
        g = Image.eval(h, lambda x: int(30 + 200 * x / 255))
        b = Image.eval(h, lambda x: int(5 + 160 * (x / 255) ** 2))
        return Image.composite(Image.merge("RGB", (r, g, b)), Image.new("RGB", m.size, GROUND), m)

    for k, n in enumerate(names):
        rows = data[n]
        N = len(rows)
        m = Image.new("L", (N, N), 0)
        px = m.load()
        for y, row in enumerate(rows):
            for x, c in enumerate(row):
                if c == "#":
                    px[x, y] = 255
        hot = heat_rgb(m)
        x, y = 10 + (k % cols) * (W + 10), (k // cols) * CH
        img.paste(hot.resize((W, W), Image.LANCZOS), (x, y + 10))
        img.paste(hot.resize((48, 48), Image.LANCZOS), (x, y + W + 18))
        flat = Image.composite(Image.new("RGB", m.size, FLAT), Image.new("RGB", m.size, GROUND), m)
        img.paste(flat.resize((48, 48), Image.LANCZOS), (x + 56, y + W + 18))
        img.paste(flat.resize((28, 28), Image.LANCZOS), (x + 112, y + W + 28))
        d.text((x, y + W + 74), n, font=f, fill=(240, 200, 150))
    img.save(out)


def _has_pil(py) -> bool:
    try:
        return subprocess.run([py, "-I", "-c", "import PIL"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def pil_python():
    """A Python that has Pillow: $PDL_PIL_PYTHON, else a python3 on the PATH
    or in the usual places. None if there is none."""
    if os.environ.get("PDL_PIL_PYTHON"):
        return os.environ["PDL_PIL_PYTHON"]
    seen = set()        # (a venv's python is a link to its base one: the base may have Pillow)
    dirs = os.environ.get("PATH", "").split(os.pathsep) + ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"]
    for d in dirs:
        for exe in ("python3", "python"):
            py = shutil.which(exe, path=d) if d else None
            if py and py not in seen:
                seen.add(py)
                if _has_pil(py):
                    return py
    return None


def draw_anywhere(data: dict, out: Path):
    """draw, here if this Python has Pillow, else in one that has."""
    try:
        import PIL  # noqa: F401
    except ImportError:
        py = pil_python()
        if not py:
            raise SystemExit("drawing the sheet needs Pillow: pip install 'pdl[art]' (or set PDL_PIL_PYTHON)")
        with tempfile.TemporaryDirectory() as tmp:
            j = Path(tmp) / "figures.json"
            j.write_text(json.dumps(data))
            subprocess.run([py, "-I", str(Path(__file__).resolve()), "--draw", str(j), str(out)], check=True)
        return
    draw(data, out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pdl.figure preview", description=__doc__.split("\n\n")[0])
    ap.add_argument("view", type=Path, help="a view file of figures (its libraries and use_view lines are read)")
    ap.add_argument("names", nargs="*", help="figures to show, each with its poses NAME_* (default: all)")
    ap.add_argument("--out", type=Path, help="the sheet (default: NAME[_NAME...].png, or the file's name .png, here)")
    ap.add_argument("--size", type=int, default=256, help="dots across the large picture (default 256)")
    a = ap.parse_args(argv)
    data = compute(a.view, a.names, a.size)
    out = a.out or Path(("_".join(a.names) if a.names else a.view.stem) + ".png")
    draw_anywhere(data, out)
    print("wrote", out, list(data))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--draw"]:     # (the drawing alone, in a Python with Pillow: JSON in, PNG out)
        draw(json.loads(Path(sys.argv[2]).read_text()), Path(sys.argv[3]))
    else:
        main()
