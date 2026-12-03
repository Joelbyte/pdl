"""Every example's page (NAME.view), driven as a user would: whatever the page offers - its
buttons, links, cells, options, sliders, keys, nodes, pointer regions, timers and alarms, read
from the scene itself - is used, a step each, the steps run as pdl/web/static/view.js runs them
(every scene relation, rasters as columns, only what changed; the page's clock and seed). Each
step's time on the server, the runs it took and the answer's size are kept; any error too.

A page should feel immediate: a step the user makes well under 100 ms, a timer's step within
its period. The report lists every view's slowest steps, and every step over the limits.

    python bench/audit_views.py [--only tour/03_recursion/03_recursion.view lp] [--limit 100] [--steps 160]

Writes bench/results_audit.md (and bench/results_audit.json). Each view runs in a process of its
own, with a timeout.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import subprocess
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


def rows_of(a):
    if a is None:
        return []
    if isinstance(a, list):
        return a
    return []   # (columns: not needed to find the controls)


def num(v):
    return v["f"] if isinstance(v, dict) and "f" in v else v


class Page:
    """A view as the page holds it: the answers so far (patched by diffs), and a step."""

    def __init__(self, ws, name):
        self.ws, self.name = ws, name
        t = time.perf_counter()
        self.info = ws.open_view(name)
        self.open_ms = (time.perf_counter() - t) * 1000
        self.A, self.now, self.log = {}, 1000, []

    def step(self, kind, events, later=True):
        self.now += 60
        facts = dict({"now": [[self.now]], "seed": [[random.randrange(2 ** 31)]]}, **events)
        t = time.perf_counter()
        err = None
        try:
            r = self.ws.run_session(self.info["id"], facts, SCENE, once=self.info["events"], settle=self.info["state"],
                                    columns=COLUMNS, delta=True, later=later)
            a = r["answers"]
            runs = r["ms"]["steps"]
        except Exception as ex:   # (an error is a finding)
            a, runs, err = {}, 0, f"{type(ex).__name__}: {str(ex)[:200]}"
        ms = (time.perf_counter() - t) * 1000
        size = len(json.dumps(a, default=str))
        drops = DROPS[:]
        DROPS.clear()
        for k, v in a.items():
            if isinstance(v, dict) and v.get("diff"):
                cur = self.A.get(k) if isinstance(self.A.get(k), list) else []
                gone = [json.dumps(x) for x in rows_of(v.get("del"))]
                keep = [x for x in cur if json.dumps(x) not in gone]
                self.A[k] = keep + rows_of(v.get("add"))
            else:
                self.A[k] = v
        self.log.append({"kind": kind, "events": events, "ms": round(ms, 1), "runs": runs, "bytes": size, "error": err,
                         "drops": drops})
        if not err and r.get("later"):   # (as the page does: the deferred run, asked for at once)
            self.step("result of " + kind.split(" (")[0], {}, later=False)
        return a

    def rows(self, key):
        return rows_of(self.A.get(key))

    # -- what the page offers, from its scene
    def controls(self):
        out = []
        for p, o, i, id_, t in self.rows("button"):
            out.append(("button", {"clicked": [[p, id_]]}))
        for p, o, i, id_, t in self.rows("link"):
            out.append(("link", {"clicked": [[p, id_]]}))
        for p, o, i, id_, top, big in self.rows("cell"):
            out.append(("cell", {"clicked": [[p, id_]]}))
        for p, o, id_, t in self.rows("option"):
            out.append(("option", {"chose": [[p, id_]]}))
        for p, o, i, id_, lo, hi, v in self.rows("range"):
            lo, hi = num(lo), num(hi)
            for x in (hi, lo, (lo + hi) / 2):
                x = round(x) if isinstance(lo, int) and isinstance(hi, int) else x
                out.append(("slider", {"slid": [[p, id_, x]]}))
        for p, o, i, id_, hint in self.rows("field"):
            out.append(("field", {"typed": [[p, id_, {"s": "3"}]]}))
        for (k,) in self.rows("key"):
            out.append(("key", {"pressed": [[k]]}))
        nodes = [r[0] for r in self.rows("node/3")] + [r[1] for r in self.rows("node/4")]
        for n in nodes[:: max(1, len(nodes) // 8)][:8]:
            out.append(("node", {"clicked": [["node", n]]}))
        regions = {json.dumps(r[0]): r for r in self.rows("region")}
        for (r,) in self.rows("pointer"):
            R = regions.get(json.dumps(r))
            if not R:
                continue
            _, x0, y0, x1, y1 = (num(v) for v in R)
            pts = [(x0 + (x1 - x0) * fx, y0 + (y1 - y0) * fy) for fx, fy in ((0.5, 0.5), (0.3, 0.6), (0.7, 0.35))]
            for (x, y) in pts:
                out.append(("press", {"down": [[r, x, y]]}))
                out.append(("drag", {"drag": [[r, x + (x1 - x0) * d, y] for d in (0.01, 0.02, 0.03)]}))
                out.append(("release", {"up": [[r, x + (x1 - x0) * 0.03, y]]}))
                out.append(("click away", {"clicked": [["node", "none"]]}))
        for (r,) in self.rows("hover"):
            R = regions.get(json.dumps(r))
            if R:
                _, x0, y0, x1, y1 = (num(v) for v in R)
                for f in (0.25, 0.5, 0.75):
                    out.append(("hover", {"point": [[r, x0 + (x1 - x0) * f, y0 + (y1 - y0) * f]]}))
        return out

    def clocks(self):
        return [("tick", {"ticked": [[i]]}, num(ms)) for i, ms in self.rows("timer")] + \
               [("alarm", {"rang": [[i]]}, 0) for i, _ in self.rows("alarm")]


DROPS = []


def _spy_cache():
    """Note every time a run's cache is dropped (its signature changed): why."""
    import pdl.engine as G
    orig = G.Engine._run_reuse
    names = ["rules", "float columns", "wide columns", "floats", "device", "packing", "integer offset"]

    def spy(self, bits):
        old = self._run_cache
        r = orig(self, bits)
        if old is not None and r is not old:
            why = [n for n, a, b in zip(names, old["sig"], r["sig"]) if a != b]
            if old["codec"].B != bits:
                why.append(f"key width {old['codec'].B}->{bits}")
            DROPS.append(", ".join(why))
        return r
    G.Engine._run_reuse = spy


