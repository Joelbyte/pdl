"""One Ember Vaults fight, in plain Python: the same rules as vaults.lp's combat (checked against
the engine by check.py), fast enough to search, with a switch for each design choice (Rules).

A State is immutable (tuples): the hero, the monsters, the turn. step(state, action, rules, room)
gives the next state and what happened. The room is the floor (a frozenset of squares) with
its neighbour lists, built once (Room).

Actions are tuples as the game takes them: ("move", dx, dy) (into a monster: a blow),
("wait", 0, 0), ("block", dx, dy), ("bash", dx, dy), ("zap", dx, dy), ("leap", dx, dy),
("whirl", 0, 0), ("lightning", 0, 0), ("heal", 0, 0), ("quaff", 0, 0); with Corwin's things
(Hero.plate, Hero.spear: the rewards of Brannoc's second quest) a bash lets the plate's store out,
and ("throw", dx, dy) throws the spear.
"""

from dataclasses import dataclass, field, replace
from typing import NamedTuple

RING = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
RIDX = {d: i for i, d in enumerate(RING)}
ORTH = ((0, -1), (0, 1), (1, 0), (-1, 0))
DIAG = ((1, 1), (-1, 1), (-1, -1), (1, -1))
JUMPS = ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1))
BIG_RING = tuple((dx, dy) for dx in (-1, 0, 1, 2) for dy in (-1, 0, 1, 2) if not (0 <= dx <= 1 and 0 <= dy <= 1))
FOOT_BIG = ((0, 0), (1, 0), (0, 1), (1, 1))
FOOT_SMALL = ((0, 0),)


def sgn(v):
    return (v > 0) - (v < 0)


@dataclass(frozen=True)
class Rules:
    """vaults.lp's combat, as numbers and switches (the defaults: the rules as they are)."""
    # kind: (hp, damage)
    kinds: dict = field(default_factory=lambda: {
        "rat": (6, 3), "kobold": (10, 4), "spider": (14, 5), "skeleton": (15, 5), "ghoul": (22, 6),
        "ogre": (40, 10), "wraith": (26, 7), "warden": (48, 7), "beetle": (5, 2), "brannoc": (30, 6), "lydia": (24, 7)})
    # kind: (min, max, dirs) - lines; the spider leaps; the ogre is big
    reach: dict = field(default_factory=lambda: {
        "rat": (1, 1, "orth"), "kobold": (2, 2, "all"), "skeleton": (2, 4, "diag"), "ghoul": (1, 1, "all"),
        "wraith": (1, 3, "orth"), "warden": (1, 2, "all"), "beetle": (1, 1, "orth"), "brannoc": (1, 3, "all"), "lydia": (1, 2, "all")})
    leapers: frozenset = frozenset({"spider"})
    big: frozenset = frozenset({"ogre"})          # (two squares by two)
    slow: frozenset = frozenset({"ogre", "brannoc"})   # (rests every other turn)
    heavy: frozenset = frozenset({"ogre", "warden"})
    rooted: frozenset = frozenset({"brannoc"})   # (never steps: behind his counter)
    guard: dict = field(default_factory=lambda: {"knight": 2, "wizard": 0, "barbarian": 1})   # (her hide: 1)
    burst: int = 3                 # a fire beetle's burst, to all round it (no guard)
    backoff: str = "alternate"     # spear/bow/leaper caught close: "never" | "always" | "alternate"
    shield_arc: int = 1            # squares either side of the raised side it also covers (round the compass)
    shield_chip: int = 1           # what a covered blow still does
    shield_stun: bool = True       # a blow on the raised shield leaves the striker off balance: it loses its next turn
    unstunned: frozenset = frozenset()   # kinds the shield cannot throw off balance
    bash_dmg: int = 2
    bash_stagger: bool = True      # flung onto open floor by the shield: loses its blow
    slam_hurt: int = 2
    zap_push: bool = True          # the staff bolt knocks a small foe back
    zap_stagger: bool = False      # ... and it loses its blow
    zap_range: int = 2
    zap_base: int = 3              # zap: max(base, base + dex mod + level // 2)
    leap_cool: int = 5
    fury_need: int = 2
    rage: int = 2                  # the barbarian's, at half hit points or less
    potion: int = 8
    strong_potion: int = 16        # (Brannoc's strong healing draught: drunk instead when the wound is deeper than a potion heals)
    # Corwin's plate (the knight's, Hero.plate): what the raised shield stops (all but the chip) is
    # stored, up to plate_cap; the next bash lets it out on the bashed square and plate_arc either
    # side of it round him; unreleased, it cools plate_cool a turn the shield is not raised
    plate_cap: int = 6
    plate_arc: int = 1
    plate_cool: int = 1
    plate_guard: int = 0           # (armour the plate adds to the knight's guard: none, as the game has it)
    # Corwin's spear (the barbarian's, Hero.spear): thrown along a line, spear_range squares (and
    # far_step a Long throw), for spear_base + her strength (and hard_step a Hard throw); it lands
    # where it stops, picked up by walking over it
    spear_base: int = 4
    spear_range: int = 3
    far_step: int = 1
    hard_step: int = 2

    def but(self, **kw):
        """These rules with some changed: Rules().but(bash_stagger=False, kinds={"rat": (8, 3)})."""
        for k in ("kinds", "reach", "guard"):
            if k in kw:
                kw[k] = {**getattr(self, k), **kw[k]}
        return replace(self, **kw)


