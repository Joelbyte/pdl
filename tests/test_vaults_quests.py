"""Ember Vaults: Brannoc's two quests (vaults.lp "quests", vaults.view "quests"), played end to end.

1 the kobolds: a gang on the first level robbed his shop of one thing (rolled per game); their chief
  carries it and drops it when slain; carried back and handed over, Brannoc pays what was agreed.
2 Corwin: his brother's remains lie on the fifth level, in the room before the Ember Hall; carried up
  and handed over, the class's reward is granted.
What Brannoc's talk says arrives as qtalk(Quest, What) on a turn of waiting (the page: from
brannoc:quest_move/2); here it is given directly - the talk is not the subject. The maps are the
dice's: the tests ask where things are and walk there (vaults_walk.py's way), never by fixed keys."""
import re
from pathlib import Path

import pytest

from pdl.engine import Engine
from pdl.parser import Compound
from pdl.program import read_files
from vaults_walk import key_to, level_one, nearest, step_to

ROOT = Path(__file__).resolve().parents[1]
VAULTS = ROOT / "examples" / "games" / "vaults"
OUT = ("hero1", "event", "sheet", "mon1", "floor", "item", "qstage1", "quest1", "qitem1", "qfloor1", "stolen", "gang_mon",
       "gang_chief", "remains_at", "grant", "learn", "depth1", "again#0", "gen_violation", "gang_cell", "start_cell", "shop_cell",
       "stair_room", "portal_room", "ante_cell", "stair_xy", "start")


def carried():
    """The state the page carries from turn to turn (vaults.view's program line): {state: next}."""
    text = (VAULTS / "vaults.view").read_text()
    block = text[text.index(":- program(game"):]
    block = block[:block.index("])")]
    return dict(re.findall(r"(\w+) - (\w+1)\b", block))


class Game:
    def __init__(self, seed, cls):
        self.carry = carried()
        assert {"quest", "qitem", "qfloor"} <= set(self.carry)   # (the quests' state is carried, as all state is)
        self.e = Engine(read_files([str(VAULTS / "vaults.lp")]).text, device="cpu", unknown="error")
        for p, n in (("act", 3), ("purchase", 3), ("qtalk", 2)):
            self.e.set_facts(p, [], arity=n)
        self.e.set_facts("game", [(seed,)])
        self.e.set_facts("cls", [(cls,)], arity=1)
        self.turn(None)

    def turn(self, act=("wait", 0, 0), qtalk=()):
        e = self.e
        e.set_facts("act", [act] if act else [], arity=3)
        e.set_facts("qtalk", list(qtalk), arity=2)
        e.run()
        self.a = {p: sorted(e.tuples(p), key=repr) for p in OUT}
        e.carry(self.carry)
        if self.a["again#0"]:
            self.turn(None)
        return self.a

    def set(self, pred, rows, arity):
        self.e.set_facts(pred, rows, arity=arity)

    def events(self):
        return [ev for _, ev in self.a["event"]]

    def hero(self):
        return tuple(self.a["hero1"][0][:2])

    def walk_to(self, target, turns=200, fight=True):
        """Walk (striking whatever stands in the way) till the hero stands on target."""
        for _ in range(turns):
            if self.hero() == tuple(target):
                return True
            self.move_to(target)
        return False

    def move_to(self, target):
        """A step towards target - or, a new level reached, its gift chosen first (the game waits)."""
        if ("choosing", 1) in self.a["sheet"]:
            return self.turn(("pick", 1, 0))
        floor = {tuple(f) for f in self.a["floor"]}
        return self.turn(("move",) + step_to(floor, self.hero(), tuple(target)))

    def sturdy(self):
        """A hero who will not fall on the way (the walk is the test, not the fight: the lab weighs that)."""
        x, y, _, _, lvl, xp, g = self.a["hero1"][0]
        self.set("hero", [(x, y, 500, 500, lvl, xp, g)], 7)
        self.turn()


def stage(a, q):
    return dict(a["qstage1"])[q]


