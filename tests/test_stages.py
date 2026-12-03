"""Stage-indexed recursion (Engine._plan_stages / _eval_staged): a recursive component whose
predicates take a stage as first argument and whose rules read the same stage or the one
before (H = T + 1) may negate and aggregate through the recursion. Each case is checked
against a plain Python reference, on every device mode."""
import functools
import random

import numpy as np
import pytest

from pdl import Engine
from test_engine import DEVICES

MODES = {"cpu": ("cpu", {}), "mps": ("mps", {}), "mps-host": ("mps", {"resident": False}),
         "mps-unfused": ("mps", {"fused": False, "resident": False})}
DEVS = [d for d in DEVICES if d in MODES]


def engine(text, dev, **kw):
    device, opts = MODES[dev]
    return Engine(text, device=device, **{**opts, **kw})


LIFE = """
d(0). d(1). d(2).
nb(DX, DY) :- d(DX), d(DY), DX + 3 * DY =\\= 4.
cnt(T, X, Y, sum(N)) :- alive(T, X0, Y0), nb(DX, DY), X is X0 + DX - 1, Y is Y0 + DY - 1,
                        X >= 1, Y >= 1, X <= %(s)d, Y <= %(s)d, N = 1.
alive(T1, X, Y) :- cnt(T, X, Y, 3), T < %(g)d, T1 is T + 1.
alive(T1, X, Y) :- alive(T, X, Y), cnt(T, X, Y, 2), T < %(g)d, T1 is T + 1.
"""


def life_reference(cells, s, g):
    B = np.zeros((s + 2, s + 2), np.int64)
    for x, y in cells:
        B[x, y] = 1
    out = [{(x, y) for x, y in zip(*np.nonzero(B))}]
    for _ in range(g):
        n = sum(np.roll(np.roll(B, dx, 0), dy, 1) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) - B
        B = ((n == 3) | ((B == 1) & (n == 2))).astype(np.int64)
        B[0, :] = B[-1, :] = B[:, 0] = B[:, -1] = 0
        out.append({(int(x), int(y)) for x, y in zip(*np.nonzero(B))})
    return out


@pytest.mark.parametrize("dev", DEVS)
@pytest.mark.parametrize("seed", [0, 1])
def test_life(dev, seed):
    """The next generation compares a count of the current one: rejected without stages."""
    s, g = 24, 12
    rng = random.Random(seed)
    cells = [(x, y) for x in range(1, s + 1) for y in range(1, s + 1) if rng.random() < 0.35]
    e = engine(LIFE % {"s": s, "g": g}, dev)
    e.add_facts("alive", [(0, x, y) for x, y in cells])
    e.run()
    got = [set() for _ in range(g + 1)]
    for t, x, y in e.tuples("alive"):
        got[t].add((x, y))
    assert got == life_reference(cells, s, g)
    assert [st.preds for st in e.stats if "alive" in st.preds] == [["alive", "cnt"]]


def chomp_program(n, m):
    """Chomp on n columns x m rows (tests/../examples/gpu/chomp/chomp.lp's rules, generated)."""
    moves = []
    for c in range(n):
        low = f"S mod {16 ** c}" if c else "0"
        high = " + ".join(f"min(S div {16 ** j} mod 16, R) * {16 ** j}" for j in range(c, n))
        guard = "R >= 1, " if c == 0 else ""
        moves.append(f"move(S, S2) :- pos(S), row(R), {guard}R < S div {16 ** c} mod 16, S2 is {low} + {high}.")
    start = sum(m * 16 ** j for j in range(n))
    return f"""
start({start}).
{' '.join(f'row({r}).' for r in range(16))}
pos(S) :- start(S).
pos(S2) :- move(_, S2).
{chr(10).join(moves)}
outdeg(S, sum(N)) :- move(S, _), N = 1.
lost(0, 1).
won(T1, S) :- move(S, S2), lost(T, S2), T1 is T + 1, \\+ decided(T, S).
hits(T1, S, sum(N)) :- move(S, S2), won(T, S2), T1 is T + 1, N = 1.
cnt(T1, S, sum(N)) :- cnt(T, S, N0), T1 is T + 1, N = N0.
cnt(T, S, sum(N)) :- hits(T, S, N0), N = N0.
lost(T1, S) :- cnt(T1, S, K), outdeg(S, K), \\+ decided(T, S), T1 is T + 1.
decided(T, S) :- won(T, S).
decided(T, S) :- lost(T, S).
decided(T1, S) :- decided(T, S), T1 is T + 1.
"""


def chomp_reference(n, m):
    """{packed position: (won?, game length with perfect play)}"""
    def moves(h):
        for c in range(n):
            for r in range(1 if c == 0 else 0, h[c]):
                yield h[:c] + tuple(min(x, r) for x in h[c:])

    @functools.lru_cache(None)
    def value(h):
        if h == (1,) + (0,) * (n - 1):
            return False, 0
        res = [value(q) for q in moves(h)]
        lost = [d for w, d in res if not w]
        return (True, min(lost) + 1) if lost else (False, max(d for _, d in res) + 1)

    seen, todo = set(), [(m,) * n]
    while todo:
        h = todo.pop()
        if h not in seen:
            seen.add(h)
            todo.extend(moves(h))
    return {sum(x * 16 ** j for j, x in enumerate(h)): value(h) for h in seen}


