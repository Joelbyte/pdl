"""Facts given as arrays (Engine.set_table) and the maps that read them (pdl/dense.py): the
same answers as the same facts given as rows, with the dense path on or off - lookups at a
value (a gather), a table's key adding a dimension, drivers tried in turn, integer division,
and an absent cell's value never reaching a product."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

from pdl import dense
from pdl.engine import Engine


@pytest.fixture(autouse=True)
def _array_paths(monkeypatch):
    """These tests are of dense tables: the array paths, not the tuple path the cost model
    would choose for their small programs (pdl/paths.py)."""
    monkeypatch.setenv("PDL_PATH", "tensor")

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def small_rules_too(monkeypatch):
    """(the small programs here: dense whatever their size)"""
    monkeypatch.setattr(dense, "MIN_WORK", 0)


def rows_of(a, lo=None):
    """The facts of an array as rows: its indices (from lo), then its value."""
    lo = lo or (0,) * a.ndim
    return [tuple(int(i + l) for i, l in zip(ix, lo)) + (a[ix].item(),) for ix in np.ndindex(*a.shape)]


def answers(src, tables, preds, rows=None, on=True, as_rows=False):
    """pred -> {key: value} after a run; tables: pred -> (array, lo), given by set_table (or
    as rows); rows: other facts, pred -> rows."""
    e = Engine(src, device="cpu")
    e.dense_sums = on
    for p, (a, lo) in tables.items():
        if as_rows:
            e.set_facts(p, rows_of(a, lo))
        else:
            e.set_table(p, a, lo=lo)
    for p, rs in (rows or {}).items():
        e.set_facts(p, rs)
    e.run()
    return {p: {t[:-1]: t[-1] for t in e.tuples(p)} for p in preds}, e


def same(a, b, tol=1e-5):
    for p in a:
        assert a[p].keys() == b[p].keys(), p
        for k, v in a[p].items():
            w = b[p][k]
            if isinstance(v, float) or isinstance(w, float):
                assert abs(v - w) <= tol * max(1.0, abs(v)), (p, k, v, w)
            else:
                assert v == w, (p, k, v, w)


def all_ways(src, tables, preds, rows=None):
    """The answers with the facts as arrays or rows, the dense path on or off: all the same
    (and the engine of arrays on the dense path)."""
    ref, _ = answers(src, tables, preds, rows, on=False, as_rows=True)
    for on in (False, True):
        for as_rows in (False, True):
            got, e = answers(src, tables, preds, rows, on=on, as_rows=as_rows)
            same(ref, got)
            if on and not as_rows:
                kept = e
    return ref, kept


def test_a_table_is_its_facts():
    rng = np.random.default_rng(1)
    w = rng.standard_normal((3, 4)).astype(np.float32)
    k = rng.integers(-5, 50, (2, 3, 2))
    src = ":- dynamic w/3, k/4.\nall_w(I, J, V) :- w(I, J, V).\nbig(I, J) :- w(I, J, V), V > 0.5.\n" \
          "n(N) :- aggregate_all(count, w(_, _, _), N).\nks(A, B, C, V) :- k(A, B, C, V).\n"
    e = Engine(src, device="cpu")
    e.set_table("w", w, lo=(1, 10))
    e.set_table("k", k)
    e.run()
    assert sorted(e.tuples("w")) == sorted(rows_of(w, (1, 10)))
    assert sorted(e.tuples("all_w")) == sorted(rows_of(w, (1, 10)))
    assert e.tuples("big") == {(i + 1, j + 10) for i, j in zip(*np.nonzero(w > 0.5))}
    assert e.tuples("n") == {(12,)}
    assert sorted(e.tuples("ks")) == sorted(rows_of(k))
    # facts added to a table: rows from then on
    e.add_facts("w", [(9, 9, 2.0)])
    e.run()
    assert len(e.tuples("all_w")) == 13 and (9, 9) in {t[:2] for t in e.tuples("big")}
    # replaced: the new facts only
    e.set_facts("w", [(1, 1, 3.0)])
    e.run()
    assert e.tuples("all_w") == {(1, 1, 3.0)}
    with pytest.raises(ValueError):
        e.set_table("w", np.array([1.0, float("nan")]))
    with pytest.raises(ValueError):
        e.set_table("w", np.ones((2, 2)), lo=(1,))


def test_a_product_over_tables():
    rng = np.random.default_rng(2)
    src = ":- dynamic w/4, x/3.\n:- table y(_, _, _, sum).\ny(L, P, O, S) :- x(P, I, V), w(L, O, I, W), S is W * V.\n"
    ref, e = all_ways(src, {"w": (rng.standard_normal((2, 5, 6)).astype(np.float32), (1, 0, 0)),
                            "x": (rng.standard_normal((3, 6)).astype(np.float32), None)}, ["y"])
    assert len(ref["y"]) == 2 * 3 * 5


def test_a_lookup_at_a_value_and_a_new_dimension():
    """The embedding of each position's piece: token(P, T) gives T, emb(T, D, V) is looked
    up at it, its D a dimension of its own (a gather, not the whole embedding)."""
    rng = np.random.default_rng(3)
    emb = rng.standard_normal((50, 4)).astype(np.float32)
    toks = [(0, 7), (1, 3), (2, 49), (3, 7)]
    src = ":- dynamic emb/3, token/2, fresh/1.\nx(0, P, D, V) :- fresh(P), token(P, T), emb(T, D, V).\n" \
          "y(P, D, V) :- token(P, T), emb(T, D, V), D < 2.\n"
    ref, e = all_ways(src, {"emb": (emb, None)}, ["x", "y"], rows={"token": toks, "fresh": [(0,), (1,), (3,)]})
    assert ref["x"] == {(0, p, d): float(emb[t, d]) for p, t in toks if p != 2 for d in range(4)}
    assert ref["y"] == {(p, d): float(emb[t, d]) for p, t in toks for d in range(2)}
    assert e.dense_rule_runs > 0


def test_drivers_tried_in_turn():
    """A normalization whose largest table (the gains of every layer) is no driver - the
    stream of one layer is."""
    rng = np.random.default_rng(4)
    src = ":- dynamic x/4, s/3, g/3.\nh(L, P, D, H) :- x(K, P, D, V), L is K + 1, s(L, P, Q), g(L, D, G), H is V * G / sqrt(Q).\n"
    x = rng.standard_normal((1, 3, 4)).astype(np.float32)
    ref, e = all_ways(src, {"x": (x, (2, 0, 0)), "s": (np.abs(rng.standard_normal((6, 3))).astype(np.float32) + 1, (1, 0)),
                            "g": (rng.standard_normal((6, 4)).astype(np.float32), (1, 0))}, ["h"])
    assert {k[0] for k in ref["h"]} == {3} and len(ref["h"]) == 12
    assert e.dense_rule_runs > 0


def test_integer_division_and_remainder():
    """Rotations of pairs of dimensions: D mod 2 picks the even ones, D // 2 the pair."""
    rng = np.random.default_rng(5)
    src = ":- dynamic q/3, c/2.\n" \
          "r(P, D, R) :- q(P, D, A), D mod 2 =:= 0, D1 is D + 1, q(P, D1, B), K is D // 2, c(K, C), R is A * C - B.\n" \
          "r(P, D, R) :- q(P, D, B), D mod 2 =:= 1, D0 is D - 1, q(P, D0, A), R is A + B.\n" \
          "m(P, D, M) :- q(P, D, _), M is (D - 5) mod 3 + (D - 5) // 3 * 10 + (D - 5) rem 3 * 100 + (D - 5) div 3 * 1000.\n"
    ref, e = all_ways(src, {"q": (rng.standard_normal((2, 8)).astype(np.float32), None),
                            "c": (rng.standard_normal(4).astype(np.float32), None)}, ["r", "m"])
    assert len(ref["r"]) == 16
    for (p, d), m in ref["m"].items():
        x = d - 5
        assert m == x % 3 + int(x / 3) * 10 + int(math.fmod(x, 3)) * 100 + (x // 3) * 1000


def test_an_absent_cell_is_a_zero_in_a_product():
    """exp of a large score where the rule does not hold (Q > P) is no row - and no inf in the
    softmax's sum over the rows that are."""
    s = np.full((3, 3), 200.0, np.float32)
    s[np.tril_indices(3)] = 0.5
    src = ":- dynamic s/3, v/2.\ne(P, Q, E) :- s(P, Q, S), Q =< P, E is exp(S).\n" \
          ":- table z(_, sum), mix(_, sum).\nz(P, Z) :- e(P, _, Z).\nmix(P, Y) :- e(P, Q, E), v(Q, V), Y is E * V.\n"
    ref, e = all_ways(src, {"s": (s, None), "v": (np.array([1.0, 2.0, 3.0], np.float32), None)}, ["z", "mix"])
    assert ref["z"] == pytest.approx({(p,): (p + 1) * math.exp(0.5) for p in range(3)})
    assert all(math.isfinite(v) for v in ref["mix"].values())


def test_a_transformer_of_tables_is_llama2c():
    """llm.lp with random weights of another shape (9 heads sharing 3 keys, 2 layers) given
    as tables: its logits are the reference forward pass's."""
    import re
    sys.path.insert(0, str(ROOT / "examples" / "gpu" / "llm"))
    import llm_weights as ref
    from pdl.program import read
    text = (ROOT / "examples" / "gpu" / "llm" / "llm.lp").read_text().replace(":- include('llm_weights.lp').", "")
    text = re.sub(r"^%!.*$", "", text, flags=re.M)
    d, h, L, H, K, V = 72, 100, 2, 9, 3, 300
    text += f"\ndim({d}). hidden({h}). layers({L}). heads({H}). kv_heads({K}). vocab({V}).\n" \
            ":- dynamic piece/3, emb/3, rms_att/3, rms_ffn/3, rms_final/2, wq/4, wk/4, wv/4, wo/4, w1/4, w2/4, w3/4.\n"
    e = Engine(read(text, base=str(ROOT / "examples" / "gpu" / "llm")).text, device="cpu")
    rng = np.random.default_rng(6)
    r = lambda *s: (rng.standard_normal(s) / np.sqrt(s[-1])).astype(np.float32)
    hs = d // H
    m = {"cfg": dict(dim=d, hidden=h, layers=L, heads=H, kv=K, vocab=V), "emb": r(V, d) * 8,
         "rms_att": (1 + r(L, d)), "rms_ffn": (1 + r(L, d)), "rms_final": 1 + r(d)}
    e.set_table("emb", m["emb"])
    e.set_table("rms_att", m["rms_att"], lo=(1, 0))
    e.set_table("rms_ffn", m["rms_ffn"], lo=(1, 0))
    e.set_table("rms_final", m["rms_final"])
    for n, s in (("wq", (L, d, d)), ("wk", (L, K * hs, d)), ("wv", (L, K * hs, d)), ("wo", (L, d, d)),
                 ("w1", (L, h, d)), ("w3", (L, h, d)), ("w2", (L, d, h))):
        m[n] = r(*s)
        e.set_table(n, m[n], lo=(1, 0, 0))
    toks = [1, 17, 250, 3, 99, 17]
    e.set_facts("seq", list(enumerate(toks)))
    e.run()
    want = ref.forward(m, toks)
    got = np.zeros_like(want)
    for p, t, s in e.tuples("logit"):
        got[p, t] = s
    assert np.abs(got - want).max() < 1e-4 * np.abs(want).max()
    assert e.tuples("next") == {(int(want[-1].argmax()),)}


def test_min_and_max_as_maps():
    """A max over the earlier positions (a softmax's largest score) and a min: the dropped
    dimension reduced over the cells present - as the tensor path's aggregate."""
    rng = np.random.default_rng(7)
    src = ":- dynamic s/3.\n:- table top(_, max), low(_, min).\ntop(P, M) :- s(P, Q, M), Q =< P.\nlow(Q, M) :- s(P, Q, M), P > 1.\n"
    ref, e = all_ways(src, {"s": (rng.standard_normal((4, 4)).astype(np.float32), None)}, ["top", "low"])
    assert len(ref["top"]) == 4 and len(ref["low"]) == 4
    assert e.dense_strata > 0
