"""pdl web (pdl/web): programs as pages. The server evaluates a program, describes its
relations and infers views from their shapes (or takes them from `%! view` comments); it
answers the queries written in the file; it notices files that change on disk and tells the
pages (server-sent events). Every tour program must load and get views."""
import json
import shutil
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from pdl.web import views as V
from pdl.web.server import Workspace, handler
from example_dirs import mains, programs

ROOT = Path(__file__).resolve().parents[1]
TOUR = ROOT / "examples" / "tour"


@pytest.fixture(scope="module")
def ws():
    return Workspace(TOUR, "cpu")


def kinds(d):
    return [v["kind"] for v in d["views"]]


@pytest.mark.parametrize("name", mains(TOUR, (".lp",)))
def test_every_tour_program_loads_with_views(ws, name):
    d = ws.evaluation(name).data
    assert d["error"] is None, d["error"]
    assert d["views"] and d["views"][-1]["kind"] == "table"
    for v in d["views"]:   # (every view names relations that exist)
        assert all(any(r["name"] == n for r in d["relations"]) for n in v["rels"]), v
    json.dumps(d, allow_nan=False)   # (what the page gets: plain JSON)


def test_inferred_views(ws):
    d = ws.evaluation("03_recursion/03_recursion.lp").data
    g = next(v for v in d["views"] if v["kind"] == "graph" and "edge" in v["rels"])
    assert "path" in g["rels"] and "node" in g["params"]["nodes"]   # (one kind of node: joined by the rules)
    assert "graph" in kinds(ws.evaluation("01_facts/01_facts.lp").data)
    inferred = lambda f: [v for v in ws.evaluation(f).data["views"] if v["kind"] != "app"]   # (not the page: %! app)
    assert inferred("01_facts/01_facts.lp")[0]["params"]["labels"] == ["age"]                # (person, number): a label
    v = inferred("22_stages/22_stages.lp")[0]
    assert v["kind"] == "grid" and v["params"] == {"t": 0, "x": 1, "y": 2}
    assert "tree" in kinds(ws.evaluation("10_terms/10_terms.lp").data)
    assert "region" in kinds(ws.evaluation("14_octagons/14_octagons.lp").data)


def test_hints_name_views():
    rels = [{"name": "fib", "arity": 2, "types": ["int", "int"], "ranges": [[0, 9], [0, 34]], "count": 10,
             "distinct": [10, 9], "derived": True, "sample_nodes": [], "overlap": 0.3, "classes": [0, 1],
             "linked": [True, True]}]
    vs = V.infer(rels, "%! view histogram fib col=2\n")
    assert vs[0] == {"kind": "histogram", "rels": ["fib"], "params": {"col": 1}, "title": "histogram: fib", "hinted": True}
    assert [v["kind"] for v in vs] == ["histogram", "table"]
    assert V.infer(rels)[0]["kind"] == "chart"   # (unnamed: a function of an integer)
    assert [v["kind"] for v in V.infer(rels, "%! view hide fib\n")] == ["table"]   # (hidden: no view of its own)


def test_queries_answered_like_the_toplevel(ws):
    from pdl.web.server import queries_of   # (the lesson's page asks them itself: %! queries off)
    q = queries_of((TOUR / "01_facts" / "01_facts.lp").read_text())[0]
    r = ws.query("01_facts/01_facts.lp", None, q["goal"])
    assert r["lines"] == q["expected"] and r["names"] == ["X"] and r["rows"] == [["bob"], ["liz"]]
    r = ws.query("01_facts/01_facts.lp", None, "parent(X, Y), age(Y, A), A < 20")
    assert sorted(map(tuple, r["rows"])) == [("bob", "ann", 19), ("bob", "pat", 17), ("pat", "jim", 1)]


def test_edited_source_and_errors(ws):
    d = ws.evaluation("03_recursion/03_recursion.lp", "e(a, b). e(b, c).\nr(X, Y) :- e(X, Y).\nr(X, Z) :- r(X, Y), e(Y, Z).\n").data
    assert d["error"] is None and {r["name"]: r["count"] for r in d["relations"]} == {"e": 2, "r": 3}
    assert not any(p.name.startswith(".") for p in TOUR.rglob("*.lp") if "web" in p.name)
    d = ws.evaluation("03_recursion/03_recursion.lp", "p(X) :- q(X\n").data
    assert d["error"] and d["views"] == []


