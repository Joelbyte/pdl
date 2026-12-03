"""The hard cases of talk, played: sources, seeing, misquotes, old topics after a digression, what
came first, what nobody knows, an offer declined and another accepted, initiative. Prints each
conversation; with --no-kb the same with talking from knowledge off (talk_know.lp: what it was
without), for comparison; --json writes them for a rater.

    PDL_LLM=off python bench/talk_probe.py [--char brannoc] [--no-kb] [--json OUT] [--depth 3]
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("PDL_LLM", "off")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
from talk_chat import Character  # noqa: E402

PROBES = {
    "brannoc": [
        ["tell me about your brother", "who told you the warden kept him?", "did you see it happen?",
         "you said you saw corwin die", "when was that?"],
        ["what is the ember?", "who found it?", "was that before the warden came?", "why is it down there?"],
        ["tell me about the warden", "how much is a potion?", "no thanks", "anyway, you said the warden never sleeps. how do you know?"],
        ["do you have a cat?", "where did he come from?", "did you see him come up?", "tell me more", "ok"],
        ["what happened to your eye?", "who did that?", "were you there when it happened?", "that's not true"],
        ["how much for a blade?", "too dear", "how much is a potion then?", "fine, i'll take the potion"],
        ["hello", "ok", "hmm", "tell me about the stairs", "go on"],
        ["what lies below?", "tell me about the ghouls", "and the ogres?", "who told you about them?"],
    ],
}


def play(char, convs, kb=True, depth=None):
    c = Character(f"{char}.lp")
    out = []
    for conv in convs:
        c.reset(seed=7)
        if not kb and "kknows" in c.e.arity:
            c.e.set_facts("kknows", [], arity=3)
        if depth is not None:
            c.e.set_facts("gfact", [("depth", depth)], arity=2)
        turns = []
        for line in conv:
            r = c.say(line)
            turns.append({"player": line, "reply": str(r["reply"][0]) if r["reply"] else "",
                          "move": str(r["move"][0]) if r["move"] else ""})
        out.append(turns)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = {a[i][2:]: a[i + 1] for i in range(len(a) - 1) if a[i].startswith("--") and not a[i + 1].startswith("--")}
    char = opt.get("char", "brannoc")
    res = play(char, PROBES[char], kb="--no-kb" not in a, depth=int(opt["depth"]) if "depth" in opt else None)
    if "json" in opt:
        Path(opt["json"]).write_text(json.dumps(res, indent=1))
    for conv in res:
        print("---")
        for t in conv:
            print(f"> {t['player']}\n  {t['reply']}\n      [{t['move']}]")
