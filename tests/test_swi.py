"""library(gpu) (SWI-Prolog integration) against SWI-Prolog's own tabled evaluation.

Needs the janus-swi package (SWI-Prolog embedded in this Python process).
"""
import os
import random

import pytest

janus_swi = pytest.importorskip("janus_swi")

from pdl import swi  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture(scope="module")
def pl():
    janus = swi.init_prolog()
    janus.consult(os.path.join(HERE, "swi_tests.pl"))
    return janus


def once(pl, goal, **bindings):
    return pl.query_once(goal, bindings)


def truth(pl, goal, **bindings):
    return once(pl, goal, **bindings)["truth"]


def load_graph(pl, seed, n=40, m=90):
    rng = random.Random(seed)
    edges = sorted({(rng.randrange(n), rng.randrange(n)) for _ in range(m)} | {(0, 1)})
    once(pl, "retractall(edge(_, _))")
    for a, b in edges:
        once(pl, "assertz(edge(A, B))", A=a, B=b)
    once(pl, "abolish_all_tables, setup(tc), gpu_load(tc, edge/2)")
    return n


@pytest.mark.parametrize("seed", range(4))
def test_tc_all_call_patterns(pl, seed):
    n = load_graph(pl, seed)
    for gpu, ref in [("path(_X, _Y)", "r_path(_X, _Y)"), ("unreach(_X)", "r_unreach(_X)"),
                     ("fwd(_X, _Y)", "r_fwd(_X, _Y)"), ("node(_X)", "r_node(_X)")]:
        assert truth(pl, f"same({gpu}, {ref})"), gpu
    for v in range(0, n, 7):
        assert truth(pl, "same(path(V, _Y), r_path(V, _Y))", V=v)
        assert truth(pl, "same(path(_X, V), r_path(_X, V))", V=v)
        for w in range(0, n, 11):
            assert truth(pl, "path(V, W)", V=v, W=w) == truth(pl, "r_path(V, W)", V=v, W=w)
    # constants that never occur, and non-atomic arguments, simply fail
    assert not truth(pl, "path(123456, _)")
    assert not truth(pl, "path(nosuchatom, _)")
    assert not truth(pl, "path(f(x), _)")


def test_queries_do_not_reevaluate(pl):
    load_graph(pl, 9)
    once(pl, "gpu_evaluate(tc)")
    before = once(pl, "gpu_stats(tc, S)")["S"]["evaluations"]
    for v in range(20):
        once(pl, "findall(_Y, path(V, _Y), _)", V=v)
    assert once(pl, "gpu_stats(tc, S)")["S"]["evaluations"] == before
    assert once(pl, "gpu_count(tc, path(_, _), N)")["N"] == once(pl, "aggregate_all(count, r_path(_, _), N)")["N"]


def test_logical_update_view_and_updates(pl):
    load_graph(pl, 5)
    r = once(pl, "luv(B, D, A)")
    assert r["B"] == r["D"], "an open query must not see an update made during enumeration"
    assert set(r["A"]) == set(r["B"]) | {999}
    # retract the asserted fact again → back to the original answers
    once(pl, "gpu_retract(tc, edge(0, 999))")
    assert sorted(once(pl, "findall(_Y, path(0, _Y), L)")["L"]) == sorted(r["B"])
    # retract a bulk-loaded fact on both sides → still identical to tabling
    once(pl, "edge(0, 1), gpu_retract(tc, edge(0, 1)), retract(edge(0, 1)), abolish_all_tables")
    assert truth(pl, "same(path(_X, _Y), r_path(_X, _Y))")
    assert truth(pl, "same(unreach(_X), r_unreach(_X))")


