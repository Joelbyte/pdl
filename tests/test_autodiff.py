"""Gradients derived from a program's rules (:- gradient(Obj/N, Param/M, Grad/M), pdl/autodiff.py)
equal PyTorch's autograd, through sums over joins, plain rules, layer recursion and every
differentiable operation; neural_2_step.lp's step (its gradients derived) is the one with the
backward pass written by hand."""
from pathlib import Path

import numpy as np
import pytest
import torch

from pdl.engine import Engine
from pdl.parser import ParseError, parse

ROOT = Path(__file__).resolve().parents[1]
GPU = ROOT / "examples" / "gpu"


def run(src, facts):
    e = Engine(src, device="cpu")
    for p, rows in facts.items():
        e.add_facts(p, rows)
    e.run()
    return e


def model_facts(rng, n=48, k=4, m=6):
    X, W, B, Y = rng.normal(size=(n, k)), rng.normal(size=(k, m)), rng.normal(size=m), rng.normal(size=(n, m))
    facts = {"x": [(s, i, float(X[s, i])) for s in range(n) for i in range(k)],
             "w": [(i, j, float(W[i, j])) for i in range(k) for j in range(m)],
             "bias": [(j, float(B[j])) for j in range(m)],
             "t": [(s, j, float(Y[s, j])) for s in range(n) for j in range(m)]}
    return facts, X, W, B, Y


MODEL = """
:- table z(_, _, sum), loss(sum).
z(S, J, P) :- x(S, I, V), w(I, J, W), P is W * V.
z(S, J, B) :- x(S, 0, _), bias(J, B).
a(S, J, V) :- z(S, J, Z), V is ACT.
loss(E) :- a(S, J, V), t(S, J, Y), E is LOSS.
:- gradient(loss/1, w/3, gw/3).
:- gradient(loss/1, bias/2, gb/2).
"""

CASES = [   # (activation of Z, its torch form, loss of V and Y, its torch form)
    ("tanh(Z)", torch.tanh, "(V - Y) * (V - Y)", lambda v, y: (v - y) ** 2),
    ("1 / (1 + exp(-Z))", torch.sigmoid, "max(V, Y) * (V - Y) + abs(V) / 4", lambda v, y: torch.maximum(v, y) * (v - y) + v.abs() / 4),
    ("sin(Z) + cos(Z) / 2", lambda z: torch.sin(z) + torch.cos(z) / 2, "min(V, Y) - V * Y", lambda v, y: torch.minimum(v, y) - v * y),
    ("sqrt(Z * Z + 1)", lambda z: torch.sqrt(z * z + 1), "log(V) * Y + V ** 3", lambda v, y: torch.log(v) * y + v ** 3),
    ("atan(Z) - sinh(Z / 4)", lambda z: torch.atan(z) - torch.sinh(z / 4), "(V - Y) / (1 + Y * Y)", lambda v, y: (v - y) / (1 + y * y)),
]


@pytest.mark.parametrize("act, tact, loss, tloss", CASES)
def test_gradients_equal_autograd(act, tact, loss, tloss):
    facts, X, W, B, Y = model_facts(np.random.default_rng(len(act)))
    e = run(MODEL.replace("ACT", act).replace("LOSS", loss), facts)
    tw = torch.tensor(W, dtype=torch.float64, requires_grad=True)
    tb = torch.tensor(B, dtype=torch.float64, requires_grad=True)
    v = tact(torch.tensor(X) @ tw + tb)
    L = tloss(v, torch.tensor(Y)).sum()
    L.backward()
    (got,), = e.tuples("loss")
    L = float(L.detach())
    assert abs(got - L) <= 1e-4 * max(1, abs(L))
    gw = {(i, j): g for i, j, g in e.tuples("gw")}
    gb = {j: g for j, g in e.tuples("gb")}
    scale = max(1.0, float(tw.grad.abs().max()))
    assert max(abs(gw.get((i, j), 0.0) - float(tw.grad[i, j])) for i in range(W.shape[0]) for j in range(W.shape[1])) <= 2e-4 * scale
    assert max(abs(gb.get(j, 0.0) - float(tb.grad[j])) for j in range(len(B))) <= 2e-4 * scale


def test_the_derived_rules():
    rules = {str(r) for r in parse(MODEL.replace("ACT", "tanh(Z)").replace("LOSS", "V * Y")).rules
             if r.head.pred.startswith("adj__")}
    assert "adj__w(I, J, sum(_Aad)) :- adj__z(S, J, _Gad), x(S, I, V), w(I, J, W), _Aad is (_Gad * V)." in rules
    assert "adj__z(S, J, sum(_Aad)) :- adj__a(S, J, _Gad), z(S, J, Z), _Aad is (_Gad * (1.0 - (tanh(Z) * tanh(Z))))." in rules
    assert "adj__a(S, J, sum(_Aad)) :- adj__loss(_Gad), a(S, J, V), t(S, J, Y), _Aad is (_Gad * Y)." in rules


def test_errors():
    with pytest.raises(ParseError, match="does not depend"):
        parse("loss(E) :- t(E).\n:- gradient(loss/1, w/2, gw/2).\nq(W) :- w(_, W).\n")
    with pytest.raises(ParseError, match="cannot differentiate"):
        parse(":- table loss(sum).\nloss(E) :- w(I, W), E is W // 2.\n:- gradient(loss/1, w/2, gw/2).\n")
    with pytest.raises(ParseError, match="arity"):
        parse("loss(E) :- w(I, W), E is W * 2.\n:- gradient(loss/1, w/2, gw/3).\n")


# neural_2_step.lp's backward pass as it was written by hand, before :- gradient derived it
HAND = """
:- table d(_, _, _, sum).
d(L, S, 0, D) :- output(L), z(L, S, 0, Z), train(S, _, _, C), n(N), D is (1 / (1 + exp(-Z)) - C) / N.
d(L, S, J, D) :- d(K, S, M, G), K > 1, L is K - 1, w(K, J, M, W), a(L, S, J, V), D is W * G * (1 - V * V).
:- table gw(_, _, _, sum), gb(_, _, sum).
gw(L, I, J, G) :- d(L, S, J, D), K is L - 1, a(K, S, I, V), G is D * V.
gw(L, I, J, G) :- w(L, I, J, W), penalty(P), G is 2 * P * W.
gb(L, J, G) :- d(L, _, J, G).
"""


def test_derived_step_is_the_hand_written_one():
    # the network's step with derived gradients (neural_2_step.lp): the hand-written one's,
    # weight for weight, for three steps
    src = (GPU / "neural" / "neural_2_step.lp").read_text()
    directives = ":- gradient(loss/1, w/4, gw/4).\n:- gradient(loss/1, b/3, gb/3).\n"
    assert directives in src
    auto = Engine(src, device="cpu")
    hand = Engine(src.replace(directives, HAND), device="cpu")
    assert not any(p.startswith("adj__") for p in hand.arity)
    for _ in range(3):
        hand.run()
        auto.run()
        for p in ("gw", "gb", "w1", "b1"):
            a, b = {t[:-1]: t[-1] for t in hand.tuples(p)}, {t[:-1]: t[-1] for t in auto.tuples(p)}
            assert a.keys() == b.keys() and max(abs(a[k] - b[k]) for k in a) < 1e-6, p
        hand.carry({"w": "w1", "b": "b1"})
        auto.carry({"w": "w1", "b": "b1"})
