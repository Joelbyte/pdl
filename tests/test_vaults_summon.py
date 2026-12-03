"""The wizard's Summon (examples/games/vaults/vaults.lp "the Summon spell", on "the companions"):
learnt from Brannoc (learn/1, learnt/1), cast it calls one of five creatures - the dice choose, the
stronger the rarer - which fights beside the hero on its own, as Lydia does, for 200 turns: the
ember imp darts in and out, the stone hound guards the wizard's side, the bone archer keeps its
distance and shoots, the frost wisp chills, the moss troll wades into the strongest. Talking to one
(the page): a few words, and it does what it is told.

The game is run as the page runs it (its state carried from turn to turn), as
test_vaults_lydia.py does; the summoned creature forced (summon_force/1) where a test is of one."""
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("PDL_LLM", "off")

from pdl.engine import Engine  # noqa: E402
from pdl.program import read_files  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GAMES = ROOT / "examples" / "games"

STATE = {"hero": 7, "pack": 2, "abil": 3, "mon": 6, "taken": 1, "seen": 2, "depth": 1, "turn": 1, "over": 1,
         "cinder": 4, "portal": 4, "perk": 2, "pend": 1, "charge": 2, "food": 2, "feat": 2,
         "ally": 5, "ally_star": 3, "ally_cool": 2, "ally_gone": 2, "ally_hold": 2, "ally_stay": 2, "learnt": 1, "chill": 2}
OUT = ("hero1", "event", "mon1", "floor", "room_tile", "start", "stairs", "npc", "ally_now", "ally_stay1", "ally1", "chill1",
       "again#0", "depth1", "portal_at", "stair_xy", "terrain", "room_of", "charge1", "learnt1", "spell_left", "s_span")
SUMMONS = ("ember_imp", "stone_hound", "bone_archer", "frost_wisp", "moss_troll")


class Vaults:
    def __init__(self, seed=2024, cls="wizard"):
        self.e = Engine(read_files([str(GAMES / "vaults" / "vaults.lp")]).text, device="cpu", unknown="error")
        for p, n in STATE.items():
            self.e.set_facts(p, [], arity=n)
        self.e.set_facts("game", [(seed,)])
        self.e.set_facts("cls", [(cls,)], arity=1)
        self.force(None)
        self.turn(None)

    def force(self, kind):
        self.e.set_facts("summon_force", [(kind,)] if kind else [], arity=1)

    def turn(self, act, order=(), learn=()):
        e = self.e
        e.set_facts("act", [act] if act else [], arity=3)
        e.set_facts("order", list(order), arity=2)
        e.set_facts("learn", [(s,) for s in learn], arity=1)
        e.set_facts("purchase", [], arity=3)
        e.run()
        self.a = {p: sorted(e.tuples(p), key=repr) for p in OUT}
        e.carry({p: p + "1" for p in STATE})
        if self.a["again#0"]:
            self.turn(None)
        return self.a

    def set(self, p, rows):
        self.e.set_facts(p, rows, arity=STATE[p])

    def hero_at(self, x, y, hp=30):
        h = self.a["hero1"][0]
        self.set("hero", [(x, y, hp, 30, 3, 200, h[6])])

    def spot(self):
        """A room's square with room round it (a square left, seven right, the rows above and below),
        no portal, no stairs, plain ground - asked of the level, not known."""
        rt = set(self.a["room_tile"]) - set(self.a["portal_at"]) - set(self.a["stair_xy"]) - {(x, y) for x, y, _ in self.a["terrain"]}
        room = {(x, y): (i, j) for x, y, i, j in self.a["room_of"]}
        for x, y in sorted(rt, key=lambda c: (c[1], c[0])):
            if all((x + dx, y + dy) in rt and room[x + dx, y + dy] == room[x, y] for dx in range(-1, 8) for dy in (-1, 0, 1)):
                self.P = (x, y)
                return
        raise AssertionError("no room to stage a fight in")

    def at(self, dx, dy=0):
        return (self.P[0] + dx, self.P[1] + dy)

    def summon(self, kind, dx=1, dy=0, hp=None, stay=200, mode="ally"):
        """The creature placed (as if summoned before), the monsters as given."""
        hp = hp if hp is not None else dict((w, m) for w, m in MAXES)[kind]
        self.set("ally", [(kind,) + self.at(dx, dy) + (hp, mode)])
        self.set("ally_stay", [(kind, stay)])

    def mons(self, *ms):
        self.e.set_facts("mon", [tuple(m) for m in ms], arity=6)

    def it(self):
        """The summoned one after the turn: (kind, x, y, hp, max, mode), or None."""
        rows = [r for r in self.a["ally_now"] if r[0] in SUMMONS]
        return rows[0] if rows else None


