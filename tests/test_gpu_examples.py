"""examples/gpu: the large examples (problems usually solved with GPU assistance). Every query
written in a file (% ?- goal.) still gives the answer written under it. Run on MPS where it
is available (on the CPU they take minutes), else on the CPU.

    python tests/test_gpu_examples.py --write     fill in / refresh the answers in the files
"""
import sys
from pathlib import Path

import pytest
import torch

from test_tour import answers_of, queries, write
from example_dirs import programs

ROOT = Path(__file__).resolve().parents[1]
GPU = ROOT / "examples" / "gpu"
DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"
FILES = [f for f in programs(GPU)                     # (DIR/FILE: each example in its directory)
         if not f.endswith("_weights.lp")                # (llm_weights.lp: data, included by llm.lp)
         and not f.endswith("/smollm.lp")]               # (its model is downloaded: test_smollm.py)


@pytest.mark.parametrize("name", FILES)
def test_gpu_example(name):
    path = GPU / name
    if path.suffix == ".pl":
        pytest.importorskip("janus_swi")
    qs = queries(path)
    assert qs, f"{name} has no queries"
    got = answers_of(path, [g for _, g, _ in qs], DEVICE)
    for (i, goal, want), ans in zip(qs, got):
        assert ans == want, f"{name}:{i + 1}: ?- {goal}"


