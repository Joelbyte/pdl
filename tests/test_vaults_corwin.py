"""Ember Vaults: what flies in a straight line (vaults.lp's shared ray - the staff's bolt, lightning,
Lydia's shuriken, Corwin's spear, and the danger marks after the turn), and Corwin's things, the
rewards of Brannoc's second quest: his plate (the knight's: it stores what the raised shield stops,
and the next bash lets it out on three squares) and his spear (the barbarian's: thrown, it lands
where it stops and must be fetched; the Long and Hard throw gifts once she has it).

The game is played as the page plays it (vaults_sim.Game: the state each `:- dynamic` predicate
with a next-turn version, carried from turn to turn); the tests put the hero, the monsters and the
things where they want them."""
import sys
from pathlib import Path

GAMES = Path(__file__).resolve().parents[1] / "examples" / "games"
sys.path.insert(0, str(GAMES / "vaults"))

from vaults_sim import Game  # noqa: E402

RULES = GAMES / "vaults" / "vaults.lp"


class V:
    def __init__(self, cls, seed=2024, owns=()):
        self.g = Game(RULES, seed, cls)
        self.e = self.g.e
        self.e.set_facts("owns", [(o,) for o in owns], arity=1)
        h = self.q("hero1")[0]
        self.x, self.y = h[0], h[1]
        rooms = self.q("room_tile")
        self.room = {tuple(t) for t in rooms}
        self.x = min(t[0] for t in self.room if t[1] == self.y)   # (the start room's west edge: a row ahead)
        self.put_hero(self.x, self.y)

    def q(self, p):
        return sorted(self.e.tuples(p), key=repr)

    def put_hero(self, x, y, hp=None):
        h = self.q("hero1")[0] if self.q("hero1") else self.q("hero")[0]
        self.e.set_facts("hero", [(x, y, hp or h[3], h[3]) + tuple(h[4:])], arity=7)
        self.e.set_facts("over", [], arity=1)

    def place(self, mons):
        self.e.set_facts("mon", [(i, k, x, y, h, 1) for i, k, x, y, h in mons], arity=6)

    def turn(self, act):
        self.g.turn(act)
        return self

    def buy(self, item, qty, price, gold=500):
        """A deal with the shopkeeper this turn (purchase/3, as the page gives it), the purse filled."""
        h = self.q("hero1")[0]
        self.e.set_facts("hero", [h[:6] + (gold,)], arity=7)
        e = self.e
        e.set_facts("act", [("wait", 0, 0)], arity=3)
        e.set_facts("purchase", [(item, qty, price)], arity=3)
        e.run()
        rows = {p: sorted(e.tuples(p), key=repr) for p in ("event", "sheet")}
        e.carry({p: p + "1" for p in self.g.state})
        e.set_facts("purchase", [], arity=3)
        return rows

    def ev(self, name):
        return [e for _, e in self.q("event") if getattr(e, "functor", e) == name]

    def sheet(self):
        return dict(self.q("sheet"))

    def hp(self):
        return {m[0]: m[4] for m in self.q("mon1")}


