"""Stencils on dense tables (pdl/dense.py: unroll_plan, unrolled; the manual's "Dense tables"):
a rule whose index arithmetic or bounds read a small table is unrolled into constant shifts,
and counts are contractions. The same answers as the tensor path (Engine.dense_stencils off)."""
import random

import pytest

from pdl.engine import Engine


@pytest.fixture(autouse=True)
def _array_paths(monkeypatch):
    """These tests are of dense tables: the array paths, not the tuple path the cost model
    would choose for their small programs (pdl/paths.py)."""
    monkeypatch.setenv("PDL_PATH", "tensor")

LIFE = """
side(%(s)d).
gens(%(g)d).
d(0). d(1). d(2).
nb(DX, DY) :- d(DX), d(DY), DX + 3 * DY =\\= 4.
coord(X) :- side(S), between(1, S, X).
alive(0, X, Y) :- start(X, Y).
:- table cnt(_, _, _, sum).
cnt(T, X, Y, N) :- alive(T, X0, Y0), gens(G), T < G, nb(DX, DY), X is X0 + DX - 1, Y is Y0 + DY - 1,
                   side(S), X >= 1, Y >= 1, X =< S, Y =< S, N = 1.
alive(T1, X, Y) :- cnt(T, X, Y, 3), gens(G), T < G, T1 is T + 1.
alive(T1, X, Y) :- alive(T, X, Y), cnt(T, X, Y, 2), gens(G), T < G, T1 is T + 1.
:- table population(_, sum).
population(T, N) :- alive(T, _, _), N = 1.
"""


def life_reference(cells, side, gens):
    """Life by hand: the live cells of each generation."""
    out = [set(cells)]
    cur = set(cells)
    for _ in range(gens):
        cnt = {}
        for x, y in cur:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if (dx or dy) and 1 <= x + dx <= side and 1 <= y + dy <= side:
                        cnt[(x + dx, y + dy)] = cnt.get((x + dx, y + dy), 0) + 1
        cur = {c for c, n in cnt.items() if n == 3 or n == 2 and c in cur}
        out.append(cur)
    return out


def run_life(cells, side, gens, stencils, device="cpu"):
    e = Engine(LIFE % {"s": side, "g": gens}, device=device)
    e.dense_stencils = stencils
    e.add_facts("start", sorted(cells))
    e.run()
    return e


@pytest.mark.parametrize("seed", range(3))
def test_life_stencil_matches_tensor_path_and_reference(seed):
    rng = random.Random(seed)
    side, gens = 40, 6
    cells = {(x, y) for x in range(1, side + 1) for y in range(1, side + 1) if rng.random() < 0.35}
    on, off = run_life(cells, side, gens, True), run_life(cells, side, gens, False)
    assert on.tuples("alive") == off.tuples("alive")
    assert on.tuples("cnt") == off.tuples("cnt")
    ref = life_reference(cells, side, gens)
    assert on.tuples("alive") == {(t, x, y) for t, gen in enumerate(ref) for x, y in gen}
    assert on.dense_rule_runs > off.dense_rule_runs   # (the counts ran on tables)


def test_integer_rows_summed_into_a_table_stay_integers():
    """Rows of integers summed into a table (Table.from_rows, reduce="sum": a sum stratum's
    rows added to a count's table) are int64, exact - not float32, which loses integers past
    2^24 (graph500's rank, keys of 9 digits built from it)."""
    import torch
    from pdl import dense
    e = Engine("p(0, 0).", device="cpu")
    ids = lambda v: 2 * (v + e.symbols.off)
    big = 3 * 100000000 + 2999
    rows = torch.tensor([[ids(0), ids(big)], [ids(1), ids(1)], [ids(1), ids(2)]])
    t = dense.Table.from_rows(rows, [0], [1], 2, e.symbols.off, reduce="sum")
    v, kind = t.vals[1]
    assert kind == "i" and v.dtype == torch.int64 and v.tolist() == [big, 3]


