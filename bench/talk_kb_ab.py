"""A/B of talking from knowledge (examples/games/vaults/talk_know.lp) against the talk without it: the same
conversations played both ways; each pair written blind (A and B in a random order) for a rater,
who judges which whole conversation is better; the key kept apart.

    PDL_LLM=off python bench/talk_kb_ab.py play CONVS.json [--char brannoc]
        -> bench/talk_kb_work/kb_ab_pairs.json (for the rater), kb_ab_key.json
    python bench/talk_kb_ab.py score      reads kb_ab_ratings.json ([{"id", "better": "A"|"B"|"same"}])
"""
import json
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("PDL_LLM", "off")
ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "bench" / "talk_kb_work"
sys.path.insert(0, str(ROOT / "bench"))


def play(convs_path, char):
    from talk_probe import play as run
    convs = json.loads(Path(convs_path).read_text())
    on, off = run(char, convs, kb=True), run(char, convs, kb=False)
    rng = random.Random(5)
    pairs, key = [], {}
    for i, (a, b) in enumerate(zip(on, off)):
        if [t["reply"] for t in a] == [t["reply"] for t in b]:
            continue
        first = rng.random() < 0.5
        show = lambda c: [[t["player"], t["reply"]] for t in c]
        pairs.append({"id": i, "A": show(a if first else b), "B": show(b if first else a)})
        key[i] = "A" if first else "B"
    (WORK / "kb_ab_pairs.json").write_text(json.dumps(pairs, indent=1))
    (WORK / "kb_ab_key.json").write_text(json.dumps(key))
    print(f"{len(convs)} conversations, {len(pairs)} that differ -> {WORK / 'kb_ab_pairs.json'}")


def score():
    key = {int(k): v for k, v in json.loads((WORK / "kb_ab_key.json").read_text()).items()}
    won = lost = same = 0
    for r in json.loads((WORK / "kb_ab_ratings.json").read_text()):
        if r["better"] == "same":
            same += 1
        elif r["better"] == key[int(r["id"])]:
            won += 1
        else:
            lost += 1
    print(f"with knowledge: better {won}, worse {lost}, the same {same}; "
          f"preferred {100 * won / max(1, won + lost):.0f}% where a preference was given")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "score":
        score()
    elif len(a) >= 2 and a[0] == "play":
        play(a[1], a[a.index("--char") + 1] if "--char" in a else "brannoc")
    else:
        sys.exit(__doc__)
