"""0/1 knapsack (NP-complete) by the pseudo-polynomial dynamic program, as Datalog.

    python examples/python/knapsack/knapsack.py [N ITEMS] [CAPACITY]

best(I, W, max(V)): the best value using items 1..I with total weight exactly W. The max head
is the (max, +) semiring; the same rules with sum count the subsets of each weight (the
counting semiring). Time grows with items × capacity, not 2^items — efficient when the
capacity is moderate. Results are checked against a numpy implementation of the same DP.
"""
from __future__ import annotations

import random
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # (the repository: pdl)
from pdl import Engine  # noqa: E402

KNAPSACK = """
best(I, W, max(V)) :- start(I, W, V).
best(I, W, max(V)) :- item(I, _, _), I0 is I - 1, best(I0, W, V).                  % skip item I
best(I, W, max(V)) :- item(I, WI, VI), I0 is I - 1, best(I0, W0, V0),               % take item I
                      W is W0 + WI, cap(C), W =< C, V is V0 + VI.
opt(max(V)) :- last(I), best(I, _, V).
"""
COUNT = """
ways(I, W, sum(N)) :- start(I, W, _), N = 1.
ways(I, W, sum(N)) :- item(I, _, _), I0 is I - 1, ways(I0, W, N).
ways(I, W, sum(N)) :- item(I, WI, _), I0 is I - 1, ways(I0, W0, N), W is W0 + WI, cap(C), W =< C.
exact(sum(N)) :- last(I), cap(C), ways(I, C, N).
"""


def instance(n, C, seed=1):
    rng = random.Random(seed)
    items = [(i + 1, rng.randrange(10, 100), rng.randrange(1, 100)) for i in range(n)]
    return items, {"start": [(0, 0, 0)], "item": items, "cap": [(C,)], "last": [(n,)]}


def numpy_dp(items, C):
    best = np.full(C + 1, -1, dtype=np.int64)
    best[0] = 0
    ways = np.zeros(C + 1, dtype=object)
    ways[0] = 1
    for _, w, v in items:
        take = np.full(C + 1, -1, dtype=np.int64)
        take[w:] = np.where(best[:-w] >= 0, best[:-w] + v, -1)
        best = np.maximum(best, take)
        nxt = ways.copy()
        nxt[w:] = nxt[w:] + ways[:-w]
        ways = nxt
    return int(best.max()), int(ways[C])


def run(src, facts, device):
    eng = Engine(src, device=device)
    for p, rows in facts.items():
        eng.add_facts(p, rows)
    t0 = time.perf_counter()
    eng.run()
    return time.perf_counter() - t0, eng


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    C = int(sys.argv[2]) if len(sys.argv) > 2 else 5000
    devices = ["cpu"] + (["mps"] if torch.backends.mps.is_available() else [])
    for name, src, out, n_, C_ in [("knapsack (max, +)", KNAPSACK, "opt", n, C),
                                   ("count subsets (+, ×)", COUNT, "exact", min(n, 40), min(C, 1500))]:
        items, facts = instance(n_, C_)
        t0 = time.perf_counter()
        want = numpy_dp(items, C_)[0 if out == "opt" else 1]
        tn = time.perf_counter() - t0
        for dev in devices:
            if dev == "mps":
                run(src, facts, dev)  # warm-up: kernel compilation
            t, eng = run(src, facts, dev)
            got = next(iter(eng.tuples(out)))[0]
            print(f"{name:22s} {n_} items, capacity {C_}, {dev}: {got} "
                  f"({'ok' if got == want else f'MISMATCH, numpy: {want}'}), {t:.2f} s, "
                  f"GPU-resident strata {eng.resident_strata}/{len(eng.stats)}; numpy DP {tn * 1000:.0f} ms",
                  flush=True)


if __name__ == "__main__":
    main()