@pytest.mark.parametrize("seed", range(3))
def test_points_to_with_atoms(pl, seed):
    rng = random.Random(100 + seed)
    nv, no = 30, 10
    v = lambda: f"v{rng.randrange(nv)}"
    o = lambda: f"o{rng.randrange(no)}"
    f = lambda: f"f{rng.randrange(3)}"
    facts = ([("alloc", (v(), o())) for _ in range(15)] + [("assign", (v(), v())) for _ in range(30)] +
             [("load", (v(), v(), f())) for _ in range(12)] + [("store", (v(), f(), v())) for _ in range(12)])
    once(pl, "retractall(alloc(_,_)), retractall(assign(_,_)), retractall(load(_,_,_)), retractall(store(_,_,_))")
    for pred, args in facts:  # atoms, not strings: convert inside Prolog
        once(pl, "maplist(atom_string, _As, Ss), _G =.. [P|_As], assertz(_G)", P=pred, Ss=list(args))
    once(pl, "abolish_all_tables, setup(pta), forall(member(_P, [alloc/2, assign/2, load/3, store/3]), gpu_load(pta, _P))")
    assert truth(pl, "same(pts(_V, _O), r_pts(_V, _O))")
    assert truth(pl, "same(hpts(_A, _F, _B), r_hpts(_A, _F, _B))")
    assert truth(pl, "same(pts(v3, _O), r_pts(v3, _O))")
    assert truth(pl, "same(hpts(_A, f1, _B), r_hpts(_A, f1, _B))")


def stats(pl, name):
    return once(pl, f"gpu_stats({name}, S)")["S"]


@pytest.mark.parametrize("const,mode", [(120, "incremental"), (998, "full")])
def test_open_query_survives_update(pl, const, mode):
    """An update evaluated while path(0, Y) is open (incrementally, or — for a constant
    beyond the key width — from scratch) is seen by new queries but not by the open one."""
    load_graph(pl, 6)
    r = once(pl, "luv_eval(C, B, D, Seen)", C=const)
    assert r["Seen"] is True or r["Seen"] == "true", "the update is visible to a new query"
    assert r["B"] == r["D"], "an open query must not see an update evaluated during enumeration"
    assert stats(pl, "tc")["mode"].startswith(mode)
    once(pl, "gpu_retract(tc, edge(0, C))", C=const)


@pytest.mark.parametrize("seed", range(3))
def test_incremental_asserts_match_tabling(pl, seed):
    """Interleave gpu_assert / gpu_load with queries; each evaluation after the first is an
    incremental update, and the answers match tabling over the same facts."""
    rng = random.Random(1000 + seed)
    n = load_graph(pl, 20 + seed, n=40, m=50)
    once(pl, "gpu_evaluate(tc)")
    ev = stats(pl, "tc")["evaluations"]
    prev = dict(map(tuple, stats(pl, "tc")["sizes"]))["path"]
    for step in range(6):
        if step % 2 == 0:
            for _ in range(rng.randrange(1, 4)):
                once(pl, "both_assert(edge(A, B))", A=rng.randrange(n), B=rng.randrange(n))
        else:  # a bulk batch through gpu_load/3 (integer fast path)
            batch = [[rng.randrange(n), rng.randrange(n)] for _ in range(5)]
            once(pl, "gpu_load(tc, edge/2, T), forall(member([_A,_B], T), assertz(edge(_A,_B))), abolish_all_tables",
                 T=batch)
        for gpu, ref in [("path(_X, _Y)", "r_path(_X, _Y)"), ("unreach(_X)", "r_unreach(_X)"),
                         ("node(_X)", "r_node(_X)"), ("fwd(_X, _Y)", "r_fwd(_X, _Y)")]:
            assert truth(pl, f"same({gpu}, {ref})"), (step, gpu)
        s = stats(pl, "tc")
        assert s["mode"] == "incremental" and s["evaluations"] == ev, s
        size = dict(map(tuple, s["sizes"]))["path"]
        # negation over a path relation that grew: that stratum is redone (and only then)
        assert ("unreach" in s["recomputed"]) == (size > prev), s
        prev = size


def test_incremental_new_constant_falls_back(pl):
    load_graph(pl, 31)
    once(pl, "gpu_evaluate(tc)")
    once(pl, "both_assert(edge(1, 1000000))")
    assert truth(pl, "same(path(_X, _Y), r_path(_X, _Y))")
    assert stats(pl, "tc")["mode"].startswith("full")


