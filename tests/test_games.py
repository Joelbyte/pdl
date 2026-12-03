"""King's Siege (examples/games): a real-time game whose rules are a pdl program. The game
loop (siege.view's page) keeps one engine session on the server and replaces the facts of the board
(piece, enemy, ready, tick) whenever it changes; these tests play the rules the same way."""
import json
import threading
import urllib.request
from pathlib import Path

import pytest

from pdl.engine import Engine
from pdl.program import read_files
from pdl.web.server import Workspace, handler

GAMES = Path(__file__).resolve().parents[1] / "examples" / "games"
SIEGE = (GAMES / "siege" / "siege.lp").read_text()


def play(e, pieces, enemies, ready=None, tick=0):
    e.set_facts("piece", pieces)
    e.set_facts("enemy", enemies, arity=3)
    # (ready: the pieces not cooling down - the others cool until far in the future)
    e.set_facts("cool", [] if ready is None else [(p[0], 10 ** 9) for p in pieces if (p[0],) not in ready], arity=2)
    e.set_facts("now", [(0,)])
    e.set_facts("tick", [(tick,)])
    e.run()
    return lambda pred: sorted(e.tuples(pred))


@pytest.fixture
def e():
    return Engine(SIEGE, device="cpu")


def test_piece_moves(e):
    q = play(e, [(0, "king", 7, 7), (1, "rook", 0, 0), (2, "knight", 13, 13), (3, "pawn", 5, 5)],
             [(100, 0, 5)])
    move = lambda p: {(x, y) for i, x, y in q("move") if i == p}   # noqa: E731
    # the rook: along row 0 to the edge, down column 0 until it takes the enemy at (0, 5)
    assert move(1) == {(x, 0) for x in range(1, 15)} | {(0, y) for y in range(1, 6)}
    assert (1, 0, 5) in q("takes")
    assert move(2) == {(11, 12), (12, 11), (14, 11), (11, 14)}
    assert move(3) == {(4, 5), (6, 5), (5, 4), (5, 6)}            # pawns step straight
    assert move(0) == {(x, y) for x in (6, 7, 8) for y in (6, 7, 8)} - {(7, 7)}
    # rocks stop rays: the queen at (4, 6) does not pass the rock at (4, 4)
    q = play(e, [(0, "king", 7, 7), (1, "queen", 4, 6)], [])
    assert {(x, y) for i, x, y in q("move") if i == 1 and x == 4 and y < 6} == {(4, 5)}


def test_swarm_walks_to_the_king_one_per_square(e):
    enemies = [(100, 0, 7), (101, 1, 7), (102, 0, 8), (103, 14, 0), (104, 13, 1)]
    q = play(e, [(0, "king", 7, 7)], enemies)
    dist = {(x, y): d for x, y, d in q("dist")}
    go = {i: (x, y) for i, x, y in q("go")}
    assert len(set(go.values())) == len(go)                       # never two on one square
    for i, x, y in enemies:
        if i in go:
            gx, gy = go[i]
            assert max(abs(gx - x), abs(gy - y)) == 1 and dist[go[i]] < dist[(x, y)]
    assert dict((l, n) for l, n in q("swarm_size")) == {100: 3, 103: 2}
    assert q("fast") == []
    # a guarded square costs 5: the flow field goes around the bishop's diagonal
    q2 = play(e, [(0, "king", 7, 7), (1, "bishop", 7, 9)], [])
    assert {(x, y): d for x, y, d in q2("dist")}[(6, 8)] == 5


def test_spawns_far_from_the_pieces_and_a_hint(e):
    q = play(e, [(0, "king", 7, 7), (1, "rook", 10, 5)], [(100, 7, 5)], ready=[(1,)])
    spawn = q("spawn")
    assert spawn and all(x in (0, 14) or y in (0, 14) for x, y, _ in spawn)
    best = min(spawn, key=lambda s: s[2])
    assert best[:2] in {(0, 0), (14, 0), (0, 14), (14, 14)}         # corners are farthest
    (a,) = q("advice")[0]
    assert (a // 1024 % 1024, a // 32 % 32, a % 32) == (1, 7, 5)   # the rook takes on (7, 5)
    q = play(e, [(0, "king", 7, 7), (1, "rook", 10, 5)], [(100, 7, 5)], ready=[])
    assert q("advice") == []                                       # (no ready piece)


def test_rules_are_fast_enough_to_tick(e):
    import time
    pieces = [(0, "king", 7, 7), (1, "queen", 7, 9), (2, "rook", 5, 7), (3, "rook", 9, 7),
              (4, "bishop", 6, 9), (5, "knight", 6, 5), (6, "pawn", 6, 6)]
    times = []
    for t in range(6):
        enemies = [(100 + i, (i * 3 + t) % 15, (i * 5) % 2 * 14) for i in range(10)]
        t0 = time.perf_counter()
        play(e, pieces, enemies, tick=t)
        times.append(time.perf_counter() - t0)
    assert min(times) < 0.25, times                                # (a tick is ~0.3-0.7 s)


def test_the_game_a_turn_at_a_time():
    # the game itself is rules too: a turn from the state and an action (siege.view carries it)
    from pdl.parser import Compound
    e = Engine(SIEGE, device="cpu")
    carry = {p: p + "1" for p in ["piece", "enemy", "cool", "tick", "wave", "score", "lives", "left", "banner", "over"]}
    carry["next_id"] = "next1"

    def turn(act, now):
        e.set_facts("now", [(now,)])
        e.set_facts("act", [(act,)], arity=1)
        e.run()
        events = sorted(e.tuples("event"), key=str)
        e.carry(carry)
        e.set_facts("act", [], arity=1)
        e.run()
        return events
    turn("start", 0)
    assert e.tuples("banner") == {(2200,)} and e.tuples("wave") == {(1,)} and len(e.tuples("piece")) == 12
    now = 0
    while not e.tuples("takes"):   # (the clock: the swarm spawns at the edges and walks in)
        now += 700
        turn("tick", now)
        assert now < 60000
    assert e.tuples("left") != {(10,)} and len(e.tuples("enemy")) + list(e.tuples("left"))[0][0] == 10
    p, x, y = sorted(e.tuples("takes"))[0]
    assert turn(Compound("move", (p, x, y)), now + 1) == [(Compound("taken", (x, y, 10)),)]
    assert e.tuples("score") == {(10,)} and (p,) not in e.tuples("ready")   # (a take, and the piece cools down)
    assert turn(Compound("move", (p, x, y)), now + 2) == []                  # (cooling: no move)


def test_session_api_and_the_game_page():
    ws = Workspace([GAMES], "cpu")
    from http.server import ThreadingHTTPServer
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler(ws))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    post = lambda p, b: json.loads(urllib.request.urlopen(urllib.request.Request(   # noqa: E731
        base + p, json.dumps(b).encode(), {"Content-Type": "application/json"}), timeout=20).read())
    try:
        d = json.loads(urllib.request.urlopen(base + "/api/program?name=siege.lp", timeout=20).read())
        assert d["views"][0]["kind"] == "app" and d["views"][0]["params"]["src"] == "siege.view"
        page = urllib.request.urlopen(base + "/app/siege.view.html", timeout=5)   # (a view's page: view.js)
        assert page.headers["Content-Type"].startswith("text/html") and b"view.js" in page.read()
        deep = urllib.request.urlopen(base + "/app/siege/siege.view.html", timeout=5).read()   # (by its directory: play_vaults.sh's way)
        assert b'"/static/view.js"' in deep and b"../../static/" not in deep   # (links from the root: they hold at any depth)
        assert post("/api/view/open", {"name": "siege.view"})["state"]
        assert b"class Session" in urllib.request.urlopen(base + "/static/pdl.js", timeout=5).read()
        with pytest.raises(urllib.error.HTTPError):   # (only the program's page files)
            urllib.request.urlopen(base + "/app/../README.md", timeout=5)
        s = post("/api/session/open", {"name": "siege.lp"})
        facts = {"piece": [[0, "king", 7, 7], [1, "knight", 5, 6]], "enemy": [[100, 4, 4 + 0]],
                 "ready": [[1]], "tick": [[3]]}
        r = post("/api/session/run", {"id": s["id"], "facts": facts, "want": ["move", "size", "nothing"]})
        assert [1, 4, 4] not in r["answers"]["move"]                # (a rock there)
        assert [1, 3, 5] in r["answers"]["move"] and r["answers"]["size"] == [[15]]
        assert r["answers"]["nothing"] == [] and set(r["ms"]) == {"set", "run", "read", "steps"}
        # edited rules: a session on new source; broken source is an error, not a crash
        s2 = post("/api/session/open", {"name": "siege.lp", "source": SIEGE.replace("size(15).", "size(9).")})
        assert post("/api/session/run", {"id": s2["id"], "facts": facts, "want": ["size"]})["answers"]["size"] == [[9]]
        with pytest.raises(urllib.error.HTTPError) as ex:
            post("/api/session/open", {"name": "siege.lp", "source": "p(X) :- q(."})
        assert ex.value.code == 400
        with pytest.raises(urllib.error.HTTPError):
            post("/api/session/run", {"id": "nope", "facts": {}, "want": []})
    finally:
        httpd.shutdown()


