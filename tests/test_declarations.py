"""Declarations (step 5 of the Prolog compatibility plan): mode-directed tabling, use_module
with the pure libraries, grammar rules (DCGs), library(apply)'s maplist & co, and
constrained arguments inferred from clpfd comparisons instead of written after ';'."""
import io

import pytest
import torch

from pdl import Engine, repl
from pdl.parser import ParseError, parse
from pdl.reference import evaluate

DEVICES = ["cpu"] + (["mps"] if torch.backends.mps.is_available() else [])

TABLED = """
:- table dist(_, _, min), paths(_, _, sum).
:- table widest(_, _, max).
e(a, b, 2). e(b, c, 3). e(a, c, 9). e(c, d, 1).
dist(X, X, 0) :- e(X, _, _).
dist(X, Y, D) :- e(X, Y, D).
dist(X, Z, D) :- dist(X, Y, D1), e(Y, Z, D2), D is D1 + D2.
paths(X, Y, 1) :- e(X, Y, _).
paths(X, Z, N) :- paths(X, Y, N), e(Y, Z, _).
widest(X, Y, W) :- e(X, Y, W).
widest(X, Z, W) :- widest(X, Y, W1), e(Y, Z, W2), W is min(W1, W2).
"""


@pytest.mark.parametrize("device", DEVICES)
def test_table_modes(device):
    """:- table p(_, _, min) is SWI-Prolog's spelling of an aggregated head p(X, Y, min(D))."""
    ref = evaluate(parse(TABLED))
    e = Engine(TABLED, device=device)
    e.run()
    for p in ("dist", "paths", "widest"):
        assert e.tuples(p) == {tuple(t) for t in ref[p]}, p
    assert ("a", "d", 6) in e.tuples("dist") and ("a", "d", 2) in e.tuples("paths")
    assert "min(" in str(parse(TABLED).rules[5])


@pytest.mark.parametrize("src, msg", [
    (":- table p(_, first).\np(1, 2).", "order"),
    (":- table p(min, max).", "at most one"),
    (":- table p(lattice(join/3)).", "not supported"),
    (":- use_module(library(readutil)).", "not available"),
    (":- use_module(mine).", "one name space"),
    ("s, [b] --> [a].", "pushback"),
    ("q(L) :- maplist(G, [1], L), G = p.", "closure must be known"),
    ("p(T, k) :- T #>= 2.", "must be its last arguments"),
])
def test_refused(src, msg):
    with pytest.raises(ParseError, match=msg):
        parse(src)


def test_use_module():
    e = Engine(":- use_module(library(lists)).\n:- use_module(library(apply), [maplist/3]).\n"
               ":- use_module(library(ordsets)).\nu(U) :- ord_union([a, c], [b], U).\n", device="cpu")
    e.run()
    assert {str(t[0]) for t in e.tuples("u")} == {"[a, b, c]"}


def session(lines):
    s = repl.Session(out=io.StringIO(), device="cpu")
    s.user = lines
    return s


def answers(s, goal):
    s.out = io.StringIO()
    r = repl.query(s, goal)
    if r is not None:
        s.out.write(("true" if r else "false") + ".\n")
    return s.out.getvalue().strip().split("\n")


GRAMMAR = r"""
greeting --> [hello], name.
name --> [world].
name --> [bob] ; [alice].
digits([D|T]) --> digit(D), digits(T).
digits([D]) --> digit(D).
digit(D) --> [C], { C >= 0'0, C =< 0'9, D is C - 0'0 }.
num(N) --> digits(Ds), { foldl(acc, Ds, 0, N) }.
acc(D, N0, N) :- N is 10 * N0 + D.
expr(X) --> num(X).
expr(X) --> num(A), "+", expr(B), { X is A + B }.
ab --> "ab", \+ [0'c].
""".strip().split("\n")


def test_grammar_rules():
    """Grammar rules translate as in SWI-Prolog and run on demand: phrase/2,3 binds the list."""
    s = session(GRAMMAR)
    assert answers(s, "phrase(greeting, [hello, bob])") == ["true."]
    assert answers(s, "phrase(greeting, [hi])") == ["false."]
    assert answers(s, "phrase(greeting, [hello, X])") == ["X = alice ;", "X = bob ;", "X = world."]
    assert answers(s, "phrase(num(N), `407`)") == ["N = 407."]
    assert answers(s, "phrase(expr(V), `12+30+4`)") == ["V = 46."]
    assert answers(s, "phrase(ab, `abd`, R)") == ["R = [100]."]
    assert answers(s, "phrase(ab, `abc`, R)") == ["false."]
    assert answers(s, "phrase(name, L)") == ["L = [alice] ;", "L = [bob] ;", "L = [world]."]


