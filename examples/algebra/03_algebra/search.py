"""search.py - the relation side of 03_algebra.lp: polymorphisms of a structure, found by search.

A polymorphism of Gamma (relations on D = {0, .., d-1}) satisfying identities is a solution of
the indicator problem: one variable per entry f(a1, .., an) of each operation symbol, the
identities merging entries (f(x,x,y) = f(y,x,x): one class) or fixing them (f(x,x,y) = y: the
value y), and one constraint per relation R (k-ary, m tuples) and symbol f (n-ary) for each
choice of n tuples of R: the k entries f(column j) must form a tuple of R - m^n scopes,
deduplicated by their classes. 03_algebra.lp builds the identities (as entry-level facts: the
same expansion its closure uses on the function side) and calls these externals:

    poly_find(+D, +Rels, +Arities, +Fixes, +Eqvs, +Ms, -Status, -Witness)
        Status: yes, no, timeout or too_large; Witness: [[Symbol, Entry, Value], ...] (entry
        a1 + d*a2 + d^2*a3 ... of the symbol's table), [] unless yes. Arities: [[S, N], ...]
        (symbol S is N-ary), or a list of arities in symbol order.
    poly_count(+D, +Rels, +N, +Cap, +Ms, -Status, -Count)
    poly_member(+D, +Rels, +N, +Cap, +Ms, -Code)
        every N-ary polymorphism (up to Cap of them), its table as one integer (sum v_e d^e);
        Status: all (Count is exact), capped (there are more), timeout or too_large.

The search is depth-first with generalized arc consistency on the table constraints (numpy,
domains as bit masks, d <= 4), smallest domain first. Set-at-a-time evaluation (Datalog) is
the wrong tool for this half: a rule derives every consistent partial assignment, a search
stops at the first solution. The other half - what a set of operations generates - is a
closure, and that is Datalog's (closure.lp).
"""
from __future__ import annotations

import time

import numpy as np

from pdl.external import Atom, external
from pdl.external import deadline as run_deadline

CHUNK = 1 << 20          # (choices of rows made at a time)
MAX_CHOICES = 1 << 26    # (more row choices than this per relation and symbol: too large)


class _Late(Exception):
    pass


def _tuples(r):
    return [tuple(int(v) for v in t) for t in r]


