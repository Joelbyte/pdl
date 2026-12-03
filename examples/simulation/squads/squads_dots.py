"""squads.view's pictures (and flocks.view's): each squad's flag as a 16 x 16 dot picture, two of
PLATO's 8 x 16 loadable characters ('#' a lit dot). A flag is the same pole and cloth for every
squad with the squad's emblem on it - the shape its units are drawn as (squad 0 a disc, 1 a block,
2 a triangle, 3 a diamond, 4 a ring, 5 an open square, 6 a cross, 7 a star) - so a flag and its
squad read as one without a colour. Write them into the views (between their @dots markers) with

    python -m pdl.dots write examples/simulation/squads/squads_dots.py examples/simulation/squads/squads.view
    python -m pdl.dots write examples/simulation/squads/squads_dots.py examples/simulation/flocks/flocks.view
    python -m pdl.dots preview examples/simulation/squads/squads_dots.py flags.png
"""
NOTE = "(made by squads_dots.py: python -m pdl.dots write squads_dots.py squads.view - and flocks.view)"

# the emblems, 5 x 5 dots, in the order of the squads (and of squad_shape/2 in the views)
EMBLEMS = [
    ".###. ##### ##### ##### .###.",   # 0 a disc
    "##### ##### ##### ##### #####",   # 1 a block
    "..#.. ..#.. .###. .###. #####",   # 2 a triangle
    "..#.. .###. ##### .###. ..#..",   # 3 a diamond
    ".###. #...# #...# #...# .###.",   # 4 a ring
    "##### #...# #...# #...# #####",   # 5 an open square
    "#...# .#.#. ..#.. .#.#. #...#",   # 6 a cross
    "..#.. ##### .###. .#.#. #...#",   # 7 a star
]


def flag(emblem: str) -> str:
    """The pole (column 2, a foot below), the cloth's outline (rows 1-9, columns 3-14) and the
    emblem inside it (rows 3-7, columns 7-11)."""
    g = [["."] * 16 for _ in range(16)]
    for y in range(1, 15):
        g[y][2] = "#"
    for x in range(0, 6):
        g[15][x] = "#"
    for x in range(3, 15):
        g[1][x] = g[9][x] = "#"
    for y in range(1, 10):
        g[y][14] = "#"
    for y, row in enumerate(emblem.split()):
        for x, c in enumerate(row):
            if c == "#":
                g[3 + y][7 + x] = "#"
    return "\n" + "\n".join("".join(r) for r in g)


PICTURES = {f"flag_{i}": flag(e) for i, e in enumerate(EMBLEMS)}
