"""Prolog's arithmetic (pdl/arith.py, pdl/parser.py): = unifies terms and never evaluates,
is/2 evaluates, =:= and =\\= compare numbers, #= solves; the evaluable functions agree on
every path (CPU, GPU, the small path, the reference evaluator); a predicate with no rules,
facts or dynamic declaration is an error, as an unknown procedure is in Prolog."""
import math

import pytest
import torch

from pdl import Engine
from pdl.engine import UnknownPredicate
from pdl.migrate import migrate_text
from pdl.parser import parse
from pdl.reference import evaluate

DEVICES = ["cpu"] + (["mps"] if torch.backends.mps.is_available() else [])


def model(src, pred, device="cpu", **kw):
    e = Engine(src, device=device, **kw)
    e.run()
    return e.tuples(pred)


# ---------------------------------------------------------------- = and is
def test_equals_unifies_terms():
    src = "a(k, 1). a(j, 2).\np(P) :- a(K, V), P = K - V.\nq(X) :- p(X), X = k - _.\nsize(3 + 4).\n"
    assert {str(t[0]) for t in model(src, "p")} == {"k-1", "j-2"}
    assert len(model(src, "q")) == 1
    assert {str(t[0]) for t in model(src, "size")} == {"3+4"}


def test_is_evaluates_and_solves():
    src = "n(5).\nm(Y) :- n(X), Y is X * 2 + 1.\nprev(I) :- n(I0), I0 is I - 1.\nsolve(I) :- n(I0), I0 #= I - 1.\n"
    assert model(src, "m") == {(11,)}
    assert model(src, "prev") == {(6,)} and model(src, "solve") == {(6,)}


def test_numeric_comparisons():
    src = ("v(1). v(2). fv(1.0). w(1).\n"
           "eq(X) :- v(X), w(Y), X =:= Y.\n"
           "feq(X) :- fv(X), w(Y), X =:= Y.\n"      # 1.0 and 1: numerically equal
           "ne(X) :- v(X), w(Y), X =\\= Y.\n"
           "neq(X) :- v(X), w(Y), \\+ X =\\= Y.\n"
           "st(X) :- fv(X), w(Y), X = Y.\n")         # = is structural: 1.0 is not 1
    assert model(src, "eq") == {(1,)} and model(src, "feq") == {(1.0,)} and model(src, "neq") == {(1,)}
    assert model(src, "ne") == {(2,)} and model(src, "st") == set()


def test_fail_and_false():
    assert model("a(1).\nb(X) :- a(X), fail.\nc(X) :- a(X), false.\nd(X) :- a(X), true.\n", "b") == set()
    assert model("a(1).\nd(X) :- a(X), true.\n", "d") == {(1,)}


@pytest.mark.parametrize("src, msg", [
    ("a(1).\nb(N) :- a(X), N = sum(1 : a(X)).", "aggregate is evaluated"),
    ("a(1).\nb(S) :- a(X), S = {X}.", "set with variables"),
    ("a(1).\nb(Y) :- a(X), Y is f(X).", "not an arithmetic function"),
    ("a(1).\nb(Y) :- a(X), Y is cputime.", "not pure"),
])
def test_refused(src, msg):
    with pytest.raises(Exception, match=msg):
        Engine(src, device="cpu").run()


# ---------------------------------------------------------------- evaluable functions
FUNCS = """
i(7). i(2). i(0). f(2.5). f(9.0). f(0.5).
u(A, B, C, D, E, G) :- f(X), A is sqrt(X), B is floor(X), C is round(X), D is X ** 2, E is truncate(X), G is ceiling(X).
w(A, B, C, D, G) :- f(X), A is abs(X), B is sign(X), C is float_integer_part(X), D is float_fractional_part(X), G is integer(X).
t(A, B, C, D, E, G) :- f(X), A is sin(X), B is cos(X), C is atan2(X, 2.0), D is exp(X), E is log(X), G is log(2, X).
b(X, Y, A, B, C, D, E, G, H) :- i(X), i(Y), A is X ^ Y, B is gcd(X, Y), C is X << Y, D is X >> Y, E is X xor Y,
                               G is X // max(Y, 1) + X rem max(Y, 1), H is msb(X + 1).
k(P, E, M) :- P is pi, E is e, M is max_tagged_integer.
n(X, Y) :- f(X), Y is -X.
fl(Y) :- i(X), Y is float(X) / 4.
"""


