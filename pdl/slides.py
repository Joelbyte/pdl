"""Microfiche plates: the colour pictures PLATO IV's terminal projected from a card of microfiche
onto the back of its plasma panel, made from ink drawings (black ink on white, any size).

A drawing is read as ink coverage and cropped to the figure (`ink_of`, `crop_box`, `drawing`), set
on a cream page as a plate in an old book - one common frame, a title over it, a caption under it,
the fiche's frame code in the corner (`page`) - and then projected (`project`): a little out of
focus, grainy, dusty, darker toward its edges, seen through a rounded aperture, with the panel's
dot mesh faint across it. `item_card` makes a small square plate of a thing; `question` is the
placeholder drawing (a large engraved question mark). The rest are tools for taking a drawing
apart (`poly_mask`, `band_mask`, `white`, `reflect_fill`, `brush`, `silhouette`): a part cut out,
what it hid filled in, so a page can light the part over the figure without it.

    from pdl import slides
    plate = slides.page(slides.drawing("portraits/rat.png"), "PLATE IV.  THE GIANT RAT",
                        "Of the cellars: quick teeth, and never alone.", "FICHE 12   C1")
    slides.project(plate, seed=3).save("slide_rat.png")

    python -m pdl.slides DRAWING.png OUT.png --title T --caption C --code "FICHE 1   A1" [--font F.ttf]

Needs Pillow (pip install pdl[art]). The text is set in a serif face: `font=` a .ttf file, else the
first of SERIFS found on this machine (Georgia on macOS and Windows, DejaVu or Liberation Serif on
Linux), else Pillow's own font. The grain is Pillow's noise, which follows the C library's rand():
the same plates made in the same order in one process come out alike, pixel for pixel.
"""
from __future__ import annotations

import argparse
import math
import random
from functools import lru_cache
from pathlib import Path

PAPER = (226, 214, 186)
INK = (26, 18, 14)
SIZE = (480, 672)    # (a plate, in pixels: drawn at twice this, then reduced)
SERIFS = (
    "/System/Library/Fonts/Supplemental/Georgia.ttf",          # (macOS)
    "/Library/Fonts/Georgia.ttf",
    "C:/Windows/Fonts/georgia.ttf",                            # (Windows)
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",        # (Linux: Debian, Ubuntu)
    "/usr/share/fonts/dejavu/DejaVuSerif.ttf",                 # (Fedora, Arch)
    "/usr/share/fonts/TTF/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    "/usr/share/fonts/liberation-serif/LiberationSerif-Regular.ttf",
    "/System/Library/Fonts/Times.ttc",
    "C:/Windows/Fonts/times.ttf",
)


def serif(font=None):
    """The font file to set text in: font if it exists, else the first of SERIFS found, else None
    (Pillow's own font)."""
    for f in ((font,) if font else ()) + SERIFS:
        if Path(f).is_file():
            return str(f)
    return None


@lru_cache(maxsize=None)
def _font(font, size):
    from PIL import ImageFont
    f = serif(font)
    return ImageFont.truetype(f, size) if f else ImageFont.load_default(size=size)


# ---------------------------------------------------------------- a drawing as ink
def ink_of(grey):
    """A drawing (L: white paper, black ink) as ink coverage: 255 where black."""
    from PIL import ImageOps
    return ImageOps.invert(grey).point(lambda v: max(0, min(255, int((v - 22) * 255 / 200))))


def crop_box(ink):
    """The figure's bounding box, with a small margin."""
    x0, y0, x1, y1 = ink.point(lambda v: 255 if v > 40 else 0).getbbox()
    m = int(0.02 * max(x1 - x0, y1 - y0))
    return max(0, x0 - m), max(0, y0 - m), min(ink.width, x1 + m), min(ink.height, y1 + m)


def drawing(path):
    """The drawing in the file as ink coverage, cropped to the figure."""
    from PIL import Image
    ink = ink_of(Image.open(path).convert("L"))
    return ink.crop(crop_box(ink))


