"""Figures: pictures as data, in the manner of Game & Watch (pdl/views/figure.view says what the
facts mean; pdl/web/static/view.js draws them on the page). This draws the same facts in Python:
for pictures, sheets and tests.

    from pdl.figure import load, render
    figs = load(Path("examples/games/vaults/figures.view"))
    rows = render(figs["barbarian"], 64)          # ["..##..", ...]: '#' lit
    lit = screen(figs["barbarian"], 256)          # a boolean array, [y][x]

    python -m pdl.figure preview FILE.view [NAME ...]   # a sheet to look at (pdl/figure_preview.py)

A part is laid down in order: fill (a gap cleared round it first), join (no gap), cut (taken
out), behind (only where the canvas is empty, a gap from what is there). Parts are sampled K x K
times a dot, a dot lit when enough of it is covered, so curves come out smooth.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

K = 4            # (drawn K times as large, then reduced)
LIT = 110        # (of 255: a reduced dot this bright is lit)


@dataclass
class Part:
    id: str
    order: float
    op: str                     # fill | join | cut | behind
    shape: tuple                # ("limb", x1, y1, x2, y2, r1, r2, bulge) | ("oval", x, y, rx, ry)
                                # | ("bend", x1, y1, cx, cy, x2, y2, r1, r2)
                                # | ("poly", pts, passes) | ("line", pts, w)
    fine: bool = False


@dataclass
class Figure:
    name: str
    grid: float = 64
    gap: float = 0.8
    parts: list = field(default_factory=list)


def figures(db: dict) -> dict:
    """name -> Figure, from the facts (pred -> set of tuples)."""
    rel = lambda p: db.get(p, set())
    figs = {n: Figure(n, g) for n, g in rel("fig_grid")}
    for n, g in rel("fig_gap"):
        figs.setdefault(n, Figure(n)).gap = g
    pts = {}
    for n, i, j, x, y in rel("fig_pt"):
        pts.setdefault((n, i), []).append((j, x, y))
    rnd = {(n, i): k for n, i, k in rel("fig_round")}
    lw = {(n, i): w for n, i, w in rel("fig_line")}
    limb = {(t[0], t[1]): t[2:] for t in rel("fig_limb")}
    oval = {(t[0], t[1]): t[2:] for t in rel("fig_oval")}
    bend = {(t[0], t[1]): t[2:] for t in rel("fig_bend")}
    fine = {(n, i) for n, i in rel("fig_fine")}
    for n, i, o, op in rel("fig_part"):
        k = (n, i)
        if k in limb:
            shape = ("limb",) + tuple(limb[k])
        elif k in oval:
            shape = ("oval",) + tuple(oval[k])
        elif k in bend:
            shape = ("bend",) + tuple(bend[k])
        elif k in pts:
            p = [(x, y) for _, x, y in sorted(pts[k])]
            shape = ("line", p, lw[k]) if k in lw else ("poly", p, rnd.get(k, 0))
        else:
            continue
        figs.setdefault(n, Figure(n)).parts.append(Part(i, o, op, shape, k in fine))
    for f in figs.values():
        f.parts.sort(key=lambda p: (p.order, p.id))
    return figs


_INCLUDE = re.compile(r"^[ \t]*:-[ \t]*include\([ \t]*'([^']+)'[ \t]*\)[ \t]*\.[ \t]*(%.*)?$", re.M)


def _inline_includes(text: str, base: Path, seen: set | None = None) -> str:
    """A view's `:- include('file').` lines replaced by the files' text (each file once), so its
    figures can be read whatever program it shows."""
    seen = set() if seen is None else seen

    def one(m):
        f = (base / m.group(1)).resolve()
        if not f.suffix:
            f = f.with_suffix(".lp")
        if f in seen or not f.is_file():
            return ""
        seen.add(f)
        return _inline_includes(f.read_text(), f.parent, seen)
    return _INCLUDE.sub(one, text)


def load(path: Path) -> dict:
    """The figures a view file holds (its libraries and rules evaluated)."""
    from .reference import evaluate
    from .view import compile_view, use_views
    text = _inline_includes(use_views(Path(path).read_text(), str(Path(path).parent)), Path(path).parent)
    try:
        return figures(evaluate(text))
    except Exception:   # (a page's own syntax - its state, add/del rules: compiled as the page is, no events given)
        return figures(evaluate(compile_view(text)[0]))


def rounded(pts, passes):
    """A closed outline through pts, its corners cut (Chaikin), passes times."""
    for _ in range(passes):
        q = []
        for i in range(len(pts)):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % len(pts)]
            q += [(0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1), (0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1)]
        pts = q
    return pts


def _bbox(shape):
    """A shape's extent, in units: x0, y0, x1, y1."""
    kind = shape[0]
    if kind == "limb":
        _, x1, y1, x2, y2, ra, rb, bu = shape
        r = max(ra, rb) + abs(bu)
        return min(x1, x2) - r, min(y1, y2) - r, max(x1, x2) + r, max(y1, y2) + r
    if kind == "oval":
        _, x, y, rx, ry = shape
        return x - rx, y - ry, x + rx, y + ry
    if kind == "bend":
        _, x1, y1, cx, cy, x2, y2, ra, rb = shape
        r = max(ra, rb)
        return min(x1, cx, x2) - r, min(y1, cy, y2) - r, max(x1, cx, x2) + r, max(y1, cy, y2) + r
    xs, ys = [p[0] for p in shape[1]], [p[1] for p in shape[1]]
    w = shape[2] / 2 if kind == "line" else 0
    return min(xs) - w, min(ys) - w, max(xs) + w, max(ys) + w


