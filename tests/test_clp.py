"""Constrained columns (CLP over the integers, difference-bound matrices) against a grounding
oracle: the same program with every constrained variable ranging over a finite box [0, N],
evaluated by the ordinary engine. Each CLP rule gets the box as constraints too, so both
programs have the same meaning: the integer points of the zones must equal the ground tuples."""
import random

import pytest

from pdl import Engine, parse
from pdl.parser import Atom, Cmp, Const, Neg, ParseError, Rule, Var, constrained_vars
from test_engine import DEVICES

N = 9

CLP_PROGRAMS = {
    # one clock x = T - R (T: now, R: last reset); guards / invariants from the data
    "one_clock": """
        reach(L ; T, R) :- init(L), T = 0, R = 0.
        reach(L ; T2, R) :- reach(L ; T1, R), T2 >= T1, inv(L, C), T2 <= R + C.
        reach(L2 ; T, R2) :- reach(L1 ; T, R1), tr(L1, L2, G), T >= R1 + G, R2 = T.
        late(L) :- reach(L ; T, R), T >= R + 3.
        early(L) :- loc(L), \\+ late(L).""",
    "two_clocks": """
        reach(L ; T, R1, R2) :- init(L), T = 0, R1 = 0, R2 = 0.
        reach(L ; T2, R1, R2) :- reach(L ; T1, R1, R2), T2 >= T1, inv(L, C), T2 <= R1 + C, T2 <= R2 + C + 2.
        reach(L2 ; T, T, R2) :- reach(L1 ; T, R1, R2), tr(L1, L2, G), T >= R1 + G.
        reach(L2 ; T, R1, T) :- reach(L1 ; T, R1, R2), tr(L2, L1, G), T <= R2 + G.
        skew(L ; D) :- reach(L ; T, R1, R2), D is R1 + 0, R2 + 2 <= R1.""",
    "disequalities": """
        gap(A ; X) :- span(A, S, E), X >= S, X <= E, X =\\= S + 1.
        two(A, B ; X, Y) :- gap(A ; X), gap(B ; Y), X != Y, X <= Y + 2.
        hit(A) :- gap(A ; X), X != 3, X != 4.""",
    "intervals": """
        iv(A ; S, E) :- span(A, S0, E0), S >= S0, E <= E0, S + 1 <= E.
        overlap(A, B ; X) :- iv(A ; S1, E1), iv(B ; S2, E2), A != B, S1 <= X, X <= E1, S2 <= X, X <= E2.
        common(A, B) :- overlap(A, B ; X).""",
    "orders": """
        less(; X, Y) :- X + 1 <= Y.
        lt2(; X, Y) :- less(; X, Z), less(; Z, Y).
        within(A ; X) :- node(A), lt2(; A0, X), A0 = A, X <= A + 4.
        same(; X, X) :- node(A), X >= A, X <= A.""",
    "facts_and_constants": """
        f(a ; 3, 5).
        f(b ; 2, 2).
        g(K ; X, Y) :- f(K ; X, Y).
        g(K ; Y, X) :- f(K ; X, Y).
        h(K ; Z) :- g(K ; 3, Z).
        diag(K) :- g(K ; X, X).""",
    "recursive_gaps": """
        gap(; X, Y) :- edge(A, B), X = A, Y = B.
        gap(; X, Z) :- gap(; X, Y), edge(Y0, B), Y = Y0, Z <= B, Z >= Y.
        far(; X) :- gap(; X, Y), Y >= X + 4.""",
}


OCT_PROGRAMS = {
    "budgets": """
        alloc(P ; X, Y) :- budget(P, B), X >= 0, Y >= 0, X + Y <= B.
        rich(P) :- alloc(P ; X, Y), X + Y >= 6.
        lean(P ; X) :- alloc(P ; X, Y), Y >= X + 1, X + Y <= 4.""",
    "anti_diagonal": """
        line(; X, Y) :- 3 is X + Y.
        line(; X2, Y2) :- line(; X, Y), X2 is X + 1, Y2 is Y + 1.
        meet(; X) :- line(; X, Y), X = Y.
        cross(; X, Y) :- line(; X, Y), X + Y >= 6.""",
    "sum_chain": """
        s(; A, B) :- node(A0), A = A0, B >= 0, A + B <= 7.
        t(; A, C) :- s(; A, B), s(; B, C), A + C >= 4.
        u(N) :- node(N), t(; A, C), A = N, A + C <= 5.""",
}

