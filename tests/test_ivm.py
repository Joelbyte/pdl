"""Incremental strata (Engine._eval_ivm): a stratum whose inputs changed a little is brought up
to date from its last result. Checked against a fresh engine run from scratch, run after run,
on facts changed at random a little at a time."""
import random

import pytest

from pdl.engine import Engine


@pytest.fixture(autouse=True)
def _loop_here(monkeypatch):
    """These tests are of the engine's incremental updates and kept results: the run's loop here
    (Engine._visit), not in Rust - whose strata are evaluated again, a tuple at a time."""
    monkeypatch.setenv("PDL_RUSTLOOP", "0")

GRAPH = """
:- dynamic e/2, blocked/1, w/2.
node(X) :- e(X, _).
node(Y) :- e(_, Y).
path2(X, Z) :- e(X, Y), e(Y, Z), \\+ blocked(Y).
lonely(X) :- node(X), \\+ e(X, _).
:- table deg(_, sum).
deg(X, 1) :- e(X, _).
big(X) :- deg(X, N), N > 2.
:- table cheapest(_, min), dearest(_, max).
cheapest(X, C) :- e(X, Y), w(Y, C).
dearest(X, C) :- e(X, Y), w(Y, C).
:- table hw(_, sum).
hw(X, S) :- path2(X, Z), w(Z, S).
label(X, S) :- big(X), atomics_to_string(["n", X], S).
pair(X, Y, D) :- cheapest(X, A), cheapest(Y, B), X < Y, D is A - B, D > 0.
"""

FLOATS = """
:- dynamic v/2, m/3, off/1.
:- table y(_, sum), top(_, max).
y(J, S) :- v(I, X), m(I, J, W), \\+ off(J), S is W * X.
top(J, M) :- y(J, M).
z(J, Q) :- y(J, S), Q is S * 2.0.
hot(J) :- z(J, Q), Q > 1.0.
"""


def fresh(src, facts):
    e = Engine(device="cpu")
    e.load(src)
    for p, rows in facts.items():
        e.set_facts(p, sorted(rows), arity=None if rows else ARITY[p])
    return e.run()


ARITY = {"e": 2, "blocked": 1, "w": 2, "v": 2, "m": 3, "off": 1, "item": 3, "sel": 1, "tag": 2}

MIXED = r"""
:- dynamic item/3, sel/1, tag/2.
:- use_module(library(aggregate)).
kind(K) :- item(_, K, _).
count_of(K, N) :- kind(K), aggregate_all(count, item(_, K, _), N).
total(K, S) :- kind(K), aggregate_all(sum(P), item(_, K, P), S).
chosen(I, K) :- sel(I), item(I, K, _).
chosen(I, gift) :- tag(I, "free").
note(I, T) :- chosen(I, K), atom_string(K, S), atomics_to_string([S, "-", I], T).
status(I, on) :- item(I, _, _), sel(I).
status(I, off) :- item(I, _, _), \+ sel(I).
tag(0, "free").
cheap(I) :- item(I, _, P), P < 5, \+ tag(I, "free").
idcode(C) :- item(I, _, P), C is I * 100 + P.
pcode(K, C) :- item(I, K, P), C is I * 100 + P.   % (half loose: K in the body, C made)
"""


@pytest.mark.parametrize("seed", [1, 2, 4])
def test_mixed_rules_follow_small_changes(seed):
    rnd = random.Random(seed)
    kinds = ["a", "b", "c"]
    items = {i: (rnd.choice(kinds), rnd.randrange(1, 10)) for i in range(10)}
    sel, tags = {1, 2}, {(3, "free")}
    e = Engine(device="cpu")
    e.ivm = True
    e.IVM_MIN_SECONDS, e.ivm_backoff = 0, False
    e.load(MIXED)
    preds = ["kind", "count_of", "total", "chosen", "note", "status", "cheap", "idcode", "pcode"]
    used = 0
    for step in range(50):
        facts = {"item": {(i, k, p) for i, (k, p) in items.items()}, "sel": {(s,) for s in sel}, "tag": tags}
        for p, rows in facts.items():
            e.set_facts(p, sorted(rows), arity=None if rows else ARITY[p])
        e.run()
        used += e.ivm_strata
        same(e, fresh(MIXED, facts), preds)
        k = rnd.randrange(4)
        if k == 0:
            i = rnd.randrange(14)
            if i in items and rnd.random() < 0.4:
                del items[i]
            else:
                items[i] = (rnd.choice(kinds), rnd.randrange(1, 10))
        elif k == 1:
            sel ^= {rnd.randrange(12)}
        elif k == 2:
            tags ^= {(rnd.randrange(12), rnd.choice(["free", "new"]))}
    assert used > 30


