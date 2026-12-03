"""A style study for Ember Vaults' characters: one figure - a barbarian after the "Plate XXXIII"
reference (a great sword raised in both hands, fur trim, bracers, an emblem belt, a torn skirt,
fur leg wraps, a rock underfoot) - drawn once as shaded shapes, then rendered four ways, from
most like the PLATO IV terminal to least:

  A  PLATO character mosaic: 1-bit orange on black at the panel's own scale (512x512), built from
     8x16 character cells only - how PLATO games drew pictures they could move (a cell is one
     character on the wire; 180 a second)
  B  plasma bitmap: 1-bit orange dots, twice the size, ordered dithering (the panel could show it;
     plotting it dot by dot over the 1260-baud line would take many seconds)
  C  classic Macintosh: 1-bit black on white at 72 dpi, MacPaint-style fill patterns per material
  D  least PLATO: a small sword-and-sorcery palette, ordered dithering

    python3 examples/games/vaults/style_study.py     (Pillow; writes examples/games/vaults/style_study.png)
"""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent / "style_study.png"
W, H, S = 200, 400, 4          # (the figure's canvas, and the drawing's oversampling)

# ---------------------------------------------------------------- materials
# name: (luminance 0..1, colour for D, fill pattern for C)
MAT = {
    "stone": (0.50, (120, 112, 104), "stone"), "skin": (0.66, (206, 142, 96), "dither"),
    "hair": (0.22, (78, 46, 28), "hair"), "fur": (0.90, (236, 226, 204), "fur"),
    "band": (0.30, (58, 78, 98), "dither"), "skirt": (0.40, (156, 52, 36), "rag"),
    "leather": (0.28, (98, 62, 38), "dither"), "metal": (0.72, (150, 160, 172), "metal"),
    "gold": (0.80, (210, 166, 60), "dither"), "blade": (0.86, (196, 202, 212), "metal"),
    "line": (0.05, (36, 22, 16), "solid"),
}


def P(pts):
    return [(x * S, y * S) for x, y in pts]