def test_server_pages_follow_the_files(tmp_path):
    for f in ("01_facts.lp", "06_semirings.lp"):
        shutil.copy(TOUR / f[:-3] / f, tmp_path / f)   # (loose, in a folder of its own: still served)
    ws = Workspace(tmp_path, "cpu")
    threading.Thread(target=ws.watch, kwargs={"period": 0.05}, daemon=True).start()
    from http.server import ThreadingHTTPServer
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler(ws))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        get = lambda p: json.loads(urllib.request.urlopen(base + p, timeout=20).read())   # noqa: E731
        assert [p["name"] for p in get("/api/programs")["programs"]] == ["01_facts.lp", "06_semirings.lp"]
        assert b"<title>pdl web</title>" in urllib.request.urlopen(base + "/", timeout=5).read()
        assert b"function graphView" in urllib.request.urlopen(base + "/static/app.js", timeout=5).read()
        d = get("/api/program?name=01_facts.lp")
        assert {r["name"] for r in d["relations"]} == {"age", "parent"}
        post = lambda p, b: json.loads(urllib.request.urlopen(urllib.request.Request(   # noqa: E731
            base + p, json.dumps(b).encode(), {"Content-Type": "application/json"}), timeout=20).read())
        r = post("/api/query", {"name": "01_facts.lp", "goal": "parent(tom, X)"})
        assert r["lines"] == ["X = bob ;", "X = liz."]
        # a change on disk: an event for the pages, and the next evaluation sees the new text
        v0 = ws.version
        events = urllib.request.urlopen(base + f"/api/events?since={v0}", timeout=20)
        time.sleep(0.1)
        (tmp_path / "01_facts.lp").write_text((tmp_path / "01_facts.lp").read_text() + "\nparent(jim, kim).\n")
        line = b""
        while not line.startswith(b"data:"):
            line = events.readline()
        assert json.loads(line[5:])["names"] == ["01_facts.lp"]
        d = get("/api/program?name=01_facts.lp")
        assert next(r for r in d["relations"] if r["name"] == "parent")["count"] == 6
        # saving from the page writes the file (and only programs in the directory)
        post("/api/save", {"name": "06_semirings.lp", "source": "a(1).\n"})
        assert (tmp_path / "06_semirings.lp").read_text() == "a(1).\n"
        with pytest.raises(urllib.error.HTTPError):
            post("/api/save", {"name": "../x.lp", "source": "a(1).\n"})
    finally:
        httpd.shutdown()


GPU = ROOT / "examples" / "gpu"
SIM = ROOT / "examples" / "simulation"


@pytest.fixture(scope="module")
def ws2():
    return Workspace([TOUR, GPU, SIM], "cpu")


def test_several_directories(ws2):
    names = [p["name"] for p in ws2.listing()]
    assert "tour/01_facts/01_facts.lp" in names and "simulation/life/life.lp" in names
    assert {p["group"] for p in ws2.listing()} == {"tour", "gpu", "simulation"}
    assert ws2.evaluation("tour/01_facts/01_facts.lp").data["name"] == "tour/01_facts/01_facts.lp"
    with pytest.raises(ValueError):
        ws2.path("01_facts.lp")


@pytest.mark.parametrize("name", [f for f in programs(GPU, (".lp",))
                                  if not f.endswith("_weights.lp")      # (data, included)
                                  and not f.endswith("/smollm.lp")])     # (its model is downloaded, given by smollm.py)
def test_gpu_examples_as_pages(ws2, name):
    """The large examples: a `%! device mps` comment picks the GPU (where there is one; llm.lp's
    `%! device cpu` the CPU), large
    relations are described from their tensors (only some rows sent), the named views first."""
    d = ws2.evaluation("gpu/" + name).data
    assert d["error"] is None, d["error"]
    import torch
    hint = "cpu" if "%! device cpu" in (GPU / name).read_text() else "mps"
    assert d["device"] == (hint if torch.backends.mps.is_available() else "cpu")
    assert len(json.dumps(d, allow_nan=False)) < 12_000_000
    assert d["views"][0].get("hinted") and d["views"][-1]["kind"] == "table"
    for r in d["relations"]:
        assert len(r["rows"]) * max(1, r["arity"]) <= 400_000


def test_large_relations_and_slices(ws2):
    d = ws2.evaluation("simulation/life/life.lp").data
    alive = next(r for r in d["relations"] if r["name"] == "alive")
    assert alive["big"] and alive["count"] > len(alive["rows"]) and alive["values"][0][:3] == [0, 1, 2]
    assert alive["ranges"][1] == [1, 256] and alive["types"] == ["int", "int", "int"]
    pop = {t: n for t, n in next(r for r in d["relations"] if r["name"] == "population")["rows"]}
    s = ws2.slice("simulation/life/life.lp", None, None, "alive", 0, 10)
    assert s["count"] == pop[10] and len(s["rows"]) == pop[10] and all(r[0] == 10 for r in s["rows"])
    d = ws2.evaluation("gpu/pocket_cube/pocket_cube.lp").data   # (positions by depth: counted over all rows)
    code = next(r for r in d["relations"] if r["name"] == "code")
    assert sum(k for _, k in code["counts"][1]) == code["count"] == 3674160


def test_session_answers_propositions_and_strings(tmp_path):
    # a page reads a propositional atom as [[]] (true) or [] (false), and a string as its text
    (tmp_path / "p.lp").write_text(':- dynamic on/0.\nlit :- on.\ndark :- \\+ on.\nname(a, "giant rat").\n')
    w = Workspace(tmp_path, "cpu")
    sid = w.open_session("p.lp")["id"]
    a = w.run_session(sid, {}, ["lit", "dark", "name"])["answers"]
    assert a == {"lit": [], "dark": [[]], "name": [["a", "giant rat"]]}
    a = w.run_session(sid, {}, ["lit", "dark"], columns=True)["answers"]
    assert a == {"lit": {"n": 0, "columns": []}, "dark": {"n": 1, "columns": []}}


def test_queries_off_leaves_the_list_empty(ws):
    """%! queries off: a program whose page asks its queries itself lists none beside the source
    (the tour's first lesson); without it, the file's queries are listed."""
    from pdl.web.server import QUERIES_OFF
    assert ws.evaluation("01_facts/01_facts.lp").data["queries"] == []
    assert ws.evaluation("03_recursion/03_recursion.lp").data["queries"]
    assert not QUERIES_OFF.search("% ?- p(X).\n%! queries offline\n")
