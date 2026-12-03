"""Ember Vaults' light (examples/games/vaults/levels.lp: light_def ...; vaults.lp "light"): the light
each square gets, sight limited by it, the hero's torch (and the knight's shield on his back), the
wizard's Light spell (the weakest scattered), the Drowned Halls' fish, and light that goes out -
snow trodden flat, a fire beetle slain."""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("PDL_LLM", "off")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "games" / "vaults"))

import levels  # noqa: E402

STATE = {"mon": 6, "fish": 3, "trod": 2, "gear": 2, "spell_light": 1, "purchase": 3, "charge": 2, "act": 3,
         "taken": 1, "loot": 5, "cinder": 4, "pend": 1, "perk": 2, "ally": 5}


@pytest.fixture(scope="module")
def e():
    return levels.engine()


class Game:
    """One level of one seed, its state set by hand, a turn at a time."""
    def __init__(self, e, seed, depth, cls="knight"):
        self.e = e
        for p, n in STATE.items():
            e.set_facts(p, [], arity=n)
        e.set_facts("cls", [(cls,)], arity=1)
        lv = levels.level(e, seed, depth)
        self.floor = set(lv["floor"])
        self.start = lv["start"][0]
        self.rooms = {}
        for x, y, i, j in e.tuples("room_of"):
            self.rooms.setdefault((i, j), set()).add((x, y))

    def turn(self, hero, act=("wait", 0, 0), turn=10, gold=50, level=1, **facts):
        e = self.e
        for p, n in STATE.items():
            e.set_facts(p, list(facts.get(p, [])), arity=n)
        e.set_facts("act", [act], arity=3)
        e.set_facts("hero", [hero + (20, 20, level, 0, gold)], arity=7)
        e.set_facts("turn", [(turn,)], arity=1)
        e.run()
        return e

    def get(self, p):
        return set(self.e.tuples(p))


def _events(g, name):
    return [getattr(ev, "args", ()) for _, ev in g.e.tuples("event") if str(ev).split("(")[0] == name]


def test_light_limits_sight_and_a_torch_lights_its_room(e):
    """In a lit room the hero sees it whole; in a dark one, only round him."""
    g = Game(e, 3, 1)
    torch_rooms = g.get("torch_room")
    dark = [ij for ij in g.rooms if ij not in torch_rooms]
    assert torch_rooms and dark
    ci, cj = sorted(torch_rooms)[0]
    (cx, cy), = [(x, y) for i, j, x, y in g.get("center") if (i, j) == (ci, cj)]
    g.turn((cx, cy))
    lit = g.get("lit")
    assert len(lit & g.rooms[ci, cj]) > 0.6 * len(g.rooms[ci, cj])        # (the torch's room, seen - but for corners past its reach)
    di, dj = dark[0]
    (dx, dy), = [(x, y) for i, j, x, y in g.get("center") if (i, j) == (di, dj)]
    g.turn((dx, dy))
    far = [(x, y) for x, y in g.get("lit") if (x - dx) ** 2 + (y - dy) ** 2 > 6]
    lights = {(x, y) for x, y, i in g.get("light") if i >= 15}
    assert all(p in lights for p in far)                                    # (beyond his own light: only what is lit)


def test_the_hand_torch_lights_the_way_and_puts_the_knights_shield_away(e):
    g = Game(e, 3, 1)
    g.turn(g.start, purchase=[("torch", 1, 6)])
    assert ("torch", "off") in g.get("gear1")                               # (bought: the hero's for good)
    g.turn(g.start, ("torch", 0, 0), gear=[("torch", "off")])
    assert ("torch", "on") in g.get("gear1") and _events(g, "torch_up")
    g.turn(g.start, gear=[("torch", "on")])
    assert g.get("own_r") == {(5,)} and g.get("guard") == {(1,)}            # (the shield on his back: a point less)
    g.turn(g.start, ("block", 1, 0), gear=[("torch", "on")])
    assert _events(g, "shield_back") and not g.get("blocking")
    g.turn(g.start, gear=[("torch", "off")])
    assert g.get("own_r") == {(2,)} and g.get("guard") == {(2,)}
    b = Game(e, 3, 1, "barbarian")                                         # (the barbarian: her axe and a torch)
    b.turn(b.start, ("leap", 1, 0), gear=[("torch", "on")])
    assert not _events(b, "shield_back")


