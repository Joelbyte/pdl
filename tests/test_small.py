"""The small path (pdl/small.py): strata whose deltas are tiny, a tuple at a time. It must give
exactly the model the tensor iterations give, for every shape of rule it takes, and decline
the rest."""
import io
import random
import re
from pathlib import Path

import pytest

from pdl import Engine, repl

ROOT = Path(__file__).resolve().parents[1]

LISTS = """
qsort([], []).
qsort([P | T], Ys) :- split(P, T, Small, Big), qsort(Small, S), qsort(Big, B), app(S, [P | B], Ys).
split(P, [], [], []) :- integer(P).
split(P, [X | T], [X | S], B) :- X < P, split(P, T, S, B).
split(P, [X | T], S, [X | B]) :- X >= P, split(P, T, S, B).
app([], L, L).
app([X | T], L, [X | R]) :- app(T, L, R).
ssort([], []).
ssort(Xs, [M | Ys]) :- smallest(Xs, M, Rest), ssort(Rest, Ys).
smallest([X], X, []).
smallest([X | T], X, T) :- smallest(T, M, _), X =< M.
smallest([X | T], M, [X | R]) :- smallest(T, M, R), M < X.
nrev([], []).
nrev([H | T], R) :- nrev(T, RT), app(RT, [H], R).
"""

# programs of every shape the small path takes: terms built and taken apart, arithmetic
# (solved equations too), sets, floats, type tests, negation, several predicates in one
# stratum, constants and repeated variables in atoms
PROGRAMS = {
    "terms": """
        start([1, 2, 3, 4, 5, 6, 7]).
        suffix(L) :- start(L).
        suffix(T) :- suffix([_ | T]).
        len([], 0).
        len([X | T], N) :- suffix([X | T]), len(T, M), N is M + 1.
        pairs(f(X, Y)) :- suffix([X, Y | _]).
        """,
    "chain_arith": """
        n(0).
        n(J) :- n(I), I < 200, I is J - 1.
        even(X) :- n(X), 0 is X mod 2.
        odd(X) :- n(X), \\+ even(X).
        tri(0, 0).
        tri(N, T) :- tri(M, S), n(N), N is M + 1, T is S + N.
        """,
    "sets_floats": """
        bit(0). bit(1). bit(2). bit(3). bit(4). bit(5).
        sub(0).
        sub(S2) :- sub(S), bit(I), I notin S, S2 is S \\/ {I}, card(S2) <= 3.
        w(S, W) :- sub(S), W is card(S) / 2.
        half(X) :- w(_, X), X > 0.6.
        """,
    "mutual_types": """
        v(1). v(a). v(f(2)). v([x]).
        cand([]). cand([x]). cand([x, x]). cand([x, x, x]). cand([x, x, x, x]).
        even_len([]).
        even_len([X | T]) :- cand([X | T]), odd_len(T).
        odd_len([X | T]) :- cand([X | T]), even_len(T).
        kinds(X, K) :- v(X), integer(X), K = 0.
        kinds(X, K) :- v(X), atom(X), K = 1.
        kinds(X, K) :- v(X), compound(X), K = 2.
        """,
    "graph": """
        e(1, 2). e(2, 3). e(3, 1). e(3, 4). e(4, 4). e(5, 6).
        p(X, Y) :- e(X, Y).
        p(X, Z) :- p(X, Y), e(Y, Z).
        loop(X) :- p(X, X).
        two(X, Y) :- p(X, Y), p(Y, X), X != Y.
        """,
}


def models(src, monkeypatch, small):
    monkeypatch.setenv("PDL_SMALL", "1" if small else "0")
    e = Engine(src, device="cpu")
    e.run()
    return {p: e.tuples(p) for p in e.rels if not p.startswith("_")}, e


@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_same_model_as_tensor_iterations(name, monkeypatch):
    small, e = models(PROGRAMS[name], monkeypatch, True)
    tensor, _ = models(PROGRAMS[name], monkeypatch, False)
    assert small == tensor
    assert e.small_steps > 0   # (and the small path did run)


@pytest.mark.parametrize("name", ["23_interpreter.lp", "24_functional.lp", "19_points_to.lp"])
def test_tour_programs(name, monkeypatch):
    src = (ROOT / "examples" / "tour" / name[:-3] / name).read_text()
    assert models(src, monkeypatch, True)[0] == models(src, monkeypatch, False)[0]


def answers(src, goal):
    s = repl.Session(out=io.StringIO(), device="cpu")
    s.user = src.splitlines()
    return s.answers(["S"], goal)


def test_sorting_on_demand():
    """Prolog-style list programs, answered on demand (magic sets): the case the small path
    is for - right answers, duplicates included, and long lists."""
    rnd = random.Random(5)
    for n in (0, 1, 2, 7, 40, 300):
        lst = [rnd.randrange(30) for _ in range(n)]
        for pred in ("qsort", "ssort", "nrev"):
            if pred == "ssort" and n > 100:
                continue
            rows = answers(LISTS, f"{pred}({lst}, S)")
            got = [[int(x) for x in re.findall(r"\d+", str(r[0]))] for r in rows]
            assert got == [list(reversed(lst)) if pred == "nrev" else sorted(lst)], (pred, n)


def test_long_lists():
    """A list of 3000: built, interned, decoded and printed without deep recursion."""
    lst = random.Random(9).sample(range(30000), 3000)
    rows = answers(LISTS, f"qsort({lst}, S)")
    assert [int(x) for x in re.findall(r"\d+", str(rows[0][0]))] == sorted(lst)


def test_divergence_still_stops(monkeypatch):
    """A recursion that builds ever longer terms: the small path's cap (100 times the
    iteration limit, or the limit given) stops it, as the iteration limit does."""
    monkeypatch.setenv("PDL_SMALL", "1")
    e = Engine("grow([a]).\ngrow([a | L]) :- grow(L).\n", device="cpu", max_iterations=500)
    with pytest.raises(RuntimeError, match="no fixpoint"):
        e.run()


def test_declines_aggregated_heads(monkeypatch):
    """Strata with min / max / sum heads stay on the tensor path."""
    src = "e(1, 2, 3). e(2, 3, 4).\nd(X, Y, min(C)) :- e(X, Y, C).\nd(X, Z, min(C)) :- d(X, Y, A), e(Y, Z, B), C is A + B.\n"
    small, e = models(src, monkeypatch, True)
    assert e.small_steps == 0
    assert small == models(src, monkeypatch, False)[0]