FD_PROGRAMS = {
    "coloring": """
        col(N ; C) :- node(N), C <= 2.
        ok(A, B ; CA, CB) :- edge(A, B), col(A ; CA), col(B ; CB), CA != CB.
        forced(A, B) :- ok(A, B ; CA, CB), 1 is CA + CB.""",
    "linear": """
        lin(; X, Y) :- 7 is 2 * X + Y.
        gt(; X, Y) :- lin(; X, Y), 3 * X >= Y + 2.
        sol(; X) :- lin(; X, Y), X + 2 * Y =\\= 5.""",
    "counter": """
        step(; X) :- X = 0.
        step(; X2) :- step(; X), X2 is X + 3.
        skip(; X) :- step(; X), X != 3.""",
    "neq_join": """
        pick(K ; X) :- span(K, S, E), X >= S, X <= E.
        apart(A, B ; X, Y) :- pick(A ; X), pick(B ; Y), A != B, X != Y, X + Y <= 6.""",
}
N_FD = 5


def clp_edb(rng):
    locs = [f"l{i}" for i in range(4)]
    tr = {(rng.choice(locs), rng.choice(locs), rng.randrange(1, 4)) for _ in range(6)} | \
        {("l0", "l1", rng.randrange(1, 3)), ("l1", rng.choice(locs[2:]), rng.randrange(1, 3))}
    inv = {(l, rng.randrange(2, 6)) for l in locs}
    span = {(f"a{i}", s, min(N, s + rng.randrange(1, 5))) for i, s in enumerate(rng.sample(range(N), 4))}
    edge = {(a, b) for a, b in ((rng.randrange(N), rng.randrange(N)) for _ in range(6)) if a < b}
    return {"init": {("l0",)}, "loc": {(l,) for l in locs}, "tr": tr, "inv": inv, "span": span,
            "node": {(i,) for i in range(0, N, 3)}, "edge": edge}


def boxed(src, n):
    """The CLP program with 0 <= V <= n added for every constrained variable of every rule."""
    out = []
    for r in parse(src).rules:
        if not r.body:
            out.append(r)
            continue
        _, cv = constrained_vars(r)
        box = [Cmp(">=", Var(v), Const(0)) for v in sorted(cv)] + [Cmp("<=", Var(v), Const(n)) for v in sorted(cv)]
        out.append(Rule(r.head, list(r.body) + box))
    return "\n".join(str(r) for r in out)


def grounded(src, n):
    """The ground program: constrained arguments become ordinary columns, every constrained
    variable ranges over dom(0..n), constraints become filters."""
    out = [f"dom({i})." for i in range(n + 1)]

    def plain(a):
        return Atom(a.pred, a.args)

    for r in parse(src).rules:
        if not r.body:
            out.append(str(Rule(plain(r.head), [])))
            continue
        _, cv = constrained_vars(r)
        body = [Atom("dom", (Var(v),)) for v in sorted(cv)]
        for l in r.body:
            body.append(plain(l) if isinstance(l, Atom) else Neg(plain(l.atom)) if isinstance(l, Neg) else l)
        out.append(str(Rule(plain(r.head), body)))
    return "\n".join(out)


def fd_edb(rng, n=N_FD):
    return {"node": {(i,) for i in range(n + 1)},
            "edge": {(a, b) for a, b in ((rng.randrange(n + 1), rng.randrange(n + 1)) for _ in range(5)) if a != b},
            "span": {(f"k{i}", s, min(n, s + rng.randrange(0, 3))) for i, s in enumerate(rng.sample(range(n + 1), 3))}}


