"""A/B of the case memory against the rules alone: held-out memory lines, each asked in its
context (the topic it follows), answered by both; written blind (A/B shuffled) for a judge.

    python bench/talk_mem_ab.py N OUT.jsonl      # N lines sampled
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
from talk_chat import Character  # noqa: E402


def ask(c, line, prev):
    c.reset()
    if prev:
        c.e.set_facts("mem_topic", [(prev,)], arity=1)
        c.e.set_facts("about", [(prev,)], arity=1)
        c.e.set_facts("recent", [(prev, 0)], arity=2)
    c.e.set_facts("met#0", [(0,)], arity=1) if "met#0" in c.e.arity else None
    i = c.say(line)
    return (i["reply"][0] if i["reply"] else "(nothing)"), str(i["move"][0]) if i["move"] else "-"


def main():
    n, out = int(sys.argv[1]), Path(sys.argv[2])
    rows = [json.loads(l) for l in (ROOT / "bench" / "talk_mem_heldout_brannoc.jsonl").read_text().splitlines()]
    random.Random(5).shuffle(rows)
    rows = rows[:n]
    mem, rules = Character(), Character()
    rules.no_memory()
    rng = random.Random(9)
    with out.open("w") as f:
        for k, r in enumerate(rows):
            a, am = ask(mem, r["text"], r["prev"])
            b, bm = ask(rules, r["text"], r["prev"])
            swap = rng.random() < 0.5
            f.write(json.dumps({"id": k, "prev_topic": r["prev"], "line": r["text"],
                                "A": b if swap else a, "B": a if swap else b,
                                "_memory_is": "B" if swap else "A", "_moves": [am, bm]}) + "\n")
    print(f"{len(rows)} lines written to {out}")


if __name__ == "__main__":
    main()
