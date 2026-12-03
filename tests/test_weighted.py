"""Weighted constraints (semiring values per assignment of finite-domain constraints) against a
grounding oracle: the same program with every constrained variable over dom(0..D-1) and
constrained atoms written as plain ones — evaluated by the ordinary engine (aggregates over
ground tuples). Every (key, assignment, value) must agree, on every evaluation path."""
import random

import pytest

from pdl import Engine, parse
from pdl.parser import Agg, Atom, Cmp, Neg, ParseError, Rule, Var
from test_engine import DEVICES

D = 12  # fd_size: constrained variables range over 0..D-1

PROGRAMS = {
    # (max, +): the knapsack DP, one table per item
    "knapsack": """
        best(I ; W, max(V)) :- start(I), W = 0, V = 0.
        best(I ; W, max(V)) :- item(I, _, _), I0 is I - 1, best(I0 ; W, V).
        best(I ; W, max(V)) :- item(I, WI, VI), I0 is I - 1, best(I0 ; W0, V0), W is W0 + WI, V is V0 + VI.
        opt(max(V)) :- last(I), best(I ; W, V).
        rich(I ; W) :- best(I ; W, V), V >= 12.""",
    # (min, +) with no ground key: change making
    "change": """
        mc(; A, min(K)) :- A = 0, K = 0.
        mc(; A, min(K)) :- mc(; A0, K0), coin(C), A is A0 + C, K is K0 + 1.
        fewest(min(K)) :- mc(; A, K), A = 7.""",
    # counting: subsets per weight (the counting semiring), and solutions by projection
    "counting": """
        ways(I ; W, sum(N)) :- start(I), W = 0, N = 1.
        ways(I ; W, sum(N)) :- item(I, _, _), I0 is I - 1, ways(I0 ; W, N).
        ways(I ; W, sum(N)) :- item(I, WI, _), I0 is I - 1, ways(I0 ; W0, N), W is W0 + WI.
        total(I, sum(N)) :- ways(I ; W, N).
        pairs(; S, sum(N)) :- pick(K1 ; X), pick(K2 ; Y), K1 != K2, S is X + Y, N = 1.
        pick(K ; X) :- span(K, Lo, Hi), X >= Lo, X <= Hi.
        solutions(K, sum(N)) :- pick(K ; X), N = 1.""",
    # a value that depends on constrained variables: a window DP (independent set, width 2)
    "window": """
        mis(I ; A, B, max(K)) :- start(I), A = 0, B = 0, K = 0.
        mis(I ; B, C, max(K)) :- mis(I0 ; A, B, K0), vert(I, E1, E2), I0 is I - 1, C <= 1,
                                 C + E1 * B <= 1, C + E2 * A <= 1, K is K0 + C.
        size(max(K)) :- last(I), mis(I ; A, B, K).""",
    # products of values (nonlinear in the weighted atom), and value filters
    "nonlinear": """
        val(K ; X, max(V)) :- span(K, Lo, Hi), X >= Lo, X <= Hi, V is X + 1.
        pair(; X, Y, max(V)) :- val(K1 ; X, V1), val(K2 ; Y, V2), K1 != K2, X + Y <= 10, V is V1 * V2.
        big(; X) :- pair(; X, Y, V), V >= 30.""",
    # a cyclic key graph, (min, +): fewest hops per budget (Gauss-Seidel rounds on the GPU)
    "cyclic_min": """
        hops(X ; B, min(C)) :- src(X), B = 0, C = 0.
        hops(Y ; B, min(C)) :- hops(X ; B0, C0), g(X, Y, W), B is B0 + W, C is C0 + 1.
        reach(Y, min(C)) :- hops(Y ; B, C).""",
    # a cyclic key graph, counting: walks per length (finite: lengths stay in the domain)
    "cyclic_count": """
        walks(X ; L, sum(N)) :- src(X), L = 0, N = 1.
        walks(Y ; L, sum(N)) :- walks(X ; L0, N), g(X, Y, _), L is L0 + 1.
        total(X, sum(N)) :- walks(X ; L, N).""",
    # two weighted predicates in one stratum (mutual recursion), counting
    "mutual": """
        ev(I ; S, sum(N)) :- start(I), S = 0, N = 1.
        ev(I ; S, sum(N)) :- od(I0 ; S0, N), item(I, W, _), I0 is I - 1, S is S0 + W.
        od(I ; S, sum(N)) :- ev(I0 ; S, N), item(I, _, _), I0 is I - 1.
        od(I ; S, sum(N)) :- ev(I0 ; S0, N), item(I, W, _), I0 is I - 1, S is S0 + 1.
        both(I, sum(N)) :- ev(I ; S, N).""",
    # a key only the recursive atom binds: the skeleton itself is recursive (and a cycle)
    "self_key": """
        acc(K ; X, max(V)) :- span(K, Lo, _), X = Lo, V = 1.
        acc(K ; X, max(V)) :- acc(K ; X0, V0), X is X0 + 1, V is V0 + X.
        seed(; X, max(V)) :- X = 2, V = 7.
        top(K, max(V)) :- acc(K ; X, V).""",
    # a head key computed by arithmetic: the GPU tables decline (the tensor path evaluates it)
    "arith_key": """
        cnt(I ; X, max(V)) :- start(I), X = 0, V = 0.
        cnt(J ; X, max(V)) :- cnt(I ; X0, V0), step(I), J is I + 1, X is X0 + 1, V is V0 + J.""",
}


