"""flow.view's picture: the goal as a 16 x 16 dot picture, two of PLATO's 8 x 16 loadable
characters ('#' a lit dot) - a target, every arrow on the map leading to its centre. Write it into
the view (between its @dots markers) with

    python -m pdl.dots write examples/simulation/flow_field/flow_dots.py examples/simulation/flow_field/flow.view
    python -m pdl.dots preview examples/simulation/flow_field/flow_dots.py goal.png
"""
NOTE = "(made by flow_dots.py: python -m pdl.dots write flow_dots.py flow.view)"

PICTURES = {
    "target": """
................
.....######.....
...##......##...
..#..........#..
.#....####....#.
.#...#....#...#.
#...#......#...#
#...#..##..#...#
#...#..##..#...#
#...#......#...#
.#...#....#...#.
.#....####....#.
..#..........#..
...##......##...
.....######.....
................""",
}
