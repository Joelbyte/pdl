"""SWI-Prolog integration: GPU-evaluated predicates callable from Prolog.

Prolog side: pdl/prolog/gpu.pl (library(gpu)). Python side: this module, reached from Prolog with
janus py_call/py_iter in the same process. SWI-Prolog is embedded in Python via the
`janus-swi` package (pip install janus-swi), so start Prolog through the launcher:

    pdl-swipl [file.pl ...]
    python -m pdl.swi [file.pl ...]     (the same; use the Python pdl is installed in)

It consults the files and opens SWI-Prolog's toplevel with library(gpu) on the library path.

Semantics
  * A program is a set of Datalog rules plus facts (bulk-loaded or asserted/retracted one by
    one). Any change bumps the program's version; the next query re-evaluates it on the GPU.
  * Results are mirrored to the CPU once per evaluation; each call pattern (which arguments
    are bound) gets a lazily built sorted index there, so point queries never touch the GPU.
  * Every call returns an iterator over the snapshot current at call time — ISO's logical
    update view: an open query does not see updates made while it is being enumerated.
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import torch

from .engine import Engine
from .parser import NIL, PROP, Compound, by_arity, parse
from .parser import Program as ParsedProgram
from .program import Source, read
from .render import dbm_bounds, internal, oct_bounds, shown_arity

DEFAULT_DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"
_programs: dict[str, "Program"] = {}


def to_value(x):
    """A value from Prolog (through Janus) as an engine constant: a list is a list term and
    (Functor, [Args]) - library(gpu)'s encoding of a compound term - a compound term."""
    if isinstance(x, list):
        t = NIL
        for a in reversed(x):
            t = Compound("[|]", (to_value(a), t))
        return t
    if isinstance(x, tuple) and len(x) == 2 and isinstance(x[0], str) and isinstance(x[1], list):
        return Compound(x[0], tuple(to_value(a) for a in x[1]))
    return x


def from_value(v):
    """An engine constant for Prolog: a proper list term as a list, another compound term as
    (Functor, [Args]) (library(gpu) builds the term)."""
    if not isinstance(v, Compound):
        return v
    items, t = [], v
    while isinstance(t, Compound) and t.functor == "[|]" and len(t.args) == 2:
        items.append(from_value(t.args[0]))
        t = t.args[1]
    if t == NIL:
        return items
    if items:                                   # a partial list: back as nested '[|]' terms
        out = from_value(t)
        for x in reversed(items):
            out = ("[|]", [x, out])
        return out
    return (v.functor, [from_value(a) for a in v.args])


def generalized(e, pred: str, pattern=None, bounds=None) -> list:
    """Answers of a dbm / oct / fd predicate: its stored tuples whose ground values match
    `pattern` (None: free) and whose constraint is consistent with the call's `bounds`
    ([[a_1..a_k], c]: a_1·Y_1 + ... + a_k·Y_k =< c), as [[ground...], C] with C the tuple's
    constraint: [[coeffs, c]...] (dbm / oct) or its assignments (fd: for tuples_in/2)."""
    if pred not in e.rels:
        return []
    m, k = e.clp[pred]
    rows = e.rels[pred].rows.cpu()
    keep = torch.ones(len(rows), dtype=torch.bool)
    for i, v in enumerate((pattern or [])[:m]):
        if v is not None:
            j = e.symbols.lookup(to_value(v))
            keep &= rows[:, i] == (-1 if j is None else j)
    rows = rows[keep]
    dom = e.dom
    if bounds and len(rows):  # c ∧ the call's bounds satisfiable
        M = dom.unpack(rows[:, m:], k)
        for coeffs, c in bounds:
            cf = {i + 1: int(a) for i, a in enumerate(coeffs) if a}
            if cf:
                M = dom.add(M, cf, torch.full((len(rows),), -int(c), dtype=torch.int64), "<=")
            elif c < 0:
                M = M[:0]
                rows = rows[:0]
        if len(rows):
            rows = rows[~dom.empty(dom.close(M))]
    d = e.symbols.decode
    ground = [[from_value(d(v)) for v in r] for r in rows[:, :m].tolist()]
    if dom.name == "fd":
        pts = dom.points(rows[:, m:], k, 0, dom.D - 1)
        return [[g, [list(p) for p in ps]] for g, ps in zip(ground, pts) if ps]
    to_bounds = dbm_bounds if dom.name == "dbm" else oct_bounds
    return [[g, [[[c.get(i, 0) for i in range(k)], int(b)] for c, b in to_bounds(M, k)]]
            for g, M in zip(ground, dom.unpack(rows[:, m:], k).tolist())]


