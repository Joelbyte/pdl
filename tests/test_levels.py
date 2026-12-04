"""Ember Vaults' levels (examples/games/vaults/levels.lp: the worlds' data; vaults.lp "the dungeon":
the rules that make them): every level whole and keeping its constraints, the same from the same
seed, made in good time, and moved by its parameters as they say."""
import os
import sys
from collections import Counter
from pathlib import Path

import pytest

os.environ.setdefault("PDL_LLM", "off")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples" / "games" / "vaults"))

import levels  # noqa: E402

SEEDS = range(12)
DEPTHS = range(1, 6)


@pytest.fixture(scope="module")
def e():
    return levels.engine()


@pytest.fixture(scope="module")
def made(e):
    return {(s, d): levels.level(e, s, d) for s in SEEDS for d in DEPTHS}


def _joined(floor, start):
    seen, q = {start}, [start]
    for c in q:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (c[0] + dx, c[1] + dy)
                if n in floor and n not in seen:
                    seen.add(n)
                    q.append(n)
    return seen


def test_every_level_is_whole_and_keeps_what_its_world_asks(made):
    for (s, d), lv in made.items():
        floor, rooms = set(lv["floor"]), set(lv["room_tile"])
        (start,) = lv["start"]
        (stair,) = lv["stair_xy"]
        assert lv["gen_violation"] == [], (s, d, lv["gen_violation"])
        assert _joined(floor, start) == floor, (s, d)          # (every square reached from the start)
        assert start in rooms and stair in rooms and start != stair
        assert len(lv["cell"]) <= 16                            # (the ids count on it)
        for _, _, x, y, _ in lv["spawn"] + lv["item"]:
            assert (x, y) in rooms, (s, d, x, y)                # (on a room's own square: shapes have corners off)
        ids = [i for i, *_ in lv["spawn"]] + [i for i, *_ in lv["item"]]
        assert len(ids) == len(set(ids)) and max(ids) < 2000
        (w, h), = lv["size"]
        assert all(0 <= x < w and 0 <= y < h for x, y in floor)


def test_the_first_level_keeps_the_shop_beside_the_start(made):
    for s in SEEDS:
        lv = made[s, 1]
        (who, bx, by), = lv["npc"]
        assert who == "brannoc" and (bx, by) in set(lv["room_tile"])
        dist = dict(((i, j), n) for i, j, n in lv["cdist"])
        assert sorted(dist.values()).count(0) == 1 and 1 in dist.values()


def test_a_level_is_the_same_from_the_same_seed_and_another_from_another(e, made):
    again = levels.level(e, 3, 2)
    assert again["floor"] == made[3, 2]["floor"] and again["spawn"] == made[3, 2]["spawn"]
    assert made[3, 2]["floor"] != made[4, 2]["floor"]


def test_each_world_is_unlike_the_one_before(made):
    """Each level its own landscape, or rooms of its own shapes: the cellars square, the forest's
    crossed, the halls pillared ..."""
    mix = {d: Counter(sh for s in SEEDS for *_, sh in made[s, d]["room_shape"]) for d in DEPTHS}
    share = {d: {k: v / sum(c.values()) for k, v in c.items()} for d, c in mix.items() if c}
    assert mix[1].most_common(1)[0][0] == "rect" and mix[4].most_common(1)[0][0] == "pillars"
    assert not mix[2]   # (the Frost Caves: caves, no rooms)
    for d in range(2, 6):
        if d - 1 not in share or d not in share:
            continue   # (another landscape altogether)
        a, b = share[d - 1], share[d]
        apart = sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b)) / 2
        assert apart > 0.2, (d, a, b)


def test_a_level_is_made_in_good_time(made):
    """(The first level of a landscape in a process also pays the engine's warm-up: about a second.)
    Under a second here (the slowest some 0.25 s on an M-series Mac); a CI runner's two shared
    cores take up to 7 times as long (1.6 s seen on GitHub's), so there the bound is 4 s."""
    limit = 4.0 if os.environ.get("CI") else 1.0
    assert max(lv["secs"] for (s, _), lv in made.items() if s > 0) < limit


def _with(e, seed, depth, *pd):
    e.set_facts("pd", list(pd), arity=3)
    try:
        return levels.level(e, seed, depth)
    finally:
        e.set_facts("pd", [], arity=3)


