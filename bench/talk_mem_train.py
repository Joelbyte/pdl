"""Train the case memory (examples/games/vaults/talk_mem.lp): an encoder of player lines and a prototype
per group of lines that mean the same thing, written as facts for retrieval in Datalog.

    python bench/talk_mem_train.py MEMORY_DIR [--dims 32] [--char brannoc]

MEMORY_DIR holds groups as JSON lines: {"group", "topic", "prev", "trust", "lines", "replies"}.
A line's vector is the sum of its pieces' vectors - each word (w:), each character trigram of
each word with its edges (t:, so typos land near), and the topic just talked of (p:, so "why?"
finds the right group) - and a group's score is the cosine of that vector with the group's
prototype. Trained as a classifier over the groups (cosine logits, a scale), with two lines of
each group held out to test on. Writes examples/games/CHAR_memory.lp: mdim/1, pvec/3 (piece,
dimension, value), key/3 (group, dimension, value), gtopic/2, gprev/2, gtrust/2, greply/3.
"""
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAMES = ROOT / "examples" / "games" / "vaults"   # (Ember Vaults: its talking characters' files)
sys.path.insert(0, str(ROOT / "bench"))
from talk_lib import stop_words, tokens  # noqa: E402

words = tokens   # (a line's words as the engine's tok/2 makes them: the w: and t: pieces must be the ones it looks up)


FEATS = {}


def engine_features(texts, char):
    """The reader's features of each line (lfeat(0, F), as atoms), from the engine itself."""
    from talk_chat import Character
    c = Character(f"{char}.lp")
    c.no_memory()
    e = c.e
    e.wanted = {"mfa"}
    e.set_facts("pc", [("knight", 12, 12, 50, 1)], arity=5)
    for t in texts:
        if t in FEATS:
            continue
        e.set_facts("heard", [(t,)], arity=1)
        e.run()
        FEATS[t] = sorted("f:" + a for (a,) in e.tuples("mfa"))


def pieces(text, prev=None):
    out = set(FEATS.get(text, []))
    for w in words(text):
        out.add("w:" + w)
        a = "<" + w + ">"
        for i in range(len(a) - 2):
            out.add("t:" + a[i:i + 3])
    if prev:
        out.add("p:" + prev)
    return sorted(out)


def atom(s):
    return s if re.fullmatch(r"[a-z][a-zA-Z0-9_]*", s) else "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


GSTOP = stop_words()   # (talk_words.lp's stop_w/2: the words the line's own (talk_know.lp's k_cw/1) leave out too)


def load(d):
    groups = []
    files = sorted(Path(d).glob("*.jsonl"), key=lambda f: (f.name.startswith("pool_"), f.name))

    def name(line):
        try:
            return json.loads(line).get("group")
        except (json.JSONDecodeError, AttributeError):
            return None
    pooled = {name(x) for f in files if f.name.startswith("pool_") for x in f.read_text().splitlines()} - {None}
    for f in files:   # (answer pools, pool_*.jsonl - bench/talk_pools.py: they take the place of the groups of their names)
        lines = f.read_text().splitlines()
        if not f.name.startswith("pool_"):
            lines = [x for x in lines if name(x) not in pooled]
        for line in lines:
            try:
                g = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not (isinstance(g.get("group"), str) and g.get("lines") and g.get("replies")):
                continue
            g["lines"] = [l for l in g["lines"] if isinstance(l, str) and '"' not in l and "\\" not in l]
            ok = [isinstance(r, str) and '"' not in r and "\\" not in r for r in g["replies"]]
            if isinstance(g.get("scores"), list) and len(g["scores"]) == len(g["replies"]):   # (a pool's: rated)
                g["scores"] = [x for x, keep in zip(g["scores"], ok) if keep]
            else:
                g.pop("scores", None)
            g["replies"] = [r for r, keep in zip(g["replies"], ok) if keep]
            if len(g["lines"]) >= 4 and g["replies"]:
                groups.append(g)
    seen, out = set(), []
    for g in groups:   # (unique ids)
        k = g["group"]
        while k in seen:
            k += "_x"
        seen.add(k)
        g["group"] = k
        out.append(g)
    return out


