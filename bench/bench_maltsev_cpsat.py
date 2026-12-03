"""Benchmark: deciding strong Maltsev conditions with OR-tools' CP-SAT, against the GPU
pipeline of examples/algebra/04_maltsev/maltsev.pl, on the instances of bench_maltsev.py. Writes
bench/results_maltsev_cpsat.md.

  GPU + fastfd    maltsev.pl: PLATO Datalog builds the indicator CSP (classes of operation
                  entries, deduplicated scopes), fastfd searches.
  CP-SAT          alone: the indicator CSP written directly in Python (a variable per
                  operation entry, the identities as equalities, a table constraint per
                  choice of rows, scopes deduplicated with a set), then CP-SAT.
  GPU + CP-SAT    the instance the GPU built, read from the engine's tables (numpy), then
                  CP-SAT.
  clingo          from bench/results_maltsev.md (bench_maltsev.py).

All times are wall seconds; CP-SAT with one worker and with its default (all cores).

    python bench/bench_maltsev_cpsat.py
"""
import itertools
import re
import sys
import time
from pathlib import Path

import numpy as np
from ortools.sat.python import cp_model

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "bench"))
from pdl import swi  # noqa: E402
import test_maltsev as T  # noqa: E402
from bench_maltsev import cases  # noqa: E402

LIMIT = 10.0                    # seconds per solver run (short; the recorded results used 300)


def cpsat_solve(m, workers):
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = LIMIT
    if workers:
        s.parameters.num_workers = workers
    t0 = time.perf_counter()
    st = s.Solve(m)
    t = time.perf_counter() - t0
    if st in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return True, t, s
    if st == cp_model.INFEASIBLE:
        return False, t, s
    return "timeout", t, s


def direct_model(cond, D, rels):
    """The indicator CSP from scratch: (model, entry variables)."""
    syms, ids = T.CONDITIONS[cond]
    m = cp_model.CpModel()
    f = {}
    for s, n in syms.items():
        for args in itertools.product(range(D), repeat=n):
            f[s, args] = m.NewIntVar(0, D - 1, f"{s}{args}")
    for idt in ids:
        for l, r in T.instances(idt, D):
            m.Add(f[l] == (f[r] if isinstance(r, tuple) else r))
    index = {key: i for i, key in enumerate(f)}
    vars_ = list(f.values())
    for R in rels:
        k = len(R[0])
        tuples = [tuple(t) for t in R]
        for s, n in syms.items():
            scopes = set()
            for rows in itertools.product(R, repeat=n):
                scopes.add(tuple(index[s, tuple(row[j] for row in rows)] for j in range(k)))
            for sc in scopes:
                m.AddAllowedAssignments([vars_[i] for i in sc], tuples)
    return m, f


def gpu_instance(j, cond, D, rels):
    """Run the GPU half (maltsev.pl), then read its tables: (classes, fixed, [(rel, scopes)])."""
    r = j.query_once("has_polymorphism_build(C, D, R, NC, NS, G)", {"C": cond, "D": D, "R": rels})
    gpu = r["G"] / 1000
    t0 = time.perf_counter()
    snap = swi._programs["mc"].ensure()
    classes = snap.table("mc_class")[:, 0]
    fixed = snap.table("mc_fixed")
    groups = []
    syms = T.CONDITIONS[cond][0]
    for i, R in enumerate(rels):
        for s in syms:
            groups.append((R, snap.table(f"mc_scope_{i}_{s}")))
    read = time.perf_counter() - t0
    return gpu, read, classes, fixed, groups


def gpu_model(D, classes, fixed, groups):
    m = cp_model.CpModel()
    classes = np.sort(classes)
    xs = [m.NewIntVar(0, D - 1, f"c{i}") for i in range(len(classes))]
    pos = lambda ids: np.searchsorted(classes, ids)          # class id -> variable index
    for c, v in zip(pos(fixed[:, 0]).tolist(), (fixed[:, 1] >> 1).tolist()):  # (integer ids are 2v)
        m.Add(xs[c] == v)
    for R, scopes in groups:
        tuples = [tuple(t) for t in R]
        for sc in pos(scopes).tolist():
            m.AddAllowedAssignments([xs[i] for i in sc], tuples)
    return m


def clingo_times():
    out = {}
    path = ROOT / "bench" / "results_maltsev.md"
    for line in path.read_text().splitlines()[2:]:
        cells = [c.strip() for c in line.strip("|").split("|")]
        out[(cells[0], cells[1])] = (cells[5], cells[6], cells[9])     # GPU, fastfd, clingo
    return out


def main():
    j = swi.init_prolog()
    j.consult(T.EX)
    j.query_once("set_mc_solver(fastfd, [dom_wdeg])")
    ref = clingo_times()
    head = ["| condition | structure | answer | GPU + fastfd | CP-SAT (build + 1 worker) | CP-SAT (all cores) "
            "| GPU + CP-SAT (1 worker) | GPU + CP-SAT (all cores) | clingo |",
            "|---|---|---|---|---|---|---|---|---|"]
    lines = list(head)
    for cond, D, rels, desc, _ in cases():
        # GPU + fastfd (the pipeline; warm)
        j.query_once("has_polymorphism(C, D, R, _W)", {"C": cond, "D": 2, "R": [[[0, 0], [0, 1]]]})
        t0 = time.perf_counter()
        r = j.query_once("has_polymorphism(C, D, R, W)", {"C": cond, "D": D, "R": rels})
        t_ff = time.perf_counter() - t0
        answer = bool(r["truth"])
        # CP-SAT alone
        t0 = time.perf_counter()
        m, f = direct_model(cond, D, rels)
        build = time.perf_counter() - t0
        a1, s1, solver = cpsat_solve(m, 1)
        if a1 is True:
            T.check_witness(cond, D, rels, [[s, list(a), solver.Value(v)] for (s, a), v in f.items()])
        an, sn, _ = cpsat_solve(m, 0)
        # GPU + CP-SAT
        gpu, read, classes, fixed, groups = gpu_instance(j, cond, D, rels)
        t0 = time.perf_counter()
        mg = gpu_model(D, classes, fixed, groups)
        gbuild = time.perf_counter() - t0
        g1, gs1, _ = cpsat_solve(mg, 1)
        gn, gsn, _ = cpsat_solve(mg, 0)
        for a in (a1, an, g1, gn):
            assert a == "timeout" or a == answer, (cond, desc, a, answer)
        fmt = lambda a, t: f"> {LIMIT:.0f}" if a == "timeout" else f"{t:.2f}"   # noqa: E731
        clingo = ref.get((cond, desc.replace("<=", "<=")), ("", "", "?"))[2]
        line = (f"| {cond} | {desc} | {'exists' if answer else 'none'} | {t_ff:.2f} | "
                f"{build:.2f} + {fmt(a1, s1)} | {build:.2f} + {fmt(an, sn)} | "
                f"{gpu + read + gbuild:.2f} + {fmt(g1, gs1)} | {gpu + read + gbuild:.2f} + {fmt(gn, gsn)} | {clingo} |")
        lines.append(line)
        print(line, flush=True)
    (ROOT / "bench" / "results_maltsev_cpsat.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
