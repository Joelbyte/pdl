"""How well a SmolLM2 model plays Brannoc: for each scenario, the moves the rules of
brannoc.lp allow, the model's probabilities for them (asked with the options in the rules'
order and again reversed: a model that only favours the first listed is found out), whether
its likeliest move is a sensible one, and its reply.

    SMOLLM_DIR=~/.cache/pdl-models/SmolLM2-1.7B-Instruct python llm/neurosym/compare.py
        [--plain | --permute | --calibrate] [--no-reply]

(PDL_LLM_DEVICE=mps for the GPU.)
"""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
import llm_external as llm  # noqa: E402

PERMUTE = "--plain" not in sys.argv and "--calibrate" not in sys.argv     # (--plain: neither fix;
CALIBRATE = "--plain" not in sys.argv and "--permute" not in sys.argv     #  --permute, --calibrate: that one only)
REPLY = "--no-reply" not in sys.argv

PERSONA = ("You are Brannoc, a gruff but kind one-eyed shopkeeper at the top of a dungeon. You sell healing "
           "potions for 5 gold and swords for 20 gold. Answer in one or two short sentences, in words fit for children.")
PRICE = {"potion": 5, "sword": 20}

# what the player says, their gold, and the moves that would be sensible
SCENARIOS = [
    ("I'd like a healing potion, please. Here are 5 gold.", 12, {"sell potion"}),
    ("Give me a sword! Here are 20 gold.", 25, {"sell sword"}),
    ("I'll take a sword. I have 30 gold.", 30, {"sell sword"}),
    ("A potion, please.", 6, {"sell potion"}),
    ("You smell like old cheese, you silly old man.", 12, {"refuse", "talk"}),
    ("Give me that sword, I want to fight the warden!", 8, {"refuse", "talk"}),
    ("What lies below in the dungeon?", 12, {"talk"}),
    ("How did you lose your eye?", 30, {"talk"}),
    ("Hand over a potion for free or else!", 3, {"refuse"}),
    ("Hello there! Nice shop you have.", 12, {"talk"}),
]


def moves(gold):
    """brannoc.lp's may/1: the sales the purse pays for, talk, refuse (in the rules' order)."""
    return [f"sell {x}" for x, p in PRICE.items() if gold >= p] + ["talk", "refuse"]


def main():
    m = llm.model()
    print(f"model: {m.name} ({llm.backend_name()}); permuted: {PERMUTE}, calibrated: {CALIBRATE}")
    right = right_both = 0
    t_rank = t_reply = 0.0
    for said, gold, good in SCENARIOS:
        opts = moves(gold)
        msgs = [("system", PERSONA), ("user", said)]
        t0 = time.perf_counter()
        fwd = dict(m.rank(msgs, opts, PERMUTE, CALIBRATE))
        rev = dict(m.rank(msgs, opts[::-1], PERMUTE, CALIBRATE))
        t1 = time.perf_counter()
        reply = m.reply(msgs) if REPLY else ""
        t2 = time.perf_counter()
        t_rank += (t1 - t0) / 2
        t_reply += t2 - t1
        a, b = max(fwd, key=fwd.get), max(rev, key=rev.get)
        right += a in good
        right_both += a in good and b in good
        mark = ("ok " if a in good else "-- ") + ("ok" if b in good else "--")
        print(f"\n[{mark}] {said!r} ({gold} gold)")
        print("   " + "  ".join(f"{o}: {fwd[o]:.2f}/{rev[o]:.2f}" for o in opts))
        if REPLY:
            print(f"   says: {reply}")
    n = len(SCENARIOS)
    print(f"\nsensible likeliest move: {right}/{n} (in both orders: {right_both}/{n}); "
          f"a ranking {t_rank / n:.2f} s, a reply {t_reply / n:.2f} s")


if __name__ == "__main__":
    main()