def test_incremental_points_to_with_atoms(pl):
    rng = random.Random(7)
    v = lambda: f"v{rng.randrange(25)}"
    o = lambda: f"o{rng.randrange(8)}"
    f = lambda: f"f{rng.randrange(3)}"
    gen = {"alloc": lambda: (v(), o()), "assign": lambda: (v(), v()),
           "load": lambda: (v(), v(), f()), "store": lambda: (v(), f(), v())}
    once(pl, "retractall(alloc(_,_)), retractall(assign(_,_)), retractall(load(_,_,_)), retractall(store(_,_,_))")
    for pred, k in [("alloc", 8), ("assign", 15), ("load", 6), ("store", 6)]:
        for _ in range(k):
            once(pl, "maplist(atom_string, _As, Ss), _G =.. [P|_As], assertz(_G)", P=pred, Ss=list(gen[pred]()))
    once(pl, "abolish_all_tables, setup(pta), forall(member(_P, [alloc/2, assign/2, load/3, store/3]), gpu_load(pta, _P))")
    once(pl, "gpu_evaluate(pta)")
    for step in range(5):
        for _ in range(3):  # includes atoms the program has never seen (new symbols)
            pred = rng.choice(list(gen))
            args = list(gen[pred]()) if step % 2 else [f"new{step}_{i}" if i == 0 else a
                                                        for i, a in enumerate(gen[pred]())]
            once(pl, "maplist(atom_string, _As, Ss), _G =.. [P|_As], pta_assert(_G)", P=pred, Ss=args)
        assert truth(pl, "same(pts(_V, _O), r_pts(_V, _O))"), step
        assert truth(pl, "same(hpts(_A, _F, _B), r_hpts(_A, _F, _B))"), step
        assert stats(pl, "pta")["mode"] in ("incremental", "full (new constants exceed the key width)")


@pytest.mark.parametrize("device", ["mps", "cpu"])
@pytest.mark.parametrize("seed", range(3))
def test_inherited_snapshot_indexes(device, seed):
    """Snapshots after incremental updates reuse and extend the previous CPU indexes: every
    bound/free pattern must give the same answers as a freshly built snapshot."""
    import itertools
    rng = random.Random(seed)
    text = """path(X, Y) :- edge(X, Y).
              path(X, Z) :- path(X, Y), edge(Y, Z).
              tri(X, Y, Z) :- edge(X, Y), edge(Y, Z), edge(Z, X).
              far(X) :- node(X), \\+ path(0, X).
              node(X) :- edge(X, _)."""
    p = swi.Program("inh", text, device)
    n = 30
    p.load("edge", [[rng.randrange(n), rng.randrange(n)] for _ in range(40)])
    pats = {"path": 2, "tri": 3, "far": 1, "edge": 2}
    for step in range(6):
        snap = p.ensure()
        fresh = swi.Snapshot(p.engine)
        for pred, k in pats.items():
            for mask in itertools.product([False, True], repeat=k):
                for _ in range(4):
                    pat = [rng.randrange(n) if b else None for b in mask]
                    got = sorted(map(tuple, snap.lookup(pred, pat).tolist()))
                    want = sorted(map(tuple, fresh.lookup(pred, pat).tolist()))
                    assert got == want, (step, pred, pat)
        if step % 2:
            p.load("edge", [[rng.randrange(n), rng.randrange(n)] for _ in range(5)])
        else:
            p.assert_fact("edge", (rng.randrange(n), rng.randrange(n)))
    assert p.stats["mode"] == "incremental" and p.stats["updates"] == 5