class Snapshot:
    """CPU mirror of one evaluation: per predicate, an id matrix plus per-pattern indexes."""

    def __init__(self, engine: Engine, prev: "Snapshot | None" = None, delta: dict | None = None,
                 recomputed=()):
        # Frozen at creation: runs are immutable and engine updates replace or append runs
        # rather than mutating them, so open queries keep the logical update view.
        self.e = engine
        self.B = engine.codec.B
        self.arity = dict(engine.arity)
        self.runs = {p: list(r.runs) for p, r in engine.rels.items()}
        self.rows: dict[str, np.ndarray] = {}
        self.idx: dict[tuple, tuple[np.ndarray, np.ndarray]] = {}
        self.wide: dict[str, int] = {}  # per-pred id width when wider than B (sum counts)
        if prev is not None and prev.B == self.B:
            self._inherit(prev, delta or {}, set(recomputed))

    def _inherit(self, prev: "Snapshot", delta: dict, recomputed: set):
        """After an incremental update: reuse the previous snapshot's CPU tables and indexes,
        appending the new tuples (and merging them into each sorted index) instead of
        rebuilding — O(n) copies rather than an O(n log n) sort per index."""
        B = self.B
        for pred, old in prev.rows.items():
            if pred in recomputed:
                continue
            d = delta.get(pred)
            if d is None or len(d) == 0:
                self.rows[pred] = old
                for key, v in prev.idx.items():
                    if key[0] == pred:
                        self.idx[key] = v
                continue
            d = d.cpu().numpy()
            n = len(old)
            self.rows[pred] = np.concatenate([old, d])
            for key, (sk, order) in prev.idx.items():
                if key[0] != pred:
                    continue
                k = np.zeros(len(d), dtype=np.int64)
                for i in key[1]:
                    k = (k << B) | d[:, i]
                perm = np.argsort(k, kind="stable")
                k = k[perm]
                at = np.searchsorted(sk, k, side="right")
                self.idx[key] = (np.insert(sk, at, k), np.insert(order, at, n + perm))

    def table(self, pred: str) -> np.ndarray:
        """All rows of pred (ids) as one CPU array, read from the device on first use."""
        t = self.rows.get(pred)
        if t is None:
            runs = self.runs.get(pred)
            if not runs:
                t = np.zeros((0, self.arity.get(pred, 0)), dtype=np.int64)
            else:
                t = (runs[0].rows if len(runs) == 1 else torch.cat([r.rows for r in runs])).cpu().numpy()
            self.rows[pred] = t
        return t

    def encode(self, v):
        """Prolog value → engine id, or None if it cannot occur in any relation."""
        if isinstance(v, bool):
            return None
        return self.e.symbols.lookup(to_value(v))

    def lookup(self, pred: str, pattern: list) -> np.ndarray:
        """Rows of `pred` matching the bound positions of `pattern` (None = free)."""
        rows = self.table(pred)
        bound = [(i, v) for i, v in enumerate(pattern) if v is not None]
        if not bound or len(rows) == 0:
            return rows
        B = self.wide.get(pred)
        if B is None:  # every id is < 2**B; only counts of sum(...) heads can be wider
            B = self.wide[pred] = max(self.B, int(rows.max()).bit_length())
        ids = [self.encode(v) for _, v in bound]
        if any(i is None or i >> B for i in ids):  # unknown, or a constant newer than the snapshot
            return rows[:0]
        pos = tuple(i for i, _ in bound)
        if len(pos) * B > 63:  # rare: too many bound columns to pack — plain scan
            m = np.ones(len(rows), dtype=bool)
            for (i, _), v in zip(bound, ids):
                m &= rows[:, i] == v
            return rows[m]
        key = (pred, pos)
        if key not in self.idx:
            k = np.zeros(len(rows), dtype=np.int64)
            for i in pos:
                k = (k << B) | rows[:, i]
            order = np.argsort(k, kind="stable")
            self.idx[key] = (k[order], order)
        sk, order = self.idx[key]
        q = 0
        for v in ids:
            q = (q << B) | v
        lo, hi = np.searchsorted(sk, q), np.searchsorted(sk, q, side="right")
        return rows[order[lo:hi]]

    def decode(self, rows: np.ndarray, chunk: int = 4096):
        """The rows as values for Prolog, one at a time (decoded a chunk at a time)."""
        for block in self.decode_chunks(rows, chunk):
            yield from block

    def decode_chunks(self, rows: np.ndarray, chunk: int = 4096):
        """Lists of up to `chunk` decoded rows: one Python→Prolog transfer per chunk."""
        decode = self.e.symbols.decode
        s, size = 0, 32  # small first chunk (fast first answer), then geometrically larger
        while s < len(rows):
            block = rows[s:s + size]
            s, size = s + len(block), min(4 * size, chunk)
            cols = []
            for c in block.T:
                if not (c & 1).any():
                    cols.append(((c >> 1) - self.e.symbols.off).tolist())
                else:
                    cols.append([from_value(decode(int(v))) for v in c])
            yield [list(t) for t in zip(*cols)]


