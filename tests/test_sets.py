"""Finite sets as values (bitmask integers): {X}, {A..B}, \\/ /\\ \\, card, in / notin / subset —
on every evaluation path, against the reference evaluator."""
import random

import pytest

from pdl import Engine, parse
from pdl.parser import ParseError
from test_engine import DEVICES, check

SET_PROGRAMS = {
    # Held–Karp: cheapest path from 0 visiting exactly the set S, ending in V
    "held_karp": r"""
        hp({0}, 0, min(C)) :- start(_), C = 0.
        hp(S2, W, min(C)) :- hp(S, V, C0), e(V, W, D), W notin S, S2 is S \/ {W}, C is C0 + D.
        tour(min(C)) :- n(N), hp(S, V, C0), S is {0..N - 1}, e(V, 0, D), C is C0 + D.""",
    # Hamiltonian paths (existence, plain Datalog) and their count (counting semiring)
    "hamiltonian": r"""
        hp(V1, V) :- node(V), V1 is {V}.
        hp(S2, W) :- hp(S, V), e(V, W, _), W notin S, S2 is S \/ {W}.
        ham(V) :- n(N), hp(S, V), N is card(S).
        ways(V1, V, sum(K)) :- node(V), K = 1, V1 is {V}.
        ways(S2, W, sum(K)) :- ways(S, V, K), e(V, W, _), W notin S, S2 is S \/ {W}.""",
    # set operators and comparisons on ground data
    "operators": r"""
        u(A, B, U) :- s(A), s(B), U is A \/ B.
        i(A, B, I) :- s(A), s(B), I is A /\ B, I != {}.
        d(A, B, D) :- s(A), s(B), D is A \ B.
        sub(A, B) :- s(A), s(B), A subset B, A != B.
        mem(X, A) :- el(X), s(A), X in A.
        out(X, A) :- el(X), s(A), X notin A, card(A) >= 2.
        rng(A, B, R) :- el(A), el(B), R is {A..B}.
        big(A) :- s(A), {1, 3} subset A.
        md(A, B, Q, R) :- el(A), el(B), Q is A div B, R is A mod B.
        hx(V1, V2) :- el(A), V1 is A + 1, V2 is A mod 3.
        ext(A, L, H) :- s(A), L is min(A), H is max(A).
        mm(A, B, M) :- el(A), el(B), A < B, M is min(A, B) + max(A, B).""",
    # all cliques, each built once in increasing vertex order (one set column)
    "cliques": r"""
        cl(S) :- el(V), S is {V}.
        cl(S2) :- cl(S), nbr(W, N), W > max(S), S subset N, S2 is S \/ {W}.
        omega(max(C)) :- cl(S), C is card(S).""",
    # max independent set, bandwidth w: S = the chosen ones among the last w vertices, as
    # offsets (bit d: vertex I - d); nb(I, N): offsets of I's earlier neighbours
    "window_mis": r"""
        mis(0, {}, max(K)) :- start(_), K = 0.
        mis(I, S2, max(K)) :- mis(I0, S, K), nb(I, _), I0 is I - 1, w(W), S2 is (S * 2) /\ {1..W - 1}.
        mis(I, S2, max(K)) :- mis(I0, S, K0), nb(I, N), I0 is I - 1, w(W), S1 is (S * 2) /\ {1..W - 1},
                              S1 /\ N #= {}, S2 is S1 \/ {0}, K is K0 + 1.
        best(max(K)) :- n(N), mis(N, _, K).""",
    # set cover: fewest sets covering a set (min over covered sets, a DP over subsets)
    "set_cover": r"""
        cov({}, min(K)) :- start(_), K = 0.
        cov(C2, min(K)) :- cov(C, K0), fam(_, F), C2 is C \/ F, C2 != C, K is K0 + 1.
        best(min(K)) :- n(N), cov(C, K), C is {0..N - 1}.""",
}