@pytest.mark.parametrize("seed", range(3))
def test_shortest_and_widest_paths_match_moded_tabling(pl, seed):
    """Aggregated heads against SWI-Prolog's mode-directed tabling (:- table p(_,_,min))."""
    rng = random.Random(500 + seed)
    n = 25
    edges = sorted({(rng.randrange(n), rng.randrange(n), rng.randrange(10)) for _ in range(60)})
    once(pl, "retractall(wedge(_, _, _))")
    for a, b, w in edges:
        once(pl, "assertz(wedge(A, B, W))", A=a, B=b, W=w)
    once(pl, "abolish_all_tables, setup(sp), gpu_load(sp, wedge/3)")
    for gpu, ref in [("dist(_X, _Y, _D)", "r_dist(_X, _Y, _D)"), ("wide(_X, _Y, _W)", "r_wide(_X, _Y, _W)"),
                     ("near(_X, _Y)", "r_near(_X, _Y)"), ("hop2(_X, _Y, _S)", "r_hop2(_X, _Y, _S)")]:
        assert truth(pl, f"same({gpu}, {ref})"), gpu
    for v in range(0, n, 4):
        assert truth(pl, "same(dist(V, _Y, _D), r_dist(V, _Y, _D))", V=v)
        assert truth(pl, "same(dist(_X, V, _D), r_dist(_X, V, _D))", V=v)
    # inserts that create shorter paths: the aggregated stratum is recomputed
    for _ in range(3):
        once(pl, "sp_assert(wedge(A, B, 0))", A=rng.randrange(n), B=rng.randrange(n))
        assert truth(pl, "same(dist(_X, _Y, _D), r_dist(_X, _Y, _D))")
        assert truth(pl, "same(wide(_X, _Y, _W), r_wide(_X, _Y, _W))")
    s = stats(pl, "sp")
    assert s["mode"] == "incremental" and "dist" in s["recomputed"]


@pytest.mark.parametrize("seed", range(3))
def test_path_counts_match_brute_force(pl, seed):
    """sum(N) heads through library(gpu) against path counts by depth-first search. (SWI's
    own :- table p(_,_,sum) over-counts recursive sums, so it is no oracle here.)"""
    from functools import lru_cache
    rng = random.Random(900 + seed)
    edges = sorted({(a, b) for a, b in ((rng.randrange(30), rng.randrange(30)) for _ in range(80)) if a < b})
    succ = {}
    for a, b in edges:
        succ.setdefault(a, []).append(b)

    @lru_cache(None)
    def paths(x, y):
        return sum((z == y) + paths(z, y) for z in succ.get(x, []))

    want = {(x, y, paths(x, y)) for x in range(30) for y in range(30) if paths(x, y)}
    once(pl, "retractall(dedge(_, _))")
    for a, b in edges:
        once(pl, "assertz(dedge(A, B))", A=a, B=b)
    once(pl, "setup(cnt), gpu_load(cnt, dedge/2)")
    got = {tuple(r) for r in once(pl, "findall([_X, _Y, _N], np(_X, _Y, _N), L)")["L"]}
    assert got == want
    assert {tuple(r) for r in once(pl, "findall([_X, _Y], often(_X, _Y), L)")["L"]} == \
        {(x, y) for x, y, n in want if n >= 3}
    for v in range(0, 30, 5):
        assert {tuple(r) for r in once(pl, "findall([_Y, _N], np(V, _Y, _N), L)", V=v)["L"]} == \
            {(y, n) for x, y, n in want if x == v}


def test_grid_counts_beyond_key_width_through_prolog(pl):
    """Counts wider than every other id: point queries with the count bound still work."""
    from math import comb
    n = 12
    once(pl, "retractall(dedge(_, _))")
    for i in range(n):
        for j in range(n):
            for di, dj in ((1, 0), (0, 1)):
                if i + di < n and j + dj < n:
                    once(pl, "assertz(dedge(A, B))", A=i * n + j, B=(i + di) * n + j + dj)
    once(pl, "setup(cnt), gpu_load(cnt, dedge/2)")
    last = n * n - 1
    assert once(pl, "np(0, L, N)", L=last)["N"] == comb(2 * n - 2, n - 1)
    assert truth(pl, "np(0, L, N)", L=last, N=comb(2 * n - 2, n - 1))
    assert not truth(pl, "np(0, L, N)", L=last, N=comb(2 * n - 2, n - 1) + 1)


