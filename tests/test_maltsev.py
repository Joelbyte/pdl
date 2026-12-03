"""examples/algebra/04_maltsev/maltsev.pl: deciding strong Maltsev conditions (PLATO Datalog builds the
indicator CSP, Prolog's CLP(FD) searches). Existence is compared with a clingo
guess-and-check encoding of the same question; every witness is checked directly."""
import itertools
import os
import random
import shutil
import subprocess

import pytest

janus_swi = pytest.importorskip("janus_swi")
from pdl import swi  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(HERE, "..", "examples", "algebra", "04_maltsev", "maltsev.pl")

# the identities of maltsev.pl's conditions: (symbols, identities over variable names);
# a side is (symbol, variables) or a variable
CONDITIONS = {
    "minority": ({"m": 3}, [(("m", "xxy"), "y"), (("m", "xyx"), "y"), (("m", "yxx"), "y")]),
    "majority": ({"m": 3}, [(("m", "xxy"), "x"), (("m", "xyx"), "x"), (("m", "yxx"), "x")]),
    "maltsev": ({"p": 3}, [(("p", "xxy"), "y"), (("p", "yxx"), "y")]),
    "siggers": ({"s": 4}, [(("s", "area"), ("s", "rare")), (("s", "xxxx"), "x")]),
    "wnu3": ({"w": 3}, [(("w", "xxy"), ("w", "xyx")), (("w", "xyx"), ("w", "yxx")), (("w", "xxx"), "x")]),
    "jonsson2": ({"j0": 3, "j1": 3, "j2": 3},
                 [(("j0", "xyz"), "x"), (("j2", "xyz"), "z"), (("j0", "xyx"), "x"), (("j1", "xyx"), "x"),
                  (("j2", "xyx"), "x"), (("j0", "xxz"), ("j1", "xxz")), (("j1", "xzz"), ("j2", "xzz"))]),
}


@pytest.fixture(scope="module")
def pl():
    janus = swi.init_prolog()
    janus.consult(EX)
    return janus


def instances(identity, D):
    (lhs, rhs) = identity
    vs = sorted(set(lhs[1]) | (set(rhs[1]) if isinstance(rhs, tuple) else {rhs}))
    for vals in itertools.product(range(D), repeat=len(vs)):
        env = dict(zip(vs, vals))
        side = lambda t: (t[0], tuple(env[c] for c in t[1])) if isinstance(t, tuple) else env[t]  # noqa: E731
        yield side(lhs), side(rhs)


def check_witness(cond, D, rels, witness):
    syms, ids = CONDITIONS[cond]
    f = {(s, tuple(a)): v for s, a, v in witness}
    assert len(f) == sum(D ** n for n in syms.values())
    for idt in ids:
        for l, r in instances(idt, D):
            assert f[l] == (f[r] if isinstance(r, tuple) else r)
    for R in rels:
        Rs = {tuple(t) for t in R}
        for s, n in syms.items():
            for rows in itertools.product(R, repeat=n):
                assert tuple(f[s, tuple(row[j] for row in rows)] for j in range(len(R[0]))) in Rs


def clingo_exists(cond, D, rels):
    syms, ids = CONDITIONS[cond]
    lines = [f"d(0..{D - 1})."]
    for s, n in syms.items():
        args = ",".join(f"A{i}" for i in range(n))
        lines.append(f"1 {{ f({s},{args},V) : d(V) }} 1 :- " + ", ".join(f"d(A{i})" for i in range(n)) + ".")
    for idt in ids:
        for l, r in instances(idt, D):
            fl = f"f({l[0]},{','.join(map(str, l[1]))},V)"
            if isinstance(r, tuple):
                fr = f"f({r[0]},{','.join(map(str, r[1]))},V)"
                lines.append(f":- {fl}, not {fr}.")
            else:
                lines.append(f":- not {fl.replace('V', str(r))}.")
    for i, R in enumerate(rels):
        k = len(R[0])
        lines += [f"r{i}({','.join(map(str, t))})." for t in R]
        for s, n in syms.items():
            atoms = [f"r{i}({','.join(f'A{a}_{j}' for j in range(k))})" for a in range(n)]
            fs = [f"f({s},{','.join(f'A{a}_{j}' for a in range(n))},Y{j})" for j in range(k)]
            lines.append(":- " + ", ".join(atoms + fs) + f", not r{i}({','.join(f'Y{j}' for j in range(k))}).")
    out = subprocess.run(["clingo", "-n", "1", "-q"], input="\n".join(lines), capture_output=True, text=True).stdout
    return "UNSATISFIABLE" not in out


def random_structure(rng, D):
    k = rng.choice([2, 2, 3])
    all_t = list(itertools.product(range(D), repeat=k))
    R = sorted(rng.sample(all_t, rng.randint(2, max(2, len(all_t) // 2))))
    return [[list(t) for t in R]]


@pytest.mark.skipif(shutil.which("clingo") is None, reason="clingo not installed")
@pytest.mark.parametrize("cond", sorted(CONDITIONS))
@pytest.mark.parametrize("seed", range(6))
def test_against_clingo(pl, cond, seed):
    rng = random.Random(seed * 31 + len(cond))
    D = 2 if cond == "siggers" and seed % 2 else rng.choice([2, 3])
    rels = random_structure(rng, D)
    r = pl.query_once("has_polymorphism(C, D, R, W)", {"C": cond, "D": D, "R": rels})
    assert r["truth"] == clingo_exists(cond, D, rels)
    if r["truth"]:
        check_witness(cond, D, rels, r["W"])


def test_known_cases(pl):
    k3 = [[a, b] for a in range(3) for b in range(3) if a != b]
    le = [[0, 0], [0, 1], [1, 1]]
    cases = [("minority", 3, [[[0, 1], [1, 2], [2, 0]]], True), ("minority", 3, [k3], False),
             ("majority", 2, [le], True), ("maltsev", 2, [le], False),
             ("maltsev", 2, [[[0, 0, 0], [0, 1, 1], [1, 0, 1], [1, 1, 0]]], True),
             ("siggers", 3, [k3], False), ("siggers", 2, [le], True), ("wnu3", 3, [k3], False),
             ("jonsson2", 2, [le], True)]
    for cond, D, rels, want in cases:
        r = pl.query_once("has_polymorphism(C, D, R, W)", {"C": cond, "D": D, "R": rels})
        assert r["truth"] == want, cond
        if want:
            check_witness(cond, D, rels, r["W"])