def test_siege_page_is_drawn_in_platos_look():
    # siege.view in the PLATO kit, one bit a dot: the pieces and the swarm are figures (pieces.view),
    # a piece's heat its state (selected hottest, cooling down coolest), the swarm in a foe's metal
    ws = Workspace([GAMES], "cpu")
    info = ws.open_view("siege.view")
    run = lambda ev, now: ws.run_session(info["id"], dict(ev, now=[[now]]), ["glyph/2", "style/3", "theme/1"],   # noqa: E731
                                         once=info["events"], settle=info["state"])["answers"]
    run({}, 0)
    a = run({"clicked": [["card", "begin"]]}, 50)
    assert a["theme"] == [["plato1"]]
    figs = {g[1] for g in a["glyph"]}
    assert {"ch_king", "ch_queen", "ch_rook", "ch_bishop", "ch_knight", "ch_pawn", "ch_rock"} <= figs
    heat = lambda a: {s[0]["a"][0]: s[2]["f"] for s in a["style"] if s[1] == "fig_heat" and s[0]["t"] == "p"}   # noqa: E731
    assert heat(a)[0] > heat(a)[8] == 1.0                                       # (the king hotter, a ready pawn plain)
    a = run({"down": [["board", 6.5, 6.5]]}, 100)                               # (the pawn at 6, 6 selected: white-hot)
    assert heat(a)[8] > heat(a)[0]
    a = run({"down": [["board", 5.5, 6.5]]}, 150)                               # (moved: cooling down, cooler)
    assert heat(a)[8] < 1.0
    for i in range(8):
        a = run({"ticked": [["clock"]]}, 900 * (i + 1))
    foes = {g[0]["a"][0] for g in a["glyph"] if g[1] in ("ch_foe", "ch_frenzy")}
    assert foes and foes == {s[0]["a"][0] for s in a["style"] if s[1] == "fig_foe"}
    assert not any(s[2] in ("bad", "ok") for s in a["style"] if s[1] == "tone")   # (theme tones only)


# ---------------------------------------------------------------- Fire (examples/simulation/fire/fire.lp)
SIM = GAMES.parent / "simulation"
FIRE = (SIM / "fire" / "fire.lp").read_text().replace("size(80, 60).", "size(24, 16).")
CARRY = {"f": "f1", "g": "g1", "fuel": "fuel1"}


def fire_engine(**facts):
    e = Engine(FIRE, device="cpu")
    for p, a in [("f", 4), ("g", 5), ("fuel", 3), ("block", 2), ("spark", 3), ("add_fuel", 3), ("clear", 2), ("puff", 3)]:
        e.set_facts(p, facts.get(p, []), arity=a)
    return e


def step(e, n=1, **facts):
    for p, rows in facts.items():
        e.set_facts(p, rows, arity=e.arity[p])
    for _ in range(n):
        e.run()
        e.carry(CARRY)


def test_fire_air_at_rest_stays_at_rest():
    e = fire_engine()
    step(e, 5)
    e.run()
    u = e.tuples("u")
    assert len(u) == 24 * 14                                     # (floor and ceiling are walls)
    assert all(abs(r - 1.0) < 1e-5 and ux == 0.0 and uy == 0.0 for _, _, r, ux, uy in u)


def test_fire_conserves_mass_and_heat_rises():
    import numpy as np
    e = fire_engine(block=[(5, y) for y in range(3, 9)], add_fuel=[(x, 1, 1.0) for x in range(10, 14)])
    step(e, 1, spark=[(x, 1, 0.8) for x in range(10, 14)])
    step(e, 120, add_fuel=[], spark=[])
    e.run()
    air = 24 * 14 - 6
    _, _, rho, ux, uy = e.columns("u")
    assert len(rho) == air and abs(rho.sum() - air) < 1e-2        # mass: one per cell, all along
    assert e.size("burn") > 0                                     # (the fuel caught)
    k, x, y, a = e.columns("amount")
    heat = np.array([e.symbols.decode(int(i)) == "heat" for i in k])
    assert y[heat & (a > 0.01)].max() >= 5                         # heat has risen from the floor (row 1)
    assert uy.max() > 0.01                                        # (the air rises with it)
    assert all(x0 != 5 or not 3 <= y0 <= 8 for x0, y0, *_ in e.tuples("f"))   # (no air inside walls)


def test_engine_carry_steps_a_state():
    e = Engine("next(X) :- n(X0), X is X0 + 1.\nn(0).\n", device="cpu")
    for _ in range(3):
        e.run()
        e.carry({"n": "next"})
    e.run()
    assert e.tuples("next") == {(4,)}


def test_engine_carry_into_no_rows():
    """A state carried to no rows is no rows the next run - not its last rows again from the
    run cache (Vaults: the last monster on a level, slain, was back the next turn)."""
    src = """
    :- dynamic mon/2.
    mon1(Id, H) :- mon(Id, H0), hit(Id, D), H is H0 - D, H > 0.
    mon1(Id, H) :- mon(Id, H), \\+ hit(Id, _).
    :- dynamic hit/2.
    count(N) :- N = 0, \\+ mon(_, _).
    count(1) :- mon(_, _).
    """
    e = Engine(src, device="cpu")
    e.set_facts("mon", [(1, 8)], arity=2)
    e.set_facts("hit", [], arity=2)
    e.run()
    e.carry({"mon": "mon1"})
    e.set_facts("hit", [(1, 10)], arity=2)   # (the killing blow)
    e.run()
    assert e.tuples("mon1") == set()
    e.carry({"mon": "mon1"})
    e.set_facts("hit", [], arity=2)
    e.run()
    assert e.tuples("mon") == set() and e.tuples("mon1") == set() and e.tuples("count") == {(0,)}