def edb(rng):
    items = [(i + 1, rng.randrange(1, 5), rng.randrange(1, 9)) for i in range(5)]
    span = {(f"k{i}", lo, min(D - 1, lo + rng.randrange(0, 4))) for i, lo in enumerate(rng.sample(range(D - 2), 3))}
    vert = [(i, rng.randrange(2), rng.randrange(2)) for i in range(1, 7)]
    g = {(rng.randrange(6), rng.randrange(6), rng.randrange(1, 4)) for _ in range(9)} | {(0, 1, 1), (1, 0, 2)}
    return {"start": {(0,)}, "item": set(items), "last": {(5,)}, "coin": {(c,) for c in rng.sample(range(1, 6), 2)},
            "span": span, "vert": {(i, a, b) for i, a, b in vert}, "g": g, "src": {(0,)},
            "step": {(i,) for i in range(4)}}


def _weighted(src):
    return {r.head.pred for r in parse(src).rules if r.head.split is not None and isinstance(r.head.args[-1], Agg)}


def grounded(src):
    """Constrained atoms as plain ones; every constrained position's variable over dom(0..D-1)."""
    W = _weighted(src)
    out = [f"dom({i})." for i in range(D)]
    for r in parse(src).rules:
        atoms = [r.head] + [l for l in r.body if isinstance(l, Atom)]
        ground = {t.name for a in atoms[1:] for t in (a.args if a.split is None else a.args[:a.split])
                  if isinstance(t, Var)}
        cons = []
        for a in atoms:
            if a.split is None:
                continue
            last = len(a.args) - (a.pred in W)
            for t in a.args[a.split:last]:
                if isinstance(t, Var) and t.name not in ground and t.name not in cons and not t.name.startswith("_#"):
                    cons.append(t.name)
        body = [Atom("dom", (Var(v),)) for v in cons]
        for l in r.body:
            body.append(Atom(l.pred, l.args) if isinstance(l, Atom) else Neg(Atom(l.atom.pred, l.atom.args))
                        if isinstance(l, Neg) else l)
        out.append(str(Rule(Atom(r.head.pred, r.head.args), body)))
    return "\n".join(out)


def wcheck(src, facts, device):
    dev, kw = (device, {}) if device in ("cpu", "mps") else \
        ("mps", {"fused": False, "hybrid": False} if device == "mps-unfused" else {"resident": False, "hybrid": False})
    eng = Engine(src, device=dev, domain="fd", fd_size=D, **kw)
    ref = Engine(grounded(src), device="cpu")
    used = {a.pred for r in parse(src).rules for a in r.body if isinstance(a, Atom)}
    for p, rows in facts.items():
        if p in used:
            eng.add_facts(p, sorted(rows, key=repr))
            ref.add_facts(p, sorted(rows, key=repr))
    eng.run()
    ref.run()
    for p in {r.head.pred for r in parse(src).rules}:
        assert eng.solutions(p, 0, D - 1) == ref.tuples(p), f"mismatch in {p}"
    return eng


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(PROGRAMS))
@pytest.mark.parametrize("seed", range(3))
def test_weighted_programs(name, seed, device):
    wcheck(PROGRAMS[name], edb(random.Random(seed)), device)