def test_count_mixed_with_rows_same_answers():
    """A count beside a rule the dense path cannot take (J < I): the same keys as the tensor
    path, exact past 2^24."""
    src = """
    v(I) :- between(0, 2999, I).
    :- table rank(_, sum).
    rank(I, N) :- v(I), N = 1.
    rank(I, N) :- v(I), v(J), J < I, J >= I - 2, N = 1.
    key(I, Q) :- rank(I, R), Q is R * 100000000 + I.   % (past 2^24: float32 would lose I)
    """
    on, off = Engine(src, device="cpu"), Engine(src, device="cpu")
    off.dense_stencils = False
    on.run(), off.run()
    assert on.tuples("key") == off.tuples("key")
    assert (2999, 3 * 100000000 + 2999) in on.tuples("key")


def test_too_many_rows_is_not_unrolled():
    """A neighbourhood of more than SMALL_ATOM rows: the tensor path, the same answers."""
    src = """
    c(X, Y) :- between(1, 30, X), between(1, 30, Y).
    off(D) :- between(0, 40, D).
    :- table s(_, _, sum).
    s(X, Y, N) :- c(X0, Y), off(D), X is X0 + D - 20, X >= 1, X =< 30, N = 1.
    """
    on, off = Engine(src, device="cpu"), Engine(src, device="cpu")
    off.dense_stencils = False
    on.run(), off.run()
    assert on.tuples("s") == off.tuples("s")


MOVE = """
cell(X, Y) :- between(0, 39, X), between(0, 39, Y).
dir(0, 1, 0). dir(1, 0, 1). dir(2, -1, 0). dir(3, 0, -1).
back(0, 2). back(1, 3). back(2, 0). back(3, 1).
% where a particle in direction I goes: the next cell, or back from the edge
go(X, Y, I, X2, Y2, I) :- cell(X, Y), dir(I, DX, DY), X2 is X + DX, Y2 is Y + DY, cell(X2, Y2).
go(X, Y, I, X, Y, J) :- cell(X, Y), dir(I, DX, DY), X2 is X + DX, Y2 is Y + DY, \\+ cell(X2, Y2), back(I, J).
:- dynamic p/4.
p1(X2, Y2, J, V) :- p(X, Y, I, V), go(X, Y, I, X2, Y2, J).
"""


def test_scatter_moves_cells_and_carries_a_table():
    """A head key looked up (go/6 says where each particle goes): cells moved, bounces
    included; the state carried as a table, step after step - the same as on rows."""
    rng = random.Random(3)
    start = sorted({(rng.randrange(40), rng.randrange(40), rng.randrange(4), float(rng.randrange(1, 9)))
                    for _ in range(4000)}, key=lambda r: r[:3])
    start = list({r[:3]: r for r in start}.values())
    engines = []
    for stencils in (True, False):
        e = Engine(MOVE, device="cpu")
        e.dense_stencils = stencils
        e.set_facts("p", start, arity=4)
        for _ in range(5):
            e.run()
            e.carry({"p": "p1"})
        e.run()
        engines.append(e)
    on, off = engines
    assert on.tuples("p1") == off.tuples("p1")
    assert sum(v for *_, v in on.tuples("p1")) == sum(r[3] for r in start)   # (nothing lost)
    assert on.rels["p"].dense is not None   # (the carried state: a table)


def test_facts_added_after_a_carry_are_kept():
    """A state carried from a table, then a fact added to it: the table alone would miss it."""
    e = Engine(MOVE, device="cpu")
    e.set_facts("p", [(x, y, 0, 1.0) for x in range(40) for y in range(40)], arity=4)
    e.run()
    e.carry({"p": "p1"})
    e.add_facts("p", [(0, 0, 3, 7.0)])
    e.run()
    assert (0, 0, 1, 7.0) in e.tuples("p1")   # (moved down from the edge: bounced, direction 1)
