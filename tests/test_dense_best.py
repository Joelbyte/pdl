"""Min aggregates in the GPU-resident loop with a DENSE best table (one word per possible
group, indexed by the groups' integer values) and, when the stratum reads the relation only
as a delta, LOG-ONLY (no head hash set, no body: rows before the delta are dropped, a
snapshot of the table serves rollbacks); a group value outside the table's index (a symbol,
a value beyond the facts') runs the stratum again without it. Also: the run cache (strata
whose inputs did not change are not evaluated again) and indexes on sorted results."""
import random

import numpy as np
import pytest
import torch

from pdl import Engine, resident


@pytest.fixture(autouse=True)
def _array_paths(monkeypatch):
    """These tests are of dense tables: the array paths, not the tuple path the cost model
    would choose for their small programs (pdl/paths.py)."""
    monkeypatch.setenv("PDL_PATH", "tensor")

MPS = torch.backends.mps.is_available()
needs_mps = pytest.mark.skipif(not MPS, reason="needs MPS")

GRID = """
kcost(0, 2). kcost(1, 5). kcost(3, 8).
pass(X, Y, C, H) :- terrain(X, Y, K, H), kcost(K, C), \\+ blocked(X, Y).
dist(S, X, Y, min(D)) :- goal(S, X, Y), pass(X, Y, _, _), D = 0.
dist(S, X2, Y, min(D)) :- dist(S, X, Y, D0), X2 is X + 1, pass(X2, Y, _, H2), pass(X, Y, C, H), D is D0 + C + max(H, H2) - H2.
dist(S, X2, Y, min(D)) :- dist(S, X, Y, D0), X is X2 + 1, pass(X2, Y, _, H2), pass(X, Y, C, H), D is D0 + C + max(H, H2) - H2.
dist(S, X, Y2, min(D)) :- dist(S, X, Y, D0), Y2 is Y + 1, pass(X, Y2, _, H2), pass(X, Y, C, H), D is D0 + C + max(H, H2) - H2.
dist(S, X, Y2, min(D)) :- dist(S, X, Y, D0), Y is Y2 + 1, pass(X, Y2, _, H2), pass(X, Y, C, H), D is D0 + C + max(H, H2) - H2.
step(0, 2, 1). step(1, 0, 1). step(2, 1, 2). step(3, 1, 0).
way(U, min(Q)) :- unit(U, S, X, Y), dist(S, X, Y, D), step(Dir, DX, DY),
    X2 is X + DX - 1, Y2 is Y + DY - 1, dist(S, X2, Y2, D2), D2 < D, Q is D2 * 4 + Dir.
"""


