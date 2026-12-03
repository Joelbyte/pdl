"""pdl against clingo (ASP) on a selection of the NP problems of bench/np_problems.py.

    python bench/bench_asp.py [--only NAME ...] [--limit SECONDS]

Two ASP formulations per problem, where they exist:
  * guess & check: the idiomatic ASP encoding (choice rules, constraints, #sum / #minimize /
    #maximize), solved by clasp's conflict-driven search;
  * DP: the same dynamic program as the pdl program, as stratified Datalog — gringo evaluates
    it completely while grounding (bitwise & ? ~ stand in for the set operators).
Same instances (same generator and seed) as bench_np.py; every answer is checked against the
Python solution. clingo runs single-threaded with its default configuration.
Writes bench/results_asp.md.
"""
from __future__ import annotations

import argparse
import gc
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdl import Engine  # noqa: E402
import np_problems as NP  # noqa: E402


def facts_asp(facts: dict) -> str:
    out = []
    for p, rows in facts.items():
        for r in rows:
            out.append(f"{p}({','.join(str(x) for x in r)})." if r else f"{p}.")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- encodings
# each: (instance facts for clingo, encoding, how to read the answer)

def gc_subset_sum(facts, data):
    return facts_asp(facts), """
{ in(I) : item(I, _) }.
:- target(T), #sum { W, I : in(I), item(I, W) } != T.
""", "sat"


def dp_subset_sum(facts, data):
    return facts_asp(facts), """
ss(0, 0) :- start(_).
ss(I, S) :- item(I, _), ss(I - 1, S).
ss(I, S0 + W) :- item(I, W), ss(I - 1, S0), target(T), S0 + W <= T.
yes :- last(I), target(T), ss(I, T).
#show yes/0.
""", "shown"


def gc_knapsack(facts, data):
    return facts_asp(facts), """
{ in(I) : item(I, _, _) }.
:- cap(C), #sum { W, I : in(I), item(I, W, _) } > C.
#maximize { V, I : in(I), item(I, _, V) }.
""", "max"


def gc_late_jobs(facts, data):
    return facts_asp(facts), """
% jobs are numbered in due-date order: a set of jobs is on time iff each one meets its due
% date when they run in that order
{ on(J) : job(J, _, _, _) }.
:- on(J), job(J, _, D, _), #sum { P, K : on(K), job(K, P, _, _), K <= J } > D.
#maximize { W, J : on(J), job(J, _, _, W) }.
""", "max"


def gc_tsp(facts, data):
    return facts_asp(facts), """
node(X) :- d(X, _, _).
1 { cycle(X, Y) : d(X, Y, _) } 1 :- node(X).
1 { cycle(X, Y) : d(X, Y, _) } 1 :- node(Y).
reached(0).
reached(Y) :- cycle(X, Y), reached(X).
:- node(Y), not reached(Y).
#minimize { D, X, Y : cycle(X, Y), d(X, Y, D) }.
""", "min"


def gc_ham_count(facts, data):
    return facts_asp(facts), """
{ next(X, Y) : e(X, Y) } 1 :- node(X).
:- node(Y), #count { X : next(X, Y) } > 1.
first(X) :- node(X), not haspred(X).
haspred(Y) :- next(_, Y).
:- #count { X : first(X) } != 1.
reach(X) :- first(X).
reach(Y) :- reach(X), next(X, Y).
:- node(X), not reach(X).
""", "count"


def gc_set_cover(facts, data):
    n, fam = data
    mem = "\n".join(f"mem({i},{x})." for i, f in enumerate(fam) for x in range(n) if f >> x & 1)
    return facts_asp(facts) + mem + "\n" + "\n".join(f"el({x})." for x in range(n)) + "\n", """
{ sel(I) : fam(I, _) }.
covered(X) :- sel(I), mem(I, X).
:- el(X), not covered(X).
#minimize { 1, I : sel(I) }.
""", "min"


def _window_edges(nb):
    return "\n".join(f"e({i},{i - d})." for i, m in nb.items() for d in range(1, 63) if m >> d & 1)


def gc_mis(facts, data):
    n, w, nb = data
    return "\n".join(f"v({i})." for i in range(1, n + 1)) + "\n" + _window_edges(nb) + "\n", """
{ in(V) : v(V) }.
:- e(U, V), in(U), in(V).
#maximize { 1, V : in(V) }.
""", "max"


def gc_coloring(facts, data):
    n, w, edges = data
    return ("\n".join(f"v({i})." for i in range(n)) + "\n" +
            "\n".join(f"e({a},{b})." for a, b in sorted(edges)) + "\n"), """
c(0..2).
1 { col(V, C) : c(C) } 1 :- v(V).
:- e(U, V), col(U, C), col(V, C).
""", "sat"