def test_markov_absorption_through_prolog(pl):
    """Float facts from the Prolog database, a cyclic sum-product program, float answers."""
    import numpy as np
    rng = random.Random(77)
    n = 25
    once(pl, "retractall(trans(_, _, _)), retractall(start(_, _))")
    T = np.zeros((n, n))
    for a in range(n):
        succ = rng.sample(range(n), 3)
        ws = [rng.random() for _ in succ]
        scale = rng.uniform(0.3, 0.9) / sum(ws)
        for b, w in zip(succ, ws):
            w = round(w * scale, 4)
            T[a, b] += w
            once(pl, "assertz(trans(A, B, W))", A=a, B=b, W=w)
    once(pl, "assertz(start(0, 1.0))")
    once(pl, "setup(prob), gpu_load(prob, trans/3), gpu_load(prob, start/2)")
    s = np.zeros(n)
    s[0] = 1.0
    x = np.linalg.solve(np.eye(n) - T.T, s)
    got = {r[0]: r[1] for r in once(pl, "findall([_X, _P], visit(_X, _P), L)")["L"]}
    assert all(abs(got.get(i, 0.0) - x[i]) <= 1e-4 * max(x[i], 1e-3) for i in range(n))
    assert {r for r in once(pl, "findall(_X, often(_X), L)")["L"]} == {i for i in range(n) if x[i] > 0.5}
    assert isinstance(once(pl, "visit(0, P)")["P"], float)


# --------------------------------------------------------------------------- the whole language
TIMED = """
at(l0 ; T, R) :- T = 0, R = 0.
at(l0 ; T, R) :- at(l0 ; T0, R), T >= T0, T - R <= 5.
at(l1 ; T, R) :- at(l0 ; T, R0), R = T, T >= 1.
at(l1 ; T, R) :- at(l1 ; T0, R), T >= T0, T - R <= 3.
done(; T) :- at(l1 ; T, R), T - R >= 2.
"""
COLOUR = """
#domain fd(3).
col(N ; C) :- node(N).
node(X) :- edge(X, _).
node(Y) :- edge(_, Y).
ok(A, B ; X, Y) :- edge(A, B), col(A ; X), col(B ; Y), X != Y.
"""
KNAP = """
best(I ; W, max(V)) :- start(I), W = 0, V = 0.
best(I ; W, max(V)) :- item(I, _, _), I0 is I - 1, best(I0 ; W, V).
best(I ; W, max(V)) :- item(I, WI, VI), I0 is I - 1, best(I0 ; W0, V0), W is W0 + WI, V is V0 + VI.
"""


def _engine(text, facts, **kw):
    from pdl import Engine
    e = Engine(text, device="cpu", **kw)
    for p, rows in facts.items():
        e.add_facts(p, rows)
    e.run()
    return e


@pytest.mark.parametrize("domain", ["dbm", "oct"])
def test_constrained_answers_are_clpfd_constraints(pl, domain):
    """Difference-bound / octagon answers, posted as clpfd constraints and labelled, are
    exactly the engine's integer instances."""
    once(pl, "gpu_program(timed, text(T), [domain(D)])", T=TIMED, D=domain)
    e = _engine(TIMED, {}, domain=domain)
    for pred, ar in (("at", 3), ("done", 1)):
        vs = ", ".join(f"_V{i}" for i in range(ar))  # (janus returns no _-variables)
        cv = [f"_V{i}" for i in range(ar) if not (pred == "at" and i == 0)]
        got = once(pl, f"findall([{vs}], ({pred}({vs}), [{', '.join(cv)}] ins 0..9, label([{', '.join(cv)}])), L)")["L"]
        assert {tuple(x) for x in got} == e.solutions(pred, 0, 9)
    # a bound argument is checked by the constraint; a free one stays constrained
    assert truth(pl, "at(l1, 7, _R), _R #= 4")
    assert not truth(pl, "at(l1, 9, _)")
    assert once(pl, "at(l1, 7, _R), fd_inf(_R, Lo), fd_sup(_R, Hi)")["Lo"] == 4


def test_finite_domain_answers(pl):
    edges = [[1, 2], [2, 3], [1, 3], [3, 4]]
    once(pl, "gpu_program(col, text(T))", T=COLOUR)
    once(pl, "gpu_load(col, edge/2, Es)", Es=edges)
    e = _engine(COLOUR, {"edge": [tuple(x) for x in edges]}, domain="fd", fd_size=3)
    got = once(pl, "findall([_A,_B,_X,_Y], (ok(_A,_B,_X,_Y), label([_X,_Y])), L)")["L"]
    assert {tuple(x) for x in got} == e.solutions("ok", 0, 2)
    assert once(pl, "gpu_count(col, ok(_,_,_,_), N)")["N"] == 4  # one stored tuple per edge