def grid_world(w, k, seed, blocked=8):
    rng = np.random.default_rng(seed)
    kind = rng.choice([0, 0, 0, 1, 2, 3], size=w * w).astype(np.int64)
    level = rng.integers(0, 12, size=w * w)
    land = np.flatnonzero(kind != 2)
    g = rng.choice(land, k, replace=False)
    b = rng.choice(land, blocked, replace=False)
    u = rng.choice(land, 40)
    return {"terrain": [np.arange(w * w) % w, np.arange(w * w) // w, kind, level],
            "goal": [np.arange(k), g % w, g // w], "blocked": [b % w, b // w],
            "unit": [np.arange(40), np.arange(40) % k, u % w, u // w]}


def run(src, facts, device, **attrs):
    e = Engine(src, device=device)
    for a, v in attrs.items():
        setattr(e, a, v)
    for p, cols in facts.items():
        e.set_columns(p, cols)
    e.run()
    return e


def answers(e, *preds):
    return {p: sorted(e.tuples(p)) for p in preds}


@needs_mps
@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("small", [False, True])
def test_grid_fields_dense_logonly(seed, small):
    facts = grid_world(20, 5, seed)
    want = answers(run(GRID, facts, "cpu", resident=False), "dist", "way")
    d0, l0 = resident.stats["dense"], resident.stats["logonly"]
    attrs = dict(resident_small_buffers=True, resident_ccap_max=64, hybrid=False) if small else {}
    e = run(GRID, facts, "mps", **attrs)
    assert answers(e, "dist", "way") == want
    assert resident.stats["dense"] > d0 and resident.stats["logonly"] > l0
    if small:   # (rollbacks restore the table from its snapshot and the head)
        assert e.resident_info["rollbacks"] > 0


@needs_mps
def test_dense_index_too_small_runs_again():
    # n grows past every value in the facts and constants (5, 100, 3): beyond the dense index
    src = "b(5).\np(N, min(D)) :- b(N), D = 0.\np(N2, min(D)) :- p(N, D0), N < 100, N2 is N * 3, D is D0 + 1.\n"
    e = run(src, {}, "mps", hybrid=False)
    assert sorted(e.tuples("p")) == [(5, 0), (15, 1), (45, 2), (135, 3)]
    assert "p" in e.__dict__.get("_no_dense", ())


@needs_mps
def test_dense_symbols_in_a_group_column():
    # a group column holding symbols (odd ids): not integers, so not dense
    src = """
    e(a, b, 1). e(b, c, 2). e(a, c, 5). e(c, d, 1). e(b, d, 7).
    sp(X, min(D)) :- X = a, D = 0.
    sp(Y, min(D)) :- sp(X, D0), e(X, Y, C), D is D0 + C.
    """
    want = sorted(run(src, {}, "cpu", resident=False).tuples("sp"))
    e = run(src, {}, "mps", hybrid=False)
    assert sorted(e.tuples("sp")) == want == [("a", 0), ("b", 1), ("c", 3), ("d", 4)]


@needs_mps
def test_dense_with_body_atoms_read_in_full():
    # dist read in full by a second recursive atom: dense, but not log-only
    src = """
    edge(0, 1, 3). edge(1, 2, 1). edge(0, 2, 7). edge(2, 3, 2). edge(3, 0, 1).
    d(X, Y, min(C)) :- edge(X, Y, C).
    d(X, Z, min(C)) :- d(X, Y, C1), d(Y, Z, C2), C is C1 + C2.
    """
    want = sorted(run(src, {}, "cpu", resident=False).tuples("d"))
    d0, l0 = resident.stats["dense"], resident.stats["logonly"]
    e = run(src, {}, "mps", hybrid=False)
    assert sorted(e.tuples("d")) == want
    assert resident.stats["dense"] > d0 and resident.stats["logonly"] == l0


@pytest.mark.parametrize("device", ["cpu"] + (["mps"] if MPS else []))
def test_run_cache_reuses_unchanged_strata(device):
    facts = grid_world(16, 3, 7)
    e = run(GRID, facts, device)
    first = answers(e, "dist", "way")
    c0 = e.cached_strata
    e.run()   # nothing changed: every stratum comes from the cache
    assert answers(e, "dist", "way") == first and e.cached_strata > c0
    rng = np.random.default_rng(3)   # new units: only `way` is evaluated again
    facts["unit"][2] = rng.permutation(facts["unit"][2])
    e.set_columns("unit", facts["unit"])
    c1 = e.cached_strata
    e.run()
    assert e.cached_strata - c1 >= 2   # (pass and dist, at least)
    assert answers(e, "dist", "way") == answers(run(GRID, facts, device), "dist", "way")
    facts["goal"][1] = facts["goal"][1][::-1].copy()   # new goals: dist again
    e.set_columns("goal", facts["goal"])
    e.run()
    assert answers(e, "dist", "way") == answers(run(GRID, facts, "cpu", resident=False), "dist", "way")


@pytest.mark.parametrize("device", ["cpu"] + (["mps"] if MPS else []))
def test_host_dense_table_holds_earlier_bests(device):
    # the first bests have a large id (no dense table yet: too sparse); later ones are small,
    # and the table made then must hold the earlier ones too
    edges = [(i, i + 1, 1) for i in range(60)]
    src = "d(X, min(C)) :- s(X), C = 0.\nd(Y, min(C)) :- d(X, C0), e(X, Y, W), C is C0 + W.\n"
    e = Engine(src, device=device, resident=False)
    e.add_facts("s", [(0,), (40000,)])
    e.add_facts("e", edges)
    e.run()
    assert sorted(e.tuples("d")) == sorted([(40000, 0)] + [(i, i) for i in range(61)])
