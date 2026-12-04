"""Dense rules compiled into Metal kernels (pdl/dense_kernel.py): on MPS, a counting predicate's
rules over tables run as one kernel, a thread a cell - and give what the dense path's tensor
operations give (PDL_DENSE_KERNELS=0), run after run, as a simulation steps."""
import random

import pytest
import torch

from pdl import Engine
import pdl.dense_kernel as K

pytestmark = pytest.mark.skipif(not (torch.backends.mps.is_available() and hasattr(torch.mps, "compile_shader")),
                                reason="Metal kernels need MPS")

W, H = 48, 40

BOARD = """
:- dynamic wall/2, src/3, heat/3, lamp/3, scale/1.
dig(0). dig(1). dig(2). dig(3). dig(4). dig(5). dig(6). dig(7).
cx(X) :- dig(A), dig(B), X is 8 * A + B, X < %d.
cy(Y) :- dig(A), dig(B), Y is 8 * A + B, Y < %d.
floor(X, Y) :- cx(X), cy(Y), \\+ wall(X, Y).
""" % (W, H)

PROGRAMS = {
    # a stencil: four shifted copies, a cell's own share, sparse sources added
    "stencil": BOARD + """
        :- table around(_, _, sum).
        around(X, Y, T) :- heat(A, Y, T), X is A + 1, floor(X, Y).
        around(X, Y, T) :- heat(A, Y, T), X is A - 1, floor(X, Y).
        around(X, Y, T) :- heat(X, B, T), Y is B + 1, floor(X, Y).
        around(X, Y, T) :- heat(X, B, T), Y is B - 1, floor(X, Y).
        keep(0.6). spread(0.09).
        :- table heat1(_, _, sum).
        heat1(X, Y, V) :- heat(X, Y, T), floor(X, Y), keep(K), V is T * K.
        heat1(X, Y, V) :- around(X, Y, S), spread(P), V is S * P.
        heat1(X, Y, V) :- src(X, Y, V).
        """,
    # every cell lit by every lamp (looped over), within a radius; a negation; a constant key
    "lights": BOARD + """
        :- table light(_, _, sum).
        light(X, Y, V) :- floor(X, Y), lamp(LX, LY, P), \\+ wall(X, Y), DX is X - LX, DY is Y - LY,
            D2 is DX * DX + DY * DY, D2 < 300, V is P * exp(-D2 / 40.0) / (1 + sqrt(D2)).
        :- table row7(_, sum).
        row7(X, V) :- light(X, 7, L), V is L * 2.
        """,
    # integer division and remainder by a variable (a zero: that derivation fails), min, max, abs
    "arith": BOARD + """
        step(3). step(0). step(5).
        :- table div(_, _, sum).
        div(X, Y, V) :- floor(X, Y), step(S), Q is X // S, R is Y mod S, V is float(Q - R) + 0.5.
        :- table m(_, _, sum).
        m(X, Y, V) :- floor(X, Y), V is max(abs(X - 20), min(Y, 9)) * 0.25.
        """,
    # a gather: each coarse cell reads its fine cell (keys computed, not offsets)
    "gather": BOARD + """
        gx(X) :- dig(X), X < 6.
        gy(Y) :- dig(Y), Y < 5.
        scale(8).
        :- table fine(_, _, sum).
        fine(X, Y, V) :- floor(X, Y), V is X * 0.5 + Y.
        :- table coarse(_, _, sum).
        coarse(GX, GY, T) :- gx(GX), gy(GY), scale(F), X is GX * F + F // 2, Y is GY * F + F // 2, fine(X, Y, T).
        """,
}

CHECK = {"stencil": ["around", "heat1"], "lights": ["light", "row7"], "arith": ["div", "m"], "gather": ["fine", "coarse"]}


def steps(src, kernels, monkeypatch, n=6):
    monkeypatch.setenv("PDL_DENSE_KERNELS", "1" if kernels else "0")
    rng = random.Random(11)
    e = Engine(src, device="mps", hybrid=False)   # (small boards: else placed on the CPU, where no kernel runs)
    e.set_facts("wall", sorted({(rng.randrange(W), rng.randrange(H)) for _ in range(150)}))
    e.set_facts("heat", [(x, y, 1.0 + (x * 7 + y) % 5) for x in range(10, 30) for y in range(8, 30)])
    out = []
    for k in range(n):
        e.set_facts("src", [(rng.randrange(W), rng.randrange(H), 4.0) for _ in range(3)])
        e.set_facts("lamp", [(rng.randrange(W), rng.randrange(H), 2.0 + j) for j in range(1 + k % 4)])
        e.run()
        out.append({p: {t[:-1]: t[-1] for t in e.tuples(p)} for p in e.arity})
        if "heat1" in e.arity:
            e.carry({"heat": "heat1"})
    return out


def close(a, b):
    return a.keys() == b.keys() and all(abs(a[k] - b[k]) <= 1e-4 * max(1.0, abs(b[k])) for k in a)


@pytest.mark.parametrize("name", PROGRAMS)
def test_kernels_as_the_dense_path(name, monkeypatch):
    before = K.stats["launches"]
    got = steps(PROGRAMS[name], True, monkeypatch)
    launched = K.stats["launches"] - before
    want = steps(PROGRAMS[name], False, monkeypatch)
    assert launched > 0, "no kernel ran"
    for k, (a, b) in enumerate(zip(got, want)):
        for p in CHECK[name]:
            assert a[p], (name, p, "empty")
            assert close(a[p], b[p]), (name, k, p)


def test_rush_step_runs_as_kernels(monkeypatch):
    """Ember Rush's heat and light on MPS: its counting predicates as kernels, the state a table."""
    from pathlib import Path
    monkeypatch.setenv("PDL_DENSE_KERNELS", "1")
    src = (Path(__file__).resolve().parents[1] / "examples" / "games" / "rush" / "rush.lp").read_text()
    e = Engine(src, device="mps", hybrid=False)   # (small boards: else placed on the CPU, where no kernel runs)
    e.set_facts("size", [(40, 24)])
    e.set_facts("scale", [(2,)])
    e.set_facts("wall", [(x, y) for x in range(40) for y in range(24) if x in (0, 39) or y in (0, 23)])
    e.set_facts("heat", [], arity=3)
    rules0 = K.stats["rules"]
    for k in range(4):
        e.set_facts("src", [(21 + 2 * k, 13, 6.0)])
        e.set_facts("lamp", [(21, 13, 8.0), (41, 25, 3.0)])
        e.run()
        e.carry({"heat": "heat1"})
    assert K.stats["rules"] - rules0 >= 4 * 8   # (around 4, heat1 4, coarse, light, lit - each step)
    assert e.rels["heat"].dense is not None and len(e.tuples("lit")) > 0 and len(e.tuples("coarse")) > 0