class Instance:
    """The indicator problem of identities over Gamma."""

    def __init__(self, d, rels, arities, fixes, eqvs, deadline):
        self.d, self.deadline = d, deadline
        self.offs, off = [], 0
        for n in arities:
            self.offs.append(off)
            off += d ** n
        N = off
        parent = np.arange(N)

        def find(x):
            r = x
            while parent[r] != r:
                r = parent[r]
            while parent[x] != r:
                parent[x], x = r, parent[x]
            return r
        for a, b in eqvs:
            ra, rb = find(int(a)), find(int(b))
            if ra != rb:
                parent[max(ra, rb)] = min(ra, rb)
        roots = np.array([find(x) for x in range(N)])
        uniq, cls = np.unique(roots, return_inverse=True)
        self.cls, self.C = cls, len(uniq)
        full = (1 << d) - 1
        self.dom = np.full(self.C, full, dtype=np.int64)
        self.dead = False
        for e, v in fixes:
            c = cls[int(e)]
            self.dom[c] &= 1 << int(v)
        if (self.dom == 0).any():
            self.dead = True
        self.groups = []   # (T: m x k values, S: s x k classes)
        for r in rels:
            T = np.array(_tuples(r), dtype=np.int64)
            if not len(T):
                self.dead = True
                continue
            m, k = T.shape
            if m == d ** k:   # (every tuple: no constraint)
                continue
            for si, n in enumerate(arities):
                if m ** n > MAX_CHOICES:
                    raise _TooLarge()
                S = self._scopes(T, n, self.offs[si])
                self.groups.append((T, S))
        self._index()

    def _scopes(self, T, n, off):
        m, k = T.shape
        d = self.d
        total = m ** n
        out = []
        for start in range(0, total, CHUNK):
            if _late(self.deadline):
                raise _Late()
            idx = np.arange(start, min(total, start + CHUNK), dtype=np.int64)
            ent = np.full((len(idx), k), off, dtype=np.int64)
            rest = idx.copy()
            p = 1
            for i in range(n):
                row = rest % m
                rest //= m
                ent += T[row] * p
                p *= d
            out.append(np.unique(self.cls[ent], axis=0))
        S = np.unique(np.concatenate(out), axis=0) if len(out) > 1 else out[0]
        return S

    def _index(self):
        """For each group: which scopes read each class (CSR)."""
        self.where = []
        for T, S in self.groups:
            s, k = S.shape
            flat = S.reshape(-1)
            sc = np.repeat(np.arange(s), k)
            order = np.argsort(flat, kind="stable")
            starts = np.searchsorted(flat[order], np.arange(self.C + 1))
            self.where.append((sc[order], starts))

    def propagate(self, dom, changed=None):
        """Generalized arc consistency to a fixpoint (in place). False: a domain emptied."""
        d = self.d
        first = True
        while True:
            if _late(self.deadline):
                raise _Late()
            new_changed = np.zeros(self.C, dtype=bool)
            for (T, S), (sc, starts) in zip(self.groups, self.where):
                if changed is None and first:
                    act = S
                else:
                    cl = np.nonzero(changed)[0]
                    if not len(cl):
                        continue
                    ids = np.concatenate([sc[starts[c]:starts[c + 1]] for c in cl]) if len(cl) else np.zeros(0, np.int64)
                    if not len(ids):
                        continue
                    act = S[np.unique(ids)]
                m, k = T.shape
                ok = np.ones((len(act), m), dtype=bool)
                for j in range(k):
                    ok &= ((dom[act[:, j]][:, None] >> T[None, :, j]) & 1).astype(bool)
                for j in range(k):
                    sup = np.zeros(len(act), dtype=np.int64)
                    for v in range(d):
                        cols = T[:, j] == v
                        if cols.any():
                            sup |= ok[:, cols].any(axis=1).astype(np.int64) << v
                    before = dom[act[:, j]].copy()
                    np.bitwise_and.at(dom, act[:, j], sup)
                    after = dom[act[:, j]]
                    new_changed[act[:, j][after != before]] = True
            if (dom == 0).any():
                return False
            if not new_changed.any():
                return True
            changed, first = new_changed, False

    def solutions(self, cap):
        """Depth-first: the solutions (class values), up to cap of them."""
        if self.dead:
            return
        dom = self.dom.copy()
        if not self.propagate(dom):
            return
        pop = np.array([bin(x).count("1") for x in range(1 << self.d)])
        deg = np.zeros(self.C, dtype=np.int64)
        for T, S in self.groups:
            np.add.at(deg, S.reshape(-1), 1)
        stack = [dom]
        found = 0
        while stack:
            if _late(self.deadline):
                raise _Late()
            dom = stack.pop()
            sizes = pop[dom]
            open_ = np.nonzero(sizes > 1)[0]
            if not len(open_):
                yield np.array([int(x).bit_length() - 1 for x in dom])
                found += 1
                if found >= cap:
                    return
                continue
            best = open_[np.lexsort((-deg[open_], sizes[open_]))[0]]
            vals = [v for v in range(self.d) if (dom[best] >> v) & 1]
            for v in reversed(vals):   # (the least value tried first)
                nd = dom.copy()
                nd[best] = 1 << v
                ch = np.zeros(self.C, dtype=bool)
                ch[best] = True
                if self.propagate(nd, ch):
                    stack.append(nd)

    def tables(self, values, arities):
        out = []
        for si, n in enumerate(arities):
            off = self.offs[si]
            out.append([int(values[self.cls[off + e]]) for e in range(self.d ** n)])
        return out

    def triples(self, values, arities):
        """[[Symbol, Entry, Value], ...]: the witness, entry by entry."""
        return [[si, e, v] for si, t in enumerate(self.tables(values, arities)) for e, v in enumerate(t)]


class _TooLarge(Exception):
    pass


def _deadline(ms):
    return time.perf_counter() + max(1, int(ms)) / 1000.0


