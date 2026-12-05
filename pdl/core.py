"""The Rust path: a stratum a tuple at a time in pdl_core (core/, built with maturin), where the
engine would use the small path (pdl/small.py) - the same plan (pdl/core_ir.py), the same ids,
the same model, the same interface (run_full, run, reads_rows, mirror_rows), so the engine's
choices (Engine._eval_small_first, Engine._semi_naive) are unchanged; only the work is native.

A stratum the IR cannot express yet (terms, built-in calls, collect, typeof, ...) stays on the
small path. Without the module (not built, or PDL_CORE=python) everything runs in Python, as
before.

The relations a stratum reads are copied into Rust once and kept (CoreRel: rows, hash set,
indexes) on the engine's run cache while the relation is the same object with the same rows,
as small.py keeps its host copies; its own relations come over each run (its base facts, or in
a recursive stratum's tail its rows so far)."""
from __future__ import annotations

import json
import os
import time

import numpy as np

from . import core_ir, dense

try:   # (the native module: `maturin develop --release` in core/)
    import pdl_core as _rs
except ImportError:   # pragma: no cover
    _rs = None


SUM_CYCLE = ("no fixpoint for {scc} after {n} iterations (cyclic derivations give infinite counts; "
             "for float sums: not converging to the tolerance)")


def available() -> bool:
    """Is the Rust path there (built and not turned off: PDL_CORE=python)?"""
    return _rs is not None and os.environ.get("PDL_CORE", "rust") != "python"


def _np(t, arity: int) -> np.ndarray:
    """Rows (a tensor: torch's, or pdl/numpy_torch's) as a contiguous int64 array (n x arity) -
    no copy for CPU rows already so."""
    if t is None:
        return np.empty((0, arity), dtype=np.int64)
    a = t.cpu().numpy() if hasattr(t, "cpu") else np.asarray(t)
    return np.ascontiguousarray(a.reshape(-1, arity), dtype=np.int64)


def compile_stratum(engine, scc, rules) -> "Stratum | None":
    """The stratum for the Rust path, or None (not available, or the IR cannot express it).
    Memoized on the engine per stratum (the rules, the integers' offset)."""
    memo = engine.__dict__.setdefault("_core_strata", {})
    fs = frozenset(scc)
    # (and the float columns of its own predicates: an integer there is stored as a float, a sum
    # head's column summed as floats - a column that came to hold floats compiles it again)
    off = (engine.symbols.off, tuple(sorted((p, tuple(sorted(engine.float_cols.get(p, ())))) for p in scc)),
           engine.max_iterations, engine.tolerance, engine.abs_tolerance)   # (a recursive sum's: in its IR)
    m = memo.get(fs)
    if m is not None and m[1] == off and len(m[0]) == len(rules) and all(a is b for a, b in zip(m[0], rules)):
        return m[2]
    if not available():
        memo[fs] = (tuple(rules), off, None)
        return None
    try:
        st = Stratum(engine, scc, rules, core_ir.stratum_ir(engine, scc, rules))
    except core_ir.Unsupported:
        st = None
    except ValueError:   # (the Rust compiler's: a key or a rule too wide)
        st = None
    memo[fs] = (tuple(rules), off, st)
    return st


def _collect_table(name: str):
    """(aux relation, kind, keys, free variables) of an IR collect table's name."""
    aux, kind, k, f = name[len("@collect/"):].rsplit("/", 3)   # (aux may be name/arity itself)
    return aux, kind, int(k), int(f)


