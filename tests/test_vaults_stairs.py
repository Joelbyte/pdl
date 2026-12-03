"""Ember Vaults' stairs, both ways (examples/games/vaults/vaults.lp "the stairs, either way" and "the
levels kept"; EXTENDING.md "Stairs, both ways", "Per-level state"): down from the stairs down, back
up from the way up (where the hero came down; the first level's way in has fallen in), arriving on
the level above's stairs down. A level left and returned to is as it was left: the slain stay
slain, what was taken stays taken, the map is remembered. The game is run as the page runs it (its
state carried from turn to turn, test_games.py), the levels' maps asked, not known
(tests/vaults_walk.py); the page's own check walks by query too."""
import os
import sys
from pathlib import Path

os.environ.setdefault("PDL_LLM", "off")

from pdl.engine import Engine  # noqa: E402
from pdl.program import read_files  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from vaults_walk import key_to, where  # noqa: E402

VAULTS = read_files([str(ROOT / "examples" / "games" / "vaults" / "vaults.lp")]).text
STATE = {"hero": 7, "pack": 2, "abil": 3, "mon": 6, "taken": 1, "seen": 2, "depth": 1, "turn": 1, "over": 1,
         "cinder": 4, "portal": 4, "perk": 2, "pend": 1, "charge": 2, "food": 2, "feat": 2, "loot": 5, "fallen_npc": 1,
         "trod": 2, "fish": 3, "ally": 5, "ally_gone": 2, "ally_hold": 2, "kept": 2, "came": 1}
OUT = ("hero1", "event", "mon1", "depth1", "again#0", "start", "stair_xy", "up_stairs", "seen1", "taken1", "item",
       "kept1", "floor", "shown_up_stairs", "shown_stairs", "ally_now", "ally_gone1", "pend1")


class Game:
    def __init__(self, seed=7, warp=None):
        self.e = Engine(VAULTS, device="cpu", unknown="error")
        for p, n in STATE.items():
            self.e.set_facts(p, [], arity=n)
        self.e.set_facts("game", [(seed,)])
        self.e.set_facts("cls", [], arity=1)
        self.e.set_facts("warp", [(warp,)] if warp else [], arity=1)
        self.arrivals = []
        self.turn(None)
        self.e.set_facts("warp", [], arity=1)
        while self.a["pend1"] and self.a["pend1"][0][0] > 0:   # (the gifts owed - a warped hero's - chosen first)
            self.turn(("pick", 1, 0))

    def turn(self, act):
        e = self.e
        e.set_facts("act", [act] if act else [], arity=3)
        e.set_facts("purchase", [], arity=3)
        e.run()
        self.a = {p: sorted(e.tuples(p), key=repr) for p in OUT}
        self.events = [x for _, x in self.a["event"]]
        e.carry({p: p + "1" for p in STATE})
        if self.a["again#0"]:   # (by a stair: placed by one more evaluation)
            left = self.events
            self.turn(None)
            self.events = left + self.events
        return self.a

    def hero_at(self, x, y):
        """The hero onto a square (a strong one: the tests are of the stairs, not the fights)."""
        h = self.a["hero1"][0]
        self.e.set_facts("hero", [(x, y, 60, 60, 3, 200, h[6])], arity=7)

    def down(self):
        (x, y), = self.a["stair_xy"]
        self.hero_at(x, y)
        return self.turn(("descend", 0, 0))

    def up(self):
        (x, y), = self.a["start"]
        self.hero_at(x, y)
        return self.turn(("ascend", 0, 0))

    def depth(self):
        return self.a["depth1"][0][0]

    def hero(self):
        return tuple(self.a["hero1"][0][:2])


def names(events):
    return [str(e).split("(")[0] for e in events]


