"""Aggregated heads (min / max, i.e. the tropical and bottleneck semirings) and arithmetic:
engine vs. the naive reference evaluator, on every device / evaluation path."""
import random

import pytest

from pdl import Engine, parse
from pdl.parser import ParseError
from pdl.reference import evaluate
from test_engine import DEVICES, check, incremental_check

AGG_PROGRAMS = {
    "apsp": """
        dist(X, Y, min(D)) :- wedge(X, Y, D).
        dist(X, Z, min(D)) :- dist(X, Y, D1), wedge(Y, Z, D2), D is D1 + D2.""",
    "apsp_doubling": """
        dist(X, Y, min(D)) :- wedge(X, Y, D).
        dist(X, Z, min(D)) :- dist(X, Y, D1), dist(Y, Z, D2), D is D1 + D2.""",
    "widest": """
        wide(X, Y, max(W)) :- wedge(X, Y, W).
        wide(X, Z, max(W)) :- wide(X, Y, W1), wedge(Y, Z, W2), W is min(W1, W2).""",
    "sssp_const": """
        sd(Y, min(D)) :- wedge(0, Y, D).
        sd(Z, min(D)) :- sd(Y, D1), wedge(Y, Z, D2), D is D1 + D2.""",
    "hops": """
        hops(X, Y, min(H)) :- wedge(X, Y, _), H = 1.
        hops(X, Z, min(H)) :- hops(X, Y, H1), wedge(Y, Z, _), H is H1 + 1.""",
    "global_and_group": """
        cheapest(min(W)) :- wedge(_, _, W).
        outmax(X, max(W)) :- wedge(X, _, W).
        heavy(X) :- outmax(X, W), cheapest(C), W > C + 5.""",
    "downstream_negation": """
        dist(X, Y, min(D)) :- wedge(X, Y, D).
        dist(X, Z, min(D)) :- dist(X, Y, D1), wedge(Y, Z, D2), D is D1 + D2.
        near(X, Y) :- dist(X, Y, D), D < 6.
        far(X, Y) :- dist(X, Y, _), \\+ near(X, Y).
        node(X) :- wedge(X, _, _).
        unreach(X, Y) :- node(X), node(Y), \\+ dist(X, Y, _).""",
    "mutual": """
        a(X, min(D)) :- wedge(X, X, D).
        a(X, min(D)) :- wedge(0, X, D).
        a(Y, min(D)) :- b(X, D1), wedge(X, Y, W), D is D1 + W.
        b(X, min(D)) :- a(X, D1), D is D1 + 1.""",
    "arith_filters": """
        pairsum(X, Y, S) :- wedge(X, Y, W), S is X * 2 + W, S < 40.
        diff(X, Y, D) :- wedge(X, Y, _), X >= Y, D is X - Y.
        mx(X, Y, M) :- wedge(X, Y, W), M is max(X, W) - min(Y, W).
        lt(X, Y) :- wedge(X, Y, W), X + W < Y * 2.""",
    "agg_facts": """
        dist(0, 3, 0).
        dist(0, 3, 50).
        dist(1, 2, 40).
        dist(X, Y, min(D)) :- wedge(X, Y, D).
        dist(X, Z, min(D)) :- dist(X, Y, D1), wedge(Y, Z, D2), D is D1 + D2.""",
    "max_bounded": """
        best(X, Y, max(S)) :- wedge(X, Y, S).
        best(X, Z, max(S)) :- best(X, Y, S1), wedge(Y, Z, S2), S is min(S1 + S2, 30).""",
}


def weighted_edb(rng, n=25, m=60, wmax=9, strings=False):
    node = (lambda i: f"n{i}") if strings else (lambda i: i)
    return {"wedge": {(node(rng.randrange(n)), node(rng.randrange(n)), rng.randrange(wmax + 1))
                      for _ in range(m)}}


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(AGG_PROGRAMS))
@pytest.mark.parametrize("seed", range(3))
def test_aggregate_programs(name, seed, device):
    check(AGG_PROGRAMS[name], weighted_edb(random.Random(seed)), device)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", ["apsp", "widest", "hops", "global_and_group"])
def test_aggregates_with_string_nodes(name, device):
    check(AGG_PROGRAMS[name], weighted_edb(random.Random(5), strings=True), device)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", ["apsp", "widest", "downstream_negation", "agg_facts"])
def test_aggregates_unpackable_keys(name, device):
    check(AGG_PROGRAMS[name], weighted_edb(random.Random(9)), device, max_pack_bits=8)


