"""Compound terms (ground values interned like strings) and demand-driven evaluation of
programs over them (magic sets through term equations). Checked against SWI-Prolog itself:
the same clauses, tabled, on random data."""
import random
import re
from pathlib import Path

import pytest
import torch

from pdl.engine import Engine
from pdl.parser import NIL, Compound, ParseError, parse

DEVICES = ["cpu"] + (["mps"] if __import__("torch").backends.mps.is_available() else [])


def lst(*xs):
    t = NIL
    for x in reversed(xs):
        t = Compound("[|]", (x, t))
    return t


def run(text, device="cpu", **kw):
    e = Engine(parse(text), device=device, **kw)
    e.run()
    return e


# ---------------------------------------------------------------- parsing
def test_syntax_and_flattening():
    p = parse("""
        f(g(a, [1, 2]), "s t").
        q(Y) :- r(h(Y, [_|Z])), s(Z).
        w(f(X, X)) :- v(X).
        u(X) :- v(X), X != k([X]).
    """)
    fact, q, w, u = p.rules
    assert fact.head.args[0].value == Compound("g", ("a", lst(1, 2)))     # ground: a constant
    assert str(fact) == 'f(g(a, [1, 2]), "s t").'       # (a string, as in SWI-Prolog 7)
    norm = lambda r: re.sub(r"_T\d+", "_T", str(r))      # (fresh names are numbered)
    assert norm(q) == "q(Y) :- r(_T), _T = [_|Z], _T = h(Y, _T), s(Z)."
    assert norm(w) == "w(_T) :- v(X), _T = f(X, X)."
    assert norm(u) == "u(X) :- v(X), _T = [X], _T = k(_T), X != _T."     # (inner terms first)


def test_safety():
    with pytest.raises(ParseError):                       # strict: only safe on demand
        parse("len([_|T], N) :- len(T, M), N is M + 1.")
    r = parse("len([_|T], N) :- len(T, M), N is M + 1.", conditional=True).rules[0]
    assert r.demand_only
    with pytest.raises(RuntimeError, match="on demand"):  # and refused in full evaluation
        Engine(parse("len([], 0). len([_|T], N) :- len(T, M), N is M + 1.", conditional=True)).run()


# ---------------------------------------------------------------- evaluation
@pytest.mark.parametrize("device", DEVICES)
def test_build_and_take_apart(device):
    e = run("""
        item(1). item(2). item(3).
        l([]).
        l([X|T]) :- l(T), item(X), len(T, N), N < 2.
        len([], 0).
        len(L, N) :- l(L), L = [_|T], len(T, M), N is M + 1.
        wrap(f(X, [X])) :- item(X).
        unwrap(Y) :- wrap(f(Y, [Y])).
        same(X) :- wrap(T), T = f(X, [X]).
        diag(X) :- pair(f(X, X)).
        pair(f(X, Y)) :- item(X), item(Y).
        short(L) :- l(L), \\+ long(L).
        long(L) :- l(L), L = [_, _].
        count(N) :- N is sum(1 : l(_)).
    """, device)
    ls = e.tuples("l")
    assert len(ls) == 13 and (lst(),) in ls and (lst(3, 1),) in ls
    assert (lst(2, 3), 2) in e.tuples("len")
    assert e.tuples("unwrap") == e.tuples("same") == e.tuples("diag") == {(1,), (2,), (3,)}
    assert e.tuples("count") == {(13,)}


def test_variables_in_facts_rejected_without_demand():
    with pytest.raises(ParseError):
        parse("long([_, _]).")


def test_growing_terms_stop():
    with pytest.raises(RuntimeError, match="terms that keep growing"):
        run("nat(z). nat(s(X)) :- nat(X).", max_iterations=50)