def test_fire_session_carry_steps_once_columns():
    import base64
    import numpy as np
    ws = Workspace([SIM], "cpu")
    from http.server import ThreadingHTTPServer
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler(ws))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    post = lambda p, b: json.loads(urllib.request.urlopen(urllib.request.Request(   # noqa: E731
        base + p, json.dumps(b).encode(), {"Content-Type": "application/json"}), timeout=60).read())
    try:
        assert b"view.js" in urllib.request.urlopen(base + "/app/fire.view.html", timeout=5).read()   # (its page: a view)
        s = post("/api/session/open", {"name": "fire.lp", "source": FIRE})
        opts = {"carry": CARRY, "once": ["spark"], "columns": True}
        r = post("/api/session/run", {"id": s["id"], "facts": {"spark": [[12, 2, 1.0]]}, "want": ["amount"], "steps": 3, **opts})
        assert r["ms"]["steps"] == 3
        a = r["answers"]["amount"]
        kinds, xs = a["columns"][0], a["columns"][1]
        assert kinds["t"] == "sym" and kinds["values"] == ["heat"] and xs["t"] in ("i8", "i16", "i32")
        heat = np.frombuffer(base64.b64decode(a["columns"][3]["b64"]), np.float32)
        h3 = heat.sum()
        assert 0.8 < h3 < 1.0                                        # one spark, cooling a little per step
        r = post("/api/session/run", {"id": s["id"], "facts": {}, "want": ["amount"], "steps": 2, **opts})
        heat = np.frombuffer(base64.b64decode(r["answers"]["amount"]["columns"][3]["b64"]), np.float32)
        assert heat.sum() < h3                                       # (the spark held once: no more heat)
    finally:
        httpd.shutdown()


# ---------------------------------------------------------------- Ember Vaults (examples/games/vaults/vaults.lp)
# A dungeon crawl: the rules make the dungeon from a seed, roll the hero, and play each turn. A
# fight is a board: every blow lands for a fixed amount, every monster shows where it will strike
# (its kind's pattern), the hero's blow has a shape (the knight's shield throws, the barbarian's
# axe sweeps, the wizard's lightning burns a line - from a spellbook, each spell so many times
# between rests); portals in some rooms send more, out of a mouth
# shown the turn before;
# the slain leave cinders; a new level waits for a gift to be chosen. The page carries the state
# from turn to turn in the engine (hero1 -> hero, ...), as these tests do.
VAULTS = read_files([str(GAMES / "vaults" / "vaults.lp")]).text   # (with what it includes: levels.lp)
V_STATE = {"hero": 7, "pack": 2, "abil": 3, "mon": 6, "taken": 1, "seen": 2, "depth": 1, "turn": 1, "over": 1,
           "cinder": 4, "portal": 4, "perk": 2, "pend": 1, "charge": 2, "food": 2, "feat": 2,
           "loot": 5, "fallen_npc": 1}
V_OUT = ("hero1", "pack1", "event", "mon1", "floor", "stairs", "item", "start", "depth1", "over1", "sheet", "again#0",
         "npc", "danger_sq", "threat_sq", "cinder1", "portal1", "pend1", "offer", "turn1", "room_tile", "portal_at",
         "next_mouth", "portal_kind", "portal_cap", "seal_xp", "spell_left", "food1", "supplies1", "rest_bar")
DAMAGE = {"beetle": 2, "rat": 3, "kobold": 4, "spider": 5, "skeleton": 5, "ghoul": 6, "ogre": 10, "wraith": 7, "warden": 7}
GUARD = {"knight": 2, "wizard": 0, "barbarian": 1}   # (the barbarian wears hide armour from the start: guard 1)


class Vaults:
    def __init__(self, seed, cls=None):
        self.e = Engine(VAULTS, device="cpu", unknown="error")
        for p, n in V_STATE.items():
            self.e.set_facts(p, [], arity=n)
        self.e.set_facts("game", [(seed,)])
        self.e.set_facts("cls", [(cls,)] if cls else [], arity=1)   # (none: a knight)
        self.turn(None)

    def turn(self, act, purchase=()):
        e = self.e
        e.set_facts("act", [act] if act else [], arity=3)
        e.set_facts("purchase", list(purchase), arity=3)   # (a deal struck with a shopkeeper, this turn)
        e.run()
        self.a = {p: sorted(e.tuples(p), key=repr) for p in V_OUT}   # (again: a propositional atom, stored as again#0)
        e.carry({p: p + "1" for p in V_STATE})
        if self.a["again#0"]:   # (down the stairs: placed by one more evaluation)
            self.turn(None)
        return self.a

    def place(self, mons):
        """Monsters where a test wants them (id, kind, x, y, hit points), awake."""
        self.e.set_facts("mon", [(i, k, x, y, h, 1) for i, k, x, y, h in mons], arity=6)


def _step_to(floor, a, b, avoid=()):
    """The first step of a shortest path from a to b over floor (8 directions), around avoid."""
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