class Hero(NamedTuple):
    cls: str
    x: int
    y: int
    hp: int
    mx: int
    blow: int      # a blow, before rage
    zap: int       # the staff bolt's power (wizard)
    bolt: int      # lightning's power (wizard)
    heal: int      # Heal's hit points (wizard)
    light: int     # lightning uses left
    heals: int     # Heal uses left
    potions: int
    leap: int      # turns till the leap is ready
    fury: int      # the whirlwind's charge
    plate: bool = False   # Corwin's plate (a knight's)
    store: int = 0        # ... what it holds
    spear: bool = False   # Corwin's spear (a barbarian's)
    spear_at: tuple = None   # ... lying there (None: in hand)
    throw: int = 0        # ... a throw's hurt
    reach: int = 0        # ... and its range
    strong: int = 0       # strong healing draughts (Brannoc's special ware)
    armour: int = 0       # Brannoc's smith's work on the armour: + guard


class Mon(NamedTuple):
    id: int
    kind: str
    x: int
    y: int
    hp: int
    awake: int     # 1: acts this turn (0: just noticed you; 2: off balance, from the knight's shield)


class State(NamedTuple):
    hero: Hero
    mons: tuple    # of Mon, by id
    t: int         # the game's turn (the ogre's rest and the back-off go by it)
    trod: frozenset = frozenset()   # (squares stepped on: snow there trodden flat - levels.lp's packs)


def ground_at(room, trod, p):
    """What the ground at p does now: nothing where ground that packs was trodden."""
    g = room.ground.get(p, ())
    return () if "packs" in g and p in trod else g


class Room:
    """The floor of a fight: its squares and, for each, its floor neighbours; ground: for a square
    of ice, snow or lava, what it does (levels.lp's terrain_kind: {"slides"}, {"slow", "packs"}, {"blocks", "burns_near"})."""
    def __init__(self, floor, name="", ground=None):
        self.floor = frozenset(floor)
        self.name = name
        self.ground = {tuple(p): frozenset(v) for p, v in (ground or {}).items()}
        self.nb = {p: tuple((p[0] + dx, p[1] + dy) for dx, dy in RING if (p[0] + dx, p[1] + dy) in self.floor)
                   for p in self.floor}


class Out(NamedTuple):
    """What a step did: hurt dealt (by the hero, all told), hurt taken, kills, whether the hero acted
    to no purpose (a bump, a spent move), and the events by name."""
    dealt: int
    taken: int
    kills: int
    wasted: bool
    events: tuple


def foot(rules, kind):
    return FOOT_BIG if kind in rules.big else FOOT_SMALL


def body(rules, m):
    return [(m.x + a, m.y + b) for a, b in foot(rules, m.kind)]