@pytest.mark.parametrize("dev", DEVS)
@pytest.mark.parametrize("n,m", [(3, 3), (4, 5), (5, 4)])
def test_chomp_retrograde(dev, n, m):
    """Retrograde analysis: won once a move leads to a lost position, lost once the count of
    moves to won ones reaches the number of moves; the stages stop when one decides nothing
    new (the rules only step the stage)."""
    ref = chomp_reference(n, m)
    e = engine(chomp_program(n, m), dev)
    e.run()
    got = {}
    for t, s in e.tuples("won"):
        got[s] = (True, t)
    for t, s in e.tuples("lost"):
        got[s] = (False, t)
    assert got == ref


VALUE_ITERATION = """
v(0, S, max(V)) :- state(S), V = 0.0.
tick(T) :- v(T, _, _).
q(T, S, A, sum(Q)) :- tick(T), tr(S, A, S2, P), reward(S2, R), Q is P * R.
q(T, S, A, sum(Q)) :- tr(S, A, S2, P), v(T, S2, V0), Q is 0.9 * P * V0.
v(T1, S, max(V)) :- q(T, S, _, V), T1 is T + 1, T < 25.
"""


@pytest.mark.parametrize("dev", DEVS)
def test_value_iteration(dev):
    """Float sums (expected values) under a max (the best action), sweep after sweep."""
    n = 7
    tr = []
    for s in range(n - 1):
        for a, d in ((0, -1), (1, 1)):
            for d2, p in ((d, 0.8), (-d, 0.2)):
                tr.append((s, a, min(max(s + d2, 0), n - 1), p))
    rew = [(s, 1.0 if s == n - 1 else 0.0) for s in range(n)]
    e = engine(VALUE_ITERATION, dev)
    e.add_facts("state", [(s,) for s in range(n)])
    e.add_facts("tr", tr)
    e.add_facts("reward", rew)
    e.run()
    V = np.zeros(n)
    for _ in range(25):
        Q = np.full((n, 2), -np.inf)
        for s, a, s2, p in tr:
            Q[s, a] = (0 if Q[s, a] == -np.inf else Q[s, a]) + p * (rew[s2][1] + 0.9 * V[s2])
        V = np.where(Q.max(1) == -np.inf, 0, Q.max(1))
    got = {s: v for t, s, v in e.tuples("v") if t == 25}
    for s in range(n - 1):
        assert got[s] == pytest.approx(V[s], rel=1e-5)


def test_plain_recursion_is_not_staged():
    """Positive recursion with a time argument needs no stages (semi-naive is right)."""
    e = Engine("at(0, a). at(T1, Y) :- at(T, X), edge(X, Y), T < 3, T1 is T + 1.")
    e.add_facts("edge", [("a", "b"), ("b", "c")])
    e.run()
    assert not e._staged and ("at", 2, "c") in {("at", t, x) for t, x in e.tuples("at")}


def test_negation_within_a_stage_is_refused():
    with pytest.raises(ValueError, match="within one stage"):
        Engine("""p(0, a).
                  p(T1, X) :- p(T, X), \\+ q(T1, X), T1 is T + 1, T < 3.
                  q(T, X) :- p(T, X), \\+ r(T, X).
                  r(T, X) :- q(T, X).
                  r(T, X) :- p(T, X), \\+ q(T, X).""").run()


def test_update_recomputes():
    e = Engine(LIFE % {"s": 10, "g": 3})
    e.add_facts("alive", [(0, 4, 5), (0, 5, 5), (0, 6, 5)])
    e.run()
    assert {(x, y) for t, x, y in e.tuples("alive") if t == 1} == {(5, 4), (5, 5), (5, 6)}
    e.add_facts("alive", [(0, 8, 8), (0, 8, 9), (0, 9, 8), (0, 9, 9)])   # a block (still), apart
    e.update()
    assert e.last_update["mode"].startswith("full")
    assert {(x, y) for t, x, y in e.tuples("alive") if t == 3} == {(5, 4), (5, 5), (5, 6), (8, 8), (8, 9), (9, 8), (9, 9)}


def test_collections_through_the_stages():
    """findall and aggregate_all over a stage-indexed component: of the round itself (a stratum
    inside it) and of the round before (an agent's rounds: proposals, their faults collected, a
    new context from them when none passed)."""
    e = Engine("""ctx(1, [a]).
                  prop(R, X) :- ctx(R, L), last(L, Y), next(Y, X).
                  bad(R, X) :- prop(R, X), X \\== d.
                  passed(R) :- prop(R, X), \\+ bad(R, X).
                  ctx(R1, L) :- ctx(R, L0), \\+ passed(R), R < 5, findall(X, bad(R, X), Xs), append(L0, Xs, L), R1 is R + 1.
                  n_bad(R, N) :- ctx(R, _), aggregate_all(count, bad(R, _), N).
                  next(a, b). next(a, c). next(b, d). next(c, d).""")
    e.run()
    assert sorted((r, str(l)) for r, l in e.tuples("ctx")) == [(1, "[a]"), (2, "[a, b, c]")]   # (round 1's faults: b, c)
    assert {r for (r,) in e.tuples("passed")} == {2}       # (round 2: c's next is d, which passes)
    assert sorted(e.tuples("n_bad")) == [(1, 2), (2, 0)]
