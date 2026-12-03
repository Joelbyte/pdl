"""The tour's pages (examples/tour/NAME.view): each opens, draws its first scene, and answers a
representative event or two as its page would send them (pdl/web/static/view.js: every scene
relation asked). The assertions check what the scene shows, not only that it runs."""
import re
from pathlib import Path

import pytest

from pdl.web.server import Workspace

ROOT = Path(__file__).resolve().parents[1]
TOUR = ROOT / "examples" / "tour"
JS = (ROOT / "pdl" / "web" / "static" / "view.js").read_text()
SCENE = re.findall(r'"(\w+/\d+)"', JS[JS.index("const SCENE"):JS.index("const COLUMNS")])


@pytest.fixture(scope="module")
def ws():
    return Workspace([TOUR], "cpu")


class Page:
    def __init__(self, ws, name):
        self.ws, self.info, self.now = ws, ws.open_view(name), 0

    def step(self, **events):
        self.now += 50
        r = self.ws.run_session(self.info["id"], dict(events, now=[[self.now]], seed=[[7 + self.now]]), SCENE,
                                once=self.info["events"], settle=self.info["state"])
        a = r["answers"]
        self.a = {p: a.get(p, a.get(p.split("/")[0], [])) for p in SCENE}
        return self

    def rows(self, rel):
        return self.a[rel]

    def texts(self):   # (every span's text, and the status)
        out = [str(r[4]) for r in self.rows("span/5")] + [str(r[0]) for r in self.rows("status/1")]
        return " | ".join(out)

    def ids(self, rel):
        return {plain(r[0]) for r in self.rows(rel)}


def plain(v):
    if isinstance(v, dict) and "f" in v:
        return v["f"]
    if isinstance(v, dict) and "l" in v:
        return tuple(plain(x) for x in v["l"])
    if isinstance(v, dict) and "t" in v:
        return (v["t"],) + tuple(plain(x) for x in v["a"])
    return v


def t(f, *a):
    return {"t": f, "a": list(a)}


def lst(*xs):
    return {"l": list(xs), "tail": None}


def basics(p):
    assert p.rows("title/1") and p.rows("subtitle/1") and p.rows("status/1")
    assert p.rows("region/5") or p.rows("node/4") or p.rows("node/3")


def test_01_facts(ws):
    p = Page(ws, "01_facts.view").step()
    basics(p)
    brackets = {plain(r[1]) for r in p.rows("line/6") if isinstance(plain(r[1]), tuple) and plain(r[1])[0] == "pe"}
    assert len(p.rows("node/4")) == 6 and len(brackets) == 5          # (a parent fact: a bracket)
    assert p.ids("fill/1") == {"bob", "liz"} and "X = bob ; X = liz." in p.texts()
    p.step(clicked=[["queries", "q4"]])
    assert p.ids("fill/1") == {"bob", "ann", "pat"}
    p.step(slid=[["queries", "limit", 42]])
    assert p.ids("fill/1") == {"ann", "jim", "liz", "pat"} and "A < 42" in str(p.rows("button/5"))


def test_02_rules(ws):
    p = Page(ws, "02_rules.view").step()
    basics(p)
    def lit_cells():   # (the chosen rule's facts: lit squares of the grid)
        return {plain(r[1])[1:] for r in p.rows("box/6") if isinstance(plain(r[1]), tuple) and plain(r[1])[0] == "lit"}
    assert len(lit_cells()) == 4 and "sibling(X, Y) :- parent(P, X)" in p.texts()
    p.step(clicked=[["rules", "grandparent"]])
    assert lit_cells() == {("tom", "ann"), ("tom", "pat"), ("bob", "jim")} and "grandparent(tom, ann)" in p.texts()
    p.step(down=[["facts", 2.5, 0.5]])                 # (the square of row tom, column ann: that fact's join)
    assert p.ids("frame/1") == {"tom", "ann"}
    p.step(clicked=[["node", "pat"]])
    assert "mother(pat, jim)" in p.texts()


