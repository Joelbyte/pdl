"""The tests' player (tests/test_games.py _play, careful): strikes what one blow fells, casts
lightning along a line, steps off marked squares, rests or drinks when hurt, gathers cinders,
walks to the stairs. Uses none of the heroes' own moves. An example for the bots beside it."""


def _step_to(floor, a, b, avoid=()):
    prev, q = {a: None}, [a]
    for c in q:
        if c == b:
            break
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (c[0] + dx, c[1] + dy)
                if (dx or dy) and n in floor and n not in prev and (n == b or n not in avoid):
                    prev[n] = c
                    q.append(n)
    if b not in prev:
        return None
    while prev[b] != a:
        b = prev[b]
    return (b[0] - a[0], b[1] - a[1])


def act(a, cls, mem, careful=True):
    (x, y, hp, mx, *_), = a["hero1"]
    floor, danger = set(a["floor"]), set(a["danger_sq"]) if careful else set()
    near = lambda p: max(abs(p[0] - x), abs(p[1] - y))
    mons = sorted((near((m[2], m[3])), m[2], m[3]) for m in a["mon1"] if near((m[2], m[3])) <= 5)
    lined = [m for m in mons if m[1] == x or m[2] == y or abs(m[1] - x) == abs(m[2] - y)]
    cinders = sorted((near(c[:2]), c[:2]) for c in a["cinder1"] if near(c[:2]) <= 6)
    safe = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy)
            and (x + dx, y + dy) in floor and (x + dx, y + dy) not in danger
            and all((m[1], m[2]) != (x + dx, y + dy) for m in mons)]
    blow = dict(a["sheet"])["blow"]
    fells = [m for m in a["mon1"] if near((m[2], m[3])) == 1 and m[4] <= blow and (m[1] != "beetle" or hp > 3)]
    heal_left = any(sp == "heal" and n > 0 for sp, n, _ in a["spell_left"])
    bolt_left = any(sp == "lightning" and n > 0 for sp, n, _ in a["spell_left"])
    hist = mem.setdefault("pos", [])
    hist.append((x, y))
    dancing = len(hist) > 8 and len(set(hist[-8:])) <= 2   # (a monster mirroring every step: stand and fight)
    if a["pend1"] and a["pend1"][0][0] > 0:
        return ("pick", 1, 0)
    if hp <= mx // 3 and heal_left:
        return ("heal", 0, 0)
    if fells:
        return ("move", fells[0][2] - x, fells[0][3] - y)
    if cls == "wizard" and [m for m in lined if m[0] <= 4] and bolt_left:
        return ("lightning", 0, 0)
    if (x, y) in danger and safe and not dancing:
        return ("move",) + max(safe, key=lambda d: -min([max(abs(m[1] - x - d[0]), abs(m[2] - y - d[1])) for m in mons] or [0]))
    if hp <= mx // 2 and heal_left:
        return ("heal", 0, 0)
    if hp <= mx // 2 and not a["rest_bar"] and a["supplies1"] and a["supplies1"][0][0] >= 2:
        sup = a["supplies1"][0][0]
        return ("rest", 3 if sup >= 7 else 2 if sup >= 4 else 1, 0)
    if hp <= mx // 2 and a["pack1"][0][0]:
        return ("quaff", 0, 0)
    if mons and mons[0][0] == 1:
        return ("move", mons[0][1] - x, mons[0][2] - y)
    if mons:
        s = _step_to(floor | {mons[0][1:]}, (x, y), mons[0][1:], danger)
        if s and (x + s[0], y + s[1]) not in danger:
            return ("move",) + s
        return ("move",) + safe[0] if (x, y) in danger and safe else ("wait", 0, 0)
    if cinders:
        s = _step_to(floor, (x, y), cinders[0][1])
        return ("move",) + s if s else ("wait", 0, 0)
    if a["stairs"] and a["stairs"][0] == (x, y):
        return ("descend", 0, 0)
    if a["stairs"]:
        s = _step_to(floor, (x, y), a["stairs"][0])
        return ("move",) + s if s else ("wait", 0, 0)
    return ("wait", 0, 0)
