"""A page's step with its state and its scene in Rust (pdl_core): a Rust relation's rows viewed
with no copy, a page's next state made as a Rust relation (and the engine's facts viewing it),
and the scene's changes found and encoded in Rust - what the page receives, applied as the page
applies it, is the full answer, step after step."""
import json
import re
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
core = pytest.importorskip("pdl_core")


def test_a_view_is_the_relations_memory():
    r = core.CoreRel(2, np.array([[2, 4], [6, 8], [2, 4]], np.int64))
    v = r.view()
    assert v.tolist() == [[2, 4], [6, 8]] and not v.flags.owndata and v.base is r
    del r
    assert v.tolist() == [[2, 4], [6, 8]]   # (the view keeps its relation)
    assert core.CoreRel(3, np.zeros((0, 3), np.int64)).view().shape == (0, 3)


def test_next_state_as_a_relation_is_next_state():
    rng = np.random.default_rng(4)
    for _ in range(50):
        rows = lambda n: np.unique(rng.integers(0, 6, (n, 2)) * 2, axis=0).astype(np.int64)
        cur, add, gone = rows(8), rows(4), rows(3)
        rel = lambda a: core.CoreRel(2, a) if len(a) else None
        old = core.next_state(2, cur, rel(add), rel(gone))
        new = core.next_state_rel(2, rel(cur), rel(add), rel(gone))
        assert (old is None) == (new is None)
        if old is not None:
            assert old[0].tolist() == new[0].rows().tolist() and old[1] == new[1]


def _page(monkeypatch, name, ticks, keys):
    """The view driven as the page drives it; per step, the page's answers applied as the page
    applies them, checked against the full answers encoded the old way (rows_json)."""
    from pdl.web.server import Workspace, api, rows_json
    monkeypatch.setenv("PDL_LLM", "off")
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    c, info = api(ws, "POST", "/api/view/open", {}, {"name": name})
    assert c == 200, info
    sess = ws.sessions[info["id"]]
    e, names = sess["engine"], sess.get("names", {})
    js = (ROOT / "pdl" / "web" / "static" / "view.js").read_text()
    want = re.findall(r'"([a-z_0-9]+/\d+)"', js.split("const SCENE = [")[1].split("];")[0])
    cols = ["cells/5", "swarm_field/5", "swarm_source/4"]
    bases = {}
    for p in want:
        bases[p.partition("/")[0]] = bases.get(p.partition("/")[0], 0) + 1
    page, diffs = {}, 0
    K = lambda r: json.dumps(r, sort_keys=True)
    for k in range(ticks):
        facts = {"now": [[16 * (k + 1)]], "seed": [[7]]}
        if k:
            facts["ticked"] = [["tick"]]
        if k % 10 == 1:
            facts["pressed"] = [[keys[k // 10 % len(keys)]]]
        c, r = api(ws, "POST", "/api/session/run", {}, {"id": info["id"], "facts": facts, "want": want,
                   "once": info["events"], "settle": info["state"], "later": True, "delta": True, "columns": cols})
        assert c == 200, r
        for sub in sess["view"]["subs"].values():
            if sub.get("thread") is not None:
                sub["thread"].join()
        for key, a in r["answers"].items():
            if isinstance(a, dict) and a.get("diff"):
                diffs += 1
                cur = page.setdefault(key, {})
                for row in a["del"]:
                    cur.pop(K(row), None)
                for row in a["add"]:
                    cur[K(row)] = row
            elif isinstance(a, list):
                page[key] = {K(row): row for row in a}
        for p in want:
            base, _, n = p.partition("/")
            key = p if bases[base] > 1 else base
            if key not in page or p in cols:
                continue
            q = names[p] if p in names else p if p in e.arity else base if e.arity.get(base) == int(n) else None
            full = {K(row): row for row in rows_json(e, e.rels[q].rows)} if q in e.rels else {}
            assert page[key].keys() == full.keys(), (k, key)
    return diffs


def test_rush_scene_from_rust_is_the_full_answer(monkeypatch):
    assert _page(monkeypatch, "games/rush/rush.view", 60, ["arrowright", "arrowup", "arrowleft", "arrowdown"]) > 20
