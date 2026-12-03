"""Signed integers (step 3 of the Prolog compatibility plan): integers are -2^61 <= n < 2^61.
An integer n has id 2(n + off), with off 0 until a negative integer appears; then the run
starts over with a larger offset (Engine._rebias), on the tensor path. Every evaluator must
agree: the kernels (which report a negative result), the tensor path, the small path, and
the reference."""
import io

import numpy as np
import pytest
import torch

from pdl import Engine, repl
from pdl.parser import parse
from pdl.reference import evaluate

MODES = {"cpu": ("cpu", {})}
if torch.backends.mps.is_available():
    MODES.update({"mps": ("mps", {}), "mps-host": ("mps", {"resident": False}),
                  "mps-unfused": ("mps", {"fused": False, "resident": False})})


def run(src, mode="cpu", **kw):
    device, opts = MODES[mode]
    e = Engine(src, device=device, **{**opts, **kw})
    e.run()
    return e


PROGRAMS = {
    "subtraction": "a(5). a(3). b(Y) :- a(X), Y is X - 4.",
    "literals": "t(-3). t(-1). t(4).\ns(X, Y) :- t(X), t(Y), X < Y.\nm(Z) :- t(X), Z is X mod 3.\n"
                "q(Z) :- t(X), Z is X // 2.\nr(Z) :- t(X), Z is X rem 2.\nd(Z) :- t(X), Z is X div 2.\n"
                "u(Z) :- t(X), Z is -X.\nab(Z) :- t(X), Z is abs(X) * sign(X).\n",
    "countdown": "p(0). p(N) :- p(M), N is M - 3, N > -3000.\nlo(min(N)) :- p(N).\nhi(max(N)) :- p(N).\n",
    "joins": "e(1, 2). e(2, 3). e(3, 1).\nd(X, 0) :- e(X, _).\nd(Y, K) :- d(X, J), e(X, Y), K is J - 1, K >= -6.\n"
             "far(X) :- d(X, K), K =< -5.\n",
    "comparisons": "v(-2). v(0). v(2).\nlt(X) :- v(X), X < 0.\nneq(X) :- v(X), X =\\= -2.\nz(X) :- v(X), X =:= 0.\n",
}


@pytest.mark.parametrize("mode", sorted(MODES))
@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_agrees_with_reference(name, mode):
    src = PROGRAMS[name]
    ref = evaluate(parse(src))
    e = run(src, mode)
    for p in ref:
        if not p.startswith("_") and "__" not in p and "#" not in p:
            assert e.tuples(p) == {tuple(t) for t in ref[p]}, (name, mode, p)
    assert e.symbols.off > 0


def test_values():
    e = run(PROGRAMS["literals"])
    assert e.tuples("m") == {(0,), (2,), (1,)}             # mod: the divisor's sign
    assert e.tuples("q") == {(-1,), (0,), (2,)}            # //: toward zero
    assert e.tuples("d") == {(-2,), (-1,), (2,)}           # div: rounding down
    assert e.tuples("r") == {(-1,), (0,)}                  # rem: the dividend's sign
    assert e.tuples("u") == {(3,), (1,), (-4,)}


def test_no_offset_without_negatives():
    """A program whose integers stay non-negative keeps offset 0 (the narrowest ids)."""
    e = run("p(0). p(N) :- p(M), M < 50, N is M + 1.\nq(D) :- p(X), p(Y), X > Y, D is X - Y.\n")
    assert e.symbols.off == 0 and len(e.tuples("q")) == 50


def test_sums_with_negatives():
    e = run("v(a, 3). v(a, -5). v(b, -2). v(c, 7).\ns(K, sum(V)) :- v(K, V).\nt(sum(V)) :- v(_, V).\n")
    assert e.tuples("s") == {("a", -2), ("b", -2), ("c", 7)} and e.tuples("t") == {(3,)}


def test_terms_keep_their_integers_across_a_restart():
    """Terms interned before the offset grew hold their integers still (Symbols.shift_ints)."""
    src = ("k(f(1, [2, 3])). k(g(4)). k(h(1, 2, 3, 4)).\nn(1). n(2).\n"
           "w(T, Y) :- k(T), n(X), Y is X - 2.\n")
    e = run(src)
    assert e.symbols.off > 0
    assert {str(t) for (t,) in e.tuples("k")} == {"f(1, [2, 3])", "g(4)", "h(1, 2, 3, 4)"}
    assert len(e.tuples("w")) == 6 and {y for _, y in e.tuples("w")} == {-1, 0}


def test_api_facts():
    e = Engine("b(X, Y) :- a(X), Y is X * 2.\n", device="cpu")
    e.add_ints("a", np.array([[-3], [4]]))
    e.add_facts("a", [(-10,)])
    e.run()
    assert e.tuples("b") == {(-3, -6), (4, 8), (-10, -20)}
    cols = e.columns("b")
    assert sorted(cols[0].tolist()) == [-10, -3, 4]
    e.set_facts("a", [(-1,)])
    e.run()
    assert e.tuples("b") == {(-1, -2)}


def test_demand_and_toplevel():
    s = repl.Session(out=io.StringIO(), device="cpu")
    s.user = ["n(0).", "n(N) :- n(M), M > -5, N is M - 1."]
    assert s.answers(["N"], "n(N), N < -3") == [(-5,), (-4,)]
    repl.query(s, "X is -7 * 3")
    assert "X = -21" in s.out.getvalue()


def test_weighted_sums_refuse_negatives():
    src = (":- domain(fd(4)).\npick(a ; X, sum(N)) :- X >= 1, N = 1.\n"
           "c(K, sum(N)) :- pick(K ; X, V), N = V.\nneg(Y) :- c(_, V), Y is V - 10.\n")
    with pytest.raises(ValueError, match="weighted sum"):
        run(__import__("pdl.program", fromlist=["read"]).read(src).text, domain="fd", fd_size=4)
