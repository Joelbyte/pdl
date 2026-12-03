"""Fine-tune the talk model's intent reader to one character, as bench/talk_intents_train.py does
for Brannoc - without training the general reader again (talk_weights.lp, talk_vocab.lp and
brannoc_weights.lp are left as they are).

    python bench/talk_intents_char.py CHAR [CORPUS_DIR]      # e.g. lydia bench/talk_lydia

Trains on the general corpus (talk_corpus.lp, talk_corpus_distilled.lp) and the character's own
lines - its ex/3 facts (CHAR.lp, CHAR_distilled.lp) and CORPUS_DIR/*.jsonl ({"text", "intent"}),
weighted three times; a sixth of the character's own lines is held out to test on. The features
come from the character's program itself (lfeat/2). Writes examples/games/CHAR_weights.lp (cb/2,
cw/3), which the character includes instead of talk_weights.lp.
"""
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
from talk_intents_train import GAMES, accuracy, ex_lines, featurize, jsonl, train, write_weights  # noqa: E402


def norm(t):
    return re.sub(r"[^a-z0-9 ]", "", t.lower()).strip()


def main():
    char = sys.argv[1]
    corpus = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "bench" / f"talk_{char}"
    general, seen = [], set()
    for t, i in ex_lines("talk_corpus.lp", "talk_corpus_distilled.lp"):
        if norm(t) and norm(t) not in seen:
            seen.add(norm(t))
            general.append((t, i))
    own = ex_lines(f"{char}.lp", f"{char}_distilled.lp")
    for f in sorted(corpus.glob("*.jsonl")) if corpus.exists() else []:
        own += jsonl(f)
    own = [(t, i) for t, i in dict((norm(t), (t, i)) for t, i in own).values()]
    rng = random.Random(0)
    rng.shuffle(own)
    k = len(own) // 6
    held, own = own[:k], own[k:]
    print(f"general {len(general)} lines, {char}'s own {len(own)}, held out {len(held)}")
    print("  own: " + ", ".join(f"{i} {n}" for i, n in Counter(i for _, i in own).most_common()))
    print(f"features: {char}'s reader")
    f = featurize(f"{char}.lp", [t for t, _ in general + own + held])
    a, b = len(general), len(general) + len(own)
    m0 = train(f[:a], [i for _, i in general])
    print(f"  general only: {char}'s held out {accuracy(m0, f[b:], [i for _, i in held]):.3f}")
    m = train(f[:b], [i for _, i in general + own], weights=[1.0] * a + [3.0] * len(own))
    print(f"  fine-tuned:   {char}'s held out {accuracy(m, f[b:], [i for _, i in held]):.3f}")
    n = write_weights(m, GAMES / f"{char}_weights.lp", "cw", "cb",
                      f"% {char}_weights.lp - the intent reader fine-tuned to {char}: trained on the general corpus and\n"
                      f"% {char}'s own lines (weighted three times) with {char}'s lexicon (bench/talk_intents_char.py writes it).")
    print(f"wrote {char}_weights.lp: {n} weights")


if __name__ == "__main__":
    main()
