"""A min / max recursion kept up to date as a weighted graph (Engine._eval_min_incremental).

A stratum of one min (or max) predicate whose recursive rules are linear and add to the value
they read - dist(X2, Y, D) :- dist(X, Y, D0), ..., cost(X2, Y, C), D is D0 + C - is a
shortest (longest) path problem: a group (the non-aggregated columns, a key) is a node, a
recursive rule's derivation from a group's value V0 is an edge of weight w (the head value
is V0 + w), a non-recursive rule's row is a start value. Here the edges are found by the rules
themselves: each recursive rule evaluated over the nodes with V0 = 0 gives, as its head value,
the weight (its head carries the source's columns too). They are kept from run to run, and
when the inputs change only the sources whose derivations read the changed rows get their
edges anew (the rules evaluated over the lost rows, with the last run's relations, and over
the gained ones). Then, with integer values (exact sums):

  suspects: the groups whose stored value came by a lost edge or start, or by a suspect
    (along tight edges: T[src] + w == T[dst]), a vectorized breadth-first search; their
    values are dropped, the others keep theirs (see Engine._eval_min_incremental);
  relax: from the new starts, the new edges' sources and the suspects' neighbours, a
    label-correcting loop over the edges (each round: the out-edges of the groups that
    improved, a scatter-min), to the fixpoint.

A round is a dozen tensor operations over the edges at hand, against a semi-naive iteration's
joins, keys and inserts: a wall on a 256 x 256 flow field in tens of ms instead of 0.4 s.
"""
from __future__ import annotations

from dataclasses import replace

import torch

from .parser import Atom

I64 = torch.int64
INF = 1 << 62


class Decline(Exception):
    """Not this way (floats, ranked keys, ...): the engine uses another."""


class Graph:
    """The edges and starts of a stratum's last run, by packed group keys."""

    def __init__(self, src, dst, w, start_k, start_v, gen):
        self.src, self.dst, self.w = src, dst, w            # edges: source, target keys; weights
        self.start_k, self.start_v = start_k, start_v       # starts: keys, values
        self.gen = gen                                      # (sorted) the keys whose edges these are


def _edge_rule(engine, r, i):
    """r with its head extended by the recursive atom's group columns (cached per rule)."""
    cache = engine._min_edge_rules
    if id(r) not in cache:
        p = r.head.pred
        pos = engine.agg[p][0]
        src = tuple(t for c, t in enumerate(r.body[i].args) if c != pos)
        cache[id(r)] = replace(r, head=Atom(p + "@edges", tuple(r.head.args) + src))
    return cache[id(r)]


