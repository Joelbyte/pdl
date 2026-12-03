"""Which pictures suit an evaluated program: views inferred from the shapes of its relations.

A relation is described by its columns' types (int, float, sym, term, text: a constraint) and
ranges. From these, without knowing the program:

* graph   - binary relations over one kind of value (symbols, or integers that are not
            coordinates) are edges; a third numeric column is an edge label (a weight); unary
            relations over the nodes colour them; (node, number) relations label them.
            Relations that share values are one graph, each a layer that can be switched.
* grid    - two integer columns with small ranges are cells; a third numeric column their
            value (a heat map); a small leading integer column is a stage (Life's generations:
            a slider). A relation of boards (one integer per state: puzzles) is not a grid.
* chart   - (int, number) is a series (Fibonacci); (stage, key, number) a series per key
            (value iteration over rounds).
* histogram - a numeric column over many rows (the 8-puzzle's boards by depth).
* tree    - compound terms (lists, parse trees, formulas): one tree at a time.
* region  - a constrained relation over two integer variables: its integer points.
* table   - every relation.

A program can name its views in comments, before any inferred ones:

    %! view graph parent ancestor nodes=male,female labels=age   (edges, node colours, labels)
    %! view graph vpt field shown=vpt,field layout=columns   (layers on at first; sources in a
                                            column on the left, the rest on the right)
    %! view graph trans name=state layout=layers   (rows by distance from the sources; each
                                            node shown by its value in state/2: a long
                                            term by a short name)
    %! view grid alive t=1 x=2 y=3          (columns counted from 1; value=4 for a value)
    %! view chart fib x=1 y=2
    %! view tree parse
    %! view histogram dist col=2
    %! view table edge path
    %! view hide atag nviol                 (no view of these: a program's workings, not its subject)

so a page follows its source: change the comments, or the rules, and the page changes."""
from __future__ import annotations

import re

HINT = re.compile(r"^%!\s*view\s+(\w+)\s*(.*)$")
GRID_MAX = 1024     # a coordinate column ranges at most over this many values
STAGES_MAX = 2000   # ... a stage column over at most this many


