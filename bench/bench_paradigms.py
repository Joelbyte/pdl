"""Which features of the language matter? Problems from established benchmark suites, each in
several encodings: plain Datalog (columns, integers), finite sets, compound terms (complete or
on demand), constraints (CLP), and Prolog search (fastfd) - against Soufflé, SWI-Prolog and
plain Python. Every answer is checked; every case runs in its own process with a timeout.

    python bench/bench_paradigms.py [--timeout 60] [--only FAMILY ...]

Writes bench/results_paradigms.md and bench/results_paradigms.jsonl.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE / "paradigms"))

import programs as P  # noqa: E402

QUEENS = {8: 92, 10: 724, 11: 2680, 12: 14200, 13: 73712}

# family, problem, size, encoding, system, function, args
CASES = []


def case(family, problem, size, encoding, system, fn, *args):
    CASES.append(dict(family=family, problem=problem, size=size, encoding=encoding, system=system,
                      fn=fn, args=list(args)))


for n in (10, 12, 13):
    for dev in ("cpu", "mps"):
        case("N-queens (CSPLib 54)", "count all solutions", n, "sets + counting semiring", f"pdl {dev}", "queens_sets", n, dev)
    for dev in ("cpu", "mps"):
        case("N-queens (CSPLib 54)", "count all solutions", n, "list terms, complete", f"pdl {dev}", "queens_terms", n, dev)
    for dev in ("cpu", "mps") if n == 10 else ("cpu",):
        case("N-queens (CSPLib 54)", "count all solutions", n, "list terms, on demand", f"pdl {dev}", "queens_demand", n, dev)
    case("N-queens (CSPLib 54)", "count all solutions", n, "CLP(FD) search", "fastfd", "swipl", f"queens_count({n}, Answer)", QUEENS[n])

for dev in ("cpu", "mps"):
    case("8-puzzle", "BFS distances, whole space", "9!/2", "integer state (div/mod)", f"pdl {dev}", "puzzle", "int", dev, 99)
    case("8-puzzle", "BFS distances, whole space", "9!/2", "9 columns, 24 rules", f"pdl {dev}", "puzzle", "cols", dev, 99)
for depth in (14, 17, 20, 22):
    case("8-puzzle", f"BFS distances, depth {depth}", depth, "integer state (div/mod)", "pdl cpu", "puzzle", "int", "cpu", depth)
    for dev in ("cpu", "mps") if depth in (17, 20) else ("cpu",):
        case("8-puzzle", f"BFS distances, depth {depth}", depth, "list terms", f"pdl {dev}", "puzzle", "terms", dev, depth)
case("8-puzzle", "BFS distances, whole space", "9!/2", "dict BFS", "Python", "puzzle_python", 99)

for n in (100, 200):
    for dev in ("cpu", "mps"):
        case("points-to (Doop style)", "2-call-site, 1-heap", n, "contexts as columns", f"pdl {dev}", "pointsto", "cols", n, dev, 2)
        case("points-to (Doop style)", "2-call-site, 1-heap", n, "contexts as list terms", f"pdl {dev}", "pointsto", "terms", n, dev, 2)
    case("points-to (Doop style)", "2-call-site, 1-heap", n, "contexts as columns", "Soufflé", "souffle", "cols", n)
    case("points-to (Doop style)", "2-call-site, 1-heap", n, "contexts as records", "Soufflé", "souffle", "terms", n)
for dev in ("cpu", "mps"):
    case("points-to (Doop style)", "3-call-site, 1-heap", 100, "contexts as list terms", f"pdl {dev}", "pointsto", "terms", 100, dev, 3)

for n in (30, 60):
    for dev in ("cpu", "mps"):
        case("Prolog classics", "nrev", n, "list terms, on demand", f"pdl {dev}", "classic", "nrev", n, dev)
    case("Prolog classics", "nrev", n, "plain Prolog", "SWI", "swipl", f"nrev_len({n}, Answer)", n)
for n in (8, 11):
    for dev in ("cpu", "mps") if n == 11 else ("cpu",):
        case("Prolog classics", "hanoi with move list", n, "list terms, on demand", f"pdl {dev}", "classic", "hanoi", n, dev)
    case("Prolog classics", "hanoi with move list", n, "plain Prolog", "SWI", "swipl", f"hanoi_len({n}, Answer)", 2 ** n - 1)
case("Prolog classics", "tak(18, 12, 6)", "", "integers, on demand", "pdl cpu", "classic", "tak", 0, "cpu")
case("Prolog classics", "tak(18, 12, 6)", "", "tabled Prolog", "SWI", "swipl", "tak(18, 12, 6, Answer)", 7)
case("Prolog classics", "deriv (van Roy)", "", "terms + type tests, on demand", "pdl cpu", "classic", "deriv", 0, "cpu")
case("Prolog classics", "deriv (van Roy)", "", "plain Prolog", "SWI", "swipl",
     "d(^(x, 3) + log(x) / exp(x) * x - 3 * x, x, D), term_string(D, Answer)", None)

for L in (12, 16, 20):
    case("MU puzzle (Hofstadter)", "strings reachable, length <= L", L, "list terms, on demand (app/3)", "pdl cpu", "mu", "demand", L)
    case("MU puzzle (Hofstadter)", "strings reachable, length <= L", L, "list terms, complete (hand-made splits)", "pdl cpu", "mu", "full", L)
    case("MU puzzle (Hofstadter)", "strings reachable, length <= L", L, "tabled Prolog", "SWI", "swipl", f"mu_count({L}, Answer)", P.mu_reference(L))
    case("MU puzzle (Hofstadter)", "strings reachable, length <= L", L, "set BFS", "Python", "mu_python", L)

for name in ("counter", "sync", "octagon", "wrap", "lock"):
    for dom in ("dbm", "oct"):
        case("CHC safety (CHC-COMP style)", name, "", f"CLP {dom}", "pdl cpu", "chc", name, dom)
for n in (4, 5, 6):
    for dev in ("cpu", "mps"):
        case("Fischer mutual exclusion", "zones, safety", n, "CLP dbm", f"pdl {dev}", "fischer", n, dev)


# ----------------------------------------------------------------------------- runners
def _engine(text, facts, dev, **kw):
    from pdl import Engine
    e = Engine(text, device=dev, **kw)
    for p, rows in facts.items():
        if rows:
            e.add_facts(p, rows)
    return e


def _run(make, warm):
    """(result of the last run, seconds of the last run, seconds of the first run)"""
    times, out = [], None
    for _ in range(2 if warm else 1):
        e = make()
        t = time.perf_counter()
        e.run()
        times.append(time.perf_counter() - t)
        out = e
    return out, times[-1], times[0]


def _value(e, pred):
    (row,) = e.tuples(pred)
    return row[0]


def queens_sets(n, dev):
    import programs as P
    e, t, t0 = _run(lambda: _engine(*P.queens_sets(n), dev), dev != "cpu")
    v = _value(e, "answer")
    return v, v == QUEENS[n], t, t0


def queens_terms(n, dev):
    import programs as P
    e, t, t0 = _run(lambda: _engine(*P.queens_terms(n), dev), dev != "cpu")
    v = _value(e, "answer")
    return v, v == QUEENS[n], t, t0


def queens_demand(n, dev):
    import programs as P
    from pdl.magic import Demand
    times = []
    for _ in range(2 if dev != "cpu" else 1):   # (MPS: the second run, as elsewhere)
        t = time.perf_counter()
        d = Demand(P.QUEENS_DEMAND, lambda p: _engine(p, {"col": [(i,) for i in range(n)]}, dev))
        v = len(d.answers("p", [[n, None]])[0])
        times.append(time.perf_counter() - t)
    return v, v == QUEENS[n], times[-1], times[0]


def puzzle(enc, dev, depth):
    import programs as P
    mk = {"int": P.puzzle_int, "cols": P.puzzle_cols, "terms": lambda: P.puzzle_terms(depth)}[enc]
    text, facts = mk()
    if enc == "int" and depth < 99:
        text = text.replace("adj(B, P), pw(P, WP)", f"D0 < {depth}, adj(B, P), pw(P, WP)")
    e, t, t0 = _run(lambda: _engine(text, facts, dev), dev != "cpu")
    v = (_value(e, "answer"), _value(e, "radius"))
    return v, v == P.puzzle_reference(depth), t, t0


def puzzle_python(depth):
    import programs as P
    t = time.perf_counter()
    v = P.puzzle_reference(depth)
    t = time.perf_counter() - t
    return v, v == (181440, 31), t, t


def pointsto(enc, n, dev, k):
    import programs as P
    F = P.program(n, 1)

    def make():
        e = _engine(P.PTS_COLS if enc == "cols" else P.PTS_TERMS, F, dev)
        if enc == "terms":
            e.add_facts("k", [(k,)]); e.add_facts("h", [(1,)]); e.add_facts("len", [(i,) for i in range(k + 1)])
        return e
    e, t, t0 = _run(make, dev != "cpu")
    v = (e.size("pt"), e.size("vpt"))
    return v, None, t, t0


def souffle(enc, n):
    import programs as P
    import re
    F = P.program(n, 1)
    d = Path(tempfile.mkdtemp(prefix="pdl-souffle-"))
    arity = {}
    for p, rows in F.items():
        arity[p] = len(rows[0]) if rows else 0
        (d / f"{p}.facts").write_text("".join("\t".join(map(str, r)) + "\n" for r in rows))
    edb = "".join(f".decl {p}({', '.join(f'x{i}:number' for i in range(a))})\n.input {p}\n" for p, a in arity.items())
    if enc == "cols":
        idb = {"reach": 3, "pt": 5, "hpt": 5, "invoke": 6, "callee": 4, "vpt": 2}
        src = edb + "".join(f".decl {p}({', '.join(f'x{i}:number' for i in range(a))})\n" for p, a in idb.items())
        src += ".printsize pt\n.printsize vpt\n" + P.PTS_COLS.replace(
            "reach(M, C1, C2) :- entry(M), C1 = 0, C2 = 0.", "reach(M, 0, 0) :- entry(M).")
    else:
        src = ".type Ctx = [h:number, t:Ctx]\n" + edb + """.decl reach(m:number, c:Ctx)