@pytest.mark.parametrize("cls", ["knight", "wizard", "barbarian", None])
def test_vaults_dungeon(cls):
    v = Vaults(2024, cls)
    a = v.a
    floor = set(a["floor"])
    (sx, sy), = a["start"]
    st, = a["stairs"]
    assert _step_to(floor, (sx, sy), st) is not None   # (the stairs are reached)
    seen, todo = {(sx, sy)}, [(sx, sy)]
    for c in todo:   # (every floor tile is reached: the maze joins every room)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (c[0] + dx, c[1] + dy)
                if n in floor and n not in seen:
                    seen.add(n)
                    todo.append(n)
    assert seen == floor
    spots = [(x, y) for (_, _, x, y, _, _) in a["mon1"]]
    assert spots and len(spots) == len(set(spots)) and set(spots) <= floor
    assert {(x, y) for (_, _, x, y, _) in a["item"]} <= floor
    (x, y, hp, mx, lvl, xp, gold), = a["hero1"]
    S = dict(a["sheet"])
    c = cls or "knight"
    hit_die, base = {"knight": (10, 5), "wizard": (8, 3), "barbarian": (12, 6)}[c]
    assert (x, y) == (sx, sy) and hp == mx == hit_die + max(0, (S["con"] - 10) // 2) and (lvl, xp, gold) == (1, 0, 20)
    assert all(3 <= S[k] <= 18 and S[k + "_mod"] == (S[k] - 10) // 2 for k in ("str", "dex", "con"))
    assert S["blow"] == max(1, base + S["str_mod"]) and S["guard"] == GUARD[c] and a["pack1"] == [(2, 0)]
    book = {(sp, n, m) for sp, n, m in a["spell_left"]}   # (a wizard's spellbook: two spells, each its uses)
    assert S["class"].text == c.capitalize() and book == ({("lightning", 3, 3), ("heal", 1, 1), ("light", 2, 2)} if c == "wizard" else set())
    best = {"knight": "str", "wizard": "dex", "barbarian": "con"}[c]   # (the best roll where the class needs it)
    assert S[best] == max(S["str"], S["dex"], S["con"])
    assert not a["danger_sq"] and not a["pend1"] or a["pend1"] == [(0,)]   # (all asleep; no gift owed)


def _play(seed, turns, cls=None, careful=True):
    """A player: strikes what is beside it, casts lightning along a line (while it can), gathers cinders, takes the first
    gift, drinks when hurt, walks to the stairs - careful, it steps off a square marked to be
    struck and around them; careless, it walks straight in."""
    v, log, hist = Vaults(seed, cls), [], []
    for _ in range(turns):
        a = v.a
        if a["over1"]:
            break
        (x, y, hp, mx, *_), = a["hero1"]
        hist.append((x, y))
        dancing = len(hist) > 8 and len(set(hist[-8:])) <= 2   # (a monster mirroring every step: stand and fight)
        floor, danger = set(a["floor"]), set(a["danger_sq"]) if careful else set()
        near = lambda p: max(abs(p[0] - x), abs(p[1] - y))
        mons = sorted((near((m[2], m[3])), m[2], m[3]) for m in a["mon1"] if near((m[2], m[3])) <= 5)
        lined = [m for m in mons if m[1] == x or m[2] == y or abs(m[1] - x) == abs(m[2] - y)]
        cinders = sorted((near(c[:2]), c[:2]) for c in a["cinder1"] if near(c[:2]) <= 6)
        safe = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy)
                and (x + dx, y + dy) in floor and (x + dx, y + dy) not in danger
                and all((m[1], m[2]) != (x + dx, y + dy) for m in mons)]
        blow = dict(a["sheet"])["blow"]
        fells = [m for m in a["mon1"] if near((m[2], m[3])) == 1 and m[4] <= blow   # (beside it, and one blow fells it -
                 and (m[1] != "beetle" or hp > 3)]                                  # a beetle only if its burst will not)
        heal_left = any(sp == "heal" and n > 0 for sp, n, _ in a["spell_left"])
        bolt_ok = any(sp == "lightning" and n > 0 for sp, n, _ in a["spell_left"]) and not _ev(a, "fizzle")   # (a wall in the way: no again)
        if a["pend1"] and a["pend1"][0][0] > 0:
            act = ("pick", 1, 0)
        elif hp <= mx // 3 and heal_left:   # (badly hurt: heal first)
            act = ("heal", 0, 0)
        elif fells:
            act = ("move", fells[0][2] - x, fells[0][3] - y)
        elif cls == "wizard" and [m for m in lined if m[0] <= 4] and bolt_ok:
            act = ("lightning", 0, 0)
        elif (x, y) in danger and safe and not dancing:   # (off a marked square first)
            act = ("move",) + max(safe, key=lambda d: -min([max(abs(m[1] - x - d[0]), abs(m[2] - y - d[1])) for m in mons] or [0]))
        elif hp <= mx // 2 and heal_left:
            act = ("heal", 0, 0)
        elif hp <= mx // 2 and not a["rest_bar"] and a["supplies1"] and a["supplies1"][0][0] >= 2:   # (alone: make camp)
            sup = a["supplies1"][0][0]
            act = ("rest", 3 if sup >= 7 else 2 if sup >= 4 else 1, 0)
        elif hp <= mx // 2 and a["pack1"][0][0]:
            act = ("quaff", 0, 0)
        elif cls == "wizard" and [m for m in lined if m[0] <= 4] and bolt_ok:
            act = ("lightning", 0, 0)
        elif mons and mons[0][0] == 1 and (hp > 3 or not any(m[1] == "beetle" and near((m[2], m[3])) == 1 for m in a["mon1"])):
            act = ("move", mons[0][1] - x, mons[0][2] - y)
        elif mons and mons[0][0] == 1 and safe:   # (hurt, a beetle beside: away from it)
            act = ("move",) + safe[0]
        elif mons:
            s = _step_to(floor | {mons[0][1:]}, (x, y), mons[0][1:], danger)
            act = ("move",) + s if s and (x + s[0], y + s[1]) not in danger else \
                (("move",) + safe[0] if (x, y) in danger and safe else ("wait", 0, 0))
        elif cinders:
            s = _step_to(floor, (x, y), cinders[0][1])
            act = ("move",) + s if s else ("wait", 0, 0)
        elif a["stairs"] and a["stairs"][0] == (x, y):
            act = ("descend", 0, 0)
        elif a["stairs"]:
            s = _step_to(floor, (x, y), a["stairs"][0])
            act = ("move",) + s if s else ("wait", 0, 0)
        else:
            act = ("wait", 0, 0)
        before = a
        a = v.turn(act)
        log.append((act, before, a))
    return log


def _ev(a, f):
    return [e for _, e in a["event"] if getattr(e, "functor", e) == f]   # (an atom: itself)


@pytest.mark.parametrize("cls", ["knight", "wizard", "barbarian"])
def test_vaults_rules_of_play(cls):
    """Every strike was telegraphed: the hero is struck only where a monster's pattern reached
    at the end of the turn before, for the kind's damage less the guard; experience comes only
    from cinders gathered; a new level waits for its gift; a newcomer steps out where a portal's
    mouth was shown the turn before, and a portal sends no more than its number."""
    log = _play(7, 200, cls, careful=False) + _play(7, 200, cls)
    strikes = gathered = gifts = comes = 0
    for act, before, a in log:
        if a["over1"] and _ev(a, "died"):
            pass
        if before["pend1"] and before["pend1"][0][0] > 0:   # (a gift owed: the game waits for it)
            assert act[0] == "pick" and a["turn1"] == before["turn1"] and _ev(a, "gift")
            gifts += 1
            continue
        if not a["hero1"] or a["hero1"][0][:2] == (0, 0) or _ev(a, "arrive"):
            continue
        hero = a["hero1"][0][:2]
        for e in _ev(a, "struck"):
            kind, dmg = e.args
            assert dmg == max(1, DAMAGE[kind] - dict(a["sheet"])["guard"]), e
            assert hero in set(before["threat_sq"]), (act, e)   # (only where it was shown)
            strikes += 1
        xp0, xp1 = before["hero1"][0][5], a["hero1"][0][5]
        got = sum(e.args[0] for e in _ev(a, "gathered"))
        assert xp1 == xp0 + got
        gathered += got > 0
        comes += len(_ev(a, "comes"))
        olds = {m[0] for m in before["mon1"]}
        mouths = {(m[2], m[3]) for m in before["next_mouth"]}
        new = [(m[2], m[3]) for m in a["mon1"] if m[0] not in olds and m[0] >= 1000]
        assert len(new) == len(_ev(a, "comes")) and set(new) <= mouths, (new, mouths)
        (cap,), = a["portal_cap"]
        assert all(0 <= o < cap and h > 0 for (_, _, h, o) in a["portal1"])
        if a["hero1"] and not a["over1"]:
            (_, _, hp, mx, lvl, *_), = a["hero1"]
            assert hp <= mx and 1 <= lvl <= 7
    assert strikes and gathered   # (it was fought, it gathered; portals' newcomers: their own tests, below)


@pytest.mark.parametrize("cls", ["knight", "wizard", "barbarian"])
def test_vaults_a_careful_player_comes_through_the_first_level(cls):
    """The board can be read: a player that keeps off the marked squares is never struck while
    it can step off them, and lives through the first level's fights."""
    log = _play(7, 80, cls)
    assert not any(a["over1"] for _, _, a in log) and any(_ev(a, "slain") for _, _, a in log)


def test_vaults_same_seed_same_game():
    one, two = _play(11, 40), _play(11, 40)
    assert [(act, a["event"], a["hero1"]) for act, _, a in one] == [(act, a["event"], a["hero1"]) for act, _, a in two]


def _room(v):
    """The start room's tiles round the hero, and the hero."""
    (x, y, *_), = v.a["hero1"]
    return set(v.a["room_tile"]), (x, y)


