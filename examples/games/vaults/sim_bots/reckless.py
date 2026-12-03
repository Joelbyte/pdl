"""A reckless player: charges the nearest monster in sight and strikes whatever stands beside it,
pays no heed to the marked (danger) squares, never rests, drinks a potion (or, a wizard, casts
heal) only at a quarter of the hit points or less, takes the first gift offered, snatches
cinders lying within a few squares, and otherwise walks to the stairs and goes down.

With the new rules (mem["rules"] == "new") it uses the heroes' own moves naively, as attacks:
the wizard zaps whatever stands within two squares in a straight line (lightning first while
the spellbook has it), the barbarian whirls whenever charged and a foe is beside her and leaps
at a foe two or three squares off when her breath allows, the knight bashes the foe beside him
every third blow - and never raises his shield.

Loops: a foe chased for 30 turns without ever coming to blows is left alone for a while, and a
walk that has not moved for three turns takes a step aside."""

STEPS = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
BIG = {"ogre"}


def _body(k, x, y):
    return [(x + dx, y + dy) for dx in (0, 1) for dy in (0, 1)] if k in BIG else [(x, y)]


def _bfs(floor, a, goals, blocked):
    """First step from a toward the nearest square of goals (8-way, through floor not blocked)."""
    goals = set(goals)
    prev, q = {a: None}, [a]
    hit = None
    for c in q:
        if c in goals and c != a:
            hit = c
            break
        for dx, dy in STEPS:
            n = (c[0] + dx, c[1] + dy)
            if n not in prev and (n in goals or (n in floor and n not in blocked)):
                prev[n] = c
                q.append(n)
    if hit is None:
        return None
    while prev[hit] != a:
        hit = prev[hit]
    return (hit[0] - a[0], hit[1] - a[1])


def _cheb(p, q):
    return max(abs(p[0] - q[0]), abs(p[1] - q[1]))


def act(a, cls, mem):
    new = mem.get("rules") == "new"
    (x, y, hp, mx, *_), = a["hero1"]
    me = (x, y)
    t = mem["t"] = mem.get("t", 0) + 1
    floor = set(a["floor"])
    sheet = dict(a["sheet"])
    hist = mem.setdefault("pos", [])
    hist.append(me)
    del hist[:-50]

    # a gift: the first one offered
    if a["pend1"] and a["pend1"][0][0] > 0:
        return ("pick", 1, 0)

    # at a quarter or less: a heal (wizard) or a potion
    if hp * 4 <= mx:
        if cls == "wizard" and any(sp == "heal" and n > 0 for sp, n, _ in a["spell_left"]):
            return ("heal", 0, 0)
        if a["pack1"] and a["pack1"][0][0] > 0:
            return ("quaff", 0, 0)

    # the foes in sight (those given up on, for a while, aside)
    ignore = mem.setdefault("ignore", {})
    foes = []
    occupied = set()
    for (i, k, mxp, myp, h, _m) in a["shown_mon"]:
        if h <= 0:
            continue
        body = _body(k, mxp, myp)
        occupied.update(body)
        if ignore.get(i, 0) > t:
            continue
        foes.append((min(_cheb(me, b) for b in body), h, i, k, body))
    foes.sort()
    at = {b: f for f in foes for b in f[4]}
    adjacent = [f for f in foes if f[0] == 1]

    # the barbarian's whirlwind: whenever charged and something is beside her
    if new and cls == "barbarian" and adjacent and sheet.get("fury", 0) >= sheet.get("fury_need", 3):
        return ("whirl", 0, 0)

    if cls == "wizard":
        # lightning: a foe on a straight line, four squares at most, the way clear
        if any(sp == "lightning" and n > 0 for sp, n, _ in a["spell_left"]):
            for dx, dy in STEPS:
                for s in range(1, 5):
                    p = (x + dx * s, y + dy * s)
                    if p not in floor:
                        break
                    if p in at:
                        return ("lightning", 0, 0)
        # the staff bolt: the first thing within two squares in a line
        if new:
            best = None
            for dx, dy in STEPS:
                for s in (1, 2):
                    p = (x + dx * s, y + dy * s)
                    if p not in floor:
                        break
                    if p in occupied:
                        if p in at and (best is None or s < best[0]):
                            best = (s, dx, dy)
                        break
            if best:
                return ("zap", best[1], best[2])

    # whatever is beside: strike it (the weakest first)
    if adjacent:
        f = min(adjacent, key=lambda f: (f[1], f[2]))
        sq = next(b for b in f[4] if _cheb(me, b) == 1)
        d = (sq[0] - x, sq[1] - y)
        mem["chase"] = None
        if new and cls == "knight":
            mem["blows"] = mem.get("blows", 0) + 1
            if mem["blows"] % 3 == 0:
                return ("bash", *d)
        return ("move", *d)

    portals = {(p[0], p[1]) for p in a["portal1"]}
    npcs = {(n[1], n[2]) for n in a["npc"]}
    blocked = portals | npcs

    if foes:
        f = foes[0]
        # chasing one that never comes to blows: give it up for a while
        ch = mem.get("chase")
        if ch and ch[0] == f[2]:
            ch[1] += 1
        else:
            ch = mem["chase"] = [f[2], 1]
        if ch[1] > 30:
            ignore[f[2]] = t + 40
            mem["chase"] = None
        else:
            # the barbarian's leap: at a foe two or three off, landing beside it
            if new and cls == "barbarian" and sheet.get("leap", 1) == 0 and f[0] in (2, 3):
                for dx, dy in STEPS:
                    mid, land = (x + dx, y + dy), (x + 2 * dx, y + 2 * dy)
                    if mid in floor and land in floor and land not in occupied and land not in blocked \
                            and min(_cheb(land, b) for b in f[4]) == 1:
                        return ("leap", dx, dy)
            s = _bfs(floor, me, f[4], blocked | (occupied - set(f[4])))
            if s is None:
                s = _bfs(floor, me, f[4], blocked)
            if s:
                return ("move", *s)
            ignore[f[2]] = t + 40

    # cinders lying close: snatch them
    cinders = sorted((_cheb(me, c[:2]), c[:2]) for c in a["cinder1"] if _cheb(me, c[:2]) <= 3)
    goal = None
    if cinders:
        goal = [cinders[0][1]]
    elif a["stairs"]:
        if a["stairs"][0] == me:
            return ("descend", 0, 0)
        goal = [a["stairs"][0]]
    else:   # the last level: the ember
        goal = [(it[2], it[3]) for it in a["item"] if it[1] == "ember"]
    if goal:
        # stuck three turns on a walk: a step aside
        if len(hist) >= 4 and len(set(hist[-4:])) == 1 and mem.get("walking"):
            free = [d for d in STEPS if (x + d[0], y + d[1]) in floor
                    and (x + d[0], y + d[1]) not in occupied | blocked]
            if free:
                mem["walking"] = True
                return ("move", *free[t % len(free)])
        s = _bfs(floor, me, goal, blocked | occupied)
        if s is None:
            s = _bfs(floor, me, goal, blocked)
        if s:
            mem["walking"] = True
            return ("move", *s)
    mem["walking"] = False
    return ("wait", 0, 0)