def main():
    import torch
    d = Path(sys.argv[1])
    dims = int(sys.argv[sys.argv.index("--dims") + 1]) if "--dims" in sys.argv else 32
    char = sys.argv[sys.argv.index("--char") + 1] if "--char" in sys.argv else "brannoc"
    rng = random.Random(3)
    groups = load(d)
    topics = sorted({g.get("topic") or "none" for g in groups} | {g["prev"] for g in groups if g.get("prev")})
    if "--words-only" not in sys.argv:
        engine_features([l for g in groups for l in g["lines"]], char)
        print(f"engine features for {len(FEATS)} lines")
    train, test = [], []
    for gi, g in enumerate(groups):
        ls = g["lines"][:]
        rng.shuffle(ls)
        held = ls[:2] if len(ls) >= 8 else []
        for l in ls[len(held):]:
            train.append((l, g.get("prev"), gi))
        for l in held:
            test.append((l, g.get("prev"), gi))
    print(f"{len(groups)} groups, {len(train)} lines to train on, {len(test)} held out; {len(topics)} topics")
    # (lines of a group with no "prev" are seen with a random topic too: the topic must not decide them)
    ex = []
    for l, prev, gi in train:
        ex.append((pieces(l, prev), gi))
        if not prev:
            ex.append((pieces(l, rng.choice(topics)), gi))
    n = Counter(p for ps, _ in ex for p in ps)
    mc = int(sys.argv[sys.argv.index("--min") + 1]) if "--min" in sys.argv else 2
    vocab = sorted(p for p, k in n.items() if k >= mc or p.startswith("p:"))
    ix = {p: i for i, p in enumerate(vocab)}
    emb = torch.nn.EmbeddingBag(len(vocab) + 1, dims, mode="sum")
    proto = torch.nn.Parameter(torch.randn(len(groups), dims) * 0.1)
    scale = float(sys.argv[sys.argv.index("--scale") + 1]) if "--scale" in sys.argv else 12.0
    opt = torch.optim.Adam(list(emb.parameters()) + [proto], lr=0.02)
    rows = [([ix[p] for p in ps if p in ix] or [len(vocab)], gi) for ps, gi in ex]

    def enc(batch):
        flat = [i for r, _ in batch for i in r]
        offs = [0]
        for r, _ in batch[:-1]:
            offs.append(offs[-1] + len(r))
        v = emb(torch.tensor(flat), torch.tensor(offs))
        return torch.nn.functional.normalize(v, dim=1)

    epochs = int(sys.argv[sys.argv.index("--epochs") + 1]) if "--epochs" in sys.argv else 30
    for ep in range(epochs):
        rng.shuffle(rows)
        for b in range(0, len(rows), 128):
            batch = rows[b:b + 128]
            drop = float(sys.argv[sys.argv.index("--drop") + 1]) if "--drop" in sys.argv else 0.3
            batch = [([i for i in r if rng.random() > drop] or r[:1], g) for r, g in batch]   # (pieces dropped at random)
            v = enc(batch)
            logits = scale * v @ torch.nn.functional.normalize(proto, dim=1).T
            loss = torch.nn.functional.cross_entropy(logits, torch.tensor([g for _, g in batch]))
            opt.zero_grad()
            loss.backward()
            opt.step()

    with torch.no_grad():
        P = torch.nn.functional.normalize(proto, dim=1)

        def best(line, prev):
            r = [ix[p] for p in pieces(line, prev) if p in ix] or [len(vocab)]
            v = enc([(r, 0)])[0]
            s = P @ v
            top = torch.topk(s, 2)
            return int(top.indices[0]), float(top.values[0]), float(top.values[0] - top.values[1])

        ok = sum(best(l, prev)[0] == gi for l, prev, gi in test)
        tp = sum((groups[best(l, prev)[0]].get("topic") == groups[gi].get("topic")) for l, prev, gi in test)
        print(f"held-out lines: {ok}/{len(test)} to the right group ({100 * ok / max(1, len(test)):.1f}%), "
              f"right topic {100 * tp / max(1, len(test)):.1f}%")
        sc = sorted(best(l, prev)[1] for l, prev, gi in test)
        print(f"  best cosine: median {sc[len(sc) // 2]:.2f}, 10th percentile {sc[len(sc) // 10]:.2f}")
        W = emb.weight[:len(vocab)]
        rows_out = ["% " + f"{char}_memory.lp - {char}'s case memory (bench/talk_mem_train.py writes it): the encoder's piece",
                    "% vectors (pvec/3), a prototype per group of lines that mean the same thing (key/3), and each",
                    "% group's topic, the topic it follows (gprev/2), the trust it needs and its replies (greply/3), rated (grate/3),",
                    "% and the words its lines are made of (gword/2).",
                    "memory_mode(on)."]
        rows_out += [f"mdim({k})." for k in range(dims)]
        for p, i in ix.items():
            rows_out.append(" ".join(f"pvec({atom(p)}, {k}, {float(W[i, k]):.3f})." for k in range(dims)))
        for gi, g in enumerate(groups):
            gid = atom(g["group"])
            rows_out.append(" ".join(f"key({gid}, {k}, {float(P[gi, k]):.3f})." for k in range(dims)))
            rows_out.append(f"gtopic({gid}, {atom(str(g.get('topic') or 'none'))}).")
            if g.get("prev"):
                rows_out.append(f"gprev({gid}, {atom(str(g['prev']))}).")
            if isinstance(g.get("trust"), int) and g["trust"] > 0:
                rows_out.append(f"gtrust({gid}, {g['trust']}).")
            for k, r in enumerate(g["replies"]):
                rows_out.append(f'greply({gid}, {k}, "{r}").')
            for k, x in enumerate(g.get("scores") or []):   # (a pool's ratings: bench/talk_pools.py)
                rows_out.append(f"grate({gid}, {k}, {float(x):.2f}).")
            gw = sorted({w for l in g["lines"] for w in tokens(l) if len(w) >= 4 and w not in GSTOP})
            if gw:   # (the words its lines are made of: a sure answer needs the line's own words among them)
                rows_out.append(" ".join(f"gword({gid}, {atom(w)})." for w in gw))
        key_of = lambda x: tuple(sorted(re.sub(r"[^a-z0-9 ]", "", l.lower()) for l in x["lines"]))
        by_lines = {}
        for x in groups:
            by_lines.setdefault(key_of(x), []).append(x)
        for same in by_lines.values():   # (a secret's guarded twin gives way to it, trusted)
            for x in same:
                for y in same:
                    if x is not y and not x.get("trust") and isinstance(y.get("trust"), int) and y["trust"] > 0:
                        rows_out.append(f"gguard({atom(x['group'])}, {atom(y['group'])}).")
        rows_out = list(dict.fromkeys(rows_out))
        (GAMES / f"{char}_memory.lp").write_text("\n".join(rows_out) + "\n")
        print(f"wrote {char}_memory.lp: {len(vocab)} pieces x {dims}, {len(groups)} groups")
        (ROOT / "bench" / f"talk_mem_heldout_{char}.jsonl").write_text(
            "".join(json.dumps({"text": l, "prev": prev, "group": groups[gi]["group"]}) + "\n" for l, prev, gi in test))


if __name__ == "__main__":
    main()