MAXES = (("ember_imp", 8), ("stone_hound", 28), ("bone_archer", 12), ("frost_wisp", 14), ("moss_troll", 40))


def ev(a, name):
    return [e for _, e in a["event"] if str(e).split("(")[0] == name]


@pytest.fixture(scope="module")
def base():
    v = Vaults()
    v.spot()
    return v


@pytest.fixture
def v(base):
    """A wizard on the first level, staged in a room: no monsters, Summon learnt, one use."""
    for p, n in STATE.items():
        if p.startswith("ally") or p in ("chill",):
            base.e.set_facts(p, [], arity=n)
    base.set("learnt", [("summon",)])
    base.set("charge", [("lightning", 3), ("heal", 1), ("light", 2), ("summon", 1)])
    base.mons()
    base.force(None)
    base.hero_at(*base.at(0))
    base.set("turn", [(100,)])
    return base


# ---------------------------------------------------------------- learnt, and cast
def test_summon_is_learnt_from_brannoc_by_a_wizard_only():
    w = Vaults(cls="wizard")
    assert ("summon",) not in [(s,) for s, *_ in w.a["spell_left"]]
    a = w.turn(("wait", 0, 0), learn=["summon"])
    assert ev(a, "learnt") and a["learnt1"] == [("summon",)] and ("summon", 1) in a["charge1"]
    a = w.turn(("wait", 0, 0))
    assert a["learnt1"] == [("summon",)] and ("summon", 1, 1) in a["spell_left"]   # (kept; once between rests)
    k = Vaults(cls="knight")
    a = k.turn(("wait", 0, 0), learn=["summon"])
    assert not ev(a, "learnt") and a["learnt1"] == []


def test_the_dice_choose_and_the_stronger_are_rarer(v):
    spans = {w: hi - lo for w, lo, hi in v.a["s_span"]}
    assert set(spans) == set(SUMMONS) and sum(spans.values()) == 100
    assert spans["ember_imp"] > spans["stone_hound"] > spans["bone_archer"] > spans["frost_wisp"] > spans["moss_troll"]
    a = v.turn(("summon", 0, 0))
    (kind,) = [e.args[0] for e in ev(a, "summoned")]
    it = v.it()
    assert it[0] == kind and max(abs(it[1] - v.P[0]), abs(it[2] - v.P[1])) == 1 and it[3] == it[4] and it[5] == "ally"
    assert a["ally_stay1"] == [(kind, 200)] and ("summon", 0) in a["charge1"]
    a = v.turn(("wait", 0, 0))
    assert any(n == kind for n, *_ in a["npc"])


def test_one_at_a_time_and_the_use_is_kept(v):
    v.summon("stone_hound")
    a = v.turn(("summon", 0, 0))
    assert ev(a, "summon_busy") and ("summon", 1) in a["charge1"] and v.it()[0] == "stone_hound"


# ---------------------------------------------------------------- its time, its end
def test_after_two_hundred_turns_it_goes_back(v):
    v.summon("frost_wisp", stay=2)
    a = v.turn(("wait", 0, 0))
    assert v.it()[0] == "frost_wisp" and a["ally_stay1"] == [("frost_wisp", 1)]
    a = v.turn(("wait", 0, 0))
    assert ev(a, "s_leaves") and v.it() is None
    a = v.turn(("wait", 0, 0))
    assert not any(n == "frost_wisp" for n, *_ in a["npc"])


def test_the_monsters_strike_it_and_slain_it_is_gone(v):
    v.summon("ember_imp", hp=2)
    v.hero_at(*v.at(-3))
    v.mons((230, "ghoul", *v.at(2), 22, 1))   # (beside the imp, not the hero)
    a = v.turn(("wait", 0, 0))
    assert ev(a, "s_struck") or ev(a, "s_fell")
    if not ev(a, "s_fell"):
        a = v.turn(("wait", 0, 0))
    assert ev(a, "s_fell") and v.it() is None


