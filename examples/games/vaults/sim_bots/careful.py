"""A careful player: reads the board as a cautious human would, and looks one turn ahead.

Each turn in a fight it tries every move it might make (a step, a blow, a spell, a potion; in the
new rules the knight's raised shield when he cannot step off a marked square, and the wizard's
staff bolt) and plays the monsters' answer as the rules do: who strikes the square it ends on
(their patterns, reach/4, the way clear, cover by another), who steps where (towards a square
from which it strikes, never backing off), a beetle's burst, an ogre resting every other turn.
Then it looks at the turn after: the best it could do from there. It values its hit points the
more the fewer it has, takes a blow only when the trade is worth it - a blow that kills, or a
foe that would otherwise mirror its steps for ever - fights from a corridor or door when more
than one comes, and steps out of a portal's mouth only to seal it. Out of a fight it gathers
cinders, picks up what it sees, rests when hurt and the food allows, drinks when low, looks
into the rooms of a level while its turns allow, then takes the stairs (the fifth level: the ember).

It knows what a player is shown: the monsters awake (it saw them wake) and the floor; the map's
monsters asleep it does not use, except that a square one stands on cannot be walked into.
"""

import atexit
import heapq
import json
import os
from collections import deque

DIRS8 = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
ORTH = [(1, 0), (-1, 0), (0, 1), (0, -1)]
DIAG = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
RING = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
RING_I = {d: i for i, d in enumerate(RING)}
JUMPS = [(1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)]
DIRSETS = {"orth": ORTH, "diag": DIAG, "all": DIRS8}
HEAVY = {"ogre", "warden"}
SUMMONED = {"ember_imp", "stone_hound", "bone_archer", "frost_wisp", "moss_troll"}   # (the wizard's Summon: companions)
RANGED = {"kobold", "skeleton", "spider"}   # (reach from 2, or a leap: caught close, they back off - vaults_new2 on)

# kind -> (hit points, damage, experience), as the two rules files have them
STATS = {
    "old": {"rat": (5, 2, 10), "kobold": (8, 3, 25), "spider": (12, 4, 50), "skeleton": (13, 4, 60),
            "ghoul": (18, 5, 120), "ogre": (30, 9, 220), "wraith": (22, 6, 350), "warden": (60, 7, 2000),
            "beetle": (4, 2, 15)},
    "new": {"rat": (6, 3, 10), "kobold": (10, 4, 25), "spider": (14, 5, 50), "skeleton": (15, 5, 60),
            "ghoul": (22, 6, 120), "ogre": (40, 10, 220), "wraith": (26, 7, 350), "warden": (80, 9, 2000),
            "beetle": (5, 2, 15)},
}
REACH = {"rat": (1, 1, "orth"), "kobold": (2, 2, "all"), "skeleton": (2, 4, "diag"), "ghoul": (1, 1, "all"),
         "wraith": (1, 3, "orth"), "warden": (1, 2, "all"), "beetle": (1, 1, "orth"), "ogre": (1, 1, "all")}

DEATH = -1e6
EXPLORE = 0.35     # (share of a level's turns, of those left, for looking into rooms off the way: food,
TURNS = 1500       # potions, a finer blade - the way down alone leaves a hero starving by the fourth level)
POTION_COST = 60
SPELL_COST = {"lightning": 14, "heal": 30}


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


class Mon:
    __slots__ = ("id", "k", "x", "y", "hp", "awake", "big")

    def __init__(self, id, k, x, y, hp, awake, big):
        self.id, self.k, self.x, self.y, self.hp, self.awake, self.big = id, k, x, y, hp, awake, big

    def body(self, x=None, y=None):
        x = self.x if x is None else x
        y = self.y if y is None else y
        if self.big:
            return [(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)]
        return [(x, y)]


