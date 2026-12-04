"""Dense sum-products (pdl/dense.py): counting rules over dense relations evaluated as one
einsum give what the tensor path gives (the same groups; float totals up to rounding), and
rules or relations that do not qualify fall back to it."""
from pathlib import Path

import pytest

from pdl import dense
from pdl.engine import Engine


@pytest.fixture(autouse=True)
def _array_paths(monkeypatch):
    """These tests are of dense tables: the array paths, not the tuple path the cost model
    would choose for their small programs (pdl/paths.py)."""
    monkeypatch.setenv("PDL_PATH", "tensor")

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORK = dense.MIN_WORK


@pytest.fixture(autouse=True)
def small_rules_too(monkeypatch):
    """(the small programs here: dense whatever their size)"""
    monkeypatch.setattr(dense, "MIN_WORK", 0)


def both(src, preds):
    """Each pred's tuples (key -> value) with the dense path off and on, and how many rule
    evaluations it took."""
    out = []
    for on in (False, True):
        e = Engine(src, device="cpu")
        e.dense_sums = on
        e.run()
        out.append({p: {t[:-1]: t[-1] for t in e.tuples(p)} for p in preds})
        runs = e.dense_rule_runs
    return out[0], out[1], runs


def same(off, on, tol=1e-5):
    for p in off:
        assert off[p].keys() == on[p].keys(), p
        for k, v in off[p].items():
            assert abs(v - on[p][k]) <= tol * max(1.0, abs(v)), (p, k, v, on[p][k])


def grid(name, rows, cols, f):
    return " ".join(f"{name}({i}, {j}, {f(i, j):.4f})." for i in range(rows) for j in range(cols))


MATMUL = f"""
{grid("m", 6, 5, lambda i, j: (i * 7 + j * 3) % 5 - 2.5)}
{grid("n", 5, 4, lambda i, j: (i * 2 + j * 5) % 7 / 3.0 - 1)}
:- table p(_, _, sum).
p(I, K, X) :- m(I, J, A), n(J, K, B), X is A * B.
"""


def test_matrix_product():
    off, on, runs = both(MATMUL, ["p"])
    assert runs == 1 and len(off["p"]) == 24
    same(off, on)


def test_index_arithmetic_filters_constants_and_factors():
    src = f"""
    {grid("x", 4, 6, lambda l, i: (l + 1) * 0.5 - i * 0.25)}
    {grid("v", 6, 3, lambda i, j: 1.5 - (i + j) % 4)}
    tag(0, keep). tag(1, keep). tag(2, drop). tag(3, keep). tag(4, keep). tag(5, keep).
    scale(2.0).
    :- table y(_, _, _, sum).
    y(L, I2, J, P) :- x(K, I, A), L is K + 1, I2 is I + 0, tag(I, keep), v(I, J, B), K < 3, scale(S),
        P is S * (1 - A * A) * B * 3.
    """
    off, on, runs = both(src, ["y"])
    assert runs == 1 and off["y"]
    same(off, on)


def test_value_as_the_sum_and_counted_derivations():
    # gb(L, J, G) :- d(L, _, J, G): the anonymous column counts derivations (summed over it)
    src = """
    d(1, 0, 0, 0.5). d(1, 1, 0, 0.25). d(1, 2, 0, -1.0). d(1, 0, 1, 2.0). d(1, 1, 1, 2.0). d(1, 2, 1, 2.0).
    d(2, 0, 0, 1.0). d(2, 1, 0, 1.0). d(2, 2, 0, 1.0). d(2, 0, 1, 3.0). d(2, 1, 1, 3.0). d(2, 2, 1, -6.0).
    :- table gb(_, _, sum).
    gb(L, J, G) :- d(L, _, J, G).
    """
    off, on, runs = both(src, ["gb"])
    assert runs == 1
    same(off, on)
    assert (2, 1) not in on["gb"]   # (a zero total: no row, as on the tensor path)