def _late(own):
    """Past the search's own limit (it answers timeout); past the run's (pdl's deadline: the run
    is cut, or cancelled), the run's own Timeout - so no answer of a cut run is remembered."""
    now = time.perf_counter()
    d = run_deadline()
    if d is not None and now > d:
        from pdl.engine import Timeout
        raise Timeout("the run's deadline passed during a search")
    return now > own


@external("poly_find/8")
def poly_find(d, rels, arities, fixes, eqvs, ms):
    if arities and isinstance(arities[0], (list, tuple)):
        arities = [n for _, n in sorted((int(s), int(n)) for s, n in arities)]
    try:
        inst = Instance(d, rels, arities, fixes, eqvs, _deadline(ms))
        for sol in inst.solutions(1):
            yield (Atom("yes"), inst.triples(sol, arities))
            return
        yield (Atom("no"), [])
    except _Late:
        yield (Atom("timeout"), [])
    except (_TooLarge, MemoryError):
        yield (Atom("too_large"), [])


_ENUM: dict = {}


def _enumerate(d, rels, n, cap, ms):
    key = (d, repr(rels), n, cap, ms)
    if key in _ENUM:
        return _ENUM[key]
    codes, status = [], "all"
    if d ** n > 30:   # (a table as one integer: d^(d^n) < 2^61)
        status = "too_large"
    else:
        try:
            inst = Instance(d, rels, [n], [], [], _deadline(ms))
            for sol in inst.solutions(cap + 1):
                t = inst.tables(sol, [n])[0]
                codes.append(sum(v * d ** e for e, v in enumerate(t)))
            if len(codes) > cap:
                codes, status = codes[:cap], "capped"
        except _Late:
            status = "timeout"
        except (_TooLarge, MemoryError):
            status = "too_large"
    if len(_ENUM) > 64:
        _ENUM.clear()
    _ENUM[key] = (status, codes)
    return _ENUM[key]


@external("poly_count/7")
def poly_count(d, rels, n, cap, ms):
    status, codes = _enumerate(d, rels, n, cap, ms)
    yield (Atom(status), len(codes))


@external("poly_member/6")
def poly_member(d, rels, n, cap, ms):
    status, codes = _enumerate(d, rels, n, cap, ms)
    for c in codes:
        yield (c,)




@external("width_one/4")
def width_one(d, rels, ms):
    """Width 1 (CSP(Gamma) solved by arc consistency) iff there is a homomorphism from the power
    structure P(Gamma) to Gamma (Feder, Vardi 1998; Dalmau, Pearson 1999): its elements the
    nonempty subsets of D, a K-ary relation holding of (S1, .., SK) iff some nonempty R' <= R has
    projections S1, .., SK. Those tuples of sets are closed under coordinatewise union, so they
    are the union-closure of R's tuples (as singletons) - a few thousand at most here; the
    homomorphism is then a small constraint problem (2^d - 1 variables), searched as above."""
    deadline = _deadline(ms)
    try:
        sets = (1 << d) - 1                       # variable S - 1 for the nonempty set S (a bit mask)
        groups = []
        for r in rels:
            T = np.array(_tuples(r), dtype=np.int64)
            if not len(T):
                yield (Atom("no"),)
                return
            k = T.shape[1]
            seen = {tuple(int(1 << v) for v in t) for t in T}
            todo = list(seen)
            base = list(seen)
            while todo:
                if _late(deadline):
                    raise _Late()
                a = todo.pop()
                for b in base:
                    u = tuple(x | y for x, y in zip(a, b))
                    if u not in seen:
                        seen.add(u)
                        todo.append(u)
            S = np.array(sorted(seen), dtype=np.int64) - 1
            groups.append((T, S))
        inst = Instance.__new__(Instance)
        inst.d, inst.deadline, inst.C, inst.groups = d, deadline, sets, groups
        inst.dom = np.full(sets, (1 << d) - 1, dtype=np.int64)
        inst.dead = False
        inst._index()
        for _ in inst.solutions(1):
            yield (Atom("yes"),)
            return
        yield (Atom("no"),)
    except _Late:
        yield (Atom("timeout"),)