class Board:
    """This turn's state, as the player reads it, and the rules' monsters' turn played on it."""

    def __init__(self, a, cls, mem):
        self.a, self.cls, self.mem = a, cls, mem
        self.new = mem["rules"] == "new"
        self.stats = STATS["new" if self.new else "old"]
        (x, y, hp, mx, lvl, xp, gold), = a["hero1"]
        self.pos, self.hp, self.mx, self.lvl = (x, y), hp, mx, lvl
        self.depth = a["depth1"][0][0] if a["depth1"] else 1
        lv = mem.get("level")
        if lv is None or lv["depth"] != self.depth or lv["start"] != tuple(a["start"][0]):
            lv = mem["level"] = new_level(a, self.depth)
        self.lv = lv
        self.floor = lv["floor"]
        self.T = a["turn1"][0][0] if a["turn1"] else 0
        sh = dict((k, v) for k, v in a["sheet"])
        self.sheet = sh
        self.guard = sh.get("guard", 0)
        rage = 2 if cls == "barbarian" and hp * 2 <= mx and hp > 0 else 0
        self.blow = sh.get("blow", 1) + rage
        self.zap = sh.get("zap", 0) if self.new and cls == "wizard" else 0
        self.bolt = sh.get("bolt", 0)
        self.heal_amt = sh.get("heal", 0)
        self.charges = {sp: n for sp, n, _ in a["spell_left"]}
        self.potions = a["pack1"][0][0] if a["pack1"] else 0
        self.dpt = max(self.blow, self.zap, 1)
        perks = mem.get("perks", {})
        self.slam = 2 + 2 * perks.get("slam", 0)
        self.sweep_all = (not self.new) and cls == "barbarian" and perks.get("whirl", 0) > 0
        self.thirst = 2 * perks.get("thirst", 0) if cls == "barbarian" else 0   # (Bloodthirst: per kill)
        self.pull = sh.get("pull", 0)
        # Corwin's things (Brannoc's second quest): the plate's store (None: no plate), the spear in hand
        self.plate = sh.get("plate") if cls == "knight" else None
        self.spear = sh.get("spear", 0) if cls == "barbarian" and sh.get("spear_held") == 1 else 0
        self.spear_reach = sh.get("spear_reach", 0)
        self.spear_at = next(((sx, sy) for d, sx, sy in a.get("spear_at1", []) if d == self.depth), None)
        # every monster on the map (for where one stands); those awake are the ones the player knows
        self.all = []
        for (i, k, mx_, my_, h, w) in a["mon1"]:
            self.all.append(Mon(i, k, mx_, my_, h, w, self.new and k == "ogre"))
        self.all.sort(key=lambda m: m.id)
        self.known = [m for m in self.all if m.awake == 1 and h_ok(m)]
        self.body_at = {}
        for m in self.all:
            for sq in m.body():
                self.body_at[sq] = m
        self.portals = {(px, py): h for (px, py, h, o) in a["portal1"] if h > 0}
        # those who stand in the way: Brannoc; Lydia (vaults_new2 on) gives way - walked into, she changes
        # places with the hero - but the monsters go round her, and those nearer her than the hero go for her.
        # (The page's npc/3 is where she stood at the start of the last turn: her square now is not shown.)
        self.npcs = {(nx, ny) for (n, nx, ny) in a["npc"]}
        self.lydia = None
        for (n, nx, ny) in a["npc"]:
            if str(n) == "lydia":
                self.npcs.discard((nx, ny))
                self.lydia = (nx, ny)
            elif str(n) in SUMMONED:   # (a summoned creature gives way too; npc/3 is where it stood - ally1 where it is)
                self.npcs.discard((nx, ny))
        self.lyd_active = self.lydia is not None and mem.get("lyd_mode") in ("fight", "ally", "alone")
        self.blocked = set(self.body_at) | set(self.portals) | self.npcs
        self.mouths = {(ma, mb) for (_, _, ma, mb) in a["next_mouth"]}
        self.cinders = {(cx, cy): (s, l) for (cx, cy, s, l) in a["cinder1"]}
        self.hd_cache = {}
        self.strike_bonus = 0.0     # (a foe mirroring every step: a blow is worth more, per point of its blow)

    # ---------------------------------------------------------------- the monsters' patterns
    def strike_set(self, k, x0, y0):
        key = (k, x0, y0)
        sc = self.lv["scache"]
        s = sc.get(key)
        if s is None:
            s, F = {}, self.floor
            if k == "spider":
                for dx, dy in JUMPS:
                    if (x0 + dx, y0 + dy) in F:
                        s[(x0 + dx, y0 + dy)] = None
            elif k == "ogre" and self.new:
                for dx in range(-1, 3):
                    for dy in range(-1, 3):
                        if not (0 <= dx <= 1 and 0 <= dy <= 1) and (x0 + dx, y0 + dy) in F:
                            s[(x0 + dx, y0 + dy)] = None
            else:
                mn, mxr, ds = REACH[k]
                for dx, dy in DIRSETS[ds]:
                    for st in range(1, mxr + 1):
                        sq = (x0 + dx * st, y0 + dy * st)
                        if sq not in F:
                            break
                        if st >= mn:
                            s[sq] = (dx, dy, st)
            sc[key] = s
        return s

    def hits(self, m, x0, y0, E, blockers=None):
        """Whether m, standing at (x0, y0), strikes E (and no one stands in the way)."""
        s = self.strike_set(m.k, x0, y0)
        if E not in s:
            return False
        info = s[E]
        if info is None or blockers is None:
            return True
        dx, dy, st = info
        for s2 in range(1, st):
            b = blockers.get((x0 + dx * s2, y0 + dy * s2))
            if b is not None and b != m.id:
                return False
        return True

    def felt(self, m):
        return max(1, self.stats[m.k][1] - self.guard)

    def rests(self, m, T):
        return m.k == "ogre" and (T + m.id) % 2 == 1

    def hd(self, E, cap=24):
        d = self.hd_cache.get(E)
        if d is None:
            d = bfs(self.floor, E, cap)
            self.hd_cache[E] = d
        return d

    # ---------------------------------------------------------------- what one action brings
    def simulate(self, act):
        cls, (x, y) = self.cls, self.pos
        kind, dx, dy = act
        E = (x, y)
        hurt, stag, thrown = {}, set(), {}
        heal, shield, spent = 0, None, 0.0
        portal_hit = {}

        if kind == "move":
            T = (x + dx, y + dy)
            if T in self.body_at or T in self.portals:          # a blow
                sqs = [T]
                if cls == "barbarian":
                    if self.sweep_all:
                        sqs = [(x + a_, y + b_) for a_, b_ in DIRS8]
                    else:
                        i = RING_I[(dx, dy)]
                        for j in ((i + 1) % 8, (i + 7) % 8):
                            sqs.append((x + RING[j][0], y + RING[j][1]))
                ids = set()
                for sq in sqs:
                    m = self.body_at.get(sq)
                    if m is not None:
                        ids.add(m.id)
                    if sq in self.portals:
                        portal_hit[sq] = portal_hit.get(sq, 0) + self.blow
                for i_ in ids:
                    hurt[i_] = hurt.get(i_, 0) + self.blow
                m = self.body_at.get(T)
                if cls == "knight" and not self.new and m is not None and m.hp > self.blow:
                    self.knock(m, dx, dy, hurt, stag, thrown)
            elif T in self.floor and T not in self.blocked:
                E = T
        elif kind == "zap":
            for st in (1, 2):
                sq = (x + dx * st, y + dy * st)
                if sq not in self.floor:
                    break
                if sq in self.body_at:
                    m = self.body_at[sq]
                    hurt[m.id] = hurt.get(m.id, 0) + self.zap
                    if m.hp > self.zap and m.k not in HEAVY:     # (vaults_new3: knocked a square back)
                        self.knock(m, dx, dy, hurt, stag, thrown)
                    break
                if sq in self.portals:
                    portal_hit[sq] = portal_hit.get(sq, 0) + self.zap
                    break
        elif kind == "lightning":
            best = None
            for i, (ddx, ddy) in enumerate(RING):
                for st in range(1, 5):
                    sq = (x + ddx * st, y + ddy * st)
                    if sq not in self.floor:
                        break
                    if sq in self.body_at or sq in self.portals:
                        k = st * 10 + i
                        if best is None or k < best:
                            best = k
                        break
            if best is not None:
                ddx, ddy = RING[best % 10]
                ids = set()
                for st in range(1, 5):
                    sq = (x + ddx * st, y + ddy * st)
                    if sq not in self.floor:
                        break
                    if sq in self.body_at:
                        ids.add(self.body_at[sq].id)
                    if sq in self.portals:
                        portal_hit[sq] = portal_hit.get(sq, 0) + self.bolt // 2
                for i_ in ids:
                    hurt[i_] = hurt.get(i_, 0) + self.bolt
                spent += SPELL_COST["lightning"]
        elif kind == "heal":
            heal = self.heal_amt
            spent += SPELL_COST["heal"]
        elif kind == "quaff":
            heal = 8
            spent += POTION_COST
        elif kind == "block":
            shield = RING_I[(dx, dy)]
        elif kind == "bash" and self.plate:   # (Corwin's plate let out: the bashed square and its arc)
            i = RING_I[(dx, dy)]
            for j in (i, (i + 1) % 8, (i + 7) % 8):
                sq = (x + RING[j][0], y + RING[j][1])
                m = self.body_at.get(sq)
                if m is not None:
                    hurt[m.id] = hurt.get(m.id, 0) + self.plate + (2 if j == i else 0)
                if sq in self.portals:
                    portal_hit[sq] = portal_hit.get(sq, 0) + self.plate + (2 if j == i else 0)
            m = self.body_at.get((x + dx, y + dy))
            if m is not None and m.hp > 2 + self.plate and m.k not in HEAVY:
                self.knock(m, dx, dy, hurt, stag, thrown)
                if m.id in thrown:
                    stag.add(m.id)   # (flung by the shield: its blow lost)
        elif kind == "throw" and self.spear:   # (Corwin's spear: the first foe or portal on the line)
            for st in range(1, self.spear_reach + 1):
                sq = (x + dx * st, y + dy * st)
                if sq not in self.floor or sq in self.npcs:
                    break
                if sq in self.body_at:
                    m = self.body_at[sq]
                    hurt[m.id] = hurt.get(m.id, 0) + self.spear
                    break
                if sq in self.portals:
                    portal_hit[sq] = portal_hit.get(sq, 0) + self.spear
                    break
            spent += 3.0   # (it must be fetched before the next throw)

        byid = {m.id: m for m in self.all}
        fallen = {i for i, d in hurt.items() if d >= byid[i].hp}

        def at_end(m):
            return thrown.get(m.id, (m.x, m.y))

        def end_sqs(m):
            if m.id in thrown:
                return [thrown[m.id]]
            return m.body()
        # beetles' bursts
        burst = {i for i in hurt if byid[i].k == "beetle" and hurt[i] >= byid[i].hp}
        frontier = list(burst)
        while frontier:
            b = byid[frontier.pop()]
            bp = at_end(b)
            for m in self.all:
                if m.k == "beetle" and m.id not in burst and cheb(at_end(m), bp) <= 1:
                    burst.add(m.id)
                    frontier.append(m.id)
        extra = {}
        blast = 0
        for b in burst:
            bp = at_end(byid[b])
            for m in self.all:
                if m.id != b and any(cheb(s, bp) <= 1 for s in end_sqs(m)):
                    extra[m.id] = extra.get(m.id, 0) + 3
            if cheb(E, bp) <= 1:
                blast += 3
        slain = {i for i in set(hurt) | set(extra) if hurt.get(i, 0) + extra.get(i, 0) >= byid[i].hp} | burst

        blockers = {}
        for m in self.all:
            if m.id not in fallen:
                for s in end_sqs(m):
                    blockers[s] = m.id
        # the monsters' turn
        dmg, strikers, movers = blast, [], []
        stored = 0
        for m in self.known:
            if m.id in fallen or m.id in stag or self.rests(m, self.T):
                continue
            if m.id in thrown:                  # (flung: it strikes from where it lands, and stays there)
                if self.hits(m, thrown[m.id][0], thrown[m.id][1], E):
                    dmg += self.felt(m)
                    strikers.append(m.id)
                continue
            if self.hits(m, m.x, m.y, E, blockers):
                if shield is not None and self.shielded(m, E, shield):
                    movers.append(m)            # (its blow met the shield: it steps round it)
                    if self.plate is not None:  # (Corwin's plate drinks it: all but the 1 that gets through)
                        stored += self.stats[m.k][1] - 1
                    continue
                dmg += self.felt(m)
                strikers.append(m.id)
            elif self.lyd_active and self.hits(m, m.x, m.y, self.lydia):
                continue                        # (it strikes Lydia, where it stands)
            else:
                movers.append(m)
        if self.thirst:
            heal += self.thirst * sum(1 for i in slain if i < 1000 or not self.new)
        hp1 = min(self.mx, self.hp - dmg + heal)
        # where the others step
        newpos = self.moves(movers, E, thrown, slain)
        after = []
        for m in self.all:
            if m.id in slain or m.awake != 1:
                continue
            h = m.hp - hurt.get(m.id, 0) - extra.get(m.id, 0)
            p = newpos.get(m.id, at_end(m))
            after.append(Mon(m.id, m.k, p[0], p[1], h, 1, m.big))
        dealt = 0.0
        for i, d in hurt.items():
            m = byid[i]
            if m.awake != 1 and i not in slain:
                continue
            dealt += self.hitval(m, min(d + extra.get(i, 0), m.hp), i in slain)
        for i in extra:
            if i not in hurt and i in slain:
                dealt += self.hitval(byid[i], byid[i].hp, True)
        for sq, d in portal_hit.items():
            dealt += 3 * d + (40 if d >= self.portals[sq] else 0)
        if self.plate is not None:   # (Corwin's plate: what it will hold, worth a part of the blow it makes)
            dealt += 1.0 * min(6 - self.plate, stored)   # (what a block adds to it; a bash's worth is its hurt)
        return {"E": E, "hp1": hp1, "dmg": dmg, "dealt": dealt, "spent": spent, "after": after,
                "slain": slain, "strikers": strikers, "hurt": hurt}

    def knock(self, m, dx, dy, hurt, stag, thrown):
        """A foe flung a square on: onto open floor (the old rules: it loses its turn; the new: it keeps
        it, striking from where it lands), into a wall or a portal (slammed) or another (crashed)."""
        P = (m.x + dx, m.y + dy)
        if P not in self.floor or P in self.portals:
            hurt[m.id] += self.slam
            stag.add(m.id)
        elif P in self.body_at:
            o = self.body_at[P]
            hurt[m.id] += self.slam
            hurt[o.id] = hurt.get(o.id, 0) + self.slam
            stag.update((m.id, o.id))
        elif P not in self.npcs and P != self.lydia:
            thrown[m.id] = P
            if not self.new:
                stag.add(m.id)

    def shielded(self, m, E, shield):
        if m.big:
            dirs = {(sx - E[0], sy - E[1]) for (sx, sy) in m.body() if cheb((sx, sy), E) == 1}
        else:
            sx, sy = m.x - E[0], m.y - E[1]
            dirs = {((sx > 0) - (sx < 0), (sy > 0) - (sy < 0))}
        for d in dirs:
            if d in RING_I and (RING_I[d] - shield) % 8 in (0, 1, 7):
                return True
        return False

    def moves(self, movers, E, thrown, slain):
        """Where each monster that does not strike steps (mbest / bbest, as the rules have it)."""
        if not movers:
            return {}
        hd = self.hd(E)
        occ = set()
        for m in self.all:
            if m.id in slain:
                continue
            if m.id in thrown:
                occ.add(thrown[m.id])
            else:
                occ.update(m.body())
        occ |= set(self.portals) | self.npcs
        L = self.lydia
        if L is not None:
            occ.add(L)
        occ |= {q for q in self.mouths if q != E}     # (one coming through a portal, unless the hero stands there)
        F = self.floor
        out = {}
        bigdest = set()
        # the ogres first
        bwant = {}
        for m in movers:
            if not m.big:
                continue
            n0 = hd.get((m.x, m.y))
            if n0 is None:
                continue
            best = None
            own = set(m.body())
            for dx, dy in DIRS8:
                A, B = m.x + dx, m.y + dy
                if (A, B) not in F:
                    continue
                sqs = m.body(A, B)
                if any(s not in F or s == E or (s in occ and s not in own) for s in sqs):
                    continue
                n = hd.get((A, B))
                if n is None:
                    continue
                if n <= n0 and E in self.strike_set(m.k, A, B):
                    k = n * 100000 + A * 100 + B
                elif n < n0:
                    k = 10000000 + n * 100000 + A * 100 + B
                else:
                    continue
                if best is None or k < best:
                    best = k
            if best is not None:
                bwant[m.id] = ((best % 100000) // 100, best % 100)
        taken = {}
        for i in sorted(bwant):
            m = next(mm for mm in movers if mm.id == i)
            sqs = m.body(*bwant[i])
            if any(s in taken for s in sqs):
                continue
            for s in sqs:
                taken[s] = i
            out[i] = bwant[i]
            bigdest.update(sqs)
        claims = {}
        for m in movers:
            if m.big:
                continue
            n0 = hd.get((m.x, m.y))
            ranged = m.k in RANGED
            chase = (self.lyd_active and cheb((m.x, m.y), L) < cheb((m.x, m.y), E) and cheb((m.x, m.y), L) <= 6)
            if n0 is None and not ranged and not chase:
                continue
            best = None
            for dx, dy in DIRS8:
                A, B = m.x + dx, m.y + dy
                s = (A, B)
                if s not in F or s in occ or s == E or s in bigdest:
                    continue
                if chase:                       # (it goes for Lydia instead)
                    n, c0 = cheb(s, L), cheb((m.x, m.y), L)
                    if L in self.strike_set(m.k, A, B):
                        k = n * 100000 + A * 100 + B
                    elif n < c0:
                        k = 10000000 + n * 100000 + A * 100 + B
                    else:
                        continue
                else:
                    n = hd.get(s)
                    if n is None:
                        continue
                    strikes = E in self.strike_set(m.k, A, B)
                    if strikes and (ranged or (n0 is not None and n <= n0)):   # (a spear caught close backs off)
                        k = n * 100000 + A * 100 + B
                    elif n0 is not None and n < n0:
                        k = 10000000 + n * 100000 + A * 100 + B
                    else:
                        continue
                if best is None or k < best:
                    best = k
            if best is not None:
                s = ((best % 100000) // 100, best % 100)
                if s not in claims or claims[s] > m.id:
                    claims[s] = m.id
        for s, i in claims.items():
            out[i] = s
        return out

    def hitval(self, m, d, kill):
        t = self.felt(m)
        v = 6.0 * t * d / self.dpt
        if kill:
            v += 25 + (0 if m.id >= 1000 else self.stats[m.k][2] / 10.0)
        return v

    # ---------------------------------------------------------------- the worth of hit points
    def U(self, h):
        if h <= 0:
            return DEATH
        return 10.0 * h + 15.0 * min(h, self.mx / 2.0)

    # ---------------------------------------------------------------- the turn after
    def next_value(self, E, hp1, after):
        """The best the hero can do next turn from E, the monsters where they will stand (no steps)."""
        T2 = self.T + 1
        acting = [m for m in after if not self.rests(m, T2) and m.hp > 0]
        body = {}
        for m in after:
            for s in m.body():
                body[s] = m
        blocked = set(body) | set(self.portals) | self.npcs
        base = self.U(hp1)
        best = None

        def threat(sq, skip=()):
            return sum(self.felt(m) for m in acting if m.id not in skip and self.hits(m, m.x, m.y, sq))
        stay = threat(E)
        for dx, dy in [(0, 0)] + DIRS8:
            s = (E[0] + dx, E[1] + dy)
            if (dx or dy) and (s not in self.floor or s in blocked):
                continue
            v = self.U(hp1 - (stay if s == E else threat(s))) - base
            if best is None or v > best:
                best = v
        # a blow (or the staff's bolt) from where it stands
        targets = {}
        for dx, dy in DIRS8:
            s = (E[0] + dx, E[1] + dy)
            if s in body:
                targets.setdefault(body[s].id, (body[s], self.blow))
            if self.zap:
                for st in (1, 2):
                    s = (E[0] + dx * st, E[1] + dy * st)
                    if s not in self.floor:
                        break
                    if s in body:
                        m = body[s]
                        if self.zap > targets.get(m.id, (m, 0))[1]:
                            targets[m.id] = (m, self.zap)
                        break
        for m, d in targets.values():
            kill = d >= m.hp
            skip = {m.id} if kill or (self.cls == "knight" and not self.new) else set()
            dd = threat(E, skip)
            if kill and m.k == "beetle" and cheb((m.x, m.y), E) <= 1:
                dd += 3
            v = self.U(hp1 - dd) - base + self.hitval(m, min(d, m.hp), kill) + self.strike_bonus * self.felt(m)
            if v > best:
                best = v
        return best


def h_ok(m):
    return m.hp > 0


def new_level(a, depth):
    floor = set(a["floor"])
    room_of = {}
    rooms = {}
    for (i, j, x0, y0, w, h) in a["room"]:
        rooms[(i, j)] = (x0 + w // 2, y0 + h // 2)
        for X in range(x0, x0 + w):
            for Y in range(y0, y0 + h):
                room_of[(X, Y)] = (i, j)
    return {"depth": depth, "start": tuple(a["start"][0]), "floor": floor, "room_of": room_of, "rooms": rooms,
            "scache": {}, "visited": set(), "items": {}, "t0": None, "rested_for_stairs": False}


def bfs(floor, src, cap=24):
    d = {src: 0}
    q = deque([src])
    while q:
        c = q.popleft()
        n = d[c]
        if n >= cap:
            continue
        for dx, dy in DIRS8:
            s = (c[0] + dx, c[1] + dy)
            if s in floor and s not in d:
                d[s] = n + 1
                q.append(s)
    return d


def path_step(floor, src, goals, avoid=(), blocked=(), cap=200):
    """The first step of a cheapest way from src to any of goals, and its length: a step costs 1, and
    one onto a marked square near (three squares or less) 8 more - farther off, the marks will have moved."""
    goals = set(goals)
    if not goals:
        return None
    dist, first, n = {src: 0}, {src: None}, {src: 0}
    heap = [(0, 0, src)]
    k = 0
    while heap:
        c0, _, c = heapq.heappop(heap)
        if c0 > dist.get(c, 1e9):
            continue
        if c in goals and c != src:
            f = first[c]
            return (f[0] - src[0], f[1] - src[1]), n[c]
        if n[c] >= cap:
            continue
        for dx, dy in DIRS8:
            s = (c[0] + dx, c[1] + dy)
            if s not in floor or (s in blocked and s not in goals):
                continue
            c1 = c0 + 1 + (8 if s in avoid and cheb(s, src) <= 3 else 0)
            if c1 < dist.get(s, 1e9):
                dist[s], first[s], n[s] = c1, (first[c] or s), n[c] + 1
                k += 1
                heapq.heappush(heap, (c1, k, s))
    return None


# ---------------------------------------------------------------- a log of each game (opt in: CAREFUL_LOG=path)
_LOG = {"rec": None}


def _flush():
    rec, path = _LOG["rec"], os.environ.get("CAREFUL_LOG")
    if rec and path:
        with open(path, "a") as f:
            f.write(json.dumps(rec) + "\n")
    _LOG["rec"] = None


atexit.register(_flush)


def _note(a, cls, mem):
    rec = mem.get("rec")
    if rec is None:
        _flush()
        rec = mem["rec"] = _LOG["rec"] = {"cls": cls, "rules": mem["rules"], "hurt_by": {}, "hurt_at": {},
                                          "turns": {}, "stall_max": 0, "blocks": 0, "shielded": 0, "flee": 0,
                                          "potions": 0, "rests": 0, "last": None}
    d = str(a["depth1"][0][0] if a["depth1"] else 1)
    for _, ev in a["event"]:
        f = getattr(ev, "functor", ev)
        if f == "struck":
            k, n = str(ev.args[0]), ev.args[1]
        elif f == "blast":
            k, n = "beetle burst", ev.args[0]
        else:
            if f == "shielded":
                rec["shielded"] += 1
            continue
        rec["hurt_by"][k] = rec["hurt_by"].get(k, 0) + n
        rec["hurt_at"][d] = rec["hurt_at"].get(d, 0) + n
    return rec


# ---------------------------------------------------------------- the player
def act(a, cls, mem):
    rec = _note(a, cls, mem)
    act_ = _act(a, cls, mem)
    if act_[0] == "block":
        rec["blocks"] += 1
    elif act_[0] == "quaff":
        rec["potions"] += 1
    elif act_[0] == "rest":
        rec["rests"] += 1
    rec["stall_max"] = max(rec["stall_max"], mem.get("stall", 0))
    rec["turns"] = {"%d %s" % k: n for k, n in sorted(mem.get("modes", {}).items())}
    if a["hero1"]:
        h = a["hero1"][0]
        rec["last"] = {"depth": a["depth1"][0][0] if a["depth1"] else 1, "hp": h[2], "max": h[3], "level": h[4],
                       "act": list(act_), "near": sorted({str(m[1]) for m in a["mon1"] if m[5] == 1 and max(
                           abs(m[2] - h[0]), abs(m[3] - h[1])) <= 4}), "strikers": mem.get("pred_strikers", [])}
    return act_


def _act(a, cls, mem):
    mem["pred_strikers"] = []
    if a["pend1"] and a["pend1"][0][0] > 0:
        if a["offer"]:
            p = dict(a["offer"]).get(1)
            if p is not None:
                perks = mem.setdefault("perks", {})
                perks[str(p)] = perks.get(str(p), 0) + 1
        return ("pick", 1, 0)
    b = Board(a, cls, mem)
    lv = b.lv
    if lv["t0"] is None:
        lv["t0"] = b.T
    here = b.lv["room_of"].get(b.pos)
    if here:
        lv["visited"].add(here)
    for (k, ix, iy) in a["shown_item"]:
        lv["items"][(ix, iy)] = k
    lv["items"].pop(b.pos, None)
    # dealt damage last turn? (for the stall count)
    evs = [getattr(ev, "functor", ev) for _, ev in a["event"]]
    for e in evs:
        if e == "l_seen" and mem.get("lyd_mode") is None:
            mem["lyd_mode"] = "fight"
        elif e == "l_ally":
            mem["lyd_mode"] = "ally"
        elif e in ("l_fell", "l_left", "parting"):
            mem["lyd_mode"] = "gone"
    if mem.get("lyd_mode") == "ally" and lv["depth"] != mem.setdefault("lyd_depth", lv["depth"]):
        mem["lyd_mode"] = "gone"
    dealt = any(e in ("blow", "bolt", "zapped", "slain", "bashed") for e in evs)
    struck = any(e in ("struck", "blast") for e in evs)
    hd0 = b.hd(b.pos)
    engaged = [m for m in b.known if cheb((m.x, m.y), b.pos) <= 9 and min(
        hd0.get(s, 99) for s in m.body()) <= 14]
    # turns of a fight in which nothing is hurt (a foe mirroring the hero, or one that cannot come on)
    if engaged and not dealt:
        mem["stall"] = mem.get("stall", 0) + 1
    elif dealt or not engaged:
        mem["stall"] = 0
    hist = mem.setdefault("hist", [])
    hist.append(b.pos)
    del hist[:-12]
    modes = mem.setdefault("modes", {})
    key = (b.depth, "fight" if engaged else "explore")
    modes[key] = modes.get(key, 0) + 1
    if engaged:
        return fight(b, engaged, mem)
    mem["stall"] = 0
    act_ = explore(b, mem)
    mem["why"] = mem.get("why_now")
    return act_


def candidates(b, engaged):
    cls, (x, y) = b.cls, b.pos
    acts = [("wait", 0, 0)]
    for dx, dy in DIRS8:
        T = (x + dx, y + dy)
        if T in b.body_at or T in b.portals:
            acts.append(("move", dx, dy))
        elif T in b.floor and T not in b.blocked:
            acts.append(("move", dx, dy))
    if cls == "wizard":
        if b.charges.get("lightning", 0) > 0:
            acts.append(("lightning", 0, 0))
        if b.charges.get("heal", 0) > 0 and b.hp < b.mx * 0.6:
            acts.append(("heal", 0, 0))
        if b.new and b.zap:
            for dx, dy in DIRS8:
                for st in (1, 2):
                    s = (x + dx * st, y + dy * st)
                    if s not in b.floor:
                        break
                    if s in b.body_at or s in b.portals:
                        acts.append(("zap", dx, dy))
                        break
    if b.potions > 0 and b.hp <= max(b.mx * 0.4, 1):
        acts.append(("quaff", 0, 0))
    if b.spear:   # (Corwin's spear in hand: a throw at whatever is first on a line)
        for dx, dy in DIRS8:
            for st in range(1, b.spear_reach + 1):
                s = (x + dx * st, y + dy * st)
                if s not in b.floor or s in b.npcs:
                    break
                if s in b.body_at or s in b.portals:
                    acts.append(("throw", dx, dy))
                    break
    if b.plate:   # (Corwin's plate holding something: a bash lets it out on three squares)
        for i, (dx, dy) in enumerate(RING):
            if any((x + RING[j][0], y + RING[j][1]) in b.body_at for j in (i, (i + 1) % 8, (i + 7) % 8)):
                acts.append(("bash", dx, dy))
    return acts


def fight(b, engaged, mem):
    cls, (x, y) = b.cls, b.pos
    acts = candidates(b, engaged)
    stall = mem.get("stall", 0)
    hist = mem.get("hist", [])
    dancing = len(hist) >= 8 and len(set(hist[-8:])) <= 3
    if stall >= 3 or dancing:
        b.strike_bonus = 4.0 * (max(stall, 3) - 2)
    sims = [(act_, b.simulate(act_)) for act_ in acts]
    # the knight's shield: only when every step and stand ends where a blow lands
    if cls == "knight" and b.new:
        steps = [s for act_, s in sims if act_[0] in ("wait", "move") and s["hurt"] == {}]
        stand = [s for act_, s in sims if act_[0] == "wait"]
        if (steps and all(s["dmg"] > 0 for s in steps)) or (b.plate is not None and stand and stand[0]["dmg"] > 0):
            # (Corwin's plate: struck where he stands, a block also fills it)
            for dx, dy in DIRS8:
                act_ = ("block", dx, dy)
                sims.append((act_, b.simulate(act_)))
    n_eng = len(engaged)
    # too hurt to win this (or a foe that can only be mirrored): make for the stairs - nothing follows
    # down them; on the last level the ember, which ends the game
    pots = b.potions > 0 or b.charges.get("heal", 0) > 0
    # (spears, bows and spiders back off when caught close (vaults_new2 on): in the open they cannot be
    # caught - after a few turns of it a player gives up the chase)
    give_up = 8 if b.new and all(m.k in RANGED for m in engaged) else 25
    flee = (b.hp <= 0.3 * b.mx and not pots) or stall >= give_up
    gd = goal_dist(b)
    if flee and b.depth < 5 and gd.get(b.pos) == 0:
        return ("descend", 0, 0)
    # (a foe that will not be caught - a spear backing off, one going for Lydia, one that cannot come on:
    # leave it, and go on to the stairs, taking a blow now and then for the way; the longer, the more)
    pull = (2.0 + min(18.0, 0.6 * max(0, stall - give_up))) if flee else 1.5 if b.depth >= 5 else 0.0
    # (the last level: the ember is not lifted while its warden stands (vaults_new3) - no pull to it then)
    warden = {m.id for m in b.all if m.k == "warden" and m.hp > 0}
    if b.depth >= 5 and warden:
        pull = 0.0
    # hurt, food in the pack, and the fight standing still - foes that keep off, or an ogre that cannot come
    # on (it does not fit a corridor): back off out of their reach and sight, and rest
    sup = b.a["supplies1"][0][0] if b.a["supplies1"] else 0
    hd0 = b.hd(b.pos)
    far = min(min(hd0.get(q, 99) for q in m.body()) for m in engaged) >= 3
    if b.hp <= 0.6 * b.mx and sup >= 2 and stall >= 6 and (far or all(m.big for m in engaged)):
        k = rest_kind(b, sup, b.mx - b.hp, b.charges.get("lightning"))
        if k and not b.a["rest_bar"]:
            return ("rest", k, 0)
        spots = rest_spots(b)
        if k and spots:
            gd = multi_bfs(b.floor, spots, 40)
            pull = 4.0
            flee = True
    proom = {b.lv["room_of"].get(p) for p in b.portals} - {None}
    best, best_v = None, None
    for act_, s in sims:
        E = s["E"]
        v = b.U(s["hp1"]) - b.U(b.hp) + s["dealt"] - s["spent"]
        if s["hp1"] <= 0:
            v += DEATH
        else:
            v += 0.7 * b.next_value(E, s["hp1"], s["after"])
        if s["hurt"]:        # a foe mirroring every step: strike it
            v += b.strike_bonus * m_felt(b, s)
        alive = [m for m in s["after"] if m.hp > 0]
        coming = comers(b, E, alive)
        if coming >= 2 and stall < 20:      # more than one can come at it: a corridor or a door is better
            opens = sum(1 for dx, dy in DIRS8 if (E[0] + dx, E[1] + dy) in b.floor)
            v -= 2.5 * min(3, coming - 1) * opens * (1 - stall / 20.0)
        if alive and b.hp >= 0.4 * b.mx and not flee:
            hd = b.hd(E)
            dist = min(min(hd.get(q, 30) for q in m.body()) for m in alive)
            v -= (0.8 + 0.4 * min(stall, 25)) * dist     # (the longer nothing happens, the more it goes in)
        c = b.cinders.get(E)
        if c and E != b.pos:
            v += c[0] / 4.0
        if b.spear_at is not None:   # (Corwin's spear on the floor: worth fetching)
            v += 6.0 if E == b.spear_at else -0.5 * cheb(E, b.spear_at)
        if E in b.mouths:
            v += 12
        elif proom and b.lv["room_of"].get(E) in proom:
            v -= 25         # (a portal sends more every third turn while one is in its room: fight outside it)
        if pull:
            v -= pull * gd.get(E, 60)
        if b.depth >= 5 and gd.get(E) == 0 and s["hp1"] > 0 and not (warden - s["slain"]):
            v += 1000
        if act_[0] == "wait":
            v += 0.01
        if mem.get("debug") is not None:
            mem["debug"].append((act_, round(v, 1), s["E"], s["dmg"], round(s["dealt"], 1)))
        if best_v is None or v > best_v:
            best, best_v, best_s = act_, v, s
    byid = {m.id: m.k for m in b.all}
    mem["pred_strikers"] = [byid[i] for i in best_s["strikers"]] + (["beetle burst"] if best_s["dmg"] > sum(
        b.felt(m) for m in b.all if m.id in best_s["strikers"]) else [])
    if flee:
        mem.setdefault("rec", {})["flee"] = mem.get("rec", {}).get("flee", 0) + 1
    return best


def multi_bfs(floor, srcs, cap):
    d = {s: 0 for s in srcs}
    q = deque(srcs)
    while q:
        c = q.popleft()
        if d[c] >= cap:
            continue
        for dx, dy in DIRS8:
            n = (c[0] + dx, c[1] + dy)
            if n in floor and n not in d:
                d[n] = d[c] + 1
                q.append(n)
    return d


def comers(b, E, alive):
    """How many of the monsters could reach a square beside E within four steps (others in the way)."""
    body = {}
    for m in alive:
        for q in m.body():
            body[q] = m.id
    d = {E: 0}
    q = deque([E])
    near = set()
    while q:
        c = q.popleft()
        if d[c] >= 4:
            continue
        for dx, dy in DIRS8:
            n = (c[0] + dx, c[1] + dy)
            if n in body:
                near.add(body[n])
            elif n in b.floor and n not in d:
                d[n] = d[c] + 1
                q.append(n)
    return len(near)


def m_felt(b, s):
    byid = {m.id: m for m in b.all}
    return max([b.felt(byid[i]) for i in s["hurt"] if i in byid] or [1])


def goal_of(b):
    if b.depth >= 5:
        return [(ix, iy) for (iid, k, ix, iy, _) in b.a["item"] if str(k) == "ember"][:1]
    return [tuple(b.a["stairs"][0])] if b.a["stairs"] else []


def goal_dist(b):
    lv = b.lv
    if "goal_d" not in lv:
        g = goal_of(b)
        lv["goal_d"] = bfs(b.floor, g[0], 300) if g else {}
    return lv["goal_d"]


def danger_set(b):
    return set(b.a["danger_sq"]) | set(b.a["threat_sq"])


def explore(b, mem):
    a, lv, cls = b.a, b.lv, b.cls
    pos, hp, mx = b.pos, b.hp, b.mx
    avoid = danger_set(b)
    sup = a["supplies1"][0][0] if a["supplies1"] else 0
    can_rest = not a["rest_bar"]
    missing = mx - hp
    lightning = b.charges.get("lightning", None)
    # rest when hurt (or, a wizard, out of lightning)
    want_rest = hp <= 0.65 * mx or (lightning == 0 and sup >= 4) or (
        b.a["stairs"] and pos == b.a["stairs"][0] and hp < 0.9 * mx)
    if want_rest and sup >= 2:
        k = rest_kind(b, sup, missing, lightning)
        if k and can_rest:
            return ("rest", k, 0)
        if k and rest_spot_ok(b) is False:
            st = path_step(b.floor, pos, rest_spots(b), avoid, b.blocked, cap=20)
            if st:
                mem["why_now"] = "restspot"
                return ("move",) + st[0]
    if hp <= 0.35 * mx and b.potions > 0 and (sup < 2 or not can_rest):
        return ("quaff", 0, 0)
    # cinders that will last till reached
    goals = [c for c, (s, l) in b.cinders.items() if cheb(c, pos) <= l + b.pull]
    if goals:
        st = path_step(b.floor, pos, goals, avoid, b.blocked)
        if st and st[1] <= max(b.cinders[g][1] for g in goals) + b.pull + 1:
            mem["why_now"] = "cinder"
            return ("move",) + st[0]
    # a portal in this room: seal it
    here = lv["room_of"].get(pos)
    ps = [p for p in b.portals if here and lv["room_of"].get(p) == here]
    if ps:
        p = ps[0]
        if cheb(p, pos) == 1:
            return ("move", p[0] - pos[0], p[1] - pos[1])
        adj = [(p[0] + dx, p[1] + dy) for dx, dy in DIRS8]
        st = path_step(b.floor, pos, [q for q in adj if q in b.floor and q not in b.blocked], avoid, b.blocked)
        if st:
            mem["why_now"] = "portal"
            return ("move",) + st[0]
    # Corwin's spear, thrown: fetched first
    if b.spear_at is not None and b.spear_at not in b.blocked:
        st = path_step(b.floor, pos, [b.spear_at], avoid, b.blocked)
        if st:
            mem["why_now"] = "spear"
            return ("move",) + st[0]
    # things lying about, seen
    items = [q for q, k in lv["items"].items() if q not in b.blocked]
    if items:
        st = path_step(b.floor, pos, items, avoid, b.blocked)
        if st and st[1] <= 10:
            mem["why_now"] = "item"
            return ("move",) + st[0]
    # the goal: more rooms while the turns allow, then the stairs (the ember)
    goal = goal_of(b)
    budget = (TURNS - lv["t0"]) / max(1, 6 - b.depth) * EXPLORE
    if b.T - lv["t0"] < budget and hp > 0.5 * mx:
        rooms = [c for r, c in lv["rooms"].items() if r not in lv["visited"]]
        if rooms:
            st = path_step(b.floor, pos, rooms, avoid, b.blocked)
            if st and st[1] <= 20:
                mem["why_now"] = "room"
                return ("move",) + st[0]
    if goal:
        g = goal[0]
        if pos == g and b.depth < 5:
            return ("descend", 0, 0)
        st = path_step(b.floor, pos, [g], avoid, b.blocked)
        if st:
            mem["why_now"] = "goal"
            return ("move",) + st[0]
    return ("wait", 0, 0)


def rest_kind(b, sup, missing, lightning):
    mx = b.mx
    spells_low = lightning is not None and lightning < max(1, b.a["spell_left"][0][2] // 2 if b.a["spell_left"] else 1)
    if sup >= 7 and (missing > (mx + 1) // 2 or (spells_low and lightning == 0)):
        return 3
    if sup >= 4 and (missing > mx // 4 or spells_low):
        return 2
    if sup >= 2 and missing > 0:
        return 1
    return None


def rest_spot_ok(b):
    return not b.a["rest_bar"]


def rest_spots(b):
    """Squares near where nothing is within six squares or in the same room, and no portal open in it."""
    out = []
    room_of = b.lv["room_of"]
    pr = {room_of.get(p) for p in b.portals}
    hd = bfs(b.floor, b.pos, 20)
    for s in hd:
        if s in b.blocked:
            continue
        r = room_of.get(s)
        if r is not None and r in pr:
            continue
        ok = True
        for m in b.all:
            if m.hp <= 0:
                continue
            if cheb((m.x, m.y), s) <= 6 or (r is not None and room_of.get((m.x, m.y)) == r):
                ok = False
                break
            if cheb((m.x, m.y), s) <= 2:
                ok = False
                break
        if ok:
            out.append(s)
    return out
