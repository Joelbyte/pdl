"""The pages of examples/lp (NAME.view beside each program, pdl/view.py; drawn by
pdl/web/static/view.js): every program names its view, every view opens, its first step draws
what the program is about, and an event or two change it as they should. The steps are run as
the page runs them (Workspace.run_session with the view's state and events), on the CPU.

The programs the tour teaches have their pages there (examples/tour, tests/test_views_tour.py);
these are the rest. walk needs a constraint domain other than dbm (fd): a view's engine takes
the domain of the program it includes."""
import re
from pathlib import Path

import pytest

from pdl.web.server import Workspace
from example_dirs import mains

ROOT = Path(__file__).resolve().parents[1]
LP = ROOT / "examples" / "lp"
JS = (ROOT / "pdl" / "web" / "static" / "view.js").read_text()
SCENE = re.findall(r'"(\w+/\d+)"', JS[JS.index("const SCENE"):JS.index("const COLUMNS")])
PROGRAMS = sorted(Path(m).parent.name for m in mains(LP))   # (each an example: lp/NAME/NAME.lp)


def plain(v):
    """An answer's value as Python: floats ({"f": x}) as floats, terms as (name, args...)."""
    if isinstance(v, dict) and "f" in v:
        return v["f"]
    if isinstance(v, dict) and "t" in v:
        return (v["t"], *map(plain, v["a"]))
    if isinstance(v, list):
        return [plain(x) for x in v]
    return v


@pytest.fixture(scope="module")
def ws():
    return Workspace([LP], "cpu")


def open_view(ws, name, monkeypatch=None):
    return ws.open_view(f"{name}/{name}.view")


class Page:
    def __init__(self, ws, name, monkeypatch):
        self.ws, self.info, self.now = ws, open_view(ws, name, monkeypatch), 0
        self.a = self.step()

    def step(self, **events):
        self.now += 100
        r = self.ws.run_session(self.info["id"], dict(events, seed=[[12345 + self.now]], now=[[self.now]]), SCENE,
                                once=self.info["events"], settle=self.info["state"])
        self.a = {k: plain(v) for k, v in r["answers"].items()}
        return self.a

    def rows(self, rel):
        return [tuple(r) for r in self.a.get(rel, [])]

    def one(self, rel):
        rows = self.rows(rel)
        assert len(rows) == 1, (rel, rows)
        return rows[0][0]

    def of(self, rel, key):   # {first column: second} for label/2, color/2 ...
        return dict((r[0], r[1]) for r in self.rows(rel))[key]

    def shown(self, key):   # a point's name and, after " · ", its sublabel (as the page shows them)
        name = self.of("label", key)
        subs = dict((r[0], r[1]) for r in self.rows("sublabel"))
        return f"{name} · {plain(subs[key])}" if key in subs else str(name)

    def set(self, rel):
        return {r[0] if len(r) == 1 else r for r in self.rows(rel)}

    def spans(self, panel):
        return [r[4] for r in self.rows("span") if r[0] == panel]


@pytest.mark.parametrize("name", PROGRAMS)
def test_every_program_names_its_view(name):
    assert f"%! app {name}.view" in (LP / name / f"{name}.lp").read_text().splitlines()
    assert (LP / name / f"{name}.view").exists()


@pytest.mark.parametrize("name", PROGRAMS)
def test_every_view_opens_with_a_page(ws, name, monkeypatch):
    p = Page(ws, name, monkeypatch)
    assert p.one("title") and p.one("subtitle") and p.one("status")
    assert p.rows("node/3") or p.rows("node/4") or p.rows("box") or p.rows("cells") or p.rows("line")


def test_a_view_takes_its_programs_domain(ws):
    info = ws.open_view("walk.view")   # (walk.lp: fd)
    assert ws.sessions[info["id"]]["engine"].dom.name == "fd"
    ws.run_session(info["id"], {"seed": [[1]], "now": [[0]]}, ["title/1"], once=info["events"], settle=info["state"])


def test_critical(ws, monkeypatch):
    p = Page(ws, "critical", monkeypatch)
    assert "makespan 11 · critical: design → build → test → ship" in p.one("status")
    p.step(slid=[["tasks", "docs", 8]])
    assert "makespan 12 · critical: design → docs → ship" in p.one("status")


def test_delivery(ws, monkeypatch):
    p = Page(ws, "delivery", monkeypatch)
    assert p.of("mark", "c") == "!" and p.shown("c") == "c · 6 · 3 routes"   # (late: hollow, a "!" in it)
    assert ("van", 0) in {r[1] for r in p.rows("node/4")}                  # (the van, a figure, at the depot)
    p.step(slid=[["roads", {"t": "r", "a": ["b", "c"]}, 1]])
    assert "c" in p.set("fill") and not any(r[0] == "c" for r in p.rows("mark"))   # (in time: a lit disc)
    p.step(clicked=[["node", "c"]])
    p.step(ticked=[["van"]])
    assert p.rows("timer") and ("van", 1) in {r[1] for r in p.rows("node/4")}   # (on its way to c, a road a tick)


def test_knapsack(ws, monkeypatch):
    p = Page(ws, "knapsack", monkeypatch)
    assert p.one("status").startswith("best value 90")
    assert {r[1] for r in p.rows("tag") if r[3] == "in"} == {2, 4}
    p.step(slid=[["sack", "cap", 14]])
    assert p.one("status").startswith("best value 120")


def test_tsp(ws, monkeypatch):
    p = Page(ws, "tsp", monkeypatch)
    assert p.one("status").startswith("shortest tour 10") and "0 → 3 → 2 → 1 → 0" in p.spans("facts")
    p.step(down=[["map", 500, 100]])
    towns = [r for r in p.rows("node/4") if isinstance(r[1], int)]   # (each on a dark plate: box plate(C), its number on it)
    assert len(towns) == 5 and "5 cities, 24 Hamiltonian paths" in p.one("status")
    assert {(0, "home"), (4, "town")} <= set(p.rows("glyph"))   # (the towns as dot pictures)


def test_walk(ws, monkeypatch):
    p = Page(ws, "walk", monkeypatch)
    assert len([r for r in p.rows("box") if r[1][0] == "bar"]) == 10   # (1 + 2 + 3 + 4 positions)
    p.step(ticked=[["play"]])
    assert p.one("status").startswith("time 1 · mean position 0.5")
    p.step(clicked=[["steps", "more"]])
    assert ("time", 1, 3, "shown", 0, 4, 1) in p.rows("range")
