"""A stratum evaluated again, on the CPU: a tuple at a time from its base facts (the small path's
first pass, Engine._eval_small_first), and with the rows of the rules whose inputs did not change
kept (Engine._rule_reuse_ok). Run after run, with facts that change, they must give exactly the
model the tensor path gives without either."""
import os
from pathlib import Path

import pytest

from pdl import Engine

from test_small import PROGRAMS

ROOT = Path(__file__).resolve().parents[1]

MORE = {
    "negation_join": """
        item(1, sword). item(2, shield). item(3, potion). item(4, sword).
        owner(1, ann). owner(2, bob). owner(3, ann).
        cursed(4).
        has(P, K) :- owner(I, P), item(I, K).
        free(I, K) :- item(I, K), \\+ owner(I, _), \\+ cursed(I).
        armed(P) :- has(P, sword).
        unarmed(P) :- owner(_, P), \\+ armed(P).
        pair(P, Q) :- has(P, K), has(Q, K), P != Q.
        """,
    "grid": """
        cell(0, 0). cell(1, 0). cell(2, 0). cell(0, 1). cell(2, 1). cell(0, 2). cell(1, 2). cell(2, 2).
        hero(0, 0).
        step(1, 0). step(-1, 0). step(0, 1). step(0, -1).
        near(X, Y, 0) :- hero(X, Y).
        near(X, Y, N) :- near(A, B, M), M < 6, step(DX, DY), X is A + DX, Y is B + DY, cell(X, Y), N is M + 1.
        far(X, Y) :- cell(X, Y), \\+ near(X, Y, _).
        """,
    "unions": """
        a(1). a(2). a(7). b(3). b(4). b(7). c(5). c(7). d(1, x). d(3, y). d(5, z).
        u(X) :- a(X).
        u(X) :- b(X).
        u(X) :- c(X), \\+ a(X).
        w(X, T) :- u(X), d(X, T).
        w(X, z) :- b(X), \\+ c(X).
        w(X, X) :- c(X), X > 4.
        msg(X, hit) :- a(X), b(X).
        msg(X, miss) :- c(X), \\+ b(X).
        msg(T, tag) :- d(_, T).
        """,
    # (new terms in a first pass, one of more than three arguments - the symbol table's dict -
    # then one of the sorted tables: numbered one after the other, never the same entry)
    "terms_mixed": """
        big(1, 2, 3, 4). big(5, 6, 7, 8). big(9, 10, 11, 12). small(1). small(2). small(3).
        n(N) :- aggregate_all(count, small(_), A), aggregate_all(count, big(_, _, _, _), B), N is 10 * A + B.
        k(1, b(A, B, C, D, N)) :- big(A, B, C, D), n(N).
        k(2, s(X, N)) :- small(X), n(N).
        back(A, N) :- k(_, b(A, _, _, _, N)).
        one(X, N) :- k(_, s(X, N)).
        """,
}


def fast(monkeypatch, on: bool):
    monkeypatch.setenv("PDL_SMALL_FIRST", "1" if on else "0")
    monkeypatch.setenv("PDL_RULE_REUSE", "1" if on else "0")
    from pdl import core   # (rows kept per rule on the Rust path too, however cheap its runs: the mechanism is tested)
    monkeypatch.setattr(core.Stratum, "KEEP_ABOVE", 0.0)
    monkeypatch.setenv("PDL_RUSTLOOP", "0")   # (the run's loop here: its strata go through these paths)


def rounds(src, small_first: bool, monkeypatch, n=5):
    """The models of n runs; before each after the first, one fact of a fact predicate gone
    (another predicate, another fact each time) - the strata reading it are evaluated again."""
    fast(monkeypatch, small_first)
    e = Engine(src, device="cpu")
    full = None
    out, used, reused = [], 0, 0
    for k in range(n):
        if k:   # (one fact predicate a round, in turn: the rules not reading it keep their rows)
            ps = sorted(p for p, rows in full.items() if len(rows) > 1)
            if ps:
                p = ps[k % len(ps)]
                rows = full[p]
                e.set_facts(p, [r for i, r in enumerate(rows) if i != k % len(rows)])
        e.run()
        if full is None:
            full = {p: e.tuples(p) for p in e.base if not p.startswith("_") and len(e.base[p])}
            full = {p: rows for p, rows in full.items() if all(isinstance(v, (int, str)) for r in rows for v in r)}
        out.append({p: sorted(map(repr, e.tuples(p))) for p in e.rels if not p.startswith("_")})
        used += e.small_first_strata
        reused += e.rules_reused
    return out, (used, reused)


