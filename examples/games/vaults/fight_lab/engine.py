"""The real game (vaults.lp in the engine), set up for one fight: a level's floor, the hero and
the monsters put where a fight wants them. For check.py (the model against the game) and for
rooms.py (the rooms of real dungeons)."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAMES = HERE.parent
sys.path.insert(0, str(GAMES))

from vaults_sim import Game  # noqa: E402

from model import Hero, Mon, State  # noqa: E402

CLASS_BLOW = {"knight": 5, "wizard": 3, "barbarian": 6}
HIT_DIE = {"knight": 10, "wizard": 8, "barbarian": 12}
ABIL = {"knight": (15, 12, 13), "wizard": (10, 15, 13), "barbarian": (13, 10, 15)}   # (typical rolls: str, dex, con)


def mod(s):
    return (s - 10) // 2


SPEAR_BASE, SPEAR_RANGE, FAR_STEP, HARD_STEP = 4, 3, 1, 2   # (vaults.lp spear_by/3, spear_reach/2)


def make_hero(cls, level, x, y, potions=1, hp=None, abil=None, plate=False, spear=False, far=0, hard=0, rules=None,
              armour_up=0, blade_fine=0, strong=0):
    """A hero as the game makes one at this level: hit points from the die and Con, a blow, the
    wizard's bolt, lightning and heal (with their uses) - and Corwin's things, if given: his plate
    (a knight's), his spear (a barbarian's: far and hard, the Long and Hard throw gifts taken) - and Brannoc's special
    wares: armour_up (+ guard), blade_fine (+ every blow), strong (strong healing draughts)."""
    st, dx, cn = abil or ABIL[cls]
    die, cm = HIT_DIE[cls], mod(cn)
    mx = die + max(0, cm) + (level - 1) * max(1, die // 2 + 1 + cm)
    blow = max(1, CLASS_BLOW[cls] + mod(st)) + blade_fine
    zap = max(3, 3 + mod(dx) + level // 2) if cls == "wizard" else 0
    return Hero(cls, x, y, hp if hp is not None else mx, mx, blow, zap, 4 + level, 3 + 2 * level,
                (3 + level // 3) if cls == "wizard" else 0, (1 + level // 4) if cls == "wizard" else 0,
                potions, 0, 0, plate=plate and cls == "knight", spear=spear and cls == "barbarian",
                throw=max(1, (rules.spear_base if rules else SPEAR_BASE) + mod(st) + (rules.hard_step if rules else HARD_STEP) * hard),
                reach=(rules.spear_range if rules else SPEAR_RANGE) + (rules.far_step if rules else FAR_STEP) * far,
                strong=strong, armour=armour_up)


class EngineFight:
    """The game at a depth of a seed's dungeon, with the state a test puts in."""
    def __init__(self, rules_file, seed, depth, cls):
        self.g = Game(rules_file, seed, cls)
        self.cls = cls
        e = self.g.e
        e.set_facts("depth", [(depth,)], arity=1)
        h = self.g.a["hero1"][0]
        e.set_facts("hero", [(0, 0) + tuple(h[2:])], arity=7)   # (arriving: placed on this level)
        self.a = self.g.turn(None)
        self.depth = depth
        self.far = self.hard = self.fine = 0   # (the Long and Hard throw gifts the hero has: put() gives them as perk/2)

    def put(self, st, level, abil=None):
        """The engine's state from a model State (and the hero's level and abilities)."""
        e, h = self.g.e, st.hero
        e.set_facts("hero", [(h.x, h.y, h.hp, h.mx, level, 0, 0)], arity=7)
        e.set_facts("abil", [abil or ABIL[self.cls]], arity=3)
        e.set_facts("pack", [(h.potions, 0)], arity=2)
        e.set_facts("charge", [("lightning", h.light), ("heal", h.heals)] if self.cls == "wizard" else [], arity=2)
        e.set_facts("feat", [(k, v) for k, v in (("leap", h.leap), ("fury", h.fury)) if v > 0], arity=2)
        e.set_facts("mon", [tuple(m) for m in st.mons], arity=6)
        e.set_facts("turn", [(st.t,)], arity=1)
        e.set_facts("trod", sorted(st.trod), arity=2)
        e.set_facts("depth", [(self.depth,)], arity=1)
        for p, n in (("portal", 4), ("cinder", 4), ("perk", 2), ("over", 1), ("taken", 1)):
            e.set_facts(p, [], arity=n)
        e.set_facts("pend", [(0,)], arity=1)
        for p, n in (("ally", 5), ("ally_star", 3), ("ally_cool", 2), ("ally_gone", 2), ("ally_hold", 2), ("ally_stay", 2)):
            if p in self.g.state:
                e.set_facts(p, [], arity=n)
        if "goods" in self.g.state:   # (Brannoc's special wares: the smith's work, the master's edge, strong draughts)
            e.set_facts("goods", [(k, n) for k, n in (("armour_up", h.armour), ("blade_fine", self.fine), ("strong_potion", h.strong)) if n],
                        arity=2)
        if "owns" in self.g.state:   # (Corwin's things: the plate and its store, the spear and where it lies)
            e.set_facts("owns", [("corwin_plate",)] * h.plate + [("corwin_spear",)] * h.spear, arity=1)
            e.set_facts("plate_store", [(h.store,)] if h.store > 0 else [], arity=1)
            e.set_facts("spear_at", [(self.depth,) + tuple(h.spear_at)] if h.spear_at else [], arity=3)
            e.set_facts("perk", [(p, n) for p, n in (("far", self.far), ("hard", self.hard)) if n], arity=2)

    def turn(self, act):
        return self.g.turn(act)

    def state(self, prev):
        """The model State after the engine's turn (the hero's numbers kept from prev but for
        what the turn changes)."""
        a = self.g.a
        if not a["hero1"]:
            return None
        x, y, hp, mx, *_ = a["hero1"][0]
        ph = prev.hero
        light = heals = 0
        for sp, n, _m in a.get("spell_left", []):
            if sp == "lightning":
                light = n
            elif sp == "heal":
                heals = n
        feats = dict(a.get("feat1", []))
        pots = a["pack1"][0][0] if a["pack1"] else ph.potions
        store = a["plate_store1"][0][0] if a.get("plate_store1") else 0
        lying = [tuple(s[1:]) for s in a.get("spear_at1", []) if s[0] == self.depth]
        goods = dict(a.get("goods1", []))
        h = ph._replace(x=x, y=y, hp=hp, mx=mx, light=light, heals=heals, potions=pots, strong=goods.get("strong_potion", 0),
                        leap=feats.get("leap", 0), fury=feats.get("fury", 0), store=store, spear_at=lying[0] if lying else None)
        mons = tuple(sorted(Mon(i, str(k), mx_, my_, mh, w) for i, k, mx_, my_, mh, w in a["mon1"]))
        return State(h, mons, a["turn1"][0][0], frozenset(map(tuple, a.get("trod1", []))))
