"""Sketches: drawings as data for views (pdl/views/sketch.view draws them).

A sketch is strokes on its own grid (y down): polylines of a kind (out, det, acc, fill, glow -
or a view's own), some closed; dots (a stipple); anchors (where a body holds things: a hand,
the belt) and a grip (the point of an item that goes there). Draw them in Python with the
helpers here, then write their facts into a view:

    from pdl.sketch import Sketch, arc, write_section
    s = Sketch("potion"); s.s("out", arc(3, 5, 2.8, 2.8, 0, 360), closed=True); s.grip = (3, 0)
    write_section(Path("game.view"), [s])      # between "% @sketch begin" and "% @sketch end"

The view then says :- use_view(sketch). and places them: draw(R, Id, potion, X, Y, 1, lit),
or doll(R, Id, Body, X, Y, 1, lit) with wear(Id, Slot, Item) for a paper doll.
"""
from __future__ import annotations

import math
from pathlib import Path

BEGIN, END = "% @sketch begin", "% @sketch end"


class Sketch:
    def __init__(self, name: str):
        self.name, self.strokes, self.dots, self.anchors, self.grip = name, [], [], {}, None

    def s(self, kind, pts, closed=False):
        """A stroke: a polyline of points (closed: a polygon)."""
        self.strokes.append((kind, [(round(x, 1), round(y, 1)) for x, y in pts], closed))

    def mirrored(self, kind, pts, closed=False, axis=50):
        """A stroke and its mirror image (about x = axis)."""
        self.s(kind, pts, closed)
        self.s(kind, [(2 * axis - x, y) for x, y in pts], closed)

    def dot(self, x, y):
        self.dots.append((round(x, 1), round(y, 1)))

    def stipple(self, poly, step=3.0, offset=False):
        """Dots on a grid inside a polygon (offset: every other row by half a step)."""
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        y, row = min(ys) + step / 2, 0
        while y < max(ys):
            x = min(xs) + step / 2 + (step / 2 if offset and row % 2 else 0)
            while x < max(xs):
                if inside(poly, x, y):
                    self.dot(x, y)
                x += step
            y += step
            row += 1

    def star(self, x, y, r, kind="acc"):
        """A four-pointed sparkle."""
        self.s(kind, [(x - r, y), (x + r, y)])
        self.s(kind, [(x, y - r), (x, y + r)])

    def anchor(self, slot, x, y):
        """Where this body holds an item of that slot."""
        self.anchors[slot] = (x, y)

    def facts(self) -> list[str]:
        n, rows = self.name, []
        for i, (kind, pts, closed) in enumerate(self.strokes):
            rows.append(f"sketch_stroke({n}, {i}, {kind}).")
            if closed:
                rows.append(f"sketch_closed({n}, {i}).")
            rows.extend(f"sketch_pt({n}, {i}, {j}, {x}, {y})." for j, (x, y) in enumerate(pts))
        rows.extend(f"sketch_dot({n}, {j}, {x}, {y})." for j, (x, y) in enumerate(self.dots))
        rows.extend(f"sketch_anchor({n}, {_term(k)}, {x}, {y})." for k, (x, y) in self.anchors.items())
        if self.grip is not None:
            rows.append(f"sketch_grip({n}, {self.grip[0]}, {self.grip[1]}).")
        pts = [p for _, ps, _ in self.strokes for p in ps] + self.dots
        if pts:   # (its extent: an icon of it scaled to fit a cell)
            xs, ys = [x for x, _ in pts], [y for _, y in pts]
            rows.append(f"sketch_bounds({n}, {min(xs)}, {min(ys)}, {max(xs)}, {max(ys)}).")
        return rows


def _term(k):
    return k if isinstance(k, str) else f"{k[0]}({', '.join(map(str, k[1:]))})"


def inside(poly, x, y) -> bool:
    c, n = False, len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def arc(cx, cy, rx, ry, a0, a1, n=14):
    """Points on an ellipse from angle a0 to a1 (degrees; 0 east, 90 south: y down)."""
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def tube(pts, widths, steps=4):
    """The outline of a limb (a closed polygon) along joints pts, widths[i] its half-width at
    pts[i] (a bulge: a joint between with a larger width), each segment cut in steps."""
    P, W = [], []
    for i in range(len(pts) - 1):
        for k in range(steps):
            t = k / steps
            P.append((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t))
            W.append(widths[i] + (widths[i + 1] - widths[i]) * (0.5 - 0.5 * math.cos(math.pi * t)))
    P.append(pts[-1])
    W.append(widths[-1])
    left, right = [], []
    for i, (x, y) in enumerate(P):
        a, b = P[max(0, i - 1)], P[min(len(P) - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1
        nx, ny = -dy / n, dx / n
        left.append((x + nx * W[i], y + ny * W[i]))
        right.append((x - nx * W[i], y - ny * W[i]))
    return left + right[::-1]


def hatch(poly, step=2.0, angle=45):
    """Parallel lines across a polygon (a woodcut's shading): [[(x, y), (x, y)], ...]."""
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)            # (along the lines)
    nx, ny = -uy, ux                              # (across them)
    ds = [x * nx + y * ny for x, y in poly]
    out, d = [], min(ds) + step / 2
    while d < max(ds):
        hits = []
        for i in range(len(poly)):
            (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % len(poly)]
            d1, d2 = x1 * nx + y1 * ny, x2 * nx + y2 * ny
            if (d1 - d) * (d2 - d) < 0:
                t = (d - d1) / (d2 - d1)
                hits.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t))
        hits.sort(key=lambda p: p[0] * ux + p[1] * uy)
        out.extend([hits[i], hits[i + 1]] for i in range(0, len(hits) - 1, 2))
        d += step
    return out


def simplify(poly, every=3):
    """Every so many points of a polygon (a faceted, low-poly look)."""
    return poly[::every] if len(poly) > 2 * every else poly


def section(sketches, note="") -> str:
    """The sketches' facts, several to a line, between the markers."""
    out = [BEGIN + (f" ({note})" if note else "")]
    for sk in sketches:
        line = ""
        for r in sk.facts():
            if len(line) + len(r) + 1 > 100:
                out.append(line.rstrip())
                line = ""
            line += r + " "
        if line:
            out.append(line.rstrip())
    out.append(END)
    return "\n".join(out)


def write_section(view: Path, sketches, note="") -> str:
    """Write the sketches into the view, replacing its sketch section (or appending one)."""
    text, art = view.read_text(), section(sketches, note)
    if BEGIN in text:
        a, b = text.index(BEGIN), text.index(END) + len(END)
        text = text[:a] + art + text[b:]
    else:
        text = text.rstrip("\n") + "\n\n" + art + "\n"
    view.write_text(text)
    return art
