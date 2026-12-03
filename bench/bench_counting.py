"""sum(N) heads (the counting semiring): path counting on layered random DAGs.

    python bench/bench_counting.py [--no-swi]

Baselines: Souffle cannot express recursive sums (its aggregates are stratified), and SWI's
:- table p(_,_,sum) over-counts recursive sums, so the Prolog baseline is the usual tabled
top-down formulation (count = sum over successors, memoized; reachability tabled as
subsumptive, so a check with all arguments bound is a lookup in the complete table). Counts are
checked against it.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench as B  # noqa: E402

ALL_PAIRS = """
np(X, Y, sum(N)) :- e(X, Y), N = 1.
np(X, Z, sum(N)) :- np(X, Y, N1), e(Y, Z), N = N1.
"""
SINGLE = """
from0(Y, sum(N)) :- e(0, Y), N = 1.
from0(Z, sum(N)) :- from0(Y, N1), e(Y, Z), N = N1.
"""
TREES = """
dt(X, Y, sum(N)) :- e(X, Y), N = 1.
dt(X, Z, sum(N)) :- dt(X, Y, N1), dt(Y, Z, N2), N is N1 * N2.
"""
SWI_TREES = r"""
:- table reach/2 as subsumptive.
:- table dt/3.
reach(X, Y) :- e(X, Y).
reach(X, Y) :- e(X, Z), reach(Z, Y).
dt(X, Z, N) :- aggregate_all(sum(C), ((e(X, Z), C = 1) ;
                                      (reach(X, Y), reach(Y, Z), dt(X, Y, A), dt(Y, Z, B), C is A * B)), N).
main :- statistics(walltime, _),
        aggregate_all(count-sum(N), (reach(X, Y), dt(X, Y, N)), Cnt-Sum),
        statistics(walltime, [_, T]), format("~w ~w ~w~n", [Cnt, Sum, T]).
"""
SWI_ALL = r"""
:- table reach/2 as subsumptive.
:- table cnt/3.
reach(X, Y) :- e(X, Y).
reach(X, Y) :- e(X, Z), reach(Z, Y).
cnt(X, Y, N) :- aggregate_all(sum(C), (e(X, Z), (Z == Y -> C = 1 ; reach(Z, Y), cnt(Z, Y, C))), N).
main :- statistics(walltime, _),
        aggregate_all(count-sum(N), (reach(X, Y), cnt(X, Y, N)), Cnt-Sum),
        statistics(walltime, [_, T]), format("~w ~w ~w~n", [Cnt, Sum, T]).
"""
SWI_SINGLE = r"""
:- table reach0/1 as subsumptive.
:- table into/2.
reach0(Y) :- e(0, Y).
reach0(Y) :- reach0(X), e(X, Y).
into(Y, N) :- aggregate_all(sum(C), (e(Z, Y), (Z =:= 0 -> C = 1 ; reach0(Z), into(Z, C))), N).
main :- statistics(walltime, _),
        aggregate_all(count-sum(N), (reach0(Y), into(Y, N)), Cnt-Sum),
        statistics(walltime, [_, T]), format("~w ~w ~w~n", [Cnt, Sum, T]).
"""


def layered(layers, width, degree, rng):
    """Edges from each node of layer k to `degree` random nodes of layer k+1 (ids layer-major)."""
    src = np.repeat(np.arange((layers - 1) * width), degree)
    dst = (src // width + 1) * width + rng.integers(0, width, len(src))
    return np.unique(np.stack([src, dst], 1), axis=0)


def run_swi(prog, edges, timeout):
    if not shutil.which("swipl"):
        return None, None, "swipl not found"
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "c.pl"
        f.write_text("\n".join(f"e({a},{b})." for a, b in edges.tolist()) + "\n" + prog +
                     ":- initialization(main, main).\n")
        try:
            r = subprocess.run(["swipl", "--stack-limit=16g", "--table-space=16g", str(f)],
                               capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, None, f"timeout >{timeout}s"
        if r.returncode != 0:
            return None, None, (r.stderr.strip().splitlines() or ["error"])[-1][:80]
        cnt, total, ms = map(int, r.stdout.split())
        return int(ms) / 1000, (cnt, total), ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--no-swi", action="store_true")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--devices", nargs="*", default=["cpu", "mps"])
    args = ap.parse_args()
    rng = np.random.default_rng(7)
    torch.set_num_threads(os.cpu_count() or 1)
    cases = [("All-pairs path counts, 12 layers × 400, out-degree 3", ALL_PAIRS, SWI_ALL, "np",
              layered(12, 400, 3, rng)),
             ("Single-source path counts, 40 layers × 20,000, out-degree 2", SINGLE, SWI_SINGLE, "from0",
              layered(40, 20000, 2, rng)),
             ("Derivation trees (non-linear doubling rule), 10 layers × 300, out-degree 3", TREES, SWI_TREES,
              "dt", layered(10, 300, 3, rng))]
    fmt = lambda t: f"{t:.3f}" if t is not None else "–"  # noqa: E731
    hdr = ("| benchmark | edges | groups | sum of counts | iters | " +
           " | ".join(f"pdl {d}" for d in args.devices) + " | SWI tabled DP |")
    lines = [hdr, "|" + "---|" * (hdr.count("|") - 1)]
    print("\n".join(lines), flush=True)
    for title, src, swi_src, out, edges in cases:
        res, n, iters = {}, None, None
        for d in args.devices:
            t, _, size, iters = B.run_pdl(src, {"e": edges}, out, d, args.reps)
            res[d] = t
            n = size
        from pdl import Engine
        e = Engine(src, device="cpu")
        e.add_ints("e", edges)
        e.run()
        total = sum(v for *_, v in e.tuples(out))
        if args.no_swi:
            swi = "skipped"
        else:
            t, chk, note = run_swi(swi_src, edges, args.timeout)
            if t is not None and chk != (n, total):
                swi = f"MISMATCH {chk} vs {(n, total)}"
            else:
                swi = fmt(t) if t is not None else note
        line = (f"| {title} | {len(edges):,} | {n:,} | {total:,} | {iters} | " +
                " | ".join(fmt(res[d]) for d in args.devices) + f" | {swi} |")
        print(line, flush=True)
        lines.append(line)
    Path(__file__).with_name("results_counting.md").write_text(
        f"torch {torch.__version__}; times in seconds (evaluation only)\n\n" + "\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
