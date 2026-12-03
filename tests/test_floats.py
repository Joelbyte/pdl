"""Floats (signed float32) and the sum-product semiring: engine vs. the reference
evaluator (float32 arithmetic per operation, float64 sums, Kleene iteration to convergence).
Float values are compared with a relative tolerance; everything else exactly."""
import random

import pytest

from pdl import Engine, parse
from pdl.parser import ParseError
from pdl.reference import evaluate
from test_engine import DEVICES, incremental_check

FLOAT_PROGRAMS = {
    "path_probability": """
        pr(X, Y, sum(P)) :- pe(X, Y, P).
        pr(X, Z, sum(P)) :- pr(X, Y, P1), pe(Y, Z, P2), P is P1 * P2.
        likely(X, Y) :- pr(X, Y, P), P > 0.3.
        sure(X, Y) :- pr(X, Y, P), P >= 1.""",
    "absorption": """
        visit(X, sum(P)) :- start(X, P).
        visit(Y, sum(P)) :- visit(X, P1), t(X, Y, W), P is P1 * W.""",
    "damped_rank": """
        node(X) :- t(X, _, _).
        node(Y) :- t(_, Y, _).
        rank(Y, sum(P)) :- node(Y), P = 0.15.
        rank(Y, sum(P)) :- rank(X, P1), t(X, Y, W), P is 0.85 * P1 * W.
        top(Y) :- rank(Y, P), P > 0.4.""",
    "shortest_float": """
        dist(X, Y, min(D)) :- fe(X, Y, D).
        dist(X, Z, min(D)) :- dist(X, Y, D1), fe(Y, Z, D2), D is D1 + D2.""",
    "viterbi": """
        best(X, Y, max(P)) :- t(X, Y, P).
        best(X, Z, max(P)) :- best(X, Y, P1), t(Y, Z, P2), P is P1 * P2.""",
    "mixed_arithmetic": """
        scaled(X, Y, S) :- pe(X, Y, P), S is P * 2 + 0.5.
        capped(X, Y, C) :- pe(X, Y, P), C is min(P, 0.5).
        heavy(X, Y) :- fe(X, Y, D), D + 1 > 3.
        weight(X, sum(W)) :- fe(X, _, W).
        ratio(X, Y, R) :- pe(X, Y, P), fe(X, Y, D), R is P * D.""",
    "probability_trees": """
        pp(X, Y, sum(P)) :- pe(X, Y, P).
        pp(X, Z, sum(P)) :- pp(X, Y, P1), pp(Y, Z, P2), P is P1 * P2.""",
    "float_filters": """
        strong(X, Y) :- t(X, Y, W), W > 0.2.
        two(X, Z) :- t(X, Y, W1), t(Y, Z, W2), W1 * W2 > 0.05.
        light(X) :- t(X, _, W), W < 1, \\+ strong(X, X).""",
    "facts_in_program": """
        pe(0, 1, 0.5). pe(1, 2, 0.25). pe(0, 2, 1.5e-1).
        pr(X, Y, sum(P)) :- pe(X, Y, P).
        pr(X, Z, sum(P)) :- pr(X, Y, P1), pe(Y, Z, P2), P is P1 * P2.""",
}


def float_edb(rng, n=18, m=40, strings=False):
    node = (lambda i: f"n{i}") if strings else (lambda i: i)
    dag = set()
    while len(dag) < m:
        a, b = rng.randrange(n), rng.randrange(n)
        if a < b:
            dag.add((a, b))
    pe = {(node(a), node(b), round(rng.uniform(0.05, 1.0), 3)) for a, b in dag}
    fe = {(node(a), node(b), round(rng.uniform(0.1, 5.0), 3)) for a, b in dag}
    # a cyclic substochastic transition relation: out-weights of each node sum to <= 0.9
    t = set()
    for a in range(n):
        succ = rng.sample(range(n), 3)
        ws = [rng.random() for _ in succ]
        scale = rng.uniform(0.3, 0.9) / sum(ws)
        t |= {(node(a), node(b), round(w * scale, 4)) for b, w in zip(succ, ws)}
    return {"pe": pe, "fe": fe, "t": t, "start": {(node(0), 1.0)}}


