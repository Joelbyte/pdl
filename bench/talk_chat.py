"""Talk to a character of the talk model (examples/games/vaults/talk_core.lp + a fine-tune) from the
terminal, its state carried from line to line as Ember Vaults' page carries it.

    python bench/talk_chat.py                       # Brannoc; type, empty line to stop
    python bench/talk_chat.py --say "hi" "how much is a potion?" "yes"
    python bench/talk_chat.py --gold 40 --hp 4 --max 12

Each reply shows what was understood: the intent (its margin over the next), the item meant
and how (abduction's cost), the move, the time."""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pdl.engine import Engine  # noqa: E402

def _carries(name="mind"):
    """What a character carries from line to line: the one list, the page's (vaults.view:
    :- carries(mind, [p - p1, ...]).) - read from there, so a test talks as the game does."""
    import re
    text = (ROOT / "examples" / "games" / "vaults" / "vaults.view").read_text()
    m = re.search(r":-\s*carries\(\s*" + name + r"\s*,\s*\[(.*?)\]\s*\)\s*\.", text, re.S)
    pairs = dict(tuple(x.strip() for x in it.split("-", 1)) for it in m.group(1).split(","))
    if "met" in pairs:   # (met/0: the engine's met#0)
        pairs["met#0"] = pairs.pop("met") + "#0"
    return pairs


CARRY = _carries()
INPUTS = {"heard": 1, "pc": 5}   # (given each line, cleared with the state)


class Character:
    def __init__(self, file="brannoc.lp", device="cpu"):
        from pdl.program import read
        path = Path(file) if "/" in str(file) else ROOT / "examples" / "games" / "vaults" / file
        self.e = Engine(read(f":- include('{path.name}').", base=str(path.parent)).text, device=device)
        self.arity = dict(INPUTS, **{p: self.e.arity[p] for p in CARRY if p in self.e.arity and p != "met#0"})
        for p, n in self.arity.items():
            self.e.set_facts(p, [], arity=n)
        self.e.set_facts("met#0", [], arity=1) if "met#0" in self.e.arity else None
        self.pc = ("knight", 12, 12, 50, 1)
        self.memory = True

    def no_memory(self):
        """The rules alone: the case memory off (to compare)."""
        self.memory = False
        if "memory_mode" in self.e.arity:
            self.e.set_facts("memory_mode", [], arity=1)

    def reset(self, pc=("knight", 12, 12, 50, 1), seed=None):
        """A new conversation: no state carried, a player as given; a seed (the game's, as the page
        gives it: chat_seed/1) picks among his answers, else the same ones every time."""
        for p, n in self.arity.items():
            self.e.set_facts(p, [], arity=n)
        if "met#0" in self.e.arity:
            self.e.set_facts("met#0", [], arity=1)
        self.e.set_facts("chat_seed", [(int(seed),)] if seed is not None else [], arity=1)
        self.pc = pc

    def say(self, text):
        e = self.e
        e.set_facts("heard", [(text,)], arity=1)
        e.set_facts("pc", [self.pc], arity=5)
        t = time.perf_counter()
        e.run()
        ms = (time.perf_counter() - t) * 1000
        one = lambda p: next(iter(e.tuples(p)), None) if p in e.rels else None
        info = {"reply": one("reply"), "meant": one("meant"), "margin": one("margin"), "move": one("move"),
                "item": one("the_item"), "cost": one("cheapest"), "deal": one("deal"), "face": one("face"),
                "mended": sorted(e.tuples("mended")) if "mended" in e.rels else [], "ms": ms,
                "lf": one("lf")}
        carry = {p: q for p, q in CARRY.items() if p in e.arity and q in e.arity}
        e.carry(carry, volatile=False)
        deals = sorted(e.tuples("deal")) if "deal" in e.rels else []
        if deals:   # (the game takes the gold: every thing bought)
            c, hp, mx, g, lv = self.pc
            self.pc = (c, hp, mx, g - sum(p for _, _, p in deals), lv)
        info["deals"] = deals
        return info


def show(text, i):
    r = i["reply"][0] if i["reply"] else "(nothing)"
    m = i["meant"][0] if i["meant"] else "-"
    mg = f" by {i['margin'][0]:.1f}" if i["margin"] else ""
    it = f"  item {i['item'][0]} (cost {i['cost'][0]})" if i["item"] else ""
    fix = f"  mended {i['mended']}" if i["mended"] else ""
    print(f"> {text}\n  {r}\n    [{m}{mg}; {i['move'][0] if i['move'] else '-'}{it}{fix}; {i['ms']:.0f} ms]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="brannoc.lp")
    ap.add_argument("--say", nargs="*")
    ap.add_argument("--gold", type=int, default=50)
    ap.add_argument("--hp", type=int, default=12)
    ap.add_argument("--max", type=int, default=12)
    ap.add_argument("--no-memory", action="store_true")
    # (a character in the game - Lydia: lydia.lp - as the page gives it: where it is in the game,
    # the game facts its openers and agenda read, the trust it starts with)
    ap.add_argument("--scene", help="scene/1, e.g. ally (Lydia: wait, fight, alone, ally, part)")
    ap.add_argument("--fact", action="append", default=[], help="a game fact KEY=VALUE (gfact/2), e.g. met=lydia, depth=2")
    ap.add_argument("--trust", type=int)
    a = ap.parse_args()
    c = Character(a.file)
    c.pc = ("knight", a.hp, a.max, a.gold, 1)
    if a.scene:
        c.e.set_facts("scene", [(a.scene,)], arity=1)
        if "met#0" in c.e.arity:   # (as the page gives it: the talk opened, the opener shown - no greeting again)
            c.e.set_facts("met#0", [(0,)], arity=1)
    if a.fact:
        c.e.set_facts("gfact", [(k, int(v) if v.isdigit() else v) for k, v in (f.split("=", 1) for f in a.fact)], arity=2)
    if a.trust is not None:
        c.e.set_facts("trust", [(a.trust,)], arity=1)
    if a.no_memory:
        c.no_memory()
    lines = a.say if a.say is not None else iter(lambda: input("> "), "")
    for line in lines:
        show(line, c.say(line))


if __name__ == "__main__":
    main()
