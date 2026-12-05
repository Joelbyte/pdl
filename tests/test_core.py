"""The Rust path (pdl/core.py, core/): strata a tuple at a time in Rust where the small path
would run them in Python. Run after run, with facts that change, it must give exactly the model
the small path and the tensor iterations give - and it must actually run."""
from pathlib import Path

import pytest

from pdl import Engine

from test_small import PROGRAMS
from test_small_first import MORE

pytest.importorskip("pdl_core")

ROOT = Path(__file__).resolve().parents[1]

# what the Rust path takes: arithmetic of every kind (ints, floats, mixed - in columns of one
# type: where a column holds both, the tensor path stores its integers as floats and the small
# path does not, before Rust as now), a rerun with a
# larger integer offset, negation on some columns, long recursive chains
CORE = {
    "rebias": """
        n(5). n(3).
        m(X) :- n(Y), X is Y - 10.
        k(X) :- m(Y), X is Y * 2.
        lo(X) :- k(X), X < -12.
        """,
    "deep_chain": """
        n(0).
        n(J) :- n(I), I < 300, J is I + 1.
        sq(I, S) :- n(I), S is I * I.
        big(I) :- sq(I, S), S > 40000.
        """,
    "mixed_numbers": """
        w(1). w(-3). w(7). w(2).
        f(2.5). f(0.25). f(-1.5).
        lt(X, Y) :- w(X), f(Y), X < Y.
        sum(Z) :- w(X), f(Y), Z is X + Y.
        mx(Z) :- w(X), f(Y), Z is max(X, Y).
        mn(Z) :- w(X), f(Y), Z is min(X, Y) * 2.
        q(Z) :- w(X), w(Y), Y != 0, Z is X / Y.
        rt(Z) :- w(X), X > 0, Z is sqrt(X).
        fl(Z, W) :- f(X), Z is floor(X), W is round(X).
        """,
    "integer_ops": """
        n(-7). n(-2). n(3). n(12). n(5).
        dm(X, Y, D, M) :- n(X), n(Y), Y != 0, D is X div Y, M is X mod Y.
        tr(X, Y, D, R) :- n(X), n(Y), Y != 0, D is X // Y, R is X rem Y.
        bits(X, Y, A, B) :- n(X), n(Y), Y >= 0, Y < 5, A is X << Y, B is X >> Y.
        xg(X, Y, Z, G) :- n(X), n(Y), Z is X xor Y, G is gcd(X, Y).
        ab(X, A, S) :- n(X), A is abs(X), S is sign(X).
        p(X, Y, P) :- n(X), n(Y), Y >= 0, P is X ^ Y.
        """,
    "terms_and_types": """
        v(1). v(a). v(f(2)). v([x]). v("s"). v(g(a, b, c, d)). v(7).
        fv(2.5). fv(0.5).
        kinds(X, K) :- v(X), integer(X), K = 0.
        kinds(X, K) :- v(X), atom(X), K = 1.
        kinds(X, K) :- v(X), compound(X), K = 2.
        fkind(X, K) :- fv(X), float(X), K = 3.
        pair(P) :- v(X), integer(X), P = p(X, X).
        wrap(W) :- v(X), W = w(X, X, X, X, X).
        un(A, B) :- wrap(W), W = w(A, B, _, _, _).
        firsts(A) :- v(T), T = g(A, _, _, _).
        """,
    "calls": """
        n(1). n(2). n(3). n(0).
        r(X, Y) :- n(X), between(1, X, Y).
        s(X, S) :- n(X), atom_concat(abc, X, S).
        len(X, L) :- s(X, S), atom_length(S, L).
        up(U) :- s(_, S), upcase_atom(S, U).
        nope(X) :- n(X), \\+ between(2, 3, X).
        same(X) :- n(X), succ(X, Y), succ(X, Y).
        """,
    "collect": """
        n(1). n(2). n(3). n(4).
        e(1, 2). e(1, 3). e(2, 3). e(4, 4).
        deg(X, N) :- n(X), aggregate_all(count, e(X, _), N).
        out(X, L) :- n(X), findall(Y, e(X, Y), L).
        tot(S) :- aggregate_all(sum(Y), e(_, Y), S).
        top(X, M) :- n(X), aggregate_all(max(Y), e(X, Y), M).
        """,
    "min_max": """
        e(1, 2, 4). e(1, 3, 1). e(3, 2, 1). e(2, 4, 2). e(4, 5, 3). e(3, 5, 9). e(5, 1, 1).
        dist(1, 0).
        dist(Y, min(D)) :- dist(X, D0), e(X, Y, C), D is D0 + C.
        heavy(X, max(C)) :- e(X, _, C).
        cheap(X, Y, min(C)) :- e(X, Y, C).
        cheap(X, Z, min(C)) :- e(X, Y, A), e(Y, Z, B), C is A + B.
        far(X) :- dist(X, D), D > 2.
        """,
    "mixed_column": """
        w(1). w(-3). w(7). w(2).
        v(X) :- w(X).
        v(2.5). v(0.5).
        best(min(X)) :- v(X).
        top(max(X)) :- v(X).
        low(X) :- v(X), X < 1.
        """,
    "negation_columns": """
        e(1, 2). e(2, 3). e(3, 4). e(4, 1).
        h(1, a). h(3, b).
        g(X, Y) :- e(X, Y), \\+ h(X, _).
        g2(X, Y) :- e(X, Y), \\+ h(Y, b), \\+ e(Y, X).
        """,
    # sum heads (in strata without recursion): counts, a zero total (no row), a value that is no
    # number (left out), negative totals (a larger offset), float sums with an integer among
    # them, a total of everything, a sum head's own fact, sum(V) in the head
    "sums": """
        :- table cnt(_, sum).
        :- table tot(_, sum).
        :- table neg(_, sum).
        :- table ftot(_, sum).
        :- table every(sum).
        e(a, 1). e(a, 2). e(b, 5). e(b, -5). e(c, 3). e(c, x). e(d, 4).
        w(a, 0.5). w(a, 0.25). w(b, 1.5). w(c, 2).
        cnt(G, 1) :- e(G, _).
        cnt(z, 7).
        tot(G, V) :- e(G, V).
        neg(G, V) :- e(G, V0), V is V0 - 20.
        ftot(G, V) :- w(G, V).
        every(V) :- e(_, V).
        as_sum(G, sum(V)) :- w(G, V).
        big(G) :- cnt(G, N), N > 1.
        """,
}