def audit(name, folder, steps):
    from pdl.web.server import Workspace
    _spy_cache()
    random.seed(7)
    ws = Workspace([EX / folder], "cpu")
    Page(ws, name).step("warm-up", {})   # (a fresh process's first engine: warmed up, as a server is)
    ws = Workspace([EX / folder], "cpu")
    p = Page(ws, name)
    DROPS.clear()
    p.step("first", {})
    for _ in range(3):   # (what runs by itself first: timers, alarms)
        for kind, ev, _ in p.clocks()[:2]:
            p.step(kind, ev)
    done = 0
    seen = set()
    for kind, ev in p.controls():
        if done >= steps:
            break
        k = json.dumps(ev, sort_keys=True)
        if k in seen:
            continue
        seen.add(k)
        p.step(kind, ev)
        done += 1
        for kind2, ev2, _ in p.clocks()[:2]:   # (a timer the control started: a few ticks)
            for _ in range(2):
                p.step(kind2, ev2)
                done += 1
    for kind, ev in p.controls()[:6]:   # (again: the second time is the usual one)
        p.step(kind + " again", ev)
    periods = {json.dumps(e["ticked"][0][0]): ms for kind, e, ms in p.clocks() if kind == "tick"}
    return {"view": f"{folder}/{name}", "open_ms": round(p.open_ms), "steps": p.log, "periods": periods}


