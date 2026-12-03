"""The pages of examples/gpu's other programs (NAME.view: a page as rules, pdl/view.py): each
opened, its first step and what a user does, the scene's key content checked. Driven as the
page drives them (pdl/web/static/view.js): events for one step, the state settled, the scene
read (rasters as columns). The programs beside run on their own `%! device` (MPS here, where
it is available)."""
from pathlib import Path

import pytest

from pdl.web.server import Evaluation, Workspace

ROOT = Path(__file__).resolve().parents[1]
GPU = ROOT / "examples" / "gpu"
WANT = ["title/1", "subtitle/1", "status/1", "span/5", "node/4", "cells/5", "box/6", "arc/7", "line/6",
        "polyline/5", "text/5", "timer/2", "range/7"]


def player(name, **kw):
    ws = Workspace([GPU], "cpu")
    info = ws.open_view(name, **kw)
    seed = [0]

    def play(ev=None):
        seed[0] += 1
        return ws.run_session(info["id"], dict(ev or {}, seed=[[1000 + seed[0]]]), WANT, once=info["events"],
                              settle=info["state"], columns=["cells/5"])["answers"]
    return play, ws, info


status = lambda a: a["status"][0][0]
of = lambda rows, k, t: [r for r in rows if isinstance(r[k], dict) and r[k]["t"] == t]   # (rows whose id is t(...))
spans = lambda a, p: {(r[1], r[2]): r[4] for r in a["span"] if r[0] == p}
num = lambda v: v["f"] if isinstance(v, dict) else v   # (a float: {"f": x})
n = lambda a, k: a[k]["n"] if isinstance(a[k], dict) else len(a[k])


def page(a):   # (every page: a title, a subtitle, a status)
    assert a["title"] and a["subtitle"] and a["status"]


def test_alignment_traces_the_best_local_alignment():
    play, _, _ = player("alignment.view")
    a = play()
    page(a)
    assert status(a).startswith("pair 0 · score 174")
    s = spans(a, "pair")
    assert s[(1, 1)] == 174 and s[(4, 2)] == 91 and s[(4, 4)] == 8       # (91 matches, 8 mismatches: 2 x 91 - 8)
    assert n(a, "cells") > 101 * 121 and len(of(a["polyline"], 1, "trace")) == 100       # (the line,
    assert len(of(a["line"], 1, "trace")) == 99                                         # and its dark border, a line a step)
    a = play({"chose": [["pairs", 1]]})                                 # (a random read)
    assert status(a).startswith("pair 1 · score 49") and spans(a, "pair")[(2, 1)].startswith("not mapped")
    a = play({"down": [["scores", 120.3, 50]]})                         # (a click on the scores: that pair)
    assert status(a).startswith("pair 120 ·")


def test_chomp_plays_against_the_tablebase():
    play, _, _ = player("chomp.view")
    a = play()
    page(a)
    t = spans(a, "table")
    assert t[(1, 2)] == 184755 and t[(5, 2)] == "column 1, row 1" and spans(a, "game")[(1, 1)] == "Your move"
    assert len(of(a["node"], 1, "sq")) == 100 and n(a, "box") >= 30     # (the 100 squares, PLATO characters; the chart's bars)
    a = play({"down": [["board", 4.5, 6.5]]})                           # (a square: the program's turn)
    assert spans(a, "game")[(1, 1)] == "The program…" and a["timer"] == [["reply", 650]]
    a = play({"ticked": [["reply"]]})                                   # (its answer leaves you lost)
    assert spans(a, "game")[(1, 1)] == "Your move" and "loses" in spans(a, "game")[(2, 1)]
    a = play({"chose": [["boards", "b5x3"]]})
    a = play({"down": [["board", 0.5, 0.5]]})                           # (the poison)
    assert spans(a, "game")[(1, 1)] == "The program wins"


def test_graph500_draws_rings_by_bfs_level():
    play, _, _ = player("graph500.view")
    a = play()
    page(a)
    assert "scale 10 · 886 vertices" in status(a)
    assert len(of(a["arc"], 1, "dots")) == 886     # (every vertex, on its ring)
    assert spans(a, "kernels")[(3, 2)].startswith("1, the giant one 886")
    a = play({"down": [["graph", 0.0, 1.0]]})                           # (a vertex near the top of ring 1)
    v = spans(a, "vertex")
    assert v[(3, 2)] == 1 and v[(2, 2)] > 0
    a = play({"clicked": [["scales", 6]]})
    assert "scale 6 · 60 vertices" in status(a)


def test_kmeans_steps_through_the_iterations():
    play, _, _ = player("kmeans.view")
    a = play()
    page(a)
    assert status(a).startswith("iteration 0 of 4") and n(a, "cells") > 10000
    assert len(of(a["node"], 1, "c")) == 8         # (the 8 centres)
    a = play({"slid": [["controls", "iteration", 4]]})
    assert "converged" in status(a)
    assert {(num(r[2]), num(r[3])) for r in of(a["node"], 1, "c")} >= {(60.5, 60.5), (125.5, 120.5)}
    a = play({"pressed": [["arrowleft"]]})
    assert status(a).startswith("iteration 3 of 4")



