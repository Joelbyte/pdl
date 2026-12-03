"""The fights of the lab: rooms of real dungeons (the game's own generator: rooms.json, made
once by `python rooms.py`), each with the corridors round it, and in each a fight of a kind -
the hero coming in at a door, the monsters awake in the room.

fights(n, seed, kinds, classes) gives n fights for each class, the same rooms and monsters for
every class and every set of rules (so a change of rule is compared on the same fights)."""

import json
import random
from pathlib import Path
from typing import NamedTuple

from model import Mon, Room, Rules, State, body
from engine import make_hero

HERE = Path(__file__).resolve().parent
ROOMS = HERE / "rooms.json"

# the kinds of fight: (depth, monsters) - a list of kinds, or "mixed" (the game's own roll at that depth)
KINDS = {
    "rats": (1, ["rat", "rat", "rat"]),
    "kobolds": (1, ["kobold", "kobold", "rat"]),
    # (Brannoc's quest 1: the kobold gang of the first level - its chief of gang_chief_hp, levels.lp - 3 or 4 in all)
    "gang3": (1, ["kobold:22", "kobold", "kobold"]), "gang4": (1, ["kobold:22", "kobold", "kobold", "kobold"]),
    "beetles": (1, ["beetle", "beetle", "kobold"]),
    "spiders": (2, ["spider", "spider", "beetle"]),
    "skeletons": (3, ["skeleton", "skeleton", "kobold"]),
    "ghouls": (3, ["ghoul", "ghoul", "skeleton"]),
    "ogre": (4, ["ogre", "kobold", "kobold"]),
    "wraiths": (5, ["wraith", "wraith", "ghoul"]),
    "warden": (5, ["warden", "wraith"]),
    "brannoc": (1, ["brannoc"]), "lydia": (2, ["lydia"]),
    "mixed1": (1, "mixed"), "mixed2": (2, "mixed"), "mixed3": (3, "mixed"), "mixed4": (4, "mixed"), "mixed5": (5, "mixed"),
}
AT_DEPTH = {"rat": (1, 2), "kobold": (1, 3), "spider": (2, 4), "skeleton": (3, 5), "ghoul": (3, 5), "ogre": (4, 5),
            "wraith": (5, 5), "beetle": (1, 4)}


class Fight(NamedTuple):
    name: str        # e.g. "ghouls#3"
    kind: str
    depth: int
    room: Room
    state: State
    level: int


def load_rooms():
    data = json.loads(ROOMS.read_text())
    return [(r["depth"], r["rect"], frozenset(map(tuple, r["floor"])), [tuple(d) for d in r["doors"]],
             [tuple(t) for t in r["tiles"]] if "tiles" in r else None, _ground(r.get("ground", []))) for r in data]


def _ground(rows):
    """[[x, y, property], ...] -> {(x, y): {property, ...}} (ice and snow: levels.lp)"""
    out = {}
    for x, y, p in rows:
        out.setdefault((x, y), set()).add(p)
    return out


def fights(n, seed=1, kinds=None, classes=("knight", "wizard", "barbarian"), rules=None, level_of=lambda d: d, gear=None):
    """n fights of each kind asked (all, if none), for each class: {cls: [Fight]} (gear: make_hero's
    keywords for Corwin's things - plate, spear, far, hard - and Brannoc's wares: armour_up, blade_fine, strong)."""
    rules = rules or Rules()
    rooms = load_rooms()
    by_depth = {}
    for r in rooms:
        by_depth.setdefault(r[0], []).append(r)
    rng = random.Random(seed)
    plan = []
    for kind in (kinds or list(KINDS)):
        depth, mons = KINDS[kind]
        for i in range(n):
            for _ in range(100):
                d, (x0, y0, w, h), floor, doors, own, ground = rng.choice(by_depth.get(depth) or rooms)   # (a room of the fight's own level, its world)
                if not doors:
                    continue
                door = rng.choice(doors)
                ks = mons if mons != "mixed" else _mixed(rng, depth)
                tiles = own or [(x, y) for x in range(x0, x0 + w) for y in range(y0, y0 + h)]   # (the room's own squares: its shape)
                placed = _place(rng, rules, ks, tiles, door)
                if placed:
                    plan.append((f"{kind}#{i}", kind, depth, floor, door, placed, ground))
                    break
    out = {}
    for cls in classes:
        out[cls] = [Fight(name, kind, depth, Room(floor, name, ground), State(make_hero(cls, level_of(depth), *door, rules=rules, **(gear or {})), mons, 1), level_of(depth))
                    for name, kind, depth, floor, door, mons, ground in plan]
    return out


# (a world's own roster, read from levels.lp - world/2, roster/3: its kinds and their weights;
# a world without one: AT_DEPTH)
def _rosters():
    import re
    text = (HERE.parent / "levels.lp").read_text()
    worlds = {w: int(d) for d, w in re.findall(r"world\((\d+), (\w+)\)", text)}
    out = {}
    for w, k, n in re.findall(r"roster\((\w+), (\w+), (\d+)\)", text):
        if w in worlds:
            out.setdefault(worlds[w], {})[k] = int(n)
    return out


ROSTER = _rosters()


def _mixed(rng, depth):
    n = rng.randint(0, 2) + 1 + depth // 2
    if depth in ROSTER:
        kinds, weights = zip(*ROSTER[depth].items())
        return rng.choices(kinds, weights, k=n)
    elig = [k for k, (a, b) in AT_DEPTH.items() if a <= depth <= b]
    return [rng.choice(elig) for _ in range(n)]


def _place(rng, rules, kinds, tiles, door, min_gap=3):
    taken, mons = {door}, []
    for i, spec in enumerate(kinds):
        k, _, hp = spec.partition(":")   # ("kobold:22": a kobold of 22 hit points - the gang's chief)
        for _ in range(60):
            x, y = rng.choice(tiles)
            m = Mon(101 + i, k, x, y, int(hp) if hp else rules.kinds[k][0], 1)
            sq = body(rules, m)
            if all(p in tiles and p not in taken for p in sq) and min(max(abs(p[0] - door[0]), abs(p[1] - door[1])) for p in sq) >= min_gap:
                taken |= set(sq)
                mons.append(m)
                break
        else:
            return None
    return tuple(mons)