# ---------------------------------------------------------------- the shared ray
def test_the_staff_bolt_lightning_and_the_marks_fly_as_one_ray():
    """The staff's bolt ends at its first stop (two squares at most); lightning picks the nearest
    first stop round the compass and burns its whole line; a monster's marks stop at the first
    monster in the way - one walk, ray/6 (ray1/6 after the turn)."""
    v = V("wizard")
    x, y = v.x, v.y
    v.place([(301, "ghoul", x + 2, y, 22), (302, "ghoul", x + 4, y, 22)])
    v.turn(("zap", 1, 0))
    assert v.hp() == {301: 22 - v.sheet()["zap"], 302: 22} and v.q("zap_end") == [(x + 2, y)]
    v.put_hero(x, y)
    v.place([(303, "ghoul", x + 3, y, 22)])
    v.turn(("zap", 1, 0))
    assert v.ev("zap_miss") and v.q("zap_end") == [(x + 2, y)]   # (nothing in reach: the bolt's last square)
    v.put_hero(x, y)
    v.place([(301, "rat", x + 2, y, 30), (302, "rat", x + 4, y, 30)])
    v.turn(("lightning", 0, 0))
    p = v.sheet()["bolt"]
    assert v.hp() == {301: 30 - p, 302: 30 - p}   # (through every foe on the line)
    v = V("knight")
    x, y = v.x, v.y
    seen = 0
    for k in range(4):   # (wraiths and skeletons along lines, rats in the way: wherever they end up)
        v.put_hero(x, y)
        v.place([m for m in [(301, "wraith", x + 4, y, 26), (302, "rat", x + 3, y, 30), (303, "skeleton", x + 4, y + 2, 30),
                             (304, "rat", x + 3, y + 1, 30), (305, "skeleton", x + 4, y - 2, 30)] if (m[2], m[3]) in v.room])
        v.turn(("block", 1, 0))
        bodies = {(m[2], m[3]) for m in v.q("mon1")}
        where = {m[0]: (m[2], m[3]) for m in v.q("mon1")}
        for i, X, Y in v.q("danger"):
            mx, my = where[i]
            s = max(abs(X - mx), abs(Y - my))
            ux, uy = (X - mx) // max(1, abs(X - mx)) if X != mx else 0, (Y - my) // max(1, abs(Y - my)) if Y != my else 0
            if (mx + ux * s, my + uy * s) == (X, Y):   # (a line's mark: none past a monster in the way)
                assert not any((mx + ux * j, my + uy * j) in bodies for j in range(1, s)), (i, X, Y)
                seen += s > 1
    assert seen


# ---------------------------------------------------------------- Corwin's plate
def test_corwins_plate_stores_what_the_shield_stops_and_the_bash_lets_it_out():
    """A blow on the raised shield: 1 gets through, the rest is stored in the plate (a rat: 3 - 1);
    the next bash lets it out - that much more on the foe bashed and on the squares either side of
    it round the knight - and the plate is empty again."""
    v = V("knight", owns=["corwin_plate"])
    x, y = v.x, v.y
    v.place([(301, "rat", x + 1, y, 30)])
    v.turn(("block", 1, 0))
    assert v.ev("shielded") and v.sheet()["plate"] == 2 and v.q("plate_store1") == [(2,)]
    side = [(dx, dy) for dx, dy in ((1, 1), (1, -1)) if (x + dx, y + dy) in v.room]
    v.put_hero(x, y)
    v.place([(301, "ghoul", x + 1, y, 30)] + [(310 + i, "ghoul", x + dx, y + dy, 30) for i, (dx, dy) in enumerate(side)]
            + ([(320, "ghoul", x, y + 1, 30)] if (x, y + 1) in v.room else []))
    v.turn(("bash", 1, 0))
    hp = v.hp()
    assert v.ev("plate_out") == [v.ev("plate_out")[0]] and hp[301] == 30 - 2 - 2
    assert all(hp[310 + i] == 28 for i in range(len(side))) and hp.get(320, 30) == 30   # (the arc only)
    assert v.sheet()["plate"] == 0 and not v.q("plate_store1")


def test_corwins_plate_holds_six_and_cools_when_the_shield_is_down():
    """It holds plate_cap (6) at most; a turn the shield is not raised it cools a point. Without the
    plate, nothing is stored."""
    v = V("knight", owns=["corwin_plate"])
    x, y = v.x, v.y
    v.place([(301, "ghoul", x + 1, y, 60), (302, "ghoul", x + 1, y + 1, 60)] if (x + 1, y + 1) in v.room else
            [(301, "ghoul", x + 1, y, 60), (302, "ghoul", x + 1, y - 1, 60)])
    v.turn(("block", 1, 0))
    assert len(v.ev("shielded")) == 2 and v.sheet()["plate"] == 6   # (5 + 5, held to 6)
    v.put_hero(x, y)
    v.place([])
    v.turn(("wait", 0, 0))
    assert v.sheet()["plate"] == 5
    v.turn(("block", 0, -1))
    assert v.sheet()["plate"] == 5   # (raised: it keeps)
    w = V("knight")
    w.place([(301, "rat", w.x + 1, w.y, 30)])
    w.turn(("block", 1, 0))
    assert w.ev("shielded") and "plate" not in w.sheet() and not w.q("plate_store1")