@pytest.mark.parametrize("device", DEVICES)
def test_arithmetic_widens_key_encoding(device):
    """Ids < 2^7 in the data, distances far beyond: the engine must re-run with wider keys."""
    edb = weighted_edb(random.Random(3), n=20, m=60, wmax=60)
    check(AGG_PROGRAMS["apsp"], edb, device)
    eng = Engine(AGG_PROGRAMS["apsp"], device=device.split("-")[0])
    eng.add_facts("wedge", sorted(edb["wedge"]))
    eng.run()
    big = max(d for _, _, d in eng.tuples("dist"))
    assert 2 * big < 2 ** eng.codec.B


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", ["apsp", "widest", "downstream_negation", "mutual", "arith_filters"])
@pytest.mark.parametrize("seed", range(2))
def test_aggregate_incremental_updates(name, seed, device):
    rng = random.Random(seed)
    incremental_check(AGG_PROGRAMS[name], weighted_edb(rng), device, rng)


def test_update_with_growing_arithmetic_falls_back():
    eng = Engine(AGG_PROGRAMS["apsp"])
    eng.add_facts("wedge", [(0, 1, 1), (1, 2, 1)])
    eng.run()
    eng.add_facts("wedge", [(2, 3, 1), (3, 0, 200)])
    eng.update()
    assert eng.tuples("dist") == evaluate(AGG_PROGRAMS["apsp"], {"wedge": {(0, 1, 1), (1, 2, 1), (2, 3, 1), (3, 0, 200)}})["dist"]


def test_max_iterations_guards_divergence():
    src = """cnt(X, max(D)) :- start(X), D = 0.
             cnt(Y, max(D)) :- cnt(X, D1), e(X, Y), D is D1 + 1."""
    eng = Engine(src, max_iterations=50)
    eng.add_facts("start", [(0,)])
    eng.add_facts("e", [(0, 1), (1, 0)])
    with pytest.raises(RuntimeError, match="no fixpoint"):
        eng.run()


def test_arithmetic_failure_semantics():
    """Arithmetic on strings fails the binding (no row, no error); integers are signed."""
    src = """v(1). v(5). v(abc).
             d(X, Y, D) :- v(X), v(Y), D is X - Y.
             s(X, D) :- v(X), D is X * 3 + 1.
             c(X) :- v(X), X + 1 > 4."""
    eng = Engine(src).run()
    assert eng.tuples("d") == {(1, 1, 0), (1, 5, -4), (5, 1, 4), (5, 5, 0)}
    assert eng.tuples("s") == {(1, 4), (5, 16)}
    assert eng.tuples("c") == {(5,)}


@pytest.mark.parametrize("bad", [
    "p(min(X), max(Y)) :- e(X, Y).",            # two aggregates
    "p(a, min(3)).",                             # aggregate in a fact
    "p(X, min(X)) :- e(X, Y).",                  # aggregated variable twice in the head
    "p(X, Y) :- e(X), X is Y * 2.",               # '=' solves only under + and -
    "p(X, Y) :- e(X), Y < X + 1.",               # unsafe Y
])
def test_parse_errors(bad):
    with pytest.raises(ParseError):
        parse(bad)


def test_conflicting_aggregates():
    with pytest.raises(ValueError, match="conflicting"):
        Engine("p(X, min(Y)) :- e(X, Y).\np(X, max(Y)) :- f(X, Y).")


MINIMAX = """
    vx(P, max(V)) :- leaf(P, V).
    vo(P, min(V)) :- leaf(P, V).
    vx(P, max(V)) :- move(P, Q), vo(Q, V).
    vo(P, min(V)) :- move(P, Q), vx(Q, V)."""


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("src", [
    MINIMAX,
    MINIMAX.replace("vx(Q, V).", "t(Q, V).\nt(P, V) :- vx(P, V)."),   # through a plain predicate
    "d(X, max(D)) :- s(X, D).\nd(Y, max(D)) :- d(X, D0), move(X, Y), D is 200 - D0.",  # order reversed
    "d(X, min(D)) :- s(X, D).\nd(Y, min(D)) :- d(X, D0), move(X, Y), 200 is D + D0.",
])
def test_non_monotone_minmax_recursion_rejected(src, device):
    """min and max of each other in one recursion (minimax) would keep an early, stale best
    (here vo(1) = 3 instead of 50): refused rather than answered wrongly."""
    kw = {"mps-unfused": {"fused": False, "hybrid": False}, "mps-host": {"resident": False, "hybrid": False}}
    eng = Engine(src, device=device.split("-")[0], **kw.get(device, {}))
    eng.add_facts("move", [(1, 2), (1, 3), (2, 4), (2, 8), (8, 9), (9, 10), (10, 11), (3, 5)])
    eng.add_facts("leaf", [(4, 3), (11, 100), (5, 50)])
    eng.add_facts("s", [(1, 5)])
    with pytest.raises(ValueError, match="moving its own way"):
        eng.run()


