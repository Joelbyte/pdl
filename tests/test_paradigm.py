"""Prolog search over PLATO Datalog: the road-network example (demand-mode (min, +) distances,
one gpu_batch/1 round, Prolog searching orders) against Dijkstra and brute force in Python."""
import heapq
import itertools
import os

import pytest

janus_swi = pytest.importorskip("janus_swi")
from pdl import swi  # noqa: E402

EX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "lp")


@pytest.fixture(scope="module")
def pl():
    janus = swi.init_prolog()
    janus.consult(os.path.join(EX, "route", "route.pl"))
    return janus


def grid(n):
    adj = {}
    for a in range(n * n):
        x, y = a % n, a // n
        for b in ([a + 1] if x + 1 < n else []) + ([a + n] if y + 1 < n else []):
            w = 1 + (a * 7 + b * 13) % 9
            adj.setdefault(a, []).append((b, w))
            adj.setdefault(b, []).append((a, w))
    return adj


def dijkstra(adj, s):
    dist, pq = {s: 0}, [(0, s)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        for v, w in adj[u]:
            if d + w < dist.get(v, 1 << 60):
                dist[v] = d + w
                heapq.heappush(pq, (d + w, v))
    return dist


@pytest.mark.parametrize("n,sites", [(12, [5, 77, 143, 30]), (40, [1234, 400, 1599, 777, 999])])
def test_best_route(pl, n, sites):
    pl.query_once("grid(N)", {"N": n})
    b0 = pl.query_once("gpu_batch_stats(S)")["S"]
    r = pl.query_once("best_route(0, Sites, Route, Cost)", {"Sites": sites})
    b1 = pl.query_once("gpu_batch_stats(S)")["S"]
    adj = grid(n)
    d = {s: dijkstra(adj, s) for s in [0] + sites}
    best = min(sum(d[a][b] for a, b in zip((0,) + p, p + (0,))) for p in itertools.permutations(sites))
    assert r["Cost"] == best
    route = (0,) + tuple(r["Route"]) + (0,)
    assert sum(d[a][b] for a, b in zip(route, route[1:])) == best
    assert b1["rounds"] - b0["rounds"] == 1  # every distance query in one GPU round


def test_knapsack_with_conflicts():
    """examples/lp/knapsack_bound/knapsack_bound.pl: the GPU dynamic-programming bound + fastfd's branch and
    bound, and fastfd alone, against brute force on random instances with conflicts."""
    j = swi.init_prolog()
    j.consult(os.path.join(EX, "knapsack_bound", "knapsack_bound.pl"), module="knapsack_ex")    # (fastfd's #= stays out of user)
    import random
    rng = random.Random(5)
    for _ in range(10):
        n = rng.randint(2, 10)
        ws = [rng.randint(1, 9) for _ in range(n)]
        us = [rng.randint(1, 20) for _ in range(n)]
        K = rng.randint(0, sum(ws))
        cs = sorted({tuple(sorted(rng.sample(range(1, n + 1), 2))) for _ in range(rng.randint(0, n))})
        best = max(sum(u for u, x in zip(us, xs) if x)
                   for xs in itertools.product((0, 1), repeat=n)
                   if sum(w for w, x in zip(ws, xs) if x) <= K and all(not (xs[a - 1] and xs[b - 1]) for a, b in cs))
        for pred in ("knapsack", "knapsack_plain"):
            r = j.query_once(f"knapsack_ex:{pred}(Ws, Us, K, Cs, Xs, V)", {"Ws": ws, "Us": us, "K": K, "Cs": [list(c) for c in cs]})
            assert r["truth"] and r["V"] == best, (pred, ws, us, K, cs, r)
            xs = r["Xs"]
            assert sum(w * x for w, x in zip(ws, xs)) <= K and all(xs[a - 1] + xs[b - 1] <= 1 for a, b in cs)
            assert sum(u * x for u, x in zip(us, xs)) == best
