"""Brannoc's oaths at work (examples/games/vaults/talk_swear.lp, brannoc_swear.lp): the same lines
talked at several attitudes, each reply shown with what was put in (place, level, the entry) - to
read whether it sounds natural and to tune the two dials.

    PDL_LLM=off python bench/talk_swear_sample.py                      # levels 2 4 6, his dials
    PDL_LLM=off python bench/talk_swear_sample.py --density 50 --insult 2 --levels 3 5 --seeds 7 11
    PDL_LLM=off python bench/talk_swear_sample.py --count               # only the counts per level

Counts at the end: replies with an oath, by place, and the mean level of what was said."""
import argparse
import collections
import os
import sys
from pathlib import Path

os.environ.setdefault("PDL_LLM", "off")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from talk_chat import Character  # noqa: E402

LINES = [
    "hello", "who are you?", "tell me about the kobolds", "what about spiders?", "how much is a potion?",
    "tell me about the warden", "where are the stairs?", "what do you sell?", "tell me about your brother",
    "any advice?", "can I help?", "what happened?", "what is the reward?", "where do you get your meat?",
    "how are you", "is it dangerous down there?", "what lives on the third level?", "do you have a cat?",
    "tell me about the ember", "I'll buy a torch", "yes", "what is the deepest level?", "thanks", "bye",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", type=int, nargs="*", default=[2, 4, 6])
    ap.add_argument("--seeds", type=int, nargs="*", default=[7])
    ap.add_argument("--density", type=int, help="swear_density/1 (else his own)")
    ap.add_argument("--insult", type=int, help="swear_insult/1 (else his own)")
    ap.add_argument("--count", action="store_true", help="the counts only")
    ap.add_argument("--say", nargs="*", help="these lines instead of the script")
    a = ap.parse_args()
    c = Character("brannoc.lp")
    lex = {}
    lines = a.say or LINES
    for lvl in a.levels:
        n, places, levels = 0, collections.Counter(), []
        for seed in a.seeds:
            c.reset(seed=seed)
            c.e.set_facts("gfact", [("stolen", "copper_coil"), ("q_kobolds", "untold")], arity=2)
            c.e.set_facts("att", [(seed, lvl, 0.0)], arity=3)
            if a.density is not None:
                c.e.set_facts("swear_density", [(a.density,)], arity=1)
            if a.insult is not None:
                c.e.set_facts("swear_insult", [(a.insult,)], arity=1)
            if not a.count:
                print(f"== attitude {lvl}, seed {seed}")
            for line in lines:
                r = c.say(line)
                sw = sorted(c.e.tuples("sworn")) if "sworn" in c.e.rels else []
                if not lex:   # (the lexicon, once the program has run)
                    lex.update({int(i): (str(t), str(k), int(lv)) for i, t, k, lv, _, _ in c.e.tuples("swear")})
                n += bool(sw)
                for place, i in sw:
                    places[str(place)] += 1
                    levels.append(lex[int(i)][2])
                if not a.count:
                    tag = "  ".join(f"{p}:{lex[int(i)][0]}({lex[int(i)][2]})" for p, i in sw)
                    print(f"> {line}\n  {r['reply'][0] if r['reply'] else '(nothing)'}" + (f"\n      [{tag}]" if tag else ""))
        total = len(lines) * len(a.seeds)
        mean = sum(levels) / len(levels) if levels else 0
        print(f"-- attitude {lvl}: {n}/{total} replies with an oath ({100 * n / total:.0f}%), "
              f"places {dict(places)}, mean level {mean:.2f}")


if __name__ == "__main__":
    main()