def strikes_from(rules, room, kind, x0, y0):
    """The squares a kind strikes from (x0, y0) (its top left square, an ogre)."""
    fl = room.floor
    if kind in rules.big:
        return {(x0 + a, y0 + b) for a, b in BIG_RING if (x0 + a, y0 + b) in fl}
    if kind in rules.leapers:
        return {(x0 + a, y0 + b) for a, b in JUMPS if (x0 + a, y0 + b) in fl}
    mn, mxr, ds = rules.reach[kind]
    out = set()
    for dx, dy in (ORTH if ds == "orth" else DIAG if ds == "diag" else RING):
        for s in range(1, mxr + 1):
            p = (x0 + dx * s, y0 + dy * s)
            if p not in fl:
                break
            if s >= mn:
                out.add(p)
    return out


def aim_line(rules, room, kind, x0, y0, hx, hy):
    """A line kind's way to the hero: (dx, dy, s), or None (no line, or a leaper or a big one)."""
    if kind in rules.big or kind in rules.leapers:
        return None
    mn, mxr, ds = rules.reach[kind]
    dx, dy = hx - x0, hy - y0
    s = max(abs(dx), abs(dy))
    if s < mn or s > mxr or s == 0:
        return None
    ux, uy = sgn(dx), sgn(dy)
    if (ux * s, uy * s) != (dx, dy):
        return None
    if (ux, uy) not in (ORTH if ds == "orth" else DIAG if ds == "diag" else RING):
        return None
    for i in range(1, s + 1):
        if (x0 + ux * i, y0 + uy * i) not in room.floor:
            return None
    return ux, uy, s


def hero_dist(room, start):
    """Steps from the hero over the floor, 24 at most (the game's flow field)."""
    d, q = {start: 0}, [start]
    for p in q:
        n = d[p]
        if n >= 24:
            continue
        for r in room.nb.get(p, ()):
            if r not in d:
                d[r] = n + 1
                q.append(r)
    return d