@pytest.mark.skipif("mps" not in DEVICES, reason="no MPS")
@pytest.mark.parametrize("mode", ["fused", "grid", "inner"])
@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_gpu_tables(name, mode, monkeypatch):
    """Weighted strata run as GPU tables (fused levels / one launch per level / dropped
    variables reduced inside threads), and agree."""
    from pdl import wgpu
    if mode == "grid":
        monkeypatch.setattr(wgpu, "FUSE_WORK", 0)
    if mode == "inner":
        monkeypatch.setattr(wgpu, "INNER_THREADS", 1)
    eng = wcheck(PROGRAMS[name], edb(random.Random(11)), "mps")
    assert eng.weighted_gpu_strata == (0 if name == "arith_key" else len(eng.weighted_gpu_info)) and \
        (name == "arith_key" or eng.weighted_gpu_strata >= 1)
    info = {tuple(i["preds"]): i for i in eng.weighted_gpu_info}
    if name == "knapsack":  # a chain of keys: one level per item, no cyclic block
        assert info[("best",)]["levels"] == 6 and not info[("best",)]["cyclic"]
    if name.startswith("cyclic") or name == "change":
        assert any(i["cyclic"] for i in info.values())


def test_one_table_per_key():
    """A layer of the knapsack DP is one tuple (its table), not one tuple per weight."""
    eng = wcheck(PROGRAMS["knapsack"], edb(random.Random(0)), "cpu")
    assert eng.size("best") == 6


def test_body_aggregate_over_weighted_atoms():
    src = PROGRAMS["knapsack"] + """
        top(I, V) :- item(I, _, _), V is max(X : best(I ; W, X))."""
    eng = Engine(src, device="cpu", domain="fd", fd_size=D)
    facts = edb(random.Random(1))
    for p in ("start", "item", "last"):
        eng.add_facts(p, sorted(facts[p]))
    eng.run()
    vals = eng.weighted_values("best")
    for i, v in eng.tuples("top"):
        assert v == max(x for (k, w), x in vals.items() if k == i)


def test_weighted_needs_finite_domains():
    with pytest.raises(ValueError):
        Engine(PROGRAMS["knapsack"], domain="dbm")


def test_aggregate_must_be_last():
    with pytest.raises(ParseError):
        parse("p(K ; max(V), X) :- q(K ; X), V = 1.")


FLOAT_SRC = """
    walk(I ; S, sum(P)) :- start(I), S = 0, P = 1.0.
    walk(I ; S, sum(P)) :- stay(I, Q), I0 is I - 1, walk(I0 ; S, P0), P is P0 * Q.
    walk(I ; S, sum(P)) :- move(I, Q), I0 is I - 1, walk(I0 ; S0, P0), S is S0 + 1, P is P0 * Q.
    mass(I, sum(P)) :- walk(I ; S, P)."""


@pytest.mark.parametrize("device", DEVICES)
def test_float_sum_product(device):
    """Probabilities per assignment (float32 sum-product), against the ground program."""
    rng = random.Random(3)
    facts = {"start": {(0,)}, "stay": set(), "move": set()}
    for i in range(1, 8):
        q = round(rng.uniform(0.1, 0.9), 2)
        facts["stay"].add((i, round(1 - q, 2)))
        facts["move"].add((i, q))
    dev, kw = (device, {}) if device in ("cpu", "mps") else \
        ("mps", {"fused": False, "hybrid": False} if device == "mps-unfused" else {"resident": False, "hybrid": False})
    eng = Engine(FLOAT_SRC, device=dev, domain="fd", fd_size=D, **kw)
    ref = Engine(grounded(FLOAT_SRC), device="cpu")
    for p, rows in facts.items():
        eng.add_facts(p, sorted(rows))
        ref.add_facts(p, sorted(rows))
    eng.run()
    ref.run()
    got = {t[:-1]: t[-1] for t in eng.solutions("walk", 0, D - 1)}
    want = {t[:-1]: t[-1] for t in ref.tuples("walk")}
    assert got.keys() == want.keys()
    assert all(abs(got[k] - want[k]) <= 1e-5 * max(1.0, want[k]) for k in want)
    mass = eng.tuples("mass")
    assert {i for i, _ in mass} == set(range(8))
    for i, m in mass:  # a probability distribution over S at every step
        assert abs(m - 1.0) < 1e-4
    if device == "mps":  # (float accumulators on the GPU tables)
        assert eng.weighted_gpu_strata == 1
