"""Learn the weights of neural.lp's network (PyTorch), and write them into neural.lp; and write
the facts the tour's other parts (in this folder) start from.

    python examples/gpu/neural/neural_train.py            # (seconds, on the CPU)
    python examples/gpu/neural/neural_train.py --step     # part 2's facts (neural_2_step.lp): the points, the start
    python examples/gpu/neural/neural_train.py --datalog 1000    # train in Datalog: neural_2_step.lp, 1000 times
    python examples/gpu/neural/neural_train.py --descent  # part 3's facts (neural_3_descent.lp: neural_2_step.lp's)
    python examples/gpu/neural/neural_train.py --verify   # part 4's facts (neural_4_verify.lp: neural.lp's weights, points)

The training points are the program's own: pdl evaluates train/4, so the data have one
definition, in rules. The network is the one neural.lp evaluates: 2 inputs, two hidden layers
of 12 tanh units, a sigmoid output, trained by Adam on the cross-entropy plus a small
penalty on the squared weights (smaller weights: a smoother field between the arms), from a
fixed seed (the same weights every time). Its weights replace everything after the line
"% (written by neural_train.py)" as facts w(L, I, J, W) and b(L, J, B) - and pdl must then
compute what PyTorch does: the script checks that every training point's output agrees.
"""
from __future__ import annotations

import sys
from pathlib import Path

import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from pdl.engine import Engine  # noqa: E402

PROGRAM = HERE / "neural.lp"
MARK = "% (written by neural_train.py)\n"
STEP = HERE / "neural_2_step.lp"
STEP_MARK = "% this network with seed 0)\n"
DESCENT = HERE / "neural_3_descent.lp"
VERIFY = HERE / "neural_4_verify.lp"
VERIFY_MARK = "% (written by neural_train.py --verify: neural.lp's weights and training points)\n"
DESCENT_MARK = "% (written by neural_train.py --descent: neural_2_step.lp's points and starting weights)\n"
SIZES = [2, 12, 12, 1]
PENALTY = 3e-4          # (1e-3 is too much: the network gives up on the spiral)


def points(text: str):
    e = Engine(text, device="cpu")
    e.run()
    rows = sorted(e.tuples("train"))
    return [r[0] for r in rows], torch.tensor([[r[1], r[2]] for r in rows]), torch.tensor([[float(r[3])] for r in rows])


def train(x, y, steps=3000):
    torch.manual_seed(0)
    layers = [torch.nn.Linear(a, b) for a, b in zip(SIZES, SIZES[1:])]
    net = torch.nn.Sequential(layers[0], torch.nn.Tanh(), layers[1], torch.nn.Tanh(), layers[2])
    opt = torch.optim.Adam(net.parameters(), lr=0.02)
    for step in range(steps):
        opt.zero_grad()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(net(x), y)
        (loss + PENALTY * sum((lin.weight ** 2).sum() for lin in layers)).backward()
        opt.step()
    return net, layers, float(loss.detach())


def facts(layers) -> str:
    """The weights (unit by unit, six to a line), then the biases (w/4's clauses together, and
    b/3's, as SWI-Prolog likes them)."""
    ws, bs = [], []
    for L, lin in enumerate(layers, 1):
        W, B = lin.weight.detach(), lin.bias.detach()
        for j in range(W.shape[0]):
            row = [f"w({L}, {i}, {j}, {float(W[j, i]):.4f})." for i in range(W.shape[1])]
            ws += [" ".join(row[k:k + 6]) for k in range(0, len(row), 6)]
        row = [f"b({L}, {j}, {float(B[j]):.4f})." for j in range(W.shape[0])]
        bs += [" ".join(row[k:k + 6]) for k in range(0, len(row), 6)]
    return "\n".join(ws + bs) + "\n"


def main():
    text = PROGRAM.read_text()
    head = text[:text.index(MARK) + len(MARK)]
    ids, x, y = points(head)
    net, layers, loss = train(x, y)
    with torch.no_grad():
        p = torch.sigmoid(net(x))
    acc = float(((p >= 0.5).float() == y).float().mean())
    PROGRAM.write_text(head + facts(layers))
    # pdl evaluates the network as PyTorch does (up to the weights' 4 decimals and float32 sums)
    e = Engine(PROGRAM.read_text(), device="cpu")
    e.run()
    got = dict(e.tuples("out"))
    worst = max(abs(got[s] - float(p[k])) for k, s in enumerate(ids))
    (k, n), = e.tuples("accuracy")
    print(f"loss {loss:.4f}, accuracy {acc:.3f} (pdl: {k}/{n}), largest difference pdl - PyTorch {worst:.2e}")
    assert worst < 2e-3


