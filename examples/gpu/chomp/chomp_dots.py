"""Chomp's squares as PLATO characters: each square of the bar is a 16 x 16 dot picture (two of the
terminal's 8 x 16 characters side by side), as a PLATO touch-panel lesson drew its board from
characters it had loaded. A row of text is a row of dots ('#' lit); the pictures go into
chomp.view as dots(Name, Row, Text) facts between its `% @dots begin` and `% @dots end` lines.

    python -m pdl.dots write examples/gpu/chomp/chomp_dots.py examples/gpu/chomp/chomp.view
    python -m pdl.dots preview examples/gpu/chomp/chomp_dots.py chomp_dots.png

A square keeps a dot clear all round, so the bar's squares stand two dots apart, as a bar of
chocolate is scored.
"""

NOTE = "Chomp's squares (chomp_dots.py): python -m pdl.dots write chomp_dots.py chomp.view"

PICTURES = {
    # a square of chocolate: its edge, and the raised panel inside it
    "choc": """
................
.##############.
.#............#.
.#.##########.#.
.#.#........#.#.
.#.#........#.#.
.#.#........#.#.
.#.#........#.#.
.#.#........#.#.
.#.#........#.#.
.#.#........#.#.
.#.#........#.#.
.#.##########.#.
.#............#.
.##############.
................""",
    # a winning square (hints): the same square in inverse video, PLATO's mark for a place to touch
    "choc_win": """
................
.##############.
.##############.
.##..........##.
.##.########.##.
.##.########.##.
.##.########.##.
.##.########.##.
.##.########.##.
.##.########.##.
.##.########.##.
.##.########.##.
.##..........##.
.##############.
.##############.
................""",
    # a square the move under the pointer would take: only its edge left, every other dot
    "choc_take": """
................
.#.#.#.#.#.#.#..
..............#.
.#..............
..............#.
.#..............
..............#.
.#..............
..............#.
.#..............
..............#.
.#..............
..............#.
.#..............
..#.#.#.#.#.#.#.
................""",
    # the poison: a skull in the square, and no panel round it
    "poison": """
................
.##############.
.#............#.
.#..########..#.
.#.##########.#.
.#.##..##..##.#.
.#.##..##..##.#.
.#.##########.#.
.#..###..###..#.
.#...######...#.
.#...#.##.#...#.
.#...######...#.
.#............#.
.#.#.#.#.#.#..#.
.##############.
................""",
    # a place eaten: the corners of the square it was
    "crumbs": """
................
.##..........##.
.#............#.
................
................
................
................
................
................
................
................
................
................
.#............#.
.##..........##.
................""",
}
