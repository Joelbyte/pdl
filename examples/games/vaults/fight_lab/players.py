"""The lab's players: classical game AI on the model (model.py). The game is deterministic -
the monsters' answer to each action is known - so playing a fight is planning: a search over
the hero's actions, each followed by the monsters' turn, to a depth, judged at the leaves by
a heuristic (or by playing on with a quick policy: a rollout).

    Search(depth=1)                    careful: one turn ahead (never ends where it is struck, if it can help it)
    Search(depth=2, time=0.3)          tactical: two turns ahead, a heuristic beyond
    Search(depth=8, time=2.0)          perfect (as near as two seconds go): iterative deepening, a
                                       transposition table, the best line first at each depth
    Reckless()                         charges the nearest, strikes what is beside it, ignores the red squares

Each takes specials=False to play without the class's own moves (to weigh what they add), and
Search takes the heuristic's weights (W)."""

import time

from model import RING, actions, hero_dist, over, step, strikes_from, threats

W = {"hp": 10.0, "mon": 2.0, "mon_dmg": 0.25, "threat": 6.0, "dist": 0.6, "potion": 25.0, "heal": 20.0, "light": 6.0,
     "won": 100000.0, "dead": -100000.0, "store": 3.0, "spear": 12.0, "spear_dist": 1.5}


def strength(st, rules):
    return sum(m.hp * (1 + W["mon_dmg"] * rules.kinds[m.kind][1]) for m in st.mons)


def evaluate(st, rules, room, w=W):
    """The heuristic: the hero's hit points and means against the monsters' strength, what would
    strike the hero where it stands, and how far the fight is (a little: so it closes in)."""
    o = over(st)
    h = st.hero
    if o == "won":
        return w["won"] + 100 * h.hp + 20 * h.potions + 40 * h.strong - st.t
    if o == "dead":
        return w["dead"] - strength(st, rules)
    v = w["hp"] * h.hp + w["potion"] * (h.potions + 2 * h.strong) + w["heal"] * h.heals + w["light"] * h.light
    v -= w["mon"] * strength(st, rules)
    H = (h.x, h.y)
    if H in threats(st, rules, room):
        hit = sum(max(1, rules.kinds[m.kind][1] - rules.guard[h.cls] - h.armour) for m in st.mons
                  if m.awake == 1 and H in strikes_from(rules, room, m.kind, m.x, m.y))
        v -= w["threat"] * hit
    near = min(max(abs(m.x - h.x), abs(m.y - h.y)) for m in st.mons)
    v -= w["dist"] * near
    v += w["store"] * h.store   # (Corwin's plate: what it holds is a blow to come)
    if h.spear:   # (Corwin's spear: in hand, or how far to fetch it)
        v += w["spear"] if h.spear_at is None else -w["spear_dist"] * max(abs(h.spear_at[0] - h.x), abs(h.spear_at[1] - h.y))
    return v


class Search:
    def __init__(self, depth=2, time=None, specials=True, w=None, name=None, exclude=()):
        self.depth, self.time, self.specials, self.w = depth, time, specials, w or W
        self.exclude = set(exclude)
        self.name = name or f"search{depth}"
        self.nodes = 0

    def act(self, st, rules, room):
        t0 = time.time()
        deadline = t0 + self.time if self.time else None
        best_act, order = None, None
        table = {}
        for d in range(1, self.depth + 1):
            try:   # (the first depth always finishes: there is always a move)
                v, a = self._root(st, rules, room, d, deadline if d > 1 else None, table, order)
            except TimeoutError:
                break
            best_act, order = a, a
            if v >= self.w["won"] or v <= self.w["dead"] / 2 and d > 1:
                break   # (a won line, or every line lost: deeper changes nothing)
        return best_act or ("wait", 0, 0)

    def acts(self, st, rules, room):
        return [a for a in actions(st, rules, room, self.specials) if a[0] not in self.exclude]

    def _root(self, st, rules, room, d, deadline, table, first):
        acts = self.acts(st, rules, room)
        if first in acts:
            acts.remove(first)
            acts.insert(0, first)
        best, best_a = None, acts[0]
        for a in acts:
            s1, out = step(st, a, rules, room)
            v = self._value(s1, rules, room, d - 1, deadline, table) - (5 if out.wasted else 0)
            if best is None or v > best:
                best, best_a = v, a
        return best, best_a

    def _value(self, st, rules, room, d, deadline, table):
        self.nodes += 1
        if deadline and (self.nodes & 63) == 0 and time.time() > deadline:
            raise TimeoutError
        if d == 0 or over(st):
            return evaluate(st, rules, room, self.w)
        key = (st, d)
        if key in table:
            return table[key]
        best = None
        for a in self.acts(st, rules, room):
            s1, out = step(st, a, rules, room)
            v = self._value(s1, rules, room, d - 1, deadline, table) - (5 if out.wasted else 0)
            if best is None or v > best:
                best = v
        table[key] = best * 0.999 if best > 0 else best * 1.001   # (sooner is better)
        return table[key]


