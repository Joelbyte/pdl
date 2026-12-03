"""Float sum-product (probabilities): pdl vs. hand-written PyTorch linear algebra.

    python bench/bench_floats.py

* Single source, cyclic: absorption / damped-walk visit probabilities on a road network,
  visit(Y) = [Y = s] + Σ_X visit(X)·T(X, Y). Baseline: sparse power iteration (torch CSR on
  the CPU) with the same stopping rule (change per entry <= max(1e-6 · value, 1e-10)).
* All pairs, acyclic: path probabilities Σ over paths of the product of edge probabilities on
  a layered DAG. Baseline: the closed form A (I - A)^-1 as one dense solve (float64, CPU).
Results are compared with a relative tolerance; times in seconds, evaluation only.
"""
from __future__ import annotations

import argparse
import warnings
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench as B  # noqa: E402
import bench_counting as BC  # noqa: E402
import bench_real as BR  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdl import Engine  # noqa: E402

ATOL = 1e-10
VISIT = """
visit(X, sum(P)) :- start(X, P).
visit(Y, sum(P)) :- visit(X, P1), t(X, Y, W), P is P1 * W.
"""
PATHS = """
pr(X, Y, sum(P)) :- pe(X, Y, P).
pr(X, Z, sum(P)) :- pr(X, Y, P1), pe(Y, Z, P2), P is P1 * P2.
"""


def pdl(src, facts, device, reps):
    best, eng = None, None
    kw = {"mps-unfused": {"fused": False}, "mps-host": {"resident": False}}.get(device, {})
    device = device.split("-")[0]
    for _ in range(reps + (1 if device == "mps" else 0)):
        eng = Engine(src, device=device, tolerance=1e-6, abs_tolerance=ATOL, **kw)
        for p, rows in facts.items():
            eng.add_facts(p, rows)
        if device == "mps":
            torch.mps.synchronize()
        t0 = time.perf_counter()
        eng.run()
        dt = time.perf_counter() - t0
        best = dt if best is None else min(best, dt)
    return best, eng


def road_walk(stem, rng):
    e = BR.load("reach", stem)["edge"]
    e = e[e[:, 0] != e[:, 1]]
    e = np.unique(np.concatenate([e, e[:, ::-1]]), axis=0)        # undirected
    nodes, inv = np.unique(e, return_inverse=True)
    e = inv.reshape(-1, 2)
    deg = np.bincount(e[:, 0], minlength=len(nodes))
    w = 0.85 / deg[e[:, 0]]                                       # damping 0.85 (a personalized walk)
    src = int(np.argmax(deg))
    return len(nodes), e, w.astype(np.float32), src


def power_iteration(n, e, w, src, tol=1e-6, cap=10000):
    """Same stopping rule as pdl: every entry changed by at most max(tol·value, ATOL)."""
    T = torch.sparse_coo_tensor(torch.as_tensor(e[:, [1, 0]].T), torch.as_tensor(w), (n, n)).to_sparse_csr()
    s = torch.zeros(n)
    s[src] = 1.0
    t0 = time.perf_counter()
    x, it = s.clone(), 0
    while it < cap:
        nx = s + T @ x
        it += 1
        done = bool(((nx - x).abs() <= torch.clamp(tol * nx.abs(), min=ATOL)).all())
        x = nx
        if done:
            break
    return time.perf_counter() - t0, x, it


def main():
    warnings.filterwarnings("ignore", message="Sparse CSR")
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--devices", nargs="*", default=["cpu", "mps-unfused", "mps"])
    args = ap.parse_args()
    torch.set_num_threads(os.cpu_count() or 1)
    rng = np.random.default_rng(3)
    hdr = ("| benchmark | edges | results | iters | " + " | ".join(f"pdl {d}" for d in args.devices) +
           " | PyTorch baseline | max rel. difference |")
    lines = [hdr, "|" + "---|" * (hdr.count("|") - 1)]
    print("\n".join(lines), flush=True)

    for stem in ("data_223001", "data_165435"):
        n, e, w, src = road_walk(stem, rng)
        facts = {"t": list(zip(e[:, 0].tolist(), e[:, 1].tolist(), w.astype(float).tolist())),
                 "start": [(src, 1.0)]}
        res = {d: pdl(VISIT, facts, d, args.reps) for d in args.devices}
        eng = res[args.devices[-1]][1]
        bt, x, bit = min((power_iteration(n, e, w, src) for _ in range(args.reps)), key=lambda r: r[0])
        got = dict(eng.tuples("visit"))
        big = x > 1e-4 * float(x.max())
        diff = max(abs(got.get(i, 0.0) - float(x[i])) / float(x[i]) for i in torch.nonzero(big).flatten().tolist())
        line = (f"| Damped-walk visit probabilities, {BR.GRAPHS[stem]} (single source, cyclic) | {len(e):,} | "
                f"{eng.size('visit'):,} | {max(s.iterations for s in eng.stats)} | " +
                " | ".join(f"{res[d][0]:.3f}" for d in args.devices) +
                f" | {bt:.3f} (sparse power iteration, CPU, {bit} iters) | {diff:.1e} (entries > 1e-4·max) |")
        print(line, flush=True)
        lines.append(line)

    edges = BC.layered(12, 400, 3, rng)
    p = rng.uniform(0.05, 1.0, len(edges)).astype(np.float32)
    facts = {"pe": list(zip(edges[:, 0].tolist(), edges[:, 1].tolist(), p.astype(float).tolist()))}
    res = {d: pdl(PATHS, facts, d, args.reps) for d in args.devices}
    eng = res[args.devices[-1]][1]
    n = int(edges.max()) + 1
    A = torch.zeros(n, n, dtype=torch.float64)
    A[edges[:, 0], edges[:, 1]] = torch.as_tensor(p, dtype=torch.float64)
    t0 = time.perf_counter()
    P = A @ torch.linalg.solve(torch.eye(n, dtype=torch.float64) - A, torch.eye(n, dtype=torch.float64))
    bt = time.perf_counter() - t0
    diff = max(abs(v - float(P[a, b])) / float(P[a, b]) for a, b, v in eng.tuples("pr"))
    line = (f"| Path probabilities, layered DAG 12 × 400, out-degree 3 (all pairs) | {len(edges):,} | "
            f"{eng.size('pr'):,} | {max(s.iterations for s in eng.stats)} | " +
            " | ".join(f"{res[d][0]:.3f}" for d in args.devices) +
            f" | {bt:.3f} (dense solve A(I−A)⁻¹, float64, CPU) | {diff:.1e} |")
    print(line, flush=True)
    lines.append(line)
    Path(__file__).with_name("results_floats.md").write_text(
        f"torch {torch.__version__}; times in seconds (evaluation only)\n\n" + "\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
