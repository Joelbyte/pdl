"""An expert tactical player: every turn it works out, for each action it could take, what the
rules will do (its own blows, bashes, bolts, leaps and whirls; which monsters strike the square
it ends on, cover, shields, beetle bursts) and how the monsters will step afterwards, and how
much they could still do to it the turn after; it takes the best trade. Out of a fight it
gathers cinders and items, hunts for experience while it has the time and the health, seals
portals, rests when hurt, and walks to the stairs (the fifth level: straight to the ember).

Uses each hero's own moves under the new rules (block, bash; zap; leap, whirl) and plays the
old rules (mem["rules"] == "old") with moves, lightning and heal only.

Ablations: mem["off"] (a set of move names to leave unused) - see tactical_nomoves.py and
tactical_off.py. With TACTICAL_USAGE=<file> it writes, at exit, counts of its actions and of the
log's events (blows shielded, bashes, leaps, damage taken by kind ...) per rules and hero.
"""

import atexit
import heapq
import json
import os
from collections import Counter, defaultdict, deque

# what the games did, by rules and hero (events of the log, and the actions taken): written at exit
# to $TACTICAL_USAGE, if set
USAGE = defaultdict(Counter)


def _dump():
    path = os.environ.get("TACTICAL_USAGE")
    if path and USAGE:
        with open(path, "w") as f:
            json.dump({k: dict(v) for k, v in USAGE.items()}, f, indent=1, sort_keys=True)


atexit.register(_dump)


def _count(a, cls, mem):
    u = USAGE[mem["rules"] + "/" + cls + ("/off=" + ",".join(sorted(mem["off"])) if mem.get("off") else "")]
    for _, ev in a["event"]:
        name = getattr(ev, "functor", ev)
        if not isinstance(name, str):
            continue
        u["ev_" + name] += 1
        args = getattr(ev, "args", ())
        if name in ("struck", "blow", "bashed", "zapped", "bolt", "slammed", "crashed", "blast", "shot") and args:
            try:
                u["sum_" + name] += int(args[-1])
            except (TypeError, ValueError):
                pass
        if name in ("struck", "shielded", "slain") and args:
            u[name + "_" + str(args[0])] += 1

RING = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
RIDX = {d: i for i, d in enumerate(RING)}
ORTH = [(0, -1), (0, 1), (1, 0), (-1, 0)]
DIAG = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
DIRS = {"orth": set(ORTH), "diag": set(DIAG), "all": set(RING)}
JUMPS = {(1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)}

#              hp  dmg  xp      (new rules)
STATS_NEW = {"rat": (6, 3, 10), "kobold": (10, 4, 25), "spider": (14, 5, 50), "skeleton": (15, 5, 60),
             "ghoul": (22, 6, 120), "ogre": (40, 10, 220), "wraith": (26, 7, 350), "warden": (80, 9, 2000),
             "beetle": (5, 2, 15)}
STATS_OLD = {"rat": (5, 2, 10), "kobold": (8, 3, 25), "spider": (12, 4, 50), "skeleton": (13, 4, 60),
             "ghoul": (18, 5, 120), "ogre": (30, 9, 220), "wraith": (22, 6, 350), "warden": (60, 7, 2000),
             "beetle": (4, 2, 15)}
REACH = {"rat": (1, 1, "orth"), "kobold": (2, 2, "all"), "skeleton": (2, 4, "diag"), "ghoul": (1, 1, "all"),
         "wraith": (1, 3, "orth"), "warden": (1, 2, "all"), "beetle": (1, 1, "orth")}
REACH_OLD_OGRE = (1, 1, "all")

GIFTS = {"knight": ["might", "bulwark", "tough", "slam", "pull"],
         "wizard": ["storm", "tough", "well", "might", "pull"],
         "barbarian": ["whirl", "might", "tough", "thirst", "pull"]}


_VARIANT = {}


def rules_text():
    """The rules being played, for the features of later rounds: $TACTICAL_RULES_FILE, else
    vaults_sim.py's --rules-file, else --rules old (sim_rules/vaults_old.lp), else the current
    snapshot, sim_rules/vaults_new5.lp."""
    if "text" not in _VARIANT:
        import sys
        path = os.environ.get("TACTICAL_RULES_FILE")
        argv = sys.argv
        if not path and "--rules-file" in argv:
            path = argv[argv.index("--rules-file") + 1]
        if not path:
            here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            rules = argv[argv.index("--rules") + 1] if "--rules" in argv else "new"
            path = os.path.join(here, "sim_rules/vaults_new5.lp" if rules == "new" else "sim_rules/vaults_old.lp")
        try:
            _VARIANT["text"] = open(path).read()
        except OSError:
            _VARIANT["text"] = ""
    return _VARIANT["text"]


def sgn(v):
    return (v > 0) - (v < 0)


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


class Mon:
    __slots__ = ("id", "k", "x", "y", "hp", "awake", "big", "heavy", "dmg", "mhp", "xp")

    def __init__(self, t, w):
        self.id, self.k, self.x, self.y, self.hp, self.awake = t
        self.big = w.new and self.k == "ogre"
        self.heavy = w.new and self.k in ("ogre", "warden")
        self.mhp, self.dmg, xp = w.stats[self.k]
        self.xp = 0 if self.id >= 1000 else xp

    def squares(self, x=None, y=None):
        x = self.x if x is None else x
        y = self.y if y is None else y
        if self.big:
            return [(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)]
        return [(x, y)]