def gc_sat(facts, data):
    n, w, clauses = data
    lines = [f"v({i})." for i in range(1, n + 1)]
    for c, (i, p, q) in enumerate(clauses):
        lines.append(f"cl({c}).")
        lines += [f"pos({c},{i - d})." for d in range(w) if p >> d & 1]
        lines += [f"neg({c},{i - d})." for d in range(w) if q >> d & 1]
    return "\n".join(lines) + "\n", """
{ t(V) : v(V) }.
:- cl(C), t(V) : neg(C, V); not t(V) : pos(C, V).
""", "sat"


def dp_sat(facts, data):
    return facts_asp(facts), """
win(0).
win(S ? (2 ** X)) :- win(S), slot(X).
bad(I, S) :- cl(I, P, N), win(S), S & P = 0, N & ~S = 0.
sat(0, 0) :- start(_).
sat(I, S2) :- sat(I - 1, S), var(I), w(W), S2 = (S * 2) & (2 ** W - 2), not bad(I, S2).
sat(I, S2) :- sat(I - 1, S), var(I), w(W), S2 = ((S * 2) & (2 ** W - 2)) ? 1, not bad(I, S2).
satisfiable :- n(N), sat(N, _).
#show satisfiable/0.
""", "shown"


SAT_DECISION = r"""
win({}).
win(S2) :- win(S), slot(X), S2 is S \/ {X}.
bad(I, S) :- cl(I, P, N), win(S), S /\ P #= {}, N \ S #= {}.
sat(0, {}) :- start(_).
sat(I, S2) :- sat(I0, S), var(I), I0 is I - 1, w(W), S2 is (S * 2) /\ {1..W - 1}, \+ bad(I, S2).
sat(I, S2) :- sat(I0, S), var(I), I0 is I - 1, w(W), S2 is ((S * 2) /\ {1..W - 1}) \/ {0}, \+ bad(I, S2).
satisfiable(N) :- n(N), sat(N, _).
"""

# name -> problem, size (None: bench size), [(label, encoder)], pdl program override
SELECTION = {
    "subset sum": ("subset sum", None, [("guess & check", gc_subset_sum), ("DP (gringo)", dp_subset_sum)], None),
    "0/1 knapsack": ("0/1 knapsack", None, [("guess & check", gc_knapsack)], None),
    "weighted late jobs": ("weighted late jobs", None, [("guess & check", gc_late_jobs)], None),
    "TSP": ("TSP", None, [("guess & check", gc_tsp)], None),
    "TSP, 12 cities": ("TSP", 12, [("guess & check", gc_tsp)], None),
    "#Hamiltonian paths, 11 nodes": ("#Hamiltonian paths", (11, 0.5), [("guess & check", gc_ham_count)], None),
    "#Hamiltonian paths": ("#Hamiltonian paths", None, [("guess & check", gc_ham_count)], None),
    "set cover": ("set cover", None, [("guess & check", gc_set_cover)], None),
    "3-colouring (bandwidth w)": ("3-colouring (bandwidth w)", None, [("guess & check", gc_coloring)], None),
    "3-colouring, uncolourable": ("3-colouring (bandwidth w)", (5000, 5, 0.18), [("guess & check", gc_coloring)], None),
    "max independent set (bandwidth w)": ("max independent set (bandwidth w)", None, [("guess & check", gc_mis)], None),
    "SAT (bandwidth w)": ("SAT (bandwidth w)", None, [("guess & check", gc_sat), ("DP (gringo)", dp_sat)], None),
}


def run_clingo(text: str, limit: float, kind: str = "count"):
    with tempfile.NamedTemporaryFile("w", suffix=".lp", delete=False) as f:
        f.write(text)
        path = f.name
    t0 = time.perf_counter()
    try:
        # decision problems stop at the first model (the DP's result atom must be printed);
        # optimization and counting go through all models
        mode = ["-n", "1"] if kind == "shown" else ["-n", "1", "-q"] if kind == "sat" else ["-n", "0", "-q"]
        p = subprocess.run(["clingo", path, *mode, "--stats=1", f"--time-limit={int(limit)}"],
                           capture_output=True, text=True, timeout=limit + 60)
        out = p.stdout
    except subprocess.TimeoutExpired:
        out = "TIMEOUT"
    wall = time.perf_counter() - t0
    Path(path).unlink()
    return out, wall