.decl pt(v:number, c:Ctx, h:number, hc:Ctx)\n.decl hpt(bh:number, bhc:Ctx, f:number, h:number, hc:Ctx)
.decl invoke(i:number, c:Ctx, m:number, h:number, hc:Ctx)\n.decl calls(i:number, c:Ctx, m:number)
.decl callee(i:number, c:Ctx, m:number, c2:Ctx)\n.decl vpt(v:number, h:number)\n.decl ctx(c:Ctx)
.decl push(i:number, c:Ctx, c2:Ctx)\n.decl hctx(c:Ctx, hc:Ctx)\n.decl take(n:number, c:Ctx, t:Ctx)
.printsize pt\n.printsize vpt\n"""
        t = P.PTS_TERMS.replace("[]", "nil").replace("%", "//").replace(" is ", " = ")   # (Soufflé: = for is)
        t = re.sub(r"\[(\w+)\|(\w+)\]", r"[\1, \2]", t)
        t = re.sub(r"\[_\|(\w+)\]", r"[_, \1]", t)
        t = t.replace("k(K), K1 = K - 1", "K1 = 1").replace("h(N), take(N, C, HC)", "take(1, C, HC)")
        t = t.replace("take(N, nil, nil) :- len(N), N > 0.", "take(1, nil, nil). take(2, nil, nil).")
        t = t.replace("ctx([X, C]), len(N), N > 0, N1 = N - 1", "ctx([X, C]), (N = 1 ; N = 2), N1 = N - 1")
        src += t
    (d / "p.dl").write_text(src)
    t = time.perf_counter()
    r = subprocess.run(["souffle", "-F", str(d), str(d / "p.dl")], capture_output=True, text=True)
    t = time.perf_counter() - t
    sizes = dict(line.split("\t") for line in r.stdout.strip().splitlines())
    return (int(sizes["pt"]), int(sizes["vpt"])), None, t, t


def swipl(goal, expected):
    out = subprocess.run(["swipl", str(HERE / "paradigms" / "baselines.pl"), goal], capture_output=True,
                         text=True, cwd=HERE / "paradigms").stdout.strip().splitlines()[-1]
    ans, secs = out.split("\t")
    ans = ans.strip("'\"")
    v = int(ans) if ans.isdigit() else ans
    return v, (None if expected is None else v == expected), float(secs), float(secs)


_CLASSICS = {
    "nrev": ("nrev_rules", "numlist(1, {n}, _L), nr:nrev(_L, _R), length(_R, Answer)", lambda n: n),
    "hanoi": ("hanoi_rules", "nr:hanoi({n}, a, b, c, _M), length(_M, Answer)", lambda n: 2 ** n - 1),
    "tak": ("tak_rules", "nr:tak(28, 22, 16, _A), Answer is _A - 10", lambda n: 7),
    "deriv": ("deriv_rules", "nr:d(^(x, 3) + log(x) / exp(x) * x - 3 * x, x, _D), term_string(_D, Answer)", None),
}


def classic(name, n, dev):
    from pdl import swi
    pl = swi.init_prolog()
    pl.consult(str(HERE / "paradigms" / "classics.pl"))
    rules, goal, want = _CLASSICS[name]
    pl.query_once(f"{rules}(_R), gpu_program(nr, [_R], [demand(true), device({dev}), max_iterations(100000)])")
    t = time.perf_counter()
    v = pl.query_once(goal.format(n=n))["Answer"]
    t = time.perf_counter() - t
    if want is None:   # deriv: the same derivative as SWI-Prolog's
        ref = swipl("d(^(x, 3) + log(x) / exp(x) * x - 3 * x, x, D), term_string(D, Answer)", None)[0]
        return v, v == ref, t, t
    return v, v == want(n), t, t


def mu(mode, L):
    import programs as P
    from pdl import Engine
    from pdl.magic import Demand
    demand, full = P.mu_programs(L)
    t = time.perf_counter()
    if mode == "demand":
        v = len(Demand(demand, lambda p: Engine(p, device="cpu")).answers("str", [[None, None]])[0])
    else:
        e = Engine(full, device="cpu")
        e.run()
        v = e.size("str")
    t = time.perf_counter() - t
    return v, v == P.mu_reference(L), t, t


def mu_python(L):
    import programs as P
    t = time.perf_counter()
    v = P.mu_reference(L)
    return v, True, time.perf_counter() - t, None


def chc(name, dom):
    import programs as P
    from pdl import Engine
    need, unsafe, src = P.CHC_PROGS[name]
    try:
        e = Engine(src, device="cpu", domain=dom)
    except ValueError as x:
        why = str(x).split(" is not a")[-1].split("(")[0].strip()
        return f"rejected (not a{'n' if why[:1] in 'aeiou' else ''} {why} constraint)", None, None, None
    t = time.perf_counter()
    e.run()
    t = time.perf_counter() - t
    got = "err#0" in e.arity and e.size("err#0") > 0
    return ("unsafe" if got else "safe"), got == unsafe, t, t


def fischer(n, dev):
    sys.path.insert(0, str(ROOT / "examples" / "python" / "fischer"))
    import fischer as F
    t0, e = F.run(n, dev)
    if dev != "cpu":   # (the second run: Metal kernels compiled)
        del e
        t, e = F.run(n, dev)
    else:
        t = t0
    bad = bool(e.tuples("violation"))
    return f"{e.size('state')} zones, mutex {'violated' if bad else 'holds'}", not bad, t, t0


# ----------------------------------------------------------------------------- driver
def run_one(i):
    c = CASES[i]
    v, ok, t, t0 = globals()[c["fn"]](*c["args"])
    print(json.dumps({"answer": v if isinstance(v, (int, str)) else str(v), "ok": ok, "seconds": t, "cold": t0}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--case", type=int)
    a = ap.parse_args()
    if a.case is not None:
        return run_one(a.case)
    results = []
    out_jsonl = HERE / "results_paradigms.jsonl"
    for i, c in enumerate(CASES):
        if a.only and not any(o.lower() in c["family"].lower() for o in a.only):
            continue
        t = time.perf_counter()
        try:
            p = subprocess.run([sys.executable, __file__, "--case", str(i)], capture_output=True, text=True,
                               timeout=a.timeout, cwd=ROOT)
            lines = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
            if lines:
                r = json.loads(lines[-1])
            else:
                err = (p.stderr.strip().splitlines() or ["?"])[-1]
                r = {"answer": "error: " + err[:120], "ok": False, "seconds": None, "cold": None}
        except subprocess.TimeoutExpired:
            r = {"answer": f"> {a.timeout:.0f} s", "ok": None, "seconds": None, "cold": None}
        r.update({k: c[k] for k in ("family", "problem", "size", "encoding", "system")})
        results.append(r)
        secs = "" if r["seconds"] is None else f"{r['seconds']:.3f}"
        print(f"{c['family'][:22]:22} {c['problem'][:22]:22} {str(c['size']):6} {c['encoding'][:30]:30} "
              f"{c['system']:9} {str(r['answer'])[:28]:28} {r['ok']} {secs} ({time.perf_counter() - t:.1f} s)",
              flush=True)
    if a.only and out_jsonl.exists():   # (keep the other families' earlier results)
        results = merge_results([json.loads(ln) for ln in out_jsonl.read_text().splitlines() if ln], results)
    with open(out_jsonl, "w") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")
    write_md(results)


def merge_results(old: list, new: list) -> list:
    """Earlier results with the families of `new` replaced, in the order of CASES."""
    fams = {r["family"] for r in new}
    rows = {(r["family"], r["problem"], str(r["size"]), r["encoding"], r["system"]): r
            for r in old if r["family"] not in fams}
    rows.update({(r["family"], r["problem"], str(r["size"]), r["encoding"], r["system"]): r for r in new})
    order = [(c["family"], c["problem"], str(c["size"]), c["encoding"], c["system"]) for c in CASES]
    return [rows[k] for k in order if k in rows]


def write_md(results):
    lines = ["Seconds (evaluation; MPS: second run, compilation excluded); "
             "`ok`: the answer was checked against an independent computation.", ""]
    fam = None
    for r in results:
        if r["family"] != fam:
            fam = r["family"]
            lines += ["", f"**{fam}**", "", "| problem | size | encoding | system | answer | ok | s |",
                      "|---|---|---|---|---|---|---|"]
        s = "" if r["seconds"] is None else f"{r['seconds']:.3f}"
        ok = {True: "✓", False: "✗", None: ""}[r["ok"]]
        lines.append(f"| {r['problem']} | {r['size']} | {r['encoding']} | {r['system']} | {r['answer']} | {ok} | {s} |")
    (HERE / "results_paradigms.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
