"""pdl web: programs as interactive pages - a picture of the model beside the source.

    python -m pdl.web [DIR or FILE] [--port 8765] [--device cpu|mps|auto] [--open]

serves every .lp (and .pl: SWI-Prolog with library(gpu)) file of a directory - the tour by
default. A page shows one program: its source (highlighted, editable: run the edited text,
or save it), the queries written in it (`% ?- goal.`, answered by pdl's toplevel on a click),
and pictures of its model, chosen from the shapes of its relations (pdl/web/views.py) or
named in its comments (`%! view ...`). The server watches the files: when one changes on
disk, its page evaluates it again and redraws.

Standard library only (http.server, server-sent events); the page is plain JavaScript."""
from __future__ import annotations

import argparse
import hashlib
import io
import collections
import json
import os
import re
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import views as V

STATIC = Path(__file__).with_name("static")
QUERY = re.compile(r"^% \?- (.*)$")
ANSWER = "%    "
ROW_CAP = 40000          # rows of one relation sent to the page (small relations: an
                         # embedding of 512 x 64, whole)
CELL_CAP = 200000        # ... a large relation: rows x columns at most this many
BIG_ROWS = 50000         # relations with more rows: described from their tensors on the device
DEVICE_HINT = re.compile(r"^%!\s*device\s+(\w+)", re.M)
LOCAL_ONLY = re.compile(r"^%!\s*local_only\s+([a-z]\w*)\s*$", re.M)   # (a program beside left out in a browser: too large there)
BROWSER_FILE = re.compile(r"^%!\s*in_browser\s+([a-z]\w*)\s+(\S+)\s*$", re.M)   # (... or run from a smaller file there)
LOCAL_FILES = re.compile(r"^%!\s*local_files\s+(.+?)\s*$", re.M)   # (files only the local programs read: not on the site)
def in_browser() -> bool:
    """In a visitor's browser (Pyodide, the static site: no threads, no processes)? Asked each
    time, not once: a test may play the browser."""
    return sys.platform == "emscripten"


def _start(th: threading.Thread) -> None:
    """Start a thread - in a browser, where none can be started, do its work here and now (it is
    then over: is_alive() is False, so a run apart reads as ended and its answers are taken)."""
    if in_browser():
        th.run()
    else:
        th.start()
QUERIES_OFF = re.compile(r"^%!\s*queries\s+off\s*$", re.M)   # (the page asks the queries itself: none listed beside the source)
NODE_SAMPLE = 4000       # values per relation looked at when grouping graphs
POINTS = (0, 40)         # integer points of a constrained relation over two variables
TYPES = {".lp", ".pl"}
APP_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
             ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml"}
APP_HINT = re.compile(r"^%!\s*app\s+(\S+)", re.M)


# ----------------------------------------------------------------------------- values
def enc(v):
    """A value for the page: int / float (as {"f": x}) / string (an atom's name, a string's
    text) / term {"t": functor, "a": args} / list {"l": items, "tail": rest or None}."""
    from ..parser import NIL, Compound, String
    if isinstance(v, String):
        return v.text
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return {"f": v}
    if isinstance(v, Compound):
        items, t = [], v
        while isinstance(t, Compound) and t.functor == "[|]" and len(t.args) == 2:
            items.append(enc(t.args[0]))
            t = t.args[1]
        if items or v == NIL:
            return {"l": items, "tail": None if t == NIL else enc(t)}
        return {"t": v.functor, "a": [enc(a) for a in v.args]}
    return str(v)


def dec(v):
    """A page's value as a fact's (enc's inverse, but a string is an atom: the names pages send
    back are atoms; a term {"t", "a"}, a list {"l"}, a float {"f"}, a string {"s"}: text)."""
    from ..builtins import mk_list
    from ..parser import Compound, String
    if isinstance(v, dict):
        if "s" in v:
            return String(v["s"])
        if "f" in v:
            return float(v["f"])
        if "t" in v:
            return Compound(v["t"], tuple(dec(a) for a in v.get("a", [])))
        if "l" in v:
            return mk_list([dec(a) for a in v["l"]])
    return v


def rows_json(e, rows) -> list:
    """Rows of ids (an n x k int64 array or tensor) as the page's rows of values (enc's), column
    by column: integers and floats decoded by arithmetic, other ids (symbols, terms) by the
    symbol table once each - not a Python decode a value (a scene's changed rows, each tick)."""
    import numpy as np
    from ..engine import f32_of_keys
    r = rows.cpu().numpy() if hasattr(rows, "cpu") else np.asarray(rows)
    if r.ndim != 2 or not len(r):
        return []
    off, cols = e.symbols.off, []
    for c in range(r.shape[1]):
        x = r[:, c]
        even, fl = (x & 1) == 0, ((x & 3) == 3) & (x >= 0)
        if even.all():
            cols.append(((x >> 1) - off).tolist())
        elif fl.all():
            cols.append([{"f": v} for v in f32_of_keys(x >> 2).astype(np.float64).tolist()])
        else:
            u, inv = np.unique(x, return_inverse=True)
            vals = [enc(e.symbols.decode(int(v))) for v in u.tolist()]
            cols.append([vals[i] for i in inv.tolist()])
    return [list(t) for t in zip(*cols)]


def _enc_cache(e):
    """(the engine's EncCache - its strings' and terms' page values, kept in Rust - and the
    callback that encodes one it has not met): for CoreRel.encoded / diff_encoded."""
    from .. import core as pcore
    s = e.symbols
    c = s.__dict__.get("_enc_cache")
    if c is None or c[0].off != s.off:
        c = s._enc_cache = (pcore._rs.EncCache(s.off), lambda i: enc(s.decode(i)))
    return c


def col_json(e, pred, rows=None) -> dict:
    """A relation's answers (or these rows of ids of it) as columns for a page: integers as
    base64 int8, int16 or int32 (the smallest that holds them; float64 when none does), floats
    as base64 float32, symbols and terms as an index (uint8, uint16 or int32) into a list of
    their values. {"n": rows, "columns": [{"t": "i8" | "i16" | "i32" | "u8" | "u16" | "f32" |
    "f64", "b64": ...} | {"t": "sym", "values": [...], "ix": "u8" | "u16" | "i32", "b64": ...}]}."""
    import base64
    import numpy as np
    if rows is None:
        rows = e.rels[pred].rows if pred in e.rels else None
    cols = e.columns_of(rows) if rows is not None else e.columns(pred)
    b64 = lambda a: base64.b64encode(a.tobytes()).decode()

    def ints(c, signed=True):
        lo, hi = (int(c.min()), int(c.max())) if len(c) else (0, 0)
        for t, dt in ((("i8", np.int8), ("i16", np.int16)) if signed else (("u8", np.uint8), ("u16", np.uint16))):
            if np.iinfo(dt).min <= lo and hi <= np.iinfo(dt).max:
                return t, c.astype(dt)
        return "i32", c.astype(np.int32)
    out = []
    for i, c in enumerate(cols):
        if c.dtype.kind == "f":
            out.append({"t": "f32", "b64": b64(c.astype(np.float32))})
        elif rows is not None and len(c) and not _all_numbers(rows, i):
            u, inv = np.unique(c, return_inverse=True)
            t, ix = ints(inv, signed=False)
            out.append({"t": "sym", "values": [enc(e.symbols.decode(int(v))) for v in u], "ix": t, "b64": b64(ix)})
        elif len(c) == 0 or (c.min() >= -(1 << 31) and c.max() < 1 << 31):
            t, a = ints(c)
            out.append({"t": t, "b64": b64(a)})
        else:
            out.append({"t": "f64", "b64": b64(c.astype(np.float64))})
    return {"n": int(len(cols[0])) if cols else 0, "columns": out}


def _all_numbers(rows, c) -> bool:
    col = rows[:, c]
    return bool((((col & 1) == 0) | ((col & 3) == 3)).all())


def _next_state(e, p, q):
    """A view's state p after a run: its rows less those its del rules derived (p__del), plus
    those its add rules derived (p__add) - by row hashes on the tensors, so a large state (a
    board, a cache) costs a pass over its rows, no rule evaluation, no row decoded. None: it
    stays as it is. (q: p__next, the rules' own name for it, not evaluated.)"""
    import torch
    an, dn = q.replace("__next", "__add", 1), q.replace("__next", "__del", 1)
    size = lambda name: len(e.rels[name]) if name in e.rels else 0
    if not size(an) and not (size(dn) and size(p)):   # (nothing added, nothing taken: no rows made - a
        return None                                    #  Rust result's are copied out only when read)
    from .. import core as pcore
    if pcore.available() and e.device.type == "cpu" and hasattr(pcore._rs, "next_state_rel"):   # (in Rust:
        k = e.arity.get(p, e.arity.get(q, 1))    # p, p__add and p__del read as the handles they are, and
        handle = lambda name: (None if name not in e.rels or not len(e.rels[name]) else e.rels[name].core  # the
                               if e.rels[name].core is not None else pcore._rs.CoreRel(k, pcore._np(e.rels[name].rows, k)))
        got = pcore._rs.next_state_rel(k, handle(p), handle(an), handle(dn))   # new state a Rust relation: the
        if got is None:                                                          # facts view it, no copy)
            return None
        return got[0], ("rows",) + tuple(got[1])
    if pcore.available() and e.device.type == "cpu" and hasattr(pcore._rs, "next_state"):
        import numpy as np
        k = e.arity.get(p, e.arity.get(q, 1))
        handle = lambda name: (None if name not in e.rels or not len(e.rels[name]) else e.rels[name].core
                               if e.rels[name].core is not None else pcore._rs.CoreRel(k, pcore._np(e.rels[name].rows, k)))
        cur = e.rels[p].rows if p in e.rels and len(e.rels[p]) else None
        got = pcore._rs.next_state(k, np.ascontiguousarray(cur.numpy()) if cur is not None else np.zeros((0, k), np.int64),
                                   handle(an), handle(dn))
        if got is None:
            return None
        return torch.from_numpy(got[0]), ("rows",) + tuple(got[1])
    rel = lambda name: e.rels[name].rows if name in e.rels else None
    cur, add, gone = rel(p), rel(an), rel(dn)
    k = e.arity.get(p, e.arity.get(q, 1))
    empty = lambda: torch.empty((0, k), dtype=torch.int64, device=e.device)
    cur = empty() if cur is None else cur
    has_add, has_del = add is not None and len(add), gone is not None and len(gone) and len(cur)
    if not has_add and not has_del:
        return None
    hc = _row_hash(cur.cpu()) if len(cur) else torch.empty(0, dtype=torch.int64)
    keep = torch.ones(len(cur), dtype=torch.bool)
    if has_del:
        keep = ~_members(hc, _row_hash(gone.cpu()).sort().values)
    kept = cur[keep.to(cur.device)]
    # (its version: the rows' fingerprint - the same rows again, the same version - from the hashes at hand)
    version = lambda h: ("rows", int(len(h)), int(h.sum()), int(((h ^ (h >> 29)) * -4658895280553007687).sum()))
    if has_add:
        ha = _row_hash(add.cpu())
        new = ~_members(ha, hc[keep].sort().values)   # (added: those not already kept)
        if not bool(keep.all()) or bool(new.any()):
            return torch.cat([kept, add[new.to(add.device)]]), version(torch.cat([hc[keep], ha[new]]))
        return None
    return (kept, version(hc[keep])) if not bool(keep.all()) else None


def _same_set(e, p, q) -> bool:
    """Do relations p and q of an engine hold the same rows (sets: in any order)? By a fingerprint
    of their rows (two sums of row hashes: different sets agree with a chance of about 2^-128),
    with no row decoded - a view's state is compared with its next one after every run."""
    rp = e.rels[p].rows if p in e.rels else None
    rq = e.rels[q].rows if q in e.rels else None
    np_, nq = (0 if rp is None else len(rp)), (0 if rq is None else len(rq))
    if np_ != nq:
        return False
    if np_ == 0:
        return True
    if rp is rq:
        return True
    hp, hq = _row_hash(rp.cpu()), _row_hash(rq.cpu())
    mix = lambda h: ((h ^ (h >> 29)) * -4658895280553007687).sum()
    return bool(hp.sum() == hq.sum()) and bool(mix(hp) == mix(hq))