def rel_for(engine, name, arity):
    """A relation as the engine has it, for the Rust loop (CoreProgram): a Rust result itself,
    else its rows copied into Rust (kept on the run cache while it is the same); a collect table
    (@collect/aux/kind/k/f) folded from its aux relation, kept likewise."""
    e = engine
    src = _collect_table(name)[0] if name.startswith("@collect/") else name
    rel = e.rels.get(src)
    if src is name and rel is not None and rel.core is not None:
        return rel.core
    if rel is not None and e.dense_sums and (rel.dense is not None or
                                             src in e._carried_rows and len(rel) >= dense.MIN_WORK):
        return None   # (a table - a simulation's grid, or its state carried as rows, of a grid's size:
                      #  the stratum reading it is the engine's, the dense path - not its rows copied here)
    cache = e._run_cache
    memo = cache.setdefault("core_host", {}) if cache is not None else {}
    m = memo.get(name)
    n = len(rel) if rel is not None else 0
    off = e.symbols.off
    if m is None or m[0] is not rel or m[1] != n or m[3] != off:
        if name.startswith("@collect/"):
            rows = fold_table(e, name, rel)
        else:
            rows = _np(rel.rows if rel is not None and n else None, arity)
        m = memo[name] = [rel, n, _rs.CoreRel(arity, rows), off]
    return m[2]


def fold_table(e, name, rel) -> np.ndarray:
    """A collect table: the aux relation's rows grouped by keys and free variables, each group
    folded (findall's list, the count, the sum, ...), as the tensor path folds them
    (Engine._collect_g): rows (keys.., free.., result)."""
    from .builtins import fold_group
    _, kind, k, f = _collect_table(name)
    width = k + f
    if rel is None or not len(rel):
        return np.empty((0, width + 1), np.int64)
    if available() and hasattr(_rs, "fold_collect") and e.device.type == "cpu":   # (folded in Rust)
        h = rel.core if rel.core is not None else _rs.CoreRel(rel.arity, _np(rel.rows, rel.arity))
        got = _rs.fold_collect(h, kind, k, f, e.symbols.off, sync_terms(e))
        if got is not None:
            flush_terms(e)   # (lists made there: in the symbol table before anyone reads them)
            return got.rows()
    rows = _np(rel.rows, rel.arity)
    gu, ginv = np.unique(rows[:, :width], axis=0, return_inverse=True)
    ginv = ginv.reshape(-1)
    order = np.argsort(ginv, kind="stable")
    bounds = np.searchsorted(ginv[order], np.arange(len(gu) + 1))
    out = []
    for j, g in enumerate(gu):
        res = fold_group(kind, e.symbols, rows[order[bounds[j]:bounds[j + 1]], width:])
        if res is not None:
            out.append([int(x) for x in g] + [int(e._intern(res))])
    return np.array(out, np.int64).reshape(-1, width + 1)


def terms_of(engine):
    """The Rust side's terms (CoreTerms), kept on the engine's symbol table: its terms mirrored
    (sync_terms - before a Rust run) and the new ones made in Rust written to it (flush_terms -
    before Python reads anything, and after)."""
    s = engine.symbols
    t = s.__dict__.get("_core_terms")
    if t is None:
        from .parser import NIL
        for name, k in (("[|]", 2), ("max", 2), ("min", 2), ("-", 2)):   # (the functors Rust builds with:
            s._code(name, k)                                              #  lists, max(V, W), K-V)
        s.intern(NIL)
        t = s._core_terms = _rs.CoreTerms()
        t.reset(s.off)
    return t


def entries_since(s, start):
    """(start, functor codes, arguments -1 padded, arity per functor code) of the symbol table's
    entries start.. - None if there are none."""
    n = len(s.strings)
    if n <= start:
        return None
    k = len(s._argb)
    args = np.stack([a[start:n] for a in s._argb], axis=1) if k else np.empty((n - start, 0), np.int64)
    fun = np.ascontiguousarray(s._funb[start:n])
    texts = []   # (atoms' and strings' texts: the standard order, in Rust)
    for j in np.nonzero(fun < 0)[0].tolist():
        v = s.strings[start + j]
        if isinstance(v, str):
            texts.append((start + j, 1, v))
        elif hasattr(v, "text"):
            texts.append((start + j, 2, v.text))
    return start, fun, np.ascontiguousarray(args), [a for _, a in s._fname], [f for f, _ in s._fname], texts


def sync_terms(engine):
    """The Rust side's mirror of the symbol table, brought up to date (a new integer offset:
    made again)."""
    s = engine.symbols
    t = s.__dict__.get("_core_terms") or terms_of(engine)
    if t.pending():
        write_terms(s, *t.take())
    n = len(s.strings)
    if t.synced == n and t.off == s.off:   # (as it was: most calls - nothing to do)
        return t
    if t.off != s.off or t.synced > n:
        t.reset(s.off)
    got = entries_since(s, t.synced)
    if got is not None:
        t.sync(*got)
    return t