@pytest.mark.parametrize("seed", [2024, 7])
def test_the_gang_has_a_room_of_its_own_away_from_the_start_and_the_shop(seed):
    """levels.lp: require(1, gang_room) - kept; the gang: 3 or 4 kobolds, the chief with more hit
    points; no portal there; the thing they stole rolled per game."""
    g = Game(seed, "knight")
    a = g.a
    assert not a["gen_violation"]
    (gc,), (sc,), (hc,), (st,) = a["gang_cell"], a["start_cell"], a["shop_cell"], a["stair_room"]
    assert gc not in (sc, hc, st) and gc not in a["portal_room"]
    ids = {i for (i,) in a["gang_mon"]}
    gang = [m for m in a["mon1"] if m[0] in ids]
    assert 3 <= len(gang) <= 4 and all(m[1] == "kobold" for m in gang)
    (chief,), = a["gang_chief"]
    assert [m[4] for m in gang if m[0] == chief] == [22] and all(m[4] == 10 for m in gang if m[0] != chief)
    stolen = {s for (s,) in a["stolen"]}
    assert len(stolen) == 1 and stolen <= {"copper_coil", "cask_tap", "tally_book", "shop_bell", "pewter_measure"}
    assert stage(a, "kobolds") == "untold" and stage(a, "corwin") == "untold"


def test_the_stolen_thing_is_rolled_per_game():
    things = {Game(s, "knight").a["stolen"][0][0] for s in (1, 2, 3, 7, 2024, 12345)}
    assert len(things) >= 2


@pytest.mark.parametrize("cls,reward,haggled", [("knight", ("grant", "corwin_plate"), False), ("wizard", ("learn", "summon"), True),
                                                ("barbarian", ("grant", "corwin_spear"), False)])
