"""pdl/view.py's directives: a % comment inside a carry list, a cast or a program's list is no
list item (a comment with commas once split Ember Vaults' carry list: no page compiled)."""
from pdl.view import compile_view


def test_comments_inside_directive_lists_are_ignored():
    text = """% a page, with, commas in its comments
:- carries(mind, [x - x1, % (more, commas: x)
   y - y1]).
:- program(game, 'g.lp', [a - a1, % (a comment, with, commas)
    b - b1]).
:- program(talk, 't.lp', mind, [heard, % (what was said, now)
    pc]).
"""
    _, meta = compile_view(text)
    assert meta["programs"]["game"]["carry"] == {"a": "a1", "b": "b1"}
    assert meta["programs"]["talk"]["carry"] == {"x": "x1", "y": "y1"}
    assert meta["programs"]["talk"]["once"] == ["heard", "pc"]