def write_terms(s, first, codes, args):
    """Terms made in Rust into the symbol table, as entries first, first + 1, ... (numbered
    there: the table must not have grown under them); a packable one in its functor's sorted
    table, the others in the dict - where compound_ids looks."""
    if not codes:
        return
    if len(s.strings) != first:
        raise RuntimeError(f"Rust terms: {len(s.strings) - first} entries added under the run's new terms")
    s._add_terms(list(codes), [tuple(a) for a in args])
    packed = {}
    for j, (code, a) in enumerate(zip(codes, args), first):
        functor, k = s._fname[code]
        w = 63 // k if k else 0
        if 0 < k <= 3 and min(a) >= 0 and max(a) < 1 << w:
            key = 0
            for x in a:
                key = (key << w) | x
            ks, es = packed.setdefault((functor, k), ([], []))
            ks.append(key)
            es.append(j)
        else:
            s.index[(functor, tuple(a))] = j
            s.strings[j] = (functor, tuple(a))
    for (functor, k), (ks, es) in packed.items():
        s._register_packed(functor, k, ks, es)


def flush_terms(engine):
    """The terms made in Rust since, written to the symbol table."""
    t = engine.symbols.__dict__.get("_core_terms")
    if t is not None and t.pending():
        write_terms(engine.symbols, *t.take())


class Handles(dict):
    """run_full's result kept in Rust: pred -> (CoreRel, its largest narrow id, rows gained)."""
    handles = True


class Host:
    """What a Rust run asks of the engine (pdl_core's Host): terms - made, taken apart, their
    kinds, through the symbol table (the Rust side keeps what it got: CoreTerms) - and built-in
    calls (pdl/builtins.py), solved as the tensor path solves them."""

    def __init__(self, engine, calls):
        self.e, self.s, self.calls = engine, engine.symbols, calls

    def write_terms(self, first, codes, args):
        """(a run's built-in call is next: it decodes) the terms made in Rust so far"""
        write_terms(self.s, first, codes, args)

    def entries_since(self, start):
        return entries_since(self.s, start)

    def order(self, a, b):
        """the standard order of two ids (one the Rust mirror lacks)"""
        from .order import compare
        return compare(self.s.decode(a), self.s.decode(b))

    def make(self, code, args):
        """The term's id, made if new - where compound_ids keeps it: the sorted table of its
        functor (3 arguments at most, each narrow enough to pack), else the dict."""
        s = self.s
        functor, k = s._fname[code]
        if not args:
            return 4 * s._entry((functor, ())) + 1
        w = 63 // k
        if k > 3 or min(args) < 0 or max(args) >= 1 << w:
            return 4 * s._entry((functor, tuple(args))) + 1
        return int(s._few_ids(functor, [[a] for a in args], 1, k, w, True)[0])

    def apart(self, i):
        s, j = self.s, i >> 2
        if i & 3 != 1 or j >= len(s.strings):
            return None
        code = int(s._funb[j])
        if code < 0:
            return None
        return code, [int(s._argb[p][j]) for p in range(s._fname[code][1])]

    def kind(self, i):
        """typeof of an id not a number: 2 a compound term, 4 a string, 1 an atom."""
        if self.apart(i) is not None:
            return 2
        j = i >> 2
        return 4 if j < len(self.s.strings) and int(self.s._funb[j]) == -2 else 1

    def call(self, site, vals):
        from .builtins import solutions
        from .engine import _same_value
        c = self.calls[site]
        s = self.s
        decoded = [None if v is None else s.decode(v) for v in vals]
        free = [p for p, v in enumerate(vals) if v is None]
        out = []
        for sol in solutions(c["name"], c["arity"], decoded):
            seen = {}
            for p in free:   # (a free variable twice: equal values)
                name = c["vars"][p]
                if name is not None and name in seen and not _same_value(seen[name], sol[p]):
                    break
                if name is not None:
                    seen.setdefault(name, sol[p])
            else:
                out.append([s.intern(sol[p]) for p in free])
        return out


