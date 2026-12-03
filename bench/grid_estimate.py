"""(python bench/grid_estimate.py; see bench/results_fire_python.md) Estimate: engine time of Life (one generation, 256x256, as the page runs it) and of the
alignment (300 pairs, once) by stratum, against NumPy array versions of the same rules."""
import sys, time, collections
from pathlib import Path
ROOT = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, ROOT)
import numpy as np, torch
import pdl.engine as G
from pdl.engine import Engine

T = collections.Counter(); N = collections.Counter()
o = G.Engine._eval_stratum
def f(self, scc, rules):
    t = time.perf_counter(); r = o(self, scc, rules); T[scc[0]] += time.perf_counter() - t; N[scc[0]] += 1
    return r
G.Engine._eval_stratum = f

def report(name, tot, n):
    ev = sum(T.values()) * 1000 / n
    print(f"{name}: {tot:.1f} ms a run; strata {ev:.1f} ms; outside strata {tot - ev:.1f} ms")
    for p, t in T.most_common(8): print(f"    {p:16s} {t*1000/n:7.2f} ms")

# ---- Life: one generation a run, the board carried (start <- last), as life.view does
src = (__import__("pathlib").Path(ROOT) / "examples/simulation/life/life.lp").read_text().replace("gens(100).", "gens(1).")
e = Engine(src, device="cpu")
e.set_facts("kept", [()], arity=0)
own = sorted(e.tuples("own")) if False else None
e.run(); board = e.tuples("own")
e.set_facts("start", sorted(board), arity=2)
for _ in range(3): e.run(); e.carry({"start": "last"})
T.clear(); n = 20; t = time.perf_counter()
for _ in range(n): e.run(); e.carry({"start": "last"})
report("Life 256x256, a generation (engine)", (time.perf_counter() - t) * 1000 / n, n)

S = 256
A = np.zeros((S + 2, S + 2), np.int8)
for x, y in board: A[y, x] = 1
def gen(A):
    c = np.zeros_like(A)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dx or dy: c += np.roll(A, (dy, dx), axis=(0, 1))
    B = ((c == 3) | (A.astype(bool) & (c == 2))).astype(np.int8)
    B[0, :] = B[-1, :] = B[:, 0] = B[:, -1] = 0
    return B
for _ in range(3): A = gen(A)
t = time.perf_counter()
for _ in range(200): A = gen(A)
print(f"  numpy, a generation: {(time.perf_counter() - t) * 1000 / 200:.3f} ms")
# (the same as the engine? 10 generations from the board)
A = np.zeros((S + 2, S + 2), np.int8)
for x, y in board: A[y, x] = 1
e2 = Engine(src.replace("gens(1).", "gens(10)."), device="cpu"); e2.run()
for _ in range(10): A = gen(A)
print(f"  check: engine gen 10 population {len([1 for t in e2.tuples('alive') if t[0] == 10])}, numpy {int(A.sum())}")

# ---- alignment: the whole program once (the page computes it when opened)
T.clear()
src = (__import__("pathlib").Path(ROOT) / "examples/gpu/alignment/alignment.lp").read_text()
e = Engine(src, device="cpu"); e.run()
T.clear(); e = Engine(src, device="cpu")
t = time.perf_counter(); e.run(); tot = (time.perf_counter() - t) * 1000
report("alignment, 300 pairs (engine, cpu)", tot, 1)
a = np.zeros((300, 100), np.int64); b = np.zeros((300, 120), np.int64)
for s, i, c in e.tuples("a"): a[s, i] = c
for s, j, c in e.tuples("b"): b[s, j] = c
match = a[:, :, None] == b[:, None, :]            # [pair, i, j]
def wavefront():
    H = np.zeros((300, 101, 121), np.int64)
    for d in range(2, 101 + 121 - 1):              # cells i + j = d, all pairs at once
        i = np.arange(max(1, d - 120), min(100, d - 1) + 1); j = d - i
        diag = H[:, i - 1, j - 1] + np.where(match[:, i - 1, j - 1], 2, -1)
        H[:, i, j] = np.maximum.reduce([np.zeros_like(diag), diag, H[:, i - 1, j] - 2, H[:, i, j - 1] - 2])
    return H
def fixpoint():   # what a shift-based dense path would do with no wavefront order: whole arrays until no change
    H = np.zeros((300, 101, 121), np.int64); it = 0
    while True:
        it += 1
        new = H.copy()
        new[:, 1:, 1:] = np.maximum.reduce([np.zeros((300, 100, 120), np.int64),
                                            H[:, :-1, :-1] + np.where(match, 2, -1), H[:, :-1, 1:] - 2, H[:, 1:, :-1] - 2])
        if np.array_equal(new, H): return H, it
        H = new
t = time.perf_counter(); H = wavefront(); tw = (time.perf_counter() - t) * 1000
t = time.perf_counter(); H2, it = fixpoint(); tf = (time.perf_counter() - t) * 1000
sc = H.reshape(300, -1).max(1)
print(f"  numpy wavefront {tw:.0f} ms; whole-array fixpoint {tf:.0f} ms ({it} rounds); same: {np.array_equal(H, H2)}")
print(f"  check: score(0) engine {[v for s, v in e.tuples('score') if s == 0]}, numpy {sc[0]}; score(1) {[v for s, v in e.tuples('score') if s == 1]}, {sc[1]}")