def approx_equal(got: set, want: set, rtol):
    """Tuples equal up to float values (relative tolerance), matched by their other columns."""
    def split(rows):
        out = {}
        for r in rows:
            key = tuple(v for v in r if not isinstance(v, float))
            out.setdefault(key, []).append(sorted(float(v) for v in r if isinstance(v, float)))
        return {k: sorted(v) for k, v in out.items()}

    g, w = split(got), split(want)
    if g.keys() != w.keys():
        return False
    for k in g:
        if len(g[k]) != len(w[k]):
            return False
        for a, b in zip(g[k], w[k]):
            if any(abs(x - y) > rtol * max(abs(y), 1e-6) for x, y in zip(a, b)):
                return False
    return True


def fcheck(src, edb, device, rtol=1e-4, **kw):
    prog = parse(src)
    used = {l.pred if hasattr(l, "pred") else l.atom.pred for r in prog.rules for l in r.body if not hasattr(l, "op")}
    edb = {p: rows for p, rows in edb.items() if p in used}
    expected = evaluate(prog, edb, max_iterations=100000)
    if device == "mps-unfused":
        device, kw = "mps", {**kw, "fused": False, "hybrid": False}
    elif device == "mps-host":
        device, kw = "mps", {**kw, "resident": False, "hybrid": False}
    eng = Engine(prog, device=device, tolerance=1e-7, **kw)
    for p, rows in edb.items():
        eng.add_facts(p, sorted(rows, key=repr))
    eng.run()
    for p in {r.head.pred for r in prog.rules}:
        assert approx_equal(eng.tuples(p), expected.get(p, set()), rtol), f"mismatch in {p}"
    return eng


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(FLOAT_PROGRAMS))
@pytest.mark.parametrize("seed", range(3))
def test_float_programs(name, seed, device):
    fcheck(FLOAT_PROGRAMS[name], float_edb(random.Random(seed)), device, rtol=1e-3)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", ["path_probability", "absorption", "viterbi"])
def test_floats_with_string_nodes(name, device):
    fcheck(FLOAT_PROGRAMS[name], float_edb(random.Random(11), strings=True), device, rtol=1e-3)


@pytest.mark.parametrize("device", DEVICES)
def test_floats_unpackable_keys(device):
    fcheck(FLOAT_PROGRAMS["path_probability"], float_edb(random.Random(2)), device, rtol=1e-3, max_pack_bits=8)


def test_absorption_matches_linear_solve():
    """visit = start + visit·T is a linear system: compare with numpy's solve."""
    import numpy as np
    rng = random.Random(4)
    edb = float_edb(rng, n=30)
    eng = Engine(FLOAT_PROGRAMS["absorption"], tolerance=1e-7)
    for p in ("t", "start"):
        eng.add_facts(p, sorted(edb[p]))
    eng.run()
    T = np.zeros((30, 30))
    for a, b, w in edb["t"]:
        T[a, b] += w
    s = np.zeros(30)
    s[0] = 1.0
    x = np.linalg.solve(np.eye(30) - T.T, s)
    got = {y: p for y, p in eng.tuples("visit")}
    assert all(abs(got.get(i, 0.0) - x[i]) <= 1e-4 * max(x[i], 1e-3) for i in range(30))


def test_divergence_is_reported():
    src = FLOAT_PROGRAMS["absorption"]
    eng = Engine(src, max_iterations=500)
    eng.add_facts("start", [(0, 1.0)])
    eng.add_facts("t", [(0, 1, 1.5), (1, 0, 1.5)])  # spectral radius 1.5: the sums grow without bound
    with pytest.raises((RuntimeError, OverflowError)):
        eng.run()


