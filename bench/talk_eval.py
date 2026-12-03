"""How well the talk model understands what it was not taught: the corpus lines held out by
bench/talk_distill.py (the intent of each, alone), and whole conversations written apart from
the training data (each turn's intent and the character's move).

    python bench/talk_eval.py [DIALOGUES.jsonl]     # default: bench/talk_dialogues.jsonl
    python bench/talk_eval.py --misses              # and what went wrong
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
from talk_chat import Character  # noqa: E402


INFO = {"tell", "no_idea", "name", "how_am_i", "small", "hint", "pleased", "hurt_by"}


def kind(move):
    return move.split("(")[0] if isinstance(move, str) else (move.name if hasattr(move, "name") else str(move).split("(")[0])


def first(x):
    return x[0] if x else None


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    misses = "--misses" in sys.argv
    c = Character()
    c.say("hello")   # (warm: the corpus is counted once)
    held = [json.loads(l) for l in (ROOT / "bench" / "talk_heldout.jsonl").read_text().splitlines() if l.strip()]
    ok, wrong, ms = 0, Counter(), []
    for r in held:
        c.reset()
        i = c.say(r["text"])
        ms.append(i["ms"])
        got = first(i["meant"])
        if got == r["intent"]:
            ok += 1
        else:
            wrong[(r["intent"], got)] += 1
            if misses:
                print(f"  held: {r['text']!r}: {r['intent']} -> {got}")
    print(f"held-out lines: {ok}/{len(held)} intents right ({100 * ok / max(1, len(held)):.1f}%)")
    for (want, got), n in wrong.most_common(8):
        print(f"    {want} read as {got}: {n}")
    life = ROOT / "bench" / "talk_heldout_brannoc.jsonl"   # (his own topics, asked as players would)
    if life.exists():
        lr = [json.loads(l) for l in life.read_text().splitlines() if l.strip()]
        ok = 0
        for r in lr:
            c.reset()
            i = c.say(r["text"])
            mv = str(first(i["move"]))
            want = f"tell({r['topic']})" if r["intent"] == "ask_about" else "tell(self)"
            good = mv == want or (mv.startswith("answer(") and (f"({r['topic']}" in mv or f", {r['topic']}" in mv)) \
                or (r["intent"] != "ask_about" and mv == "answer(describe(self))")
            ok += good
            if misses and not good:
                print(f"  life: {r['text']!r}: {want} -> {mv}")
        print(f"his topics, held out: {ok}/{len(lr)} answered with the right topic ({100 * ok / max(1, len(lr)):.1f}%)")
    path = Path(args[0]) if args else ROOT / "bench" / "talk_dialogues.jsonl"
    if path.exists():
        dl = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
        ti = tm = n = whole = 0
        mwrong = Counter()
        for d in dl:
            c.reset(("knight", d.get("hp", 12), d.get("max", 12), d.get("gold", 50), 1))
            good = True
            for t in d["turns"]:
                i = c.say(t["say"])
                ms.append(i["ms"])
                n += 1
                gi, gm = first(i["meant"]), kind(str(first(i["move"])))
                ti += gi == t["intent"]
                good_m = gm == t["move"] or (gm == "answer" and t["move"] in INFO)   # (an answer from knowledge)
                tm += good_m
                if not good_m:
                    good = False
                    mwrong[(t["move"], gm)] += 1
                    if misses:
                        print(f"  {d['id']}: {t['say']!r}: {t['intent']}/{t['move']} -> {gi}/{gm}  [{first(i['reply'])}]")
            whole += good
        print(f"conversations: {len(dl)}, {n} turns: intents {100 * ti / n:.1f}%, moves {100 * tm / n:.1f}%, "
              f"conversations without a slip {whole}/{len(dl)}")
        for (want, got), k in mwrong.most_common(8):
            print(f"    {want} answered as {got}: {k}")
    sp = ROOT / "bench" / "talk_stress_labeled.jsonl"   # (players' lines that broke him, labelled; their talk before)
    if sp.exists():
        from talk_replay import player_lines
        rows = [json.loads(l) for l in sp.read_text().splitlines() if l.strip()]
        ok, wrong = 0, Counter()
        for r in rows:
            c.reset()
            for p in player_lines(r.get("context", [])):
                c.say(p)
            i = c.say(r["text"])
            got = first(i["meant"])
            ok += got == r["intent"]
            if got != r["intent"]:
                wrong[(r["intent"], got)] += 1
                if misses:
                    print(f"  stress: {r['text']!r}: {r['intent']} -> {got}")
        print(f"stress-test lines, in their conversations: {ok}/{len(rows)} intents right ({100 * ok / max(1, len(rows)):.1f}%)")
        for (want, got), k in wrong.most_common(8):
            print(f"    {want} read as {got}: {k}")
    ms.sort()
    print(f"time per line: median {ms[len(ms) // 2]:.0f} ms, 95th {ms[int(len(ms) * .95)]:.0f} ms")


if __name__ == "__main__":
    t = time.time()
    main()