@pytest.mark.parametrize("src", [
    # max of C - (a min value): both move up, so consistent
    "a(X, min(V)) :- s(X, V).\nb(X, max(V)) :- a(X, V0), V is 300 - V0.\n"
    "a(Y, min(V)) :- b(X, V0), move(X, Y), V is 300 - V0.",
    # widest path: min(W1, C) of a max value still moves up
    "w(X, max(W)) :- s(X, W).\nw(Y, max(W)) :- w(X, W1), move(X, Y), W is min(W1, 7).",
    # V = V0 + J must not be read backwards as J = V - V0 (directions flow as bindings do)
    "c(I, max(V)) :- s(I, V).\nc(J, max(V)) :- c(I, V0), move(I, _), J is I + 1, J < 9, V is V0 + J.",
    # shortest paths from a root
    "d(V, min(D)) :- s(V, _), D = 0.\nd(W, min(D)) :- d(V, D0), move(V, W), D is D0 + 3.",
])
def test_monotone_minmax_recursion_accepted(src):
    eng = Engine(src)
    eng.add_facts("move", [(1, 2), (2, 1)])
    eng.add_facts("s", [(1, 5)])
    eng.run()


def test_predicate_named_min_still_parses():
    eng = Engine("min(X, Y) :- e(X, Y).\nq(X) :- min(X, 3), X > 1.\ne(2, 3). e(1, 3).").run()
    assert eng.tuples("q") == {(2,)}


def _with_engine_settings(settings, fn):
    """Run fn() with every new Engine patched with `settings`; returns the last engine."""
    import pdl.engine as E
    orig, seen = E.Engine.__init__, {}

    def patched(self, *a, **k):
        orig(self, *a, **k)
        for key, v in settings.items():
            setattr(self, key, v)
        seen["e"] = self

    E.Engine.__init__ = patched
    try:
        fn()
    finally:
        E.Engine.__init__ = orig
    return seen["e"]


RESIDENT = ["apsp", "apsp_doubling", "widest", "sssp_const", "hops", "mutual", "agg_facts",
            "downstream_negation", "max_bounded", "arith_filters"]


@pytest.mark.parametrize("name", RESIDENT)
@pytest.mark.parametrize("seed", range(3))
def test_resident_aggregates_rollback(name, seed):
    """16-entry buffers: candidate, head and best-map overflows → rollback (best map rebuilt
    from the relation) → grow → retry; and iterations split into pieces."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    edb = weighted_edb(random.Random(seed), n=40, m=120)
    e = _with_engine_settings({"resident_small_buffers": True, "resident_ccap_max": 64},
                              lambda: check(AGG_PROGRAMS[name], edb, "mps"))
    assert e.resident_strata > 0
    if sum(e.size(r.head.pred) for r in e.rules) > 1000:  # big enough to overflow 16 entries
        assert e.resident_info["rollbacks"] > 0


@pytest.mark.parametrize("name", RESIDENT)
@pytest.mark.parametrize("seed", range(2))
@pytest.mark.parametrize("small", [False, True])
def test_resident_aggregates_sync_pieces(name, seed, small):
    """A 32-row head budget: synchronous pieces with merges between them."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    edb = weighted_edb(random.Random(seed), n=40, m=120)
    e = _with_engine_settings({"resident_head_max": 32, "resident_small_buffers": small},
                              lambda: check(AGG_PROGRAMS[name], edb, "mps"))
    assert e.resident_strata > 0


def test_resident_aggregates_are_resident():
    """Aggregated and arithmetic strata run in the GPU-resident loop (not the host loop)."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    for name in ["apsp", "widest", "sssp_const", "arith_filters", "mutual"]:
        eng = Engine(AGG_PROGRAMS[name], device="mps")
        eng.add_facts("wedge", sorted(weighted_edb(random.Random(0))["wedge"]))
        eng.run()
        idb = {r.head.pred for r in parse(AGG_PROGRAMS[name]).rules}
        assert eng.resident_strata == len(eng.stats) and len(eng.stats) >= len({p for p in idb}) // 2, name