def test_float_literals_and_encoding():
    eng = Engine('v(0.5). v(2). v(1.5e-1). v("x"). v(3.0).\nf(X) :- v(X), X > 0.2.\ng(X) :- v(X), X = 3.').run()
    assert eng.tuples("f") == {(0.5,), (2,), (3.0,)}   # numeric across int / float
    assert eng.tuples("g") == set()                     # '=' is structural: 3.0 is not 3
    assert parse("p(X) :- q(X), X > -0.5.")   # floats are signed
    assert parse("p(X) :- q(X), X > -5.")     # and so are integers


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", ["path_probability", "shortest_float", "mixed_arithmetic"])
def test_float_incremental_updates(name, device):
    rng = random.Random(1)
    import test_engine
    orig = test_engine.evaluate
    test_engine.evaluate = lambda prog, have: evaluate(prog, have, max_iterations=100000)
    try:
        # incremental_check compares exactly: integer-valued float inputs keep sums exact
        edb = float_edb(rng)
        edb = {p: {(*r[:-1], float(int(r[-1] * 8))) if isinstance(r[-1], float) else r for r in rows}
               for p, rows in edb.items()}
        incremental_check(FLOAT_PROGRAMS[name], edb, device, rng)
    finally:
        test_engine.evaluate = orig


RESIDENT_FLOAT = ["path_probability", "absorption", "damped_rank", "probability_trees", "float_filters",
                  "facts_in_program"]


def test_float_programs_run_resident():
    """Sum-product strata and rules that only read floats run in the GPU-resident loop."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    for name in RESIDENT_FLOAT:
        eng = fcheck(FLOAT_PROGRAMS[name], float_edb(random.Random(0)), "mps", rtol=1e-3, hybrid=False)
        assert eng.resident_strata == len(eng.stats), (name, eng.resident_strata, len(eng.stats))


@pytest.mark.parametrize("name", RESIDENT_FLOAT)
@pytest.mark.parametrize("seed", range(3))
def test_resident_floats_tiny_buffers(name, seed):
    """16-entry buffers: halts, rehashes and smaller pieces in float mode."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    import pdl.engine as E
    orig, seen = E.Engine.__init__, {}

    def small(self, *a, **k):
        orig(self, *a, **k)
        self.resident_small_buffers = True
        self.resident_ccap_max = 64
        self.hybrid = False   # (small inputs: kept on the GPU, in the resident loop)
        seen["e"] = self

    E.Engine.__init__ = small
    try:
        fcheck(FLOAT_PROGRAMS[name], float_edb(random.Random(seed), n=30, m=90), "mps", rtol=1e-3)
    finally:
        E.Engine.__init__ = orig
    e = seen["e"]
    # the sum stratum runs resident; a later stratum reading its floats may not (when they
    # have more distinct values than the key width can rank-encode)
    assert e.resident_strata >= 1
    if name in ("path_probability", "probability_trees"):
        assert e.resident_info["rollbacks"] > 0


def test_resident_float_divergence():
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    eng = Engine(FLOAT_PROGRAMS["absorption"], device="mps", max_iterations=500)
    eng.add_facts("start", [(0, 1.0)])
    eng.add_facts("t", [(0, 1, 1.5), (1, 0, 1.5)])
    with pytest.raises((RuntimeError, OverflowError)):
        eng.run()


def test_int_and_float_constants_are_not_confused_across_programs():
    # (0 == 0.0 in Python: nothing computed for one program's D = 0.0 may serve another's D = 0)
    from pdl import Engine
    f = Engine("d(min(D)) :- s(X), D is 0.0 + X.\ns(1).\n", device="cpu")
    f.run()
    i = Engine("d(min(D)) :- s(X), D is 0 + X.\ns(1).\n", device="cpu")
    i.run()
    (v,), = i.tuples("d")
    assert v == 1 and isinstance(v, int)