def hints(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        m = HINT.match(line.strip())
        if not m:
            continue
        kind, rest = m.group(1), m.group(2).split()
        rels = [w.rstrip(",") for w in rest if "=" not in w]
        params = {}
        for w in rest:
            if "=" in w:
                k, _, v = w.partition("=")
                if k in ("nodes", "labels", "shown", "edges"):
                    params[k] = [x for x in v.split(",") if x]
                else:
                    params[k] = int(v) - 1 if v.isdigit() and k in ("t", "x", "y", "value", "col", "key") else v
        if kind == "graph":
            params.setdefault("edges", rels)
        out.append({"kind": kind, "rels": rels, "params": params, "title": f"{kind}: {' '.join(rels)}",
                    "hinted": True})
    return out


def _numeric(t):
    return t in ("int", "float")


def infer(rels: list[dict], text: str = "") -> list[dict]:
    """rels: [{name, arity, types, ranges, count, distinct, overlap, classes, linked, derived,
    constrained}] -> views, the named ones (%! view) first."""
    by = {r["name"]: r for r in rels}
    named = hints(text)
    views = [v for v in named if v["kind"] != "hide" and all(n in by for n in v["rels"])]
    used = {n for v in views for n in v["rels"]} | {n for v in named if v["kind"] == "hide" for n in v["rels"]}
    plain = [r for r in rels if not r.get("constrained") and r["count"] > 0]
    cls = lambda r, c: (r.get("classes") or [None] * r["arity"])[c]   # noqa: E731
    lnk = lambda r, c: bool((r.get("linked") or [False] * r["arity"])[c])   # noqa: E731

    def coord(r, c):
        rg = r["ranges"][c]
        return r["types"][c] == "int" and rg is not None and rg[0] >= 0 and rg[1] - rg[0] < GRID_MAX

    # graphs: binary relations over one kind of value - the two columns joined by the rules
    # (one class), or, for facts no rule joins, sharing many values
    def node_class(r):
        t = r["types"]
        if r["arity"] < 2 or t[0] != t[1] or t[0] not in ("sym", "int", "term"):
            return None
        if not (r["arity"] == 2 or (r["arity"] == 3 and _numeric(t[2]))):
            return None
        if max(r["distinct"][:2]) > 3000:
            return None   # (too many nodes to draw)
        if coord(r, 0) and coord(r, 1) and min(r["distinct"][:2]) > 16 and \
                r["count"] >= 0.15 * r["distinct"][0] * r["distinct"][1]:
            return None   # (integer pairs filling a range: the cells of a grid, not edges)
        if lnk(r, 0) and lnk(r, 1):
            return ("c", cls(r, 0)) if cls(r, 0) == cls(r, 1) else None
        if r["overlap"] >= (0.5 if t[0] == "int" else 0.25) or (t[0] == "sym" and not lnk(r, 0) and not lnk(r, 1)):
            return ("c", cls(r, 0)) if lnk(r, 0) else ("v", r["name"])
        return None

    groups: dict = {}
    for r in plain:
        if r["name"] in used:
            continue
        k = node_class(r)
        if k is not None:
            groups.setdefault(k, []).append(r)
    # groups of facts no rule joins: merged with others that share their values
    merged: list = []
    for k, rs in groups.items():
        vals = set().union(*(set(r["sample_nodes"]) for r in rs))
        for g in merged:
            if (k[0] == "v" or g["key"][0] == "v") and vals & g["nodes"]:
                g["rels"] += rs
                g["nodes"] |= vals
                break
        else:
            merged.append({"key": k, "rels": list(rs), "nodes": vals})
    for g in merged:
        if len(g["nodes"]) < 2 or len(g["nodes"]) > 3000 or sum(r["count"] for r in g["rels"]) < 2:
            continue
        names = [r["name"] for r in g["rels"]]
        ncls = cls(g["rels"][0], 0)

        def about_nodes(r):
            return (lnk(r, 0) and cls(r, 0) == ncls) or (not lnk(r, 0) and set(r["sample_nodes"]) & g["nodes"])
        layers = [r for r in plain if r["arity"] == 1 and about_nodes(r)]
        labels = [r for r in plain if r["arity"] == 2 and r["name"] not in names and
                  _numeric(r["types"][1]) and about_nodes(r)]
        facts = [n for n in names if not by[n]["derived"]]
        shown = (facts or names[:1])[:3]   # (the facts; derived layers are switched on)
        views.append({"kind": "graph", "rels": names, "params": {
            "edges": names, "shown": shown, "nodes": [r["name"] for r in layers], "labels": [r["name"] for r in labels]},
            "title": "graph: " + ", ".join(names[:3]) + (" …" if len(names) > 3 else "")})
        used |= set(names)

    # stage grids: (stage, x, y) and (stage, x, y, value)
    for r in plain:
        t, a = r["types"], r["arity"]
        if r["name"] in used or a not in (3, 4):
            continue
        if all(t[c] == "int" for c in range(3)) and coord(r, 0) and coord(r, 1) and coord(r, 2) and \
                r["distinct"][0] > 1 and _stagey(r) and (a == 3 or _numeric(t[3])) and r["count"] >= 8 and \
                r["distinct"][1] > 2 and r["distinct"][2] > 2 and cls(r, 0) not in (cls(r, 1), cls(r, 2)):
            p = {"t": 0, "x": 1, "y": 2}
            if a == 4:
                p["value"] = 3
            views.append({"kind": "grid", "rels": [r["name"]], "params": p, "title": f"grid: {r['name']} by stage"})
            used.add(r["name"])

    # charts: (int, number) as a function; (int, key, number) with a few keys: a line per key
    # (over an axis of modest range: not state ids, a puzzle's boards)
    for r in plain:
        t = r["types"]
        if r["name"] in used or not coord(r, 0) or r["distinct"][0] > 5000:
            continue
        if r["arity"] == 2 and t[0] == "int" and _numeric(t[1]) and r["count"] >= 3 and r["distinct"][0] == r["count"]:
            views.append({"kind": "chart", "rels": [r["name"]], "params": {"x": 0, "y": 1}, "title": f"chart: {r['name']}"})
            used.add(r["name"])
        elif r["arity"] == 3 and t[0] == "int" and _numeric(t[2]) and 1 < r["distinct"][1] <= 12 and \
                r["distinct"][0] >= 3 and r["count"] <= r["distinct"][0] * r["distinct"][1]:
            views.append({"kind": "chart", "rels": [r["name"]], "params": {"x": 0, "key": 1, "y": 2},
                          "title": f"chart: {r['name']} per key"})
            used.add(r["name"])

    # grids: (x, y) and (x, y, value), dense enough to be a picture
    for r in plain:
        t, a = r["types"], r["arity"]
        if r["name"] in used or a not in (2, 3):
            continue
        if coord(r, 0) and coord(r, 1) and (a == 2 or _numeric(t[2])) and r["count"] >= 12 and \
                r["distinct"][0] > 2 and r["distinct"][1] > 2 and \
                r["count"] >= 0.15 * r["distinct"][0] * r["distinct"][1]:
            p = {"x": 0, "y": 1}
            if a == 3:
                p["value"] = 2
            views.append({"kind": "grid", "rels": [r["name"]], "params": p, "title": f"grid: {r['name']}"})
            used.add(r["name"])

    # terms: one view, a relation and a value at a time
    terms = [r["name"] for r in plain if "term" in r["types"] and r["name"] not in used]
    if terms:
        views.append({"kind": "tree", "rels": terms, "params": {}, "title": "terms"})
        used |= set(terms)

    # histograms: many rows with a small integer column
    for r in plain:
        if r["name"] in used or r["count"] < 50:
            continue
        nums = [c for c, t in enumerate(r["types"]) if t == "int" and r["distinct"][c] <= 200]
        if nums:
            views.append({"kind": "histogram", "rels": [r["name"]], "params": {"col": nums[-1]},
                          "title": f"histogram: {r['name']}"})
            used.add(r["name"])

    # constrained relations over two variables: their integer points
    regions = [r["name"] for r in rels if r.get("constrained") and r.get("k") == 2 and r.get("points")]
    if regions:
        views.append({"kind": "region", "rels": regions, "params": {}, "title": "regions"})

    # (named views first; a few inferred ones beside them - the tables have every relation)
    named = [v for v in views if v.get("hinted")]
    views = named + [v for v in views if not v.get("hinted")][:3 if named else 8]
    views.append({"kind": "table", "rels": [r["name"] for r in rels], "params": {}, "title": "relations"})
    return views


def _stagey(r) -> bool:
    """A leading integer column is a stage if its values run 0, 1, 2, ... (or nearly)."""
    lo, hi = r["ranges"][0]
    return hi - lo + 1 <= 2 * r["distinct"][0] + 2