class Program:
    """A Datalog program plus its facts. The engine is kept between evaluations: facts added
    since the last one are applied with Engine.update() (incremental, insert-only); a retract
    or clear marks the program for a full re-evaluation."""

    def __init__(self, name: str, text: "str | ParsedProgram | Source", device: str = DEFAULT_DEVICE,
                 options: dict | None = None, base: str | None = None):
        """text: a program in pdl's syntax (with directives), or an already built syntax tree
        (pdl/structured.py: no text, no parsing), or a Source (define_sources).
        options: domain, fd_size, fd_limit, clp_bound, max_iterations, demand, consts."""
        opts = dict(options or {})
        if isinstance(text, Source):            # (define_sources: rules built, directives read)
            opts.pop("consts", None)
            src = text
        elif isinstance(text, ParsedProgram):
            opts.pop("consts", None)
            src = Source(text)
        else:
            src = read(text, base, consts=opts.pop("consts", None))
        if isinstance(src.text, str):  # (parsed once; on demand, rules safe only for bound calls)
            src.text = by_arity(parse(src.text, conditional=bool(opts.get("demand"))))
        self.name, self.text, self.device = name, src.text, device
        self.show = src.show
        domain = opts.get("domain") or src.domain or "dbm"
        self.engine_kw = {"domain": domain}
        if opts.get("clp_bound") is not None:  # the widening constant (default: from the program)
            self.engine_kw["clp_bound"] = int(opts["clp_bound"])
        if opts.get("max_iterations") is not None:
            self.engine_kw["max_iterations"] = int(opts["max_iterations"])
        if domain == "fd":
            self.engine_kw["fd_size"] = int(opts.get("fd_size") or src.fd_size or 8)
            lim = opts.get("fd_limit") or src.fd_limit
            if lim:
                self.engine_kw["fd_limit"] = int(lim)
        probe = Engine(self.text, device="cpu", **self.engine_kw)  # (shapes of the predicates)
        self.arities = dict(probe.arity)
        # kind: plain | weighted | dbm | oct | fd (| demand, below); shape: ((ground,
        # constrained) arguments, arguments shown in Prolog)
        self.kind, self.shape = {}, {}
        for p in probe.arity:
            if internal(p) or p.endswith(PROP):
                continue
            if p in probe.wclp:
                self.kind[p] = "weighted"
            elif p in probe.clp:
                self.kind[p] = domain
            else:
                self.kind[p] = "plain"
            self.shape[p] = (probe.clp[p] if p in probe.clp else (probe.arity[p], 0), shown_arity(probe, p))
        self.props = sorted(p[:-len(PROP)] for p in probe.arity if p.endswith(PROP))
        prog = self.text if isinstance(self.text, ParsedProgram) else parse(self.text)
        self.idb = {r.head.pred: (r.head.arity if r.head.pred not in probe.clp else self.shape[r.head.pred][1])
                    for r in prog.rules if r.body and not internal(r.head.pred)}
        self.static_facts = [r for r in prog.rules if not r.body]
        self._solved: dict = {}  # pred -> ground instances (weighted), per snapshot
        # demand mode: plain derived predicates are answered by magic sets (pdl/magic.py), one
        # incrementally seeded engine per call pattern, instead of by the complete model
        self.demand_mode = opts.get("demand") in (True, "true", 1)
        self._demand, self._demand_version = None, -1
        if self.demand_mode:
            for p in self.kind:
                if self.kind[p] == "plain" and p in self.idb:
                    self.kind[p] = "demand"
        self.bulk: dict[str, list[np.ndarray]] = {}   # integer-only bulk loads
        self.extra: dict[str, set] = {}               # asserted tuples (any constants)
        self.removed: dict[str, set] = {}             # retracted tuples
        self.version, self.evaluated = 0, -1
        self.engine: Engine | None = None
        self.full = True                              # next evaluation must start from scratch
        self.new_ints: list[tuple[str, np.ndarray]] = []   # inserts since the last evaluation
        self.new_facts: dict[str, set] = {}
        self.snap: Snapshot | None = None
        self.stats: dict = {}

    # ---------------------------------------------------------------- facts
    def _pred(self, pred: str, arity: int) -> str:
        """The engine's name of pred/arity (name/arity when the name has several arities)."""
        q = f"{pred}/{arity}"
        return q if q in self.arities else pred

    def load(self, pred: str, tuples: list):
        """Bulk-load facts (lists of ints / atoms)."""
        if not tuples:
            return
        pred = self._pred(pred, len(tuples[0]))
        try:
            a = np.asarray(tuples)  # integer fast path only: floats and atoms go one by one
            if a.ndim == 2 and a.dtype.kind in "iu" and (a >= 0).all():
                a = a.astype(np.int64)
                self.bulk.setdefault(pred, []).append(a)
                self.removed.get(pred, set()).difference_update(map(tuple, a.tolist()))
                if not self.full:
                    self.new_ints.append((pred, a))
                self.version += 1
                return
        except (ValueError, TypeError, OverflowError):
            pass
        for t in tuples:
            self.assert_fact(pred, t)

    def assert_fact(self, pred: str, t):
        t = tuple(to_value(x) for x in t)
        pred = self._pred(pred, len(t))
        self.removed.get(pred, set()).discard(t)
        self.extra.setdefault(pred, set()).add(t)
        if not self.full:
            self.new_facts.setdefault(pred, set()).add(t)
        self.version += 1

    def _invalidate(self):
        """A retract or clear: the next evaluation starts from scratch."""
        self.full = True
        self.new_ints, self.new_facts = [], {}
        self.version += 1

    def retract_fact(self, pred: str, t):
        t = tuple(to_value(x) for x in t)
        pred = self._pred(pred, len(t))
        self.extra.get(pred, set()).discard(t)
        self.removed.setdefault(pred, set()).add(t)
        self._invalidate()

    def clear(self, pred: str):
        for q in [pred] + [q for q in self.arities if q.startswith(pred + "/")]:
            self.bulk.pop(q, None)
            self.extra.pop(q, None)
            self.removed.pop(q, None)
        self._invalidate()

    # ---------------------------------------------------------------- evaluation
    def _build(self, program=None) -> Engine:
        """A new engine for the program (or another one: magic-set rewrites) with all
        current facts."""
        e = Engine(program if program is not None else self.text, device=self.device, **self.engine_kw)
        for pred, arrays in self.bulk.items():
            a = np.concatenate(arrays) if len(arrays) > 1 else arrays[0]
            rm = self.removed.get(pred)
            if rm:
                rmset = {r for r in rm if all(isinstance(v, int) for v in r)}
                if rmset:
                    keep = np.fromiter((tuple(r) not in rmset for r in a.tolist()), bool, len(a))
                    a = a[keep]
            e.add_ints(pred, a)
        for pred, tuples in self.extra.items():
            if tuples:
                e.add_facts(pred, sorted(tuples, key=repr))
        return e

    def ensure(self) -> Snapshot:
        """The snapshot of the current version of the program, evaluating it first if it
        changed: from scratch, or incrementally from the facts added since."""
        if self.evaluated == self.version and self.snap is not None:
            return self.snap
        t0 = time.perf_counter()
        if self.full or self.engine is None:
            self.engine = None  # drop the old engine (and its GPU memory) before building anew
            e = self._build()
            t1 = time.perf_counter()
            e.run()
            mode, info = "full", {}
            self.stats["evaluations"] = self.stats.get("evaluations", 0) + 1
            self.stats.update({"resident_strata": e.resident_strata, "strata": len(e.stats),
                               "iterations": max((s.iterations for s in e.stats), default=0)})
        else:
            e = self.engine
            for pred, a in self.new_ints:
                e.add_ints(pred, a)
            for pred, tuples in self.new_facts.items():
                e.add_facts(pred, sorted(tuples, key=repr))
            t1 = time.perf_counter()
            e.update()
            info = e.last_update
            mode = info["mode"]
            self.stats["updates"] = self.stats.get("updates", 0) + 1
        t2 = time.perf_counter()
        self.engine, self.full = e, False
        self.new_ints, self.new_facts = [], {}
        if mode == "incremental":
            self.snap = Snapshot(e, self.snap, e.last_delta, info.get("recomputed", ()))
        else:
            self.snap = Snapshot(e)
        self.evaluated = self.version
        self.stats.update({"mode": mode, "load_s": t1 - t0, "run_s": t2 - t1,
                           "recomputed": info.get("recomputed", []),
                           "sizes": {p: e.size(p) for p in self.idb}})
        return self.snap

    def constrained(self, pred: str, pattern: list, bounds=None):
        """Answers of a constrained predicate, for Prolog:
        weighted   [key..., assignment..., value] rows (the ground instances);
        fd         [[key...], [[assignment]...]] (a tuples_in/2 constraint per stored tuple);
        dbm / oct  [[key...], [[coeffs, c]...]]  (Σ coeffs·X =< c per bound).
        dbm / oct / fd: only tuples consistent with the call's bounds (see generalized); in
        demand mode a derived one is answered by constraint magic (pdl/magic.py)."""
        kind = self.kind[pred]
        if kind != "weighted" and self.demand_mode and pred in self.idb:
            return self.demand(pred, [pattern], [bounds])[0]
        snap = self.ensure()
        e = snap.e
        if kind != "weighted":
            return generalized(e, pred, pattern, bounds)
        key = (pred, id(snap))
        if key not in self._solved:
            out = sorted((list(t) for t in e.solutions(pred, 0, e.dom.D - 1)), key=repr)
            self._solved = {kk: v for kk, v in self._solved.items() if kk[1] == id(snap)}
            self._solved[key] = [[from_value(v) for v in r] for r in out]
        return [r for r in self._solved[key] if all(p is None or p == v for p, v in zip(pattern, r))]

    def demand(self, pred: str, patterns: list, constraints=None) -> list:
        """Answers of several calls of a derived predicate, by magic sets: [[row, ...], ...]
        (constrained: [[[ground...], constraint], ...] per call, see generalized)."""
        if self._demand is None or self._demand_version != self.version:
            from .magic import Demand
            self._demand = Demand(self.text, self._build)  # (facts changed: start afresh)
            self._demand_version = self.version
        return self._demand.answers(pred, [[None if v is None else to_value(v) for v in p] for p in patterns],
                                    constraints)

    def query(self, pred: str, pattern: list, bounds=None):
        """An iterator over the answers of pred matching pattern (None: free)."""
        if self.kind.get(pred) == "demand":
            return iter(self.demand(pred, [pattern])[0])
        if self.kind.get(pred, "plain") != "plain":
            return iter(self.constrained(pred, pattern, bounds))
        snap = self.ensure()
        rows = snap.lookup(pred, pattern)
        # Row by row: chunked transfer (lists of rows + member/2 in Prolog) was measured to give
        # no throughput gain — the cost is Janus's per-term conversion — and slower first answers.
        return snap.decode(rows)