def same(a, b, preds, approx=False):
    for p in preds:
        x, y = sorted(a.tuples(p)), sorted(b.tuples(p))
        if approx:
            assert len(x) == len(y), p
            for r, s in zip(x, y):
                assert r[:-1] == s[:-1] and r[-1] == pytest.approx(s[-1], rel=1e-5, abs=1e-6), (p, r, s)
        else:
            assert x == y, p


@pytest.mark.parametrize("seed", [3, 7, 11, 19, 23])
def test_graph_strata_follow_small_changes(seed):
    rnd = random.Random(seed)
    edges = {(rnd.randrange(12), rnd.randrange(12)) for _ in range(30)}
    blocked = {rnd.randrange(12) for _ in range(2)}
    weights = {n: rnd.randrange(1, 9) for n in range(12)}
    e = Engine(device="cpu")
    e.ivm = True
    e.IVM_MIN_SECONDS, e.ivm_backoff = 0, False   # (every stratum tried incrementally, however cheap)
    e.load(GRAPH)
    preds = ["node", "path2", "lonely", "deg", "big", "cheapest", "dearest", "hw", "label", "pair"]
    used = 0
    for step in range(60):
        facts = {"e": edges, "blocked": {(b,) for b in blocked}, "w": set(weights.items())}
        for p, rows in facts.items():
            e.set_facts(p, sorted(rows), arity=None if rows else ARITY[p])
        e.run()
        used += e.ivm_strata
        same(e, fresh(GRAPH, facts), preds)
        k = rnd.randrange(4)   # (a few rows of one relation changed)
        if k == 0:
            edges ^= {(rnd.randrange(12), rnd.randrange(12)) for _ in range(rnd.randrange(1, 3))}
        elif k == 1:
            blocked ^= {rnd.randrange(12)}
        elif k == 2:
            weights[rnd.randrange(12)] = rnd.randrange(1, 9)
        else:
            pass   # (nothing changed)
    assert used > 40   # (most steps brought strata up to date, not from scratch)


@pytest.mark.parametrize("seed", [5, 8, 13])
def test_float_sums_follow_small_changes(seed):
    rnd = random.Random(seed)
    v = {i: round(rnd.uniform(-1, 1), 3) for i in range(8)}
    m = {(i, j): round(rnd.uniform(-1, 1), 3) for i in range(8) for j in range(6) if rnd.random() < 0.7}
    off = set()
    e = Engine(device="cpu")
    e.ivm = True
    e.IVM_MIN_SECONDS, e.ivm_backoff = 0, False
    e.load(FLOATS)
    used = 0
    for step in range(30):
        facts = {"v": set(v.items()), "m": {(i, j, x) for (i, j), x in m.items()}, "off": {(j,) for j in off}}
        for p, rows in facts.items():
            e.set_facts(p, sorted(rows), arity=None if rows else ARITY[p])
        e.run()
        used += e.ivm_strata
        same(e, fresh(FLOATS, facts), ["y", "top", "z"], approx=True)
        same(e, fresh(FLOATS, facts), ["hot"])
        k = rnd.randrange(3)
        if k == 0:
            v[rnd.randrange(8)] = round(rnd.uniform(-1, 1), 3)
        elif k == 1:
            off ^= {rnd.randrange(6)}
        else:
            m[(rnd.randrange(8), rnd.randrange(6))] = round(rnd.uniform(-1, 1), 3)
    assert used > 20


def test_off_by_flag(monkeypatch):
    monkeypatch.setenv("PDL_IVM", "0")
    e = Engine(device="cpu")
    e.load(GRAPH)
    e.set_facts("e", [(1, 2), (2, 3)])
    e.run()
    e.set_facts("e", [(1, 2), (2, 3), (3, 4)])
    e.run()
    assert e.ivm_strata == 0 and sorted(e.tuples("path2")) == [(1, 3), (2, 4)]


LIFE = """
:- dynamic start/2.
side(10).
gens(6).
d(0). d(1). d(2).
nb(DX, DY) :- d(DX), d(DY), DX + 3 * DY =\\= 4.
alive(0, X, Y) :- start(X, Y).
:- table cnt(_, _, _, sum).
cnt(T, X, Y, N) :- alive(T, X0, Y0), nb(DX, DY), X is X0 + DX - 1, Y is Y0 + DY - 1,
    side(S), X >= 1, Y >= 1, X =< S, Y =< S, N = 1.
alive(T1, X, Y) :- cnt(T, X, Y, 3), gens(G), T < G, T1 is T + 1.
alive(T1, X, Y) :- alive(T, X, Y), cnt(T, X, Y, 2), gens(G), T < G, T1 is T + 1.
:- table population(_, sum).
population(T, N) :- alive(T, _, _), N = 1.
"""

