"""Ember Vaults' levels, as the game makes them (vaults.lp "the dungeon", from levels.lp's data):
a seed's five worlds as text maps, or many seeds' worth of numbers - to see what a parameter or a
constraint in levels.lp does before playing it.

    python examples/games/vaults/levels.py --seed 7                 # the five maps, and what each kept
    python examples/games/vaults/levels.py --seed 7 --depth 2       # one
    python examples/games/vaults/levels.py --seeds 0-99 --stats     # per depth: attempts, breaks, rooms ...

The map: . a room's square, # a corridor, = ice, : snow, T a tree, % undergrowth, + a bridge, ~ water, ^ steam, * lava, @ the start, > the stairs (the ember, on the last
level), B Brannoc, L Lydia, O a portal, M a monster, $ an item. Rules only, no talk: PDL_LLM=off.
"""

import argparse
import os
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
os.environ.setdefault("PDL_LLM", "off")

from pdl.engine import Engine  # noqa: E402
from pdl.program import read_files  # noqa: E402

RULES = HERE / "vaults.lp"
TERRAIN = {"ice": "=", "snow": ":", "tree": "T", "undergrowth": "%", "bridge": "+", "water": "~", "steam": "^", "lava": "*"}
LAST = 5


def engine(rules=RULES):
    """The game's rules (levels.lp included), with no hero yet."""
    e = Engine(read_files([str(rules)]).text, device="cpu", unknown="error")
    for p, n in (("hero", 7), ("depth", 1), ("act", 3), ("purchase", 3), ("cls", 1), ("ally", 5)):
        e.set_facts(p, [], arity=n)
    return e


def level(e, seed, depth):
    """What the rules make of one level: a dict of the relations a map and the numbers need."""
    e.set_facts("game", [(seed,)])
    e.set_facts("depth", [(depth,)], arity=1)
    e.set_facts("hero", [(0, 0, 10, 10, 1, 0, 0)] if depth > 1 else [], arity=7)   # (just down the stairs)
    t = time.time()
    e.run()
    out = {p: sorted(e.tuples(p)) for p in ("size", "floor", "room_tile", "start", "stair_xy", "spawn", "item", "portal_at",
                                            "npc", "lyd_home", "rcell", "cell", "link", "room_shape", "gen_attempt",
                                            "gen_violation", "here_world", "cdist", "stair_room", "room", "terrain")}
    out["secs"] = time.time() - t
    return out


def draw(lv):
    (w, h), = lv["size"]
    at = {}
    for name, ch in (("room_tile", "."),):
        for x, y in lv[name]:
            at[x, y] = ch
    for x, y in lv["floor"]:
        at.setdefault((x, y), "#")
    for x, y, k in lv["terrain"]:
        at[x, y] = TERRAIN.get(k, "?")
    for _, _, x, y, _ in lv["item"]:
        at[x, y] = "$"
    for x, y in lv["portal_at"]:
        at[x, y] = "O"
    for _, _, x, y, _ in lv["spawn"]:
        at[x, y] = "M"
    for x, y in lv["lyd_home"]:
        at[x, y] = "L"
    for who, x, y in lv["npc"]:
        at[x, y] = who[0].upper()
    for x, y in lv["stair_xy"]:
        at[x, y] = ">"
    for x, y in lv["start"]:
        at[x, y] = "@"
    return "\n".join("".join(at.get((x, y), " ") for x in range(w)).rstrip() for y in range(h))


def numbers(lv):
    """One level's numbers, for the statistics."""
    (w, h), = lv["size"]
    tree = len(lv["cell"]) - 1
    (stair,) = lv["stair_room"] or [None]
    return {"attempt": lv["gen_attempt"][0][0], "breaks": len(lv["gen_violation"]), "rooms": len(lv["rcell"]),
            "crossings": len(lv["cell"]) - len(lv["rcell"]), "loops": len(lv["link"]) - tree,
            "floor %": round(100 * len(lv["floor"]) / (w * h)),
            "stairs cells": dict(((i, j), n) for i, j, n in lv["cdist"]).get(stair, 0),
            **{f"{k} %": round(100 * n / len(lv["floor"])) for k, n in Counter(k for *_, k in lv["terrain"]).items()},
            "monsters": len(lv["spawn"]), "items": len(lv["item"]), "portals": len(lv["portal_at"]),
            "secs": lv["secs"], **{f"shape {s}": n for s, n in Counter(s for _, _, s in lv["room_shape"]).items()}}


def seeds(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--seeds", help="e.g. 0-99 (with --stats)")
    ap.add_argument("--depth", type=int, help="one level only")
    ap.add_argument("--stats", action="store_true", help="numbers per depth over --seeds, no maps")
    ap.add_argument("--rules", default=str(RULES))
    a = ap.parse_args()
    e = engine(a.rules)
    depths = [a.depth] if a.depth else range(1, LAST + 1)
    if not a.stats:
        for d in depths:
            lv = level(e, a.seed, d)
            (world,), = lv["here_world"]
            broke = ", ".join(str(c) for c, in lv["gen_violation"]) or "nothing"
            print(f"== seed {a.seed}, depth {d}: {world} - attempt {lv['gen_attempt'][0][0]} kept, breaks {broke} "
                  f"({lv['secs']:.2f} s)")
            print(draw(lv))
            print()
        return
    for d in depths:
        rows = [numbers(level(e, s, d)) for s in seeds(a.seeds or "0-49")]
        keys = sorted({k for r in rows for k in r}, key=lambda k: (k.startswith("shape"), k))
        print(f"== depth {d} ({len(rows)} seeds): mean, min-max")
        for k in keys:
            v = [r.get(k, 0) for r in rows]
            print(f"   {k:14} {statistics.mean(v):7.2f}   {min(v):g}-{max(v):g}")


if __name__ == "__main__":
    main()
