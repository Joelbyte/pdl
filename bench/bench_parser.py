"""Batched probabilistic parsing (CKY) of text-adventure commands: the grammar of
examples/tour/21_adventure/21_adventure.lp, thousands of commands sampled from it, parsed by

  * pdl: the example's rules (Viterbi in the (max, *) semiring, the inside algorithm in
    the (+, *) semiring), on the CPU and on MPS;
  * plain Python CKY (dicts, one command at a time): the reference every answer is checked
    against (the best and the total probability of each command, to float32 precision);
  * hand-written batched PyTorch CKY - what one writes to use a GPU without pdl: a padded
    chart, a loop over span lengths and split points, einsum for the inside sums and a loop
    over parents for the Viterbi maxima (the product does not factor), on the CPU and MPS.

    python bench/bench_parser.py [--sizes 500 2000 8000] [--timeout 60]

Writes bench/results_parser.md. Every case runs in its own process with a timeout.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
SOURCE = ROOT / "examples" / "tour" / "21_adventure" / "21_adventure.lp"
MAX_LEN = 14


# ----------------------------------------------------------------------------- the grammar
def grammar():
    text = SOURCE.read_text()
    bins = [(a, b, c, float(p)) for a, b, c, p in
            re.findall(r"^\s*bin\((\w+), (\w+), (\w+), ([\d.]+)\)\.", text.replace(".  ", ".\n"), re.M)]
    lexs = [(a, w, float(p)) for a, w, p in
            re.findall(r"lex\((\w+), (\w+), ([\d.]+)\)\.", text)]
    return bins, lexs


def sample(n, seed=1):
    """n commands drawn from the PCFG (at most MAX_LEN words each)."""
    bins, lexs = grammar()
    rng = random.Random(seed)
    rules = {}
    for a, b, c, p in bins:
        rules.setdefault(a, []).append(((b, c), p))
    for a, w, p in lexs:
        rules.setdefault(a, []).append(((w,), p))

    def expand(sym, depth):
        if sym not in rules:
            return [sym]
        if depth > 12:
            raise ValueError
        opts = rules[sym]
        r, acc = rng.random() * sum(p for _, p in opts), 0.0
        for rhs, p in opts:
            acc += p
            if r <= acc:
                break
        return [w for s in rhs for w in expand(s, depth + 1)]

    out = []
    while len(out) < n:
        try:
            ws = expand("cmd", 0)
        except ValueError:
            continue
        if len(ws) <= MAX_LEN:
            out.append(ws)
    return out


# ----------------------------------------------------------------------------- pdl
RULES = """
best(S, I, J, A, max(P)) :- word(S, I, W), lex(A, W, P), J is I + 1.
best(S, I, K, A, max(P)) :- best(S, I, J, B, P1), best(S, J, K, C, P2), bin(A, B, C, Q), P is P1 * P2 * Q.
inside(S, I, J, A, sum(P)) :- word(S, I, W), lex(A, W, P), J is I + 1.
inside(S, I, K, A, sum(P)) :- inside(S, I, J, B, P1), inside(S, J, K, C, P2), bin(A, B, C, Q), P is P1 * P2 * Q.
understood(S, P) :- len(S, N), best(S, 0, N, cmd, P).
probability(S, P) :- len(S, N), inside(S, 0, N, cmd, P).
"""


def run_pdl(cmds, dev):
    from pdl import Engine
    bins, lexs = grammar()
    times, e = [], None
    for _ in range(2 if dev != "cpu" else 1):   # (MPS: the second run, no compilation)
        e = Engine(RULES, device=dev)
        e.add_facts("bin", bins)
        e.add_facts("lex", lexs)
        e.add_facts("word", [(s, i, w) for s, ws in enumerate(cmds) for i, w in enumerate(ws)])
        e.add_facts("len", [(s, len(ws)) for s, ws in enumerate(cmds)])
        t = time.perf_counter()
        e.run()
        times.append(time.perf_counter() - t)
    best = {s: p for s, p in e.tuples("understood")}
    tot = {s: p for s, p in e.tuples("probability")}
    return best, tot, times[-1], times[0]


# ----------------------------------------------------------------------------- Python CKY
def run_python(cmds):
    bins, lexs = grammar()
    lex = {}
    for a, w, p in lexs:
        lex.setdefault(w, []).append((a, p))
    t = time.perf_counter()
    best, tot = {}, {}
    for s, ws in enumerate(cmds):
        n = len(ws)
        vb, ins = {}, {}
        for i, w in enumerate(ws):
            for a, p in lex.get(w, ()):
                vb[i, i + 1, a] = max(vb.get((i, i + 1, a), 0.0), p)
                ins[i, i + 1, a] = ins.get((i, i + 1, a), 0.0) + p
        for span in range(2, n + 1):
            for i in range(n - span + 1):
                k = i + span
                for j in range(i + 1, k):
                    for a, b, c, q in bins:
                        l, r = vb.get((i, j, b)), vb.get((j, k, c))
                        if l is not None and r is not None:
                            vb[i, k, a] = max(vb.get((i, k, a), 0.0), l * r * q)
                            ins[i, k, a] = ins.get((i, k, a), 0.0) + ins[i, j, b] * ins[j, k, c] * q
        if (0, n, "cmd") in vb:
            best[s], tot[s] = vb[0, n, "cmd"], ins[0, n, "cmd"]
    return best, tot, time.perf_counter() - t


# ----------------------------------------------------------------------------- batched PyTorch
def run_torch(cmds, dev):
    """CKY over a padded batch: chart[b, i, j, A] for all commands b at once."""
    import torch
    bins, lexs = grammar()
    nts = sorted({a for a, *_ in bins} | {a for a, *_ in lexs} | {b for _, b, _, _ in bins} | {c for *_, c, _ in bins})
    nt = {a: i for i, a in enumerate(nts)}
    vocab = sorted({w for _, w, _ in lexs})
    wid = {w: i + 1 for i, w in enumerate(vocab)}            # (0: padding)
    times = []
    for _ in range(2 if dev != "cpu" else 1):
        t = time.perf_counter()
        R = torch.zeros(len(nts), len(nts), len(nts), device=dev)
        for a, b, c, p in bins:
            R[nt[a], nt[b], nt[c]] = p
        L = torch.zeros(len(vocab) + 1, len(nts), device=dev)  # word -> its tags' probabilities
        for a, w, p in lexs:
            L[wid[w], nt[a]] = p
        B, n = len(cmds), max(len(ws) for ws in cmds)
        words = torch.tensor([[wid.get(w, 0) for w in ws] + [0] * (n - len(ws)) for ws in cmds], device=dev)
        lens = torch.tensor([len(ws) for ws in cmds], device=dev)
        vb = torch.zeros(B, n + 1, n + 1, len(nts), device=dev)
        ins = torch.zeros_like(vb)
        ar = torch.arange(n, device=dev)
        vb[:, ar, ar + 1] = L[words]
        ins[:, ar, ar + 1] = L[words]
        for span in range(2, n + 1):
            i = torch.arange(n - span + 1, device=dev)
            k = i + span
            best = torch.zeros(B, len(i), len(nts), device=dev)
            tot = torch.zeros_like(best)
            for d in range(1, span):                       # split point j = i + d
                lv, rv = vb[:, i, i + d], vb[:, i + d, k]   # [B, m, A]
                tot += torch.einsum("bmx,bmy,axy->bma", ins[:, i, i + d], ins[:, i + d, k], R)
                pair = lv[..., :, None] * rv[..., None, :]  # [B, m, A, A]
                for a in range(len(nts)):                   # (max of products: no einsum)
                    if R[a].any():
                        best[..., a] = torch.maximum(best[..., a], (pair * R[a]).amax(dim=(-2, -1)))
            vb[:, i, k] = best
            ins[:, i, k] = tot
        b = torch.arange(B, device=dev)
        vbest = vb[b, 0, lens, nt["cmd"]].cpu().tolist()
        vtot = ins[b, 0, lens, nt["cmd"]].cpu().tolist()
        times.append(time.perf_counter() - t)
    best = {s: p for s, p in enumerate(vbest) if p > 0}
    tot = {s: p for s, p in enumerate(vtot) if p > 0}
    return best, tot, times[-1], times[0]


# ----------------------------------------------------------------------------- harness
SYSTEMS = [("pdl", "cpu"), ("pdl", "mps"), ("PyTorch by hand", "cpu"), ("PyTorch by hand", "mps"),
           ("Python CKY", "cpu")]


def close(a, b):
    return set(a) == set(b) and all(abs(a[s] - b[s]) <= 2e-4 * max(abs(b[s]), 1e-30) for s in b)


def run_case(n, system, dev):
    cmds = sample(n)
    if system == "pdl":
        best, tot, t, t0 = run_pdl(cmds, dev)
    elif system == "PyTorch by hand":
        best, tot, t, t0 = run_torch(cmds, dev)
    else:
        best, tot, t = run_python(cmds)
        t0 = t
    rb, rt, _ = run_python(cmds) if system != "Python CKY" else (best, tot, 0)
    ok = close(best, rb) and close(tot, rt)
    return {"understood": len(best), "ok": ok, "seconds": t, "cold": t0,
            "words": sum(len(c) for c in cmds), "ambiguous": sum(1 for s in best if tot[s] > best[s] * 1.0001)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", type=int, nargs="*", default=[500, 2000, 8000])
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--case", nargs=3)
    a = ap.parse_args()
    if a.case:
        n, system, dev = a.case
        print(json.dumps(run_case(int(n), system, dev)))
        return
    results = []
    for n in a.sizes:
        for system, dev in SYSTEMS:
            t = time.perf_counter()
            try:
                p = subprocess.run([sys.executable, __file__, "--case", str(n), system, dev], capture_output=True,
                                   text=True, timeout=a.timeout, cwd=ROOT)
                lines = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
                r = json.loads(lines[-1]) if lines else {"error": (p.stderr.strip().splitlines() or ["?"])[-1][:120]}
            except subprocess.TimeoutExpired:
                r = {"error": f"> {a.timeout:.0f} s"}
            r.update(n=n, system=system, device=dev)
            results.append(r)
            print(f"{n:6} {system:16} {dev:4} {r.get('seconds', r.get('error'))} ok={r.get('ok')} "
                  f"({time.perf_counter() - t:.1f} s)", flush=True)
    write_md(results)


def write_md(results):
    out = ["# Batched probabilistic parsing (CKY) of text-adventure commands", "",
           "The grammar of `examples/tour/21_adventure/21_adventure.lp` (12 nonterminals, 9 binary rules, 28 words);",
           f"commands sampled from it (at most {MAX_LEN} words). Each system computes, for every command, the",
           "probability of its best parse (Viterbi) and its total probability (inside algorithm); every",
           "answer is checked against plain Python CKY. Seconds; MPS and PyTorch: a second run.", "",
           "| commands | words | ambiguous | system | device | s | ok |", "|---|---|---|---|---|---|---|"]
    for r in results:
        s = f"{r['seconds']:.3f}" if "seconds" in r else r.get("error", "")
        out.append(f"| {r['n']} | {r.get('words', '')} | {r.get('ambiguous', '')} | {r['system']} | {r['device']} | "
                   f"{s} | {'✓' if r.get('ok') else ''} |")
    (HERE / "results_parser.md").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
