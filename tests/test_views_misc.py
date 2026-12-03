"""The pages (views, pdl/view.py) of the order, prolog, playground and simulation (wildfire, squads, flocks) examples: each
opened as pdl web opens it, a first step and a representative event, driven as the page drives
it (pdl/web/static/view.js: every scene relation, rasters as columns), and its scene checked
against what the program means."""
import heapq
import itertools
import re
from pathlib import Path

import pytest

from pdl.web.server import Workspace

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"
JS = (ROOT / "pdl" / "web" / "static" / "view.js").read_text()
SCENE = re.findall(r'"(\w+/\d+)"', JS[JS.index("const SCENE"):JS.index("const COLUMNS")])
COLUMNS = ["cells/5", "swarm_field/5", "swarm_source/4"]


def t(name, *args):   # (a compound term, as the page sends it)
    return {"t": name, "a": list(args)}


DTYPES = {"i8": "int8", "i16": "int16", "i32": "int32", "u8": "uint8", "u16": "uint16", "f32": "float32", "f64": "float64"}


def column(c):   # (a typed column, pdl/web/server.py's col_json, as values)
    import base64
    import numpy as np
    if c["t"] == "sym":
        return [c["values"][i] for i in np.frombuffer(base64.b64decode(c["b64"]), DTYPES[c["ix"]])]
    return np.frombuffer(base64.b64decode(c["b64"]), DTYPES[c["t"]]).tolist()


def plain(v):
    if isinstance(v, dict) and "f" in v:
        return v["f"]
    if isinstance(v, dict) and "l" in v:
        return [plain(x) for x in v["l"]]
    if isinstance(v, dict) and "t" in v:
        return (v["t"], *[plain(x) for x in v["a"]])
    return v


class Page:
    def __init__(self, folder, view, sources=None):
        self.ws = Workspace([EX / folder], "cpu")
        self.info = self.ws.open_view(view, sources)
        self.now = 0

    def step(self, **events):
        self.now += 50
        r = self.ws.run_session(self.info["id"], dict(events, now=[[self.now]], seed=[[4242 + self.now]]), SCENE,
                                once=self.info["events"], settle=self.info["state"], columns=COLUMNS)
        out = {}
        for k, v in r["answers"].items():
            if isinstance(v, dict) and "columns" in v:
                v = [list(row) for row in zip(*map(column, v["columns"]))] if v["n"] else []
            out[k] = [tuple(plain(x) for x in row) for row in v]
        return out

    def tuples(self, pred):
        return self.ws.sessions[self.info["id"]]["engine"].tuples(pred)


def one(a, rel):
    (row,) = a[rel]
    return row[0]


def spans(a, panel):
    return {row[1:] for row in a.get("span", []) if row[0] == panel}


# ---------------------------------------------------------------- order: the divisors' lattice
def test_divisors_lattice():
    p = Page("algebra", "divisors.view")
    a = p.step()
    assert one(a, "title") == "THE DIVISORS OF 60" and one(a, "theme") == "plato"
    assert sorted(r[1] for r in a["layer/4"]) == [1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30, 60]
    assert len(a["edge"]) == 20 and "DISTRIBUTIVE" in one(a, "status")
    assert dict(a["label"])[12] == "12"                          # (the program's own label/2: the scene's)
    a = p.step(clicked=[["node", 4]])
    a = p.step(clicked=[["node", 6]])
    assert {r[0] for r in a["cursor"]} == {4, 6}
    assert dict(a["mark"]) == {12: "∨", 2: "∧"}                 # (lcm and gcd)
    a = p.step(slid=[["num", "n", 720]])
    assert len(a["layer/4"]) == 30 and one(a, "title") == "THE DIVISORS OF 720" and not a.get("cursor")
    a = p.step(clicked=[["num", "partitions"]])
    assert len(a["layer/4"]) == 15 and "NOT MODULAR" in one(a, "status")
    assert dict(a["label"])[("p", 0, 0, 1, 1)] == "12|34"
    a = p.step(chose=[["lens", "witness"]])
    assert sorted(m for _, m in a["mark"]) == ["X", "Y", "Z"] and len(a["pulse"]) == 2