def test_type_tests():
    e = Engine(parse("""
        k(X, T) :- v(X), integer(X), T = i.     k(X, T) :- v(X), atom(X), T = a.
        k(X, T) :- v(X), compound(X), T = c.    k(X, T) :- v(X), atomic(X), T = at.
        k(X, T) :- v(X), number(X), T = n.      k(X, T) :- v(X), \\+ number(X), T = nn.
        kf(X, T) :- w(X), float(X), T = f.      kf(X, T) :- w(X), \\+ integer(X), T = ni.
    """), device="cpu")
    e.add_facts("v", [(3,), ("a",), (Compound("f", (1,)),), (lst(1, 2),)])
    e.add_facts("w", [(2.5,)])     # (a column holding a float holds floats only)
    e.run()
    got = {(str(x), t) for x, t in e.tuples("k") | e.tuples("kf")}
    assert got == {("3", "i"), ("3", "at"), ("3", "n"), ("a", "a"), ("a", "at"), ("a", "nn"),
                   ("f(1)", "c"), ("f(1)", "nn"), ("[1, 2]", "c"), ("[1, 2]", "nn"), ("2.5", "f"), ("2.5", "ni")}


def test_prolog_comparison_spellings():
    (r,) = parse("p(X) :- q(X, Y), X =< Y, X \\== 3, Y \\= X, X == X.").rules
    assert str(r) == "p(X) :- q(X, Y), X =< Y, X != 3, Y != X, X = X."


@pytest.mark.parametrize("device", DEVICES)
def test_atoms_join_through_their_terms(device):
    # p(_, [Y|L]) joins safe(X, L, D1) on L: the list is taken apart in the join (a view of
    # p with Y, L as columns), not built from Y and L and looked up
    text = """
        p(0, []) :- start(_).
        p(R2, [X|L]) :- p(R, L), R < 8, col(X), safe(X, L, 1), R2 is R + 1.
        safe(X, [], D) :- col(X), dist(D).
        safe(X, [Y|L], D) :- p(_, [Y|L]), col(X), dist(D), D1 is D + 1, safe(X, L, D1),
                             X != Y, X =\\= Y + D, Y =\\= X + D.
        n(sum(N)) :- p(8, _), N = 1."""
    e = Engine(parse(text), device=device)
    e.add_facts("start", [(0,)])
    e.add_facts("col", [(i,) for i in range(8)])
    e.add_facts("dist", [(i,) for i in range(1, 9)])
    e.run()
    assert e.tuples("n") == {(92,)}
    n_terms = len(e.symbols.strings)
    assert n_terms < 3 * e.size("p")    # (no terms interned only to be looked up)


def test_wide_relations_keep_their_keys():
    # rebuild/6 holds two term columns: too wide for the shared key width, so it keeps keys
    # under its own per-column widths; the answer is that of a plain BFS
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "paradigms"))
    import programs as P
    text, facts = P.puzzle_terms(8)
    e = Engine(parse(text), device="cpu")
    for p, rows in facts.items():
        e.add_facts(p, rows)
    e.run()
    assert (e.tuples("answer"), e.tuples("radius")) == ({(P.puzzle_reference(8)[0],)}, {(8,)})
    assert e.rels["rebuild"].wbits is not None


def _own_members(rel, rows):
    """Which rows are in rel, by its own-width keys (as Engine._minus) and by its index on
    columns (0, 5) (as Engine._probe)."""
    import torch
    mine = rel.own_pack(list(range(rel.arity)), list(rows.T))
    found = torch.zeros(len(rows), dtype=torch.bool)
    for k in rel.own_keys():
        pos = torch.searchsorted(k, mine).clamp(max=len(k) - 1)
        found |= k[pos] == mine
    lk = rel.own_pack([0, 5], [rows[:, 0], rows[:, 5]])
    hits = sum(torch.searchsorted(k, lk, right=True) - torch.searchsorted(k, lk) for k, _ in rel.own_index((0, 5)))
    return found, hits


