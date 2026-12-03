"""Aggregated heads (tropical / bottleneck semirings): pdl vs. SWI-Prolog moded tabling and
Souffle subsumption.

    python bench/bench_semiring.py [--only NAME ...] [--no-swi]

Same conventions as bench.py: evaluation time only, best of --reps warm runs; Souffle time is
the compiled binary minus a load-only binary. Result sizes are checked across systems.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench as B  # noqa: E402
import bench_real as BR  # noqa: E402

APSP = """
dist(X, Y, min(D)) :- wedge(X, Y, D).
dist(X, Z, min(D)) :- dist(X, Y, D1), wedge(Y, Z, D2), D is D1 + D2.
"""
WIDEST = """
wide(X, Y, max(W)) :- wedge(X, Y, W).
wide(X, Z, max(W)) :- wide(X, Y, W1), wedge(Y, Z, W2), W is min(W1, W2).
"""


def sssp(src):
    return f"""
sd(Y, min(D)) :- wedge({src}, Y, D).
sd(Z, min(D)) :- sd(Y, D1), wedge(Y, Z, D2), D is D1 + D2.
"""


SOUFFLE_HEAD = ".decl wedge(x:number, y:number, w:number)\n.input wedge\n"
SOUFFLE = {
    "apsp": SOUFFLE_HEAD + """.decl dist(x:number, y:number, d:number)
dist(x, y, d) :- wedge(x, y, d).
dist(x, z, d1 + d2) :- dist(x, y, d1), wedge(y, z, d2).
dist(x, y, d1) <= dist(x, y, d2) :- d2 <= d1.
.printsize dist
""",
    "widest": SOUFFLE_HEAD + """.decl wide(x:number, y:number, w:number)
wide(x, y, w) :- wedge(x, y, w).
wide(x, z, min(w1, w2)) :- wide(x, y, w1), wedge(y, z, w2).
wide(x, y, w1) <= wide(x, y, w2) :- w1 <= w2.
.printsize wide
""",
    "sssp": SOUFFLE_HEAD + """.decl sd(y:number, d:number)
sd(y, d) :- wedge(SRC, y, d).
sd(z, d1 + d2) :- sd(y, d1), wedge(y, z, d2).
sd(y, d1) <= sd(y, d2) :- d2 <= d1.
.printsize sd
""",
}
SWI = {
    "apsp": (":- table dist(_,_,min).\ndist(X,Y,D) :- wedge(X,Y,D).\n"
             "dist(X,Z,D) :- dist(X,Y,D1), wedge(Y,Z,D2), D is D1+D2.\n", "dist(_,_,_)"),
    "widest": (":- table wide(_,_,max).\nwide(X,Y,W) :- wedge(X,Y,W).\n"
               "wide(X,Z,W) :- wide(X,Y,W1), wedge(Y,Z,W2), W is min(W1,W2).\n", "wide(_,_,_)"),
    "sssp": (":- table sd(_,min).\nsd(Y,D) :- wedge(SRC,Y,D).\n"
             "sd(Z,D) :- sd(Y,D1), wedge(Y,Z,D2), D is D1+D2.\n", "sd(_,_)"),
}


def weighted(edges, rng, wmax=100):
    return np.concatenate([edges, rng.integers(1, wmax + 1, (len(edges), 1))], 1)


def benchmarks(rng):
    g = weighted(B.random_graph(2500, 4000, rng), rng)
    out = [("apsp", "APSP, random graph (min, +)", APSP, {"wedge": g}, "dist", None),
           ("widest", "Widest paths, random graph (max, min)", WIDEST, {"wedge": g}, "wide", None)]
    for stem in ("data_223001", "data_165435"):
        e = BR.load("reach", stem)["edge"]
        e = e[e[:, 0] != e[:, 1]]
        e = np.unique(np.sort(e, 1), axis=0)          # road networks: undirected, one weight
        w = weighted(e, rng)                          # per road, used in both directions
        w = np.concatenate([w, w[:, [1, 0, 2]]])
        src = int(np.bincount(w[:, 0]).argmax())
        out.append(("sssp", f"SSSP, {BR.GRAPHS[stem]} undirected (random weights)", sssp(src),
                    {"wedge": w}, "sd", src))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--no-swi", action="store_true")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--devices", nargs="*", default=["cpu", "mps"])
    args = ap.parse_args()
    rng = np.random.default_rng(42)
    torch.set_num_threads(os.cpu_count() or 1)
    st = [1, os.cpu_count() or 1]
    fmt = lambda t: f"{t:.3f}" if t is not None else "–"  # noqa: E731
    hdr = ("| benchmark | input | output | iters | " + " | ".join(f"pdl {d}" for d in args.devices)
           + " | SWI moded tabling | " + " | ".join(f"Souffle {j}T" for j in st) + " |")
    lines = [hdr, "|" + "---|" * (hdr.count("|") - 1)]
    print("\n".join(lines), flush=True)
    for key, title, src, data, out, s in benchmarks(rng):
        if args.only and key not in args.only:
            continue
        res, n, iters = {}, None, None
        for d in args.devices:
            t, _, size, iters = B.run_pdl(src, data, out, d, args.reps)
            res[d] = t
            if n is not None and size != n:
                raise SystemExit(f"{title}: devices disagree ({n} vs {size})")
            n = size
        sub = (lambda x: x.replace("SRC", str(s))) if s is not None else (lambda x: x)
        if args.no_swi:
            swi = "skipped"
        else:
            B.SWI[key] = (sub(SWI[key][0]), SWI[key][1])
            t, cnt, note = B.run_swi(key, data, args.timeout)
            swi = fmt(t) if t is not None and cnt == n else (f"COUNT {cnt}" if t is not None else note)
        orig = B.souffle_program
        B.souffle_program = lambda src_, data_, out_, load_only=False: (
            orig(src_, data_, out_, load_only=True) if load_only else sub(SOUFFLE[key]))
        try:
            sf, sf_n, note = B.run_souffle(src, data, out, st, args.reps, args.timeout)
        finally:
            B.souffle_program = orig
        if sf_n is not None and sf_n != n:
            raise SystemExit(f"{title}: Souffle count {sf_n} != {n}")
        nin = sum(len(a) for a in data.values())
        line = (f"| {title} | {nin:,} | {n:,} | {iters} | " + " | ".join(fmt(res[d]) for d in args.devices)
                + f" | {swi} | " + " | ".join(fmt(sf[j]) if sf[j] is not None else (note or "timeout") for j in st) + " |")
        print(line, flush=True)
        lines.append(line)
    crashes = "; ".join(f"{j} threads: {c}" for j, c in sorted(B.SOUFFLE_CRASHES.items())) or "none"
    print(f"Souffle segfaults retried: {crashes}")
    Path(__file__).with_name("results_semiring.md").write_text(
        f"torch {torch.__version__}; times in seconds (evaluation only)\n\n" + "\n".join(lines)
        + f"\n\nSouffle segfaults (retried): {crashes}\n")


if __name__ == "__main__":
    main()
