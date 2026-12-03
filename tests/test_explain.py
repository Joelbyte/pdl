"""Explanations (pdl/explain.py): proofs of tuples and answers - well-founded, with the rules'
lines - why-not funnels, the rules' work, the program's graph; the playground (examples/
playground) and its debugging exercise; the toplevel's why/1; pdl web's API for them."""
import io
import os
import sys
from pathlib import Path

import pytest

from pdl import repl
from pdl.explain import QUERY, Explainer, tree_text

ROOT = Path(__file__).resolve().parents[1]
PLAY = ROOT / "examples" / "playground"

PROGRAM = """edge(a, b). edge(b, c). edge(c, d). edge(d, b). edge(a, e).
path(X, Y) :- edge(X, Y).
path(X, Z) :- path(X, Y), edge(Y, Z).
blocked(c).
safe(X, Y) :- path(X, Y), \\+ blocked(Y).
deg(X, N) :- edge(X, _), aggregate_all(count, edge(X, _), N).
w(a, b, 2). w(b, c, 3). w(a, c, 7). w(c, d, 1).
:- table dist(_, min).
dist(a, 0).
dist(Y, D) :- dist(X, D0), w(X, Y, W), D is D0 + W.
twice(X) :- path(X, a).
"""


def explainer(tmp_path, text=PROGRAM, name="t.lp"):
    (tmp_path / name).write_text(text)
    s = repl.Session(out=io.StringIO(), device="cpu")
    repl.consult(s, str(tmp_path / name))
    return Explainer(s)


def atoms(node):
    yield node["atom"]
    for c in node.get("children", []):
        yield from atoms(c)


def well_founded(node, path=()):
    """No tuple is used to prove itself: no atom repeats on a way down."""
    assert node["atom"] not in path, (node["atom"], path)
    for c in node.get("children", []):
        well_founded(c, path + ((node["atom"],) if node["kind"] in ("rule", "aggregate") else ()))


def test_a_recursive_proof_is_well_founded(tmp_path):
    ex = explainer(tmp_path)
    p = ex.why("path", ("a", "d"))
    well_founded(p)
    assert tree_text(p) == [
        "path(a, d)   [line 3]",
        "   path(a, c)   [line 3]",
        "      path(a, b)   [line 2]",
        "         edge(a, b)  (fact)   [line 1]",
        "      edge(b, c)  (fact)   [line 1]",
        "   edge(c, d)  (fact)   [line 1]"]
    # the cycle b -> c -> d -> b: path(b, b) is proved without itself
    well_founded(ex.why("path", ("b", "b")))
    assert ex.why("path", ("d", "a"))["kind"] == "absent"


def test_negation_aggregates_and_body_aggregates(tmp_path):
    ex = explainer(tmp_path)
    s = ex.why("safe", ("a", "d"))
    assert s["line"] == 5 and s["children"][-1] == {"atom": "\\+ blocked(d)", "kind": "not", "children": [],
                                                     "pattern": {"pred": "blocked", "values": ["d"], "text": "blocked(d)"}}
    d = ex.why("deg", ("a", 2))
    assert [c["atom"] for c in d["children"]] == ["edge(a, b)", "count of edge(a, _): 2"]
    m = ex.why("dist", ("d", 6))   # (a min: the winning contribution, down to the table's fact)
    well_founded(m)
    assert m["kind"] == "aggregate" and "dist(a, 0)" in atoms(m) and "6 is (5 + 1)" in atoms(m)
    assert [n for n in atoms(m) if n.startswith("dist(")] == ["dist(d, 6)", "dist(c, 5)", "dist(b, 2)", "dist(a, 0)"]


def test_why_not_is_a_funnel(tmp_path):
    ex = explainer(tmp_path)
    r = ex.why_not("safe", ("a", "c"))
    assert not r["holds"]
    (rule,) = r["rules"]
    assert rule["line"] == 5 and rule["fails"] == 1 and rule["holds_pattern"]["text"] == "blocked(c)"
    assert [(s["literal"], s["count"]) for s in rule["steps"]] == [("path(X, Y)", 1), ("\\+ blocked(Y)", 0)]
    assert rule["steps"][1]["dropped"][0]["why"] == "blocked(c)"
    p = ex.why_not("path", ("d", "a"))
    assert [x["fails"] for x in p["rules"]] == [0, 1]   # (no edge(d, a); no edge(Y, a) after path(d, Y))
    assert p["rules"][1]["pattern"]["text"] == "edge(b, a)"
    assert ex.why_not("nothing", (1,))["note"] == "no rule or fact defines nothing"