# --------------------------------------------------------------------------- API used by gpu.pl
def define(name: str, text: "str | ParsedProgram | Source", device: str | None = None, options: list | None = None,
           base: str | None = None) -> list:
    """(Re)define a program; returns [[pred, arity, kind, ground arity], ...] of the predicates
    to define in Prolog (derived ones; kind: plain | weighted | fd | dbm | oct). Options:
    [[domain, D], [fd_size, N], [fd_limit, N], [const, Name, Value], ...]."""
    opts: dict = {}
    for o in options or []:
        if o[0] == "const":
            opts.setdefault("consts", {})[str(o[1])] = o[2]
        else:
            opts[str(o[0])] = o[1]
    p = _programs[name] = Program(name, text, device or DEFAULT_DEVICE, opts, base)
    out = []
    for k, v in sorted(p.idb.items()):
        if k.endswith("#0"):
            continue
        out.append([k, v, p.kind.get(k, "plain"), p.shape.get(k, ((v, 0), v))[0][0]])
    for q in p.props:
        out.append([q, 0, "prop", 0])
    return out


def define_rules(name: str, rules: list, device: str | None = None, options: list | None = None) -> list:
    """define/4 for a program given as structured rules (pdl/structured.py), as library(gpu)
    sends the clauses of Prolog source: the syntax tree is built directly, nothing is parsed."""
    from .structured import program
    return define(name, program(rules), device, options)