def test_own_widths_track_growth_into_the_headroom():
    # widths carry a bit of headroom while it fits; a column growing into that bit must still
    # be recorded, or a later growth elsewhere (which drops the headroom) shrinks it under its
    # data and keys alias (this lost a BFS layer of the term 8-puzzle at depth 22)
    import random
    import torch
    from pdl.engine import Codec, Relation
    rng = random.Random(1)
    rel, codec, truth = Relation("r", 6, "cpu"), Codec(8), set()

    def add(top0, top5, k=200):
        new = set()
        while len(new) < k:
            t = (rng.randrange(top0), rng.randrange(32), rng.randrange(32), rng.randrange(32),
                 rng.randrange(32), rng.randrange(top5))
            if t not in truth:
                new.add(t)
        rows = torch.tensor(sorted(new), dtype=torch.int64)
        if rel.n:
            found, _ = _own_members(rel, rows)
            assert not found.any()
        rel.insert(rows, None, codec)
        truth.update(new)

    add(2 ** 22, 2 ** 15)
    assert rel.own_widths() == [23, 6, 6, 6, 6, 16]       # exact 22, 5, .., 15 plus headroom
    add(2 ** 23, 2 ** 15)                                   # column 0 grows into its headroom
    add(2 ** 22, 2 ** 17)                                   # column 5 outgrows it: headroom dropped
    assert rel.own_widths() == [23, 5, 5, 5, 5, 17]
    rows = torch.tensor(sorted(truth), dtype=torch.int64)
    found, hits = _own_members(rel, rows)
    assert found.all()
    pairs = {}
    for t in truth:
        pairs[(t[0], t[5])] = pairs.get((t[0], t[5]), 0) + 1
    assert hits.tolist() == [pairs[(t[0], t[5])] for t in rows.tolist()]


def test_own_widths_dictionary_code_the_widest_columns():
    # exact widths over 63 bits: the widest columns get dense codes, stable as rows arrive
    import random
    import torch
    from pdl.engine import Codec, Relation
    rng = random.Random(2)
    rel, codec, truth = Relation("r", 6, "cpu"), Codec(8), set()
    for step in range(12):
        new = set()
        while len(new) < 300:
            t = (rng.randrange(2 ** 30), rng.randrange(20), rng.randrange(20), rng.randrange(9),
                 rng.randrange(9), rng.randrange(2 ** (20 + step)))
            if t not in truth:
                new.add(t)
        rows = torch.tensor(sorted(new), dtype=torch.int64)
        if rel.n and rel.own_widths() is not None:
            found, _ = _own_members(rel, rows)
            assert not found.any()
        rel.insert(rows, None, codec)
        truth.update(new)
        assert rel.own_widths() is not None and rel.wdict      # (30 + 5 + 5 + 4 + 4 + 31 bits)
        everything = torch.tensor(sorted(truth), dtype=torch.int64)
        assert _own_members(rel, everything)[0].all()


def test_free_calls_keep_demand_for_what_they_call():
    # str(S, N) is called with nothing bound, but its rules call app/3 with bound arguments:
    # app (safe only on demand) is answered on demand all the same
    from pdl.magic import Demand
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "paradigms"))
    import programs as P
    demand, full = P.mu_programs(10)
    d = Demand(demand, lambda p: Engine(p, device="cpu"))
    assert len(d.answers("str", [[None, None]])[0]) == P.mu_reference(10)
    assert run(full).size("str") == P.mu_reference(10)


# ---------------------------------------------------------------- against SWI-Prolog
janus_swi = pytest.importorskip("janus_swi")
from pdl import swi  # noqa: E402

PROGRAMS = {
    # bounded paths with their visited lists (terms built from finite data)
    "paths": """[ (:- table path/3, len/2),
                  (path(X, Y, [Y, X]) :- e(X, Y)),
                  (path(X, Z, [Z|P]) :- path(X, Y, P), e(Y, Z), len(P, N), N < 4),
                  len([], 0),
                  (len(L, N) :- path(_, _, L), L = [_|T], len(T, M), N is M + 1),
                  (twice(P) :- path(X, X, P), \\+ e(X, X)) ]""",
    # pairs and nesting, taking apart in bodies
    "pairs": """[ (:- table p/1, q/2, r/1),
                  (p(f(X, g(Y))) :- e(X, Y)),
                  (q(X, Y) :- p(f(X, g(Y))), X < Y),
                  (r(T) :- p(T), T = f(A, g(A))) ]""",
}
QUERIES = {"paths": ["path(_X, _Y, _P)", "len(_L, _N)", "twice(_P)"], "pairs": ["p(_T)", "q(_X, _Y)", "r(_T)"]}