def test_03_recursion(ws):
    p = Page(ws, "03_recursion.view").step()
    basics(p)
    assert len(p.rows("edge/2")) == 6 and len(p.rows("node/4")) == 7 + 6
    assert p.ids("halo/1") == {"a", "b", "c"} and "17 path facts" in p.texts()
    p.step(clicked=[["node", "a"]])
    assert p.ids("fill/1") == {"a", "b", "c", "d", "e"} and p.ids("dim/1") == {"f", "g"}
    p.step(slid=[["rounds", "round", 2]])
    assert p.ids("fill/1") == {"b", "c"} and "after round 2: 11 path facts" in p.texts()
    p.step(clicked=[["node", t("p", "ann")]])
    assert p.ids("fill/1") == {("p", "ann"), ("p", "pat")}


def shown(p, key=lambda k: k):
    """Each point's name and, after " · ", its sublabel, as the page shows them."""
    import json
    subs = {json.dumps(r[0]): r[1] for r in p.rows("sublabel/2")}
    return {key(r[0]): f"{r[1]} · {plain(subs[json.dumps(r[0])])}" if json.dumps(r[0]) in subs else r[1]
            for r in p.rows("label/2")}


def placed(p, name="name", value="val"):
    """As shown, for pages that write each point's name and value as text/5 (name(..., X) and
    value(..., X) ids, placed clear of the lines): keyed by X."""
    names, vals = {}, {}
    for r in p.rows("text/5"):
        k = plain(r[1])
        if isinstance(k, tuple) and k[0] == name:
            names[k[1:]] = r[4]
        elif isinstance(k, tuple) and k[0] == value:
            vals[k[1:]] = r[4]
    return {k[-1]: f"{n} · {plain(vals[k])}" if k in vals else n for k, n in names.items()}


def test_04_negation(ws):
    p = Page(ws, "04_negation.view").step()
    basics(p)
    labels = placed(p, value="kind")
    assert labels["d"] == "d · dangerous" and labels["a"] == "a · safe" and labels["e"] == "e · unreachable"
    p.step(clicked=[["edges", t("e", "d", "e")]])
    labels = placed(p, value="kind")
    assert labels["e"] == "e · safe" and labels["f"] == "f · dangerous" and len(p.rows("edge/2")) == 6
    p.step(clicked=[["node", "e"]])
    assert p.ids("cursor/1") == {"e"} and p.ids("fill/1") == {"e", "f"}


def test_05_arithmetic(ws):
    p = Page(ws, "05_arithmetic.view").step()
    basics(p)
    assert "fib(30, 832040)" in p.texts() and "1071 = 2 · 462 + 147" in p.texts()
    assert len([r for r in p.rows("box/6") if r[0] == "euclid"]) == 2 + 3 + 7
    p.step(typed=[["pairs", "new", "84 36"]])
    assert "gcd = 12" in p.texts() and len([r for r in p.rows("box/6") if r[0] == "euclid"]) == 2 + 3
    p.step(slid=[["fibs", "n", 50]])
    assert "fib(50, 12586269025)" in p.texts()


def test_06_semirings(ws):
    p = Page(ws, "06_semirings.view").step()
    basics(p)
    labels = placed(p)
    assert labels["b"] == "b · 3" and labels["d"] == "d · 4"
    p.step(clicked=[["weights", t("up", "a", "c")]])
    labels = placed(p)
    assert labels["c"] == "c · 2" and labels["b"] == "b · 4"
    p.step(clicked=[["modes", "widest"]])
    labels = placed(p)
    assert labels["t"] == "t · 9"
    p.step(clicked=[["modes", "count"]])
    assert placed(p)[5] == "5 · 5"
    assert "the 5 paths from 1 to 5:" in p.texts() and "1 → 2 → 3 → 4 → 5" in p.texts()


