"""The examples' pages (NAME.view: a page as rules, pdl/view.py) driven as the page drives them
- the same requests view.js sends (every scene relation, rasters as columns, only what
changed), a scenario of what a user does for each - and timed on the server:

  open      the view compiled and opened (its programs beside built; their first run comes
            with the first step)
  per kind of step: the median and the slowest time (ms) of a whole step (the view's runs
            until its state settles, the programs beside it, the scene read), the runs it
            took, and the answer's size as JSON (what goes to the page)

A step should take well under 100 ms to feel immediate; a timer's step should fit in its
period (a tick of 40 ms: 25 steps a second) or the page slows to what the server keeps up with.

  Besides the examples, synthetic views (rasterN: N cells, one lit a step; graphN: N labelled
points in a ring, one moved a step) show how a step's cost grows with the scene.

    python bench/bench_views.py [--only life fire raster10000] [--device cpu] [--repeat 20]

(--only: printed; a whole run writes bench/results_views.md)

Writes bench/results_views.md.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
EX = ROOT / "examples"

JS = (ROOT / "pdl" / "web" / "static" / "view.js").read_text()
SCENE = re.findall(r'"(\w+/\d+)"', JS[JS.index("const SCENE"):JS.index("const COLUMNS")])
COLUMNS = re.findall(r'"(\w+/\d+)"', JS[JS.index("const COLUMNS"):JS.index("\n", JS.index("const COLUMNS"))])


def node(t, *a):
    return {"t": t, "a": list(a)}


# each view: its folder, its file, and its scenario - (kind, events) steps, `repeat` times the
# repeated ones (a timer's ticks, a drag)
def scenarios(n):
    tick = lambda name: ("tick", {"ticked": [[name]]})
    return {
        "post": ("algebra", "post.view", [("boot", {})] + [
            ("click", {"clicked": [["node", x]]}) for x in ["d2", "i2", "top", "bot"] * (n // 4 or 1)] + [
            ("mode", {"clicked": [["modes", m]]}) for m in ["chom", "incl", "post"]]),
        "vaults": ("games", "vaults.view", [("boot", {}), ("new game", {"pressed": [["enter"]]})] + [
            ("move", {"pressed": [[k]]}) for k in ["arrowright", "arrowdown", "arrowleft", "arrowup"] * (n // 4 or 1)]),
        "siege": ("games", "siege.view", [("boot", {}), ("start", {"clicked": [["card", "begin"]]})] + [
            tick("clock") for _ in range(n)] + [("press", {"down": [["board", 3.5, 7.5]]}), ("press", {"down": [["board", 3.5, 5.5]]})]),
        "fire": ("simulation", "fire.view", [("boot", {})] + [tick("loop") for _ in range(n)] + [
            ("drag", {"drag": [["map", 40 + i * 0.5, 20]]}) for i in range(n // 2)] + [("scene", {"clicked": [["scenes", "tunnel"]]})]),
        "flow": ("simulation", "flow.view", [("boot", {})] + [
            ("tool", {"clicked": [["tools", t]]}) for t in ["arrows", "arrows"]] + [
            ("units", {"slid": [["tools", "units", 2000]]}), ("wall tool", {"clicked": [["tools", "wall"]]})] + [
            ("wall stroke", {"drag": [["map", 30 + i, 40]]}) for i in range(max(2, n // 4))] + [
            ("goal tool", {"clicked": [["tools", "goal"]]}), ("goal", {"down": [["map", 20.5, 20.5]]})]),
        "life": ("simulation", "life.view", [("boot", {})] + [tick("clock") for _ in range(n)] + [
            ("speed", {"slid": [["controls", "speed", 8]]})] + [("tick x12", {"ticked": [["clock"]]}) for _ in range(n)] + [
            ("pattern", {"chose": [["boards", "gun"]]})] + [("tick gun", {"ticked": [["clock"]]}) for _ in range(n // 2)] + [
            ("draw", {"down": [["board", 100.5, 100.5]]}), ("draw", {"drag": [["board", 101.5, 100.5], ["board", 102.5, 100.5]]}),
            ("draw", {"up": [["board", 102.5, 100.5]]})]),
        "cube": ("gpu", "cube.view", [("boot", {})] + [
            ("move", {"clicked": [["moves", m]]}) for m in ["r", "u", "f_", "r2", "u_", "f"]] + [
            ("solve", {"clicked": [["controls", "solve"]]})] + [tick("solve") for _ in range(7)]),
        "neural": ("gpu", "neural.view", [("boot", {})] + [
            ("hover", {"point": [["field", 5 + i * 1.5, 20.5]]}) for i in range(n)] + [
            ("unit", {"clicked": [["node", node("u", 1, 3)]]}), ("silence", {"pressed": [["s"]]}), ("output", {"pressed": [["o"]]}),
            ("restore", {"pressed": [["r"]]}), ("train", {"clicked": [["controls", "train"]]})] + [
            tick("train") for _ in range(n // 2)]),
        "llm": ("gpu", "llm.view", [("boot", {})] + [("next piece", {"pressed": [["n"]]}) for _ in range(n)] + [
            ("pin unit", {"down": [["units", 112.5, 2.5]]}), ("silence", {"pressed": [["s"]]}),
            ("piece", {"pressed": [["arrowleft"]]}), ("layer", {"pressed": [["arrowdown"]]})]),
        "alignment": ("gpu", "alignment.view", [("boot", {})] + [
            ("pair", {"pressed": [["arrowright"]]}) for _ in range(n // 2)] + [
            ("pair list", {"chose": [["pairs", "worst"]]}), ("score click", {"down": [["scores", 131.5, 50]]})]),
        "chomp": ("gpu", "chomp.view", [("boot", {})] + [
            ("hover", {"point": [["board", 3.5 + i % 5, 6.5]]}) for i in range(n // 2)] + [
            ("move", {"down": [["board", 4.5, 6.5]]}), ("reply", {"ticked": [["reply"]]}),
            ("move", {"down": [["board", 2.5, 8.5]]}), ("reply", {"ticked": [["reply"]]}),
            ("new board", {"chose": [["boards", "b6x6"]]})]),
        "graph500": ("gpu", "graph500.view", [("boot", {})] + [
            ("click", {"down": [["graph", x, 1.0]]}) for x in (0.0, 0.5, -0.8, 1.6)] + [
            ("scale", {"clicked": [["scales", s]]}) for s in (8, 12, 10)]),
        "kmeans": ("gpu", "kmeans.view", [("boot", {})] + [
            ("iteration", {"pressed": [["arrowright"]]}) for _ in range(4)] + [
            ("slider", {"slid": [["controls", "iteration", t]]}) for t in (0, 2, 4)] + [
            ("seeds", {"chose": [["seeding", "poor"]]})] + [tick("play") for _ in range(n // 2)]),
        "philosophers": ("gpu", "philosophers.view", [("boot", {})] + [
            ("click", {"clicked": [["node", node("ph", i)]]}) for i in range(4)] + [
            ("run", {"clicked": [["controls", "run"]]})] + [tick("walk") for _ in range(n)] + [
            ("seats", {"clicked": [["sizes", 5]]}), ("greedy", {"chose": [["policies", "greedy"]]})] + [
            tick("walk") for _ in range(n // 2)]),
        "neural_descent": ("gpu", "neural_3_descent.view", [("boot", {})] + [
            ("step", {"pressed": [["arrowright"]]}) for _ in range(n // 2)] + [
            ("slider", {"slid": [["controls", "step", t]]}) for t in (300, 600, 900)] + [
            ("play", {"clicked": [["controls", "play"]]})] + [tick("play") for _ in range(n // 2)]),
        "neural_step": ("gpu", "neural_2_step.view", [("boot", {})] + [
            ("point", {"point": [["before", 5.5 + i, 3.5]]}) for i in range(n // 2)] + [
            ("step", {"pressed": [["arrowright"]]}) for _ in range(n // 2)] + [
            ("train", {"clicked": [["controls", "train"]]})] + [tick("train") for _ in range(n)]),
        "neural_verify": ("gpu", "neural_4_verify.view", [("boot", {})] + [
            ("point", {"point": [["plane", 10.5 + 3 * i, 30.5]]}) for i in range(n // 2)] + [
            ("boxes", {"pressed": [["b"]]}), ("nudge", {"slid": [["controls", "nudge", 4]]}),
            ("depth", {"slid": [["controls", "depth", 5]]})]),
    }


# synthetic views, to see how a step's cost grows with the scene: a raster of side x side cells, or
# n points with labels and edges (a ring), one of which changes each step (a tick)
RASTER = """side(%d).
:- state lit/2.
coord(X) :- side(S), S1 is S - 1, between(0, S1, X).
cells(main, grid, X, Y, V) :- coord(X), coord(Y), \\+ lit(X, Y), V is ((X * 7 + Y * 13) mod 10) / 10.
cells(main, grid, X, Y, 1.0) :- lit(X, Y).
region(main, 0, 0, S, S) :- side(S).
timer(t, 50).
add lit(X, Y) :- ticked(t), now(T), side(S), X is T // 50 mod S, Y is T // 50 // S mod S.
"""
GRAPH = """n(%d).
:- state at/2.
id(I) :- n(N), N1 is N - 1, between(0, N1, I).
node(I, X, Y) :- id(I), \\+ at(I, _), X is I mod 100 * 10, Y is I // 100 * 10.
node(I, X, Y) :- at(I, X), Y is I // 100 * 10 + 5.
label(I, T) :- id(I), atomics_to_string(["n", I], T).
edge(I, J) :- id(I), n(N), J is (I + 1) mod N.
timer(t, 50).
add at(I, X) :- ticked(t), now(T), n(N), I is T // 50 mod N, X is I mod 100 * 10 + 3.
"""


def synthetic(tmp, n):
    files = {}
    for side in (32, 100, 316):
        files[f"raster{side * side}"] = ("raster%d.view" % (side * side), RASTER % side)
    for k in (100, 1000, 5000):
        files[f"graph{k}"] = ("graph%d.view" % k, GRAPH % k)
    out = {}
    for name, (file, text) in files.items():
        (tmp / file).write_text(text)
        out[name] = (str(tmp), file, [("boot", {})] + [("tick", {"ticked": [["t"]]}) for _ in range(n)])
    return out


def bench(name, folder, file, steps, device):
    from pdl.web.server import Workspace
    ws = Workspace([EX / folder if not Path(folder).is_absolute() else Path(folder)], device)
    t = time.perf_counter()
    info = ws.open_view(file)
    t_open = (time.perf_counter() - t) * 1000
    kinds: dict[str, list] = {}
    now = 0
    for kind, ev in steps:
        now += 50
        facts = dict(ev, now=[[now]], seed=[[12345 + now]])
        t = time.perf_counter()
        r = ws.run_session(info["id"], facts, SCENE, once=info["events"], settle=info["state"], columns=COLUMNS, delta=True)
        ms = (time.perf_counter() - t) * 1000
        size = len(json.dumps(r["answers"], default=str))
        kinds.setdefault(kind, []).append((ms, r["ms"]["steps"], size))
    return t_open, kinds, info["device"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--device", default="cpu", help="the server's device (a view's own %%! device line wins)")
    ap.add_argument("--repeat", type=int, default=12)
    args = ap.parse_args()
    out = ["# The examples' pages (views), step by step", "",
           "`python bench/bench_views.py` (see its docstring). Times in ms, on the server: a whole step - the view's runs",
           "until its state settles, its programs beside, the scene read; the answer: JSON bytes to the page (only",
           "what changed). The first step of a kind includes compiling what it needs first; the median is typical.", ""]
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    cases = dict(scenarios(args.repeat), **synthetic(tmp, args.repeat))
    for name, (folder, file, steps) in cases.items():
        if args.only and name not in args.only:
            continue
        t_open, kinds, dev = bench(name, folder, file, steps, args.device)
        where = f"{folder}/{file}" if not Path(folder).is_absolute() else f"synthetic: {file}"
        out += [f"## {name} ({where}, {dev})", "", f"open: {t_open:.0f} ms", "",
                "| step | n | median ms | slowest ms | runs | answer (KB, median) |", "|---|---|---|---|---|---|"]
        for kind, xs in kinds.items():
            ms = [x[0] for x in xs]
            out.append(f"| {kind} | {len(xs)} | {statistics.median(ms):.0f} | {max(ms):.0f} | "
                       f"{statistics.median(x[1] for x in xs):.0f} | {statistics.median(x[2] for x in xs) / 1024:.1f} |")
        out.append("")
        print("\n".join(out[-(len(kinds) + 5):]), flush=True)
    if not args.only:   # (a part: printed only, the file keeps the whole run)
        (HERE / "results_views.md").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