CONFIGS = {
    "rust": {"PDL_CORE": "rust"},
    "python": {"PDL_CORE": "python"},
    "tensors": {"PDL_SMALL": "0", "PDL_SMALL_FIRST": "0"},
    "rust_tail": {"PDL_CORE": "rust", "PDL_SMALL_FIRST": "0"},   # (Rust only in a recursion's tail)
}


def setenv(monkeypatch, cfg):
    for k in ("PDL_CORE", "PDL_SMALL", "PDL_SMALL_FIRST"):
        monkeypatch.delenv(k, raising=False)
    for k, v in CONFIGS[cfg].items():
        monkeypatch.setenv(k, v)


def rounds(src, cfg, monkeypatch, n=4):
    """The models of n runs, one fact of a fact predicate gone before each after the first;
    and the strata the Rust path ran."""
    setenv(monkeypatch, cfg)
    e = Engine(src, device="cpu")
    full, out, core = None, [], 0
    for k in range(n):
        if k:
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
        core += e.core_strata
    return out, core


ALL = {**PROGRAMS, **MORE, **CORE}


@pytest.mark.parametrize("name", sorted(ALL))
def test_same_models(name, monkeypatch):
    src = ALL[name]
    rust, ran = rounds(src, "rust", monkeypatch)
    python, none = rounds(src, "python", monkeypatch)
    tensors, _ = rounds(src, "tensors", monkeypatch)
    assert rust == python == tensors
    assert none == 0
    if name in CORE or name in MORE:
        assert ran > 0   # (the Rust path ran)


@pytest.mark.parametrize("name", ["deep_chain", "graph", "chain_arith", "grid"])
def test_recursive_tail(name, monkeypatch):
    """A recursive stratum's tiny deltas, expanded in Rust (Engine._semi_naive)."""
    src = ALL[name]
    rust, ran = rounds(src, "rust_tail", monkeypatch)
    tensors, _ = rounds(src, "tensors", monkeypatch)
    assert rust == tensors
    assert ran > 0