def figure():
    """The figure as (material, kind, points) in drawing order, back to front: about eight heads tall,
    broad shoulders, the great sword held across the body, blade up to her right (our left)."""
    parts = []
    add = lambda m, kind, pts: parts.append((m, kind, pts))
    # the rock
    add("stone", "poly", [(30, 356), (54, 338), (96, 346), (126, 336), (168, 342), (188, 364), (184, 394), (24, 394), (18, 374)])
    add("line", "line", [(60, 352), (74, 372)]); add("line", "line", [(120, 350), (112, 376)]); add("line", "line", [(150, 358), (166, 380)])
    # the ponytail, behind
    add("hair", "poly", [(116, 36), (130, 40), (144, 70), (152, 108), (146, 146), (140, 112), (132, 76), (120, 52)])
    # legs: thighs, knees, calves; a wide stance
    add("skin", "poly", [(88, 184), (114, 186), (108, 222), (100, 256), (82, 262), (80, 226)])            # (her right thigh)
    add("skin", "poly", [(80, 262), (100, 258), (98, 290), (90, 334), (74, 334), (72, 296)])             # (calf)
    add("skin", "poly", [(116, 186), (140, 182), (148, 222), (150, 256), (130, 262), (122, 224)])        # (her left thigh)
    add("skin", "poly", [(130, 260), (150, 254), (158, 292), (160, 334), (146, 334), (136, 296)])        # (calf)
    # leather wraps and fur cuffs on the calves, sandals
    add("leather", "poly", [(74, 288), (98, 288), (94, 336), (72, 336)])
    add("leather", "poly", [(136, 288), (158, 288), (162, 336), (142, 336)])
    for y in (296, 306, 316, 326):
        add("line", "line", [(74, y), (96, y + 6)]); add("line", "line", [(138, y + 6), (160, y)])
    add("fur", "poly", [(68, 292), (70, 276), (75, 286), (79, 272), (84, 286), (89, 272), (94, 286), (99, 276), (102, 294), (84, 298)])
    add("fur", "poly", [(132, 292), (134, 274), (139, 286), (144, 270), (149, 284), (154, 272), (159, 286), (164, 278), (166, 294), (148, 298)])
    add("leather", "poly", [(64, 334), (96, 334), (98, 346), (60, 348)])
    add("leather", "poly", [(140, 334), (168, 334), (174, 348), (138, 346)])
    # the torn skirt: a dark underlayer, the red cloth over it
    add("band", "poly", [(90, 180), (136, 178), (146, 226), (138, 244), (130, 232), (122, 248), (112, 234), (104, 250), (96, 232), (86, 240), (82, 214)])
    add("skirt", "poly", [(92, 180), (134, 178), (142, 210), (136, 230), (128, 220), (120, 238), (112, 222), (104, 240), (98, 222), (90, 232), (86, 206)])
    # the torso: chest, waist, hips; the belly's lines
    add("skin", "poly", [(78, 98), (140, 96), (146, 120), (136, 146), (132, 170), (136, 184), (86, 186), (90, 168), (86, 146), (74, 120)])
    for a, b in [((110, 136), (110, 166)), ((100, 146), (106, 148)), ((114, 148), (120, 146)), ((101, 158), (106, 159)), ((114, 159), (119, 158))]:
        add("line", "line", [a, b])
    # chest band
    add("band", "poly", [(82, 110), (138, 108), (136, 124), (122, 130), (110, 126), (98, 130), (84, 124)])
    # belt and its lion emblem
    add("leather", "poly", [(86, 172), (136, 170), (138, 184), (86, 186)])
    add("gold", "ellipse", [(102, 170), (118, 188)])
    add("line", "line", [(107, 177), (108, 177)]); add("line", "line", [(112, 177), (113, 177)]); add("line", "line", [(108, 182), (112, 182)])
    # her left arm (ours: right): shoulder, upper arm out to the elbow, forearm across to the grip
    add("skin", "ellipse", [(130, 90), (156, 118)])
    add("skin", "poly", [(140, 108), (156, 112), (160, 138), (152, 150), (140, 146), (138, 126)])
    add("skin", "poly", [(140, 140), (156, 146), (136, 164), (112, 166), (110, 154), (130, 150)])
    add("metal", "poly", [(128, 148), (142, 144), (146, 158), (130, 162)])
    # the great sword: a broad blade up to the left, a wide guard, the grip in her fists, a pommel
    add("blade", "poly", [(90, 142), (104, 140), (60, 18), (50, 8), (46, 22)])
    add("line", "line", [(80, 112), (56, 30)])                                            # (the fuller)
    add("gold", "poly", [(78, 134), (116, 146), (114, 154), (76, 142)])                   # (the guard)
    add("leather", "poly", [(94, 148), (104, 150), (102, 180), (92, 178)])               # (the grip)
    add("gold", "ellipse", [(90, 176), (104, 190)])                                       # (the pommel)
    # her right arm (ours: left): shoulder, upper arm out, forearm in to the grip
    add("skin", "ellipse", [(62, 90), (88, 118)])
    add("skin", "poly", [(64, 108), (80, 110), (82, 130), (76, 148), (62, 146), (58, 126)])
    add("skin", "poly", [(62, 140), (78, 140), (96, 152), (98, 166), (84, 166), (66, 154)])
    add("metal", "poly", [(68, 142), (82, 146), (84, 158), (68, 154)])
    add("skin", "ellipse", [(88, 148), (108, 172)])                                       # (the fists)
    add("line", "line", [(90, 158), (106, 160)])
    # fur on the shoulders
    add("fur", "poly", [(62, 108), (64, 92), (70, 100), (74, 86), (82, 96), (90, 86), (96, 96), (104, 88), (110, 96), (118, 86),
                        (124, 96), (132, 86), (138, 96), (146, 88), (150, 98), (158, 92), (156, 110), (146, 104), (130, 100),
                        (96, 100), (78, 104)])
    # neck, head, hair
    add("skin", "poly", [(100, 74), (118, 74), (120, 94), (98, 94)])
    add("skin", "ellipse", [(94, 38), (124, 78)])
    add("hair", "poly", [(92, 58), (94, 40), (104, 32), (118, 32), (126, 40), (127, 56), (120, 46), (110, 44), (100, 48), (96, 58)])
    # the face: brows, eyes, nose, mouth; collarbones; knees
    for a, b in [((99, 54), (106, 52)), ((112, 52), (119, 54)), ((100, 58), (105, 58)), ((113, 58), (118, 58)),
                 ((109, 60), (108, 66)), ((104, 70), (114, 70)), ((94, 100), (104, 102)), ((114, 102), (126, 99)),
                 ((84, 258), (96, 256)), ((134, 256), (146, 258))]:
        add("line", "line", [a, b])
    return parts