def test_queries_their_proofs_and_rules_used(tmp_path):
    ex = explainer(tmp_path)
    q = ex.query("path(a, X), \\+ blocked(X)")
    assert q["count"] == 3 and [a["row"] for a in q["answers"]] == [["b"], ["d"], ["e"]]
    assert q["used"] == {"1": 5, "2": 3, "3": 2}
    assert q["answers"][1]["proof"]["atom"] == "path(a, d), \\+ blocked(d)"
    none = ex.query("twice(X)")
    assert none["count"] == 0 and none["why_not"]["atom"] == "twice(X)"
    assert none["why_not"]["rules"][0]["pattern"]["text"] == "twice(_)"


def test_profile_and_graph(tmp_path):
    ex = explainer(tmp_path, PROGRAM + "never(X) :- edge(X, X).\n")
    prof = {r["line"]: r for r in ex.profile()["rules"]}
    assert (prof[2]["tuples"], prof[3]["tuples"]) == (5, 12) and prof[2]["only"] == 1   # path(a, e): line 2 only
    assert 9 not in prof   # (dist(a, 0): a fact, though the table mode makes it a rule)
    assert prof[12]["tuples"] == 0
    g = ex.graph()
    preds = {p["name"]: p for p in g["preds"]}
    assert preds["path"]["recursive"] and preds["dist"]["recursive"] and not preds["safe"]["recursive"]
    assert preds["path"]["lines"] == [2, 3] and preds["never"]["count"] == 0
    edges = {(e["from"], e["to"]): e for e in g["edges"]}
    assert edges[("blocked", "safe")]["neg"] and edges[("edge", "deg")]["agg"] and edges[("path", "path")]["recursive"]


def test_rules_know_their_lines():
    from pdl.parser import parse
    p = parse("e(a, b).\n\np(X) :- e(X, _) ; e(_, X).\nq(X) :- p(X),\n  aggregate_all(count, e(X, _), 1).\n")
    # (a disjunction: a rule per branch, on its line; an aggregate's auxiliary rule: its clause's)
    assert [(r.head.pred, r.line) for r in p.rules] == [("e", 1), ("p", 3), ("p", 3), ("q", 4), ("aux__coll0", 4)]
    big = "% " + "x" * 70000 + "\n" + "".join(f"n({i}, {i}.5).\n" for i in range(5))   # (the fast path)
    assert [r.line for r in parse(big).rules] == [2, 3, 4, 5, 6]


# ---------------------------------------------------------------------------- the playground
def queries_and_answers(path, text=None):
    sys.path.insert(0, str(ROOT / "tests"))
    from test_tour import answers_of, queries
    qs = queries(path)
    if text is not None:
        path = path.with_name(".fixed." + path.name)
        path.write_text(text)
    try:
        return qs, answers_of(path, [g for _, g, _ in qs], "cpu")
    finally:
        if text is not None:
            path.unlink()


def test_the_start_program_answers_as_written():
    qs, got = queries_and_answers(PLAY / "01_start" / "01_start.lp")
    assert qs and [want for _, _, want in qs] == got


def test_debug_me_fixed_gives_the_written_answers():
    path = PLAY / "02_debug_me" / "02_debug_me.lp"
    text = path.read_text()
    qs, buggy = queries_and_answers(path)
    assert all(want != got for (_, _, want), got in zip(qs, buggy))   # (every query shows the bugs)
    fixed = text.replace("requires(C, P), \\+ passed(S, C).", "requires(C, P), \\+ passed(S, P).") \
        .replace("needs(C, P) :- needs(C, Q), requires(P, Q).", "needs(C, P) :- needs(C, Q), requires(Q, P).")
    assert fixed != text
    qs, got = queries_and_answers(path, fixed)
    assert [want for _, _, want in qs] == got