def test_walking_into_it_changes_places(v):
    v.summon("moss_troll")
    a = v.turn(("move", 1, 0))
    assert ev(a, "s_swap") and a["hero1"][0][:2] == v.at(1) and v.it()[1:3] == v.at(0)


def test_it_follows_down_the_stairs_and_its_turns_go_on():
    v = Vaults()   # (its own: the others' level stays the first)
    v.spot()
    v.set("learnt", [("summon",)])
    v.summon("bone_archer", stay=150)
    (sx, sy), = v.a["stairs"]
    v.hero_at(sx, sy)
    v.set("ally", [("bone_archer", sx - 1, sy, 12, "ally")] if (sx - 1, sy) in set(v.a["floor"]) else [("bone_archer", sx, sy - 1, 12, "ally")])
    a = v.turn(("descend", 0, 0))
    assert a["depth1"] == [(2,)]
    it = v.it()
    (hx, hy, *_), = a["hero1"]
    assert it[0] == "bone_archer" and max(abs(it[1] - hx), abs(it[2] - hy)) == 1 and a["ally_stay1"] == [("bone_archer", 150)]
    a = v.turn(("wait", 0, 0))
    assert a["ally_stay1"] == [("bone_archer", 149)]


def test_told_to_wait_it_stays_and_told_to_go_it_goes(v):
    v.summon("stone_hound")
    a = v.turn(("wait", 0, 0), order=[("stone_hound", "hold")])
    assert ev(a, "s_hold") and v.it()[5] == "stay"
    for _ in range(3):
        a = v.turn(("move", -1, 0))
    assert v.it()[1:3] == v.at(1)   # (it stays; the hound would follow at once)
    a = v.turn(("wait", 0, 0), order=[("stone_hound", "follow")])
    assert ev(a, "s_follow") and v.it()[5] == "ally" and v.it()[1:3] != v.at(1)
    a = v.turn(("wait", 0, 0), order=[("stone_hound", "dismiss")])
    assert ev(a, "s_dismissed") and v.it() is None


# ---------------------------------------------------------------- the five, each its way
def test_the_imp_darts_in_bites_and_darts_back_out(v):
    v.summon("ember_imp", dx=1)
    v.mons((208, "rat", *v.at(3), 6, 1))   # (two squares off: a step in, and a bite in the same move)
    a = v.turn(("wait", 0, 0))
    it = v.it()
    assert [e.args for e in ev(a, "s_hit")] == [("ember_imp", "rat", 2)] and max(abs(it[1] - v.at(3)[0]), abs(it[2] - v.at(3)[1])) == 1
    (_, _, rx, ry, _, _), = [m for m in a["mon1"] if m[0] == 208]
    a = v.turn(("wait", 0, 0))   # (the next: out again, to a square the rat does not reach)
    it = v.it()
    assert not ev(a, "s_hit") and max(abs(it[1] - rx), abs(it[2] - ry)) >= 2


def test_the_hound_bites_what_comes_beside_and_keeps_to_the_wizards_side(v):
    v.summon("stone_hound", dx=1)
    v.mons((208, "rat", *v.at(2, 1), 6, 1))
    a = v.turn(("wait", 0, 0))
    assert [e.args for e in ev(a, "s_hit")] == [("stone_hound", "rat", 3)]
    v.mons()
    for _ in range(4):   # (the wizard walks off: the hound stays at heel, a square off)
        a = v.turn(("move", 1, 0) if (v.a["hero1"][0][0] + 1, v.a["hero1"][0][1]) in set(v.a["floor"]) else ("wait", 0, 0))
    (hx, hy, *_), = a["hero1"]
    it = v.it()
    assert max(abs(it[1] - hx), abs(it[2] - hy)) <= 2


