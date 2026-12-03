"""The characters' rule versions for the static site (GitHub Pages): each character's program
without its case memory, and with a smaller intent reader - its fine-tuned weights, the
strongest only. vaults.view runs them in a visitor's browser (`%! in_browser brannoc
brannoc_site.lp`) and the site leaves the large files out (`%! local_files ...`); on your own
machine the full programs run, as before.

    python bench/talk_site.py               # write CHAR_site.lp and CHAR_weights_site.lp
    python bench/talk_site.py --keep 8000   # the weights kept per character (default 6000)
    python bench/talk_site.py --eval        # and how well each version reads the held-out lines

The site files are written from the full ones: run this again whenever brannoc.lp, lydia.lp or
their weights change (tests/test_talk_site.py checks they are up to date).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / "examples" / "games" / "vaults"
CHARS = ("brannoc", "lydia")
KEEP = 6000
CW = re.compile(r"^cw\((\w+), (.*), (-?[0-9.eE+-]+)\)\.$")


def site_weights(char: str, keep: int = KEEP) -> str:
    """CHAR_weights.lp with only its `keep` strongest feature weights (the biases all kept)."""
    lines = (GAME / f"{char}_weights.lp").read_text().splitlines()
    cw = [(abs(float(m.group(3))), i) for i, l in enumerate(lines) if (m := CW.match(l))]
    kept = {i for _, i in sorted(cw, reverse=True)[:keep]}
    out = [f"% {char}_weights_site.lp - written by bench/talk_site.py from {char}_weights.lp: the intent reader",
           f"% for the static site, its {min(keep, len(cw))} strongest feature weights of {len(cw)} (the biases all kept)."]
    out += [l for i, l in enumerate(lines) if not l.startswith("%") and (not CW.match(l) or i in kept)]
    return "\n".join(out) + "\n"


def site_program(char: str) -> str:
    """CHAR.lp as the site runs it: no case memory, the smaller weights."""
    src = (GAME / f"{char}.lp").read_text().splitlines()
    out = [f"% {char}_site.lp - written by bench/talk_site.py from {char}.lp (do not edit: edit {char}.lp and run",
           "% it again). The character's rules as a visitor's browser runs them: no case memory (the rules",
           f"% answer alone), and a smaller intent reader ({char}_weights_site.lp). vaults.view chooses it there.",
           "%"]
    skip = False
    for l in src:
        if skip and l.lstrip().startswith("%") and not l.startswith("%"):   # (an include's comment, continued)
            continue
        skip = False
        if re.match(rf":- include\('{char}_memory\.lp'\)", l):
            skip = True
            continue
        out.append(l.replace(f"'{char}_weights.lp'", f"'{char}_weights_site.lp'"))
    return "\n".join(out) + "\n"


def write(keep: int = KEEP) -> None:
    for c in CHARS:
        for name, text in ((f"{c}_weights_site.lp", site_weights(c, keep)), (f"{c}_site.lp", site_program(c))):
            (GAME / name).write_text(text)
            print(f"{name}: {len(text) // 1024} KB")


def evaluate() -> None:
    """Intent accuracy on the held-out lines: the full program with and without its memory, and
    the site's version."""
    import json
    sys.path.insert(0, str(ROOT / "bench"))
    from talk_chat import Character
    held = [json.loads(l) for l in (ROOT / "bench" / "talk_heldout.jsonl").read_text().splitlines() if l.strip()]
    for c in CHARS:
        for label, file, memory in ((f"{c}.lp", f"{c}.lp", True), (f"{c}.lp, no memory", f"{c}.lp", False),
                                    (f"{c}_site.lp", f"{c}_site.lp", False)):
            ch = Character(file)
            if not memory:
                ch.no_memory()
            ch.say("hello")
            ok = 0
            for r in held:
                ch.reset()
                ok += (ch.say(r["text"])["meant"] or [None])[0] == r["intent"]
            print(f"{label:28} intents right: {ok}/{len(held)}", flush=True)
            del ch


if __name__ == "__main__":
    k = sys.argv.index("--keep") if "--keep" in sys.argv else None
    write(int(sys.argv[k + 1]) if k is not None else KEEP)
    if "--eval" in sys.argv:
        evaluate()