def test_divergence_still_stops(monkeypatch):
    setenv(monkeypatch, "rust")
    e = Engine("c(0).\nc(X) :- c(Y), X is Y + 1.\n", device="cpu", max_iterations=50)
    with pytest.raises(RuntimeError, match="no fixpoint"):
        e.run()


def test_off(monkeypatch):
    setenv(monkeypatch, "python")
    e = Engine(CORE["deep_chain"], device="cpu")
    e.run()
    assert e.core_strata == 0 and len(e.tuples("n")) == 301


def test_vaults_walk_the_same(monkeypatch):
    """Ember Vaults, as a page plays it on the CPU: the game's state, step by step, the same
    with the Rust path and without."""
    from pdl.web.server import Workspace, api
    monkeypatch.setenv("PDL_LLM", "off")
    seq = ["enter"] + ["arrowright"] * 4 + ["arrowdown"] * 3 + ["arrowleft"] * 4 + ["space"] * 2 + ["arrowup"] * 3

    def walk(cfg):
        setenv(monkeypatch, cfg)
        ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
        c, info = api(ws, "POST", "/api/view/open", {}, {"name": "games/vaults/vaults.view"})
        assert c == 200, info
        sess = ws.sessions[info["id"]]
        out, ran = [], 0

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
            ran += g.core_strata + sess["engine"].core_strata
            out.append({p: sorted(map(repr, g.tuples(p))) for p in ("hpos1", "mon", "hero", "event", "item", "lit", "seen1")
                        if p in g.arity})
        return out, ran
    rust, ran = walk("rust")
    python, none = walk("python")
    assert rust == python
    assert ran > 0 and none == 0


def test_an_atom_of_one_fact_is_planned_first():
    """move(I, X2, Y) :- mon(I, X, Y), hero(HX, _), X2 is X + sign(HX - X), open(X2, Y): hero (one
    fact) first, so X2 is computed and open probed on both columns - not open scanned on Y for
    every X2 a test then throws away (parser.single_rows)."""
    from pdl import core_ir
    from pdl.parser import parse
    src = "move(I, X2, Y) :- mon(I, X, Y), hero(HX, _), X2 is X + sign(HX - X), X2 != X, open(X2, Y)."
    e = Engine(src, device="cpu")
    e.add_facts("mon", [(1, 0, 0), (2, 5, 5)])
    e.add_facts("hero", [(3, 3)])
    e.add_facts("open", [(x, y) for x in range(8) for y in range(8)])
    e.run()
    assert e.tuples("move") == {(1, 1, 0), (2, 4, 5)}
    rule = parse(src).rules[0]
    ops = core_ir.stratum_ir(e, ["move"], [rule])["rules"][0]["full"]
    seq = [(o["op"], o.get("pred"), o.get("cols")) for o in ops if o["op"] in ("scan", "probe")]
    assert seq == [("scan", "hero", None), ("scan", "mon", None), ("probe", "open", [0, 1])]


STEP_GAME = """
xmove(I, X2, Y) :- mon(I, X, Y), hero(HX, HY), abs(HX - X) >= abs(HY - Y), X2 is X + sign(HX - X), X2 != X, open(X2, Y).
xm(I) :- xmove(I, _, _).
ymove(I, X, Y2) :- mon(I, X, Y), \\+ xm(I), hero(_, HY), Y2 is Y + sign(HY - Y), Y2 != Y, open(X, Y2).
ym(I) :- ymove(I, _, _).
pos(I, X, Y) :- xmove(I, X, Y).
pos(I, X, Y) :- ymove(I, X, Y).
pos(I, X, Y) :- mon(I, X, Y), \\+ xm(I), \\+ ym(I).
hero_next(X, Y) :- tick(T), route_len(L), K is (T + 1) mod L, route(K, X, Y).
caught(I) :- pos(I, X, Y), hero_next(X, Y).
n_caught(sum(N)) :- caught(_), N = 1.
mon_next(I, X, Y) :- pos(I, X, Y), \\+ caught(I).
mon_next(I, X, Y) :- caught(I), start(I, X, Y).
score_next(S) :- score(S0), n_caught(N), S is S0 + N.
score_next(S) :- score(S), \\+ n_caught(_).
tick_next(T) :- tick(T0), T is T0 + 1.
"""
STEP_CARRY = {"mon": "mon_next", "hero": "hero_next", "score": "score_next", "tick": "tick_next"}


