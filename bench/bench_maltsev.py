"""Benchmark: deciding strong Maltsev conditions on larger structures, with
examples/algebra/04_maltsev/maltsev.pl (PLATO Datalog builds the indicator CSP, CLP(FD) searches) against
clingo (guess and check, the same encoding as tests/test_maltsev.py). Writes
bench/results_maltsev.md.

    python bench/bench_maltsev.py
"""
import itertools
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from pdl import swi  # noqa: E402
import test_maltsev as T  # noqa: E402

LIMIT = 10                      # seconds per solver run (short; the recorded results used 300)


def clingo_run(cond, D, rels):
    # reuse the test's encoding by capturing what it sends to clingo
    captured = {}
    real = subprocess.run

    def fake(args, input=None, **kw):
        captured["text"] = input
        class R:
            stdout = "SATISFIABLE"
        return R()
    subprocess.run = fake
    try:
        T.clingo_exists(cond, D, rels)
    finally:
        subprocess.run = real
    t0 = time.perf_counter()
    try:
        out = real(["clingo", "-n", "1", "-q", f"--time-limit={LIMIT}"], input=captured["text"],
                   capture_output=True, text=True, timeout=LIMIT + 10).stdout
    except subprocess.TimeoutExpired:
        return "timeout", LIMIT
    t = time.perf_counter() - t0
    if "UNSATISFIABLE" in out:
        return False, t
    if "SATISFIABLE" in out:
        return True, t
    return "timeout", t


def cases():
    """(condition, D, relations, description, row combinations) of the benchmark."""
    cases = []
    for D in (5, 7):  # a chain (x <= y): the median is a majority operation, so every condition here holds
        le = [[a, b] for a in range(D) for b in range(D) if a <= b]
        for cond in ("siggers", "wnu3", "majority"):
            cases.append((cond, D, [le], f"x <= y, D = {D}", len(le) ** (4 if cond == "siggers" else 3)))
    add = [[a, b, a ^ b] for a in range(4) for b in range(4)]  # x + y = z over (Z_2)^2: affine
    for cond in ("minority", "maltsev", "majority"):
        cases.append((cond, 4, [add], "x + y = z over (Z_2)^2", 16 ** 3))
    for D, m in [(4, 8), (4, 12), (5, 15), (6, 20), (6, 30)]:
        rng = random.Random(D * 100 + m)
        R = sorted(rng.sample(list(itertools.product(range(D), repeat=2)), m))
        cases.append(("siggers", D, [[list(t) for t in R]], f"binary, D = {D}, {m} tuples", m ** 4))
    for D, m in [(3, 14), (4, 30), (5, 60)]:
        rng = random.Random(D * 7 + m)
        R = sorted(rng.sample(list(itertools.product(range(D), repeat=3)), m))
        cases.append(("wnu3", D, [[list(t) for t in R]], f"ternary, D = {D}, {m} tuples", m ** 3))
        cases.append(("majority", D, [[list(t) for t in R]], f"ternary, D = {D}, {m} tuples", m ** 3))
    return cases


def main():
    j = swi.init_prolog()
    j.consult(T.EX)
    lines = ["| condition | structure | row combinations | entry classes | distinct scopes | GPU build s | fastfd search s | clpfd search s | answer | clingo s |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for cond, D, rels, desc, combos in cases():
        j.query_once("has_polymorphism(C, D, R, _W)", {"C": cond, "D": 2, "R": [[[0, 0], [0, 1]]]})  # (warm)
        search = {}
        for solver, opts in (("fastfd", ["dom_wdeg"]), ("clpfd", ["ff"])):
            j.query_once("set_mc_solver(S, O)", {"S": solver, "O": opts})
            t0 = time.perf_counter()
            # (every output bound in every branch: janus does not return unbound variables)
            none = "W = none, NC = 0, NS = 0, G = 0, S = 0"
            r = j.query_once(f"catch((call_with_time_limit(L, has_polymorphism(C, D, R, W, stats(NC, NS, G, S))) -> Out = yes "
                             f"; Out = no, {none}), time_limit_exceeded, (Out = timeout, {none}))",
                             {"C": cond, "D": D, "R": rels, "L": LIMIT})
            t = time.perf_counter() - t0
            r["truth"] = r["Out"] == "yes"
            if r["Out"] == "timeout":
                r2 = j.query_once("has_polymorphism_build(C, D, R, NC, NS, G)", {"C": cond, "D": D, "R": rels})
                r.update({k: r2[k] for k in ("NC", "NS", "G")})
                search[solver] = (None, "timeout")
                continue
            if not r["truth"]:  # (stats of a failed search: from the GPU part alone)
                r2 = j.query_once("has_polymorphism_build(C, D, R, NC, NS, G)", {"C": cond, "D": D, "R": rels})
                r.update({k: r2[k] for k in ("NC", "NS", "G")}); r["S"] = None
            if r["truth"]:
                T.check_witness(cond, D, rels, r["W"])
            search[solver] = (max(0.0, t - r["G"] / 1000) if r["S"] is None else r["S"] / 1000, r["truth"])
        answers = {a for _, a in search.values() if a != "timeout"}
        assert len(answers) <= 1, (cond, desc, search)
        r["truth"] = answers.pop() if answers else None
        cell = lambda e: f"> {LIMIT}" if e[1] == "timeout" else f"{e[0]:.2f}"   # noqa: E731
        j.query_once("set_mc_solver(fastfd, [dom_wdeg])")
        ok, tc = clingo_run(cond, D, rels)
        assert ok == "timeout" or r["truth"] is None or ok == r["truth"], (cond, desc, ok, r["truth"])
        line = (f"| {cond} | {desc} | {combos:,} | {r['NC']:,} | {r['NS']:,} | {r['G'] / 1000:.2f} | "
                f"{cell(search['fastfd'])} | {cell(search['clpfd'])} | "
                f"{'?' if r['truth'] is None else 'exists' if r['truth'] else 'none'} | "
                f"{'> %d' % LIMIT if ok == 'timeout' else '%.2f' % tc} |")
        lines.append(line)
        print(line, flush=True)
    (ROOT / "bench" / "results_maltsev.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