def test_falls_back_when_not_a_function_or_sparse():
    # two values in one cell of m: not a function of its index columns
    src = MATMUL + "m(0, 0, 9.0).\n"
    off, on, runs = both(src, ["p"])
    assert runs == 0
    same(off, on)
    # a few rows in a big box: too sparse
    src = """
    m(0, 0, 1.0). m(500, 900, 2.0). m(999, 3, 0.5).
    n(0, 7, 1.0). n(900, 7, 3.0). n(3, 1, 4.0).
    :- table p(_, _, sum).
    p(I, K, X) :- m(I, J, A), n(J, K, B), X is A * B.
    """
    off, on, runs = both(src, ["p"])
    assert runs == 0 and len(off["p"]) == 3
    same(off, on)


def test_linear_recursion_reads_the_delta():
    # backpropagation's shape: d one layer down from the one above, through w and a
    src = f"""
    {" ".join(f"w({k}, {j}, {m}, {((k * 5 + j * 3 + m) % 7 - 3) / 4:.4f})." for k in (1, 2, 3) for j in range(4) for m in range(4))}
    {" ".join(f"a({l}, {s}, {j}, {((l + s * 2 + j) % 5 - 2) / 3:.4f})." for l in (0, 1, 2) for s in range(5) for j in range(4))}
    {" ".join(f"top({s}, {m}, {(s - m) / 4:.4f})." for s in range(5) for m in range(4))}
    :- table d(_, _, _, sum).
    d(3, S, M, G) :- top(S, M, G).
    d(L, S, J, D) :- d(K, S, M, G), K > 1, L is K - 1, w(K, J, M, W), a(L, S, J, V), D is W * G * (1 - V * V).
    """
    off, on, runs = both(src, ["d"])
    assert runs >= 2 and {k[0] for k in off["d"]} == {1, 2, 3}
    same(off, on)


@pytest.mark.parametrize("name", ["neural_2_step.lp", "neural.lp"])
def test_the_neural_examples(name):
    src = (ROOT / "examples" / "gpu" / "neural" / name).read_text()   # (the tour's parts: one example directory)
    preds = ["z", "w1", "b1", "loss"] if name == "neural_2_step.lp" else ["z", "out", "contour"]
    off, on, runs = both(src, [p for p in preds if p != "contour"])
    assert runs > 0
    same(off, on, tol=1e-4)


# ---------------------------------------------------------------- dense relations (tables)
DENSE = f"""
{grid("m", 40, 32, lambda i, j: ((i * 7 + j * 3) % 11 - 5) / 4)}
{grid("n", 32, 40, lambda i, j: ((i * 5 + j * 2) % 9 - 4) / 3)}
flag(I) :- between(0, 39, I), I mod 3 > 0.
off(5). off(17).
:- table p(_, _, sum).
p(I, K, X) :- m(I, J, A), n(J, K, B), X is A * B.
q(I, K, V) :- p(I, K, X), flag(I), \\+ off(K), V is tanh(X) * 2.
r(I) :- p(I, K, X), X > 1.5.
:- table s(_, sum).
s(I, T) :- p(I, K, X), T is X * X.
t(I, K, 0, Y) :- q(I, K, V), Y is V + 1.
"""


def tables(src, preds, facts=None):
    out = []
    for on in (False, True):
        e = Engine(src, device="cpu")
        e.dense_sums = on
        e.run()
        if facts:
            for p, rows in facts.items():
                e.set_facts(p, rows)
            e.run()
        out.append(e)
    return out


def test_maps_lookups_negation_projection():
    off, on = tables(DENSE, [])
    for p in ("p", "q", "r", "s", "t"):
        a, b = sorted(off.tuples(p)), sorted(on.tuples(p))
        assert len(a) == len(b) and a, p
        for x, y in zip(a, b):
            assert x[:-1] == y[:-1] and abs(x[-1] - y[-1]) <= 1e-5 * max(1, abs(x[-1])), (p, x, y)
    assert on.dense_strata >= 2
    assert all(on.rels[p].dense is not None for p in ("p", "q", "r", "s", "t"))   # (tables, rows made on demand)
    assert off.dense_strata == 0 and all(off.rels[p].dense is None for p in ("p", "q"))


