"""Estimate REACH / SG result sizes by sampling source nodes (no full evaluation needed).

    python bench/estimate_sizes.py [--samples 256]

REACH(x, ·) for a sample of sources x: batched BFS on the GPU (frontiers as [S, n] masks).
SG(x, ·) for a sample of x, from the rules
    sg(X, Y) :- edge(P, X), edge(P, Y), X != Y.
    sg(X, Y) :- edge(A, X), sg(A, B), edge(B, Y).
i.e. sg(x, y) iff for some k >= 1 there are up-paths of length k-1 from x and from y to two
distinct siblings. With U_j = ancestors of x at distance j and W_k = siblings of U_{k-1}
(children of their parents, excluding a node paired only with itself):
    SG(x, ·) = W_1 ∪ Down(W_2 ∪ Down(W_3 ∪ ...))
evaluated up to depth K (and checked for convergence in K).
Total = (#candidate sources) × mean over the sample; the standard error is reported.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench_real as BR  # noqa: E402

dev = torch.device("mps" if torch.backends.mps.is_available() else "cpu")


def graph(stem):
    e = BR.load("reach", stem)["edge"]
    nodes, inv = np.unique(e, return_inverse=True)
    inv = inv.reshape(-1, 2)
    return len(nodes), torch.as_tensor(inv[:, 0]).to(dev), torch.as_tensor(inv[:, 1]).to(dev)


def step(mask, frm, to, n):
    """Nodes reached in one step along (frm → to) from the rows of `mask` ([S, n] bool)."""
    acc = torch.zeros(mask.shape[0], n, device=dev)
    acc.index_add_(1, to, mask[:, frm].float())
    return acc > 0


def reach_sizes(n, src, dst, xs):
    S = len(xs)
    f = torch.zeros(S, n, dtype=torch.bool, device=dev)
    f[torch.arange(S, device=dev), xs] = True
    seen = torch.zeros_like(f)
    while f.any():
        f = step(f, src, dst, n) & ~seen
        seen |= f
    return seen.sum(1).float()


def siblings(U, src, dst, n):
    """y with a parent p shared with some s in U, y != s for that pairing."""
    cnt = torch.zeros(U.shape[0], n, device=dev)
    cnt.index_add_(1, src, U[:, dst].float())               # cnt[p] = |children of p in U|
    ok = (cnt[:, src] - U[:, dst].float()) >= 1             # edge p→y: another U-child of p exists
    acc = torch.zeros(U.shape[0], n, device=dev)
    acc.index_add_(1, dst, ok.float())
    return acc > 0


def sg_sizes(n, src, dst, xs, K):
    S = len(xs)
    U = torch.zeros(S, n, dtype=torch.bool, device=dev)
    U[torch.arange(S, device=dev), xs] = True
    W = []
    for _ in range(K):
        W.append(siblings(U, src, dst, n))
        U = step(U, dst, src, n)                            # parents
        if not U.any():
            break
    acc = W[-1]
    for w in reversed(W[:-1]):
        acc = w | step(acc, src, dst, n)                    # children
    return acc.sum(1).float(), len(W)


def estimate(kind, stem, samples, rng, K=256):
    n, src, dst = graph(stem)
    cand = torch.unique(src if kind == "reach" else dst).cpu().numpy()  # sources with any answer
    xs_all = rng.choice(cand, size=min(samples, len(cand)), replace=False)
    vals, depth = [], 0
    for i in range(0, len(xs_all), 32):
        xs = torch.as_tensor(xs_all[i:i + 32]).to(dev)
        if kind == "reach":
            vals.append(reach_sizes(n, src, dst, xs))
        else:
            v, depth = sg_sizes(n, src, dst, xs, K)
            vals.append(v)
    v = torch.cat(vals).cpu().numpy()
    total = len(cand) * v.mean()
    se = len(cand) * v.std(ddof=1) / np.sqrt(len(v)) if len(v) > 1 else 0
    return total, se, depth, len(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=256)
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()
    rng = np.random.default_rng(0)
    cases = [("reach", "data_49152", 78_557_912), ("reach", "data_163734", 156_120_489),
             ("reach", "data_147892", 884e6), ("reach", "vsp_finan512_scagr7-2c_rlfddd", 910e6),
             ("reach", "data_409593", 1.67e9), ("reach", "com-dblpungraph", 1.91e9),
             ("reach", "data_165435", None),
             ("sg", "data_51971", 74_618_689), ("sg", "data_49152", 205_814_096),
             ("sg", "data_163734", 408_443_204), ("sg", "data_223001", 382_418_182),
             ("sg", "data_147892", None), ("sg", "data_165435", None)]
    print("| workload | known size | estimate | ± (1 s.e.) | sampled sources |")
    print("|---|---|---|---|---|")
    for kind, stem, known in cases:
        name = BR.GRAPHS[stem]
        if args.only and name not in args.only:
            continue
        total, se, depth, m = estimate(kind, stem, args.samples, rng)
        k = f"{known:,.0f}" if known else "–"
        extra = f" (SG depth {depth})" if kind == "sg" else ""
        print(f"| {kind.upper()} {name} | {k} | {total:,.0f} | {se:,.0f} | {m}{extra} |", flush=True)


if __name__ == "__main__":
    main()