def render_parts():
    """The figure at S times its size: a luminance image (light from the upper left, each part
    rounded by darkening toward its edges) and a material map (index into MAT)."""
    names = list(MAT)
    lum = Image.new("L", (W * S, H * S), 0)
    mat = Image.new("L", (W * S, H * S), 255)
    for m, kind, pts in figure():
        mask = Image.new("L", (W * S, H * S), 0)
        d = ImageDraw.Draw(mask)
        if kind == "poly":
            d.polygon(P(pts), fill=255)
        elif kind == "ellipse":
            d.ellipse(P(pts), fill=255)
        else:
            d.line(P(pts), fill=255, width=S)
        base = MAT[m][0]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, x1, y0, y1 = min(xs) * S, max(xs) * S, min(ys) * S, max(ys) * S
        # (a gradient across the part, lighter to the upper left; the part's edge in shade)
        grad = Image.linear_gradient("L").rotate(45, expand=True).resize((max(1, x1 - x0), max(1, y1 - y0)))
        shade = Image.new("L", (W * S, H * S), int(base * 255))
        g = Image.new("L", (W * S, H * S), 128)
        g.paste(grad, (x0, y0))
        tone = Image.blend(shade, Image.eval(g, lambda v: 255 - v), 0.22 if kind != "line" else 0)
        edge = mask.filter(ImageFilter.GaussianBlur(3 * S))
        tone = Image.composite(tone, Image.eval(tone, lambda v: int(v * 0.55)), edge.point(lambda v: 255 if v > 200 else v + 40))
        lum.paste(tone, (0, 0), mask)
        mat.paste(names.index(m), (0, 0), mask)
    return lum, mat


# ---------------------------------------------------------------- the styles
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
ORANGE = (255, 142, 32)


def shrink(lum, mat, w, h):
    return lum.resize((w, h), Image.LANCZOS), mat.resize((w, h), Image.NEAREST)


def outline(mat, x, y, w, h):
    """A pixel on the edge between two materials, or between the figure and the background."""
    m = mat.getpixel((x, y))
    for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        u, v = x + dx, y + dy
        if 0 <= u < w and 0 <= v < h and mat.getpixel((u, v)) != m and (m != 255):
            names = list(MAT)
            if mat.getpixel((u, v)) == 255 or abs(MAT[names[m]][0] - MAT[names[mat.getpixel((u, v))]][0]) > 0.15:
                return True
    return False


def one_bit(lum, mat, w, h, bias=0.0):
    """1 bit a pixel: lit where the figure is lighter than the ordered-dither threshold; edges dark."""
    out = Image.new("1", (w, h), 0)
    for y in range(h):
        for x in range(w):
            if mat.getpixel((x, y)) == 255:
                continue
            t = (BAYER[y % 4][x % 4] + 0.5) / 16
            on = lum.getpixel((x, y)) / 255 + bias > t
            if outline(mat, x, y, w, h):
                on = False
            out.putpixel((x, y), 1 if on else 0)
    return out


