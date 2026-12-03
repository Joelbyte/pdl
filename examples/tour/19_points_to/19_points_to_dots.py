"""The points-to page's objects (19_points_to.view), as PLATO drew a movable picture: 16 x 16
plasma dots, two of the terminal's loadable 8 x 16 characters side by side ('#' a lit dot).
Written into the view as dots(Name, Row, Text) facts, between its `% @dots begin` and
`% @dots end` lines (pdl/dots.py does the rest):

    python -m pdl.dots write examples/tour/19_points_to/19_points_to_dots.py examples/tour/19_points_to/19_points_to.view
    python3 -m pdl.dots preview examples/tour/19_points_to/19_points_to_dots.py objects.png   (needs Pillow)

An object of class Box is a box with a lid (its field f inside), A and C are plain objects (a
cube), the Factory a factory with a chimney.
"""
NOTE = "the objects' pictures: 19_points_to_dots.py (python -m pdl.dots write ...)"

PICTURES = {
    "o_box": """
................
................
..############..
.#............#.
################
#..............#
#..............#
#....######....#
#....#....#....#
#....######....#
#..............#
#..............#
################
................
................
................""",
    "o_thing": """
................
................
.......##.......
.....##..##.....
...##......##...
.##..........##.
.#.##......##.#.
.#...##..##...#.
.#.....##.....#.
.#......#.....#.
.#......#.....#.
.##.....#....##.
...##...#..##...
.....##.#.##....
.......###......
................""",
    "o_factory": """
................
.............##.
.............##.
.............##.
.............##.
.#.....#.....##.
.##....##....##.
.#.#...#.#...##.
.#..#..#..#..##.
.#...#.#...#.##.
.#....##....###.
.#............#.
.#.##..##..##.#.
.#.##..##..##.#.
.#............#.
.##############.""",
}