# demand-mode list programs, against Prolog's own list predicates
LISTS = """[ len([], 0),
             (len([_|T], N) :- len(T, M), N is M + 1),
             app([], L, L),
             (app([H|T], L, [H|R]) :- app(T, L, R)),
             (rev(L, R) :- rev(L, [], R)),
             rev([], A, A),
             (rev([H|T], A, R) :- rev(T, [H|A], R)),
             (mem(X, [X|_])),
             (mem(X, [_|T]) :- mem(X, T)),
             (last([X], X)),
             (last([_|T], X) :- last(T, X)) ]"""

REFERENCE = r"""
reference(M, Clauses) :-
    with_output_to(string(Str), forall(member(C, Clauses), portray_clause(C))),
    format(atom(Id), "reference_~w", [M]),
    setup_call_cleanup(open_string(Str, In), load_files(M:Id, [stream(In), silent(true)]), close(In)).
"""


@pytest.fixture(scope="module")
def pl(tmp_path_factory):
    janus = swi.init_prolog()
    janus.query_once("use_module(library(gpu))")
    f = tmp_path_factory.mktemp("ref") / "reference.pl"
    f.write_text(REFERENCE)
    janus.consult(str(f))
    return janus


def answers(pl, goal):
    args = goal.split("(", 1)[1][:-1]               # (as text: janus has no compound terms)
    return sorted(pl.query_once(f"findall(_S, ({goal}, term_string([{args}], _S)), L)")["L"])


@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_term_programs_agree_with_tabling(pl, name):
    rng = random.Random(len(name))
    for trial in range(5):
        n = rng.randint(3, 6)
        edges = sorted({(rng.randrange(n), rng.randrange(n)) for _ in range(rng.randint(2, 10))})
        facts = "[" + ",".join(f"e({a},{b})" for a, b in edges) + "]"
        gm, rm = f"tg_{name}", f"tr_{name}_{trial}"
        pl.query_once(f"term_string(_P, S), term_string(_F, F), gpu_program({gm}:t_{name}, [_P, _F])",
                      {"S": PROGRAMS[name], "F": facts})
        pl.query_once(f"term_string(_P, S), term_string(_F, F), "
                      f"forall(member(_X, _F), assertz({rm}:_X)), reference({rm}, _P), abolish_all_tables",
                      {"S": PROGRAMS[name], "F": facts})
        for q in QUERIES[name]:
            assert answers(pl, f"{gm}:{q}") == answers(pl, f"{rm}:{q}"), (name, trial, q)


def test_list_programs_on_demand(pl):
    pl.query_once("term_string(_P, S), gpu_program(tl:lists, [_P], [demand(true)])", {"S": LISTS})
    rng = random.Random(7)
    for _ in range(12):
        xs = [rng.choice(["a", "b", 1, 2, "c d"]) for _ in range(rng.randint(0, 5))]
        r = pl.query_once("tl:len(L, N), tl:rev(L, R), findall(_A-_B, tl:app(_A, _B, L), Sp), "
                          "findall(_X, tl:mem(_X, L), Ms), ( tl:last(L, La) -> true ; La = none )", {"L": xs})
        assert r["N"] == len(xs) and r["R"] == xs[::-1]
        assert sorted(map(repr, r["Sp"])) == sorted(repr((xs[:i], xs[i:])) for i in range(len(xs) + 1))
        assert sorted(map(repr, r["Ms"])) == sorted(map(repr, set(xs)))
        assert r["La"] == (xs[-1] if xs else "none")


