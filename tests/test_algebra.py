"""examples/algebra/03_algebra: the universal-algebra toolbox, and the time limits it needs.

- The engine's deadline (Engine.run(timeout=...), Engine.stop): a run stops between iterations,
  raises Timeout, and the next run starts afresh with the right answer.
- Both halves of the toolbox agree: for Boolean clones with a finite relational base (02_post.lp),
  Clo(functional base) - closures, in Datalog - and Pol(relational base) - search.py's search -
  answer every task alike.
- search.py's counts against brute force; the conditions against what is known of classic
  structures; the theory (implications, types, complexity) never contradicts itself.
- The page: driven as view.js drives it, the tasks one at a time in the background, the diagram
  and the verdict filled in, a run cut by its time limit reported as timed out."""
import itertools
import sys
import time
from pathlib import Path

import pytest

from pdl import Engine
from pdl.engine import Timeout
from pdl.parser import Compound
from pdl.program import read

ROOT = Path(__file__).resolve().parents[1]
ALG = ROOT / "examples" / "algebra" / "03_algebra"
sys.path.insert(0, str(Path(__file__).parent))


# ---------------------------------------------------------------- the engine's deadline
LONG = """n(200000).
e(I, J) :- n(N), between(1, N, I), J is I + 1.
p(X, Y) :- e(X, Y).
p(1, Y) :- p(1, X), e(X, Y).
size(K) :- aggregate_all(count, p(_, _), K)."""


def test_timeout_stops_a_run_and_the_next_run_starts_afresh():
    e = Engine(LONG, device="cpu")
    t = time.perf_counter()
    with pytest.raises(Timeout):
        e.run(timeout=0.2)
    assert time.perf_counter() - t < 1.5
    assert e.timed_out
    e.run()
    assert e.tuples("size") == {(399999,)}
    assert not e.timed_out and e.deadline is None


def test_stop_from_another_thread():
    import threading
    e = Engine(LONG, device="cpu")
    threading.Timer(0.05, lambda: setattr(e, "stop", True)).start()   # (the run takes ~0.3 s: stopped well before)
    with pytest.raises(Timeout):
        e.run()
    e.stop = False
    e.run()
    assert e.tuples("size") == {(399999,)}


# ---------------------------------------------------------------- the toolbox
def task(s):
    """A task term from its text: unary, spec(2), cond(nu(3)), ..."""
    if "(" not in s:
        return s
    f, rest = s.split("(", 1)
    a = task(rest[:-1])
    return Compound(f, (int(a) if isinstance(a, str) and a.isdigit() else a,))


@pytest.fixture(scope="module")
def toolbox():
    src = read(":- include('03_algebra.lp').\n:- dynamic mytask/1.\ntask(T) :- mytask(T).\n", base=str(ALG))
    e = Engine(src.text, device="cpu")
    e.mem_budget = 2 << 30
    return e


def ask(e, facts, tasks, limit=20.0):
    for p, n in (("given", 3), ("grel", 2), ("gtup", 2), ("gop", 2), ("gval", 3)):
        e.set_facts(p, facts.get(p, []), arity=n)
    out = {}
    for t in tasks:
        e.set_facts("mytask", [(task(t),)], arity=1)
        e.run(timeout=limit)
        out[t] = sorted((a[1], a[2]) for a in e.tuples("answer") if str(a[0]) == str(task(t)))
    return out


def rel(d, *rels):
    return {"given": [("rel", d, 20000)], "grel": [(i, len(r[0])) for i, r in enumerate(rels)],
            "gtup": [(i, sum(v * d ** j for j, v in enumerate(t))) for i, r in enumerate(rels) for t in r]}


def ops(d, *fs):
    out = {"given": [("ops", d, 20000)], "gop": [], "gval": []}
    for i, (n, f) in enumerate(fs):
        out["gop"].append((i, n))
        for args in itertools.product(range(d), repeat=n):
            out["gval"].append((i, sum(a * d ** j for j, a in enumerate(args)), f(*args)))
    return out


COMMON = ["unary", "spec(2)", "spec(3)", "sub", "cond(constant)", "cond(semilattice)", "cond(nu(3))",
          "cond(minority)", "cond(maltsev)", "cond(siggers)", "cond(qbw)", "cond(taylor)", "cond(sdmeet)",
          "cond(nu(4))", "cond(edge(3))"]


@pytest.fixture(scope="module")
def post():
    e = Engine(read(":- include('../02_post/02_post.lp').", base=str(ALG)).text, device="cpu")
    e.run()
    return e