def test_a_depths_own_parameters_move_its_level(e):
    """pd(Key, Depth, Value): a depth's own value, before its world's and the default."""
    crossings = lambda lv: len(lv["cell"]) - len(lv["rcell"])
    assert sum(crossings(_with(e, s, 2, ("room_fill", 2, 30))) for s in range(6)) >= \
        sum(crossings(levels.level(e, s, 2)) for s in range(6)) + 4   # (crossings in place of rooms)
    for s in range(6):
        loops = _with(e, s, 1, ("loops", 1, 3), ("loop_gain", 1, 1))
        assert len(loops["link"]) - (len(loops["cell"]) - 1) == 3   # (three more ways than the tree)
        wide = _with(e, s, 5, ("room_w_min", 5, 12), ("room_w_max", 5, 12))   # (the Ember Hall: rooms)
        assert {w for *_, w, _ in wide["room"]} == {12}


def test_what_cannot_be_kept_is_reported_and_the_level_made_all_the_same(e):
    lv = _with(e, 5, 5, ("room_fill", 5, 0), ("attempts", 5, 2))   # (rooms only where a path ends: too few, too near)
    broken = {str(c) for c, in lv["gen_violation"]}
    assert broken and broken <= {"rooms_min(7)", "stairs_min_rooms(4)", "floor_share(18,45)"}, broken
    assert lv["gen_attempt"] and lv["stair_xy"] and lv["start"]
    floor = set(lv["floor"])
    assert _joined(floor, lv["start"][0]) == floor


# ---------------------------------------------------------------- the Frost Caves (depth 2): caves, ice, snow
def test_the_frost_caves_are_caves_with_ice_and_snow(made):
    for s in SEEDS:
        lv = made[s, 2]
        assert lv["here_world"] == [("frost_caves",)] and lv["gen_violation"] == []
        kinds = Counter(k for *_, k in lv["terrain"])
        assert kinds["ice"] > 0 and kinds["snow"] > 0
        floor = set(lv["floor"])
        assert all((x, y) in floor for x, y, _ in lv["terrain"])
        ground = {(x, y) for x, y, _ in lv["terrain"]}
        assert not ground & (set(lv["start"]) | set(lv["stair_xy"]) | set(lv["lyd_home"]))   # (never where one stands)
        assert not any(k == "beetle" for _, k, *_ in lv["spawn"])    # (the roster: no fire beetles in the cold)
    rooms = lambda d: sum(len(made[s, d]["room_tile"]) for s in SEEDS) / sum(len(made[s, d]["rcell"]) for s in SEEDS)
    assert rooms(2) > 1.5 * rooms(1)   # (caverns: open ground, not rooms)


class Ground:
    """The game on the Frost Caves, its ground laid by hand: the hero at H, ice and snow where a test says."""
    def __init__(self, e, seed=3, depth=2):
        self.e = e
        lv = levels.level(e, seed, depth)
        self.room = {(x, y): (i, j) for x, y, i, j in e.tuples("room_of")}
        self.floor = set(lv["floor"])
        self.monsters_gone()

    def monsters_gone(self):
        self.e.set_facts("mon", [], arity=6)

    def run(self, hero, act, turn=10, mons=(), loot=(), cinders=(), trod=()):
        e = self.e
        e.set_facts("loot", list(loot), arity=5)
        e.set_facts("cinder", list(cinders), arity=4)
        e.set_facts("trod", list(trod), arity=2)
        e.set_facts("taken", [], arity=1)
        e.set_facts("hero", [hero + (20, 20, 1, 0, 0)], arity=7)
        e.set_facts("turn", [(turn,)], arity=1)
        e.set_facts("act", [act], arity=3)
        e.set_facts("mon", list(mons), arity=6)
        e.run()
        return {p: sorted(e.tuples(p)) for p in ("hpos1", "event", "terrain", "terrain1", "acting", "trod1", "taken1", "lit", "hero1")}

    def line(self, n):
        """A row of n + 1 floor squares, left to right, away from the level's own ice and snow."""
        ground = {(x, y) for x, y, _ in self.e.tuples("terrain")}
        for x, y in sorted(self.floor):
            row = [(x + i, y) for i in range(n + 1)]
            if all(c in self.floor and c not in ground for c in row):
                return row
        raise AssertionError("no clear row")


def _events(a, name):
    return [getattr(ev, "args", ()) for _, ev in a["event"] if str(ev).split("(")[0] == name]   # (an atom: no args)