def ccheck(src, edb, device, n=N, **opts):
    dev, kw = (device, {}) if device in ("cpu", "mps", "cuda") else \
        ("mps", {"fused": False, "hybrid": False} if device == "mps-unfused" else {"resident": False, "hybrid": False})
    kw.update(opts)
    prog = parse(src)
    used = {l.pred if hasattr(l, "pred") else l.atom.pred for r in prog.rules for l in r.body if not hasattr(l, "op")}
    edb = {p: rows for p, rows in edb.items() if p in used}
    eng = Engine(boxed(src, n), device=dev, **kw)
    ref = Engine(grounded(src, n), device="cpu")
    for p, rows in edb.items():
        eng.add_facts(p, sorted(rows, key=repr))
        ref.add_facts(p, sorted(rows, key=repr))
    eng.run()
    ref.run()
    for p in {r.head.pred for r in prog.rules}:
        assert eng.solutions(p, 0, n) == ref.tuples(p), f"mismatch in {p}"
    return eng


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(CLP_PROGRAMS))
@pytest.mark.parametrize("seed", range(3))
def test_clp_programs(name, seed, device):
    ccheck(CLP_PROGRAMS[name], clp_edb(random.Random(seed)), device)


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(CLP_PROGRAMS) + sorted(OCT_PROGRAMS))
@pytest.mark.parametrize("seed", range(2))
def test_octagon_programs(name, seed, device):
    """Octagons contain difference bounds: every DBM program, plus sums of two variables."""
    src = CLP_PROGRAMS.get(name) or OCT_PROGRAMS[name]
    edb = clp_edb(random.Random(seed))
    edb["budget"] = {(f"p{i}", random.Random(seed + i).randrange(2, 9)) for i in range(3)}
    ccheck(src, edb, device, domain="oct")


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(FD_PROGRAMS) + ["orders", "facts_and_constants", "intervals"])
@pytest.mark.parametrize("seed", range(2))
def test_finite_domain_programs(name, seed, device):
    """Variables over {0..5}: coefficients and != are exact; the oracle grounds over the same range."""
    src = FD_PROGRAMS.get(name) or CLP_PROGRAMS[name]
    edb = fd_edb(random.Random(seed))
    edb["span"] = {(a, s, min(e, N_FD)) for a, s, e in edb["span"]}
    ccheck(src, edb, device, n=N_FD, domain="fd", fd_size=N_FD + 1)


@pytest.mark.parametrize("domain,bad", [
    ("dbm", "p(; X, Y) :- X + Y <= 3."),                 # a sum: not a difference
    ("oct", "p(; X, Y) :- 2 * X <= Y."),                 # a coefficient
    ("oct", "p(; X, Y, Z) :- X + Y + Z <= 3."),          # three variables
    ("fd", "p(; A, B, C, D, E, F, G) :- A + B + C + D + E + F + G <= 3."),   # 8^7 assignments
])
def test_domain_rejects(domain, bad):
    with pytest.raises(ValueError):
        Engine(bad, domain=domain).run()


def test_constrained_tuples_are_an_antichain():
    """No stored zone is entailed by another with the same ground key."""
    eng = ccheck(CLP_PROGRAMS["two_clocks"], clp_edb(random.Random(1)), "cpu")
    by_key = {}
    for g, M in eng.constraints("reach"):
        by_key.setdefault(g, []).append(M)
    for zs in by_key.values():
        for i, a in enumerate(zs):
            for j, b in enumerate(zs):
                assert i == j or not bool((a <= b).all())


def test_extrapolation_terminates_cyclic_automaton():
    """Without a box, times grow forever; widening (K = largest constant) ends the recursion,
    and every location the boxed program reaches is reached."""
    src = CLP_PROGRAMS["one_clock"]
    edb = {"init": {("l0",)}, "loc": {("l0",), ("l1",), ("l2",)},
           "tr": {("l0", "l1", 2), ("l1", "l2", 1), ("l2", "l0", 3)},
           "inv": {("l0", 4), ("l1", 3), ("l2", 5)}}
    eng = Engine(src)
    for p, rows in edb.items():
        eng.add_facts(p, sorted(rows))
    eng.run()
    assert {g for g, _ in eng.constraints("reach")} == {("l0",), ("l1",), ("l2",)}
    bounded = ccheck(src, edb, "cpu", n=12)
    assert {(x,) for x, *_ in bounded.solutions("reach", 0, 12)} <= {g for g, _ in eng.constraints("reach")}
    assert eng.tuples("late") == bounded.tuples("late")