@pytest.mark.parametrize("clone", ["d", "d1", "d2", "e2", "v0", "l2", "l3", "m2", "n2", "i2", "i0"])
def test_both_halves_agree_on_posts_clones(toolbox, post, clone):
    base = [f for c, f in post.tuples("base") if c == clone]
    rbase = [r for c, r in post.tuples("rbase") if c == clone]
    fnar = {f: n for f, n, _ in post.tuples("fn")}
    relar = {r: m for r, m, _ in post.tuples("rel")}
    vals = {}
    for f, x, v in post.tuples("val"):
        if f in base:
            vals.setdefault(f, {})[x] = v
    tups = {}
    for r, t in post.tuples("tup"):
        tups.setdefault(r, []).append(t)
    f_side = {"given": [("ops", 2, 20000)], "gop": [(f, fnar[f]) for f in base],
              "gval": [(f, x, v) for f in base for x, v in vals[f].items()]}
    r_side = {"given": [("rel", 2, 20000)], "grel": [(r, relar[r]) for r in rbase],
              "gtup": [(r, t) for r in rbase for t in tups[r]]}
    assert ask(toolbox, f_side, COMMON) == ask(toolbox, r_side, COMMON)


def test_counts_against_brute_force(toolbox):
    """|Pol^(1)| and |Pol^(2)| of small Boolean and 3-element relations, by enumerating tables."""
    cases = [(2, [[(0, 1), (1, 0)]]), (2, [[(0, 0), (0, 1), (1, 1)]]), (3, [[(0, 1), (1, 2), (2, 0)]]),
             (2, [[(1, 0, 0), (0, 1, 0), (0, 0, 1)]])]
    for d, rels in cases:
        for n in (1, 2):
            count = 0
            pts = list(itertools.product(range(d), repeat=n))
            for vals in itertools.product(range(d), repeat=len(pts)):
                f = dict(zip(pts, vals))
                if all(tuple(f[tuple(rows[i][j] for i in range(n))] for j in range(len(R[0]))) in set(R)
                       for R in rels for rows in itertools.product(R, repeat=n)):
                    count += 1
            got = ask(toolbox, rel(d, *rels), ["unary" if n == 1 else "spec(2)"])
            assert ("count", count) in got["unary" if n == 1 else "spec(2)"]


@pytest.mark.parametrize("name, facts, yes, no", [
    ("K3", rel(3, [(a, b) for a in range(3) for b in range(3) if a != b]), [], ["cond(siggers)", "cond(qbw)", "cond(nu(3))"]),
    ("directed 3-cycle", rel(3, [(0, 1), (1, 2), (2, 0)]), ["cond(maltsev)", "cond(nu(3))", "cond(minority)"], ["cond(width1)", "cond(constant)"]),
    ("x ≤ y on 3", rel(3, [(a, b) for a in range(3) for b in range(3) if a <= b]), ["cond(nu(3))", "cond(semilattice)", "cond(width1)"], ["cond(maltsev)"]),
    ("1-in-3", rel(2, [(1, 0, 0), (0, 1, 0), (0, 0, 1)]), [], ["cond(siggers)", "cond(jonsson(3))"]),
    ("x - y + z mod 3", ops(3, (3, lambda x, y, z: (x - y + z) % 3)), ["cond(maltsev)", "cond(siggers)", "cond(cm)"], ["cond(minority)", "cond(qbw)", "cond(cd)"]),
    ("min on 3", ops(3, (2, min)), ["cond(semilattice)", "cond(sdmeet)"], ["cond(nperm)", "cond(cm)"]),
    ("median on 3", ops(3, (3, lambda x, y, z: sorted((x, y, z))[1])), ["cond(nu(3))", "cond(cd)"], ["cond(nperm)", "cond(maltsev)"]),
])
def test_conditions_of_classic_structures(toolbox, name, facts, yes, no):
    got = ask(toolbox, facts, yes + no)
    for t in yes:
        assert got[t] and got[t][0][0] == "yes", (name, t, got[t])
    for t in no:
        assert got[t] and got[t][0][0] == "no", (name, t, got[t])