def test_new_facts_drop_the_tables():
    # facts replaced between runs: every table made from the old ones is gone
    m2 = [(i, j, ((i + j) % 5 - 2) / 2) for i in range(40) for j in range(32)]
    off, on = tables(DENSE, [], facts={"m": m2})
    for p in ("p", "q", "s"):
        a, b = sorted(off.tuples(p)), sorted(on.tuples(p))
        assert [x[:-1] for x in a] == [y[:-1] for y in b], p
        assert max(abs(x[-1] - y[-1]) for x, y in zip(a, b)) <= 1e-4, p


def test_stages_as_tables():
    # a layered evaluation (the stage is the layer): each stage a table, the relation one table
    src = f"""
    {" ".join(f"w({l}, {i}, {j}, {((l * 3 + i * 5 + j) % 7 - 3) / 5:.4f})." for l in (1, 2, 3) for i in range(16) for j in range(16))}
    a(0, S, J, V) :- between(0, 99, S), between(0, 15, J), V is (S mod 7 - 3) / 3 + J / 16.
    a(L, S, J, V) :- z(L, S, J, Z), V is tanh(Z).
    :- table z(_, _, _, sum).
    z(L, S, J, P) :- a(K, S, I, V), L is K + 1, w(L, I, J, W), P is W * V.
    """
    off, on = tables(src, [])
    for p in ("a", "z"):
        a, b = sorted(off.tuples(p)), sorted(on.tuples(p))
        assert [x[:-1] for x in a] == [y[:-1] for y in b] and len(a) > 4000, p
        assert max(abs(x[-1] - y[-1]) for x, y in zip(a, b)) <= 1e-5, p
    assert on.rels["z"].dense is not None and on.rels["a"].dense is not None


@pytest.mark.skipif(not __import__("torch").backends.mps.is_available(), reason="needs MPS")
def test_tables_on_the_gpu():
    src = (ROOT / "examples" / "gpu" / "neural" / "neural_2_step.lp").read_text()
    ref = Engine(src, device="cpu")
    ref.dense_sums = False
    ref.run()
    e = Engine(src, device="mps")
    e.run()
    for p in ("z", "adj__z", "w1", "b1", "loss"):   # (adj__z: the derived backward pass)
        a, b = {t[:-1]: t[-1] for t in ref.tuples(p)}, {t[:-1]: t[-1] for t in e.tuples(p)}
        assert a, p
        assert a.keys() == b.keys() and max(abs(a[k] - b[k]) for k in a) < 1e-4, p


def test_small_rules_stay_on_the_tensor_path(monkeypatch):
    # below MIN_WORK cells a rule keeps the tensor path (and its float sums bit for bit)
    monkeypatch.setattr(dense, "MIN_WORK", DEFAULT_WORK)
    off, on, runs = both(MATMUL, ["p"])
    assert runs == 0 and off == on


@pytest.mark.skipif(not __import__("torch").backends.mps.is_available(), reason="needs MPS")
def test_few_gpu_reads_per_step(monkeypatch):
    # every read of a device value waits for the GPU's queue: a training step makes few (about
    # one per stage or iteration), not one per rule and column (265 before they were removed)
    import torch
    monkeypatch.setattr(dense, "MIN_WORK", DEFAULT_WORK)
    e = Engine((ROOT / "examples" / "gpu" / "neural" / "neural_2_step.lp").read_text(), device="mps")
    for _ in range(3):
        e.run()
        e.carry({"w": "w1", "b": "b1"})
    reads = [0]
    T = torch.Tensor
    for name in ("__bool__", "__int__", "__float__", "item", "tolist", "cpu", "numpy"):
        f = getattr(T, name)

        def counted(self, *a, _f=f, **k):
            if self.device.type == "mps":
                reads[0] += 1
            return _f(self, *a, **k)
        monkeypatch.setattr(T, name, counted)
    nz = torch.nonzero
    monkeypatch.setattr(torch, "nonzero", lambda x, *a, **k: (reads.__setitem__(0, reads[0] + (x.device.type == "mps")), nz(x, *a, **k))[1])
    e.run()
    e.carry({"w": "w1", "b": "b1"})
    assert reads[0] <= 60, reads[0]