def run_one(spec, steps, timeout):
    folder, name = spec.split("/", 1)
    code = (f"import sys, json; sys.path.insert(0, {str(HERE)!r}); import audit_views as A; "
            f"print(json.dumps(A.audit({name!r}, {folder!r}, {steps})))")
    try:
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=timeout, cwd=ROOT)
        line = [ln for ln in out.stdout.splitlines() if ln.startswith("{")]
        if not line:
            return {"view": spec, "crash": (out.stderr or out.stdout)[-600:]}
        return json.loads(line[-1])
    except subprocess.TimeoutExpired:
        return {"view": spec, "crash": f"timeout after {timeout} s"}


def report(results, limit):
    lines = ["# Every example's page, driven as a user would", "",
             f"`python bench/audit_views.py` (see its docstring). Times in ms on the server (CPU); a step over {limit} ms,",
             "or a timer's step over its period, is listed under its view. First steps (opening, the first run) apart.", "",
             "| view | open | first step | steps | median | slowest (step) | over the limit | cache drops | errors |", "|---|---|---|---|---|---|---|---|---|"]
    details = []
    for r in sorted(results, key=lambda r: -max([s["ms"] for s in r.get("steps", [])[1:]] or [0])):
        if "crash" in r:
            lines.append(f"| {r['view']} | - | - | - | - | - | - | crash |")
            details += [f"### {r['view']}: crashed", "", "```", r["crash"], "```", ""]
            continue
        st = r["steps"]
        rest = st[1:]
        ms = [s["ms"] for s in rest] or [0]
        worst = max(rest, key=lambda s: s["ms"]) if rest else st[0]
        over = [s for s in rest if s["ms"] > limit or (s["kind"] == "tick" and s["ms"] > r["periods"].get(
            json.dumps(s["events"]["ticked"][0][0]), 1e9))]
        errs = [s for s in st if s["error"]]
        drops = [d for s in rest for d in s.get("drops", [])]
        lines.append(f"| {r['view']} | {r['open_ms']} | {st[0]['ms']:.0f} | {len(rest)} | {statistics.median(ms):.0f} | "
                     f"{worst['ms']:.0f} ({worst['kind']}) | {len(over)} | {len(drops)} | {len(errs)} |")
        if over or errs or drops:
            details += [f"### {r['view']}", ""]
            for s in over[:12]:
                why = f" [cache dropped: {'; '.join(s['drops'])}]" if s.get("drops") else ""
                details.append(f"- {s['ms']:.0f} ms, {s['runs']} runs, {s['bytes'] // 1024} KB: {s['kind']} `{json.dumps(s['events'])[:120]}`{why}")
            for s in rest:
                if s.get("drops") and s not in over[:12]:
                    details.append(f"- (cache dropped: {'; '.join(s['drops'])}) in {s['kind']}, {s['ms']:.0f} ms")
            for s in errs[:6]:
                details.append(f"- ERROR in {s['kind']} `{json.dumps(s['events'])[:100]}`: {s['error']}")
            details.append("")
    return "\n".join(lines + [""] + details) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="views (folder/NAME.view) or folders")
    ap.add_argument("--limit", type=float, default=100)
    ap.add_argument("--steps", type=int, default=160)
    ap.add_argument("--timeout", type=int, default=300)
    args = ap.parse_args()
    specs = sorted(f"{p.parent.parent.name}/{p.parent.name}/{p.name}" for p in EX.glob("*/*/*.view"))   # (group/example/page)
    if args.only:
        specs = [s for s in specs if any(s == o or s.startswith(o.rstrip("/") + "/") for o in args.only)]
    results = []
    for s in specs:
        t = time.perf_counter()
        r = run_one(s, args.steps, args.timeout)
        results.append(r)
        worst = max([x["ms"] for x in r.get("steps", [])[1:]] or [0])
        print(f"{s}: {'CRASH' if 'crash' in r else f'worst {worst:.0f} ms'} ({time.perf_counter() - t:.0f} s)", flush=True)
    text = report(results, args.limit)
    if not args.only:
        (HERE / "results_audit.md").write_text(text)
        (HERE / "results_audit.json").write_text(json.dumps(results))
    else:
        (HERE / "results_audit_partial.md").write_text(text)
        (HERE / "results_audit_partial.json").write_text(json.dumps(results))
    print(text)


if __name__ == "__main__":
    main()