@pytest.mark.parametrize("bad", [
    "p(; X, Y) :- q(; X, Y, Z), X is Y + Z.",          # three variables
    "p(; X) :- q(; X, Y), X <= 2 * Y.",               # a coefficient
    "p(; X) :- r(A), q(; X), \\+ q(; A).",               # negated constrained atom
    "p(A, sum(N)) :- q(A ; X), N = 1.",               # counting zone points: finite domains only
])
def test_rejected(bad):
    with pytest.raises((ValueError, ParseError)):
        Engine(bad).run()


def test_split_inferred_where_omitted():
    """An atom of a constrained predicate written without ';' gets its split (the constrained
    arguments are inferred, as clpfd would read them), and the constraint flows on: r(A)
    is constrained too."""
    e = Engine("q(1).\np(; X) :- q(A), X <= A.\nr(A) :- p(A).")
    assert e.clp["p"] == (0, 1) and e.clp["r"] == (0, 1)


@pytest.mark.parametrize("device", DEVICES)
def test_equal_constraints_are_stored_once(device):
    """Two rules deriving the same zone (and a third, smaller one): exactly one zone is kept —
    on MPS the entailment kernel breaks the tie between equals instead of a separate dedup."""
    dev, kw = (device, {}) if device in ("cpu", "mps", "cuda") else \
        ("mps", {"fused": False, "hybrid": False} if device == "mps-unfused" else {"resident": False, "hybrid": False})
    eng = Engine("""d(a ; X) :- X >= 1, X <= 3.
                    d(a ; X) :- X <= 3, X >= 1.
                    d(a ; X) :- X >= 2, X <= 3.
                    d(b ; X) :- X = 5.""", device=dev, **kw).run()
    assert sorted((g, M.tolist()) for g, M in eng.constraints("d")) == [(("a",), [[0, -1], [3, 0]]), (("b",), [[0, -5], [5, 0]])]
    if device == "mps":
        assert eng._metal_clp


@pytest.mark.parametrize("device", DEVICES)
def test_a_value_bound_by_a_builtin_is_checked_against_the_constraint(device):
    """between/3 binds T and R as a relation would: the constraint of at/3 is checked against
    them (it was not: every pair came out), alone or mixed with a relation's binding."""
    from pathlib import Path
    timed = (Path(__file__).resolve().parents[1] / "examples" / "tour" / "13_timed" / "13_timed.lp").read_text()
    dev, kw = (device, {}) if device in ("cpu", "mps", "cuda") else \
        ("mps", {"fused": False, "hybrid": False} if device == "mps-unfused" else {"resident": False, "hybrid": False})
    e = Engine(timed + """
        v(X) :- between(0, 7, X).
        by_relation(S, T, R) :- v(T), v(R), at(S, T, R).
        by_between(S, T, R) :- between(0, 7, T), between(0, 7, R), at(S, T, R).
        mixed(S, T, R) :- v(T), between(0, 7, R), at(S, T, R).
        later(S, T) :- between(0, 7, T), T > 2, at(S, T, 1).
    """, device=dev, **kw)
    e.run()
    ref = e.tuples("by_relation")
    assert len(ref) == 33 and e.tuples("by_between") == ref and e.tuples("mixed") == ref
    assert e.tuples("later") == {(s, t) for s, t, r in ref if t > 2 and r == 1}
    _, constrained = constrained_vars(parse("p(S, T) :- between(0, 7, T), q(S ; T).").rules[0])
    assert constrained == set()   # (T is a value between gives: ground)
