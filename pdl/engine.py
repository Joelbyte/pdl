"""Set-at-a-time semi-naive Datalog evaluation on PyTorch tensors (CPU, Apple MPS or CUDA).

This module is the core of pdl: the Engine, its relations and keys, and the tensor path that
evaluates a stratum with ordinary tensor operations. The GPU-resident fixpoint loop
(resident.py), whole-rule Metal kernels (fused.py), weighted strata on GPU tables (wgpu.py),
semiring tables with constraints (weighted.py) and constraint domains (clp.py) plug into it.

VALUES. Every constant is an int64 id >= 0 (-1 marks a failed value: a row that is no
answer). The low bits are a tag, so ids of one type compare as their values do:
    integer v >= 0         2v                  (raw integer data loads without a symbol table)
    string / compound term 4j + 1              (j: the entry in Symbols; terms nest by id)
    float f (float32)      4·f32_key(f) + 3    (f32_key: order-preserving 32 bits)
Comparisons and arithmetic that mix integers and floats decode both (float_of_ids); float ids
are wide (2^33..2^34), so columns that may hold floats are kept out of packed keys.

KEYS. Columns are bit-packed into one int64 key: k columns of B bits each (Codec), with B
chosen at the start of a run from the largest id that can occur (fact statistics taken on the
host by _note_base, rule constants, a bit of headroom). WIDE columns - floats, sum(...)
counts, and every column they flow into (_infer_float_cols) - are never packed; where they
must be compared as keys, they are ranked (torch.unique) or packed with widths read from the
data. Relations wider than k·B <= 63 get widths of their own (Relation.wbits, dictionary-
coded columns if needed). When arithmetic or new term ids outgrow B, _Widen is raised before
anything is inserted: the stratum widens its keys in place (_rekey) and redoes the iteration,
or the whole run starts over with wider keys (run()).

RELATIONS. A Relation is a set of unique rows kept as a few sorted runs of geometrically
decreasing size (LSM-style; a delta is a new small run, merged into older ones only when
they are of similar size), each with its sorted full-row keys and per-column-set join
indexes (sorted keys + rows in that order), built when first used and merged, not re-sorted.
A join probes an index with two searchsorted calls and expands the matches with a cumsum and
repeat_interleave; dedup is sort + adjacent compare; set difference is a searchsorted lookup.

DATA FLOW.
  load()    parses the program; facts are interned into base tensors (add_facts, add_ints,
            add_columns, ...); aggregated heads are recorded (agg: min / max, sums: sum);
            rules over constrained predicates become join rules plus a constraint plan
            (_clp_translate, weighted.translate).
  run()     _run: stage-indexed components get per-stage rules (_plan_stages); float and
            wide columns are inferred; the key width is chosen; base relations are built
            (or reused from the run cache: unchanged facts and strata are not recomputed);
            then the strata (stratify: SCCs of the predicate graph, in order) are evaluated
            one at a time by _eval_stratum, which picks one of:
              * stage-indexed recursion: _eval_staged, stage after stage, each stage an
                ordinary stratified program over the finished previous one;
              * counting (sum heads): _eval_sum_stratum, Kleene iteration over the counting
                semiring with semi-naive increments (the product rule), GPU-resident when
                resident.py can run it;
              * weighted strata on GPU tables: wgpu.run_stratum;
              * the GPU-resident loop (resident.Resident.run_stratum: hash tables and kernels
                on the GPU, the host reads state once per batch of iterations). It declines
                what it cannot run, leaving no trace, and the stratum falls through to
              * the tensor path: iteration 0 reads the full relations, then _semi_naive
                iterates the rule variants (one per recursive body atom, that atom reading
                the delta) until no delta is left. Each iteration is one _collect - or, while
                the deltas stay tiny, the small path (pdl/small.py) takes over: the rules
                compiled to Python, a tuple at a time, from a worklist, until the work grows
                (list programs, interpreters, demand-driven calls: long chains of one-row
                iterations).
  update()  insert-only incremental re-evaluation after new facts: per stratum, continue
            semi-naive from the new tuples, or recompute it if a negated or aggregated
            input changed.

ONE ITERATION ON THE TENSOR PATH (_collect). Each rule variant runs as a whole-rule Metal
kernel when it can (_eval_compiled, fused.py: MPS only, packable plain rules), or else as
_eval_rule_g: joins chosen adaptively by exact output size, filters / negation / arithmetic /
term construction applied as soon as their variables are bound. On a GPU every read of a
device value waits for the queue, so rule evaluation is a generator that yields the device
values it needs and the variants of an iteration run in lockstep, one batched read per round
(hostio.drive); rows that fail a filter are only masked (live) until a read compacts them.
The candidate head rows are then inserted per predicate: plain ones by packed key minus the
relation (_add_keys_g, or _add_rows_g for wide rows), min / max heads as strict improvements
of the best row per group (_improve: sorted runs of best rows, or a dense table by group id),
constrained heads as constraints not entailed by stored ones (_clp_insert), weighted heads
as tables merged by their semiring (_w_insert).

HYBRID PLACEMENT. On a GPU, a tensor-path stratum (plain or min / max) starts on the CPU when
its inputs are small and moves between CPU and GPU by the size of its deltas (_placeable,
_move, _replace; hybrid_rows): a GPU iteration has a fixed cost of a few ms that small
iterations never earn back. Counting strata and stage-indexed components are placed the same
way, per stratum or per stage.
"""
from __future__ import annotations

import heapq
import itertools
import operator
import os
import sys
import time
import dataclasses
from dataclasses import dataclass, field

import numpy as np
import torch

from . import arith, clp, dense, dense_kernel, fused, minpath, paths, resident, weighted, wgpu
from .hostio import compact, drive, fetch, gather, run1, upload
from .parser import (SET_MAX, SET_OPS, Agg, Atom, Call, Cmp, Collect, String, Compound, Const, Expr, Neg, Program, Rule, Struct, Var,
                     binds, by_arity, constrained_vars, disjoint_unions, parse, relational, resolve_builtins, solve_eq, term_consts, term_vars)

I64 = torch.int64


_Widen = fused.Widen  # arithmetic produced an id wider than the key encoding


# --------------------------------------------------------------------------- symbols
def f32_key(x: float) -> int:
    """An order-preserving 32-bit key of a float32: the bit pattern with its sign bit flipped
    (non-negative) or all bits flipped (negative), so keys compare as the values do."""
    b = int(np.float32(x + 0.0).view(np.uint32))   # (-0.0 as 0.0)
    return b ^ 0xFFFFFFFF if b >> 31 else b | 0x80000000


def f32_of_key(k: int) -> float:
    """The float32 value of an f32_key."""
    b = k & 0x7FFFFFFF if k >> 31 else k ^ 0xFFFFFFFF
    return float(np.uint32(b).view(np.float32))


def f32_keys(f: np.ndarray) -> np.ndarray:
    """f32_key of a float32 array (int64 keys)."""
    b = (f + np.float32(0.0)).view(np.uint32).astype(np.int64)
    return np.where(b >> 31 == 1, b ^ 0xFFFFFFFF, b | 0x80000000)


def f32_of_keys(k: np.ndarray) -> np.ndarray:
    """f32_of_key of an int64 key array (float32 values)."""
    b = np.where(k >> 31 == 1, k & 0x7FFFFFFF, k ^ 0xFFFFFFFF)
    return b.astype(np.uint32).view(np.float32)


STRING_CODE = -2   # (Symbols: the functor code of a string's entry; an atom's is -1)


class Symbols:
    """Constant ids: integer v -> 2(v + off) (even; off = 0 until a negative integer appears, see
    Engine._rebias), string j -> 4j+1, float f (float32, signed) -> 4·key(f)+3 with key the
    order-preserving 32 bits of f32_key. Integers and floats each compare numerically by id;
    float ids are wide (2^33..2^34), so columns holding floats are kept out of packed keys.

    Compound terms (parser.Compound) are interned in the same table as strings: entry j is
    (functor, argument ids), so a term's id is 4j+1 too and terms nest. compound_ids and
    compound_args build and take apart terms a column at a time (on the CPU: terms are a
    convenience, the joins over their ids run where the rest of the program runs).

    Per entry, arrays hold a compound's functor code (-1: a string) and argument ids: the
    store compound_args reads (and copies to a device). Terms of arity 1-3 whose arguments
    fit 63 // arity bits each are found by their packed arguments in a sorted table per
    functor (interning a column is a unique and a binary search, new terms added in bulk);
    other terms and strings by a dict."""

    def __init__(self):
        self.strings: list = []            # str, (functor, argument ids), or None: a term in _ctab
        self.index: dict = {}              # str or (functor, argument ids) -> entry
        self._fcode: dict = {}             # (functor, arity) -> small code
        self._fname: list = []             # code -> (functor, arity)
        self._funb = np.empty(0, np.int64)  # per entry: the code of a compound term, -1 a string
        self._argb: list = []              # per argument position: that argument's id, -1 none
        self._ctab: dict = {}              # (functor, arity) -> [sorted packed arguments, entries]
        self._mirror: dict = {}            # device -> (entries copied, functor codes, [argument ids])
        self._max_arg = 0                  # the largest argument id of a term (not a float): a key width bound
        self._ctab_version = 0             # (bumped when a sorted table gains terms: pdl/small.py's copies)
        # integer n has id 2(n + off): off is 0 until a negative integer appears (then the run
        # starts over with a larger one, Engine._rebias), so programs without negative numbers
        # keep the narrowest ids
        self.off = 0

    @property
    def _fun(self) -> np.ndarray:
        return self._funb[:len(self.strings)]

    @property
    def _args(self) -> list:
        return [a[:len(self.strings)] for a in self._argb]

    def _add(self, entries: list, code: int = -1, args=()):
        """Append entries (to strings) with their functor code and argument id columns."""
        n, m = len(self.strings), len(entries)
        if n + m > len(self._funb):   # (capacity doubles; written entries never change)
            cap = max(2 * len(self._funb), n + m, 1024)
            self._funb = np.concatenate([self._funb[:n], np.full(cap - n, -1, np.int64)])
            self._argb = [np.concatenate([a[:n], np.full(cap - n, -1, np.int64)]) for a in self._argb]
        while len(self._argb) < len(args):
            self._argb.append(np.full(len(self._funb), -1, np.int64))
        self._funb[n:n + m] = code
        for p, col in enumerate(args):
            self._argb[p][n:n + m] = col
            col = np.asarray(col)
            col = col[(col & 3) != 3]   # (float ids are wide: kept out of packed keys anyway)
            if col.size:
                self._max_arg = max(self._max_arg, int(col.max()))
        self.strings.extend(entries)

    def _add_terms(self, codes: list, args: list):
        """Append term entries in a batch: their functor codes and argument ids (a tuple per
        term) - the small path's new terms (pdl/small.py), numbered by it in advance."""
        n, m = len(self.strings), len(codes)
        if not m:
            return
        k = max(len(a) for a in args)
        cols = [np.array([a[p] if p < len(a) else -1 for a in args], np.int64) for p in range(k)]
        self._add([None] * m, np.array(codes, np.int64), cols)

    def _register_packed(self, functor: str, k: int, keys, ents):
        """Make terms functor/k already added (_add_terms) findable in the sorted table: their
        packed arguments (keys) and entries, as _packed inserts new terms."""
        tab = self._ctab.get((functor, k))
        if tab is None:
            e0 = np.empty(0, np.int64)
            tab = self._ctab[(functor, k)] = [e0, e0, e0, e0]
        keys, ents = np.asarray(keys, np.int64), np.asarray(ents, np.int64)
        o = np.argsort(keys, kind="stable")
        keys, ents = keys[o], ents[o]
        at = np.searchsorted(tab[2], keys)
        tab[2], tab[3] = np.insert(tab[2], at, keys), np.insert(tab[3], at, ents)
        self._ctab_version += 1
        if len(tab[2]) > max(256, len(tab[0]) >> 3):
            keys, ents = np.concatenate([tab[0], tab[2]]), np.concatenate([tab[1], tab[3]])
            o = np.argsort(keys, kind="stable")
            e0 = np.empty(0, np.int64)
            tab[:] = [keys[o], ents[o], e0, e0]

    def _code(self, functor, arity) -> int:
        """The small code of functor/arity (made on first use)."""
        c = self._fcode.get((functor, arity))
        if c is None:
            c = self._fcode[(functor, arity)] = len(self._fname)
            self._fname.append((functor, arity))
        return c

    def _entry(self, key) -> int:
        """The entry of a string, or of a term (functor, argument ids) kept in the dict."""
        j = self.index.get(key)
        if j is None:
            j = self.index[key] = len(self.strings)
            if isinstance(key, tuple):
                self._add([key], self._code(key[0], len(key[1])), [np.array([a], np.int64) for a in key[1]])
            else:
                self._add([key], STRING_CODE if isinstance(key, String) else -1)
        return j

    def intern(self, v) -> int:
        """The id of a constant: an int (-2^61 <= n < 2^61), a finite float, a string or a
        parser.Compound (strings and terms get an entry if they have none)."""
        if isinstance(v, Compound):   # (along the last argument - a list's spine - in a loop)
            spine = []
            while isinstance(v, Compound) and v.args:
                spine.append(v)
                v = v.args[-1]
            i = self.intern(v) if not isinstance(v, Compound) else 4 * self._entry((v.functor, ())) + 1
            for c in reversed(spine):
                args = [self.intern(a) for a in c.args[:-1]] + [i]
                i = int(self.compound_ids(c.functor, [np.array([a], np.int64) for a in args])[0])
            return i
        if isinstance(v, String):
            return 4 * self._entry(v) + 1
        if isinstance(v, bool) or not isinstance(v, (int, str, float)):
            raise TypeError(f"unsupported constant {v!r}")
        if isinstance(v, int):
            if not INT_MIN <= v < INT_LIMIT:
                raise ValueError(f"integers must be -2^61 <= n < 2^61: {v}")
            if v < -self.off:
                raise _Rebias(v)
            return 2 * (v + self.off)
        if isinstance(v, float):
            if not np.isfinite(np.float32(v)):
                raise ValueError(f"only finite floats are supported: {v}")
            return 4 * f32_key(v) + 3
        return 4 * self._entry(v) + 1

    def shift_ints(self, d: int):
        """Add d to every integer id inside a term (the offset grew by d / 2: Engine._rebias),
        and rebuild what is keyed by argument ids: the sorted tables and the dict entries of
        terms, and the device copies."""
        n = len(self.strings)
        for a in self._argb:
            v = a[:n]
            ints = (v >= 0) & ((v & 1) == 0)
            v[ints] += d
        self.index = {k: j for k, j in self.index.items() if not (isinstance(k, tuple) and k[1])}
        self._ctab = {}
        packed: dict = {}
        top = 0
        for j in np.nonzero(self._funb[:n] >= 0)[0].tolist():
            functor, k = self._fname[self._funb[j]]
            if not k:
                continue
            args = [int(self._argb[p][j]) for p in range(k)]
            top = max([top] + [x for x in args if x & 3 != 3])
            w = 63 // k
            if k <= 3 and max(args) < 1 << w:
                key = args[0]
                for x in args[1:]:
                    key = (key << w) | x
                ks, es = packed.setdefault((functor, k), ([], []))
                ks.append(key)
                es.append(j)
                self.strings[j] = None
            else:
                self.index[(functor, tuple(args))] = j
                self.strings[j] = (functor, tuple(args))
        for (functor, k), (ks, es) in packed.items():
            keys, ents = np.array(ks, np.int64), np.array(es, np.int64)
            o = np.argsort(keys, kind="stable")
            e0 = np.empty(0, np.int64)
            self._ctab[(functor, k)] = [keys[o], ents[o], e0, e0]
        self._max_arg = top
        self._mirror = {}
        self._ctab_version += 1
        if hasattr(self, "_small_terms"):
            del self._small_terms

    def lookup(self, v):
        """Id of a constant if it can occur (strings and terms must have been interned), else
        None."""
        if isinstance(v, (str, String)):
            j = self.index.get(v)
            return None if j is None else 4 * j + 1
        if isinstance(v, Compound):
            ids = [self.lookup(a) for a in v.args]
            if any(i is None for i in ids):
                return None
            if not ids:
                j = self.index.get((v.functor, ()))
                return None if j is None else 4 * j + 1
            i = int(self.compound_ids(v.functor, [np.array([a], np.int64) for a in ids], insert=False)[0])
            return None if i < 0 else i
        try:
            return self.intern(v)
        except (TypeError, ValueError, _Rebias):
            return None

    def decode(self, i: int):
        """The constant of an id (int, float, str or parser.Compound)."""
        if i % 2 == 0:
            return (i >> 1) - self.off
        if i % 4 == 1:
            j = i >> 2
            e = self.strings[j]
            if isinstance(e, (str, String)):
                return e
            spine = []   # (along the last argument - a list's spine - in a loop)
            while True:
                functor, arity = self._fname[self._funb[j]]
                if not arity:
                    v = Compound(functor, ())
                    break
                spine.append((functor, [self.decode(int(self._argb[p][j])) for p in range(arity - 1)]))
                i = int(self._argb[arity - 1][j])
                if i % 4 != 1 or isinstance(self.strings[i >> 2], (str, String)):
                    v = self.decode(i)
                    break
                j = i >> 2
            for functor, args in reversed(spine):
                v = Compound(functor, tuple(args) + (v,))
            return v
        return f32_of_key(i >> 2)

    @property
    def max_string_id(self) -> int:
        """A bound on the ids made so far - strings, terms and the values inside terms, which a
        rule may take apart into a packed column - for the key width."""
        return max(4 * len(self.strings), self._max_arg)

    def compound_ids(self, functor: str, cols: list, insert: bool = True) -> np.ndarray:
        """Ids of the terms functor(cols[0][r], ...), per row r: interned if insert, else -1
        for a term that does not exist (nor do rows with a failed argument, id -1)."""
        n = len(cols[0]) if cols else 1
        if not cols:
            return np.full(n, 4 * self._entry((functor, ())) + 1 if insert else
                           (lambda j: -1 if j is None else 4 * j + 1)(self.index.get((functor, ()))), np.int64)
        k = len(cols)
        w = 63 // k
        if n <= 8 and k <= 3:
            return self._few_ids(functor, [np.asarray(c, np.int64).tolist() for c in cols], n, k, w, insert)
        stack = np.stack([np.asarray(c, np.int64) for c in cols], 1)
        if not len(stack):
            return np.empty(0, np.int64)
        bad = (stack < 0).any(1)
        if bad.any():   # (rows with a failed / masked-out argument: -1)
            out = np.full(n, -1, np.int64)
            good = ~bad
            if good.any():
                out[good] = self.compound_ids(functor, [c[good] for c in stack.T], insert)
            return out
        small = (stack < 1 << w).all(1) if k <= 3 else np.zeros(n, bool)   # (per row: one place per term)
        if small.any() and not small.all():
            out = np.empty(n, np.int64)
            out[small] = self.compound_ids(functor, list(stack[small].T), insert)
            out[~small] = self.compound_ids(functor, list(stack[~small].T), insert)
            return out
        if small.all():   # (packed arguments: the sorted tables)
            key = stack[:, 0].copy()
            for p in range(1, k):
                key = (key << w) | stack[:, p]
            uk, inv = np.unique(key, return_inverse=True)
            ent = self._packed(functor, k, w, uk, insert)
            return np.where(ent >= 0, 4 * ent + 1, -1)[inv.reshape(-1)]
        uniq, inv = np.unique(stack, axis=0, return_inverse=True)
        ids = np.empty(len(uniq), np.int64)
        for r, row in enumerate(uniq.tolist()):
            key = (functor, tuple(row))
            j = self._entry(key) if insert else self.index.get(key)
            ids[r] = -1 if j is None else 4 * j + 1
        return ids[inv.reshape(-1)]

    def _few_ids(self, functor, cols, n, k, w, insert) -> np.ndarray:
        """compound_ids of a few rows (lists of ids), a row at a time: no per-call array work
        beyond one lookup in the sorted tables."""
        out, rows, lim = [-1] * n, {}, 1 << w
        for r in range(n):
            row = [c[r] for c in cols]
            if min(row) < 0:
                continue
            if max(row) >= lim:   # (too wide to pack: the dict, as compound_ids does)
                key = (functor, tuple(row))
                j = self._entry(key) if insert else self.index.get(key)
                out[r] = -1 if j is None else 4 * j + 1
                continue
            key = row[0]
            for x in row[1:]:
                key = (key << w) | x
            rows.setdefault(key, []).append(r)
        if rows:
            uk = sorted(rows)
            for key, e in zip(uk, self._packed(functor, k, w, np.array(uk, np.int64), insert).tolist()):
                for r in rows[key]:
                    out[r] = 4 * e + 1 if e >= 0 else -1
        return np.array(out, np.int64)

    def _packed(self, functor, k, w, uk, insert) -> np.ndarray:
        """Entries of the terms functor/k with these packed arguments (sorted, unique): -1 for
        those not there (made, if insert). The table per functor is [main keys, entries,
        recent keys, entries], both parts sorted: new terms go to the small recent part,
        merged into the main one when it outgrows an eighth of it."""
        tab = self._ctab.get((functor, k))
        if tab is None:
            e0 = np.empty(0, np.int64)
            tab = self._ctab[(functor, k)] = [e0, e0, e0, e0]
        ent = np.full(len(uk), -1, np.int64)
        for keys, ents in ((tab[0], tab[1]), (tab[2], tab[3])):
            if len(keys):
                pos = np.searchsorted(keys, uk).clip(max=len(keys) - 1)
                hit = keys[pos] == uk
                ent[hit] = ents[pos[hit]]
        new = ent < 0
        if insert and new.any():
            nk = uk[new]
            js = np.arange(len(self.strings), len(self.strings) + len(nk), dtype=np.int64)
            mask = (1 << w) - 1
            self._add([None] * len(nk), self._code(functor, k), [(nk >> (w * (k - 1 - p))) & mask for p in range(k)])
            at = np.searchsorted(tab[2], nk)
            tab[2], tab[3] = np.insert(tab[2], at, nk), np.insert(tab[3], at, js)
            self._ctab_version += 1
            if len(tab[2]) > max(256, len(tab[0]) >> 3):
                keys, ents = np.concatenate([tab[0], tab[2]]), np.concatenate([tab[1], tab[3]])
                o = np.argsort(keys, kind="stable")
                e0 = np.empty(0, np.int64)
                tab[:] = [keys[o], ents[o], e0, e0]
            ent[new] = js
        return ent

    def _device_tables(self, device):
        """compound_args' per-entry tables on `device`, extended by the entries interned since
        the last call (a host-to-device copy of the new part only)."""
        n, fun, args = self._mirror.get(device, (0, None, []))
        m = len(self.strings)
        if n < m or len(args) < len(self._argb):
            mine = [self._fun] + self._args
            new = [upload(torch.from_numpy(a[n:].copy()), device) for a in mine]
            if fun is None:
                fun, args = new[0], new[1:]
            else:
                fun = torch.cat([fun, new[0]])
                args = [torch.cat([old, add]) for old, add in zip(args, new[1:])] + \
                       [upload(torch.from_numpy(a.copy()), device) for a in mine[1 + len(args):]]
            self._mirror[device] = (m, fun, args)
        return fun, args

    def compound_args_t(self, ids: torch.Tensor, functor: str, arity: int):
        """compound_args for an id tensor, on its device (no transfer to the host)."""
        code = self._fcode.get((functor, arity))
        if code is None or not len(self._fun) or len(self._argb) < arity:   # (no such terms)
            return torch.zeros(len(ids), dtype=torch.bool, device=ids.device), \
                   [torch.full((len(ids),), -1, dtype=I64, device=ids.device) for _ in range(arity)]
        fun, args = self._device_tables(ids.device)
        ok = (ids >= 0) & ((ids & 3) == 1)
        j = torch.where(ok, ids >> 2, 0).clamp_(max=len(fun) - 1)
        ok &= fun[j] == code
        return ok, [torch.where(ok, args[p][j], -1) for p in range(arity)]

    def typeof_t(self, ids: torch.Tensor) -> torch.Tensor:
        """Per id: 0 integer, 1 atom, 2 compound term, 3 float, 4 string; -1 for a failed id."""
        code = torch.where((ids & 1) == 0, 0, torch.where((ids & 3) == 3, 3, 1))
        if len(self._fun):
            fun, _ = self._device_tables(ids.device)
            j = torch.where(ids >= 0, ids >> 2, 0).clamp_(max=len(fun) - 1)
            code = torch.where((code == 1) & (fun[j] >= 0), 2, code)
            code = torch.where((code == 1) & (fun[j] == STRING_CODE), 4, code)
        return torch.where(ids < 0, -1, code)

    def compound_args(self, ids, functor: str, arity: int):
        """Take apart: (mask of the rows whose id is a functor/arity term, its argument ids)."""
        ids = np.asarray(ids, np.int64)
        code = self._fcode.get((functor, arity))
        if code is None or len(self._argb) < arity:   # (no such term interned: nothing matches)
            return np.zeros(len(ids), bool), [np.full(len(ids), -1, np.int64) for _ in range(arity)]
        ok = (ids >= 0) & ((ids & 3) == 1)
        j = np.where(ok, ids >> 2, 0)
        if len(self._fun):
            ok &= self._fun[np.minimum(j, len(self._fun) - 1)] == code
        else:
            ok &= False
        return ok, [np.where(ok, self._args[p][j], -1) for p in range(arity)]


TREE_OPS = frozenset({"+", "-", "*", "/", "min", "max"})   # (arithmetic evaluated as a whole: _arith_tree)
class UnknownPredicate(ValueError):
    """A rule calls a predicate that has no rules, no facts and no dynamic declaration."""


class Timeout(Exception):
    """A run went on past the engine's deadline (Engine.deadline, a time.perf_counter() value,
    or run(timeout=seconds)). It stops between iterations, stages and strata: the relations are
    then partly evaluated, and the engine marks itself so that its next run starts afresh."""


INT_LIMIT = 1 << 61    # integers are -2^61 <= n < 2^61: arithmetic that leaves the range fails
INT_MIN = -(1 << 61)


_NEG_TAG = 1 << 62   # (a negative integer n read along with key-width checks: n - 2^62)


class _Rebias(Exception):
    """A negative integer below what the run's integer ids can hold (n >= -off): start over
    with a larger offset (Engine._rebias). value: the integer (None: unknown, from a kernel)."""
    def __init__(self, value=None):
        super().__init__(value)
        self.value = value


def _int_op(op, x, y):
    """Integer op on values (tensors, or a tensor and an int): the result, and where it can be
    computed without overflowing 64 bits (a product checked first; the range is checked by
    _int_ids)."""
    if op == "*":
        ax, ay = torch.abs(torch.as_tensor(x)), torch.abs(torch.as_tensor(y))
        xs = torch.clamp(ax, min=1)
        fits = (ax == 0) | (ay <= torch.div(torch.full_like(xs, INT_LIMIT - 1), xs, rounding_mode="floor"))
        r = torch.where(fits, torch.as_tensor(x) * torch.as_tensor(y), 0)
        return r, fits
    r = {"+": lambda: x + y, "-": lambda: x - y, "min": lambda: torch.minimum(torch.as_tensor(x), torch.as_tensor(y)),
         "max": lambda: torch.maximum(torch.as_tensor(x), torch.as_tensor(y))}[op]()
    return r, torch.ones_like(torch.as_tensor(r), dtype=torch.bool)


def _int_ids(r: torch.Tensor, ok, off: int, need: list | None) -> torch.Tensor:
    """Ids 2(r + off) of integer results r where ok and in range (else -1). A result below -off
    but in range cannot be an id of this run: it is recorded in need (its minimum, as a
    tensor: Engine._flush_negatives raises _Rebias for it) and fails meanwhile."""
    r = torch.as_tensor(r)
    inr = ok & (r >= INT_MIN) & (r < INT_LIMIT)
    good = inr & (r >= -off)
    if need is not None:
        low = inr & (r < -off)
        need.append(torch.where(low, r, 0).min() if r.numel() else torch.zeros((), dtype=I64, device=r.device))
    return torch.where(good, (torch.where(good, r, 0) + off) * 2, -1)


def _has_minus(t) -> bool:
    """Does an arithmetic term subtract (so that non-negative operands can give a negative)?"""
    return isinstance(t, Expr) and (t.op == "-" or any(_has_minus(a) for a in t.args))


def int_values(ids: torch.Tensor, off: int) -> torch.Tensor:
    """The integer values of integer ids (2(v + off))."""
    return (ids >> 1) - off


_CMP = {"=": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le, ">": operator.gt,
        ">=": operator.ge}   # comparison operators of rule bodies


class _NotNumeric(Exception):
    """(_arith_tree) a term that is not numeric throughout: evaluate it one operation at a time."""


def _strictly_sorted(rows: torch.Tensor) -> bool:
    """Are the rows strictly increasing, lexicographically by their ids (column 0 first)? The
    order every key of Codec.encode sorts by (packed, packed with the data's widths, ranked):
    such rows are their own _dedup. One host read."""
    if len(rows) < 2:
        return True
    a, b = rows[:-1], rows[1:]
    gt = torch.zeros(len(a), dtype=torch.bool, device=rows.device)
    eq = torch.ones(len(a), dtype=torch.bool, device=rows.device)
    for c in range(rows.shape[1]):
        gt |= eq & (b[:, c] > a[:, c])
        eq &= b[:, c] == a[:, c]
    return bool(gt.all())


def _first_of_runs(key: torch.Tensor) -> torch.Tensor:
    """For sorted keys: True at the first of each run of equal keys. (Not first[1:] = ...:
    MPS cannot blit into a bool tensor at an odd byte offset.)"""
    if len(key) == 0:
        return torch.ones(0, dtype=torch.bool, device=key.device)
    return torch.cat([torch.ones(1, dtype=torch.bool, device=key.device), key[1:] != key[:-1]])


def is_float_id(t: torch.Tensor) -> torch.Tensor:
    """Per id: is it a float (tag 3)? (Failed ids, -1, are too: callers check >= 0.)"""
    return (t & 3) == 3


def floats_of_float_ids(t: torch.Tensor) -> torch.Tensor:
    """float32 values of float ids 4·key+3 (non-negative floats: key = bits + 2^31; negative:
    key = 2^32 - 1 - bits, i.e. bits as int32 = -1 - key)."""
    k = t >> 2
    return torch.where(k >= 1 << 31, k - (1 << 31), -1 - k).to(torch.int32).view(torch.float32)


def float_of_ids(t: torch.Tensor, off: int = 0) -> torch.Tensor:
    """float32 values of numeric ids (ints 2(v + off), floats 4·key+3); other ids give garbage."""
    return torch.where(is_float_id(t), floats_of_float_ids(t & ((1 << 34) - 1)), ((t >> 1) - off).to(torch.float32))


def ids_of_float(x: torch.Tensor) -> torch.Tensor:
    """Float ids of float32 values (-0.0 as 0.0): 4·key+3, key order-preserving (f32_key)."""
    b = (x.to(torch.float32) + 0.0).view(torch.int32).to(I64)   # (signed bits)
    return (torch.where(b >= 0, b + (1 << 31), -1 - b) << 2) | 3


BASE_HOST_ROWS = 1 << 16   # facts per chunk kept on the host too (deduplicated there)
DOWN_AFTER = 8             # small iterations in a row before a stratum moves back to the CPU
DOWN_ROWS = 1 << 18        # ... and only while its relations hold at most this many rows
_LAZY = object()           # (Engine._res: the GPU-resident loop, not built yet)
DENSE_IDS = 1 << 22        # min / max group ids below this: a dense table of bests (_improve_dense)
DENSE_MIN = (1 << 63) - 1  # (an empty slot of a min table)


_READS_NUMBERS = {"atom_number", "number_codes", "number_chars", "term_to_atom"}


def _same_value(a, b) -> bool:
    """Are two values the same term (1 and 1.0 are not)?"""
    from .order import compare
    return type(a) is type(b) and compare(a, b) == 0


def _pick(binding: dict, idx: torch.Tensor) -> dict:
    """The rows idx of every column of a binding (variable -> id column)."""
    return {v: c[idx] for v, c in binding.items()}


def _lit_terms(lit) -> tuple:
    """The terms of a head or body literal: an atom's arguments, a negated atom's, or the two
    sides of a comparison."""
    return lit.args if isinstance(lit, (Atom, Call, Collect)) else lit.atom.args if isinstance(lit, Neg) else (lit.left, lit.right)


def _float_consts(rules) -> bool:
    """Does any of these rules hold a float constant?"""
    return any(isinstance(c.value, float) for r in rules for lit in [r.head, *r.body]
               for t in _lit_terms(lit) for c in term_consts(t))


# --------------------------------------------------------------------------- key codec
def _popcount(x: torch.Tensor) -> torch.Tensor:
    """Bits set per non-negative int64 (SWAR)."""
    x = x - ((x >> 1) & 0x5555555555555555)
    x = (x & 0x3333333333333333) + ((x >> 2) & 0x3333333333333333)
    x = (x + (x >> 4)) & 0x0F0F0F0F0F0F0F0F
    return (x * 0x0101010101010101) >> 56 & 0xFF


def _set_ids(op: str, a: torch.Tensor, b: torch.Tensor, off: int = 0) -> torch.Tensor:
    """Set operators on ids of bitmask integers (ints v are 2(v + off)); -1 where undefined."""
    x, y = (a >> 1) - off, (b >> 1) - off
    ok = (a >= 0) & (b >= 0) & (((a | b) & 1) == 0) & (x >= 0) & (y >= 0)
    if op == "bit":
        ok &= x <= SET_MAX
        r = torch.ones_like(x) << x.clamp(0, SET_MAX)
    elif op == "range":
        ok &= (x > y) | (y <= SET_MAX)
        hi = (torch.ones_like(y) << (y.clamp(0, SET_MAX) + 1)) - 1
        r = torch.where(x > y, 0, hi & ~((torch.ones_like(x) << x.clamp(0, SET_MAX)) - 1))
    elif op == "or":
        r = x | y
    elif op == "and":
        r = x & y
    elif op == "andn":
        r = x & ~y
    elif op == "smin":  # the lowest set bit (the bits below it, counted); {} has none
        ok &= x != 0
        r = _popcount((x & -x) - 1)
    elif op == "smax":  # the highest set bit: smear it right, then count; {} has none
        ok &= x != 0
        m = x
        for sh in (1, 2, 4, 8, 16, 32):
            m = m | (m >> sh)
        r = _popcount(m) - 1
    else:  # card
        r = _popcount(x)
    return torch.where(ok, (r + off) * 2, -1)


class Codec:
    """The uniform key layout of a run: B bits per column, so k columns pack into one int64
    when k·B <= max_pack_bits. Keys compare as the rows do (lexicographically), so sorted
    keys are rows in order and a searchsorted on them is an index lookup."""

    def __init__(self, bits: int, max_pack_bits: int = 63):
        self.B = max(1, bits)
        self.max_pack_bits = max_pack_bits

    def fits(self, k: int) -> bool:
        """Do k columns pack into one key?"""
        return k * self.B <= self.max_pack_bits

    def pack(self, cols: list[torch.Tensor]) -> torch.Tensor:
        """The packed keys of columns (ids below 2^B; a new tensor, even for one column)."""
        key = cols[0].clone() if len(cols) == 1 else cols[0]
        for c in cols[1:]:
            key = (key << self.B) | c
        return key

    def encode(self, groups: list[list[torch.Tensor]], device, rank: bool = False) -> list[torch.Tensor]:
        """Consistent int64 keys for several groups of k equal-length columns each (keys of
        equal rows are equal across the groups). rank=True: for ids wider than B (floats),
        packed with per-column widths from the data if they fit, else joint dense ranking of
        every column. Otherwise packed with width B if k columns fit, else with widths from
        the data (one host read), else ranked where they do not fit while packing a column at a
        time."""
        k = len(groups[0])
        if k == 0:
            return [torch.zeros(len(g[0]) if g else 0, dtype=I64, device=device) for g in groups]
        if rank:
            lens = [len(g[0]) for g in groups]
            # per-column widths from the data first (one host sync): a float id has at most 34
            # bits, so a float with a few small columns (a grid cell's value) packs into 63
            cols = [torch.cat([g[i] for g in groups]) if len(groups) > 1 else groups[0][i] for i in range(k)]
            if sum(lens):
                lo_hi = torch.stack([torch.stack([c.min(), c.max()]) for c in cols]).tolist()
                if min(lo for lo, _ in lo_hi) >= 0:
                    widths = [max(1, int(hi).bit_length()) for _, hi in lo_hi]
                    if sum(widths) <= 63:
                        key = _pack_widths(cols, widths)
                        return list(torch.split(key, lens)) if len(groups) > 1 else [key]
            key = None
            for i in range(k):
                _, r = torch.unique(torch.cat([g[i] for g in groups]), return_inverse=True)
                if key is None:
                    key = r
                else:
                    m = int(r.max()) + 1 if len(r) else 1
                    _, key = torch.unique(key * m + r, return_inverse=True)
            return list(torch.split(key, lens))
        if self.fits(k):
            return [self.pack(g) for g in groups]
        lens = [len(g[0]) for g in groups]
        cols = [torch.cat([g[i] for g in groups]) for i in range(k)]
        # per-column widths from the data (one host sync): wide relations (terms, many
        # columns) usually fit 63 bits this way, without ranking
        tops = torch.stack([c.max() if len(c) else torch.zeros((), dtype=I64, device=device)
                            for c in cols]).tolist()
        if min(tops) >= 0:
            widths = [max(1, int(t).bit_length()) for t in tops]
            if sum(widths) <= self.max_pack_bits:
                return list(torch.split(_pack_widths(cols, widths), lens))
        key, bits = cols[0], self.B
        for c in cols[1:]:
            cb = self.B
            if bits + cb > self.max_pack_bits:  # rank the combined key so far
                _, key = torch.unique(key, return_inverse=True)
                bits = max(1, len(key).bit_length())
            if bits + cb > 63:  # a wide column too (e.g. a set over 60 elements): rank it
                _, c = torch.unique(c, return_inverse=True)
                cb = max(1, len(c).bit_length())
                if bits + cb > 63:
                    raise OverflowError("key space too large for int64 encoding")
            key = (key << cb) | c
            bits += cb
        return list(torch.split(key, lens))


def _pack_widths(cols: list, widths: list) -> torch.Tensor:
    """Keys of columns packed with per-column widths (the first column's width is not needed:
    it takes the top bits)."""
    key = cols[0]
    for c, w in zip(cols[1:], widths[1:]):
        key = (key << w) | c
    return key


def merge_sorted(ka, pa, kb, pb):
    """Stable merge of two key-sorted sequences (keys + optional row payloads) via scatter."""
    na, nb = len(ka), len(kb)
    if nb == 0:
        return ka, pa
    if na == 0:
        return kb, pb
    dev = ka.device
    pos_a = torch.arange(na, device=dev) + torch.searchsorted(kb, ka)
    pos_b = torch.arange(nb, device=dev) + torch.searchsorted(ka, kb, right=True)
    keys = torch.empty(na + nb, dtype=I64, device=dev)
    keys[pos_a] = ka
    keys[pos_b] = kb
    if pa is None:
        return keys, None
    rows = torch.empty((na + nb, pa.shape[1]), dtype=I64, device=dev)
    rows[pos_a] = pa
    rows[pos_b] = pb
    return keys, rows


# --------------------------------------------------------------------------- relations
MAX_RUNS = fused.MAX_RUNS  # sorted runs per relation (the fused kernels have this many slots)
GROWTH = 8                 # consecutive runs differ in size by at least this factor


def _surely_empty(r) -> bool:
    """A rule's input that has no rows, known without a device read (a dense table not counted
    yet, or anything else: not known - False)."""
    if isinstance(r, Relation):
        return r._lazy_count is None and r._count == 0
    shape = getattr(r, "shape", None)
    return shape is not None and len(shape) > 0 and shape[0] == 0


class Run:
    """An immutable sorted chunk of a relation: rows, sorted packed full-row keys, and
    per-column-set indexes (sorted keys + rows in that order)."""
    __slots__ = ("_rows", "keys", "indexes", "_unpack", "_n", "wkeys", "windexes", "lex")

    def __init__(self, rows, keys, unpack=None, n=None):
        self._rows, self.keys, self.indexes, self._unpack, self._n = rows, keys, {}, unpack, n
        self.wkeys, self.windexes = None, {}   # keys under the relation's own widths (Relation.wbits)
        self.lex = False   # rows sorted lexicographically (an index on leading columns needs no sort)

    @property
    def rows(self):
        """Rows; a run built from keys alone, or lazily (GPU-resident results), makes them on
        demand."""
        if self._rows is None:
            self._rows = self._unpack(self.keys)
        return self._rows

    def __len__(self):
        if self._rows is not None:
            return self._rows.shape[0]
        if self.keys is not None:
            return self.keys.shape[0]
        if self._n is not None and not isinstance(self._n, int):   # (a dense table: counted when asked)
            self._n = len(self._n)
        return self._n


class Relation:
    """A set of tuples stored as up to MAX_RUNS sorted runs of geometrically decreasing size
    (an LSM-style layout). Each insert adds the delta as a new small run; runs are merged
    only when a newer run is within GROWTH× of the older one (or there are too many), so a
    tuple is copied O(log_GROWTH n) times overall instead of once per iteration."""

    def __init__(self, name: str, arity: int, device):
        self.name, self.arity, self.device = name, arity, device
        self.runs: list[Run] = []
        self._count, self._lazy_count = 0, None
        self.index_cols: set[tuple] = set()
        self._rows = None
        self.wide: frozenset = frozenset()  # columns that may hold float ids: never packed
        self.views: dict = {}  # key -> (derive, Relation): derived relations kept up to date on insert
        self.wbits: list | None = None  # own per-column key widths, for relations wider than the codec
        self.wdict: dict = {}           # column -> [sorted values, codes]: dictionary-coded columns
        self.wfits = True               # (all columns fit one own key: set by _own_layout)
        self.own_cols: set = set()      # column sets with own-width indexes (kept up to date)
        self.own_full = False           # own-width full-row keys in use (kept up to date)
        self.host = None                # (base facts on a GPU: their rows on the host too)
        self.dense = None               # a dense.Table of the same rows (set with set_lazy), or None
        self.dense_cache: dict = {}     # (keys, values) -> its rows as a dense.Table (or None), until they change
        self.core = None                # the same rows in Rust (pdl/core.py: a stratum's result), or None

    def view_g(self, key, derive, arity: int, wide: frozenset = frozenset()):
        """A relation derived row by row from this one, maintained on insert like an index
        (derive: rows -> (rows extended, mask of the rows kept), unique rows to unique rows,
        without a device read). Used for terms taken apart in a join: the rows of p whose
        argument is an f/n term, with its arguments as extra columns. (A generator of batched
        host reads: returns the relation.)"""
        v = self.views.get(key)
        if v is None:
            rel = Relation(f"{self.name}{key}", arity, self.device)
            rel.wide = wide
            if self.n:
                rows, ok = derive(self.rows)
                (k,) = yield [ok.sum()]
                rows = rows[compact(ok, k)]
                if len(rows):
                    rel.set_base(rows, None)
            v = self.views[key] = (derive, rel)
        return v[1]

    def __len__(self):
        return self.n

    @property
    def n(self) -> int:
        """The number of rows (of a dense table: counted when first asked - a device read)."""
        if self._lazy_count is not None:
            self._count, self._lazy_count = len(self._lazy_count), None
        return self._count

    @n.setter
    def n(self, v):
        self._count, self._lazy_count = v, None

    def set_dense(self, table):
        """Replace the contents by a dense.Table's rows: made, and counted, only when asked."""
        self._reset([Run(None, None, lambda _: table.rows(), table)], 0)
        self._lazy_count = table
        self.dense = table

    @property
    def rows(self) -> torch.Tensor:
        """All tuples (concatenated; cached until the next insert)."""
        if self._rows is None:
            if not self.runs:
                self._rows = torch.empty((0, self.arity), dtype=I64, device=self.device)
            else:
                self._rows = self.runs[0].rows if len(self.runs) == 1 else torch.cat([r.rows for r in self.runs])
        return self._rows

    def set_base(self, rows, keys, unpack=None):
        """Replace the contents. rows may be None if `unpack` can produce them from keys."""
        n = len(keys) if rows is None else len(rows)
        self._reset([Run(rows, keys, unpack)] if n else [], n)

    def set_lazy(self, n: int, produce, lex: bool = False):
        """Replace the contents by n rows that `produce()` makes when first needed (lex: they
        come sorted lexicographically, as GPU-resident results do)."""
        runs = [Run(None, None, lambda _: produce(), n)] if n else []
        for r in runs:
            r.lex = lex
        self._reset(runs, n)

    @classmethod
    def of_core(cls, name, arity, device, handle, wide):
        """A relation of a Rust relation's rows (set_core), made without __init__'s work: the
        attributes a new one has, copied - a Rust stratum's result, every step."""
        proto = cls.__dict__.get("_proto")
        if proto is None:
            proto = Relation("", 0, None).__dict__
            type.__setattr__(cls, "_proto", proto)
        rel = cls.__new__(cls)
        d = rel.__dict__
        d.update(proto)
        d["views"], d["wdict"], d["own_cols"], d["dense_cache"], d["index_cols"] = {}, {}, set(), {}, set()
        d["name"], d["arity"], d["device"], d["wide"] = name, arity, device, wide
        n = len(handle)
        d["runs"] = [Run(None, None, lambda _: torch.from_numpy(handle.view()).to(device), n)] if n else []
        d["_count"], d["_lazy_count"], d["_rows"], d["core"], d["dense"], d["wbits"], d["own_full"] = \
            n, None, None, handle, None, None, False
        return rel

    def set_core(self, handle, device):
        """Replace the contents by a Rust relation's (pdl_core.CoreRel): its rows copied over
        only when first needed - a Rust stratum reading it reads the handle itself."""
        n = len(handle)
        self.set_lazy(n, lambda: torch.from_numpy(handle.view()).to(device))   # (no copy on the CPU)
        self.core = handle

    def _reset(self, runs: list, n: int):
        """New contents: these runs of n rows; views and own-width keys dropped."""
        self.core = None
        self.runs = runs
        self.n = n
        self._rows = None
        self.dense = None
        self.dense_cache = {}
        self.views = {}
        self.wbits = None
        self.own_cols, self.own_full = set(), False

    def _run_keys(self, run: Run, codec: Codec):
        """A run's sorted full-row keys under the codec (made on first use)."""
        if run.keys is None:
            k = codec.pack(list(run.rows.T))
            run.keys = k if run.lex else torch.sort(k).values
        return run.keys

    def full_keys(self, codec: Codec) -> list[torch.Tensor] | None:
        """Sorted packed full-row keys, one tensor per run (None if not packable)."""
        if not codec.fits(self.arity) or self.wide:
            return None
        return [self._run_keys(r, codec) for r in self.runs]

    def _run_index(self, run: Run, cols: tuple, codec: Codec):
        """A run's index on cols, made on first use: (sorted keys, rows in that order)."""
        idx = run.indexes.get(cols)
        if idx is None:
            k = codec.pack([run.rows[:, c] for c in cols])
            if run.lex and cols == tuple(range(len(cols))):   # (leading columns of sorted rows)
                idx = run.indexes[cols] = (k, run.rows)
                return idx
            k, perm = torch.sort(k, stable=True)
            idx = run.indexes[cols] = (k, run.rows[perm])
        return idx

    def index(self, cols: tuple, codec: Codec) -> list[tuple[torch.Tensor, torch.Tensor]] | None:
        """Per run: (sorted keys over `cols`, rows in that order); None if a column is wide."""
        if self.wide & set(cols):
            return None
        self.index_cols.add(cols)
        return [self._run_index(r, cols, codec) for r in self.runs]

    # Relations too wide for the shared codec (many columns, term ids) get their own
    # per-column widths, so they keep full-row keys and join indexes like the others (on the
    # tensor path) instead of being re-encoded and re-sorted at every use. Widths only grow
    # (with a bit of headroom); growing drops these keys, which are rebuilt when next used.
    # If even exact widths exceed 63 bits, the widest columns are dictionary-coded: their
    # distinct values get dense codes in order of arrival (stable as rows are inserted), so a
    # column of ~2^22 term ids that holds 10^5 distinct ones packs in 17 bits.
    def own_widths(self, cols=None) -> list | None:
        """The relation's own widths of `cols` (all columns by default), if they fit a key."""
        if self.wide:
            return None
        if self.wbits is None:
            self._own_layout()
        w = [self.wbits[c] for c in (range(self.arity) if cols is None else cols)]
        return w if sum(w) <= 63 else None   # (a few columns may fit where all do not)

    def _own_layout(self) -> bool:
        """Choose the own widths (and the dictionary-coded columns) from the current rows."""
        rows = self.rows
        tops = rows.max(0).values.tolist() if self.n else [0] * self.arity
        need = [max(1, int(t).bit_length()) for t in tops]
        self.wdict = {}
        if sum(need) > 63:
            for c in sorted(range(self.arity), key=lambda c: -need[c]):
                vals = torch.unique(rows[:, c])
                self.wdict[c] = [vals, torch.arange(len(vals), dtype=I64, device=vals.device)]
                need[c] = max(1, len(vals).bit_length())
                if sum(need) <= 63:
                    break
        self.wneed = need
        self.wbits = self._widths_for(need)
        self.wfits = sum(need) <= 63   # (do all columns fit one key?)
        return self.wfits

    @staticmethod
    def _widths_for(need: list) -> list:
        """Widths for exact bit lengths `need`: a bit of headroom each, if that still fits."""
        return [n + 1 for n in need] if sum(need) + len(need) <= 63 else list(need)

    @staticmethod
    def _lookup(d, v: torch.Tensor) -> torch.Tensor:
        """Codes of values v in a column dictionary [sorted values, their codes]; -1 if absent."""
        vals, codes = d
        if not len(vals):
            return torch.full_like(v, -1)
        v = v.contiguous()
        pos = torch.searchsorted(vals, v).clamp_(max=len(vals) - 1)
        return torch.where(vals[pos] == v, codes[pos], -1)

    def _grow_plan(self, rows: torch.Tensor, live):
        """Growing the own widths (and column dictionaries) for new rows `rows` (those in
        `live`, if given): (device values to read, finish(their host values)); None if the
        relation has no own widths."""
        if self.wbits is None:
            return None
        masked = rows if live is None else torch.where(live.reshape(-1, 1), rows, 0)
        sorted_fresh = {}
        for c, d in self.wdict.items():   # values not in the dictionary, sorted, each once
            v = rows[:, c]
            miss = self._lookup(d, v) < 0
            if live is not None:
                miss &= live
            sv = torch.sort(torch.where(miss, v, -1)).values
            first = sv >= 0
            first[1:] &= sv[1:] != sv[:-1]
            sorted_fresh[c] = (sv, first)

        def finish(got):
            need = [max(1, int(t).bit_length()) for t in got[0].tolist()]
            for (c, (sv, first)), k in zip(sorted_fresh.items(), got[1:]):   # new values get the next codes
                d = self.wdict[c]
                fresh = sv[compact(first, k)]
                if len(fresh):
                    codes = torch.arange(len(d[1]), len(d[1]) + len(fresh), dtype=I64, device=fresh.device)
                    vals, cs = merge_sorted(d[0], d[1].reshape(-1, 1), fresh, codes.reshape(-1, 1))
                    d[0], d[1] = vals, cs.reshape(-1)
                need[c] = max(1, len(d[1]).bit_length())
            # (record the exact need even when it fits the headroom: the widths are recomputed
            # from it, and may drop the headroom when another column grows)
            self.wneed = [max(a, b) for a, b in zip(self.wneed, need)]
            widths = self._widths_for(self.wneed)
            if sum(self.wneed) > 63 and self.wfits:
                widths = None   # (no longer fits: choose the coded columns afresh when next used)
            if widths != self.wbits:
                self.wbits = widths
                for r in self.runs:
                    r.wkeys, r.windexes = None, {}

        return [masked.max(0).values] + [first.sum() for _, first in sorted_fresh.values()], finish

    def own_pack(self, cols: list, values: list) -> torch.Tensor:
        """Keys of rows given by `values` of columns `cols` under the own widths (dictionary
        codes for coded columns); -1 for a row that matches no stored key."""
        widths = self.own_widths(cols)
        mapped = [self._lookup(self.wdict[c], v) if c in self.wdict else v for c, v in zip(cols, values)]
        key, bad = None, None
        for v, w in zip(mapped, widths):
            out = (v < 0) | (v >> w != 0)
            bad = out if bad is None else bad | out
            key = v.clone() if key is None else (key << w) | v
        return torch.where(bad, -1, key)

    def own_keys(self) -> list | None:
        """Sorted full-row keys under the own widths, one tensor per run (None if too wide)."""
        if self.own_widths() is None:
            return None
        self.own_full = True
        return [self._run_wkeys(r) for r in self.runs]

    def _run_wkeys(self, r: Run) -> torch.Tensor:
        """_run_keys under the relation's own widths."""
        if r.wkeys is None:
            r.wkeys = torch.sort(self.own_pack(list(range(self.arity)), list(r.rows.T))).values
        return r.wkeys

    def _run_windex(self, r: Run, cols: tuple):
        """_run_index under the relation's own widths."""
        idx = r.windexes.get(cols)
        if idx is None and r.lex and cols == tuple(range(len(cols))) and not set(cols) & set(self.wdict):
            # (leading columns of sorted rows, packed in order - no dictionary codes)
            idx = r.windexes[cols] = (self.own_pack(list(cols), [r.rows[:, c] for c in cols]), r.rows)
        if idx is None:
            k, perm = torch.sort(self.own_pack(list(cols), [r.rows[:, c] for c in cols]), stable=True)
            idx = r.windexes[cols] = (k, r.rows[perm])
        return idx

    def own_index(self, cols: tuple) -> list | None:
        """Per run: (sorted keys over `cols` under the own widths, rows in that order)."""
        if self.own_widths(cols) is None:
            return None
        self.own_cols.add(cols)
        return [self._run_windex(r, cols) for r in self.runs]

    def insert(self, new_rows: torch.Tensor, new_keys: torch.Tensor | None, codec: Codec):
        """Add rows known to be unique and disjoint from the current contents."""
        run1(self.insert_g(new_rows, new_keys, codec))

    def insert_g(self, rows: torch.Tensor, keys: torch.Tensor | None, codec: Codec, live=None):
        """insert, as a generator of batched host reads; with `live`, only those rows (the
        others are dropped). Everything the insert has to read - how many rows, the column
        widths, the rows its views get - is read at once. Returns the rows inserted."""
        reqs, finish = self._insert_plan(rows, keys, codec, live)
        return finish((yield reqs) if reqs else [])

    def _insert_plan(self, rows, keys, codec: Codec, live):
        """(device values to read, finish(their host values) -> the rows inserted)."""
        if not len(rows):
            return [], lambda got: rows
        reqs = [live.sum()] if live is not None else []
        grow = self._grow_plan(rows, live)
        at_grow = len(reqs)
        if grow is not None:
            reqs += grow[0]
        subs = []
        for derive, view in list(self.views.values()):   # (computed on all rows: no read)
            vrows, ok = derive(rows)
            vreqs, vfinish = view._insert_plan(vrows, None, codec, ok if live is None else ok & live)
            subs.append((len(reqs), len(vreqs), vfinish))
            reqs += vreqs

        def finish(got):
            new_rows, new_keys = rows, keys
            if live is not None:
                idx = compact(live, got[0])
                new_rows = rows[idx]
                new_keys = keys[idx] if keys is not None else None
            if grow is not None:
                grow[1](got[at_grow:at_grow + len(grow[0])])
            for at, m, vfinish in subs:
                vfinish(got[at:at + m])
            if len(new_rows):
                self._add_run(new_rows, new_keys, codec)
            return new_rows

        return reqs, finish

    def _add_run(self, new_rows: torch.Tensor, new_keys: torch.Tensor | None, codec: Codec):
        """Add rows (unique, new) as a run, with the indexes in use; then merge runs of similar
        size (or too many)."""
        run = Run(new_rows, new_keys if codec.fits(self.arity) and not self.wide else None)
        for cols in self.index_cols:  # eager, so merges never have to build an index
            self._run_index(run, cols, codec)
        if self.wbits is not None:    # (likewise the own-width keys and indexes in use)
            if self.own_full and self.own_widths() is not None:
                self._run_wkeys(run)
            for cols in self.own_cols:
                if self.own_widths(cols) is not None:
                    self._run_windex(run, cols)
        self.runs.append(run)
        self.n += len(new_rows)
        self._rows = None
        self.core = None   # (Rust's copy: no longer these rows)
        self.dense = None
        self.dense_cache = {}
        while len(self.runs) >= 2 and (len(self.runs) > MAX_RUNS
                                       or len(self.runs[-2]) <= GROWTH * len(self.runs[-1])):
            b, a = self.runs.pop(), self.runs.pop()
            self.runs.append(self._merge(a, b, codec))

    def _merge(self, a: Run, b: Run, codec: Codec) -> Run:
        """One run of two: full-row keys and indexes merged (merge_sorted), not re-sorted."""
        keys = None
        if codec.fits(self.arity) and not self.wide:
            keys, _ = merge_sorted(self._run_keys(a, codec), None, self._run_keys(b, codec), None)
        run = Run(torch.cat([a.rows, b.rows]), keys)
        for cols in self.index_cols:
            ka, ra = self._run_index(a, cols, codec)
            kb, rb = self._run_index(b, cols, codec)
            run.indexes[cols] = merge_sorted(ka, ra, kb, rb)
        if a.wkeys is not None and b.wkeys is not None:   # (own widths: merged, not re-sorted)
            run.wkeys = merge_sorted(a.wkeys, None, b.wkeys, None)[0]
        for cols in a.windexes.keys() & b.windexes.keys():
            (ka, ra), (kb, rb) = a.windexes[cols], b.windexes[cols]
            run.windexes[cols] = merge_sorted(ka, ra, kb, rb)
        return run


# --------------------------------------------------------------------------- stratification
def stratify(rules: list[Rule]) -> list[list[str]]:
    """SCCs of the predicate dependency graph in evaluation order (Tarjan)."""
    deps: dict[str, set[tuple[str, bool]]] = {}
    for r in rules:
        d = deps.setdefault(r.head.pred, set())
        for lit in r.body:
            if isinstance(lit, Atom):
                d.add((lit.pred, False))
            elif isinstance(lit, Neg):
                d.add((lit.atom.pred, True))
            elif isinstance(lit, Collect):   # (all of its solutions first, as for negation)
                d.add((lit.aux, True))
    idb = set(deps)
    index, low, stack, on, out = {}, {}, [], set(), []
    counter = [0]

    def visit(v):
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w, _ in deps.get(v, ()):
            if w not in idb:
                continue
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            scc = []
            while True:
                w = stack.pop()
                on.discard(w)
                scc.append(w)
                if w == v:
                    break
            out.append(sorted(scc))

    sys.setrecursionlimit(max(10000, sys.getrecursionlimit()))
    for v in sorted(idb):
        if v not in index:
            visit(v)
    for scc in out:
        s = set(scc)
        for p in scc:
            for q, neg in deps[p]:
                if neg and q in s:
                    raise ValueError(f"program is not stratifiable: {p} depends negatively on {q}")
    return out


def _staged_pred(lit):
    """The predicate a body literal reads for stage-indexed recursion: an atom's, a negation's,
    a collection's (findall & co: its goal's auxiliary predicate); else None."""
    if isinstance(lit, Atom):
        return lit.pred
    if isinstance(lit, Neg):
        return lit.atom.pred
    if isinstance(lit, Collect):
        return lit.aux
    return None


# --------------------------------------------------------------------------- engine
class _Sizes(dict):
    """StratumStats.sizes: relation sizes, a dense table's counted only when looked at (a
    device read)."""

    def __getitem__(self, k):
        v = dict.__getitem__(self, k)
        return len(v) if isinstance(v, Relation) else v

    def get(self, k, default=None):
        return self[k] if k in self else default

    def items(self):
        return [(k, self[k]) for k in self]

    def values(self):
        return [self[k] for k in self]

    def __repr__(self):
        return repr(dict(self.items()))


def _row_hash(rows: torch.Tensor) -> torch.Tensor:
    """A 64-bit hash of each row of ids: rows that differ hash apart but for a chance of
    about 2^-64 a pair (splitmix64's steps per column, wrapping)."""
    h = torch.zeros(len(rows), dtype=I64, device=rows.device)
    for c in range(rows.shape[1]):
        x = rows[:, c]
        x = (x ^ (x >> 31)) * -7046029254386353131
        x = (x ^ (x >> 27)) * -4658895280553007687
        h = h * 1099511628211 + (x ^ (x >> 31))
    return h


@dataclass
class StratumStats:
    """Engine.stats: per evaluated stratum, its predicates, iterations, time and sizes."""
    preds: list[str]
    iterations: int
    seconds: float
    sizes: dict[str, int] = field(default_factory=dict)
    path: str = ""   # tuple (rust / python), tensor, gpu, ... (pdl/paths.py)
    why: str = ""    # (what chose it)


class _Run:
    """One run's state, as Engine._visit reads and writes it: the strata (plan), the run cache,
    the wanted strata (needed), the strata valid at the last run (clean), the predicates changed
    since (dirty), the strata valid now (valid), the predicates whose base relations are made
    only when their stratum is evaluated (later)."""
    __slots__ = ("plan", "cache", "needed", "clean", "dirty", "valid", "later")

    def __init__(self, plan, cache, needed, clean, dirty, valid, later):
        self.plan, self.cache, self.needed, self.clean, self.dirty, self.valid, self.later = \
            plan, cache, needed, clean, dirty, valid, later


class _RustStats:
    """A StratumStats of a stratum the Rust loop evaluated: made cheaply (a game's strata, every
    step), its sizes counted only when looked at."""
    __slots__ = ("scc", "rels", "iterations", "seconds")
    path = "tuple:rust"
    why = "the Rust loop"

    def __init__(self, scc, rels, iterations, seconds):
        self.scc, self.rels, self.iterations, self.seconds = scc, rels, iterations, seconds

    @property
    def preds(self) -> list:
        return list(self.scc)

    @property
    def sizes(self) -> dict:
        return _Sizes({p: self.rels[p] for p in self.scc})

    def __repr__(self):
        return (f"StratumStats(preds={self.preds}, iterations={self.iterations}, seconds={self.seconds:.6f}, "
                f"path='tuple:rust')")


class _CachedStats:
    """A StratumStats of a stratum taken from the run cache (its inputs unchanged): most of a
    game's strata, every step - made cheaply, its sizes counted only when looked at."""
    __slots__ = ("scc", "rels")
    iterations = 0
    seconds = 0.0
    path = "cache"
    why = "inputs unchanged"

    def __init__(self, scc, rels):
        self.scc, self.rels = scc, rels

    @property
    def preds(self) -> list:
        return list(self.scc)

    @property
    def sizes(self) -> dict:
        return _Sizes({p: self.rels[p] if self.rels[p]._lazy_count is not None else len(self.rels[p]) for p in self.scc})

    def __repr__(self):
        return f"StratumStats(preds={self.preds}, iterations=0, seconds=0.0, path='cache')"


class _Stats(list):
    """Engine.stats: per stratum looked at, in the strata's order. A run that looked only at the
    strata whose inputs changed (Engine._run's schedule) leaves the others' entries - taken from
    the run cache - to be made when the list is first read."""
    __slots__ = ("k", "at", "pending")

    def __init__(self):
        super().__init__()
        self.k, self.at, self.pending = 0, [], None

    def append(self, x):
        super().append(x)
        self.at.append(self.k)

    def _fill(self):
        plan, done, needed, rels = self.pending
        self.pending = None
        more = [(k, _CachedStats(scc, {p: rels[p] for p in scc})) for k, (scc, fs, *_) in enumerate(plan)
                if k not in done and (needed is None or needed & fs)]
        if more:
            both = sorted(list(zip(self.at, list.__iter__(self))) + more, key=lambda x: x[0])
            list.clear(self)
            list.extend(self, [x for _, x in both])
            self.at = [k for k, _ in both]

    def __len__(self):
        if self.pending is not None:
            self._fill()
        return list.__len__(self)

    def __iter__(self):
        if self.pending is not None:
            self._fill()
        return list.__iter__(self)

    def __getitem__(self, i):
        if self.pending is not None:
            self._fill()
        return list.__getitem__(self, i)

    def __bool__(self):
        return len(self) > 0

    def __delitem__(self, i):
        if self.pending is not None:
            self._fill()
        list.__delitem__(self, i)
        del self.at[i]

    def __repr__(self):
        if self.pending is not None:
            self._fill()
        return list.__repr__(self)


def _kernel_ops(rule) -> bool:
    """Do fused.py's kernels have every operation of the rule's body (arithmetic, set
    operations - not, say, typeof, the type tests)?"""
    def ok(t):
        if isinstance(t, Expr):
            return t.op in fused._FN and all(ok(a) for a in t.args)
        if isinstance(t, Struct):
            return all(ok(a) for a in t.args)
        return True
    if any(isinstance(lit, Cmp) and lit.op[0] == "@" or isinstance(lit, (Call, Collect)) for lit in rule.body):
        return False   # (the standard order of terms, built-in predicates: on the host)
    return all(ok(t) for lit in rule.body for t in _lit_terms(lit))


class _RuleList(list):
    """Engine.rules: a list whose (serial, generation) names its contents - a new list, or any
    change to this one, a new name - so what is made from the rules (the strata, the run cache's
    signature, the float columns) is checked against them at once, not rule by rule."""
    _serials = itertools.count()

    def __init__(self, *a):
        super().__init__(*a)
        self.serial, self.gen = next(_RuleList._serials), 0

    def _changed(self):
        self.gen += 1

    def append(self, x):
        super().append(x)
        self.gen += 1

    def extend(self, xs):
        super().extend(xs)
        self.gen += 1

    def insert(self, i, x):
        super().insert(i, x)
        self.gen += 1

    def remove(self, x):
        super().remove(x)
        self.gen += 1

    def pop(self, *a):
        self.gen += 1
        return super().pop(*a)

    def clear(self):
        super().clear()
        self.gen += 1

    def sort(self, *a, **k):
        super().sort(*a, **k)
        self.gen += 1

    def reverse(self):
        super().reverse()
        self.gen += 1

    def __setitem__(self, i, x):
        super().__setitem__(i, x)
        self.gen += 1

    def __delitem__(self, i):
        super().__delitem__(i)
        self.gen += 1

    def __iadd__(self, xs):
        self.extend(xs)
        return self

    def __reduce_ex__(self, proto):   # (pickled as a plain list: a new serial when read back)
        return (_RuleList, (list(self),))


class Engine:
    @property
    def rules(self) -> list:
        return self._rules

    @rules.setter
    def rules(self, v):
        self._rules = v if isinstance(v, _RuleList) and v is not getattr(self, "_rules", None) else _RuleList(v)

    def _rules_sig(self) -> tuple:
        """The rules' name as they are now (_RuleList): equal only for the same contents."""
        return (self._rules.serial, self._rules.gen)

    """A Datalog program and its facts, evaluated bottom-up (see the module docstring).

    Typical use: Engine(program_text, device="mps"), add facts (add_facts, add_ints,
    add_columns, set_facts, ...), run(), then read answers (tuples, columns, tensor, size);
    update() after adding facts re-evaluates incrementally.

    device: "cpu", "mps" or "cuda" (the main device; see hybrid). max_pack_bits: the most
    bits a packed key may use. adaptive_joins: order joins by exact output size, probed at
    each step (else statically). mem_budget: bytes one materialized join may take (default:
    half of physical memory). fused / resident: whole-rule Metal kernels and the GPU-resident
    loop (default: on where available, MPS only). max_iterations: per stratum (guards
    diverging arithmetic). tolerance / abs_tolerance: float sums stop propagating increments
    below tolerance·total or abs_tolerance. clp_bound, domain, fd_size, fd_limit: constraint
    domains (clp.py; clp_bound is the widening constant K). hybrid, hybrid_rows: on a GPU, run
    tensor-path strata on the CPU while their deltas are small (above hybrid_rows[1] rows a
    stratum moves to the GPU, after a few iterations below hybrid_rows[0] back)."""

    def __init__(self, program: Program | str | None = None, device: str = "cpu",
                 max_pack_bits: int = 63, adaptive_joins: bool = True,
                 mem_budget: int | None = None, fused: bool | None = None,
                 resident: bool | None = None, max_iterations: int | None = None,
                 tolerance: float = 1e-6, abs_tolerance: float = 0.0,
                 clp_bound: int | None = None, domain: str | None = None, fd_size: int = 8,
                 fd_limit: int | None = None, hybrid: bool = True,
                 hybrid_rows: tuple[int, int] = (1 << 11, 1 << 13), unknown: str = "fail",
                 negatives: int = 0):
        self.device = torch.device(device)
        # unknown: "error" (as in Prolog: a body predicate with no rules, no facts and no
        # dynamic declaration is an error when the program runs; the front ends that read a
        # whole program - pdl, pdl -i, pdl web - use it) or "fail" (it is empty: facts may come
        # from the API later, as from library(gpu))
        self.unknown = unknown
        self._dynamic: set = set()   # predicates declared dynamic
        self._fed: set = set()       # predicates given facts (add_facts, set_facts, ...)
        self._used: list = []        # (predicate, the predicate whose rule uses it)
        self.main_device = self.device
        # tensor-path strata on a GPU run on the CPU while their deltas are small (see _placeable)
        self.hybrid, self.hybrid_rows = hybrid, hybrid_rows
        self.max_iterations = max_iterations  # per stratum; guards diverging arithmetic
        self.deadline = None   # a time.perf_counter() value: a run still going then raises Timeout
        self.stop = False      # (set from another thread: the run stops at its next check, as at a deadline)
        self.timed_out = False   # (the last run raised Timeout: its relations are partial)
        self._max_iterations_given = max_iterations is not None   # (else the small path's cap is 100x)
        self.term_headroom = 3  # extra key bits for term ids made while running (see _run)
        # GPU steps on fewer rows than this are bound by latency, not work: a device read costs
        # more than working on rows that are already dead (a rule run alone compacts after a
        # filter only from this many rows on; counting strata sum in one read up to it)
        self.small_rows = 1 << 18
        self.tolerance = tolerance            # float sums: increments below tol·total stop propagating
        self.abs_tolerance = abs_tolerance    # ... or below this absolute floor
        self.float_cols: dict[str, frozenset] = {}  # pred -> columns that may hold floats
        self.wide_cols: dict[str, frozenset] = {}   # pred -> columns kept out of packed keys:
        self._wide_vars: dict[int, set] = {}        #   floats and counts (and what they flow into)
        self.clp: dict[str, tuple[int, int]] = {}   # constrained pred -> (ground arity, constrained arity)
        self.clp_rules: dict[int, dict] = {}       # id(join rule) -> its constraint plan
        self._term_plans: dict[int, dict] = {}     # id(rule) -> _term_plan
        self.wclp: dict[str, str] = {}             # weighted constrained pred -> max | min | sum
        self.weighted_gpu = True                   # weighted strata: GPU tables (pdl/wgpu.py)
        self._wskel_ids, self._wskel, self._wskel_wide = set(), {}, {}  # ... their skeleton rules
        # stage-indexed recursion (see _plan_stages): component -> its plan; the rules made
        # for stage copies of predicates (not strata of their own); the program they are for
        self._staged, self._stage_ids, self._stage_key = {}, set(), None
        # between runs (see _run): base facts' versions, strata outputs' versions, and what a run
        # can reuse - unchanged base relations and strata, resident on the device as they were
        self._fact_version: dict = {}   # pred -> its facts' version: a fresh number, or ("rows", digest) when replaced
        self._fact_counter = 0
        self._volatile: set = set()   # preds whose facts are a simulation's state (carried), or derived from one
        self._out_version: dict[str, int] = {}
        self._run_cache = None
        self.cached_strata = 0
        self.clp_bound = clp_bound                 # widening constant K (None: from the program)
        self.dom = clp.make(domain or "dbm", fd_size, fd_limit)  # dbm | oct | fd (fd_limit: assignments per rule)
        self._domain_given = domain is not None  # (otherwise a program's #domain directive decides)
        self._fd_size, self._fd_limit = fd_size, fd_limit
        self.has_floats = False
        self.agg: dict[str, tuple[int, str]] = {}  # aggregated pred -> (position, 'min'|'max')
        self.sums: dict[str, int] = {}               # counting pred (sum head) -> value position
        self.best: dict = {}          # aggregated pred -> runs [(sorted group keys, best rows)]
        self._best_unstable: set = set()  # aggregated preds whose group keys are re-ranked per call
        self._min_bits = 0            # key width demanded by arithmetic results (see _Widen)
        self._run_bits = 0            # the widest key width a run has had (a run never narrows it)
        self.wanted = None            # predicates a caller reads (a view's): only what they depend on runs
        self.adaptive_joins = adaptive_joins
        # Fused Metal kernels (MPS only): default on when available.
        can_fuse = self.device.type == "mps" and hasattr(torch.mps, "compile_shader")
        if fused and not can_fuse:
            raise ValueError("fused kernels need an MPS device with torch.mps.compile_shader")
        self.fused = can_fuse if fused is None else fused
        self._fused_main = self.fused
        # GPU-resident fixpoint loop (MPS + kernels): default on with kernels
        self.use_resident = self.fused if resident is None else (resident and self.fused)
        self.resident_strata = 0      # strata run by the GPU-resident loop (in the last run)
        self.fused_steps = 0          # whole-rule kernel launches
        self.replans = 0              # join-order (re)planning events
        self.plans: dict = {}         # (rule, delta position) -> compiled plan
        self._out: dict = {}          # head pred -> (shared output buffer, counter, capacity)
        self._cap: dict = {}          # head pred -> its grown output capacity (see _collect)
        self.out_cap_init = 1 << 20   # initial shared-output capacity per predicate (grows)
        self._pending: dict = {}      # facts added since the last run()/update()
        self.last_update: dict = {}   # how the last update() went: mode, time, strata
        self.last_delta: dict = {}    # pred -> the tuples the last incremental update() added
        self.trace = bool(os.environ.get("PDL_TRACE"))   # (print per-iteration delta sizes)
        # tiny deltas a tuple at a time (pdl/small.py); PDL_SMALL=0: always tensor iterations
        self.small = os.environ.get("PDL_SMALL", "1") != "0"
        self.small_first = os.environ.get("PDL_SMALL_FIRST", "1") != "0"   # (see _eval_small_first)
        self.rule_reuse = os.environ.get("PDL_RULE_REUSE", "1") != "0"     # (see _rule_reuse_ok)
        self._rule_reads_memo, self._reuse_ctx, self.rules_reused = {}, False, 0
        self.small_first_strata = 0
        self.core_strata = 0          # stratum runs on the Rust path (pdl/core.py; in the last run)
        self.paths = paths.Policy()   # the path asked per stratum (%! path, %! realtime, PDL_PATH)
        self._path_note = ("", "")    # (the path the stratum being evaluated took, and why)
        self.small_steps = 0          # derivation steps the small path ran (in the last run)
        # a min / max stratum whose inputs changed a little starts from its last table (see
        # _eval_min_incremental); PDL_INCREMENTAL=0: always from scratch
        self.incremental_min = os.environ.get("PDL_INCREMENTAL", "1") != "0"
        self.incremental_strata = 0   # (strata the last run brought up to date that way)
        # a stratum that does not read itself, whose inputs changed a little, is brought up to
        # date from its last result (see _eval_ivm): PDL_IVM=1. Off by default: on the example
        # pages it saves about what it costs (docs/notes.md)
        self.ivm = os.environ.get("PDL_IVM", "0") == "1"
        # what a run makes from the rules alone (the strata, what is needed, the float columns)
        # kept from run to run, and a stratum whose rows come out as before keeping its version
        # (early cutoff); PDL_MEMO=0: all made again every run (to compare)
        self.memo = os.environ.get("PDL_MEMO", "1") != "0"
        # (stage-indexed components stage by stage: PDL_IVM_STAGES=1. Off by default: measured on
        # the examples it is slower than from scratch - a stage's strata are cheap one by one, its
        # tables are dense, and rows in their place slow what reads them)
        self.ivm_stages = os.environ.get("PDL_IVM_STAGES", "0") == "1"
        self.ivm_strata = 0           # (strata the last run brought up to date that way)
        self._ivm_plans: dict = {}
        self._ivm_full: dict = {}     # scc -> seconds its last evaluation from scratch took
        self._ivm_wait: dict = {}     # scc -> (runs not to try it incrementally, the next such wait)
        self._ivm_deltas: dict = {}
        self.ivm_log: list | None = None   # (a list: why each stratum was or was not brought up to date)
        self.ivm_backoff = True   # (False: a stratum is not set aside for taking longer than from scratch - tests)
        self._min_plans: dict = {}
        self._min_edge_rules: dict = {}   # id(rule) -> its rule with the source's columns in the head (minpath)
        self._min_graphs: dict = {}       # scc -> this run's minpath.Graph of it (kept with the stratum)
        if mem_budget is None:  # default: half of physical memory per materialized join
            mem_budget = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 2
        self.mem_budget = mem_budget
        self.symbols = Symbols()
        # negatives: room for integers down to -negatives from the start (before anything is
        # interned), so that the first negative number met does not make a run start over with
        # every cached relation dropped (a page's state: Engine._rebias). Not with weighted sums,
        # which take no negative integers.
        self.symbols.off = negatives
        self.max_pack_bits = max_pack_bits
        self.arity: dict[str, int] = {}
        self._neg: list = []   # minima of integer results below -off not read yet (_int_ids)
        self.rules: list[Rule] = []
        self.base: dict[str, list[torch.Tensor]] = {}  # loaded facts (id tensors)
        self._base_stats: dict[str, list] = {}  # per chunk of facts: _note_base statistics
        self._rule_max_id = 0  # the largest integer constant id in rules (a key width bound)
        self._fact_K = 0       # the largest |constant| in constrained base facts (see _clp_K)
        self.rels: dict[str, Relation] = {}
        self.stats: list[StratumStats] = []
        # dense sum-products (dense.py): counting rules over dense relations as one einsum;
        # PDL_DENSE_SUMS=0 turns them off (the tensor path then evaluates every rule)
        self.dense_sums = os.environ.get("PDL_DENSE_SUMS", "1") != "0"
        # (on a GPU, a counting predicate's rules over tables as one Metal kernel: dense_kernel.py;
        # PDL_DENSE_KERNELS=0: the dense path's tensor operations)
        self.dense_kernels = os.environ.get("PDL_DENSE_KERNELS", "1") != "0"
        # (counts as contractions, and rules unrolled over small tables - stencils: PDL_STENCILS=0
        # to evaluate them on the tensor path, to compare)
        self.dense_stencils = os.environ.get("PDL_STENCILS", "1") != "0"
        self._dense_plans: dict = {}   # id(rule) -> (rule, its dense.plan, its dense.map_plan)
        self._unroll_plans: dict = {}  # id(rule) -> (rule, its dense.unroll_plan)
        self._unrolled: dict = {}      # id(rule) -> (rule, its small atoms' relations, sources, its copies, ...)
        self.dense_rule_runs = 0       # rule evaluations the dense path took
        self.dense_strata = 0          # plain strata evaluated as maps over tables
        self._carried_tables: dict = {}   # carried facts -> the dense.Table they came from
        self._kb_dirty, self._fl_dirty = set(), set()   # predicates whose facts' statistics changed since
        self._quick_dirty = set()                       # (and since the last run: Engine._quick_run)
        self._fl_marks = 0                              #  _key_bits / _infer_float_cols last looked
        self._core_base: dict = {}        # carried facts -> (the Rust relation they are, their version,
                                          #  the columns it holds as floats): Engine.carry
        self._carried_rows: set = set()   # facts set by carry(): a relation's rows (sorted, likely)
        self._external_memo: dict = {}   # (name, arity, inputs) -> an external predicate's answers (pdl/external.py)
        self._dense_facts: dict = {}   # facts given as an array (set_table) -> (tensor, first keys, its Tables by device)
        self._dense_off = False        # (a counting stratum the GPU-resident loop runs whole)
        self._dense_finite: list = []  # this run's dense float sums: all finite? (device values)
        self._dense_no: set = set()    # (rule, delta positions) the dense path declined this run
        self.codec: Codec | None = None
        # state while running (resident.py reads _in_stages, _no_dense and _col_min_bits too)
        self._res = None             # the GPU-resident loop: None (not used), _LAZY or a resident.Resident
        self._narrow = False         # the current stratum holds no wide values (_narrow_stratum)
        self._in_stages = False      # evaluating the strata of a stage (_eval_staged)
        self._stage_seeds = None     # (in a stage) p@cur -> the stage's seed rows
        self._replaced = False       # facts replaced since the last run: update() runs in full
        self._stash: dict = {}       # earlier strata's relations while a stratum runs on the CPU (_move)
        self._col_min_bits: dict = {}  # GPU-resident width class -> its least width (grown by _Widen)
        self._no_dense: set = set()  # preds whose GPU-resident dense best table was too small
        self._rank_bits: dict = {}   # (pred, facts version, wide columns) -> bits of their ranks
        self._fanstats: dict = {}    # (pred, key columns) -> (relation size, _fanout_stats)
        self._version_counter = 0    # strata evaluated so far (the versions of their outputs)
        self.moves = self.rekeys = self.widened = self.relayouts = 0   # (statistics)
        if program is not None:
            self.load(program)

    # ---------------------------------------------------------------- loading
    def _declare(self, pred: str, arity: int):
        """Record pred's arity (an error if it was used with another)."""
        if self.arity.setdefault(pred, arity) != arity:
            raise ValueError(f"{pred} used with arities {self.arity[pred]} and {arity}")

    def load(self, program: Program | str):
        """Add a program (text, with directives, or parsed): its rules, and its facts as base
        facts. Returns self."""
        if isinstance(program, str):
            from .program import maybe_directives, read
            if maybe_directives(program):  # directives (const, include, domain; show is for printing)
                src = read(program)
                program = src.text
                if src.domain and not self._domain_given and not self.rules:
                    self.dom = clp.make(src.domain, src.fd_size or self._fd_size, src.fd_limit or self._fd_limit)
            program = parse(program)
        self.paths.add(program.hints)
        self._check_syntax(program)
        program = by_arity(program)   # (a name with several arities: a predicate per arity, name/arity)
        for name, n in program.dynamic:
            self._dynamic |= {name, f"{name}/{n}", name + "#0"}
        for r in program.rules:
            for l in r.body:
                a = l.atom if isinstance(l, Neg) else l
                if isinstance(a, Atom):
                    self._used.append((a.pred, len(a.args), r.head.pred, len(r.head.args)))
        program = disjoint_unions(program)   # (A = V \ S beside V = A \/ S, A /\ S = {})
        facts: dict[str, list] = {}
        self.wclp.update(weighted.weighted_preds(program.rules))
        if self.wclp and self.dom.name != "fd":
            raise ValueError(f"weighted constraints ({sorted(self.wclp)}) need domain='fd'")
        for r in program.rules:  # ordinary aggregated heads, known before any rule is translated
            for i, t in enumerate(r.head.args):
                if isinstance(t, Agg) and r.head.split is None and r.body:
                    if t.op == "sum":
                        self.sums.setdefault(r.head.pred, i)
                    else:
                        self.agg.setdefault(r.head.pred, (i, t.op))
        for r in program.rules:  # constrained predicates: (ground arity, constrained arity)
            for a in [r.head] + [l.atom if isinstance(l, Neg) else l for l in r.body if relational(l)]:
                if a.split is not None:
                    shape = (a.split, len(a.args) - a.split - (a.pred in self.wclp))
                    if self.clp.setdefault(a.pred, shape) != shape:
                        raise ValueError(f"{a.pred}: used with different constrained arguments")
        for r in program.rules:
            for a in [r.head] + [l.atom if isinstance(l, Neg) else l for l in r.body if relational(l)]:
                if a.pred in self.clp and a.split is None:
                    raise ValueError(f"{a.pred} is constrained: write its constrained arguments after ';'")
                m_k = self.clp.get(a.pred)
                width = (1 if a.pred in self.wclp else self.dom.width(m_k[1])) if m_k else 0  # (weighted: a table id)
                self._declare(a.pred, m_k[0] + width if m_k else a.arity)
            if any(a.pred in self.clp for a in [r.head] + [l for l in r.body if isinstance(l, Atom)]):
                if r.head.pred in self.wclp or any(isinstance(l, Atom) and l.pred in self.wclp for l in r.body) \
                        or r.head.pred in self.sums or r.head.pred in self.agg:
                    join, plan = weighted.translate(self, r)  # semiring values with constraints
                    self.rules.append(join)
                    self.clp_rules[id(join)] = plan
                    continue
                for part in self._split_disequalities(r):
                    join, plan = self._clp_translate(part)
                    self.rules.append(join)
                    self.clp_rules[id(join)] = plan
                continue
            if not r.body and r.demand_only:  # a fact with variables: only on demand (see _run)
                self.rules.append(r)
                continue
            if r.body and not any(isinstance(l, Atom) for l in r.body):
                # no positive atom (s :- not r. / p(1) :- 2 < 3.): join from a one-row relation
                if "__unit" not in self.base:
                    facts.setdefault("__unit", []).append((0,))
                r = Rule(r.head, [Atom("__unit", (Const(0),))] + list(r.body), r.demand_only)
            if r.body:
                args = list(r.head.args)
                for i, t in enumerate(args):
                    if isinstance(t, Agg):  # record the aggregate; evaluate the head as plain
                        p = r.head.pred
                        prev = self.agg.get(p) or ((self.sums[p], "sum") if p in self.sums else None)
                        if prev is not None and prev != (i, t.op):
                            raise ValueError(f"{p}: conflicting min/max/sum declarations")
                        if t.op == "sum":
                            self.sums[p] = i
                        else:
                            self.agg[p] = (i, t.op)
                        args[i] = t.var
                self.rules.append(Rule(Atom(r.head.pred, tuple(args)), r.body, r.demand_only))
            else:
                facts.setdefault(r.head.pred, []).append(tuple(t.value for t in r.head.args))
        for p, rows in facts.items():
            self.add_facts(p, rows)
        for r in self.rules:  # intern rule constants now so the id range is known
            for lit in [r.head, *r.body]:
                terms = _lit_terms(lit)
                for t in terms:
                    for c in term_consts(t):
                        self._intern(c.value)
                # integer constants that can land in a packed column: atom arguments and
                # X = c bindings (computed values are checked when they are computed)
                ints = [t for t in terms if isinstance(t, Const)] if not isinstance(lit, Cmp) else \
                    [t for t in terms if isinstance(t, Const)] if lit.op == "=" else []
                for c in ints:
                    if isinstance(c.value, int) and not isinstance(c.value, bool):
                        self._rule_max_id = max(self._rule_max_id, self.symbols.intern(c.value))
        return self

    def _check_syntax(self, program):
        """Constraints written in a family (parser.CONSTRAINT_FAMILIES) the program's domain
        reads: clpfd's #= for finite domains, braces {X - Y =< 3} for difference bounds and
        octagons."""
        from .parser import CONSTRAINT_FAMILIES
        reads = getattr(self.dom, "syntax", ())
        for fam in sorted(getattr(program, "syntax", ())):
            if fam not in reads:
                ok = ", ".join(f"{CONSTRAINT_FAMILIES[f]['example']} ({f})" for f in reads)
                raise ValueError(f"constraints written as {CONSTRAINT_FAMILIES[fam]['example']} ({fam}) are not "
                                 f"constraints of the domain {self.dom.name}: write them as {ok}, or choose a domain "
                                 f"that reads them with :- domain(...)")

    # ---------------------------------------------------------------- constraints (CLP)
    # A rule touching constrained predicates becomes a JOIN RULE — constrained atoms become
    # physical atoms whose extra arguments are fresh variables for the stored constraint's
    # payload columns; only purely ground comparisons stay as filters — plus a PLAN applied
    # to the join rows: build the rule's constraint over its constrained variables (the
    # atoms' payloads, renamed, and the rule's own constraints, with ground values as per-row
    # constants), close it, drop unsatisfiable rows, project onto the head, widen, close.
    def _split_disequalities(self, rule: Rule) -> list:
        """A disequality over constrained variables is a disjunction (e < 0 or e > 0); in a
        domain of convex constraints (dbm, oct) the rule becomes one rule per side - exact,
        since the rules of a predicate are a disjunction anyway (2^k rules for k of them)."""
        if self.dom.accepts({1: 1}, "!="):
            return [rule]
        _, constrained = constrained_vars(rule)
        for i, lit in enumerate(rule.body):
            if isinstance(lit, Cmp) and lit.op == "!=" and (term_vars(lit.left) | term_vars(lit.right)) & constrained:
                out = []
                for op in ("<", ">"):
                    body = list(rule.body)
                    body[i] = Cmp(op, lit.left, lit.right)
                    out += self._split_disequalities(Rule(rule.head, body, rule.demand_only))
                return out
        return [rule]

    def _clp_translate(self, rule: Rule):
        """A constrained rule -> (join rule, constraint plan): see the comment above."""
        dom = self.dom
        if not rule.body:  # a constrained fact: its constants become equality constraints
            m, _ = self.clp[rule.head.pred]
            args, body = list(rule.head.args), []
            for i in range(m, len(args)):
                v = Var(f"_cf{i}")
                body.append(Cmp("=", v, args[i]))
                args[i] = v
            rule = Rule(Atom(rule.head.pred, tuple(args), m), body)
        _, constrained = constrained_vars(rule)
        rv: dict[str, int] = {}
        lins, fresh = [], [0]

        def cvar(name):
            return rv.setdefault(name, len(rv) + 1)

        def new_cvar():
            fresh[0] += 1
            return cvar(f"_cv{fresh[0]}")

        def lin(t, sign, acc):  # accumulate sign·t as Σ a·v + c + Σ s·g
            if isinstance(t, Var):
                if t.name in constrained or t.name in rv:  # (or a fresh one standing for a value)
                    i = cvar(t.name)
                    acc["v"][i] = acc["v"].get(i, 0) + sign
                else:
                    acc["g"].append((sign, t.name))
            elif isinstance(t, Const):
                if not isinstance(t.value, int):
                    raise ValueError(f"rule {rule}: constraints are over integers, not {t.value!r}")
                acc["c"] += sign * t.value
            elif isinstance(t, Expr) and t.op in ("+", "-"):
                lin(t.args[0], sign, acc)
                lin(t.args[1], sign if t.op == "+" else -sign, acc)
            elif isinstance(t, Expr) and t.op == "*" and any(isinstance(x, Const) and isinstance(x.value, int)
                                                              for x in t.args):
                c, other = (t.args[0], t.args[1]) if isinstance(t.args[0], Const) else (t.args[1], t.args[0])
                lin(other, sign * c.value, acc)
            else:
                raise ValueError(f"rule {rule}: {t} is not a linear term")

        def constraint(lit):
            acc = {"v": {}, "c": 0, "g": []}
            lin(lit.left, 1, acc)
            lin(lit.right, -1, acc)
            if lit.op in (">=", ">"):  # flip to <=
                acc = {"v": {i: -a for i, a in acc["v"].items()}, "c": -acc["c"],
                       "g": [(-s, g) for s, g in acc["g"]]}
            op = {"<=": "<=", "<": "<=", ">=": "<=", ">": "<=", "=": "=", "!=": "!="}[lit.op]
            c = acc["c"] + (lit.op in ("<", ">"))  # over the integers: e < 0 is e + 1 <= 0
            coeffs = {i: a for i, a in acc["v"].items() if a}
            if not dom.accepts(coeffs, op):
                raise ValueError(f"rule {rule}: {lit} is not a {dom.title} constraint")
            lins.append((coeffs, c, acc["g"], op))

        def cpos(t):  # a constrained argument -> rule variable index
            if isinstance(t, Var) and t.name in constrained:
                return cvar(t.name)
            if isinstance(t, Var) and t.name.startswith("_#"):
                return new_cvar()
            i = new_cvar()
            constraint(Cmp("=", Var(f"_cv{fresh[0]}"), t))  # a ground value or a constant
            return i

        for a in [rule.head] + [l for l in rule.body if isinstance(l, Atom) and l.split is not None]:
            if a.split is not None and any(isinstance(t, (Struct, Compound)) or
                                           isinstance(t, Const) and isinstance(t.value, Compound)
                                           for t in a.args[a.split:]):
                raise ValueError(f"rule {rule}: a constrained argument of {a.pred} is a term (constrained "
                                 f"arguments are integers; compound terms are ground values)")
        for lit in rule.body:  # two sorts: terms are ground, constrained values integers
            if isinstance(lit, Cmp) and (isinstance(lit.left, Struct) or isinstance(lit.right, Struct)):
                inside = sorted((term_vars(lit.left) | term_vars(lit.right)) & constrained)
                if inside:
                    raise ValueError(f"rule {rule}: the constrained variable(s) {', '.join(inside)} occur in a "
                                     f"term (a compound term is a ground value; constrained arguments are integers)")
        body, embeds = [], []
        for n_atom, lit in enumerate(rule.body):
            if isinstance(lit, Atom) and lit.pred in self.clp:
                m, k = self.clp[lit.pred]
                cmap = [0] + [cpos(t) for t in lit.args[m:]]
                evars = [f"_ce{n_atom}_{e}" for e in range(dom.width(k))]
                body.append(Atom(lit.pred, tuple(lit.args[:m]) + tuple(Var(e) for e in evars)))
                embeds.append((evars, cmap))
            elif isinstance(lit, Cmp) and (term_vars(lit.left) | term_vars(lit.right)) & constrained:
                constraint(lit)
            else:
                body.append(lit)
        h = rule.head
        if h.pred in self.clp:
            m, k = self.clp[h.pred]
            hground, hidx = list(h.args[:m]), [cpos(t) for t in h.args[m:]]
        else:
            hground, hidx = list(h.args), None
        if hasattr(dom, "check_vars"):
            dom.check_vars(len(rv), rule)
        gnames = list(dict.fromkeys([t.name for t in hground if isinstance(t, Var)] +
                                    [g for _, _, gs, _ in lins for _, g in gs]))
        synth = [Var(g) for g in gnames] + [Var(e) for evars, _ in embeds for e in evars]
        col = {v.name: i for i, v in enumerate(synth)}
        lins = [(coeffs, c0, [(sg, col[g]) for sg, g in gs], op) for coeffs, c0, gs, op in lins]
        embeds = [([col[e] for e in evars], cmap) for evars, cmap in embeds]
        plan = {"nv": len(rv), "head_pred": h.pred, "atoms": any(isinstance(l, Atom) for l in body),
                "lins": lins, "embed": embeds,
                "ground": [("col", col[t.name]) if isinstance(t, Var) else ("const", self.symbols.intern(t.value))
                           for t in hground],   # constants interned now: the key width depends on them
                "head": hidx, "rule": rule}
        if dom is clp.DBM:  # the Metal kernel's form: matrix entries and bounds
            plan["entries"] = [(c, cmap[i], cmap[j]) for cols, cmap in embeds
                               for c, (i, j) in zip(cols, clp.DBM.offdiag(len(cmap) - 1))]
            plan["cons"] = [b for coeffs, c0, gs, op in lins for b in clp.DBM.bounds(coeffs, c0, gs, op)]
        return Rule(Atom(h.pred, tuple(synth)), body), plan

    def _clp_K(self) -> int:
        """The widening constant K (constraints keep bounds within [-K, K]): clp_bound, else the
        largest constant of the rules' constraints, of ground values and of constrained facts."""
        if self.clp_bound is not None:  # (a call's constants are never widened away)
            return max(self.clp_bound, self._fact_K)
        K = 1
        for plan in self.clp_rules.values():
            if plan.get("weighted"):
                continue
            for _, c0, _, _ in plan["lins"]:
                K = max(K, abs(c0))
        for stats in self._base_stats.values():  # ground values may bound constrained ones
            for _, _, _, imax, _ in stats:
                K = max(K, imax)
        return max(K, self._fact_K)   # (and the constants of constrained base facts)

    def _clp_finish(self, rule: Rule, rows: torch.Tensor) -> torch.Tensor:
        """Join rows of a constrained rule -> head rows (ground ids + canonical payload)."""
        plan, dom, dev = self.clp_rules[id(rule)], self.dom, self.device
        if self._metal_clp and dom is clp.DBM:  # one kernel instead of dozens of small operations
            return clp.finish(plan, rows, self._clp_Kv, plan["ground"])
        n = len(rows)
        M = dom.unconstrained(n, plan["nv"], dev)
        for cols, cmap in plan["embed"]:
            M = dom.embed(M, rows[:, cols], cmap)
        bad = torch.zeros(n, dtype=torch.bool, device=dev)
        for coeffs, c0, gs, op in plan["lins"]:
            rhs = torch.full((n,), c0, dtype=I64, device=dev)
            for sg, gc in gs:
                g = rows[:, gc]
                bad |= (g & 1) != 0           # a ground value in a constraint must be an integer
                rhs = rhs + sg * ((g >> 1) - self.symbols.off)
            if not coeffs:                    # no constrained variable left: a test per row
                bad |= ~(rhs <= 0 if op == "<=" else rhs == 0 if op == "=" else rhs != 0)
                continue
            M = dom.add(M, coeffs, rhs, op)
        M = dom.close(M)
        ok = ~dom.empty(M) & ~bad
        M, rows = M[ok], rows[ok]
        ground = [rows[:, v] if kind == "col" else torch.full((len(rows),), v, dtype=I64, device=dev)
                  for kind, v in plan["ground"]]
        if plan["head"] is None:
            return torch.stack(ground, 1) if ground else torch.empty((len(rows), 0), dtype=I64, device=dev)
        P = dom.close(dom.widen(dom.project(M, plan["head"]), self._clp_Kv))
        return torch.cat([torch.stack(ground, 1)] + [dom.pack(P)], 1) if ground else dom.pack(P)

    def _clp_subsumed(self, p, A: torch.Tensor, B: torch.Tensor, same: bool, distinct: bool = False) -> torch.Tensor:
        """Mask over A: entailed by some row of B with the same ground key (same: B is A; a
        row does not count against itself)."""
        m, _ = self.clp[p]
        if len(A) == 0 or len(B) == 0:
            return torch.zeros(len(A), dtype=torch.bool, device=self.device)
        if m:
            ka, kb = self.codec.encode([[A[:, c] for c in range(m)], [B[:, c] for c in range(m)]],
                                       self.device, rank=self._has_float(A[:, :m], B[:, :m]))
        else:
            ka = torch.zeros(len(A), dtype=I64, device=self.device)
            kb = torch.zeros(len(B), dtype=I64, device=self.device)
        if self._metal_clp and self.dom.name in ("dbm", "oct"):  # elementwise-<= entailment
            return clp.subsumed(A, B, ka, kb, m, same)
        kb, perm = torch.sort(kb)
        lo = torch.searchsorted(kb, ka)
        cnt = torch.searchsorted(kb, ka, right=True) - lo
        out = torch.zeros(len(A), dtype=torch.bool, device=self.device)
        # pairs (a, b) with the same key, in slices of A that keep the gathered payloads (two
        # rows of `width` int64 per pair) within the memory budget
        width = A.shape[1] - m
        limit = max(1 << 16, self.mem_budget // 8 // (16 * max(width, 1) + 32))
        csum = torch.cumsum(cnt, 0)
        cuts = [0]
        while cuts[-1] < len(A):
            base = int(csum[cuts[-1] - 1]) if cuts[-1] else 0
            nxt = int(torch.searchsorted(csum, torch.tensor(base + limit, device=csum.device), right=True))
            cuts.append(min(len(A), max(nxt, cuts[-1] + 1)))
        for a0, a1 in zip(cuts, cuts[1:]):
            c = cnt[a0:a1]
            total = int(c.sum())
            if total == 0:
                continue
            ia = torch.repeat_interleave(torch.arange(a0, a1, device=self.device), c, output_size=total)
            start = torch.cumsum(c, 0) - c
            ib = perm[torch.repeat_interleave(lo[a0:a1] - start, c, output_size=total)
                      + torch.arange(total, device=self.device)]
            hit = self.dom.entails(A[ia, m:], B[ib, m:])
            if same:  # not itself; of two equal constraints only the later one is entailed
                hit &= ia != ib
                if not distinct:
                    hit &= ~((ib > ia) & self.dom.entails(B[ib, m:], A[ia, m:]))
            out[ia[hit]] = True
        return out

    def _clp_insert(self, p, parts) -> torch.Tensor:
        """New constrained tuples: not entailed by a stored one or by another new one."""
        ar = self.arity[p]
        if not parts:
            return torch.empty((0, ar), dtype=I64, device=self.device)
        rows = torch.cat(parts) if len(parts) > 1 else parts[0]
        if len(rows) == 0:
            return rows
        rel = self.rels[p]
        distinct = not self._metal_clp  # on the CPU an exact dedup first is cheap; the kernel
        if distinct:                    # instead breaks ties between equal constraints itself
            rows, _ = self._dedup(rows, rank=True)
        keep = ~self._clp_subsumed(p, rows, rows, True, distinct) & ~self._clp_subsumed(p, rows, rel.rows, False)
        rows = rows[keep]
        rel.insert(rows, None, self.codec)
        # new constraints may entail stored ones (only new-vs-old is checked above): compact
        # whenever the relation doubled — the dropped ones were already propagated, and what
        # they derive is entailed by what the larger ones derive
        if len(rel) > 2 * self._clp_size.get(p, 1024):
            self._clp_compact(p)
            self._clp_size[p] = len(rel)
        return rows

    # ---------------------------------------------------------------- weighted constraints
    # A weighted relation's tuples are (ground key, table id); the tables (D^k entries) live in
    # an append-only store, so joins see one narrow column and the step gathers tables by id.
    def _w_store(self, p, tables: torch.Tensor) -> torch.Tensor:
        """Append tables; their ids (as engine ids 2t)."""
        st = self.wstore.get(p)
        n = len(tables)
        if st is not None and st.get("off"):  # (GPU tables stored with an offset: decode first)
            st = self.wstore[p] = {"buf": st["buf"][:st["n"]] - st["off"], "n": st["n"]}
        if st is None or st["n"] + n > len(st["buf"]):
            cap = max(1024, 2 * ((st["n"] if st else 0) + n))
            self._check_budget(cap, tables.shape[1])
            buf = torch.empty((cap, tables.shape[1]), dtype=I64, device=self.device)
            if st is not None and st["n"]:
                buf[:st["n"]] = st["buf"][:st["n"]]
            st = self.wstore[p] = {"buf": buf, "n": st["n"] if st else 0}
        buf, n0 = st["buf"], st["n"]
        buf[n0:n0 + n] = tables
        st["n"] = n0 + n
        return torch.arange(n0, n0 + n, device=self.device, dtype=I64) * 2

    def _w_tables(self, p, ids: torch.Tensor) -> torch.Tensor:
        """Tables by id. A store may hold every entry plus an offset `off` (GPU max tables keep
        their v + 1 encoding: decoded per read, not in a pass over all of them)."""
        st = self.wstore[p]
        t = st["buf"][ids >> 1]
        return t - st["off"] if st.get("off") else t

    def _w_keys(self, p, *row_sets):
        """Keys of weighted p's ground columns, consistent over several row sets."""
        return self._cols_keys(range(self.clp[p][0]), row_sets)

    def _cols_keys(self, g, row_sets) -> list:
        """Consistent keys of columns g over several row sets (ranked if a value may be wider
        than the key width; all 0 for no columns)."""
        if not g:
            return [torch.zeros(len(r), dtype=I64, device=self.device) for r in row_sets]
        cols = [[r[:, c] for c in g] for r in row_sets]
        return self.codec.encode(cols, self.device, rank=self._has_float(*(x for cs in cols for x in cs)))

    def _w_insert(self, p, parts) -> torch.Tensor:
        """New weighted rows: merged by key (⊕); max / min: the delta is the improved entries of
        each key's table (the stored best: sorted runs, superseded entries stay harmlessly in
        the relation, as for aggregated heads); sum: the delta is the increments."""
        m, op = self.clp[p][0], self.wclp[p]
        ar = self.arity[p]
        if not parts:
            return torch.empty((0, ar), dtype=I64, device=self.device)
        rows = torch.cat(parts) if len(parts) > 1 else parts[0]
        if len(rows) == 0:
            return torch.empty((0, ar), dtype=I64, device=self.device)
        best = self.wbest.get(p)
        old = torch.empty((0, ar), dtype=I64, device=self.device) if best is None else best
        kc, ko = self._w_keys(p, rows, old)
        uk, inv, T = weighted.merge_by_key(op, kc, rows[:, m:])
        first = torch.zeros(len(uk), dtype=I64, device=self.device).scatter_(0, inv, torch.arange(len(kc), device=self.device))
        g = rows[first, :m]
        if op == "sum":
            delta = torch.cat([g, T], 1)
            delta = delta[(T >= 0).any(1)]
        else:
            if len(ko):
                o = torch.argsort(ko)
                ks = ko[o]
                i = torch.searchsorted(ks, uk).clamp_(max=len(ks) - 1)
                found = ks[i] == uk
                cur = torch.where(found.reshape(-1, 1), old[o[i], m:], torch.full_like(T, weighted.ABSENT))
            else:
                found = torch.zeros(len(uk), dtype=torch.bool, device=self.device)
                cur = torch.full_like(T, weighted.ABSENT)
            new = weighted.combine(op, cur, T)
            changed = (new != cur) & (new >= 0)
            keep = changed.any(1)
            delta = torch.cat([g, torch.where(changed, new, weighted.ABSENT)], 1)[keep]
            upd = torch.cat([g, new], 1)[keep]
            if best is None:
                self.wbest[p] = upd
            else:  # replace the improved keys' rows
                if len(ko):
                    stale = torch.zeros(len(old), dtype=torch.bool, device=self.device)
                    stale[o[i[keep & found]]] = True
                    old = old[~stale]
                self.wbest[p] = torch.cat([old, upd])
        if len(delta):  # stored as (key, table id); the delta returned the same way
            delta = torch.cat([delta[:, :m], self._w_store(p, delta[:, m:]).reshape(-1, 1)], 1)
            self.rels[p].insert(delta, None, self.codec)
        return delta

    def _w_compact(self, p):
        """One row per key: the ⊕ of its rows."""
        rel, m, op = self.rels[p], self.clp[p][0], self.wclp[p]
        rows = rel.rows
        if len(rows):
            (k,) = self._w_keys(p, rows)
            uk, inv, T = weighted.merge_by_key(op, k, self._w_tables(p, rows[:, m]))
            first = torch.zeros(len(uk), dtype=I64, device=self.device).scatter_(0, inv, torch.arange(len(k), device=self.device))
            keep = (T >= 0).any(1)
            g, T = rows[first, :m][keep], T[keep]
            self.wstore.pop(p, None)  # (a fresh store: one table per key)
            rel.set_base(torch.cat([g, self._w_store(p, T).reshape(-1, 1)], 1), None)
        self.wbest.pop(p, None)

    def weighted_values(self, pred: str) -> dict:
        """A weighted predicate as {(ground values..., assignment...): value}."""
        m, k = self.clp[pred]
        out = {}
        d = self.symbols.decode
        g = self.dom.grid(k, "cpu").tolist()
        rows = self.rels[pred].rows
        tabs = self._w_tables(pred, rows[:, m]).cpu().tolist() if len(rows) else []
        for r, tab in zip(rows.cpu().tolist(), tabs):
            key = tuple(d(v) for v in r[:m])
            for j, v in enumerate(tab):
                if v >= 0:
                    out[key + tuple(g[j])] = d(v)
        return out

    def _clp_compact(self, p):
        """Drop stored constraints entailed by other stored ones (an antichain)."""
        rows = self.rels[p].rows  # (stored rows are distinct)
        if len(rows):
            self.rels[p].set_base(rows[~self._clp_subsumed(p, rows, rows, True, True)], None)

    def _touches_clp(self, rules) -> bool:
        """Is any of these rules constrained, or has a constrained head?"""
        return any(id(r) in self.clp_rules or r.head.pred in self.clp for r in rules)

    def constraints(self, pred: str) -> list[tuple[tuple, torch.Tensor]]:
        """A constrained predicate's tuples: (decoded ground values, canonical constraint matrix)."""
        m, k = self.clp[pred]
        rows = self.rels[pred].rows.cpu()
        d = self.symbols.decode
        Ms = self.dom.unpack(rows[:, m:], k)
        return [(tuple(d(v) for v in r[:m].tolist()), M) for r, M in zip(rows, Ms)]

    def solutions(self, pred: str, lo: int, hi: int) -> set[tuple]:
        """Every ground tuple a constrained predicate stands for, with the constrained values
        in [lo, hi] (for testing and small outputs)."""
        if pred not in self.clp:
            return self.tuples(pred)
        if pred in self.wclp:  # (ground values..., assignment..., value)
            return {k_ + (v,) for k_, v in self.weighted_values(pred).items() if all(lo <= x <= hi for x in k_[self.clp[pred][0]:])}
        m, k = self.clp[pred]
        rows = self.rels[pred].rows
        d = self.symbols.decode
        out = set()
        for r, pts in zip(rows.cpu().tolist(), self.dom.points(rows[:, m:], k, lo, hi)):
            g = tuple(d(v) for v in r[:m])
            out |= {g + p for p in pts}
        return out

    def add_facts(self, pred: str, rows):
        """Add facts to pred: tuples of ints, finite floats, strings or
        parser.Compound terms."""
        self._fed.add(pred)
        rows = list(rows)
        if not rows:
            return
        self._declare(pred, len(rows[0]))
        self._add_base(pred, self._interned(lambda: torch.tensor(
            [[self.symbols.intern(v) for v in row] for row in rows], dtype=I64)))

    def _interned(self, f):
        """f() (which interns values), after growing the integer offset for any negative
        integer it meets that the current ids cannot hold (_rebias)."""
        while True:
            try:
                return f()
            except _Rebias as r:
                self._rebias(r.value)

    def _intern(self, v) -> int:
        return self._interned(lambda: self.symbols.intern(v))

    def _add_base(self, pred: str, ids: torch.Tensor, ground: int | None = None):
        """Add a chunk of base facts: its statistics noted on the host (_note_base), the ids
        kept on the device, and pending for the next update()."""
        if pred in self._dense_facts:
            self._undense(pred)
        self._note_base(pred, ids.cpu(), ground)
        ids = ids.to(self.device)
        self.base.setdefault(pred, []).append(ids)
        self._pending.setdefault(pred, []).append(ids)

    def add_constrained(self, pred: str, rows):
        """Constrained base facts: rows of (ground values, bounds), each bound ([a_1..a_k], c)
        meaning a_1·Y_1 + ... + a_k·Y_k <= c over the predicate's constrained arguments (the
        format constraint_bounds and library(gpu) use). An unsatisfiable row adds nothing."""
        if pred not in self.clp:
            raise ValueError(f"{pred} is not a constrained predicate of this program")
        m, k = self.clp[pred]
        dom, out = self.dom, []
        for ground, bounds in rows:
            M = dom.unconstrained(1, k, torch.device("cpu"))
            for coeffs, c in bounds:
                cf = {i + 1: int(a) for i, a in enumerate(coeffs) if a}
                if not dom.accepts(cf, "<="):
                    raise ValueError(f"{pred}: {list(coeffs)}·Y <= {c} is not a {dom.title} constraint")
                if cf:
                    M = dom.add(M, cf, torch.tensor([-int(c)], dtype=I64), "<=")
                elif c < 0:
                    M = M[:0]
                self._fact_K = max(self._fact_K, abs(int(c)))
            M = dom.close(M)
            if len(M) and not bool(dom.empty(M)[0]):
                g = self._interned(lambda: torch.tensor([[self.symbols.intern(v) for v in ground]], dtype=I64)).reshape(1, m)
                out.append(torch.cat([g, dom.pack(M)], 1))
        if not out:
            return
        ids = torch.cat(out)
        self._declare(pred, ids.shape[1])
        self._add_base(pred, ids, ground=m)

    def add_ints(self, pred: str, array):
        """Fast path: an [n, k] array of integers (numpy or torch)."""
        self._fed.add(pred)
        t = torch.as_tensor(array, dtype=I64)
        if t.ndim == 1:
            t = t[:, None]
        self._declare(pred, t.shape[1])
        self._add_base(pred, self._int_column_ids(t))

    def _int_column_ids(self, t: torch.Tensor) -> torch.Tensor:
        """Ids of integer values (a tensor), the offset grown first if a value needs it."""
        if len(t) and t.numel():
            lo, hi = int(t.min()), int(t.max())
            if lo < INT_MIN or hi >= INT_LIMIT:
                raise ValueError("integers must be -2^61 <= n < 2^61")
            if lo < -self.symbols.off:
                self._rebias(lo)
        return (t + self.symbols.off) * 2

    def _note_base(self, pred: str, ids: torch.Tensor, ground: int | None = None, stats=None):
        """Statistics of a chunk of facts, taken on the CPU before it moves to the device (a run
        then needs no device reads to size keys): per column, may it hold floats, its largest
        non-float id, its largest id; and the largest integer value. Only the first `ground`
        columns hold ids (the others: a constraint's payload, raw integers, never keyed)."""
        self._fact_counter += 1
        self._fact_version[pred] = self._fact_counter
        self._kb_dirty.add(pred)
        self._quick_dirty.add(pred)
        self._fl_dirty.add(pred)
        w = ids.shape[1]
        g = ids[:, :w if ground is None else ground]
        if stats is not None:   # (a Rust relation's, from Rust: CoreRel.stats - arrays, no tensors made)
            st = (np.array(stats[0], dtype=bool), np.array(stats[1], dtype=np.int64),
                  np.array(stats[2], dtype=np.int64), stats[3])
        elif len(g) == 0 or g.shape[1] == 0:
            st = (torch.zeros(g.shape[1], dtype=torch.bool), torch.full((g.shape[1],), -1, dtype=I64),
                  torch.full((g.shape[1],), -1, dtype=I64), 0)
        else:
            isf = is_float_id(g)
            ints = g[(g & 1) == 0]
            st = (isf.any(0), torch.where(isf, -1, g).amax(0), g.amax(0), (int(ints.max()) >> 1) - self.symbols.off if len(ints) else 0)
        if g.shape[1] < w:  # (payload columns: no floats, no ids)
            pad = w - g.shape[1]
            st = (torch.cat([st[0], torch.zeros(pad, dtype=torch.bool)]),
                  torch.cat([st[1], torch.full((pad,), -1, dtype=I64)]),
                  torch.cat([st[2], torch.full((pad,), -1, dtype=I64)]), st[3])
        # small chunks from the host keep a host copy: deduplicated there, with no device reads
        # (facts carried on the device have none)
        host = ids if len(ids) <= BASE_HOST_ROWS and ids.device.type == "cpu" else None
        self._base_stats.setdefault(pred, []).append(st + (host,))

    # ---------------------------------------------------------------- results
    def size(self, pred: str) -> int:
        """The number of pred's tuples (0 if it has none)."""
        return len(self.rels[pred]) if pred in self.rels else 0

    def tensor(self, pred: str) -> torch.Tensor:
        """pred's tuples as an [n, arity] id tensor (on the engine's device)."""
        return self.rels[pred].rows

    # ---------------------------------------------------------------- columns (bindings)
    # Facts and answers as columns of numbers - numpy arrays, typically views of a host
    # program's own memory (bindings/: C and C++) - converted to ids and back a column at a
    # time, vectorized: an integer v is 2v (non-negative, as everywhere in pdl), a float the
    # id of its float32 value (signed).
    def _ids_of(self, col) -> torch.Tensor:
        """Ids of a numpy column (bools, integers or finite floats)."""
        a = np.asarray(col)
        if a.dtype.kind == "b":
            a = a.astype(np.int64)
        if a.dtype.kind in "iu":
            return self._int_column_ids(torch.from_numpy(a.astype(np.int64)))
        if a.dtype.kind == "f":
            f = a.astype(np.float32)
            if len(f) and not np.isfinite(f).all():
                raise ValueError("only finite floats are supported")
            return torch.from_numpy(f32_keys(f) * 4 + 3)
        raise TypeError(f"unsupported column type {a.dtype}")

    def _column_ids(self, pred, cols) -> torch.Tensor:
        """An [n, k] id tensor of k equal-length columns (on the host)."""
        if not cols:
            raise ValueError(f"{pred}: no columns")
        ids = [self._ids_of(c) for c in cols]
        n = len(ids[0])
        if any(len(c) != n for c in ids):
            raise ValueError(f"{pred}: columns of different lengths")
        return torch.stack(ids, 1) if n else torch.empty((0, len(cols)), dtype=I64)

    def set_facts(self, pred: str, rows, arity: int | None = None):
        """Replace the facts of pred by these rows (tuples of symbols, integers, floats,
        terms: as add_facts). The next run() starts from them, and recomputes only what
        depends on facts that changed (a game's per-tick state: set, run, read). arity: for
        an empty list of rows of a predicate the program does not use."""
        rows = [tuple(r) for r in rows]
        k = len(rows[0]) if rows else self.arity.get(pred, arity)
        pred = self._split_name(pred, k)
        self._fed.add(pred)
        if k is None:
            raise ValueError(f"{pred}: no rows, and the program does not use it: give its arity")
        ids = self._interned(lambda: torch.tensor([[self.symbols.intern(v) for v in row] for row in rows], dtype=I64)) \
            if rows else torch.empty((0, k), dtype=I64)
        self._replace_facts(pred, ids)

    def _split_name(self, pred: str, k: int | None) -> str:
        """A name the program uses with several arities is one predicate per arity (name/arity,
        parser.by_arity): facts given by the bare name go to the one of their arity."""
        if pred not in self.arity and k is not None and f"{pred}/{k}" in self.arity:
            return f"{pred}/{k}"
        return pred

    def set_from(self, pred: str, other: "Engine", src: str):
        """Replace the facts of pred by the rows of other's relation src (another engine, its
        ids its own): numbers moved over by arithmetic, symbols and terms decoded and interned
        once per distinct value - no Python tuple per row (a view and a program beside it)."""
        if src in other.clp or pred in self.clp:   # (constrained rows: as tuples)
            return self.set_facts(pred, list(other.tuples(src)), arity=other.arity.get(src))
        k = other.arity.get(src, self.arity.get(pred))
        pred = self._split_name(pred, k)
        if self.device.type == "cpu" and other.device.type == "cpu" and src in other.rels and self._set_from_core(pred, other, src, k):
            return
        rows = other.rels[src].rows.cpu() if src in other.rels else torch.empty((0, k), dtype=I64)
        if not len(rows):
            return self.set_facts(pred, [], arity=k)
        self._fed.add(pred)
        ints, floats = (rows & 1) == 0, (rows & 3) == 3
        sym = ~(ints | floats)
        out = rows.clone()
        if sym.any():   # (symbols and terms first: interning may grow the integer offset)
            u, inv = torch.unique(rows[sym], return_inverse=True)
            mapped = torch.tensor([self._intern(other.symbols.decode(i)) for i in u.tolist()], dtype=I64)
            out[sym] = mapped[inv]
        if ints.any():
            vals = (rows[ints] >> 1) - other.symbols.off
            lo = int(vals.min())
            if lo < -self.symbols.off:
                self._rebias(lo)
            out[ints] = 2 * (vals + self.symbols.off)
        self._replace_facts(pred, out)

    def _set_from_core(self, pred, other, src, k) -> bool:
        """set_from in Rust (pdl_core.translate): other's relation src in this engine's ids - the
        integers by arithmetic, strings and terms by a map kept per pair of symbol tables (each
        met once) - and pred's facts that Rust relation, viewed. False: not here (no Rust core)."""
        from . import core
        if not core.available() or not hasattr(core._rs, "translate"):
            return False
        rel = other.rels[src]
        h = rel.core
        if h is None:
            if not len(rel):
                return False
            h = core._rs.CoreRel(k, np.ascontiguousarray(rel.rows.cpu().numpy()))
        maps = self.__dict__.setdefault("_id_maps", {})
        got = maps.get(id(other.symbols))
        if got is None or got[0] is not other.symbols:
            got = maps[id(other.symbols)] = (other.symbols, core._rs.IdMap())
        m = got[1]
        for _ in range(8):
            out, missing, low = core._rs.translate(h, other.symbols.off, self.symbols.off, m)
            if out is not None:
                self._fed.add(pred)
                self._replace_facts_core(pred, out, check=True, floats=frozenset(other.float_cols.get(src, ())))
                return True
            if missing:   # (strings and terms first: interning may grow the integer offset)
                m.add(missing, [self._intern(other.symbols.decode(i)) for i in missing])
            elif low is not None:
                self._rebias(low)
        return False

    def set_columns(self, pred: str, cols):
        """Replace the facts of pred by these columns (numpy arrays of equal length). The
        next run() starts from them (a host program's per-frame state: set, run, read)."""
        self._replace_facts(pred, self._column_ids(pred, cols))

    def set_table(self, pred: str, values, lo=None):
        """Replace the facts of pred by a dense array: pred(I1, ..., Ik, V) for every cell of a
        k-dimensional array (numpy or torch) of floats (kept as float32) or integers, Ij from
        lo[j] (default 0) up. The facts stay that array - a dense.Table, read as it is by the
        dense path (sum-products, maps: a network's weights) - and become rows only if a rule
        reads them as rows. No row of ids, no sorting: a model of 10^8 weights loads in the time
        it takes to read it."""
        t = torch.from_numpy(np.ascontiguousarray(values)) if isinstance(values, np.ndarray) else torch.as_tensor(values)
        if t.dim() == 0 or t.numel() == 0:
            raise ValueError(f"{pred}: a table needs at least one dimension and one cell")
        fl = t.is_floating_point()
        if not fl and t.dtype == torch.bool:
            raise TypeError(f"{pred}: a table holds numbers")
        t = t.to(torch.float32) if fl else t.to(I64)
        if fl and not bool(torch.isfinite(t).all()):
            raise ValueError("only finite floats are supported")
        k = t.dim()
        lo = tuple(int(x) for x in (lo if lo is not None else (0,) * k))
        if len(lo) != k:
            raise ValueError(f"{pred}: {k} dimensions, {len(lo)} first keys")
        # its corners stand for it among the base facts: the facts' statistics (float columns,
        # widths, the integer offset) are theirs; _base_relation gives the table itself
        flat = t.reshape(-1)
        cols = [np.array([a, a + n - 1], np.int64) for a, n in zip(lo, t.shape)]
        cols.append(np.array([float(flat.min()), float(flat.max())], np.float32) if fl else
                    np.array([int(flat.min()), int(flat.max())], np.int64))
        self._fed.add(pred)
        ids = self._interned(lambda: self._column_ids(pred, cols))
        self._dense_counter = getattr(self, "_dense_counter", 0) + 1
        self._replace_facts(pred, ids, check=False, version=("table", self._dense_counter))
        self._dense_facts[pred] = (t, lo, {})

    def _dense_fact_table(self, p):
        """The Table of p's facts given by set_table (None: they are rows), on the device."""
        got = self._dense_facts.get(p)
        if got is None or len(self.base.get(p, ())) != 1:
            return None
        t, lo, made = got
        key = (str(self.device), self.symbols.off)
        if key not in made:
            made.clear()
            off = self.symbols.off
            doms = [dense.Dom(2 * (a + off), n) for a, n in zip(lo, t.shape)]
            made[key] = dense.Table(t.dim() + 1, list(range(t.dim())), doms,
                                    {t.dim(): (t.to(self.device), "f" if t.is_floating_point() else "i")}, None, off)
        return made[key]

    def _undense(self, pred: str):
        """pred's array facts (set_table) made rows, for facts added to them."""
        tb = self._dense_fact_table(pred)
        self._dense_facts.pop(pred, None)
        if tb is not None:
            rows = tb.to(torch.device("cpu")).rows()
            self.base[pred], self._base_stats[pred] = [], []
            self._kb_dirty.add(pred)
            self._fl_dirty.add(pred)
            self._quick_dirty.add(pred)
            self._note_base(pred, rows)
            self.base[pred] = [rows.to(self.device)]

    def carry(self, moves: dict, volatile: bool = True):
        """Replace facts by derived relations, {pred: source}: pred's facts become source's
        rows as they are (ids, on the device: nothing is decoded). A simulation's next state
        becomes its state - step(S, ...) :- state(S, ...) rules, run(), carry({"state":
        "step"}), run() again. volatile: the state moves on and never comes back (a simulation:
        no earlier results are kept for it); False: it may (a page's settings)."""
        new, tabled = {}, set()
        for p, q in moves.items():
            t = self.rels[q].dense if q in self.rels and self.dense_stencils else None
            corners = self._table_corners(p, t) if t is not None else None
            if corners is not None:   # (a table - a simulation's grid: its corners stand for it among the
                new[p] = corners      # facts, as set_table's do; the next run reads the table, no rows made)
                tabled.add(p)
            else:
                new[p] = self.rels[q].rows if q in self.rels else \
                    torch.empty((0, self.arity.get(q, self.arity.get(p, 1))), dtype=I64, device=self.device)
        for p, ids in new.items():
            if p not in tabled and p in self._carried_rows and (p in self._volatile) == volatile and \
                    self._same_carried(p, ids):
                continue   # (a state that stayed as it was - a game's gold on a step: its version too,
                           # so what reads only such states is not run again)
            h = self.rels[moves[p]].core if p not in tabled and moves[p] in self.rels else None
            if h is not None and len(h) and self.device.type == "cpu" and p not in self.clp:
                # (a Rust stratum's relation: its rows a set already, viewed not copied, their statistics
                # read in Rust - and the next run's relation of these facts is that relation itself)
                self._replace_facts_core(p, h, volatile=volatile, floats=self.float_cols.get(moves[p], ()))
            else:
                self._replace_facts(p, ids, check=False, volatile=volatile)
            self._carried_rows.add(p)
            q = moves[p]
            t = self.rels[q].dense if q in self.rels else None
            if t is not None:   # (the facts' relation starts with the source's table: not made again)
                self._carried_tables[p] = (t, self.base[p][0] if self.base.get(p) else None)
            else:
                self._carried_tables.pop(p, None)

    def steps(self, moves: dict, n: int = 1) -> int:
        """n steps of a simulation: carry(moves), then run(), n times - the state moving on (a
        game's monsters, its clock). Where it can, the loop runs in Rust (Engine._rust_steps):
        each step there moves the states and evaluates the strata reading them, and only the end
        comes back here. Detected each call, nothing declared: the states moved are Rust's own
        relations, every stratum they reach runs in Rust, and nothing else changed since the last
        run; a step that needs the engine ends the batch, and the rest are taken here."""
        k = 0
        rust = True
        while k < n:
            if k and rust:   # (a first step here: the relations Rust then carries are made by it)
                got = self._rust_steps(moves, n - k)
                if got is None:   # (the loop cannot be Rust's: the rest here)
                    rust = False
                elif got:
                    k += got
                    continue
            # (a step here: the first, or one Rust stopped before - keys to widen, a larger
            # integer offset, a stratum of the engine's - after which Rust may take the loop again)
            self.carry(moves)
            self.run()
            k += 1
        return n

    def _rust_steps(self, moves: dict, n: int):
        """Up to n steps of Engine.steps in the Rust loop (CoreProgram.steps): the steps taken (0:
        the next step needs the engine), or None (the loop is not Rust's: moved states not Rust
        relations, wanted predicates, ...)."""
        from . import core
        m = self.__dict__.get("_core_prog")
        cache = self._run_cache
        last = self.__dict__.get("_steps_from")
        if m is None or m[1] is None or cache is None or last is None or last[1] is not m[2] or not last[2] \
                or last[0] != self._fact_counter or "seen" not in cache or "end" not in cache:
            return None   # (no Rust loop, or facts changed since the run it would go on from)
        P, plan = m[1], m[2]
        end = cache["end"]
        if end[1] is not plan or end[2] is not None or self.device.type != "cpu":
            return None   # (wanted predicates: their strata the engine's to choose - not here)
        idx = P[5]
        idb = self._later_memo[3] if self.__dict__.get("_later_memo") else {r.head.pred for r in self.rules}
        pairs = []
        for p, q in moves.items():
            rel = self.rels.get(q)
            if p == q or p in idb or p in self.clp or q not in idx or p not in idx or rel is None or rel.core is None \
                    or self.arity.get(p) != self.arity.get(q) or self.rels.get(p) is not None and self.rels[p].dense is not None:
                return None
            pairs.append((idx[p], idx[q]))
        prog, ar = P[0], P[1]
        cap = self.max_iterations if self._max_iterations_given or self.max_iterations is None \
            else 100 * self.max_iterations

        def base_of(name):   # (an own predicate's facts: their Rust relation, viewed - made once a version)
            core.flush_terms(self)
            h = self._facts_core(name)
            if h is None:
                rel = self._base_relation(name)
                return core._np(rel.rows, self.arity[name]) if len(rel) else None
            return h.view() if len(h) else None

        def rel_of(name):
            core.flush_terms(self)
            r = core.rel_for(self, name, ar[name])
            core.sync_terms(self)
            return r
        d = self.deadline
        terms = core.sync_terms(self)
        try:
            done, events, states = prog.steps(pairs, n, self.symbols.off, cap, None if d is None else d - time.perf_counter(),
                                              self.SMALL_FIRST_ROWS, self.codec.B, rel_of, base_of, terms)
        except BaseException:
            core.flush_terms(self)
            prog.reset()
            raise
        core.flush_terms(self)
        if not done:
            return 0
        # (the end as the engine has it: the states' facts - those Rust relations themselves - and the
        # strata's relations; what the next run compares with, as if it had run each step)
        off = self.symbols.off
        for p, h in states:
            q = moves[p]
            self._replace_facts_core(p, h, volatile=True, floats=self.float_cols.get(q, ()))
            self._carried_rows.add(p)
            rel = Relation(p, self.arity[p], self.device)
            rel.wide = self.wide_cols.get(p, frozenset())
            rel.set_core(h, self.device)
            self.rels[p] = rel
            cache["base"][p] = (self._fact_version[p], rel)
        seen = cache["seen"]
        R = _Run(plan, cache, None, seen[3], set(), set(seen[3]), self._later_memo[4])
        self.stats = _Stats()
        self.core_strata = 0
        self._apply_core(events, R)
        cache["seen"] = (dict(self._fact_version), set(self._volatile), seen[2], frozenset(R.valid))
        cache["end"] = (dict(self.rels), plan, None, len(self.arity))
        self._steps_from = (self._fact_counter, plan, True)
        if prog.stale:   # (a stratum deferred to the end the engine must evaluate: a run in full)
            prog.reset()
            self._run_cache = None
            self.run()
        return done

    def _table_corners(self, p, t):
        """Two rows standing for a table among p's facts (their statistics the table's: its keys'
        ranges, its values' kinds and range), on the host; None: it cannot be carried as itself
        (a key no range, or not one value a column per non-key)."""
        if not t._ranged() or t.arity != self.arity.get(p, t.arity) or len(t.vals) + len(t.keys) != t.arity \
                or any(d.n == 0 for d in t.doms):
            return None
        out = torch.zeros((2, t.arity), dtype=I64)
        for c, d in zip(t.keys, t.doms):
            out[0, c], out[1, c] = d.lo, d.lo + 2 * (d.n - 1)
        for c, (v, kind) in t.vals.items():
            if kind == "f":   # (floats: any two - a float column is never packed into keys; no read)
                out[:, c] = ids_of_float(torch.zeros(2, dtype=torch.float32))
            else:   # (integers: their range - key widths depend on it)
                x = v[t.full_mask()] if t.mask is not None else v.reshape(-1)
                lo, hi = (fetch([torch.stack([x.min(), x.max()])])[0].tolist() if len(x) else (0, 0))
                out[0, c], out[1, c] = 2 * (int(lo) + self.symbols.off), 2 * (int(hi) + self.symbols.off)
        return out   # (on the host: their statistics noted with no read; _replace_facts moves them)

    def _same_carried(self, pred: str, ids: torch.Tensor) -> bool:
        """Are the rows carried into pred (on the host: a GPU's would cost a read each step) the
        rows it has now?"""
        if ids.device.type != "cpu":
            return False
        old = self.base.get(pred)
        if not old:
            return len(ids) == 0 and pred in self._fact_version
        return len(old) == 1 and old[0].device.type == "cpu" and old[0].shape == ids.shape and bool(torch.equal(old[0], ids))

    def _replace_facts(self, pred: str, ids: torch.Tensor, check: bool = True, volatile: bool = False,
                       version=None, stats=None):
        """Make ids pred's facts (check: the same facts again change nothing)."""
        self._declare(pred, ids.shape[1])
        if check and self._same_facts(pred, ids):   # (the same facts again: nothing changes, nothing reruns)
            return
        self._carried_tables.pop(pred, None)
        self._dense_facts.pop(pred, None)
        self._carried_rows.discard(pred)
        self.base.pop(pred, None)
        self._base_stats.pop(pred, None)
        self._pending.pop(pred, None)
        self._replaced = True   # (update() is insert-only: it runs in full after a replacement)
        if len(ids):
            self._note_base(pred, ids, stats=stats)
            self.base[pred] = [ids.to(self.device)]
        else:   # (no facts now: a new version all the same - _note_base gives one only to rows; else
            # the run cache's base relation of the old facts, under the old version, came back:
            # Vaults' last monster on a level, slain, alive again the next turn)
            self._fact_counter += 1
            self._fact_version[pred] = self._fact_counter
            self._kb_dirty.add(pred)
            self._fl_dirty.add(pred)
            self._quick_dirty.add(pred)
        # (by content: the same rows again - a slider back where it was - are the same version, so
        # the strata that read them can take a result they kept for it: _run's alternatives)
        if volatile:
            self._volatile.add(pred)
            return
        self._volatile.discard(pred)
        if version is not None:   # (the caller's content version: a fingerprint it has made already)
            self._fact_version[pred] = version
            return
        import hashlib
        h = ids.cpu().contiguous()
        self._fact_version[pred] = ("rows", tuple(h.shape), hashlib.blake2b(h.numpy().tobytes(), digest_size=16).digest())

    def _replace_facts_core(self, pred: str, h, volatile: bool = False, version=None, floats=None, check: bool = False):
        """Make a Rust relation (pdl_core.CoreRel) pred's facts: its rows viewed, not copied, their
        statistics read in Rust, and the next run's relation of these facts that relation itself
        (_base_relation) - a carried state, a page's next state. floats: the columns it holds as
        floats (a Rust stratum's float columns; None: none may - else the rows are the engine's)."""
        if check and self._same_facts(pred, torch.from_numpy(h.view())):
            return   # (the same facts again: nothing changes, nothing reruns)
        self._replace_facts(pred, torch.from_numpy(h.view()), check=False, volatile=volatile, version=version,
                            stats=h.stats(self.symbols.off))
        if floats is None and self.float_cols.get(pred):
            self._core_base.pop(pred, None)   # (floats a column may hold as integers: floatified the usual way)
            return
        self._core_base[pred] = (h, self._fact_version[pred], frozenset(floats or ()))

    def _same_facts(self, pred: str, ids: torch.Tensor) -> bool:
        """Are these exactly pred's current facts (same rows, same order)?"""
        old = self.base.get(pred)
        if not old:
            return len(ids) == 0 and pred in self.arity and pred not in self.base and \
                pred in self._fact_version
        if len(old) != 1 or old[0].shape != ids.shape:
            return False
        stats = self._base_stats.get(pred)
        host = stats[0][4] if stats and len(stats) == 1 else None
        return bool(torch.equal(host, ids)) if host is not None else bool(torch.equal(old[0].cpu(), ids))

    def add_columns(self, pred: str, cols):
        """Add facts to pred from columns (as add_facts, without a Python tuple per row)."""
        self._fed.add(pred)
        ids = self._column_ids(pred, cols)
        self._declare(pred, ids.shape[1])
        if len(ids):
            self._add_base(pred, ids)

    def columns(self, pred: str) -> list:
        """The answers of pred as numpy columns: int64 for integer columns, float64 for
        float columns, the raw id (int64) for symbols and terms (Engine.symbols.decode reads
        them)."""
        if pred not in self.rels:
            return [np.empty(0, np.int64) for _ in range(self.arity.get(pred, 0))]
        return self.columns_of(self.rels[pred].rows)

    def columns_of(self, rows) -> list:
        """Rows of ids (a tensor: some of a relation's) as columns, as columns() gives them."""
        rows = rows.cpu().numpy()
        out = []
        for c in range(rows.shape[1]):
            col = rows[:, c]
            ints, floats = col & 1 == 0, col & 3 == 3
            as_float = f32_of_keys(col >> 2).astype(np.float64)
            off = self.symbols.off
            if ints.all():
                out.append((col >> 1) - off)
            elif floats.all():
                out.append(as_float)
            elif (ints | floats).all():   # (integers and floats: numbers)
                out.append(np.where(ints, ((col >> 1) - off).astype(np.float64), as_float))
            else:                         # (symbols, terms: their ids)
                out.append(col)
        return out

    def tuples(self, pred: str) -> set[tuple]:
        """pred's tuples, decoded (a set of tuples of constants)."""
        if pred not in self.rels:
            return set()
        d = self.symbols.decode
        return {tuple(d(v) for v in row) for row in self.rels[pred].rows.cpu().tolist()}

    # ---------------------------------------------------------------- set ops
    def _has_float(self, *tensors) -> bool:
        """Does any of these id tensors hold a value wider than the key width (a float, a large
        count)? Only checked if the program has wide columns, and not in a stratum that has
        none (see _narrow_stratum); then keys use dense ranking."""
        if not (self.wide_cols or self.has_floats) or self._narrow:
            return False
        B = self.codec.B
        ts = [t.reshape(-1) for t in tensors if t.numel()]
        if not ts:
            return False
        # (one device read; negative ids mark failed / masked-out rows: never wide)
        return bool((((torch.cat(ts) if len(ts) > 1 else ts[0]) >> B) > 0).any())

    def _dedup(self, rows: torch.Tensor, rank: bool | None = None, device=None, presorted: bool = False):
        """Unique rows (sorted by key) and their packed keys (None if not packable). presorted:
        rows likely unique and in key order already (a relation's, carried): if so (checked),
        not sorted again - ranking a float column's values is most of the cost."""
        device = device or self.device
        if len(rows) == 0:
            return rows, (torch.empty(0, dtype=I64, device=device) if self.codec.fits(rows.shape[1]) else None)
        wide = self._has_float(rows) if rank is None else rank
        if presorted and self.memo and _strictly_sorted(rows):
            fits = self.codec.fits(rows.shape[1]) and not wide
            return rows, (self.codec.encode([list(rows.T)], device)[0] if fits else None)
        (key,) = self.codec.encode([list(rows.T)], device, rank=wide)
        key, perm = torch.sort(key)
        first = _first_of_runs(key)
        rows = rows[perm[first]]
        return rows, (key[first] if self.codec.fits(rows.shape[1]) and not wide else None)

    @staticmethod
    def _member(keys: torch.Tensor, runs: list[torch.Tensor]) -> torch.Tensor:
        """Boolean mask: which keys occur in any of the sorted key runs."""
        found = torch.zeros(len(keys), dtype=torch.bool, device=keys.device)
        for k in runs:
            if len(k):
                pos = torch.searchsorted(k, keys).clamp_(max=len(k) - 1)
                found |= k[pos] == keys
        return found

    def _minus(self, rows, keys, rel: Relation):
        """rows (unique, sorted, with packed keys) minus the contents of rel."""
        if len(rows) == 0 or len(rel) == 0:
            return rows, keys
        runs = rel.full_keys(self.codec) if keys is not None else None
        if runs is None and keys is None and not self._has_float(rows) and rel.own_widths() is not None:
            mine = rel.own_pack(list(range(rel.arity)), list(rows.T))
            keep = ~self._member(mine, rel.own_keys())
            return rows[keep], None
        if runs is None:
            keys_n, keys_f = self.codec.encode([list(rows.T), list(rel.rows.T)], self.device,
                                               rank=bool(rel.wide) or self._has_float(rows))
            keep = ~self._member(keys_n, [torch.sort(keys_f).values])
        else:
            keep = ~self._member(keys, runs)
        return rows[keep], (keys[keep] if keys is not None else None)

    # ---------------------------------------------------------------- rule evaluation
    def _scan(self, rel_rows: torch.Tensor, atom: Atom, needed: set[str]):
        """(binding, rows, live): the atom's variables over the rows, and the mask of the rows
        that match its constants / repeated variables (None: all; not compacted, see live)."""
        mask = None

        def conj(m):
            nonlocal mask
            mask = m if mask is None else mask & m

        seen: dict[str, int] = {}
        for pos, t in enumerate(atom.args):
            if isinstance(t, Const):
                conj(rel_rows[:, pos] == self.symbols.intern(t.value))
            elif t.name in seen:
                conj(rel_rows[:, pos] == rel_rows[:, seen[t.name]])
            else:
                seen[t.name] = pos
        return {v: rel_rows[:, p] for v, p in seen.items() if v in needed}, len(rel_rows), mask

    def _key_positions(self, atom: Atom, bound: dict, wildcard_anon=False):
        """How a join of atom keys on what is bound: (key positions, the left side's key column
        per position - ("const", id) or ("var", name) -, new variable -> position, equality
        checks between positions of a repeated new variable). wildcard_anon: anonymous
        variables are neither keys nor new (a negated atom)."""
        keypos, leftcols, newvars, eqchecks = [], [], {}, []
        for pos, t in enumerate(atom.args):
            if isinstance(t, Const):
                keypos.append(pos)
                leftcols.append(("const", self.symbols.intern(t.value)))
            elif t.name in bound:
                keypos.append(pos)
                leftcols.append(("var", t.name))
            elif wildcard_anon and t.name.startswith("_#"):
                continue
            elif t.name in newvars:
                eqchecks.append((pos, newvars[t.name]))
            else:
                newvars[t.name] = pos
        return tuple(keypos), leftcols, newvars, eqchecks

    def _probe(self, rel, keypos, leftcols, binding, n):
        """Per run of rel: (lo, cnt, rows-in-index-order) — for each left row, the matching
        rows are rows[lo : lo + cnt]. `rel` is a Relation or a plain row tensor (a delta)."""
        dev = self.device
        lcols = [torch.full((n,), v, dtype=I64, device=dev) if kind == "const" else binding[v]
                 for kind, v in leftcols]
        if not keypos:
            chunks = [r.rows for r in rel.runs] if isinstance(rel, Relation) else [rel]
            return [(torch.zeros(n, dtype=I64, device=dev), torch.full((n,), len(c), dtype=I64, device=dev), c)
                    for c in chunks if len(c)]
        parts = None
        if self.codec.fits(len(keypos)) and isinstance(rel, Relation) and not self._has_float(*lcols):
            parts = rel.index(keypos, self.codec)  # None if a key column may hold floats
            lkeys = self.codec.pack(lcols) if parts is not None else None
        elif isinstance(rel, Relation) and not self._has_float(*lcols):
            parts = rel.own_index(tuple(keypos))
            if parts is not None:
                lkeys = rel.own_pack(list(keypos), lcols)
        if parts is None:
            rows = rel.rows if isinstance(rel, Relation) else rel
            rcols = [rows[:, c] for c in keypos]
            lkeys, rk = self.codec.encode([lcols, rcols], dev, rank=self._has_float(*lcols, *rcols))
            rk, perm = torch.sort(rk, stable=True)
            parts = [(rk, rows[perm])]
        out = []
        for rkeys, rrows in parts:
            lo = torch.searchsorted(rkeys, lkeys)
            out.append((lo, torch.searchsorted(rkeys, lkeys, right=True) - lo, rrows))
        return out

    def _plan_steps_g(self, binding, n, cands: list, live=None):
        """Probe several candidate joins (relation, atom); per candidate (exact output size,
        probe data). Their sizes are read back to the host together (one batched read). Rows
        not in `live` (if given) match nothing."""
        pre, counts = [], []
        for rel, atom in cands:
            keypos, leftcols, newvars, eqchecks = self._key_positions(atom, binding)
            parts = self._probe(rel, keypos, leftcols, binding, n)
            if live is not None:
                parts = [(lo, torch.where(live, cnt, 0), rrows) for lo, cnt, rrows in parts]
            hit = None
            if parts and not newvars:
                hit = parts[0][1] > 0
                for _, cnt, _ in parts[1:]:
                    hit |= cnt > 0
                cs = [hit.sum()]
            else:
                cs = [cnt.sum() for _, cnt, _ in parts]
            pre.append((keypos, newvars, eqchecks, parts, hit, len(counts), len(cs)))
            counts += cs
        flat = (yield [torch.stack(counts)])[0].tolist() if counts else []
        out = []
        for keypos, newvars, eqchecks, parts, hit, at, k in pre:
            sizes = flat[at:at + k]
            if not parts:
                out.append((0, (keypos, newvars, eqchecks, [])))
            elif hit is not None:
                out.append((sizes[0], (keypos, newvars, eqchecks, parts, hit)))
            else:
                out.append((sum(sizes), (keypos, newvars, eqchecks,
                                         [(lo, cnt, rrows, sz) for (lo, cnt, rrows), sz in zip(parts, sizes)])))
        return out

    def _check_budget(self, rows, cols):
        """MemoryError if rows x cols int64 values would exceed mem_budget."""
        if rows * max(cols, 1) * 8 > self.mem_budget:
            raise MemoryError(f"join would materialize {rows:,} rows x {cols} columns "
                              f"(> budget {self.mem_budget / 2**30:.1f} GiB)")

    def _join(self, binding, n, size, planned, needed: set[str]):
        """Join with a planned step (its exact size known): (binding, rows, live). No device
        read: rows that fail a repeated variable of the atom are only masked out (live)."""
        keypos, newvars, eqchecks, parts = planned[:4]
        if not parts:
            return {v: c[:0] for v, c in binding.items() if v in needed}, 0, None
        if not newvars:  # semi-join: only existence matters (size: the rows that have a match)
            idx = compact(planned[4], size)
            return {v: c[idx] for v, c in binding.items() if v in needed}, size, None
        total = sum(p[3] for p in parts)
        self._check_budget(total, len(needed) + parts[0][2].shape[1])
        dev = self.device
        pieces = []
        for lo, cnt, rrows, size in parts:  # expand against each run, then concatenate
            if size == 0:
                continue
            if not keypos and size == n * len(rrows):
                # a cross product (every row with every row of the run): repeated blocks, no
                # index arithmetic (Life: the live cells with the 8 neighbour offsets)
                m = len(rrows)
                out = {v: c.repeat_interleave(m) for v, c in binding.items() if v in needed}
                right = rrows.repeat(n, 1)
            else:
                start = torch.cumsum(cnt, 0) - cnt
                li = torch.repeat_interleave(torch.arange(n, device=dev), cnt, output_size=size)
                ri = torch.repeat_interleave(lo - start, cnt, output_size=size) + torch.arange(size, device=dev)
                out = {v: c[li] for v, c in binding.items() if v in needed}
                right = rrows[ri]
            for v, p in newvars.items():
                if v in needed:
                    out[v] = right[:, p]
            keep = None
            if eqchecks:
                keep = torch.ones(size, dtype=torch.bool, device=dev)
                for a, b in eqchecks:
                    keep &= right[:, a] == right[:, b]
            pieces.append((out, size, keep))
        if not pieces:
            return {v: c[:0] for v, c in binding.items() if v in needed}, 0, None
        live = torch.cat([k for _, _, k in pieces]) if eqchecks else None
        if len(pieces) == 1:
            return pieces[0][0], pieces[0][1], live
        return ({v: torch.cat([p[0][v] for p in pieces]) for v in pieces[0][0]},
                sum(p[1] for p in pieces), live)

    def _antijoin(self, binding, n, rel: Relation, atom: Atom):
        """The mask of the rows with no match in rel (None: all), for a negated atom."""
        keypos, leftcols, newvars, _ = self._key_positions(atom, binding, wildcard_anon=True)
        assert not newvars, f"unsafe negation {atom}"
        if len(rel) == 0:
            return None
        keep = None
        for _, cnt, _ in self._probe(rel, keypos, leftcols, binding, n):
            keep = cnt == 0 if keep is None else keep & (cnt == 0)
        return keep

    def _value_g(self, t, binding, n, insert: bool = True, live=None):
        """_value, with the host reads of compound terms batched (a generator). Compound
        terms are made only for the rows in `live` (if given); the others get -1."""
        if isinstance(t, Struct):
            return (yield from self._struct_value_g(t, binding, n, insert, live))[0]
        return self._value(t, binding, n, insert)

    def _struct_value_g(self, t: Struct, binding, n, insert: bool = True, live=None):
        """Ids of a compound term per binding row (interned on the host: its argument ids are
        read back in one batched read) and their maximum (-1 if none); -1 for rows not in
        `live`."""
        cols = []
        for a in t.args:
            c = yield from self._value_g(a, binding, n, live=live)
            cols.append(c if live is None else torch.where(live, c, -1))
        if t.args:
            ids = self.symbols.compound_ids(t.functor, (yield cols), insert)
        else:
            ids = np.full(n, self.symbols.compound_ids(t.functor, [], insert)[0], np.int64)
            if live is not None:
                ids = np.where(fetch([live])[0], ids, -1)
        return upload(torch.from_numpy(ids), self.device), (int(ids.max()) if len(ids) else -1)

    def _arith_tree(self, t, binding, n):
        """An arithmetic term over + - * / min max, evaluated as a whole: its leaves decoded
        once (one device read checks that each holds only integers or only floats), each
        operation one tensor operation (integer, or float32 where a float is involved: the
        same rounding as one operation at a time), the result encoded once. None if a leaf
        may hold anything else (strings, failures): then one operation at a time."""
        leaves = []

        def collect(x):
            if isinstance(x, Expr) and x.op in TREE_OPS:
                collect(x.args[0])
                collect(x.args[1])
            elif not isinstance(x, Const):
                leaves.append(x)
            elif not isinstance(x.value, (int, float)) or isinstance(x.value, bool):
                raise _NotNumeric
        try:
            collect(t)
        except _NotNumeric:
            return None
        ids, kind = {}, {}
        for x in leaves:
            if id(x) not in ids:
                ids[id(x)] = self._value(x, binding, n)
        if ids:
            flags = fetch([torch.stack([torch.stack([is_float_id(a).all(), (((a & 1) == 0) & (a >= 0)).all()])
                                        for a in ids.values()])])[0].tolist()
            for k, (isf, isi) in zip(ids, flags):
                if not (isf or isi):
                    return None
                kind[k] = "f" if isf else "i"
        bad = []   # (float32 values that must be finite: the result, and min / max arguments)

        def ev(x):
            if isinstance(x, Const):
                return ("f", float(np.float32(x.value))) if isinstance(x.value, float) else ("i", x.value)
            if not (isinstance(x, Expr) and x.op in TREE_OPS):
                a = ids[id(x)]
                return (kind[id(x)], floats_of_float_ids(a) if kind[id(x)] == "f" else (a >> 1) - self.symbols.off)
            (ka, a), (kb, b) = ev(x.args[0]), ev(x.args[1])
            if ka == kb == "i" and x.op != "/":
                if isinstance(a, int) and isinstance(b, int):
                    r = {"+": a + b, "-": a - b, "*": a * b, "min": min(a, b), "max": max(a, b)}[x.op]
                    if not INT_MIN <= r < INT_LIMIT:
                        raise _NotNumeric   # (a constant that fails: one operation at a time)
                    return "i", r
                dev = lambda v: torch.as_tensor(v, device=self.device)   # noqa: E731
                r, fine = _int_op(x.op, dev(a), dev(b))
                bad.append(("ok", fine))
                return "i", r
            fa = a.to(torch.float32) if torch.is_tensor(a) and ka == "i" else (float(np.float32(a)) if not torch.is_tensor(a) else a)
            fb = b.to(torch.float32) if torch.is_tensor(b) and kb == "i" else (float(np.float32(b)) if not torch.is_tensor(b) else b)
            if not torch.is_tensor(fa) and not torch.is_tensor(fb):
                with np.errstate(all="ignore"):
                    A, B = np.float32(fa), np.float32(fb)
                    r = {"+": A + B, "-": A - B, "*": A * B, "/": A / B if B != 0 else np.float32("nan"),
                         "min": min(A, B), "max": max(A, B)}[x.op]
                if not np.isfinite(r) or (x.op in ("min", "max") and not (np.isfinite(A) and np.isfinite(B))):
                    raise _NotNumeric
                return "f", float(r)
            if x.op in ("min", "max"):
                bad.extend(("fin", v) for v in (fa, fb) if torch.is_tensor(v))
                fa, fb = (torch.as_tensor(v, dtype=torch.float32, device=self.device) for v in (fa, fb))
                return "f", torch.minimum(fa, fb) if x.op == "min" else torch.maximum(fa, fb)
            return "f", {"+": lambda: fa + fb, "-": lambda: fa - fb, "*": lambda: fa * fb, "/": lambda: fa / fb}[x.op]()
        try:
            k, r = ev(t)
        except _NotNumeric:
            return None
        if not torch.is_tensor(r):
            return torch.full((n,), self.symbols.intern(r if k == "i" else float(r)), dtype=I64, device=self.device)
        ok = torch.isfinite(r) if k == "f" else torch.ones_like(r, dtype=torch.bool)
        for what, v in bad:
            ok = ok & (v if what == "ok" else torch.isfinite(v))
        if k == "i":
            minus = _has_minus(t)   # (a negative result can arise from a subtraction, or with an offset)
            return _int_ids(r, ok, self.symbols.off, self._neg if (minus or self.symbols.off) else None)
        return torch.where(ok, ids_of_float(torch.where(ok, r, 0.0)), -1)

    def _value(self, t, binding, n, insert: bool = True):
        """Ids of a term per binding row; -1 where an arithmetic term fails. A compound term
        is interned (insert) or looked up (-1 if it does not exist)."""
        if isinstance(t, Var):
            return binding[t.name]
        if isinstance(t, Struct):
            cols = [self._value(a, binding, n).cpu().numpy() for a in t.args]
            ids = self.symbols.compound_ids(t.functor, cols, insert)
            if not t.args:
                ids = np.full(n, ids[0], np.int64)
            return torch.from_numpy(ids).to(self.device)
        if isinstance(t, Expr) and t.op == "typeof":
            return (self.symbols.typeof_t(self._value(t.args[0], binding, n)) + self.symbols.off) * 2
        if isinstance(t, Expr) and t.op in TREE_OPS and self.has_floats and n:
            r = self._arith_tree(t, binding, n)
            if r is not None:
                return r
        if isinstance(t, Expr) and t.op in SET_OPS:
            a, b = (self._value(x, binding, n) for x in t.args)
            return _set_ids(t.op, a, b, self.symbols.off)
        if isinstance(t, Expr) and t.op in arith.OPS:    # sqrt, floor, ^, gcd, ... (pdl/arith.py)
            a, b = (self._value(x, binding, n) for x in t.args)
            return arith.ids(t.op, a, b, self.symbols.off, self._neg)
        if isinstance(t, Expr) and t.op in ("div", "mod"):  # integers only; by 0 fails
            a, b = (self._value(x, binding, n) for x in t.args)
            off = self.symbols.off
            x, y = (a >> 1) - off, (b >> 1) - off
            ok = (a >= 0) & (b >= 0) & (((a | b) & 1) == 0) & (y != 0)
            ys = torch.where(ok, y, 1)
            # (div rounds down; mod takes the divisor's sign: Prolog's, and torch's floor division)
            r = torch.div(x, ys, rounding_mode="floor") if t.op == "div" else torch.remainder(x, ys)
            return _int_ids(r, ok, off, self._neg)
        if isinstance(t, Expr):
            a, b = (self._value(x, binding, n) for x in t.args)
            ops = {"+": lambda x, y: x + y, "-": lambda x, y: x - y, "*": lambda x, y: x * y,
                   "min": torch.minimum, "max": torch.maximum, "/": lambda x, y: x / torch.where(y == 0, 1, y)}
            if t.op == "/":   # always float32 (integers / integers too); by 0 fails
                fa_, fb_ = is_float_id(a) & (a >= 0), is_float_id(b) & (b >= 0)
                num = (fa_ | ((a & 1) == 0) & (a >= 0)) & (fb_ | ((b & 1) == 0) & (b >= 0))
                fa, fb = float_of_ids(a, self.symbols.off), float_of_ids(b, self.symbols.off)
                rf = fa / torch.where(fb == 0, 1.0, fb)
                ok = num & (fb != 0) & torch.isfinite(rf)
                return torch.where(ok, ids_of_float(torch.where(ok, rf, 0.0)), -1)
            off = self.symbols.off
            both = (a >= 0) & (b >= 0) & (((a | b) & 1) == 0)   # (both integers)
            r, fine = _int_op(t.op, (a >> 1) - off, (b >> 1) - off)
            # (a negative result needs a record only if one can arise: a subtraction, or
            # negative operands)
            out = _int_ids(r, fine & both, off, self._neg if (t.op == "-" or off) else None)
            if self.has_floats:
                fa_, fb_ = is_float_id(a) & (a >= 0), is_float_id(b) & (b >= 0)
                num = (fa_ | ((a & 1) == 0)) & (fb_ | ((b & 1) == 0))
                mixed = num & (fa_ | fb_)
                if bool(mixed.any()):  # float32 arithmetic where an operand is a float (signed)
                    rf = ops[t.op](float_of_ids(a, off), float_of_ids(b, off))
                    okf = torch.isfinite(rf)
                    out = torch.where(mixed, torch.where(okf, ids_of_float(torch.where(okf, rf, 0.0)), -1), out)
            return out
        return torch.full((n,), self.symbols.intern(t.value), dtype=I64, device=self.device)

    def _compare(self, op, a, b):
        """A comparison of id columns, as in rule bodies: = and != structurally; < <= > >= of
        numbers only (ids compare within a type, an int against a float numerically: one device
        read, only if the program has floats); @< ... in the standard order of terms."""
        if op[0] == "@":
            return self._std_compare(op[1:], a, b)
        keep = _CMP[op](a, b)
        if op not in ("=", "!="):   # (arithmetic comparison: of numbers only)
            keep = keep & (((a & 1) == 0) | ((a & 3) == 3)) & (((b & 1) == 0) | ((b & 3) == 3)) & (a >= 0) & (b >= 0)
        if self.has_floats and op not in ("=", "!="):
            mix = (is_float_id(a) & ((b & 1) == 0)) | (is_float_id(b) & ((a & 1) == 0))
            if bool(mix.any()):
                off = self.symbols.off
                keep = torch.where(mix, _CMP[op](float_of_ids(a, off), float_of_ids(b, off)), keep)
        return keep

    @staticmethod
    def _has_expr(rule: Rule) -> bool:
        """Does a comparison of the rule's body hold arithmetic?"""
        return any(isinstance(l, Cmp) and (isinstance(l.left, Expr) or isinstance(l.right, Expr))
                   for l in rule.body)

    @staticmethod
    def _has_struct(rule: Rule) -> bool:
        """Compound terms: evaluated on the tensor path (_eval_rule) only."""
        return any(isinstance(l, Cmp) and (isinstance(l.left, Struct) or isinstance(l.right, Struct))
                   for l in rule.body)

    def _apart_step(self, lit, binding, n, live):
        """An equation V = f(A1, .., An) with V bound: take V's term apart, binding / comparing
        its arguments; rows of another shape are masked out. Returns live (no device read)."""
        side, st = self._eq_sides(lit)
        ids = self._value(side, binding, n)
        keep, cols = self.symbols.compound_args_t(ids, st.functor, len(st.args))
        new = {}
        for t, c in zip(st.args, cols):
            if isinstance(t, Var) and t.name not in binding and t.name not in new:
                new[t.name] = c
            else:
                other = new[t.name] if isinstance(t, Var) and t.name in new else self._value(t, binding, n)
                keep &= c == other
        binding.update(new)
        return keep if live is None else live & keep

    @staticmethod
    def _eq_sides(lit):
        """(the other side, the compound term) of a term equation."""
        return (lit.left, lit.right) if isinstance(lit.right, Struct) else (lit.right, lit.left)

    @staticmethod
    def _term_key(st):
        """A key for a flat compound term (arguments variables / constants), else None."""
        if not all(isinstance(a, (Var, Const)) for a in st.args):
            return None
        return st.functor, tuple(a.name if isinstance(a, Var) else ("$c", a.value) for a in st.args)

    def _term_plan(self, rule: Rule) -> dict:
        """Body atoms whose arguments are taken apart by term equations (T = f(A1, .., An)
        with T an argument of the atom; the parser flattens terms into such equations). Such an
        atom joins through a view of its relation with A1..An as extra columns, so the join
        keys on whichever of them are bound - instead of building T from bound arguments (and
        interning terms only to look them up) or joining the atom unconnected. Per atom index:
        steps (column, functor, arity, equation index), each reading a column of the previous
        ones, and the extended argument list."""
        plan = self._term_plans.get(id(rule))
        if plan is not None:
            return plan
        eqs: dict = {}
        for j, lit in enumerate(rule.body):
            if isinstance(lit, Cmp) and lit.op == "=":
                for v, st in ((lit.left, lit.right), (lit.right, lit.left)):
                    if isinstance(v, Var) and isinstance(st, Struct) and \
                            all(isinstance(a, (Var, Const)) for a in st.args):
                        eqs.setdefault(v.name, (j, st))
        plan = {}
        if eqs and id(rule) not in self.clp_rules:
            for i, lit in enumerate(rule.body):
                if not isinstance(lit, Atom):
                    continue
                args, steps, k = list(lit.args), [], 0
                while k < len(args):
                    t = args[k]
                    if isinstance(t, Var) and t.name in eqs and all(e[3] != eqs[t.name][0] for e in steps):
                        j, st = eqs[t.name]
                        steps.append((k, st.functor, len(st.args), j))
                        args.extend(st.args)
                    k += 1
                if steps:
                    plan[i] = (steps, tuple(args))
        self._term_plans[id(rule)] = plan
        return plan

    def _take_apart(self, rows: torch.Tensor, steps):
        """(rows extended by the arguments of their terms, mask of the rows whose term columns
        have the steps' shapes): every step on all rows, no device read."""
        cols, keep = list(rows.T), None
        for col, functor, arity, _ in steps:
            ok, args = self.symbols.compound_args_t(cols[col], functor, arity)
            keep = ok if keep is None else keep & ok
            cols += args
        return torch.stack(cols, 1), keep

    def _take_apart_g(self, rows: torch.Tensor, steps):
        """The rows whose term columns have the steps' shapes, extended by the terms'
        arguments (one device read)."""
        rows, keep = self._take_apart(rows, steps)
        (k,) = yield [keep.sum()]
        return rows[compact(keep, k)]

    def _eval_rule(self, rule: Rule, delta_at: int | None, full: dict, delta: dict, at: dict | None = None,
                   masked: bool = False, defer: list | None = None):
        """Evaluate one rule (variant). Returns head rows or None. `at` maps body positions to
        relations that override `full` there (old / new versions in counting strata).
        masked: (rows, live) as they are, if some rows are not answers (for a caller that
        masks them anyway: no read to compact them). defer: a list that takes the last
        key-width checks, for the caller to read with its next read (see _check_widths)."""
        res = run1(self._eval_rule_g(rule, delta_at, full, delta, at,
                                      eager=True if self.device.type == "cpu" else self.small_rows, defer=defer))
        if res is None or res[1] is None:
            return None if res is None else res[0]
        if masked:
            return res
        rows, live = res
        rows = rows[compact(live, int(live.sum()))]
        return rows if len(rows) else None

    def _checked(self, gen, checks: list):
        """Forward a sub-generator's reads, adding the pending key-width checks (maxima that
        must fit the key width) to its next read, instead of reading them on their own.
        (Checks are only added between sub-generators: with none pending, gen as it is.)"""
        if not checks:
            return (yield from gen)
        got = None
        try:
            while True:
                req = gen.send(got)
                if not checks:
                    got = yield req
                    continue
                now = list(checks)
                checks.clear()
                got = yield list(req) + now
                self._check_widths(got[len(req):])
                got = got[:len(req)]
        except StopIteration as stop:
            return stop.value

    def _call_g(self, lit: Call, binding: dict, n: int):
        """A built-in call (pdl/builtins.py) on every row of a binding, computed on the host once
        per distinct input: (binding, n, live). A call's rows repeat once per solution, its
        unbound variables bound to them; a negated one keeps the rows without a solution."""
        from .builtins import solutions
        bound = set(binding)
        names = list(dict.fromkeys(t.name for t in lit.args if isinstance(t, Var) and t.name in bound))
        dev = self.device
        if names and n:
            (rows,) = yield [torch.stack([binding[v] for v in names], 1)]
            uniq, inv = np.unique(np.asarray(rows).reshape(n, len(names)), axis=0, return_inverse=True)
            inv = inv.reshape(-1)
        else:
            uniq, inv = np.zeros((1 if n else 0, 0), np.int64), np.zeros(n, np.int64)
        free = list(dict.fromkeys(t.name for t in lit.args if isinstance(t, Var) and t.name not in bound))
        sols = []   # per distinct input: the solutions' values of the free variables
        allvals = []
        for row in uniq:
            env = {v: self.symbols.decode(int(i)) for v, i in zip(names, row)}
            allvals.append([t.value if isinstance(t, Const) else env.get(t.name) for t in lit.args])
        if lit.modes is not None:   # (an external predicate: Python, every distinct input at once)
            from . import external
            ins = sorted(lit.modes)
            external.CURRENT.engine = self   # (external.deadline(): this run's deadline, read as it is now)
            try:
                ext = external.call(lit.name, lit.modes, len(lit.args), [[v[i] for i in ins] for v in allvals],
                                    self._external_memo, lit.floats)
            finally:
                external.CURRENT.engine = None
            from .builtins import _check
            per = [[s for s in got if _check(vals, s) is not None] for vals, got in zip(allvals, ext)]
        else:
            per = [solutions(lit.name, len(lit.args), vals) for vals in allvals]
        for vals, found in zip(allvals, per):
            got = []
            for sol in found:
                fv = {}
                for t, x in zip(lit.args, sol):   # (a free variable twice: equal values)
                    if isinstance(t, Var) and t.name not in bound:
                        if t.name in fv and not _same_value(fv[t.name], x):
                            break
                        fv[t.name] = x
                else:
                    got.append(tuple(fv[v] for v in free))
            sols.append(got)
        if lit.neg:
            keep = np.array([not g for g in sols], bool)[inv]
            return binding, n, torch.from_numpy(keep).to(dev)
        counts = np.array([len(g) for g in sols], np.int64)
        ids = self._interned(lambda: np.array([[self.symbols.intern(x) for x in sol] for g in sols for sol in g]
                                              or np.zeros((0, len(free))), np.int64).reshape(int(counts.sum()), len(free)))
        if ids.size:
            self._check_widths([ids.max()])
        cnt = counts[inv].astype(np.intp)   # (repeat counts: the platform's size - 32 bits in Pyodide)
        total = int(cnt.sum())
        rows_rep = np.repeat(np.arange(n, dtype=np.int64), cnt)
        start = np.cumsum(counts) - counts
        local = np.arange(total, dtype=np.int64) - np.repeat((np.cumsum(cnt) - cnt).astype(np.int64), cnt)
        gidx = start[inv[rows_rep]] + local
        out = _pick(binding, torch.from_numpy(rows_rep).to(dev))
        for k, v in enumerate(free):
            out[v] = torch.from_numpy(np.ascontiguousarray(ids[gidx, k])).to(dev)
        return out, total, None

    def _collect_g(self, lit: Collect, binding: dict, n: int, rel):
        """findall / aggregate_all / bagof / setof (parser.Collect) on every row of a binding:
        the aux relation's rows grouped by keys (and free variables) and folded on the host;
        each row joined with its group's results: (binding, n, live)."""
        from .builtins import fold_group
        k, f = lit.nkeys, lit.nfree
        width = k + f
        keys = [t.name for t in lit.args[:k]]
        T = rel.dense if isinstance(rel, Relation) else None
        if lit.kind == "count" and T is not None and T._ranged() and all(c in T.keys for c in range(width)):
            # a count over a dense table: only the counts per group cross to the host, not the rows
            gd = [T.keys.index(c) for c in range(width)]
            other = tuple(j for j in range(len(T.keys)) if j not in gd)
            m = T.full_mask().to(I64)
            cnt = (m.sum(dim=other) if other else m).permute(*[sorted(gd).index(j) for j in gd]) if gd else m.sum()
            got = yield [cnt] + ([torch.stack([binding[v] for v in keys], 1)] if keys and n else [])
            cnt = np.asarray(got[0]).reshape([T.doms[j].size() for j in gd])
            table: dict = {}
            for at in zip(*np.nonzero(cnt)) if gd else ([()] if int(cnt) else []):
                ids = [T.doms[j].lo + 2 * int(x) for j, x in zip(gd, at)]
                table.setdefault(tuple(ids[:k]), []).append(tuple(ids[k:]) + (self._intern(int(cnt[at])),))
            rows = np.zeros((0, rel.arity), np.int64)
        else:
            rows_t = rel.rows if isinstance(rel, Relation) else rel
            reqs = [rows_t.to(self.device)] + ([torch.stack([binding[v] for v in keys], 1)] if keys and n else [])
            got = yield reqs
            rows = np.asarray(got[0]).reshape(tuple(rows_t.shape))
            table = {}   # key ids -> [(free ids.., result id)]
        if len(rows):
            gu, ginv = np.unique(rows[:, :width], axis=0, return_inverse=True)
            ginv = ginv.reshape(-1)
            order = np.argsort(ginv, kind="stable")
            bounds = np.searchsorted(ginv[order], np.arange(len(gu) + 1))
            for j, g in enumerate(gu):
                part = rows[order[bounds[j]:bounds[j + 1]], width:]
                res = fold_group(lit.kind, self.symbols, part)
                if res is not None:
                    rid = self._intern(res)
                    table.setdefault(tuple(int(x) for x in g[:k]), []).append(tuple(int(x) for x in g[k:]) + (rid,))
        default = None
        if f == 0 and lit.kind in ("bag", "set", "count", "sum"):
            default = [(self._intern(fold_group(lit.kind, self.symbols, rows[:0, width:])),)]
        if keys and n:
            uniq, inv = np.unique(np.asarray(got[1]).reshape(n, k), axis=0, return_inverse=True)
            inv = inv.reshape(-1)
        else:
            uniq, inv = np.zeros((1 if n else 0, 0), np.int64), np.zeros(n, np.int64)
        outs = [table.get(tuple(int(x) for x in u), default or []) for u in uniq]
        counts = np.array([len(o) for o in outs], np.int64)
        flat = np.array([t for o in outs for t in o] or np.zeros((0, f + 1)), np.int64).reshape(-1, f + 1)
        if flat.size:
            self._check_widths([flat.max()])
        cnt = counts[inv].astype(np.intp)   # (repeat counts: the platform's size - 32 bits in Pyodide)
        total = int(cnt.sum())
        rows_rep = np.repeat(np.arange(n, dtype=np.int64), cnt)
        start = np.cumsum(counts) - counts
        local = np.arange(total, dtype=np.int64) - np.repeat((np.cumsum(cnt) - cnt).astype(np.int64), cnt)
        gidx = start[inv[rows_rep]] + local
        dev = self.device
        out = _pick(binding, torch.from_numpy(rows_rep).to(dev))
        live = None
        for c, t in enumerate(lit.args[k:]):
            col = torch.from_numpy(np.ascontiguousarray(flat[gidx, c])).to(dev)
            if isinstance(t, Var) and t.name not in out:
                out[t.name] = col
                continue
            want = out[t.name] if isinstance(t, Var) else torch.full_like(col, self.symbols.intern(t.value))
            live = (col == want) if live is None else live & (col == want)
        return out, total, live

    def _check_widths(self, tops):
        """Raise _Widen if a key-width check (maxima read from the device) exceeds B bits, or
        _Rebias if one is a negative integer this run cannot hold (_take_negatives)."""
        tops = [int(t) for t in tops]
        low = min(tops, default=-1)
        if low < -1:
            raise _Rebias(low + _NEG_TAG)
        top = max(tops, default=-1)
        if top >= 0 and top >> self.codec.B:
            raise _Widen(top.bit_length())

    def _take_negatives(self) -> list:
        """The negative integers recorded by arithmetic (_int_ids) as key-width checks: below
        -1 (n - 2^62) where there is one, -1 where not; the record is cleared."""
        if not self._neg:
            return []
        neg, self._neg = self._neg, []
        m = torch.stack(neg).min() if len(neg) > 1 else neg[0]
        return [torch.where(m < 0, m - _NEG_TAG, -1)]

    def _flush_negatives(self):
        """Read negative integers recorded outside rule evaluation (raise _Rebias for one)."""
        checks = self._take_negatives()
        if checks:
            self._check_widths(fetch(checks))

    def _eval_rule_g(self, rule: Rule, delta_at: int | None, full: dict, delta: dict, at: dict | None = None,
                     eager: bool = False, defer: list | None = None):
        """_eval_rule as a generator of batched host reads (see drive). Returns None or
        (head rows, live): live (None: all) masks the rows that are answers. Filters, negation,
        arithmetic and terms taken apart only narrow `live`, without a device read; a join's
        probe counts nothing for the other rows, so the next join drops them for free. That
        pays where reads are batched (rules in lockstep on a GPU); eager=True compacts the
        rows after each narrowing instead (a rule run alone, or on the CPU), so later steps
        work on fewer rows."""
        atoms = [i for i, l in enumerate(rule.body) if isinstance(l, Atom)]
        for i in atoms:   # (a body atom with no rows: no answers - before any planning. Most rules a
            a = rule.body[i]   # page's step fires are such: what they read did not happen this time)
            if _surely_empty(at[i] if at is not None and i in at else delta[a.pred] if i == delta_at else full[a.pred]):
                return None
        pending = [i for i, l in enumerate(rule.body) if not isinstance(l, Atom)]
        checks = []   # key-width checks not read yet (see _checked)

        def rel_of(i):
            a = rule.body[i]
            if at is not None and i in at:
                return at[i]
            return delta[a.pred] if i == delta_at else full[a.pred]

        def vars_of(lit):
            return set().union(*(term_vars(t) for t in _lit_terms(lit)))

        def narrow(live, keep):
            return keep if live is None else live & keep

        def settle(binding, n, live, sparse=False):
            """(eager) the binding compacted to its live rows (eager an int: only from that
            many rows on; smaller bindings stay masked until the next join drops them).
            sparse: only if at least a quarter of the rows are dropped"""
            if not eager or live is None or eager is not True and n < eager:
                return binding, n, live
            (k,) = yield [live.sum()]
            if sparse and 4 * int(k) > 3 * n:
                return binding, n, live
            return _pick(binding, compact(live, k)), int(k), None

        head_vars = vars_of(rule.head)
        remaining = list(atoms)
        if delta_at is not None:
            first = delta_at
        else:
            first = min(remaining, key=lambda i: len(rel_of(i)))
        remaining.remove(first)
        tplan = self._term_plan(rule)

        def apart_steps(i, pend):
            """The term steps the join of body atom i takes apart while their equations are
            pending (the longest such prefix of its steps; None: none), and pending after."""
            if i not in tplan:
                return None, pend
            steps = tplan[i][0]
            m = 0
            while m < len(steps) and steps[m][3] in pend:
                m += 1
            if m == 0:
                return None, pend
            done = {st[3] for st in steps[:m]}
            return steps[:m], [j for j in pend if j not in done]

        def taken_apart(i, steps):
            """(atom, relation) for joining body atom i, through the view that takes those
            term steps apart."""
            a = rule.body[i]
            if steps is None:
                return a, rel_of(i)
            width = len(a.args) + sum(st[2] for st in steps)
            atom = Atom(a.pred, tplan[i][1][:width])
            r = rel_of(i)
            if isinstance(r, Relation):
                wide = r.wide | frozenset(range(len(a.args), width)) if self.has_floats else r.wide
                r = yield from r.view_g(tuple(st[:3] for st in steps),
                                        lambda rows, s=steps: self._take_apart(rows, s), width, wide)
            else:
                r = yield from self._take_apart_g(r, steps)
            return atom, r

        def reserved(j):
            """A term equation left to the join of a remaining atom (which takes it apart)."""
            return any(i in tplan and any(st[3] == j for st in tplan[i][0]) for i in remaining)

        def needed_after():
            s = set(head_vars)
            for i in remaining + pending:
                s |= vars_of(rule.body[i])
            return s

        known = {}    # flat compound term -> a bound variable that holds it (no need to build it)

        def taken(steps):
            for st in steps or ():
                side, term = self._eq_sides(rule.body[st[3]])
                if isinstance(side, Var) and self._term_key(term) is not None:
                    known.setdefault(self._term_key(term), side.name)

        steps0, pending = apart_steps(first, pending)
        taken(steps0)
        if steps0 is not None and not isinstance(rel_of(first), Relation):   # (a delta: masked)
            a = rule.body[first]
            rows0, ok = self._take_apart(rel_of(first), steps0)
            atom0 = Atom(a.pred, tplan[first][1][:rows0.shape[1]])
        else:
            atom0, r0 = yield from self._checked(taken_apart(first, steps0), checks)
            rows0, ok = (r0.rows if isinstance(r0, Relation) else r0), None
        binding, n, live = self._scan(rows0, atom0, needed_after())
        if ok is not None:
            live = narrow(live, ok)
        binding, n, live = yield from settle(binding, n, live)
        while True:
            # apply every filter / negation / assignment whose variables are bound
            progress = True
            while progress and n > 0:
                progress = False
                builds = []   # terms to build (all those ready: interned in one read)
                for i in list(pending):
                    lit = rule.body[i]
                    if isinstance(lit, Collect):
                        if not {v for t in lit.args[:lit.nkeys] for v in term_vars(t)} <= binding.keys():
                            continue
                        pending.remove(i)
                        if live is not None:
                            (k,) = yield [live.sum()]
                            binding, n, live = _pick(binding, compact(live, k)), int(k), None
                        binding, n, live = yield from self._collect_g(lit, binding, n, full[lit.aux])
                        progress = True
                        continue
                    if isinstance(lit, Call):
                        from .builtins import mode_of
                        m = mode_of(lit, binding.keys())
                        if m is None or lit.neg and not \
                                {v for v in vars_of(lit) if not v.startswith("_#")} <= binding.keys():
                            continue
                        before = [j for j in remaining if j < i]   # (an atom written before it, still to join,
                        if lit.modes is None and before:            # binds more of its arguments, for a mode
                            later = set(binding.keys()).union(*(vars_of(rule.body[j]) for j in before))
                            if mode_of(lit, later) != m:    # before this one: it waits - it sees what Prolog's
                                continue                    # order gives it: p(P), sub_string(S, B, L, A, P): P given)
                        pending.remove(i)
                        if live is not None:   # (the calls' inputs: the live rows only)
                            (k,) = yield [live.sum()]
                            binding, n, live = _pick(binding, compact(live, k)), int(k), None
                        binding, n, live = yield from self._call_g(lit, binding, n)
                        progress = True
                        continue
                    if isinstance(lit, Neg):
                        if {v for v in vars_of(lit) if not v.startswith("_#")} <= binding.keys():
                            pending.remove(i)
                            binding, n, live = yield from settle(binding, n, live)   # (probe fewer rows)
                            keep = self._antijoin(binding, n, full[lit.atom.pred], lit.atom)
                            if keep is not None:
                                live = narrow(live, keep)
                            progress = True
                        continue
                    lb = term_vars(lit.left) <= binding.keys()
                    rb = term_vars(lit.right) <= binding.keys()
                    if lb and rb:
                        pending.remove(i)
                        a, b = (self._value(lit.left, binding, n, insert=False),
                                self._value(lit.right, binding, n, insert=False))
                        keep = self._compare(lit.op, a, b)
                        if isinstance(lit.left, (Expr, Struct)) or isinstance(lit.right, (Expr, Struct)):
                            keep &= (a >= 0) & (b >= 0)
                        live = narrow(live, keep)   # (compacted once, at the end of the pass)
                        progress = True
                    elif (isinstance(lit.left, Struct) or isinstance(lit.right, Struct)) and \
                            binds(lit, binding.keys()):
                        side, term = self._eq_sides(lit)
                        if isinstance(side, Var) and side.name not in binding and reserved(i):
                            continue  # (built only to be looked up: the atom's join takes it apart)
                        pending.remove(i)
                        key = self._term_key(term)
                        if term_vars(term) <= binding.keys():      # build (or reuse)
                            if key in known and known[key] in binding:
                                binding[side.name] = binding[known[key]]
                            else:
                                builds.append((side.name, term))
                        else:                                      # take apart
                            live = self._apart_step(lit, binding, n, live)
                            binding, n, live = yield from settle(binding, n, live)
                        if key is not None and isinstance(side, Var):
                            known.setdefault(key, side.name)
                        progress = True
                    elif solve_eq(lit, binding.keys()) is not None:
                        pending.remove(i)
                        name, src = solve_eq(lit, binding.keys())
                        var = Var(name)
                        if isinstance(src, Expr) and live is not None:
                            # (arithmetic and set operators cost per row: on the rows the
                            # filters before them kept, if they dropped many - comparisons
                            # in a row still compact once)
                            binding, n, live = yield from settle(binding, n, live, sparse=True)
                        val = yield from self._checked(self._value_g(src, binding, n, live=live), checks)
                        if isinstance(src, Expr):
                            live = narrow(live, val >= 0)
                            counted = rule.head.pred in self.sums and \
                                rule.head.args[self.sums[rule.head.pred]] == var  # never packed
                            counted = counted or name in self._wide_vars.get(id(rule), ())  # never packed
                            if not counted and n:   # (floats are never packed; nor are failed values)
                                ints = torch.where(is_float_id(val), -1, val) if self.has_floats else val
                                checks.append(torch.where(live, ints, -1).max())
                        binding[var.name] = val
                        progress = True
                # one compaction for the pass's filters and arithmetic (each would gather every
                # column of the binding: four comparisons in a row cost four compactions)
                binding, n, live = yield from settle(binding, n, live)
                if builds:
                    made = yield from self._checked(gather(
                        [self._struct_value_g(term, binding, n, live=live) for _, term in builds]), checks)
                    self._check_widths([top for _, top in made])
                    for (name, _), (val, _) in zip(builds, made):
                        binding[name] = val
            if n == 0 or not remaining:
                break
            # Adaptive join ordering: probe every connected candidate (cheap: two
            # searchsorted calls) and take the one with the smallest exact output.
            # Disconnected atoms (cross products) only when nothing else is left.
            def connected(i):
                args = tplan[i][1] if i in tplan else rule.body[i].args
                return any(isinstance(t, Const) or t.name in binding for t in args)

            cands = [i for i in remaining if connected(i)] if self.adaptive_joins else []
            if not cands:
                def score(i):  # static fallback: most bound positions, then smallest relation
                    args = tplan[i][1] if i in tplan else rule.body[i].args
                    return (-sum(1 for t in args if isinstance(t, Const) or t.name in binding), len(rel_of(i)))
                cands = [min(remaining, key=score)]
            steps = [apart_steps(i, pending) for i in cands]
            probes = yield from self._checked(gather([taken_apart(i, st) for i, (st, _) in zip(cands, steps)]), checks)
            plans = yield from self._checked(
                self._plan_steps_g(binding, n, [(rel, atom) for atom, rel in probes], live), checks)
            k = min(range(len(cands)), key=lambda j: plans[j][0])
            (size, planned), nxt = plans[k], cands[k]
            pending = steps[k][1]
            taken(steps[k][0])
            remaining.remove(nxt)
            binding, n, live = self._join(binding, n, size, planned, needed_after())
            binding, n, live = yield from settle(binding, n, live)
        cols = []
        if n:
            assert not pending, f"could not schedule {[str(rule.body[i]) for i in pending]}"
            for t in rule.head.args:
                cols.append((yield from self._checked(self._value_g(t, binding, n, live=live), checks)))
        checks.extend(self._take_negatives())
        if checks and defer is not None:   # (the last ones: the caller reads them with its own)
            defer.extend(checks)
        elif checks:   # (the last ones: read on their own)
            self._check_widths((yield list(checks)))
        if n == 0:
            return None
        if id(rule) not in self.clp_rules:  # (a join rule's head is not the predicate's columns)
            for c in self.float_cols.get(rule.head.pred, ()):
                cols[c] = self._floatify(cols[c])
        rows = torch.stack(cols, 1) if cols else torch.zeros((n, 0), dtype=I64, device=self.device)
        return rows, live

    def _std_compare(self, op, a, b) -> torch.Tensor:
        """a op b in the standard order of terms (pdl/order.py): the distinct values ranked on
        the host, the ranks compared on the device."""
        from . import order
        both = torch.cat([a, b]).cpu().numpy()
        good = both[both >= 0]
        if not len(good):
            return torch.zeros(len(a), dtype=torch.bool, device=a.device)
        uniq, rank = order.ranks(self.symbols, good)
        u, r = torch.from_numpy(uniq).to(a.device), torch.from_numpy(rank).to(a.device)

        def rk(x):
            i = torch.searchsorted(u, x.contiguous()).clamp(max=len(u) - 1)   # (x: a column, often a view)
            return r[i]
        return _CMP[op](rk(a), rk(b)) & (a >= 0) & (b >= 0)

    def _floatify(self, t: torch.Tensor) -> torch.Tensor:
        """Integer ids -> float ids (a column that may hold floats holds only floats)."""
        return torch.where((t & 1) == 0, ids_of_float(((t >> 1) - self.symbols.off).to(torch.float32)), t)

    def may_hold_floats(self, pred: str, cols):
        """Columns of a fact predicate that will hold floats (a page's pointer coordinates): typed
        so from the start, so the first floats to come do not change the run's signature (and drop
        its cache)."""
        self._sticky_floats = getattr(self, "_sticky_floats", {})
        self._sticky_floats.setdefault(pred, set()).update(cols)
        self._fl_marks += 1

    def learn_from(self, other: "Engine"):
        """Start from what another engine of the same program learned while running (the
        columns that hold floats or wide values, the key width), so this one's first runs do not
        drop their cache to learn it again (a program beside, started over)."""
        for attr in ("_sticky_floats", "_sticky_wide"):
            mine = getattr(self, attr, {})
            for p, c in getattr(other, attr, {}).items():
                mine.setdefault(p, set()).update(c)
            setattr(self, attr, mine)
        self._fl_marks += 1
        self._run_bits = max(self._run_bits, other._run_bits)

    def may_be_wide(self, pred: str, cols):
        """Columns of a fact predicate whose integers may be large (a page's clock, a random
        seed): wide from the start (never in a packed key, ranked where compared as keys), so
        their size widens no one else's keys - nor drops the run cache when it changes."""
        self._sticky_wide = getattr(self, "_sticky_wide", {})
        self._sticky_wide.setdefault(pred, set()).update(cols)
        self._fl_marks += 1

    def _infer_float_cols(self):
        """Columns that may hold floats: from the data and float constants, through rules
        (a variable bound from such a column, or by arithmetic with a float operand). Made
        again only when what it is made from changed: the rules, the columns of the facts
        that hold floats, the columns marked (may_hold_floats, may_be_wide) - a page's step
        changes facts, rarely their types."""
        memo = self.__dict__.setdefault("_fl_memo", {})   # (a chunk's flags: its float columns, once)
        per = self.__dict__.setdefault("_fl_pred", {})    # (a predicate's: while its chunks are the same)

        def flags(stats):
            cols = set()
            for st in stats:
                fl = st[0]
                got = memo.get(id(fl))
                if got is None or got[0] is not fl:
                    got = memo[id(fl)] = (fl, frozenset(i for i, f in enumerate(fl.tolist()) if f))
                cols |= got[1]
            return frozenset(cols)
        # (a step changes a few predicates' facts, rarely their types: those alone looked at - if
        # their float columns are as they were and nothing else it is made from changed, it stands)
        tok = (self._rules_sig(), len(self.arity), self._fl_marks, len(self.clp_rules), tuple(sorted(self.sums.items())),
               tuple(sorted((p, tuple(sorted(c))) for p, c in self._wskel_wide.items())) if self._wskel_wide else ())
        dirty, self._fl_dirty = self._fl_dirty, set()
        if self.memo and tok == self.__dict__.get("_fl_last"):
            same = True
            for p in dirty:
                stats = self._base_stats.get(p, ())
                cols = flags(stats)
                old = per.get(p)
                per[p] = (stats, len(stats), cols)
                same = same and cols == (old[2] if old is not None else frozenset())
            if same:
                return
        self._fl_last = tok
        base = {}
        for p, stats in self._base_stats.items():
            got = per.get(p)
            if got is not None and got[0] is stats and got[1] == len(stats):
                if got[2]:
                    base[p] = set(got[2])
                continue
            cols = set()
            for st in stats:
                fl = st[0]
                got = memo.get(id(fl))
                if got is None or got[0] is not fl:
                    got = memo[id(fl)] = (fl, frozenset(i for i, f in enumerate(fl.tolist()) if f))
                cols |= got[1]
            per[p] = (stats, len(stats), frozenset(cols))
            if cols:
                base[p] = cols
        if len(memo) > 4 * sum(len(s) for s in self._base_stats.values()) + 64:   # (chunks gone: forgotten)
            live = {id(st[0]) for s in self._base_stats.values() for st in s}
            for k in [k for k in memo if k not in live]:
                del memo[k]
        # (the float columns of the facts as the result sees them: with the sticky ones - an
        # event's coordinates, there or not from step to step, do not make it again)
        def sig_of():
            sticky = getattr(self, "_sticky_floats", {})
            new = {p: frozenset(c) - frozenset(sticky.get(p, ())) for p, c in base.items()}
            return (self._rules_sig(), len(self.arity),
                    tuple(sorted((p, tuple(sorted(c))) for p, c in new.items() if c)),
                    tuple(sorted((p, tuple(sorted(c))) for p, c in sticky.items())),
                    tuple(sorted((p, tuple(sorted(c))) for p, c in getattr(self, "_sticky_wide", {}).items())),
                    tuple(sorted(self.sums.items())), len(self.clp_rules),
                    tuple(sorted((p, tuple(sorted(c))) for p, c in self._wskel_wide.items())))
        if self.memo and sig_of() == getattr(self, "_float_sig", None):   # (as the last time: its results stand)
            return
        self._float_sig_rules = list(self.rules)   # (the rules the signature's ids name: kept alive)
        self._infer_float_cols_made(base)
        self._float_sig = sig_of()   # (with the sticky columns it leaves: made again from them, the same)

    def _infer_float_cols_made(self, base):
        fc = {p: set() for p in self.arity}
        for p, cols in base.items():
            fc.setdefault(p, set()).update(cols)
        # (sticky: a fact column that held floats may hold them again - an event's coordinates,
        # set and cleared step after step - and keeps its type, so the run cache stays valid:
        # its signature has the float columns; a column may hold integers and floats alike)
        sticky = getattr(self, "_sticky_floats", {})
        for p, cols in sticky.items():
            if p in fc:
                fc[p] |= cols
        self._sticky_floats = dict({p: c for p, c in sticky.items() if p not in fc},   # (not met yet: kept)
                                   **{p: set(c) for p, c in fc.items() if c})
        consts = _float_consts(self.rules)

        def floaty(t, fv):
            if isinstance(t, Const):
                return isinstance(t.value, float)
            if isinstance(t, Var):
                return t.name in fv
            if isinstance(t, Expr) and t.op in arith.OPS:
                return arith.float_result(t.op, [floaty(a, fv) for a in t.args])
            return isinstance(t, Expr) and (t.op == "/" or any(floaty(a, fv) for a in t.args))

        wfloat = set()  # weighted predicates whose values may be floats
        changed = True
        while changed:
            changed = False
            for r in self.rules:
                plan = self.clp_rules.get(id(r))
                if plan is not None and plan.get("weighted") and plan["hv"] is not None:
                    # semiring values: from float tables, float columns, float constants
                    fv = {e["value"] for e in plan["embed"] if e["value"] and e["pred"] in wfloat}
                    fv |= {t.name for l in r.body if isinstance(l, Atom) for i, t in enumerate(l.args)
                           if isinstance(t, Var) and i in fc[l.pred]}
                    for name, expr in plan["defs"]:
                        if floaty(expr, fv):
                            fv.add(name)
                    if plan["hv"] in fv:
                        if plan["kind"] == "table" and plan["head_pred"] not in wfloat:
                            wfloat.add(plan["head_pred"])
                            changed = True
                        elif plan["kind"] == "agg":
                            pos = next(i for i, (k_, _) in enumerate(plan["hgr"]) if k_ == "value")
                            if pos not in fc[plan["head_pred"]]:
                                fc[plan["head_pred"]].add(pos)
                                changed = True
                    continue
                if id(r) in self.clp_rules:  # constraints are over integers
                    continue
                fv = {t.name for l in r.body if isinstance(l, Atom) for i, t in enumerate(l.args)
                      if isinstance(t, Var) and i in fc[l.pred]}
                fv |= {t.name for l in r.body if isinstance(l, Call) for i, t in enumerate(l.args)
                       if isinstance(t, Var) and i in l.floats}   # (an external's -float arguments)
                grew = True
                while grew:
                    grew = False
                    for l in r.body:
                        if isinstance(l, Cmp) and l.op == "=":
                            for a, b in ((l.left, l.right), (l.right, l.left)):
                                if isinstance(a, Var) and a.name not in fv and floaty(b, fv):
                                    fv.add(a.name)
                                    grew = True
                for i, t in enumerate(r.head.args):
                    if floaty(t, fv) and i not in fc[r.head.pred]:
                        fc[r.head.pred].add(i)
                        changed = True
        self.float_cols = {p: frozenset(c) for p, c in fc.items() if c}
        # (built-ins pass values on as they are - a float column would make them floats - but
        # one that reads numbers may make the first float)
        self.has_floats = bool(self.float_cols) or consts or any(
            isinstance(l, Call) and l.name in _READS_NUMBERS for r in self.rules for l in r.body)
        # WIDE columns: values that may exceed the key width without bound — floats, and the
        # results of sum(...) heads (counts grow exponentially) — and every column they flow
        # into, directly or through arithmetic. They are never part of a packed key, so they do
        # not widen the keys of everything else; where such values must be compared as keys,
        # dense ranking is used (and rank tables in the GPU-resident loop).
        wc = {p: set(c) for p, c in fc.items()}
        for p, cs in getattr(self, "_sticky_wide", {}).items():   # (may_be_wide)
            if p in wc:
                wc[p] |= cs
        for p, pos in self.sums.items():
            wc[p].add(pos)
        for p, cs in self._wskel_wide.items():  # weighted skeletons: constraint words
            wc.setdefault(p, set()).update(cs)
        for plan in self.clp_rules.values():  # an aggregate over semiring tables: unbounded values
            if plan.get("weighted") and plan["kind"] == "agg":
                pos = next(i for i, (k_, _) in enumerate(plan["hgr"]) if k_ == "value")
                wc.setdefault(plan["head_pred"], set()).add(pos)

        def wide(t, wv):
            if isinstance(t, Var):
                return t.name in wv
            return isinstance(t, Expr) and any(wide(a, wv) for a in t.args)

        changed, wvars = True, {}
        while changed:
            changed = False
            for r in self.rules:
                if id(r) in self.clp_rules:
                    continue
                wv = {t.name for l in r.body if isinstance(l, Atom) for i, t in enumerate(l.args)
                      if isinstance(t, Var) and i in wc[l.pred]}
                grew = True
                while grew:
                    grew = False
                    for l in r.body:
                        if isinstance(l, Cmp) and l.op == "=":
                            for a, b in ((l.left, l.right), (l.right, l.left)):
                                if isinstance(a, Var) and a.name not in wv and wide(b, wv):
                                    wv.add(a.name)
                                    grew = True
                wvars[id(r)] = wv
                for i, t in enumerate(r.head.args):
                    if wide(t, wv) and i not in wc[r.head.pred]:
                        wc[r.head.pred].add(i)
                        changed = True
        self.wide_cols = {p: frozenset(c) for p, c in wc.items() if c}
        self._wide_vars = wvars

    def _touches_floats(self, rules) -> bool:
        """Rules reading or writing wide columns (floats, counts), or with float constants: not
        for the host loop's whole-rule kernels, which pack full rows."""
        if not (self.has_floats or self.wide_cols):
            return False
        for r in rules:
            for lit in [r.head, *r.body]:
                if isinstance(lit, (Atom, Neg)) and (lit.pred if isinstance(lit, Atom) else lit.atom.pred) in self.wide_cols:
                    return True
                if any(isinstance(c.value, float) for t in _lit_terms(lit) for c in term_consts(t)):
                    return True
        return False

    # ---------------------------------------------------------------- whole-rule kernels
    def _term(self, t):
        """A rule term as fused.py's kernels take it: ("expr", op, a, b), ("const", id) or
        ("var", name)."""
        if isinstance(t, Expr):
            return ("expr", t.op, self._term(t.args[0]), self._term(t.args[1]))
        return ("const", self.symbols.intern(t.value)) if isinstance(t, Const) else ("var", t.name)

    @staticmethod
    def _named(atom: Atom) -> list[str]:
        """The atom's named (not anonymous) variables."""
        return [t.name for t in atom.args if isinstance(t, Var) and not t.name.startswith("_#")]

    @staticmethod
    def _propagate_aliases(rule: Rule, bound: set):
        """Add to bound every variable an equation binds from bound ones, to a fixpoint."""
        changed = True
        while changed:
            changed = False
            for lit in rule.body:
                sol = solve_eq(lit, bound)
                if sol is not None:
                    bound.add(sol[0])
                    changed = True

    def _choose_order(self, rule: Rule, delta_at, full, delta):
        """Join order for one rule variant: (level-0 atom, remaining positive atoms in order),
        or None if a cross product would be needed. Step 1 compares exact output sizes (one
        batched host read); later steps use #bound key positions, then relation size."""
        atoms = [i for i, l in enumerate(rule.body) if isinstance(l, Atom)]

        def size(i):
            return len(delta[rule.body[i].pred]) if i == delta_at else len(full[rule.body[i].pred])

        first = delta_at if delta_at is not None else min(atoms, key=size)
        bound = set(self._named(rule.body[first]))
        self._propagate_aliases(rule, bound)
        remaining = [i for i in atoms if i != first]
        order, step = [], 1
        while remaining:
            fully = [i for i in remaining if set(self._named(rule.body[i])) <= bound]
            if fully:  # pure filters (semi-joins): take them as early as possible
                order += fully
                remaining = [i for i in remaining if i not in fully]
                continue

            def keyed(i):
                return [p for p, t in enumerate(rule.body[i].args) if isinstance(t, Const) or t.name in bound]

            conn = [i for i in remaining if keyed(i)]
            if not conn:
                return None
            pick = None
            if len(conn) > 1 and step == 1 and self.adaptive_joins:
                pick = self._exact_first_step(rule, first, delta_at, conn, full, delta)
            if pick is None:
                pick = min(conn, key=lambda i: (-len(keyed(i)), size(i)))
            order.append(pick)
            remaining.remove(pick)
            bound |= set(self._named(rule.body[pick]))
            self._propagate_aliases(rule, bound)
            step += 1
        return first, order

    def _exact_first_step(self, rule, first, delta_at, cands, full, delta):
        """Of the candidate atoms for the first join, the one with the smallest exact output
        (one host read for all), or None if a key does not pack."""
        a0 = rule.body[first]
        rows0 = delta[a0.pred] if first == delta_at else full[a0.pred].rows
        if len(rows0) == 0:
            return None
        col0 = {}
        for p, t in enumerate(a0.args):
            if isinstance(t, Var) and t.name not in col0:
                col0[t.name] = p
        sums = []
        for i in cands:
            a = rule.body[i]
            keypos = tuple(p for p, t in enumerate(a.args) if isinstance(t, Const) or t.name in col0)
            if not keypos or not self.codec.fits(len(keypos)):
                return None
            lkeys = self.codec.pack([rows0[:, col0[t.name]] if isinstance(t, Var) else
                                     torch.full((len(rows0),), self.symbols.intern(t.value), dtype=I64,
                                                device=self.device) for t in (a.args[p] for p in keypos)])
            tot = torch.zeros((), dtype=I64, device=self.device)
            for k, _ in full[a.pred].index(keypos, self.codec):
                tot = tot + (torch.searchsorted(k, lkeys, right=True) - torch.searchsorted(k, lkeys)).sum()
            sums.append(tot)
        sizes = torch.stack(sums).tolist()  # one host read for all candidates
        return cands[min(range(len(cands)), key=lambda j: sizes[j])]

    def _build_compiled(self, rule: Rule, first: int, order: list[int], resident: bool = False, fits=None):
        """Lay out a rule variant as a whole-rule kernel (fused.CompiledRule), or None if it
        does not fit (unpackable keys, too many buffer slots, existence-only probes). For the
        GPU-resident loop (resident=True), which computes every key in the kernel, a level
        may also be keyed by arithmetic and may have no key at all (a scan of the relation)."""
        codec, T, body = self.codec, self._term, rule.body
        if not _kernel_ops(rule):   # (an operation the kernels do not have: type tests, ...)
            return None
        if fits is None:  # does a key over these columns of pred fit? (resident: its own layout)
            def fits(pred, cols):
                return codec.fits(len(cols))
        if id(rule) not in self.clp_rules and not fits(rule.head.pred, range(rule.head.arity)):
            return None  # (constrained heads are packed by the plan)
        a0 = body[first]
        terms0 = [("const", self.symbols.intern(t.value)) if isinstance(t, Const) else
                  ("anon",) if t.name.startswith("_#") else ("var", t.name) for t in a0.args]
        bound, aliases = set(self._named(a0)), set()
        filters, probes, inner = {0: []}, [], []
        level1, nslot = None, 0
        max_slots = fused.RESIDENT_MAX_SLOTS if resident else fused.MAX_SLOTS
        pending = [i for i, l in enumerate(body) if not isinstance(l, Atom)]

        def add_probe(atom, negated, level):
            nonlocal nslot
            keypos = tuple(p for p, t in enumerate(atom.args)
                           if isinstance(t, Const) or not t.name.startswith("_#"))
            if not keypos or not fits(atom.pred, keypos) or nslot >= max_slots:
                return False
            probes.append(fused.Probe(atom.pred, keypos, [T(atom.args[p]) for p in keypos], negated, nslot))
            filters[level].append(("probe", nslot))
            nslot += 1
            return True

        def place(level):  # every filter goes to the shallowest level where it is evaluable
            progress = True
            while progress:
                progress = False
                for i in list(pending):
                    lit = body[i]
                    if isinstance(lit, Neg):
                        if set(self._named(lit.atom)) <= bound:
                            if not add_probe(lit.atom, True, level):
                                return False
                            pending.remove(i)
                            progress = True
                        continue
                    lb = term_vars(lit.left) <= bound
                    rb = term_vars(lit.right) <= bound
                    if lb and rb:
                        filters[level].append(("cmp", lit.op, T(lit.left), T(lit.right)))
                    elif solve_eq(lit, bound) is not None:
                        name, src = solve_eq(lit, bound)
                        filters[level].append(("alias", name, T(src)))
                        bound.add(name)
                        aliases.add(name)
                    else:
                        continue
                    pending.remove(i)
                    progress = True
            return True

        if not place(0):
            return None
        level = 0
        for i in order:
            a = body[i]
            if set(self._named(a)) <= bound:
                if not add_probe(a, False, level):
                    return None
            else:
                keypos = tuple(p for p, t in enumerate(a.args) if isinstance(t, Const) or t.name in bound)
                if (not keypos and not resident) or not fits(a.pred, keypos):
                    return None
                newvars, eq = {}, []
                for p, t in enumerate(a.args):
                    if isinstance(t, Var) and not t.name.startswith("_#") and t.name not in bound:
                        if t.name in newvars:
                            eq.append((p, newvars[t.name]))
                        else:
                            newvars[t.name] = p
                lv = fused.Level(i, keypos, [T(a.args[p]) for p in keypos], newvars, eq, a.arity)
                level += 1
                if level == 1:
                    if not resident and any(t[0] == "var" and t[1] in aliases for t in lv.key_terms):
                        return None  # level-1 keys are computed on the host from level-0 columns
                    level1 = lv
                else:
                    if nslot >= max_slots:
                        return None
                    lv.slot = nslot
                    nslot += 1
                    inner.append(lv)
                bound |= set(newvars)
                filters[level] = []
            if not place(level):
                return None
        if pending or any(isinstance(t, Var) and t.name not in bound for t in rule.head.args):
            return None
        return fused.CompiledRule(first, terms0, a0.arity, level1, inner, probes, filters,
                                  [T(t) for t in rule.head.args], rule.head.pred, self.agg.get(rule.head.pred))

    @staticmethod
    def _similar(a: int, b: int, factor: float) -> bool:
        """Are a and b within `factor` of each other (with slack for small sizes)?"""
        return (max(a, b) + 64) / (min(a, b) + 64) <= factor

    def _get_plan(self, rule: Rule, delta_at, full, delta):
        """Cached compiled plan for a rule variant; re-planned when the delta size changes by
        more than 8x or another body relation by more than 4x since planning."""
        sizes = {i: len(delta[l.pred]) if i == delta_at else len(full[l.pred])
                 for i, l in enumerate(rule.body) if isinstance(l, Atom)}
        key = (id(rule), delta_at)
        p = self.plans.get(key)
        if p is not None and all(self._similar(p["sizes"][i], n, 8 if i == delta_at else 4)
                                 for i, n in sizes.items()):
            return p["cr"]
        choice = self._choose_order(rule, delta_at, full, delta)
        cr = self._build_compiled(rule, *choice) if choice else None
        self.plans[key] = {"sizes": sizes, "cr": cr}
        self.replans += 1
        return cr

    def _mask0(self, cr, rows0):
        """Level-0 constant / repeated-variable / comparison filters as a GPU mask (no sync),
        so filtered rows contribute no level-1 candidates."""
        mask, col = None, {}

        def conj(m):
            nonlocal mask
            mask = m if mask is None else mask & m

        for p, t in enumerate(cr.terms0):
            if t[0] == "const":
                conj(rows0[:, p] == t[1])
            elif t[0] == "var":
                if t[1] in col:
                    conj(rows0[:, p] == rows0[:, col[t[1]]])
                else:
                    col[t[1]] = p
        for f in cr.filters.get(0, []):
            if f[0] == "cmp" and all(x[0] == "const" or x[1] in col for x in f[2:]):
                a, b = [rows0[:, col[x[1]]] if x[0] == "var" else x[1] for x in f[2:]]
                conj(_CMP[f[1]](a, b))
        return mask

    def _outbuf(self, pred: str):
        """The shared output buffer of pred's whole-rule kernels: (packed keys, counter words,
        capacity)."""
        b = self._out.get(pred)
        if b is None:
            cap = self._cap.get(pred, self.out_cap_init)
            # counter word 0: rows appended; word 1: widest arithmetic result over the key width
            b = self._out[pred] = (torch.empty(cap, dtype=I64, device=self.device),
                                   torch.zeros(2, dtype=torch.int32, device=self.device), cap)
        return b

    def _eval_compiled(self, rule: Rule, delta_at, full, delta) -> bool:
        """Run a rule variant as one whole-rule kernel appending to the head's shared output
        buffer. Returns False if the variant cannot be compiled (caller falls back)."""
        if self._touches_floats([rule]) or id(rule) in self.clp_rules or self._has_struct(rule):
            return False
        cr = self._get_plan(rule, delta_at, full, delta)
        if cr is None:
            return False
        a0 = rule.body[cr.first]
        rows0 = delta[a0.pred] if cr.first == delta_at else full[a0.pred].rows
        n0 = len(rows0)
        if n0 == 0:
            return True
        rows0 = rows0.contiguous()
        dev = self.device
        level1 = None
        if cr.level1:
            lv = cr.level1
            runs = full[rule.body[lv.atom].pred].index(lv.keypos, self.codec)
            if not runs:
                return True
            col0 = {}
            for p, t in enumerate(cr.terms0):
                if t[0] == "var" and t[1] not in col0:
                    col0[t[1]] = p
            lkeys = self.codec.pack([rows0[:, col0[t[1]]] if t[0] == "var" else
                                     torch.full((n0,), t[1], dtype=I64, device=dev) for t in lv.key_terms])
            mask = self._mask0(cr, rows0)
            cnts, los = [], []
            for k, _ in runs:
                lo = torch.searchsorted(k, lkeys)
                c = torch.searchsorted(k, lkeys, right=True) - lo
                cnts.append(c if mask is None else c * mask)
                los.append(lo)
            cnt = torch.cat(cnts) if len(cnts) > 1 else cnts[0]
            lo = torch.cat(los) if len(los) > 1 else los[0]
            # (per run and level-0 row: its first candidate (START), its range in the index (LO);
            # the number of candidates (TOT, kept on the GPU); the runs' rows in index order)
            level1 = ((torch.cumsum(cnt, 0) - cnt).contiguous(), lo.contiguous(), cnt.sum().reshape(1),
                      [r.contiguous() for _, r in runs])
        slot_runs = {}
        for lv in cr.inner:
            runs = full[rule.body[lv.atom].pred].index(lv.keypos, self.codec)
            if not runs:
                return True
            slot_runs[lv.slot] = [r for _, r in runs]
        for pr in cr.probes:
            runs = self.rels[pr.pred].index(pr.keypos, self.codec)
            if not runs and not pr.negated:
                return True
            slot_runs[pr.slot] = [k for k, _ in runs]
        out, cnt, cap = self._outbuf(rule.head.pred)
        if cr.agg is not None:  # the improvement filter reads the best rows: keys + values
            brows, bkeys = self._best_merged(rule.head.pred)
            known = [bkeys.contiguous(), brows[:, cr.agg[0]].contiguous()]
        else:
            known = self.rels[rule.head.pred].full_keys(self.codec)
        fused.launch(cr, B=self.codec.B, rows0=rows0, level1=level1, slot_runs=slot_runs,
                     full_keys=known, out=out, cnt=cnt, cap=cap, device=dev)
        self.fused_steps += 1
        return True

    def _widen_codec(self, bits: int):
        """Between strata: a wider uniform key width, in place. Relations keep their rows; their
        packed keys and indexes (rebuilt from rows on demand) are dropped."""
        if bits <= self.codec.B:
            return
        for rel in self.rels.values():
            for run in rel.runs:
                if run._rows is None and run.keys is not None:
                    run._rows = run.rows  # (unpack with the old width first)
                if run._rows is not None:
                    run.keys = None
                run.indexes = {}
            rel.index_cols = set()
        self._min_bits = max(self._min_bits, bits)
        self.codec = Codec(bits, self.max_pack_bits)
        self.plans = {}

    def _unpack(self, keys: torch.Tensor, arity: int) -> torch.Tensor:
        """Rows of packed full-row keys (B bits per column)."""
        B = self.codec.B
        mask = (1 << B) - 1
        cols = [(keys >> (B * (arity - 1 - i))) & mask for i in range(arity)]
        return torch.stack(cols, 1)

    # ---------------------------------------------------------------- driver
    def run(self, timeout: float | None = None):
        """Evaluate everything from the base facts. timeout: seconds this run may take (it
        sets self.deadline for the run; a deadline set beforehand counts too): past it, the run
        stops between iterations, stages and strata and raises Timeout."""
        self._replaced = False
        saved, off = self.deadline, fused.offset()
        if timeout is not None:
            d = time.perf_counter() + float(timeout)
            self.deadline = d if saved is None else min(saved, d)
        try:
            if self.timed_out:   # (a cut run left partial relations and caches: forget them)
                self._forget_partial()
            else:
                try:
                    if self._quick_run():   # (facts changed alone: the last run's schedule, no preparation)
                        return self
                except _Rebias as r:   # (as _run_retrying: a larger offset, or wider keys - then the usual run)
                    self._close_resident(None)
                    self._rebias(r.value)
                except _Widen as w:
                    if not self._widen_for(w):
                        raise RuntimeError("key width did not grow") from None
            out = self._run_retrying()
            self.timed_out = False
            return out
        except Timeout:
            self.timed_out = True
            self._close_resident(None)   # (a run cut inside the GPU-resident loop: its buffers let go now,
            if self.main_device.type == "mps":   # its kernels finished - not by the collector, mid-way
                torch.mps.synchronize()          # through a later run)
            raise
        finally:
            self.deadline = saved
            fused.set_offset(off)   # (the offset of whatever ran before in this thread: its kernels)

    def _quick_run(self) -> bool:
        """A run in which only facts changed since the last one (a page's step, a game's step):
        the last run's schedule (the strata reading what changed, in the Rust loop - its strata
        there, any other here, Engine._visit) with none of a run's preparation - the changed facts
        given to Rust as Rust relations (a carried or a page's state is one already). Detected each
        run, nothing declared: what the preparation decides must stand (the strata, the facts'
        float and wide columns, the key width, the wanted predicates), else the run is the usual
        one. True: done."""
        last = self.__dict__.get("_steps_from")
        cache, m = self._run_cache, self.__dict__.get("_core_prog")
        if last is None or not last[2] or m is None or m[1] is None or cache is None or "seen" not in cache \
                or "end" not in cache or self._pending or self.device.type != "cpu" or self._in_stages \
                or os.environ.get("PDL_SCHED", "1") == "0" or self._staged or self.clp or self.wclp \
                or last[0] != self._fact_counter and not self._quick_dirty:
            return False
        P, plan = m[1], m[2]
        end, seen = cache["end"], cache["seen"]
        lm = self.__dict__.get("_later_memo")
        if last[1] is not plan or self._strata_plan() is not plan or end[1] is not plan or end[3] != len(self.arity) \
                or lm is None or lm[0] is not plan or seen[2] != (frozenset(self.clp), frozenset(self.wclp)):
            return False
        # (what a run's preparation decides from the facts must stand: their float and wide columns -
        # the strata are compiled for them - and the key width)
        self._infer_float_cols()
        if m[0] != (id(plan), self.symbols.off, id(self.float_cols), id(self.wide_cols), len(self.arity)) \
                or self._key_bits() > self._run_bits:
            return False
        needed = self._needed()
        if end[2] != needed:
            return False
        idx, idb, later, where = P[5], lm[3], lm[4], lm[7]
        made = {}
        for p in self._quick_dirty:
            if p in idb or p in self._dense_facts or p in self._carried_tables:
                return False
            if p in idx:
                h = self._facts_core(p)
                if h is None:
                    return False
                made[p] = h
        fused.set_offset(self.symbols.off)
        if len(made) == len(self._quick_dirty) and self._quick_rust(P, plan, cache, made, needed, lm):
            return True
        cache.pop("seen"), cache.pop("end")
        # (the run's own state, as _run starts it)
        self._res = _LAZY if self.use_resident else None
        self._sum_widths, self._clp_size, self.plans = {}, {}, {}
        self.best, self._best_unstable, self._dense, self.wbest, self.wstore = {}, set(), {}, {}, {}
        self.stats = _Stats()
        self.incremental_strata = self.small_first_strata = self.core_strata = self.rules_reused = 0
        self.ivm_strata = self.same_strata = self.resident_strata = self.weighted_gpu_strata = 0
        self.weighted_gpu_info, self._ivm_deltas, self._dense_finite, self._dense_no = [], {}, [], set()
        fv = self._fact_version
        facts_then = dict(fv)
        changed = {p for p, _ in fv.items() ^ seen[0].items()}
        dirty = changed | (self._volatile ^ seen[1])
        clean = seen[3]
        self.rels = dict(end[0])
        for p in changed:   # (the changed facts' relations - Rust relations: no rows sorted or copied)
            if p in later or p not in self.arity:
                continue
            if p in made:
                h = made[p]
                rel = Relation(p, self.arity[p], self.device)
                rel.wide = self.wide_cols.get(p, frozenset())
                if self.float_cols.get(p):   # (tensor readers: rows in key order, as _base_relation has them)
                    rel.set_lazy(len(h), lambda h=h: self._dedup(torch.from_numpy(h.view()).to(self.device))[0])
                    rel.core = h
                else:
                    rel.set_core(h, self.device)
            else:
                rel = self._base_relation(p)
            self.rels[p] = rel
            cache["base"][p] = (fv.get(p, 0), rel)
        valid = set()
        R = _Run(plan, cache, needed, clean, dirty, valid, later)
        start = [where[fs] for fs in where.keys() - clean]
        order = self._rust_loop(P, R, start, changed)
        if self._dense_finite:
            if not all(fetch([torch.stack(self._dense_finite)])[0].tolist()):
                raise OverflowError("a float sum exceeds the float32 range (diverging recursion?)")
        if self._min_bits > self.codec.B:
            self._widen_codec(self._min_bits)
        cache["codec"] = self.codec
        done = set(order)
        self.looked_strata = len(order)
        valid |= clean - {plan[k][1] for k in done}
        self.cached_strata += len(plan) - len(done)
        self.stats.pending = (plan, done, needed, self.rels)
        if fv == facts_then:
            cache["seen"] = (facts_then, set(self._volatile), seen[2], frozenset(valid))
            cache["end"] = (dict(self.rels), plan, needed, len(self.arity))
            self._steps_from = (self._fact_counter, plan, True)
        self._quick_dirty = set()
        return True

    def _quick_rust(self, P, plan, cache, made, needed, lm) -> bool:
        """_quick_run's run all in Rust, when every stratum the changed facts reach is Rust's
        (CoreProgram.reaches_engine): one step of CoreProgram.steps, the changed facts given -
        no call back here while it runs. False: not taken (a stratum of the engine's in reach, or
        Rust stopped: nothing changed then)."""
        from . import core
        prog, ar, idx = P[0], P[1], P[5]
        ids = tuple(sorted(idx[p] for p in made))
        memo = P[6] if len(P) > 6 else None
        if memo is None:
            memo = {}
            P.append(memo)
        far = memo.get(ids)
        if far is None:
            far = memo[ids] = prog.reaches_engine(list(ids))
        if far:
            return False
        if needed is None:
            mask = None
        else:
            mk = self.__dict__.get("_core_mask")
            if mk is None or mk[0] is not needed or mk[1] is not plan:
                mk = self._core_mask = (needed, plan, [bool(needed & fs) for _, fs, _, _, _ in plan])
            mask = mk[2]
        cap = self.max_iterations if self._max_iterations_given or self.max_iterations is None \
            else 100 * self.max_iterations

        def base_of(name):   # (an own predicate's facts: their Rust relation, viewed - made once a version)
            core.flush_terms(self)
            h = self._facts_core(name)
            if h is None:
                rel = self._base_relation(name)
                return core._np(rel.rows, self.arity[name]) if len(rel) else None
            return h.view() if len(h) else None

        def rel_of(name):
            core.flush_terms(self)
            r = core.rel_for(self, name, ar[name])
            core.sync_terms(self)
            return r
        d = self.deadline
        terms = core.sync_terms(self)
        try:
            done, events, _ = prog.steps([], 1, self.symbols.off, cap, None if d is None else d - time.perf_counter(),
                                         self.SMALL_FIRST_ROWS, self.codec.B, rel_of, base_of, terms,
                                         [(idx[p], h) for p, h in made.items()], mask)
        except BaseException:
            core.flush_terms(self)
            prog.reset()
            raise
        core.flush_terms(self)
        if not done:
            return False
        fv = self._fact_version
        seen = cache["seen"]
        for p, h in made.items():   # (the facts' relations: those Rust relations themselves)
            rel = Relation(p, self.arity[p], self.device)
            rel.wide = self.wide_cols.get(p, frozenset())
            if self.float_cols.get(p):   # (tensor readers: rows in key order, as _base_relation has them)
                rel.set_lazy(len(h), lambda h=h: self._dedup(torch.from_numpy(h.view()).to(self.device))[0])
                rel.core = h
            else:
                rel.set_core(h, self.device)
            self.rels[p] = rel
            cache["base"][p] = (fv.get(p, 0), rel)
        R = _Run(plan, cache, needed, seen[3], set(), set(seen[3]), lm[4])
        self.stats = _Stats()
        self.core_strata = self.small_first_strata = self.incremental_strata = self.rules_reused = 0
        self._apply_core(events, R)
        self.stats.pending = (plan, {e[0] for e in events}, needed, self.rels)
        self.looked_strata = len(events)
        self.cached_strata += len(plan) - len(events)
        cache["seen"] = (dict(fv), set(self._volatile), seen[2], frozenset(R.valid))
        cache["end"] = (dict(self.rels), plan, needed, len(self.arity))
        self._quick_dirty = set()
        self._steps_from = (self._fact_counter, plan, True)
        return True

    def _facts_core(self, p):
        """p's facts as a Rust relation (pdl_core.CoreRel): the one they are (a carry, a page's
        state), else made from their rows - None if they cannot be one."""
        from . import core
        cb = self._core_base.get(p)
        if cb is not None and cb[1] == self._fact_version.get(p) and frozenset(self.float_cols.get(p, ())) <= cb[2]:
            return cb[0]
        k = self.arity[p]
        if not self.base.get(p):
            return core._rs.CoreRel(k, np.zeros((0, k), np.int64))
        rows = torch.cat(self.base[p]) if len(self.base[p]) > 1 else self.base[p][0]
        if rows.device.type != "cpu":
            return None
        if self.float_cols.get(p):
            rows = rows.clone()
            for c in self.float_cols[p]:
                rows[:, c] = self._floatify(rows[:, c])
        h = core._rs.CoreRel(k, np.ascontiguousarray(rows.numpy()))
        self._core_base[p] = (h, self._fact_version.get(p), frozenset(self.float_cols.get(p, ())))   # (kept: the
        return h                                                                                     #  same facts, the same relation)

    def _tick(self):
        """Raise Timeout if the deadline has passed (called between iterations, stages, strata)."""
        if self.stop:
            raise Timeout("the run was stopped")
        d = self.deadline
        if d is not None and time.perf_counter() > d:
            raise Timeout(f"the run went past its deadline ({time.perf_counter() - d:.3f} s over)")

    def _forget_partial(self):
        """After a Timeout: nothing a cut run derived or cached is reused."""
        self._run_cache = None
        for k in ("_memo", "_stratum_cache", "_results"):
            if isinstance(getattr(self, k, None), dict):
                getattr(self, k).clear()

    def _run_retrying(self):
        while True:
            try:
                return self._run()
            except resident.Relayout:  # a relation outgrew the GPU-resident key layout
                self._close_resident(None)
            except _Rebias as r:  # a negative integer this run's ids cannot hold: a larger offset
                self._close_resident(None)
                self._rebias(r.value)
                continue
            except _Widen as w:  # arithmetic outgrew the key width: start over with wider keys
                if not self._widen_for(w):
                    raise RuntimeError("key width did not grow") from None

    def _widen_for(self, w) -> bool:
        """Wider keys (or a larger integer offset) for what _Widen w reports: the next run
        holds it. False: they are already that wide."""
        self._close_resident(None)
        if w.bits >= fused.NEG_CODE:   # (a kernel's negative integer of b bits: a larger offset)
            b = w.bits - fused.NEG_CODE
            self._rebias(-((1 << b) - 1) if b > 0 else None)
            return True
        if w.node is not None:  # one width class of the GPU-resident layout
            cm = self._col_min_bits
            if cm.get(w.node, 0) >= w.bits + 1:
                return False
            cm[w.node] = w.bits + 1
            # (the tensor path packs these values too: its uniform width must hold them)
            self._min_bits = max(self._min_bits, w.bits + 2)
            return True
        if w.bits + 2 <= self._min_bits:
            return False
        self._min_bits = w.bits + 2  # some headroom, so further growth rarely restarts
        return True

    def _rebias(self, value):
        """Start over with a larger integer offset (a negative integer below -off appeared:
        value, or None if a kernel saw one without its value): every integer id grows by twice
        the difference - in the base facts (their ground columns), the pending ones and inside
        terms - and the run continues on the tensor path (the kernels keep offset 0)."""
        old = self.symbols.off
        need = -value if value is not None else 0
        # (small: every bit of offset widens integer ids and so the packed keys; grown 16x at a
        # time, so that a value creeping down restarts the run only a few times)
        new = min(INT_LIMIT, max(old * 16, 1 << (need.bit_length() + 1)) if value is not None
                  else max(old * 16, 1 << 20))
        if new <= old or need > new:
            raise RuntimeError("the integer offset did not grow")
        if any(op == "sum" for op in self.wclp.values()):
            raise ValueError("weighted sum(...) predicates take non-negative integers only, and this "
                             "program has negative integers")
        d = 2 * (new - old)

        def shift(t, p):
            g = self.clp[p][0] if p in self.clp else t.shape[1]   # (constrained: ground columns)
            t = t.clone()
            c = t[:, :g]
            t[:, :g] = torch.where((c >= 0) & ((c & 1) == 0), c + d, c)
            return t
        for p in list(self.base):
            self.base[p] = [shift(t, p) for t in self.base[p]]
            g = self.clp[p][0] if p in self.clp else None
            self._base_stats[p] = []
            for t in self.base[p]:
                self._note_base(p, t.cpu(), g)
        for p in list(self._pending):
            self._pending[p] = [shift(t, p) for t in self._pending[p]]
        self.symbols.shift_ints(d)
        self.symbols.off = new
        fused.set_offset(new)
        self._neg = []
        self.plans = {}            # (compiled with the old offset)
        self._no_dense = set()     # (decided on the old ids: a negative group value was outside)
        self.weighted_gpu = False  # (pdl/wgpu.py's kernels keep offset 0)
        self._replaced = True

    def _check_unknown(self):
        """unknown = error: a predicate used in a rule body with no rules, no facts and no
        dynamic declaration is an error, as calling an unknown procedure is in Prolog."""
        if self.unknown != "error":
            return
        defined = {r.head.pred for r in self.rules} | self._fed | self._dynamic
        for pred, n, by, bn in self._used:
            if pred not in defined and "__" not in pred and "__" not in by:
                from .render import base_name
                name, b = base_name(pred), base_name(by)
                k, bk = (0 if pred.endswith("#0") else n), (0 if by.endswith("#0") else bn)
                raise UnknownPredicate(
                    f"Unknown procedure: {name}/{k} (used by {b}/{bk}); a predicate whose facts come "
                    f"later is declared with :- dynamic {name}/{k}.")

    def _run(self):
        """One evaluation from the base facts (run() retries it with wider keys if needed)."""
        self._check_unknown()
        fused.set_offset(self.symbols.off)   # (kernels compiled during this run hold this offset)
        self._plan_stages()   # (stage-indexed recursion: its per-stage rules, before any analysis)
        for r in self.rules:
            if r.demand_only:
                raise RuntimeError(f"rule {r} binds {', '.join(r.demand_only)} only when a call binds "
                                   "its head's arguments: evaluate it on demand (demand(true) / magic sets)")
        if self.max_iterations is None:
            m = self.__dict__.get("_struct_any")
            if m is None or m[0] != self._rules_sig():
                m = self._struct_any = (self._rules_sig(), any(self._has_struct(r) for r in self.rules))
            if m[1]:
                self.max_iterations = 10_000    # (rules that build terms may never reach a fixpoint)
        self._res = None
        self._sum_widths = {}   # counted pred -> its group columns' widths (False: too wide; see _sum_reduce_g)
        wgpu.prepare(self)  # skeleton rules of weighted strata (before widths / float columns)
        self._infer_float_cols()
        self._sync_stage_cols()
        self._clp_Kv = self._clp_K() if self.clp else 0
        self._metal_clp = self.device.type == "mps" and hasattr(torch.mps, "compile_shader") and self.fused \
            and not self.symbols.off   # (its kernels read ground integers with offset 0)
        self._clp_size = {}
        # (the key width only grows from run to run: a width that held every value before holds
        # them still, and the run cache - which a new width drops - survives values that come and
        # go in size, as a page's random seed and clock do)
        bits = self._key_bits()
        if self._run_cache is not None:   # (the width the last run ended with: it may have widened while running)
            self._run_bits = max(self._run_bits, self._run_cache["codec"].B)
        if bits > self._run_bits:   # (widened: with headroom, so values creeping up rarely widen again)
            widest = max(self.arity.values(), default=1)   # (never so wide that the widest no longer packs)
            room = 2 if widest * (bits + 2) <= self.max_pack_bits or (bits + 2) * 2 <= self.max_pack_bits and \
                widest * bits > self.max_pack_bits else 0
            self._run_bits = bits + room
        cache = self._run_reuse(self._run_bits)
        self.plans = {}
        self.best, self._best_unstable = {}, set()
        self._dense = {}   # min / max pred -> its best value per group id (see _improve_dense)
        self.wbest = {}  # weighted pred -> its current best rows (one per key), while evaluating
        self.wstore = {}  # weighted pred -> {"buf": tables (row = table id), "n": tables stored}
        plan = self._strata_plan()
        m = self.__dict__.get("_later_memo")
        if m is None or m[0] is not plan or m[1] != len(self.arity) or m[2] != self.memo:
            idb = {r.head.pred for r in self.rules}
            # (a stratum's own predicates: their base relations made only if it is evaluated - most
            # are reused from the run cache, and a predicate's facts are deduplicated to make one)
            later = set().union(*(fs for _, fs, _, _, _ in plan)) & idb if self.memo else set()
            readers: dict = {}   # pred -> the strata (plan positions) that read it
            for k, (_, _, _, reads, _) in enumerate(plan):
                for q in reads:
                    readers.setdefault(q, []).append(k)
            m = self._later_memo = (plan, len(self.arity), self.memo, idb, later, readers,
                                    [p for p in self.arity if p in idb and p not in later],
                                    {fs: k for k, (_, fs, *_) in enumerate(plan)})
        idb, later, readers, idb_free, where = m[3], m[4], m[5], m[6], m[7]
        needed = self._needed()
        # (only what changed is looked at again: a stratum whose cached result held for its inputs
        # at the last run - "valid" - and none of whose inputs changed since is that result, no key
        # made; dirty: the predicates whose facts, volatility or result changed since that run)
        seen, valid, dirty = cache.pop("seen", None), set(), set()
        fv = self._fact_version
        clean = frozenset()
        changed = None
        if seen is not None and self.memo and seen[2] == (frozenset(self.clp), frozenset(self.wclp)):
            changed = {p for p, _ in fv.items() ^ seen[0].items()}
            dirty = changed | (self._volatile ^ seen[1])
            clean = seen[3]
        # (the schedule: a run like the last one - the same strata and wanted predicates, its end
        # kept - starts from the relations it ended with and looks only at the strata whose inputs
        # changed, their readers in turn as their results change; PDL_SCHED=0: every stratum)
        end = cache.pop("end", None)
        fast = end is not None and changed is not None and end[1] is plan and end[2] == needed and \
            end[3] == len(self.arity) and os.environ.get("PDL_SCHED", "1") != "0"
        if fast:
            self.rels = dict(end[0])
            base_preds = [p for p in changed if p in self.arity and p not in later] + idb_free
            gone = self.arity.keys() - self.rels.keys()   # (predicates the engine came to know since: made now)
            if gone:
                base_preds += [p for p in gone if p not in later]
                for p in gone & later:
                    self.rels[p] = self._base_relation(p)
        else:
            self.rels = {}
            base_preds = self.arity
        for p in base_preds:   # base relations: those of unchanged facts as they were
            if p in later:
                continue
            v = self._fact_version.get(p, 0)
            hit = cache["base"].get(p)
            if p not in idb and hit is not None and hit[0] == v:
                self.rels[p] = hit[1]
            else:
                self.rels[p] = self._base_relation(p)
                if p not in idb:
                    cache["base"][p] = (v, self.rels[p])
        self._pending = {}
        self.stats = _Stats()
        self.incremental_strata = 0
        self.small_first_strata = 0
        self.core_strata = 0
        self.rules_reused = 0
        self.ivm_strata = 0
        self.same_strata = 0   # (strata evaluated again whose rows came out as before: see _same_result)
        self._ivm_deltas = {}   # p -> (its last relation, this run's, rows gone, rows new): see _rows_delta
        self.resident_strata = 0
        self.weighted_gpu_strata = 0
        self.weighted_gpu_info = []  # per GPU-table stratum: keys, edges, levels, cyclic block
        self._res = _LAZY if self.use_resident else None   # (built when a stratum first asks)
        self._dense_finite = []   # (dense float sums: are they finite? read once, at the end)
        self._dense_no = set()    # (rules the dense path declined in this run: not tried again)
        facts_then = dict(fv)
        done = set()

        def scheduled():   # (the strata to look at, in order: not valid, or reading what changed)
            heap = [where[fs] for fs in where.keys() - clean]
            for q in dirty:
                heap += readers.get(q, ())
            heapq.heapify(heap)
            handled = set(dirty)
            while heap:
                k = heapq.heappop(heap)
                if k in done:
                    continue
                done.add(k)
                yield k
                if len(dirty) != len(handled):   # (results that changed: their readers after it)
                    for q in dirty - handled:
                        for j in readers.get(q, ()):
                            if j > k and j not in done:
                                heapq.heappush(heap, j)
                    handled |= dirty
        looked = 0
        R = _Run(plan, cache, needed, clean, dirty, valid, later)
        P = self._core_program(plan)
        if P is not None:   # (the loop in Rust: its strata there, the others here - Engine._visit)
            if fast:
                start = [where[fs] for fs in where.keys() - clean]
            else:   # (every stratum, Rust's copies forgotten: the relations are made anew)
                P[0].reset()
                start = list(range(len(plan)))
            order = self._rust_loop(P, R, start, changed if fast else None)
            done.update(order)
            looked = len(order)
        else:
            m = self.__dict__.get("_core_prog")
            if m is not None and m[1] is not None:   # (relations changed here: Rust's copies forgotten)
                m[1][0].reset()
            for k in (scheduled() if fast else range(len(plan))):
                self.stats.k = k
                looked += 1
                if not looked & 31:   # (the deadline, every 32 strata looked at - each evaluated one checks it too)
                    self._tick()
                self._visit(k, R)
        if self._dense_finite:   # (one read for all of this run's dense float sums)
            if not all(fetch([torch.stack(self._dense_finite)])[0].tolist()):
                raise OverflowError("a float sum exceeds the float32 range (diverging recursion?)")
        if self._min_bits > self.codec.B:   # (a stratum asked for wider keys and was retried:
            self._widen_codec(self._min_bits)  # the width the next run starts with, so it can reuse this)
        cache["codec"] = self.codec
        self.looked_strata = looked   # (strata looked at in this run: all of them, or the schedule's)
        if fast:   # (the strata not looked at: their cached results, valid still; their stats made when read)
            seen_fs = {plan[k][1] for k in done}
            valid |= clean - seen_fs
            self.cached_strata += len(plan) - len(done)
            self.stats.pending = (plan, done, needed, self.rels)
        if fv == facts_then:   # (the facts as the strata saw them: what the next run compares with)
            cache["seen"] = (facts_then, set(self._volatile), (frozenset(self.clp), frozenset(self.wclp)), frozenset(valid))
            cache["end"] = (dict(self.rels), plan, needed, len(self.arity))
            self._steps_from = (self._fact_counter, plan, P is not None)   # (Engine.steps: the run it may go on from)
            self._quick_dirty = set()
        if self._res is not None:  # results are back in self.rels: free the GPU hash tables
            r = self._res
            self.resident_info = {k: getattr(r, k, 0) for k in
                                  ("checkpoints", "rollbacks", "max_pieces", "sync_iterations", "fused_launches")}
            self._close_resident(None)  # break DevRel <-> Resident cycles so GPU memory is freed now
        return self

    # The run's loop in Rust (pdl_core.CoreProgram): a run like the last one (Engine._run's
    # schedule) goes there - the strata the Rust path can run evaluated there, their results kept
    # there (each relation here reading its rows when first asked), the others looked at here
    # (Engine._visit) when the loop reaches them. PDL_RUSTLOOP=0: the loop here.
    def _core_program(self, plan):
        """(the CoreProgram of this plan, arities by name, the own predicates with base facts),
        or None (no Rust, nothing for it to run, or turned off). Made again when the plan, the
        integers' offset or the float and wide columns change."""
        from . import core
        if not (core.available() and os.environ.get("PDL_RUSTLOOP", "1") != "0" and self.memo and self.small
                and self.small_first and self.main_device.type == "cpu" and not self._in_stages):
            return None
        key = (id(plan), self.symbols.off, id(self.float_cols), id(self.wide_cols), len(self.arity))
        m = self.__dict__.get("_core_prog")
        if m is not None and m[0] == key and m[2] is plan:
            return m[1]
        names = list(self.arity)
        idx = {p: i for i, p in enumerate(names)}
        ar = dict(self.arity)
        entries, keep, any_rust = [], [], False
        for k, (scc, fs, rules, reads, inputs) in enumerate(plan):
            rust = None
            st = None
            if set(scc) & self.agg.keys() and fs not in self._staged:   # (a minimax recursion is refused,
                # as _eval_stratum_here does; a stage-indexed one is no recursion: _eval_staged)
                self._check_minmax_rules(scc, rules)
            if fs not in self._staged and self.paths.of(scc, self.arity)[0] in ("auto", "tuple") \
                    and not set(scc) & (self.clp.keys() | self.wclp.keys()):   # (sums: the planner says which)
                st = core.compile_stratum(self, scc, rules)
                if st is not None:
                    for q in st.inputs:
                        if q not in idx:
                            idx[q] = len(names)
                            names.append(q)
                            ar[q] = st.arity[q]
                    narrow = [[c for c in range(st.arity[p]) if c not in self.wide_cols.get(p, ())] for p in scc]
                    rust = (st.st, st.host, narrow, dense.MIN_WORK if self._dense_sum_stratum(scc, rules) else None)
                    keep.append(st)
                    any_rust = True
            for q in list(scc) + list(reads):
                if q not in idx:
                    idx[q] = len(names)
                    names.append(q)
                    ar[q] = self.arity.get(q, 1)
            if rust is not None:   # (a Rust stratum: what its plan reads - a negated projection is a lookup in
                # its source, not a read of it: core_ir.projections - and a collect table's aux relation)
                rd = set(st.inputs) | {core._collect_table(q)[0] for q in st.inputs if q.startswith("@collect/")} \
                    | set(scc)   # (and its own predicates: their facts changing reruns it)
                rd = [q for q in rd if q in idx]
            else:
                rd = reads
            entries.append(([idx[p] for p in scc], [idx[q] for q in rd], rust))
        P = None
        if any_rust:
            prog = core._rs.CoreProgram(names, entries, self.SMALL_FIRST_ROWS)
            later = set().union(*(fs for _, fs, _, _, _ in plan))
            P = [prog, ar, None, keep, later, idx]   # (P[2]: the own predicates with base facts, as last told)
        self._core_prog = (key, P, plan)
        return P

    def _rust_loop(self, P, R, start, changed) -> list:
        """A run's strata through the Rust loop: the strata it looked at, in order."""
        from . import core
        prog, ar = P[0], P[1]
        base = frozenset(p for p in P[4] if self.base.get(p)) if changed is None or P[2] is None or changed & P[4] else P[2]
        if base != P[2]:
            prog.set_base(list(base))
            P[2] = base
        needed = R.needed
        if needed is None:
            mask = None
        else:
            m = self.__dict__.get("_core_mask")
            if m is None or m[0] is not needed or m[1] is not R.plan:
                m = self._core_mask = (needed, R.plan, [bool(needed & fs) for _, fs, _, _, _ in R.plan])
            mask = m[2]

        # (terms made in Rust: written to the symbol table before Python looks at anything, the
        # table's own new entries mirrored after - core.sync_terms, core.flush_terms)
        def visit(k):
            core.flush_terms(self)
            self.stats.k = k
            try:
                return self._visit(k, R)
            finally:
                core.sync_terms(self)

        def apply(events):
            core.flush_terms(self)
            try:
                return self._apply_core(events, R)
            finally:
                core.sync_terms(self)

        def base_of(name):   # (an own predicate's facts: their Rust relation, viewed - made once a version)
            core.flush_terms(self)
            h = self._facts_core(name)
            if h is None:
                rel = self._base_relation(name)
                return core._np(rel.rows, self.arity[name]) if len(rel) else None
            return h.view() if len(h) else None

        def rel_of(name):
            core.flush_terms(self)
            r = core.rel_for(self, name, ar[name])
            core.sync_terms(self)
            return r
        cap = self.max_iterations if self._max_iterations_given or self.max_iterations is None \
            else 100 * self.max_iterations
        d = self.deadline
        terms = core.sync_terms(self)
        try:
            looked = prog.run(start, list(R.dirty), mask, self.symbols.off, cap, None if d is None else d - time.perf_counter(),
                              self.SMALL_FIRST_ROWS, visit, apply, rel_of, base_of, terms, changed is None)
            core.flush_terms(self)
            return looked
        except BaseException as x:
            core.flush_terms(self)
            prog.reset()   # (a run cut short: what Rust kept may not be the engine's)
            if isinstance(x, ArithmeticError) and len(x.args) == 2 and x.args[0] == "rebias":
                raise _Rebias(x.args[1]) from None
            if isinstance(x, ValueError) and len(x.args) == 2 and x.args[0] == "cycle":   # (a recursive sum's)
                raise RuntimeError(core.SUM_CYCLE.format(scc="a counting stratum", n=x.args[1])) from None
            if isinstance(x, ValueError) and len(x.args) == 2 and x.args[0] == "limit":
                raise RuntimeError(f"no fixpoint after {x.args[1]} iterations (diverging arithmetic, max over a "
                                   "growing cycle, or terms that keep growing: bound the recursion, or evaluate on "
                                   "demand?)") from None
            if isinstance(x, TimeoutError) and not isinstance(x, Timeout):
                self._tick()
            raise

    def _apply_core(self, events, R) -> list:
        """What the Rust loop's strata did (events: per stratum, its predicates with their new
        relation - None: the same rows - their largest narrow id and rows gained, its levels and
        seconds), made the engine's: relations (read from Rust when asked), versions,
        volatility, the run cache, the statistics. Returns the predicates whose volatility
        changed (their readers to look at)."""
        vol_changed = []
        cache = R.cache["strata"]
        rels, outv, dirty, volatile, B = self.rels, self._out_version, R.dirty, self._volatile, self.codec.B
        arity, wide, dev, agg = self.arity, self.wide_cols, self.device, self.agg
        for k, preds, levels, secs in events:
            scc, fs, rules, reads, inputs = R.plan[k]
            for p, h, top, gained in preds:
                if top >= 0 and top >> B:   # (term ids outgrew the keys: the run again, wider)
                    raise _Widen(top.bit_length())
                if h is not None:
                    rels[p] = Relation.of_core(p, arity[p], dev, h, wide.get(p, frozenset()))
                    self._version_counter += 1
                    outv[p] = self._version_counter
                    dirty.add(p)
                    if p not in agg:
                        self.small_steps += gained
            vol = not volatile.isdisjoint(reads - fs) if volatile else False
            if volatile or vol:
                for p in scc:
                    if (p in volatile) != vol:
                        (volatile.add if vol else volatile.discard)(p)
                        dirty.add(p)
                        vol_changed.append(p)
            R.valid.add(fs)
            mine = {p: rels[p] for p in scc}   # (one dict: the run cache's and the statistics')
            cache[fs] = (None, mine, {}, None, {p: outv.get(p, 0) for p in scc}, vol)
            self.stats.k = k
            self.stats.append(_RustStats(scc, mine, int(levels), secs))
            self.core_strata += 1
        return vol_changed

    def _visit(self, k, R) -> list:
        """Look at the run's stratum k (R: the run's state, _Run): its relations as cached, if
        nothing it reads changed; else evaluated (or taken from a result for the same inputs).
        Returns the predicates whose results it changed (they are in R.dirty now)."""
        scc, fs, rules, reads, inputs = R.plan[k]
        cache, needed, clean, dirty, valid, later = R.cache, R.needed, R.clean, R.dirty, R.valid, R.later
        before = len(dirty)
        fresh = fs in clean and not (dirty and reads & dirty)
        if needed is not None and not needed & fs:   # (nothing wanted reads it: not run)
            for p in scc:
                self.rels[p] = self._base_relation(p)
            if fresh:   # (its cached result still holds: valid for the next run that wants it)
                valid.add(fs)
            return [p for p in scc if p in dirty] if len(dirty) != before else []
        if fresh:   # (valid, nothing it reads changed: its relations, as in the last run)
            got = cache["strata"][fs][1]
            self.rels.update(got)
            self.cached_strata += 1
            self.stats.append(_CachedStats(scc, got))
            valid.add(fs)
            return [p for p in scc if p in dirty] if len(dirty) != before else []
        was = {p: (self._out_version.get(p), p in self._volatile) for p in scc}
        valid.add(fs)
        key = self._stratum_inputs(scc, rules, inputs)
        hit = cache["strata"].get(fs)
        alts = cache.setdefault("alt", {}).setdefault(fs, {})
        if (hit is None or hit[0] != key) and key in alts:   # (inputs it had a few runs ago: that result)
            back = alts.pop(key)
            cache["alt_rows"] = cache.get("alt_rows", 0) - sum(
                r._count if r._lazy_count is None else 0 for r in back[1].values())
            if hit is not None:
                self._keep_alternative(cache, fs, hit)
            hit = cache["strata"][fs] = back
        if hit is not None and hit[0] == key:   # (its inputs are as they were: its relations too)
            for p in scc:
                self.rels[p] = hit[1][p]
                if len(hit) > 4:
                    self._out_version[p] = hit[4][p]
                    (self._volatile.add if hit[5] else self._volatile.discard)(p)
            self.cached_strata += 1
            self.stats.append(_CachedStats(scc, hit[1]))
            dirty.update(p for p in scc if len(hit) <= 4 or was[p] != (self._out_version.get(p), p in self._volatile))
            return [p for p in scc if p in dirty] if len(dirty) != before else []
        for p in scc:   # (evaluated: from its base facts)
            if p in later:
                self.rels[p] = self._base_relation(p)
        if hit is None or not (self.incremental_min and self._eval_min_incremental(scc, rules, hit)
                               or self.ivm and (self._eval_ivm(scc, rules, hit) or self._eval_ivm_grow(scc, rules, hit))):
            t1 = time.perf_counter()
            # (a stage-indexed component: its stages brought up to date one by one, where they
            # can - unless that took longer than from scratch lately: then not for a while)
            staged = self.ivm and self.ivm_stages and fs in self._staged and hit is not None
            if staged:
                wait, nxt = self._ivm_wait.get(fs, (0, 1))
                if wait:
                    self._ivm_wait[fs] = (wait - 1, nxt)
                    staged = False
            self._staged_hit = hit if staged else None
            n0 = self.ivm_strata
            self._eval_stratum(scc, rules)
            took = time.perf_counter() - t1
            if staged and self.ivm_strata > n0:
                full = self._ivm_full.get(fs)
                self._ivm_wait[fs] = (nxt, min(self.IVM_MAX_WAIT, 2 * nxt)) \
                    if full is not None and took > full and self.ivm_backoff else (0, 1)
            else:
                self._ivm_full[fs] = took   # (what from scratch costs it: see _eval_ivm)
        self._version_counter += 1
        same = self.memo and hit is not None and len(hit) > 4 and self._same_result(scc, hit)
        for p in scc:   # (the same rows as before: the same version - what reads them is not run again)
            if same:
                self.rels[p] = hit[1][p]
                self._out_version[p] = hit[4][p]
            else:
                self._out_version[p] = self._version_counter
        self.same_strata += same
        # (with the relations it read: a min / max stratum's next run may start from these)
        if hit is not None:
            self._keep_alternative(cache, fs, hit)
        ins = reads - fs
        vol = bool(ins & self._volatile)   # (from a simulation's state)
        for p in scc:
            (self._volatile.add if vol else self._volatile.discard)(p)
        dirty.update(p for p in scc if was[p] != (self._out_version.get(p), p in self._volatile))
        cache["strata"][fs] = (key, {p: self.rels[p] for p in scc},
                               {q: self.rels[q] for q in ins if q in self.rels},
                               self._min_graphs.pop(fs, None), {p: self._out_version[p] for p in scc}, vol)
        return [p for p in scc if p in dirty] if len(dirty) != before else []

    ALTERNATIVES = 4            # results kept per stratum besides the last (its inputs as they were)
    ALTERNATIVE_ROWS = 12_000_000   # (and at most so many rows in all of them)

    def _keep_alternative(self, cache, fs, entry):
        """Keep a stratum's earlier result (for inputs that may come back: a slider moved back,
        a toggle), the oldest dropped past ALTERNATIVES per stratum or the row budget."""
        if len(entry) > 5 and entry[5]:   # (a simulation's: its inputs never come back)
            return
        if len(entry) > 3 and entry[3] is not None:   # (a min / max stratum kept as a graph: brought up to date
            return                                    # in place, its own way - pdl/minpath.py - not kept apart)
        alts = cache.setdefault("alt", {}).setdefault(fs, {})
        size = lambda e: sum(r._count if r._lazy_count is None else 0 for r in e[1].values())
        if entry[0] in alts:
            cache["alt_rows"] = cache.get("alt_rows", 0) - size(alts.pop(entry[0]))
        alts[entry[0]] = entry
        cache["alt_rows"] = cache.get("alt_rows", 0) + size(entry)   # (a running total of the rows kept)
        while len(alts) > self.ALTERNATIVES or (cache["alt_rows"] > self.ALTERNATIVE_ROWS and alts):
            cache["alt_rows"] -= size(alts.pop(next(iter(alts))))

    def _same_result(self, scc, hit) -> bool:
        """Did the stratum just evaluated give the rows it gave last time (hit), every one of its
        predicates? Then its relations and versions are kept, and what reads them is a cache hit
        (early cutoff: a step that changes an input which changes nothing downstream reruns
        nothing downstream). Rows in another order are the same set (up to SAME_SET_ROWS rows: a
        stratum that changed paths gives its rows in another order); tables: not the same."""
        for p in scc:
            if p in self.clp or p in self.wclp:   # (constrained, weighted: rows name tables made each run)
                return False
            old, new = hit[1].get(p), self.rels.get(p)
            if old is None or new is None:
                return False
            if old is new:
                continue
            if old.core is not None and new.core is not None:   # (both Rust's: compared there)
                if not old.core.same_set(new.core):
                    return False
                continue
            if old.dense is not None or new.dense is not None or old._lazy_count is not None or new._lazy_count is not None:
                return False
            if len(old) != len(new):
                return False
            a, b = old.rows, new.rows
            if a.shape != b.shape or a.device != b.device:
                return False
            if not bool(torch.equal(a, b)):
                if len(a) > self.SAME_SET_ROWS or len(a) < 2 or not bool(torch.equal(a.sum(0), b.sum(0))):
                    return False   # (column sums differ: other rows - most changes end here, cheaply)
                if not bool(torch.equal(torch.unique(a, dim=0), torch.unique(b, dim=0))):   # (sorted: as sets)
                    return False
        return True

    SAME_SET_ROWS = 1 << 14

    def _strata_plan(self) -> list:
        """The strata in evaluation order, each (its predicates, as a set, its rules, the
        predicates it reads, those sorted) - made again only when the rules change."""
        m = self.__dict__.get("_strata_memo")
        if self.memo and m is not None and m[0] == self._rules_sig():
            return m[1]
        out = []
        for scc in stratify(self._program_rules()):
            s = set(scc)
            rules = [r for r in self.rules if r.head.pred in s]
            reads = frozenset(self._reads(scc, rules))
            out.append((scc, frozenset(scc), rules, reads, tuple(sorted(reads))))
        self._strata_memo = (self._rules_sig(), out)
        return out

    def _needed(self) -> set | None:
        """The predicates the wanted ones depend on (themselves included), or None: all."""
        if self.wanted is None:
            return None
        m = self.__dict__.get("_needed_memo")
        key = frozenset(self.wanted)
        if self.memo and m is not None and m[1] == key and m[0] == self._rules_sig():
            return m[2]
        out = self._needed_made()
        self._needed_memo = (self._rules_sig(), key, out)
        return out

    def _needed_made(self) -> set:
        deps: dict = {}
        for r in self.rules:
            deps.setdefault(r.head.pred, set()).update(self._reads([r.head.pred], [r]))
        out, todo = set(), [p for p in self.wanted]
        while todo:
            p = todo.pop()
            if p not in out:
                out.add(p)
                todo.extend(deps.get(p, ()))
        return out

    def _key_bits(self) -> int:
        """The key width B of a run: the bits of the largest id that can land in a packed column
        (from the facts' statistics, string / term ids and rule constants), room for the ranks
        of wide columns, headroom for terms made while running and for later update()s, and at
        least what earlier runs had to widen to."""
        max_id = max(self.symbols.max_string_id, self._rule_max_id)
        memo = self.__dict__.setdefault("_bits_memo", {})   # (a chunk's largest id: once per chunk)
        per = self.__dict__.setdefault("_bits_pred", {})    # (a predicate's: while its chunks are the same)
        flag = bool(self.has_floats or self.wide_cols)
        # (a step changes a few predicates' facts: those alone looked at - the width only grows from
        # run to run, so their largest ids with the largest seen before - unless what it reads did)
        wsig = (flag, id(self.wide_cols))   # (wide_cols is made anew when it changes)
        kb = self.__dict__.get("_kb_last")
        dirty, self._kb_dirty = self._kb_dirty, set()
        full = kb is None or kb[0] != wsig
        if not full:
            max_id = max(max_id, kb[1])
        n = 0
        for p in (self._base_stats if full else [q for q in dirty if q in self._base_stats]):
            stats = self._base_stats[p]
            n += len(stats)
            wide = self.wide_cols.get(p, ())
            got = per.get(p)
            if got is not None and got[0] is stats and got[1] == len(stats) and got[2] == flag and got[3] == wide:
                max_id = max(max_id, got[4])
                continue
            narrow = tuple(c for c in range(self.arity[p]) if c not in wide)
            top = -1
            for _, nf, allmax, _, _ in stats:
                a = nf if flag else allmax
                g = memo.get(id(a))
                if g is None or g[0] is not a or g[1] != narrow:
                    m = a[list(narrow)]
                    g = memo[id(a)] = (a, narrow, int(m.max()) if len(m) else -1)
                top = max(top, g[2])
            per[p] = (stats, len(stats), flag, wide, top)
            max_id = max(max_id, top)
        self._kb_last = (wsig, max_id)
        # (the rest is made from the largest id, the strata, the wide columns' facts and the widths
        # earlier runs needed: as the last time, the same answer)
        plan = self._strata_plan()
        akey = (max_id, wsig, id(plan), self._min_bits, len(self.arity), frozenset(self.clp) | frozenset(self.wclp),
                tuple(self._fact_version.get(p, 0) for p in self.wide_cols))
        got = self.__dict__.get("_kb_answer")
        if got is not None and got[0] == akey and self.memo:
            return got[1]
        bits = self._key_bits_rest(max_id, memo, per)
        self._kb_answer = (akey, bits)
        return bits

    def _key_bits_rest(self, max_id, memo, per) -> int:
        """_key_bits from the largest id on."""
        if len(memo) > self.__dict__.get("_kb_memo_cap", 256):   # (chunks gone: forgotten)
            live = {id(st[1]) for s in self._base_stats.values() for st in s} | \
                   {id(st[2]) for s in self._base_stats.values() for st in s}
            for k in [k for k in memo if k not in live]:
                del memo[k]
            self._kb_memo_cap = 4 * len(memo) + 256
        bits = max_id.bit_length()
        plan = self._strata_plan()
        ckey = (plan, frozenset(self.clp) | frozenset(self.wclp))   # (_rekeyable reads them)
        m = self.__dict__.get("_struct_memo")
        if self.term_headroom and (m is None or m[0][0] is not plan or m[0][1] != ckey[1]):
            self._struct_memo = (ckey, any(self._has_struct(r) and not self._rekeyable(scc)
                                           for scc, _, rules, _, _ in plan for r in rules))
        if self.term_headroom and self._struct_memo[1]:
            # rules that make terms intern new ids as they run, in a stratum that cannot
            # widen its keys in place (_rekey): room for 2^term_headroom times as many ids,
            # so the run rarely starts over with wider keys (_Widen)
            bits = max(bits, max_id.bit_length() + self.term_headroom)
        memo = self._rank_bits
        for p, cols in self.wide_cols.items():  # the resident loop keys wide columns by rank
            if p in self.base and p not in self._dense_facts and p not in self._carried_tables:   # (tables: never keyed by rank)
                key = (p, self._fact_version.get(p, 0), tuple(sorted(cols)))
                if key not in memo:   # (remembered while the facts stay the same)
                    data = torch.cat(self.base[p])
                    memo[key] = max((len(torch.unique(data[:, c])).bit_length() for c in cols), default=0)
                bits = max(bits, memo[key])
        widest = max(self.arity.values(), default=1)
        if widest * (bits + 1) <= self.max_pack_bits:
            bits += 1  # headroom: later update()s may add constants up to twice the current range
        # (widths demanded by earlier runs carry their own headroom: a run after one that
        # widened has the same width again - and can reuse that run's cache)
        bits = max(bits, self._min_bits)
        return bits

    def _run_reuse(self, bits: int) -> dict:
        """The run cache, if this run can reuse it: the same rules, float and wide columns,
        device and key width (keys and indexes depend on it) - then the codec too. Else a new,
        empty one. It holds the base relations of unchanged facts and the relations of strata
        whose inputs are unchanged, on the device with their keys and indexes: a program run
        again with new facts for one relation (a game's units, each frame) recomputes only
        what depends on them."""
        sig = (self._rules_sig(), tuple(sorted((p, tuple(sorted(c))) for p, c in self.float_cols.items())),
               tuple(sorted((p, tuple(sorted(c))) for p, c in self.wide_cols.items())), self.has_floats,
               str(self.main_device), self.max_pack_bits, self.symbols.off)   # (ids depend on the offset)
        c = self._run_cache
        if c is not None and c["sig"] == sig and c["codec"].B == bits:
            self.codec = c["codec"]
            return c
        self.codec = Codec(bits, self.max_pack_bits)
        self._run_cache = {"sig": sig, "codec": self.codec, "base": {}, "strata": {}}
        return self._run_cache

    def _stratum_inputs(self, scc, rules, reads=None) -> tuple:
        """What a stratum's result depends on: the versions of the facts of its predicates and
        of every relation it reads (facts, or an earlier stratum's output). reads: the
        predicates it reads, sorted (else found from the rules)."""
        out = []
        for q in (reads if reads is not None else sorted(self._reads(scc, rules))):
            out.append((q, self._content_version(q), self._out_version.get(q, 0) if q not in scc else 0))
        return tuple(out)

    def _content_version(self, q):
        """q's facts' version - by their content where it is a plain set of rows (the program's
        own facts too, so that facts set back to them later are the same version)."""
        v = self._fact_version.get(q, 0)
        if isinstance(v, int) and v and q in self.base and q not in self._volatile and q not in self.clp:
            memo = self.__dict__.setdefault("_content_memo", {})   # (q -> (version, its content key): the last)
            if memo.get(q, (None,))[0] != v:
                import hashlib
                h = torch.cat(self.base[q]).cpu().contiguous() if len(self.base[q]) > 1 else self.base[q][0].cpu().contiguous()
                memo[q] = (v, ("rows", tuple(h.shape), hashlib.blake2b(h.numpy().tobytes(), digest_size=16).digest()))
            return memo[q][1]
        return v

    @property
    def _resident(self):
        """The GPU-resident loop (None: not used). Built on first use: its layout of key
        widths comes from the relations as they are then (a run that never asks pays nothing)."""
        r = self._res
        if r is _LAZY:
            r = self._res = resident.Resident(self)
        return r

    def _close_resident(self, then):
        """Close the GPU-resident loop if it was built; then None (not used) or _LAZY (a new
        one on next use, with a layout chosen again)."""
        r = self._res
        if r is None:
            return
        if r is not _LAZY:
            r.close()
        self._res = then

    def _program_rules(self):
        """The rules strata are made of (not the weighted skeletons, evaluated on demand; not
        the rules of stage copies, which _eval_staged runs; a stage-indexed component's own
        rules with their negations read as plain dependencies: one stratum, in its place)."""
        rules = self.rules
        if self._wskel_ids or self._stage_ids:
            rules = [r for r in rules if id(r) not in self._wskel_ids and id(r) not in self._stage_ids]
        if self._staged:
            staged = set().union(*self._staged)
            rules = [Rule(r.head, [l.atom if isinstance(l, Neg) and l.atom.pred in staged else
                                   Atom(l.aux, l.args) if isinstance(l, Collect) and l.aux in staged else l for l in r.body],
                          r.demand_only) if r.head.pred in staged else r for r in rules]
        return rules

    # ---------------------------------------------------------------- stage-indexed recursion
    # A recursive component whose predicates all take a stage as their first argument, and
    # whose rules read either the head's own stage or the one before it (H = T + 1), may use
    # negation and aggregates through the recursion (XY-stratification; Dedalus's "next"):
    # each stage is an ordinary stratified program over the finished previous stage. The
    # Game of Life (the next generation counts the current one), retrograde analysis and
    # minimax by depth, value iteration, rounds of k-means: "all solutions, combine, all
    # solutions, ..." without leaving the GPU between rounds.
    #
    # Each predicate p of such a component gets stage copies: p@cur (this stage: the rules,
    # with atoms of the same stage reading p@cur and of the previous one p@prev), p@prev (the
    # previous stage's rows: plain facts) and p@seed (the exit rules: no atom of the
    # component). _eval_staged runs stage after stage and collects p.
    def _plan_stages(self):
        """Find the stage-indexed components of the program and make their stage rules (once
        per program: again only if rules were added)."""
        if self.__dict__.get("_stage_sig") == self._rules_sig():   # (the rules as it left them)
            return
        self._plan_stages_made()
        self._stage_sig = self._rules_sig()

    def _plan_stages_made(self):
        orig = [r for r in self.rules if id(r) not in self._stage_ids and id(r) not in self._wskel_ids]
        key = tuple(id(r) for r in orig)
        if key == self._stage_key:
            return
        self.rules = [r for r in self.rules if id(r) not in self._stage_ids]
        self._staged, self._stage_ids, self._stage_key = {}, set(), key
        def pos(r):   # (negations and collections as plain dependencies: components even if not stratifiable)
            return Rule(r.head, [l.atom if isinstance(l, Neg) else Atom(l.aux, l.args) if isinstance(l, Collect) else l
                                 for l in r.body], r.demand_only)
        for scc in stratify([pos(r) for r in orig]):
            preds = set(scc)
            rules = [r for r in orig if r.head.pred in preds]
            if not any(_staged_pred(l) in preds for r in rules for l in r.body):
                continue
            plan = self._stage_plan(scc, rules)
            if plan is None:
                continue
            for p in scc:
                for q in (p + "@cur", p + "@prev", p + "@seed"):
                    self._declare(q, self.arity[p])
                for q in (p + "@cur", p + "@seed"):
                    if p in self.agg:
                        self.agg[q] = self.agg[p]
                    if p in self.sums:
                        self.sums[q] = self.sums[p]
            for r in plan["cur"] + plan["seed"]:
                self.rules.append(r)
                self._stage_ids.add(id(r))
            self._staged[frozenset(scc)] = plan

    def _stage_plan(self, scc, rules):
        """The stage plan of a recursive component, or None: not stage-indexed (or not in
        need of it: no negation or aggregate inside the recursion)."""
        preds = set(scc)
        if preds & (self.clp.keys() | self.wclp.keys()) or any(id(r) in self.clp_rules for r in rules):
            return None
        ops = {self.agg[p][1] for p in preds & self.agg.keys()} | ({"sum"} if preds & self.sums.keys() else set())
        counting = ops == {"sum"}
        if counting:   # (counts that only flow through the recursion: the counting fixpoint)
            try:
                self._check_sum_rules(scc, rules)
            except ValueError:
                counting = False
        if not (any(isinstance(l, (Neg, Collect)) and _staged_pred(l) in preds for r in rules for l in r.body)
                or len(ops) > 1 or (ops == {"sum"} and not counting)):
            # (plain positive recursion, through min only or max only - monotone - or counts
            # multiplied along it: semi-naive across the stages computes the same model, faster)
            return None
        if any(self.arity[p] < 1 for p in preds):
            return None
        cur, seed, prev_used, stepped = [], [], False, True
        for r in rules:
            lits = [i for i, l in enumerate(r.body) if _staged_pred(l) in preds]
            if not lits:   # an exit rule: seeds
                seed.append(Rule(Atom(r.head.pred + "@seed", r.head.args, r.head.split), list(r.body), r.demand_only))
                continue
            h = r.head.args[0]
            if not isinstance(h, Var):
                return None
            before = None   # the variable of the previous stage: H = T + 1
            for l in r.body:
                if isinstance(l, Cmp) and l.op == "=":
                    for a, b in ((l.left, l.right), (l.right, l.left)):
                        if a == Var(h.name) and isinstance(b, Expr) and b.op == "+":
                            x, y = b.args
                            if isinstance(x, Var) and y == Const(1):
                                before = x.name
                            elif isinstance(y, Var) and x == Const(1):
                                before = y.name
            body = list(r.body)
            for i in lits:
                l = body[i]
                a = l.atom if isinstance(l, Neg) else l
                t = a.args[0]   # (a collection: its first key - the goal's stage)
                if not isinstance(t, Var):
                    return None
                if t.name == h.name:
                    tag = "@cur"
                elif t.name == before:
                    tag, prev_used = "@prev", True
                else:
                    return None
                if isinstance(l, Collect):   # (findall & co over the component: its goal at that stage)
                    body[i] = dataclasses.replace(l, aux=l.aux + tag)
                    continue
                na = Atom(a.pred + tag, a.args, a.split)
                body[i] = Neg(na) if isinstance(l, Neg) else na
            # is the stage only stepped (H = T + 1), not used otherwise (T < 100, V = T * 2, ...)?
            stage_vars = {h.name} | ({before} if before else set())
            for j, l in enumerate(r.body):
                if j in lits or (isinstance(l, Cmp) and l.op == "=" and before and
                                 {l.left, l.right} >= {Var(h.name)}):
                    terms = (l.atom if isinstance(l, Neg) else l).args[1:] if j in lits else ()
                else:
                    terms = _lit_terms(l)
                if any(stage_vars & term_vars(x) for x in terms):
                    stepped = False
            if any(stage_vars & term_vars(x) for x in r.head.args[1:]):
                stepped = False
            cur.append(Rule(Atom(r.head.pred + "@cur", r.head.args, r.head.split), body, r.demand_only))
        if not prev_used:
            return None
        try:
            sub = stratify(cur)
        except ValueError as x:
            raise ValueError(f"stage-indexed recursion over {sorted(preds)}: within one stage, {x} "
                             "(a negation or aggregate inside a stage must read an earlier stratum or the "
                             "previous stage)") from None
        return {"preds": sorted(preds), "cur": cur, "seed": seed, "sub": sub,
                "seed_sub": stratify(seed) if seed else [], "stepped": stepped}

    def _sync_stage_cols(self):
        """A stage copy holds the same values as its predicate: the same float and wide columns."""
        for plan in self._staged.values():
            for p in plan["preds"]:
                names = (p, p + "@cur", p + "@prev", p + "@seed")
                for d in (self.float_cols, self.wide_cols):
                    cols = frozenset().union(*(d.get(q, frozenset()) for q in names))
                    if cols:
                        for q in names:
                            d[q] = cols

    def _narrow_prev(self, preds, prev, counted):
        """The previous stage's counted columns as narrow, if its counts fit the key width
        (Life's neighbour counts: at most 8): then a stage reading them packs its keys without
        checking every probe for wide values (one read here instead of a sync per probe)."""
        tops, which = [], []
        for p in preds:
            for c in sorted(counted[p]):
                if len(prev[p]) and not isinstance(prev[p], dense.Table):
                    tops.append(prev[p][:, c].max())
                    which.append(p)
        fits = set(preds)
        if tops:
            for p, top in zip(which, torch.stack(tops).tolist()):
                if top >> (self.codec.B - 1):
                    fits.discard(p)
        for p in preds:
            if counted[p]:
                w = self.wide_cols.get(p, frozenset())
                self.wide_cols[p + "@prev"] = (w - counted[p]) if p in fits else w

    def _same_stage_lazy(self, p, a, b):
        """_same_stage, but two tables compared on the device: a bool, or a device boolean."""
        if isinstance(a, dense.Table) and isinstance(b, dense.Table) and a.keys[:1] == [0] == b.keys[:1]:
            return a.same_but(b, 0)
        return self._same_stage(p, a, b)

    def _same_stage(self, p, a, b) -> bool:
        """Do two stages of p hold the same rows, but for the stage column?"""
        if len(a) != len(b):
            return False
        if isinstance(a, dense.Table) and isinstance(b, dense.Table) and a.keys[:1] == [0] == b.keys[:1]:
            f = a.same_but(b, 0)
            return f if isinstance(f, bool) else bool(f)
        a = a.rows() if isinstance(a, dense.Table) else a
        b = b.rows() if isinstance(b, dense.Table) else b
        if not len(a):
            return True
        cols = list(range(1, self.arity[p]))
        if not cols:
            return True
        ka, kb = self.codec.encode([[a[:, c] for c in cols], [b[:, c] for c in cols]], self.device,
                                   rank=bool(self.wide_cols.get(p)) or self._has_float(a[:, 1:], b[:, 1:]))
        return bool(torch.equal(torch.sort(ka).values, torch.sort(kb).values))

    def _eval_staged(self, scc):
        """A stage-indexed component, stage after stage: the seeds of a stage (facts, exit
        rules), then its strata over the finished previous stage; until a stage derives
        nothing, or - if the rules only step the stage (H = T + 1, no T < 100) - exactly what
        the stage before derived (then every later stage would too), and no seeds are left."""
        t0 = time.perf_counter()
        plan = self._staged[frozenset(scc)]
        preds = plan["preds"]
        nstats = len(self.stats)
        stage_hit = self._ivm_stages(preds, getattr(self, "_staged_hit", None))
        self._staged_hit = None
        for sub in plan["seed_sub"]:
            self._eval_stratum(sub, [r for r in plan["seed"] if r.head.pred in set(sub)])
        seeds = {}
        Table = dense.Table
        for p in preds:
            rels = [self.rels[p]] + ([self.rels[p + "@seed"]] if p + "@seed" in self.rels else [])
            full = [x for x in rels if x.dense is not None or len(x)]
            if len(full) == 1 and full[0].dense is not None and full[0].dense.keys[:1] == [0] and full[0].dense.doms[0].ranged:
                seeds[p] = full[0].dense   # (a table: sliced by stage below, never rows)
                continue
            parts = [x.rows for x in rels]
            seeds[p] = torch.cat([x for x in parts if len(x)]) if any(len(x) for x in parts) else parts[0]
        stage_ids = torch.cat([s.key_ids(0) if isinstance(s, Table) else s[:, 0] for s in seeds.values()]) \
            if seeds else torch.empty(0, dtype=I64)
        if len(stage_ids) and bool(((stage_ids & 1) != 0).any() | (stage_ids < 0).any()):
            raise ValueError(f"stage-indexed recursion over {preds}: stages (first arguments) must be integers")
        uniq = torch.unique(stage_ids).tolist() if len(stage_ids) else []
        out = {p: [] for p in preds}
        cap = self.max_iterations if self.max_iterations is not None else 100_000
        stages = 0
        # counted columns of the stage copies (wide: counts may outgrow the key width) that hold
        # small counts in a stage are narrow there (see _narrow_prev); restored afterwards
        counted = {p: self.wide_cols.get(p + "@prev", frozenset()) - self.float_cols.get(p, frozenset())
                   for p in preds}
        saved = {p: self.wide_cols.get(p + "@prev") for p in preds}
        self._in_stages = True
        # placement per stage, for the whole component (as _replace does per iteration): small
        # stages on the CPU - the relations the stages read are copied there once, for all of
        # them - large ones on the GPU (a wildfire's front: tens of cells; Life: a board)
        main, cpu = self.main_device, torch.device("cpu")
        copies = [p + s for p in preds for s in ("@cur", "@prev")]
        placed = self.hybrid and main.type != "cpu" and not self._touches_clp(plan["cur"])
        self._small = 0
        if uniq:
            t, last = uniq[0], uniq[-1]
            prev = {p: torch.empty((0, self.arity[p]), dtype=I64, device=self.device) if isinstance(seeds[p], Table)
                    else seeds[p][:0] for p in preds}
            try:
                while True:
                    self._tick()
                    if stages >= cap:
                        raise RuntimeError(f"stage-indexed recursion over {preds}: still deriving after "
                                           f"{stages} stages (bound the stage, e.g. T < 100)")
                    stage_seeds = {}
                    for p in preds:
                        if isinstance(seeds[p], Table):   # (this stage's slice of a table of seeds)
                            x = seeds[p].slice_key(0, t)
                            stage_seeds[p] = x if x is not None else \
                                torch.empty((0, self.arity[p]), dtype=I64, device=self.device)
                        else:
                            stage_seeds[p] = seeds[p][seeds[p][:, 0] == t]
                    if placed:
                        size = sum(self._size_hint(x) for x in prev.values()) + \
                            sum(self._size_hint(x) for x in stage_seeds.values())
                        lo, hi = self.hybrid_rows
                        self._small = self._small + 1 if size < lo else 0
                        if self.device.type == "cpu" and size > hi:
                            self._move(copies, plan["cur"], {}, main)
                        elif self.device.type != "cpu" and size <= hi and (stages == 0 or self._small >= DOWN_AFTER):
                            self._move(copies, plan["cur"], {}, cpu)
                    prev = {p: x.to(self.device) for p, x in prev.items()}
                    self._stage_seeds = {p + "@cur": x.to(self.device) for p, x in stage_seeds.items()}
                    if self._res is not None and self._res is not _LAZY:   # (its copies: last stage's)
                        self._res.forget([p + s for p in preds for s in ("@cur", "@prev")])
                    self._narrow_prev(preds, prev, counted)
                    for p in preds:
                        if isinstance(prev[p], Table):   # (a table: the previous stage as it is)
                            self.rels[p + "@prev"] = self._dense_relation(p + "@prev", prev[p])
                            self.rels[p + "@cur"] = self._base_relation(p + "@cur")
                            continue
                        rel = Relation(p + "@prev", self.arity[p], self.device)
                        rel.wide = self.wide_cols.get(p + "@prev", frozenset())
                        if len(prev[p]):
                            rel.set_base(prev[p], None)   # (a stage's rows: unique already)
                        self.rels[p + "@prev"] = rel
                        self.rels[p + "@cur"] = self._base_relation(p + "@cur")
                    for sub in plan["sub"]:
                        srules = [r for r in plan["cur"] if r.head.pred in set(sub)]
                        h = stage_hit(sub, srules, t) if stage_hit is not None else None
                        if h is None or not self._eval_ivm(sub, srules, h, staged=True):
                            t1 = time.perf_counter()
                            self._eval_stratum(sub, srules)
                            self._ivm_full[frozenset(sub)] = time.perf_counter() - t1   # (a stage's, from scratch)
                    now = {p: self.rels[p + "@cur"].dense if self.rels[p + "@cur"].dense is not None
                           else self.rels[p + "@cur"].rows for p in preds}
                    # (the stage's control flow - how many rows, the same as the last? - in one read)
                    want = plan["stepped"] and stages > 0 and t >= last
                    flags = {p: self._same_stage_lazy(p, prev[p], now[p]) for p in preds} if want else {}
                    tabs = {p: x.nonempty() for p, x in now.items() if isinstance(x, Table)}   # (whether, not how many)
                    devf = {p: f for p, f in flags.items() if isinstance(f, torch.Tensor)}
                    vals = fetch(list(tabs.values()) + [f.to(I64) for f in devf.values()]) if tabs or devf else []
                    cnt = {p: len(x) for p, x in now.items() if not isinstance(x, Table)}
                    cnt.update({p: int(v) for p, v in zip(tabs, vals)})
                    same = {p: bool(f) for p, f in flags.items() if not isinstance(f, torch.Tensor)}
                    same.update({p: bool(int(v)) for p, v in zip(devf, vals[len(tabs):])})
                    n = sum(cnt.values())
                    steady = want and n and all(same[p] for p in preds)
                    prev = now
                    for p in preds:
                        if cnt[p]:
                            out[p].append(prev[p])
                    stages += 1
                    if (n == 0 or steady) and t >= last:
                        break
                    t += 2   # (ids of integers are 2v: the next stage)
                if self.device != main:
                    self._move(copies, plan["cur"], {}, main)
            finally:
                self._stage_seeds = None
                if self.device != main:   # (an exception: the run starts over anyway)
                    self._unmove()
        self._in_stages = False
        for p, w in saved.items():
            if w is None:
                self.wide_cols.pop(p + "@prev", None)
            else:
                self.wide_cols[p + "@prev"] = w
        for p in preds:
            if any(isinstance(x, Table) for x in out[p]):   # (stages as tables: one table of them)
                like = next(x for x in out[p] if isinstance(x, Table))
                parts = [x.to(self.device) if isinstance(x, Table) else
                         Table.from_rows(x.to(self.device), like.keys, list(like.vals), self.arity[p], self.symbols.off)
                         for x in out[p]]
                t = None if any(y is None for y in parts) else Table.union_all(parts)   # (in one pass)
                if t is None and all(y is not None for y in parts):   # (else: union after union)
                    t = parts[0]
                    for y in parts[1:]:
                        t = t.union(y)
                        if t is None:
                            break
                if t is not None:
                    self.rels[p] = self._dense_relation(p, t)
                    for q in (p + "@cur", p + "@prev", p + "@seed"):
                        self.rels.pop(q, None)
                        self.best.pop(q, None)
                        self._dense.pop(q, None)
                    continue
                out[p] = [x.rows() if isinstance(x, Table) else x for x in out[p]]
            rel = Relation(p, self.arity[p], self.device)
            rel.wide = self.wide_cols.get(p, frozenset())
            if out[p]:
                rel.set_base(*self._dedup(torch.cat([x.to(self.device) for x in out[p]])))
            self.rels[p] = rel
            for q in (p + "@cur", p + "@prev", p + "@seed"):
                self.rels.pop(q, None)
                self.best.pop(q, None)
                self._dense.pop(q, None)
        del self.stats[nstats:]   # (one entry for the component, not one per stage and stratum)
        if self.device.type == "mps":
            torch.mps.synchronize()
        self.stats.append(StratumStats(list(scc), stages, time.perf_counter() - t0, _Sizes(
            {p: self.rels[p] if self.rels[p]._lazy_count is not None else len(self.rels[p]) for p in preds})))

    def _ivm_stages(self, preds, hit):
        """For a stage-indexed component evaluated again: stage_hit(sub, rules, t), the last
        run's relations of a stratum of stage t (its own, and what it read: the stage's and the
        stage before's rows of the component, the facts as they were), for _eval_ivm - or None
        (no last run to start from; tables)."""
        if hit is None or len(hit) < 3:
            return None
        olds = {}
        for p in preds:
            r = hit[1].get(p)
            if r is None or r.dense is not None or r._lazy_count is not None or \
                    r.rows.device.type != torch.device(self.device).type:
                return None
            rows = r.rows
            s, o = torch.sort(rows[:, 0])
            olds[p] = (s, rows[o])
        made = {}

        def stage(q, t):
            """the last run's rows of q (p@cur, p@prev) at stage t, as a relation (one object a
            run: _rows_delta knows the changes a stratum before made to it)"""
            if (q, t) not in made:
                b = q.partition("@")[0]
                s, rows = olds[b]
                at = torch.tensor([t], dtype=I64, device=s.device)
                lo, hi = int(torch.searchsorted(s, at)), int(torch.searchsorted(s, at, right=True))
                rel = Relation(q, self.arity[b], self.device)
                rel.wide = self.wide_cols.get(q, frozenset())
                if hi > lo:
                    rel.set_base(*self._dedup(rows[lo:hi]))
                made[(q, t)] = rel
            return made[(q, t)]

        def stage_hit(sub, rules, t):
            outs, ins = {}, {}
            for q in sub:
                b, _, suf = q.partition("@")
                if suf != "cur" or b not in olds:
                    return None
                outs[q] = stage(q, t)
            for q in self._reads(sub, rules) - set(sub):
                b, _, suf = q.partition("@")
                if suf in ("cur", "prev") and b in olds:
                    ins[q] = stage(q, t if suf == "cur" else t - 2)   # (ids of integers are 2v)
                elif "@" not in q and q in hit[2]:
                    ins[q] = hit[2][q]
                else:
                    return None
            return (None, outs, ins)
        return stage_hit

    def _base_relation(self, p):
        """A relation of p's base facts, deduplicated (a stage copy: the stage's seed rows)."""
        rel = Relation(p, self.arity[p], self.device)
        rel.wide = self.wide_cols.get(p, frozenset())
        seeds = self._stage_seeds
        if not self.base.get(p) and not (seeds and p in seeds):   # (no facts: empty, at once - most of a
            if p in self.clp:                                      # program's derived predicates)
                rel.wide = rel.wide | frozenset(range(self.clp[p][0], self.arity[p]))
            return rel
        if seeds and p in seeds and isinstance(seeds[p], dense.Table):   # (a table of seeds)
            return self._dense_relation(p, seeds[p])
        if seeds and p in seeds:   # (a stage's copy of a predicate: this stage's seed rows)
            if len(seeds[p]):
                rel.set_base(*self._dedup(seeds[p]))
            return rel
        cb = self._core_base.get(p)
        if cb is not None and cb[1] == self._fact_version.get(p) and not (seeds and p in seeds) and \
                frozenset(self.float_cols.get(p, ())) <= cb[2] and self.device.type == "cpu":
            # (facts a carry made of a Rust relation, and only those: that relation - no rows sorted or
            # deduplicated again, and the Rust loop reads the handle itself)
            h = cb[0]
            if self.float_cols.get(p) or cb[2]:
                # (floats: a tensor stratum reading the rows sums them in their order - in key order,
                # as the facts' own relation has them, so float sums round as they always did)
                rel.set_lazy(len(h), lambda: self._dedup(torch.from_numpy(h.rows()).to(self.device))[0])
                rel.core = h
            else:
                rel.set_core(h, self.device)
            return rel
        tb = self._dense_fact_table(p)
        if tb is not None:   # (facts given as an array: that array is the relation)
            rel = self._dense_relation(p, tb)
            rel.dense_cache[(tuple(tb.keys), None)] = tb
            rel.dense_cache["kinds"] = ["i"] * len(tb.keys) + [tb.vals[len(tb.keys)][1]]
            return rel
        carried = self._carried(p)
        if carried is not None and self.dense_stencils:
            # (the state a carry moved here from a table: that table is its relation - no rows
            # made, nothing deduplicated; maps read it as it is)
            return self._dense_relation(p, carried.to(self.device))
        if p in self.clp:  # constraint payload columns: raw integers, never packed
            rel.wide = rel.wide | frozenset(range(self.clp[p][0], self.arity[p]))
        host = [st[4] for st in self._base_stats.get(p, ())]
        if p in self.clp and p in self.base:  # constrained base facts (add_constrained): rank keys
            rows = torch.cat(self.base[p])
            rel.set_base(self._dedup(rows, rank=True)[0], None)
        elif p in self.base and host and all(h is not None for h in host) and self.device.type != "cpu":
            rows = torch.cat(host) if len(host) > 1 else host[0]
            if self.float_cols.get(p):
                rows = rows.clone()
                for c in self.float_cols[p]:
                    rows[:, c] = self._floatify(rows[:, c])
            r, k = self._dedup(rows, device=torch.device("cpu"), presorted=p in self._carried_rows)
            rel.set_base(r.to(self.device), k.to(self.device) if k is not None else None)
            rel.host = r   # (for a stratum placed on the CPU: no copy back from the GPU)
        elif p in self.base:
            rows = torch.cat(self.base[p])
            if self.float_cols.get(p):
                rows = rows.clone()
                for c in self.float_cols[p]:  # a float column holds only floats
                    rows[:, c] = self._floatify(rows[:, c])
            wide = None
            if not self.float_cols.get(p):  # (from the statistics: no device read)
                top = max(int(st[2].max()) if len(st[2]) else -1 for st in self._base_stats[p])
                wide = bool(self.wide_cols or self.has_floats) and top >= 0 and (top >> self.codec.B) != 0
            rel.set_base(*self._dedup(rows, rank=wide, presorted=p in self._carried_rows))
        t = carried
        if t is not None and t.arity == rel.arity and len(t.vals) + len(t.keys) == rel.arity:
            # (carried from a table: that table, for every dense reader - and the columns' kinds)
            t = t.to(self.device)
            rel.dense_cache[(tuple(sorted(t.keys)), None)] = t
            rel.dense_cache["kinds"] = [None if c in t.keys and not t.doms[t.keys.index(c)].ranged else
                                        "i" if c in t.keys else t.vals[c][1] for c in range(rel.arity)]
        return rel

    def _carried(self, p):
        """The table p's facts were carried from, while they are those facts alone (facts added
        since: None - the table holds none of them)."""
        got = self._carried_tables.get(p)
        if got is None:
            return None
        t, ids = got
        chunks = self.base.get(p, [])
        if len(chunks) != 1 or chunks[0] is not ids or t.arity != self.arity[p] or \
                len(t.vals) + len(t.keys) != self.arity[p]:
            return None
        return t

    def _narrow_stratum(self, scc, rules) -> bool:
        """Can no value in this stratum be wider than the key width? Not if it reads or writes
        a wide or float column (counts, floats, constraint payloads) or has float constants.
        Otherwise its values are ids that the key-width checks keep within the width (a value
        that outgrows it widens the keys, and the iteration is redone, before anything is
        inserted): _has_float need not read them (on a GPU, a host sync each). A counted head's
        own count column does not count: counts are only multiplied, never keys (see
        _check_sum_rules); read by a later stratum, they are plain values there. (Kept per
        stratum while its rules and the float and wide columns are the same; not in stages,
        whose copies' columns change as they run.)"""
        key = None
        if not self._in_stages:
            memo = self.__dict__.setdefault("_narrow_memo", {})
            key = (frozenset(scc), id(rules), id(self.float_cols), id(self.wide_cols))
            m = memo.get(key)
            if m is not None and m[0] is rules and m[1] is self.float_cols and m[2] is self.wide_cols:
                return m[3]
        out = self._narrow_stratum_made(scc, rules)
        if key is not None:
            if len(memo) > 4 * len(self._strata_plan()) + 64:
                memo.clear()
            memo[key] = (rules, self.float_cols, self.wide_cols, out)
        return out

    def _narrow_stratum_made(self, scc, rules) -> bool:
        for p in self._reads(scc, rules):
            own = {self.sums[p]} if p in scc and p in self.sums else set()
            if set(self.wide_cols.get(p, ())) - own or set(self.float_cols.get(p, ())) - own or \
                    p in self.clp or p in self.wclp:
                return False
        return not _float_consts(rules)

    def _eval_stratum(self, scc, rules):
        """Evaluate one stratum from scratch (its relations hold only their base facts)."""
        if frozenset(scc) in self._staged:
            return self._eval_staged(scc)
        old = self._narrow
        self._narrow = self._narrow_stratum(scc, rules)
        try:
            return self._eval_stratum_here(scc, rules)
        finally:
            self._narrow = old

    # ---------------------------------------------------------------- incremental min / max strata
    # A min (or max) recursion over inputs that changed a little - a wall painted on a flow
    # field's map, a road closed - need not start from scratch: most groups keep their value.
    # From the last run's table and the rows its inputs lost and gained (DRed, for a monotone
    # aggregate):
    #   lost rows: a group is suspect if a derivation that gives its stored value (a tight one)
    #     used a lost row or a suspect group's value, found by evaluating the rules over the
    #     lost rows, then over the suspects found, with the last run's relations; the suspects
    #     are dropped. The other groups keep their values: each has a tight derivation that
    #     avoided them (each group got its value, in the last run's iterations, from groups
    #     that had theirs already - a head value that rises strictly with the recursive one).
    #   then: the suspects derived again from the rest, and the derivations that use gained
    #     rows, are the delta of the usual semi-naive iterations, from the rest of the table.
    # It applies to a stratum of one min / max predicate with no facts of its own whose rules
    # read it at most once each (linear), whose head value is the value read, plus terms free
    # of it (V0, or V0 + E), and whose negated inputs did not change; else the stratum is
    # evaluated from scratch, as before.
    INCREMENTAL_SHARE = 4   # (more changed input rows than a quarter of the table: from scratch)
    SUSPECT_SHARE = 3       # (more suspects than a third of the table: from scratch)

    def _min_incremental_plan(self, scc, rules):
        """For a stratum that _eval_min_incremental can bring up to date: {"pred", "rec":
        {id(rule): position of the recursive atom}, "neg": negated input predicates}; else None."""
        key = (frozenset(scc), tuple(id(r) for r in rules))
        if key in self._min_plans:
            return self._min_plans[key]
        plan = None
        p = scc[0] if len(scc) == 1 else None
        if p is not None and p in self.agg and p not in self.clp and p not in self.wclp and p not in self.sums \
                and frozenset(scc) not in self._staged and frozenset(scc) not in self._wskel \
                and not any(id(r) in self.clp_rules for r in rules):
            pos = self.agg[p][0]
            rec, neg, ok = {}, set(), True
            for r in rules:
                at = [i for i, l in enumerate(r.body) if isinstance(l, Atom) and l.pred == p]
                for l in r.body:
                    if isinstance(l, Neg):
                        if l.atom.pred == p:
                            ok = False
                        neg.add(l.atom.pred)
                    elif not isinstance(l, (Atom, Cmp, Call)):
                        ok = False
                if len(at) > 1 or not ok:
                    ok = False
                    break
                if at:
                    if not self._rises_with(r, at[0], pos):
                        ok = False
                        break
                    rec[id(r)] = at[0]
            if ok and rec:
                plan = {"pred": p, "rec": rec, "neg": neg}
        self._min_plans[key] = plan
        return plan

    @staticmethod
    def _rises_with(r, i, pos) -> bool:
        """Is rule r's head value (argument pos) the value of its body atom i (argument pos)
        plus terms free of it - V0 or V0 + E, through equations - and is that value used
        nowhere else in the rule?"""
        v0 = r.body[i].args[pos]
        if not isinstance(v0, Var) or any(v0.name in term_vars(t) for c, t in enumerate(r.body[i].args) if c != pos):
            return False
        defs = {}   # var -> (its equation's position, the term it equals)
        bound = {v for l in r.body if isinstance(l, Atom) for t in l.args for v in term_vars(t)}
        for j, l in enumerate(r.body):
            if isinstance(l, Cmp) and l.op == "=":
                for a, b in ((l.left, l.right), (l.right, l.left)):
                    if isinstance(a, Var) and a.name not in bound and a.name not in defs:
                        defs[a.name] = (j, b)
                        break
        chain, used = {v0.name}, {i}

        def rises(t, depth=0) -> bool:   # (t: V0, a var defined as such, or such + a term free of V0)
            if depth > 32:
                return False
            if isinstance(t, Var):
                if t.name == v0.name:
                    return True
                if t.name in defs:
                    j, e = defs[t.name]
                    if rises(e, depth + 1):
                        chain.add(t.name)
                        used.add(j)
                        return True
                return False
            if isinstance(t, Expr) and t.op == "+":
                a, b = t.args
                ina = bool(term_vars(a) & ({v0.name} | defs.keys()))
                inb = bool(term_vars(b) & ({v0.name} | defs.keys()))
                if ina and not inb:
                    return rises(a, depth + 1)
                if inb and not ina:
                    return rises(b, depth + 1)
            return False
        head = r.head.args[pos]
        if not rises(head):
            return False
        if any(chain & term_vars(t) for c, t in enumerate(r.head.args) if c != pos):
            return False
        for j, l in enumerate(r.body):   # (the value, and what is made of it: only on its way to the head)
            if j not in used and chain & set().union(*(term_vars(t) for t in _lit_terms(l))):
                return False
        return True

    def _derive_rows(self, jobs, full, delta) -> torch.Tensor | None:
        """The head rows of rules evaluated without inserting them: jobs [(rule, body position
        reading `delta`, or None)], the other atoms reading `full`."""
        gens = [self._eval_rule_g(r, i, full, delta, eager=self.device.type == "cpu") for r, i in jobs]
        out = [rows if live is None else rows[live] for res in drive(gens, self.device) if res is not None
               for rows, live in [res]]
        out = [o for o in out if len(o)]
        return torch.cat(out) if out else None

    def _eval_min_incremental(self, scc, rules, hit) -> bool:
        """Bring a min / max stratum up to date from its last run's table (see the comment
        above). False: it does not apply (nothing done; evaluate from scratch)."""
        plan = self._min_incremental_plan(scc, rules)
        if plan is None or len(hit) < 3:
            return False
        t0 = time.perf_counter()
        p, rec = plan["pred"], plan["rec"]
        old_rel, old_in = hit[1][p], hit[2]
        if p in self.base or old_rel._lazy_count is not None:
            return False
        lost, gained = {}, {}
        for q in self._reads(scc, rules) - {p}:
            o, n = old_in.get(q), self.rels.get(q)
            if o is None or n is None:
                return False
            if o is n:
                continue
            ro, rn = o.rows, n.rows
            if ro.shape == rn.shape and bool(torch.equal(ro, rn)):
                continue
            if q in plan["neg"]:
                return False
            ko, kn = self._cols_keys(list(range(self.arity[q])), [ro, rn])
            gone, new = ro[~torch.isin(ko, kn)], rn[~torch.isin(kn, ko)]
            if len(gone):
                lost[q] = gone
            if len(new):
                gained[q] = new
        table = old_rel.rows
        if self.INCREMENTAL_SHARE * sum(len(x) for x in [*lost.values(), *gained.values()]) > max(len(table), 64):
            return False
        old = self._narrow
        self._narrow = self._narrow_stratum(scc, rules)
        try:
            try:   # integer values: as a graph (pdl/minpath.py)
                path = minpath.Path(self, scc, rules, plan, old_rel, old_in, lost, gained, hit[3] if len(hit) > 3 else None)
                rows = path.run()
            except minpath.Decline:
                path = None
            if path is not None:
                rel = self._base_relation(p)
                if len(rows):
                    rel.set_base(*self._dedup(rows))
                self.rels[p] = rel
                self._min_graphs[frozenset(scc)] = path.new_graph
            elif not self._min_up_to_date(scc, rules, p, rec, old_rel, old_in, lost, gained):
                return False
        finally:
            self._narrow = old
        self.incremental_strata += 1
        if self.device.type == "mps" and not self._in_stages:
            torch.mps.synchronize()
        self._stratum_done(scc, 0, t0)
        return True

    def _min_up_to_date(self, scc, rules, p, rec, old_rel, old_in, lost, gained) -> bool:
        """_eval_min_incremental's work: suspects dropped, then semi-naive from the rest.
        False: the suspects grew past a share of the table (nothing changed yet)."""
        pos, op = self.agg[p]
        table = old_rel.rows
        atoms = lambda r, qs: [i for i, l in enumerate(r.body) if isinstance(l, Atom) and l.pred in qs]
        suspect = torch.zeros(len(table), dtype=torch.bool, device=self.device)
        if lost and len(table):
            old_full = dict(self.rels)
            old_full.update(old_in)
            old_full[p] = old_rel
            stable = self._stable_keys(p, table)   # (packed group keys: the table's, once)
            (kt,) = self._group_keys(p, table)
            order = torch.argsort(kt)
            kt = kt[order]
            most = len(table) // self.SUSPECT_SHARE

            def tight(cands):
                """The positions in `table` of the groups these candidates give their stored value."""
                if cands is None or len(cands) == 0:
                    return None
                if stable:
                    (kc,) = self._group_keys(p, cands)
                    ks, perm = kt, order
                else:   # (ranked keys: made per call - the table's again, with them)
                    kc, ks = self._group_keys(p, cands, table)
                    ks, perm = torch.sort(ks)
                i = torch.searchsorted(ks, kc).clamp_(max=len(ks) - 1)
                hitk = (ks[i] == kc) & (table[perm[i], pos] == cands[:, pos])
                return torch.unique(perm[i[hitk]])
            cands = self._derive_rows([(r, i) for r in rules for i in atoms(r, lost.keys())], old_full, lost)
            front = tight(cands)
            while front is not None and len(front):   # (suspicion spreads along tight derivations)
                front = front[~suspect[front]]
                if len(front) == 0:
                    break
                suspect[front] = True
                if int(suspect.sum()) > most:   # (most of the table: from scratch is cheaper)
                    return False
                cands = self._derive_rows([(r, rec[id(r)]) for r in rules if id(r) in rec], old_full, {p: table[front]})
                front = tight(cands)
        rest = table[~suspect] if bool(suspect.any()) else table
        if not gained and not bool(suspect.any()):   # (nothing it derives changed)
            self.rels[p] = old_rel
            return True
        rel = self._base_relation(p)
        if len(rest):
            rel.set_base(*self._dedup(rest))
        self.rels[p] = rel
        self._init_best(p)
        seeds = []
        if bool(suspect.any()):   # the suspects, derived again from the rest
            s = self._derive_rows([(r, None) for r in rules], self.rels, {})
            if s is not None:
                seeds.append(s)
        if gained:   # what the gained rows give
            s = self._derive_rows([(r, i) for r in rules for i in atoms(r, gained.keys())], self.rels, gained)
            if s is not None:
                seeds.append(s)
        delta = self._improve(p, seeds)
        self._semi_naive(scc, rules, {p: delta})
        self.rels[p].set_base(*self._dedup(self._best_merged(p)[0]))
        return True

    # ---------------------------------------------------------------- incremental strata
    # A stratum of one predicate that does not read itself, whose inputs changed a little since
    # the last run - a page's click, a tick, one more piece of a story - need not be computed
    # from scratch: most of its rows do not depend on what changed. From the last run's result
    # and the rows its inputs lost and gained (incremental view maintenance; DRed: Gupta, Mumick
    # and Subrahmanian 1993):
    #   candidates: the head rows of the derivations that used a changed row - each rule
    #     evaluated with one atom reading only the rows it lost, the others as they were (the
    #     derivations that may be gone), or only the rows it gained, the others as they are (the
    #     new ones); a negated atom alike, as one more atom read beside its negation (its rows
    #     added: derivations it now blocks; its rows gone: derivations it no longer blocks).
    #   a set: the candidates that may be gone are derived again (the rules restricted to them,
    #     by an atom of them read first: another derivation may keep them), the new ones added.
    #   an aggregate (sum, min, max): the groups of all candidates computed again, whole.
    # Every other row is as it was. More changed rows or candidates than a share of the
    # relations: from scratch, as before (cheaper then). Floats summed again in another order:
    # equal up to rounding.
    IVM_SHARE = 4   # (changes or candidates past a quarter of the relation: from scratch)
    IVM_MIN_SECONDS = 0.01    # (a stratum cheaper than this from scratch: from scratch - below it, keeping
    # track of the changes costs about what they save, measured on the examples)
    IVM_MAX_WAIT = 64   # (a stratum where it declined or took longer: not tried for 1, 2, 4 .. runs)

    def _ivm_plan(self, scc, rules):
        """The rules' variants _eval_ivm evaluates, or None: the stratum does not qualify."""
        key = (tuple(scc), tuple(id(r) for r in rules))
        if key not in self._ivm_plans:
            self._ivm_plans[key] = self._ivm_plan_of(scc, rules)
        return self._ivm_plans[key]

    def _ivm_plan_of(self, scc, rules):
        if len(scc) != 1 or not rules:
            return None
        p = scc[0]
        fs = frozenset(scc)
        if p in self.clp or p in self.wclp or fs in self._staged or fs in self._wskel or \
                p in self.sums and p in self.agg:
            return None
        kind = "sum" if p in self.sums else "best" if p in self.agg else "set"
        pos = self.sums[p] if kind == "sum" else self.agg[p][0] if kind == "best" else None
        kp = [i for i in range(self.arity[p]) if i != pos]
        if not kp:   # (one total: no group to keep)
            return None
        if kind == "sum" and self.dense_sums and all(self._dense_plan_of(r)[1] is not None for r in rules):
            return None   # (tensor contractions: the dense path computes them whole faster than rows change)
        for r in rules:
            if id(r) in self.clp_rules or r.demand_only or len(r.head.args) != self.arity[p]:
                return None
            if any(not isinstance(r.head.args[i], (Var, Const)) for i in kp):
                return None
            for lit in r.body:
                a = lit.atom if isinstance(lit, Neg) else lit
                if isinstance(a, Atom):
                    if a.pred == p or a.split is not None:
                        return None
                elif not isinstance(lit, (Cmp, Call, Collect)):
                    return None
        fpred = p + "@ivm"
        # (a rule whose head has a key variable no atom of its body has - B is D * 1000 + I: a
        # restriction to given heads would join them with everything, or with much; such a rule
        # is evaluated whole instead, and its rows restricted)
        named = lambda r: {t.name for lit in r.body if isinstance(lit, Atom) for t in lit.args if isinstance(t, Var)}
        loose = {id(r) for r in rules if not all(r.head.args[i].name in named(r)
                                                for i in kp if isinstance(r.head.args[i], Var))}
        return {"pred": p, "kind": kind, "pos": pos, "kp": kp, "fpred": fpred, "loose": loose,
                # (a rule restricted to given head rows / groups: an atom of them, read first)
                "filt": {id(r): Rule(r.head, [Atom(fpred, tuple(r.head.args[i] for i in kp))] + list(r.body))
                         for r in rules},
                # (a negated atom's changed rows: read as one more atom, its negation kept - with
                # anonymous variables of its own: \+ e(X, _) is not \+ e(X, 10))
                "neg": {(id(r), i): Rule(r.head, list(r.body) + [Atom(lit.atom.pred, tuple(
                            Var(f"_#ivm{k}") if isinstance(t, Var) and t.name.startswith("_#") else t
                            for k, t in enumerate(lit.atom.args)))])
                        for r in rules for i, lit in enumerate(r.body) if isinstance(lit, Neg)}}

    def _rows_delta(self, q, old, new):
        """(rows old has and new has not, rows new has and old has not). By the rows' hashes,
        each match checked row for row (a collision costs a spurious change, never a wrong one);
        a relation this run brought up to date incrementally: the changes it made."""
        d = self._ivm_deltas.get(q)
        if d is not None and d[0] is old and d[1] is new:
            return d[2], d[3]
        ro, rn = old.rows, new.rows
        if ro.device != rn.device:
            ro = ro.to(rn.device)
        if ro.shape == rn.shape and bool(torch.equal(ro, rn)):
            return ro[:0], rn[:0]
        if len(ro) == 0 or len(rn) == 0:
            return ro, rn
        ho, o = torch.sort(_row_hash(ro))
        hn = _row_hash(rn)
        i = torch.searchsorted(ho, hn).clamp_(max=len(ho) - 1)
        at = o[i]
        match = (ho[i] == hn) & (ro[at] == rn).all(1)
        seen = torch.zeros(len(ro), dtype=torch.bool, device=ro.device)
        seen[at[match]] = True
        return ro[~seen], rn[~match]

    def _eval_ivm(self, scc, rules, hit, staged=False) -> bool:
        """Bring a stratum up to date from its last result (see above). False: it does not
        apply (nothing done; evaluate from scratch). Tried where it pays: where from scratch
        took a while, and not again for a while where it declined or took longer."""
        log = self.ivm_log

        def no(why, wait=False):
            if log is not None:
                log.append((scc[0], why, round(1000 * (full or 0), 1)))
            if wait:
                self._ivm_wait[fs] = (nxt, min(self.IVM_MAX_WAIT, 2 * nxt))
            return False
        fs = frozenset(scc)
        full = self._ivm_full.get(fs)
        wait, nxt = self._ivm_wait.get(fs, (0, 1))
        if len(hit) < 3:
            return no("no reads kept")
        if not staged and (full is None or full < self.IVM_MIN_SECONDS):   # (a stage's: tried, each)
            return no("cheap")
        if wait:   # (declined or slower lately - a stage's stratum too, counted in its calls)
            self._ivm_wait[fs] = (wait - 1, nxt)
            return no("waiting")
        plan = self._ivm_plan(scc, rules)
        if plan is None:
            return no("not a plain stratum")
        t0 = time.perf_counter()

        def declined(why="too many changes"):
            return no(why, wait=True)
        p, kind, kp, fpred = plan["pred"], plan["kind"], plan["kp"], plan["fpred"]
        old_rel, old_in = hit[1].get(p), hit[2]
        if old_rel is None or old_rel.dense is not None or old_rel._lazy_count is not None:
            return no("a table")
        dev = torch.device(self.device).type
        on = lambda r: r.rows.device.type   # (where its rows are: a relation's device may say otherwise after a move)
        if any(on(r) != dev for r in [old_rel, *old_in.values()]):
            return no("another device")   # (placed elsewhere last time: from scratch)
        if any(len(t) for t in self.base.get(p, ())) or self._stage_seeds and \
                p in self._stage_seeds and len(self._stage_seeds[p]):   # (facts, or seeds, of its own)
            return no("facts of its own")
        lost, gained, size = {}, {}, 0
        for q in self._reads(scc, rules) - {p}:
            o, n = old_in.get(q), self.rels.get(q)
            if o is None or n is None:
                return no("an input not kept")
            if n.dense is not None and o is not n:   # (a table: the dense path's, as before)
                return no("a table")
            if on(n) != dev:
                return no("another device")
            if o is n:
                continue
            gone, new = self._rows_delta(q, o, n)
            if len(gone):
                lost[q] = gone
            if len(new):
                gained[q] = new
            if len(gone) or len(new):
                size += max(len(o), len(n))
            if self.IVM_SHARE * sum(len(x) for x in [*lost.values(), *gained.values()]) > max(size, 64):
                return declined()
        changed = lost.keys() | gained.keys()
        if changed & {lit.aux for r in rules for lit in r.body if isinstance(lit, Collect)}:
            return declined("findall")   # (findall & co: folded whole)
        old_narrow = self._narrow
        self._narrow = self._narrow_stratum(scc, rules)
        try:
            out = self._ivm_rows(plan, rules, old_rel, old_in, lost, gained) if changed else "same"
        except MemoryError:   # (a join larger than evaluating it whole: from scratch)
            out = None
        finally:
            self._narrow = old_narrow
        if out is None:
            return declined("too many candidates")
        if isinstance(out, str):   # (nothing it derives changed)
            self.rels[p] = old_rel
        else:
            rows, removed, added = out
            rel = self._base_relation(p)
            if len(rows):
                rel.set_base(*self._dedup(rows))
            self.rels[p] = rel
            self._ivm_deltas[p] = (old_rel, rel, removed, added)
        self.ivm_strata += 1
        if self.device.type == "mps" and not self._in_stages:
            torch.mps.synchronize()
        self._stratum_done(scc, 0, t0)
        took = time.perf_counter() - t0
        self._ivm_wait[fs] = (nxt, min(self.IVM_MAX_WAIT, 2 * nxt)) \
            if full is not None and took > full and self.ivm_backoff else (0, 1)
        if log is not None:
            log.append((p, f"done in {1000 * took:.1f} ms", round(1000 * (full or 0), 1)))
        return True

    def _ivm_rows(self, plan, rules, old_rel, old_in, lost, gained):
        """_eval_ivm's work: (the stratum's new rows, rows removed, rows added - each removed
        row gone or added again, each added row new or there before) - or "same": as they were;
        None: too many candidates (nothing changed yet)."""
        p, kind, kp, fpred = plan["pred"], plan["kind"], plan["kp"], plan["fpred"]
        for r in rules:   # (the variants read like their rule: its columns that are never packed)
            w = self._wide_vars.get(id(r))
            for v in [plan["filt"][id(r)], *(plan["neg"][(id(r), i)] for i, lit in enumerate(r.body)
                                              if isinstance(lit, Neg))]:
                if w is not None:
                    self._wide_vars[id(v)] = w
                else:
                    self._wide_vars.pop(id(v), None)
        old_full = dict(self.rels)
        old_full.update(old_in)

        def derived(full, pos_delta, neg_delta):
            """head rows of the derivations that read a row of pos_delta (an atom) or of neg_delta
            (beside a negation), the rest of the body reading `full`"""
            out = []
            jobs = [(r, i) for r in rules for i, lit in enumerate(r.body)
                    if isinstance(lit, Atom) and lit.pred in pos_delta]
            if jobs:
                out.append(self._derive_rows(jobs, full, pos_delta))
            jobs = [(plan["neg"][(id(r), i)], len(r.body)) for r in rules for i, lit in enumerate(r.body)
                    if isinstance(lit, Neg) and lit.atom.pred in neg_delta]
            if jobs:
                out.append(self._derive_rows(jobs, full, neg_delta))
            out = [x for x in out if x is not None and len(x)]
            return torch.cat(out) if out else None

        gone = derived(old_full, lost, gained)     # (derivations that may be gone)
        new = derived(self.rels, gained, lost)     # (derivations there are now)
        if gone is None and new is None:
            return "same"
        old = old_rel.rows
        width = self.arity[p]
        empty = old[:0]
        if kind == "set":   # (removed: rows that may be gone - and back; added: rows that may be new)
            removed = empty
            if gone is not None:
                gone, _ = self._dedup(gone)
                if self.IVM_SHARE * len(gone) > max(len(old), 64):
                    return None
                ko, kg = self._cols_keys(list(range(width)), [old, gone])
                hit = torch.isin(ko, kg)
                removed, old = old[hit], old[~hit]
                kept = self._ivm_restricted(plan, rules, gone)
                parts = [x for x in (kept, new) if x is not None and len(x)]
            else:
                parts = [new]
            added = torch.cat(parts) if len(parts) > 1 else parts[0] if parts else empty
            return torch.cat([old, added]), removed, added
        # (an aggregate: its groups that changed, computed again whole)
        cands = torch.cat([x for x in (gone, new) if x is not None])
        groups, _ = self._dedup(cands[:, kp].contiguous())
        if self.IVM_SHARE * len(groups) > max(len(old), 64):
            return None
        ko, kg = self._cols_keys(list(range(len(kp))), [old[:, kp], groups])
        hit = torch.isin(ko, kg)
        removed, old = old[hit], old[~hit]
        rows = self._ivm_restricted(plan, rules, groups)
        added = empty
        if rows is not None and len(rows):
            if kind == "sum":
                rows = self._sum_reduce(p, rows)
            else:
                (k,) = self._group_keys(p, rows)
                rows, _ = self._best_per_group(p, rows, k)
            added = rows
        return torch.cat([old, added]) if len(added) else old, removed, added

    def _eval_ivm_grow(self, scc, rules, hit) -> bool:
        """A recursive stratum (sets, no aggregate) whose inputs only gained rows - an edge
        added, a clone's generator - and whose negated inputs did not change: its last result,
        continued semi-naively from what the gained rows derive (as update() does). False: it
        does not apply (nothing done)."""
        preds, fs = set(scc), frozenset(scc)
        full = self._ivm_full.get(fs)
        if len(hit) < 3 or full is None or full < self.IVM_MIN_SECONDS or fs in self._staged or \
                fs in self._wskel or preds & (self.agg.keys() | self.sums.keys() | self.clp.keys() | self.wclp.keys()):
            return False
        wait, nxt = self._ivm_wait.get(fs, (0, 1))
        if wait:
            self._ivm_wait[fs] = (wait - 1, nxt)
            return False
        if not any(isinstance(lit, Atom) and lit.pred in preds for r in rules for lit in r.body) or \
                any(id(r) in self.clp_rules or r.demand_only for r in rules):
            return False
        if any(e[0] in preds and e != f for e, f in zip(hit[0], self._stratum_inputs(scc, rules))):
            return False   # (its own facts changed)
        t0 = time.perf_counter()
        neg = {lit.atom.pred for r in rules for lit in r.body if isinstance(lit, Neg)} | \
            {lit.aux for r in rules for lit in r.body if isinstance(lit, Collect)}
        pos = {lit.pred for r in rules for lit in r.body if isinstance(lit, Atom)} - preds
        gained, size = {}, sum(len(hit[1][p]) for p in scc if p in hit[1])
        for q in pos | neg:
            o, n = hit[2].get(q), self.rels.get(q)
            if o is None or n is None or (n.dense is not None and o is not n):
                return False
            if o is n:
                continue
            gone, new = self._rows_delta(q, o, n)
            if len(gone) or q in neg and len(new):   # (rows lost: from scratch - and not tried for a while)
                self._ivm_wait[fs] = (nxt, min(self.IVM_MAX_WAIT, 2 * nxt))
                return False
            if len(new):
                gained[q] = new
        if self.IVM_SHARE * sum(len(x) for x in gained.values()) > max(size, 64):
            self._ivm_wait[fs] = (nxt, min(self.IVM_MAX_WAIT, 2 * nxt))
            return False
        dev = torch.device(self.device).type
        for p in scc:
            old = hit[1].get(p)
            if old is None or old.dense is not None or old._lazy_count is not None or old.rows.device.type != dev:
                return False
        if any(r.rows.device.type != dev for r in [*hit[2].values(), *(self.rels[q] for q in gained)]):
            return False
        for p in scc:   # (a copy of the last result: the cached one stays as it was)
            rel = self._base_relation(p)
            rows = hit[1][p].rows
            if len(rows):
                rel.set_base(*self._dedup(rows))
            self.rels[p] = rel
        empty = {p: torch.empty((0, self.arity[p]), dtype=I64, device=self.device) for p in scc}
        new = self._collect(rules, lambda r: [i for i, lit in enumerate(r.body) if isinstance(lit, Atom)
                                              and lit.pred in gained], self.rels, gained) if gained else empty
        new = {p: new.get(p, empty[p]) for p in scc}
        _, added = self._semi_naive(scc, rules, dict(new))
        for p in scc:
            parts = [new[p]] + added[p]
            self._ivm_deltas[p] = (hit[1][p], self.rels[p], empty[p], torch.cat(parts) if len(parts) > 1 else parts[0])
        self.ivm_strata += 1
        if self.device.type == "mps" and not self._in_stages:
            torch.mps.synchronize()
        self._stratum_done(scc, 0, t0)
        took = time.perf_counter() - t0
        self._ivm_wait[fs] = (nxt, min(self.IVM_MAX_WAIT, 2 * nxt)) if took > full and self.ivm_backoff else (0, 1)
        if self.ivm_log is not None:
            self.ivm_log.append((scc[0], f"grown in {1000 * took:.1f} ms", round(1000 * full, 1)))
        return True

    def _ivm_restricted(self, plan, rules, keys):
        """The rows the rules derive now whose key columns (plan["kp"]) are among `keys`: each
        rule restricted to them (an atom of them, read first), or - a loose one - evaluated whole
        and its rows kept where they are."""
        kp, out = plan["kp"], []
        tight = [r for r in rules if id(r) not in plan["loose"]]
        if tight:
            out.append(self._derive_rows([(plan["filt"][id(r)], 0) for r in tight], self.rels, {plan["fpred"]: keys}))
        loose = [r for r in rules if id(r) in plan["loose"]]
        if loose:
            rows = self._derive_rows([(r, None) for r in loose], self.rels, {})
            if rows is not None and len(rows):
                kr, kk = self._cols_keys(list(range(len(kp))), [rows[:, kp], keys])
                out.append(rows[torch.isin(kr, kk)])
        out = [x for x in out if x is not None and len(x)]
        return torch.cat(out) if out else None

    def _eval_stratum_here(self, scc, rules):
        """_eval_stratum: on weighted GPU tables, in the GPU-resident loop, or on the tensor
        path; then the relations finished (min / max: one row per group; constrained: an
        antichain)."""
        t0 = time.perf_counter()
        preds = set(scc)
        if preds & self.sums.keys():
            path, why = self.paths.of(scc, self.arity)
            if path == "tuple":   # (asked: the Rust loop hands back a stratum over its budget - here it
                iters = self._eval_small_first(scc, rules, path, why)   # runs whole, as other strata do)
                if iters is not None:
                    self._stratum_done(scc, iters, t0)
                    return
            self._path_note = ("sums", "weighted sums")
            return self._eval_sum_stratum(scc, rules)
        if preds & self.agg.keys():
            self._check_minmax_rules(scc, rules)
        path, why = self.paths.of(scc, self.arity)
        self._path_note = (path, why)
        if self.dense_sums and path != "tuple" and \
                any(self.rels[q].dense is not None for q in self._reads(scc, rules) if q in self.rels):
            # (it reads a table - a grid a simulation keeps as one: a map over it first, not its
            # rows made to run a tuple at a time)
            self._path_note = ("dense", why)
            if self._eval_dense_stratum(scc, rules, t0):
                return
            self._path_note = (path, why)
        iters = self._eval_small_first(scc, rules, path, why)   # (the tuple path: asked, or the cheaper)
        if iters is None:   # (the array paths: dense tables, the GPU-resident loop, tensor iterations)
            asked = self._path_note
            t1 = time.perf_counter()
            m = self.__dict__.get("_small_first", {}).get(frozenset(scc))

            def took():   # (what the array path took: the tuple path must do better)
                if m is not None and m[3] is not None:
                    m[3].note("tensor", time.perf_counter() - t1, m[4])
            if self.dense_sums and path != "tuple":
                self._path_note = ("dense", asked[1])
                if self._eval_dense_stratum(scc, rules, t0):
                    took()
                    return
            if path != "tuple" and self._res is not None:
                self._path_note = ("gpu", asked[1])
                if self._eval_gpu(scc, rules, t0):
                    took()
                    return
            self._path_note = asked
            iters = self._eval_tensor_path(scc, rules)
            took()
            if self._path_note[0] in ("auto", "tuple", ""):
                self._path_note = ("tensor", self._path_note[1])
        for p in preds & self.agg.keys():  # drop superseded values: one row per group
            self.rels[p].set_base(*self._dedup(self._best_merged(p)[0]))
        for p in preds & self.clp.keys():  # an antichain: drop constraints entailed by others
            if p in self.wclp:
                self._w_compact(p)
            else:
                self._clp_compact(p)
        if self.device.type == "mps" and not self._in_stages:   # (a stage's: no timing)
            torch.mps.synchronize()
        self._stratum_done(scc, iters, t0)

    # A stratum on the CPU whose relations are small - most of a game's, each step - runs a tuple
    # at a time: in Rust (pdl/core.py) where it can, else in Python (pdl/small.py) - each rule's
    # first pass, then its new tuples expanded. A tensor iteration costs dozens of array
    # operations however few its rows, a tuple a few hash lookups. Relations it reads that did
    # not change stay on the host from run to run. Which path (pdl/paths.py): as asked (PDL_PATH,
    # %! path, %! realtime), else the cheaper by the cost model (paths.Costs: priors, then what
    # the stratum's runs measured). On auto, more than SMALL_FIRST_ROWS rows to copy or derive:
    # tensors (for SMALL_FIRST_WAIT runs, if it ran over). PDL_SMALL_FIRST=0: never on auto.
    SMALL_FIRST_ROWS = 50_000
    SMALL_FIRST_WAIT = 64      # (runs on tensors after the tuple path ran over its budget)

    def _eval_small_first(self, scc, rules, path: str = "auto", why: str = "auto") -> int | None:
        """The stratum on the tuple path, from its base facts: the iterations, or None (it
        goes to the tensor path). Sets _path_note."""
        if path in ("tensor", "gpu"):
            return None
        if self._in_stages or self._run_cache is None:
            return None
        forced = path == "tuple"
        if not forced and not (self.small and self.small_first and self.main_device.type == "cpu"):
            return None
        fs, key = frozenset(scc), (tuple(id(r) for r in rules), self.symbols.off)
        memo = self.__dict__.setdefault("_small_first", {})
        m = memo.get(fs)
        if m is None or m[0] != key:   # [key, its compiled stratum (None: not here), its kind, costs, rows]
            st = self._compile_small(scc, rules, full=True)
            kind = None if st is None else ("rust" if type(st).__module__.endswith("core") else "python")
            m = memo[fs] = [key, st, kind, paths.Costs(), 0]
        st = m[1]
        if st is None:
            if forced:
                from . import core, core_ir
                reason = core_ir.why_not(self, scc, rules) or \
                    ("built-in calls, collect" if not core.available() else "the rules' shapes")
                self._path_note = ("tensor", f"{why}; the tuple path cannot: {reason}")
            return None
        costs = m[3]
        reads, rows = st.sizes()   # (rows to copy; all the rows it reads and writes: the cost model's scale)
        m[4] = rows
        if not forced:
            if reads > self.SMALL_FIRST_ROWS:
                self._path_note = ("tensor", f"auto: {reads} rows to copy")
                return None
            choice, why = costs.choose(m[2], len(rules), rows, reads)
            self._path_note = (choice, why)
            if choice != "tuple":
                return None
        cap = self.max_iterations if self._max_iterations_given or self.max_iterations is None \
            else 100 * self.max_iterations
        t = time.perf_counter()
        res = st.run_full(cap, (1 << 62) if forced else self.SMALL_FIRST_ROWS)
        if res is None:   # (too many rows: tensors, from scratch)
            costs.wait = self.SMALL_FIRST_WAIT
            self._path_note = ("tensor", "auto: the tuple path ran over its budget")
            return None
        levels, new = res
        agg = preds_agg = set(scc) & self.agg.keys()
        if getattr(new, "handles", False):   # (Rust's relations themselves: kept there, read lazily here)
            self._core_set_handles(scc, new)
            for p in agg:
                self._init_best(p)
        elif any(len(v) for v in new.values()) or agg:
            if all(isinstance(v, np.ndarray) for v in new.values()):
                self._core_set_full(scc, new)   # (min / max: the best row per group, the relation's all)
            else:
                self._small_insert(scc, new)
            self.small_steps += sum(len(r) for p, r in new.items() if p not in preds_agg)
            for p in agg:   # (the bests, as the tensor path keeps them: by group key)
                self._init_best(p)
        costs.note("tuple", time.perf_counter() - t, rows)   # (the rows inserted too, as tensors' time has them)
        self._path_note = (f"tuple:{m[2]}", why)
        self.small_first_strata += 1
        return levels

    # Per rule: a stratum evaluated again (one of its inputs changed) need not run every rule -
    # a rule none of whose body's predicates changed gives the rows it gave (a page's union of
    # many rules, each reading its own facts: most of them, each step). Plain strata that do not
    # recurse, on the CPU; rows kept per rule up to RULE_REUSE_ROWS. PDL_RULE_REUSE=0: never.
    RULE_REUSE_ROWS = 100_000

    def _rule_reuse_ok(self, scc, rules) -> bool:
        if not (self.rule_reuse and self.memo and self.main_device.type == "cpu" and not self.fused) \
                or self._run_cache is None or self._in_stages:   # (a stage's relations change within a run)
            return False
        preds = set(scc)
        if preds & (self.agg.keys() | self.sums.keys() | self.clp.keys() | self.wclp.keys()):
            return False
        return not any(id(r) in self.clp_rules or self._rule_reads(r) & preds for r in rules)

    def _kept_rows(self) -> dict:
        """The rules' kept rows: in the run cache, so they go when it goes (update() changes
        relations in place, a new key width or new rules make a new cache)."""
        return self._run_cache.setdefault("rules", {}) if self._run_cache is not None else {}

    def _rule_reads(self, r) -> frozenset:
        """The predicates a rule's body reads (atoms, negations, collections' goals)."""
        m = self._rule_reads_memo.get(id(r))
        if m is None or m[0] is not r:
            m = self._rule_reads_memo[id(r)] = (r, frozenset(self._reads([], [r])))
        return m[1]

    def _rule_key(self, r) -> tuple:
        """What a rule's rows depend on: the versions of what its body reads (and the integers'
        offset: the rows are ids)."""
        return (self.symbols.off,) + tuple((q, self._content_version(q), self._out_version.get(q, 0))
                                           for q in sorted(self._rule_reads(r)))

    def _stratum_done(self, scc, iters: int, t0: float):
        """Record a finished stratum's statistics (Engine.stats)."""
        path, why = self._path_note
        self._path_note = ("", "")
        self.stats.append(StratumStats(scc, iters, time.perf_counter() - t0, _Sizes(
            {p: self.rels[p] if self.rels[p]._lazy_count is not None else len(self.rels[p]) for p in scc}), path, why))

    def _eval_gpu(self, scc, rules, t0) -> bool:
        """The stratum on weighted GPU tables (wgpu.py) or in the GPU-resident loop, if one of
        them takes it: done? (Both decline what they cannot run, and then leave no trace.)"""
        if frozenset(scc) in self._wskel:
            try:  # weighted: GPU tables over the key graph
                iters = wgpu.run_stratum(self, scc, rules)
            except wgpu.Decline:
                iters = None
            if iters is not None:
                torch.mps.synchronize()
                self.weighted_gpu_strata += 1
                self._stratum_done(scc, iters, t0)
                return True
        compact = ()
        if self._touches_clp(rules) and not any(self.clp_rules.get(id(r), {}).get("weighted") for r in rules):
            # constrained rules without atoms (initial constraints) run once here; the rest can
            # run GPU-resident
            first = [r for r in rules if id(r) in self.clp_rules and not self.clp_rules[id(r)]["atoms"]]
            if first:
                self._collect(first, lambda r: [None], self.rels, {})   # (inserts their rows)
            rest = [r for r in rules if r not in first]
            iters = self._resident_run("run_stratum", scc, rest) if rest else 1  # (only those: done)
            compact = set(scc) & self.clp.keys()   # (an antichain, as on the tensor path)
        else:
            iters = self._resident_run("run_stratum", scc, rules)
        if iters is None:
            return False
        torch.mps.synchronize()
        for p in compact:
            self._clp_compact(p)
        self.resident_strata += 1
        self._stratum_done(scc, iters, t0)
        return True

    def _eval_tensor_path(self, scc, rules) -> int:
        """The stratum on the tensor path: iteration 0 over the full relations, then semi-naive
        iterations to the fixpoint; placed (see _placeable), it starts on the CPU if its inputs
        are small. Returns the number of iterations."""
        preds = set(scc)
        placed = self._placeable(scc, rules)
        self._small = 0
        try:
            if placed:   # (small inputs: start on the CPU)
                big = max((self._size_hint(self.rels[p]) for p in self._reads(scc, rules) if p in self.rels), default=0)
                if big < self.hybrid_rows[1]:
                    self._move(scc, rules, {}, torch.device("cpu"))
            # iteration 0: everything reads the full relations; base facts count as initial delta
            base_delta = {p: self._init_best(p) if p in self.agg else self.rels[p].rows for p in preds}
            self._reuse_ctx = self._rule_reuse_ok(scc, rules)
            try:
                new = self._collect_rekeyed(scc, rules, lambda r: [None], self.rels, {})
            finally:
                self._reuse_ctx = False
            delta = {p: torch.cat([base_delta[p], new[p]]) for p in preds}
            iters = 1 + self._semi_naive(scc, rules, delta, placed=placed)[0]
            if placed and self.device != self.main_device:
                self._move(scc, rules, {}, self.main_device)
        finally:   # (only a placement of its own: a stage's strata run where the stage runs)
            if placed and self.device != self.main_device:   # (an exception: the run starts over anyway)
                self._unmove()
        return iters

    # ---------------------------------------------------------------- placement
    # A GPU iteration has a fixed cost (kernel launches, reads that wait for the queue: a few
    # ms), which small iterations - terms, demand programs - never earn back. So a stratum on
    # the tensor path (plain or min / max; not constrained) runs on the CPU while its deltas
    # are small, and moves to the GPU when they grow past hybrid_rows[1] (back after
    # DOWN_AFTER iterations below hybrid_rows[0]). Moving copies the rows of the relations the
    # stratum reads and writes; keys, indexes and term views are rebuilt where they are used.
    # Counting strata (_eval_sum_stratum) and stage-indexed components (_eval_staged) are
    # placed the same way, per stratum or per stage.

    def _placeable(self, scc, rules, counting: bool = False) -> bool:
        """May this stratum move between the CPU and the GPU (see the comment above)?"""
        kept = self.clp.keys() | self.wclp.keys() | (set() if counting else self.sums.keys())
        if self._in_stages:   # (a stage's strata: moving them each stage costs more)
            return False
        return (self.hybrid and self.main_device.type != "cpu" and not self._touches_clp(rules)
                and not (set(scc) & kept))

    @staticmethod
    def _reads(scc, rules) -> set:
        """The predicates a stratum reads, its own included."""
        out = set(scc)
        for r in rules:
            for l in r.body:
                if isinstance(l, Atom):
                    out.add(l.pred)
                elif isinstance(l, Neg):
                    out.add(l.atom.pred)
                elif isinstance(l, Collect):   # (findall & co read their goal's relation)
                    out.add(l.aux)
        return out

    def _relation_on(self, rel: "Relation", dev) -> "Relation":
        """A copy of rel on dev (its rows; keys and indexes are rebuilt there when used)."""
        new = Relation(rel.name, rel.arity, dev)
        new.wide = rel.wide
        rows = self._rows_on(rel, dev)
        if len(rows):
            new.set_base(rows, None)
        return new

    @staticmethod
    def _rows_on(rel: "Relation", dev) -> torch.Tensor:
        """A relation's rows on dev: base facts on the CPU from their host copy (inserts only
        add rows, so the same number of rows means the same rows), else copied."""
        if dev.type == "cpu" and rel.host is not None and len(rel.host) == len(rel):
            return rel.host
        return rel.rows.to(dev)

    def _move(self, scc, rules, delta: dict, dev) -> dict:
        """Evaluate the stratum on `dev` from here on; returns the delta there."""
        if dev == self.device:
            return delta
        stash = self._stash
        for p in self._reads(scc, rules):
            if p not in self.rels:
                continue
            if p not in scc and dev == self.main_device and p in stash:
                rel, codec = stash.pop(p)   # (an earlier stratum's relation: unchanged, as it was)
                if codec is not self.codec:
                    self._drop_keys(rel)
                self.rels[p] = rel
                continue
            if p not in scc and p not in stash:
                stash[p] = (self.rels[p], self.codec)
            self.rels[p] = self._relation_on(self.rels[p], dev)
        for p in set(scc) & self.best.keys():   # (min / max heads: the best row per group too)
            self.best[p] = [(k.to(dev), r.to(dev)) for k, r in self.best[p]]
        for p in set(scc) & self._dense.keys():   # (or their dense table of best values)
            self._dense[p] = self._dense[p].to(dev)
        self.device = dev
        self.fused = self._fused_main and dev.type == "mps"
        self.moves += 1
        self._small = 0
        return {p: d.to(dev) for p, d in delta.items()}

    def _unmove(self):
        """Back on the main device after an exception: earlier strata's relations restored."""
        for p, (rel, codec) in self._stash.items():
            if codec is not self.codec:
                self._drop_keys(rel)
            self.rels[p] = rel
        self._stash = {}
        self.device = self.main_device
        self.fused = self._fused_main

    def _replace(self, scc, rules, delta: dict) -> dict:
        """Between iterations: the device for the next one, by the size of the delta."""
        n = sum(len(d) for d in delta.values())
        lo, hi = self.hybrid_rows
        if self.device.type == "cpu" and n > hi:
            return self._move(scc, rules, delta, self.main_device)
        # down only after DOWN_AFTER small iterations in a row: deltas swing within a cycle
        # of a recursion (the 8-puzzle's list rebuilding), and a move copies the relations
        self._small = self._small + 1 if n < lo else 0
        if self.device != torch.device("cpu") and self._small >= DOWN_AFTER:
            # (only small relations: a move copies them, which a few small iterations on the
            # CPU do not earn back - a transitive closure's last iterations over millions of rows)
            if sum(self._size_hint(self.rels[p]) for p in self._reads(scc, rules) if p in self.rels) <= DOWN_ROWS:
                return self._move(scc, rules, delta, torch.device("cpu"))
            self._small = 0
        return delta

    def _resident_run(self, method: str, *args):
        """A stratum in the GPU-resident loop. Its layout of key widths was chosen when the
        run started: values derived since (term ids, sums) may not fit it (Relayout, raised
        while loading the stratum's relations, before anything is written). Then the layout
        is chosen again from the relations as they are now and the stratum retried, instead
        of starting the run over; failing again, the stratum runs on the tensor path."""
        relayouts = 0
        while relayouts < 2:
            try:
                return getattr(self._resident, method)(*args)
            except resident.Relayout:
                relayouts += 1
            except resident.NotDense as nd:  # (a dense best table's index was too small)
                self._no_dense.add(nd.pred)
            except _Widen as w:
                # a width class of the layout outgrown while running (reported from a
                # checkpoint, before anything is written back): that class wider, a new
                # layout, and the stratum again - instead of the whole run (see run())
                cm = self._col_min_bits
                if w.node is None or w.bits >= fused.NEG_CODE or cm.get(w.node, 0) >= w.bits + 1:
                    raise   # (NEG_CODE: a negative integer, not a width - run() grows the offset)
                cm[w.node] = w.bits + 1
                self._min_bits = max(self._min_bits, w.bits + 2)
                self.widened += 1
            self._close_resident(_LAZY)
            self.relayouts += 1
        return None

    def _fanout_stats(self, pred: str, keypos: tuple) -> tuple[int, float]:
        """(the most rows of pred sharing one key on keypos, the average): how skewed a join
        on them is. One unique with counts (one device read), remembered while pred keeps
        its size."""
        rows = self.rels[pred].rows
        memo = self._fanstats
        hit = memo.get((pred, keypos))
        if hit is not None and hit[0] == len(rows):
            return hit[1]
        if not len(rows):
            return 0, 0.0
        cols = [rows[:, c] for c in keypos]
        (k,) = self.codec.encode([cols], self.device, rank=bool(set(keypos) & self.rels[pred].wide)
                                 or self._has_float(*cols))
        _, counts = torch.unique(k, return_counts=True)
        out = (int(counts.max()), len(k) / len(counts))
        memo[(pred, keypos)] = (len(rows), out)
        return out

    def _rekeyable(self, scc) -> bool:
        """Can this stratum widen the keys where it stands (see _rekey)? Not if it keeps
        state of its own in packed keys that _rekey does not rebuild: constrained heads
        (min / max heads' best rows are re-keyed; counted heads group by keys made afresh
        each time, and _sum_fixpoint drops its relations' keys)."""
        return not (set(scc) & (self.clp.keys() | self.wclp.keys()))

    def _collect_rekeyed(self, scc, rules, variants, full, delta):
        """_collect; if values (term ids) outgrow the key width, widen it and redo the
        iteration (nothing was inserted yet) instead of starting the run over."""
        while True:
            try:
                return self._collect(rules, variants, full, delta)
            except _Widen as w:
                if w.node is not None or not self._rekeyable(scc) or w.bits + 2 > self.max_pack_bits:
                    raise
                self._rekey(w.bits)

    def _compile_small(self, scc, rules, full: bool = False):
        """The stratum compiled for a tuple at a time: on the Rust path (pdl/core.py) if it
        is there and can run it, else on the small path (pdl/small.py); None: neither."""
        from . import core
        st = core.compile_stratum(self, scc, rules)
        if st is not None:
            return st
        from . import small as small_path
        return small_path.compile_stratum(self, scc, rules, full)

    def _core_set_handles(self, scc, out):
        """A whole stratum's relations from the Rust path, kept in Rust (pdl/core.py: Handles,
        pred -> (CoreRel, its largest narrow id, rows gained)): each relation reads its rows from
        there when first asked; keys widened first if term ids outgrew them."""
        top = max((t for _, t, _ in out.values()), default=-1)
        while top >= 0 and top >> self.codec.B:
            if not self._rekeyable(scc) or top.bit_length() + 2 > self.max_pack_bits:
                raise _Widen(top.bit_length())
            self._rekey(top.bit_length())
        for p, (h, _, gained) in out.items():
            self.rels[p].set_core(h, self.device)
            if p not in self.agg:
                self.small_steps += gained

    def _core_set_full(self, scc, new_rows):
        """A whole stratum's rows from the Rust path (pdl/core.py, run_full): new to its
        relations, which hold its base facts, and free of repeats - appended as they are, no
        keys, sorting or lookups (keys widened first if term ids outgrew them)."""
        top = -1
        for p, rows in new_rows.items():
            narrow = [c for c in range(self.arity[p]) if c not in self.wide_cols.get(p, ())]
            if len(rows) and narrow:
                v = rows[:, narrow]
                v = v[(v & 3) != 3]
                if v.size:
                    top = max(top, int(v.max()))
        while top >= 0 and top >> self.codec.B:
            if not self._rekeyable(scc) or top.bit_length() + 2 > self.max_pack_bits:
                raise _Widen(top.bit_length())
            self._rekey(top.bit_length())
        for p, rows in new_rows.items():
            rel = self.rels[p]
            t = torch.from_numpy(rows).to(self.device)
            if p in self.agg:   # (min / max: the best row per group, all of them - the base facts' too)
                rel.set_base(t, None)
            elif len(rows):
                rel.set_base(torch.cat([rel.rows, t]) if len(rel) else t, None)

    def _small_insert(self, scc, new_rows) -> dict:
        """The small path's derived rows (pred -> tuples of ids) into the relations, as an
        iteration's would be: keys widened first if term ids outgrew them. Returns them as
        tensors, per predicate."""
        out = {p: torch.empty((0, self.arity[p]), dtype=I64, device=self.device) for p in scc}
        rows_out, top = {}, -1
        for p, rows in new_rows.items():
            if not len(rows):
                continue
            t = (torch.from_numpy(rows) if isinstance(rows, np.ndarray) else torch.tensor(rows, dtype=I64)).reshape(-1, self.arity[p])
            narrow = [c for c in range(self.arity[p]) if c not in self.wide_cols.get(p, ())]
            if narrow:
                v = t[:, narrow]
                v = v[(v & 3) != 3]
                if v.numel():
                    top = max(top, int(v.max()))
            rows_out[p] = [t.to(self.device)]
        if not rows_out:
            return out
        while top >= 0 and top >> self.codec.B:
            if not self._rekeyable(scc) or top.bit_length() + 2 > self.max_pack_bits:
                raise _Widen(top.bit_length())
            self._rekey(top.bit_length())
        out.update(self._insert_new(list(rows_out), rows_out, {}, {}))
        return out

    def _rekey(self, bits: int):
        """Wider keys in the middle of a run. Packed keys and the indexes over them depend on
        the width; the rows do not, so every relation keeps its contents: its keys are dropped
        (and rebuilt when next used) under the new codec."""
        self._min_bits = max(self._min_bits, bits + 2)
        codec = Codec(max(self.codec.B, bits + 2), self.max_pack_bits)
        for rel in self.rels.values():
            self._drop_keys(rel, codec)
        self.codec = codec
        for p, runs in self.best.items():   # (min / max heads: the best row per group, re-keyed)
            if p in self._dense:   # (a dense table is indexed by the ids themselves: no keys)
                continue
            if not runs or runs[0][1].device.type != self.device.type:
                continue   # (a finished stratum's, on the main device while this one runs on the CPU)
            rows = torch.cat([r for _, r in runs]) if len(runs) > 1 else runs[0][1]
            (k,) = self._group_keys(p, rows)
            self._best_unstable.discard(p)
            self._stable_keys(p, rows)
            r, k = self._best_per_group(p, rows, k)
            self.best[p] = [(k, r)]
        self.plans = {}
        self.rekeys += 1
        self._close_resident(_LAZY)   # (its layout was chosen for the old width)

    def _drop_keys(self, rel: "Relation", codec=None):
        """Forget a relation's packed keys and indexes (and its views'): another key width."""
        codec = codec or self.codec
        todo = [rel]
        while todo:
            rel = todo.pop()
            for run in rel.runs:
                run.rows   # (a run made from keys unpacks them with the old codec: now)
                run.keys, run.indexes = None, {}
            rel.index_cols = {c for c in rel.index_cols if codec.fits(len(c))}
            todo += [v for _, v in rel.views.values()]

    def _semi_naive(self, scc, rules, delta, placed: bool = False):
        """Iterate the recursive rule variants from `delta` (pred → new rows) to the fixpoint.
        Returns (iterations, {pred: [new row tensors]})."""
        preds = set(scc)
        rec = {id(r): [i for i, l in enumerate(r.body) if isinstance(l, Atom) and l.pred in preds] for r in rules}
        added = {p: [] for p in scc}
        iters = 0
        if not any(rec[id(r)] for r in rules):
            return iters, added
        small, levels, tensor_iters, small_run = None, 0, 0, 0
        asked = self.paths.of(scc, self.arity)[0]   # (tensor / gpu: none; tuple: at once, any size)
        from . import small as small_path
        if self.small and asked not in ("tensor", "gpu") or asked == "tuple":
            small = self._compile_small(scc, rules)
        # (the iteration limit guards against divergence: tensor iterations count against it;
        # the small path's levels - microseconds each - against a cap 100 times as high,
        # unless the limit was given)
        cap = self.max_iterations if self._max_iterations_given or self.max_iterations is None \
            else 100 * self.max_iterations
        while any(len(d) for d in delta.values()):
            self._tick()
            tiny = small is not None and (asked == "tuple" or sum(len(d) for d in delta.values()) <= small_path.ENTER)
            small_run = small_run + 1 if tiny else 0
            if tiny and (asked == "tuple" or small_run > small.mirror_rows() // small_path.ROWS_PER_ITERATION):
                res = small.run(delta, levels, cap)
                if res is None:   # (it reads relations too large for host indexes)
                    small = None
                    continue
                steps, new_rows, left = res
                ins = self._small_insert(scc, new_rows)
                for p in scc:
                    if len(ins[p]):
                        added[p].append(ins[p])
                delta = {p: torch.tensor(left[p], dtype=I64, device=self.device).reshape(-1, self.arity[p])
                         for p in scc}
                iters += steps
                levels += steps
                self.small_steps += sum(len(r) for r in new_rows.values())
                if self.trace:
                    print(f"  [{','.join(scc)}] small path: {steps} levels, new",
                          {p: len(r) for p, r in new_rows.items()}, "left", {p: len(r) for p, r in left.items()}, flush=True)
                continue
            if self.max_iterations is not None and tensor_iters >= self.max_iterations:
                raise RuntimeError(f"no fixpoint for {scc} after {iters} iterations "
                                   "(diverging arithmetic, max over a growing cycle, or terms that "
                                   "keep growing: bound the recursion, or evaluate on demand?)")
            if placed:
                delta = self._replace(scc, rules, delta)
            new = self._collect_rekeyed(
                scc, rules, lambda r: [i for i in rec[id(r)] if len(delta[r.body[i].pred])], self.rels, delta)
            delta = new
            iters += 1
            tensor_iters += 1
            for p in scc:
                if len(new[p]):
                    added[p].append(new[p])
            if self.trace:
                print(f"  [{','.join(scc)}] iter {iters}: delta", {p: len(d) for p, d in delta.items()},
                      "total", {p: len(self.rels[p]) for p in scc}, flush=True)
        return iters, added

    def update(self):
        """Incremental re-evaluation after add_facts/add_ints since the last run()/update().

        Insert-only. Per stratum (in order), with C = relations that gained tuples so far:
          * a negated body relation in C (or one that was recomputed): results may shrink —
            recompute this stratum from scratch; its relations count as recomputed downstream;
          * a positive body relation in C: continue semi-naive — one pass of the rule variants
            that read the new tuples of those relations (every other atom reads the updated
            relation), then the usual recursive loop from the tuples that pass derived;
          * otherwise: untouched.
        A stratum with an aggregated (min/max) head that sees new tuples is recomputed too
        (its values may change, not just grow). Falls back to run() when new constants or
        arithmetic results overflow the key encoding."""
        t0 = time.perf_counter()
        if self.codec is None:
            return self.run()
        self._run_cache = None   # (update changes relations in place: a later run starts afresh)
        if self._staged or self._replaced:   # (stages, replaced facts: not incremental)
            self._pending = {}
            self.run()
            self.last_update = {"mode": "full (stage-indexed recursion)", "seconds": time.perf_counter() - t0}
            return self
        pending, self._pending = self._pending, {}
        before = (self.float_cols, self.has_floats, self.wide_cols)
        self._infer_float_cols()
        if (self.float_cols, self.has_floats, self.wide_cols) != before:
            self.run()
            self.last_update = {"mode": "full (floats in new columns)", "seconds": time.perf_counter() - t0}
            return self
        if self.clp and self._clp_K() > self._clp_Kv:
            self.run()
            self.last_update = {"mode": "full (constants beyond the widening bound)", "seconds": time.perf_counter() - t0}
            return self
        max_id = max(self.symbols.max_string_id, self._rule_max_id)
        for p, chunks in pending.items():  # (wide columns and constraint payloads never go into packed keys)
            m = self.clp[p][0] if p in self.clp else self.arity[p]
            narrow = [c for c in range(m) if c not in self.wide_cols.get(p, ())]
            for c in chunks:
                c = c[:, narrow]
                c = c[~is_float_id(c)] if self.float_cols else c
                if c.numel():  # (a constrained predicate may have no ground column)
                    max_id = max(max_id, int(c.max()))
        if max_id.bit_length() > self.codec.B:
            self.run()
            self.last_update = {"mode": "full (new constants exceed the key width)", "seconds": time.perf_counter() - t0}
            return self
        try:
            return self._update(t0, pending)
        except _Widen as w:   # (wider keys first: a run in Rust never meets the width, so would
            self._widen_for(w)  # not widen them, and every update after it would come here again)
            self.run()
            self.last_update = {"mode": "full (arithmetic exceeds the key width)", "seconds": time.perf_counter() - t0}
            return self
        except _Rebias as r:   # (a negative integer the ids cannot hold: a larger offset, as a run takes)
            self._rebias(r.value)
            self.run()
            self.last_update = {"mode": "full (a negative integer below the offset)", "seconds": time.perf_counter() - t0}
            return self

    def _update(self, t0, pending):
        """update() past its checks: the new facts inserted, then each stratum continued
        semi-naively, recomputed, or left as it is."""
        changed: dict[str, torch.Tensor] = {}
        for p, chunks in pending.items():  # new base facts that are actually new
            if p in self.clp:  # (constrained: the relation is rebuilt from its base facts)
                self.rels[p] = self._base_relation(p)
                changed[p] = torch.cat(chunks)
                continue
            if p not in self.rels:
                self.rels[p] = self._base_relation(p)
            rel = self.rels[p]
            rows = torch.cat(chunks)
            for c in self.float_cols.get(p, ()):
                rows[:, c] = self._floatify(rows[:, c])
            rows, keys = self._dedup(rows)
            rows, keys = self._minus(rows, keys, rel)
            if len(rows):
                rel.insert(rows, keys, self.codec)
                changed[p] = rows
        recomputed, incremental = set(), []
        for scc in stratify(self._program_rules()):
            preds = set(scc)
            rules = [r for r in self.rules if r.head.pred in preds]
            neg = {l.atom.pred for r in rules for l in r.body if isinstance(l, Neg)} | \
                {l.aux for r in rules for l in r.body if isinstance(l, Collect)}   # (findall & co: not monotone either)
            pos = {l.pred for r in rules for l in r.body if isinstance(l, Atom)}
            touched = (pos | preds) & changed.keys()
            if neg & (changed.keys() | recomputed) or (pos - preds) & recomputed or \
                    (preds & (self.agg.keys() | self.sums.keys() | self.clp.keys()) and (touched or (pos & self.clp.keys() & recomputed))):
                for p in scc:
                    self.rels[p] = self._base_relation(p)
                self._eval_stratum(scc, rules)
                recomputed |= preds
                continue
            lower = (pos - preds) & changed.keys()
            own = preds & changed.keys()  # base facts asserted directly into this stratum
            if not lower and not own:
                continue
            incremental.append(scc)
            delta0 = {p: changed[p] for p in lower}
            new = self._collect(rules, lambda r: [i for i, l in enumerate(r.body)
                                                  if isinstance(l, Atom) and l.pred in lower], self.rels, delta0) \
                if lower else {p: torch.empty((0, self.arity[p]), dtype=I64, device=self.device) for p in scc}
            delta = {p: torch.cat([changed[p], new[p]]) if p in changed else new[p] for p in scc}
            _, added = self._semi_naive(scc, rules, delta)
            for p in scc:
                parts = ([changed[p]] if p in changed else []) + ([new[p]] if len(new[p]) else []) + added[p]
                if parts:
                    changed[p] = torch.cat(parts)
        if self.device.type == "mps":
            torch.mps.synchronize()
        # exactly the tuples this update added, per relation that was not recomputed
        self.last_delta = {p: t for p, t in changed.items() if p not in recomputed}
        self.last_update = {"mode": "incremental", "seconds": time.perf_counter() - t0,
                            "recomputed": sorted(recomputed), "incremental": incremental,
                            "new_tuples": {p: len(t) for p, t in changed.items()}}
        return self

    # ---------------------------------------------------------------- aggregates (min / max)
    # An aggregated relation keeps every value that was an improvement when derived (so it is
    # insert-only during a stratum, and joins may also see superseded values — harmless for
    # monotone bodies); `best` holds the current best row per group, sorted by group key; the
    # delta is the set of strictly improved groups; at the end of the stratum the relation is
    # replaced by `best`. With min over the naturals every group improves finitely often.
    def _group_keys(self, p, *row_sets):
        """Consistent int64 keys of the group (non-aggregated) columns for several row sets."""
        pos = self.agg[p][0]
        return self._cols_keys([c for c in range(self.arity[p]) if c != pos], row_sets)

    def _best_per_group(self, p, rows, keys):
        """The best row of each group, ordered by group key: (rows, keys). Ties go to the
        earliest row. One sort by key, then a min / max per run of equal keys."""
        if len(keys) == 0:
            return rows, keys
        pos, op = self.agg[p]
        ks, o = torch.sort(keys, stable=True)
        v = rows[o, pos]
        first = _first_of_runs(ks)
        seg = torch.cumsum(first, 0) - 1
        best = torch.full((int(seg[-1]) + 1,), 0, dtype=v.dtype, device=self.device)
        best = best.scatter_reduce(0, seg, v, "amin" if op == "min" else "amax", include_self=False)
        hit = v == best[seg]
        cand = torch.nonzero(hit).squeeze(1)              # the best rows, in key order
        take = torch.ones(len(cand), dtype=torch.bool, device=self.device)
        take[1:] = seg[cand[1:]] != seg[cand[:-1]]        # the first one of each group
        sel = o[cand[take]]
        return rows[sel], keys[sel]

    def _merge_best(self, p, k1, r1, k2, r2):
        """Two runs (sorted, one row per group) -> one: a linear merge; a group in both keeps
        the better row (the older one on a tie)."""
        pos, op = self.agg[p]
        k, r = merge_sorted(k1, r1, k2, r2)  # (equal keys: the run-1 row first)
        drop = torch.zeros(len(k), dtype=torch.bool, device=self.device)
        dup = torch.nonzero(k[1:] == k[:-1]).squeeze(1)
        if len(dup):
            a, b = r[dup, pos], r[dup + 1, pos]
            newer = b < a if op == "min" else b > a
            drop[dup[newer]] = True
            drop[dup[~newer] + 1] = True
            k, r = k[~drop], r[~drop]
        return k, r

    # The best row per group is kept as sorted runs [(group keys, rows)] of geometrically
    # growing size, newest last, like the relations: an iteration's improvements form a new
    # run, so an iteration costs its own size (plus amortized merges), not the size of all
    # groups so far — DPs with thousands of iterations (one per item / vertex) stay linear.
    # A group may sit in several runs; its value is the best among them. Group keys must be
    # the same in every call for this (packed, no float ranks); otherwise one run, re-keyed
    # per call.
    def _stable_keys(self, p, rows) -> bool:
        """Can p's best rows be kept as runs, keyed the same way in every call (packed group
        keys, no floats)? Once not, never again in this stratum."""
        pos = self.agg[p][0]
        g = [c for c in range(self.arity[p]) if c != pos]
        if p in self._best_unstable or not self.codec.fits(len(g)):
            return False
        if self.has_floats and g and self._has_float(*(rows[:, c] for c in g)):
            self._best_unstable.add(p)
            return False
        return True

    def _best_merged(self, p):
        """One run: (rows, keys) of every group's best row, by group key."""
        if p in self._dense:
            return self._dense_rows(p)
        runs = self.best[p]
        if len(runs) > 1:
            rows = torch.cat([r for _, r in runs])
            keys = torch.cat([k for k, _ in runs])
            self.best[p] = [self._best_per_group(p, rows, keys)[::-1]]
        k, r = self.best[p][0]
        return r, k

    def _init_best(self, p):
        """The best row per group of p's rows so far: p's best runs, and the initial delta."""
        rows = self.rels[p].rows
        (k,) = self._group_keys(p, rows)
        self._stable_keys(p, rows)
        r, k = self._best_per_group(p, rows, k)
        self.best[p] = [(k, r)]
        self._dense.pop(p, None)   # (a stratum recomputed by update(): not the old table)
        return r

    def _improve(self, p, parts):
        """Reduce candidate rows of aggregated `p` to the strict improvements over `best`;
        insert those into the relation and `best`; return them (the delta)."""
        pos, op = self.agg[p]
        if parts:
            rows = torch.cat(parts) if len(parts) > 1 else parts[0]
        if not parts or len(rows) == 0:
            return torch.empty((0, self.arity[p]), dtype=I64, device=self.device)
        if self._stable_keys(p, rows):
            return self._improve_runs(p, rows)
        brows, _ = self._best_merged(p)
        kb, kc = self._group_keys(p, brows, rows)  # recomputed: dense-rank keys are per call
        if len(kb) > 1 and not bool((kb[1:] > kb[:-1]).all()):
            kb, perm = torch.sort(kb)
            brows = brows[perm]
        cand, ck = self._best_per_group(p, rows, kc)
        m = len(kb)
        if m:
            i = torch.searchsorted(kb, ck).clamp_(max=m - 1)
            found = kb[i] == ck
            old, cv = brows[i, pos], cand[:, pos]
            keep = ~found | (cv < old if op == "min" else cv > old)
        else:
            keep = torch.ones(len(cand), dtype=torch.bool, device=self.device)
        imp, ik = cand[keep], ck[keep]
        if len(imp) == 0:
            return imp
        if m:
            drop = torch.zeros(m, dtype=torch.bool, device=self.device)
            drop[i[keep & found]] = True
            kb, brows = merge_sorted(kb[~drop], brows[~drop], ik, imp)
        else:
            kb, brows = ik, imp
        self.best[p] = [(kb, brows)]
        self._dense.pop(p, None)   # (the runs hold the bests again)
        # strictly better than every stored value of its group, hence a new row
        rows, keys = self._dedup(imp)
        self.rels[p].insert(rows, keys, self.codec)
        return imp

    # A min / max predicate of two columns (a group id and its value), whose ids are small
    # (graph vertices, grid cells): its best values live in a dense table indexed by the id,
    # as hand-written graph kernels keep them. An iteration is then a scatter-min of the
    # candidates and a comparison with the table, instead of sorting candidates by group and
    # binary-searching the runs of best rows (BFS / SSSP / components on an R-MAT graph: 3x).
    def _dense_size(self, p, rows):
        """The table size for p's group ids in rows (one device read), or None: not dense."""
        if p in self._best_unstable or self.arity[p] != 2 or self.float_cols.get(p):
            return None
        g = rows[:, 1 - self.agg[p][0]]
        if p not in self._dense:   # (a new table holds the bests so far too: their ids count)
            gs = [x for x in [g] + [br[:, 1 - self.agg[p][0]] for _, br in self.best.get(p, [])] if len(x)]
            top = int(torch.stack([x.max() for x in gs]).max()) if gs else 0
        else:
            top = int(g.max()) if len(g) else 0
        if p in self._dense:   # (once dense, it stays so: the table holds the bests, not the runs)
            if top < DENSE_IDS:
                return max(len(self._dense[p]), top + 1)
            rows_, ids = self._dense_rows(p)   # (outgrown: back to runs)
            self.best[p] = [(ids, rows_)]
            del self._dense[p]
            return None
        if top < 0 or top >= DENSE_IDS or top >= 8 * max(len(self.rels[p]), len(rows), 1 << 12):
            return None
        return top + 1

    def _dense_rows(self, p):
        """(rows, keys) of p's best rows from its dense table, by group id."""
        pos, op = self.agg[p]
        t = self._dense[p]
        ids = torch.nonzero(t != (DENSE_MIN if op == "min" else -1)).squeeze(1)
        rows = torch.stack([t[ids], ids], 1) if pos == 0 else torch.stack([ids, t[ids]], 1)
        return rows, ids

    def _improve_dense(self, p, rows, size):
        """_improve through p's dense table of best values (`size`: the table size)."""
        pos, op = self.agg[p]
        none = DENSE_MIN if op == "min" else -1
        red = "amin" if op == "min" else "amax"
        if p not in self._dense:   # (from the runs so far)
            t = torch.full((size,), none, dtype=I64, device=self.device)
            for _, br in self.best[p]:
                t.scatter_reduce_(0, br[:, 1 - pos], br[:, pos], red)
            self._dense[p] = t
            self.best[p] = []
        t = self._dense[p]
        if size > len(t):
            t = self._dense[p] = torch.cat([t, torch.full((size - len(t),), none, dtype=I64, device=self.device)])
        g, v = rows[:, 1 - pos], rows[:, pos]
        cand = torch.full((len(t),), none, dtype=I64, device=self.device).scatter_reduce_(0, g, v, red)
        ids = torch.nonzero(cand < t if op == "min" else cand > t).squeeze(1)
        if len(ids) == 0:
            return rows[:0]
        vals = cand[ids]
        t[ids] = vals
        imp = torch.stack([vals, ids], 1) if pos == 0 else torch.stack([ids, vals], 1)
        rows_, keys = self._dedup(imp)
        self.rels[p].insert(rows_, keys, self.codec)
        return imp

    def _improve_runs(self, p, rows):
        """_improve with stable group keys: candidates against every run of best rows (or the
        dense table); the improvements form a new run."""
        size = self._dense_size(p, rows)
        if size is not None:
            return self._improve_dense(p, rows, size)
        pos, op = self.agg[p]
        (kc,) = self._group_keys(p, rows)
        cand, ck = self._best_per_group(p, rows, kc)
        cv = cand[:, pos]
        found = torch.zeros(len(cand), dtype=torch.bool, device=self.device)
        old = torch.zeros_like(cv)
        for kb, br in self.best[p]:  # the best stored value of each candidate's group
            if len(kb) == 0:
                continue
            i = torch.searchsorted(kb, ck).clamp_(max=len(kb) - 1)
            f = kb[i] == ck
            v = br[i, pos]
            better = f & (~found | (v < old if op == "min" else v > old))
            old = torch.where(better, v, old)
            found |= f
        keep = ~found | (cv < old if op == "min" else cv > old)
        imp, ik = cand[keep], ck[keep]
        if len(imp) == 0:
            return imp
        runs = self.best[p]
        runs.append((ik, imp))
        while len(runs) > 1 and len(runs[-2][0]) <= GROWTH * len(runs[-1][0]):  # geometric merges
            (k1, r1), (k2, r2) = runs[-2], runs[-1]
            runs[-2:] = [self._merge_best(p, k1, r1, k2, r2)]
        rows_, keys = self._dedup(imp)
        self.rels[p].insert(rows_, keys, self.codec)
        return imp

    # ---------------------------------------------------------------- min/max monotonicity
    # A min/max stratum keeps the best value per group and joins with every value stored so
    # far (superseded rows stay until the stratum ends). That is right only if the values each
    # head receives move in the head's own direction: a min head sees ever smaller values
    # (and keeps the smallest), a max head ever larger ones. In a recursive min/max predicate
    # the stored values move in the predicate's direction (down for min, up for max); a value
    # computed from them moves the same way through + * min max (values are non-negative) and
    # the opposite way when subtracted or divided by. A min head fed by a max value (minimax),
    # or a max head fed by C - V of another max value, would keep an early, stale best: refused.
    def _check_minmax_rules(self, scc, rules):
        """Refuse min / max heads that receive values moving against their direction."""
        preds = set(scc)
        dir_of = {"min": -1, "max": 1}
        coldir: dict[tuple[str, int], set] = {}  # (plain pred, column) -> directions its values move

        def sign(t, dv):
            """The directions t's value can move: +1 up, -1 down, 0 some unknown way."""
            if isinstance(t, Var):
                return dv.get(t.name, set())
            if isinstance(t, Expr) and t.op in ("+", "*", "min", "max"):
                return sign(t.args[0], dv) | sign(t.args[1], dv)
            if isinstance(t, Expr) and t.op in ("-", "div"):
                return sign(t.args[0], dv) | {-d for d in sign(t.args[1], dv)}
            if isinstance(t, (Expr, Struct)):
                return {0} if any(dv.get(v) for v in term_vars(t)) else set()
            return set()

        def var_dirs(r):
            dv: dict[str, set] = {}
            for lit in r.body:
                if not isinstance(lit, Atom) or lit.pred not in preds:
                    continue
                for c, t in enumerate(lit.args):
                    if not isinstance(t, Var):
                        continue
                    if lit.pred in self.agg:
                        d = {dir_of[self.agg[lit.pred][1]]} if c == self.agg[lit.pred][0] else set()
                    else:
                        d = coldir.get((lit.pred, c), set())
                    if d:
                        dv.setdefault(t.name, set()).update(d)
            # equations bind in the engine's order (solve_eq / binds): each defines its new
            # variables from already bound ones, so directions only flow forward
            eqs = [l for l in r.body if isinstance(l, Cmp) and l.op == "=" or isinstance(l, Call) and not l.neg]
            bound = {v for l in r.body if isinstance(l, Atom) for t in l.args for v in term_vars(t)}
            progress = True
            while eqs and progress:
                progress = False
                for l in list(eqs):
                    s = solve_eq(l, bound)
                    if s is not None:
                        v, e = s
                        new = {v: sign(e, dv)}
                    else:
                        b = binds(l, bound)
                        if not b:
                            continue
                        unknown = {0} if any(dv.get(v) for t in _lit_terms(l) for v in term_vars(t)) else set()
                        new = {v: unknown for v in b}
                    for v, d in new.items():
                        if d:
                            dv.setdefault(v, set()).update(d)
                    bound |= new.keys()
                    eqs.remove(l)
                    progress = True
            return dv

        plain = [r for r in rules if id(r) not in self.clp_rules and r.head.pred not in self.agg]
        changed = True
        while changed:  # directions carried by the columns of plain predicates of the recursion
            changed = False
            for r in plain:
                dv = var_dirs(r)
                for c, t in enumerate(r.head.args):
                    new = sign(t, dv) - coldir.get((r.head.pred, c), set())
                    if new:
                        coldir.setdefault((r.head.pred, c), set()).update(new)
                        changed = True
        for r in rules:
            if id(r) in self.clp_rules or r.head.pred not in self.agg:
                continue
            pos, op = self.agg[r.head.pred]
            if sign(r.head.args[pos], var_dirs(r)) & {-dir_of[op]}:
                other = "max" if op == "min" else "min"
                raise ValueError(
                    f"rule {r}: the {op}(...) head of {r.head.pred} takes a value that "
                    f"{'grows' if op == 'min' else 'shrinks'} during the recursion (a recursive {other}(...) "
                    f"value, or a recursive {op}(...) value under - or div); a recursive min/max head must "
                    f"only receive values moving its own way (alternating min and max, as in minimax, "
                    f"is not supported)")

    # ---------------------------------------------------------------- counting (sum heads)
    # A stratum of sum(N) heads is the equation system V = facts + F(V) over the counting
    # semiring (N, +, *); its least fixpoint is reached by Kleene iteration from 0. Semi-naive
    # on values: with Δ_t = V_t - V_(t-1), the next increment of a rule whose recursive atoms
    # are A_1..A_k is  Σ_j  (A_1..A_(j-1) at V_t) · ΔA_j · (A_(j+1)..A_k at V_(t-1))  — the
    # product rule, so no derivation is counted twice. That needs each recursive count to
    # enter the head value as one factor of a product (checked below). A relation holds one
    # row per group (its current total); value columns are never part of a packed key.
    def _check_sum_rules(self, scc, rules):
        """Refuse counting rules that the product rule does not evaluate exactly."""
        preds = set(scc)
        if not preds <= self.sums.keys():
            raise ValueError(f"{sorted(preds)}: a recursive sum(...) predicate cannot share its "
                             "recursion with plain or min/max predicates")
        for r in rules:
            rec = [i for i, l in enumerate(r.body) if isinstance(l, Atom) and l.pred in preds]
            if not rec:
                continue
            counts = []
            for i in rec:
                t = r.body[i].args[self.sums[r.body[i].pred]]
                if not isinstance(t, Var) or t.name.startswith("_#"):
                    raise ValueError(f"rule {r}: the count of recursive {r.body[i].pred} must be a named variable")
                counts.append(t.name)
            uses = {}
            for lit in r.body:
                for t in _lit_terms(lit):
                    for v in term_vars(t):
                        uses[v] = uses.get(v, 0) + 1
            hv = r.head.args[self.sums[r.head.pred]].name
            if len(set(counts)) != len(counts) or hv in counts and len(counts) > 1:
                raise ValueError(f"rule {r}: each recursive count must be a separate factor")
            if counts == [hv] and uses.get(hv) == 1:
                continue
            defs = [l for l in r.body if isinstance(l, Cmp) and l.op == "=" and
                    (l.left == Var(hv) or l.right == Var(hv))]
            if len(defs) != 1:
                raise ValueError(f"rule {r}: the head count must be defined as a product of the recursive counts")
            expr = defs[0].right if defs[0].left == Var(hv) else defs[0].left

            def factors(e):
                return factors(e.args[0]) + factors(e.args[1]) if isinstance(e, Expr) and e.op == "*" else [e]

            fs = factors(expr)
            for c in counts:
                if fs.count(Var(c)) != 1 or sum(c in term_vars(f) for f in fs) != 1 or uses.get(c) != 2:
                    raise ValueError(f"rule {r}: recursive count {c} must appear once, as a factor of "
                                     f"the head count, and nowhere else (the counting semiring multiplies)")

    def _sum_keys(self, p, *row_sets):
        """Keys of counted p's group columns, consistent over several row sets."""
        return self._cols_keys([c for c in range(self.arity[p]) if c != self.sums[p]], row_sets)

    def _sum_reduce(self, p, rows, live=None, checks=None):
        """One row per group with the summed value; non-numeric values and zero sums dropped.
        A float value column sums in float32 (the sum-product semiring). live: (if given)
        masks the rows to sum."""
        pos = self.sums[p]
        floaty = pos in self.float_cols.get(p, ())
        if len(rows) == 0:
            return rows
        if self.device.type != "cpu" and len(rows) <= self.small_rows:
            out = self._sum_reduce_g(p, rows, pos, floaty, live, checks=checks)
            if out is not None:
                return out
        if self.arity[p] == 1:   # (no group columns: one total, no grouping; one read)
            v = rows[:, pos]
            keep = ((v & 1) == 0) | (is_float_id(v) & (v >= 0)) if floaty else (v & 1) == 0
            if live is not None:
                keep &= live
            o2 = 2 * self.symbols.off   # (integer ids 2(n + off): summed as 2n)
            tot = torch.where(keep, float_of_ids(v, self.symbols.off), 0.0).sum() if floaty else \
                torch.where(keep, v - o2, 0).sum()
            t, anyk = fetch([tot, keep.any()])
            t = float(t) if floaty else int(t)
            if floaty and not np.isfinite(t):
                raise OverflowError(f"{p}: a sum exceeds the float32 range (diverging recursion?)")
            if not floaty:
                self._check_total(p, t, t)
            if not bool(anyk) or t == 0:
                return rows[:0]
            val = ids_of_float(torch.tensor([t], device=rows.device)) if floaty else \
                torch.tensor([t + o2], dtype=I64, device=rows.device)
            return val.reshape(1, 1)
        g = [c for c in range(self.arity[p]) if c != pos]
        if not floaty and len(rows) >= 1 << 16 and g and not set(g) & self.wide_cols.get(p, frozenset()):
            # group columns in small ranges (the cells of a grid, Life's neighbour counts):
            # sums in a dense table indexed by the columns' offsets (mixed radix), no sort and
            # no compaction of the rows (rows not summed - masked, not numbers - go to a spare
            # slot)
            n = len(rows)
            v = rows[:, pos]
            keep = (v & 1) == 0
            if live is not None:
                keep &= live
            cols = [rows[:, c] for c in g]
            ext = fetch([torch.stack([torch.where(keep, c, DENSE_MIN).min() for c in cols] +
                                     [torch.where(keep, c, -1).max() for c in cols])])[0].tolist()
            lows, highs = ext[:len(g)], ext[len(g):]
            if max(highs) < 0:
                return rows[:0]
            span = 1
            for lo_, hi_ in zip(lows, highs):
                span *= hi_ - lo_ + 1
            if min(lows) >= 0 and span <= min(DENSE_IDS << 1, 4 * n):
                idx = torch.zeros(n, dtype=I64, device=rows.device)
                for c, lo_, hi_ in zip(cols, lows, highs):
                    idx = idx * (hi_ - lo_ + 1) + (c - lo_)
                idx = torch.where(keep, idx, span)
                o2 = 2 * self.symbols.off
                tot = torch.zeros(span + 1, dtype=I64, device=rows.device).index_add_(0, idx, torch.where(keep, v - o2, 0))
                rep = torch.full((span + 1,), n, dtype=I64, device=rows.device).scatter_reduce_(
                    0, idx, torch.arange(n, device=rows.device), "amin")
                at = torch.nonzero(tot[:span]).squeeze(1)
                out = rows[rep[at]].clone()
                out[:, pos] = tot[at] + o2
                if len(out):
                    self._check_total(p, int(tot[at].max()), int(tot[at].min()))
                return out
        if live is not None:
            rows = rows[live]
        v = rows[:, pos]
        rows = rows[((v & 1) == 0) | (is_float_id(v) & (v >= 0))] if floaty else rows[(v & 1) == 0]
        if len(rows) == 0:
            return rows
        (k,) = self._sum_keys(p, rows)
        uniq, inv = torch.unique(k, return_inverse=True)
        rep = torch.zeros(len(uniq), dtype=I64, device=rows.device).scatter_(
            0, inv, torch.arange(len(rows), device=rows.device))
        out = rows[rep].clone()
        if floaty:
            tot = torch.zeros(len(uniq), dtype=torch.float32, device=rows.device).index_add_(
                0, inv, float_of_ids(rows[:, pos]))
            if not bool(torch.isfinite(tot).all()):
                raise OverflowError(f"{p}: a sum exceeds the float32 range (diverging recursion?)")
            out[:, pos] = ids_of_float(tot)
            return out[tot != 0]
        o2 = 2 * self.symbols.off
        tot = torch.zeros(len(uniq), dtype=I64, device=rows.device).index_add_(0, inv, rows[:, pos] - o2)
        out[:, pos] = tot + o2
        nz = tot != 0
        out = out[nz]
        if len(out):
            self._check_total(p, int(tot[nz].max()), int(tot[nz].min()))
        return out

    def _check_total(self, p, hi: int, lo: int):
        """Integer totals of a sum (as 2n, before the offset): beyond the range, an error (a
        diverging count); below -off, a larger offset. While the offset is 0 every value is
        non-negative, so a negative total is an overflow too."""
        if hi >= 1 << 62 or lo < -(1 << 62) or (lo < 0 and not self.symbols.off):
            raise OverflowError(f"{p}: a count exceeds the int64 range")
        if lo < -2 * self.symbols.off:
            raise _Rebias(lo // 2)

    @staticmethod
    def _spread(tops):
        """Widths for group columns with these maxima: one bit to spare each, and the rest
        of 63 bits spread over them, so that growing columns (sets gaining elements) rarely
        outgrow them. None: they do not fit."""
        need = [max(1, int(t).bit_length() + 1) for t in tops]
        spare = 63 - sum(need)
        if spare < 0 or min(tops, default=0) < 0:
            return None
        return [n + spare // len(need) + (i < spare % len(need)) for i, n in enumerate(need)]

    def _note_widths(self, p, rows):
        """(a counting stratum on the CPU of a GPU engine) the group columns' widths, for
        _sum_reduce_g if the stratum moves to the GPU (no read there to find them)"""
        g = [c for c in range(self.arity[p]) if c != self.sums[p]]
        if not g or set(g) & self.wide_cols.get(p, frozenset()):
            return
        self._sum_widths[p] = self._spread(rows[:, g].max(0).values.clamp(min=0).tolist()) or False

    def _sum_reduce_g(self, p, rows, pos, floaty, live=None, old=None, checks=None):
        """_sum_reduce on a GPU in one device read (instead of one per step: the mask, the
        width check, encoding, unique, the zero filter, the overflow check). The group
        columns are packed with widths remembered from earlier calls (see _spread), groups
        found by sorting, and the read brings the number of nonzero totals together with
        this call's column maxima: if they no longer fit the widths, the widths grow and it
        is done again. old: the totals so far (one row per group); then (the new rows' sums,
        old + new totals), both from one sort. None: the widths do not fit 63 bits (the
        caller ranks instead). checks: key-width checks to read along (then cleared)."""
        g = [c for c in range(self.arity[p]) if c != pos]
        if set(g) & self.wide_cols.get(p, frozenset()):
            return None
        dev = self.device
        v = rows[:, pos]
        keep = ((v & 1) == 0) | (is_float_id(v) & (v >= 0)) if floaty else (v & 1) == 0
        if live is not None:
            keep &= live
        new = None
        if old is not None:   # (old rows: numeric, one per group)
            new = torch.cat([torch.zeros(len(old), dtype=torch.bool, device=dev), keep])
            keep = torch.cat([torch.ones(len(old), dtype=torch.bool, device=dev), keep])
            rows = torch.cat([old, rows])
            v = rows[:, pos]
        cols = [torch.where(keep, rows[:, c], 0) for c in g]
        tops = torch.stack([c.max() for c in cols]) if cols else torch.zeros(0, dtype=I64, device=dev)
        widths = self._sum_widths.get(p) if g else []
        if widths is False:   # (they did not fit: they only grow)
            return None
        if widths is None:
            (t,) = fetch([tops])
            widths = self._spread(t.tolist())
        n = len(rows)
        while True:
            if widths is None:
                self._sum_widths[p] = False
                return None
            key = torch.zeros(n, dtype=I64, device=dev)
            for c, w in zip(cols, widths):
                key = (key << w) | c
            key = torch.where(keep, key, -1)
            key, perm = torch.sort(key)
            gid = torch.cat([torch.zeros(1, dtype=I64, device=dev), (key[1:] != key[:-1]).cumsum(0)])
            rep = torch.zeros(n, dtype=I64, device=dev).scatter_(0, gid, perm)

            o2 = 2 * self.symbols.off   # (integer ids 2(n + off): summed as 2n)

            def total(mask):
                vals = torch.where(mask, v - o2, 0)[perm] if not floaty else torch.where(mask, v, 0)[perm]
                if floaty:
                    return torch.zeros(n, dtype=torch.float32, device=dev).index_add_(
                        0, gid, torch.where(mask[perm], float_of_ids(vals, self.symbols.off), 0.0))
                return torch.zeros(n, dtype=I64, device=dev).index_add_(0, gid, vals)

            tots = [total(keep)] + ([total(new)] if new is not None else [])
            if floaty:
                bad = ~torch.isfinite(tots[0]).all()
            else:   # (beyond the range; or, with offset 0, negative: an overflow)
                bad = (tots[0] >= 1 << 62).any() | (tots[0] < (-(1 << 62) if o2 else 0)).any()
            nzs = [t != 0 for t in tots]
            now = list(checks or ())
            got = fetch([*(m.sum() for m in nzs), tops, bad, *now])
            if now:
                checks.clear()
                self._check_widths(got[len(got) - len(now):])
                got = got[:len(got) - len(now)]
            t = got[-2].tolist()
            if any(int(x).bit_length() > w for x, w in zip(t, widths)):
                widths = self._spread(t)   # (grown: widths for these maxima, and again)
                continue
            if g:
                self._sum_widths[p] = widths
            if bool(got[-1]):
                raise OverflowError(f"{p}: a sum exceeds the float32 range (diverging recursion?)" if floaty
                                    else f"{p}: a count exceeds the int64 range")
            if not floaty and o2:   # (a total below -off: a larger offset)
                lo = int(tots[0].min())
                if lo < -o2:
                    raise _Rebias(lo // 2)
            outs = []
            for tot, nz, k in zip(tots, nzs, got):
                i = compact(nz, int(k))
                out = rows[rep[i]].clone()
                out[:, pos] = ids_of_float(tot[i]) if floaty else tot[i] + o2
                outs.append(out)
            return outs[0] if old is None else (outs[1], outs[0])

    def _sum_cut(self, p, delta, rows):
        """Float sums: drop increments that are at most tolerance × the group's new total (or at
        most abs_tolerance). They are already in the total; only their further propagation
        stops — an approximate fixpoint, which is what makes convergent cyclic systems (Markov
        chains, damped walks) finish. On large graphs a relative bound alone keeps a wave of
        tiny first-time increments spreading; the absolute floor stops it."""
        pos = self.sums[p]
        if isinstance(delta, dense.Table):
            if isinstance(rows, dense.Table):
                return delta.cut(rows, self.tolerance, self.abs_tolerance)
            delta = delta.rows()
        if len(delta) == 0:
            return delta
        if isinstance(rows, dense.Table):
            rows = rows.rows()
        kd, kr = self._sum_keys(p, delta, rows)
        kr, perm = torch.sort(kr)
        i = torch.searchsorted(kr, kd).clamp_(max=len(kr) - 1)
        total = float_of_ids(rows[perm[i], pos])
        return delta[float_of_ids(delta[:, pos]).abs() > torch.clamp(self.tolerance * total.abs(), min=self.abs_tolerance)]

    def _counting_relation(self, p, rows):
        """A relation of a counting stratum's totals (one row per group; a dense.Table too)."""
        if isinstance(rows, dense.Table):
            return self._dense_relation(p, rows)
        rel = Relation(p, self.arity[p], self.device)
        rel.wide = self.wide_cols.get(p, frozenset())
        if len(rows):
            rel.set_base(rows, None)  # no full-row keys: counts may be wider than the key width
        return rel

    def _rule_rows(self, r, v, full, delta, at=None, masked=False, defer=None):
        """Head rows of a rule variant (with the constraint step for constrained rules), or
        None. masked, defer: see _eval_rule (plain rules only)."""
        plan = self.clp_rules.get(id(r))
        if plan is None:
            return self._eval_rule(r, v, full, delta, at=at, masked=masked, defer=defer)
        res = self._clp_rows(r, plan, v, full, delta, at)
        return res if res is not None and len(res) else None

    def _clp_rows(self, r, plan, v, full, delta, at=None):
        """Head rows of a constrained rule variant (possibly none), or None: its join (for a
        rule without atoms, one empty row, in iteration 0 only), then its constraint step."""
        if not plan["atoms"]:
            res = torch.empty((1, 0), dtype=I64, device=self.device) if v is None else None
        else:
            res = self._eval_rule(r, v, full, delta, at=at)
        if res is None:
            return None
        return weighted.finish(self, r, res) if plan.get("weighted") else self._clp_finish(r, res)

    def _dense_sum_rows(self, r, sources=None):
        """A counting rule's head rows by dense.py (one tensor contraction, the groups summed),
        or None: it does not qualify, or not with these relations (the tensor path then)."""
        if not self.dense_sums or self._dense_off:
            return None
        memo = (id(r), tuple(sorted(sources or ())))
        if memo in self._dense_no:   # (declined once in this run - a sparse graph, say: not every iteration)
            return None
        # (declined in an earlier run, on what it reads now: a simulation's sparse vents - not every step)
        kept = self._run_cache.setdefault("dense_no", {}) if self._run_cache is not None and not sources else None
        if kept is not None:
            got = kept.get(id(r))
            if got is not None and got[0] is r and got[1] == self._rule_key(r):
                return None
        ent = self._dense_plan_of(r)
        out = None
        if ent[1] is not None and (not ent[1]["count"] or getattr(self, "_sum_flat", False) and self._on_tables(r, sources)):
            out = dense.product(self, r, ent[1], sources or {})
        p = r.head.pred
        if out is None and ent[2] is not None and self.sums.get(p) in self.float_cols.get(p, ()):
            out = dense.mapped(self, r, sources or {}, self.sums[p])
        flat = getattr(self, "_sum_flat", False)
        unroll = ent[1] is None and self.dense_stencils and flat and self._unroll_plan_of(r)
        if out is None and unroll:
            out = self._dense_unrolled(r, unroll, sources or {})
        if out is not None:
            self.dense_rule_runs += 1
        elif ent[1] is not None or ent[2] is not None or unroll:
            self._dense_no.add(memo)
            if kept is not None:
                kept[id(r)] = (r, self._rule_key(r))
        return out

    def _on_tables(self, r, sources) -> bool:
        """Does every body atom read a table (a dense relation, or a delta that is one)? A count
        over rows - edges of a sparse graph, say - is not tried on tables: the tensor path
        counts it, without a box made to find out (an unrolled count may read rows: a stencil's
        board)."""
        for i, lit in enumerate(r.body):
            if isinstance(lit, Atom):
                x = (sources or {}).get(i)
                if x is None:
                    rel = self.rels.get(lit.pred)
                    x = rel.dense if rel is not None else None
                if not isinstance(x, dense.Table):
                    return False
        return True

    def _unroll_plan_of(self, r):
        """dense.unroll_plan of a rule, made once."""
        ent = self._unroll_plans.get(id(r))
        if ent is None or ent[0] is not r:
            ent = self._unroll_plans[id(r)] = (r, dense.unroll_plan(r))
        return ent[1]

    def _dense_unrolled(self, r, cands, sources):
        """A counting rule's totals as the sum of its copies' contractions, one copy per row of
        its small atoms (dense.unrolled: a stencil), or None. The copies are made again only
        when those atoms' relations change."""
        picks = dense.unroll_picks(self, r, cands, sources)
        if picks is None:
            return None
        key = tuple((i, id(self.rels[r.body[i].pred])) for i in picks)
        ent = self._unrolled.get(id(r))
        if ent is None or ent[0] is not r or ent[1] != key:
            # (the relations the key names kept alive with it: their ids stay theirs)
            ent = self._unrolled[id(r)] = (r, key, dense.unrolled(self, r, picks),
                                           [self.rels[r.body[i].pred] for i in picks])
        vs = ent[2]
        if vs is None:
            return None
        if not vs:
            return torch.empty((0, len(r.head.args)), dtype=I64, device=self.device)
        outs = []
        p = r.head.pred
        for v, at in vs:
            if any(j not in at for j in sources):
                return None
            src = {at[j]: x for j, x in sources.items()}
            ent = self._dense_plan_of(v)
            out = dense.product(self, v, ent[1], src) if ent[1] is not None else None
            if out is None and ent[2] is not None and self.sums.get(p) in self.float_cols.get(p, ()):
                out = dense.mapped(self, v, src, self.sums[p])   # (a copy that is no product: a map)
            if out is None:
                return None
            outs.append(out)
        tabs = [x for x in outs if isinstance(x, dense.Table)]
        if len(tabs) == len(outs):
            t = dense.Table.add_all(tabs)
            if t is not None:
                return t
        # (rows: summed with the rest of the stratum's)
        return torch.cat([x.rows() if isinstance(x, dense.Table) else x for x in outs])

    def _dense_sum_stratum(self, scc, rules) -> bool:
        """A counting stratum the dense path takes whole - each rule a contraction of tables or
        rows, or a map over its large atom summing floats (as _dense_sum_rows tries them)? Then the
        Rust loop keeps it only while its inputs are small (dense.MIN_WORK rows): over a grid - a
        light falling on every floor cell from a few lamps - a cell at a time loses to the map."""
        if not self.dense_sums or not set(scc) & self.sums.keys() or not rules:
            return False
        for r in rules:
            ent = self._dense_plan_of(r)
            p = r.head.pred
            if not (ent[1] is not None and not ent[1]["count"]
                    or ent[2] is not None and self.sums.get(p) in self.float_cols.get(p, ())):
                return False
        return True

    def _dense_plan_of(self, r):
        """(rule, its dense.plan, its dense.map_plan), made once."""
        ent = self._dense_plans.get(id(r))
        if ent is None or ent[0] is not r:
            ent = (r, dense.plan(self, r), dense.map_plan(self, r))
            self._dense_plans[id(r)] = ent
        return ent

    def _counts(self, parts: dict) -> dict:
        """Row counts of rows (their lengths) and dense Tables (all of theirs in one read)."""
        out, tabs = {}, {}
        for k, x in parts.items():
            if isinstance(x, dense.Table):
                tabs[k] = x.count()
            else:
                out[k] = len(x)
        if tabs:
            for k, g in zip(tabs, fetch(list(tabs.values()))):
                out[k] = int(g)
        return out

    @staticmethod
    def _size_hint(x) -> int:
        """A size for placement decisions, without a read (a table: its box)."""
        if isinstance(x, dense.Table):
            return x.cells()
        if isinstance(x, Relation) and x._lazy_count is not None:
            return x._lazy_count.cells()
        return len(x)

    def _dense_relation(self, p, table):
        """A relation of p holding a dense.Table: its rows made only when asked for."""
        rel = Relation(p, self.arity[p], self.device)
        rel.wide = self.wide_cols.get(p, frozenset())
        rel.set_dense(table)   # (no count yet: no read)
        return rel

    def _eval_dense_stratum(self, scc, rules, t0) -> bool:
        """A plain, non-recursive stratum whose every rule runs as a map over a table
        (dense.mapped): its relations become tables. False (nothing changed): it does not."""
        preds = set(scc)
        if not rules or preds & (self.sums.keys() | self.clp.keys() | self.wclp.keys()):
            return False
        best = preds & self.agg.keys()   # (a min or max: one rule each, its dropped dimensions reduced)
        if best and (any(self.agg[p][1] not in ("min", "max") for p in best) or
                     any(sum(1 for r in rules if r.head.pred == p) != 1 for p in best)):
            return False
        for r in rules:
            for lit in r.body:
                a = lit.atom if isinstance(lit, Neg) else lit
                if isinstance(a, Atom) and a.pred in preds:
                    return False
        tables = {p: [] for p in preds}
        if any((id(r), "map") in self._dense_no for r in rules):
            return False   # (declined once in this run: a stage after stage of it, say)
        for r in rules:
            if self._dense_plan_of(r)[2] is None:
                return False
            p = r.head.pred
            t = dense.mapped(self, r, {}, *((self.agg[p][0], self.agg[p][1]) if p in best else (None,)))
            if t is None:
                self._dense_no.add((id(r), "map"))
                return False
            if isinstance(t, dense.Table):
                tables[r.head.pred].append(t)
            elif len(t):
                return False
        out = {}
        for p in preds:
            parts = list(tables[p])
            base = self.rels.get(p)
            if base is not None and (base.dense is not None or len(base)):
                if not parts:
                    continue   # (no rule derived anything: the base facts as they are)
                if base.dense is not None:
                    parts.append(base.dense)
                else:
                    tb = dense.Table.from_rows(base.rows, parts[0].keys, list(parts[0].vals), self.arity[p], self.symbols.off)
                    if tb is None:
                        return False
                    parts.append(tb)
            if not parts:
                continue
            t = parts[0]
            for x in parts[1:]:
                t = t.union(x)
                if t is None:
                    return False
            out[p] = t
        for p, t in out.items():
            self.rels[p] = self._dense_relation(p, t)
        self.dense_strata += 1
        self.dense_rule_runs += len(rules)
        self._stratum_done(scc, 1, t0)
        return True

    def _eval_sum_stratum(self, scc, rules):
        """A stratum of counting (sum) heads. Placed (see _placeable): it starts on the CPU while
        its inputs are small; if its deltas grow, it goes back to the GPU and the
        GPU-resident loop starts over from V_1 (it cannot take over halfway: it would count
        the derivations so far again), or else the host loop continues there."""
        t0 = time.perf_counter()
        self._check_sum_rules(scc, rules)
        preds = set(scc)
        rec = {id(r): [i for i, l in enumerate(r.body) if isinstance(l, Atom) and l.pred in preds] for r in rules}
        main, cpu = self.main_device, torch.device("cpu")
        placed = self._placeable(scc, rules, counting=True)
        base = {p: self._base_relation(p) for p in scc}
        tabled = self.dense_sums and any(self.rels[p].dense is not None for p in self._reads(scc, rules)
                                         if p in self.rels)
        # (a recursion the GPU-resident counting loop runs whole, over rows: there, not densely -
        # asked only when the dense path could take it; a planner that cannot say: densely)
        self._dense_off = False
        if self.dense_sums and main.type != "cpu" and not tabled and any(rec.values()):
            try:
                self._dense_off = self._count_resident(scc, rules)
            except Exception:
                self._dense_off = False
        try:
            if placed:
                big = max((self._size_hint(self.rels[p]) for p in self._reads(scc, rules) if p in self.rels), default=0)
                # (small inputs: start on the CPU - unless the GPU-resident counting loop takes
                # the stratum: then all of it runs there, at a small cost per iteration)
                # (nor if it reads tables: they stay where they are - a copy would be a read)
                if big < self.hybrid_rows[1] and not tabled and not self._count_resident(scc, rules):
                    self._move(scc, rules, {}, cpu)
            base = {p: b.dense.to(self.device) if b.dense is not None else self._rows_on(b, self.device)
                    for p, b in base.items()}
            iters = self._sum_fixpoint(scc, rules, rec, base, placed)
            if placed and self.device != main:
                self._move(scc, rules, {}, main)   # (copies the stratum's relations back)
        finally:   # (only a placement of its own: a stage's strata run where the stage runs)
            self._dense_off = False
            if placed and self.device != main:
                self._unmove()
        for p in scc:   # (dense float totals: checked for overflow at the end of the run)
            t = self.rels[p].dense
            if t is not None and self.sums[p] in t.vals and t.vals[self.sums[p]][1] == "f":
                self._dense_finite.append(torch.isfinite(t.vals[self.sums[p]][0]).all().to(self.main_device))
        if self.device.type == "mps" and not self._in_stages:   # (a stage's: no timing)
            torch.mps.synchronize()
        self._stratum_done(scc, iters, t0)
        # (counts are wide columns: later strata never pack them, so no wider keys are needed)

    def _count_resident(self, scc, rules) -> bool:
        """Would the GPU-resident counting loop take this stratum (checked, nothing loaded)?"""
        if self.main_device.type != "mps" or self._in_stages or self._res is None:
            return False
        preds = set(scc)
        if not any(isinstance(l, Atom) and l.pred in preds for r in rules for l in r.body):
            return False   # (no recursion: nothing to iterate there - and nothing built to find out)
        try:
            return self._resident.count_plans(scc, rules) is not None
        except (resident.Relayout, _Widen):
            return False

    def _sum_fixpoint(self, scc, rules, rec, base, placed) -> int:
        """Kleene iteration of a counting stratum from its base rows; leaves the totals in
        self.rels; returns the iterations."""
        # (integer counts as tables, and unrolled rules: in a stratum without recursion only -
        # the iteration's increments are float tables or rows)
        self._sum_flat = not any(rec.values())
        def empty():
            return {p: torch.empty((0, self.arity[p]), dtype=I64, device=self.device) for p in scc}

        prev = cur = {}

        def rekeyed(step):
            """step(); if values (set or term ids) outgrow the key width, widen the keys in
            place and redo it (it changes nothing before it returns), not the whole run."""
            while True:
                try:
                    return step()
                except _Widen as w:
                    if w.node is not None or not self._rekeyable(scc) or w.bits + 2 > self.max_pack_bits:
                        raise
                    self._rekey(w.bits)
                    for rel in [*prev.values(), *cur.values()]:
                        self._drop_keys(rel)

        def deferred():
            """(on a GPU) a list for the rules' last key-width checks: read with the sums"""
            return [] if self.device.type != "cpu" else None

        def settle(checks):
            if checks:
                self._check_widths(fetch(list(checks)))

        Table = dense.Table

        def as_table(p, x, like):
            """rows (or rows, live) of p as a sum table laid out like `like` (None: they do not fit)"""
            if isinstance(x, Table):
                return x
            if like is None:   # (an earlier part did not fit: rows from here on)
                return None
            if isinstance(x, tuple):
                x = x[0][x[1]]
            return dense.Table.from_rows(x, like.keys, [self.sums[p]], self.arity[p], self.symbols.off, reduce="sum")

        def kinds(p):   # (the sum column's kind, if known: no read to find it)
            c = self.sums[p]
            return {c: "f"} if c in self.float_cols.get(p, ()) else None

        def combine(p, items, checks):
            """p's parts summed per group: a Table if one is and the others fit it, else rows"""
            items = [x for x in items if isinstance(x, Table) or (len(x[0]) if isinstance(x, tuple) else len(x))]
            if not items:
                return empty()[p]
            tables = [x for x in items if isinstance(x, Table)]
            if len(items) == 1 and tables:
                return tables[0]   # (summed already: a cell per group, no zero totals)
            if tables:
                t = tables[0]
                for x in items:
                    if x is tables[0] or t is None:
                        continue
                    t = t.add(x) if isinstance(x, Table) else t.add_rows(x[0][x[1]] if isinstance(x, tuple) else x, kinds(p))
                if t is not None:
                    return t
                items = [x.rows() if isinstance(x, Table) else x for x in items]
            return reduce(p, items, checks)

        def total(p, old, new):
            """old totals + an increment (Tables where they fit; else rows)"""
            if not isinstance(new, Table) and not len(new):
                return old
            if not isinstance(old, Table) and not len(old):
                return new
            if isinstance(old, Table) or isinstance(new, Table):
                if isinstance(old, Table) and isinstance(new, Table):
                    t = old.add(new)
                else:   # (rows into the table: a sparse increment need fill no box of its own)
                    t, x = (old, new) if isinstance(old, Table) else (new, old)
                    t = t.add_rows(x[0][x[1]] if isinstance(x, tuple) else x, kinds(p))
                if t is not None:
                    return t
                old = old.rows() if isinstance(old, Table) else old
                new = new.rows() if isinstance(new, Table) else new
            return self._sum_reduce(p, torch.cat([old, new]))

        reuse = self.rule_reuse and self.memo and self._run_cache is not None and not self._in_stages

        def kept(r, make):
            """A rule's rows on the tensor path, kept from the last run if what it reads is as it
            was (a simulation's fixed sources - the vents along a wall: not derived every step)"""
            if not reuse or id(r) in self.clp_rules:
                return make()
            memo, key = self._kept_rows(), self._rule_key(r)
            got = memo.get(("sum", id(r)))
            if got is not None and got[0] is r and got[1] == key:
                self.rules_reused += 1
                return got[2]
            res = make()
            memo[("sum", id(r))] = (r, key, res)
            return res

        def v1():
            checks = deferred()
            parts = {p: [base[p]] for p in scc}
            held = set()
            if self._sum_flat and self.dense_kernels and dense_kernel.available(self) and not self._in_stages:
                # (a GPU: each predicate's rules that fit, one kernel - a thread a cell, no read)
                for p in scc:
                    got = dense_kernel.sum_table(self, p, [r for r in rules if r.head.pred == p])
                    if got is not None:
                        parts[p].append(got[0])
                        held |= {id(r) for r in got[1]}
                        self.dense_rule_runs += len(got[1])
            for r in rules:
                if not rec[id(r)] and id(r) not in held:
                    res = self._dense_sum_rows(r)
                    if res is None:
                        res = kept(r, lambda r=r: self._rule_rows(r, None, self.rels, {}, masked=True, defer=checks))
                    if res is not None:
                        parts[r.head.pred].append(res)
            if not any(isinstance(x, Table) for ps in parts.values() for x in ps):
                out = {p: reduce(p, parts[p], checks) for p in scc}   # (as ever)
            else:
                out = {p: combine(p, parts[p], checks) for p in scc}
            settle(checks)
            return out

        def step():
            """the next iteration's (delta, totals)"""
            checks = deferred()
            parts = {p: [] for p in scc}
            plain = None   # (the delta as rows, for rules on the tensor path)
            for r in rules:
                R = rec[id(r)]
                for j in R:
                    if ns[r.body[j].pred] == 0:
                        continue
                    at = {i: (cur if i < j else prev)[r.body[i].pred] for i in R if i != j}
                    # (linear recursion: the delta in place of the recursive atom, densely)
                    res = self._dense_sum_rows(r, {j: delta[r.body[j].pred]}) if R == [j] else None
                    if res is None:
                        if plain is None:
                            plain = {q: x.rows() if isinstance(x, Table) else x for q, x in delta.items()}
                        res = self._rule_rows(r, j, self.rels, plain, at=at, masked=True, defer=checks)
                    if res is not None:
                        parts[r.head.pred].append(res)
            none = empty()
            d, t = {}, {}
            for p in scc:
                if not parts[p]:
                    d[p], t[p] = none[p], rows[p]
                elif any(isinstance(x, Table) for x in parts[p]) or isinstance(rows[p], Table):
                    d[p] = combine(p, parts[p], checks)   # (the increment: tables where they fit)
                    t[p] = total(p, rows[p], d[p])
                else:
                    d[p], t[p] = merge(p, rows[p], parts[p], checks)
            settle(checks)
            return d, t

        def joined(items):
            """the rules' results ((rows, live): live masks its answers) as (rows, live)"""
            if not any(isinstance(x, tuple) for x in items):
                return torch.cat(items), None
            rows = torch.cat([x[0] if isinstance(x, tuple) else x for x in items])
            live = torch.cat([x[1] if isinstance(x, tuple) else torch.ones(len(x), dtype=torch.bool, device=x.device)
                              for x in items])
            return rows, live

        def reduce(p, items, checks):
            return self._sum_reduce(p, *joined(items), checks=checks)

        def merge(p, old, items, checks):
            """(the new rows' sums, the totals with them): on a GPU from one sort and read"""
            new, live = joined(items)
            if self.device.type != "cpu" and 0 < len(new) and len(old) + len(new) <= self.small_rows:
                res = self._sum_reduce_g(p, new, self.sums[p], self.sums[p] in self.float_cols.get(p, ()),
                                         live, old=old, checks=checks)
                if res is not None:
                    return res
            d = self._sum_reduce(p, new, live)
            return d, (self._sum_reduce(p, torch.cat([old, d])) if len(d) else old)

        # V_1 = facts + exit rules (V_0 = 0: rules with a recursive atom contribute nothing yet)
        rows = rekeyed(v1)
        if not any(rec.values()):   # (no recursion: V_1 is the answer)
            for p in scc:
                self.rels[p] = self._counting_relation(p, rows[p])
            return 1
        rows1 = rows   # (V_1: where the GPU-resident loop starts)
        delta = dict(rows)
        prev = {p: self._counting_relation(p, empty()[p]) for p in scc}
        cur = {p: self._counting_relation(p, rows[p]) for p in scc}
        cap = self.max_iterations if self.max_iterations is not None else 10000
        iters = 1

        def resident_from_v1():
            nonlocal rows, delta, cur, iters
            if self._res is None or not any(rec.values()):   # (no recursion: nothing to iterate)
                return False
            if any(isinstance(x, Table) for x in rows1.values()):   # (tables: iterated here)
                return False
            res = self._resident_run("run_count_stratum", scc, rules, {p: r.to(self.device) for p, r in rows1.items()})
            if res is None:
                return False
            rows, iters = res   # linear recursion: the whole fixpoint ran in the GPU-resident loop
            delta = empty()
            cur = {p: self._counting_relation(p, rows[p]) for p in scc}
            self.resident_strata += 1
            return True

        if self.device == self.main_device:
            resident_from_v1()
        ns = self._counts(delta)   # (the delta's sizes: tables' in one read)
        while any(ns.values()):
            if placed and self.device.type == "cpu" and sum(ns.values()) > self.hybrid_rows[1]:
                # grown: back to the GPU (the stratum's relations and its state)
                for p in scc:
                    self._note_widths(p, rows[p])
                self._move(scc, rules, {}, self.main_device)
                if resident_from_v1():
                    break
                dev = self.device
                rows = {p: r.to(dev) for p, r in rows.items()}
                delta = {p: d.to(dev) for p, d in delta.items()}
                prev = {p: self._counting_relation(p, prev[p].rows.to(dev)) for p in scc}
                cur = {p: self._counting_relation(p, rows[p]) for p in scc}
            self._tick()
            if iters >= cap:
                raise RuntimeError(f"no fixpoint for {scc} after {iters} iterations "
                                   "(cyclic derivations give infinite counts; for float sums: not "
                                   "converging to the tolerance)")
            delta, rows = rekeyed(step)
            cut = {p: self._sum_cut(p, delta[p], rows[p]) if self.sums[p] in self.float_cols.get(p, ()) else delta[p]
                   for p in scc}
            got = self._counts({**{(0, p): delta[p] for p in scc}, **{(1, p): cut[p] for p in scc}})   # (one read)
            grew = {p: got[(0, p)] > 0 for p in scc}
            delta, ns = cut, {p: got[(1, p)] for p in scc}
            prev, cur = cur, {p: self._counting_relation(p, rows[p]) if grew[p] else cur[p] for p in scc}
            iters += 1
        for p in scc:
            self.rels[p] = cur[p]
        return iters

    def _collect(self, rules, variants, full, delta):
        """One iteration: every rule variant evaluated (variants(rule): the body positions that
        read `delta`; None: none does) and the new head rows inserted. Returns {head pred: its
        new rows}, the next delta. If the kernels' shared output buffers overflowed, they grow
        and the iteration is redone (nothing was inserted yet)."""
        preds = list(dict.fromkeys(r.head.pred for r in rules))
        for _attempt in range(4):
            for p in preds:
                if p in self._out:
                    self._out[p][1].zero_()
            rows_out, used, plain = {}, set(), []
            live_out = {}   # pred -> [(rows, live mask or None)] of the rules run together
            reuse = self._reuse_ctx
            keys = {}
            kept = self._kept_rows()
            for r in rules:
                if reuse:   # (its inputs as they were: the rows it gave then - see _rule_reuse_ok)
                    keys[id(r)] = k = self._rule_key(r)
                    got = kept.get(id(r))
                    if got is not None and got[0] is r and got[1] == k:
                        if got[2] is not None:
                            rows_out.setdefault(r.head.pred, []).append(got[2])
                        self.rules_reused += 1
                        continue
                for v in variants(r):
                    plan = self.clp_rules.get(id(r))
                    if plan is not None:  # join, then the constraint step
                        res = self._clp_rows(r, plan, v, full, delta)
                        if res is not None:
                            rows_out.setdefault(r.head.pred, []).append(res)
                        continue
                    if self.fused and self._eval_compiled(r, v, full, delta):
                        used.add(r.head.pred)
                        continue
                    plain.append(r)
                    plain.append(self._eval_rule_g(r, v, full, delta, eager=self.device.type == "cpu"))
            # the remaining rules together (their host reads batched: see drive)
            for r, res in zip(plain[0::2], drive(plain[1::2], self.device)):
                if reuse:
                    rows = None if res is None else res[0] if res[1] is None else res[0][res[1]]
                    if rows is None or len(rows) <= self.RULE_REUSE_ROWS:
                        kept[id(r)] = (r, keys[id(r)], rows)
                if res is not None:
                    live_out.setdefault(r.head.pred, []).append(res)
            used = [p for p in preds if p in used and p in self._out]
            # the one host read per iteration for all kernel outputs
            words = torch.cat([self._out[p][1] for p in used]).tolist() if used else []
            counts = words[0::2]
            if any(words[1::2]):
                raise _Widen(max(words[1::2]))
            over = [(p, c) for p, c in zip(used, counts) if c > self._out[p][2]]
            if not over:
                break
            for p, c in over:  # grow the shared buffer and redo the iteration (relations unchanged)
                cap = max(2 * c, 1 << 20)
                self._check_budget(cap, 1)
                self._cap[p] = cap
                del self._out[p]
        else:
            raise RuntimeError("output buffers kept overflowing")
        return self._insert_new(preds, rows_out, live_out, dict(zip(used, counts)))

    def _insert_new(self, preds, rows_out, live_out, counts) -> dict:
        """The second half of _collect: the candidate head rows of an iteration inserted, the
        new ones returned per predicate. Candidates come as rows (rows_out: pred -> [rows]), as
        rows with a mask of the answers (live_out: pred -> [(rows, live or None)]) and as the
        packed keys the kernels appended to the shared output buffers (counts: pred -> how
        many; those are not in the relation yet)."""
        new, gens = {}, {}
        for p, res in live_out.items():
            if p in self.wclp or p in self.clp or p in self.agg:
                # (these take plain rows: drop the masked ones, one read)
                for rows, live in res:
                    rows_out.setdefault(p, []).append(rows if live is None else rows[live])
        for p in preds:
            ar = self.arity[p]
            if p in self.wclp:  # weighted: tables merged by ⊕; the delta: what improved / was added
                new[p] = self._w_insert(p, rows_out.get(p))
                continue
            if p in self.clp:  # constrained head: only constraints not entailed by stored ones
                new[p] = self._clp_insert(p, rows_out.get(p))
                continue
            if p in self.agg:  # aggregated head: the delta is the set of improved groups
                parts = list(rows_out.get(p, []))
                if counts.get(p):
                    parts.append(self._unpack(self._out[p][0][:counts[p]], ar))
                new[p] = self._improve(p, parts)
                continue
            if self.codec.fits(ar) and not self.rels[p].wide:
                parts, other = [], []
                if counts.get(p):
                    parts.append(self._out[p][0][:counts[p]])  # already not in the relation
                if p in rows_out:
                    other += [self.codec.pack(list(x.T)) for x in rows_out[p]]
                for rows, live in live_out.get(p, ()):   # (masked rows: key -1, dropped)
                    key = self.codec.pack(list(rows.T))
                    other.append(key if live is None else torch.where(live, key, -1))
                if other and not parts:   # (no kernel rows: one sort, then the lookup)
                    gens[p] = self._add_keys_g(p, torch.cat(other) if len(other) > 1 else other[0], lookup=True)
                    continue
                if other:   # (the kernels' rows are new already: only the others are looked up)
                    k = torch.cat(other) if len(other) > 1 else other[0]
                    if len(k) >= self.small_rows:   # (many: their repeats dropped first)
                        k = torch.unique(k)
                    parts.append(torch.where(self._member(k, self.rels[p].full_keys(self.codec)), -1, k))
                if parts:
                    gens[p] = self._add_keys_g(p, torch.cat(parts) if len(parts) > 1 else parts[0])
                    continue
            elif p in rows_out or p in live_out:
                res = [(r, None) for r in rows_out.get(p, ())] + live_out.get(p, [])
                rows = torch.cat([r for r, _ in res])
                live = None if all(m is None for _, m in res) else torch.cat(
                    [torch.ones(len(r), dtype=torch.bool, device=r.device) if m is None else m for r, m in res])
                gens[p] = self._add_rows_g(p, rows, live)
                continue
            new[p] = torch.empty((0, ar), dtype=I64, device=self.device)
        # the new rows of every predicate, inserted together (host reads batched)
        new.update(zip(gens, drive(list(gens.values()), self.device)))
        return {p: new[p] for p in preds}

    def _add_keys_g(self, p, keys, lookup=False):
        """Insert the rows with these packed keys that are new (repeats, and -1 for none, are
        dropped; lookup: those in p's relation too - else the caller dropped them); returns them."""
        rel = self.rels[p]
        keys = torch.sort(keys).values
        keep = _first_of_runs(keys)
        keep &= keys >= 0
        if lookup and self.device.type == "cpu":   # (a read costs nothing: the lookup on the distinct keys)
            keys = keys[keep]
            keys = keys[~self._member(keys, rel.full_keys(self.codec))]
            return (yield from rel.insert_g(self._unpack(keys, self.arity[p]), keys, self.codec))
        if lookup:
            keep &= ~self._member(keys, rel.full_keys(self.codec))
        if self.device.type == "cpu" or len(keys) >= self.small_rows:
            # (a read costs nothing on the CPU; many candidates: unpack and insert only the new
            # ones - the read is cheaper than working on all of them, repeats included)
            keys = keys[keep]
            return (yield from rel.insert_g(self._unpack(keys, self.arity[p]), keys, self.codec))
        rows = self._unpack(keys, self.arity[p])
        return (yield from rel.insert_g(rows, keys, self.codec, live=keep))

    def _add_rows_g(self, p, rows, live=None):
        """Insert the rows (of a relation too wide for packed keys) that are new to p's
        relation; returns them. Keys from the data's own column widths, as Codec.encode does,
        and the relation's own keys to tell the new ones (one batched read each). Rows not in
        `live` (if given) are dropped."""
        rel = self.rels[p]
        if len(rows) == 0:
            return rows
        fallback = rel.wide or self._has_float(rows)
        if not fallback:
            (tops,) = yield [(rows if live is None else torch.where(live.reshape(-1, 1), rows, 0)).max(0).values]
            tops = tops.tolist()
            widths = [max(1, int(t).bit_length()) for t in tops]
            fallback = min(tops) < 0 or sum(widths) > self.codec.max_pack_bits
        if fallback:   # (rare: ranked keys, with reads of their own)
            if live is not None:
                rows = rows[live]
            rows, keys = self._dedup(rows)
            rows, keys = self._minus(rows, keys, rel)
            yield from rel.insert_g(rows, keys, self.codec)
            return rows
        key = _pack_widths(list(rows.T), widths)
        if live is not None:
            key = torch.where(live, key, -1)
        key, perm = torch.sort(key)
        rows = rows[perm]
        keep = key >= 0
        keep[1:] &= key[1:] != key[:-1]
        if len(rel):
            if rel.own_widths() is not None:
                keep &= ~self._member(rel.own_pack(list(range(rel.arity)), list(rows.T)), rel.own_keys())
            else:
                keys_n, keys_f = self.codec.encode([list(rows.T), list(rel.rows.T)], self.device,
                                                   rank=bool(rel.wide))
                keep &= ~self._member(keys_n, [torch.sort(keys_f).values])
        if self.device.type == "cpu":
            return (yield from rel.insert_g(rows[keep], None, self.codec))
        return (yield from rel.insert_g(rows, None, self.codec, live=keep))