def test_chains_are_shortest_paths(toolbox):
    """Function side: the least Jónsson n, Gumm n and n-permutability, as Post's lattice has them."""
    med = ops(2, (3, lambda x, y, z: (x + y + z) // 2))          # D2: majority, Jónsson n = 2
    imp = ops(2, (2, lambda x, y: max(1 - x, y)))                 # S0: 3-permutable, Jónsson n = 3 (Mitschke)
    got = ask(toolbox, med, ["cond(cd)", "cond(nperm)"])
    assert got["cond(cd)"] == [("yes", 2)] and got["cond(nperm)"] == [("no", 0)]
    got = ask(toolbox, imp, ["cond(nperm)", "cond(cd)", "cond(cm)"])
    assert got["cond(nperm)"] == [("yes", 3)] and got["cond(cd)"] == [("yes", 3)] and got["cond(cm)"][0][0] == "yes"


def theory(e, mode, d, results, core=None):
    e.set_facts("given", [(mode, d, 1000)], arity=3)
    rows = [(task(t), s, m) for t, s, m in results]
    if core is not None:
        rows.append(("core", "size", core))
    e.set_facts("result", rows, arity=3)
    e.set_facts("mytask", [], arity=1)
    e.run()
    out = {p: {r[0] for r in e.tuples(p)} for p in ("holds", "fails", "clash")}
    out["verdict"] = {r[0].text if hasattr(r[0], "text") else r[0] for r in e.tuples("verdict")}
    e.set_facts("result", [], arity=3)
    return out


def test_theory(toolbox):
    k3 = theory(toolbox, "rel", 3, [("cond(siggers)", "no", 0)], core=3)
    assert k3["verdict"] == {"NP-complete"} and not k3["clash"] and "cd" in k3["fails"]
    c3 = theory(toolbox, "rel", 3, [("cond(maltsev)", "yes", 0), ("cond(nu(3))", "yes", 0), ("cond(qbw)", "yes", 0)], core=3)
    assert c3["verdict"] == {"in L"} and {"arith", "cd", "cm", "fewsub", "taylor"} <= c3["holds"]
    aff = theory(toolbox, "ops", 3, [("cond(maltsev)", "yes", 0), ("cond(qbw)", "no", 0)])
    assert aff["verdict"] == {"in P, Mod_p L-hard"} and "sdmeet" in aff["fails"]
    # (a lattice: a semilattice term and a majority term together - no contradiction)
    lat = theory(toolbox, "rel", 3, [("cond(semilattice)", "yes", 0), ("cond(nu(3))", "yes", 0)], core=3)
    assert {"semilattice", "cd", "majority"} <= lat["holds"] and not lat["clash"]


# ---------------------------------------------------------------- the page
def page_run(preset, steps=400, limit_pos=None):
    from test_views_misc import Page
    p = Page("algebra", "03_algebra/algebra.view")
    p.step()
    a = p.step(chose=[["presets", preset]])
    if limit_pos is not None:
        a = p.step(slid=[["tools", "time", limit_pos]])
    for _ in range(steps):
        a = p.step(ticked=[["jobs"]])
        e = p.ws.sessions[p.info["id"]]["engine"]
        if not any(k.startswith("view:next_task") and e.tuples(k) for k in e.arity) and \
                not any(k.startswith("view:running") and e.tuples(k) for k in e.arity):
            break
        time.sleep(0.02)
    return p, a


def texts(a, rel="text"):
    return {row[-1] for row in a.get(rel, [])}


def test_page_k3_is_np_complete():
    p, a = page_run("k3")
    assert "CSP(Γ): NP-complete" in texts(a)
    assert ("qsiggers",) in a["dim"] and not a.get("fill")


def test_page_median_finds_a_relational_base():
    p, a = page_run("med3")
    spans = {row[-1] for row in a["span"] if row[0] == "base"}
    assert any("Γ₂ is a relational base" in s for s in spans)
    assert ("majority",) in a["fill"] and ("cd",) in a["fill"]


def test_page_reports_timeouts():
    p, a = page_run("mul3", steps=300, limit_pos=0)      # (x·y + 1 mod 3: its closures are large; 100 ms a task)
    e = p.ws.sessions[p.info["id"]]["engine"]
    res = {r for k in e.arity if k.startswith("result") for r in e.tuples(k)}
    assert any(r[1] == "timeout" for r in res)
    assert ("constant", ) in a["fill"]                   # (its unary part has a constant: found in time)


def test_page_text_input_and_the_domain_from_it():
    """A relation and an operation written out ({001, 010, 100}, {00->0, 01->1, 10->1, 11->0}):
    the domain is the input's, and a partial table or another domain is refused, saying why."""
    from test_views_misc import Page
    p = Page("algebra", "03_algebra/algebra.view")
    e = p.ws.sessions[p.info["id"]]["engine"]

    def q(name):
        return {r for k in e.arity if k.split("/")[0] in (name, "view:" + name) for r in e.tuples(k)}
    p.step()
    assert q("given") == {("rel", 3, 1995)}                  # (K3: on {0, 1, 2})
    p.step(clicked=[["gamma", "clear"]])
    p.step(clicked=[["edit", "swap"]])
    p.step(typed=[["edit", "txt", {"s": "{001, 010, 100}"}]])
    assert {g[1] for g in q("given")} == {2} and q("xtup") == {(1, 1), (1, 2), (1, 4)}
    p.step(clicked=[["tools", {"t": "mode", "a": ["ops"]}]])
    p.step(typed=[["edit", "txt", {"s": "{00->0, 01->1}"}]])
    assert any("not total" in str(w[0]) for w in q("warn")) and not q("sop")
    p.step(typed=[["edit", "txt", {"s": "{00->0, 01->1, 10->1, 11->0}"}]])
    assert q("given") == {("ops", 2, 1995)} and {(c, v) for _, c, v in q("xval")} == {(0, 0), (1, 1), (2, 1), (3, 0)}
    p.step(typed=[["edit", "txt", {"s": "{0->1, 1->2, 2->0}"}]])
    assert any("CLEAR first" in str(w[0]) for w in q("warn"))
    for _ in range(200):
        p.step(ticked=[["jobs"]])
        time.sleep(0.02)
        if ("maltsev",) in q("holds"):
            break
    assert ("maltsev",) in q("holds")                        # (x ⊕ y: L₀ - minority, hence Maltsev)