def test_07_body_aggregates(ws):
    p = Page(ws, "07_body_aggregates.view").step()
    basics(p)
    assert placed(p)["a"] == "a · 2" and len(p.rows("edge/2")) == 5
    assert "radius(1): the least eccentricity, at c" in p.texts() and "max_load(12)" in p.texts()
    p.step(clicked=[["node", "b"]])
    assert placed(p)["d"] == "d · 4"
    p.step(clicked=[["weights", t("up", "b", "c")]])
    assert placed(p)["d"] == "d · 5"
    p.step(clicked=[["aggs", "ecc"]])
    lit = {(r[0], r[1]) for r in p.rows("edge_style/3") if r[2] == "lit"}
    assert lit == {("b", "c"), ("c", "d")}


def test_08_floats(ws):
    p = Page(ws, "08_floats.view").step()
    basics(p)
    assert "prob(win) = 0.49" in p.texts() and "s → a → b → t" in p.texts()
    p.step(clicked=[["walker", "once"]])            # (one random walk: its last state the cursor)
    assert "random walks so far: 1 " in p.texts()
    assert len([r for r in p.rows("cursor/1") if plain(r[0])[0] == "c"]) == 1
    p.step(slid=[["chain", t("branch", 1), 100]])
    assert "prob(win) = 0.58" in p.texts() and "random walks so far: 0 " in p.texts()
    p.step(clicked=[["node", t("r", "b")]])
    assert "best(s, b, 0.72" in p.texts()


def test_09_sets(ws):
    p = Page(ws, "09_sets.view").step()
    basics(p)
    assert len(p.rows("fill/1")) == 4 and "cheapest tour: 8" in p.texts()
    assert len([r for r in p.rows("line/6") if r[1] == "leg"]) == 4
    p.step(clicked=[["cliques", t("k", 2)]])
    assert len(p.rows("link/5")) >= 6
    p.step(clicked=[["hk", t("h", 13, 3)]])
    assert len([r for r in p.rows("line/6") if r[1] == "leg"]) == 2


def test_10_terms(ws):
    p = Page(ws, "10_terms.view").step()
    basics(p)
    assert len(p.rows("link/5")) == 2 and "R = [a, b, d], N = 2" in str(p.rows("link/5"))
    p.step(clicked=[["node", "a"]])
    p.step(clicked=[["node", "a"]])
    assert "visits a place twice" in p.texts()
    p.step(clicked=[["routes", lst("a", "b", "c", "d", "a")]])
    lit = {(r[0], r[1]) for r in p.rows("edge_style/3") if r[2] == "lit"}
    assert lit == {("a", "b"), ("b", "c"), ("c", "d"), ("d", "a")}



def _term(text):
    """A term's text (f(a, g(b)), numbers, atoms) as nested tuples: (functor, args...)."""
    toks = re.findall(r"[\w.]+|[(),]", text)

    def go(i):
        head, i = toks[i], i + 1
        if i < len(toks) and toks[i] == "(":
            args, i = [], i + 1
            while True:
                a, i = go(i)
                args.append(a)
                i += 1
                if toks[i - 1] == ")":
                    return (head, *args), i
        return (int(head) if head.isdigit() else head), i
    return go(0)[0]


def _removable(t):
    """Is a 0 or 1 left that the simplifier removes: a sum with 0, a product with 0 or 1?"""
    if not isinstance(t, tuple):
        return False
    if t[0] == "plus" and 0 in t[1:] or t[0] == "times" and ({0, 1} & set(t[1:])):
        return True
    return any(_removable(a) for a in t[1:])