@pytest.mark.parametrize("device", DEVICES)
def test_functions_agree_with_reference(device):
    ref = evaluate(parse(FUNCS))
    e = Engine(FUNCS, device=device)
    e.run()
    for p in ("u", "w", "b", "k", "n", "fl"):
        assert e.tuples(p) == {tuple(t) for t in ref[p]}, p
    # transcendental functions: float32 libraries differ in the last place
    got, want = sorted(e.tuples("t")), sorted(tuple(t) for t in ref["t"])
    assert len(got) == len(want) and all(math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-6)
                                         for g, w in zip(got, want) for a, b in zip(g, w))


def test_function_values():
    src = "x.\nr(A, B, C, D, E) :- x, A is 2 ^ 10, B is 2 ** 3, C is round(2.5), D is truncate(-2.5 + 5), E is msb(1024).\n"
    (row,) = model(src, "r")
    assert row == (1024, 8.0, 3, 2, 10)
    (fail,) = [model("x.\nr(Y) :- x, Y is sqrt(-1.0).\n", "r")]
    assert fail == set()   # (not a finite float: no result)
    assert model("x.\nr(Y) :- x, Y is 2 ^ 70.\n", "r") == set()   # (beyond 2^61)
    (pi,) = model("x.\nr(Y) :- x, Y is pi.\n", "r")
    assert abs(pi[0] - math.pi) < 1e-6


def test_small_path_has_the_functions(monkeypatch):
    monkeypatch.setenv("PDL_SMALL", "1")
    src = "c(0, 1.0).\nc(J, Y) :- c(I, X), I < 300, J is I + 1, Y is sqrt(X * X + 1.0).\nlast(Y) :- c(300, Y).\n"
    e = Engine(src, device="cpu")
    e.run()
    assert e.small_steps > 0
    (y,) = e.tuples("last")
    assert abs(y[0] - math.sqrt(301)) < 1e-3


# ---------------------------------------------------------------- unknown procedures
def test_unknown_procedure_is_an_error():
    with pytest.raises(UnknownPredicate, match="Unknown procedure: c/1"):
        Engine("a(1).\nb(X) :- a(X), c(X).\n", device="cpu", unknown="error").run()


def test_dynamic_and_fed_predicates_are_known():
    assert model(":- dynamic c/1.\na(1).\nb(X) :- a(X), \\+ c(X).\n", "b", unknown="error") == {(1,)}
    e = Engine("b(X) :- a(X).\n", device="cpu")
    e.add_facts("a", [(1,)])
    e.run()
    assert e.tuples("b") == {(1,)}
    assert model("b(X) :- a(X).\n", "b") == set()   # (the API's default: facts may come later)


# ---------------------------------------------------------------- the converter
def test_migrate():
    old = ("r(S) :- a(X, Y), S = X - Y.\nn(I1) :- s(I), I = I1 - 1.\np(X + 1) :- q(X).\nsize(3 + 4).\n"
           "c(N) :- M = sum(1 : e(_)), M + 1 = N.\nf(X) :- a(X, Y), X != Y + 1, Z = f(Y).\n")
    new, k = migrate_text(old)
    assert new == ("r(S) :- a(X, Y), S is X - Y.\nn(I1) :- s(I), I is I1 - 1.\np(V1) :- q(X), V1 is X + 1.\n"
                   "size(V1) :- V1 is 3 + 4.\nc(N) :- M is sum(1 : e(_)), N is M + 1.\n"
                   "f(X) :- a(X, Y), X =\\= Y + 1, Z = f(Y).\n")
    assert migrate_text(new) == (new, 0)