def test_the_archer_shoots_from_afar_and_steps_back_from_a_foe_beside(v):
    v.summon("bone_archer", dx=1)
    v.hero_at(*v.at(0))
    v.mons((208, "rat", *v.at(4), 6, 1))   # (three squares off along the row)
    a = v.turn(("wait", 0, 0))
    assert [e.args for e in ev(a, "s_hit")] == [("bone_archer", "rat", 3)] and v.it()[1:3] == v.at(1)
    v.summon("bone_archer", dx=3)
    v.mons((208, "rat", *v.at(4), 6, 1))   # (beside it: back first)
    a = v.turn(("wait", 0, 0))
    it = v.it()
    assert not ev(a, "s_hit") and it[1:3] != v.at(3) and max(abs(it[1] - v.at(4)[0]), abs(it[2] - v.at(4)[1])) >= 2


def test_the_wisp_chills_a_foe_and_it_acts_every_other_turn(v):
    v.summon("frost_wisp", dx=1)
    v.hero_at(*v.at(-2))
    v.mons((208, "kobold", *v.at(2), 10, 1))
    a = v.turn(("wait", 0, 0))
    assert [e.args for e in ev(a, "s_hit")] == [("frost_wisp", "kobold", 2)] and a["chill1"] == [(208, 6)]
    v.summon("frost_wisp", dx=-5)   # (out of its way: the kobold alone, chilled)
    v.mons((208, "kobold", *v.at(5), 9, 1))
    moved = []
    for _ in range(4):
        a = v.turn(("wait", 0, 0))
        moved.append([m[2:4] for m in a["mon1"] if m[0] == 208][0])
    steps = [i for i in range(1, 4) if moved[i] != moved[i - 1]]
    assert len(steps) <= 2 and a["chill1"][0][1] == 2   # (every other turn, at most)


def test_the_troll_clubs_the_strongest_and_wades_in_slowly(v):
    v.summon("moss_troll", dx=1)
    v.hero_at(*v.at(-3))
    v.mons((208, "rat", *v.at(2), 6, 1), (230, "ghoul", *v.at(2, 1), 22, 1))
    a = v.turn(("wait", 0, 0))
    assert [e.args for e in ev(a, "s_hit")] == [("moss_troll", "ghoul", 6)]
    v.summon("moss_troll", dx=1)
    v.mons((230, "ghoul", *v.at(6), 22, 1))
    seen = []
    for _ in range(4):
        a = v.turn(("wait", 0, 0))
        seen.append(v.it()[1:3])
    moves = sum(1 for i in range(1, 4) if seen[i] != seen[i - 1])
    assert moves <= 2   # (a step one turn in two)


# ---------------------------------------------------------------- talking to it (the page)
def test_talking_to_a_summoned_creature_it_says_little_and_obeys():
    from pdl.web.server import Workspace
    ws = Workspace([GAMES], "cpu")
    info = ws.open_view("vaults/vaults.view")
    play = lambda e: ws.run_session(info["id"], dict(e, seed=[[2024]]), ["span/5", "panel/3", "slide/7", "talking/1", "chat/3"],
                                    once=info["events"], settle=info["state"])["answers"]
    play({})
    play({"pressed": [["2"]]})
    play({"pressed": [["enter"]]})
    g = ws.sessions[info["id"]]["view"]["subs"]["game"]["engine"]
    g.set_facts("learnt", [("summon",)], arity=1)
    g.set_facts("summon_force", [("stone_hound",)], arity=1)
    g.set_facts("charge", sorted(set(g.tuples("charge")) | {("summon", 1)}), arity=2)
    g.set_facts("mon", [], arity=6)
    a = play({"pressed": [["f"]]})
    assert ["heroes", 21, 1, "ok", "Stone hound 28 / 28 · 200 turns left"] in a["span"]
    a = play({"pressed": [["t"]]})
    assert a.get("talking") == [["stone_hound"]] and ["talkbox", "Stone hound  ·  neutral", 0] in a["panel"]
    assert any(r[0] == "talkface" and r[6] == "slide_stone_hound.png" for r in a["slide"])
    said = {}
    for line in ("hello there", "wait here", "go away"):
        play({"typed": [["talkbox", "say", {"s": line}]]})
        a = play({})
        said[line] = max(a["chat"], key=lambda c: c[0])
    assert said["wait here"][2] in ("(it sits, still as a statue)", "Grr.") and said["go away"][1] == "him"
    assert ("stone_hound", "stay") in [(w, m) for w, *_, m in g.tuples("ally_now")] or not g.tuples("ally_now")
    assert not [w for w, *_ in g.tuples("ally_now") if w == "stone_hound"]   # (sent back: gone)