def _step_game(extra=""):
    import random
    rng = random.Random(3)
    cells = [(x, y) for x in range(16) for y in range(10) if rng.random() >= 0.15]
    route = [(x, 2) for x in range(2, 14)] + [(13, y) for y in range(3, 8)] + [(x, 7) for x in range(12, 1, -1)]
    starts = [(i, *rng.choice(cells)) for i in range(12)]
    e = Engine(STEP_GAME + extra, device="cpu")
    e.add_facts("open", cells)
    e.add_facts("route", [(k, x, y) for k, (x, y) in enumerate(route)])
    e.add_facts("route_len", [(len(route),)])
    e.add_facts("start", starts)
    e.add_facts("mon", starts)
    e.add_facts("hero", [route[0]])
    e.add_facts("score", [(0,)])
    e.add_facts("tick", [(0,)])
    e.run()
    return e


def _state(e):
    return {p: e.tuples(p) for p in ("mon", "hero", "score", "tick", "mon_next", "caught", "pos", "xmove", "ymove",
                                     "xm", "ym")}   # (xm, ym: read by no stratum - deferred to a batch's end)


@pytest.mark.parametrize("extra", ["", "far(I) :- mon(I, X, _), X @> 9.\n", "neg(V) :- tick(T), V is 3 - T.\n"])
def test_steps_in_rust_as_a_call_a_step(extra, monkeypatch):
    """Engine.steps(carry, n): the loop in Rust - every step's states and relations as carry() and
    run() n times give them; where a stratum the states reach is not Rust's (@>, the standard
    order) or a step needs the engine (negative integers: a larger offset), as well; and facts
    changed between calls are seen."""
    from pdl import core
    if not core.available():
        pytest.skip("needs the Rust core")
    monkeypatch.setenv("PDL_PATH", "tuple")
    a, b = _step_game(extra), _step_game(extra)
    for n in (1, 5, 30):
        a.steps(STEP_CARRY, n)
        for _ in range(n):
            b.carry(STEP_CARRY)
            b.run()
        assert _state(a) == _state(b)
        if extra:
            p = extra.split("(")[0]
            assert a.tuples(p) == b.tuples(p)
    for e in (a, b):
        e.set_facts("hero", [(1, 1)])
    a.steps(STEP_CARRY, 7)
    for _ in range(7):
        b.carry(STEP_CARRY)
        b.run()
    assert _state(a) == _state(b)


def test_steps_take_the_loop_into_rust(monkeypatch):
    """The steps of a game every stratum of which Rust runs are taken there: the engine's own
    run is called once at most (the first step - a run of changed facts alone is Rust's too:
    Engine._quick_run), not once a step."""
    from pdl import core
    if not core.available():
        pytest.skip("needs the Rust core")
    monkeypatch.setenv("PDL_PATH", "tuple")
    e = _step_game()
    runs = []
    orig = Engine._run
    monkeypatch.setattr(Engine, "_run", lambda self: runs.append(1) or orig(self))
    e.steps(STEP_CARRY, 40)
    assert len(runs) <= 1 and next(iter(e.tuples("tick")))[0] == 40


ORDER_SRC = r"""
v(1). v(2). v(2.0). v(-3). v(0.5). v(a). v(b). v('B'). v("s"). v("t"). v(f(1)). v(f(a)). v(g(1, 2)). v(f(1, 1)).
v([]). v([1, 2]). v([a]). v(f).
lt(X, Y) :- v(X), v(Y), X @< Y.
ge(X, Y) :- v(X), v(Y), X @>= Y.
cmp(O, X, Y) :- v(X), v(Y), compare(O, X, Y).
l(1, [b, 2, a, "s", 2.0, f(1), 1, a, [], g(1, 2)]).
l(2, [z, y, x]).
l(3, []).
ms(K, S) :- l(K, L), msort(L, S).
so(K, S) :- l(K, L), sort(L, S).
kp(1, [b-2, a-1, 2-x, a-0, f(1)-y, "s"-z]).
kp(2, [1-a, 1.0-b]).
ks(K, S) :- kp(K, L), keysort(L, S).
"""