def test_both_quests_end_to_end(cls, reward, haggled):
    """Quest 1 earns the class's gift (no coins); quest 2 earns Brannoc's friendship (the talk's),
    or - the hero haggled - the coins agreed, and no more."""
    g = Game(2024, cls)
    g.sturdy()
    (thing,), = g.a["stolen"]
    gold0 = g.a["hero1"][0][6]
    # told; handing over with nothing: nothing happens
    a = g.turn(qtalk=[("kobolds", "told")])
    assert stage(a, "kobolds") == "told" and "q_told(kobolds)" in map(str, g.events())
    a = g.turn(qtalk=[("kobolds", "handed")])
    assert any("q_nothing" in str(e) for e in g.events()) and stage(a, "kobolds") == "told" and a["hero1"][0][6] == gold0
    # the chief: walked to and struck till he falls; the thing where he fell, picked up
    (chief,), = a["gang_chief"]
    for _ in range(300):
        at = [(m[2], m[3]) for m in g.a["mon1"] if m[0] == chief]
        if not at:
            break
        g.move_to(at[0])
    else:
        raise AssertionError("never reached the chief")
    assert f"chief_fell({thing})" in map(str, g.events())
    (k, d, x, y), = g.a["qfloor1"]
    assert (k, d) == (thing, 1) and ("kobolds", "gang_slain") in g.a["quest1"]
    assert g.walk_to((x, y))
    assert g.a["qitem1"] == [(thing,)] and not g.a["qfloor1"]
    # back to the shop: handed over, the class's gift (granted that turn), no coins
    gold = g.a["hero1"][0][6]
    a = g.turn(qtalk=[("kobolds", "handed")])
    assert stage(a, "kobolds") == "done" and not a["qitem1"] and a["hero1"][0][6] == gold
    assert (reward[1],) in a[reward[0]] and ("kobolds", Compound("gift", (reward[1],))) in a["quest1"]
    assert f"q_given({thing}, {reward[1]})" in map(str, g.events())
    a = g.turn()
    assert (reward[1],) not in a[reward[0]]   # (once: the gift's own rules keep it)
    # quest 2: told; on the fifth level (set as the stairs would bring the hero there) the remains
    # lie in the room before the Ember Hall; picked up, carried up; handed over
    a = g.turn(qtalk=[("corwin", "accept")])
    assert stage(a, "corwin") == "told"
    x, y, hp, mx, lvl, xp, gold = a["hero1"][0]
    g.set("depth", [(5,)], 1)
    g.set("hero", [(0, 0, hp, mx, lvl, xp, gold)], 7)
    g.set("mon", [], 6)
    a = g.turn(None)
    (ai, aj), = a["ante_cell"]
    (rx, ry), = a["remains_at"]
    assert (922, "corwin_remains", rx, ry, 1) in a["item"] and (ai, aj) not in a["stair_room"]
    g.set("mon", [], 6)   # (the fifth level's monsters and portals out of the way: the fights are the lab's, not this test's)
    g.set("portal", [], 4)
    assert g.walk_to((rx, ry), turns=400)
    assert ("corwin_remains",) in g.a["qitem1"] and "found(corwin_remains, 1)" in map(str, g.events())
    g.turn()
    assert not any(i[0] == 922 for i in g.a["item"])   # (lifted: no longer on the floor)
    x, y, hp, mx, lvl, xp, gold = g.a["hero1"][0]
    g.set("depth", [(1,)], 1)
    g.set("hero", [(0, 0, hp, mx, lvl, xp, gold)], 7)
    a = g.turn(None)
    assert ("corwin_remains",) in a["qitem1"]   # (carried all the way)
    if haggled:   # (the talk: agreed(50) on the line the hero asked for a reward)
        a = g.turn(qtalk=[("corwin", Compound("agreed", (50,)))])
        assert ("corwin", Compound("reward", (50,))) in a["quest1"]
    gold = a["hero1"][0][6]
    a = g.turn(qtalk=[("corwin", "handed")])
    assert stage(a, "corwin") == "done" and ("corwin_remains",) not in a["qitem1"] and "q_home" in map(str, g.events())
    assert not a["grant"] and not a["learn"]   # (no thing for Corwin)
    paid = [s for q, s in a["quest1"] if q == "corwin" and str(s).startswith("paid")]
    if haggled:
        assert a["hero1"][0][6] == gold + 50 and paid == [Compound("paid", (50,))] and "q_paid(corwin, 50)" in map(str, g.events())
    else:
        assert a["hero1"][0][6] == gold and not paid
    assert not any(i[0] == 922 for i in g.a["item"])


def test_food_is_sold_in_the_shop():
    """Every food is a ware of Brannoc's: a deal (purchase/3, from the talk) puts it in the pack."""
    g = Game(2024, "knight")
    foods = sorted(f for f, *_ in g.e.tuples("food_def"))
    assert len(foods) == 10 and all((f,) in set(g.e.tuples("shop_item")) for f in foods)
    assert {f for f, _ in g.e.tuples("shop_price")} >= set(foods)
    gold = g.a["hero1"][0][6]
    before = dict(g.e.tuples("food"))
    g.e.set_facts("purchase", [("sausage", 2, 10)], arity=3)
    g.e.set_facts("act", [("wait", 0, 0)], arity=3)
    g.e.run()
    food = dict(g.e.tuples("food1"))
    assert food["sausage"] == before.get("sausage", 0) + 2 and list(g.e.tuples("hero1"))[0][6] == gold - 10


