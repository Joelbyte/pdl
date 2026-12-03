"""Constraint magic: calls of constrained predicates carry a constraint on their constrained
arguments, pushed into the recursion (pdl/magic.py). Checked against complete evaluation:
for terminating programs a call's answers are exactly the complete answers that match its
bound arguments and are consistent with its constraint - compared on integer points."""
import itertools
import random

import pytest

from pdl.engine import Engine
from pdl.magic import Demand, transform
from pdl.parser import Compound, NIL, ParseError, parse
from test_clp import CLP_PROGRAMS, FD_PROGRAMS, N, N_FD, OCT_PROGRAMS, boxed, clp_edb, fd_edb


def points(answer_c, k, n, fd):
    """Integer points in [0, n]^k of one answer's constraint (bounds, or fd assignments)."""
    if fd:
        return {tuple(p) for p in answer_c}
    return {p for p in itertools.product(range(n + 1), repeat=k)
            if all(sum(a * x for a, x in zip(cf, p)) <= c for cf, c in answer_c)}


def in_box(p, box):
    return all(sum(a * x for a, x in zip(cf, p)) <= c for cf, c in box)


def random_box(rng, k, n):
    box = []
    for i in range(k):
        if rng.random() < 0.6:
            box.append(([1 if j == i else 0 for j in range(k)], rng.randrange(n + 1)))       # Y_i <= hi
        if rng.random() < 0.4:
            box.append(([-1 if j == i else 0 for j in range(k)], -rng.randrange(n // 2 + 1)))  # Y_i >= lo
    return box


CASES = [(name, src, "dbm", clp_edb, N) for name, src in CLP_PROGRAMS.items()] + \
        [(name, src, "oct", clp_edb, N) for name, src in OCT_PROGRAMS.items() if name != "budgets"] + \
        [("budgets", OCT_PROGRAMS["budgets"], "oct",
          lambda rng: {"budget": {(f"p{i}", rng.randrange(2, 8)) for i in range(3)}}, N)] + \
        [(name, src, "fd", fd_edb, N_FD) for name, src in FD_PROGRAMS.items()]


@pytest.mark.parametrize("name,src,domain,edb_of,n", CASES, ids=[c[0] for c in CASES])
def test_calls_agree_with_complete_evaluation(name, src, domain, edb_of, n):
    rng = random.Random(name)
    text = boxed(src, n)
    prog = parse(text)
    edb = edb_of(rng)
    used = {l.pred for r in prog.rules for l in r.body if hasattr(l, "pred")}

    def make(p):
        e = Engine(p, device="cpu", domain=domain, **({"fd_size": n + 1} if domain == "fd" else {}))
        for pred, rows in edb.items():
            if pred in used:
                e.add_facts(pred, sorted(rows, key=repr))
        return e

    full = make(prog).run()
    d = Demand(prog, make)
    fd = domain == "fd"
    for p, (m, k) in sorted(full.clp.items()):
        if p in full.wclp or p not in {r.head.pred for r in prog.rules if r.body}:
            continue
        sols = full.solutions(p, 0, n)
        keys = sorted({s[:m] for s in sols}, key=repr)
        for _ in range(6):
            g = list(rng.choice(keys)) if keys and m else [None] * m
            g = [v if rng.random() < 0.6 else None for v in g]
            box = random_box(rng, k, n)
            want = {s for s in sols if all(v is None or v == x for v, x in zip(g, s[:m])) and in_box(s[m:], box)}
            got = set()
            for ground, c in d.answers(p, [g], [box])[0]:
                assert all(v is None or v == x for v, x in zip(g, ground))
                pts = {q for q in points(c, k, n, fd) if in_box(q, box)}
                assert pts, f"{p}{tuple(g)} {box}: an answer inconsistent with the call"
                got |= {tuple(ground) + q for q in pts}
            assert got == want, (p, g, box)


WORDS = """
    letter(a). letter(b).
    word([] ; N) :- N = 0.
    word([C|W] ; N) :- word(W ; M), letter(C), N is M + 1.
"""


def lst(*xs):
    t = NIL
    for x in reversed(xs):
        t = Compound("[|]", (x, t))
    return t


def engine(prog, **kw):
    return Engine(prog, device="cpu", **kw)


def test_a_constraint_bounds_the_recursion():
    prog = parse(WORDS)
    with pytest.raises(RuntimeError, match="keep growing"):   # infinitely many words
        Engine(prog, device="cpu", max_iterations=8).run()
    t = transform(prog, "word", "fc")
    assert "m__word__fc(; M) :- m__word__fc(; N), N is (M + 1)." in map(str, t.program.rules)
    d = Demand(prog, engine)
    ans = d.answers("word", [[None]], [[([1], 3)]])[0]                       # N =< 3
    assert len(ans) == 1 + 2 + 4 + 8
    for (w,), c in ans:
        assert sorted(c) == sorted([[[1], len(w)], [[-1], -len(w)]])        # N = length, exactly
    ans = d.answers("word", [[None]], [[([1], 2), ([-1], -2)]])[0]          # N = 2
    assert sorted(w for (w,), _ in ans) == [["a", "a"], ["a", "b"], ["b", "a"], ["b", "b"]]


def test_bound_arguments_and_constraints_together():
    d = Demand(parse(WORDS), lambda p: engine(p, clp_bound=8))
    (ans,) = d.answers("word", [[lst("a", "b", "a")]], [[]])
    assert ans == [[[["a", "b", "a"]], [[[1], 3], [[-1], -3]]]]
    assert d.answers("word", [[lst("a", "b", "a")]], [[([1], 2)]]) == [[]]   # N =< 2: none


def test_counter_and_a_growing_widening_bound():
    prog = parse("n(; X) :- X = 0.  n(; Y) :- n(; X), Y is X + 1.")
    d = Demand(prog, engine)
    (a,) = d.answers("n", [[]], [[([1], 4), ([-1], -2)]])          # 2 =< X =< 4
    assert sorted(c[0][1] for _, c in a) == [2, 3, 4]
    (a,) = d.answers("n", [[]], [[([1], 9), ([-1], -7)]])          # constants beyond the first K
    assert sorted(c[0][1] for _, c in a) == [7, 8, 9]
    plan = d.plans[("n", "c")]
    assert plan["e"].last_update["mode"].startswith("full (constants beyond")


def test_constrained_variables_stay_out_of_terms():
    with pytest.raises(ParseError, match="occur in a term"):    # a term built from a constrained X
        parse("p(T ; X) :- r(; X), T = f(X).")
    with pytest.raises(ValueError, match="is a term"):
        Engine(parse("p(; f(X)) :- r(; X)."), device="cpu")
    # (taking apart a ground term binds a ground value, which a constrained argument may take)
    Engine(parse("p(; X) :- r(; Y), s(T), T = g(Y), X = Y."), device="cpu")
    Engine(parse("p(K ; X) :- q(K), r(; X), K = f(X)."), device="cpu")


def test_what_stays_complete():
    prog = parse("""
        q(K ; X) :- e(K, X0), X = X0.
        bad(K) :- e(K, _), \\+ q(K ; 1).
    """.replace("\\+ q(K ; 1)", "\\+ r(K)") + "r(K) :- q(K ; X), X >= 2.")
    t = transform(prog, "q", "fc")
    assert "q" in t.full and not t.on_demand          # r is negated and depends on q


# ---------------------------------------------------------------- from Prolog
janus_swi = pytest.importorskip("janus_swi")
from pdl import swi  # noqa: E402

CLAUSES = r"""[ letter(a), letter(b),
               (word([] ; N) :- N #= 0),
               (word([C|W] ; N) :- word(W ; M), letter(C), N #= M + 1),
               (n((;), X) :- X #= 0),
               (n((;), Y) :- n((;), X), Y #= X + 1) ]"""


@pytest.fixture(scope="module")
def pl():
    janus = swi.init_prolog()
    janus.query_once("use_module(library(gpu)), use_module(library(clpfd))")
    janus.query_once("term_string(_R, S), gpu_program(cm:words, [_R], [demand(true), clp_bound(8)])",
                     {"S": CLAUSES})
    return janus


def test_translation(pl):
    t = pl.query_once("term_string(_R, S), gpu_datalog(_R, T)", {"S": CLAUSES})["T"]
    assert "word([] ; V0) :- V0 = 0." in t
    assert "n(; V0) :- n(; V1), V0 is (V1 + 1)." in t


def test_calls_from_prolog(pl):
    q = pl.query_once
    assert q("findall(_W, (_N #=< 2, cm:word(_W, _N)), _L), length(_L, Len)")["Len"] == 7
    assert q("findall(_W, (_N in 2..3, cm:word(_W, _N)), _L), length(_L, Len)")["Len"] == 12
    assert q("findall(_N, cm:word([a, b, a], _N), L)")["L"] == [3]
    assert q("findall(_X, (_X in 3..6, cm:n(_X)), L)")["L"] == [3, 4, 5, 6]
    # (cm:word(W, N), N #=< 2 would not terminate: the constraint must be there at the call)


def test_complete_mode_filters_by_the_call(pl):
    q = pl.query_once
    q("""term_string(_R, S), gpu_program(cm:spans, [_R])""",
      {"S": "[ (iv(K ; X) :- span(K, L, H), X #>= L, X #=< H), span(a, 1, 3), span(b, 5, 8) ]"})
    assert q("findall(_K, (_X #> 4, cm:iv(_K, _X)), L)")["L"] == ["b"]
    assert sorted(q("findall(_K, cm:iv(_K, _X), L)")["L"]) == ["a", "b"]