def question(font=None):
    """The placeholder: a large engraved question mark, hatched in its shadow (as ink)."""
    from PIL import Image, ImageChops, ImageDraw
    w, h = 600, 800
    solid = Image.new("L", (w, h), 0)
    ImageDraw.Draw(solid).text((w // 2, h // 2), "?", font=_font(font, 700), fill=255, anchor="mm")
    shadow = ImageChops.subtract(ImageChops.offset(solid, 22, 18), solid)
    hatch = Image.new("L", (w, h), 0)
    hd = ImageDraw.Draw(hatch)
    for x in range(-h, w, 12):
        hd.line([(x, h), (x + h, 0)], fill=255, width=4)
    ink = ImageChops.lighter(solid, ImageChops.multiply(shadow, hatch))
    return ink.crop(ink.point(lambda v: 255 if v > 40 else 0).getbbox())


# ---------------------------------------------------------------- taking a drawing apart
def poly_mask(size, polys, grow=7):
    """A mask of the polygons, grown by grow pixels (a max filter's width; 0: not grown)."""
    from PIL import Image, ImageDraw, ImageFilter
    m = Image.new("L", size, 0)
    for p in polys:
        ImageDraw.Draw(m).polygon(p, fill=255)
    return m.filter(ImageFilter.MaxFilter(grow)) if grow else m


def band_mask(size, pts, w):
    """A mask of a band of half-width w along a polyline, its joints and ends round."""
    from PIL import Image, ImageDraw
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    d.line(pts, fill=255, width=int(2 * w), joint="curve")
    for x, y in pts:
        d.ellipse([x - w, y - w, x + w, y + w], fill=255)
    return m


def white(img, mask):
    """The drawing (L) with the mask's place made paper-white."""
    from PIL import Image
    return Image.composite(Image.new("L", img.size, 255), img, mask)


def reflect_fill(img, pts, w, margin=3, keep=None):
    """Fill a band of half-width w along a polyline (in place) with what lies just beside it,
    reflected across the band's edges; keep: a mask of what stays (a fist in front). The band."""
    src, px = img.copy(), img.load()
    sp, mask = src.load(), band_mask(img.size, pts, w)
    mp, kp = mask.load(), keep.load() if keep else None
    x0, y0, x1, y1 = mask.getbbox()
    segs = list(zip(pts, pts[1:]))
    for y in range(y0, y1):
        for x in range(x0, x1):
            if not mp[x, y] or (kp and kp[x, y]):
                continue
            best = None
            for (ax, ay), (bx, by) in segs:   # (the nearest segment, the foot on it)
                dx, dy = bx - ax, by - ay
                u = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
                fx, fy = ax + u * dx, ay + u * dy
                dd = (x - fx) ** 2 + (y - fy) ** 2
                if best is None or dd < best[0]:
                    best = (dd, fx, fy, dx, dy)
            _, fx, fy, dx, dy = best
            L = math.hypot(dx, dy)
            nx, ny = -dy / L, dx / L
            t = (x - fx) * nx + (y - fy) * ny
            r = (1 if t >= 0 else -1) * (2 * w + margin - abs(t))
            sx, sy = int(round(fx + nx * r)), int(round(fy + ny * r))
            if 0 <= sx < img.width and 0 <= sy < img.height:
                px[x, y] = sp[sx, sy]
    return mask


def brush(d, pts, w, ends=(0.2, 0.2)):
    """An inked stroke through the points (a Catmull-Rom curve) on an ImageDraw: w wide at its
    middle, tapering to ends[0] w and ends[1] w."""
    P, c = [pts[0]] + list(pts) + [pts[-1]], []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1:i + 3]
        for n in range(12):
            t = n / 12
            c.append(tuple(0.5 * (2 * p1[j] + (p2[j] - p0[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t
                                  + (3 * p1[j] - p0[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in (0, 1)))
    c.append(pts[-1])
    left, right = [], []
    for i, (x, y) in enumerate(c):
        a, b = c[max(i - 1, 0)], c[min(i + 1, len(c) - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1
        t = i / (len(c) - 1)
        e = ends[0] * (1 - t) + ends[1] * t
        h = w * (e + (1 - e) * math.sin(math.pi * t) ** 0.7) / 2
        left.append((x - dy / L * h, y + dx / L * h))
        right.append((x + dy / L * h, y - dx / L * h))
    d.polygon(left + right[::-1], fill=0)


def silhouette(grey, mask):
    """The part itself within its mask: the mask less the air in it - light pixels joined to the
    light outside (enclosed light - a blade's face, a shield's - is the part's)."""
    from PIL import ImageChops, ImageDraw, ImageFilter
    light = grey.point(lambda v: 255 if v > 200 else 0)
    light = ImageChops.darker(light, ImageChops.invert(grey.point(lambda v: 255 if v <= 200 else 0).filter(ImageFilter.MaxFilter(3))))
    work = ImageChops.lighter(light, ImageChops.invert(mask))   # (outside the mask: all air)
    work = work.point(lambda v: 255 if v > 128 else 0)
    ImageDraw.floodfill(work, (0, 0), 128)
    air = work.point(lambda v: 255 if v == 128 else 0)
    return ImageChops.subtract(mask, air).filter(ImageFilter.MaxFilter(5))


# ---------------------------------------------------------------- the plate, and its projection
def page(ink, title, caption, code, paper=PAPER, fill=1.0, mask=None, size=SIZE, font=None, ink_rgb=INK):
    """The drawing on a cream page: scaled into the frame's box (the same box for every plate),
    centred, under a title, over a caption. A mask of the drawing's size: placed alike, returned too."""
    from PIL import Image, ImageDraw
    W0, H0 = size
    sheet = Image.new("RGB", (W0 * 2, H0 * 2), paper)
    d = ImageDraw.Draw(sheet)
    bx0, by0, bx1, by1 = 56, 96, W0 * 2 - 56, H0 * 2 - 104
    k = fill * min((bx1 - bx0) / ink.width, (by1 - by0) / ink.height)
    fig = ink.resize((round(ink.width * k), round(ink.height * k)), Image.LANCZOS)
    left, top = (bx0 + bx1 - fig.width) // 2, (by0 + by1 - fig.height) // 2
    sheet.paste(ink_rgb, (left, top), fig)
    if mask is not None:
        placed = Image.new("L", sheet.size, 0)
        placed.paste(mask.resize(fig.size, Image.LANCZOS), (left, top))
    d.rectangle([12, 12, W0 * 2 - 13, H0 * 2 - 13], outline=ink_rgb, width=4)
    d.rectangle([24, 24, W0 * 2 - 25, H0 * 2 - 25], outline=ink_rgb, width=1)
    d.text((W0, 56), title, font=_font(font, 34), fill=ink_rgb, anchor="mm")
    d.text((W0, H0 * 2 - 56), caption, font=_font(font, 26), fill=ink_rgb, anchor="mm")
    d.text((W0 * 2 - 40, H0 * 2 - 32), code, font=_font(font, 18), fill=(90, 74, 58), anchor="rm")
    if mask is not None:
        return sheet.resize(size, Image.LANCZOS), placed.resize(size, Image.LANCZOS)
    return sheet.resize(size, Image.LANCZOS)


def project(img, seed=1, panel_dots=170, dust=18):
    """A frame of colour microfiche, about a tenth of an inch square, thrown some eighty times larger
    onto a rear screen behind the transparent plasma panel (PLATO IV): the film's grain and limits of
    resolution magnified with it, soft focus, the dyes faded toward the warm lamp, the blacks lifted
    by the screen's glow and the room's light, a hot spot in the middle falling off to the corners,
    the colours a little out of register; in front, the panel's electrodes, a fine dark mesh at the
    dot pitch (panel_dots across the picture), with the neon's faint orange in the darks."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    w, h = img.size
    rnd = random.Random(seed)
    # (what the film could hold: about 280 lines across the frame, then thrown large)
    lo = img.resize((int(w * 0.66), int(h * 0.66)), Image.BILINEAR).filter(ImageFilter.GaussianBlur(0.4))
    out = lo.resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.8))
    # (out of register: the red and the blue layers a little apart)
    r, g, b = out.split()
    r = ImageChops.offset(r, 1, 0); b = ImageChops.offset(b, -1, 1)
    out = Image.merge("RGB", (r, g, b))
    # (the grain, enlarged with everything: clumps two or three dots across, a little coloured)
    gw, gh = w // 3, h // 3
    grain = Image.merge("RGB", [Image.effect_noise((gw, gh), 40).resize((w, h), Image.BICUBIC) for _ in range(3)])
    grain = Image.blend(Image.merge("RGB", [grain.split()[0]] * 3), grain, 0.25)
    out = Image.blend(out, ImageChops.overlay(out, grain), 0.45)
    # (faded dyes, a warm lamp: cyan gone first; the blacks lifted, the whites never paper-white)
    r, g, b = out.split()
    r = r.point(lambda v: int(34 + v * 0.80)); g = g.point(lambda v: int(26 + v * 0.70)); b = b.point(lambda v: int(22 + v * 0.55))
    out = Image.merge("RGB", (r, g, b))
    # (the lamp's hot spot, the corners dark)
    vig = Image.radial_gradient("L").resize((w, h))
    vig = Image.eval(vig, lambda v: int(max(120, min(255, 310 - v * 0.8))))
    out = ImageChops.multiply(out, Image.merge("RGB", (vig, vig, vig)))
    # (dust on the fiche, enlarged: soft dark specks and a hair)
    d = ImageDraw.Draw(out)
    for _ in range(dust):
        x, y = rnd.randrange(w), rnd.randrange(h)
        rr = rnd.choice((1.2, 1.8, 2.6))
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(30, 22, 16))
    x, y = rnd.randrange(w), rnd.randrange(h)
    d.line([(x, y), (x + rnd.randint(-40, 40), y + rnd.randint(20, 60)), (x + rnd.randint(-60, 60), y + rnd.randint(60, 110))],
           fill=(36, 26, 20), width=1)
    out = out.filter(ImageFilter.GaussianBlur(0.4))
    # (the panel in front: its electrode mesh at the dot pitch, and the neon's faint orange in the darks)
    pitch = w / panel_dots
    grid = Image.new("L", (w, h), 255)
    gd = ImageDraw.Draw(grid)
    k = 0.0
    while k < w:
        gd.line([(int(k), 0), (int(k), h)], fill=212)
        k += pitch
    k = 0.0
    while k < h:
        gd.line([(0, int(k)), (w, int(k))], fill=212)
        k += pitch
    out = ImageChops.multiply(out, Image.merge("RGB", (grid, grid, grid)))
    glow = Image.new("RGB", (w, h), (40, 16, 2))
    out = ImageChops.add(out, ImageChops.multiply(glow, Image.eval(out, lambda v: 255 - v)), scale=1.6)
    # (the frame: the aperture's soft edge, black beyond)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([3, 3, w - 4, h - 4], radius=int(min(w, h) * 0.035), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(3))
    return Image.composite(out, Image.new("RGB", (w, h), (6, 3, 1)), mask)


def item_card(path, side=240, paper=PAPER, ink_rgb=INK, seed=None):
    """A thing's picture as a little square plate: the drawing on the cream page, centred, a
    thin rule round it, projected as the plates are (the panel's mesh as fine as theirs)."""
    from PIL import Image, ImageDraw
    path = Path(path)
    ink = drawing(path)
    big = side * 2
    card = Image.new("RGB", (big, big), paper)
    k = 0.8 * big / max(ink.width, ink.height)
    fig = ink.resize((max(1, round(ink.width * k)), max(1, round(ink.height * k))), Image.LANCZOS)
    card.paste(ink_rgb, ((big - fig.width) // 2, (big - fig.height) // 2), fig)
    ImageDraw.Draw(card).rectangle([10, 10, big - 11, big - 11], outline=ink_rgb, width=3)
    return project(card.resize((side, side), Image.LANCZOS), seed=len(path.stem) if seed is None else seed,
                   panel_dots=40, dust=3)


def write_block(view: Path, facts: list, begin="% @slides begin", end="% @slides end", note=""):
    """The plates' facts into a view file, between its marker lines (whole lines; at its end if
    there are none). note: a comment line after the begin marker."""
    view = Path(view)
    text = view.read_text()
    a, b = begin + "\n", end + "\n"
    body = a + (note + "\n" if note else "") + "\n".join(facts) + "\n" + b
    if a in text:
        i, j = text.index(a), text.index(b) + len(b)
        text = text[:i] + body + text[j:]
    else:
        text = text.rstrip("\n") + "\n\n" + body
    view.write_text(text)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pdl.slides", description="An ink drawing made a projected microfiche plate.")
    ap.add_argument("drawing", type=Path, help="black ink on white, any size")
    ap.add_argument("out", type=Path, help="the plate's PNG")
    ap.add_argument("--title", default="")
    ap.add_argument("--caption", default="")
    ap.add_argument("--code", default="", help="the fiche's frame code, in the corner")
    ap.add_argument("--font", help="a .ttf for the text (default: the first serif face found)")
    ap.add_argument("--seed", type=int, default=1, help="the dust's places")
    ap.add_argument("--size", default=f"{SIZE[0]}x{SIZE[1]}", help="W x H pixels")
    ap.add_argument("--page", type=Path, help="also save the page before projection here")
    a = ap.parse_args(argv)
    size = tuple(int(v) for v in a.size.lower().split("x"))
    img = page(drawing(a.drawing), a.title, a.caption, a.code, size=size, font=a.font)
    if a.page:
        img.save(a.page)
    project(img, seed=a.seed).save(a.out)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