def test_vaults_the_knights_shield_bash_throws_and_slams():
    """The knight's shield bash: 2 hurt, and a small foe it leaves standing flies a square on and
    loses its turn (the blow it was to strike is lost); with a wall behind it, it is slammed into
    it: 2 more. His sword only hurts. An ogre is too heavy to throw."""
    v = Vaults(2024, "knight")
    room, (x, y) = _room(v)
    assert (x + 2, y) in room
    v.place([(301, "kobold", x + 1, y, 30)])
    a = v.turn(("move", 1, 0))   # (the sword: no throw)
    blow = dict(a["sheet"])["blow"]
    (_, _, mx, my, h, _), = a["mon1"]
    assert (mx, my) == (x + 2, y) and h == 30 - blow and not _ev(a, "thrown")   # (not thrown: caught close, the spear backs off)
    v.place([(301, "kobold", x + 1, y, 30)])
    a = v.turn(("bash", 1, 0))
    (_, _, mx, my, h, _), = a["mon1"]
    assert (mx, my) == (x + 2, y) and h == 28 and _ev(a, "thrown") and _ev(a, "bashed")
    assert not _ev(a, "struck")   # (flung: its blow that turn is lost - though two off is just where its spear reaches)
    wall = max(t[0] for t in room if t[1] == y)   # (the room's east edge on the hero's row)
    v.e.set_facts("hero", [(wall - 1, y) + a["hero1"][0][2:]], arity=7)
    v.place([(301, "kobold", wall, y, 30)])
    a = v.turn(("bash", 1, 0))
    (_, _, mx, my, h, _), = a["mon1"]
    assert (mx, my) == (wall, y) and h == 30 - 2 - 2 and _ev(a, "slammed") and not _ev(a, "struck")
    v.e.set_facts("hero", [(x, y) + a["hero1"][0][2:]], arity=7)
    v.place([(302, "ogre", x + 1, y - 1, 40)])   # (its four squares: x+1..x+2, y-1..y)
    a = v.turn(("bash", 1, 0))
    ogre, = a["mon1"]
    assert ogre[2:5] == (x + 1, y - 1, 38) and not _ev(a, "thrown")


def test_vaults_the_knights_shield_stops_blows_from_its_side_only():
    """Raised to one side, the shield stops a blow from there (or either side of it round him);
    a blow from anywhere else lands."""
    v = Vaults(2024, "knight")
    room, (x, y) = _room(v)
    v.place([(301, "rat", x + 1, y, 6), (302, "rat", x - 1, y, 6)])
    a = v.turn(("block", 1, 0))
    assert [e.args[0] for e in _ev(a, "shielded")] == ["rat"] and len(_ev(a, "struck")) == 1
    v.e.set_facts("hero", [(x, y) + a["hero1"][0][2:]], arity=7)
    v.place([(301, "rat", x + 1, y, 6)])
    a = v.turn(("block", 1, 1))   # (south-east: the east is beside it, covered)
    assert _ev(a, "shielded") and not _ev(a, "struck")
    v.place([(301, "rat", x + 1, y, 6)])
    a = v.turn(("block", 0, 1))   # (south: the east is not)
    assert not _ev(a, "shielded") and _ev(a, "struck")


def test_vaults_a_blow_on_the_shield_leaves_the_striker_reeling():
    """A blow the raised shield takes leaves the striker off balance (wake 2): its next turn is
    lost - no blow, no step, no marked squares - and then it acts again."""
    v = Vaults(2024, "knight")
    room, (x, y) = _room(v)
    v.place([(301, "rat", x + 1, y, 6)])
    hp0 = v.a["hero1"][0][2]
    a = v.turn(("block", 1, 0))
    assert _ev(a, "shielded") and a["mon1"][0][5] == 2 and not a["danger_sq"]
    hp1 = a["hero1"][0][2]
    assert hp1 == hp0 - 1   # (the chip)
    a = v.turn(("wait", 0, 0))   # (it reels: no blow)
    assert not _ev(a, "struck") and not _ev(a, "shielded") and a["hero1"][0][2] == hp1 and a["mon1"][0][5] == 1
    a = v.turn(("wait", 0, 0))   # (and then it bites again)
    assert _ev(a, "struck")


def test_vaults_the_wizards_staff_bolt_reaches_two_squares():
    """The wizard's staff bolt: the first monster within two squares that way, for a little - no
    spell spent - knocked a square back; three squares off, it strikes nothing."""
    v = Vaults(2024, "wizard")
    room, (x, y) = _room(v)
    x = min(t[0] for t in room if t[1] == y)
    v.e.set_facts("hero", [(x, y) + v.a["hero1"][0][2:]], arity=7)
    v.place([(301, "ghoul", x + 2, y, 22), (302, "ghoul", x + 4, y, 22)])
    a = v.turn(("zap", 1, 0))
    zap = dict(a["sheet"])["zap"]
    hp = {m[0]: m[4] for m in a["mon1"]}
    assert hp == {301: 22 - zap, 302: 22} and 3 <= zap < dict(a["sheet"])["blow"] + 6
    assert {(sp, n) for sp, n, _ in a["spell_left"]} == {("lightning", 3), ("heal", 1), ("light", 2)}
    assert _ev(a, "thrown") and [m[2] for m in a["mon1"] if m[0] == 301] == [x + 3]   # (knocked a square back)
    v.e.set_facts("hero", [(x, y) + a["hero1"][0][2:]], arity=7)
    v.place([(303, "kobold", x + 1, y, 30)])   # (the bolt's push keeps the foe its turn: a kobold knocked to two off spears him)
    a = v.turn(("zap", 1, 0))
    assert _ev(a, "thrown") and [e.args[0] for e in _ev(a, "struck")] == ["kobold"]
    v.e.set_facts("hero", [(x, y) + a["hero1"][0][2:]], arity=7)
    v.place([(302, "ghoul", x + 3, y, 22)])
    a = v.turn(("zap", 1, 0))
    assert _ev(a, "zap_miss") and a["mon1"][0][4] == 22


def test_vaults_the_barbarian_leaps_and_whirls():
    """The barbarian leaps over a square (a monster in it, even) onto the free one beyond; then
    five turns of breath before the next. Her kills charge the whirlwind: two, and it falls on
    all eight squares round her, and must charge again."""
    v = Vaults(2024, "barbarian")
    room, (x, y) = _room(v)
    x = min(t[0] for t in room if t[1] == y)
    v.e.set_facts("hero", [(x, y) + v.a["hero1"][0][2:]], arity=7)
    v.place([(301, "ghoul", x + 1, y, 22)])
    a = v.turn(("leap", 1, 0))
    assert a["hero1"][0][:2] == (x + 2, y) and _ev(a, "leapt") and dict(a["sheet"])["leap"] == 5
    a = v.turn(("leap", -1, 0))
    assert a["hero1"][0][:2] == (x + 2, y) and _ev(a, "no_leap")
    hx, hy = a["hero1"][0][:2]
    v.place([(301 + i, "rat", hx + dx, hy + dy, 1) for i, (dx, dy) in enumerate([(0, -1), (0, 1), (1, 0)]) if (hx + dx, hy + dy) in room])
    a = v.turn(("whirl", 0, 0))
    assert _ev(a, "no_whirl") and dict(a["sheet"])["fury"] == 0
    assert a["mon1"]
    a = v.turn(("move", 0, -1))   # (her axe: three squares - the rats round her fall)
    S = dict(a["sheet"])
    assert S["fury"] == min(2, len(_ev(a, "slain"))) and S["fury_need"] == 2
    v.e.set_facts("feat", [("fury", 2)], arity=2)
    hx, hy, _, mx, *rest = a["hero1"][0]
    v.e.set_facts("hero", [(hx, hy, mx, mx, *rest)], arity=7)   # (whole again, for the test)
    v.e.set_facts("over", [], arity=1)
    ring = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy) and (hx + dx, hy + dy) in room]
    v.place([(310 + i, "ghoul", hx + dx, hy + dy, 40) for i, (dx, dy) in enumerate(ring)])
    a = v.turn(("whirl", 0, 0))
    assert _ev(a, "whirl") and len(_ev(a, "blow")) == len(ring) and all(m[4] < 40 for m in a["mon1"])
    assert dict(a["sheet"])["fury"] == 0