def test_ice_carries_a_step_on(e):
    g = Ground(e)
    terrain = {(x, y): k for x, y, k in e.tuples("terrain")}
    cases = 0
    for (x, y), k in sorted(terrain.items()):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            frm = (x - dx, y - dy)
            if k != "ice" or frm not in g.floor or frm in terrain or cases >= 6:
                continue
            a = g.run(frm, ("move", dx, dy))
            (hx, hy), = a["hpos1"]
            n = max(abs(hx - frm[0]), abs(hy - frm[1]))
            passed = [(frm[0] + dx * i, frm[1] + dy * i) for i in range(1, n + 1)]
            assert passed[-1] == (hx, hy) and (hx, hy) in g.floor
            assert all(terrain.get(c) == "ice" for c in passed[:-1])                 # (carried on over ice only)
            assert terrain.get((hx, hy)) != "ice" or (hx + dx, hy + dy) not in g.floor  # (stopped: off the ice, or at the rock)
            assert _events(a, "slid") == ([(n - 1,)] if n > 1 else [])
            cases += 1
    assert cases >= 3


def test_snow_holds_every_other_step_into_it(e):
    g = Ground(e)
    terrain = {(x, y): k for x, y, k in e.tuples("terrain")}
    for (x, y), k in sorted(terrain.items()):
        frm = (x - 1, y)
        if k == "snow" and frm in g.floor and frm not in terrain:
            a = g.run(frm, ("move", 1, 0), turn=11)
            assert a["hpos1"] == [frm] and _events(a, "wade") == [()]
            assert g.run(frm, ("move", 1, 0), turn=12)["hpos1"] == [(x, y)]
            return
    raise AssertionError("no snow to step into")


def _a_slide(g, terrain):
    """A step onto ice that slides on two squares or more: (from, (dx, dy), the squares crossed)."""
    for (x, y), k in sorted(terrain.items()):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            frm = (x - dx, y - dy)
            if k == "ice" and frm in g.floor and frm not in terrain:
                a = g.run(frm, ("move", dx, dy))
                (hx, hy), = a["hpos1"]
                n = max(abs(hx - frm[0]), abs(hy - frm[1]))
                if n >= 3:
                    return frm, (dx, dy), [(frm[0] + dx * i, frm[1] + dy * i) for i in range(1, n + 1)]
    raise AssertionError("no long slide")


def test_a_slide_picks_up_what_lies_on_its_way(e):
    """What lies under a slide is taken, and the cinders within reach of its squares gathered -
    not only at its end."""
    g = Ground(e)
    terrain = {(x, y): k for x, y, k in e.tuples("terrain")}
    frm, (dx, dy), crossed = _a_slide(g, terrain)
    mid = crossed[1]                                         # (passed over, not the end)
    a = g.run(frm, ("move", dx, dy), loot=[(1500, "gold", *mid, 7)], cinders=[(*crossed[0], 30, 4)])
    assert a["hpos1"] == [crossed[-1]]
    assert (1500,) in a["taken1"] and _events(a, "found")
    assert [ev for ev in _events(a, "gathered")] == [(30,)]


def test_snow_stepped_on_is_trodden_flat(e):
    g = Ground(e)
    terrain = {(x, y): k for x, y, k in e.tuples("terrain")}
    for (x, y), k in sorted(terrain.items()):
        frm = (x - 1, y)
        if k == "snow" and frm in g.floor and frm not in terrain:
            a = g.run(frm, ("move", 1, 0), turn=12)                       # (an even turn: the step is taken)
            assert a["hpos1"] == [(x, y)] and (x, y) in a["trod1"]
            assert (x, y, "snow") in a["terrain"] and (x, y, "snow") not in a["terrain1"]   # (gone after the step: the page)
            back = g.run(frm, ("move", 1, 0), turn=11, trod=[(x, y)])    # (trodden: no longer holds a step, odd turn or not)
            assert back["hpos1"] == [(x, y)] and not _events(back, "wade")
            assert (x, y, "snow") not in back["terrain"]
            return
    raise AssertionError("no snow to step into")