# ---------------------------------------------------------------- Corwin's spear
def test_corwins_spear_is_thrown_lands_where_it_stops_and_is_fetched():
    """Thrown, it strikes the first foe on the line (three squares) and lies under it; till it is
    fetched there is no other throw; walked over, it is in her hand again."""
    v = V("barbarian", owns=["corwin_spear"])
    x, y = v.x, v.y
    v.place([])
    S = v.turn(("wait", 0, 0)).sheet()
    v.put_hero(x, y)
    assert S["spear_reach"] == 3 and S["spear_held"] == 1
    v.place([(301, "ghoul", x + 3, y, 40)])
    v.turn(("throw", 1, 0))
    assert v.hp()[301] == 40 - S["spear"] and v.ev("spear_hit")
    d = v.q("depth1")[0][0]
    assert v.q("spear_at1") == [(d, x + 3, y)] and v.sheet()["spear_held"] == 0
    v.put_hero(x, y)
    v.place([(301, "ghoul", x + 2, y - 1, 40)] if (x + 2, y - 1) in v.room else [(301, "ghoul", x + 2, y + 1, 40)])
    v.turn(("throw", 1, 0))
    assert v.ev("spear_away") and v.hp()[301] == 40   # (on the floor: nothing to throw)
    for k in range(3):
        v.put_hero(x + k, y)
        v.place([])
        v.turn(("move", 1, 0))
    assert v.ev("spear_back") and not v.q("spear_at1") and v.sheet()["spear_held"] == 1


def test_corwins_spear_flies_its_reach_and_stops_at_a_wall():
    """Nothing in the way: it flies its reach and lies there; a wall nearer: on the last square
    before it; a wall at once: it stays in her hand (the turn passes)."""
    v = V("barbarian", owns=["corwin_spear"])
    x, y = v.x, v.y
    v.place([])
    v.turn(("throw", 1, 0))
    d = v.q("depth1")[0][0]
    assert v.ev("spear_lies") and v.q("spear_at1") == [(d, x + 3, y)]
    v = V("barbarian", owns=["corwin_spear"])
    v.place([])
    v.turn(("throw", -1, 0))   # (the room's west edge: a wall at once)
    assert v.ev("spear_wall") and not v.q("spear_at1")
    east = max(t[0] for t in v.room if t[1] == v.y)
    v.put_hero(east - 1, v.y)
    v.turn(("throw", 1, 0))
    assert v.q("spear_at1") == [(d, east, v.y)]


def test_corwins_spear_opens_the_throw_gifts_and_they_count():
    """The Long and Hard throw gifts are open to a barbarian who has the spear - not before, nor to
    another hero; Long throw: a square further, Hard throw: 2 more to the throw."""
    v = V("barbarian")
    v.turn(("wait", 0, 0))
    assert not {("far",), ("hard",)} & set(v.q("open_next"))
    v = V("barbarian", owns=["corwin_spear"])
    v.turn(("wait", 0, 0))
    assert {("far",), ("hard",)} <= set(v.q("open_next"))
    base = v.sheet()["spear"]
    v.e.set_facts("perk", [("far", 1), ("hard", 1)], arity=2)
    v.turn(("wait", 0, 0))
    S = v.sheet()
    assert S["spear_reach"] == 4 and S["spear"] == base + 2
    v.put_hero(v.x, v.y)
    v.place([(301, "ghoul", v.x + 4, v.y, 40)])
    v.turn(("throw", 1, 0))
    assert v.hp()[301] == 40 - base - 2
    k = V("knight", owns=["corwin_spear"])
    k.turn(("wait", 0, 0))
    assert not {("far",), ("hard",)} & set(k.q("open_next"))


