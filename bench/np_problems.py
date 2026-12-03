"""NP-complete (and #P-complete) problems as Datalog with semirings, finite sets and constraints,
each with an instance generator and a standard Python solution of the same problem.

A problem is a dict:
    program: str                     the Datalog program
    instance(size, seed) -> (facts, data)   facts for the engine, data for the baseline
    baseline(data) -> answer         the standard Python / numpy solution
    answer(engine) -> answer         read the engine's answer
    engine: dict                     Engine keyword arguments (domain, ...)
    sizes: {"test": ..., "bench": ...}

Families (how the problem is formulated):
    pseudo-polynomial DP over numbers — semirings ((max, +), (min, +), counting, Boolean)
    DP over subsets — finite-set values ({X}, \\/, /\\, \\, notin, card) with semirings
    DP along a path decomposition — a window of the last w elements as a set, or as one
      finite-domain constraint (CLP(FD))
"""
from __future__ import annotations

import heapq
import itertools
import random

import numpy as np

INF = float("inf")


def _one(eng, pred, default=None):
    rows = eng.tuples(pred)
    return next(iter(rows))[0] if rows else default


# --------------------------------------------------------------------------- pseudo-polynomial
SUBSET_SUM = r"""
ss(0, 0) :- start(_).
ss(I, S) :- item(I, _), I0 is I - 1, ss(I0, S).
ss(I, S) :- item(I, W), I0 is I - 1, ss(I0, S0), S is S0 + W, target(T), S <= T.
yes(T) :- last(I), target(T), ss(I, T).
"""


def subset_sum_instance(size, seed, partition=False):
    n, wmax = size
    rng = random.Random(seed)
    ws = [rng.randrange(1, wmax) for _ in range(n)]
    T = sum(ws) // 2 if partition else rng.randrange(sum(ws) // 4, sum(ws) // 2)
    if partition and sum(ws) % 2:
        ws[0] += 1
        T = sum(ws) // 2
    facts = {"start": [(0,)], "item": [(i + 1, w) for i, w in enumerate(ws)], "target": [(T,)], "last": [(n,)]}
    return facts, (ws, T)


def subset_sum_baseline(data):
    ws, T = data
    bits, mask = 1, (1 << (T + 1)) - 1          # the standard big-integer bitset DP
    for w in ws:
        bits = (bits | (bits << w)) & mask
    return bool(bits >> T & 1)


COUNT_SUBSETS = r"""
ways(0, 0, sum(N)) :- start(_), N = 1.
ways(I, S, sum(N)) :- item(I, _), I0 is I - 1, ways(I0, S, N).
ways(I, S, sum(N)) :- item(I, W), I0 is I - 1, ways(I0, S0, N), S is S0 + W, target(T), S <= T.
count(sum(N)) :- last(I), target(T), ways(I, T, N).
"""


def count_subsets_baseline(data):
    ws, T = data
    ways = [1] + [0] * T                          # the textbook list DP (exact integers)
    for w in ws:
        for s in range(T, w - 1, -1):
            ways[s] += ways[s - w]
    return ways[T]


KNAPSACK = r"""
best(0, 0, max(V)) :- start(_), V = 0.
best(I, W, max(V)) :- item(I, _, _), I0 is I - 1, best(I0, W, V).
best(I, W, max(V)) :- item(I, WI, VI), I0 is I - 1, best(I0, W0, V0), W is W0 + WI, cap(C), W <= C, V is V0 + VI.
opt(max(V)) :- last(I), best(I, _, V).
"""


def knapsack_instance(size, seed):
    n, C = size
    rng = random.Random(seed)
    items = [(rng.randrange(10, 100), rng.randrange(1, 100)) for _ in range(n)]
    facts = {"start": [(0,)], "item": [(i + 1, w, v) for i, (w, v) in enumerate(items)], "cap": [(C,)], "last": [(n,)]}
    return facts, (items, C)


def knapsack_baseline(data):
    items, C = data
    best = np.full(C + 1, -1, dtype=np.int64)      # numpy DP over capacities
    best[0] = 0
    for w, v in items:
        take = np.full(C + 1, -1, dtype=np.int64)
        take[w:] = np.where(best[:-w] >= 0, best[:-w] + v, -1)
        best = np.maximum(best, take)
    return int(best.max())


CHANGE = r"""
mc(0, min(K)) :- start(_), K = 0.
mc(V, min(K)) :- mc(V0, K0), coin(C), V is V0 + C, amount(A), V <= A, K is K0 + 1.
coins(min(K)) :- amount(A), mc(A, K).
"""


def change_instance(size, seed):
    k, A = size
    rng = random.Random(seed)
    coins = sorted({rng.randrange(7, 400) for _ in range(k)})
    return {"start": [(0,)], "coin": [(c,) for c in coins], "amount": [(A,)]}, (coins, A)


def change_baseline(data):
    coins, A = data
    best = [0] + [INF] * A                         # the textbook unbounded DP
    for v in range(1, A + 1):
        b = INF
        for c in coins:
            if c <= v and best[v - c] + 1 < b:
                b = best[v - c] + 1
        best[v] = b
    return None if best[A] == INF else best[A]