def test_down_to_three_and_back_up_to_one_as_it_was_left():
    g = Game(7)
    # (on level 1: a monster slain - one of the dice's, brought beside the hero, one hit point left -
    # and a thing taken: walked onto)
    hx, hy = g.hero()
    floor = set(g.a["floor"])
    victim = g.a["mon1"][0]
    spot = next((hx + dx, hy + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if (hx + dx, hy + dy) in floor)
    others = [m for m in g.a["mon1"] if m != victim]
    g.e.set_facts("mon", others + [(victim[0], victim[1], spot[0], spot[1], 1, 1)], arity=6)
    g.turn(("move", spot[0] - hx, spot[1] - hy))
    assert "slain" in names(g.events) and victim[0] not in {m[0] for m in g.a["mon1"]}
    iid, _, ix, iy, _ = next(i for i in g.a["item"] if i[0] < 99)
    nx, ny = next((ix + dx, iy + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy) and (ix + dx, iy + dy) in floor)
    g.hero_at(nx, ny)
    g.turn(("move", ix - nx, iy - ny))
    assert (iid,) in g.a["taken1"] and "found" in names(g.events)
    seen1, mons1 = set(g.a["seen1"]), {m[0] for m in g.a["mon1"]}
    stairs1 = g.a["stair_xy"][0]
    # (down to 2: the start; the way back up is drawn there, where it is seen)
    g.down()
    assert g.depth() == 2 and g.hero() == g.a["start"][0] and "descend" in names(g.events) and "arrive" in names(g.events)
    assert g.a["up_stairs"] == g.a["start"] and g.a["shown_up_stairs"] == g.a["start"]
    seen2, mons2 = set(g.a["seen1"]), {m[0] for m in g.a["mon1"]}
    g.down()
    assert g.depth() == 3 and {r[0] for r in g.a["kept1"] if r[1] == "left"} == {1, 2}
    # (back up to 2: on its stairs down, as it was left)
    g.up()
    assert g.depth() == 2 and "ascend" in names(g.events) and "back" in names(g.events)
    assert g.hero() == g.a["stair_xy"][0] and {m[0] for m in g.a["mon1"]} == mons2 and seen2 <= set(g.a["seen1"])
    assert {r[0] for r in g.a["kept1"] if r[1] == "left"} == {1, 3}   # (2 is the hero's again; 3 kept)
    # (up to 1: the slain still slain, the thing still taken, the map remembered)
    g.up()
    assert g.depth() == 1 and g.hero() == stairs1
    assert {m[0] for m in g.a["mon1"]} == mons1 and victim[0] not in {m[0] for m in g.a["mon1"]}
    assert (iid,) in g.a["taken1"] and seen1 <= set(g.a["seen1"])
    assert not g.a["up_stairs"]   # (the first level: no way up)
    # (and down again: level 2 as left, the hero on its start)
    g.down()
    assert g.depth() == 2 and g.hero() == g.a["start"][0] and "back" in names(g.events) and "arrive" not in names(g.events)
    assert {m[0] for m in g.a["mon1"]} == mons2


def test_the_first_levels_way_in_cannot_be_taken():
    g = Game(7)
    assert g.hero() == g.a["start"][0] and not g.a["up_stairs"] and not g.a["shown_up_stairs"]
    g.turn(("ascend", 0, 0))
    assert g.depth() == 1 and "no_way_back" in names(g.events) and not g.a["again#0"]
    (hx, hy), floor = g.hero(), set(g.a["floor"])
    dx, dy = next((dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy) and (hx + dx, hy + dy) in floor)
    g.turn(("move", dx, dy))
    assert g.hero() == (hx + dx, hy + dy)
    g.turn(("ascend", 0, 0))   # (off the start: no stairs up here)
    assert g.depth() == 1 and "no_way_up" in names(g.events)


def test_up_all_four_levels_from_the_fifth():
    """Brannoc's second quest carries a body from the fifth level to his shop on the first: up every
    level, each arrival on the level above's stairs down - those levels never seen (a game begun
    on the fifth: the debug menu's warp) are made from the dice as they come."""
    g = Game(5, warp=5)
    assert g.depth() == 5
    for d in (4, 3, 2, 1):
        g.up()
        assert g.depth() == d and g.hero() == g.a["stair_xy"][0] and "back" in names(g.events)
        assert g.a["mon1"] and g.a["shown_stairs"] == g.a["stair_xy"]   # (made, the stairs down seen where the hero stands)
    for d in (2, 3, 4, 5):
        g.down()
        assert g.depth() == d and g.hero() == g.a["start"][0]


def test_the_page_goes_back_up_and_draws_the_way_up():
    """The page: on level 2 (the debug menu) the way up is drawn where the hero stands; < (or Enter
    there, or the button, Up) climbs, and the log says so."""
    from pdl.web.server import Workspace
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["span/5", "node/4", "button/5", "game:depth1/1", "game:hpos1/2", "game:floor/2", "region_overlay/1"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[5]]), want, once=info["events"], settle=info["state"])["answers"]
    play({})
    for k in "debug":
        play({"pressed": [[k]]})
    a = play({"pressed": [["2"]]})
    while a.get("region_overlay"):   # (the gifts owed, chosen)
        a = play({"pressed": [["1"]]})
    assert a["game:depth1"] == [[2]]
    up = [n for n in a["node"] if n[0] == "map" and isinstance(n[1], dict) and n[1]["t"] == "up_stairs"]
    assert up and [b[3] for b in a["button"] if b[0] == "acts" and b[2] == 6] == ["ascend"]
    a = play({"pressed": [["enter"]]})
    log = [r[4] for r in a["span"] if r[0] == "logbook"]
    assert a["game:depth1"] == [[1]] and "You take the stairs back up." in log and "You climb back to The Cellars." in log
    hero, floor = where(a)
    a = play({"pressed": [[key_to(floor, hero, next(iter(floor - {hero})))]]})
    a = play({"pressed": [["<"]]})
    log = [r[4] for r in a["span"] if r[0] == "logbook"]
    assert a["game:depth1"] == [[1]] and ("There are no stairs up here." in log or "The way you came in has fallen in behind you. There is no way back." in log)


def test_lydia_left_behind_is_there_again_and_an_ally_comes_up():
    """Lydia (the second level): left behind waiting, she is where she was when the hero comes back
    up; an ally, she climbs with the hero as she goes down with one - to part on the level above,
    beside where the hero arrives."""
    g = Game(2024)
    g.down()
    (x, y, h, m, mode), = [r[1:] for r in g.a["ally_now"] if r[0] == "lydia"]
    assert g.depth() == 2 and mode == "wait"
    g.down()
    assert g.depth() == 3 and ("lydia", "behind") in g.a["ally_gone1"] and not g.a["ally_now"]
    g.up()
    assert g.depth() == 2 and [r[1:] for r in g.a["ally_now"] if r[0] == "lydia"] == [(x, y, h, m, mode)]
    assert ("lydia", "behind") not in g.a["ally_gone1"]
    # (now an ally beside the hero on the way up: up together, and she says goodbye on level 1)
    (sx, sy), = g.a["start"]
    g.e.set_facts("ally", [("lydia", sx + 1, sy, h, "ally")], arity=5)
    g.up()
    assert g.depth() == 1 and "parting" in names(g.events)
    (lx, ly, *_, mode), = [r[1:] for r in g.a["ally_now"] if r[0] == "lydia"]
    hx, hy = g.hero()
    assert mode == "part" and (hx, hy) == g.a["stair_xy"][0] and max(abs(lx - hx), abs(ly - hy)) == 1