def parse(out: str, kind: str):
    """(answer or None, finished?, note)."""
    if out == "TIMEOUT":
        return None, False, "timeout"
    # a time limit: INTERRUPTED / TIME LIMIT, and a count as a lower bound ("Models : 123+")
    done = not ("INTERRUPTED" in out or "TIME LIMIT" in out or re.search(r"^Models\s*:\s*\d+\+", out, re.M))
    if kind == "sat":
        if "UNSATISFIABLE" in out:
            return False, True, ""
        return (True, True, "") if "SATISFIABLE" in out else (None, done, "")
    if kind == "shown":  # the DP's result atom is shown iff derived
        if "UNSATISFIABLE" in out:
            return None, done, "unsat?"
        m = re.findall(r"^Answer: \d+[^\n]*\n(.*)$", out, re.M)
        return (bool(m and m[-1].strip()), done, "") if "SATISFIABLE" in out else (None, done, "")
    if kind in ("min", "max"):
        opts = re.findall(r"^Optimization\s*:\s*(-?\d+)", out, re.M)
        if not opts:
            return None, done, "no model"
        v = int(opts[-1])
        v = -v if kind == "max" else v
        if "OPTIMUM FOUND" in out:
            return v, True, ""
        return v, False, f"best found {v}, optimality not proven"
    if kind == "count":
        m = re.search(r"^Models\s*:\s*(\d+)", out, re.M)
        n = int(m.group(1)) if m else None
        return n, done and m is not None, "" if done else f"{n:,} counted in the time limit"


def ground_time(out: str):
    m = re.search(r"^Time\s*:\s*[\d.]+s \(Solving: ([\d.]+)s 1st Model: [\d.]+s Unsat: [\d.]+s\)", out, re.M)
    t = re.search(r"^Time\s*:\s*([\d.]+)s", out, re.M)
    if m and t:
        return float(t.group(1)) - float(m.group(1)), float(m.group(1))
    return None, None


def run_pdl(program, facts, kw, device):
    if device == "mps":
        gc.collect()
        torch.mps.empty_cache()
    eng = Engine(program, device=device, **kw)
    for p, rows in facts.items():
        eng.add_facts(p, rows)
    t0 = time.perf_counter()
    eng.run()
    return time.perf_counter() - t0, eng


def fmt(t):
    return "–" if t is None else (f"{t:.3f}" if t < 10 else f"{t:.1f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--limit", type=float, default=300)
    ap.add_argument("--out", default=str(Path(__file__).parent / "results_asp.md"))
    args = ap.parse_args()
    ver = subprocess.run(["clingo", "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    head = "| problem | size | answer | pdl mps s | pdl cpu s | ASP formulation | clingo s (ground + solve) | clingo result |"
    lines = [f"{ver}, single-threaded, time limit {int(args.limit)} s; torch {torch.__version__}; "
             "times in seconds (pdl: evaluation, MPS second run; clingo: wall clock incl. grounding)", "",
             head, "|" + "---|" * (head.count("|") - 1)]
    print("\n".join(lines), flush=True)
    dev_mps = torch.backends.mps.is_available()
    for label, (name, size, encs, prog) in SELECTION.items():
        if args.only and label not in args.only:
            continue
        prob = NP.PROBLEMS[name]
        size = size or prob["sizes"]["bench"]
        facts, data = prob["instance"](size, 1)
        want = prob["baseline"](data)
        program = prog or NP.program_of(name, size)
        kw = prob.get("engine", {})
        times = {}
        for dev in (["mps"] if dev_mps else []) + ["cpu"]:
            if dev == "mps":
                run_pdl(program, facts, kw, dev)  # warm-up
            t, eng = run_pdl(program, facts, kw, dev)
            got = prob["answer"](eng) if prog is None else bool(eng.tuples("satisfiable"))
            assert got == want, (label, dev, got, want)
            times[dev] = t
            del eng
            if dev == "cpu" and t > 60:
                break
        for flabel, enc in encs:
            inst, rules, kind = enc(facts, data)
            out, wall = run_clingo(inst + rules, args.limit, kind)
            ans, finished, note = parse(out, kind)
            if finished and ans is not None:
                assert ans == want, (label, flabel, ans, want, out[-800:])
            g, s = ground_time(out)
            tm = f"{fmt(wall)} ({fmt(g)} + {fmt(s)})" if g is not None else fmt(wall)
            if not finished:
                tm = f"> {int(args.limit)}" if out == "TIMEOUT" or "INTERRUPTED" in out else tm
            res = ("ok" if finished and ans is not None else note) or "?"
            line = (f"| {label} | {NP.describe(size) if hasattr(NP, 'describe') else size} | {want} | "
                    f"{fmt(times.get('mps'))} | {fmt(times.get('cpu'))} | {flabel} | {tm} | {res} |")
            lines.append(line)
            print(line, flush=True)
    Path(args.out).write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
