"""Refine Brannoc's intent reader from the weights it has, on new labelled lines - without the corpus it
was first trained on (bench/talk_intents_train.py's 17,000 lines are no longer kept).

    PDL_LLM=off python bench/talk_intents_refine.py [--lam 0.03] [--write]

Reads examples/games/vaults/brannoc_weights.lp (cb/2, cw/3) as the starting point; trains on the
general corpus (talk_corpus.lp, talk_corpus_distilled.lp), his ex/3 lines (three times) and
bench/talk_brannoc/*.jsonl ({"text", "intent"}, six times; a sixth held out), held near the old
weights by an L2 pull (--lam). Prints accuracy before and after on bench/talk_heldout_brannoc.jsonl,
bench/talk_heldout.jsonl, bench/talk_stress_labeled.jsonl and the held-out new lines; with --write,
writes brannoc_weights.lp. Keep the result only if no set gets worse (2026-12-03: lam 0.03 -
heldout_brannoc 0.797 -> 0.797, heldout 0.816 -> 0.823, stress 0.659 -> 0.667, the new lines 0.496 -> 0.564).
"""
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
from talk_intents_train import GAMES, INTENTS, accuracy, ex_lines, featurize, jsonl, write_weights  # noqa: E402


def load(path):
    import torch
    b = torch.zeros(len(INTENTS))
    W = {}
    for ln in Path(path).read_text().splitlines():
        m = re.match(r"cb\((\w+), (-?[\d.]+)\)\.", ln)
        if m:
            b[INTENTS.index(m.group(1))] = float(m.group(2))
            continue
        m = re.match(r"cw\((\w+), (.*), (-?[\d.]+)\)\.$", ln)
        if m:
            W.setdefault(m.group(2), torch.zeros(len(INTENTS)))[INTENTS.index(m.group(1))] = float(m.group(3))
    vocab = sorted(W)
    return vocab, torch.stack([W[f] for f in vocab]), b


def main():
    import torch
    lam = float(sys.argv[sys.argv.index("--lam") + 1]) if "--lam" in sys.argv else 0.03
    old = load(GAMES / "brannoc_weights.lp")
    general = ex_lines("talk_corpus.lp", "talk_corpus_distilled.lp")
    own = ex_lines("brannoc.lp", "brannoc_distilled.lp")
    new = [r for f in sorted((ROOT / "bench" / "talk_brannoc").glob("*.jsonl")) for r in jsonl(f)]
    rng = random.Random(0)
    shuf = new[:]
    rng.shuffle(shuf)
    k = len(shuf) // 6
    held, tr = shuf[:k], shuf[k:]
    sets = {"heldout_brannoc": jsonl(ROOT / "bench/talk_heldout_brannoc.jsonl"), "heldout": jsonl(ROOT / "bench/talk_heldout.jsonl"),
            "stress_labeled": jsonl(ROOT / "bench/talk_stress_labeled.jsonl"), "new_held": held, "new_all": new}
    train = general + own + tr
    F = featurize("brannoc.lp", [t for t, _ in train] + [t for v in sets.values() for t, _ in v])
    Ftr, Fev = F[:len(train)], F[len(train):]

    def evaluate(m):
        k, res = 0, {}
        for name, v in sets.items():
            res[name] = round(accuracy(m, Fev[k:k + len(v)], [i for _, i in v]), 3)
            k += len(v)
        return res

    print("before", evaluate(old), flush=True)
    ov, oW, ob = old
    n = Counter(f for fs in Ftr for f in fs)
    vocab = sorted(set(ov) | {f for f, c in n.items() if c >= 2})
    ix = {f: i for i, f in enumerate(vocab)}
    W0 = torch.zeros(len(vocab), len(INTENTS))
    for j, f in enumerate(ov):
        W0[ix[f]] = oW[j]
    W, b = torch.nn.Parameter(W0.clone()), torch.nn.Parameter(ob.clone())
    opt = torch.optim.Adam([W, b], lr=0.01)
    rows = [[ix[f] for f in fs if f in ix] for fs in Ftr]
    y = torch.tensor([INTENTS.index(i) for _, i in train])
    wt = torch.tensor([1.0] * len(general) + [3.0] * len(own) + [6.0] * len(tr))
    order = list(range(len(rows)))
    for _ in range(12):
        rng.shuffle(order)
        for s in range(0, len(order), 256):
            idx = order[s:s + 256]
            logits = torch.stack([W[rows[j]].sum(0) if rows[j] else torch.zeros(len(INTENTS)) for j in idx]) + b
            loss = (torch.nn.functional.cross_entropy(logits, y[idx], reduction="none") * wt[idx]).mean() + lam * ((W - W0) ** 2).sum()
            opt.zero_grad()
            loss.backward()
            opt.step()
    m = (vocab, W.detach(), b.detach())
    print("after", evaluate(m), flush=True)
    if "--write" in sys.argv:
        n = write_weights(m, GAMES / "brannoc_weights.lp", "cw", "cb",
                          "% brannoc_weights.lp - the intent reader fine-tuned to Brannoc: trained on the general corpus\n"
                          "% and his own examples (weighted three times) with his lexicon (bench/talk_intents_train.py), then\n"
                          "% refined from those weights on bench/talk_brannoc/*.jsonl (bench/talk_intents_refine.py).")
        print(f"wrote brannoc_weights.lp: {n} weights")


if __name__ == "__main__":
    main()