def test_weighted_answers(pl):
    items = [[1, 2, 3], [2, 3, 4], [3, 4, 5]]
    once(pl, "gpu_program(knap, text(T), [domain(fd), fd_size(8)])", T=KNAP)
    once(pl, "gpu_load(knap, start/1, [[0]]), gpu_load(knap, item/3, Is)", Is=items)
    e = _engine(KNAP, {"start": [(0,)], "item": [tuple(x) for x in items]}, domain="fd", fd_size=8)
    got = once(pl, "findall([_I,_W,_V], best(_I,_W,_V), L)")["L"]
    assert {tuple(x) for x in got} == e.solutions("best", 0, 7)
    assert once(pl, "aggregate_all(max(_V), best(3, _, _V), M)")["M"] == 9
    assert once(pl, "best(3, 6, V)")["V"] == 8


def test_aggregate_all_translation(pl):
    """aggregate_all/3 in a clause is a body aggregate: the same as Prolog's own on groups
    that are not empty (an empty one fails in pdl: the semiring's zero)."""
    once(pl, "gpu_program(deg, [(out(_X, _N) :- node(_X), aggregate_all(count, e(_X, _), _N)),"
             "(wsum(_X, _S) :- node(_X), aggregate_all(sum(_W), w(_X, _, _W), _S)),"
             "(heavy(_X, _M) :- node(_X), aggregate_all(max(_W), w(_X, _, _W), _M)),"
             "(half(_X, _H) :- out(_X, _N), _H is _N // 2), (big :- out(a, 2))])")
    rng = random.Random(3)
    nodes = [[v] for v in "abcdef"]
    es = sorted({(rng.choice("abcdef"), rng.choice("abcdef")) for _ in range(14)} | {("a", "b"), ("a", "c")})
    ws = [[a, b, rng.randrange(1, 9)] for a, b in es]
    once(pl, "gpu_load(deg, node/1, Ns), gpu_load(deg, e/2, Es), gpu_load(deg, w/3, Ws)",
         Ns=nodes, Es=[list(x) for x in es], Ws=ws)
    for v, in nodes:
        cnt = sum(1 for a, _ in es if a == v)
        ref = once(pl, "findall(_N, out(V, _N), L)", V=v)["L"]
        assert ref == ([cnt] if cnt else [])
        if cnt:
            assert once(pl, "wsum(V, S)", V=v)["S"] == sum(w for a, _, w in ws if a == v)
            assert once(pl, "heavy(V, M)", V=v)["M"] == max(w for a, _, w in ws if a == v)
            assert once(pl, "half(V, H)", V=v)["H"] == cnt // 2
    assert truth(pl, "big") == (sum(1 for a, _ in es if a == "a") == 2)


def test_consult_file_with_directives(pl, tmp_path):
    f = tmp_path / "p.lp"
    f.write_text('#const n = 3.\nnum(0).\nnum(X) :- num(Y), X is Y + 1, X <= n.\nall :- num(n).\n')
    once(pl, "gpu_consult(nums, F)", F=str(f))
    assert once(pl, "findall(_X, num(_X), L)")["L"] == [0, 1, 2, 3]
    assert truth(pl, "all")
    once(pl, "gpu_consult(nums, F, [const(n = 5)])", F=str(f))  # (the option wins)
    assert once(pl, "findall(_X, num(_X), L)")["L"] == [0, 1, 2, 3, 4, 5]


def test_manual_prolog_example(pl):
    """examples/prolog/constraints/constraints.pl (the manual's listing): its documented answers."""
    pl.consult(os.path.join(HERE, "..", "examples", "prolog", "constraints", "constraints.pl"))
    r = once(pl, "at(busy, 6, _R), fd_inf(_R, Lo), fd_sup(_R, Hi)")
    assert (r["Lo"], r["Hi"]) == (2, 5)
    assert not truth(pl, "finished(_T), _T #< 3")
    assert once(pl, "best(4, 10, V)")["V"] == 15
    assert once(pl, "fanout(a, N)")["N"] == 3