def test_the_quest_grants_corwins_things_for_good():
    """grant(Item) for a turn: the hero owns it from then on (owns/1, carried)."""
    v = V("barbarian")
    v.e.set_facts("grant", [("corwin_spear",)], arity=1)
    v.turn(("wait", 0, 0))
    v.e.set_facts("grant", [], arity=1)
    assert v.ev("got") and ("corwin_spear",) in v.q("owns1")
    v.turn(("wait", 0, 0))
    assert ("corwin_spear",) in v.q("owns1") and v.sheet()["spear_held"] == 1


# ---------------------------------------------------------------- armour, and Brannoc's special wares
def test_each_hero_wears_armour_from_the_start():
    """The knight's chain mail (guard 2), the barbarian's hide (1), the wizard's robes (0)."""
    for cls, armour, guard in (("knight", "chain_mail", 2), ("barbarian", "hide", 1), ("wizard", "robes", 0)):
        v = V(cls)
        v.place([])
        S = v.turn(("wait", 0, 0)).sheet()
        assert S["armour"] == armour and S["guard"] == guard, cls


def test_armour_up_and_blade_fine_add_to_guard_and_blow_to_their_caps():
    """armour_up: +1 guard to the armour worn, twice at most; blade_fine: +1 to every blow, twice at
    most, past the ordinary blade - and the blow that lands is the sheet's."""
    v = V("barbarian")
    v.place([])
    S0 = v.turn(("wait", 0, 0)).sheet()
    S = dict(v.buy("armour_up", 1, 70)["sheet"])
    assert S["guard"] == S0["guard"] + 1 and S["armour_up"] == 1
    S = dict(v.buy("armour_up", 2, 140)["sheet"])
    assert S["guard"] == S0["guard"] + 2 and S["armour_up"] == 2   # (held to its cap)
    S = dict(v.buy("blade_fine", 1, 110)["sheet"])
    assert S["blow"] == S0["blow"] + 1 and S["blade_fine"] == 1
    v.put_hero(v.x, v.y)
    v.place([(301, "ghoul", v.x + 1, v.y, 60)])
    v.turn(("move", 1, 0))
    assert v.hp()[301] == 60 - S["blow"]
    k = V("knight")
    k.place([(301, "ghoul", k.x + 1, k.y, 60)])
    k.buy("armour_up", 1, 70)
    k.put_hero(k.x, k.y, hp=30)
    k.place([(301, "ghoul", k.x + 1, k.y, 60)])
    k.turn(("wait", 0, 0))
    assert [e.args[1] for e in k.ev("struck")] == [6 - 3]   # (a ghoul's 6, less the chain mail's 2 and the smith's 1)


def test_a_strong_potion_is_drunk_for_a_deep_wound():
    """One key drinks a potion: the strong one (16) when the wound is deeper than an ordinary one
    heals (8) or no ordinary one is left; else an ordinary one."""
    v = V("knight")
    v.place([])
    v.turn(("wait", 0, 0))
    v.buy("strong_potion", 2, 70)
    mx = v.q("hero1")[0][3]
    v.put_hero(v.x, v.y, hp=max(1, mx - 12))
    v.turn(("quaff", 0, 0))
    assert v.ev("quaff_strong") and v.sheet()["strong_potion"] == 1 and v.q("pack1")[0][0] == 2
    v.put_hero(v.x, v.y, hp=max(1, mx - 4))
    v.turn(("quaff", 0, 0))
    assert v.ev("quaff") and v.sheet()["strong_potion"] == 1 and v.q("pack1")[0][0] == 1