def test_12_symbolic(ws):
    """The page restates d/3 bottom-up (a view cannot include a demand-only program): for every f
    it offers, its derivative is the program's own answer to ?- d(F, x, D). (asked of the program
    itself, on demand), and its simplification has no 0 or 1 left to remove."""
    p = Page(ws, "12_symbolic.view").step()
    basics(p)
    for e in ["e1", "e2", "e3", "e4", "e5", "e6"]:
        p.step(clicked=[["fs", e]])
        spans = {(r[0], r[1]): r[4] for r in p.rows("span/5")}
        goal = spans[("terms", 1)][3:].rstrip(".")
        want = ws.query("12_symbolic/12_symbolic.lp", None, goal)["lines"]
        assert [spans[("terms", 2)]] == want, e
        simple = _term(spans[("terms", 4)][4:].rstrip("."))
        assert not _removable(simple), (e, simple)
    p.step(clicked=[["fs", "e1"]])
    assert "S = plus(times(3, pow(x, 2)), 2)." in p.texts()
    framed = {plain(r[1]) for r in p.rows("box/6")}
    assert framed == {("a", 2), ("a", 3), ("a", 6), ("a", 7)}         # (the 1, the 0 and the 1s the simplifier removes)
    # a click on f's 2·x: its rule, its derivative, and that derivative outlined in the rules' output
    (x, y), = [(plain(r[2]), plain(r[3])) for r in p.rows("text/5") if plain(r[1]) == ("n", "f", 3)]
    p.step(down=[["f", x, y - 0.17]])
    assert "d(times(U, V), X, plus(times(DU, V), times(U, DV)))" in p.texts() and "0·x + 2·1" in p.texts()
    assert ("dsub" in {plain(r[1]) for r in p.rows("box/6")})
    p.step(clicked=[["fs", "e2"]])
    assert not any(r[0] == "node" and r[1] == 2 for r in p.rows("span/5")) and "click a node" in p.texts()

def test_13_timed(ws):
    p = Page(ws, "13_timed.view").step()
    basics(p)
    cells = p.rows("cells/5")
    assert len([c for c in cells if c[1] == "idle"]) == 6 and len([c for c in cells if c[1] == "fit"]) == 6
    # (PLATO's look, one bit a dot: each location's points a series pattern; busy and done both, one of its own)
    assert p.rows("theme/1") == [["plato1"]] and {c[4] for c in cells if c[1] == "idle"} == {"s4"}
    assert {(c[2], c[3]) for c in cells if c[1] == "both"} == {(3, 0), (4, 0), (5, 0)}
    p.step(down=[["zones", 4.5, 1.5]])
    assert p.ids("halo/1") == {"busy"}
    p.step(slid=[["plan", "a", 2]])
    assert len([c for c in p.rows("cells/5") if c[1] == "fit"]) == 1


def test_14_octagons(ws):
    p = Page(ws, "14_octagons.view").step()
    basics(p)
    split = {(c[2], c[3]) for c in p.rows("cells/5") if c[1] == "split"}
    assert split == {(x, 10 - x) for x in range(11)} and "split: 11 integer points" in p.texts()
    p.step(clicked=[["rels", "small"]])
    assert {c[2] for c in p.rows("cells/5") if c[1] == "small"} == {1, 2, 3}
    p.step(down=[["plane", 3.5, 7.5]])
    assert "moved: to (4, 6)" in p.texts() and [r for r in p.rows("line/6") if r[1] == "step"]
    p.step(clicked=[["rels", "stop"]])
    assert {(c[2], c[3]) for c in p.rows("cells/5") if c[1] == "stop"} == {(5, 5)}


def test_15_finite_domains(ws):
    p = Page(ws, "15_finite_domains.view").step()
    basics(p)
    ok = {(c[2], c[3]) for c in p.rows("cells/5") if c[1] == "ok"}
    assert len([1 for x, y in ok if x >= 20]) == 6 and "colourings(18)" in p.texts()
    assert "proper" in p.texts() and len(p.rows("color/2")) == 6
    p.step(down=[["tables", 22.5, 1.5]])              # (the last table: A = 1, B = 2)
    assert "colours of 1..6: 0, 1, 2, 0, 1, 2" in p.texts()
    p.step(clicked=[["edges", t("e1", 5)]])
    assert "colourings(6)" in p.texts() and "proper" in p.texts()
    p.step(clicked=[["edges", "restore"]])
    assert "colourings(18)" in p.texts()


