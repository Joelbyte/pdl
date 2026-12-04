"""Ember Rush (examples/games/rush): the real-time stress test, played through the server as a
page plays it - its rules hold tick after tick, the run loop in Rust and here give the same game,
and the heat program beside (on the GPU where there is one, in a thread of its own) gives heat.
Also the kernels' integer offset, which is per thread: a program beside running apart compiles its
GPU kernels with its own offset, whatever the view's engine runs meanwhile."""
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HEADINGS = ["arrowright", "arrowup", "arrowleft", "arrowdown"]


def play(monkeypatch, ticks, rustloop=True):
    """Ember Rush for `ticks` ticks (a heading every 20): the view's engine and the session. Each
    step waits for the heat program's step it started (its thread), and the heat steps run with
    no time limit - the game the same from run to run, however long a step takes here."""
    import pdl.web.server as server
    from pdl.web.server import Workspace, api
    monkeypatch.setenv("PDL_LLM", "off")
    monkeypatch.setenv("PDL_RUSTLOOP", "1" if rustloop else "0")
    orig = server._run_sub

    def unlimited(sub):
        lim = sub.pop("limit", None)
        try:
            return orig(sub)
        finally:
            sub["limit"] = lim
    monkeypatch.setattr(server, "_run_sub", unlimited)
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    c, info = api(ws, "POST", "/api/view/open", {}, {"name": "games/rush/rush.view"})
    assert c == 200, info
    sess = ws.sessions[info["id"]]
    clock = [0]

    def step(facts):
        clock[0] += 16
        body = {"id": info["id"], "facts": dict(facts, now=[[clock[0]]], seed=[[7]]), "want": ["status/1"],
                "once": info["events"], "settle": info["state"], "later": True}
        c, r = api(ws, "POST", "/api/session/run", {}, body)
        assert c == 200, r
        th = (sess["view"]["subs"].get("heat") or {}).get("thread")
        if th is not None:
            th.join()
        return r
    step({})
    states = []
    for k in range(ticks):
        facts = {"ticked": [["tick"]]}
        if k % 20 == 0:
            facts["pressed"] = [[HEADINGS[k // 20 % 4]]]
        step(facts)
        states.append(snapshot(sess))
    return sess, states


def rel(sess, p):
    e, names = sess["engine"], sess.get("names", {})
    q = names.get(p, p.split("/")[0])
    return sorted(e.tuples(q)) if q in e.arity else []


def snapshot(sess):
    return {p: rel(sess, p) for p in ("hero/2", "mon/4", "bolt/4", "kills/1", "hits/1", "tick/1", "hot/2")}


def test_rush_plays(monkeypatch):
    """Tick after tick: one monster a cell, on open ground, none on the hero; the horde no larger
    than asked; the flow field reaches (nearly) the whole cave; and the heat program gives heat."""
    sess, states = play(monkeypatch, 90)
    open_ = set(rel(sess, "open/2"))
    walls = set(rel(sess, "wall/2"))
    assert open_ and walls and not open_ & walls
    horde = rel(sess, "horde/1")[0][0]
    for s in states:
        cells = [(x, y) for _, x, y, _ in s["mon/4"]]
        assert len(cells) == len(set(cells)), "two monsters in a cell"
        assert set(cells) <= open_
        assert len({i for i, *_ in s["mon/4"]}) == len(s["mon/4"])
        assert len(s["mon/4"]) <= horde
        (hx, hy), = s["hero/2"]
        assert (hx, hy) in open_ and (hx, hy) not in cells
        assert all(h > 0 for *_, h in s["mon/4"])
    assert states[-1]["tick/1"] == [(90,)]
    assert len(states[-1]["mon/4"]) > 50   # (the horde came in from its gates)
    assert len(rel(sess, "dist/3")) >= 0.95 * len(open_)
    coarse = rel(sess, "heat:coarse/3")
    assert coarse and max(t for *_, t in coarse) > 1.0   # (the hero's torch, the bolts' embers)
    heat = sess["view"]["subs"]["heat"]["engine"]
    assert len(heat.tuples("cx")) == heat.tuples("size").pop()[0] * heat.tuples("scale").pop()[0]
    assert states[-1]["kills/1"][0][0] > 0   # (bolts and heat burn monsters)


def test_rush_rust_loop_the_same(monkeypatch):
    """The run loop in Rust and here: the same game, tick for tick."""
    pytest.importorskip("pdl_core")
    _, rust = play(monkeypatch, 60, rustloop=True)
    _, here = play(monkeypatch, 60, rustloop=False)
    assert rust == here


def test_kernel_offset_is_per_thread():
    """The integer offset GPU kernels are compiled with belongs to the thread that compiles them,
    and a run leaves the offset of whatever ran before it in its thread: an engine with another
    offset, running in another thread - the view's, beside a program running apart - never
    changes the offset a kernel is compiled with here."""
    from pdl import Engine, fused
    before = fused.set_offset(0)
    try:
        seen = []

        def other():
            fused.set_offset(1 << 20)
            seen.append(fused.offset())
        t = threading.Thread(target=other)
        t.start()
        t.join()
        assert seen == [1 << 20] and fused.offset() == 0
        e = Engine("p(1).\nq(X) :- p(Y), X is Y - 5.", device="cpu", negatives=1024)
        e.run()
        assert e.symbols.off >= 1024 and fused.offset() == 0
        assert sorted(e.tuples("q")) == [(-4,)]
    finally:
        fused.set_offset(before)


def heat_steps(monkeypatch, dense_on, steps=12, device="cpu"):
    """rush.lp's heat, stepped as the page steps it: (each step's heat, each step's coarse heat)
    as {cell: value}, and the engine."""
    from pdl import Engine
    monkeypatch.setenv("PDL_DENSE_SUMS", "1" if dense_on else "0")
    e = Engine((ROOT / "examples" / "games" / "rush" / "rush.lp").read_text(), device=device)
    W, H = 40, 24
    walls = [(x, y) for x in range(W) for y in range(H)
             if x in (0, W - 1) or y in (0, H - 1) or (x * 7 + y * 13) % 17 == 0]
    e.set_facts("size", [(W, H)])
    e.set_facts("scale", [(2,)])
    e.set_facts("wall", walls)
    e.set_facts("heat", [], arity=3)
    heats, coarses = [], []
    for k in range(steps):
        e.set_facts("src", [(2 * (5 + k % 7) + 1, 13, 6.0), (61, 31, 30.0)] if k % 3 else [(41, 25, 1.5)])   # (heat cells)
        e.run()
        coarses.append({(x, y): v for x, y, v in e.tuples("coarse")})
        e.carry({"heat": "heat1"})
        e.run()   # (the carried heat, as the next step reads it)
        heats.append({(x, y): v for x, y, v in e.tuples("heat")})
    return heats, coarses, e


def close(a, b):
    return a.keys() == b.keys() and all(abs(a[k] - b[k]) <= 1e-4 * max(1.0, abs(b[k])) for k in a)


def test_heat_on_tables_as_on_rows(monkeypatch):
    """The heat as a simulation keeps it - its state a table from step to step (no rows made, the
    box the floor's, not growing by a cell a step), the sparse vents and sources added into it,
    the coarse heat picked from it - gives what the rows give, step by step."""
    rows_h, rows_c, _ = heat_steps(monkeypatch, False)
    tab_h, tab_c, e = heat_steps(monkeypatch, True)
    for k, (a, b) in enumerate(zip(tab_h, rows_h)):
        assert close(a, b), k
    for k, (a, b) in enumerate(zip(tab_c, rows_c)):
        assert close(a, b), k
    t = e.rels["heat"].dense
    assert t is not None and e.rels["heat1"].dense is not None and e.rels["coarse"].dense is not None
    assert t.shape[0] <= 80 and t.shape[1] <= 48   # (within the floor: 40 x 24 cells at scale 2)


def light_steps(monkeypatch, dense_on, steps=4):
    """rush.lp's light and the coarse cells' light (lit), lamps moving step to step, on the CPU
    with the Rust loop: each step's {cell: value} of both, and the engine."""
    from pdl import Engine
    monkeypatch.setenv("PDL_DENSE_SUMS", "1" if dense_on else "0")
    monkeypatch.setenv("PDL_RUSTLOOP", "1")
    e = Engine((ROOT / "examples" / "games" / "rush" / "rush.lp").read_text(), device="cpu")
    W, H = 64, 40
    e.set_facts("size", [(W, H)])
    e.set_facts("scale", [(1,)])
    e.set_facts("wall", [(x, y) for x in range(W) for y in range(H) if x in (0, W - 1) or y in (0, H - 1) or (x * 7 + y * 13) % 17 == 0])
    e.set_facts("heat", [], arity=3)
    e.set_facts("src", [(30, 20, 6.0)])
    out = []
    for k in range(steps):
        e.set_facts("lamp", [(20 + 3 * k, 18, 8.0), (45, 10 + k, 3.0), (5 + k, 30, 3.0)])
        e.run()
        out.append(({(x, y): v for x, y, v in e.tuples("light")}, {(x, y): v for x, y, v in e.tuples("lit")}))
    return out, e


def test_light_over_the_floor_is_a_map_not_a_cell_at_a_time(monkeypatch):
    """The light falling on every floor cell from a few lamps: the Rust loop hands it - a counting
    stratum the dense path takes whole, over a grid's rows - to the dense path (a map over the
    floor, the lamps a dimension), and it gives what rows give."""
    pytest.importorskip("pdl_core")
    got, e = light_steps(monkeypatch, True)
    want, _ = light_steps(monkeypatch, False)
    for k, ((la, ca), (lb, cb)) in enumerate(zip(got, want)):
        assert la and close(la, lb) and close(ca, cb), k
    paths = {s.preds[0]: s.path for s in e.stats if s.path != "cache"}
    assert not paths.get("light", "").startswith("tuple") and not paths.get("lit", "").startswith("tuple"), paths


def test_numpy_stand_in_narrows_as_torch():
    """pdl/numpy_torch.py (the browser's torch): Tensor.narrow, which the dense path's boxes use."""
    import numpy as np
    import torch
    import pdl.numpy_torch as nt
    a = np.arange(24).reshape(4, 6)
    for dim, start, n in [(0, 1, 2), (1, 2, 3), (1, 0, 6)]:
        assert np.array_equal(np.asarray(nt.tensor(a).narrow(dim, start, n)), torch.tensor(a).narrow(dim, start, n).numpy())