def glow(bits, scale, cell=None):
    """Orange plasma dots: each lit pixel a round dot, a faint bloom around it; cell lines optional."""
    w, h = bits.size
    img = Image.new("RGB", (w * scale, h * scale), (8, 4, 2))
    d = ImageDraw.Draw(img)
    r = scale * 0.42
    for y in range(h):
        for x in range(w):
            if bits.getpixel((x, y)):
                cx, cy = x * scale + scale / 2, y * scale + scale / 2
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ORANGE)
    bloom = img.filter(ImageFilter.GaussianBlur(scale * 0.8))
    img = Image.blend(img, bloom, 0.0)
    img = Image.eval(Image.merge("RGB", [Image.eval(c, lambda v: v) for c in img.split()]), lambda v: v)
    img = Image.composite(img, bloom.point(lambda v: min(255, int(v * 1.6))), img.convert("L").point(lambda v: 255 if v > 40 else 0))
    if cell:
        d = ImageDraw.Draw(img)
        cw, ch = cell
        for x in range(0, w + 1, cw):
            d.line([(x * scale, 0), (x * scale, h * scale)], fill=(60, 30, 10))
        for y in range(0, h + 1, ch):
            d.line([(0, y * scale), (w * scale, y * scale)], fill=(60, 30, 10))
    return img


def tiles(bits, cw=8, ch=16):
    w, h = bits.size
    seen = set()
    for ty in range(0, h, ch):
        for tx in range(0, w, cw):
            t = tuple(bits.getpixel((tx + x, ty + y)) if tx + x < w and ty + y < h else 0 for y in range(ch) for x in range(cw))
            if any(t):
                seen.add(t)
    return len(seen)


PATTERNS = {   # (MacPaint-like 8x8 fills, from light to dark: each a list of 8 rows of 8 bits)
    "white": ["00000000"] * 8,
    "dots": ["10000000", "00000000", "00001000", "00000000"] * 2,
    "light": ["10001000", "00000000", "00100010", "00000000"] * 2,
    "gray": ["10101010", "01010101"] * 4,
    "dark": ["11101110", "10111011"] * 4,
    "black": ["11111111"] * 8,
    "fur": ["00000000", "00100000", "00100000", "00000000", "00000100", "00000100", "00000000", "00000000"],
    "rag": ["11001100", "01100110", "00110011", "10011001"] * 2,
    "stone": ["10000001", "00000000", "00100000", "00000100", "01000000", "00000010", "00010000", "10000000"],
    "hair": ["10010010", "01001001", "00100100", "10010010", "01001001", "00100100", "10010010", "01001001"],
}


def mac(lum, mat, w, h):
    """Black on white, 1 bit: each material its own fill, by how light it is there; black outlines."""
    names = list(MAT)
    out = Image.new("1", (w, h), 1)
    for y in range(h):
        for x in range(w):
            m = mat.getpixel((x, y))
            if m == 255:
                continue
            if outline(mat, x, y, w, h):
                out.putpixel((x, y), 0)
                continue
            v = lum.getpixel((x, y)) / 255
            kind = MAT[names[m]][2]
            if kind == "dither":
                ink = v < (BAYER[y % 4][x % 4] + 0.5) / 16
            elif kind == "metal":
                pat = "white" if v > 0.75 else "light" if v > 0.55 else "gray"
                ink = PATTERNS[pat][y % 8][x % 8] == "1"
            elif kind == "solid":
                ink = True
            else:
                pat = PATTERNS[kind] if v > 0.45 else PATTERNS["dark"] if v < 0.2 else PATTERNS[kind]
                ink = pat[y % 8][x % 8] == "1" or (v < 0.3 and (x + y) % 2 == 0)
            out.putpixel((x, y), 0 if ink else 1)
    return out