class World:
    def __init__(self, a, cls, mem):
        self.a, self.cls, self.mem = a, cls, mem
        self.new = mem["rules"] == "new"
        # the third round (vaults_new3): a foe flung onto open floor keeps its turn (strikes from where
        # it lands), the zap knocks a small foe back, a shielded foe steps round, a spear or bow caught
        # close backs off, and the ember waits for the warden's fall
        if "v3" not in mem:
            mem["v3"] = self.new and "own_kills" in rules_text()
        self.v3 = mem["v3"]
        # the fifth round (vaults_new5): a blow on the raised shield still does 1 (and its striker
        # stands), the shield's throw staggers again (the zap's does not), a spear or bow backs off
        # only every other turn, the warden 64 hit points and 8 a blow
        if "v5" not in mem:
            mem["v5"] = self.v3 and "chip(Id)" in rules_text()
        self.v5 = mem["v5"]
        self.off = mem.get("off", set())
        self.stats = STATS_NEW if self.new else STATS_OLD
        if self.v5:
            self.stats = dict(self.stats, warden=(64, 8, 2000))
        (self.x, self.y, self.hp, self.mx, self.lvl, self.xp, _), = a["hero1"]
        self.pos = (self.x, self.y)
        self.depth = a["depth1"][0][0] if a["depth1"] else 1
        key = ("floor", self.depth)
        if mem.get("floor_key") != key:
            mem["floor_key"] = key
            mem["floor"] = set(a["floor"])
            mem["rooms"] = list(a["room"])
            mem["room_tiles"] = set(a["room_tile"])
        self.floor = mem["floor"]
        self.rooms = mem["rooms"]
        self.sheet = dict(a["sheet"])
        self.guard = self.sheet.get("guard", 0)
        self.rage = cls == "barbarian" and self.hp * 2 <= self.mx and self.hp > 0
        self.blow = self.sheet["blow"] + (2 if self.rage else 0)
        self.T = a["turn1"][0][0] if a["turn1"] else 0
        self.mons = {t[0]: Mon(t, self) for t in a["mon1"] if t[4] > 0}
        self.body = {}
        for m in self.mons.values():
            for q in m.squares():
                self.body[q] = m.id
        self.portals = {(x, y): h for x, y, h, o in a["portal1"] if h > 0}
        self.npc = {(x, y) for _, x, y in a["npc"]}
        self.spells = {sp: n for sp, n, _ in a["spell_left"]}
        self.perks = mem.setdefault("perks", defaultdict(int))
        self.slam = 2 + 2 * self.perks["slam"]
        self.whirl_perk_old = (not self.new) and cls == "barbarian" and self.perks["whirl"] > 0
        self.leap_ready = self.new and cls == "barbarian" and self.sheet.get("leap", 0) == 0 and "leap" not in self.off
        self.whirl_ready = (self.new and cls == "barbarian" and self.sheet.get("fury", 0) >= self.sheet.get("fury_need", 3)
                            and "whirl" not in self.off)
        self.next_mouth = {(x, y): (a_, b) for x, y, a_, b in a["next_mouth"]}
        self.potions = a["pack1"][0][0] if a["pack1"] else 0

    # ------------------------------------------------------------------ geometry
    def room_of(self, p):
        x, y = p
        for (i, j, x0, y0, w, h) in self.rooms:
            if x0 <= x < x0 + w and y0 <= y < y0 + h:
                return (i, j)
        return None

    def sees(self, p, q):
        """vis: q in p's room, or within two squares."""
        if cheb(p, q) <= 2:
            return True
        r = self.room_of(p)
        return r is not None and r == self.room_of(q)

    def strikes(self, m, mx, my, t, blockers=None):
        """Does monster m, standing at (mx, my), strike square t? (blockers: squares of others: cover)"""
        if t not in self.floor:
            return False
        dx, dy = t[0] - mx, t[1] - my
        if m.k == "spider":
            return (dx, dy) in JUMPS
        if m.big:
            return -1 <= dx <= 2 and -1 <= dy <= 2 and not (0 <= dx <= 1 and 0 <= dy <= 1)
        mn, mxr, ds = REACH_OLD_OGRE if m.k == "ogre" else REACH[m.k]
        n = max(abs(dx), abs(dy))
        if n < mn or n > mxr or (dx and dy and abs(dx) != abs(dy)):
            return False
        ux, uy = sgn(dx), sgn(dy)
        if (ux, uy) not in DIRS[ds]:
            return False
        for i in range(1, n):
            q = (mx + ux * i, my + uy * i)
            if q not in self.floor:
                return False
            if blockers and q in blockers:
                return False
        return True

    def resting(self, m, T):
        return m.k == "ogre" and (T + m.id) % 2 == 1

    # ------------------------------------------------------------------ one action, as the rules play it
    def sim(self, act):
        kind, dx, dy = act
        pos = self.pos
        hurt = defaultdict(int)
        stag, thrown = set(), {}
        pdmg = defaultdict(int)
        heal, block, newpos, ok = 0, None, pos, True
        cost = 0.0   # (resources spent)

        def throw(mid, ddx, ddy, shield=False):
            m = self.mons[mid]
            p = (m.x + ddx, m.y + ddy)
            if p not in self.floor or p in self.portals:
                hurt[mid] += self.slam
                stag.add(mid)
            elif p in self.body and self.body[p] != mid:
                o = self.body[p]
                hurt[mid] += self.slam
                hurt[o] += self.slam
                stag.add(mid)
                stag.add(o)
            elif p in self.npc:
                pass
            else:
                thrown[mid] = p
                if not self.v3 or (self.v5 and shield):
                    stag.add(mid)

        def blows(sqs):
            for i in {self.body[q] for q in sqs if q in self.body}:
                hurt[i] += self.blow
            for q in sqs:
                if q in self.portals:
                    pdmg[q] += self.blow

        if kind == "move":
            t = (pos[0] + dx, pos[1] + dy)
            if t in self.body or t in self.portals:
                sqs = [t]
                if self.cls == "barbarian":
                    if self.whirl_perk_old:
                        sqs = [(pos[0] + a, pos[1] + b) for a, b in RING]
                    else:
                        i = RIDX[(dx, dy)]
                        for j in ((i + 1) % 8, (i + 7) % 8):
                            sqs.append((pos[0] + RING[j][0], pos[1] + RING[j][1]))
                blows(sqs)
                if not self.new and self.cls == "knight" and t in self.body:
                    mid = self.body[t]
                    if self.mons[mid].hp > self.blow:
                        throw(mid, dx, dy, shield=True)
            elif t in self.npc:
                ok = False
            elif t in self.floor:
                newpos = t
            else:
                ok = False
        elif kind == "bash":
            t = (pos[0] + dx, pos[1] + dy)
            if t in self.body:
                mid = self.body[t]
                hurt[mid] += 2
                m = self.mons[mid]
                if not m.heavy and m.hp > 2:
                    throw(mid, dx, dy, shield=True)
            elif t in self.portals:
                pdmg[t] += 2
            else:
                ok = False
        elif kind == "block":
            block = RIDX[(dx, dy)]
        elif kind == "zap":
            zp = self.sheet.get("zap", 2)
            for s in (1, 2):
                q = (pos[0] + dx * s, pos[1] + dy * s)
                if q not in self.floor:
                    break
                if q in self.body:
                    mid = self.body[q]
                    hurt[mid] += zp
                    m = self.mons[mid]
                    if self.v3 and not m.heavy and m.hp > zp:
                        throw(mid, dx, dy)
                    break
                if q in self.portals:
                    pdmg[q] += zp
                    break
            if not hurt and not pdmg:
                ok = False
        elif kind == "lightning":
            if self.spells.get("lightning", 0) <= 0:
                return None
            best = None
            rays = {}
            for i, (ddx, ddy) in enumerate(RING):
                sq = []
                for s in range(1, 5):
                    q = (pos[0] + ddx * s, pos[1] + ddy * s)
                    if q not in self.floor:
                        break
                    sq.append(q)
                    if q in self.body or q in self.portals:
                        k = s * 10 + i
                        if best is None or k < best:
                            best = k
                rays[i] = sq
            if best is None:
                return None
            bp = self.sheet.get("bolt", 5)
            sqs = rays[best % 10]
            for i in {self.body[q] for q in sqs if q in self.body}:
                hurt[i] += bp
            for q in sqs:
                if q in self.portals:
                    pdmg[q] += bp // 2
            cost += 3.0
        elif kind == "heal":
            if self.spells.get("heal", 0) <= 0:
                return None
            heal = 3 + 2 * self.lvl
            cost += 2.5
        elif kind == "quaff":
            if self.potions <= 0:
                return None
            heal = 8
            cost += 7.0
        elif kind == "leap":
            mid = (pos[0] + dx, pos[1] + dy)
            t = (pos[0] + 2 * dx, pos[1] + 2 * dy)
            if not self.leap_ready or mid not in self.floor or t not in self.floor or t in self.body \
                    or t in self.portals or t in self.npc:
                return None
            newpos = t
            cost += 0.6
        elif kind == "whirl":
            if not self.whirl_ready:
                return None
            blows([(pos[0] + a, pos[1] + b) for a, b in RING])
            if not hurt and not pdmg:
                return None
        # what falls, what bursts
        fallen = {i for i, d in hurt.items() if d >= self.mons[i].hp}
        end = {}
        for m in self.mons.values():
            end[m.id] = (thrown[m.id] if m.id in thrown else (m.x, m.y))
        burst = {i for i in fallen if self.mons[i].k == "beetle"}
        grew = True
        while grew:
            grew = False
            for m in self.mons.values():
                if m.k == "beetle" and m.id not in burst and any(cheb(end[m.id], end[b]) <= 1 for b in burst):
                    burst.add(m.id)
                    grew = True
        allhurt = dict(hurt)
        blast = 0
        for b in burst:
            for m in self.mons.values():
                if m.id != b and any(cheb(q, end[b]) <= 1 for q in m.squares(*end[m.id])):
                    allhurt[m.id] = allhurt.get(m.id, 0) + 3
            if cheb(newpos, end[b]) <= 1:
                blast += 3
        dead = {i for i, d in allhurt.items() if d >= self.mons[i].hp} | burst
        # the monsters' blows
        blockers = {}
        for m in self.mons.values():
            if m.id in fallen:
                continue
            for q in m.squares(*end[m.id]):
                blockers[q] = m.id
        taken, strikers, shielded = blast, [], []
        for m in self.mons.values():
            if m.awake != 1 or m.id in fallen or m.id in stag or self.resting(m, self.T):
                continue
            if self.v3 and m.id in thrown:   # (flung: it strikes from where it lands, no cover)
                if not self.strikes(m, thrown[m.id][0], thrown[m.id][1], newpos):
                    continue
            else:
                bl = {q for q, v in blockers.items() if v != m.id}
                if not self.strikes(m, m.x, m.y, newpos, bl):
                    continue
            if block is not None:
                if m.big:
                    dirs = [(q[0] - newpos[0], q[1] - newpos[1]) for q in m.squares() if cheb(q, newpos) == 1]
                else:
                    dirs = [(sgn(m.x - newpos[0]), sgn(m.y - newpos[1]))]
                if any(((RIDX[d] - block) % 8) in (0, 1, 7) for d in dirs if d in RIDX):
                    shielded.append(m.id)
                    if self.v5:   # (the shield's chip: 1 gets through, no guard)
                        taken += 1
                    continue
            d = max(1, m.dmg - self.guard)
            taken += d
            strikers.append(m.id)
        sealed = {q for q, d in pdmg.items() if d >= self.portals[q]}
        return {"act": act, "pos": newpos, "ok": ok, "hurt": allhurt, "dead": dead, "fallen": fallen, "stag": stag,
                "thrown": thrown, "end": end, "taken": taken, "strikers": strikers, "shielded": shielded, "heal": heal, "pdmg": pdmg,
                "sealed": sealed, "cost": cost}

    # ------------------------------------------------------------------ the turn after
    def hd_field(self, src, radius=9):
        d = {src: 0}
        q = deque([src])
        while q:
            c = q.popleft()
            n = d[c]
            if n >= radius:
                continue
            for a, b in RING:
                p = (c[0] + a, c[1] + b)
                if p in self.floor and p not in d:
                    d[p] = n + 1
                    q.append(p)
        return d

    def predict(self, o):
        """Where the monsters stand after this turn (their step), and who is awake to act next turn."""
        P = o["pos"]
        hd = self.hd_field(P)
        far = 99
        dead, end, stag = o["dead"], o["end"], o["stag"]
        alive = [m for m in self.mons.values() if m.id not in dead]
        newpos = {m.id: end[m.id] for m in alive}
        movers = [m for m in alive if m.awake == 1 and m.id not in stag and not self.resting(m, self.T)
                  and m.id not in o["strikers"] and m.id not in o["thrown"] and cheb((m.x, m.y), P) <= 8
                  and (m.id not in o["shielded"] or (self.v3 and not self.v5))]   # (a shielded blow: it stands,
        #  save in the third round, when it stepped round the shield)
        occ = set()
        for m in alive:
            occ.update(m.squares(*end[m.id]))
        occ |= self.npc | set(self.portals) | {P}
        claims = {}
        for m in sorted(movers, key=lambda m: m.id):
            if m.big:
                continue
            h0 = hd.get((m.x, m.y), far)
            best = None
            for a, b in RING:
                q = (m.x + a, m.y + b)
                if q not in self.floor or q in occ:
                    continue
                h = hd.get(q, far)
                if self.strikes(m, q[0], q[1], P):
                    if h <= h0 or (self.v3 and (m.k == "spider" or REACH.get(m.k, (1,))[0] >= 2)
                                   and (not self.v5 or (self.T + m.id) % 2 == 0)):
                        k = h * 100000 + q[0] * 100 + q[1]
                    else:
                        continue
                elif h < h0:
                    k = 10000000 + h * 100000 + q[0] * 100 + q[1]
                else:
                    continue
                if best is None or k < best[0]:
                    best = (k, q)
            if best and best[1] not in claims:
                claims[best[1]] = m.id
        for q, i in claims.items():
            newpos[i] = q
        for m in movers:
            if m.big:   # (an ogre: a step straight toward the hero, if it fits)
                h0 = hd.get((m.x, m.y), far)
                best = None
                for a, b in RING:
                    sq = m.squares(m.x + a, m.y + b)
                    if any(s not in self.floor or (s in occ and s not in m.squares()) for s in sq):
                        continue
                    h = hd.get((m.x + a, m.y + b), far)
                    st = self.strikes(m, m.x + a, m.y + b, P)
                    k = (0 if st else 10000000) + h * 100000
                    if (st and h <= h0) or h < h0:
                        if best is None or k < best[0]:
                            best = (k, (m.x + a, m.y + b))
                if best:
                    newpos[m.id] = best[1]
        awake = set()
        for m in alive:
            if m.awake == 1 or m.id in o["hurt"] or any(self.sees(P, q) for q in m.squares()):
                awake.add(m.id)
        return alive, newpos, awake

    def next_threat(self, o):
        """The least the monsters can do to the hero next turn, whatever it does then (a lower bound
        of sorts: it may step to any free square beside it, or stay - and fell, bash or block one)."""
        P = o["pos"]
        alive, newpos, awake = self.predict(o)
        T1 = self.T + 1
        hpleft = {m.id: m.hp - o["hurt"].get(m.id, 0) for m in alive}
        actors = [m for m in alive if m.id in awake and not self.resting(m, T1) and cheb(newpos[m.id], P) <= 6]
        occ = {}
        for m in alive:
            for q in m.squares(*newpos[m.id]):
                occ[q] = m.id

        def dmg_at(q, skip=None):
            tot = 0
            per = []
            for m in actors:
                if m.id == skip:
                    continue
                bl = {s for s, v in occ.items() if v != m.id}
                if self.strikes(m, newpos[m.id][0], newpos[m.id][1], q, bl):
                    d = max(1, m.dmg - self.guard)
                    tot += d
                    per.append((m, d))
            return tot, per

        stay, per = dmg_at(P)
        best = stay
        if per:
            # fell one (or bash it away), or raise the shield
            for m, d in per:
                adj = any(cheb(q, P) == 1 for q in m.squares(*newpos[m.id]))
                if adj and (hpleft[m.id] <= self.blow or (self.new and self.cls == "knight" and "bash" not in self.off
                                                          and not m.heavy and self.pinned(m, newpos[m.id], P, occ))):
                    best = min(best, stay - d)
            if self.new and self.cls == "knight" and "block" not in self.off:
                for i in range(8):
                    saved = 0
                    for m, d in per:
                        mp = newpos[m.id]
                        ds = (sgn(mp[0] - P[0]), sgn(mp[1] - P[1]))
                        if ds in RIDX and ((RIDX[ds] - i) % 8) in (0, 1, 7):
                            saved += d - (1 if self.v5 else 0)
                    best = min(best, stay - saved)
        nfree = 0
        for a, b in RING:
            q = (P[0] + a, P[1] + b)
            if q in self.floor and q not in occ and q not in self.npc and q not in self.portals:
                nfree += 1
                if best > 0:
                    best = min(best, dmg_at(q)[0])
        # (and how many could close on it at all: a crowd is worse than its first blow)
        crowd = sum(1 for m in actors if cheb(newpos[m.id], P) <= 2)
        # what it could strike next turn
        opp = 0.0
        reach = 1
        power = self.blow
        if self.cls == "wizard" and self.new and "zap" not in self.off:
            reach, power = 2, max(power, self.sheet.get("zap", 2))
        for m in alive:
            mp = newpos[m.id]
            for q in m.squares(*mp):
                dx, dy = q[0] - P[0], q[1] - P[1]
                n = max(abs(dx), abs(dy))
                if n == 1 or (n <= reach and (dx == 0 or dy == 0 or abs(dx) == abs(dy))):
                    opp = max(opp, min(power, hpleft[m.id]) / m.mhp * self.worth(m))
                    break
        return best, crowd, opp

    def pinned(self, m, mp, P, occ):
        """Would a bash from P leave m (at mp) without its turn? (Before the third round, always; then
        only slammed into a wall or crashed into another.)"""
        if not self.v3 or self.v5:   # (the shield's throw staggers, but in the third round)
            return True
        d = (sgn(mp[0] - P[0]), sgn(mp[1] - P[1]))
        q = (mp[0] + d[0], mp[1] + d[1])
        return q not in self.floor or q in self.portals or (q in occ and occ[q] != m.id)

    def worth(self, m):
        eff = max(1, m.dmg - self.guard)
        blows_needed = max(1.0, m.mhp / max(1, self.blow))
        return eff * blows_needed + m.xp / 25.0 + 0.5