def define_sources(name: str, sources: list, device: str | None = None, options: list | None = None) -> list:
    """define/4 for a program made of several sources, in order:
        ["file", Path]     a text file in pdl's syntax (rules, facts, directives)
        ["text", Text]     the same, inline
        ["rules", Rules]   structured rules (pdl/structured.py): built directly, not parsed
    Their rules and facts together form one program; the files' directives apply to it."""
    from .structured import program as structured
    consts = {str(o[1]): o[2] for o in options or [] if o[0] == "const"}
    demand = any(o[0] == "demand" and o[1] for o in options or [])
    src, seen = Source(""), set()
    rules = []
    for kind, x in sources:
        if kind in ("file", "text"):
            text, base = x, None
            if kind == "file":
                with open(x) as f:
                    text = f.read()
                base = os.path.dirname(os.path.abspath(x))
                seen.add(os.path.realpath(x))
            part = read(text, base, Source(""), consts, seen)
            rules += parse(part.text, conditional=demand).rules
            for attr in ("domain", "fd_size", "fd_limit"):
                if getattr(part, attr) is not None:
                    setattr(src, attr, getattr(part, attr))
            if part.show is not None:
                src.show = (src.show or set()) | part.show
        elif kind == "rules":
            rules += structured(x, conditional=demand).rules
        else:
            raise ValueError(f"unknown source kind {kind!r}")
    src.text = by_arity(ParsedProgram(rules))
    return define(name, src, device, options)