def test_terms_through_the_prolog_interface(pl):
    rules = """[ (w(f(X, [X, Y-z, "s t"])) :- v(X, Y)), (u(Y) :- w(f(_, [_, Y-_|_]))) ]"""
    r = pl.query_once("""term_string(_R, Rules), gpu_program(tb, [_R]),
                         gpu_load(tb, v/2, [[1, g(a)], [2, []]]),
                         gpu_assert(tb, v(3, [x, y])),
                         findall(_T, w(_T), _Ws0), msort(_Ws0, _Ws), findall(_Y, u(_Y), _Us0), msort(_Us0, _Us),
                         findall(_Y, w(f(2, [_, _Y-z|_])), _Bs),
                         format(string(S), "~q~n~q~n~q", [_Ws, _Us, _Bs])""", {"Rules": rules})
    ws, us, bs = r["S"].split("\n")
    assert ws == "[f(1,[1,g(a)-z,'s t']),f(2,[2,[]-z,'s t']),f(3,[3,[x,y]-z,'s t'])]"   # (text: atoms)
    assert us == "[[],g(a),[x,y]]"                 # (standard order: arity 1 before 2)
    assert bs == "[[]]"


def test_unbound_call_is_reported(pl):
    pl.query_once("term_string(_P, S), gpu_program(tu:lists2, [_P], [demand(true)])", {"S": LISTS})
    with pytest.raises(Exception, match="with nothing bound"):
        pl.query_once("tu:len(_L, _N)")


def test_gpu_datalog_shows_rules_safe_only_on_demand(pl):
    t = pl.query_once("term_string(_P, S), gpu_datalog(_P, T)", {"S": LISTS})["T"]
    assert "len([], 0)." in t


def test_type_tests_and_iteration_limit_from_prolog(pl):
    deriv = r"""[ (d(U + V, X, DU + DV) :- d(U, X, DU), d(V, X, DV)),
                  (d(U * V, X, DU * V + U * DV) :- d(U, X, DU), d(V, X, DV)),
                  (d(^(U, N), X, DU * N * ^(U, N1)) :- integer(N), N1 is N - 1, d(U, X, DU)),
                  d(X, X, 1),
                  (d(C, X, 0) :- atomic(C), C \== X) ]"""
    pl.query_once("term_string(_P, S), gpu_program(tu:deriv, [_P], [demand(true), device(cpu)])", {"S": deriv})
    assert pl.query_once("tu:d(x * x + ^(x, 3), x, _D), term_string(_D, T)")["T"] == "1*x+x*1+1*3*x^2"
    hanoi = r"""[ hanoi(0, _, _, _, []),
                  (hanoi(N, A, B, C, M) :- N > 0, N1 is N - 1, hanoi(N1, A, C, B, M1),
                                           hanoi(N1, C, B, A, M2), app(M1, [A-B|M2], M)),
                  app([], L, L), (app([H|T], L, [H|R]) :- app(T, L, R)) ]"""
    pl.query_once("term_string(_P, S), gpu_program(tu:h1, [_P], [demand(true), device(cpu), max_iterations(100)])",
                  {"S": hanoi})
    with pytest.raises(Exception, match="no fixpoint"):
        pl.query_once("tu:hanoi(6, a, b, c, _M)")
    pl.query_once("term_string(_P, S), gpu_program(tu:h2, [_P], [demand(true), device(cpu)])", {"S": hanoi})
    assert pl.query_once("tu:hanoi(6, a, b, c, _M), length(_M, N)")["N"] == 63


