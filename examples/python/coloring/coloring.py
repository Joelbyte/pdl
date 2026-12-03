"""Graph 3-colouring (NP-complete) for graphs of bounded pathwidth, as constrained Datalog.

    python examples/python/coloring/coloring.py [WIDTH]

The vertices are ordered so that every edge joins vertices at most w apart (pathwidth <= w).
st(I ; A1..Aw) holds, as ONE finite-domain constraint, every proper colouring of the
vertices up to I seen through its last w vertices; each step adds one vertex B and
requires B to differ from each earlier vertex it has an edge to. Whether an edge exists is
data: the flag F in `B + 3 - 3 * F != A` is 1 for an edge (then B != A) and 0 otherwise (then
B + 3 != A, always true for colours 0..2). Time is linear in the number of vertices and
exponential only in w (3^(w+1) assignments per rule). Checked against a Python DP.
"""
from __future__ import annotations

import random
import sys
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # (the repository: pdl)
from pdl import Engine  # noqa: E402


def program(w: int) -> str:
    A = [f"A{i}" for i in range(1, w + 1)]
    F = [f"F{d}" for d in range(1, w + 1)]
    return "\n".join([
        f"st(I ; {', '.join(A)}) :- start(I), " + ", ".join(f"{a} = 0" for a in A) + ".",
        f"st(I ; {', '.join(A[1:] + ['B'])}) :- step(P, I), st(P ; {', '.join(A)}), "
        f"flags(I, {', '.join(F)}), B =< 2, " +
        ", ".join(f"B + 3 - 3 * F{d} =\\= {A[w - d]}" for d in range(1, w + 1)) + ".",
        f"colourable(I) :- last(I), st(I ; {', '.join(A)}).",
    ])


def instance(n, w, p, seed):
    """Random edges between vertices at most w apart; w uncoloured dummy vertices first."""
    rng = random.Random(seed)
    edges = {(v, v - d) for v in range(n) for d in range(1, w + 1) if v - d >= 0 and rng.random() < p}
    flags = [(v + w, *[int((v, v - d) in edges) for d in range(1, w + 1)]) for v in range(n)]
    steps = [(v + w - 1, v + w) for v in range(n)]
    return edges, {"start": [(w - 1,)], "step": steps, "flags": flags, "last": [(n - 1 + w,)]}


def python_dp(n, w, edges):
    states = {()}
    for v in range(n):
        states = {(s + (c,))[-w:] for s in states for c in range(3)
                  if all(not ((v, v - d) in edges and len(s) >= d and s[-d] == c) for d in range(1, w + 1))}
    return bool(states)


def main():
    w = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    devices = ["cpu"] + (["mps"] if torch.backends.mps.is_available() else [])
    print("| vertices | edges | colourable | " + " | ".join(devices) + " | Python DP |")
    print("|---|---|---|" + "---|" * (len(devices) + 1), flush=True)
    for n, p, seed in [(500, 0.15, 1), (2000, 0.15, 3), (2000, 0.18, 5), (5000, 0.15, 6), (20000, 0.12, 7)]:
        edges, facts = instance(n, w, p, seed)
        t0 = time.perf_counter()
        want = python_dp(n, w, edges)
        tp = time.perf_counter() - t0
        times = []
        for dev in devices:
            eng = Engine(program(w), device=dev, domain="fd", fd_size=3)
            for q, rows in facts.items():
                eng.add_facts(q, rows)
            t0 = time.perf_counter()
            eng.run()
            times.append(time.perf_counter() - t0)
            got = bool(eng.tuples("colourable"))
            assert got == want, (n, dev, got, want)
        print(f"| {n:,} | {len(edges):,} | {'yes' if want else 'no'} | " +
              " | ".join(f"{t:.2f} s" for t in times) + f" | {tp:.2f} s |", flush=True)


if __name__ == "__main__":
    main()
