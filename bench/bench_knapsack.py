"""Benchmark: 0/1 knapsack solved by PLATO Datalog (dynamic programming in the (max, +) semiring,
examples/lp/knapsack/knapsack.lp), against library(fastfd) and OR-tools' CP-SAT (branch and bound with
linear relaxations). Writes bench/results_knapsack.md.

Instances (Pisinger's classes): uncorrelated (the clpfd benchmark's formula), and strongly
correlated (profit = weight + R/10, weights random in 1..R), which defeats bounds from
linear relaxations, so search must enumerate. Capacity: half the total weight. Every
answer is checked against a numpy dynamic program.

    python bench/bench_knapsack.py
"""
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from ortools.sat.python import cp_model

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pdl import swi  # noqa: E402

LIMIT = 10                      # seconds per solver run (short; the recorded results used 120)
RULES = "\n".join(line for line in (ROOT / "examples/lp/knapsack/knapsack.lp").read_text().splitlines()
                  if line.startswith(("st(", "best(", "                    ")))


def instance(kind, n, seed):
    rng = random.Random(seed)
    if kind == "uncorrelated":
        ws = [3 + (i * 37) % 17 for i in range(1, n + 1)]
        us = [5 + (i * 53) % 23 for i in range(1, n + 1)]
        return ws, us, 5 * n
    R = 1000
    ws = [rng.randint(1, R) for _ in range(n)]
    us = [w + R // 10 for w in ws]
    return ws, us, sum(ws) // 2


def reference(ws, us, K):
    dp = np.zeros(K + 1, dtype=np.int64)
    for w, u in zip(ws, us):
        dp[w:] = np.maximum(dp[w:], dp[:-w] + u) if w <= K else dp[w:]
    return int(dp[K])


def gpu(ws, us, K, device):
    facts = [f"item({i}, {w}, {u})." for i, (w, u) in enumerate(zip(ws, us), 1)]
    text = RULES + f"\ncap({K}). n({len(ws)}).\n" + "\n".join(facts)
    t0 = time.perf_counter()
    p = swi.Program("knap", text, device)
    (best,), = list(p.query("best", [None]))
    return best, time.perf_counter() - t0


def cpsat(ws, us, K, workers):
    m = cp_model.CpModel()
    x = [m.NewBoolVar(f"x{i}") for i in range(len(ws))]
    m.Add(sum(w * v for w, v in zip(ws, x)) <= K)
    m.Maximize(sum(u * v for u, v in zip(us, x)))
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = LIMIT
    if workers:
        s.parameters.num_workers = workers
    t0 = time.perf_counter()
    st = s.Solve(m)
    t = time.perf_counter() - t0
    return (int(s.ObjectiveValue()) if st == cp_model.OPTIMAL else None), t


def fastfd(ws, us, K):
    prog = f""":- use_module('{ROOT / 'fastfd' / 'fastfd'}').
run :- length(Xs, {len(ws)}), Xs ins 0..1,
    scalar_product({ws}, Xs, #=<, {K}), scalar_product({us}, Xs, #=, V),
    statistics(cputime, T0),
    catch(call_with_time_limit({LIMIT}, once(labeling([max(V)], Xs))), _, true),
    statistics(cputime, T1), T is T1 - T0,
    ( integer(V) -> format("~w ~6f~n", [V, T]) ; format("none ~6f~n", [T]) ).
"""
    with tempfile.NamedTemporaryFile("w", suffix=".pl", delete=False) as f:
        f.write(prog)
    out = subprocess.run(["swipl", "-q", "-g", "run", "-t", "halt", f.name], capture_output=True,
                         text=True, timeout=LIMIT + 10).stdout.split()
    return (None if out[0] == "none" else int(out[0])), float(out[1])


def main():
    gpu([3, 4], [5, 6], 5, "mps")                                  # (warm up)
    cases = [("uncorrelated", n, 0) for n in (30, 100, 300, 1000)] + \
            [("strongly correlated", n, 1) for n in (30, 50, 100, 200)]
    lines = ["| instance | items | capacity | DP states | optimum | PLATO Datalog (mps) | PLATO Datalog (cpu) | fastfd | CP-SAT, 1 worker | CP-SAT, all cores |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for kind, n, seed in cases:
        ws, us, K = instance(kind, n, seed)
        opt = reference(ws, us, K)
        row = []
        for dev in ("mps", "cpu"):
            v, t = gpu(ws, us, K, dev)
            assert v == opt, (kind, n, dev, v, opt)
            row.append(f"{t:.2f}")
        v, t = fastfd(ws, us, K) if n <= 300 else (None, None)
        assert v in (None, opt)
        row.append("—" if t is None else (f"{t:.2f}" if v is not None else f"> {LIMIT}"))
        for w in (1, 0):
            v, t = cpsat(ws, us, K, w)
            assert v in (None, opt)
            row.append(f"{t:.2f}" if v is not None else f"> {LIMIT}")
        line = f"| {kind} | {n} | {K:,} | {(n + 1) * (K + 1):,} | {opt:,} | " + " | ".join(row) + " |"
        lines.append(line)
        print(line, flush=True)
    (ROOT / "bench" / "results_knapsack.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
