"""Body aggregates op(T : literals) — semiring sums (sum / min / max) inside rule bodies, mixed
with other semirings and recursion — on every evaluation path, against the reference
evaluator and against the same programs written with explicit auxiliary predicates."""
import random

import pytest

from pdl import Engine, parse
from pdl.parser import ParseError
from test_engine import DEVICES, check

PROGRAMS = {
    # all-pairs shortest paths as one rule per alternative, the inner ⊕ over the middle node
    "tropical_recursive": """
        sp(X, Y, min(D)) :- e(X, Y, D).
        sp(X, Y, min(D)) :- node(X), D is min(D1 + D2 : sp(X, Z, D1), e(Z, Y, D2)).""",
    # a sum-product query: ⊕_y a ⊗ b, then a max over a sum (two semirings in one rule)
    "sum_product": """
        two(X, Z, sum(N)) :- node(X), node(Z), N is sum(W1 * W2 : e(X, Y, W1), e(Y, Z, W2)).
        heavy(X, max(S)) :- node(X), S is sum(W : e(X, Y, W)).
        light(min(S)) :- node(X), S is sum(W : e(X, Y, W)).""",
    # counts in comparisons and arithmetic, two aggregates in one rule, nesting
    "counts": """
        deg(X, D) :- node(X), D is sum(1 : e(X, _, _)).
        hub(X) :- node(X), sum(1 : e(X, _, _)) >= 3.
        balance(X, B) :- node(X), O is sum(1 : e(X, _, _)), I is sum(1 : e(_, X, _)), B is O + 2 * I.
        best2(X, M) :- node(X), M is max(S : e(X, Y, _), S is sum(W : e(Y, Z, W))).""",
    # recursive counting through a body aggregate (the counting semiring)
    "counting_recursive": """
        walks(X, Y, sum(N)) :- d(X, Y), N = 1.
        walks(X, Z, sum(N)) :- node(X), node(Z), N is sum(N1 : walks(X, Y, N1), d(Y, Z)).""",
    # min of a sum of mins (mixing in one rule, through strata)
    "nested_semirings": """
        sp(X, Y, min(D)) :- e(X, Y, D).
        sp(X, Y, min(D)) :- sp(X, Z, D1), e(Z, Y, D2), D is D1 + D2.
        far(X, max(T)) :- node(X), T is sum(D : sp(X, Y, D)).
        radius(min(R)) :- node(X), R is max(D : sp(X, Y, D)).""",
}


def edb(rng, n=9, m=22):
    e = {(rng.randrange(n), rng.randrange(n), rng.randrange(1, 9)) for _ in range(m)}
    order = list(range(n))
    rng.shuffle(order)
    d = {(a, b) for (a, b, _) in e if order.index(a) < order.index(b)}  # a DAG: finite counts
    return {"node": {(v,) for v in range(n)}, "e": e, "d": d}


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(PROGRAMS))
@pytest.mark.parametrize("seed", range(3))
def test_body_aggregates(name, seed, device):
    check(PROGRAMS[name], edb(random.Random(seed)), device)


def test_same_as_explicit_auxiliary_predicates():
    rng = random.Random(5)
    facts = edb(rng)
    sugar = PROGRAMS["sum_product"]
    explicit = """
        aux(X, Z, sum(N)) :- e(X, Y, W1), e(Y, Z, W2), N is W1 * W2.
        two(X, Z, sum(N)) :- node(X), node(Z), aux(X, Z, N).
        out(X, sum(W)) :- e(X, Y, W).
        heavy(X, max(S)) :- node(X), out(X, S).
        light(min(S)) :- node(X), out(X, S)."""
    res = []
    for src in (sugar, explicit):
        eng = Engine(src, device="cpu")
        for p, rows in facts.items():
            if p in eng.arity:
                eng.add_facts(p, sorted(rows))
        eng.run()
        res.append({p: eng.tuples(p) for p in ("two", "heavy", "light")})
    assert res[0] == res[1]


def test_against_python():
    rng = random.Random(7)
    facts = edb(rng)
    eng = Engine(PROGRAMS["counts"], device="cpu")
    for p, rows in facts.items():
        if p in eng.arity:
            eng.add_facts(p, sorted(rows))
    eng.run()
    e = facts["e"]
    out = {x: sum(1 for a, _, _ in e if a == x) for x in range(9)}
    assert eng.tuples("deg") == {(x, c) for x, c in out.items() if c}  # an empty sum: no tuple
    assert eng.tuples("hub") == {(x,) for x, c in out.items() if c >= 3}


def test_grouping_and_desugaring():
    p = parse("t(X, A, B) :- n(X), A is sum(W : e(X, Y, W)), B is min(W : e(Y, X, W)).")
    heads = {r.head.pred: r.head for r in p.rules}
    # X occurs outside: the group; Y and W are local to each aggregate
    assert [a.name if hasattr(a, "name") else a.op for a in heads["t__agg0"].args] == ["X", "sum"]
    assert [a.name if hasattr(a, "name") else a.op for a in heads["t__agg1"].args] == ["X", "min"]
    for r in p.rules:  # printed rules parse back
        assert str(parse(str(r)).rules[0]) == str(r)


def test_unsafe_body_aggregate():
    with pytest.raises(ParseError):
        parse("t(X, S) :- S is sum(W : e(Y, Z, W)).")  # X is not bound