class Reckless:
    """Charges the nearest monster, strikes the weakest beside it, ignores where they strike;
    drinks at a quarter of its hit points; the class's moves as plain attacks (the wizard's bolt
    at anything in reach, the barbarian's whirlwind when charged and two beside her, her leap at
    a foe two off; the knight bashes now and then)."""
    name = "reckless"

    def __init__(self, specials=True):
        self.specials = specials

    def act(self, st, rules, room):
        h = st.hero
        H = (h.x, h.y)
        if (h.potions or h.strong) and h.hp * 4 <= h.mx:
            return ("quaff", 0, 0)
        if h.cls == "wizard" and h.heals and h.hp * 4 <= h.mx:
            return ("heal", 0, 0)
        occ = {}
        for m in st.mons:
            for p in [(m.x + a, m.y + b) for a, b in ((0, 0), (1, 0), (0, 1), (1, 1))] if m.kind in rules.big else [(m.x, m.y)]:
                occ[p] = m
        beside = [(occ[(h.x + dx, h.y + dy)].hp, (dx, dy)) for dx, dy in RING if (h.x + dx, h.y + dy) in occ]
        acts = set(actions(st, rules, room, self.specials))
        if self.specials and h.cls == "barbarian" and ("whirl", 0, 0) in acts and len(beside) >= 2:
            return ("whirl", 0, 0)
        if self.specials and h.cls == "wizard":
            if ("lightning", 0, 0) in acts:
                return ("lightning", 0, 0)
            zaps = [a for a in acts if a[0] == "zap"]
            if zaps and not beside:
                return zaps[0]
        if beside:
            d = min(beside)[1]
            if self.specials and h.cls == "knight" and st.t % 3 == 0:
                return ("bash",) + d
            return ("move",) + d
        if self.specials and h.cls == "barbarian":
            throws = [a for a in acts if a[0] == "throw"]
            if throws:   # (Corwin's spear: thrown at whatever is in line; fetched only on the way)
                return throws[0]
            for a in acts:
                if a[0] == "leap":
                    land = (h.x + 2 * a[1], h.y + 2 * a[2])
                    if any(max(abs(p[0] - land[0]), abs(p[1] - land[1])) == 1 for p in occ):
                        return a
        dist = hero_dist(room, H)   # (steps from the hero: walk to the square nearest a monster)
        goals = {p for p in occ}
        best = None
        for dx, dy in RING:
            p = (h.x + dx, h.y + dy)
            if p in room.floor and p not in occ:
                dd = min(max(abs(p[0] - g[0]), abs(p[1] - g[1])) for g in goals)
                if best is None or dd < best[0]:
                    best = (dd, (dx, dy))
        return ("move",) + best[1] if best else ("wait", 0, 0)


def player(name, specials=True):
    """A player by name: reckless, careful, tactical, perfect (and any of them with _plain: no
    special moves; a search one with -no:block,bash: without those moves alone)."""
    full = name
    name, _, no = name.partition("-no:")
    exclude = set(no.split(",")) if no else set()
    plain = name.endswith("_plain")
    base = name[:-6] if plain else name
    sp = specials and not plain
    if base == "reckless":
        p = Reckless(sp)
    elif base == "careful":
        p = Search(depth=1, specials=sp, exclude=exclude)
    elif base == "tactical":
        p = Search(depth=2, time=0.3, specials=sp, exclude=exclude)
    elif base == "perfect":
        p = Search(depth=8, time=2.0, specials=sp, exclude=exclude)
    else:
        raise ValueError(name)
    p.name = full
    return p