# ---------------------------------------------------------------------- paths
def wfield(floor, goals, blocked, cost):
    """Distances to the nearest goal, each square costing 1 and what cost gives it more (Dijkstra)."""
    d = {}
    h = [(0, g) for g in goals]
    heapq.heapify(h)
    for g in goals:
        d[g] = 0
    while h:
        n, c = heapq.heappop(h)
        if n > d.get(c, 1e9):
            continue
        for a, b in RING:
            p = (c[0] + a, c[1] + b)
            if p in floor and p not in blocked:
                m = n + 1 + cost.get(p, 0)
                if m < d.get(p, 1e9):
                    d[p] = m
                    heapq.heappush(h, (m, p))
    return d


def path_costs(w, goal, goal_kind, asleep_only=False):
    """Out of a fight: keep clear of sleeping crowds (and open portals) one does not mean to meet."""
    cost = defaultdict(int)
    gset = set(goal or ())
    room_mons = defaultdict(int)
    for m in w.mons.values():
        if any(q in gset for q in m.squares()) or (asleep_only and m.awake == 1):
            continue
        r = w.room_of((m.x, m.y))
        room_mons[r] += max(1, m.dmg - w.guard)
        for q in m.squares():
            for a in range(-2, 3):
                for b in range(-2, 3):
                    cost[(q[0] + a, q[1] + b)] += 3
    for p in w.portals:
        if p not in gset:
            room_mons[w.room_of(p)] += 6
    rt = w.mem["room_tiles"]
    if room_mons:
        for p in rt:
            r = w.room_of(p)
            if r in room_mons and r is not None:
                cost[p] += min(6, 1 + room_mons[r] // 4)
    return cost


def field(floor, goals, blocked=(), extra=None, limit=200):
    """Distances to the nearest goal square, over the floor (8 ways); goals may be blocked squares."""
    d = {}
    q = deque()
    for g in goals:
        d[g] = 0
        q.append(g)
    while q:
        c = q.popleft()
        n = d[c]
        if n >= limit:
            continue
        for a, b in RING:
            p = (c[0] + a, c[1] + b)
            if p in floor and p not in d and p not in blocked:
                d[p] = n + 1
                q.append(p)
    return d


def act(a, cls, mem):
    _count(a, cls, mem)
    if a["pend1"] and a["pend1"][0][0] > 0:
        return pick_gift(a, cls, mem)
    w = World(a, cls, mem)
    st = mem.setdefault("stats", defaultdict(int))
    if mem.get("depth") != w.depth:
        mem["depth"] = w.depth
        mem["visited"] = set()
        mem["level_t0"] = w.T
        mem["hunt_given_up"] = set()
    mem["visited"].add(w.pos)
    hist = mem.setdefault("hist", [])
    hist.append(w.pos)
    del hist[:-30]

    # ---- what is a threat now: awake monsters near (by path)
    near = field(w.floor, [w.pos], blocked=w.npc, limit=12)
    threats = []
    for m in w.mons.values():
        dist = min((near.get(q, 99) for q in m.squares()), default=99)
        if m.awake == 1 and dist <= 10:
            threats.append((dist, m))
    threats.sort(key=lambda t: (t[0], t[1].id))
    in_fight = bool(threats)
    if in_fight:
        st["fight_turns"] += 1

    # ---- out of a fight: rest when hurt (and the spells low), and the room allows
    sup = a["supplies1"][0][0] if a["supplies1"] else 0
    spent = cls == "wizard" and (w.spells.get("lightning", 9) == 0 or w.spells.get("heal", 9) == 0)
    want_rest = not in_fight and sup >= 2 and (w.hp < (0.7 if sup >= 7 else 0.6) * w.mx or (spent and sup >= 4 and w.hp < 0.9 * w.mx)
                                               or (w.hp < 0.8 * w.mx and at_stairs(a, w) and sup >= 4))
    if want_rest and not a["rest_bar"]:
        st["rests"] += 1
        miss = w.mx - w.hp
        if (miss > w.mx // 2 or spent) and sup >= 7:
            return ("rest", 3, 0)
        if miss > w.mx // 4 and sup >= 4:
            return ("rest", 2, 0)
        return ("rest", 1, 0)

    # ---- the goal
    goal, goal_kind = None, None
    exits = [a["stairs"][0]] if a["stairs"] else [(x, y) for _, k, x, y, _ in a["item"] if k == "ember"]
    if w.depth == 5 and warden_up(w, None):   # (the ember is no way out while its warden stands)
        exits = []
    low = w.hp < 0.25 * w.mx or (w.hp < 0.4 * w.mx and w.potions == 0 and not w.spells.get("heal"))
    if in_fight and exits and ((mem.get("stuck", 0) > 25 and near.get(exits[0], 99) <= 10) or low
                               or (w.depth == 5 and (w.hp > 0.5 * w.mx or mem.get("stuck", 0) > 10))):
        goal, goal_kind = exits, "disengage"
    elif in_fight:
        tgt = threats[0][1]
        goal, goal_kind = tgt.squares(), "fight"
    else:
        goal, goal_kind = choose_goal(a, w, mem, want_rest)
    if goal_kind in ("stairs", "disengage") and w.pos in goal and a["stairs"]:
        mem["visited"] = set()
        return ("descend", 0, 0)
    gkey = (w.depth, goal_kind, tuple(sorted(goal)) if goal else None)
    if goal_kind not in ("fight", "disengage") and goal and (mem.get("gkey") != gkey or w.T % 8 == 0):
        mem["gkey"] = gkey
        blk = set(w.npc) | (set(w.portals) - set(goal))
        mem["gfield"] = wfield(w.floor, goal, blk, path_costs(w, goal, goal_kind))
    elif goal_kind == "disengage":
        mem["gkey"] = gkey
        mem["gfield"] = wfield(w.floor, goal, set(w.npc) | set(w.portals) - set(goal),
                               path_costs(w, goal, goal_kind, asleep_only=True))
    elif mem.get("gkey") != gkey or goal_kind == "fight":
        mem["gkey"] = gkey
        blk = set(w.npc) | (set(w.portals) - set(goal or ()))
        mem["gfield"] = field(w.floor, goal or [], blocked=blk) if goal else {}
    gf = mem["gfield"]

    # ---- every action, played out
    acts = [("wait", 0, 0)] + [("move", dx, dy) for dx, dy in RING]
    if w.new and "zap" not in w.off and cls == "wizard":
        acts += [("zap", dx, dy) for dx, dy in RING]
    if w.new and cls == "knight":
        if "bash" not in w.off:
            acts += [("bash", dx, dy) for dx, dy in RING if (w.x + dx, w.y + dy) in w.body
                     or (w.x + dx, w.y + dy) in w.portals]
        if "block" not in w.off:
            acts += [("block", dx, dy) for dx, dy in RING]
    if w.new and cls == "barbarian":
        acts += [("leap", dx, dy) for dx, dy in RING] + [("whirl", 0, 0)]
    if cls == "wizard":
        acts += [("lightning", 0, 0), ("heal", 0, 0)]
    if in_fight or (w.hp < 0.35 * w.mx and sup < 2):
        acts.append(("quaff", 0, 0))
    elif cls == "wizard" and not in_fight and sup >= 4:
        acts.remove(("heal", 0, 0))

    stuck = mem.get("stuck", 0)
    best, bestv, bestinfo = None, None, None
    for ac in acts:
        if ac[0] == "block" and not any(m.awake == 1 for _, m in threats[:3]):
            continue
        o = w.sim(ac)
        if o is None or not o["ok"]:
            continue
        v, info = value(w, o, gf, goal_kind, mem, stuck, threats)
        if bestv is None or v > bestv:
            best, bestv, bestinfo = ac, v, info
    # (fights that go nowhere: grow bolder)
    if in_fight:
        dealt = bestinfo and bestinfo.get("dealt", 0) > 0
        mem["stuck"] = 0 if dealt else stuck + 1
    else:
        mem["stuck"] = 0
    if mem.get("trace"):
        mem["trace"](w, best, bestv, bestinfo, goal_kind)
    st["act_" + best[0]] += 1
    USAGE[mem["rules"] + "/" + cls + ("/off=" + ",".join(sorted(mem["off"])) if mem.get("off") else "")]["act_" + best[0]] += 1
    st["g%d_%s" % (w.depth, goal_kind)] += 1
    return best


def warden_up(w, o):
    """The warden, if it guards the ember (third round) and stands (after outcome o, if given)."""
    if not w.v3:
        return None
    for m in w.mons.values():
        if m.k == "warden" and (o is None or m.id not in o["dead"]):
            return m
    return None


def at_stairs(a, w):
    return bool(a["stairs"]) and a["stairs"][0] == w.pos


def value(w, o, gf, goal_kind, mem, stuck, threats):
    hp0 = w.hp
    taken = o["taken"]
    hp1 = min(w.mx, hp0 - taken + o["heal"])
    info = {}
    if hp1 <= 0:
        return -10000 + hp1, info
    frac = lambda h: max(0.0, 1.0 - h / w.mx)
    mult = 1.0 + 2.5 * frac(hp0 - taken / 2)
    v = -taken * mult
    # the ember
    if w.depth == 5 and any(k == "ember" and (x, y) == o["pos"] for _, k, x, y, _ in w.a["item"]) \
            and not warden_up(w, o):
        return 10000 + hp1, info
    # healing
    if o["heal"]:
        eff = min(o["heal"], w.mx - (hp0 - taken))
        v += eff * (1.0 + 2.5 * frac(hp0 - taken)) * 0.8 - o["cost"]
    else:
        v -= o["cost"]
    # blows dealt
    dealt = 0.0
    boldness = 1.0 + min(stuck, 12) * 0.08 * max(0.0, w.hp / w.mx - 0.3)
    for i, d in o["hurt"].items():
        m = w.mons[i]
        d = min(d, m.hp)
        eff = max(1, m.dmg - w.guard)
        g = d / m.mhp * w.worth(m)
        if i in o["dead"]:
            g += eff * 1.0 + m.xp / 50.0 + 1.0
            if m.k == "beetle":
                g += 1.0
        dealt += g
    v += dealt * boldness
    info["dealt"] = dealt
    if not dealt and threats:   # (a stand-off costs time: in the end, strike or go)
        v -= 0.3 * min(stuck, 60) * (1.5 if o["pos"] == w.pos else 1.0)
    # staggered foes: a turn of theirs lost (already in the blows not taken); a little more for the respite
    for i in o["stag"]:
        if i not in o["dead"]:
            v += 0.3 * max(1, w.mons[i].dmg - w.guard)
    # portals
    for q, d in o["pdmg"].items():
        hp = w.portals[q]
        v += min(d, hp) / max(1, hp) * 8.0 + (6.0 if q in o["sealed"] else 0.0)
    for pq, mouth in w.next_mouth.items():
        if o["pos"] == mouth and pq in w.portals:
            v += 4.0
    # the turn after
    nt, crowd, opp = w.next_threat(o)
    v += 0.4 * opp * boldness
    hp_after_next = hp1 - nt
    mult1 = 1.0 + 2.5 * frac(hp1 - nt / 2)
    v -= 0.6 * nt * mult1 + (0.4 * max(0, crowd - 1) if threats else 0)
    if hp_after_next <= 0:
        v -= 60
    elif hp_after_next <= 0.15 * w.mx:
        v -= 8
    info["nt"] = nt
    # the way
    if gf:
        d0 = gf.get(w.pos, 300)
        d1 = gf.get(o["pos"], 300)
        if goal_kind == "fight":
            want = 2 if w.cls == "wizard" and w.new else 1
            if w.cls == "wizard" and not w.new and w.spells.get("lightning", 0) > 0:
                want = 2
            v += (0.35 + 0.1 * min(stuck, 20)) * (abs(d0 - want) - abs(d1 - want))
        else:
            v += 1.0 * (d0 - d1)
    # waiting about and going back and forth
    if o["act"][0] == "wait" and not threats:
        v -= 0.5
    hist = mem["hist"]
    if o["pos"] != w.pos and o["pos"] in hist[-8:]:
        v -= 0.15 * hist[-8:].count(o["pos"])
    return v, info


# ---------------------------------------------------------------------- out of a fight: where to go
def choose_goal(a, w, mem, want_rest):
    floor = w.floor
    near = field(floor, [w.pos], blocked=w.npc | set(w.portals), limit=300)
    budget_t = max(60, (int(os.environ.get("TACTICAL_TURNS", "900")) - w.T) // max(1, 6 - w.depth))
    on_level = w.T - mem["level_t0"]
    late = on_level > budget_t
    if want_rest:
        # a square to rest on: no monster within six, none in sight, no open portal in the room
        bad_rooms = {w.room_of(p) for p in w.portals} | {w.room_of((m.x, m.y)) for m in w.mons.values()}
        best = None
        for p, d in near.items():
            if d > 25:
                continue
            if any(cheb(p, (m.x, m.y)) <= 7 for m in w.mons.values()):
                continue
            r = w.room_of(p)
            if r is not None and r in bad_rooms:
                continue
            if best is None or d < best[0]:
                best = (d, p)
        if best:
            return [best[1]], "rest"
    # cinders, before they burn out
    cs = [((x, y), life) for x, y, s, life in a["cinder1"]]
    cs = [(near[c], c) for c, life in cs if c in near and near[c] <= life + 1]
    if cs:
        return [min(cs)[1]], "cinder"
    # items worth having (not gold), not yet taken - as far out of the way as they are worth
    exit_sq = [a["stairs"][0]] if a["stairs"] else [(x, y) for _, k, x, y, _ in a["item"] if k == "ember"]
    if mem.get("exit_key") != (w.depth, tuple(exit_sq)):
        mem["exit_key"] = (w.depth, tuple(exit_sq))
        mem["exit_field"] = field(floor, exit_sq, blocked=w.npc | set(w.portals))
    ef = mem["exit_field"]
    here = ef.get(w.pos, 300)
    sup = a["supplies1"][0][0] if a["supplies1"] else 0
    items = []
    for _, k, x, y, n in a["item"]:
        if k in ("gold",) or (x, y) in mem["visited"] or (x, y) not in near:
            continue
        if k == "ember":
            wd = warden_up(w, None)
            if wd:   # (the ember waits for the warden's fall: fight it, healthy)
                if w.hp >= 0.6 * w.mx or not want_rest:
                    return wd.squares(), "hunt"
                continue
            return [(x, y)], "ember"
        detour = near[(x, y)] + ef.get((x, y), 300) - here
        if k == "blade" and a["pack1"][0][1] >= 3:
            continue
        if k == "blade":
            allow = 6 if late else 40
        elif k == "potion":
            allow = 4 if late else (25 if w.potions < 4 else 8)
        else:
            allow = (3 if late else 12) + (16 if sup < 6 else 0)
        if detour > allow:
            continue
        items.append((near[(x, y)], (x, y)))
    if items:
        return [min(items)[1]], "item"
    # experience: monsters to hunt, and portals to seal, while healthy and on time
    if w.hp >= 0.6 * w.mx and not late:
        prey = []
        for m in w.mons.values():
            if m.id in mem["hunt_given_up"]:
                continue
            ds = [near[q] for q in m.squares() if q in near]
            if not ds:
                # (unreachable directly: its neighbours)
                ds = [near[(q[0] + dx, q[1] + dy)] for q in m.squares() for dx, dy in RING
                      if (q[0] + dx, q[1] + dy) in near]
            if not ds:
                continue
            danger = m.dmg * m.mhp / max(1, w.blow)
            r = w.room_of((m.x, m.y))
            group = sum(max(1, o.dmg - w.guard) for o in w.mons.values() if r is not None and w.room_of((o.x, o.y)) == r)
            if group * 3 > w.hp:
                continue
            if m.k in ("ogre", "warden") and w.lvl < 4:
                continue
            prey.append((min(ds) + danger * 0.05, m))
        for p in w.portals:
            ds = [near[(p[0] + dx, p[1] + dy)] for dx, dy in RING if (p[0] + dx, p[1] + dy) in near]
            if ds and w.hp >= 0.75 * w.mx:
                prey.append((min(ds) + 4, None, p))
        if prey:
            best = min(prey, key=lambda t: t[0])
            if best[1] is None:
                return [best[2]], "portal"
            return best[1].squares(), "hunt"
    if a["stairs"]:
        return [a["stairs"][0]], "stairs"
    return None, None


def pick_gift(a, cls, mem):
    offers = {p: s for s, p in a["offer"]}
    perks = mem.setdefault("perks", defaultdict(int))
    for p in GIFTS[cls]:
        if p in offers:
            perks[p] += 1
            return ("pick", offers[p], 0)
    if offers:
        p, s = min(offers.items(), key=lambda t: t[1])
        perks[p] += 1
        return ("pick", s, 0)
    return ("pick", 1, 0)