def test_vaults_the_barbarians_leap_onto_a_foe_lands_short_and_strikes():
    """A leap whose landing square a monster holds: she lands on the square between and her axe
    comes down on it - a blow, as walking into it is - and catches her breath as after any leap.
    Both squares taken: no leap."""
    v = Vaults(2024, "barbarian")
    room, (x, y) = _room(v)
    x = min(t[0] for t in room if t[1] == y)
    v.e.set_facts("hero", [(x, y) + v.a["hero1"][0][2:]], arity=7)
    v.place([(301, "ghoul", x + 2, y, 40)])
    a = v.turn(("leap", 1, 0))
    assert a["hero1"][0][:2] == (x + 1, y) and _ev(a, "leapt") and dict(a["sheet"])["leap"] == 5
    assert [e.args[0] for e in _ev(a, "blow")] == ["ghoul"] and [m[4] for m in a["mon1"] if m[0] == 301] == [40 - dict(a["sheet"])["blow"]]
    v = Vaults(2024, "barbarian")
    v.e.set_facts("hero", [(x, y) + v.a["hero1"][0][2:]], arity=7)
    v.place([(301, "ghoul", x + 2, y, 40), (302, "ghoul", x + 1, y, 40)])
    a = v.turn(("leap", 1, 0))
    assert a["hero1"][0][:2] == (x, y) and _ev(a, "no_leap") and not _ev(a, "blow")


def test_vaults_the_ember_is_not_lifted_while_its_warden_stands():
    """On the last level the ember lies on the stairs' square: stepping onto it while the warden
    stands lifts nothing (and says so)."""
    v = Vaults(2024, "knight")
    v.e.set_facts("depth", [(5,)], arity=1)
    v.e.set_facts("hero", [(0, 0) + v.a["hero1"][0][2:]], arity=7)
    a = v.turn(None)
    (ex, ey), = [(x, y) for (_, k, x, y, _) in a["item"] if k == "ember"]
    (hx, hy, *rest), = a["hero1"]
    v.e.set_facts("hero", [(ex - 1, ey) + tuple(rest)], arity=7)
    warden = [m for m in a["mon1"] if m[1] == "warden"]
    v.place([(m[0], m[1], m[2], m[3], m[4]) for m in warden])
    a = v.turn(("move", 1, 0))
    assert not a["over1"] or a["over1"] == [("dead",)]
    assert _ev(a, "ember_guarded") or a["hero1"][0][:2] != (ex, ey)
    v.place([])
    v.e.set_facts("hero", [(ex - 1, ey) + a["hero1"][0][2:]], arity=7)
    v.e.set_facts("over", [], arity=1)
    a = v.turn(("move", 1, 0))
    assert a["over1"] == [("won",)]


def test_vaults_brannoc_turned_foe_fights_falls_and_drops_his_wares():
    """Given hostile(brannoc) (the talk: an enemy), Brannoc becomes a foe where he stands - kept
    behind his counter, his spear and crossbow three squares every way - and the shop is shut.
    Slain, he drops his gold and wares, picked up as any thing is; and he does not come back."""
    v = Vaults(2024, "knight")
    (bx, by), = [(x, y) for (n, x, y) in v.a["npc"] if n == "brannoc"]
    v.e.set_facts("hostile", [("brannoc",)], arity=1)
    a = v.turn(("wait", 0, 0))
    assert _ev(a, "turns_hostile") and [m[:4] for m in a["mon1"] if m[0] == 990] == [(990, "brannoc", bx, by)]
    a = v.turn(("wait", 0, 0))
    assert not [n for n in a["npc"] if n[0] == "brannoc"] and [m[2:4] for m in a["mon1"] if m[0] == 990] == [(bx, by)]   # (he keeps his place)
    hero = a["hero1"][0]
    v.e.set_facts("hero", [(bx - 1, by) + hero[2:]], arity=7)
    v.place([(990, "brannoc", bx, by, 1)])
    a = v.turn(("move", 1, 0))
    assert _ev(a, "npc_slain") and not [m for m in a["mon1"] if m[0] == 990]
    loot = sorted((str(k), x, y, n) for (_, k, x, y, n) in v.e.tuples("loot1"))   # (dropped: there from the next turn)
    assert loot == [("blade", bx, by, 1), ("gold", bx, by, 60), ("potion", bx, by, 1), ("potion", bx, by, 1)]
    gold, pots = a["hero1"][0][6], a["pack1"][0][0]
    a = v.turn(("move", 1, 0))   # (onto them)
    assert a["hero1"][0][6] == gold + 60 and a["pack1"][0][0] == pots + 2 and a["pack1"][0][1] == 1
    a = v.turn(("wait", 0, 0))
    assert not [n for n in a["npc"] if n[0] == "brannoc"] and not [m for m in a["mon1"] if m[0] == 990]   # (gone for good)


def test_vaults_lydia_turned_foe_leaves_her_own_rules():
    """Given hostile(lydia), the samurai becomes a foe (id 991) where Lydia stands, with Lydia's
    hit points, and leaves Lydia's own rules for good (ally_gone(lydia, hostile))."""
    v = Vaults(2024, "knight")
    room, (x, y) = _room(v)
    v.e.set_facts("ally", [("lydia", x + 2, y, 20, "ally")], arity=5)
    v.e.set_facts("hostile", [("lydia",)], arity=1)
    a = v.turn(("wait", 0, 0))
    assert _ev(a, "turns_hostile") and [m[:5] for m in a["mon1"] if m[0] == 991] == [(991, "lydia", x + 2, y, 20)]
    assert ("lydia", "hostile") in [tuple(r) for r in v.e.tuples("ally_gone1")]


def test_vaults_an_ogre_fills_four_squares():
    """An ogre fills two squares by two: a blow on any of them strikes it, it clubs every square
    round its bulk, and nothing walks through it."""
    v = Vaults(2024, "knight")
    room, (x, y) = _room(v)
    v.place([(301, "ogre", x + 1, y, 40)])   # (x+1..x+2, y..y+1)
    a = v.turn(("move", 1, 1))   # (into its lower left square)
    blow = dict(a["sheet"])["blow"]
    assert a["mon1"][0][4] == 40 - blow
    threat = set(a["threat_sq"]) | set(a["danger_sq"])
    assert all((x + dx, y + dy) not in threat for dx in (1, 2) for dy in (0, 1))


def test_vaults_the_axe_sweeps_three_squares():
    """The barbarian's blow falls on the square walked into and the two either side of it round
    her - not behind."""
    v = Vaults(2024, "barbarian")
    room, (x, y) = _room(v)
    mons = [(301 + i, "ghoul", x + 1, y + dy, 40) for i, dy in enumerate((-1, 0, 1)) if (x + 1, y + dy) in room]
    if (x - 1, y) in room:
        mons.append((310, "ghoul", x - 1, y, 40))
    v.place(mons)
    a = v.turn(("move", 1, 0))
    hit = {m[0] for m in a["mon1"] if m[4] < 40}
    assert len(mons) >= 3 and hit == {m[0] for m in mons if m[2] == x + 1} and len(_ev(a, "blow")) == len(hit)