def test_standard_order_in_rust(monkeypatch):
    """@< and the rest, compare/3, msort/2, sort/2 and keysort/2 in Rust (the standard order, on
    the terms mirror) give what the Python path gives - numbers, an integer and an equal float,
    atoms, strings, zero-arity terms, compound terms and lists - and those strata are Rust's."""
    from pdl import core
    if not core.available():
        pytest.skip("needs the Rust core")
    out = {}
    for cfg in ("rust", "python"):
        monkeypatch.setenv("PDL_CORE", cfg)
        monkeypatch.setenv("PDL_PATH", "tuple")
        e = Engine(ORDER_SRC, device="cpu")
        e.run()
        out[cfg] = {p: sorted(map(repr, e.tuples(p))) for p in ("lt", "ge", "cmp", "ms", "so", "ks")}
        if cfg == "rust":
            paths = {p: st.path for st in e.stats for p in st.preds}
            assert all(paths[p] == "tuple:rust" for p in ("lt", "ge", "cmp", "ms", "so", "ks")), paths
    assert out["rust"] == out["python"]


FOLD_SRC = r"""
s(a, 1). s(a, 2). s(a, 2). s(b, 0.5). s(b, 1). s(b, 2.5). s(c, x). s(c, y). s(c, x). s(d, f(1)). s(d, 1).
w(a, 3, p). w(a, 3, k). w(a, 1, z). w(b, x, q). w(b, y, r). w(b, y, a).
n(K, N) :- s(K, _), aggregate_all(count, s(K, _), N).
t(K, S) :- s(K, _), aggregate_all(sum(V), s(K, V), S).
bg(K, L) :- s(K, _), findall(V, s(K, V), L0), msort(L0, L).
st(K, L) :- s(K, _), setof(V, s(K, V), L).
mx(K, M) :- s(K, _), aggregate_all(max(V), s(K, V), M).
mn(K, M) :- s(K, _), aggregate_all(min(V), s(K, V), M).
mw(K, M) :- w(K, _, _), aggregate_all(max(V, W), w(K, V, W), M).
nw(K, M) :- w(K, _, _), aggregate_all(min(V, W), w(K, V, W), M).
"""


def test_collect_tables_folded_in_rust(monkeypatch):
    """findall, setof and aggregate_all's tables folded in Rust (CoreTerms.fold) - count, sums of
    integers and of floats, lists in the standard order, sets, max and min of numbers and of
    other terms, with witnesses - give what Python's fold gives."""
    from pdl import core
    if not core.available():
        pytest.skip("needs the Rust core")
    out = {}
    for cfg in ("rust", "python"):
        monkeypatch.setenv("PDL_CORE", cfg)
        monkeypatch.setenv("PDL_PATH", "tuple")
        e = Engine(FOLD_SRC, device="cpu")
        e.run()
        out[cfg] = {p: sorted(map(repr, e.tuples(p))) for p in ("n", "t", "bg", "st", "mx", "mn", "mw", "nw")}
    assert out["rust"] == out["python"]


def test_steps_keep_strata_reading_collect_tables_in_rust(monkeypatch):
    """A game whose step counts with aggregate_all: its steps stay in Rust (the tables folded
    there), and give what a call a step gives."""
    from pdl import core
    if not core.available():
        pytest.skip("needs the Rust core")
    monkeypatch.setenv("PDL_PATH", "tuple")
    src = STEP_GAME + "busy(N) :- aggregate_all(count, mon(_, _, _), N).\nnear(L) :- findall(I, caught(I), L).\n"
    a, b = _step_game(src[len(STEP_GAME):]), _step_game(src[len(STEP_GAME):])
    runs = []
    orig = Engine._run
    monkeypatch.setattr(Engine, "_run", lambda self: runs.append(1) or orig(self))
    a.steps(STEP_CARRY, 20)
    assert len(runs) <= 1
    for _ in range(20):
        b.carry(STEP_CARRY)
        b.run()
    assert _state(a) == _state(b) and a.tuples("busy") == b.tuples("busy") and a.tuples("near") == b.tuples("near")