# --------------------------------------------------------------------------- demand mode, gpu_batch/1
def load_dgraph(pl, seed, n=25, m=45):
    rng = random.Random(seed)
    edges = sorted({(rng.randrange(n), rng.randrange(n)) for _ in range(m)})
    once(pl, "retractall(dedge(_, _))")
    for a, b in edges:
        once(pl, "assertz(dedge(A, B))", A=a, B=b)
    once(pl, "setup_demand")
    return n, edges


@pytest.mark.parametrize("seed", range(3))
def test_demand_mode_equals_complete_model(pl, seed):
    n, edges = load_dgraph(pl, seed)
    for v in range(0, n, 3):
        assert once(pl, "findall(_Y, path(V, _Y), A0), msort(A0, A)", V=v)["A"] == \
            once(pl, "findall(_Y, fpath(V, _Y), B0), msort(B0, B)", V=v)["B"]
        assert once(pl, "findall(_X, path(_X, V), A0), msort(A0, A)", V=v)["A"] == \
            once(pl, "findall(_X, fpath(_X, V), B0), msort(B0, B)", V=v)["B"]
        for w in range(0, n, 5):
            assert truth(pl, "path(V, W)", V=v, W=w) == truth(pl, "fpath(V, W)", V=v, W=w)
    # aggregated and negated predicates on demand
    import collections
    succ = collections.defaultdict(set)
    for a, b in edges:
        succ[a].add(b)
    for v in range(0, n, 4):
        dist, frontier, k = {}, {v}, 0
        while frontier:  # BFS: hop counts
            k += 1
            nxt = set()
            for x in frontier:
                for y in succ[x]:
                    if y not in dist:
                        dist[y] = k
                        nxt.add(y)
            frontier = nxt
        got = once(pl, "findall(_N, far(V, _N), L)", V=v)["L"]
        assert got == ([max(dist.values())] if dist else [])
        nodes = {x for e in edges for x in e}
        assert truth(pl, "lonely(V)", V=v) == (v in nodes and not succ[v])


@pytest.mark.parametrize("seed", range(3))
def test_gpu_batch_same_solutions_fewer_rounds(pl, seed):
    load_dgraph(pl, seed)
    ref = once(pl, "findall(_X-_Z, two_hop_ref(_X, _Z), A0), msort(A0, A)")["A"]
    b0 = once(pl, "gpu_batch_stats(S)")["S"]
    got = once(pl, "findall(_X-_Z, gpu_batch(two_hop(_X, _Z)), A0), msort(A0, A)")["A"]
    b1 = once(pl, "gpu_batch_stats(S)")["S"]
    assert got == ref
    # node/1, then path/2 twice: three GPU calls in a row per branch, so three rounds in all,
    # however many branches (one per node) there are
    assert b1["rounds"] - b0["rounds"] == 3
    assert b1["requests"] - b0["requests"] > 3 * 3


def test_gpu_batch_without_gpu_calls_and_nested(pl):
    load_dgraph(pl, 7)
    assert once(pl, "findall(_X, gpu_batch(member(_X, [a, b, c])), L)")["L"] == ["a", "b", "c"]
    assert not truth(pl, "gpu_batch(fail)")
    # a batched goal inside a batched goal
    ref = once(pl, "findall(_X-_Z, two_hop_ref(_X, _Z), A0), msort(A0, A)")["A"]
    got = once(pl, "findall(_X-_Z, gpu_batch((node(_X), gpu_batch(two_hop(_X, _Z)))), A0), msort(A0, A)")["A"]
    assert got == ref


def test_demand_mode_sees_new_facts(pl):
    load_dgraph(pl, 8)
    before = once(pl, "findall(_Y, path(1000, _Y), L)")["L"]
    assert before == []
    once(pl, "gpu_assert(dtc, dedge(1000, 1001))")
    assert once(pl, "findall(_Y, path(1000, _Y), L)")["L"] == [1001]
    assert once(pl, "gpu_count(dtc, path(1000, _), N)")["N"] == 1