# ---------------------------------------------------------------- the Root Forest (depth 3): trees, undergrowth
def test_the_root_forest_has_trees_that_are_not_floor(made):
    for s in SEEDS:
        lv = made[s, 3]
        assert lv["here_world"] == [("root_forest",)] and lv["gen_violation"] == []
        floor = set(lv["floor"])
        kinds = {k: {(x, y) for x, y, kk in lv["terrain"] if kk == k} for k in ("tree", "undergrowth")}
        assert kinds["tree"] and kinds["undergrowth"]
        assert not kinds["tree"] & floor and kinds["undergrowth"] <= floor      # (trees block; undergrowth is walked through)
        assert not any(k == "beetle" for _, k, *_ in lv["spawn"])


def _behind(g, kind, terrain):
    """A row: the hero's square, then one of `kind`, then floor - all three in one glade (whose
    squares would all be seen, were nothing in the way)."""
    for (x, y), k in sorted(terrain.items()):
        h, q = (x - 1, y), (x + 1, y)
        if k == kind and h in g.floor and q in g.floor and h not in terrain and q not in terrain \
                and g.room.get(h) == g.room.get(q) is not None and (kind in ("tree", "water") or g.room.get((x, y)) == g.room[h]):
            return h, (x, y), q
    raise AssertionError(f"no {kind} between two squares of a glade")


def test_trees_and_undergrowth_hide_what_is_behind_them(e):
    g = Ground(e, seed=3, depth=3)
    terrain = {(x, y): k for x, y, k in e.tuples("terrain")}
    h, t, q = _behind(g, "tree", terrain)
    a = g.run(h, ("wait", 0, 0))
    assert q not in a["lit"]                                  # (behind the tree: unseen)
    bump = g.run(h, ("move", 1, 0))
    assert bump["hpos1"] == [h] and _events(bump, "bump")     # (no way through a tree)
    h, u, q = _behind(g, "undergrowth", terrain)
    a = g.run(h, ("wait", 0, 0))
    assert u in a["lit"] and q not in a["lit"]                 # (the thicket seen, not what is past it)


# ---------------------------------------------------------------- the Drowned Halls (depth 4): a lake, bridges, steam
def test_the_drowned_halls_are_halls_on_a_lake_joined_by_bridges(made):
    for s in SEEDS:
        lv = made[s, 4]
        assert lv["here_world"] == [("drowned_halls",)] and lv["gen_violation"] == []
        floor, rooms = set(lv["floor"]), set(lv["room_tile"])
        kind = {k: {(x, y) for x, y, kk in lv["terrain"] if kk == k} for k in ("bridge", "water", "steam")}
        assert kind["bridge"] and kind["bridge"] <= floor - rooms             # (the paths between the halls)
        assert not kind["water"] & floor and kind["steam"] <= floor           # (pools block; steam is walked through)
        assert not any(k == "ogre" and (x, y) in kind["bridge"] for _, k, x, y, _ in lv["spawn"])


def test_steam_hides_what_is_behind_it(e):
    g = Ground(e, seed=3, depth=4)
    terrain = {(x, y): k for x, y, k in e.tuples("terrain")}
    h, u, q = _behind(g, "steam", terrain)
    a = g.run(h, ("wait", 0, 0))
    assert u in a["lit"] and q not in a["lit"]


# ---------------------------------------------------------------- the Ember Hall (depth 5): lava
def test_the_ember_hall_has_lava_that_is_not_floor(made):
    for s in SEEDS:
        lv = made[s, 5]
        assert lv["here_world"] == [("ember_hall",)] and lv["gen_violation"] == []
        lava = {(x, y) for x, y, k in lv["terrain"] if k == "lava"}
        assert lava and not lava & set(lv["floor"])
        assert lv["item"] and any(k == "ember" for _, k, *_ in lv["item"])   # (the ember, still there)


def test_lava_burns_the_hero_who_ends_beside_it(e):
    g = Ground(e, seed=3, depth=5)
    lava = {(x, y) for x, y, k in e.tuples("terrain") if k == "lava"}
    near = lambda p: any((p[0] + dx, p[1] + dy) in lava for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    for x, y in sorted(g.floor):
        if near((x, y)) and (x - 1, y) in g.floor and not near((x - 1, y)):
            a = g.run((x - 1, y), ("move", 1, 0))
            assert a["hpos1"] == [(x, y)] and _events(a, "burnt") == [(1,)] and a["hero1"][0][2] == 19
            far = g.run((x - 1, y), ("wait", 0, 0))
            assert not _events(far, "burnt") and far["hero1"][0][2] == 20   # (a step away: no harm)
            return
    raise AssertionError("no floor beside lava")