def _seg_dist2(X, Y, a, b):
    """Squared distance of the points X, Y to the segment a-b."""
    import numpy as np
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = np.zeros_like(X) if L == 0 else np.clip(((X - a[0]) * dx + (Y - a[1]) * dy) / L, 0, 1)
    return (X - a[0] - t * dx) ** 2 + (Y - a[1] - t * dy) ** 2


def _inside(shape, X, Y):
    """Which of the points X, Y (units) the shape covers."""
    import numpy as np
    kind = shape[0]
    if kind == "limb":   # (discs along it, their radius tapering and swelling: the kit's capsule)
        _, x1, y1, x2, y2, ra, rb, bu = shape
        m = np.zeros(X.shape, bool)
        n = max(24, math.ceil(math.hypot(x2 - x1, y2 - y1) / max(0.1, 0.6 * min(ra, rb))))   # (discs close enough to make one stroke)
        for i in range(n + 1):
            t = i / n
            r = ra + (rb - ra) * t + bu * math.sin(math.pi * t)
            m |= (X - (x1 + (x2 - x1) * t)) ** 2 + (Y - (y1 + (y2 - y1) * t)) ** 2 <= r * r
        return m
    if kind == "oval":
        _, x, y, rx, ry = shape
        return ((X - x) / rx) ** 2 + ((Y - y) / ry) ** 2 <= 1
    if kind == "bend":   # (discs along the curve, their radius tapering)
        _, x1, y1, cx, cy, x2, y2, ra, rb = shape
        m = np.zeros(X.shape, bool)
        n = max(32, math.ceil((math.hypot(cx - x1, cy - y1) + math.hypot(x2 - cx, y2 - cy)) / max(0.1, 0.6 * min(ra, rb))))
        for i in range(n + 1):
            t = i / n
            px = (1 - t) ** 2 * x1 + 2 * (1 - t) * t * cx + t * t * x2
            py = (1 - t) ** 2 * y1 + 2 * (1 - t) * t * cy + t * t * y2
            r = ra + (rb - ra) * t
            m |= (X - px) ** 2 + (Y - py) ** 2 <= r * r
        return m
    if kind == "line":   # (round ends, round joints)
        pts, r = shape[1], shape[2] / 2
        m = np.zeros(X.shape, bool)
        for a, b in zip(pts, pts[1:] or pts):
            m |= _seg_dist2(X, Y, a, b) <= r * r
        return m
    pts = rounded(shape[1], shape[2])   # (a polygon: even-odd crossings)
    m = np.zeros(X.shape, bool)
    for (xa, ya), (xb, yb) in zip(pts, pts[1:] + pts[:1]):
        if ya == yb:
            continue
        c = (Y >= min(ya, yb)) & (Y < max(ya, yb))
        m ^= c & (X < xa + (Y - ya) * (xb - xa) / (yb - ya))
    return m


def _mask(shape, n, u):
    """The shape on an n x n screen, u dots a unit: K x K samples a dot, lit if LIT/255 covered."""
    import numpy as np
    if shape[0] == "line":   # (never under half a unit wide - else it is lost)
        shape = ("line", shape[1], max(0.5, shape[2]))
    x0, y0, x1, y1 = _bbox(shape)
    i0, j0 = max(0, int(math.floor(x0 * u)) - 1), max(0, int(math.floor(y0 * u)) - 1)
    i1, j1 = min(n, int(math.ceil(x1 * u)) + 1), min(n, int(math.ceil(y1 * u)) + 1)
    out = np.zeros((n, n), bool)
    if i1 <= i0 or j1 <= j0:
        return out
    sub = (np.arange(K) + 0.5) / K
    xs = (np.repeat(np.arange(i0, i1), K) + np.tile(sub, i1 - i0)) / u
    ys = (np.repeat(np.arange(j0, j1), K) + np.tile(sub, j1 - j0)) / u
    X, Y = np.meshgrid(xs, ys)
    cov = _inside(shape, X, Y).reshape(j1 - j0, K, i1 - i0, K).mean(axis=(1, 3))
    out[j0:j1, i0:i1] = cov >= LIT / 255
    return out


def _grow(m, r):
    """m grown by r dots all round (a round brush)."""
    import numpy as np
    out = m.copy()
    n = m.shape[0]
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy > r * r + r:   # (a round brush, a little full: one dot is a cross and its corners)
                continue
            sh = np.zeros_like(m)
            sh[max(0, dy):n + min(0, dy), max(0, dx):n + min(0, dx)] = m[max(0, -dy):n - max(0, dy), max(0, -dx):n - max(0, dx)]
            out |= sh
    return out


def screen(fig: Figure, n: int):
    """The figure on an n x n screen: a boolean array, [y][x] lit."""
    import numpy as np
    u = n / fig.grid
    gap = max(1, round(fig.gap * u))
    fine = u >= 1.4
    img = np.zeros((n, n), bool)
    for p in fig.parts:
        if p.fine and not fine:
            continue
        m = _mask(p.shape, n, u)
        if p.op == "fill":
            img = (img & ~_grow(m, gap)) | m
        elif p.op == "join":
            img |= m
        elif p.op == "cut":
            img &= ~m
        elif p.op == "behind":
            img |= m & ~_grow(img, gap)
    return img


def render(fig: Figure, n: int) -> list:
    """The figure on an n x n screen: rows of '#' (lit) and '.'."""
    return ["".join("#" if v else "." for v in row) for row in screen(fig, n)]


if __name__ == "__main__":   # python -m pdl.figure FILE.view NAME SIZE: the figure's rows, printed;
    import sys               # python -m pdl.figure preview FILE.view [NAME ...]: a sheet (pdl/figure_preview.py)
    if sys.argv[1:2] == ["preview"]:
        from pdl.figure_preview import main
        main(sys.argv[2:])
    else:
        f, name, size = sys.argv[1:4]
        print("\n".join(render(load(Path(f))[name], int(size))))
