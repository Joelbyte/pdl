"""The manual's example programs: the files of examples/lp, the same model on every device,
equal to examples/lp/expected.json; and the lines of the tour's lessons the manual prints
(marked `% @manual NAME model ...`, docs/build.py), run alone on the CPU, their models equal to
tests/snippet_models.json. The key answers are recomputed independently."""
import importlib.util
import itertools
import json
import os

import pytest

from pdl import cli
from test_engine import DEVICES

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(HERE, "..", "examples", "lp")
EXPECTED = json.load(open(os.path.join(EX, "expected.json")))
_spec = importlib.util.spec_from_file_location("docs_build", os.path.join(HERE, "..", "docs", "build.py"))
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)
SNIPPETS = {n: r for n, r in build.snippet_regions().items() if r[3] is not None}   # (NAME: (path, suffix, text, shown))
SNIPPET_MODELS = json.load(open(os.path.join(HERE, "snippet_models.json")))
ORACLE = {**{k[:-3]: v for k, v in EXPECTED.items()}, **SNIPPET_MODELS}   # (NAME: the manual's \model{NAME})


def model(capsys, name, device="cpu", *extra):
    assert cli.main([os.path.join(EX, name[:-3], name), "--outf=2", "--device", device, *extra]) == 10
    return set(json.loads(capsys.readouterr().out)["Call"][0]["Witnesses"][0]["Value"])


@pytest.mark.parametrize("device", [d for d in DEVICES if d in ("cpu", "mps")])
@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_example(name, device, capsys):
    assert model(capsys, name, device) == set(EXPECTED[name])


def test_every_example_is_checked():   # (but those whose facts SWI-Prolog or their page gives: NAME.pl beside)
    assert sorted(EXPECTED) == sorted(d + ".lp" for d in os.listdir(EX) if os.path.isfile(os.path.join(EX, d, d + ".lp"))
                                      and not os.path.isfile(os.path.join(EX, d, d + ".pl")))


@pytest.mark.parametrize("name", sorted(SNIPPET_MODELS))
def test_snippet(name):
    _, _, text, shown = SNIPPETS[name]
    assert build.snippet_model(text, shown) == sorted(SNIPPET_MODELS[name])


def test_every_snippet_is_checked():
    assert sorted(SNIPPETS) == sorted(SNIPPET_MODELS)
    assert not set(SNIPPETS) & {k[:-3] for k in EXPECTED}   # (one model a name)


def _atoms(name, pred):
    return [a[len(pred) + 1:-1].split(",") for a in ORACLE[name] if a.startswith(pred + "(")]


def test_shortest_is_floyd_warshall():
    E = {("a", "b"): 4, ("a", "c"): 1, ("c", "b"): 2, ("b", "d"): 1, ("c", "d"): 5, ("d", "a"): 3}
    V = "abcd"
    inf = float("inf")
    d = {(x, y): E.get((x, y), inf) for x in V for y in V}
    for k in V:
        for i in V:
            for j in V:
                d[i, j] = min(d[i, j], d[i, k] + d[k, j])
    assert {(x, y, int(c)) for x, y, c in _atoms("shortest", "dist")} == \
        {(x, y, c) for (x, y), c in d.items() if c < inf}


def test_counting_and_colourings_by_enumeration():
    edges = [(1, 2), (1, 3), (2, 3), (2, 4), (3, 4), (3, 5), (4, 5)]

    def paths(x, y):
        return 1 if x == y else sum(paths(z, y) for a, z in edges if a == x)
    assert {(int(x), int(y), int(n)) for x, y, n in _atoms("count", "paths")} == \
        {(x, y, paths(x, y)) for x in range(1, 6) for y in range(1, 6) if x != y and paths(x, y)}
    adj = {1: (0, 0), 2: (1, 0), 3: (1, 1), 4: (1, 1), 5: (0, 1), 6: (1, 1)}
    good = 0
    for c in itertools.product(range(3), repeat=6):
        col = dict(zip(range(1, 7), c))
        if all((not e1 or col[i] != col[i - 1]) and (not e2 or col[i] != col[i - 2])
               for i, (e1, e2) in adj.items()):
            good += 1
    assert f"colourings({good})" in ORACLE["colouring"]


def test_tables_by_enumeration():
    items = [(3, 4), (4, 5), (2, 3), (5, 8)]
    best = max(sum(v for (w, v), b in zip(items, bs) if b) for bs in itertools.product((0, 1), repeat=4)
               if sum(w for (w, _), b in zip(items, bs) if b) <= 10)
    assert f"opt({best})" in ORACLE["tables"]
    for w in range(11):
        n = sum(1 for bs in itertools.product((0, 1), repeat=4) if sum(x for (x, _), b in zip(items, bs) if b) == w)
        assert (f"subsets({w},{n})" in ORACLE["tables"]) == (n > 0)


def test_tsp_by_enumeration():
    D = {(0, 1): 3, (0, 2): 4, (0, 3): 2, (1, 2): 2, (1, 3): 5, (2, 3): 3}
    d = {**D, **{(b, a): c for (a, b), c in D.items()}}
    best = min(d[0, p[0]] + sum(d[p[i], p[i + 1]] for i in range(2)) + d[p[2], 0]
               for p in itertools.permutations([1, 2, 3]))
    assert {f"tour({best})", f"tour2({best})", "hamiltonian(6)"} == set(EXPECTED["tsp.lp"])


def test_markov_probabilities():
    got = {x: float(p) for x, p in _atoms("markov", "prob")}
    assert abs(got["win"] - (0.5 * 0.3 + 0.85 * 0.4)) < 1e-6 and abs(got["win"] + got["lose"] - 1) < 1e-6


def test_knapsack_by_dynamic_programming():
    """examples/lp/knapsack/knapsack.lp on random instances against a Python dynamic program."""
    import random
    from pdl import swi
    rules = "\n".join(l for l in open(os.path.join(EX, "knapsack", "knapsack.lp")).read().splitlines()
                      if l.startswith(("st(", "best(", ":- table", "                    ")))
    rng = random.Random(3)
    for _ in range(8):
        n = rng.randint(1, 12)
        ws = [rng.randint(1, 9) for _ in range(n)]
        us = [rng.randint(1, 20) for _ in range(n)]
        K = rng.randint(0, sum(ws))
        dp = [0] * (K + 1)
        for w, u in zip(ws, us):
            for c in range(K, w - 1, -1):
                dp[c] = max(dp[c], dp[c - w] + u)
        text = rules + f"\ncap({K}). n({n}).\n" + "\n".join(
            f"item({i}, {w}, {u})." for i, (w, u) in enumerate(zip(ws, us), 1))
        (best,), = list(swi.Program("k", text, "cpu").query("best", [None]))
        assert best == dp[K], (ws, us, K)