@pytest.mark.parametrize("name", sorted(set(PROGRAMS) | set(MORE)))
def test_same_models_run_after_run(name, monkeypatch):
    src = {**PROGRAMS, **MORE}[name]
    small, used = rounds(src, True, monkeypatch)
    tensor, none = rounds(src, False, monkeypatch)
    assert small == tensor
    assert none == (0, 0)
    if name in MORE:
        assert used[0] > 0   # (and the small path ran)
    if name == "unions":
        assert used[1] > 0   # (and rules kept their rows: strata of several rules, one input changed)


def test_new_terms_of_both_kinds_in_one_session():
    """A term of more than three arguments (the symbol table's dict) made in a session before
    one of three or fewer (numbered in advance, written at the flush): different entries, each
    taken apart as itself - the second once took the first's entry (Ember Vaults: a monster kept
    with a level lost on the way back, its record read as taken(_))."""
    from pdl.parser import Compound
    from pdl.small import Terms
    e = Engine("p(1).", device="cpu")
    s = e.symbols
    t = Terms.of(s)
    t.begin()
    ids = [s.intern(v) for v in (101, 102, 103, 104, 105)]
    big = t.make(t.code("b", 5), tuple(ids))
    small = t.make(t.code("s", 1), (ids[0],))
    small2 = t.make(t.code("s", 2), (ids[0], ids[1]))
    t.flush()
    assert len({big, small, small2}) == 3
    assert s.decode(big) == Compound("b", (101, 102, 103, 104, 105))
    assert s.decode(small) == Compound("s", (101,)) and s.decode(small2) == Compound("s", (101, 102))
    assert t.apart(big) == (t.code("b", 5), tuple(ids)) and t.apart(small) == (t.code("s", 1), (ids[0],))
    assert s.lookup(Compound("s", (101,))) == small


def test_vaults_walk_the_same(monkeypatch):
    """Ember Vaults, as a page plays it on the CPU: the game's state, step by step, the same
    with and without the first pass."""
    from pdl.web.server import Workspace, api
    monkeypatch.setenv("PDL_LLM", "off")
    seq = ["enter"] + ["arrowright"] * 4 + ["arrowdown"] * 3 + ["arrowleft"] * 4 + ["space"] * 2 + ["arrowup"] * 3

    def walk(on):
        fast(monkeypatch, on)
        ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
        c, info = api(ws, "POST", "/api/view/open", {}, {"name": "games/vaults/vaults.view"})
        assert c == 200, info
        sess = ws.sessions[info["id"]]
        out, used = [], [0, 0]

        def step(k):
            facts = dict({"pressed": [[k]]} if k else {}, seed=[[7]], now=[[1000]])
            c, r = api(ws, "POST", "/api/session/run", {}, {"id": info["id"], "facts": facts, "want": ["status/1"],
                                                            "once": info["events"], "settle": info["state"], "later": True})
            while c == 200 and r.get("later"):
                c, r = api(ws, "POST", "/api/session/run", {}, {"id": info["id"], "facts": {"seed": [[7]]}, "want": ["status/1"],
                                                                "once": info["events"], "settle": info["state"], "later": False})
            assert c == 200, r
        for k in [None] + seq:
            step(k)
            g = sess["view"]["subs"]["game"]["engine"]
            used[0] += g.small_first_strata
            used[1] += g.rules_reused
            out.append({p: sorted(map(repr, g.tuples(p))) for p in ("hpos1", "mon", "hero", "event", "item", "lit", "seen1")
                        if p in g.arity})
        return out, used
    small, used = walk(True)
    tensor, none = walk(False)
    assert small == tensor
    assert used[0] > 0 and used[1] > 0 and none == [0, 0]