def test_the_page_colours_the_gang_and_tells_the_quest_once_told():
    """vaults.view: once Brannoc has told of the theft, the gang's kobolds are drawn in the quest
    colour (tone quest; molten: fig_tint quest), the quest's story heads "What you have learned" in
    the same colour, and the talk is given the quest's facts (gfact_now/2)."""
    from pdl.web.server import Workspace
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["span/5", "panel/3", "style/3", "gfact_now/2", "game:hpos1/2", "game:floor/2", "game:mon/6", "game:gang_mon/1",
            "game:shown_mon/6", "game:stolen/1"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[2024]]), want, once=info["events"], settle=info["state"])["answers"]
    play({})
    a = play({"pressed": [["enter"]]})
    facts = {(k, v) for k, v in a["gfact_now"]}
    (thing,), = a["game:stolen"]
    assert {("stolen", thing), ("q_kobolds", "untold"), ("q_corwin", "untold"), ("quests_done", 0)} <= facts
    assert not [r for r in a["span"] if r[0] == "journal"]
    game = ws.sessions[info["id"]]["view"]["subs"]["game"]["engine"]
    game.set_facts("quest", [("kobolds", "told")], arity=2)   # (what quest_move(kobolds, told) leaves: the talk is not the subject)
    game.set_facts("hero", [(x, y, 500, 500, lv, xp, g) for x, y, _, _, lv, xp, g in game.tuples("hero")], arity=7)   # (sturdy)
    ids = {i for (i,) in a["game:gang_mon"]}
    spawns = level_one(2024, "spawn")["spawn"]   # (where the gang was made: the page asks only for what it draws)
    for _ in range(80):
        x, y = a["game:hpos1"][0]
        floor = {tuple(f) for f in a["game:floor"]}
        gang = [(m[2], m[3]) for m in a["game:mon"] if m[0] in ids] or [(s[2], s[3]) for s in spawns if s[0] in ids]
        a = play({"pressed": [[key_to(floor, (x, y), nearest(floor, (x, y), gang))]]})
        if any(m[0] in ids for m in a["game:shown_mon"]):
            break
    seen = [m[0] for m in a["game:shown_mon"] if m[0] in ids]
    assert seen
    mons = [r for r in a["style"] if isinstance(r[0], dict) and r[0].get("t") == "m"]   # (style(m(Id), Key, Value))
    tones = {(r[0]["a"][0], r[2]) for r in mons if r[1] == "tone"}
    tints = {(r[0]["a"][0], r[2]) for r in mons if r[1] == "fig_tint"}
    assert all((i, "quest") in tones and (i, "quest") in tints for i in seen)
    assert not any(t == "quest" for i, t in tones if i not in ids)   # (only the gang)
    lines = [r for r in a["span"] if r[0] == "journal"]
    assert lines and lines[0][1] == -3 and lines[0][3] == "quest" and "Kobolds stole Brannoc's" in lines[0][4]
    assert ("journal", "What you have learned", 4) in [tuple(r) for r in a["panel"]]
    assert ("q_kobolds", "told") in {(k, v) for k, v in a["gfact_now"]}
    # both done (the gift for the thing, Corwin brought home for nothing), the special wares opened
    game.set_facts("quest", [("kobolds", "done"), ("kobolds", Compound("gift", ("corwin_plate",))), ("corwin", "done"),
                             ("shop", "unlocked")], arity=2)
    a = play({"pressed": [["."]]})
    lines = [r[4] for r in sorted((r for r in a["span"] if r[0] == "journal" and r[3] == "quest"), key=lambda r: r[1])]
    assert lines[0].startswith("Done: you gave Brannoc his") and lines[0].endswith("he gave you Corwin's armour.")
    assert "asked nothing for it" in lines[1] and lines[2] == "Brannoc trusts you now. He keeps special wares for friends."
    facts = {(k, str(v)) for k, v in a["gfact_now"]}
    assert {("q_kobolds", "done"), ("q_corwin", "done"), ("quests_done", "2"), ("q_kobolds_gift", "corwin_plate")} <= facts
    assert not any(k == "q_corwin_paid" for k, _ in facts)


def test_the_gang_does_not_come_back_once_its_chief_has_fallen():
    g = Game(2024, "knight")
    ids = {i for (i,) in g.a["gang_mon"]}
    g.set("quest", [("kobolds", "gang_slain")], 2)
    x, y, hp, mx, lvl, xp, gold = g.a["hero1"][0]
    g.set("hero", [(0, 0, hp, mx, lvl, xp, gold)], 7)
    g.set("mon", [], 6)
    a = g.turn(None)
    assert not any(m[0] in ids for m in a["mon1"])