class Stratum:
    """A stratum compiled for the Rust path (small.Stratum's interface)."""
    KEEP_ABOVE = 100e-6   # (a run costing more: its rules' rows are kept, for rules whose inputs stay)

    def __init__(self, engine, scc, rules, ir):
        self.e = engine
        self.scc = list(scc)
        self.preds = set(scc)
        self.rules = list(rules)
        arity = {}
        for r in rules:
            arity[r.head.pred] = len(r.head.args)
            for lit in r.body:
                a = getattr(lit, "atom", lit)
                if hasattr(a, "pred"):
                    arity[a.pred] = len(a.args)
        arity.update({p: n for p, n in engine.arity.items() if p in arity})
        for r in ir["rules"]:   # (collect tables: keys, free variables and the result; and what the plan
            for ops in [r["full"]] + [d["ops"] for d in r["deltas"]]:   # reads besides its atoms - a negated
                for o in ops:                                            # projection's source)
                    if o["op"] == "collect":
                        _, _, k, f = _collect_table(o["pred"])
                        arity[o["pred"]] = k + f + 1
                    elif "pred" in o and o["pred"] not in arity and o["pred"] in engine.arity:
                        arity[o["pred"]] = engine.arity[o["pred"]]
        self.arity = arity
        self.st = _rs.CoreStratum(json.dumps(ir), arity)
        self.inputs = list(self.st.inputs)
        self.recursive = self.st.recursive
        self.agg = set(ir.get("agg", {}))   # (min / max heads: their rows come back as the best per group)
        self.sums = set(ir.get("sums", {}))
        self.host = Host(engine, ir.get("calls", []))
        self.kept, self.kept_in = {}, None   # (per rule: (its key, its rows) - see run_full)
        self.took = None   # (the last run's seconds: rows kept per rule only where runs cost)
        self._reads_set = self.preds | set(self.inputs)

    def _terms(self):
        return terms_of(self.e)

    # -- the relations
    def _rows(self, p) -> np.ndarray:
        rel = self.e.rels.get(p)
        return _np(rel.rows if rel is not None and len(rel) else None, self.arity[p])

    def _host(self, p):
        """An input relation in Rust: an earlier Rust stratum's result itself, else a copy kept
        on the run cache while the relation is the same (a collect table: while its aux
        relation is, and the integers' offset)."""
        src = _collect_table(p)[0] if p.startswith("@collect/") else p
        rel = self.e.rels.get(src)
        if src is p and rel is not None and rel.core is not None:
            return rel.core
        cache = self.e._run_cache
        memo = cache.setdefault("core_host", {}) if cache is not None else {}
        m = memo.get(p)
        n = len(rel) if rel is not None else 0
        off = self.e.symbols.off
        if m is None or m[0] is not rel or m[1] != n or m[3] != off:
            rows = self._fold(p, rel) if p.startswith("@collect/") else self._rows(p)
            m = memo[p] = [rel, n, _rs.CoreRel(self.arity[p], rows), off]
        return m[2]

    def _fold(self, name, rel) -> np.ndarray:
        return fold_table(self.e, name, rel)

    def _cached(self, p) -> bool:
        m = ((self.e._run_cache or {}).get("core_host") or {}).get(p)
        rel = self.e.rels.get(_collect_table(p)[0] if p.startswith("@collect/") else p)
        return m is not None and m[0] is rel and m[1] == (len(rel) if rel is not None else 0)

    def reads_rows(self) -> int:
        """The rows a run would copy over (its own, and its inputs not kept)."""
        n = 0
        for p in self.preds | set(self.inputs):
            rel = self.e.rels.get(p)
            if rel is not None and (p in self.preds or not self._cached(p)):
                n += len(rel)
        return n

    def mirror_rows(self) -> int:
        return sum(len(self.e.rels[p]) for p in self._reads_set if p in self.e.rels)

    def sizes(self) -> tuple[int, int]:
        """(reads_rows, mirror_rows), in one pass."""
        e = self.e
        rels = e.rels
        memo = ((e._run_cache or {}).get("core_host") or {})
        reads = every = 0
        for p in self._reads_set:
            rel = rels.get(p)
            if rel is None:
                continue
            n = len(rel)
            every += n
            if p in self.preds:
                reads += n
                continue
            if rel.core is not None:   # (Rust's already: nothing copied)
                continue
            m = memo.get(p)
            if m is None or m[0] is not rel or m[1] != n:
                reads += n
        return reads, every

    # -- running
    def _timeout(self):
        d = self.e.deadline
        return None if d is None else d - time.perf_counter()

    def _stopped(self, status, value):
        """Raise for a run that stopped short (budget: the caller's None)."""
        if status == "rebias":
            from .engine import _Rebias
            raise _Rebias(value)
        if status == "limit":
            raise RuntimeError(f"no fixpoint for {self.scc} after {value} iterations "
                               "(diverging arithmetic, max over a growing cycle, or terms that "
                               "keep growing: bound the recursion, or evaluate on demand?)")
        if status == "cycle":
            raise RuntimeError(SUM_CYCLE.format(scc=self.scc, n=value))
        if status == "timeout":
            self.e._tick()
            raise RuntimeError(f"{self.scc}: past the deadline")

    def run_full(self, limit, budget: int):
        """small.Stratum.run_full: (levels, {pred: new rows}) or None (over budget)."""
        e = self.e
        # (rows kept per rule: its key costs a microsecond a rule, a rule here a few - worth it
        # only where the stratum's run costs)
        keep = e.rule_reuse and not self.recursive and e._run_cache is not None and \
            (self.took is None or self.took > self.KEEP_ABOVE)
        if self.kept_in is not e._run_cache:   # (kept rows go with the run cache, as the engine's do)
            self.kept, self.kept_in = {}, e._run_cache
        kept, keys = [], []
        for i, r in enumerate(self.rules):
            k = e._rule_key(r) if keep else None
            got = self.kept.get(i) if keep else None
            if got is not None and got[0] == k:
                kept.append(got[1])
                e.rules_reused += 1
            else:
                kept.append(None)
            keys.append(k)
        t0 = time.perf_counter()
        narrow = [[c for c in range(self.arity[p]) if c not in e.wide_cols.get(p, ())] for p in self.scc]
        inputs, own = [self._host(p) for p in self.inputs], [self._rows(p) for p in self.scc]
        terms = sync_terms(e)
        try:
            status, value, new, rows, handles, tops = self.st.run_full(
                inputs, own, e.symbols.off, limit, self._timeout(), budget, kept, keep, self.host, terms, True, narrow)
        finally:
            flush_terms(e)
        self.took = time.perf_counter() - t0
        if status == "budget":
            return None
        self._stopped(status, value)
        if keep:
            for i, x in enumerate(rows):
                if x is not None and len(x) <= e.RULE_REUSE_ROWS:
                    self.kept[i] = (keys[i], x)
        e.core_strata += 1
        e._tick()
        return value, Handles((p, (handles[k], tops[k][0], tops[k][1])) for k, p in enumerate(self.scc))

    def run(self, delta: dict, depth0: int, limit):
        """small.Stratum.run: (levels, {pred: new rows}, {pred: rows left}), or None if it reads
        a relation too large to index on the host."""
        from . import small
        e = self.e
        if self.agg or self.sums:   # (min / max heads in a recursion's tail: tensors keep the bests;
            return None             # sums: totals, not new tuples)
        for p in self.inputs:
            rel = e.rels.get(p)
            if rel is not None and len(rel) > small.LOWER_MAX:
                return None
        inputs, own = [self._host(p) for p in self.inputs], [self._rows(p) for p in self.scc]
        terms = sync_terms(e)
        try:
            status, value, new, left, _, _ = self.st.run_delta(
                inputs, own, [_np(delta.get(p), self.arity[p]) for p in self.scc], e.symbols.off, depth0,
                small.EXIT, limit, self._timeout(), self.host, terms)
        finally:
            flush_terms(e)
        self._stopped(status, value)
        e.core_strata += 1
        e._tick()
        return value, {p: new[k] for k, p in enumerate(self.scc)}, {p: left[k] for k, p in enumerate(self.scc)}
