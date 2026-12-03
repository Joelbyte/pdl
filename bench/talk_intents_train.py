"""Train the talk model's intent reader (examples/games/vaults/talk_core.lp): a softmax over the intents,
on the very features the model reads a line with (lfeat/2 - its senses, adjacent pairs, the
first word, a number, a question's form), learned offline and written back as facts.

    python bench/talk_intents_train.py [CORPUS_DIR] [--eval LABELED.jsonl]

    CORPUS_DIR  more labelled lines ({"text", "intent"} JSON lines, *.jsonl; stress_labeled.jsonl
                is never trained on: with --eval it is the test of real players' lines)

Writes examples/games/vaults/talk_vocab.lp (the words of the corpus, for mending; the common ones),
talk_weights.lp (the general reader: gb/2, gw/3) and brannoc_weights.lp (fine-tuned on
Brannoc's own examples as well: cb/2, cw/3). The features come from the engine itself, a line
at a time (heard/1 in, lfeat(0, F) out), so training and play read lines alike.
"""
import json
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAMES = ROOT / "examples" / "games" / "vaults"   # (Ember Vaults: its talking characters' files)
sys.path.insert(0, str(ROOT / "bench"))
from talk_lib import lex_words, tokens  # noqa: E402
INTENTS = ["greet", "bye", "thanks", "ask_name", "ask_how", "ask_self", "ask_wares", "ask_price", "buy", "haggle",
           "accept", "decline", "ask_about", "ask_help", "ask_why", "insult", "praise", "small_talk",
           "tell_self", "feeling", "sympathy", "boast", "promise", "offworld", "purse"]
EX = re.compile(r'\bex\(\s*[^,]+,\s*"((?:[^"\\]|\\.)*)",\s*([a-z_]+)\s*\)')


def ex_lines(*files):
    out = []
    for f in files:
        p = GAMES / f
        if p.exists():
            out += [(t, i) for t, i in EX.findall(p.read_text()) if i in INTENTS]
    return out


def jsonl(path):
    out = []
    for line in Path(path).read_text().splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(r.get("text"), str) and r.get("intent") in INTENTS and '"' not in r["text"] and "\\" not in r["text"]:
            out.append((r["text"], r["intent"]))
    return out


def atom(s):
    return s if re.fullmatch(r"[a-z][a-zA-Z0-9_]*", s) else "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def fmt(t):
    """A term as Datalog text (the features: atoms, numbers, compounds of them)."""
    if isinstance(t, str):
        return atom(t)
    if isinstance(t, bool):
        return "true" if t else "false"
    if isinstance(t, (int, float)):
        return repr(t)
    if hasattr(t, "functor"):
        return f"{atom(t.functor)}({', '.join(fmt(a) for a in t.args)})"
    return atom(str(t))


words = tokens   # (as the engine's tok/2: talk_lib.py)


def write_vocab(texts):
    # (talk_vocab.lp is every character's: a corpus word is left out only when every character knows it
    # already - a lex/2 of the shared files; one only Brannoc's lexicon has must stay known to Lydia)
    lex = lex_words(shared_only=True)
    n = Counter(w for t in texts for w in words(t))
    vocab = sorted(set(n) - lex)
    common = sorted(w for w, k in n.items() if k >= 3)
    rows = ["% talk_vocab.lp - the words players use (from the corpus: bench/talk_intents_train.py writes it): known words,",
            "% for mending typos to; and the common ones (said three times or more), not rare."]
    for name, ws in (("vocab_w", vocab), ("common_w", common)):
        line = ""
        for w in ws:
            f = f"{name}({atom(w)}). "
            if len(line) + len(f) > 100:
                rows.append(line.rstrip())
                line = ""
            line += f
        rows.append(line.rstrip())
    (GAMES / "talk_vocab.lp").write_text("\n".join(rows) + "\n")
    return len(vocab), len(common)


def featurize(char_file, texts):
    from talk_chat import Character
    c = Character(char_file)
    e = c.e
    e.wanted = {"lfeat"}
    e.set_facts("pc", [("knight", 12, 12, 50, 1)], arity=5)
    out = []
    t0 = time.time()
    for k, t in enumerate(texts):
        e.set_facts("heard", [(t,)], arity=1)
        e.run()
        out.append(sorted({fmt(f) for (cl, f) in e.tuples("lfeat") if cl == 0}))
        if k and k % 2000 == 0:
            print(f"    {k} lines, {time.time() - t0:.0f} s", flush=True)
    return out


