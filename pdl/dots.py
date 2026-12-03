"""Dot pictures: small pictures drawn by hand as rows of text ('#' a lit dot, '.' a dark one), in
the manner of PLATO's loadable characters (8 x 16 dots each; a 16 x 16 picture is two side by
side). They go into a view file as facts, `dots(Name, Row, Text)`, between two marker lines; the
page draws a point whose glyph has dots as round dots with the panel's glow (pdl/web/static/view.js).

    from pdl import dots
    pics = {"key": "....##..\\n...#..#.\\n..."}           # name -> rows, one text line a row
    dots.write_view(Path("game.view"), dots.facts(pics, w=8, h=8))
    dots.preview(pics, Path("pics.png"), w=8, h=8)    # (needs Pillow: pip install pdl[art])

or from the command line, with a Python file that defines a dict PICTURES (or SPRITES) - and, if
it likes, NOTE (the comment after the begin marker) and W, H (the size, if not 16 x 16):

    python -m pdl.dots write PICTURES.py GAME.view [--size 16x16] [--begin ...] [--end ...] [--note ...]
    python -m pdl.dots preview PICTURES.py OUT.png [--size 16x16] [--scale 9]
"""
from __future__ import annotations

import argparse
import runpy
from pathlib import Path

BEGIN, END = "% @dots begin", "% @dots end"
CELL = 8             # (dots across one of PLATO's characters)


def rows(text: str, w: int = 16, h: int = 16, name: str = "") -> list[str]:
    """A picture's rows, checked: h lines of w dots, each '#' or '.'."""
    r = text.strip("\n").split("\n")
    assert len(r) == h, f"{name}: {len(r)} rows"
    for i, line in enumerate(r):
        assert len(line) == w and set(line) <= {"#", "."}, f"{name} row {i}: {line!r} ({len(line)})"
    return r


def characters(r: list[str], cell: int = CELL) -> int:
    """How many of PLATO's characters (cell dots wide) the rows take: an empty one takes none."""
    w = len(r[0]) if r else 0
    return sum(1 for x0 in range(0, w, cell) if any("#" in line[x0:x0 + cell] for line in r))


def facts(pictures: dict, w: int = 16, h: int = 16, begin: str = BEGIN, end: str = END,
          note: str = "", pred: str = "dots") -> str:
    """The block of facts, pred(Name, Row, Text), a line a picture, between the marker lines.
    note: text after the begin marker (it may run on to further comment lines)."""
    out = [begin + (" " + note if note else "")]
    for name, text in pictures.items():
        out.append(" ".join(f'{pred}({name}, {i}, "{line}").' for i, line in enumerate(rows(text, w, h, name))))
    out.append(end)
    return "\n".join(out)


def write_view(view: Path, block: str, begin: str = BEGIN, end: str = END) -> bool:
    """Put the block in the view file in place of the one between the markers (or at its end).
    True if the file changed."""
    view = Path(view)
    old = view.read_text()
    a, b = old.find(begin), old.find(end)
    if a >= 0 and b > a:
        text = old[:a] + block + old[b + len(end):]
    else:
        text = old.rstrip("\n") + "\n\n" + block + "\n"
    if text != old:
        view.write_text(text)
    return text != old


def preview(pictures: dict, path: Path, w: int = 16, h: int = 16, scale: int = 9, cols: int = 6,
            dot=(255, 142, 32), ground=(10, 5, 2)):
    """A sheet of the pictures as large round dots with a glow, each named, to look at (Pillow)."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    names = list(pictures)
    cw, ch = w * scale + 40, h * scale + 56
    img = Image.new("RGB", (cols * cw + 20, ((len(names) + cols - 1) // cols) * ch + 20), ground)
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=14)
    for k, name in enumerate(names):
        ox, oy = 20 + (k % cols) * cw, 20 + (k // cols) * ch
        r = rows(pictures[name], w, h, name)
        for y, line in enumerate(r):
            for x, c in enumerate(line):
                if c == "#":
                    cx, cy, rr = ox + x * scale + scale / 2, oy + y * scale + scale / 2, scale * 0.42
                    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=dot)
        d.rectangle([ox - 1, oy - 1, ox + w * scale, oy + h * scale], outline=(60, 30, 10))
        d.text((ox, oy + h * scale + 8), f"{name} ({characters(r)} ch)", font=font, fill=(230, 180, 120))
    glow = img.filter(ImageFilter.GaussianBlur(scale * 0.6))
    img = Image.blend(img, Image.eval(glow, lambda v: min(255, v * 2)), 0.25)
    img.save(path)


def load_pictures(path: Path) -> tuple[dict, dict]:
    """The dict PICTURES (or SPRITES) a Python file defines (its main block is not run), and the
    file's other names (NOTE, W, H)."""
    ns = runpy.run_path(str(path), run_name="pdl.dots.pictures")
    for key in ("PICTURES", "SPRITES"):
        if isinstance(ns.get(key), dict):
            return ns[key], ns
    raise SystemExit(f"{path}: no PICTURES (or SPRITES) dict")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pdl.dots", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for cmd, out in (("write", "the view file: the block between its markers is replaced"),
                     ("preview", "the PNG to write (needs Pillow)")):
        p = sub.add_parser(cmd)
        p.add_argument("pictures", type=Path, help="a Python file defining a dict PICTURES (or SPRITES): name -> rows")
        p.add_argument("out", type=Path, help=out)
        p.add_argument("--size", help="W x H dots of every picture (default: the file's W and H, else 16x16)")
        if cmd == "write":
            p.add_argument("--begin", default=BEGIN)
            p.add_argument("--end", default=END)
            p.add_argument("--note", help="a comment after the begin marker (default: the file's NOTE)")
        else:
            p.add_argument("--scale", type=int, default=9)
    a = ap.parse_args(argv)
    pics, ns = load_pictures(a.pictures)
    if a.size:
        w, h = (int(v) for v in a.size.lower().split("x"))
    else:
        w, h = ns.get("W", 16), ns.get("H", 16)
    if a.cmd == "write":
        note = a.note if a.note is not None else ns.get("NOTE", "")
        changed = write_view(a.out, facts(pics, w, h, a.begin, a.end, note), a.begin, a.end)
        total = sum(characters(rows(t, w, h, n)) for n, t in pics.items())
        print(f"{'wrote' if changed else 'unchanged:'} {len(pics)} pictures in {a.out} ({total} characters of {CELL} x {h})")
    else:
        preview(pics, a.out, w, h, a.scale)
        print("wrote", a.out)


if __name__ == "__main__":
    main()