def rules_text(rules: list) -> str:
    """The structured rules (pdl/structured.py) in pdl's syntax, for inspection (rules that
    are only safe on demand included)."""
    from .structured import program
    return "\n".join(str(r) for r in program(rules, conditional=True).rules)


def define_file(name: str, path: str, device: str | None = None, options: list | None = None) -> list:
    """define/4 for a program file in pdl's syntax (its #include files relative to it)."""
    with open(path) as f:
        return define(name, f.read(), device, options, os.path.dirname(os.path.abspath(path)))


def prop(name, pred) -> bool:
    """A propositional atom: true or false."""
    snap = _programs[name].ensure()
    return bool(len(snap.table(pred + "#0")))


def load(name, pred, tuples):
    _programs[name].load(pred, tuples)
    return True


def assert_fact(name, pred, args):
    _programs[name].assert_fact(pred, args)
    return True


def retract_fact(name, pred, args):
    _programs[name].retract_fact(pred, args)
    return True


def clear(name, pred):
    _programs[name].clear(pred)
    return True


def query(name, pred, pattern, bounds=None):
    """Answers of one call; bounds: the call's constraint on a constrained predicate's
    constrained arguments ([[a_1..a_k], c]: Σ a_i·Y_i =< c), from library(gpu)."""
    return _programs[name].query(pred, pattern, bounds)