def test_philosophers_in_a_browser_seat_at_most_13(monkeypatch):
    """In the visitor's browser (the static site: Pyodide, sys.platform "emscripten") a view sees
    in_browser: the philosophers then seat at most 13 - 15 seats' deadlock check joins 46 million
    rows, more than a browser's Python holds - and offer 13 in place of 15."""
    monkeypatch.setattr("sys.platform", "emscripten")
    play, ws, info = player("philosophers.view")
    a = play()
    assert status(a).startswith("13 philosophers · naive") and spans(a, "space")[(1, 3)] == "1 deadlocked"
    buttons = ws.sessions[info["id"]]["engine"].tuples("view:button")
    assert sorted(r[2] for r in buttons if r[0] == "sizes") == [3, 5, 7, 10, 13]

def test_philosophers_deadlock_naive_never_ordered():
    play, _, _ = player("philosophers.view")
    a = play()
    page(a)
    assert status(a).startswith("15 philosophers · naive") and spans(a, "space")[(1, 3)] == "1 deadlocked"
    a = play({"clicked": [["node", {"t": "ph", "a": [3]}]]})
    assert spans(a, "walk")[(2, 1)] == "philosopher 3 takes its first fork"
    play({"clicked": [["sizes", 5]]})
    play({"chose": [["policies", "greedy"]]})
    play({"clicked": [["controls", "run"]]})
    for _ in range(5):                                                  # (greedy: everyone grabs a fork)
        a = play({"ticked": [["walk"]]})
    assert spans(a, "walk")[(1, 1)] == "Deadlock"
    play({"chose": [["protocols", "ordered"]]})
    play({"clicked": [["controls", "run"]]})
    for _ in range(25):
        a = play({"ticked": [["walk"]]})
    assert spans(a, "walk")[(1, 1)] == "step 25"                        # (ordered: never stuck)


def test_neural_descent_shows_any_step_of_the_run():
    play, _, info = player("neural_3_descent.view")
    assert info["device"] == "cpu"
    a = play()
    page(a)
    assert "step 0 ·" in status(a) and "80 of 160" in status(a)
    last = next(r for r in a["range"] if r[3] == "step")[5]
    assert 500 < last < 3000 and len([r for r in a["polyline"] if r[1] == "loss_curve"]) == last + 1
    a = play({"slid": [["controls", "step", last]]})
    assert "160 of 160" in status(a) and any(r[1] == {"t": "level", "a": [5]} for r in a["line"])


def test_neural_step_steps_and_draws_the_gradients():
    play, _, info = player("neural_2_step.view")
    a = play()
    page(a)
    assert status(a).startswith("step 0 · loss 0.7039") and n(a, "cells") == 3 * (24 + 144 + 12 + 25)
    a = play({"point": [["before", 7.5, 3.5]]})
    assert spans(a, "weight")[(1, 1)] == "layer 2: from unit 2 to unit 3" and spans(a, "weight")[(2, 2)] == "0.2512"
    a = play({"pressed": [["arrowright"]]})
    assert status(a).startswith("step 1 · loss 0.6979") and spans(a, "weight")[(2, 2)] == "0.245297"
    a = play({"pressed": [["r"]]})
    assert status(a).startswith("step 0 · loss 0.7039")


def test_neural_verify_draws_the_certified_squares():
    play, _, _ = player("neural_4_verify.view")
    a = play()
    page(a)
    s = spans(a, "plane_stats")
    assert s[(1, 2)] == "3374 of 4096 squares (82%)" and s[(3, 2)] == "1 at depth 2"
    assert spans(a, "points")[(2, 2)] == "140 of 160"
    assert len(of(a["box"], 1, "sq")) > 500   # (box/6: not the program's box/5)
    a = play({"point": [["plane", 40.5, 20.5]]})
    assert spans(a, "square")[(2, 2)].startswith("[")
    a = play({"slid": [["controls", "depth", 5]]})
    assert spans(a, "plane_stats")[(1, 2)].startswith("670 of 1024")


def test_every_program_names_its_page():
    for f in ["alignment", "chomp", "graph500", "kmeans", "philosophers"]:
        assert f"%! app {f}.view" in (GPU / f / f"{f}.lp").read_text()
    # the neural network's tour, four parts in one example: each part names its page, and the
    # main program (the one pdl web lists) names all four, a play tab each, in order
    parts = ["neural", "neural_2_step", "neural_3_descent", "neural_4_verify"]
    for f in parts:
        assert f"%! app {f}.view" in (GPU / "neural" / f"{f}.lp").read_text()
    p = GPU / "neural" / "neural.lp"
    d = Evaluation(p, p.read_text(), "cpu").run()
    assert [v["params"]["src"] for v in d["views"] if v["kind"] == "app"] == [f"{f}.view" for f in parts]
    assert d["views"][0]["params"]["src"] == "neural.view"
    ws = Workspace([GPU], "cpu")   # (pdl web lists the main program only; the parts are its file tabs)
    listed = [f.relative_to(GPU).as_posix() for f in ws.files()]
    assert "neural/neural.lp" in listed and not [n for n in listed if "/neural_" in n]
    tabs = {f["name"] for f in ws.example_files("neural/neural.lp")}
    assert {f"neural/{f}.{x}" for f in parts[1:] for x in ("lp", "view")} | {"neural/neural.view"} <= tabs
    p = GPU / "pocket_cube" / "pocket_cube.pl"   # (SWI-Prolog: its page is the cube's, over pocket_cube.lp)
    d = Evaluation(p, p.read_text(), "cpu").run()
    assert {"kind": "app", "rels": [], "params": {"src": "cube.view"}, "title": "play: cube.view", "hinted": True} in d["views"]