def test_the_light_spell_lights_the_wizard_and_scatters_the_weakest(e):
    g = Game(e, 3, 1, "wizard")
    g.turn(g.start, ("light", 0, 0), charge=[("lightning", 3), ("heal", 1), ("light", 2)])
    assert g.get("spell_light1") == {(100,)} and ("light", 1) in g.get("charge1") and _events(g, "light_cast") == [(100,)]
    sx, sy = g.start
    room = next(r for r in g.rooms.values() if g.start in r)
    near = sorted((max(abs(x - sx), abs(y - sy)), (x, y)) for x, y in room if 2 <= max(abs(x - sx), abs(y - sy)) <= 3)
    (rx, ry) = near[0][1]
    g.turn(g.start, spell_light=[(50,)], mon=[(108, "rat", rx, ry, 6, 1)], charge=[("light", 1)])
    (_, _, x, y, _, _), = g.get("mon1")
    assert max(abs(x - sx), abs(y - sy)) >= max(abs(rx - sx), abs(ry - sy))   # (frightened: it keeps away)
    assert g.get("own_r") == {(6,)}
    g.turn(g.start, mon=[(108, "rat", rx, ry, 6, 1)], charge=[("light", 1)])    # (no Light: it comes on)
    (_, _, x, y, _, _), = g.get("mon1")
    assert max(abs(x - sx), abs(y - sy)) < max(abs(rx - sx), abs(ry - sy))


def test_the_fish_swim_near_home_and_are_known_beside_the_hero(e):
    g = Game(e, 3, 4)
    g.e.set_facts("hero", [], arity=7)
    g.e.set_facts("warp", [(4,)], arity=1)
    g.e.run()                                                               # (a fresh game on the Drowned Halls: the fish spawned)
    homes = {i: (x, y) for i, x, y in g.get("fish_home")}
    fish = sorted(g.get("fish1"))
    g.e.set_facts("warp", [], arity=1)
    assert fish and {i for i, _, _ in fish} == set(homes)
    water = g.get("water_sq")
    for t in range(10, 20):
        g.turn(g.start, turn=t, fish=fish)
        fish = sorted(g.get("fish1"))
        assert all((x, y) in water and max(abs(x - homes[i][0]), abs(y - homes[i][1])) <= 3 for i, x, y in fish)
    i, x, y, beside = next((i, x, y, p) for i, x, y in fish for p in sorted(g.floor) if max(abs(p[0] - x), abs(p[1] - y)) == 1)
    g.turn(beside, fish=[(i, x, y)])
    assert (i,) in g.get("fish_beside") or g.get("fish1") != {(i, x, y)}   # (beside it - unless it swam off this turn)


def test_light_goes_out_where_snow_is_trodden_and_a_beetle_is_slain(e):
    g = Game(e, 3, 2)
    snow = sorted((x, y) for x, y, k in g.get("terrain") if k == "snow")
    sx, sy = snow[0]
    assert ("g", sx, sy) in {(str(s).split("(")[0], x, y) for s, x, y, _ in g.get("src")}
    g.turn(g.start, trod=[(sx, sy)])
    assert (sx, sy) not in {(x, y) for s, x, y, _ in g.get("src")}          # (trodden flat: no glow)
    g1 = Game(e, 3, 1)
    bx, by = next(p for p in sorted(g1.floor) if p != g1.start)
    g1.turn(g1.start, mon=[(150, "beetle", bx, by, 5, 0)])
    assert (bx, by, "beetle") in {(x, y, k) for _, x, y, k in g1.get("src")}
    g1.turn(g1.start, mon=[])
    assert not any(k == "beetle" for _, _, _, k in g1.get("src"))


def test_a_lit_room_is_seen_from_its_doorway_and_down_the_corridor(e):
    """Out of a lit room, into the corridor: the room stays in sight along the line through the
    door (it does not go dark because the hero left it)."""
    g = Game(e, 3, 1)
    torch_rooms = g.get("torch_room")
    doors = g.get("door")
    corr = g.get("corr") - set().union(*g.rooms.values())
    for (i, j) in sorted(torch_rooms):
        room = g.rooms[i, j]
        for dx, dy in sorted(doors):
            inside = [(dx + a, dy + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)) if (dx + a, dy + b) in room]
            if not inside:
                continue
            ix, iy = inside[0]
            out = (2 * dx - ix, 2 * dy - iy)                    # (a square further out, in line with the door)
            if out not in corr:
                continue
            g.turn(out)
            seen = g.get("lit") & room
            assert len(seen) >= 3, (out, len(seen))             # (the room through its door, still lit)
            return
    raise AssertionError("no corridor straight out of a lit room's door")