def set_edb(rng, n=6):
    e = {(a, b, rng.randrange(1, 20)) for a in range(n) for b in range(n) if a != b and rng.random() < 0.6}
    sets = {rng.randrange(1 << n) for _ in range(8)}
    nb = {(i, sum(1 << d for d in range(1, 4) if i - d >= 1 and rng.random() < 0.5)) for i in range(1, 3 * n + 1)}
    adj = [0] * n
    for a in range(n):
        for b in range(a + 1, n):
            if rng.random() < 0.6:
                adj[a] |= 1 << b
                adj[b] |= 1 << a
    return {"nbr": set(enumerate(adj)), "start": {(0,)}, "w": {(4,)}, "nb": nb, "n": {(n,)}, "node": {(v,) for v in range(n)}, "e": e,
            "s": {(x,) for x in sets}, "el": {(x,) for x in range(n)},
            "fam": {(i, x) for i, x in enumerate(sorted(sets))}}


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(SET_PROGRAMS))
@pytest.mark.parametrize("seed", range(3))
def test_set_programs(name, seed, device):
    check(SET_PROGRAMS[name], set_edb(random.Random(seed)), device)


def test_constant_sets_in_facts_and_round_trip():
    p = parse(r"""
        f({1, 2}, {}, {0..3}).
        g(S2) :- f(S, _, _), X = 5, S2 is S \/ {X}, 2 in S2, {1, 5} subset S2, 3 is card(S2).""")
    assert p.rules[0].head.args[0].value == 0b110 and p.rules[0].head.args[2].value == 0b1111
    r = p.rules[1]
    assert parse(str(r)).rules[0] == r


def test_set_parse_errors():
    with pytest.raises(ParseError):
        parse("f(X) :- g({X}).")      # a set in a body atom's argument must be constant
    with pytest.raises(ParseError):
        parse("f({61}).")             # elements are 0..60


@pytest.mark.parametrize("device", DEVICES)
def test_out_of_range_elements_fail(device):
    """{X} with X > 60 and {A..B} with B > 60 fail (no binding), as a negative element does."""
    check(r"""
        a(S) :- x(X), S is {X}.
        b(S) :- x(A), x(B), A <= B, S is {A..B}.
        c(X) :- x(X), X in {0..60}.""", {"x": {(0,), (5,), (60,), (61,), (100,)}}, device)


def test_held_karp_is_resident():
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    eng = Engine(SET_PROGRAMS["held_karp"], device="mps")
    for p, rows in set_edb(random.Random(1), n=9).items():
        eng.add_facts(p, sorted(rows))
    eng.run()
    assert eng.resident_strata == len(eng.stats)


WIDE = r"""
    cl(S, V) :- node(V), S is {V}.
    cl(S2, W) :- cl(S, V), nbr(W, N), W > V, S subset N, S2 is S \/ {W}.
    size(S, K) :- cl(S, _), K is card(S).
    big(K, V) :- cl(S, V), K is card(S), K >= 3."""


def wide_edb(rng, n):
    adj = [0] * n
    for a in range(n):
        for b in range(a + 1, n):
            if rng.random() < 0.5:
                adj[a] |= 1 << b
                adj[b] |= 1 << a
    return {"node": {(v,) for v in range(n)}, "nbr": set(enumerate(adj))}


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("n", [20, 45, 60])
def test_sets_next_to_small_columns(n, device):
    """A set over up to 60 elements (61 bits) beside a small column: the GPU-resident loop
    gives each column its own width (one 63-bit key); the tensor path ranks the wide column."""
    check(WIDE, wide_edb(random.Random(n), n), device)


def test_wide_sets_are_resident():
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    eng = Engine(WIDE, device="mps")
    for p, rows in wide_edb(random.Random(1), 50).items():
        eng.add_facts(p, sorted(rows))
    eng.run()
    assert eng.resident_strata == len(eng.stats)


def test_relayout_when_a_host_stratum_widens_a_column():
    """A relation derived outside the GPU-resident loop (here: by a counting stratum's sum,
    then copied) with values wider than the layout predicted: the run starts over with wider
    columns, and the answer is unchanged."""
    if "mps" not in DEVICES:
        pytest.skip("needs MPS")
    src = r"""
        w(I, sum(N)) :- item(I, N).
        big(I, M) :- w(I, N), M is N * 1000003.
        r(J, M) :- big(I, M), next(I, J).
        r(J, M) :- r(I, M), next(I, J)."""
    edb = {"item": {(i, i + 1) for i in range(5)}, "next": {(i, i + 1) for i in range(30)}}
    check(src, edb, "mps")
