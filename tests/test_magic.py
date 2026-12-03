"""Demand-driven evaluation (magic sets, pdl/magic.py): the answers to calls with bound
arguments equal the matching tuples of the complete model, for every program of the suite,
random stratified programs, aggregated and counting predicates, and body aggregates; seeds
added in later rounds are evaluated incrementally."""
import random

import pytest

from pdl import Engine, parse
from pdl.magic import Demand, transform
from test_body_aggregates import PROGRAMS as AGG_PROGRAMS, edb as agg_edb
from test_engine import DEVICES, PROGRAMS, random_edb, random_program

DEVS = [d for d in DEVICES if d in ("cpu", "mps")]
SEMIRING = {
    "shortest": """
        sp(X, Y, min(D)) :- e(X, Y, D).
        sp(X, Z, min(D)) :- sp(X, Y, D1), e(Y, Z, D2), D is D1 + D2.
        far(X, max(D)) :- sp(X, _, D).""",
    "counting": """
        walks(X, Y, sum(N)) :- d(X, Y), N = 1.
        walks(X, Z, sum(N)) :- walks(X, Y, N), d(Y, Z).""",
}


def engine_factory(facts, device):
    def make(program):
        e = Engine(program, device=device)
        for p, rows in facts.items():
            if p in e.arity:
                e.add_facts(p, sorted(rows, key=repr))
        return e
    return make


def complete(src, facts, device):
    e = engine_factory(facts, device)(parse(src))
    e.run()
    return e


def check_demand(src, facts, device, rng, calls=6):
    full = complete(src, facts, device)
    d = Demand(src, engine_factory(facts, device))
    preds = sorted({r.head.pred for r in parse(src).rules if r.body and "__" not in r.head.pred})
    consts = sorted({v for rows in facts.values() for row in rows for v in row}, key=repr)
    for _round in range(2):  # (the second round adds seeds incrementally)
        for p in preds:
            ar = full.arity[p]
            pats = []
            for _ in range(calls):
                pat = [rng.choice(consts) if rng.random() < 0.5 else None for _ in range(ar)]
                pats.append(pat)
            got = d.answers(p, pats)
            for pat, ans in zip(pats, got):
                want = {t for t in full.tuples(p) if all(v is None or v == x for v, x in zip(pat, t))}
                assert {tuple(a) for a in ans} == want, (p, pat)
    return d


@pytest.mark.parametrize("device", DEVS)
@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_program_suite(name, device):
    rng = random.Random(1)
    check_demand(PROGRAMS[name], random_edb(rng, n=16, m=30), device, rng)


@pytest.mark.parametrize("device", DEVS)
@pytest.mark.parametrize("seed", range(20))
def test_random_programs(seed, device):
    rng = random.Random(3000 + seed)
    src = random_program(rng)
    facts = {"e": {(rng.randrange(8), rng.randrange(8)) for _ in range(14)},
             "f": {(rng.randrange(8), rng.randrange(8)) for _ in range(10)},
             "g": {(rng.randrange(8),) for _ in range(4)}}
    check_demand(src, facts, device, rng)


@pytest.mark.parametrize("device", DEVS)
@pytest.mark.parametrize("name", sorted(SEMIRING) + sorted(AGG_PROGRAMS))
def test_semirings_and_body_aggregates(name, device):
    rng = random.Random(5)
    src = SEMIRING.get(name) or AGG_PROGRAMS[name]
    check_demand(src, agg_edb(rng), device, rng)


def test_demand_is_partial_and_incremental():
    """path(0, Y) on two disjoint chains: only the demanded chain is derived; a later call
    adds a seed and updates the same engine."""
    src = "path(X, Y) :- edge(X, Y).\npath(X, Z) :- path(X, Y), edge(Y, Z)."
    facts = {"edge": {(i, i + 1) for i in range(0, 20)} | {(i, i + 1) for i in range(100, 140)}}
    d = Demand(src, engine_factory(facts, "cpu"))
    (ans,) = d.answers("path", [[0, None]])
    assert sorted(a[1] for a in ans) == list(range(1, 21))
    e = d.plans[("path", "bf")]["e"]
    assert e.size("path__bf") == 20  # not the 20·21/2 + 40·41/2 pairs of the complete closure
    d.answers("path", [[100, None]])
    assert e.size("path__bf") == 60 and d.stats["engines"] == 1 and d.stats["rounds"] == 2
    assert e.last_update["mode"] == "incremental"


def test_transform_keeps_negated_predicates_complete():
    t = transform(parse(PROGRAMS["negation_consts_repeats"]), "unreach", "b")
    assert t.on_demand and "from0" in t.full and "path" in t.full and "node" not in t.full