class Path:
    """One run's work on a stratum (see the module's comment)."""

    def __init__(self, engine, scc, rules, plan, old_rel, old_in, lost, gained, graph):
        e = self.e = engine
        self.p = p = plan["pred"]
        self.rec = plan["rec"]
        self.rules = rules
        self.ar = e.arity[p]
        self.pos, self.op = e.agg[p]
        self.sign = 1 if self.op == "min" else -1   # (max: the same on negated values)
        self.off = e.symbols.off
        self.dev = e.device
        self.old_rel, self.old_in, self.lost, self.gained = old_rel, old_in, lost, gained
        self.graph = graph
        self.base_rules = [r for r in rules if id(r) not in self.rec]
        self.rec_rules = [r for r in rules if id(r) in self.rec]
        table = old_rel.rows
        if self.ar < 2 or not e._stable_keys(p, table):
            raise Decline
        self.table = table

    # ------------------------------------------------------------ values and keys
    def num(self, ids):
        """Values (ids) as integers, signed so that smaller is better; Decline for floats."""
        if len(ids) and not bool(((ids & 1) == 0).all()):
            raise Decline
        return self.sign * ((ids >> 1) - self.off)

    def ids(self, v):
        v = self.sign * v
        if len(v) and int(v.min()) < -self.off:
            raise Decline   # (a negative value the ids cannot hold: the engine widens its offset)
        return (v + self.off) << 1

    def keys(self, rows):
        """Group keys of rows of the predicate (packed: the same in every call)."""
        if len(rows) == 0:
            return torch.empty(0, dtype=I64, device=self.dev)
        if not self.e._stable_keys(self.p, rows):
            raise Decline
        (k,) = self.e._group_keys(self.p, rows)
        return k

    def with_value(self, groups, value_id):
        """Rows of the predicate: the group columns given, the value column set."""
        n = len(groups)
        cols = list(groups.T)
        cols.insert(self.pos, torch.full((n,), value_id, dtype=I64, device=self.dev))
        return torch.stack(cols, 1) if n else torch.empty((0, self.ar), dtype=I64, device=self.dev)

    def groups(self, rows):
        return torch.cat([rows[:, :self.pos], rows[:, self.pos + 1:]], 1)

    def probe(self, groups):
        """A relation of these groups with value 0 (edges: the head value is the weight)."""
        from .engine import Relation
        rel = Relation(self.p, self.ar, self.dev)
        rel.wide = self.e.wide_cols.get(self.p, frozenset())
        rows = self.with_value(groups, self.e._intern(0))
        if len(rows):
            rel.set_base(*self.e._dedup(rows))
        return rel

    # ------------------------------------------------------------ edges and starts, by the rules
    def edges(self, jobs, full, delta):
        """(source keys, target keys, weights) of the derivations of these jobs [(rule, body
        position reading delta or None)], by the rules extended with their sources' columns."""
        rows = self.e._derive_rows([(_edge_rule(self.e, r, self.rec[id(r)]), i) for r, i in jobs], full, delta)
        if rows is None:
            z = torch.empty(0, dtype=I64, device=self.dev)
            return z, z, z
        head, src_g = rows[:, :self.ar], rows[:, self.ar:]
        return self.keys(self.with_value(src_g, 0)), self.keys(head), self.num(head[:, self.pos])

    def from_sources(self, groups, full):
        """The out-edges of these groups."""
        probe = self.with_value(groups, self.e._intern(0))
        return self.edges([(r, self.rec[id(r)]) for r in self.rec_rules], full, {self.p: probe})

    def starts(self, full):
        """(keys, values) of the non-recursive rules' rows."""
        rows = self.e._derive_rows([(r, None) for r in self.base_rules], full, {})
        if rows is None:
            z = torch.empty(0, dtype=I64, device=self.dev)
            return z, z
        return self.keys(rows), self.num(rows[:, self.pos])

    # ------------------------------------------------------------ the run
    def run(self):
        e, p = self.e, self.p
        old_full = dict(e.rels)
        old_full.update(self.old_in)
        new_full = dict(e.rels)
        tk = self.keys(self.table)
        tv = self.num(self.table[:, self.pos])
        g = self.graph
        if g is not None and len(tk) and not bool(torch.isin(tk, g.gen).all()):
            g = None   # (a graph of another run than this table's: made again from the table, below)
        if g is None:   # (the last run had none: its edges and starts, from its relations)
            s, d, w = self.from_sources(self.groups(self.table), old_full)
            sk, sv = self.starts(old_full)
            g = Graph(s, d, w, sk, sv, torch.unique(tk))
        # the sources whose derivations read changed rows: their edges anew
        S = []
        atoms = lambda r, qs: [i for i, l in enumerate(r.body) if isinstance(l, Atom) and l.pred in qs]
        probe = self.probe(self.unpack(g.gen))
        for rows, full in ((self.lost, old_full), (self.gained, new_full)):
            if rows:
                full = dict(full)
                full[p] = probe
                S.append(self.edges([(r, i) for r in self.rec_rules for i in atoms(r, rows.keys())], full, rows)[0])
        S = torch.unique(torch.cat(S)) if S else torch.empty(0, dtype=I64, device=self.dev)
        s2, d2, w2 = self.from_sources(self.unpack(S), new_full)
        keep = ~torch.isin(g.src, S)
        src, dst, w = torch.cat([g.src[keep], s2]), torch.cat([g.dst[keep], d2]), torch.cat([g.w[keep], w2])
        bk, bv = self.starts(new_full)
        # the nodes: the generated sources (the old table among them), the new edges' targets
        # and the starts; new ones get their edges, until there are none
        gen, fresh_from = g.gen, torch.cat([d2, bk])
        while True:
            fresh = torch.unique(fresh_from[~torch.isin(fresh_from, gen)])
            if len(fresh) == 0:
                break
            s3, d3, w3 = self.from_sources(self.unpack(fresh), new_full)
            src, dst, w = torch.cat([src, s3]), torch.cat([dst, d3]), torch.cat([w, w3])
            gen = torch.unique(torch.cat([gen, fresh]))
            fresh_from = d3
        nk = gen   # (sorted, unique: every node's edges are known)
        n = len(nk)
        at = lambda k: torch.searchsorted(nk, k)
        T = torch.full((n,), INF, dtype=I64, device=self.dev)
        T[at(tk)] = tv
        # suspects: by lost edges (of the changed sources: old ones not among their new
        # ones) and lost starts that gave a stored value, then along tight old edges
        osi, odi = at(g.src), at(g.dst)
        tight = (T[osi] < INF) & (T[osi] + torch.where(T[osi] < INF, g.w, 0) == T[odi])
        lost_e = torch.isin(g.src, S)   # (of those: the ones not among the new edges)
        ix = torch.nonzero(lost_e).squeeze(1)
        lost_e[ix[_isin_triples(g.src[ix], g.dst[ix], g.w[ix], s2, d2, w2)]] = False
        gsi = at(g.start_k)
        lost_s = ~_isin_pairs(g.start_k, g.start_v, bk, bv) & (T[gsi] == g.start_v)
        suspect = _reach(torch.cat([odi[tight & lost_e], gsi[lost_s]]), osi[tight], odi[tight], n)
        # relax: from the starts, the changed sources, the suspects' in-neighbours
        D = torch.where(suspect, INF, T)
        si, di, bi = at(src), at(dst), at(bk)
        D = D.scatter_reduce(0, bi, bv, "amin")
        front = torch.zeros(n, dtype=torch.bool, device=self.dev)
        front[bi] = True
        front[at(S)] = True
        front[si[suspect[di]]] = True
        front &= D < INF
        D = _relax(D, si, di, w, front, e.max_iterations)
        live = D < INF
        rows = self.with_value(self.unpack(nk[live]), 0)
        rows[:, self.pos] = self.ids(D[live])
        self.new_graph = Graph(src, dst, w, bk, bv, gen)
        self.suspects = int(suspect.sum())
        return rows

    def unpack(self, keys):
        """The group columns of packed group keys."""
        if len(keys) == 0:
            return torch.empty((0, self.ar - 1), dtype=I64, device=self.dev)
        return self.e._unpack(keys, self.ar - 1)