def _members(x, sorted_keys):
    """Which of x are among sorted_keys (a sorted tensor)."""
    import torch
    if len(sorted_keys) == 0:
        return torch.zeros(len(x), dtype=torch.bool)
    i = torch.searchsorted(sorted_keys, x).clamp(max=len(sorted_keys) - 1)
    return sorted_keys[i] == x


def _row_hash(rows):
    """A 64-bit hash of each row of ids (a tensor on the host): rows that differ hash apart
    but for a chance of about 2^-64 a pair."""
    import torch
    h = torch.zeros(len(rows), dtype=torch.int64)
    for c in range(rows.shape[1]):
        x = rows[:, c]
        x = (x ^ (x >> 31)) * -7046029254386353131   # (splitmix64's steps, wrapping)
        x = (x ^ (x >> 27)) * -4658895280553007687
        h = h * 1099511628211 + (x ^ (x >> 31))
    return h


def vtype(v) -> str:
    from ..parser import Compound
    if isinstance(v, bool):
        return "sym"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, Compound):
        return "term"
    return "sym"


NEW_PROGRAM = """% A new program. Write facts and rules; Run (Ctrl/Cmd-Enter) evaluates them, Save writes
% the file. Ask a query below; "why" shows the rules that answer it.

edge(a, b). edge(b, c).
path(X, Y) :- edge(X, Y).
path(X, Z) :- path(X, Y), edge(Y, Z).

% ?- path(a, X).
"""


def _plain(x):
    """Values of an explanation as JSON can carry them (a string's text, a term's)."""
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if x is None or isinstance(x, (bool, int, float, str)):
        return x
    return enc(x)


def column_classes(prog) -> dict:
    """{(relation, column): class}: columns that hold the same kind of value, because one rule
    variable occurs in both (or two are equated): the union of every rule's positions."""
    from ..parser import Atom, Cmp, Neg, Var
    parent: dict = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    linked = set()
    for r in prog.rules:
        pos: dict = {}
        for a in [r.head] + [l.atom if isinstance(l, Neg) else l for l in r.body if isinstance(l, (Atom, Neg))]:
            for c, t in enumerate(a.args):
                find((a.pred.removesuffix("#0"), c))
                if isinstance(t, Var) and not t.name.startswith("_"):
                    pos.setdefault(t.name, []).append((a.pred.removesuffix("#0"), c))
        for l in r.body:
            if isinstance(l, Cmp) and l.op == "=" and isinstance(l.left, Var) and isinstance(l.right, Var):
                if l.left.name in pos and l.right.name in pos:
                    union(pos[l.left.name][0], pos[l.right.name][0])
        for ps in pos.values():
            for q in ps[1:]:
                union(ps[0], q)
            if len(ps) > 1:
                linked.update(ps)
    roots = {}
    return {k: (roots.setdefault(find(k), len(roots)), k in linked) for k in list(parent)}


def column_names(prog) -> dict:
    """{relation: [a name per column or None]}: the variables its rules' heads use there (the
    most common one; T1 in a head is T: a stage's next value), for axes and table headers."""
    import collections
    from ..parser import Var
    seen: dict = {}
    for r in prog.rules:
        if not r.body:
            continue
        p = r.head.pred.removesuffix("#0")
        for c, t in enumerate(r.head.args):
            v = getattr(t, "var", t)
            if isinstance(v, Var) and not v.name.startswith("_"):
                seen.setdefault(p, {}).setdefault(c, collections.Counter())[v.name.rstrip("0123456789") or v.name] += 1
    return {p: [cs[c].most_common(1)[0][0] if c in cs else None for c in range(max(cs) + 1)]
            for p, cs in seen.items()}


def describe(name, rows, derived, extra=None) -> dict:
    """A relation for the page: rows (capped), column types, ranges, distinct counts."""
    rows = list(rows)
    arity = len(rows[0]) if rows else (extra or {}).get("arity", 0)
    types, ranges, distinct = [], [], []
    for c in range(arity):
        col = [r[c] for r in rows]
        ts = {vtype(v) for v in col}
        t = ts.pop() if len(ts) == 1 else ("float" if ts <= {"int", "float"} else "mixed")
        types.append(t)
        nums = [v for v in col if isinstance(v, (int, float)) and not isinstance(v, bool)]
        ranges.append([min(nums), max(nums)] if nums and t in ("int", "float") else None)
        try:
            distinct.append(len(set(col)))
        except TypeError:
            distinct.append(len(col))
    nodes = []
    if arity:
        seen = set()
        for r in rows[:NODE_SAMPLE]:
            for v in r[:2]:
                try:
                    if v not in seen:
                        seen.add(v)
                except TypeError:
                    pass
        nodes = [json.dumps(enc(v), sort_keys=True) for v in seen]
    counts = {}   # small-domain integer columns: every value's count (over all rows, not the sent ones)
    for c in range(arity):
        if types[c] == "int" and distinct[c] <= 200 and len(rows) > ROW_CAP // 4:
            cnt: dict = {}
            for r in rows:
                cnt[r[c]] = cnt.get(r[c], 0) + 1
            counts[c] = sorted(cnt.items())
    overlap = 0.0
    if arity >= 2:
        try:
            a, b = {r[0] for r in rows}, {r[1] for r in rows}
            overlap = len(a & b) / max(1, min(len(a), len(b)))
        except TypeError:
            pass
    d = {"name": name, "arity": arity, "count": len(rows), "derived": derived, "types": types,
         "ranges": ranges, "distinct": distinct, "sample_nodes": nodes, "overlap": overlap, "counts": counts,
         "rows": [[enc(v) for v in r] for r in rows[:ROW_CAP]]}
    d.update(extra or {})
    return d