_batch_stats = {"rounds": 0, "requests": 0}   # gpu_batch_stats/1


def demand_many(requests) -> list:
    """[[name, pred, pattern], ...] -> [answers, ...]: the calls of one gpu_batch/1 round,
    grouped per program and predicate so that each group is one engine update."""
    groups: dict = {}
    for k, (name, pred, pattern) in enumerate(requests):
        groups.setdefault((name, pred), []).append((k, pattern))
    out = [None] * len(requests)
    for (name, pred), items in groups.items():
        p = _programs[name]
        if p.kind.get(pred) == "demand":
            ans = p.demand(pred, [pat for _, pat in items])
        else:
            ans = [list(p.query(pred, pat)) for _, pat in items]
        for (k, _), a in zip(items, ans):
            out[k] = a
    _batch_stats["rounds"] += 1
    _batch_stats["requests"] += len(requests)
    return out


def batch_stats():
    return dict(_batch_stats)


def count(name, pred, pattern):
    """The number of answers of one call, without converting them for Prolog."""
    p = _programs[name]
    if p.kind.get(pred) == "demand":
        return len(p.demand(pred, [pattern])[0])
    if p.kind.get(pred, "plain") != "plain":
        return len(p.constrained(pred, pattern))
    return int(len(p.ensure().lookup(pred, pattern)))


def evaluate(name):
    _programs[name].ensure()
    return True


def stats(name):
    p = _programs[name]
    s = dict(p.stats)
    if p._demand is not None:
        s["demand"] = dict(p._demand.stats)
    s["sizes"] = [[k, v] for k, v in sorted(s.get("sizes", {}).items())]
    return s


# The answers of a goal as SWI-Prolog's toplevel prints them (all of them), as lines: consulted
# as tour_answers by the tour's tests and by pdl web's queries on a .pl program.
SWI_ANSWERS = r"""
tour_answers(Text, Lines) :-
    term_string(G, Text, [variable_names(Vs0)]),
    exclude([N=_]>>sub_atom(N, 0, _, _, '_'), Vs0, Vs),
    findall(Vs, call(G), Sols),
    (   Sols == [] -> Lines = ["false."]
    ;   Vs == [] -> Lines = ["true."]
    ;   length(Sols, K),
        findall(L, ( nth1(I, Sols, S), binding_text(S, B),
                     ( I < K -> format(string(L), "~s ;", [B]) ; format(string(L), "~s.", [B]) ) ), Lines)
    ).
binding_text(S, B) :-                % (as SWI's toplevel: unbound variables are not shown)
    findall(T, ( member(N=V, S), nonvar(V), copy_term(V, V1), numbervars(V1, 0, _),
                 format(string(T), "~w = ~W", [N, V1, [quoted(true), numbervars(true), portray(true)]]) ), Ts),
    (   Ts == [] -> B = "true" ; atomic_list_concat(Ts, ', ', A), atom_string(A, B) ).
"""


# --------------------------------------------------------------------------- launcher
PROLOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prolog")   # (pdl/prolog/gpu.pl: library(gpu))


def init_prolog():
    """Start the embedded SWI-Prolog (janus_swi) with library(gpu) loaded; returns janus."""
    import janus_swi as janus

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    janus.query_once("asserta(user:file_search_path(library, Dir))", {"Dir": PROLOG_DIR})
    janus.query_once("use_module(library(gpu))")
    return janus


def main(argv=None):
    """pdl-swipl: consult the files, then run SWI-Prolog's toplevel."""
    janus = init_prolog()
    for f in (argv if argv is not None else sys.argv[1:]):
        janus.consult(os.path.abspath(f))
    janus.prolog()


if __name__ == "__main__":
    main()
