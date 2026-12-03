"""The problems of problems.pl in Google OR-tools' CP-SAT, with the same formulations (pairwise
disequalities for queens, all-different where problems.pl uses it, a no-overlap per machine
for the job shop), checked for the same solution counts and optima. Times are wall seconds
including building the model, with 1 worker and with the default (all cores; not possible
when enumerating all solutions, which CP-SAT does with one worker).

    python bench/fastfd/ortools_bench.py      # prints a table
"""
import json
import os
import sys
import time

from ortools.sat.python import cp_model


class Counter(cp_model.CpSolverSolutionCallback):
    def __init__(self):
        super().__init__()
        self.n = 0

    def on_solution_callback(self):
        self.n += 1


def solve(m, workers, enumerate_all=False, limit=10.0):
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = limit
    if enumerate_all:
        s.parameters.enumerate_all_solutions = True
        s.parameters.num_workers = 1
        cb = Counter()
        st = s.Solve(m, cb)
        return s, st, cb.n
    if workers:
        s.parameters.num_workers = workers
    st = s.Solve(m)
    return s, st, None


def queens_model(n):
    m = cp_model.CpModel()
    q = [m.NewIntVar(1, n, f"q{i}") for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            d = j - i
            m.Add(q[i] != q[j])
            m.Add(q[i] - q[j] != d)
            m.Add(q[i] - q[j] != -d)
    return m


def queens_all(n, expect):
    def run(workers):
        s, st, cnt = solve(queens_model(n), workers, enumerate_all=True)
        assert cnt == expect, (n, cnt)
    return run


def queens_first(n):
    def run(workers):
        s, st, _ = solve(queens_model(n), workers)
        assert st in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    return run


HARD = ["_______12", "________3", "__23__4__", "__18____5", "_6__7_8__",
        "_______9_", "__85_____", "9___4_5__", "47___6___"]


def sudoku(workers):
    m = cp_model.CpModel()
    x = [[m.NewIntVar(1, 9, f"x{r}{c}") for c in range(9)] for r in range(9)]
    for r in range(9):
        for c in range(9):
            if HARD[r][c] != "_":
                m.Add(x[r][c] == int(HARD[r][c]))
        m.AddAllDifferent(x[r])
        m.AddAllDifferent([x[i][r] for i in range(9)])
    for br in range(3):
        for bc in range(3):
            m.AddAllDifferent([x[3 * br + i][3 * bc + j] for i in range(3) for j in range(3)])
    s, st, _ = solve(m, workers)
    assert st in (cp_model.OPTIMAL, cp_model.FEASIBLE)


def sendmore(workers):
    for _ in range(200):
        m = cp_model.CpModel()
        S, E, N, D, M, O, R, Y = (m.NewIntVar(0, 9, c) for c in "SENDMORY")
        m.AddAllDifferent([S, E, N, D, M, O, R, Y])
        m.Add(1000 * S + 100 * E + 10 * N + D + 1000 * M + 100 * O + 10 * R + E ==
              10000 * M + 1000 * O + 100 * N + 10 * E + Y)
        m.Add(M != 0)
        m.Add(S != 0)
        s, st, _ = solve(m, workers)
        assert s.Value(Y) == 2


def magic(n):
    def run(workers):
        m = cp_model.CpModel()
        nn = n * n
        x = [[m.NewIntVar(1, nn, f"x{r}{c}") for c in range(n)] for r in range(n)]
        m.AddAllDifferent([v for row in x for v in row])
        S = n * (nn + 1) // 2
        for i in range(n):
            m.Add(sum(x[i]) == S)
            m.Add(sum(x[r][i] for r in range(n)) == S)
        m.Add(sum(x[i][i] for i in range(n)) == S)
        m.Add(sum(x[i][n - 1 - i] for i in range(n)) == S)
        s, st, _ = solve(m, workers)
        assert st in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    return run


def golomb(n, opt):
    def run(workers):
        m = cp_model.CpModel()
        mx = n * n
        ms = [m.NewIntVar(0, mx, f"m{i}") for i in range(n)]
        m.Add(ms[0] == 0)
        for i in range(n - 1):
            m.Add(ms[i] < ms[i + 1])
        ds = []
        for i in range(n):
            for j in range(i + 1, n):
                d = m.NewIntVar(0, mx, f"d{i}{j}")
                m.Add(d == ms[j] - ms[i])
                ds.append(d)
        m.AddAllDifferent(ds)
        m.Add(ds[0] < ds[-1])
        m.Minimize(ms[-1])
        s, st, _ = solve(m, workers)
        assert st == cp_model.OPTIMAL and s.ObjectiveValue() == opt, s.ObjectiveValue()
    return run


def langford(n, expect):
    def run(workers):
        m = cp_model.CpModel()
        M = 2 * n
        f = [m.NewIntVar(1, M, f"f{i}") for i in range(n)]
        sv = [m.NewIntVar(1, M, f"s{i}") for i in range(n)]
        for k in range(n):
            m.Add(sv[k] == f[k] + k + 2)
        m.AddAllDifferent(f + sv)
        s, st, cnt = solve(m, workers, enumerate_all=True)
        assert cnt == expect, cnt
    return run


def knapsack(n):
    def run(workers):
        m = cp_model.CpModel()
        ws = [3 + (i * 37) % 17 for i in range(1, n + 1)]
        us = [5 + (i * 53) % 23 for i in range(1, n + 1)]
        x = [m.NewBoolVar(f"x{i}") for i in range(n)]
        m.Add(sum(w * v for w, v in zip(ws, x)) <= 5 * n)
        m.Maximize(sum(u * v for u, v in zip(us, x)))
        s, st, _ = solve(m, workers)
        assert st == cp_model.OPTIMAL
    return run


FT06 = [[(3, 1), (1, 3), (2, 6), (4, 7), (6, 3), (5, 6)], [(2, 8), (3, 5), (5, 10), (6, 10), (1, 10), (4, 4)],
        [(3, 5), (4, 4), (6, 8), (1, 9), (2, 1), (5, 7)], [(2, 5), (1, 5), (3, 5), (4, 3), (5, 8), (6, 9)],
        [(3, 9), (2, 3), (5, 5), (6, 4), (1, 3), (4, 1)], [(2, 3), (4, 3), (6, 9), (1, 10), (5, 4), (3, 1)]]


def jobshop(workers):
    m = cp_model.CpModel()
    machines = {}
    ends = []
    for j, ops in enumerate(FT06):
        prev = None
        for k, (mc, d) in enumerate(ops):
            s = m.NewIntVar(0, 100, f"s{j}{k}")
            e = m.NewIntVar(0, 100, f"e{j}{k}")
            iv = m.NewIntervalVar(s, d, e, f"i{j}{k}")
            machines.setdefault(mc, []).append(iv)
            if prev is not None:
                m.Add(s >= prev)
            prev = e
        ends.append(prev)
    for ivs in machines.values():
        m.AddNoOverlap(ivs)
    ms = m.NewIntVar(0, 100, "ms")
    m.AddMaxEquality(ms, ends)
    m.Minimize(ms)
    s, st, _ = solve(m, workers)
    assert st == cp_model.OPTIMAL and s.ObjectiveValue() == 55


PROBLEMS = {
    "queens8_all": queens_all(8, 92), "queens13_all": queens_all(13, 73712),
    "queens10_all": queens_all(10, 724), "queens12_all": queens_all(12, 14200),
    "queens30_ff": queens_first(30), "queens100_ff": queens_first(100),
    "sudoku_hard": sudoku, "sendmore_x200": sendmore, "magic4": magic(4), "magic5": magic(5),
    "golomb7": golomb(7, 25), "golomb8": golomb(8, 34), "langford8_all": langford(8, 300),
    "knapsack30": knapsack(30), "jobshop_ft06": jobshop,
}


def main():
    res = {}
    for name, f in PROBLEMS.items():
        row = []
        for workers in (1, 0):
            if workers == 0 and name.endswith("_all"):
                row.append(None)
                continue
            t0 = time.perf_counter()
            f(workers)
            row.append(time.perf_counter() - t0)
        res[name] = row
        print(name, row, flush=True)
    (os.path.dirname(os.path.abspath(__file__)) and open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ortools_times.json"), "w").write(json.dumps(res, indent=1)))


if __name__ == "__main__":
    main()