def test_16_tables(ws):
    p = Page(ws, "16_tables.view").step()
    basics(p)
    assert "opt(15)" in p.rows("status/1")[0][0]
    cell = {(plain(r[1])[1], plain(r[1])[2]): r[4] for r in p.rows("text/5") if plain(r[1])[0] == "c"}
    assert cell[(4, 10)] == 15 and cell[(4, 9)] == 13
    assert {plain(r[1])[1] for r in p.rows("box/6") if r[0] == "sack" and r[1] != "cap"} == {1, 3, 4}
    p.step(down=[["grid", 7.5, 3.5]])                 # (items 1..3, weight 7: 9, by items 1 and 2)
    assert {plain(r[1])[1] for r in p.rows("box/6") if r[0] == "sack" and r[1] != "cap"} == {1, 2}
    p.step(clicked=[["items", t("wdown", 4)]])
    assert "opt(16)" in p.rows("status/1")[0][0]
    p.step(clicked=[["tabs", "ways"]])
    cell = {(plain(r[1])[1], plain(r[1])[2]): r[4] for r in p.rows("text/5") if plain(r[1])[0] == "c"}
    assert cell[(0, 0)] == 1 and sum(v for (i, w), v in cell.items() if i == 4) == 14   # (of 16 subsets, 2 exceed 10)
    p.step(clicked=[["coins", 1]])
    assert {plain(r[1])[1]: plain(r[5]) for r in p.rows("box/6") if r[0] == "coins"}[1] == 1   # (one coin of 1)


def test_17_queens(ws):
    p = Page(ws, "17_queens.view").step()
    basics(p)
    assert len(p.rows("node/4")) == 8 and "1 of 92" in p.texts()
    # (PLATO's look: each queen the figure queen; the 32 dark squares dithered)
    assert {plain(r[1]) for r in p.rows("glyph/2")} == {"queen"} and len(p.rows("cells/5")) == 32
    p.step(down=[["board", 0.5, 0.5]])
    assert "1 of 4" in p.texts()
    p.step(down=[["board", 4.5, 1.5]])
    assert "1 of 1" in p.texts() and "p(8, [0, 4, 7, 5, 2, 6, 1, 3])" in p.texts()


def test_18_puzzle(ws):
    p = Page(ws, "18_puzzle.view").step()
    basics(p)
    assert len(p.rows("node/4")) == 8 and "31 moves from solved" in p.texts()
    p.step(clicked=[["controls", "solve"]]).step(ticked=[["solve"]])
    assert "30 moves from solved" in p.texts()
    p.step(clicked=[["controls", "solved"]])
    assert "solved, in 0 moves" in p.texts()
    # (each tile a dot picture of its digit; all in their places: in inverse video)
    assert {plain(r[1]) for r in p.rows("glyph/2")} == {f"t{t}_home" for t in range(1, 9)}


def test_19_points_to(ws):
    p = Page(ws, "19_points_to.view").step()
    basics(p)
    assert "32 pt facts, 24 vpt" in p.texts()
    # (PLATO's look: each object a dot picture of its class)
    assert {plain(a)[1]: plain(g) for a, g in p.rows("glyph/2") if plain(a)[0] == "o"}["h_fac"] == "o_factory"
    # (each points-to fact a line pv(V, H) of the page's own, its head at the object's edge)
    edges = {plain(r[1])[1:] for r in p.rows("line/6") if plain(r[1])[0] == "pv"}
    assert ("x", "h_a") in edges and ("x", "h_c") not in edges and ("u", "h_c") not in edges
    p.step(clicked=[["depth", t("h", 0)]])
    edges = {plain(r[1])[1:] for r in p.rows("line/6") if plain(r[1])[0] == "pv"}
    assert ("u", "h_c") in edges and ("u", "h_a") in edges
    p.step(clicked=[["node", t("v", "x")]])
    assert "Object x = b1.get()" in str([r for r in p.rows("span/5") if r[3] == "hot"])