SIGNED = """
v(1, -1.5). v(2, 2.0). v(3, 0.25). v(4, -0.0). v(5, -3.0e2). w(1, 3). w(2, 0). w(3, 4).
d(I, D) :- v(I, A), D is A - 1.0.
q(I, Q) :- v(I, A), w(I, B), Q is A / B.
r(I, R) :- w(I, B), R is 7 / 2 + B.
lo(min(A)) :- v(_, A).
hi(max(A)) :- v(_, A).
s(sum(A)) :- v(_, A).
neg(I) :- v(I, A), A < 0.
under(I) :- v(I, A), A < -1.0.
m(I, M) :- v(I, A), M is A * -2.0.
mean(I, M) :- s(S), v(I, _), M is S / 5.
"""


def _signed_engine(src, device, **kw):
    if device == "mps-unfused":
        device, kw = "mps", {**kw, "fused": False, "hybrid": False}
    elif device == "mps-host":
        device, kw = "mps", {**kw, "resident": False, "hybrid": False}
    return Engine(src, device=device, **kw)


@pytest.mark.parametrize("device", DEVICES)
def test_signed_floats_and_division(device):
    """Floats are signed (float32): subtraction may go below zero, / divides (always giving a
    float; by zero fails), min / max and comparisons order negative floats, sums add them."""
    want = evaluate(parse(SIGNED))
    eng = _signed_engine(SIGNED, device)
    eng.run()
    for p in ["d", "q", "r", "lo", "hi", "s", "neg", "under", "m", "mean"]:
        assert approx_equal(eng.tuples(p), want.get(p, set()), 1e-6), p
    assert eng.tuples("q") == {(1, -0.5), (3, 0.0625)} and eng.tuples("r") == {(1, 6.5), (2, 3.5), (3, 7.5)}
    assert eng.tuples("lo") == {(-300.0,)} and eng.tuples("under") == {(1,), (5,)}
    assert (4, 0.0) in eng.tuples("v")   # (-0.0 is 0.0)


@pytest.mark.parametrize("device", DEVICES)
def test_signed_sum_product_and_columns(device):
    """Sums of signed terms (also in the resident loop's float tables), and signed float
    columns in and out."""
    import numpy as np
    src = "t(X, sum(P)) :- e(X, Y, W), n(Y, V), P is W * V.\nn(Y, V) :- m(Y, V).\n"
    eng = _signed_engine(src, device)
    eng.set_columns("e", [np.array([0, 0, 1, 1]), np.array([0, 1, 0, 1]), np.array([1.0, -2.0, 0.5, 0.5], np.float32)])
    eng.set_columns("m", [np.array([0, 1]), np.array([-1.5, 4.0], np.float32)])
    eng.run()
    assert eng.tuples("t") == {(0, -9.5), (1, 1.25)}
    x, tot = eng.columns("t")
    assert sorted(zip(x.tolist(), tot.tolist())) == [(0, -9.5), (1, 1.25)]


@pytest.mark.parametrize("device", DEVICES)
def test_arithmetic_trees_keep_integer_semantics(device):
    """A whole arithmetic term is evaluated at once (leaves decoded once): integer operations
    inside it stay integer (I - 1 is -1 for I = 0), float ones float32, as one at a time."""
    src = """d(0, 2.0). d(1, 2.0). d(2, 0.5). d(3, -1.0).
    a(I, V) :- d(I, F), V is (I - 1) * F + 1.
    b(I, V) :- d(I, F), V is (I - 1.0) * F / 2 + max(F, 0.0).
    c(I, V) :- d(I, F), V is F * F * F - 1 / F."""
    want = evaluate(parse(src))
    eng = _signed_engine(src, device)
    eng.run()
    for p in "abc":
        assert approx_equal(eng.tuples(p), want.get(p, set()), 1e-6), p
    assert {i for i, _ in eng.tuples("a")} == {0, 1, 2, 3}          # (I - 1 is -1 for I = 0)
