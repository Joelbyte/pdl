"""Min / max strata brought up to date from their last run (Engine._eval_min_incremental,
pdl/minpath.py): after every change of the inputs, the same relations as an engine that
evaluates them from scratch (incremental_min = False)."""
import random
from pathlib import Path

import pytest

from pdl.engine import Engine


@pytest.fixture(autouse=True)
def _loop_here(monkeypatch):
    """These tests are of the engine's incremental updates and kept results: the run's loop here
    (Engine._visit), not in Rust - whose strata are evaluated again, a tuple at a time."""
    monkeypatch.setenv("PDL_RUSTLOOP", "0")

FLOW = (Path(__file__).resolve().parents[1] / "examples" / "simulation" / "flow_field" / "flow_field.lp").read_text()


def pair(src, device="cpu"):
    inc, full = Engine(src, device=device), Engine(src, device=device)
    full.incremental_min = False
    inc.run()
    full.run()
    return inc, full


def same(inc, full, preds):
    for q in preds:
        assert inc.tuples(q) == full.tuples(q), q


def graph_kept(e):
    return any(len(v) > 3 and v[3] is not None for v in e._run_cache["strata"].values())


@pytest.mark.parametrize("seed", [0, 1])
def test_flow_field_walls_and_goal_as_from_scratch(seed):
    side = 24
    src = FLOW.replace("side(256).", f"side({side}).").replace("goal(250, 128).", "goal(22, 12).")
    inc, full = pair(src)
    rng = random.Random(seed)
    walls, used = set(), 0
    for _ in range(40):
        r = rng.random()
        if r < 0.45:
            x, y = rng.randrange(side), rng.randrange(side)
            walls |= {(x + d, y) for d in range(rng.randrange(1, 5)) if x + d < side}
        elif r < 0.85 and walls:
            for w in rng.sample(sorted(walls), min(len(walls), rng.randrange(1, 4))):
                walls.discard(w)
        else:
            goal = [(rng.randrange(side), rng.randrange(side))]
            inc.set_facts("goal", goal)
            full.set_facts("goal", goal)
        inc.set_facts("wall", sorted(walls), arity=2)
        full.set_facts("wall", sorted(walls), arity=2)
        inc.run()
        full.run()
        used += inc.incremental_strata
        same(inc, full, ["dist", "arrow", "reachable", "farthest", "route_length"])
    assert used > 20 and graph_kept(inc) and full.incremental_strata == 0


PATHS = """
:- dynamic edge/3, start/1.
:- table d(_, min).
d(X, 0) :- start(X).
d(Y, D) :- d(X, D0), edge(X, Y, W), D is D0 + W.
"""


def random_edges(rng, n, m, weights):
    return sorted({(f"v{rng.randrange(n)}", f"v{rng.randrange(n)}", rng.choice(weights)) for _ in range(m)})


@pytest.mark.parametrize("weights", [[0, 1, 2, 5], [0.5, 1.25, 3.0]])   # (integers: as a graph; floats: DRed)
def test_shortest_paths_with_zero_weights_and_cycles(weights):
    inc, full = pair(PATHS)
    rng = random.Random(7)
    edges = set(random_edges(rng, 30, 70, weights))
    starts, used = {"v0"}, 0
    for e in (inc, full):
        e.set_facts("edge", sorted(edges))
        e.set_facts("start", [(s,) for s in starts])
        e.run()
    for step in range(40):
        r = rng.random()
        if r < 0.4:
            edges |= set(random_edges(rng, 30, rng.randrange(1, 4), weights))
        elif r < 0.8 and edges:
            edges -= set(rng.sample(sorted(edges), min(len(edges), rng.randrange(1, 4))))
        else:
            starts ^= {f"v{rng.randrange(30)}"} if len(starts) > 1 or rng.random() < 0.5 else set()
            starts = starts or {"v0"}
        for e in (inc, full):
            e.set_facts("edge", sorted(edges), arity=3)
            e.set_facts("start", [(s,) for s in sorted(starts)], arity=1)
            e.run()
        used += inc.incremental_strata
        same(inc, full, ["d"])
    assert used > 20 and graph_kept(inc) == isinstance(weights[0], int)


def test_longest_paths_with_max():
    src = """
    :- dynamic edge/3.
    :- table best(_, max).
    best(v0, 0).
    best(Y, D) :- best(X, D0), edge(X, Y, W), D is D0 + W.
    """.replace("best(v0, 0).", ":- dynamic root/1.\nroot(v0).\nbest(X, 0) :- root(X).")
    inc, full = pair(src)
    rng = random.Random(3)
    dag = lambda m: {(f"v{a}", f"v{b}", rng.randrange(0, 6)) for a, b in
                     (sorted(rng.sample(range(25), 2)) for _ in range(m))}
    edges = dag(60)
    for _ in range(30):
        if rng.random() < 0.5:
            edges |= dag(2)
        elif edges:
            edges -= set(rng.sample(sorted(edges), 2))
        for e in (inc, full):
            e.set_facts("edge", sorted(edges), arity=3)
            e.run()
        same(inc, full, ["best"])
    assert inc.incremental_strata == 1


@pytest.mark.parametrize("rule, why", [
    ("d(Y, D) :- d(X, D0), edge(X, Y, W), D is D0 * 2 + W.", "a head value not V0 + E"),
    ("d(Y, D) :- d(X, D1), d(Z, D2), edge(X, Y, W), edge(Z, Y, _), D is D1 + D2 + W.", "two recursive atoms"),
    ("d(Y, D) :- d(X, D0), edge(X, Y, W), D0 < 9, D is D0 + W.", "the value read elsewhere"),
])
def test_what_is_not_brought_up_to_date_is_evaluated_from_scratch(rule, why):
    src = PATHS.replace("d(Y, D) :- d(X, D0), edge(X, Y, W), D is D0 + W.", rule)
    inc, full = pair(src)
    rng = random.Random(1)
    edges = set(random_edges(rng, 12, 20, [1, 2, 3]))
    for _ in range(6):
        edges ^= set(random_edges(rng, 12, 2, [1, 2, 3]))
        for e in (inc, full):
            e.set_facts("edge", sorted(edges), arity=3)
            e.set_facts("start", [("v0",)])
            e.run()
        same(inc, full, ["d"])
        assert inc.incremental_strata == 0, why


def test_a_negated_input_that_changed_is_evaluated_from_scratch():
    src = PATHS.replace(":- dynamic edge/3, start/1.", ":- dynamic edge/3, start/1, closed/1.").replace(
        "edge(X, Y, W), D is", "edge(X, Y, W), \\+ closed(Y), D is")
    inc, full = pair(src)
    rng = random.Random(5)
    edges = random_edges(rng, 15, 40, [1, 2])
    for step in range(8):
        closed = [(f"v{rng.randrange(15)}",)] if step % 2 else []
        for e in (inc, full):
            e.set_facts("edge", edges, arity=3)
            e.set_facts("start", [("v0",)])
            e.set_facts("closed", closed, arity=1)
            e.run()
        same(inc, full, ["d"])
