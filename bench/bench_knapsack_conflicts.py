"""Benchmark: 0/1 knapsack with conflicts (pairs of items not both taken), where the plain
dynamic program no longer applies. examples/lp/knapsack_bound/knapsack_bound.pl: the GPU computes the dynamic
program of the relaxation without conflicts as a bound, fastfd's branch and bound searches
with it; against fastfd alone and OR-tools' CP-SAT. Writes bench/results_knapsack_conflicts.md.

Instances as bench_knapsack.py, plus n/2 random conflicting pairs. Answers are checked: every
solution is feasible, and all solvers that finish agree on the optimum.

    python bench/bench_knapsack_conflicts.py
"""
import random
import sys
import time
from pathlib import Path

from ortools.sat.python import cp_model

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bench"))
from pdl import swi  # noqa: E402
from bench_knapsack import instance  # noqa: E402

LIMIT = 10                      # seconds per solver run (short; the recorded results used 120)


def conflicts(n, seed):
    rng = random.Random(seed + 7)
    pairs = set()
    while len(pairs) < n // 2:
        i, j = sorted(rng.sample(range(1, n + 1), 2))
        pairs.add((i, j))
    return sorted(pairs)


def check(ws, us, K, cs, xs, v):
    assert sum(w * x for w, x in zip(ws, xs)) <= K
    assert sum(u * x for u, x in zip(us, xs)) == v
    assert all(xs[i - 1] + xs[j - 1] <= 1 for i, j in cs)


def cpsat(ws, us, K, cs, workers):
    m = cp_model.CpModel()
    x = [m.NewBoolVar(f"x{i}") for i in range(len(ws))]
    m.Add(sum(w * v for w, v in zip(ws, x)) <= K)
    for i, j in cs:
        m.Add(x[i - 1] + x[j - 1] <= 1)
    m.Maximize(sum(u * v for u, v in zip(us, x)))
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = LIMIT
    if workers:
        s.parameters.num_workers = workers
    t0 = time.perf_counter()
    st = s.Solve(m)
    t = time.perf_counter() - t0
    if st != cp_model.OPTIMAL:
        return None, t
    xs = [s.Value(v) for v in x]
    check(ws, us, K, cs, xs, int(s.ObjectiveValue()))
    return int(s.ObjectiveValue()), t


def prolog(j, pred, ws, us, K, cs):
    q = (f"catch(call_with_time_limit({LIMIT}, {pred}(Ws, Us, K, Cs, Xs, V)), _, fail)")
    t0 = time.perf_counter()
    r = j.query_once(q, {"Ws": ws, "Us": us, "K": K, "Cs": [[a, b] for a, b in cs]})
    t = time.perf_counter() - t0
    if not r["truth"]:
        return None, t
    check(ws, us, K, cs, r["Xs"], r["V"])
    return r["V"], t


def main():
    j = swi.init_prolog()
    j.consult(str(ROOT / "examples" / "lp" / "knapsack_bound" / "knapsack_bound.pl"))
    j.query_once("knapsack([3,4],[5,6],5,[],_,_)")                    # (warm up)
    cases = [("uncorrelated", n, 0) for n in (30, 60, 100, 200)] + \
            [("strongly correlated", n, 1) for n in (20, 30, 40, 50)]
    lines = ["| instance | items | conflicts | capacity | optimum | GPU bound + fastfd | fastfd alone | CP-SAT, 1 worker | CP-SAT, all cores |",
             "|---|---|---|---|---|---|---|---|---|"]
    for kind, n, seed in cases:
        ws, us, K = instance(kind, n, seed)
        cs = conflicts(n, seed)
        res = {}
        res["gpu"] = prolog(j, "knapsack", ws, us, K, cs)
        res["ff"] = prolog(j, "knapsack_plain", ws, us, K, cs)
        res["cp1"] = cpsat(ws, us, K, cs, 1)
        res["cpn"] = cpsat(ws, us, K, cs, 0)
        opts = {v for v, _ in res.values() if v is not None}
        assert len(opts) == 1, (kind, n, res)
        cell = lambda r: f"{r[1]:.2f}" if r[0] is not None else f"> {LIMIT}"   # noqa: E731
        line = (f"| {kind} | {n} | {len(cs)} | {K:,} | {opts.pop():,} | {cell(res['gpu'])} | "
                f"{cell(res['ff'])} | {cell(res['cp1'])} | {cell(res['cpn'])} |")
        lines.append(line)
        print(line, flush=True)
    (ROOT / "bench" / "results_knapsack_conflicts.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