def train(feats, labels, weights=None, epochs=40, l2=1e-4, min_count=2, seed=0):
    import torch
    torch.manual_seed(seed)
    n = Counter(f for fs in feats for f in fs)
    vocab = sorted(f for f, k in n.items() if k >= min_count)
    ix = {f: i for i, f in enumerate(vocab)}
    rows = [[ix[f] for f in fs if f in ix] for fs in feats]
    y = torch.tensor([INTENTS.index(l) for l in labels])
    w = torch.tensor(weights if weights else [1.0] * len(labels))
    flat = torch.tensor([i for r in rows for i in r] or [0])
    offs = torch.tensor([0] + [len(r) for r in rows[:-1]]).cumsum(0)
    emb = torch.nn.EmbeddingBag(len(vocab) + 1, len(INTENTS), mode="sum")
    torch.nn.init.zeros_(emb.weight)
    bias = torch.nn.Parameter(torch.zeros(len(INTENTS)))
    opt = torch.optim.Adam(list(emb.parameters()) + [bias], lr=0.05)
    order = list(range(len(rows)))
    rng = random.Random(seed)
    for ep in range(epochs):
        rng.shuffle(order)
        for b in range(0, len(order), 256):
            idx = order[b:b + 256]
            fl = [i for j in idx for i in rows[j]]
            of = [0]
            for j in idx[:-1]:
                of.append(of[-1] + len(rows[j]))
            logits = emb(torch.tensor(fl or [len(vocab)], dtype=torch.long), torch.tensor(of)) + bias
            loss = (torch.nn.functional.cross_entropy(logits, y[idx], reduction="none") * w[idx]).mean()
            loss = loss + l2 * (emb.weight ** 2).sum()
            opt.zero_grad()
            loss.backward()
            opt.step()
    return vocab, emb.weight.detach()[:len(vocab)], bias.detach()


def predict(model, fs):
    vocab, W, b = model
    ix = {f: i for i, f in enumerate(vocab)}
    s = b.clone()
    for f in fs:
        if f in ix:
            s += W[ix[f]]
    return INTENTS[int(s.argmax())]


def write_weights(model, path, wname, bname, head, cut=0.05):
    vocab, W, b = model
    rows = [head]
    for k, i in enumerate(INTENTS):
        rows.append(f"{bname}({i}, {float(b[k]):.3f}).")
    n = 0
    for fi, f in enumerate(vocab):
        for k, i in enumerate(INTENTS):
            x = float(W[fi, k])
            if abs(x) >= cut:
                rows.append(f"{wname}({i}, {f}, {x:.3f}).")
                n += 1
    path.write_text("\n".join(rows) + "\n")
    return n


def accuracy(model, feats, labels):
    ok = sum(predict(model, fs) == l for fs, l in zip(feats, labels))
    return ok / max(1, len(labels))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    ev = sys.argv[sys.argv.index("--eval") + 1] if "--eval" in sys.argv else None
    general = ex_lines("talk_corpus.lp", "talk_corpus_distilled.lp")
    if args:
        for f in sorted(Path(args[0]).glob("*.jsonl")):
            if f.name != "stress_labeled.jsonl":
                general += jsonl(f)
    seen, uniq = set(), []
    for t, i in general:
        k = re.sub(r"[^a-z0-9 ]", "", t.lower()).strip()
        if k and k not in seen:
            seen.add(k)
            uniq.append((t, i))
    general = uniq
    own = ex_lines("brannoc.lp", "brannoc_distilled.lp")
    held = jsonl(ROOT / "bench" / "talk_heldout.jsonl")
    stress = [(t, i) for t, i in jsonl(ev)] if ev else []
    print(f"general {len(general)} lines, Brannoc's {len(own)}, held out {len(held)}, stress {len(stress)}")
    print("  " + ", ".join(f"{i} {k}" for i, k in Counter(i for _, i in general).most_common()))
    nv, nc = write_vocab([t for t, _ in general + own])
    print(f"vocab: {nv} words, {nc} common")
    for f, head in (("talk_weights.lp", "gb"), ("brannoc_weights.lp", "cb")):   # (empty, to featurize with)
        p = GAMES / f
        if not p.exists():
            p.write_text("")
    core = GAMES / "talk_bare.lp"
    core.write_text(":- include('talk_core.lp').\npersona(name, \"Someone\").\n")
    print("features: the general reader")
    fg = featurize(str(core), [t for t, _ in general + held + stress])
    gF, hF, sF = fg[:len(general)], fg[len(general):len(general) + len(held)], fg[len(general) + len(held):]
    m = train(gF, [i for _, i in general])
    print(f"  general: held out {accuracy(m, hF, [i for _, i in held]):.3f}"
          + (f", stress {accuracy(m, sF, [i for _, i in stress]):.3f}" if stress else ""))
    n = write_weights(m, GAMES / "talk_weights.lp", "gw", "gb",
                      "% talk_weights.lp - the general intent reader's weights (bench/talk_intents_train.py writes it): a\n"
                      "% bias per intent (gb/2) and a weight per intent and feature (gw/3); a line's score for an\n"
                      "% intent is its bias plus the weights of the features it has.")
    print(f"  {n} weights")
    print("features: Brannoc's reader")
    fb = featurize("brannoc.lp", [t for t, _ in general + own + held + stress])
    a, b2 = len(general), len(general) + len(own)
    bF, bH, bS = fb[:b2], fb[b2:b2 + len(held)], fb[b2 + len(held):]
    labels = [i for _, i in general + own]
    m2 = train(bF, labels, weights=[1.0] * a + [3.0] * len(own))
    print(f"  Brannoc: held out {accuracy(m2, bH, [i for _, i in held]):.3f}"
          + (f", stress {accuracy(m2, bS, [i for _, i in stress]):.3f}" if stress else ""))
    n = write_weights(m2, GAMES / "brannoc_weights.lp", "cw", "cb",
                      "% brannoc_weights.lp - the intent reader fine-tuned to Brannoc: trained on the general corpus\n"
                      "% and his own examples (weighted three times) with his lexicon (bench/talk_intents_train.py writes it).")
    print(f"  {n} weights")
    core.unlink()


if __name__ == "__main__":
    main()