@pytest.mark.skipif(not torch.backends.mps.is_available(), reason="needs MPS")
@pytest.mark.parametrize("name", ["queens", "puzzle"])
def test_strata_move_between_cpu_and_gpu(name, monkeypatch):
    """Tensor-path strata run on the CPU while small and on the GPU when large (hybrid): with
    crossed thresholds (up above 8 rows, down below 64, at once) they move at almost every
    iteration - a plain term stratum, and a min stratum (its best rows move too) whose term
    ids outgrow the key width on the way (re-keyed). (Tensor iterations only: the small path,
    which takes tiny deltas a tuple at a time, is off.)"""
    import sys
    import pdl.engine as E
    monkeypatch.setenv("PDL_SMALL", "0")
    monkeypatch.setattr(E, "DOWN_AFTER", 1)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "paradigms"))
    import programs as P
    text, facts = P.queens_terms(6) if name == "queens" else P.puzzle_terms(9)
    out = {}
    for dev, kw in (("cpu", {}), ("mps", {"hybrid_rows": (64, 8)})):
        e = Engine(text, device=dev, **kw)
        for p, rows in facts.items():
            e.add_facts(p, rows)
        e.run()
        out[dev] = {p: e.tuples(p) for p in e.rels}
        if dev == "mps":
            assert getattr(e, "moves", 0) > 8 and getattr(e, "rekeys", 0) > 0 and e.device == e.main_device
    assert out["mps"] == out["cpu"]


def test_term_interning_is_consistent():
    """Terms are interned in sorted tables of packed arguments (arity 1-3, arguments that fit)
    or in a dict (the rest), a row at a time for a few rows, in bulk otherwise: every way, a
    term gets one id, found again by lookup, intern and compound_args, and decoded back."""
    import numpy as np
    from pdl.engine import Symbols
    from pdl.parser import Compound
    s = Symbols()
    a = s.intern("a")
    big = 1 << 40                                   # (too wide to pack: the dict)
    x = s.compound_ids("f", [np.array([2, 4, big]), np.array([a, a, 6])])
    y = s.compound_ids("f", [np.array([big, 2]), np.array([6, a])])
    assert x[2] == y[0] and x[0] == y[1]
    many = s.compound_ids("f", [np.arange(0, 2000, 2), np.full(1000, a)])   # (bulk)
    assert many[1] == x[0] and many[2] == x[1]
    assert s.intern(Compound("f", (1, "a"))) == x[0]
    assert s.lookup(Compound("f", (2, "a"))) == x[1] and s.lookup(Compound("f", (5000, "a"))) is None
    assert s.decode(int(x[2])) == Compound("f", (big >> 1, 3))
    assert (s.compound_ids("f", [np.array([2, 8000]), np.array([a, a])], insert=False) == [x[0], -1]).all()
    four = s.compound_ids("g", [np.array([1, 1]), np.array([5, 5]), np.array([9, 9]), np.array([0, 0])])
    assert four[0] == four[1] and s.decode(int(four[0])) == Compound("g", (s.decode(1), s.decode(5), s.decode(9), 0))
    ok, args = s.compound_args(x, "f", 2)
    assert ok.all() and list(args[0]) == [2, 4, big] and list(args[1]) == [a, a, 6]
    assert (s.compound_ids("f", [np.array([-1, 2]), np.array([a, a])]) == [-1, x[0]]).all()
    assert len(set(s.compound_ids("h", [np.arange(5000) * 2]).tolist())) == 5000   # (merges the recent part)
    assert len(s.strings) == len(s._fun)


def test_values_inside_terms_set_the_key_width():
    """An integer that occurs only inside a term, taken apart into a column, keeps all its
    bits (the key width counts the values inside terms, not just the number of terms)."""
    from pdl import Engine
    for v in (300, 1071, 10 ** 9):
        e = Engine(f"main(call(g, [{v}, 6])).\n"
                   "need(As) :- main(call(_, As)).\nneed(As) :- need([_ | As]).\n"
                   "head(A) :- need([A | _]).\n", device="cpu")
        e.run()
        assert e.tuples("head") == {(v,), (6,)}


@pytest.mark.skipif(not torch.backends.mps.is_available(), reason="needs MPS (whole-rule kernels)")
def test_type_tests_on_the_gpu():
    """A rule with a type test (integer/1: an operation the whole-rule kernels do not have)
    runs on MPS - on the tensor path - instead of failing to compile."""
    src = "v(1). v(x). v(f(2)).\nn(X) :- v(X), integer(X).\na(X) :- v(X), atom(X).\n"
    e = Engine(src, device="mps")
    e.run()
    assert e.tuples("n") == {(1,)} and e.tuples("a") == {("x",)}