def test_vaults_lightning_burns_along_a_line():
    """Lightning: a bolt along the straight line to the nearest monster on one, burning every
    monster on that line (and none off it); a use of the spell spent."""
    v = Vaults(2024, "wizard")
    room, (x, y) = _room(v)
    x = min(t[0] for t in room if t[1] == y)   # (at the room's west edge: a row at least four long ahead)
    v.e.set_facts("hero", [(x, y) + v.a["hero1"][0][2:]], arity=7)
    line = [(x + 2, y), (x + 3, y)]
    off = next((x + a, y + b) for a, b in ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1))
               if (x + a, y + b) in room)   # (on no straight line from the hero)
    v.place([(301 + i, "rat", px, py, 30) for i, (px, py) in enumerate(line + [off])])
    a = v.turn(("lightning", 0, 0))
    power = dict(a["sheet"])["bolt"]
    burnt = {(m[2], m[3]) for m in a["mon1"] if m[4] == 30 - power}
    assert len(_ev(a, "bolt")) == 2 and not any(m[4] < 30 - power for m in a["mon1"])
    assert ("lightning", 2, 3) in a["spell_left"]   # (a use spent)
    assert len(burnt) == 2 and all(m[4] == 30 for m in a["mon1"] if m[0] == 303)   # (the one off the line: untouched)


def test_vaults_a_spell_spent_waits_for_a_rest():
    """Each spell is cast so many times between rests: spent, casting it does nothing; a partial
    rest brings half of each back, a full rest all of them; a bolt with no one on a line fizzles
    and keeps its use."""
    v = Vaults(2024, "wizard")
    a = v.turn(("lightning", 0, 0))   # (the first room: no one in it)
    assert _ev(a, "fizzle") and ("lightning", 3, 3) in a["spell_left"]
    v.e.set_facts("charge", [("lightning", 0), ("heal", 1)], arity=2)
    (x, y, hp, mx, *rest), = a["hero1"]
    v.e.set_facts("hero", [(x, y, mx - 6, mx, *rest)], arity=7)
    a = v.turn(("lightning", 0, 0))
    assert _ev(a, "spent") and not _ev(a, "fizzle") and ("lightning", 0, 3) in a["spell_left"]
    a = v.turn(("heal", 0, 0))
    heal = dict(a["sheet"])["heal"]
    assert _ev(a, "healed") and a["hero1"][0][2] == min(mx, mx - 6 + heal) and ("heal", 0, 1) in a["spell_left"]
    a = v.turn(("heal", 0, 0))
    assert _ev(a, "spent") and ("heal", 0, 1) in a["spell_left"]
    a = v.turn(("rest", 2, 0))                                              # (a partial rest: half of each)
    assert _ev(a, "camp") and _ev(a, "recalled") and set(a["spell_left"]) == {("lightning", 2, 3), ("heal", 1, 1)}
    v.e.set_facts("food", [("iron_rations", 2)], arity=2)
    a = v.turn(("rest", 3, 0))                                              # (a full rest: all)
    assert set(a["spell_left"]) == {("lightning", 3, 3), ("heal", 1, 1)}