def test_21_adventure(ws):
    p = Page(ws, "21_adventure.view").step()
    basics(p)
    assert "you are in the hall" in p.texts() and p.rows("cells/5")
    # (PLATO's look, one bit a dot: the map a board - you a figure in the hall's middle square, the
    # vault's door a tile until it is opened, the things dot pictures)
    assert p.rows("theme/1") == [["plato1"]]
    places = lambda: {plain(r[1]): (plain(r[2]), plain(r[3])) for r in p.rows("node/4") if r[0] == "map"}
    assert places()["you"] == (5.5, 5.5) and ("bdoor", "map", 5, 3) in places()
    assert {plain(a): plain(g) for a, g in p.rows("glyph/2")}["troll"] == "a_troll"
    for cmd in ["take the rusty key", "go east", "take the sword and go west and go west",
                "attack the troll with the sword", "take the gem and go east"]:
        p.step(typed=[["cmd", "line", cmd]])
    assert "you are in the hall" in p.texts() and "Taken: the gem." in p.texts()
    assert {plain(a): plain(g) for a, g in p.rows("glyph/2")}["troll"] == "a_bones"
    p.step(typed=[["cmd", "line", "open the door with the key and go north"]])
    assert "you are in the vault" in p.texts()
    assert places()["you"] == (5.5, 1.5) and ("bdoor", "map", 5, 3) not in places()
    p.step(typed=[["cmd", "line", "put the gem in the chest"]])
    assert "you have won" in p.texts() and ["win", "burst", "chest"] in p.rows("effect/3")
    p.step(typed=[["cmd", "line", "the door take"]])
    p.step(clicked=[["game", "again"]])
    p.step(typed=[["cmd", "line", "take the gold"]])
    assert 'know the word "gold"' in p.texts()


def test_22_stages(ws):
    p = Page(ws, "22_stages.view").step()
    basics(p)
    assert len([c for c in p.rows("cells/5") if c[1] == "alive"]) == 5
    assert "the policy after sweep 20: 0 right, 1 right, 2 right, 3 right" in p.texts()
    p.step(slid=[["stages", "gen", 4]])
    alive = {(c[2], c[3]) for c in p.rows("cells/5") if c[1] == "alive"}
    assert alive == {(6, 8), (7, 6), (7, 8), (8, 7), (8, 8)}
    p.step(clicked=[["stages", "play"]]).step(ticked=[["play"]])
    assert "generation 0" in p.texts()


def test_23_interpreter(ws):
    p = Page(ws, "23_interpreter.view").step()
    basics(p)
    assert len(p.rows("layer/4")) == 13 and "x 1 · a 0 · b 0" in p.texts()
    p.step(clicked=[["progs", "naive"]])
    assert len(p.rows("layer/4")) == 42 and "cs reaches 2" in p.texts() and p.rows("style/3")
    p.step(clicked=[["progs", "peterson"]])
    assert "mutual exclusion holds" in p.texts()


def test_24_functional(ws):
    p = Page(ws, "24_functional.view").step()
    basics(p)
    assert len(p.rows("layer/4")) == 31 and "sum(1, 16) = 1496" in p.texts()
    p.step(clicked=[["funs", "fib"]]).step(slid=[["args", "a1", 25]])
    assert "fib(25) = 75025" in p.texts() and "242785" in p.texts() and len(p.rows("layer/4")) == 26
    p.step(clicked=[["node", t("c", "fib", lst(23))]])
    assert "calls it 2 times" in p.texts()