def test_apply():
    s = session(["double(X, Y) :- Y is 2 * X.", "add(N, X, Y) :- Y is X + N.", "big(X) :- X > 2.",
                 "sum3(X, A0, A) :- A is A0 + X."])
    assert answers(s, "maplist(double, [1, 2, 3], L)") == ["L = [2, 4, 6]."]
    assert answers(s, "maplist(add(10), [1, 2], L)") == ["L = [11, 12]."]
    assert answers(s, "include(big, [1, 5, 2, 7], L)") == ["L = [5, 7]."]
    assert answers(s, "exclude(big, [1, 5, 2, 7], L)") == ["L = [1, 2]."]
    assert answers(s, "foldl(sum3, [1, 2, 3], 0, S)") == ["S = 6."]
    assert answers(s, "maplist(succ, L, [2, 3])") == ["L = [1, 2]."]
    assert answers(s, "maplist(big, [3, 1])") == ["false."]


CLP = """:- domain(dbm).
start(job, T) :- {T >= 2, T =< 5}.
start(cook, 7).
later(J, T) :- start(J, T0), {T =:= T0 + 3}.
ground_ok(N) :- n(M), N #= M + 1.
n(1).
""".strip().split("\n")


def test_inferred_constraints():
    """A head argument that only constraints relate is constrained (T in 2..5); one that
    atoms bind (or a clpfd equation from bound values) stays ground."""
    rules = {str(r) for r in parse("\n".join(CLP[1:])).rules}
    assert "start(job ; T) :- T >= 2, T =< 5." in rules
    assert "ground_ok(N) :- n(M), N is (M + 1)." in rules
    s = session(CLP)
    assert answers(s, "start(job, T)") == ["{2<=T<=5}."]
    assert answers(s, "start(job, 3)") == ["true."]
    assert answers(s, "start(job, 9)") == ["false."]
    assert answers(s, "start(J, 3)") == ["J = job."]
    assert answers(s, "start(job, T), {T > 3}") == ["{4<=T<=5}."]
    assert answers(s, "start(J, T), {T >= 6}") == ["J = cook, {T=7}."]
    assert answers(s, "ground_ok(N)") == ["N = 2."]


def test_inferred_matches_explicit():
    explicit = ":- domain(fd(4)).\npick(a ; X, sum(N)) :- X >= 1, N = 1.\ncount(K, sum(N)) :- pick(K ; X, V), N = V."
    inferred = (":- domain(fd(4)).\n:- table pick(_, _, sum), count(_, sum).\npick(a, X, 1) :- X #>= 1.\n"
                "count(K, N) :- pick(K, _, N).")
    for src in (explicit, inferred):
        s = session(src.split("\n"))
        assert answers(s, "count(a, N)") == ["N = 3."]
        assert answers(s, "pick(a, X, V)") == ["X = 1, V = 1 ;", "X = 2, V = 1 ;", "X = 3, V = 1."]
        assert answers(s, "pick(a, 2, V)") == ["V = 1."]


def test_constraint_families_match_domains():
    """Linear constraints in braces for difference bounds and octagons, clpfd's for finite
    domains; braces constrain even what an equation determines ({I =:= 0})."""
    from pdl.program import read
    for src, ok in [(":- domain(oct).\nsplit(X, Y) :- {X + Y =:= 10, X >= 0, Y >= 0}.", True),
                    (":- domain(dbm).\nloop(I, J) :- {I =:= 0, J =:= 10}.", True),
                    (":- domain(fd(4)).\ns(T) :- T #>= 2.", True),
                    (":- domain(dbm).\ns(T) :- T #>= 2.", False),
                    (":- domain(fd(4)).\ns(T) :- {T >= 2}.", False)]:
        r = read(src)
        if ok:
            e = Engine(r.text, device="cpu", domain=r.domain, **({"fd_size": r.fd_size} if r.fd_size else {}))
            e.run()
            assert e.clp, src
        else:
            with pytest.raises(ValueError, match="not constraints of the domain"):
                Engine(r.text, device="cpu", domain=r.domain, **({"fd_size": r.fd_size} if r.fd_size else {}))
    with pytest.raises(ParseError, match="linear constraints"):
        parse("p(X) :- {q(X)}.")