def test_vaults_a_rest_eats_supplies():
    """A rest eats food: a small rest (2 supplies) a quarter of the hit points back, a partial
    (4) half, a full (7) all - the food chosen with least to spare (the richer kept), or as given; too little food, or
    a monster near, and there is no rest."""
    v = Vaults(2024, "knight")
    assert set(v.a["food1"]) == {("hardtack", 2), ("waterskin", 1), ("dried_meat", 1)} and v.a["supplies1"] == [(8,)]
    (x, y, hp, mx, *rest), = v.a["hero1"]
    v.e.set_facts("hero", [(x, y, 1, mx, *rest)], arity=7)
    assert set(v.e.tuples("auto_plan")) >= {(1, "hardtack", 1), (3, "hardtack", 2), (3, "dried_meat", 1)}   # (7 of 8: none to spare)
    a = v.turn(("rest", 1, 0))                                              # (small: a hardtack, 2 - not the waterskin too)
    assert _ev(a, "camp") and a["hero1"][0][2] == 1 + max(1, mx // 4) and a["supplies1"] == [(6,)]
    assert set(a["food1"]) == {("hardtack", 1), ("waterskin", 1), ("dried_meat", 1)}
    v.e.set_facts("eat", [("dried_meat", 1)], arity=2)                       # (by hand: 3 supplies, not 4)
    a = v.turn(("rest", 2, 1))
    assert _ev(a, "hungry") and a["supplies1"] == [(6,)]
    v.e.set_facts("eat", [("dried_meat", 1), ("hardtack", 1)], arity=2)      # (5: a partial rest)
    h0 = a["hero1"][0][2]
    a = v.turn(("rest", 2, 1))
    assert _ev(a, "camp") and a["hero1"][0][2] == min(mx, h0 + (mx + 1) // 2) and a["food1"] == [("waterskin", 1)]
    v.e.set_facts("eat", [], arity=2)
    v.e.set_facts("food", [("iron_rations", 2)], arity=2)
    v.place([(301, "rat", x + 3, y, 5)])                                    # (a monster near: no rest)
    a = v.turn(("rest", 3, 0))
    assert _ev(a, "restless") and not _ev(a, "camp") and a["supplies1"] == [(12,)]


def test_vaults_what_comes_through_a_portal_leaves_no_cinders():
    """A portal is not to be farmed: a monster that came through one leaves no cinders when slain."""
    v = Vaults(2024, "knight")
    room, (x, y) = _room(v)
    v.place([(1105, "rat", x + 1, y, 5)])                                   # (one sent by a portal: an id from 1000)
    a = v.turn(("move", 1, 0))
    assert [tuple(map(str, e.args)) for e in _ev(a, "slain")] == [("rat", "0")] and not a["cinder1"]
    v.place([(105, "rat", x + 1, y, 5)])                                    # (one of the level's own)
    a = v.turn(("move", 1, 0))
    assert [tuple(map(str, e.args)) for e in _ev(a, "slain")] == [("rat", "10")] and a["cinder1"]


def test_vaults_the_log_keeps_each_kind_in_its_band():
    """The log's order: each kind of event in its band (log_band), then by the monster's id - a
    portal newcomer's id (from 1000) stays in its band: its blow on the hero is logged before the
    blast of a beetle's burst, as one of the level's own would be."""
    v = Vaults(2024, "knight")
    room, (x, y) = _room(v)
    v.place([(105, "beetle", x + 1, y, 1), (1594, "rat", x - 1, y, 6)])   # (1594: the highest a portal sends)
    a = v.turn(("move", 1, 0))
    log = [getattr(e, "functor", e) for _, e in sorted(a["event"], key=lambda oe: oe[0])]
    assert {"blow", "burst", "slain", "struck", "blast"} <= set(log)
    assert log.index("blow") < log.index("slain") < log.index("struck") < log.index("blast")
    bands = sorted(b for _, b in v.e.tuples("log_band"))
    assert all(b2 - b1 >= 500 for b1, b2 in zip(bands, bands[1:]))


def test_vaults_a_line_strikes_the_first_in_the_way():
    """Cover: a blow along a line stops at the first creature on it - a monster between the
    striker and the hero takes it, and the marks on the map stop there too."""
    v = Vaults(2024, "knight")
    room, (x, y) = _room(v)
    x = min(t[0] for t in room if t[1] == y)   # (at the room's west edge: a row at least four long ahead)
    v.e.set_facts("hero", [(x, y) + v.a["hero1"][0][2:]], arity=7)
    dx, dy = 1, 0
    v.place([(301, "wraith", x + 3 * dx, y + 3 * dy, 22), (302, "rat", x + 2 * dx, y + 2 * dy, 9)])   # (a wraith reaches 3 along a row)
    a = v.turn(("wait", 0, 0))
    assert all(e.args[0] != "wraith" for e in _ev(a, "struck"))
    assert [tuple(map(str, e.args)) for e in _ev(a, "shot")] == [("wraith", "rat", "7")]
    rat, = [m for m in a["mon1"] if m[0] == 302]
    assert rat[4] == 9 - 7


def test_vaults_a_fire_beetle_bursts():
    """A fire beetle slain bursts: 3 to everything round it - the hero too, past the guard - and a
    beetle beside a burst bursts as well."""
    v = Vaults(2024, "knight")
    room, (x, y) = _room(v)
    assert (x + 1, y) in room and (x + 2, y) in room and (x + 1, y + 1) in room or (x + 1, y - 1) in room
    dy = 1 if (x + 1, y + 1) in room else -1
    v.place([(301, "beetle", x + 1, y, 4), (302, "beetle", x + 2, y, 4), (303, "ghoul", x + 1, y + dy, 18)])
    hp0 = v.a["hero1"][0][2]
    a = v.turn(("move", 1, 0))
    left = {m[0]: m[4] for m in a["mon1"]}
    assert 301 not in left and 302 not in left            # (the one struck, and the one beside it)
    assert left[303] <= 18 - 6                             # (both bursts reach the ghoul)
    assert _ev(a, "burst") and _ev(a, "blast") and a["hero1"][0][2] <= hp0 - 3


def test_vaults_cinders_burn_out():
    """The cinders the slain leave burn out: four turns, then gone, ungathered."""
    v = Vaults(2024, "knight")
    room, (x, y) = _room(v)
    v.place([(301, "rat", x + 1, y, 5)])
    a = v.turn(("move", 1, 0))                                              # (one blow: slain)
    assert _ev(a, "slain") and [c[2:] for c in a["cinder1"]] == [(10, 4)]
    lives = []
    for _ in range(4):
        a = v.turn(("wait", 0, 0))
        lives.append([c[3] for c in a["cinder1"]])
    assert lives == [[3], [2], [1], []] and not _ev(a, "gathered")


def _at_portal(seed=7):
    """A knight in a room with a portal, alone: the portal, its room's tiles, the hero two
    squares below it."""
    v = Vaults(seed, "knight")
    room = set(v.a["room_tile"])
    (px, py) = next(p for p in v.a["portal_at"] if (p[0], p[1] + 2) in room)
    v.e.set_facts("hero", [(px, py + 2) + v.a["hero1"][0][2:]], arity=7)
    v.place([])
    return v, (px, py), room


def test_vaults_a_portal_sends_from_the_mouth_it_shows():
    """In its room, a portal sends one of its kind every third turn, out of the mouth the page
    showed the turn before (the free square beside it nearest the hero); after its number it
    gutters out."""
    v, (px, py), room = _at_portal()
    (cap,), = v.a["portal_cap"]
    kind = next(k for x, y, k in v.a["portal_kind"] if (x, y) == (px, py))
    came, shown = [], None
    for _ in range(3 * cap + 3):
        before = v.a
        a = v.turn(("wait", 0, 0))
        new = [m for m in a["mon1"] if m[0] not in {b[0] for b in before["mon1"]}]
        if new:
            assert [(m[1], m[2], m[3]) for m in new] == [(kind,) + shown] and _ev(a, "comes")
            came.append(new[0])
        shown = next(((x, y) for qx, qy, x, y in a["next_mouth"] if (qx, qy) == (px, py)), None)
        if shown:
            assert max(abs(shown[0] - px), abs(shown[1] - py)) == 1 and shown in room
        v.place([])   # (each sent one taken away: the next comes out of the same mouth)
    assert len(came) == cap and not any((x, y) == (px, py) for x, y, *_ in a["portal1"])
    assert len({m[0] for m in came}) == cap   # (each its own)


def test_vaults_standing_in_the_mouth_chokes_it_and_blows_seal_it():
    """Step into the mouth shown and nothing comes through. Walk into the portal: a blow on it;
    enough, and it is sealed - it sends no more, and leaves cinders where it stood."""
    v, (px, py), room = _at_portal()
    for _ in range(4):   # (till the mouth shows: the hero beside it)
        a = v.turn(("wait", 0, 0))
        v.place([])
        mouth = next(((x, y) for qx, qy, x, y in a["next_mouth"] if (qx, qy) == (px, py)), None)
        if mouth:
            break
    (hx, hy, *_), = a["hero1"]
    assert mouth and max(abs(mouth[0] - hx), abs(mouth[1] - hy)) == 1
    a = v.turn(("move", mouth[0] - hx, mouth[1] - hy))
    assert _ev(a, "choked") and not _ev(a, "comes") and a["hero1"][0][:2] == mouth
    h0, = [h for x, y, h, _ in a["portal1"] if (x, y) == (px, py)]
    blow = dict(a["sheet"])["blow"]
    for i in range(20):
        (hx, hy, *_), = a["hero1"]
        a = v.turn(("move", px - hx, py - hy))
        v.place([])
        if _ev(a, "sealed"):
            break
        h, = [h for x, y, h, _ in a["portal1"] if (x, y) == (px, py)]
        assert h == h0 - blow * (i + 1) and _ev(a, "portal_hit")
    (seal,), = a["seal_xp"]
    assert _ev(a, "sealed") and not any((x, y) == (px, py) for x, y, *_ in a["portal1"])
    assert any(c[:3] == (px, py, seal) for c in a["cinder1"]) and i + 1 == -(-h0 // blow)


def test_vaults_shop_beside_the_start():
    """The first room's neighbour is Brannoc's shop: no monsters there; walking into him only bumps
    (he is in the way: T talks, on the page), and a deal (purchase/3, from the talk program on the
    page) takes the gold and gives the potion."""
    v = Vaults(2024)
    a = v.a
    (_, x, y), = a["npc"]
    assert all(max(abs(mx - x), abs(my - y)) > 3 for (_, _, mx, my, _, _) in a["mon1"])   # (a quiet shop)
    floor = set(a["floor"])
    for _ in range(60):
        (hx, hy, *_), = a["hero1"]
        s = _step_to(floor | {(x, y)}, (hx, hy), (x, y))
        a = v.turn(("move",) + s)
        if any(str(e) == "in_way(brannoc)" for _, e in a["event"]):
            break
    else:
        raise AssertionError("never reached the shopkeeper")
    (_, _, _, _, _, _, gold), = a["hero1"]
    pots = a["pack1"][0][0]
    a = v.turn(("wait", 0, 0), purchase=[("potion", 1, 13)])
    assert a["hero1"][0][6] == gold - 13 and a["pack1"][0][0] == pots + 1
    assert any("bought" in str(e) for _, e in a["event"])
    (_, _, _, _, _, _, gold), = a["hero1"]
    pots = a["pack1"][0][0]
    a = v.turn(("wait", 0, 0), purchase=[("blade", 1, gold + 1)])   # (more than the purse holds: no deal)
    assert a["hero1"][0][6] == gold and a["pack1"][0][0] == pots
    assert any("unpaid" in str(e) for _, e in a["event"]) and not any("bought" in str(e) for _, e in a["event"])
