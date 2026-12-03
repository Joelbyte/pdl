"""The 8-puzzle's tiles as PLATO characters: each tile a 16 x 16 dot picture (two of PLATO IV's
8 x 16 loadable characters) - a frame and a digit, its strokes two dots thick. `t1`..`t8` the
tiles as they are; `t1_home`..`t8_home` the same in inverse video (the dots swapped: a lit tile, a
dark digit), for a tile in its place. Written into 18_puzzle.view (between the @dots markers):

    python -m pdl.dots write examples/tour/18_puzzle/18_puzzle_dots.py examples/tour/18_puzzle/18_puzzle.view
    python -m pdl.dots preview examples/tour/18_puzzle/18_puzzle_dots.py tiles.png
"""

DIGITS = {   # (8 x 10 dots each)
    1: """
...##...
..###...
.####...
...##...
...##...
...##...
...##...
...##...
...##...
.######.""",
    2: """
.######.
##....##
......##
......##
.....##.
...###..
..##....
.##.....
##......
########""",
    3: """
.######.
##....##
......##
......##
..#####.
......##
......##
......##
##....##
.######.""",
    4: """
.....##.
....###.
...####.
..##.##.
.##..##.
##...##.
########
.....##.
.....##.
.....##.""",
    5: """
########
##......
##......
#######.
......##
......##
......##
......##
##....##
.######.""",
    6: """
..#####.
.##.....
##......
##......
#######.
##....##
##....##
##....##
##....##
.######.""",
    7: """
########
......##
.....##.
.....##.
....##..
....##..
...##...
...##...
..##....
..##....""",
    8: """
.######.
##....##
##....##
##....##
.######.
##....##
##....##
##....##
##....##
.######.""",
}


def tile(d: int) -> str:
    """The tile of digit d: a frame a dot wide round the 16 x 16, the digit at columns 4-11, rows 3-12."""
    g = DIGITS[d].strip("\n").split("\n")
    out = []
    for y in range(16):
        row = ""
        for x in range(16):
            if y in (0, 15) or x in (0, 15):
                row += "#"
            elif 3 <= y <= 12 and 4 <= x <= 11:
                row += g[y - 3][x - 4]
            else:
                row += "."
        out.append(row)
    return "\n".join(out)


def inverse(pic: str) -> str:
    return pic.translate(str.maketrans("#.", ".#"))


NOTE = "the tiles, 18_puzzle_dots.py: python -m pdl.dots write 18_puzzle_dots.py 18_puzzle.view"
PICTURES = {}
for _d in DIGITS:
    PICTURES[f"t{_d}"] = tile(_d)
for _d in DIGITS:
    PICTURES[f"t{_d}_home"] = inverse(tile(_d))