def _kmeans_numpy(n, poor):
    """Lloyd's algorithm in numpy on kmeans.lp's data, seeds and integer arithmetic."""
    import numpy as np
    blobs = [(60, 60), (190, 50), (125, 120), (50, 185), (200, 190), (120, 210), (215, 120), (45, 120)]
    P, X, Y, B = [], [], [], []
    for b, (bx, by) in enumerate(blobs):
        p = b * 1000000 + np.arange(n, dtype=np.int64)
        h = (p * 40503 + 12345) % 1000003
        h2, g = h * h % 1000003, (p * 69069 + 777) % 999983
        h3, g2 = h2 * h % 1000003, g * g % 999983
        g3 = g2 * g % 999983
        P.append(p), B.append(np.full(n, b))
        X.append(bx + h % 23 + h2 % 23 + h3 % 23 - 33), Y.append(by + g % 23 + g2 % 23 + g3 % 23 - 33)
    P, X, Y, B = map(np.concatenate, (P, X, Y, B))
    at = {int(p): k for k, p in enumerate(P)}
    if poor:
        seeds = [17, 424, 901, 13, 2000017, 2000424, 2000901, 2000013]
    else:   # farthest-point seeding
        seeds, dmin = [17], np.full(len(P), 1 << 40)
        for _ in range(7):
            s = at[seeds[-1]]
            dmin = np.minimum(dmin, (X - X[s]) ** 2 + (Y - Y[s]) ** 2)
            seeds.append(int(P[np.argmax(dmin * 10000000 + P)]))
    cx, cy = np.array([X[at[s]] for s in seeds]), np.array([Y[at[s]] for s in seeds])
    inertia = []
    while True:
        q = (((X[:, None] - cx) ** 2 + (Y[:, None] - cy) ** 2) * 16 + np.arange(8)).min(1)
        a = q % 16
        inertia.append(int((q // 16).sum()))
        nx = np.array([X[a == c].sum() // (a == c).sum() for c in range(8)])
        ny = np.array([Y[a == c].sum() // (a == c).sum() for c in range(8)])
        if (nx == cx).all() and (ny == cy).all():
            break
        cx, cy = nx, ny
    correct = sum(int(np.bincount(B[a == c], minlength=8).max()) for c in range(8))
    return {(c, int(x), int(y)) for c, x, y in zip(range(8), cx, cy)}, inertia, correct


@pytest.mark.parametrize("start", ["maximin", "poor"])
def test_kmeans_against_numpy(start):
    """kmeans.lp (both starts, 2,000 points per blob) computes what Lloyd's algorithm in numpy
    does: the same centres, the inertia of every iteration, the points in their blob's cluster."""
    sys.path.insert(0, str(ROOT))
    from pdl import Engine
    src = (GPU / "kmeans" / "kmeans.lp").read_text().replace("n(20000).", "n(2000).").replace("start(maximin).", f"start({start}).")
    e = Engine(src, device=DEVICE)
    e.run()
    centres, inertia, correct = _kmeans_numpy(2000, start == "poor")
    assert e.tuples("final") == centres
    got = dict(e.tuples("inertia"))
    assert [got[t] for t in range(len(inertia))] == inertia
    assert e.tuples("correct") == {(correct,)}



def _forward(e, silent=()):
    """neural.lp's network in numpy, from its own facts (w/4, b/3) and samples: every sample's
    output, with the units in `silent` giving 0."""
    import numpy as np
    samples = sorted(e.tuples("sample"))
    x = np.array([[sx, sy] for _, sx, sy in samples], dtype=np.float64)
    w, b = e.tuples("w"), e.tuples("b")
    for L in (1, 2, 3):
        n_in, n_out = 1 + max(i for l, i, _, _ in w if l == L), 1 + max(j for l, j, _ in b if l == L)
        W, B = np.zeros((n_in, n_out)), np.zeros(n_out)
        for l, i, j, v in w:
            if l == L:
                W[i, j] = v
        for l, j, v in b:
            if l == L:
                B[j] = v
        z = x @ W + B
        if L < 3:
            x = np.tanh(z)
            for l, j in silent:
                if l == L:
                    x[:, j] = 0.0
    return {s: float(p) for (s, _, _), p in zip(samples, 1 / (1 + np.exp(-z[:, 0])))}


@pytest.mark.parametrize("silent", [(), ((2, 3), (1, 7), (2, 5))])
def test_neural_against_numpy(silent):
    """neural.lp, evaluated a layer at a time, computes what the same network does in numpy, for
    all 1,841 samples, also with units silenced; and its contour lines lie on their levels."""
    sys.path.insert(0, str(ROOT))
    from pdl import Engine
    e = Engine((GPU / "neural" / "neural.lp").read_text(), device="cpu")
    e.set_facts("off", list(silent), arity=2)
    e.run()
    want, got = _forward(e, silent), dict(e.tuples("out"))
    assert got.keys() == want.keys() and max(abs(got[s] - want[s]) for s in want) < 1e-4
    right = sum((want[s] >= 0.5) == bool(c) for s, _, _, c in e.tuples("train"))
    assert e.tuples("accuracy") == {(right, 160)} and (right == 160) == (not silent)
    # every end of a segment of level K / 10 is on a grid edge where the field crosses K / 10
    R, E = 40, 1.2
    field = {(gx, gy): u for gx, gy, u in e.tuples("field")}
    segs = e.tuples("contour")
    assert len({k for k, *_ in segs}) == 9
    for k, *pts in segs:
        for x, y in (pts[:2], pts[2:]):
            gx, gy = (x / E + 1) * R / 2, (y / E + 1) * R / 2
            if abs(gy - round(gy)) < 1e-4:   # (on a horizontal edge)
                a, b, t = (int(gx), round(gy)), (int(gx) + 1, round(gy)), gx - int(gx)
            else:
                a, b, t = (round(gx), int(gy)), (round(gx), int(gy) + 1), gy - int(gy)
            assert abs(field[a] + t * (field[b] - field[a]) - k / 10) < 1e-3



def test_neural_step_against_pytorch():
    """neural_2_step.lp is one step of gradient descent: from its own facts, the weights and
    biases it derives are those of a PyTorch SGD step on the same loss (mean cross-entropy +
    penalty * the squared weights), and so are 25 steps (each run's w1, b1 carried into w, b)."""
    sys.path.insert(0, str(ROOT))
    from pdl import Engine
    e = Engine((GPU / "neural" / "neural_2_step.lp").read_text(), device="cpu")
    e.run()
    (rate,), = e.tuples("rate")
    (pen,), = e.tuples("penalty")
    pts = sorted(e.tuples("train"))
    x = torch.tensor([[px, py] for _, px, py, _ in pts])
    y = torch.tensor([[float(c)] for *_, c in pts])
    sizes = [2, 12, 12, 1]
    lin = [torch.nn.Linear(a, b) for a, b in zip(sizes, sizes[1:])]
    with torch.no_grad():
        for L, m in enumerate(lin, 1):
            for l, i, j, v in e.tuples("w"):
                if l == L:
                    m.weight[j, i] = v
            for l, j, v in e.tuples("b"):
                if l == L:
                    m.bias[j] = v
    net = torch.nn.Sequential(lin[0], torch.nn.Tanh(), lin[1], torch.nn.Tanh(), lin[2])
    opt = torch.optim.SGD(net.parameters(), lr=rate)

    def torch_step():
        opt.zero_grad()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(net(x), y) + pen * sum((m.weight ** 2).sum() for m in lin)
        loss.backward()
        opt.step()
        return float(loss.detach())

    def differences():
        w = {(l, i, j): v for l, i, j, v in e.tuples("w1")}
        b = {(l, j): v for l, j, v in e.tuples("b1")}
        assert len(w) == 2 * 12 + 12 * 12 + 12 and len(b) == 25
        with torch.no_grad():
            return max([abs(w[L, i, j] - float(m.weight[j, i])) for L, m in enumerate(lin, 1)
                        for j in range(m.out_features) for i in range(m.in_features)]
                       + [abs(b[L, j] - float(m.bias[j])) for L, m in enumerate(lin, 1) for j in range(m.out_features)])

    (loss,), = e.tuples("loss")
    assert abs(loss - torch_step()) < 1e-5   # (the loss before the step)
    assert differences() < 1e-6
    for _ in range(25):
        e.carry({"w": "w1", "b": "b1"})
        e.run()
        torch_step()
    assert differences() < 1e-5



def test_neural_page_pipeline():
    """What neural.view does while training: a batch of neural_2_step.lp's steps (w1, b1 carried
    into w, b), then those weights given to neural.lp as its w and b facts, which evaluates
    them as numpy does."""
    sys.path.insert(0, str(ROOT))
    from pdl.web.server import Workspace
    w = Workspace(GPU, "cpu")
    step, net = w.open_session("neural_2_step.lp")["id"], w.open_session("neural.lp")["id"]
    for _ in range(2):
        a = w.run_session(step, {}, ["w1", "b1"], carry={"w": "w1", "b": "b1"}, steps=15)["answers"]
    plain = {p: [[v["f"] if isinstance(v, dict) else v for v in r] for r in a[p + "1"]] for p in ("w", "b")}   # (as pdl.js reads them)
    w.run_session(net, plain, ["out"])
    e = w.sessions[net]["engine"]
    assert sorted(e.tuples("w")) == sorted(tuple(r) for r in plain["w"])   # (the file's weights replaced)
    want, got = _forward(e), dict(e.tuples("out"))
    assert max(abs(got[s] - want[s]) for s in want) < 1e-4
    right = sum((want[s] >= 0.5) == bool(c) for s, _, _, c in e.tuples("train"))
    assert e.tuples("accuracy") == {(right, 160)} and right < 160   # (30 steps in: still learning)



def test_neural_descent_is_the_steps_one_after_another():
    """neural_3_descent.lp (the whole training as one stage-indexed program) reaches the weights
    that 20 runs of neural_2_step.lp reach, each run's w1, b1 carried into w, b: the same steps."""
    sys.path.insert(0, str(ROOT))
    from pdl import Engine
    k = 20
    whole = Engine((GPU / "neural" / "neural_3_descent.lp").read_text().replace("steps(3000).", f"steps({k})."), device="cpu")
    whole.run()
    assert whole.tuples("last") == {(k,)}
    step = Engine((GPU / "neural" / "neural_2_step.lp").read_text(), device="cpu")
    losses = []
    for n in range(k):
        if n:
            step.carry({"w": "w1", "b": "b1"})
        step.run()
        (e,), = step.tuples("loss")
        losses.append(e)
    w = {(l, i, j): v for t, l, i, j, v in whole.tuples("w") if t == k}
    b = {(l, j): v for t, l, j, v in whole.tuples("b") if t == k}
    w1 = {(l, i, j): v for l, i, j, v in step.tuples("w1")}   # (the last run's: after k steps)
    b1 = {(l, j): v for l, j, v in step.tuples("b1")}
    assert w.keys() == w1.keys() and b.keys() == b1.keys()
    assert max(abs(w[x] - w1[x]) for x in w) < 1e-5 and max(abs(b[x] - b1[x]) for x in b) < 1e-5
    curve = dict(whole.tuples("loss"))
    assert max(abs(curve[t] - losses[t]) for t in range(k)) < 1e-5   # (the loss curve too)



def test_neural_verify_is_sound():
    """neural_4_verify.lp's certificates hold: 20,000 random points, the network evaluated on
    each (numpy, float64) - every point in a certified square is that square's arm, and the
    chance of arm 1 at points in a nudged box lies in that box's interval."""
    import numpy as np
    sys.path.insert(0, str(ROOT))
    from pdl import Engine
    e = Engine((GPU / "neural" / "neural_4_verify.lp").read_text(), device="cpu")
    e.run()
    W = {L: np.zeros((n_in, n_out)) for L, n_in, n_out in ((1, 2, 12), (2, 12, 12), (3, 12, 1))}
    B = {L: np.zeros(W[L].shape[1]) for L in W}
    for L, i, j, v in e.tuples("w"):
        W[L][i, j] = v
    for L, j, v in e.tuples("b"):
        B[L][j] = v

    def logit(xy):
        a = np.tanh(xy @ W[1] + B[1])
        a = np.tanh(a @ W[2] + B[2])
        return (a @ W[3] + B[3])[:, 0]

    rng = np.random.default_rng(1)
    pts = rng.uniform(-1.2, 1.2, (20000, 2))
    z = logit(pts)
    boxes = {b: (x0, x1, y0, y1) for b, x0, x1, y0, y1 in e.tuples("box")}
    checked = 0
    for b, arm in e.tuples("certain"):
        if b >= 8000000:
            continue
        x0, x1, y0, y1 = boxes[b]
        inside = (pts[:, 0] >= x0) & (pts[:, 0] <= x1) & (pts[:, 1] >= y0) & (pts[:, 1] <= y1)
        assert ((z[inside] > 0) == bool(arm)).all(), b
        checked += int(inside.sum())
    assert checked > 10000   # (most points lie in some certified square, several in a few)
    for b, plo, phi in e.tuples("p"):
        if b < 9000000:
            continue
        x0, x1, y0, y1 = boxes[b]
        q = np.column_stack([rng.uniform(x0, x1, 50), rng.uniform(y0, y1, 50)])
        pr = 1 / (1 + np.exp(-logit(q)))
        assert (pr >= plo - 1e-5).all() and (pr <= phi + 1e-5).all(), b



def _llm_engine():
    from pdl.engine import Engine
    from pdl.program import read
    return Engine(read((GPU / "llm" / "llm.lp").read_text(), base=str(GPU / "llm")).text, device="cpu")


def test_llm_is_llama2c():
    """llm.lp's tokenizer, logits and greedy story are llama2.c's (its forward pass in numpy,
    llm_weights.py, on the same weights read back from the facts)."""
    import numpy as np
    sys.path.insert(0, str(GPU / "llm"))
    import llm_weights as ref
    m = ref.from_facts()
    e = _llm_engine()
    prompt = 'Tom\'s big red dog said, "Hello!" and ran to the park.'
    e.set_facts("query", [(prompt,)])
    e.run()
    toks = [t for _, t in sorted(e.tuples("token"))]
    assert toks == ref.encode(m, prompt) and len(toks) < len(prompt)   # (merged, as llama2.c merges)
    want = ref.forward(m, toks)
    got = np.zeros_like(want)
    for P, T, S in e.tuples("logit"):
        got[P, T] = S
    assert np.abs(got - want).max() < 1e-4 * np.abs(want).max()
    # the story, a piece a run (seq1 carried into seq), as llama2.c writes it
    e.set_facts("query", [])
    for _ in range(24):
        e.run()
        e.carry({"seq": "seq1"})
    e.run()
    (story,), = e.tuples("story")
    assert story.text == ref.story(m, "Once upon a time", 24).replace("<0x0A>", "\n")


def test_llm_page_pipeline():
    """What llm.view does: a prompt, then pieces added a run at a time (the sequence given
    back as seq), then a unit silenced: the same sequence, that unit gone, the guesses changed."""
    sys.path.insert(0, str(ROOT))
    from pdl.web.server import Workspace
    w = Workspace(GPU, "cpu")
    sid = w.open_session("llm.lp")["id"]   # (its include resolved beside it)
    want = ["token", "neuron", "att", "guess", "seq1"]
    a = w.run_session(sid, {"query": [["The little dog"]], "seq": []}, want)["answers"]
    for _ in range(3):
        seq = a["seq1"]
        a = w.run_session(sid, {"seq": seq}, want)["answers"]
        assert sorted(map(tuple, a["token"])) == sorted(map(tuple, seq))
    n = len(a["token"])
    assert len(a["neuron"]) == 5 * n * 172 and len(a["att"]) == 5 * 8 * n * (n + 1) // 2
    before = {tuple(r[:3]): r[3] for r in a["guess"]}
    b = w.run_session(sid, {"seq": a["token"], "off": [[1, 112], [2, 60]]}, want)["answers"]
    assert sorted(map(tuple, b["token"])) == sorted(map(tuple, a["token"]))
    assert not any(r[0] == 1 and r[2] == 112 for r in b["neuron"]) and len(b["neuron"]) == len(a["neuron"]) - 2 * n
    assert {tuple(r[:3]): r[3] for r in b["guess"]} != before


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if "--write" in sys.argv:
        write(GPU, DEVICE)