LATE_JOBS = r"""
% 1 || sum w_j U_j (Lawler & Moore): jobs in due-date order; T = total time of the on-time jobs
ontime(0, 0, max(W)) :- start(_), W = 0.
ontime(I, T, max(W)) :- job(I, _, _, _), I0 is I - 1, ontime(I0, T, W).
ontime(I, T, max(W)) :- job(I, P, D, WJ), I0 is I - 1, ontime(I0, T0, W0), T is T0 + P, T <= D, W is W0 + WJ.
kept(max(W)) :- last(I), ontime(I, _, W).
"""


def late_jobs_instance(size, seed):
    n, pmax = size
    rng = random.Random(seed)
    jobs = [(rng.randrange(1, pmax), rng.randrange(1, 100)) for _ in range(n)]
    total = sum(p for p, _ in jobs)
    jobs = sorted(((p, rng.randrange(p, max(p + 1, total // 2)), w) for p, w in jobs), key=lambda j: j[1])
    facts = {"start": [(0,)], "job": [(i + 1, p, d, w) for i, (p, d, w) in enumerate(jobs)], "last": [(n,)]}
    return facts, jobs


def late_jobs_baseline(jobs):
    D = max(d for _, d, _ in jobs)
    best = np.full(D + 1, -1, dtype=np.int64)       # numpy DP over the on-time load
    best[0] = 0
    for p, d, w in jobs:
        take = np.full(D + 1, -1, dtype=np.int64)
        take[p:d + 1] = np.where(best[:d + 1 - p] >= 0, best[:d + 1 - p] + w, -1)
        best = np.maximum(best, take)
    return int(best.max())


# --------------------------------------------------------------------------- subsets
TSP = r"""
% Held & Karp: hp(S, V, C) = the cheapest path from city 0 through exactly S, ending in V
hp({0}, 0, min(C)) :- start(_), C = 0.
hp(S2, W, min(C)) :- hp(S, V, C0), d(V, W, D), W notin S, S2 is S \/ {W}, C is C0 + D.
tour(min(C)) :- n(N), hp(S, V, C0), S is {0..N - 1}, d(V, 0, D), C is C0 + D.
"""


def tsp_instance(n, seed):
    rng = random.Random(seed)
    pts = [(rng.random(), rng.random()) for _ in range(n)]
    D = [[int(1000 * ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5) for b in pts] for a in pts]
    facts = {"start": [(0,)], "n": [(n,)], "d": [(i, j, D[i][j]) for i in range(n) for j in range(n) if i != j]}
    return facts, D


def tsp_baseline(D):
    """Held–Karp, vectorized with numpy over the end city (the usual Python implementation)."""
    n = len(D)
    Dm = np.array(D, dtype=np.int64)
    big = np.iinfo(np.int64).max // 4
    dp = np.full((1 << n, n), big, dtype=np.int64)
    dp[1, 0] = 0
    for S in range(1, 1 << n, 2):                  # sets containing city 0, in increasing order
        row = dp[S]
        if row.min() >= big:
            continue
        cand = row[:, None] + Dm                     # extend by any city W
        best = cand.min(0)
        for W in range(1, n):
            if not S >> W & 1:
                S2 = S | 1 << W
                if best[W] < dp[S2, W]:
                    dp[S2, W] = best[W]
    full = (1 << n) - 1
    return int((dp[full] + Dm[:, 0]).min())


HAM_COUNT = r"""
% the number of Hamiltonian paths (directed), by the counting semiring over (visited set, end)
ways(S, V, sum(K)) :- node(V), S is {V}, K = 1.
ways(S2, W, sum(K)) :- ways(S, V, K), e(V, W), W notin S, S2 is S \/ {W}.
paths(sum(K)) :- n(N), ways(S, _, K), S is {0..N - 1}.
"""


def ham_instance(size, seed):
    n, p = size
    rng = random.Random(seed)
    edges = [(a, b) for a in range(n) for b in range(n) if a != b and rng.random() < p]
    return {"n": [(n,)], "node": [(v,) for v in range(n)], "e": edges}, (n, edges)


def ham_baseline(data):
    """Counting DP over (set, end), vectorized with numpy over all sets of each size."""
    n, edges = data
    succ = [[] for _ in range(n)]
    for a, b in edges:
        succ[a].append(b)
    dp = np.zeros((1 << n, n), dtype=np.int64)
    for v in range(n):
        dp[1 << v, v] = 1
    masks = np.arange(1 << n, dtype=np.int64)
    pc = np.zeros(1 << n, dtype=np.int64)
    for b in range(n):
        pc += (masks >> b) & 1
    for r in range(1, n):
        M = masks[pc == r]
        for v in range(n):
            Mv = M[(M >> v) & 1 == 1]
            c = dp[Mv, v]
            nz = c != 0
            Mv, c = Mv[nz], c[nz]
            for w in succ[v]:
                ok = (Mv >> w) & 1 == 0
                np.add.at(dp[:, w], Mv[ok] | (1 << w), c[ok])
    return int(dp[(1 << n) - 1].sum())


STEINER = r"""
% Dreyfus & Wagner: st(S, V, C) = the cheapest tree connecting terminals S and node V
st(S, V, min(C)) :- terminal(I, V), S is {I}, C = 0.
st(S, W, min(C)) :- st(S, V, C0), e(V, W, D), C is C0 + D.
st(S, V, min(C)) :- st(S1, V, C1), st(S2, V, C2), S1 /\ S2 #= {}, S is S1 \/ S2, C is C1 + C2.
steiner(min(C)) :- k(K), st(S, _, C), S is {0..K - 1}.
"""


def steiner_instance(size, seed):
    n, k, deg = size
    rng = random.Random(seed)
    edges = {}
    for v in range(1, n):  # connected: a random tree plus extra edges
        u = rng.randrange(v)
        edges[(u, v)] = rng.randrange(1, 50)
    for _ in range(n * (deg - 1) // 2):
        a, b = rng.randrange(n), rng.randrange(n)
        if a != b:
            edges[(min(a, b), max(a, b))] = rng.randrange(1, 50)
    terms = rng.sample(range(n), k)
    e = [(a, b, w) for (a, b), w in edges.items()] + [(b, a, w) for (a, b), w in edges.items()]
    facts = {"terminal": [(i, v) for i, v in enumerate(terms)], "e": e, "k": [(k,)]}
    return facts, (n, e, terms)


def steiner_baseline(data):
    """Dreyfus–Wagner with Dijkstra (the textbook O(3^k n + 2^k m log n) algorithm)."""
    n, e, terms = data
    adj = [[] for _ in range(n)]
    for a, b, w in e:
        adj[a].append((b, w))
    k = len(terms)
    dp = [[INF] * n for _ in range(1 << k)]
    for i, t in enumerate(terms):
        dp[1 << i][t] = 0
    for S in range(1, 1 << k):
        row = dp[S]
        sub = (S - 1) & S
        while sub:
            if sub < S ^ sub:  # each split once
                a, b = dp[sub], dp[S ^ sub]
                for v in range(n):
                    c = a[v] + b[v]
                    if c < row[v]:
                        row[v] = c
            sub = (sub - 1) & S
        pq = [(c, v) for v, c in enumerate(row) if c < INF]
        heapq.heapify(pq)
        while pq:
            c, v = heapq.heappop(pq)
            if c > row[v]:
                continue
            for w, d in adj[v]:
                if c + d < row[w]:
                    row[w] = c + d
                    heapq.heappush(pq, (c + d, w))
    return int(min(dp[(1 << k) - 1]))


SET_COVER = r"""
% the fewest sets covering the universe {0..N-1}: a shortest path over covered sets
cov({}, min(K)) :- start(_), K = 0.
cov(C2, min(K)) :- cov(C, K0), fam(_, F), C2 is C \/ F, C2 != C, K is K0 + 1.
cover(min(K)) :- n(N), cov(C, K), C is {0..N - 1}.
"""


def set_cover_instance(size, seed):
    n, m, p = size
    rng = random.Random(seed)
    fam = set()
    while len(fam) < m:
        fam.add(sum(1 << x for x in range(n) if rng.random() < p) or 1)
    fam = sorted(fam) + [1 << x for x in range(n)]  # (always coverable)
    return {"start": [(0,)], "n": [(n,)], "fam": list(enumerate(fam))}, (n, fam)


def set_cover_baseline(data):
    n, fam = data
    full = (1 << n) - 1
    dist = np.full(1 << n, -1, dtype=np.int64)     # breadth-first search over covered sets
    dist[0] = 0
    frontier = np.array([0], dtype=np.int64)
    famv = np.array(fam, dtype=np.int64)
    k = 0
    while dist[full] < 0:
        k += 1
        nxt = np.unique((frontier[:, None] | famv[None, :]).ravel())
        nxt = nxt[dist[nxt] < 0]
        dist[nxt] = k
        frontier = nxt
    return int(dist[full])


EXACT_COVER = r"""
% the number of exact covers of {0..N-1}: always cover the smallest uncovered element first
ec({}, sum(K)) :- start(_), K = 1.
ec(S2, sum(K)) :- ec(S, K), n(N), U is {0..N - 1} \ S, U != {}, L is U \ (U - 1),
                  fam(_, F), L subset F, S /\ F #= {}, S2 is S \/ F.
covers(sum(K)) :- n(N), ec(S, K), S is {0..N - 1}.
"""


def exact_cover_instance(size, seed):
    n, m, kmax = size
    rng = random.Random(seed)
    fam = set()
    while len(fam) < m:
        k = rng.randrange(1, kmax + 1)
        fam.add(sum(1 << x for x in rng.sample(range(n), k)))
    return {"start": [(0,)], "n": [(n,)], "fam": list(enumerate(sorted(fam)))}, (n, sorted(fam))


def _popcount64(x):
    x = x - ((x >> 1) & 0x5555555555555555)
    x = (x & 0x3333333333333333) + ((x >> 2) & 0x3333333333333333)
    x = (x + (x >> 4)) & 0x0F0F0F0F0F0F0F0F
    return (x * 0x0101010101010101) >> 56 & 0xFF


def exact_cover_baseline(data, chunk=1 << 22):
    """The same DP vectorized with numpy: states in order of covered-element count (each set
    adds at least one); all states whose smallest uncovered element is x extend by every
    disjoint set containing x at once; counts merged by sort + reduceat. (About 3x faster
    than memoized recursion over reachable states — Algorithm X with a memo — which in turn
    is far faster than a loop over all subsets.)"""
    n, fam = data
    full = (1 << n) - 1
    famv = np.array(fam, dtype=np.int64)
    by_el = [famv[(famv >> x) & 1 == 1] for x in range(n)]
    buckets = {0: [(np.array([0], dtype=np.int64), np.array([1], dtype=np.int64))]}
    for r in range(n + 1):
        parts = buckets.pop(r, [])
        if not parts:
            continue
        S = np.concatenate([p[0] for p in parts])
        C = np.concatenate([p[1] for p in parts])
        o = np.argsort(S, kind="stable")
        S, C = S[o], C[o]
        first = np.ones(len(S), dtype=bool)
        first[1:] = S[1:] != S[:-1]
        idx = np.flatnonzero(first)
        C, S = np.add.reduceat(C, idx), S[idx]
        if r == n:
            return int(C[S == full].sum())
        U = full & ~S
        low = _popcount64((U & -U) - 1)
        for x in range(n):
            sel = low == x
            if not sel.any():
                continue
            Sx, Cx, F = S[sel], C[sel], by_el[x]
            step = max(1, chunk // max(1, len(F)))
            for a in range(0, len(Sx), step):
                s_, c_ = Sx[a:a + step, None], Cx[a:a + step, None]
                ok = (s_ & F[None, :]) == 0
                new = (s_ | F[None, :])[ok]
                cnt = np.broadcast_to(c_, ok.shape)[ok]
                pcs = _popcount64(new)
                for p in np.unique(pcs):
                    m = pcs == p
                    buckets.setdefault(int(p), []).append((new[m], cnt[m]))
    return 0


SEQUENCING = r"""
% 1 | r_j | deadlines (sequencing within intervals): the earliest finish of each job set
done({}, min(T)) :- start(_), T = 0.
done(S2, min(T)) :- done(S, T0), job(J, R, P, D), J notin S, T is max(T0, R) + P, T <= D, S2 is S \/ {J}.
feasible(T) :- n(N), done(S, T), S is {0..N - 1}.
"""


def sequencing_instance(size, seed):
    n = size
    rng = random.Random(seed)
    jobs, t = [], 0
    for j in range(n):  # a hidden feasible order, then loosened windows
        p = rng.randrange(1, 20)
        r = max(0, t - rng.randrange(0, 40))
        t = max(t, r) + p
        jobs.append((j, r, p, t + rng.randrange(0, 60)))
    return {"start": [(0,)], "n": [(n,)], "job": jobs}, jobs


def sequencing_baseline(jobs):
    n = len(jobs)
    big = 1 << 60
    best = np.full(1 << n, big, dtype=np.int64)    # numpy DP over job sets
    best[0] = 0
    masks = np.arange(1 << n, dtype=np.int64)
    for size in range(n):
        S = masks[(best < big) & (np.bitwise_count(masks) == size)] if hasattr(np, "bitwise_count") else \
            np.array([m for m in range(1 << n) if bin(m).count("1") == size and best[m] < big], dtype=np.int64)
        for j, r, p, d in jobs:
            T = np.maximum(best[S], r) + p
            ok = ((S >> j) & 1 == 0) & (T <= d)
            np.minimum.at(best, S[ok] | (1 << j), T[ok])
    return None if best[(1 << n) - 1] >= big else int(best[(1 << n) - 1])


# --------------------------------------------------------------------------- path decompositions
def _window_graph(n, w, p, seed):
    rng = random.Random(seed)
    nb = {i: sum(1 << d for d in range(1, w + 1) if i - d >= 1 and rng.random() < p) for i in range(1, n + 1)}
    return nb


MIS = r"""
% maximum independent set, bandwidth w: S = the chosen ones among the last w vertices
% (bit d: vertex I - d); nb(I, N): the offsets of I's earlier neighbours
mis(0, {}, max(K)) :- start(_), K = 0.
mis(I, S2, max(K)) :- mis(I0, S, K), nb(I, _), I0 is I - 1, w(W), S2 is (S * 2) /\ {1..W}.
mis(I, S2, max(K)) :- mis(I0, S, K0), nb(I, N), I0 is I - 1, w(W), S1 is (S * 2) /\ {1..W},
                      S1 /\ N #= {}, S2 is S1 \/ {0}, K is K0 + 1.
best(max(K)) :- n(N), mis(N, _, K).
"""


def mis_instance(size, seed):
    n, w, p = size
    nb = _window_graph(n, w, p, seed)
    return {"start": [(0,)], "w": [(w,)], "n": [(n,)], "nb": list(nb.items())}, (n, w, nb)


def mis_baseline(data):
    n, w, nb = data
    full = (1 << (w + 1)) - 1
    states = {0: 0}                                # dict DP over window states
    for i in range(1, n + 1):
        nxt = {}
        N = nb[i]
        for S, k in states.items():
            s1 = (S << 1) & full & ~1
            if nxt.get(s1, -1) < k:
                nxt[s1] = k
            if not s1 & N and nxt.get(s1 | 1, -1) < k + 1:
                nxt[s1 | 1] = k + 1
        states = nxt
    return max(states.values())


MAXCUT = r"""
% maximum cut, bandwidth w: S = the side-1 vertices among the last w (bit d: vertex I - d)
cut(0, {}, max(K)) :- start(_), K = 0.
cut(I, S2, max(K)) :- cut(I0, S, K0), nb(I, N), I0 is I - 1, w(W), S2 is (S * 2) /\ {1..W},
                      K is K0 + card(S2 /\ N).
cut(I, S2, max(K)) :- cut(I0, S, K0), nb(I, N), I0 is I - 1, w(W), S1 is (S * 2) /\ {1..W},
                      S2 is S1 \/ {0}, K is K0 + card(N \ S1).
best(max(K)) :- n(N), cut(N, _, K).
"""


def maxcut_baseline(data):
    n, w, nb = data
    full = (1 << (w + 1)) - 1
    states = {0: 0}
    for i in range(1, n + 1):
        nxt = {}
        N = nb[i]
        for S, k in states.items():
            s1 = (S << 1) & full & ~1
            for side in (0, 1):
                s2 = s1 | side
                gain = bin(N & ~s1).count("1") if side else bin(N & s1).count("1")
                if nxt.get(s2, -1) < k + gain:
                    nxt[s2] = k + gain
        states = nxt
    return max(states.values())


SHARP_SAT = r"""
% the number of models of a CNF whose clauses span at most w consecutive variables. A state
% S: the true ones among the last w variables (bit d: variable I - d); cl(I, P, N): a clause
% ending at variable I with positive / negative literals at offsets P / N
win({}).
win(S2) :- win(S), slot(X), S2 is S \/ {X}.
bad(I, S) :- cl(I, P, N), win(S), S /\ P #= {}, N \ S #= {}.
models(0, {}, sum(K)) :- start(_), K = 1.
models(I, S2, sum(K)) :- models(I0, S, K), var(I), I0 is I - 1, w(W), S2 is (S * 2) /\ {1..W - 1}, \+ bad(I, S2).
models(I, S2, sum(K)) :- models(I0, S, K), var(I), I0 is I - 1, w(W), S2 is ((S * 2) /\ {1..W - 1}) \/ {0},
                         \+ bad(I, S2).
count(sum(K)) :- n(N), models(N, _, K).
"""


def sharp_sat_instance(size, seed):
    n, w, dens = size  # dens: clauses per variable (a fraction: some variables get one more)
    rng = random.Random(seed)
    clauses = []
    for i in range(1, n + 1):
        for _ in range(int(dens) + (rng.random() < dens - int(dens))):
            k = rng.randrange(2, 4)
            offs = rng.sample(range(min(w, i)), min(k, min(w, i)))
            if 0 not in offs:
                offs[0] = 0
            pos = sum(1 << d for d in offs if rng.random() < 0.5)
            neg = sum(1 << d for d in offs) & ~pos
            clauses.append((i, pos, neg))
    facts = {"start": [(0,)], "w": [(w,)], "n": [(n,)], "var": [(i,) for i in range(1, n + 1)],
             "slot": [(d,) for d in range(w)], "cl": sorted(set(clauses))}
    return facts, (n, w, sorted(set(clauses)))


def sharp_sat_baseline(data):
    n, w, clauses = data
    by = {}
    for i, p, q in clauses:
        by.setdefault(i, []).append((p, q))
    full = (1 << w) - 1
    states = {0: 1}                                # dict DP over window assignments
    for i in range(1, n + 1):
        nxt = {}
        cls = by.get(i, [])
        for S, k in states.items():
            for b in (0, 1):
                s2 = ((S << 1) & full & ~1) | b
                if all(s2 & p or q & ~s2 for p, q in cls):
                    nxt[s2] = nxt.get(s2, 0) + k
        states = nxt
    return sum(states.values())


SAT = r"""
% satisfiability of a CNF whose clauses span at most w consecutive variables: the same
% window states as #SAT, as plain reachability (no counts)
win({}).
win(S2) :- win(S), slot(X), S2 is S \/ {X}.
bad(I, S) :- cl(I, P, N), win(S), S /\ P #= {}, N \ S #= {}.
sat(0, {}) :- start(_).
sat(I, S2) :- sat(I0, S), var(I), I0 is I - 1, w(W), S2 is (S * 2) /\ {1..W - 1}, \+ bad(I, S2).
sat(I, S2) :- sat(I0, S), var(I), I0 is I - 1, w(W), S2 is ((S * 2) /\ {1..W - 1}) \/ {0}, \+ bad(I, S2).
satisfiable(N) :- n(N), sat(N, _).
"""


def sat_baseline(data):
    n, w, clauses = data
    by = {}
    for i, p, q in clauses:
        by.setdefault(i, []).append((p, q))
    full = (1 << w) - 1
    states = {0}                                   # set DP over window assignments
    for i in range(1, n + 1):
        cls = by.get(i, [])
        states = {s2 for S in states for s2 in (((S << 1) & full & ~1), ((S << 1) & full) | 1)
                  if all(s2 & p or q & ~s2 for p, q in cls)}
    return bool(states)


def _coloring():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "python" / "coloring"))
    import coloring
    return coloring


def coloring_instance(size, seed):
    n, w, p = size
    C = _coloring()
    edges, facts = C.instance(n, w, p, seed)
    return facts, (n, w, edges)


def coloring_baseline(data):
    return _coloring().python_dp(*data)



# --------------------------------------------------------------------------- semiring tables
# The same problems with WEIGHTED finite-domain constraints: a key (the stage) holds one table
# of semiring values over its constrained variables — knapsack's capacities, a window's
# assignment — instead of one tuple per entry. GPU: one parallel pass per stage (pdl/wgpu.py).
KNAPSACK_T = r"""
best(I ; W, max(V)) :- start(I), W = 0, V = 0.
best(I ; W, max(V)) :- item(I, _, _), I0 is I - 1, best(I0 ; W, V).
best(I ; W, max(V)) :- item(I, WI, VI), I0 is I - 1, best(I0 ; W0, V0), W is W0 + WI, V is V0 + VI.
opt(max(V)) :- last(I), best(I ; W, V).
"""

COUNT_SUBSETS_T = r"""
ways(I ; S, sum(N)) :- start(I), S = 0, N = 1.
ways(I ; S, sum(N)) :- item(I, _), I0 is I - 1, ways(I0 ; S, N).
ways(I ; S, sum(N)) :- item(I, W), I0 is I - 1, ways(I0 ; S0, N), S is S0 + W.
count(sum(N)) :- last(I), target(T), ways(I ; S, N), S = T.
"""

CHANGE_T = r"""
mc(; A, min(K)) :- start(_), A = 0, K = 0.
mc(; A, min(K)) :- mc(; A0, K0), coin(C), A is A0 + C, K is K0 + 1.
coins(min(K)) :- amount(T), mc(; A, K), A = T.
"""


def count_subsets_numpy(data):
    ws, T = data
    ways = np.zeros(T + 1, dtype=np.int64)         # numpy DP (exact while counts < 2^63)
    ways[0] = 1
    for w in ws:
        if w <= T:
            ways[w:] = ways[w:] + ways[:-w].copy()
    return int(ways[T])


def _window_vars(w, prefix="X"):
    return [f"{prefix}{d}" for d in range(1, w + 1)]


def mis_table_program(w):
    """X_d: vertex I - d + 1 is chosen (key I); E_d: vertex I is adjacent to vertex I - d."""
    X, E = _window_vars(w), _window_vars(w, "E")
    zero = ", ".join(f"{x} = 0" for x in X)
    cons = ", ".join(f"C + {e} * {x} <= 1" for e, x in zip(E, X))
    return (f"mis(I ; {', '.join(X)}, max(K)) :- start(I), {zero}, K = 0.\n"
            f"mis(I ; C, {', '.join(X[:-1])}, max(K)) :- mis(I0 ; {', '.join(X)}, K0), vert(I, {', '.join(E)}), "
            f"I0 is I - 1, {cons}, K is K0 + C.\n"
            f"best(max(K)) :- n(N), mis(N ; {', '.join(X)}, K).\n")


def maxcut_table_program(w):
    X, E = _window_vars(w), _window_vars(w, "E")
    zero = ", ".join(f"{x} = 0" for x in X)
    gain = " + ".join(f"{e} * (C + {x} - 2 * C * {x})" for e, x in zip(E, X))  # edges cut: C xor X_d
    return (f"cut(I ; {', '.join(X)}, max(K)) :- start(I), {zero}, K = 0.\n"
            f"cut(I ; C, {', '.join(X[:-1])}, max(K)) :- cut(I0 ; {', '.join(X)}, K0), vert(I, {', '.join(E)}), "
            f"I0 is I - 1, K is K0 + {gain}.\n"
            f"best(max(K)) :- n(N), cut(N ; {', '.join(X)}, K).\n")


def window_table_instance(size, seed):
    n, w, p = size
    nb = _window_graph(n, w, p, seed)
    vert = [(i,) + tuple((nb[i] >> d) & 1 for d in range(1, w + 1)) for i in range(1, n + 1)]
    return {"start": [(0,)], "n": [(n,)], "vert": vert}, (n, w, nb)


def _window_numpy(data, cut):
    """The window DP vectorized with numpy over all 2^w window states (bit d-1: vertex I-d+1)."""
    n, w, nb = data
    size, half = 1 << w, 1 << (w - 1)
    idx = np.arange(size, dtype=np.int64)
    pc = np.zeros(size, dtype=np.int64)            # popcounts of all states
    for d in range(w):
        pc += (idx >> d) & 1
    T = np.full(size, -1, dtype=np.int64)
    T[0] = 0
    for i in range(1, n + 1):
        N = nb[i] >> 1                             # neighbours, as window bits
        if cut:
            v0 = np.where(T >= 0, T + pc[idx & N], -1)            # vertex i on side 0
            v1 = np.where(T >= 0, T + pc[~idx & N & (size - 1)], -1)
        else:
            v0 = T
            v1 = np.where((T >= 0) & ((idx & N) == 0), T + 1, -1)
        n0 = np.maximum(v0[:half], v0[half:])      # (the oldest vertex leaves the window)
        n1 = np.maximum(v1[:half], v1[half:])
        T = np.stack([n0, n1], axis=1).reshape(-1)
    return int(T.max())


def mis_numpy(data):
    return _window_numpy(data, cut=False)


def maxcut_numpy(data):
    return _window_numpy(data, cut=True)

PROBLEMS = {
    "subset sum": dict(family="pseudo-polynomial", semiring="Boolean", program=SUBSET_SUM,
                       instance=subset_sum_instance, baseline=subset_sum_baseline,
                       answer=lambda e: bool(e.tuples("yes")),
                       sizes={"test": (12, 30), "bench": (300, 400)},
                       python="big-integer bitset DP"),
    "partition": dict(family="pseudo-polynomial", semiring="Boolean", program=SUBSET_SUM,
                      instance=lambda s, seed: subset_sum_instance(s, seed, partition=True),
                      baseline=subset_sum_baseline, answer=lambda e: bool(e.tuples("yes")),
                      sizes={"test": (12, 30), "bench": (300, 400)}, python="big-integer bitset DP"),
    "#subset sum": dict(family="pseudo-polynomial", semiring="counting", program=COUNT_SUBSETS,
                        instance=subset_sum_instance, baseline=count_subsets_baseline,
                        answer=lambda e: _one(e, "count", 0),
                        sizes={"test": (12, 30), "bench": (40, 3000)}, python="list DP"),
    "0/1 knapsack": dict(family="pseudo-polynomial", semiring="(max, +)", program=KNAPSACK,
                         instance=knapsack_instance, baseline=knapsack_baseline,
                         answer=lambda e: _one(e, "opt"), sizes={"test": (12, 300), "bench": (300, 5000)},
                         python="numpy DP"),
    "change making": dict(family="pseudo-polynomial", semiring="(min, +)", program=CHANGE,
                          instance=change_instance, baseline=change_baseline,
                          answer=lambda e: _one(e, "coins"), sizes={"test": (5, 300), "bench": (40, 100_000)},
                          python="list DP"),
    "weighted late jobs": dict(family="pseudo-polynomial", semiring="(max, +)", program=LATE_JOBS,
                               instance=late_jobs_instance, baseline=late_jobs_baseline,
                               answer=lambda e: _one(e, "kept"), sizes={"test": (12, 20), "bench": (300, 60)},
                               python="numpy DP"),
    "TSP": dict(family="subsets", semiring="(min, +)", program=TSP, instance=tsp_instance,
                baseline=tsp_baseline, answer=lambda e: _one(e, "tour"), sizes={"test": 7, "bench": 16, "large": 18},
                python="numpy Held–Karp"),
    "#Hamiltonian paths": dict(family="subsets", semiring="counting", program=HAM_COUNT,
                               instance=ham_instance, baseline=ham_baseline,
                               answer=lambda e: _one(e, "paths", 0), sizes={"test": (7, 0.5), "bench": (15, 0.5), "large": (18, 0.5)},
                               python="numpy DP over (set, end)"),
    "Steiner tree": dict(family="subsets", semiring="(min, +)", program=STEINER,
                         instance=steiner_instance, baseline=steiner_baseline,
                         answer=lambda e: _one(e, "steiner"), sizes={"test": (20, 4, 3), "bench": (300, 8, 4)},
                         python="Dreyfus–Wagner + Dijkstra"),
    "set cover": dict(family="subsets", semiring="(min, +)", program=SET_COVER,
                      instance=set_cover_instance, baseline=set_cover_baseline,
                      answer=lambda e: _one(e, "cover"), sizes={"test": (8, 6, 0.3), "bench": (20, 60, 0.15), "large": (23, 150, 0.12)},
                      python="numpy BFS over covered sets"),
    "#exact cover": dict(family="subsets", semiring="counting", program=EXACT_COVER,
                         instance=exact_cover_instance, baseline=exact_cover_baseline,
                         answer=lambda e: _one(e, "covers", 0), sizes={"test": (8, 20, 3), "bench": (20, 300, 4), "large": (28, 1500, 4)},
                         python="numpy DP over covered sets"),
    "sequencing with release times and deadlines": dict(
        family="subsets", semiring="(min, max-plus)", program=SEQUENCING, instance=sequencing_instance,
        baseline=sequencing_baseline, answer=lambda e: _one(e, "feasible"), sizes={"test": 7, "bench": 18},
        python="numpy DP over job sets"),
    "3-colouring (bandwidth w)": dict(
        family="path decomposition", semiring="CLP(FD)", program=None, instance=coloring_instance,
        baseline=coloring_baseline, answer=lambda e: bool(e.tuples("colourable")),
        engine=dict(domain="fd", fd_size=3), sizes={"test": (60, 4, 0.2), "bench": (20000, 5, 0.12)},
        python="dict DP over window colourings"),
    "max independent set (bandwidth w)": dict(
        family="path decomposition", semiring="(max, +)", program=MIS, instance=mis_instance,
        baseline=mis_baseline, answer=lambda e: _one(e, "best"), sizes={"test": (40, 4, 0.5), "bench": (20000, 10, 0.4)},
        python="dict DP over window states"),
    "max cut (bandwidth w)": dict(
        family="path decomposition", semiring="(max, +)", program=MAXCUT, instance=mis_instance,
        baseline=maxcut_baseline, answer=lambda e: _one(e, "best"), sizes={"test": (40, 4, 0.5), "bench": (20000, 10, 0.4)},
        python="dict DP over window states"),
    "SAT (bandwidth w)": dict(
        family="path decomposition", semiring="Boolean", program=SAT, instance=sharp_sat_instance,
        baseline=sat_baseline, answer=lambda e: bool(e.tuples("satisfiable")),
        sizes={"test": (30, 4, 1.2), "bench": (5000, 10, 1.0), "large": (2000, 16, 1.0)}, python="set DP over window assignments"),
    # (model counts of these formulas are 0 or astronomically large: a large satisfiable one
    # overflows the 62-bit counts, so #SAT is measured on a small one)
    "#SAT (bandwidth w)": dict(
        family="path decomposition", semiring="counting", program=SHARP_SAT, instance=sharp_sat_instance,
        baseline=sharp_sat_baseline, answer=lambda e: _one(e, "count", 0),
        sizes={"test": (30, 4, 1.2), "bench": (60, 10, 1.0)}, python="dict DP over window assignments"),
    # semiring tables (weighted finite-domain constraints): the tables are the DP arrays
    "0/1 knapsack (tables)": dict(
        family="semiring tables", semiring="(max, +) × FD", program=KNAPSACK_T, instance=knapsack_instance,
        baseline=knapsack_baseline, answer=lambda e: _one(e, "opt"),
        engine=lambda size: dict(domain="fd", fd_size=size[1] + 1, fd_limit=size[1] + 1),
        sizes={"test": (12, 300), "bench": (300, 5000), "large": (200, 400_000)}, python="numpy DP"),
    "#subset sum (tables)": dict(
        family="semiring tables", semiring="counting × FD", program=COUNT_SUBSETS_T, instance=subset_sum_instance,
        baseline=count_subsets_numpy, answer=lambda e: _one(e, "count", 0),
        engine=lambda size: dict(domain="fd", fd_size=_target(size) + 1, fd_limit=_target(size) + 1),
        sizes={"test": (12, 30), "bench": (40, 3000), "large": (60, 40_000)}, python="numpy DP"),
    "change making (tables)": dict(
        family="semiring tables", semiring="(min, +) × FD", program=CHANGE_T, instance=change_instance,
        baseline=change_baseline, answer=lambda e: _one(e, "coins"),
        engine=lambda size: dict(domain="fd", fd_size=size[1] + 1, fd_limit=size[1] + 1),
        sizes={"test": (5, 300), "bench": (40, 100_000)}, python="list DP"),
    "max independent set (tables)": dict(
        family="semiring tables", semiring="(max, +) × FD", program=lambda size: mis_table_program(size[1]),
        instance=window_table_instance, baseline=mis_numpy, answer=lambda e: _one(e, "best"),
        engine=lambda size: dict(domain="fd", fd_size=2, fd_limit=1 << (size[1] + 1)),
        sizes={"test": (40, 4, 0.5), "bench": (20000, 10, 0.4), "large": (400, 18, 0.3)},
        python="numpy DP over all window states"),
    "max cut (tables)": dict(
        family="semiring tables", semiring="(max, +) × FD", program=lambda size: maxcut_table_program(size[1]),
        instance=window_table_instance, baseline=maxcut_numpy, answer=lambda e: _one(e, "best"),
        engine=lambda size: dict(domain="fd", fd_size=2, fd_limit=1 << (size[1] + 1)),
        sizes={"test": (40, 4, 0.5), "bench": (20000, 10, 0.4), "large": (400, 18, 0.3)},
        python="numpy DP over all window states"),
}


def _target(size):
    return subset_sum_instance(size, 1)[1][1]


def engine_of(name, size):
    e = PROBLEMS[name].get("engine", {})
    return e(size) if callable(e) else e


def program_of(name, size):
    p = PROBLEMS[name]
    if p["program"] is None:  # 3-colouring: the program depends on the width
        return _coloring().program(size[1])
    return p["program"](size) if callable(p["program"]) else p["program"]