def _unique_first(k):
    """Sorted unique keys, and for each the position of its first occurrence in k."""
    u, inv = torch.unique(k, return_inverse=True)
    first = torch.full((len(u),), len(k), dtype=I64, device=k.device)
    first.scatter_reduce_(0, inv, torch.arange(len(k), device=k.device), "amin")
    return u, first


def _pack3(a, b, c):
    return torch.stack([a, b, c], 1)


def _isin_triples(a1, b1, c1, a2, b2, c2):
    """Which (a1, b1, c1) rows are among the (a2, b2, c2) rows."""
    if len(a1) == 0 or len(a2) == 0:
        return torch.zeros(len(a1), dtype=torch.bool, device=a1.device)
    x, y = _pack3(a1, b1, c1), _pack3(a2, b2, c2)
    u, inv = torch.unique(torch.cat([x, y]), dim=0, return_inverse=True)
    return torch.isin(inv[:len(x)], inv[len(x):])


def _isin_pairs(a1, b1, a2, b2):
    z1, z2 = torch.zeros_like(a1), torch.zeros_like(a2)
    return _isin_triples(a1, b1, z1, a2, b2, z2)


def _csr(src, dst, n):
    o = torch.argsort(src, stable=True)
    s, d = src[o], dst[o]
    ptr = torch.zeros(n + 1, dtype=I64, device=src.device)
    ptr[1:] = torch.cumsum(torch.bincount(s, minlength=n), 0)
    return o, d, ptr


def _out_edges(ptr, nodes):
    """Positions (in CSR order) of the out-edges of these nodes."""
    start, deg = ptr[nodes], ptr[nodes + 1] - ptr[nodes]
    total = int(deg.sum())
    if total == 0:
        return torch.empty(0, dtype=I64, device=nodes.device)
    base = torch.repeat_interleave(start - (torch.cumsum(deg, 0) - deg), deg)
    return base + torch.arange(total, device=nodes.device)


def _reach(seeds, src, dst, n):
    """The nodes reachable from seeds along the edges (a breadth-first search)."""
    seen = torch.zeros(n, dtype=torch.bool, device=seeds.device)
    if len(seeds) == 0:
        return seen
    _, d, ptr = _csr(src, dst, n)
    front = torch.unique(seeds)
    seen[front] = True
    while len(front):
        nxt = d[_out_edges(ptr, front)]
        nxt = torch.unique(nxt[~seen[nxt]])
        seen[nxt] = True
        front = nxt
    return seen


def _relax(D, src, dst, w, front, limit):
    """Label-correcting: from the marked nodes, values pushed along the edges until none
    improves (each round touches only the edges out of the nodes that improved)."""
    n = len(D)
    o, d, ptr = _csr(src, dst, n)
    ws = w[o]
    D = D.clone()
    buf = torch.full((n,), INF, dtype=I64, device=D.device)
    nodes = torch.nonzero(front).squeeze(1)
    rounds = 0
    while len(nodes):
        deg = ptr[nodes + 1] - ptr[nodes]
        ix = _out_edges(ptr, nodes)
        if len(ix) == 0:
            break
        cand = torch.repeat_interleave(D[nodes], deg) + ws[ix]
        t = d[ix]
        buf.scatter_reduce_(0, t, cand, "amin")
        t = torch.unique(t)
        bt = buf[t]
        better = bt < D[t]
        nodes = t[better]
        D[nodes] = bt[better]
        buf[t] = INF
        rounds += 1
        if limit is not None and rounds > 100 * max(limit, 1):
            raise RuntimeError("no fixpoint for a min / max recursion (a cycle that keeps improving)")
    return D