def step(st, act, rules, room):
    """The game's turn, from state st and the hero's action: (next state, Out)."""
    h, mons, t, trod = st
    a, dx, dy = act
    H = (h.x, h.y)
    cls = h.cls
    fl = room.floor
    ev = []
    bodies = {}                       # square -> monster id (at the turn's start)
    for m in mons:
        for p in body(rules, m):
            bodies[p] = m.id
    byid = {m.id: m for m in mons}
    raging = cls == "barbarian" and h.hp * 2 <= h.mx and h.hp > 0
    blow = h.blow + (rules.rage if raging else 0)
    hurt = {}                         # id -> [(type, amount)]
    portal_less = True                # (the lab has no portals)

    def add(i, typ, v):
        hurt.setdefault(i, []).append((typ, v))

    # ---- the hero's action
    walk = None
    blow_sq = set()
    blocking = None
    bash_on = None
    bash_d = None
    zap_at = None
    zap_on = None
    leapt = None
    whirling = False
    heal = 0
    release = 0                       # (Corwin's plate: what a bash lets out)
    spear_land = None                 # (Corwin's spear: where a throw lands)
    wasted = False
    light_used = heal_used = potion_used = strong_used = False
    if a == "move":
        T = (h.x + dx, h.y + dy)
        if T in bodies:
            blow_sq.add(T)
            if cls == "barbarian":
                i = RIDX[(dx, dy)]
                for j in ((i + 1) % 8, (i + 7) % 8):
                    blow_sq.add((h.x + RING[j][0], h.y + RING[j][1]))
        elif T in fl and "slow" in ground_at(room, trod, T) and t % 2 == 1:
            wasted = True                 # (deep snow: every other step into it lost)
            ev.append("wade")
        elif T in fl:
            walk = T
            n = 0                         # (ice: the step carries on while the square under is ice, the next free floor)
            passed = [walk]
            while n < 12 and "slides" in ground_at(room, trod, walk):
                nxt = (walk[0] + dx, walk[1] + dy)
                if nxt not in fl or nxt in bodies:
                    break
                walk, n = nxt, n + 1
                passed.append(walk)
            if n:
                ev.append("slid")
        else:
            wasted = True
            ev.append("bump")
    elif a == "whirl":
        if cls == "barbarian" and h.fury >= rules.fury_need:
            whirling = True
            blow_sq = {(h.x + a2, h.y + b2) for a2, b2 in RING}
            ev.append("whirl")
        else:
            wasted = True
    elif a == "block" and cls == "knight" and (dx, dy) in RIDX:
        blocking = (dx, dy)
    elif a == "bash" and cls == "knight" and (dx, dy) in RIDX:
        bash_d = (dx, dy)
        T = (h.x + dx, h.y + dy)
        if h.plate and h.store > 0:   # (Corwin's plate lets out what it stored: the bashed square and its arc)
            release = h.store
            bi = RIDX[(dx, dy)]
            for k in range(-rules.plate_arc, rules.plate_arc + 1):
                p = (h.x + RING[(bi + k) % 8][0], h.y + RING[(bi + k) % 8][1])
                if p in bodies and all(typ != "plate" for typ, _ in hurt.get(bodies[p], ())):
                    add(bodies[p], "plate", release)
            ev.append("release")
        if T in bodies:
            bash_on = bodies[T]
            add(bash_on, "bash", rules.bash_dmg)
        elif not release:
            wasted = True
    elif a == "throw" and cls == "barbarian" and h.spear and h.spear_at is None and (dx, dy) in RIDX:
        last = None
        for s in range(1, h.reach + 1):
            p = (h.x + dx * s, h.y + dy * s)
            if p not in fl:
                break
            last = p
            if p in bodies:
                add(bodies[p], "spear", h.throw)
                break
        if last is None:
            wasted = True
        else:
            spear_land = last
            ev.append("throw")
    elif a == "zap" and cls == "wizard" and (dx, dy) in RIDX:
        for s in range(1, rules.zap_range + 1):
            p = (h.x + dx * s, h.y + dy * s)
            if p not in fl:
                break
            if p in bodies:
                zap_at = p
                zap_on = bodies[p]
                add(zap_on, "zap", h.zap)
                break
        if zap_on is None:
            wasted = True
    elif a == "leap" and cls == "barbarian" and (dx, dy) in RIDX and h.leap == 0:
        mid, land = (h.x + dx, h.y + dy), (h.x + 2 * dx, h.y + 2 * dy)
        if mid in fl and land in fl and land not in bodies:
            leapt = land
            ev.append("leap")
        else:
            wasted = True
    elif a == "lightning" and cls == "wizard" and h.light > 0:
        best = None
        rays = {}
        for i, (ux, uy) in enumerate(RING):
            sq = []
            for s in range(1, 5):
                p = (h.x + ux * s, h.y + uy * s)
                if p not in fl:
                    break
                sq.append(p)
                if p in bodies and (best is None or s * 10 + i < best):
                    best = s * 10 + i
            rays[i] = sq
        if best is None:
            wasted = True
            ev.append("fizzle")
        else:
            light_used = True
            hit = {bodies[p] for p in rays[best % 10] if p in bodies}
            for i in hit:
                add(i, "bolt", h.bolt)
    elif a == "heal" and cls == "wizard" and h.heals > 0:
        heal_used = True
        heal += h.heal
    elif a == "quaff" and h.strong > 0 and (h.potions == 0 or h.mx - h.hp > rules.potion):
        strong_used = True
        heal += rules.strong_potion
    elif a == "quaff" and h.potions > 0:
        potion_used = True
        heal += rules.potion
    elif a == "wait":
        pass
    else:
        wasted = True
    for p in blow_sq:
        if p in bodies:
            i = bodies[p]
            if all(typ != "blow" for typ, _ in hurt.get(i, ())):
                add(i, "blow", blow)
    HP1 = walk or leapt or H

    # ---- flung: by the shield's bash, or the staff's bolt
    thrown, slammed, crashed = {}, set(), []
    flung = []
    if bash_on is not None:
        m = byid[bash_on]
        if m.kind not in rules.heavy and m.hp > rules.bash_dmg + release:
            flung.append((m, bash_d, "bash"))
    if zap_on is not None and rules.zap_push:
        m = byid[zap_on]
        if m.kind not in rules.heavy and m.hp > h.zap:
            flung.append((m, (dx, dy), "zap"))
    stagger = set()
    for m, (ux, uy), by in flung:
        P = (m.x + ux, m.y + uy)
        if P not in fl:
            slammed.add(m.id)
            stagger.add(m.id)
            add(m.id, "slam", rules.slam_hurt)
        elif P in bodies:
            o = bodies[P]
            crashed.append((m.id, o))
            stagger |= {m.id, o}
            add(m.id, "crash", rules.slam_hurt)
            add(o, "crashed", rules.slam_hurt)
        else:
            thrown[m.id] = P
            if (by == "bash" and rules.bash_stagger) or (by == "zap" and rules.zap_stagger):
                stagger.add(m.id)

    def hero_total(i):
        return sum(v for _, v in hurt.get(i, ()))
    fallen = {m.id for m in mons if hero_total(m.id) >= m.hp}

    def end_sq(m):
        return [thrown[m.id]] if m.id in thrown else body(rules, m)

    # ---- the monsters' blows (from where they stood; a flung one that keeps its turn: from where it lands)
    acting = set()
    for m in mons:
        if m.awake == 1 and m.id not in fallen and m.id not in stagger:
            if (m.kind in rules.slow or "slow" in ground_at(room, trod, (m.x, m.y))) and (t + m.id) % 2 == 1:
                continue
            acting.add(m.id)
    blockers = {}
    for m in mons:
        if m.id not in fallen:
            for p in end_sq(m):
                blockers.setdefault(p, []).append(m.id)
    hx, hy = HP1
    strikers, shots = [], []
    for m in mons:
        if m.id not in acting:
            continue
        if m.id in thrown:   # (from where it lands, no cover - and, as the game has it, its old line may still be covered)
            if (hx, hy) in strikes_from(rules, room, m.kind, *thrown[m.id]):
                strikers.append(m)
        elif (hx, hy) not in strikes_from(rules, room, m.kind, m.x, m.y):
            continue
        ln = aim_line(rules, room, m.kind, m.x, m.y, hx, hy)
        cover = None
        if ln:
            ux, uy, s = ln
            for s2 in range(1, s):
                vs = [v for v in blockers.get((m.x + ux * s2, m.y + uy * s2), ()) if v != m.id]
                if vs:
                    cover = vs
                    break
        if cover:
            for v in cover:
                shots.append((v, m.id, rules.kinds[m.kind][1]))
        elif m.id not in thrown:
            strikers.append(m)
    # the shield: whence each blow comes (its square, or the nearest of an ogre's)
    shielded = set()
    if blocking:
        bi = RIDX[blocking]
        cover_dirs = {RING[(bi + k) % 8] for k in range(-rules.shield_arc, rules.shield_arc + 1)}
        for m in strikers:
            if m.kind in rules.big:
                dirs = {(px - hx, py - hy) for px, py in body(rules, m) if max(abs(px - hx), abs(py - hy)) == 1}
            else:
                d = (sgn(m.x - hx), sgn(m.y - hy))
                dirs = {d} if d != (0, 0) else set()
            if dirs & cover_dirs:
                shielded.add(m.id)
    # shots and bursts: what the monsters do to each other
    for v, i, d in shots:
        add(v, "shot", d)
    direct = {m.id: hero_total(m.id) for m in mons}
    burst = {m.id for m in mons if m.kind == "beetle" and direct[m.id] >= m.hp}
    at_end = {m.id: (thrown.get(m.id) or (m.x, m.y)) for m in mons}
    grew = True
    while grew:
        grew = False
        for m in mons:
            if m.kind == "beetle" and m.id not in burst:
                bx, by_ = at_end[m.id]
                if any(max(abs(bx - at_end[b][0]), abs(by_ - at_end[b][1])) <= 1 for b in burst):
                    burst.add(m.id)
                    grew = True
    for b in burst:
        bx, by_ = at_end[b]
        for m in mons:
            if m.id != b and any(max(abs(px - bx), abs(py - by_)) <= 1 for px, py in end_sq(m)):
                add(m.id, "burst", rules.burst)
    taken = 0
    guard = rules.guard[cls] + (rules.plate_guard if h.plate else 0) + h.armour
    drunk = 0                         # (Corwin's plate: what the raised shield stopped)
    for m in strikers:
        if m.id in shielded:
            taken += rules.shield_chip
            drunk += max(0, rules.kinds[m.kind][1] - rules.shield_chip)
            ev.append("shielded")
        else:
            taken += max(1, rules.kinds[m.kind][1] - guard)
            ev.append("struck:" + m.kind)
    for b in burst:
        bx, by_ = at_end[b]
        if max(abs(hx - bx), abs(hy - by_)) <= 1:
            taken += rules.burst
            ev.append("blast")
    if any("burns_near" in ground_at(room, trod, (hx + dx_, hy + dy_)) for dx_, dy_ in RING):
        taken += 1                    # (lava beside where the hero ends: its heat, no guard - vaults.lp burn_dmg)
        ev.append("burnt")
    mhp = {m.id: m.hp - sum(v for _, v in hurt.get(m.id, ())) for m in mons}
    slain = {i for i in mhp if mhp[i] <= 0} | burst
    alive = {m.id for m in mons if m.id not in slain}

    # ---- the monsters' steps
    striking = {m.id for m in strikers}
    movers = [m for m in mons if m.id in acting and m.id not in thrown and m.id not in striking and m.kind not in rules.rooted]
    dist = hero_dist(room, HP1)
    occ = {}   # (the living where they stood; a flung one where it lands, living or not)
    for m in mons:
        if m.id in thrown:
            occ[thrown[m.id]] = m.id
        elif m.id in alive:
            for p in body(rules, m):
                occ[p] = m.id
    goes = {}
    # (ogres first: all four squares free but of itself; two wanting one square: the lower id)
    bwant = {}
    for m in movers:
        if m.kind not in rules.big or (m.x, m.y) not in dist:
            continue
        n0 = dist[(m.x, m.y)]
        best = None
        for ux, uy in RING:
            A = (m.x + ux, m.y + uy)
            if A not in fl:
                continue
            sqs = [(A[0] + a2, A[1] + b2) for a2, b2 in FOOT_BIG]
            if any(p not in fl or p == HP1 or occ.get(p, m.id) != m.id for p in sqs):
                continue
            if A not in dist:
                continue
            n = dist[A]
            hits = HP1 in strikes_from(rules, room, m.kind, *A)
            if hits and n <= n0:
                k = n * 100000 + A[0] * 100 + A[1]
            elif not hits and n < n0:
                k = 10000000 + n * 100000 + A[0] * 100 + A[1]
            else:
                continue
            if best is None or k < best:
                best = k
        if best is not None:
            A = ((best % 100000) // 100, best % 100)
            bwant[m.id] = {(A[0] + a2, A[1] + b2) for a2, b2 in FOOT_BIG}
    big_dest = set()
    for i, sq in bwant.items():
        if not any(j < i and bwant[j] & sq for j in bwant):
            goes[i] = min(sq)
            big_dest |= sq
    claims = {}
    for m in movers:
        if m.kind in rules.big or (m.x, m.y) not in dist:
            continue
        n0 = dist[(m.x, m.y)]
        ranged = m.kind in rules.leapers or rules.reach[m.kind][0] >= 2
        back = ranged and (rules.backoff == "always" or (rules.backoff == "alternate" and (t + m.id) % 2 == 0))
        best = None
        for A in room.nb.get((m.x, m.y), ()):
            if A in occ or A == HP1 or A in big_dest or A not in dist:
                continue
            n = dist[A]
            hits = HP1 in strikes_from(rules, room, m.kind, *A)
            if hits and (n <= n0 or back):
                k = n * 100000 + A[0] * 100 + A[1]
            elif not hits and n < n0:
                k = 10000000 + n * 100000 + A[0] * 100 + A[1]
            else:
                continue
            if best is None or k < best:
                best = k
        if best is not None:
            A = ((best % 100000) // 100, best % 100)
            if A not in claims or m.id < claims[A]:
                claims[A] = m.id
    for A, i in claims.items():
        goes[i] = A

    # ---- the next state
    new = []
    for m in mons:
        if m.id not in alive:
            continue
        if m.id in goes:
            x, y = goes[m.id]
        elif m.id in thrown:
            x, y = thrown[m.id]
        else:
            x, y = m.x, m.y
        new.append(Mon(m.id, m.kind, x, y, mhp[m.id], 2 if (rules.shield_stun and m.id in shielded and m.kind not in rules.unstunned) else 1))
    kills = len(slain)
    hp1 = min(h.mx, h.hp - taken + heal)
    fury1 = 0 if whirling else (min(rules.fury_need, h.fury + kills) if cls == "barbarian" else 0)
    leap1 = rules.leap_cool if leapt else max(0, h.leap - 1)
    store1 = 0
    if h.plate and cls == "knight":
        kept = 0 if a == "bash" else h.store if blocking else max(0, h.store - rules.plate_cool)
        store1 = min(rules.plate_cap, kept + drunk)
    stood_on = set(passed) if walk else {HP1}
    spear_at1 = spear_land or (None if h.spear_at in stood_on else h.spear_at)   # (walked over: back in hand)
    h1 = h._replace(x=HP1[0], y=HP1[1], hp=hp1, light=h.light - light_used, heals=h.heals - heal_used,
                    potions=h.potions - potion_used, strong=h.strong - strong_used, leap=leap1, fury=fury1, store=store1, spear_at=spear_at1)
    dealt = sum(min(m.hp, sum(v for typ, v in hurt.get(m.id, ()) if typ not in ("shot", "burst"))) for m in mons)
    if slammed:
        ev.append("slam")
    if crashed:
        ev.append("crash")
    if thrown:
        ev.append("thrown")
    stood = set(passed) if walk else {HP1}   # (the squares stood on: snow there is trodden flat)
    trod1 = trod | {p for p in stood if "packs" in room.ground.get(p, ())}
    return State(h1, tuple(new), t + 1, frozenset(trod1)), Out(dealt, taken, kills, wasted, tuple(ev))


def threats(st, rules, room):
    """The squares each awake monster strikes next turn if the hero ends there (the red squares;
    an ogre resting then: none)."""
    out = set()
    for m in st.mons:
        if m.awake != 1 or ((m.kind in rules.slow or "slow" in ground_at(room, st.trod, (m.x, m.y))) and (st.t + m.id) % 2 == 1):
            continue
        out |= strikes_from(rules, room, m.kind, m.x, m.y)
    return out


def actions(st, rules, room, specials=True):
    """The hero's sensible actions: steps and blows, waiting, healing when hurt, and (specials)
    the class's own moves where they can do something."""
    h = st.hero
    H = (h.x, h.y)
    occ = {p for m in st.mons for p in body(rules, m)}
    out = [("wait", 0, 0)]
    for dx, dy in RING:
        p = (h.x + dx, h.y + dy)
        if p in room.floor:
            out.append(("move", dx, dy))
    if (h.potions > 0 or h.strong > 0) and h.hp < h.mx:
        out.append(("quaff", 0, 0))
    if h.cls == "wizard":
        if h.heals > 0 and h.hp < h.mx:
            out.append(("heal", 0, 0))
        if h.light > 0 and any(_lined(H, p) for p in occ):
            out.append(("lightning", 0, 0))
    if not specials:
        return out
    if h.cls == "knight":
        for i, d in enumerate(RING):
            out.append(("block",) + d)
            arc = [RING[(i + k) % 8] for k in range(-rules.plate_arc, rules.plate_arc + 1)] if h.plate and h.store > 0 else [d]
            if any((h.x + e[0], h.y + e[1]) in occ for e in arc):
                out.append(("bash",) + d)
    elif h.cls == "wizard":
        for d in RING:
            for s in range(1, rules.zap_range + 1):
                p = (h.x + d[0] * s, h.y + d[1] * s)
                if p not in room.floor:
                    break
                if p in occ:
                    out.append(("zap",) + d)
                    break
    elif h.cls == "barbarian":
        if h.leap == 0:
            for d in RING:
                mid, land = (h.x + d[0], h.y + d[1]), (h.x + 2 * d[0], h.y + 2 * d[1])
                if mid in room.floor and land in room.floor and land not in occ:
                    out.append(("leap",) + d)
        if h.fury >= rules.fury_need:
            out.append(("whirl", 0, 0))
        if h.spear and h.spear_at is None:   # (Corwin's spear: a throw that strikes something)
            for d in RING:
                for s in range(1, h.reach + 1):
                    p = (h.x + d[0] * s, h.y + d[1] * s)
                    if p not in room.floor:
                        break
                    if p in occ:
                        out.append(("throw",) + d)
                        break
    return out


def _lined(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    return (dx == 0 or dy == 0 or abs(dx) == abs(dy)) and 0 < max(abs(dx), abs(dy)) <= 4


def over(st):
    """'won' (none left), 'dead', or None."""
    if st.hero.hp <= 0:
        return "dead"
    if not st.mons:
        return "won"
    return None