def palette(lum, mat, w, h):
    """A small palette: each material's colour, three shades of it, picked by ordered dithering."""
    names = list(MAT)
    out = Image.new("RGB", (w, h), (24, 18, 26))
    for y in range(h):
        for x in range(w):
            m = mat.getpixel((x, y))
            if m == 255:
                continue
            r, g, b = MAT[names[m]][1]
            if outline(mat, x, y, w, h):
                out.putpixel((x, y), (28, 16, 12))
                continue
            v = lum.getpixel((x, y)) / 255 - MAT[names[m]][0] + 0.5          # (shade relative to the base)
            t = (BAYER[y % 4][x % 4] + 0.5) / 16
            level = 0 if v < 0.38 + (t - 0.5) * 0.2 else 2 if v > 0.62 + (t - 0.5) * 0.2 else 1
            f = (0.62, 1.0, 1.25)[level]
            out.putpixel((x, y), (min(255, int(r * f)), min(255, int(g * f)), min(255, int(b * f))))
    return out


def main():
    random.seed(1)
    lum, mat = render_parts()
    font = ImageFont.load_default(size=22)
    small = ImageFont.load_default(size=16)
    panels = []
    # A: 64 x 128 dots: 8 x 8 cells of 8 x 16 (a quarter of the panel's height)
    la, ma = shrink(lum, mat, 64, 128)
    a = one_bit(la, ma, 64, 128, 0.05)
    n = tiles(a)
    panels.append((glow(a, 5, cell=(8, 16)), "A  PLATO character mosaic",
                   f"64x128 dots: 8x8 cells of 8x16;\n{n} distinct characters (126 loadable)"))
    # B: 96 x 192 dots of plasma
    lb, mb = shrink(lum, mat, 96, 192)
    b = one_bit(lb, mb, 96, 192, 0.02)
    lit = sum(1 for y in range(192) for x in range(96) if b.getpixel((x, y)))
    panels.append((glow(b, 3.5 if False else 3), "B  plasma bitmap",
                   f"96x192 dots, {lit} lit: about {lit // 60} s\nto plot dot by dot at 1260 baud"))
    # C: Mac 1-bit
    lc, mc = shrink(lum, mat, 112, 224)
    c = mac(lc, mc, 112, 224).convert("RGB").resize((112 * 3, 224 * 3), Image.NEAREST)
    panels.append((c, "C  classic Macintosh", "112x224 at 72 dpi, 1 bit,\nMacPaint-style fills, black outlines"))
    # D: palette
    ld, md = shrink(lum, mat, 112, 224)
    dd = palette(ld, md, 112, 224).resize((112 * 3, 224 * 3), Image.NEAREST)
    panels.append((dd, "D  sword-and-sorcery palette", "112x224, 11 materials x 3 shades,\nordered dithering"))
    pw = max(p[0].width for p in panels)
    ph = max(p[0].height for p in panels)
    sheet = Image.new("RGB", (len(panels) * (pw + 40) + 40, ph + 170), (30, 26, 24))
    d = ImageDraw.Draw(sheet)
    d.text((40, 20), "Ember Vaults: one barbarian, four renderings (most PLATO-like on the left)", font=font, fill=(240, 220, 200))
    for i, (img, title, note) in enumerate(panels):
        x = 40 + i * (pw + 40)
        sheet.paste(img, (x + (pw - img.width) // 2, 70 + (ph - img.height) // 2))
        d.text((x, ph + 85), title, font=font, fill=(240, 200, 150))
        d.multiline_text((x, ph + 115), note, font=small, fill=(200, 190, 180), spacing=4)
    sheet.save(OUT)
    print(f"wrote {OUT} ({sheet.width}x{sheet.height}); A uses {n} distinct 8x16 characters; B lights {lit} dots")


if __name__ == "__main__":
    main()
