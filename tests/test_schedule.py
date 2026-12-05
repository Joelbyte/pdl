"""The run's schedule (Engine._run): a run like the last one looks only at the strata whose inputs
changed (and their readers, as their results change), starting from the relations the last run
ended with - in Rust where the Rust core is there (pdl_core.CoreProgram: the loop, its strata
evaluated there, the others here), else here (PDL_RUSTLOOP=0). Run after run, with facts that
change, it must give exactly what looking at every stratum gives (PDL_SCHED=0) - relations, and
the statistics' strata."""
from pathlib import Path

import pytest

from pdl import Engine

from test_small_first import MORE
from test_core import CORE

ROOT = Path(__file__).resolve().parents[1]

PROGRAMS = {
    **MORE, **CORE,
    "chain": """
        a(1). a(2). a(3). b(2). b(3). c(9).
        x(X) :- a(X), \\+ b(X).
        y(X) :- x(X).
        y(X) :- c(X).
        z(N) :- aggregate_all(count, y(_), N).
        w(X) :- b(X), X > 2.
        """,
}


def runs(src, sched, monkeypatch, n=6, want=None, rustloop=True):
    monkeypatch.setenv("PDL_SCHED", "1" if sched else "0")
    monkeypatch.setenv("PDL_RUSTLOOP", "1" if rustloop else "0")
    e = Engine(src, device="cpu")
    if want:
        e.wanted = want
    full, out = None, []
    looked = []
    for k in range(n):
        if k:   # (one fact predicate a round, in turn; every third round, facts as they were)
            ps = sorted(p for p, rows in full.items() if len(rows) > 1)
            if ps:
                p = ps[k % len(ps)]
                rows = full[p]
                e.set_facts(p, rows if k % 3 == 0 else [r for i, r in enumerate(rows) if i != k % len(rows)])
        e.run()
        if full is None:
            full = {p: e.tuples(p) for p in e.base if not p.startswith("_") and len(e.base[p])}
            full = {p: rows for p, rows in full.items() if all(isinstance(v, (int, str)) for r in rows for v in r)}
        out.append(({p: sorted(map(repr, e.tuples(p))) for p in e.rels if not p.startswith("_")},
                    sorted(",".join(sorted(st.preds)) for st in e.stats)))
        looked.append(e.looked_strata < len(e._strata_plan()))
        e.ran_rust = getattr(e, "ran_rust", False) or any(st.why == "the Rust loop" for st in e.stats)
    runs.last = e
    return out, any(looked)


@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_rust_loop_the_same(name, monkeypatch):
    """The loop in Rust and the loop here: the same relations and statistics, run after run."""
    pytest.importorskip("pdl_core")
    from pdl import core
    if not core.available():
        pytest.skip("the Rust core is turned off (PDL_CORE=python)")
    rust, _ = runs(PROGRAMS[name], True, monkeypatch, rustloop=True)
    ran = runs.last.ran_rust
    here, _ = runs(PROGRAMS[name], True, monkeypatch, rustloop=False)
    every, _ = runs(PROGRAMS[name], False, monkeypatch)
    assert rust == here == every
    if name in ("chain", "collect", "deep_chain", "min_max", "calls"):
        assert ran   # (and the Rust loop ran its strata)


@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_same_as_every_stratum(name, monkeypatch):
    sched, skipped = runs(PROGRAMS[name], True, monkeypatch)
    every, none = runs(PROGRAMS[name], False, monkeypatch)
    assert sched == every and not none
    if name in ("chain", "collect", "deep_chain"):   # (strata that read other facts: the schedule skipped them)
        assert skipped


def test_vaults_walk_the_same(monkeypatch):
    """Ember Vaults, as a page plays it: the game's state, step by step, the same with the
    schedule and without."""
    from pdl.web.server import Workspace, api
    monkeypatch.setenv("PDL_LLM", "off")
    seq = ["enter"] + ["arrowright"] * 4 + ["arrowdown"] * 3 + ["arrowleft"] * 4 + ["space"] * 2 + ["arrowup"] * 3

    def walk(sched, rustloop=True):
        monkeypatch.setenv("PDL_SCHED", "1" if sched else "0")
        monkeypatch.setenv("PDL_RUSTLOOP", "1" if rustloop else "0")
        ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
        c, info = api(ws, "POST", "/api/view/open", {}, {"name": "games/vaults/vaults.view"})
        assert c == 200, info
        sess = ws.sessions[info["id"]]
        out, skipped = [], False
        for k in [None] + seq:
            facts = dict({"pressed": [[k]]} if k else {}, seed=[[7]], now=[[1000]])
            c, r = api(ws, "POST", "/api/session/run", {}, {"id": info["id"], "facts": facts, "want": ["status/1"],
                                                            "once": info["events"], "settle": info["state"], "later": True})
            while c == 200 and r.get("later"):
                c, r = api(ws, "POST", "/api/session/run", {}, {"id": info["id"], "facts": {"seed": [[7]]}, "want": ["status/1"],
                                                                "once": info["events"], "settle": info["state"], "later": False})
            assert c == 200, r
            g = sess["view"]["subs"]["game"]["engine"]
            skipped |= g.looked_strata < len(g._strata_plan())
            out.append({p: sorted(map(repr, g.tuples(p))) for p in ("hpos1", "mon", "hero", "event", "item", "lit", "seen1")
                        if p in g.arity})
            out.append(sorted(map(repr, sess["engine"].tuples("status"))) if "status" in sess["engine"].arity else None)
        return out, skipped
    sched, skipped = walk(True)
    every, none = walk(False)
    assert sched == every
    assert skipped and not none
    here, _ = walk(True, rustloop=False)   # (the schedule's loop here, not in Rust: the same too)
    assert here == every