def test_the_tools_find_the_bugs():
    # what the exercise asks: follow the funnel of can_take(ada, _) to missing(ada, compilers),
    # whose proof shows the negation of the wrong atom; and the proof of the wrong answer
    s = repl.Session(out=io.StringIO(), device="cpu")
    repl.consult(s, str(PLAY / "02_debug_me" / "02_debug_me.lp"))
    assert "Singleton variables: [P]" in s.out.getvalue()   # (the first bug's fingerprint)
    ex = Explainer(s)
    (rule,) = ex.why_not("can_take", ("ada", None))["rules"]
    step = next(st for st in rule["steps"] if st["literal"] == "\\+ missing(S, C)")
    assert [d["why"] for d in step["dropped"]] == ["missing(ada, compilers)", "missing(ada, thesis)"]
    p = ex.why("missing", ("ada", "compilers"))
    assert p["bind"] == {"C": "compilers", "P": "datalog", "S": "ada"}
    assert p["children"][-1]["atom"] == "\\+ passed(ada, compilers)"   # (not datalog: the bug)
    q = ex.query("needs(thesis, C)")
    bad = next(a for a in q["answers"] if a["row"] == ["thesis"])
    assert tree_text(bad["proof"])[1].strip() == "needs(thesis, thesis)   [line 34]"
    assert ex.profile()["rules"][2]["tuples"] == 0   # (can_take never fires)


def test_toplevel_why(tmp_path):
    (tmp_path / "t.lp").write_text(PROGRAM)
    out = io.StringIO()
    cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        repl.main([str(tmp_path / "t.lp")], device="cpu", out=out,
                  inp=io.StringIO("why(path(a, c)).\nwhy_not(safe(a, c)).\nwhy(twice(X)).\n"))
    finally:
        os.chdir(cwd)
    text = out.getvalue()
    assert "path(a, b)   [line 2]" in text and "% rules used: lines 1, 2, 3" in text
    assert "fails at \\+ blocked(c): blocked(c) holds, so its negation fails" in text
    assert "% no answers" in text and "no twice tuple matches" in text


def test_web_api(tmp_path):
    from pdl.web.server import Workspace, api
    play = tmp_path / "playground"
    play.mkdir()
    (play / "t.lp").write_text(PROGRAM)
    other = tmp_path / "other"
    other.mkdir()
    (other / "o.lp").write_text("p(1).\n")
    ws = Workspace([play, other], "cpu")
    d = api(ws, "GET", "/api/program", {"name": "playground/t.lp"}, {})[1]
    assert {p["name"] for p in d["program"]["preds"]} >= {"path", "edge", "dist"} and d["warnings"] == []
    code, r = api(ws, "POST", "/api/why", {}, {"name": "playground/t.lp", "pred": "path", "row": ["a", "d"]})
    assert code == 200 and r["line"] == 3
    r = api(ws, "POST", "/api/why", {}, {"name": "playground/t.lp", "atom": "dist(d, 6)"})[1]
    assert r["kind"] == "aggregate"
    r = api(ws, "POST", "/api/whynot", {}, {"name": "playground/t.lp", "atom": "safe(a, _)"})[1]
    assert r["rules"][0]["steps"][1]["dropped"][0]["why"] == "blocked(c)"
    r = api(ws, "POST", "/api/explain", {}, {"name": "playground/t.lp", "goal": "safe(a, X)."})[1]
    assert r["count"] == 3 and r["names"] == ["X"]
    edited = PROGRAM.replace("blocked(c).", "blocked(c). blocked(d).")   # (the page's edited source)
    r = api(ws, "POST", "/api/explain", {}, {"name": "playground/t.lp", "source": edited, "goal": "safe(a, X)"})[1]
    assert r["count"] == 2
    r = api(ws, "POST", "/api/profile", {}, {"name": "playground/t.lp"})[1]
    assert {x["line"] for x in r["rules"]} == {2, 3, 5, 6, 10, 11}
    code, r = api(ws, "POST", "/api/new", {}, {"group": "playground"})
    assert code == 200 and r["name"] == "playground/untitled-1/untitled-1.lp" and (play / "untitled-1" / "untitled-1.lp").exists()   # (an example of its own)
    assert api(ws, "POST", "/api/new", {}, {"group": "playground"})[1]["name"] == "playground/untitled-2/untitled-2.lp"
    assert api(ws, "POST", "/api/new", {}, {"group": "other"})[0] == 400   # (the playground only)
    d = api(ws, "GET", "/api/program", {"name": "playground/untitled-1/untitled-1.lp"}, {})[1]
    assert d["error"] is None and d["queries"]
    warn = api(ws, "POST", "/api/run", {}, {"name": "playground/t.lp", "source": "p(X) :- q(X, Y).\nq(1, 2).\n"})[1]
    assert warn["warnings"] == [{"line": 1, "message": "Singleton variables: [Y]"}]
