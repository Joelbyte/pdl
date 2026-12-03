"""route.view's pictures: the start and the sites as 16 x 16 dot pictures, two of PLATO's 8 x 16
loadable characters each ('#' a lit dot). A site's flag carries its place in the tour, a digit
lit in the cloth (site1 .. site6; site0: a site the tour has not placed yet). Write them into
the view (between its @dots markers) with

    python -m pdl.dots write examples/prolog/route/route_dots.py examples/prolog/route/route.view
    python3 -m pdl.dots preview examples/prolog/route/route_dots.py route.png
"""
NOTE = "(made by route_dots.py: python -m pdl.dots write route_dots.py route.view)"

# the start, where the round trip begins and ends: a depot, its door open
DEPOT = """
................
.......##.......
......####......
.....######.....
....########....
...##########...
..############..
.##############.
..#..........#..
..#.###..###.#..
..#.#.#..#.#.#..
..#.###..###.#..
..#....##....#..
..#...#..#...#..
..#...#..#...#..
..############.."""

# a site: a flag on a pole, its cloth an outline wide enough for a digit, the pole's foot on the
# crossroad
FLAG = """
................
..#############.
..#...........#.
..#...........#.
..#...........#.
..#...........#.
..#...........#.
..#...........#.
..#...........#.
..#############.
..#.............
..#.............
..#.............
..#.............
.###............
#####..........."""

# the digits, 3 x 5, lit in the cloth (rows 3..7, columns 7..9)
DIGITS = {
    1: [".#.", "##.", ".#.", ".#.", "###"],
    2: ["##.", "..#", ".#.", "#..", "###"],
    3: ["##.", "..#", ".#.", "..#", "##."],
    4: ["#.#", "#.#", "###", "..#", "..#"],
    5: ["###", "#..", "##.", "..#", "##."],
    6: [".##", "#..", "###", "#.#", "###"],
}


def flag(n):
    rows = [list(r) for r in FLAG.strip("\n").split("\n")]
    for i, line in enumerate(DIGITS.get(n, [])):
        for j, c in enumerate(line):
            if c == "#":
                rows[3 + i][7 + j] = "#"
    return "\n" + "\n".join("".join(r) for r in rows)


PICTURES = {"depot": DEPOT, "site0": flag(0)}
PICTURES.update({f"site{n}": flag(n) for n in DIGITS})