# ---------------------------------------------------------------- prolog: route and exams
def best_tour(side, start, sites):   # (route.pl's grid and its search, in Python)
    adj = {}
    for a in range(side * side):
        for b in ([a + 1] if a % side + 1 < side else []) + ([a + side] if a // side + 1 < side else []):
            w = 1 + (a * 7 + b * 13) % 9
            adj.setdefault(a, []).append((b, w))
            adj.setdefault(b, []).append((a, w))

    def dist(s):
        d, q = {s: 0}, [(0, s)]
        while q:
            k, u = heapq.heappop(q)
            if k > d[u]:
                continue
            for v, w in adj[u]:
                if k + w < d.get(v, 1 << 30):
                    d[v] = k + w
                    heapq.heappush(q, (k + w, v))
        return d
    ds = {s: dist(s) for s in [start] + sites}
    return min(sum(ds[a][b] for a, b in zip((start,) + r, r + (start,))) for r in itertools.permutations(sites))


def test_route():
    p = Page("prolog", "route.view")
    a = p.step()
    assert one(a, "title") == "Route"
    sites = sorted(r[1][1] for r in a["node/4"] if isinstance(r[1], tuple) and r[1][0] == "s")   # (not their plates)
    assert {r[1] for r in a["glyph"]} == {"depot", "site1", "site2", "site3", "site4"}   # (dot pictures: a flag its place)
    (start,) = [n for (n,) in p.tuples("view:start")]
    total = next(r[4] for r in a["span"] if r[:2] == ("trip", 90))
    assert len(sites) == 4 and total == f"total {best_tour(12, start, sites)}"
    assert {r[1] for r in a["polyline"]} == {("leg", i) for i in range(5)}   # (one path a leg)
    a = p.step(down=[["map", 6.5, 6.5]])                                   # (a fifth site)
    total = next(r[4] for r in a["span"] if r[:2] == ("trip", 90))
    assert "5 sites" in one(a, "status") and total == f"total {best_tour(12, start, sites + [6 * 12 + 6])}"
    a = p.step(slid=[["tools", "side", 8]])                                # (a smaller grid: its own start and sites)
    sites = sorted(n for (n,) in p.tuples("view:site"))
    (start,) = [n for (n,) in p.tuples("view:start")]
    total = next(r[4] for r in a["span"] if r[:2] == ("trip", 90))
    assert one(a, "status").startswith("8×8") and total == f"total {best_tour(8, start, sites)}"


def test_route_view_is_route_pl_page():
    assert re.search(r"^%! app route\.view$", (EX / "prolog" / "route" / "route.pl").read_text(), re.M)
    assert re.search(r"^%! app exams\.view$", (EX / "prolog" / "exams" / "exams.pl").read_text(), re.M)


def test_exams():
    p = Page("prolog", "exams.view")
    a = p.step()
    slot = {r[1][1]: r[3] for r in a["node/4"] if r[1][0] == "t"}   # (a row a slot: Y)
    assert slot == {"algebra": 1, "programming": 2, "analysis": 3, "databases": 4, "physics": 5}   # (first fit)
    conflict = p.tuples("conflict")
    assert all(slot[x] != slot[y] for x, y in conflict) and not [r for r in a.get("mark", []) if r[0][0] == "t"]
    assert {r[0][1]: r[1] for r in a["mark"] if r[0][0] == "g"} == {c: str(int(s)) for c, s in slot.items()}   # (a slot a number)
    assert "5 slots, first fit" in one(a, "status")
    p.step(clicked=[["node", t("g", "physics")]])
    a = p.step(pressed=[["4"]])                                            # (physics by hand, with databases)
    assert ("t", "physics") in {r[0] for r in a["mark"]} and "broken" in one(a, "status")
    a = p.step(pressed=[["a"]])
    a = p.step(clicked=[["enrol", t("t", "dan", "physics")]])              # (dan drops physics)
    assert ("databases", "physics") not in p.tuples("conflict") and "8 conflicts" in one(a, "status")


# ---------------------------------------------------------------- simulation: wildfire, squads, flocks
def test_fire():
    p = Page("simulation", "wildfire.view")
    a = p.step()
    assert one(a, "title") == "Wildfire" and len(p.tuples("terrain")) == 64 * 64
    assert {r[1] for r in a["cells"]} >= {"grass", "forest", "water"}
    x, y = min((x, y) for x, y, k, _ in p.tuples("terrain") if k == 1 and 20 < x < 44 and 20 < y < 44)
    a = p.step(down=[["map", x + 0.5, y + 0.5]])
    assert one(a, "status").startswith("tick 0") and a["timer"] == [("fire", 120)]
    assert {(x, y)} == {(r[2], r[3]) for r in a["cells"] if r[1] == "fire"}
    for _ in range(3):
        a = p.step(ticked=[["fire"]])
    fire = {(r[2], r[3]) for r in a["cells"] if r[1] == "fire"}
    times = {(fx, fy): ft for fx, fy, ft in p.tuples("fire_time")}
    assert one(a, "status").startswith("tick 3") and fire == {c for c, ft in times.items() if ft <= 3 < ft + 3}


def test_fire_wind_tunnel_steps():
    """The wind tunnel: smoke and no heat (a sum stratum whose parts did not all fit one table
    crashed the engine on its first tick: pdl/engine.py _sum_fixpoint's combine)."""
    p = Page("simulation", "fire.view")
    p.step()
    p.step(clicked=[["scenes", "tunnel"]])
    for _ in range(3):
        a = p.step(ticked=[["loop"]])
    assert "step" in one(a, "status")


def test_fire_page_in_plato_one_bit():
    """fire.view (the lattice Boltzmann fluid) drawn with the PLATO kit, one bit a dot: heat as dots
    (at most 0.8: flames stand on it), smoke as dashes (signed, below 0), one of the two a cell and
    neither on wood; wood hatched, walls solid; a flickering flame figure on what burns."""
    p = Page("simulation", "fire.view")
    a = p.step()
    assert one(a, "theme") == "plato1" and one(a, "title") == "Fire"
    for _ in range(40):
        a = p.step(ticked=[["loop"]])
    cells = {}
    for r in a["cells"]:
        cells.setdefault(r[1], {})[(r[2], r[3])] = r[4]
    heat, smoke, wood, walls = (cells.get(k, {}) for k in ("heat", "smoke", "wood", "walls"))
    assert heat and smoke and wood
    assert all(0 < v <= 0.8 for v in heat.values()) and all(v <= 0 for v in smoke.values())
    assert not set(heat) & set(smoke) and not (set(heat) | set(smoke)) & set(wood)
    assert set(wood.values()) <= {"s2", "s6"} and set(walls.values()) == {"s0"} and len(walls) == 2 * 80
    flames = {r[1] for r in a["node/4"] if isinstance(r[1], tuple) and r[1][0] == "flame"}
    assert flames and {(i, v) for i, k, v in a["style"] if k == "fig_loop"} == {(f, "flicker") for f in flames}
    a = p.step(pressed=[["space"]])                               # (paused: the flames hold still)
    assert not [r for r in a.get("style", []) if r[1] == "fig_loop"]


def test_flow():
    p = Page("simulation", "squads.view")
    a = p.step()
    units = {r[1][1]: (r[2], r[3]) for r in a["node/4"] if r[1][0] == "u"}
    assert len(units) == 160 and len([r for r in a["node/4"] if r[1][0] == "g"]) == 4
    dist = {(s, x, y): d for s, x, y, d in p.tuples("fl:dist")}   # (flow.lp runs beside: its dist, copied in)
    squad = {u: s for u, s, _, _ in p.tuples("view:unit")}
    a = p.step(ticked=[["walk"]])
    moved = {r[1][1]: (r[2], r[3]) for r in a["node/4"] if r[1][0] == "u" and (r[2], r[3]) != units[r[1][1]]}
    assert len(moved) > 50
    for u, (x, y) in moved.items():   # (each a cell closer to its goal, by its squad's field)
        x0, y0 = units[u]
        assert abs(x - x0) + abs(y - y0) == 1
        assert dist[(squad[u], int(x), int(y))] < dist[(squad[u], int(x0), int(y0))]


def test_swarm():
    p = Page("simulation", "flocks.view")
    a = p.step()
    assert len([r for r in a["node/4"] if r[1][0] == "u"]) == 200 and "flocks" in one(a, "status")
    for _ in range(2):
        a = p.step(ticked=[["clock"]])
    near, flock = p.tuples("near"), dict(p.tuples("flock"))
    comp = {u: u for u in flock}   # (the flocks: the near graph's components, named by their least unit)
    for _ in range(len(comp)):
        for x, y in near:
            comp[x] = comp[y] = min(comp[x], comp[y])
    assert flock == comp
    cells = {u: (cx, cy) for cx, cy, u in p.tuples("at")}
    pos = {u: (x, y) for u, _, x, y, _, _ in p.tuples("view:unit")}
    assert all(cells[u] == (int(x // 2) + 1, int(y // 2) + 1) for u, (x, y) in pos.items())
    a = p.step(down=[["map", 10.0, 10.0]])                                 # (every beacon near there)
    beacons = [(r[2], r[3]) for r in a["node/4"] if r[1][0] == "b"]
    assert len(beacons) == 6 and all(abs(x - 10) <= 5.01 and abs(y - 10) <= 5.01 for x, y in beacons)


# ---------------------------------------------------------------- the playground
def test_start():
    p = Page("playground", "start.view")
    a = p.step()
    assert {(r[1], r[3]) for r in a["node/4"]} == {("ann", 0), ("bob", 1.5), ("cid", 1.5), ("dan", 3), ("eve", 3), ("fay", 4.5)}
    a = p.step(clicked=[["node", "dan"]])
    marks = {r[1][1]: r[4] for r in a["text"] if isinstance(r[1], tuple) and r[1][0] == "says"}   # (written under the names)
    assert marks == {"ann": "ancestor", "bob": "ancestor", "fay": "descendant", "eve": "cousin"}


def test_debug_me_shows_the_bugs_and_their_fix():
    p = Page("playground", "debug_me.view")
    a = p.step()

    def said(a):   # (the rules' words for each course, written in its box)
        return {r[1][1]: r[4].split(" · ") for r in a["text"] if isinstance(r[1], tuple) and r[1][0] == "said"}
    marks = said(a)
    assert marks["compilers"] == ["missing"] and "can_take/2 has 0 rows" in one(a, "status")
    a = p.step(clicked=[["node", "thesis"]])
    assert "needs itself" in said(a)["thesis"]
    text = (EX / "playground" / "02_debug_me" / "02_debug_me.lp").read_text()
    fixed = text.replace("requires(C, P), \\+ passed(S, C).", "requires(C, P), \\+ passed(S, P).") \
        .replace("needs(C, P) :- needs(C, Q), requires(P, Q).", "needs(C, P) :- needs(C, Q), requires(Q, P).")
    p = Page("playground", "debug_me.view", {"02_debug_me.lp": fixed})   # (the program as edited)
    a = p.step(clicked=[["node", "thesis"]])
    marks = said(a)
    assert marks["compilers"] == ["can take", "needed"] and "needs itself" not in str(marks)
    assert {x for (x,) in a["frame"]} == {"compilers", "datalog", "intro", "theory"}


def test_lamplight_the_plato_guides_example():
    """docs/plato.md's example (playground/03_plato): the kit's board, the light as a raster, the
    lamp and the walker as figures on it, the walker a square on at each tick of the clock."""
    p = Page("playground", "lamplight.view")
    a = p.step()
    where = {r[1]: (r[2], r[3]) for r in a["node/4"]}
    assert where["walker"] == (0.5, 0.5) and where["lamp"] == (6.5, 3.5)
    assert sum(1 for r in a["node/4"] if isinstance(r[1], tuple) and r[1][0] == "bfloor") == 70      # (the floor: 10 x 7)
    assert sum(1 for r in a["node/4"] if isinstance(r[1], tuple) and r[1][0] == "bwall") == 34       # (walls round it)
    light = {(r[2], r[3]): r[4] for r in a["cells"] if r[1] == "light"}
    assert len(light) == 70 and max(light.values()) == pytest.approx(0.8, abs=1e-6)
    a = p.step(ticked=[["walk"]])
    assert {r[1]: (r[2], r[3]) for r in a["node/4"]}["walker"] == (1.5, 0.5) and "step 1" in one(a, "status")


@pytest.mark.parametrize("folder, view", [("algebra", "divisors.view"), ("prolog", "route.view"), ("prolog", "exams.view"),
                                          ("prolog", "constraints.view"), ("prolog", "knapsack.view"), ("prolog", "maltsev.view"),
                                          ("simulation", "wildfire.view"), ("simulation", "squads.view"), ("simulation", "flocks.view"),
                                          ("playground", "start.view"), ("playground", "debug_me.view"),
                                          ("playground", "lamplight.view")])
def test_every_page_has_its_parts(folder, view):
    p = Page(folder, view)
    a = p.step()
    assert a.get("title") and a.get("subtitle") and a.get("status")
    assert a.get("node/4") or a.get("layer/4") or a.get("cells") or a.get("line")
    name = view
    progs = [f for f in (EX / folder).glob("*/*.lp") if re.search(rf"^%! app {re.escape(name)}$", f.read_text(), re.M)]
    assert progs, f"no program names {name}"