NET = """
:- dynamic inp/2, w/4, off/2.
layers(3).
a(0, J, V) :- inp(J, V).
:- table z(_, _, sum).
z(L, J, S) :- a(K, I, V), L is K + 1, layers(M), L =< M, w(L, I, J, W), S is W * V.
a(L, J, V) :- z(L, J, S), \\+ off(L, J), V is max(0.0, S).
"""


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_stages_follow_small_changes(seed):
    """A stage-indexed recursion (generations) brought up to date stage by stage."""
    rnd = random.Random(seed)
    cells = {(rnd.randrange(1, 11), rnd.randrange(1, 11)) for _ in range(35)}
    e = Engine(device="cpu")
    e.ivm, e.ivm_backoff, e.ivm_stages = True, False, True
    e.load(LIFE)
    used = 0
    for step in range(25):
        e.set_facts("start", sorted(cells), arity=2)
        e.run()
        used += e.ivm_strata
        r = Engine(device="cpu")
        r.load(LIFE)
        r.set_facts("start", sorted(cells), arity=2)
        r.run()
        same(e, r, ["alive", "cnt", "population"])
        cells ^= {(rnd.randrange(1, 11), rnd.randrange(1, 11)) for _ in range(rnd.randrange(1, 3))}
    assert used > 5   # (stages brought up to date - not all: a change that spreads declines, and waits)


@pytest.mark.parametrize("seed", [4, 6])
def test_layers_follow_small_changes(seed):
    rnd = random.Random(seed)
    inp = {j: round(rnd.uniform(0, 1), 3) for j in range(6)}
    w = {(l, i, j): round(rnd.uniform(-1, 1), 3) for l in (1, 2, 3) for i in range(6) for j in range(6)}
    off = set()
    e = Engine(device="cpu")
    e.ivm, e.ivm_backoff, e.ivm_stages = True, False, True
    e.load(NET)
    for step in range(25):
        facts = {"inp": sorted(inp.items()), "w": sorted((l, i, j, x) for (l, i, j), x in w.items()), "off": sorted(off)}
        for p, rows in facts.items():
            e.set_facts(p, rows, arity=None if rows else 2)
        e.run()
        r = Engine(device="cpu")
        r.load(NET)
        for p, rows in facts.items():
            r.set_facts(p, rows, arity=None if rows else 2)
        r.run()
        same(e, r, ["z", "a"], approx=True)
        k = rnd.randrange(3)
        if k == 0:
            inp[rnd.randrange(6)] = round(rnd.uniform(0, 1), 3)
        elif k == 1:
            off ^= {(rnd.randrange(1, 4), rnd.randrange(6))}
        else:
            w[(rnd.randrange(1, 4), rnd.randrange(6), rnd.randrange(6))] = round(rnd.uniform(-1, 1), 3)


REACH = """
:- dynamic edge/2, src/1, cut/1.
reach(X) :- src(X).
reach(Y) :- reach(X), edge(X, Y), \\+ cut(Y).
path(X, Y) :- edge(X, Y).
path(X, Z) :- path(X, Y), edge(Y, Z).
"""


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_recursion_grows_with_added_rows(seed):
    """Recursive strata whose inputs gained rows: continued from their last result."""
    rnd = random.Random(seed)
    edges = {(rnd.randrange(30), rnd.randrange(30)) for _ in range(25)}
    cut = {rnd.randrange(30)}
    e = Engine(device="cpu")
    e.ivm = True
    e.IVM_MIN_SECONDS, e.ivm_backoff = 0, False
    e.load(REACH)
    used = 0
    for step in range(30):
        facts = {"edge": sorted(edges), "src": [(0,), (1,)], "cut": sorted((c,) for c in cut)}
        for p, rows in facts.items():
            e.set_facts(p, rows, arity=1 if not rows else None)
        e.run()
        used += e.ivm_strata
        r = Engine(device="cpu")
        r.load(REACH)
        for p, rows in facts.items():
            r.set_facts(p, rows, arity=1 if not rows else None)
        r.run()
        same(e, r, ["reach", "path"])
        k = rnd.randrange(4)
        if k < 2:   # (mostly growing)
            edges |= {(rnd.randrange(30), rnd.randrange(30))}
        elif k == 2:
            edges -= {rnd.choice(sorted(edges))}
        else:
            cut ^= {rnd.randrange(30)}
    assert used > 10