def describe_big(name, e, p, derived) -> dict:
    """A large relation, described from its id tensor where it is (one row per tuple, ints
    stored as 2v, symbols and terms as 4j + 1, floats as 4j + 3): ranges, distinct counts and
    value counts computed there; only the rows sent to the page are decoded."""
    import torch
    rows = e.rels[p].rows
    n, arity = rows.shape
    dec = e.symbols.decode
    cap = max(1000, CELL_CAP // max(1, arity))
    sample = [tuple(dec(v) for v in r) for r in rows[:cap].cpu().tolist()]
    types, ranges, distinct, counts, values, uniq = [], [], [], {}, {}, []
    for c in range(arity):
        col = rows[:, c]
        u, k = torch.unique(col, return_counts=True)
        uniq.append(u)
        ints = bool(((u & 1) == 0).all())
        floats = not ints and bool(((u & 3) == 3).all())
        t = "int" if ints else "float" if floats else None
        if t is None:
            ts = {vtype(r[c]) for r in sample}
            t = ts.pop() if len(ts) == 1 else "mixed"
        types.append(t)
        distinct.append(len(u))
        if t == "int":
            off = e.symbols.off
            lo, hi = (u[0] >> 1).item() - off, (u[-1] >> 1).item() - off
            ranges.append([lo, hi])
            if len(u) <= 200:
                counts[c] = list(zip(((u >> 1) - off).tolist(), k.tolist()))
            if len(u) <= 5000:
                values[c] = ((u >> 1) - off).tolist()
        elif t == "float":
            ranges.append([dec(u[0].item()), dec(u[-1].item())])
        else:
            ranges.append(None)
    overlap = 0.0
    if arity >= 2 and len(uniq[0]) and len(uniq[1]):
        u0, u1 = uniq[0], uniq[1]   # (sorted: a search, not isin - which compares all pairs on MPS)
        at = torch.searchsorted(u1, u0).clamp_(max=len(u1) - 1)
        overlap = (u1[at] == u0).sum().item() / max(1, min(len(u0), len(u1)))
    nodes = []
    if arity:
        seen = set()
        for r in sample[:NODE_SAMPLE]:
            for v in r[:2]:
                try:
                    seen.add(v)
                except TypeError:
                    pass
        nodes = [json.dumps(enc(v), sort_keys=True) for v in seen]
    return {"name": name, "arity": arity, "count": n, "derived": derived, "types": types,
            "ranges": ranges, "distinct": distinct, "sample_nodes": nodes, "overlap": overlap,
            "counts": counts, "values": values, "big": True,
            "rows": [[enc(v) for v in r] for r in sample]}


def queries_of(text: str) -> list[dict]:
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        m = QUERY.match(line)
        if m:
            ans, j = [], i + 1
            while j < len(lines) and lines[j].startswith(ANSWER):
                ans.append(lines[j][len(ANSWER):])
                j += 1
            out.append({"line": i + 1, "goal": m.group(1).strip(), "expected": ans})
    return out


def _devices() -> list[str]:
    import torch
    return ["cpu"] + (["mps"] if torch.backends.mps.is_available() else []) + (["cuda"] if torch.cuda.is_available() else [])


def title_of(text: str, name: str) -> str:
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("%"):
            s = s.lstrip("%").strip()
            if s:
                return s
        elif s:
            break
    return name


# ----------------------------------------------------------------------------- evaluation
class Evaluation:
    """One program evaluated: the toplevel session (for queries) and the page's data."""

    def __init__(self, path: Path, text: str, device: str, name: str | None = None):
        self.path, self.text, self.device = path, text, device
        self.name = name or path.name
        self.session = None
        self.data = {}

    def run(self):
        t0 = time.perf_counter()
        d = {"name": self.name, "title": title_of(self.text, self.path.name), "source": self.text,
             "queries": [] if QUERIES_OFF.search(self.text) else queries_of(self.text), "relations": [], "views": [], "error": None,
             "kind": self.path.suffix[1:], "device": self.device, "devices": _devices()}
        try:
            if self.path.suffix == ".pl":
                d["relations"], d["note"] = [], "SWI-Prolog with library(gpu): the queries run in SWI-Prolog"
            else:
                self._run_lp(d)
        except Exception as ex:   # (a parse error, an unsafe rule: shown on the page)
            msg = str(ex)
            m = re.search(r":(\d+)(?::|\b)", msg)
            d["error"] = {"message": msg, "line": int(m.group(1)) if m else None,
                          "trace": traceback.format_exc(limit=3)}
        d["views"] = V.infer(d["relations"], self.text) if not d["error"] else []
        if d.get("answers"):   # (on demand: the queries' answers are the picture)
            d["views"].insert(0, {"kind": "answers", "rels": [], "params": {}, "title": "answers"})
        # the program's own page first: a game, a tool, played on its rules - and an example in
        # parts (gpu/neural) names each part's page, a play tab each, in the order written
        d["views"][:0] = [{"kind": "app", "rels": [], "params": {"src": src},
                           "title": "play: " + src, "hinted": True} for src in APP_HINT.findall(self.text)]
        def needs_rows(v, n):   # (a histogram of a counted column needs only the counts)
            col = v.get("params", {}).get("col")
            return v["kind"] != "table" and not (v["kind"] == "histogram" and col is not None and
                                                 str(col) in {str(k) for k in next(r for r in d["relations"]
                                                                                    if r["name"] == n).get("counts", {})})
        pictured = {n for v in d["views"] for n in v["rels"] if needs_rows(v, n)}
        for r in d["relations"]:   # (a relation only in the tables: the rows a table shows)
            if r["name"] not in pictured and len(r["rows"]) > 500:
                r["rows"] = r["rows"][:500]
        d["seconds"] = round(time.perf_counter() - t0, 4)
        self.data = d
        return d

    def _run_lp(self, d):
        from .. import repl, render
        from ..parser import parse
        out = io.StringIO()
        s = repl.Session(out=out, device=self.device)
        tmp = None
        path = self.path
        if self.text != (self.path.read_text() if self.path.exists() else None):
            # edited text, not saved: a file beside the original (its #includes resolve alike)
            tmp = self.path.with_name(f".{self.path.stem}.web{self.path.suffix}")
            tmp.write_text(self.text)
            path = tmp
        try:
            repl.consult(s, str(path))
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        self.session = s
        d["warnings"] = []   # (the toplevel's: singleton variables - often a misspelt name)
        for w in out.getvalue().splitlines():
            m = re.match(r"Warning: .*?:(\d+): (.*)", w)
            if m:
                d["warnings"].append({"line": int(m.group(1)), "message": m.group(2)})
        prog = parse(s.source().text, conditional=True)
        derived = {r.head.pred for r in prog.rules if r.body}
        d["demand"] = s.demand_mode()
        from ..explain import program_graph
        from ..parser import by_arity
        d["program"] = program_graph(by_arity(prog), None if d["demand"] else s.model())
        if d["demand"]:   # (no complete model: the facts, and the queries' answers on demand)
            from ..parser import Const
            facts: dict = {}
            for a in prog.facts:   # (ground facts only: app([], L, L) is a rule's worth of data, not a row)
                if all(isinstance(t, Const) for t in a.args):
                    facts.setdefault(a.pred, []).append(tuple(t.value for t in a.args))
            d["relations"] = [describe(p.split("#")[0], rows, False) for p, rows in sorted(facts.items())
                              if not render.internal(p)]
            self._classes(d["relations"], prog)
            d["answers"] = self._answers(d["queries"])
            d["note"] = "evaluated on demand (magic sets): the facts, and the answers of the file's queries"
            return
        e = s.model()
        d["eval_seconds"] = round(s.last_time, 4)
        rels = []
        for p in render.predicates(e):
            name = p.removesuffix("#0")
            if p in e.clp:
                m, k = e.clp[p]
                if p in e.wclp or e.dom.name == "fd":
                    rows = e.solutions(p, 0, e.dom.D - 1)
                    rels.append(describe(name, sorted(rows, key=repl._order), p in derived,
                                         {"constrained": True, "m": m, "k": k, "domain": e.dom.name}))
                else:
                    crow = [tuple(g) + (", ".join(cs) or "true",) for g, cs in render.constraint_rows(e, p)]
                    extra = {"constrained": True, "m": m, "k": k, "domain": e.dom.name}
                    if k == 2:
                        pts = e.solutions(p, *POINTS)
                        extra["points"] = [[enc(v) for v in r] for r in sorted(pts, key=repl._order)[:ROW_CAP]]
                        extra["point_range"] = list(POINTS)
                    r = describe(name, crow, p in derived, extra)
                    r["types"][-1] = "text"
                    rels.append(r)
                continue
            if p in e.rels and len(e.rels[p]) > BIG_ROWS and not p.endswith("#0"):
                rels.append(describe_big(name, e, p, p in derived))
                continue
            rows = sorted(e.tuples(p), key=repl._order)
            if p.endswith("#0"):
                rows = [("true",)] if rows else []
            rels.append(describe(name, rows, p in derived))
        self._classes(rels, prog)
        d["relations"] = rels

    def _answers(self, queries) -> list[dict]:
        """A program evaluated on demand has no model to draw: its pictures are the answers of
        the queries written in the file, asked now ({goal, names, rows}, rows capped)."""
        out = []
        for q in queries:
            try:
                r = self.query(q["goal"])
            except Exception as ex:   # (a query the toplevel cannot answer: shown as its error)
                r = {"lines": [f"ERROR: {ex}"], "names": [], "rows": []}
            out.append({"goal": q["goal"], "line": q["line"], "names": r["names"], "rows": r["rows"][:200],
                        "count": len(r["rows"]), "lines": r["lines"][:40]})
        return out

    @staticmethod
    def _classes(rels, prog):
        cls = column_classes(prog)
        names = column_names(prog)
        for r in rels:
            r["columns"] = names.get(r["name"], [None] * r["arity"])[:r["arity"]]
            r["classes"] = [cls.get((r["name"], c), (None, False))[0] for c in range(r["arity"])]
            r["linked"] = [cls.get((r["name"], c), (None, False))[1] for c in range(r["arity"])]

    def slice(self, rel: str, col: int, value) -> dict:
        """The rows of a relation whose column `col` holds `value` (an integer): a stage of a
        large stage-indexed relation, for the page to draw one at a time."""
        e = self.session.engine if self.session else None
        pred = rel if e is not None and rel in e.rels else rel + "#0"
        if e is None or pred not in e.rels:
            return {"rows": []}
        rows = e.rels[pred].rows
        sel = rows[rows[:, col] == 2 * int(value)]
        cap = max(1000, CELL_CAP // max(1, rows.shape[1]))
        dec = e.symbols.decode
        return {"rows": [[enc(dec(v)) for v in r] for r in sel[:cap].cpu().tolist()], "count": len(sel)}

    # -- explanations (pdl/explain.py): why a tuple holds, why not, a goal's proofs, each rule's work
    def explainer(self):
        if self.path.suffix == ".pl" or self.session is None:
            raise ValueError("explanations need a pdl program that loaded")
        if self.session.demand_mode():
            raise ValueError("this program is evaluated on demand (magic sets): it has no complete model "
                             "to explain")
        if getattr(self, "_explainer", None) is None:
            from ..explain import Explainer
            self._explainer = Explainer(self.session)
        return self._explainer

    def target(self, b: dict):
        """The tuple or pattern asked about: {atom: "p(a, _)"} (source text), or {pred, row}
        (a row as the page has it: values as enc() wrote them; None for any value)."""
        from ..explain import display
        ex = self.explainer()
        if b.get("atom"):
            from ..parser import Atom, Const, parse
            r = parse(f"x__ :- {b['atom'].strip().rstrip('.')}.", defined={(display(p), n) for p, n in ex.e.arity.items()})
            a = next(l for l in r.rules[-1].body if isinstance(l, Atom))
            name, vals = a.pred, [t.value if isinstance(t, Const) else None for t in a.args]
        else:
            name, vals = b["pred"], b["row"]
        n = len(vals)
        pred = next((p for p in (name, f"{name}/{n}") if ex.e.arity.get(p) == n), None)
        if pred is None:
            raise ValueError(f"no predicate {display(name)}/{n}")
        if not b.get("atom"):   # (the page's encoded values: matched against the relation's tuples)
            for row in ex.rows(pred):
                if all(v is None or enc(x) == v for x, v in zip(row, vals)):
                    if all(v is not None for v in vals):
                        return pred, tuple(row)
            vals = [v["f"] if isinstance(v, dict) and "f" in v else v for v in vals]
        return pred, tuple(vals)

    def why(self, b: dict) -> dict:
        pred, vals = self.target(b)
        return _plain(self.explainer().why(pred, vals))

    def why_not(self, b: dict) -> dict:
        pred, vals = self.target(b)
        return _plain(self.explainer().why_not(pred, vals))

    def explain(self, goal: str) -> dict:
        ex = self.explainer()
        out = ex.query(goal.strip().rstrip("."))
        for a in out["answers"]:
            a["row"] = [enc(v) for v in a["row"]]
        return _plain(out)

    def profile(self) -> dict:
        return _plain(self.explainer().profile())

    def query(self, goal: str) -> dict:
        """The toplevel's answer (as printed), and the answers as rows when it has variables."""
        if self.path.suffix == ".pl":
            return self._query_swi(goal)
        from .. import repl
        if self.session is None:
            return {"lines": ["ERROR: the program did not load"], "names": [], "rows": []}
        s = self.session
        out = io.StringIO()
        s.out = out
        t0 = time.perf_counter()
        repl.Toplevel(s).run(goal.rstrip(". "))
        lines = out.getvalue().splitlines()
        names, rows = [], []
        try:
            if s.constrained_atom(goal.rstrip(". ")) is None:
                names = [n for n in repl.goal_vars(goal.rstrip(". "))]
                if names and not any(l.startswith("ERROR") for l in lines):
                    rows = [[enc(v) for v in r] for r in s.answers(names, goal.rstrip(". "))[:ROW_CAP]]
        except Exception:
            names, rows = [], []
        return {"lines": lines, "names": names, "rows": rows, "seconds": round(time.perf_counter() - t0, 4)}

    def _query_swi(self, goal):
        from .. import swi
        from ..swi import SWI_ANSWERS
        pl = swi.init_prolog()
        cwd = os.getcwd()
        os.chdir(self.path.parent)
        try:
            if getattr(self, "_consulted", None) != self.text:
                pl.consult(str(self.path))
                pl.consult("tour_answers", SWI_ANSWERS)
                self._consulted = self.text
            lines = list(pl.query_once("tour_answers(T, L)", {"T": goal.rstrip(". ")})["L"])
        except Exception as ex:
            lines = [f"ERROR: {ex}"]
        finally:
            os.chdir(cwd)
        return {"lines": lines, "names": [], "rows": []}


DEFER_MS = 60   # (a program beside that has taken longer: its runs come in the page's next request)
_NEGATIVES = 1 << 10   # (a page's numbers go below zero now and then: room for them from the start)


def _negatives(text: str, domain: dict, device: str) -> int:
    """The room for negative integers a view's engine (or one beside it) starts with: none for a
    program over finite domains (it may have weighted sums, which take no negative integers), nor
    on a GPU (its fused kernels run with no offset)."""
    if str(device) != "cpu" or domain.get("domain") == "fd" or re.search(r"domain\(\s*fd", text):
        return 0
    return _NEGATIVES


def _with_domain(src, domain: dict) -> str:
    """A read program's text; its :- domain (and fd size, limit) noted in domain, for its Engine."""
    for k in ("domain", "fd_size", "fd_limit"):
        if getattr(src, k) is not None:
            domain.setdefault(k, getattr(src, k))
    return src.text


def _same(a, b) -> bool:
    """The same rows? a, b: (id tensor or None, the engine's integer offset) - ids of one engine,
    whose integer ids grow with its offset (Engine._rebias)."""
    (x, off), (y, off0) = a, b
    if x is None or y is None:
        other = y if x is None else x
        return other is None or other.shape[0] == 0
    if x is y and off == off0:
        return True
    if x.shape != y.shape:
        return False
    import torch
    if off != off0:   # (the offset grew: the old integer ids as they are now)
        y = torch.where((y >= 0) & ((y & 1) == 0), y + 2 * (off - off0), y)
    if torch.equal(x, y):
        return True
    if x.dim() != 2 or not x.shape[0]:   # (rows are a set: the same rows in another order are the same -
        return False                     #  by a fingerprint of row hashes, no sort: see _same_set)
    hx, hy = _row_hash(x.cpu()), _row_hash(y.cpu())
    mix = lambda h: ((h ^ (h >> 29)) * -4658895280553007687).sum()
    return bool(hx.sum() == hy.sum()) and bool(mix(hx) == mix(hy))


def _run_sub(sub) -> bool:
    """Run a program beside within the view's limits for it (time_limit(P, Ms): a run stops at
    Ms; memory_limit(P, MB): a join that would take more stops it). A run cut short leaves its
    answers out of the view (its relations are partial) and is reported by timed_out(P, Ms) or
    too_large(P) in the view's next run. True: it ran to the end."""
    se = sub["engine"]
    from ..engine import Timeout
    if sub.get("mem") is not None:
        se.mem_budget = sub["mem"]
    try:
        se.run(timeout=sub.get("limit"))
    except Timeout:
        se.timed_out = True
        if sub.pop("cancel", False):   # (cancelled: what it was given changed while it ran apart - run again)
            sub["cut"], sub["stale"] = ("cancel", 0), True
            return False
        sub["cut"] = sub["cut_new"] = ("time", int(round(sub["limit"] * 1000)))
        return False
    except MemoryError:
        sub["cut"] = sub["cut_new"] = ("memory", 0)
        se.timed_out = True   # (its relations are partial too: the next run starts afresh)
        return False
    sub.pop("cut", None)
    sub.pop("cancel", None)
    return True


def _apart(sub):
    """A run of a program beside with a time limit, in a thread of its own, outside the server's
    lock: the page stays live while it works (the view's own timer asks for what it finds), and
    what the view gives it is held back meanwhile - a change cancels the run (its deadline set
    to now: it stops at its next check), and it runs again on what it is given then."""
    sub["engine"].stop = False   # (a stop meant for an earlier run: not this one's)
    sub.pop("cancel", None)

    def work():
        t = time.perf_counter()
        try:
            _run_sub(sub)
        except Exception as x:   # (an error: its answers are none, the view is told - failed(P, Text))
            traceback.print_exc()
            sub["engine"].timed_out = True
            sub["cut"] = sub["cut_new"] = ("error", f"{type(x).__name__}: {x}")
        sub["ms"] = (time.perf_counter() - t) * 1000
        sub["ran_now"] = True
    sub["stale"] = sub["pending"] = False
    th = sub["thread"] = threading.Thread(target=work, daemon=True, name="program beside, apart")
    _start(th)


def _running_apart(sub) -> bool:
    th = sub.get("thread")
    return th is not None and th.is_alive()


BACKGROUND_SIZE = 1 << 20   # (a program beside this large (its text, characters) is built in the background)


def _built_engine(text: str, device: str, negatives: int, domain: dict) -> bytes:
    """(in a process of its own: _engine_apart) A program's engine, made and not run, pickled."""
    import pickle

    from ..engine import Engine
    from ..parser import parse
    from ..program import maybe_directives
    return pickle.dumps(Engine(text if maybe_directives(text) else parse(text), device=device,
                               negatives=negatives, **domain), protocol=5)


def _is_proxy(se) -> bool:
    """A program beside living in a worker process (pdl/web/worker.py)?"""
    return se is not None and type(se).__name__ == "EngineProxy"


def _engine_apart(text: str, device: str, negatives: int, domain: dict):
    """A large program's engine (on the CPU) made in another process: its parse and its facts'
    loading - seconds of Python - leave the server's own steps their whole speed (one thread's
    Python at a time in a process); it comes back pickled, loaded in a few hundredths of a
    second. None: it could not be (the engine is then made here)."""
    import multiprocessing
    import pickle
    from concurrent.futures import ProcessPoolExecutor
    try:
        with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as ex:
            return pickle.loads(ex.submit(_built_engine, text, device, negatives, domain).result())
    except Exception as x:
        print(f"pdl: building a program apart failed ({x}); building it here", file=sys.stderr)
        return None


class Workspace:
    """The served files, their evaluations (cached by content) and change notices."""

    def __init__(self, roots, device: str):
        """roots: a directory or a file, or several (then a program's name is dir/file)."""
        roots = [roots] if isinstance(roots, (str, Path)) else list(roots)
        self.sources = [(Path(r) if Path(r).is_dir() else Path(r).parent,
                         None if Path(r).is_dir() else Path(r).name) for r in roots]
        self.root = self.sources[0][0]
        self.device = device
        self.lock = threading.Lock()          # (one evaluation at a time: one GPU, one engine)
        self.cache: dict = {}                 # (name, text digest, device) -> Evaluation
        self.mtimes = {self.name_of(p): p.stat().st_mtime for p in self.all_files()}
        self.version = 0
        self.changed = threading.Condition()
        self.sessions: dict = {}
        self.closing = threading.Event()      # (set: the server stops - the watcher and event streams end)

    def source_of(self, p: Path):
        """The source directory a file is in (its group), else None."""
        rp = p.resolve()
        for d, _ in self.sources:
            if rp.is_relative_to(d.resolve()):
                return d
        return None

    def name_of(self, p: Path) -> str:
        """A file's name for the page: its path in its source directory (an example's directory
        and all: lp/tsp/tsp.lp), and the directory's name first when there are several."""
        d = self.source_of(p)
        rel = p.resolve().relative_to(d.resolve()).as_posix() if d is not None else p.name
        return rel if len(self.sources) == 1 else f"{d.name if d is not None else p.parent.name}/{rel}"

    @staticmethod
    def main_of(sub: Path) -> Path | None:
        """An example's directory: its main program, named after it (vaults/vaults.lp, else .pl)."""
        for ext in (".lp", ".pl"):
            f = sub / (sub.name + ext)
            if f.is_file():
                return f
        return None

    def files(self) -> list[Path]:
        """The programs listed: each example's main program (an example is a directory of its
        own, its helpers beside the main one), and programs lying loose in a source directory."""
        out = []
        for d, only in self.sources:
            if only is not None:
                out += [d / only]
                continue
            for p in sorted(d.iterdir()):
                if p.name.startswith(".") or p.name == "__pycache__":
                    continue
                if p.is_file() and p.suffix in TYPES:
                    out.append(p)
                elif p.is_dir() and (m := self.main_of(p)) is not None:
                    out.append(m)
        return out

    def all_files(self) -> list[Path]:
        """Every program file served, helpers too (watched: an edit anywhere reloads the page)."""
        out = []
        for d, only in self.sources:
            if only is not None:
                out.append(d / only)
                continue
            out += sorted(p for p in d.rglob("*") if p.is_file() and p.suffix in TYPES | {".view"}
                          and not any(part.startswith(".") or part == "__pycache__" for part in p.relative_to(d).parts))
        return out

    def resolve(self, name: str, suffixes) -> Path:
        """A file named as the page names it (group/example/file), within its source directory."""
        for d, only in self.sources:
            if len(self.sources) > 1:
                group, _, rest = name.partition("/")
                if group != d.name:
                    continue
            else:
                rest = name
            f = (d / rest).resolve()
            if f.is_relative_to(d.resolve()) and f.suffix in suffixes and f.is_file():
                return f
            if "/" not in rest:   # (a bare file name, as before examples had directories: the one file so named)
                hits = [p for p in d.glob("*/" + rest) if p.is_file() and p.suffix in suffixes]
                if len(hits) == 1:
                    return hits[0].resolve()
        raise ValueError(f"no such file: {name}")

    def path(self, name: str) -> Path:
        try:
            return self.resolve(name, TYPES)
        except ValueError:
            raise ValueError(f"no such program: {name}") from None

    def example_files(self, name: str) -> list[dict]:
        """The files of the example a program is the main one of (its directory): the helpers the
        page shows as tabs - the program's other Datalog files, and its notes - each with its size."""
        p = self.path(name)
        d = self.source_of(p)
        if d is None or p.parent.resolve() == d.resolve():   # (a loose program: no example directory)
            return []
        out = []
        for f in sorted(p.parent.rglob("*")):
            if f.is_file() and f != p and f.suffix in TYPES | {".view", ".md"} \
                    and not any(part.startswith(".") or part == "__pycache__" for part in f.relative_to(p.parent).parts):
                out.append({"name": self.name_of(f), "size": f.stat().st_size, "kind": f.suffix[1:]})
        return out

    def listing(self) -> list[dict]:
        out = []
        for p in self.files():
            text = p.read_text()
            out.append({"name": self.name_of(p), "title": title_of(text, p.name), "mtime": p.stat().st_mtime,
                        "group": (self.source_of(p) or p.parent).name if len(self.sources) > 1 else None})
        return out

    def device_for(self, text: str, device: str | None) -> str:
        """The page's choice, else the program's (a `%! device mps` comment), else the server's."""
        from ..cli import _device
        m = DEVICE_HINT.search(text)
        want = device or (m.group(1) if m else None) or self.device
        try:
            want = _device(want)
        except Exception:
            return self.device
        return want if want in _devices() else self.device   # (no such device here: the server's)

    def evaluation(self, name: str, text: str | None = None, device: str | None = None) -> Evaluation:
        path = self.path(name)
        text = path.read_text() if text is None else text
        dev = self.device_for(text, device)
        key = (name, hashlib.sha1(text.encode()).hexdigest(), dev)
        with self.lock:
            ev = self.cache.get(key)
            if ev is None:
                ev = Evaluation(path, text, dev, name)
                ev.run()
                for k in [k for k in self.cache if k[0] == name]:   # (one per program: the latest)
                    del self.cache[k]
                self.cache[key] = ev
            return ev

    def query(self, name, text, goal, device=None) -> dict:
        ev = self.evaluation(name, text, device)
        with self.lock:
            return ev.query(goal)

    def slice(self, name, text, device, rel, col, value) -> dict:
        ev = self.evaluation(name, text, device)
        with self.lock:
            return ev.slice(rel, col, value)

    def save(self, name, text):
        self.path(name).write_text(text)

    BIG = 1_500_000   # (a file larger: generated data - shown as its first lines, read only)

    def view_source(self, name: str) -> dict:
        """A view's text (NAME.view: the program's page as rules), or another file of an example,
        for the editor; a large one (generated: weights, a memory) only its first 2000 lines."""
        f = self.view_path(name)
        if f.stat().st_size > self.BIG:
            with f.open() as fh:
                head = "".join(line for _, line in zip(range(2000), fh))
            return {"name": name, "source": head, "truncated": True, "size": f.stat().st_size}
        return {"name": name, "source": f.read_text()}

    def save_view(self, name: str, text: str):
        f = self.view_path(name)
        if f.stat().st_size > self.BIG:   # (shown truncated: never written back from the page)
            raise ValueError(f"{name} is generated data ({f.stat().st_size // 1024} KB): edit it with its tools, not here")
        f.write_text(text)

    def explanation(self, kind: str, b: dict) -> dict:
        """why / whynot / explain / profile of a program (as evaluated now: the edited source)."""
        ev = self.evaluation(b["name"], b.get("source"), b.get("device"))
        with self.lock:
            if kind == "why":
                return ev.why(b)
            if kind == "whynot":
                return ev.why_not(b)
            if kind == "explain":
                return ev.explain(b["goal"])
            return ev.profile()

    def new_program(self, group: str) -> dict:
        """A new program in the playground (a directory named playground): an example of its own,
        untitled-N/untitled-N.lp."""
        d = next((d for d, only in self.sources if only is None and d.name == group), None)
        if d is None or d.name != "playground":
            raise ValueError("new programs are made in the playground only")
        k = 1
        while (d / f"untitled-{k}").exists() or (d / f"untitled-{k}.lp").exists():
            k += 1
        (d / f"untitled-{k}").mkdir()
        path = d / f"untitled-{k}" / f"untitled-{k}.lp"
        path.write_text(NEW_PROGRAM)
        self.mtimes[self.name_of(path)] = path.stat().st_mtime
        return {"name": self.name_of(path)}

    # -- sessions: a program compiled once, then run again and again with new facts (a game)
    def open_session(self, name: str, source: str | None = None, device: str | None = None,
                     base: Path | None = None, program=None, domain: dict | None = None,
                     negatives: int = 0) -> dict:
        from ..engine import Engine
        import uuid
        from ..program import maybe_directives, read
        text = "" if program is not None else self.path(name).read_text() if source is None else source
        dev = self.device_for(text, device)
        t0 = time.perf_counter()
        domain = dict(domain or {})
        if maybe_directives(text):   # (includes: beside the program's file, not the server's cwd)
            text = _with_domain(read(text, base=str(base or self.path(name).parent)), domain)
        with self.lock:
            e = Engine(program if program is not None else text, device=dev, negatives=negatives, **domain)
        sid = uuid.uuid4().hex[:12]
        with self.lock:
            self.sessions[sid] = {"engine": e, "name": name, "used": time.time()}
            while len(self.sessions) > 16:   # (the least recently used go)
                del self.sessions[min(self.sessions, key=lambda k: self.sessions[k]["used"])]
        return {"id": sid, "device": dev, "ms": round((time.perf_counter() - t0) * 1000, 2),
                "arity": {p.removesuffix("#0"): a for p, a in e.arity.items() if "__" not in p}}

    def open_view(self, name: str, sources: dict | None = None, device: str | None = None,
                  keep: str | None = None) -> dict:
        """An app's view (NAME.view, pdl/view.py): compiled to a program, opened as a session,
        with an engine of its own for each program it runs beside (:- program(...)). The device:
        the page's choice, else a `%! device` hint of the view or its program, else the server's.
        sources: {file: text} for files it includes (the program as edited, not as saved).
        keep: an earlier session of the view, whose state (and its programs' carried state)
        the new one starts from (the rules edited, the game goes on)."""
        from ..engine import Engine
        from ..program import read
        from ..view import build
        path = self.view_path(name)
        text = sources[path.name] if sources and path.name in sources else path.read_text()   # (as edited)
        view_text = text
        program, meta = build(text, str(path.parent), sources)
        dev = self.device_for(meta["hints"], device)
        info = self.open_session(name, None, dev, program=program, domain=meta["domain"],
                                 negatives=_negatives("", meta["domain"], dev))
        s = self.sessions[info["id"]]
        e = s["engine"]
        res = lambda q, ar=e.arity: q if q in ar or "/" in q else q + "#0" if q + "#0" in ar else \
            next((k for k in ar if k.startswith(q + "/")), q)   # (p/0: p#0; a name of several arities: p/n)
        sticky = getattr(e, "_sticky_floats", {})   # (the pointer's coordinates: float columns from the start,
        for q in map(res, meta["events"]):   # so the first press keeps the run cache - see _infer_float_cols)
            if q.split(":")[-1].split("/")[0] in ("down", "drag", "up", "point") and e.arity.get(q) == 3:
                sticky.setdefault(q, set()).update({1, 2})
        e._sticky_floats = sticky
        def engine_name(k, v):   # (p/n where the engine has p at two arities, or p at another one)
            n = int(k.rsplit("/", 1)[1])
            return f"{v}/{n}" if f"{v}/{n}" in e.arity or e.arity.get(v, n) != n else v
        s["names"] = {k: engine_name(k, v) for k, v in meta["names"].items()}
        state = {res(p): res(q) for p, q in meta["state"].items()}
        # (only what the view reads runs: its own predicates - the scene, its state - and what
        # they depend on; the program's others, kept for its own queries, are left out)
        e.wanted = ({q for q in s["names"].values() if q} | set(state)) - set(state.values())   # (p__next: the server's work)
        e.wanted |= {q.replace("__next", x, 1) for q in state.values() for x in ("__add", "__del")}
        for inp in ("now", "seed"):   # (the page's clock and random number: large integers, wide - not in keys)
            q = s["names"].get(f"{inp}/1")
            if q and e.arity.get(q, 1) == 1:
                if q not in e.arity:
                    e.set_facts(q, [], arity=1)
                e.may_be_wide(q, {0})
        for ev in ("down", "drag", "up", "point"):   # (the pointer's coordinates: floats from the first step)
            q = s["names"].get(f"{ev}/3")
            if q and e.arity.get(q, 3) == 3:   # (a view's own point/2 is another predicate)
                if q not in e.arity:   # (one the rules don't read: known from the start all the same)
                    e.set_facts(q, [], arity=3)
                e.may_hold_floats(q, {1, 2})
        subs = {}
        old = self.sessions.get(keep) if keep else None
        own = DEVICE_HINT.search(view_text)   # (the page's choice, else the view's `%! device`, else its own, else the server's)
        local = set(LOCAL_ONLY.findall(view_text)) if in_browser() else set()
        swap = dict(BROWSER_FILE.findall(view_text)) if in_browser() else {}   # (%! in_browser NAME FILE)
        for nm, d in meta["programs"].items():   # (the programs beside: each in an engine of its own)
            if nm in local:   # (%! local_only NAME, in the visitor's browser: not run - its answers are
                continue      # none, and what the view gives it goes nowhere; the page says why: in_browser)
            if nm in swap:   # (in the visitor's browser: the program's smaller version - a character's rules,
                d = dict(d, file=swap[nm])   # without the case memory the site leaves out)
            dom = {}   # (its :- domain: the engine's; an edited text keeps its directives, the engine reads them)
            text = sources[d["file"]] if sources and d["file"] in sources else \
                _with_domain(read(f":- include('{d['file']}').", base=str(path.parent)), dom)
            sdev = self.device_for(text, device or (own.group(1) if own else None))
            subs[nm] = sub = {"engine": None, "given": {}, "got": {}, "stale": True, "ready": threading.Event(),
                              "carry": {}, "once": set(), "read": [], "write": [],
                              "text": text, "device": sdev, "domain": dom,
                              "write_names": [(res(q), q) for q in d["write"]]}   # (what the view gives it, before it is built)
            o = old["view"]["subs"].get(nm) if old and "view" in old else None
            if len(text) < BACKGROUND_SIZE:
                self._build_sub(sub, d, res, o)
            else:   # (a large one - a character's talk: built in the background when the view first needs
                sub["builder"] = threading.Thread(   # it - see _sync - not before: one thread's Python at a time)
                    target=self._build_sub, args=(sub, d, res, o, True), daemon=True, name=f"view {name}: {nm}")
        s["view"] = {"state": state, "subs": subs, "sent": {}}
        if old and "view" in old:   # (the state goes on in the new rules, where they still have it)
            with self.lock:
                for p in state:
                    if p in old["engine"].arity and p in e.arity:
                        e.set_facts(p, list(old["engine"].tuples(p)), arity=e.arity[p])
        return dict(info, device=dev, state=state, events=[res(x) for x in meta["events"]])

    def _build_sub(self, sub, d, res, old, background=False):
        """A program a view runs beside (sub: its text, device and domain): its engine made. A
        large one is built while the view already shows: the view's steps leave it out until it
        is ready (_sync), and a step that runs it waits for it (_wait_sub). old: it in an earlier
        session of the view (keep), whose carried state it starts from."""
        from ..engine import Engine
        from ..parser import parse
        from ..program import maybe_directives
        try:
            text, sdev, dom = sub["text"], sub["device"], sub["domain"]
            se = None
            if background and sdev == "cpu" and not in_browser() and os.environ.get("PDL_WORKERS", "4") != "0":   # (a large one: an engine
                from .worker import EngineProxy                                             # in a process of its own)
                try:
                    se = EngineProxy(text, sdev, _negatives(text, dom, sdev), dom,
                                     on_evict=lambda _p, sub=sub, d=d, res=res: self._evicted(sub, d, res))
                except Exception as x:
                    print(f"pdl: a worker for a program beside failed ({x}); building it here", file=sys.stderr)
                    se = None
            if se is None:
                parsed = text if maybe_directives(text) else parse(text)   # (parsed with no lock held: the view runs)
                if sdev == "cpu":
                    se = Engine(parsed, device=sdev, negatives=_negatives(text, dom, sdev), **dom)
                else:
                    with self.lock:   # (one GPU: one engine at a time on it)
                        se = Engine(parsed, device=sdev, negatives=_negatives(text, dom, sdev), **dom)
            sub.update({"carry": {res(a, se.arity): res(b, se.arity) for a, b in d["carry"].items()},
                        "once": {res(q, se.arity) for q in d.get("once", [])},
                        "read": [(res(q), res(q.split(":", 1)[1], se.arity)) for q in d["read"]],
                        "write": [(res(q), res(q.split(":", 1)[1], se.arity)) for q in d["write"]]})
            if old is not None and sub["carry"] and "builder" not in old:   # (its state: what its carry last moved in;
                old["ready"].wait()                                            # one never built has none)
                with self.lock:
                    if old["engine"] is not None:
                        for p, q in sub["carry"].items():
                            if q in old["engine"].arity and p in se.arity:
                                se.set_facts(p, list(old["engine"].tuples(q)), arity=se.arity[p])
                        se.run()
                        sub["stale"] = False
            elif background and not _is_proxy(se):   # (a first run here, in the background: its strata planned
                try:                                 # and its tables made now, not in the step that first uses it -
                    se.run()                         # no hitch; a worker did that itself)
                except Exception:
                    pass
            sub["engine"] = se
        except Exception as x:   # (in the background: the view goes on without it)
            if not background:
                raise
            sub["error"] = f"{d['file']}: {x}"
            print(f"pdl: a program beside the view failed to load: {sub['error']}", file=sys.stderr)
        finally:
            sub["ready"].set()

    def _evicted(self, sub, d, res):
        """A worker closed by the cap (pdl/web/worker.py): the program is left out until it is
        needed again, then built again (its state starts over)."""
        sub["engine"] = None
        sub["ready"] = threading.Event()
        sub["given"], sub["got"], sub["stale"] = {}, {}, True
        sub.pop("steps", None)
        sub["builder"] = threading.Thread(target=self._build_sub, args=(sub, d, res, None, True), daemon=True,
                                          name="view: a program beside, again")

    def _wait_sub(self, sub) -> bool:
        """(with the lock held) Wait for a program beside to be built - the lock let go meanwhile,
        for its build may need it. True: it is there."""
        if not sub["ready"].is_set():
            b = sub.pop("builder", None)
            if b:   # (not started yet: now)
                _start(b)
            self.lock.release()
            try:
                sub["ready"].wait()
            finally:
                self.lock.acquire()
        return sub["engine"] is not None

    def view_path(self, name: str) -> Path:
        """A view (NAME.view), a file of a program it runs beside (NAME.lp), or another file of an
        example (its helpers, its notes: the page's file tabs), in a source directory."""
        try:
            return self.resolve(name, (".view", ".lp", ".pl", ".md"))
        except ValueError:
            raise ValueError(f"no such view: {name}") from None

    def run_session(self, sid: str, facts: dict, want: list, carry: dict | None = None, steps: int = 1,
                    once=(), columns=False, settle: dict | None = None, delta: bool = False,
                    later: bool = False) -> dict:
        """Replace the facts of the given predicates, run (only what depends on changed facts
        is computed again), and read the wanted predicates. A simulation: carry {pred: source}
        makes source's rows pred's facts after each run (the next state the state, in the
        engine), for `steps` runs; the facts named in `once` (sparks, a click) hold for the
        first run only; the answers are read after the last run, before its carry. columns:
        the answers as base64 typed arrays (see col_json), not a JSON value per cell.
        settle {state: next} (a view's step, pdl/view.py): after the first run the `once` facts
        (the events) are gone, and the next state becomes the state, and the rules run again,
        until the state stays as it is (at most 32 runs); the answers are the last run's. Then
        columns may name the answers to send as columns, and delta: an answer the same as the
        one this session sent last is left out (the page keeps that one). later: a view's programs
        beside may leave a long run for the next request - the answer then says {"later": true},
        and the page asks again at once (it shows this one meanwhile: a click is never held up)."""
        t0 = time.perf_counter()
        steps = max(1, min(int(steps), 1000))
        with self.lock:
            s = self.sessions.get(sid)
            if s is None:
                raise ValueError("no such session (opened by an earlier server, or closed)")
            e = s["engine"]
            s["used"] = time.time()
            names = s.get("names", {})   # (a view's: its names in the engine, pdl/view.py)
            for pred, rows in facts.items():
                if rows and f"{pred}/{len(rows[0])}" in names:
                    pred = names[f"{pred}/{len(rows[0])}"]
                elif rows and pred not in e.arity and f"{pred}/{len(rows[0])}" in e.arity:   # (name/n: see by_arity)
                    pred = f"{pred}/{len(rows[0])}"
                e.set_facts(pred, [tuple(dec(v) for v in r) for r in rows], arity=None if rows else e.arity.get(pred, 1))
            key = (tuple(once), len(e.arity), len(names))   # (the events' predicates: the same each step)
            got = s.get("once_memo")
            if got is None or got[0] != key:
                got = s["once_memo"] = (key, [q for p in once for q in (
                    [p] if p in e.arity else [v for k, v in names.items() if k.startswith(p + "/")]
                    or [k for k in e.arity if k.startswith(p + "/")])])
            once = got[1]
            t1 = time.perf_counter()
            run = 0.0
            if settle is not None:   # (a view's step: run until the state stays - {}: a view without state)
                ts = time.perf_counter()
                for sub in s.get("view", {}).get("subs", {}).values():
                    sub["defer"] = later
                try:
                    steps = self._settle(s, e, settle, once, names)
                    if not s.get("settled_once"):   # (the first step: terms it made may widen the keys - widened
                        s["settled_once"] = True     # now, at load, not at the user's first click)
                        again = e._key_bits() > e._run_bits
                        for _ in range(16):   # (a state's columns: typed as its additions' are, from now -
                            grew = False      # to a fixpoint: one state's additions may read another state)
                            for p, q in settle.items():
                                add = q.replace("__next", "__add", 1)
                                for kind, have in (("float", e.float_cols), ("wide", e.wide_cols)):
                                    cols = set(have.get(add, ())) - set(have.get(p, ()))
                                    if cols:
                                        (e.may_hold_floats if kind == "float" else e.may_be_wide)(p, cols)
                                        grew = again = True
                            if not grew:
                                break
                            e._infer_float_cols()   # (the marks, through the rules)
                        if again:
                            e.run()
                except Exception:   # (the step's events go: the next step starts from the state as it was)
                    for pred in once:
                        if pred in e.arity:
                            e.set_facts(pred, [], arity=e.arity[pred])
                    raise
                run += time.perf_counter() - ts
            for k in range(steps if settle is not None else 0, steps):   # (a view: settled above)
                if k == 1:
                    for pred in once:
                        if pred in e.arity:
                            e.set_facts(pred, [], arity=e.arity[pred])
                ts = time.perf_counter()
                e.run()
                run += time.perf_counter() - ts
                if k == steps - 1:
                    t2 = time.perf_counter()
                    out = {}
                    for pred in want:
                        if pred not in e.arity and pred + "#0" in e.arity:   # (p: true is [[]], false [])
                            n = len(e.tuples(pred + "#0"))
                            out[pred] = {"n": n, "columns": []} if columns else [[]] * n
                        elif columns:
                            out[pred] = col_json(e, pred) if pred in e.arity else {"n": 0, "columns": []}
                        else:
                            out[pred] = [[enc(v) for v in row] for row in e.tuples(pred)] if pred in e.arity else []
                    t3 = time.perf_counter()
                if carry:
                    e.carry(carry)
            if settle is not None:   # (the scene: the settled state's)
                t2 = time.perf_counter()
                out = self._scene(s, e, want, names, columns, delta)
                t3 = time.perf_counter()
            if once and steps == 1 and settle is None:   # (a pulse: gone before the next request)
                for pred in once:
                    if pred in e.arity:
                        e.set_facts(pred, [], arity=e.arity[pred])
        res = {"answers": out, "ms": {"set": round((t1 - t0) * 1000, 3), "run": round(run * 1000, 3),
                                      "read": round((t3 - t2) * 1000, 3), "steps": steps},
               "cached": getattr(e, "cached_strata", 0)}
        subs = s.get("view", {}).get("subs", {}).values()
        if any(sub.get("pending") or sub.get("steps") for sub in subs):
            res["later"] = True
        # (a run apart goes on by itself: the view asks for what it finds with its own timer - an
        # answer that said "later" would have the page ask again ahead of that timer's ticks)
        for sub in subs:   # (wanted in this step: built from now, the step answered - not during it)
            b = sub.pop("builder", None) if sub.get("wanted") else None
            if b:   # (a moment on: this answer is sent first)
                if in_browser():   # (no thread: built now, and the page asks again for the step)
                    _start(b)
                else:
                    threading.Timer(0.2, b.start).start()
                res["later"] = True
                return res
        # (a program beside still being built in the background - a character's talk, seconds - does
        # not hold this step up, nor make the page ask again: a step that needs it waits for it where
        # it is used (_settle, _wait_sub); the others go on at the game's pace meanwhile)
        return res

    def _settle(self, s, e, settle, once, names) -> int:
        """A view's step: run; then (the first time) the events go and the run actions run the
        programs beside; what the view gives those programs and what they derive is copied
        across; the state moves on; again, until nothing changes. The number of runs."""
        v = s.get("view", {"subs": {}})
        ran, act, rst, ref = names.get("ran/2"), names.get("run/3"), names.get("reset/1"), names.get("refresh/1")
        rl = names.get("respond_later/1")
        later = {(str(x[0]),) for x in e.tuples(rl)} if rl in e.arity else set()
        tl, ml = names.get("time_limit/2"), names.get("memory_limit/2")
        tout, tbig, tfail = names.get("timed_out/2"), names.get("too_large/1"), names.get("failed/2")
        v["last_ms"] = names.get("last_ms/2")

        def limits():   # (the view's time_limit(P, Ms) and memory_limit(P, MB): each program's, as they hold now)
            for sub in v["subs"].values():
                sub["limit"] = sub["mem"] = None
            for p, pairs in ((tl, "limit"), (ml, "mem")):
                if p in e.arity:
                    for name_, x in e.tuples(p):
                        sub = v["subs"].get(str(name_))
                        if sub is not None and isinstance(x, (int, float)) and x > 0:
                            sub[pairs] = x / 1000.0 if pairs == "limit" else int(x) << 20
        cut_shown = False

        def cuts() -> bool:   # (runs cut short since the last look: timed_out/2, too_large/1 in the next run)
            rows_t = [(nm, sub.pop("cut_new")[1]) for nm, sub in v["subs"].items()
                      if sub.get("cut_new", ("", 0))[0] == "time"]
            rows_m = [(nm,) for nm, sub in v["subs"].items() if sub.get("cut_new", ("", 0))[0] == "memory"]
            rows_f = [(nm, sub["cut_new"][1]) for nm, sub in v["subs"].items() if sub.get("cut_new", ("", 0))[0] == "error"]
            if rows_f and tfail in e.arity:
                e.set_facts(tfail, rows_f, arity=2)
            for nm, sub in v["subs"].items():
                sub.pop("cut_new", None)
            if rows_t and tout in e.arity:
                e.set_facts(tout, rows_t, arity=2)
            if rows_m and tbig in e.arity:
                e.set_facts(tbig, rows_m, arity=1)
            return bool(rows_t or rows_m or rows_f)
        limits()
        if ran in e.arity:
            e.set_facts(ran, [], arity=2)
        before, shown = set(), False   # (the actions that held in the run before: one comes to hold, it runs)
        waited = [(sub["steps"][0], self._advance(sub, *sub.pop("steps")[1:]))   # (steps an earlier step left for
                  for sub in v["subs"].values() if sub.get("steps")]             # this one: taken first)
        waited += [sub.pop("ran_apart") for sub in v["subs"].values()   # (steps taken apart, done since)
                   if sub.get("ran_apart") is not None and not _running_apart(sub)]
        if waited and ran in e.arity:
            e.set_facts(ran, waited, arity=2)
            shown = True
        self._sync(e, v, fresh=False)   # (the programs beside: what they say, before the step's first run)
        cut_shown = cuts()
        for k in range(32):
            e.run()
            limits()
            if shown and ran in e.arity:   # (ran/2: for the one run after the steps, as an event)
                e.set_facts(ran, [], arity=2)
                shown = False
            if cut_shown:   # (timed_out/2, too_large/1: for one run, as events)
                for p, n in ((tout, 2), (tbig, 1), (tfail, 2)):
                    if p in e.arity:
                        e.set_facts(p, [], arity=n)
                cut_shown = False
            if k == 0:
                for pred in once:
                    if pred in e.arity:
                        e.set_facts(pred, [], arity=e.arity[pred])
            now = {("reset", t) for t in (e.tuples(rst) if rst in e.arity else ())} | \
                  {("run", t) for t in (e.tuples(act) if act in e.arity else ())} | \
                  {("refresh", t) for t in (e.tuples(ref) if ref in e.arity else ())}
            order = {"reset": 0, "run": 1, "refresh": 2}
            new = sorted(now - before, key=lambda x: (order[x[0]], str(x[1])))   # (resets first, refreshes last)
            before = now
            done = []
            for kind, t in new:
                sub = v["subs"].get(str(t[0]))
                if sub is None or not self._wait_sub(sub):   # (one still being built: waited for)
                    continue
                if kind == "reset":
                    self._restart(sub)
                elif kind == "refresh":   # (a run, no step: its answers for its state as it is now)
                    _run_sub(sub)
                elif sub.get("limit") is not None and not _is_proxy(sub["engine"]):   # (a program that runs apart:
                    if _running_apart(sub):   # its steps too - still busy: this request's steps skipped, the next
                        continue              # are taken when it is free; ran(P, K) comes when they are done)
                    self._give(sub)(e, True)
                    self._advance_apart(sub, t)
                else:
                    self._give(sub)(e, True)
                    if sub.get("defer") and (self._asks(sub) or (str(t[0]),) in later):   # (one that asks a model -
                        sub["steps"] = (t[0], t[1], t[2])      # seconds - or the view says it answers later,
                    else:                                       # respond_later(P): its steps in the page's next
                                                                # request, this answer the step so far - a line typed, at once)
                        done.append((t[0], self._advance(sub, t[1], t[2])))
            if done and ran in e.arity:
                e.set_facts(ran, done, arity=2)
                shown = True
            acted = bool(new)
            synced = self._sync(e, v)
            if cuts():
                cut_shown = synced = True
            moved = {}
            for p, q in settle.items():   # (the next state: p minus its deletions plus its additions)
                rows = _next_state(e, p, q)
                if rows is not None:
                    moved[p] = rows
            if not moved and not acted and not synced:
                return k + 1
            for p, (rows, version) in moved.items():   # (only the states that changed; a page's state may come back)
                if hasattr(rows, "shape"):   # (rows: a tensor)
                    e._replace_facts(p, rows, check=False, version=version)
                else:   # (a Rust relation: the facts view it, and the next run reads it as it is)
                    e._replace_facts_core(p, rows, version=version)
        return 32

    @staticmethod
    def _give(sub):
        """What the view gives a program beside (trainer:q rows: its q facts), where it changed:
        rows replace q's facts; none leave them as they are. Then it runs. True: it changed."""
        def give(e, steps=False):   # (steps: before its steps - its once inputs too)
            se, dirty = sub["engine"], False
            came = sub.setdefault("given_from", {})   # (the relation each was given from: the same one, unchanged)

            def same_rel(mine, theirs):
                last = came.get(theirs)
                return last is not None and last[0] is e.rels.get(mine) and last[1] == e.symbols.off \
                    and theirs in sub["given"]
            if _running_apart(sub):   # (running apart: given nothing meanwhile - a change cancels the run)
                for mine, theirs in sub["write"]:
                    if mine not in e.rels or not len(e.rels[mine]) or theirs in sub["once"] or same_rel(mine, theirs):
                        continue
                    rows = e.rels[mine].rows
                    if theirs not in sub["given"] or not _same((rows, e.symbols.off), sub["given"][theirs]):
                        sub["cancel"] = True
                        se.stop = True
                        break
                return False
            for mine, theirs in sub["write"]:
                if mine not in e.rels or not len(e.rels[mine]):
                    continue
                if theirs in sub["once"]:
                    if steps:
                        se.set_from(theirs, e, mine)
                    continue
                if same_rel(mine, theirs):   # (not changed since given: no rows made, none compared)
                    if theirs in sub.get("regive", ()):
                        se.set_from(theirs, e, mine)
                    continue
                rows = e.rels[mine].rows
                now = (rows, e.symbols.off)
                came[theirs] = (e.rels[mine], e.symbols.off)
                if theirs not in sub["given"] or not _same(now, sub["given"][theirs]):
                    se.set_from(theirs, e, mine)
                    sub["given"][theirs] = now
                    dirty = True
                elif theirs in sub.get("regive", ()):   # (its carry put its own there: given again, as before
                    se.set_from(theirs, e, mine)       # its step - no run, which would lose the step's results)
            sub.pop("regive", None)
            if steps:   # (its steps follow at once - _advance runs it: no run of its own before them)
                return dirty
            if sub.get("steps"):   # (its steps wait for the next request: they run it)
                return dirty
            if dirty or sub.get("stale") or sub.get("pending"):   # (stale: not run since it was made)
                if sub.get("limit") is not None and not _is_proxy(se):   # (a time limit: it runs apart)
                    _apart(sub)
                    return dirty
                if not steps and sub.get("defer") and (sub.get("stale") or sub.get("slowest", 0) > DEFER_MS):
                    sub["pending"] = True   # (a long run: later - the page asks again at once, and has its answer now;
                    # the step's rules saw what the page showed when the user acted, the new results come next)
                    return dirty
                t = time.perf_counter()
                _run_sub(sub)
                sub["ms"] = (time.perf_counter() - t) * 1000
                sub["ran_now"] = True
                sub["slowest"] = max(sub.get("slowest", 0), sub["ms"])   # (once slow, deferred: a cheap or
                sub["stale"] = sub["pending"] = False                       # cached run says little of the next)
            return dirty
        return give

    @staticmethod
    def _advance(sub, most, ms) -> int:
        """Up to `most` steps of a program beside (at least one) within ms milliseconds, its
        carry moving its state after each. The steps taken."""
        se, t0, n = sub["engine"], time.perf_counter(), 0
        most = max(1, int(most))
        sub["stale"] = sub["pending"] = False
        if _is_proxy(se):   # (a worker: the loop done there, on its own core)
            n, first = se.advance(most, ms, sub["once"], sub["carry"])
            sub["ms"] = first
            sub["slowest"] = max(sub.get("slowest", 0), first)
            sub["regive"] = set(sub["carry"])
            return n
        while n < most and (n == 0 or (time.perf_counter() - t0) * 1000 < float(ms)):
            if not _run_sub(sub):   # (cut short: no step - its state stays where it was)
                break
            if n == 0:
                sub["ms"] = (time.perf_counter() - t0) * 1000
                sub["slowest"] = max(sub.get("slowest", 0), sub["ms"])
            if n == 0:   # (its once inputs: for this step only - unless its carry moves its state into one)
                for q in sub["once"]:
                    if q in se.arity:
                        se.set_facts(q, [], arity=se.arity[q])
            if sub["carry"]:
                se.carry(sub["carry"])
            n += 1
        sub["regive"] = set(sub["carry"])   # (its state moved: what the view gives it is given again)
        return n

    def _advance_apart(self, sub, t):
        """A program beside's steps (run(P, Most, Ms)) in a thread of its own, as its runs with a
        time limit are (_apart): the view's step does not wait for them, a request while they run
        takes none, and ran(P, K) holds in the view's first run after they are done."""
        sub["engine"].stop = False
        sub.pop("cancel", None)

        def work():
            try:
                n = self._advance(sub, t[1], t[2])
            except Exception as x:   # (an error: its answers are none, the view is told - failed(P, Text))
                traceback.print_exc()
                sub["engine"].timed_out = True
                sub["cut"] = sub["cut_new"] = ("error", f"{type(x).__name__}: {x}")
                n = 0
            sub["ran_apart"] = (t[0], n)
            sub["ran_now"] = True
        th = sub["thread"] = threading.Thread(target=work, daemon=True, name="program beside, steps apart")
        _start(th)

    @staticmethod
    def _restart(sub):
        """reset(Name): the program beside starts over, as its file has it."""
        from ..engine import Engine
        old = sub["engine"]
        if old is None:   # (it failed to load: it stays out)
            return
        if _running_apart(sub):   # (a run apart: stopped first)
            sub["cancel"] = True
            old.stop = True
            sub["thread"].join(30)
        sub.pop("thread", None)
        if _is_proxy(old):   # (a worker: it starts over there)
            old.restart()
            sub["given"], sub["got"], sub["stale"] = {}, {}, True
            sub.pop("steps", None)
            return
        sub["engine"] = Engine(sub["text"], device=sub["device"], **sub.get("domain", {}),   # (run when next given what the view gives it)
                               negatives=max(_negatives(sub["text"], sub.get("domain", {}), sub["device"]), old.symbols.off))
        sub["engine"].learn_from(old)
        sub["given"], sub["got"], sub["stale"] = {}, {}, True
        sub.pop("steps", None)   # (steps it had waiting: gone with it)

    @staticmethod
    def _asks(sub) -> bool:
        """Does a program beside call an external predicate (a model: its steps may take seconds)?"""
        if "asks" not in sub:
            se = sub["engine"]
            sub["asks"] = se.asks if _is_proxy(se) else any(getattr(lit, "modes", None) is not None
                                                             for r in se.rules for lit in r.body)
        return sub["asks"]

    def _sync(self, e, v, fresh=True) -> bool:
        """Copy across: what the view gives each program beside, then what it derives (trainer:p
        in the view: its p) where that changed. True if the view's copies changed. fresh: also
        the programs not run yet (else they wait for what the view's next run gives them)."""
        changed = False
        for nm, sub in v["subs"].items():
            if sub["engine"] is None:   # (one not built yet: left out - and built from when the view first
                if "builder" in sub and any(mine in e.rels and len(e.rels[mine].rows)   # gives it something,
                                            for mine, _ in sub["write_names"]):         # once this step is answered)
                    sub["wanted"] = True
                continue
            if sub.get("stale") and not fresh and not sub.get("thread"):
                continue
            if _running_apart(sub):
                self._give(sub)(e)   # (only to see whether its input changed: then the run is cancelled)
                continue
            if sub.pop("thread", None) is not None:   # (a run apart ended: its answers first, then what it is given)
                changed |= self._read_sub(e, v, nm, sub)
            self._give(sub)(e)
            if _running_apart(sub):
                continue
            se = sub["engine"]
            if _is_proxy(se):   # (a worker: fingerprints first, then only what changed crosses)
                vs = se.versions([theirs for _, theirs in sub["read"]])
                for (mine, theirs), ver in zip(sub["read"], vs):
                    now = ("worker", ver)
                    if mine in sub["got"] and sub["got"][mine] == now:
                        continue
                    k = se.arity.get(theirs, e.arity.get(mine))
                    if k is None:
                        continue
                    e.set_facts(mine, list(se.tuples(theirs)), arity=k)
                    sub["got"][mine] = now
                    changed = True
                continue
            changed |= self._read_sub(e, v, nm, sub)
        return changed

    @staticmethod
    def _read_sub(e, v, nm, sub) -> bool:
        """What a program beside derives, into the view (its p as nm:p) where it changed; a run
        cut short: none of it (its relations are partial). True if the view's copies changed."""
        changed, se = False, sub["engine"]
        if sub.pop("ran_now", False) and v.get("last_ms") in e.arity:   # (last_ms(P, Ms): its last run's time)
            rows = [r for r in e.tuples(v["last_ms"]) if str(r[0]) != nm] + [(nm, int(round(sub["ms"])))]
            e.set_facts(v["last_ms"], rows, arity=2)
            changed = True
        if sub.get("cut"):   # (a run cut short: its relations are partial - none of them read)
            for mine, theirs in sub["read"]:
                if sub["got"].get(mine) != "cut" and mine in e.arity:
                    e.set_facts(mine, [], arity=e.arity[mine])
                    sub["got"][mine] = "cut"
                    changed = True
            return changed
        came = sub.setdefault("got_from", {})   # (the relation each came from: the same one, unchanged)
        for mine, theirs in sub["read"]:
            rel = se.rels.get(theirs)
            last = came.get(mine)
            if last is not None and last[0] is rel and last[1] == se.symbols.off and mine in sub["got"] \
                    and sub["got"][mine] != "cut":
                continue   # (not run since, or its stratum's result kept: no rows made, none compared)
            rows = rel.rows if rel is not None else None
            now = (rows, se.symbols.off)
            came[mine] = (rel, se.symbols.off)
            if mine in sub["got"] and sub["got"][mine] != "cut" and _same(now, sub["got"][mine]):
                continue
            e.set_from(mine, se, theirs)
            sub["got"][mine] = now
            changed = True
        return changed

    @staticmethod
    def _scene(s, e, want, names, columns, delta) -> dict:
        """A view's answers: each wanted p/n (the view's, else the program's name, else name/n:
        see by_arity) as rows, or columns; with delta, only those that changed since the last."""
        sent = s.setdefault("view", {}).setdefault("sent", {})
        out = {}
        # (what each wanted p/n is - its answer's key, the engine's name, columns or rows - made once:
        # the same every step while the wanted, the columns and the predicates are)
        rk = (tuple(want), tuple(columns) if isinstance(columns, (list, tuple)) else None, len(e.arity), len(names))
        res = s.get("scene_memo")
        if res is None or res[0] != rk:
            cols = set(columns) if isinstance(columns, (list, tuple)) else set()
            bases = collections.Counter(p.partition("/")[0] for p in want)
            plan = []
            for p in want:
                base, _, n = p.partition("/")
                key = p if bases[base] > 1 else base   # (node/3 and node/4 both asked: each by its arity)
                q = names[p] if p in names else p if p in e.arity else base if not n or e.arity.get(base) == int(n) else None
                plan.append((key, q, base in cols or p in cols))
            res = s["scene_memo"] = (rk, plan)
        rels, off = e.rels, e.symbols.off
        for key, q, as_cols in res[1]:
            rel = rels.get(q) if delta else None
            core = rel.core if rel is not None else None
            if core is not None:   # (a Rust result: the handle sent last is the answer then - the same
                prev = sent.get(key)  # handle, nothing changed; else the difference, found there)
                if prev is not None and prev[1] is core and prev[2] == off and isinstance(prev[0], str):
                    continue
                off = e.symbols.off
                coded = None if as_cols or not hasattr(core, "diff_encoded") else _enc_cache(e)
                if prev is not None and isinstance(prev[0], str) and prev[2] == off and coded is not None:
                    if prev[1] is core:
                        continue
                    got = core.diff_encoded(prev[1], coded[0], coded[1])   # (found and encoded in Rust)
                    sent[key] = ("core", core, off)
                    if got is not None:
                        if len(got[0]) or len(got[1]):
                            out[key] = {"diff": 1, "add": got[0], "del": got[1]}
                        continue
                elif prev is not None and isinstance(prev[0], str) and prev[2] == off:
                    if prev[1] is core:
                        continue
                    new, gone = core.diff(prev[1])
                    sent[key] = ("core", core, off)
                    if not len(new) and not len(gone):
                        continue
                    if 2 * (len(new) + len(gone)) < len(core):
                        import torch
                        part = (lambda r: col_json(e, q, torch.from_numpy(r))) if as_cols else (lambda r: rows_json(e, r))
                        out[key] = {"diff": 1, "add": part(new), "del": part(gone)}
                        continue
                sent[key] = ("core", core, off)
                out[key] = col_json(e, q) if as_cols else core.encoded(*coded) if coded is not None \
                    else rows_json(e, e.rels[q].rows)
                continue
            if delta:   # (only what changed: the answer, or - few rows of many changed - those rows)
                rows = e.rels[q].rows.cpu() if q in e.rels else None
                prev = sent.get(key)
                if prev is not None and isinstance(prev[0], str):   # (sent from Rust last time: not comparable here)
                    sent.pop(key)
                    prev = None
                now = (rows, e.symbols.off)
                if key in sent and _same(now, prev[:2]):
                    continue
                h = _row_hash(rows) if rows is not None and len(rows) >= 64 else None
                hs = h.sort().values if h is not None else None   # (sorted: membership by binary search)
                sent[key] = (None if rows is None else rows.clone(), e.symbols.off, hs)
                if h is not None and prev is not None and prev[2] is not None and prev[1] == e.symbols.off:
                    if len(h) > 2048 and _members(h[::len(h) // 512].contiguous(), prev[2]).float().mean() < 0.6:
                        prev = None   # (a sample says most rows changed: the whole answer, no diff)
                if h is not None and prev is not None and prev[2] is not None and prev[1] == e.symbols.off:
                    gone, new = ~_members(_row_hash(prev[0]), hs), ~_members(h, prev[2])
                    n_gone, n_new = int(gone.sum()), int(new.sum())
                    if 2 * (n_gone + n_new) < len(rows):
                        part = (lambda r: col_json(e, q, r)) if as_cols else (lambda r: rows_json(e, r))
                        out[key] = {"diff": 1, "add": part(rows[new]), "del": part(prev[0][gone])}
                        continue
            if as_cols:
                out[key] = col_json(e, q) if q in e.arity else {"n": 0, "columns": []}
            else:
                out[key] = rows_json(e, e.rels[q].rows) if q in e.rels else []
        return out

    def watch(self, period=0.4):
        """(a thread) notice files that change, appear or go: a new version for the pages."""
        while not self.closing.wait(period):
            try:
                now = {self.name_of(p): p.stat().st_mtime for p in self.all_files()}
            except OSError:
                continue
            if now != self.mtimes:
                names = sorted(n for n in set(now) | set(self.mtimes) if now.get(n) != self.mtimes.get(n))
                self.mtimes = now
                with self.changed:
                    self.version += 1
                    self.last_changed = names
                    self.changed.notify_all()


# ----------------------------------------------------------------------------- HTTP
def api(ws: Workspace, method: str, path: str, q: dict, b: dict) -> tuple[int, object]:
    """The JSON API, as (status, answer): the HTTP handler below serves it, and so does a
    browser that runs pdl itself (pdl/web/static/worker.js, Pyodide: no server)."""
    try:
        if method == "GET":
            if path == "/api/programs":
                return 200, {"roots": [str(d) for d, _ in ws.sources], "programs": ws.listing(), "version": ws.version}
            if path == "/api/program":
                return 200, ws.evaluation(q["name"], None, q.get("device") or None).data
            if path == "/api/view":
                return 200, ws.view_source(q["name"])
            if path == "/api/files":   # (an example's other files: the page's file tabs)
                return 200, {"name": q["name"], "files": ws.example_files(q["name"])}
        elif method == "POST":
            if path == "/api/run":
                return 200, ws.evaluation(b["name"], b["source"], b.get("device")).data
            if path == "/api/query":
                return 200, ws.query(b["name"], b.get("source"), b["goal"], b.get("device"))
            if path == "/api/slice":
                return 200, ws.slice(b["name"], b.get("source"), b.get("device"), b["rel"], int(b["col"]), b["value"])
            if path == "/api/session/open":
                return 200, ws.open_session(b["name"], b.get("source"), b.get("device"))
            if path == "/api/session/run":
                return 200, ws.run_session(b["id"], b.get("facts", {}), b.get("want", []), b.get("carry"),
                                           b.get("steps", 1), b.get("once", ()), b.get("columns", False),
                                           b.get("settle"), b.get("delta", False), b.get("later", False))
            if path == "/api/view/save":
                ws.save_view(b["name"], b["source"])
                return 200, {"ok": True}
            if path == "/api/view/open":
                return 200, ws.open_view(b["name"], b.get("sources"), b.get("device"), b.get("keep"))
            if path == "/api/save":
                ws.save(b["name"], b["source"])
                return 200, {"ok": True}
            if path in ("/api/why", "/api/whynot", "/api/explain", "/api/profile"):
                return 200, ws.explanation(path.rsplit("/", 1)[1], b)
            if path == "/api/new":
                return 200, ws.new_program(b.get("group", "playground"))
    except Exception as ex:   # (bad input, rules that do not load: said to the page; where, for the console)
        return 400, {"error": str(ex), "trace": traceback.format_exc(limit=-4)}
    return 404, {"error": f"no such API: {method} {path}"}


LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def handler(ws: Workspace, host: str = "127.0.0.1"):
    """The server's requests. Only this machine's pages may use it: a request naming another host
    (a site whose name was pointed at 127.0.0.1) or sent from another site's page (its Origin) is
    refused - the API saves files and runs programs. Served on another address (--host): any name."""
    open_names = host not in LOOPBACK

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _trusted(self) -> bool:
            h = self.headers.get("Host") or ""
            name = urlparse("//" + h).hostname or ""
            if not open_names and name not in LOOPBACK and not name.endswith(".localhost"):
                return False
            origin = self.headers.get("Origin")
            return origin is None or urlparse(origin).netloc == h

        def log_message(self, fmt, *args):   # (quiet)
            pass

        def _send(self, code, body: bytes, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, allow_nan=False, default=str).encode())

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}")

        def do_GET(self):
            if not self._trusted():
                return self._send(403, b"forbidden: not this machine's page", "text/plain")
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                if u.path in ("/", "/index.html"):
                    return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
                if u.path.startswith("/static/"):
                    f = (STATIC / u.path[len("/static/"):]).resolve()
                    if f.parent != STATIC.resolve() or not f.exists():
                        return self._send(404, b"not found", "text/plain")
                    ctype = {".js": "text/javascript", ".css": "text/css"}.get(f.suffix, "application/octet-stream")
                    return self._send(200, f.read_bytes(), ctype + "; charset=utf-8")
                if u.path.startswith("/app/"):
                    return self._app(u.path[len("/app/"):])
                if u.path == "/api/events":
                    return self._events(int(q.get("since", ws.version)))
            except (KeyError, ValueError) as ex:
                return self._json({"error": str(ex)}, 400)
            if u.path.startswith("/api/"):
                code, obj = api(ws, "GET", u.path, q, {})
                return self._json(obj, code)
            self._send(404, b"not found", "text/plain")

        def do_POST(self):
            if not self._trusted():
                n = int(self.headers.get("Content-Length") or 0)
                self.rfile.read(n)
                return self._json({"error": "forbidden: a request from another site"}, 403)
            u = urlparse(self.path)
            try:
                b = self._body()
            except ValueError as ex:
                return self._json({"error": str(ex)}, 400)
            code, obj = api(ws, "POST", u.path, {}, b)
            return self._json(obj, code)

        def _app(self, rel):
            """A file of a program's own page (%! app NAME.html), from the program's directory.
            NAME.view.html: the page of a view (NAME.view, pdl/view.py), static/view.html."""
            if rel.endswith(".view.html"):
                try:
                    ws.view_path(rel[:-len(".html")])
                    page = (STATIC / "view.html").read_bytes()   # (its links from the server's root: a page at any depth, games/vaults/vaults.view.html too)
                    return self._send(200, page.replace(b'"../../static/', b'"/static/'), "text/html; charset=utf-8")
                except ValueError:
                    return self._send(404, b"not found", "text/plain")
            for d, _ in ws.sources:
                rest = rel.split("/", 1)[-1] if len(ws.sources) > 1 else rel
                if len(ws.sources) > 1 and rel.split("/", 1)[0] != d.name:
                    continue
                f = (d / rest).resolve()
                if not f.exists() and "/" not in rest:   # (a bare name: the one file so named, in an example's directory)
                    hits = [p for p in d.glob("*/" + rest) if p.is_file()]
                    f = hits[0].resolve() if len(hits) == 1 else f
                if f.is_relative_to(d.resolve()) and f.suffix in APP_TYPES and f.is_file():
                    return self._send(200, f.read_bytes(), APP_TYPES[f.suffix])
            return self._send(404, b"not found", "text/plain")

        def _events(self, since):
            """Server-sent events: one 'changed' event per new version of the files."""
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            self.close_connection = True   # (a stream ends with its connection: when the server stops)
            try:
                while not ws.closing.is_set():
                    with ws.changed:
                        ws.changed.wait_for(lambda: ws.version > since or ws.closing.is_set(), timeout=15)
                        v, names = ws.version, getattr(ws, "last_changed", [])
                    if v > since:
                        since = v
                        msg = json.dumps({"version": v, "names": names})
                        self.wfile.write(f"event: changed\ndata: {msg}\n\n".encode())
                    else:
                        self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
    return H


def serve(roots, port=8765, device="cpu", open_browser=False, host="127.0.0.1"):
    from ..cli import _device
    ws = Workspace(roots, _device(device))
    threading.Thread(target=ws.watch, daemon=True).start()
    httpd = Server((host, port), handler(ws, host))
    httpd.daemon_threads = True
    url = f"http://{host}:{httpd.server_address[1]}/"
    print(f"pdl web: {', '.join(str(d) for d, _ in ws.sources)} at {url} (device {ws.device}); Ctrl-C stops", flush=True)
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return httpd


class Background:
    """pdl web in a thread of another program - the toplevel's web/0 (pdl/repl.py): serving
    when made (the port bound, or OSError), until stop(). port 0: any free port."""

    def __init__(self, roots, port=8765, device="cpu", host="127.0.0.1"):
        from ..cli import _device
        self.httpd = Server((host, port), None)   # (bound first: a port in use fails at once)
        try:
            self.ws = Workspace(roots, _device(device))
        except BaseException:
            self.httpd.server_close()
            raise
        self.httpd.RequestHandlerClass = handler(self.ws, host)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.url = f"http://{host}:{self.port}/"
        threading.Thread(target=self.ws.watch, daemon=True, name="pdl web: watch").start()
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True,
                         name="pdl web").start()

    def stop(self):
        """Stop serving: the port is free when this returns; open event streams end, and the
        programs beside views in worker processes are closed."""
        self.ws.closing.set()
        with self.ws.changed:
            self.ws.changed.notify_all()
        self.httpd.shutdown()
        self.httpd.server_close()
        self.ws.sessions.clear()
        w = sys.modules.get(__package__ + ".worker")
        for proxy in list(getattr(w, "_LIVE", [])):
            proxy.close()


class Server(ThreadingHTTPServer):
    """The HTTP server, quiet when a browser drops a connection (a reload, a closed tab, an event
    stream ended): that is no error of the server's, and the toplevel's terminal should not show it."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


GROUPS = ("tour", "playground", "algebra", "lp", "gpu", "simulation", "games")


def example_roots(here: bool = False) -> list:
    """pdl web's default: the example groups of pdl's repository (or, installed, of ./examples);
    here: only those of ./examples. [] when there are none."""
    ex = Path.cwd() / "examples"
    if not here and not ex.is_dir():
        ex = Path(__file__).resolve().parents[2] / "examples"
    return [ex / d for d in GROUPS if (ex / d).is_dir()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pdl web", description="programs as interactive pages: "
                                 "the model as pictures beside the source, redrawn when a file changes")
    ap.add_argument("paths", nargs="*", help="directories of programs, or files (default: the tour, the "
                    "playground, universal algebra, the small LP examples, the GPU examples, the simulations, the "
                    "games: examples/tour, examples/playground, "
                    "examples/algebra, examples/lp, examples/gpu, examples/simulation, examples/games)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--device", default="cpu", choices=["auto", "cpu", "mps", "cuda"],
                    help="where programs run (default: the CPU - small programs answer fastest there; "
                    "auto: the GPU if there is one)")
    ap.add_argument("--open", action="store_true", help="open the page in the browser")
    ap.add_argument("--export", metavar="DIR", help="write the pages as a static site to DIR instead of "
                    "serving them (GitHub Pages: pdl runs in the visitor's browser, with Pyodide)")
    ap.add_argument("--pyodide", metavar="URL", help="with --export: where the site loads Pyodide from")
    a = ap.parse_args(argv)
    paths = [Path(x).resolve() for x in a.paths] or example_roots()
    if not paths:   # (installed, not run from the repository, and no ./examples)
        ap.error("no examples here: name a directory of programs (pdl web DIR), or run it in pdl's repository")
    if a.export:
        from . import export
        from ..cli import _device
        export.export(Path(a.export), paths, "cpu" if a.device == "auto" else _device(a.device),
                      a.pyodide or export.PYODIDE)
        return 0
    serve(paths, a.port, a.device, a.open)
    return 0