def step_facts():
    """neural_2_step.lp's facts: neural.lp's training points, and the weights PyTorch starts this
    network from (seed 0) - the step's program then needs nothing else."""
    text = PROGRAM.read_text()
    e = Engine(text[:text.index(MARK) + len(MARK)], device="cpu")
    e.run()
    pts = [f"train({s}, {x:.6f}, {y:.6f}, {c})." for s, x, y, c in sorted(e.tuples("train"))]
    torch.manual_seed(0)
    layers = [torch.nn.Linear(a, b) for a, b in zip(SIZES, SIZES[1:])]
    body = STEP.read_text()
    STEP.write_text(body[:body.index(STEP_MARK) + len(STEP_MARK)]
                    + "\n".join(" ".join(pts[k:k + 3]) for k in range(0, len(pts), 3)) + "\n" + facts(layers))


def datalog(steps: int, every: int = 100):
    """Train by stepping neural_2_step.lp: each run derives w1 and b1, which become w and b."""
    import time
    e = Engine(STEP.read_text(), device="cpu")
    t0 = time.perf_counter()
    for k in range(steps + 1):
        e.run()
        if k % every == 0 or k == steps:
            (loss,), = e.tuples("loss")
            (right, n), = e.tuples("accuracy")
            print(f"step {k:5d}: loss {loss:.4f}, right {right}/{n}  ({time.perf_counter() - t0:.1f} s)")
        if k < steps:
            e.carry({"w": "w1", "b": "b1"})


def descent_facts():
    """neural_3_descent.lp's facts: neural_2_step.lp's points and starting weights (as w0, b0)."""
    e = Engine(STEP.read_text(), device="cpu")
    e.run()
    pts = [f"train({s}, {x:.6f}, {y:.6f}, {c})." for s, x, y, c in sorted(e.tuples("train"))]
    ws = [f"w0({L}, {i}, {j}, {v:.4f})." for L, i, j, v in sorted(e.tuples("w"), key=lambda t: (t[0], t[2], t[1]))]
    bs = [f"b0({L}, {j}, {v:.4f})." for L, j, v in sorted(e.tuples("b"))]
    lines = []
    for group in (pts, ws, bs):
        lines += [" ".join(group[k:k + (3 if group is pts else 6)]) for k in range(0, len(group), 3 if group is pts else 6)]
    body = DESCENT.read_text()
    DESCENT.write_text(body[:body.index(DESCENT_MARK) + len(DESCENT_MARK)] + "\n".join(lines) + "\n")


def verify_facts():
    """neural_4_verify.lp's facts: neural.lp's weights (w/4, b/3) and its training points."""
    e = Engine(PROGRAM.read_text(), device="cpu")
    e.run()
    pts = [f"train({s}, {x:.6f}, {y:.6f}, {c})." for s, x, y, c in sorted(e.tuples("train"))]
    ws = [f"w({L}, {i}, {j}, {v:.4f})." for L, i, j, v in sorted(e.tuples("w"), key=lambda t: (t[0], t[2], t[1]))]
    bs = [f"b({L}, {j}, {v:.4f})." for L, j, v in sorted(e.tuples("b"))]
    lines = []
    for group, k in ((ws, 6), (bs, 6), (pts, 3)):
        lines += [" ".join(group[i:i + k]) for i in range(0, len(group), k)]
    body = VERIFY.read_text()
    VERIFY.write_text(body[:body.index(VERIFY_MARK) + len(VERIFY_MARK)] + "\n".join(lines) + "\n")


if __name__ == "__main__":
    if "--verify" in sys.argv:
        verify_facts()
    elif "--descent" in sys.argv:
        descent_facts()
    elif "--step" in sys.argv:
        step_facts()
    elif "--datalog" in sys.argv:
        datalog(int(sys.argv[sys.argv.index("--datalog") + 1]))
    else:
        main()
