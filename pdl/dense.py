"""Dense relations and dense rule evaluation.

A relation whose key columns fill a box - a network's activations a(L, S, J, V), its weights
w(L, I, J, W) - is kept as a Table: per key column a range of values (Dom), per value column a
tensor of the box's shape (float32, or int64 numbers), and a mask of the cells present (None:
all of them). No row of 64-bit ids, no sorting, no deduplication: a cell is a row. The engine
keeps such a relation as an ordinary Relation whose rows are produced only when something asks
for them (Relation.set_lazy), with the Table beside it (Relation.dense): code that knows tables
reads them, everything else reads rows as before.

Three kinds of rules are evaluated on tables (else the tensor path evaluates them, as before):

* Sum-products (plan / product): a counting rule whose head sums a product over a join,

      :- table z(_, _, _, sum).
      z(L, S, J, P) :- a(K, S, I, V), L is K + 1, w(L, I, J, W), P is W * V.

  is, per layer L, the sum over I of a[L, S, I] * w[L, I, J]: one torch.einsum ("lsi,lij->lsj",
  a matrix product). The tensor path builds a row per derivation and then groups and sums them;
  the contraction builds none. (Sum-product queries over a semiring are tensor contractions:
  Green, Karvounarakis and Tannen 2007; FAQ, Abo Khamis, Ngo and Rudra 2016.) The body: atoms,
  index arithmetic X is Y + c, comparisons of a variable with an integer, and the head's sum a
  product of factors each over one atom's variables (or an atom's value as it is). Shared, head
  and compared variables are dimensions; an anonymous column is one too (it counts derivations)
  unless the atom's other dimensions are a key.

* Maps (map_plan / mapped): one table drives - its cells are the rule's candidates - and the
  rest is elementwise over its box: other atoms looked up by the driver's dimensions (their
  values gathered, their absence a hole), negations as masks, comparisons as masks, arithmetic
  on tensors. a(L, S, J, V) :- z(L, S, J, Z), hidden(L), \\+ off(L, J), V is tanh(Z). The head's
  keys are the driver's dimensions (a constant or an offset dimension too); dimensions it drops
  are summed (a sum head), or-ed (a set), or must be single. A head key may also be a
  looked-up value (_scatter): every present cell is a row, moved to where its keys say -
  f1(X2, Y2, J, P) :- post(X, Y, I, P), link(X, Y, I, X2, Y2, J), a population streamed to its
  next cell (or bounced back). A state carried from such a table (Engine.carry) is that table
  in the next run: nothing deduplicated, read as an array. The driver is the largest table
  that makes the rule a map, else the next (h(L, P, D, H) :- x(K, P, D, V), L is K + 1,
  rms(L, D, G), ...: over this layer's x, not the gains of every layer). An atom may be
  looked up at a value of the box as well as at its dimensions - emb(T, D, V) at the piece T
  of each position: a gather - and, when nothing else binds it, a table's key holding a new
  variable adds a dimension to the box (the smallest driver first: the positions, then the
  embedding's D). Integer division and remainder by a constant (mod, div, //, rem) are
  elementwise too.

* Stencils (unroll_plan / unrolled): index arithmetic or bounds that read a small table -
  X is X0 + DX - 1 with nb(DX, DY), X =< S with side(S) - are no contraction as they stand; the
  rule copied once per row of those small atoms (their variables the row's values) is: each
  copy a sum-product over the big atoms (a shifted slice of them), the copies' totals added
  (Table.add_all). Life's neighbour count is eight shifted boards, summed. A count (N = 1) is a
  sum-product too, its totals integers (exact: float32 counts below 2^24), in a stratum without
  recursion, over tables (an unrolled count may read rows: a stencil's board; a count over
  plain rows - a sparse graph's edges - keeps the tensor path) (Engine.dense_stencils,
  PDL_STENCILS=0 to switch both off).

Either way: every input atom must be a function of its dimensions (one row per cell), and the
box dense (at most 2^24 cells, at least an eighth filled) and big enough to be worth it (at
least MIN_WORK cells: a small rule keeps the tensor path, and its float results bit for bit).
An absent row is a zero: it kills a product, as the join would. A sum whose total is zero has
no row, as on the tensor path - and an absent cell is a zero whatever value it holds (exp's
inf where the rule does not hold, say). Float sums are float32 but in another order: equal up
to rounding, not bit for bit.

Facts may also be given as an array (Engine.set_table): a Table from the start, never rows
unless a rule reads them so - a network's weights, loaded without a row of ids each.

A simulation's grid (examples/games/rush/rush.lp: a heat diffusion, step after step) stays a
table throughout: a sum's sparse parts - a few sources, the cells along a wall - are added into
the dense part's table (Table.add_rows), not each made a box of its own; a map's box is cut to
the range of every positive atom it looks up (_Box.narrow: a stencil's shifted copies stay on
the board, run after run, rather than growing by a cell a step); a stratum that reads a table
goes to the dense path before the tuple path (and the Rust loop hands it back); integer division
by a variable masks a zero divisor instead of reading it; and a carry from a table carries the
table (Engine._table_corners: two rows stand for it among the facts), so no step makes rows.
On a GPU each counting predicate's rules that fit are one Metal kernel instead, a thread a cell
(dense_kernel.py): the tensor operations here cost a launch each, which a modest grid cannot pay.
"""
from __future__ import annotations

import math
import weakref

import torch

from .arith import FLOAT1
from .hostio import upload
from .parser import Atom, Cmp, Const, Expr, Neg, Var, term_vars

MAX_CELLS = 1 << 24      # the largest box of one atom (or of a result)
MIN_FILL = 8             # an atom's rows fill at least 1 / MIN_FILL of its box
MIN_WORK = 1 << 10       # smaller rules stay on the tensor path (on the CPU)
MIN_WORK_GPU = 0         # (on a GPU the tensor path's small rules cost more: their reads, launches)
HOST_ROWS = 4096         # an atom of at most so many base facts kept on the host too is read there
ROW_DIM = 128            # a map's atom of at most so many rows, its columns all new, may add a dimension of them


def _min_work(dev) -> int:
    return MIN_WORK if dev.type == "cpu" else MIN_WORK_GPU
I64 = torch.int64
_BIN = {"+": torch.add, "-": torch.sub, "*": torch.mul, "/": torch.div}
# integer division and remainder by a nonzero integer (no cell fails; a variable divisor is checked): mod and div
# floor (the divisor's sign), // and rem truncate (toward zero)
_IDIV = {"mod": torch.remainder, "div": lambda a, b: torch.div(a, b, rounding_mode="floor"),
         "//": lambda a, b: torch.div(a, b, rounding_mode="trunc"), "rem": torch.fmod}
_CMP = {"<": torch.lt, "<=": torch.le, ">": torch.gt, ">=": torch.ge, "=": torch.eq, "!=": torch.ne}


def _anon(v) -> bool:
    """An anonymous variable ('_', named _#n by the parser; its own fresh variables, _Anon1
    and the like, are ordinary ones)."""
    return isinstance(v, Var) and v.name.startswith("_#")


def _offset(t):
    """(Y, c) if t is Y, Y + c or Y - c (c an integer), else None."""
    if isinstance(t, Var):
        return t.name, 0
    if isinstance(t, Expr) and t.op in ("+", "-"):
        a, b = t.args
        if isinstance(a, Var) and isinstance(b, Const) and type(b.value) is int:
            return a.name, b.value if t.op == "+" else -b.value
        if t.op == "+" and isinstance(b, Var) and isinstance(a, Const) and type(a.value) is int:
            return b.name, a.value
    return None


def _supported(e) -> bool:
    if isinstance(e, (Var, Const)):
        return not isinstance(e, Const) or isinstance(e.value, (int, float)) and not isinstance(e.value, bool)
    if isinstance(e, Expr):
        if e.op in _IDIV:   # (by a variable too - a grid's scale: a zero is checked as it runs)
            b = e.args[1]
            return (isinstance(b, Var) or isinstance(b, Const) and type(b.value) is int and b.value != 0) and \
                _supported(e.args[0])
        return (e.op in _BIN or e.op in FLOAT1 or e.op in ("neg", "abs", "max", "min", "sign")) and all(map(_supported, e.args))
    return False


def _factors(e):
    return _factors(e.args[0]) + _factors(e.args[1]) if isinstance(e, Expr) and e.op == "*" else [e]


def _eval(e, env, dev):
    """An expression over tensors (env: variable -> tensor; they broadcast)."""
    if isinstance(e, Var):
        return env[e.name]
    if isinstance(e, Const):
        return torch.tensor(e.value, dtype=torch.float32 if isinstance(e.value, float) else I64, device=dev)
    a = [_eval(x, env, dev) for x in e.args]
    if e.op in _BIN:
        if e.op == "/":   # (always a float, as in ISO)
            return a[0].to(torch.float32) / a[1].to(torch.float32)
        return _BIN[e.op](a[0], a[1])
    if e.op in _IDIV:
        if a[0].is_floating_point() or a[1].is_floating_point():
            raise _NotInt()
        if not isinstance(e.args[1], Const):   # (a variable divisor: a zero fails its cell, as a row fails)
            z = a[1] == 0
            if isinstance(env, _Env):   # (in a map's box: masked - no read of the device)
                env.box.restrict(~z.expand(env.box.shape()))
            elif bool(z.any()):
                raise _NotInt()   # (elsewhere: not a map - the tensor path, which fails those rows)
            return _IDIV[e.op](a[0], torch.where(z, torch.ones_like(a[1]), a[1]))
        return _IDIV[e.op](a[0], a[1])
    if e.op == "neg":
        return -a[0]
    if e.op == "abs":
        return a[0].abs()
    if e.op == "sign":
        return a[0].sign()
    if e.op in ("max", "min"):
        x, y = a
        if x.dtype != y.dtype:
            x, y = x.to(torch.float32), y.to(torch.float32)
        return torch.maximum(x, y) if e.op == "max" else torch.minimum(x, y)
    return FLOAT1[e.op][1](a[0].to(torch.float32))


class _NotInt(Exception):
    """Integer arithmetic met a float: the rule is no map (the tensor path evaluates it)."""


# ------------------------------------------------------------------------------------ boxes
class Dom:
    """A dimension's values: integers in a range (ids lo, lo + 2, ..., n of them: a cell is
    (id - lo) / 2, no sorting; values missing inside it are empty cells), or else the sorted
    distinct ids (strings, terms: a cell found by binary search)."""
    __slots__ = ("lo", "n", "vals")

    def __init__(self, lo=0, n=0, vals=None):
        self.lo, self.n, self.vals = lo, n, vals

    @staticmethod
    def of(cols):
        """The values in every one of these id columns (one read for all of them)."""
        from .hostio import fetch
        got = fetch([torch.stack([(c & 1).any().to(I64), c.min(), c.max()]) for c in cols])
        if not any(int(g[0]) for g in got):   # (integers: ids 2(v + off))
            lo = max(int(g[1]) for g in got)
            hi = min(int(g[2]) for g in got)
            n = (hi - lo) // 2 + 1 if hi >= lo else 0
            if n <= MAX_CELLS:
                return Dom(lo, n)
        d = torch.unique(cols[0])
        for c in cols[1:]:
            d = d[Dom(vals=torch.unique(c)).has(d)]   # (not torch.isin: int64 aborts on MPS)
        return Dom(vals=d)

    @staticmethod
    def each(cols):
        """A Dom of each column on its own: one read for all their ranges (sorted values where
        one holds other ids than integers)."""
        from .hostio import fetch
        got = fetch([torch.stack([(c & 1).any().to(I64), c.min(), c.max()]) for c in cols])
        out = []
        for c, g in zip(cols, got):
            n = (int(g[2]) - int(g[1])) // 2 + 1
            out.append(Dom(int(g[1]), n) if not int(g[0]) and n <= MAX_CELLS else Dom(vals=torch.unique(c)))
        return out

    def size(self) -> int:
        return self.n if self.vals is None else len(self.vals)

    @property
    def ranged(self) -> bool:
        return self.vals is None

    def has(self, col):
        if self.vals is None:
            return (col >= self.lo) & (col <= self.lo + 2 * (self.n - 1))
        if len(self.vals) == 0:
            return torch.zeros(col.shape, dtype=torch.bool, device=col.device)
        # (the sorted values, searched: torch.isin of int64 aborts on MPS)
        i = torch.searchsorted(self.vals, col.contiguous()).clamp_(max=len(self.vals) - 1)
        return self.vals[i] == col

    def index(self, col):
        return (col - self.lo) >> 1 if self.vals is None else torch.searchsorted(self.vals, col.contiguous())

    def ids(self, k):
        return self.lo + 2 * k if self.vals is None else self.vals[k]

    def all_ids(self, dev):
        return self.lo + 2 * torch.arange(self.n, dtype=I64, device=dev) if self.vals is None else self.vals

    def numbers(self, dev, off):
        """The values as numbers (a range: from the host's lo, no read)."""
        if self.vals is None:
            return ((self.lo >> 1) - off) + torch.arange(self.n, dtype=I64, device=dev)
        return _numbers(self.vals, off)

    def disjoint(self, o) -> bool:
        """(ranges) Do the two share no value?"""
        return self.ranged and o.ranged and (not self.n or not o.n or self.lo + 2 * (self.n - 1) < o.lo
                                             or o.lo + 2 * (o.n - 1) < self.lo)

    def shifted(self, c: int):
        """The values + c (integers)."""
        return Dom(self.lo + 2 * c, self.n) if self.vals is None else Dom(vals=self.vals + 2 * c)

    def same(self, o) -> bool:
        if self.ranged != o.ranged:
            return False
        if self.ranged:
            return self.lo == o.lo and self.n == o.n
        return len(self.vals) == len(o.vals) and bool(torch.equal(self.vals, o.vals))

    def meet(self, o):
        """Values in both (ranges: their overlap)."""
        if self.ranged and o.ranged:
            lo, hi = max(self.lo, o.lo), min(self.lo + 2 * (self.n - 1), o.lo + 2 * (o.n - 1))
            return Dom(lo, (hi - lo) // 2 + 1 if hi >= lo else 0)
        a = self.all_ids(o.vals.device if o.vals is not None else self.vals.device)
        return Dom(vals=a[o.has(a)])

    def join(self, o):
        """A range holding both (ranges only: None otherwise)."""
        if not (self.ranged and o.ranged):
            return None
        if not self.n:
            return o
        if not o.n:
            return self
        lo, hi = min(self.lo, o.lo), max(self.lo + 2 * (self.n - 1), o.lo + 2 * (o.n - 1))
        return Dom(lo, (hi - lo) // 2 + 1)

    def at(self, inner) -> int:
        """Where the range `inner` starts within this one."""
        return (inner.lo - self.lo) >> 1


def _numbers(ids, off, kind=None):
    """Numbers of numeric ids: int64 for integers, float32 if any is a float (None: some id is
    no number). kind ("f", "i"): known already - no read."""
    from .engine import float_of_ids, is_float_id
    if kind == "f":
        return float_of_ids(ids, off)
    if kind == "i":
        return (ids >> 1) - off
    fl = is_float_id(ids) & (ids >= 0)
    if bool(fl.any()):
        if not bool((fl | ((ids & 1) == 0)).all()):
            return None
        return float_of_ids(ids, off)
    if bool((ids & 1).any()):
        return None
    return (ids >> 1) - off


def kinds_of(rows, off):
    """Per column of rows: "f" (floats, or integers and floats), "i" (integers) or None (other
    ids) - one read for all of them."""
    from .engine import is_float_id
    from .hostio import fetch
    if not len(rows):
        return [None] * rows.shape[1]
    fl = is_float_id(rows) & (rows >= 0)
    even = (rows & 1) == 0
    got = fetch([torch.stack([fl.any(0).to(I64), (fl | even).all(0).to(I64), even.all(0).to(I64)])])[0]
    return ["f" if a and b else "i" if c else None for a, b, c in zip(*[g.tolist() for g in got])]


def rel_kinds(eng, rel):
    """kinds_of a relation's rows, made once per contents (Relation.dense_cache)."""
    k = rel.dense_cache.get("kinds")
    if k is None:
        k = rel.dense_cache["kinds"] = kinds_of(rel.rows, eng.symbols.off)
    return k


def _encode(v, kind, off):
    from .engine import ids_of_float
    return ids_of_float(v) if kind == "f" else 2 * (v.to(I64) + off)


_EXTENTS: dict = {}   # id of rows added to a table (Table.add_rows) -> (a weak reference to them, keys, their Doms)


class Table:
    """A dense relation: keys (column positions, in the box's dimension order), their Doms, the
    value columns ({column: (tensor of the box's shape, "f" float32 | "i" int64)}), the mask of
    present cells (None: all) and the integer offset of the ids (Symbols.off)."""
    __slots__ = ("arity", "keys", "doms", "vals", "mask", "off", "_n")

    def __init__(self, arity, keys, doms, vals, mask, off):
        self.arity, self.keys, self.doms, self.vals, self.mask, self.off = arity, list(keys), list(doms), vals, mask, off
        self._n = None

    @property
    def device(self):
        if self.mask is not None:
            return self.mask.device
        for t, _ in self.vals.values():
            return t.device
        return torch.device("cpu")

    @property
    def shape(self):
        return [d.size() for d in self.doms]

    def cells(self) -> int:
        return math.prod(self.shape)

    def __len__(self) -> int:
        if self._n is None:
            self._n = self.cells() if self.mask is None else int(self.mask.sum())
        return self._n

    def count(self):
        """The number of rows, as a device value (no read)."""
        if self.mask is None:
            return torch.tensor(self.cells(), dtype=I64, device=self.device)
        return self.mask.sum()

    def nonempty(self):
        """Whether there is a row, as a device value 0 or 1 (no read; cheaper than count)."""
        if self.mask is None:
            return torch.tensor(int(self.cells() > 0), dtype=I64, device=self.device)
        return self.mask.any().to(I64)

    def full_mask(self):
        return self.mask if self.mask is not None else torch.ones(self.shape, dtype=torch.bool, device=self.device)

    def to(self, dev):
        if self.device == dev:
            return self
        doms = [d if d.ranged else Dom(vals=d.vals.to(dev)) for d in self.doms]
        return Table(self.arity, self.keys, doms, {c: (t.to(dev), k) for c, (t, k) in self.vals.items()},
                     None if self.mask is None else self.mask.to(dev), self.off)

    def rows(self):
        """The rows (ids), cell by cell in the box's order."""
        dev = self.device
        if self.mask is None:
            nz = torch.stack(torch.meshgrid(*[torch.arange(n, device=dev) for n in self.shape], indexing="ij"),
                             -1).reshape(-1, len(self.shape)) if self.shape else torch.zeros((1, 0), dtype=I64, device=dev)
        else:
            nz = torch.nonzero(self.mask)
        out = torch.empty((len(nz), self.arity), dtype=I64, device=dev)
        for j, c in enumerate(self.keys):
            out[:, c] = self.doms[j].ids(nz[:, j])
        for c, (t, kind) in self.vals.items():
            v = t.reshape(-1) if self.mask is None else t[self.mask]
            out[:, c] = _encode(v, kind, self.off)
        return out

    def like(self, keys, doms, vals, mask):
        return Table(self.arity, keys, doms, vals, mask, self.off)

    # (boxes are ranges here: a table over sorted values is not combined, only read)
    def _ranged(self):
        return all(d.ranged for d in self.doms)

    def placed(self, doms):
        """This table in a box of ranges holding its own (the rest empty)."""
        if all(d.same(e) for d, e in zip(self.doms, doms)):
            return self
        shape = [d.size() for d in doms]
        sl = tuple(slice(e.at(d), e.at(d) + d.size()) for d, e in zip(self.doms, doms))
        mask = torch.zeros(shape, dtype=torch.bool, device=self.device)
        mask[sl] = True if self.mask is None else self.mask
        vals = {}
        for c, (t, kind) in self.vals.items():
            z = torch.zeros(shape, dtype=t.dtype, device=t.device)
            z[sl] = t
            vals[c] = (z, kind)
        return self.like(self.keys, doms, vals, mask)

    def narrowed(self, doms):
        """This table cut to sub-ranges of its own."""
        if all(d.same(e) for d, e in zip(self.doms, doms)):
            return self
        sl = tuple(slice(d.at(e), d.at(e) + e.size()) for d, e in zip(self.doms, doms))
        return self.like(self.keys, doms, {c: (t[sl], k) for c, (t, k) in self.vals.items()},
                         None if self.mask is None else self.mask[sl])

    def _hull(self, o):
        if self.keys != o.keys or set(self.vals) != set(o.vals) or not (self._ranged() and o._ranged()):
            return None
        return [d.join(e) for d, e in zip(self.doms, o.doms)]

    def add(self, o):
        """The sum of two sum tables (one value column): totals per cell, zero totals dropped."""
        doms = self._hull(o)
        if doms is None or math.prod(d.size() for d in doms) > MAX_CELLS:
            return None
        a, b = self.placed(doms), o.placed(doms)
        (c,) = self.vals
        va, vb = a.vals[c][0], b.vals[c][0]
        tot = (va.to(torch.float32) + vb.to(torch.float32)) if self.vals[c][1] == "f" or o.vals[c][1] == "f" else va + vb
        mask = (a.full_mask() | b.full_mask()) & (tot != 0)
        return a.like(a.keys, doms, {c: (tot, "f" if tot.is_floating_point() else "i")}, mask)

    def add_rows(self, rows, kinds=None):
        """This sum table plus rows of its relation, added cell by cell into its box - grown to
        hold them, by at most MIN_FILL cells a row: a sparse part of a sum (a few sources, the
        cells along a wall) need fill no box of its own, as Table.from_rows asks, only add to a
        dense one. Zero totals dropped. None: they do not fit (a key no integer, a value no
        number, the box too big)."""
        if not len(rows):
            return self
        if not self._ranged() or len(self.vals) != 1:
            return None
        es = _EXTENTS.get(id(rows))
        if es is None or es[0]() is not rows or es[1] != tuple(self.keys):   # (rows kept from run to run: read once)
            if len(_EXTENTS) > 256:
                _EXTENTS.clear()
            es = _EXTENTS[id(rows)] = (weakref.ref(rows), tuple(self.keys), Dom.each([rows[:, k] for k in self.keys]))
        doms = [d.join(e) for d, e in zip(self.doms, es[2])]
        if any(d is None for d in doms):
            return None
        shape = [d.size() for d in doms]
        cells = math.prod(shape)
        if cells > MAX_CELLS or cells > self.cells() + MIN_FILL * len(rows):
            return None
        (c,) = self.vals
        v = _numbers(rows[:, c], self.off, kinds[c] if kinds else None)
        if v is None:
            return None
        a = self.placed(doms)
        va, ka = a.vals[c]
        fl = ka == "f" or v.is_floating_point()
        tot = (va.to(torch.float32) if fl else va).reshape(-1).clone()
        flat = torch.zeros(len(rows), dtype=I64, device=rows.device)
        for k, d, n in zip(self.keys, doms, shape):
            flat = flat * n + d.index(rows[:, k])
        tot.index_add_(0, flat, v.to(tot.dtype))
        mask = a.full_mask().reshape(-1).clone()
        mask[flat] = True
        mask &= tot != 0
        return a.like(a.keys, doms, {c: (tot.reshape(shape), "f" if fl else "i")}, mask.reshape(shape))

    def union(self, o):
        """The union of two sets of rows (None: a cell in both with different values)."""
        doms = self._hull(o)
        if doms is None or math.prod(d.size() for d in doms) > MAX_CELLS:
            return None
        apart = any(d.disjoint(e) for d, e in zip(self.doms, o.doms))   # (no cell in both: no check)
        a, b = self.placed(doms), o.placed(doms)
        ma, mb = a.full_mask(), b.full_mask()
        both = None if apart else ma & mb
        vals = {}
        for c in self.vals:
            (va, ka), (vb, kb) = a.vals[c], b.vals[c]
            if ka != kb:
                va, vb, ka = va.to(torch.float32), vb.to(torch.float32), "f"
            if both is not None and bool((both & (va != vb)).any()):
                return None
            vals[c] = (torch.where(ma, va, vb), ka)
        return a.like(a.keys, doms, vals, ma | mb)

    @staticmethod
    def add_all(tables):
        """The sum of many sum tables at once (an unrolled rule's copies: a stencil's shifted
        boards), each added once into the box holding them all; zero totals dropped. None: they
        do not share keys and value column (the caller adds them pair by pair, or as rows)."""
        t0 = tables[0]
        if len(tables) == 1:
            return t0
        if any(t.keys != t0.keys or set(t.vals) != set(t0.vals) or len(t.vals) != 1 or not t._ranged() for t in tables):
            return None
        doms = list(t0.doms)
        for t in tables[1:]:
            doms = [d.join(e) for d, e in zip(doms, t.doms)]
        shape = [d.size() for d in doms]
        if math.prod(shape) > MAX_CELLS:
            return None
        (c,) = t0.vals
        fl = any(t.vals[c][1] == "f" for t in tables)
        dev = t0.device
        mask = torch.zeros(shape, dtype=torch.bool, device=dev)
        tot = torch.zeros(shape, dtype=torch.float32 if fl else I64, device=dev)
        for t in tables:
            if not all(d.n for d in t.doms):
                continue
            sl = tuple(slice(e.at(d), e.at(d) + d.size()) for d, e in zip(t.doms, doms))
            v = t.vals[c][0]
            if t.mask is None:
                mask[sl] = True
                tot[sl] += v.to(tot.dtype)
            else:
                mask[sl] |= t.mask
                tot[sl] += torch.where(t.mask, v, 0).to(tot.dtype)
        return t0.like(t0.keys, doms, {c: (tot, "f" if fl else "i")}, mask & (tot != 0))

    @staticmethod
    def union_all(tables):
        """The union of many tables at once (a stage-indexed relation: a table per stage),
        each copied once into the box holding them all - not a union after union, which copies
        the growing table every time. Their boxes must lie apart along some dimension (stages
        do), else (or another layout) None: the caller unions them pair by pair."""
        t0 = tables[0]
        if len(tables) == 1:
            return t0
        if any(t.keys != t0.keys or set(t.vals) != set(t0.vals) or not t._ranged() for t in tables):
            return None
        apart = None
        for j in range(len(t0.keys)):   # (a dimension along which the boxes do not overlap)
            spans = sorted((t.doms[j].lo, t.doms[j].lo + 2 * (t.doms[j].n - 1)) for t in tables if t.doms[j].n)
            if all(a[1] < b[0] for a, b in zip(spans, spans[1:])):
                apart = j
                break
        if apart is None:
            return None
        doms = list(t0.doms)
        for t in tables[1:]:
            doms = [d.join(e) for d, e in zip(doms, t.doms)]
        shape = [d.size() for d in doms]
        if math.prod(shape) > MAX_CELLS:
            return None
        dev = t0.device
        mask = torch.zeros(shape, dtype=torch.bool, device=dev)
        kinds = {c: "f" if any(t.vals[c][1] == "f" for t in tables) else "i" for c in t0.vals}
        vals = {c: torch.zeros(shape, dtype=torch.float32 if k == "f" else I64, device=dev) for c, k in kinds.items()}
        for t in tables:
            if not all(d.n for d in t.doms):
                continue
            sl = tuple(slice(e.at(d), e.at(d) + d.size()) for d, e in zip(t.doms, doms))
            mask[sl] = True if t.mask is None else t.mask
            for c, (v, _) in t.vals.items():
                vals[c][sl] = v
        return t0.like(t0.keys, doms, {c: (v, kinds[c]) for c, v in vals.items()}, mask)

    def cut(self, total, tol, abs_tol):
        """(a float sum's increment) the cells whose increment exceeds tol × the new total, or
        abs_tol: the others stop propagating (see Engine._sum_cut)."""
        t = total.narrowed(self.doms) if all(d.ranged for d in total.doms) else None
        if t is None or not all(e.meet(d).size() == d.size() for d, e in zip(self.doms, total.doms)):
            return self
        (c,) = self.vals
        d, tv = self.vals[c][0], t.vals[c][0]
        keep = self.full_mask() & (d.abs() > torch.clamp(tol * tv.abs(), min=abs_tol))
        return self.like(self.keys, self.doms, self.vals, keep)

    def slice_key(self, col, ident):
        """The rows whose column col (a key) holds id `ident`, as a table (the key: one value)."""
        j = self.keys.index(col)
        d = self.doms[j]
        if d.ranged:
            k = (ident - d.lo) >> 1
            if (ident - d.lo) & 1 or not 0 <= k < d.n:
                return None
            doms = list(self.doms)
            doms[j] = Dom(ident, 1)
            sl = tuple(slice(k, k + 1) if i == j else slice(None) for i in range(len(doms)))
            return self.like(self.keys, doms, {c: (t[sl], kk) for c, (t, kk) in self.vals.items()},
                             None if self.mask is None else self.mask[sl])
        return None

    def key_ids(self, col):
        """The ids the key column col takes in present rows."""
        j = self.keys.index(col)
        if self.mask is None:
            return self.doms[j].all_ids(self.device)
        other = tuple(i for i in range(len(self.doms)) if i != j)
        present = self.mask.any(dim=other) if other else self.mask
        return self.doms[j].ids(torch.nonzero(present).reshape(-1))

    def same_but(self, o, col):
        """Do two tables hold the same rows but for key column col (a stage's)? A device
        boolean (no read), or False when their boxes alone tell."""
        if self.keys != o.keys or set(self.vals) != set(o.vals):
            return False
        j = self.keys.index(col)
        if not all(d.same(e) for i, (d, e) in enumerate(zip(self.doms, o.doms)) if i != j):
            return False
        ma, mb = self.full_mask(), o.full_mask()
        same = (ma == mb).all()
        for c in self.vals:
            same = same & ((self.vals[c][0] == o.vals[c][0]) | ~ma).all()
        return same

    @staticmethod
    def from_rows(rows, keys, valcols, arity, off, reduce=None, doms=None, kinds=None, exact=False):
        """A table of rows: keys (columns), value columns; reduce="sum" adds rows that share a
        cell (one value column), reduce="any" keeps only which cells have rows (no values),
        else a cell may hold one row only (None if not, or if the box is too big or too
        sparse, or a value is no number). kinds: the columns' kinds_of, if known; exact: the
        doms are these rows' own (no check that they hold them)."""
        dev = rows.device
        if not len(rows):
            return None
        if doms is None:
            doms = []
            for c in keys:
                d = Dom.of([rows[:, c]])
                if d is None:
                    return None
                doms.append(d)
        elif not exact:
            keep = None
            for c, d in zip(keys, doms):
                m = d.has(rows[:, c])
                keep = m if keep is None else keep & m
            if keep is not None and not bool(keep.all()):
                return None
        shape = [d.size() for d in doms]
        cells = math.prod(shape)
        if cells > MAX_CELLS or len(rows) * MIN_FILL < cells:
            return None
        flat = torch.zeros(len(rows), dtype=I64, device=dev)
        for c, d, n in zip(keys, doms, shape):
            flat = flat * n + d.index(rows[:, c])
        cnt = torch.bincount(flat, minlength=cells)
        vals = {}
        if reduce == "sum":
            (c,) = valcols
            v = _numbers(rows[:, c], off, kinds[c] if kinds else None)
            if v is None:
                return None
            fl = v.is_floating_point()   # (integers summed as integers: counts stay exact)
            tot = torch.zeros(cells, dtype=v.dtype if not fl else torch.float32, device=dev) \
                .index_add_(0, flat, v if not fl else v.to(torch.float32))
            mask = (cnt > 0) & (tot != 0)
            vals[c] = (tot.reshape(shape), "f" if fl else "i")
        elif reduce == "any":
            mask = cnt > 0
        else:
            if int(cnt.max()) > 1:
                return None
            for c in valcols:
                if kinds and kinds[c] is None:
                    return None
                v = _numbers(rows[:, c], off, kinds[c] if kinds else None)
                if v is None:
                    return None
                z = torch.zeros(cells, dtype=v.dtype, device=dev)
                z[flat] = v
                vals[c] = (z.reshape(shape), "f" if v.is_floating_point() else "i")
            mask = cnt > 0
        return Table(arity, keys, doms, vals, mask.reshape(shape), off)   # (a mask even if full: no read)


# -------------------------------------------------------------------------- sum-products
def plan(eng, r):
    """The rule's contraction, or None: it does not qualify (see the module docstring)."""
    p = r.head.pred
    pos = eng.sums.get(p)
    if pos is None or id(r) in eng.clp_rules:
        return None
    count = pos not in eng.float_cols.get(p, ())   # (an integer sum: only a count - see below)
    if count and not eng.dense_stencils:
        return None
    hv = r.head.args[pos]
    if not isinstance(hv, Var) or any(not isinstance(t, Var) or _anon(t) for t in r.head.args):
        return None
    atoms, aliases, filters, defn = [], [], [], None
    for lit in r.body:
        if isinstance(lit, Atom):
            if lit.split is not None:
                return None
            atoms.append(lit)
        elif isinstance(lit, Cmp):
            if lit.op == "=" and lit.left == hv and defn is None:
                defn = lit.right
            elif lit.op == "=" and isinstance(lit.left, Var) and _offset(lit.right) is not None:
                aliases.append((lit.left.name, *_offset(lit.right)))
            elif isinstance(lit.left, Var) and isinstance(lit.right, Const) and type(lit.right.value) is int:
                filters.append((lit.left.name, lit.op, lit.right.value))
            elif isinstance(lit.right, Var) and isinstance(lit.left, Const) and type(lit.left.value) is int:
                flip = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "=": "=", "!=": "!="}
                filters.append((lit.right.name, flip[lit.op], lit.left.value))
            else:
                return None
        else:
            return None
    named = [t.name for a in atoms for t in a.args if isinstance(t, Var) and not _anon(t)]
    if defn is None and named.count(hv.name) == 1:
        defn = hv   # (the sum is an atom's value as it is: gb(L, J, G) :- d(L, _, J, G))
    elif hv.name in named:
        return None
    if defn is None or not atoms or not _supported(defn) or any(op not in _CMP for _, op, _ in filters):
        return None
    if count and not all(isinstance(f, Const) and type(f.value) is int for f in _factors(defn)):
        return None   # (an integer sum of values: the tensor path - a count, N = 1, is exact here)
    parent: dict = {}   # index arithmetic: classes of variables, each X = root + offset

    def find(x):
        if x not in parent:
            parent[x] = (x, 0)
        y, c = parent[x]
        if y == x:
            return x, 0
        root, c2 = find(y)
        parent[x] = (root, c + c2)
        return root, c + c2

    for x, y, c in aliases:   # x = y + c
        rx, cx = find(x)
        ry, cy = find(y)
        if rx == ry:
            if cx != cy + c:
                return None
            continue
        parent[rx] = (ry, cy + c - cx)
    if any(a.args.count(t) > 1 for a in atoms for t in a.args if isinstance(t, Var) and not _anon(t)):
        return None   # (a variable twice in one atom: an equality the box does not hold)
    special = {v for v in r.head.args if v != hv} | {Var(x) for x, *_ in aliases} | {Var(y) for _, y, _ in aliases} | \
        {Var(x) for x, *_ in filters}
    index = {v for v in named if named.count(v) > 1 or Var(v) in special}
    fvars = set().union(*(term_vars(f) for f in _factors(defn)))
    if defn != hv and hv.name in fvars:
        return None
    plan_atoms = []
    for a in atoms:
        cols = []
        for c, t in enumerate(a.args):
            if isinstance(t, Const):
                cols.append(("const", c, t.value))
            elif _anon(t) or (t.name not in index and t.name not in fvars):
                cols.append(("extra", c, None))
            elif t.name in index:
                root, off = find(t.name)
                cols.append(("idx", c, (root, off, t.name)))
            else:
                cols.append(("val", c, t.name))
        plan_atoms.append({"pred": a.pred, "cols": cols, "vars": {t.name for t in a.args if isinstance(t, Var) and not _anon(t)},
                           "factors": []})
    scalars = []
    for f in _factors(defn):
        vs = term_vars(f)
        if not vs:
            scalars.append(f)
            continue
        home = next((pa for pa in plan_atoms if vs <= pa["vars"]), None)
        if home is None:
            return None
        home["factors"].append(f)
    head = []
    roots = {col[2][0] for pa in plan_atoms for col in pa["cols"] if col[0] == "idx"}
    for i, t in enumerate(r.head.args):
        if i == pos:
            continue
        root, off = find(t.name)
        if root not in roots:   # (a head variable is an index variable, or an offset from one)
            return None
        head.append((i, root, off))
    if not head or len({root for _, root, _ in head}) < len(head):
        return None   # (no groups: a single total - see mapped)
    fl = []
    for x, op, k in filters:
        root, off = find(x)
        if root not in roots:
            return None
        fl.append((root, off, op, k))
    return {"atoms": plan_atoms, "scalars": scalars, "head": head, "pos": pos, "filters": fl,
            "arity": len(r.head.args), "count": count}


def _input(eng, lit, i, sources):
    """An atom's input: a Table, or rows (None: none)."""
    if i in sources:
        return sources[i]
    rel = eng.rels.get(lit.pred)
    if rel is None:
        return None
    return rel.dense if getattr(rel, "dense", None) is not None else rel.rows


def densify(eng, rel, keys, reduce=None):
    """A relation of rows as a Table over these key columns (the other numeric columns its
    values; reduce="any": which cells have rows, no values), made once per contents and kept
    on the relation (Relation.dense_cache): for every rule and run that reads it so (a
    network's weights: by each layer's rule; its training points: every step). None: the rows
    do not make one."""
    k = (tuple(sorted(keys)), reduce)
    if k not in rel.dense_cache:
        t = None
        if len(rel):
            rows = rel.rows
            doms = Dom.each([rows[:, c] for c in k[0]]) if k[0] else []
            cells = math.prod(d.size() for d in doms)
            if cells <= MAX_CELLS and len(rows) * MIN_FILL >= cells:   # (dense enough: then the kinds)
                kinds = rel_kinds(eng, rel)
                vals = [c for c in range(rel.arity) if c not in k[0] and kinds[c] is not None]
                t = Table.from_rows(rows, list(k[0]), vals, rel.arity, eng.symbols.off, reduce=reduce,
                                    doms=doms, kinds=kinds, exact=True)
        rel.dense_cache[k] = t
    return rel.dense_cache[k]


def densified(eng, rel, pa):
    """densify for a plan atom: its index and constant columns the keys (its anonymous ones
    too if those are no key)."""
    base = tuple(c for kind, c, _ in pa["cols"] if kind in ("idx", "const"))
    extra = tuple(c for kind, c, _ in pa["cols"] if kind == "extra")
    for keys in (base, base + extra) if extra else (base,):
        t = densify(eng, rel, keys)
        if t is not None:
            return t
    return None


def _table_fits(pa, T) -> bool:
    """Can the plan read this table directly (its index columns keys with ranges, its value
    columns values)?"""
    for kind, c, _ in pa["cols"]:
        if c in T.keys:
            if kind == "val" or not T.doms[T.keys.index(c)].ranged:
                return False
        elif kind == "idx" or kind == "val" and c not in T.vals:
            return False
    return True


def _filter_range(dom, off, op, k_id):
    """A range dom (of a root) cut by the comparison X op k (X = root + off); None: not a
    range afterwards (!=)."""
    lo, hi = dom.lo + 2 * off, dom.lo + 2 * off + 2 * (dom.n - 1)   # (X's ids)
    if op == ">":
        lo = max(lo, k_id + 2)
    elif op == ">=":
        lo = max(lo, k_id)
    elif op == "<":
        hi = min(hi, k_id - 2)
    elif op == "<=":
        hi = min(hi, k_id)
    elif op == "=":
        lo, hi = max(lo, k_id), min(hi, k_id)
    else:
        return None
    if (lo - dom.lo) & 1:
        lo += 1
    n = (hi - lo) // 2 + 1 if hi >= lo else 0
    return Dom(lo - 2 * off, max(0, n))


def product(eng, r, pl, sources):
    """The rule's totals as a Table (rows if a dimension is no integer range), or None: an
    atom is not a function of its dimensions, or the box is too big, too sparse or too small.
    sources: body atom number -> rows or a Table to read instead of the relation (a delta)."""
    from .engine import float_of_ids, ids_of_float
    dev, off0 = eng.device, eng.symbols.off
    empty = torch.empty((0, pl["arity"]), dtype=I64, device=dev)
    k = 0
    data = []   # (plan atom, rows | None, Table | None)
    for i, lit in enumerate(r.body):
        if not isinstance(lit, Atom):
            continue
        pa = pl["atoms"][k]
        k += 1
        src = _input(eng, lit, i, sources)
        if src is None or not isinstance(src, Table) and len(src) == 0:
            return empty
        if not isinstance(src, Table) and i not in sources and \
                (len(src) >= 64 or (tuple(sorted(c for k, c, _ in pa["cols"] if k in ("idx", "const"))), None)
                 in eng.rels[lit.pred].dense_cache):
            t = densified(eng, eng.rels[lit.pred], pa)   # (rows read densely: made once)
            if t is not None:
                src = t
        T = src if isinstance(src, Table) else None
        if T is not None and not _table_fits(pa, T):
            src, T = T.rows(), None
        if T is not None:
            T = T.to(dev)
            data.append((pa, None, T))
            continue
        rel = eng.rels.get(lit.pred)
        if i not in sources and rel is not None and rel.host is not None and len(rel.host) <= HOST_ROWS:
            R = rel.host   # (a few facts given from the host - a step's sources: worked on there, no reads)
        else:
            R = src.to(dev)
        keep = None
        for kind, c, v in pa["cols"]:
            if kind == "const":
                m = R[:, c] == eng.symbols.intern(v)
                keep = m if keep is None else keep & m
        for kind, c, v in pa["cols"]:
            if kind != "idx":
                continue
            root, off, _ = v
            for froot, foff, op, kk in pl["filters"]:
                if froot == root:   # (the filtered variable's id from this column's: shifted by the offsets)
                    m = _CMP[op](R[:, c] + 2 * (foff - off), eng.symbols.intern(kk))
                    keep = m if keep is None else keep & m
        if keep is not None:
            R = R[keep]
            if len(R) == 0:
                return empty
        data.append((pa, R, None))
    if dev.type != "cpu" and any(R is not None and R.device != dev for _, R, _ in data):
        # (rows worked on the host only as the one rows operand among tables of ranges: else their
        # dimensions meet rows or sorted values on the device - they go there too)
        # (and its index columns integers - a range: strings would make sorted values on the host)
        if sum(R is not None for _, R, _ in data) > 1 or any(T is not None and not T._ranged() for _, _, T in data) \
                or any(R is not None and R.device != dev and bool((R[:, c] & 1).any())
                       for pa, R, _ in data for kind, c, _ in pa["cols"] if kind == "idx"):
            data = [(pa, R.to(dev) if R is not None else None, T) for pa, R, T in data]
    # the dimensions: each index variable's root, its range the values every atom with it has
    # (the join matches no other); a table's range is its own, cut by the comparisons. Rows
    # with another value are dropped, which can narrow other ranges in turn: to a fixpoint.
    for _ in range(4):
        coords, tdoms = {}, {}
        for pa, R, T in data:
            for kind, c, v in pa["cols"]:
                if kind != "idx":
                    continue
                root, off, _ = v
                if T is not None:
                    tdoms.setdefault(root, []).append(T.doms[T.keys.index(c)].shifted(-off))
                else:
                    coords.setdefault(root, []).append(R[:, c] - 2 * off if off else R[:, c])
        doms = {}
        for root in set(coords) | set(tdoms):
            d = Dom.of(coords[root]) if root in coords else None
            for td in tdoms.get(root, ()):
                d = td if d is None else d.meet(td)
            for froot, foff, op, kk in pl["filters"]:
                if froot == root and root in tdoms:
                    if not d.ranged:
                        return None
                    d = _filter_range(d, foff, op, eng.symbols.intern(kk))
                    if d is None:
                        return None
            if d.size() == 0:
                return empty
            doms[root] = d
        kept, dropped = [], False
        for pa, R, T in data:
            if R is not None:
                keep = None
                for kind, c, v in pa["cols"]:
                    if kind == "idx":
                        m = doms[v[0]].has(R[:, c] - 2 * v[1] if v[1] else R[:, c])
                        keep = m if keep is None else keep & m
                if keep is not None and not bool(keep.all()):
                    R = R[keep]
                    dropped = True
                    if len(R) == 0:
                        return empty
            kept.append((pa, R, T))
        data = kept
        if not dropped:
            break
    if math.prod(d.size() for d in doms.values()) < _min_work(dev):
        return None   # (small: the tensor path, and its float sums bit for bit)
    letters = iter("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
    letter = {root: next(letters) for root in doms}
    operands, specs = [], []
    for pa, R, T in data:
        if T is not None:
            op_spec = _table_operand(eng, pa, T, doms, letter, letters, off0, dev)
            if op_spec is None:
                return None
            if op_spec == "empty":
                return empty
            operands.append(op_spec[0])
            specs.append(op_spec[1])
            continue
        dims, idx = [], []
        for kind, c, v in pa["cols"]:
            if kind == "idx":
                root, off, _ = v
                dims.append((letter[root], doms[root].size()))
                idx.append(doms[root].index(R[:, c] - 2 * off if off else R[:, c]))
        extras = [c for kind, c, _ in pa["cols"] if kind == "extra"]
        rd = R.device   # (the host, for rows kept there: the operand made there, then sent)
        flat = _flat(idx, [d for _, d in dims], len(R), rd)
        if extras and len(R) > 1 and not _unique(flat, math.prod(d for _, d in dims)):
            # (the index columns are no key: the extra columns count derivations - dimensions too)
            for c in extras:
                u, inv = torch.unique(R[:, c], return_inverse=True)
                dims.append((next(letters), len(u)))
                idx.append(inv)
            flat = _flat(idx, [d for _, d in dims], len(R), rd)
        cells = math.prod(d for _, d in dims)
        if cells > MAX_CELLS or len(R) * MIN_FILL < cells or len(R) > 1 and not _unique(flat, cells):
            return None   # (too big, too sparse, or two rows in one cell: values differ)
        env = {}
        for kind, c, v in pa["cols"]:
            if kind == "val":
                env[v] = float_of_ids(R[:, c], off0)
            elif kind == "idx":
                env[v[2]] = float_of_ids(R[:, c], off0)
        val = torch.ones(len(R), dtype=torch.float32, device=rd)
        for f in pa["factors"]:
            val = val * _eval(f, env, rd)
        T2 = torch.zeros(cells, dtype=torch.float32, device=rd)
        T2[flat] = val
        operands.append(upload(T2.reshape([d for _, d in dims]), dev))
        specs.append("".join(l for l, _ in dims))
    out_roots = [root for _, root, _ in pl["head"]]
    if math.prod(doms[root].size() for root in out_roots) > MAX_CELLS:
        return None
    if pl["count"]:   # (a count: at most the summed-out box's cells times the constant, exact in float32)
        k = math.prod(abs(f.value) for f in pl["scalars"])
        if math.prod(d.size() for root, d in doms.items() if root not in out_roots) * k >= 1 << 24:
            return None
    res = torch.einsum(",".join(specs) + "->" + "".join(letter[root] for root in out_roots), *operands)
    for f in pl["scalars"]:
        res = res * float(_eval(f, {}, dev))
    if pl["count"]:
        res = res.round().to(I64)
    p = r.head.pred
    packed = [i for i, _, _ in pl["head"] if i not in eng.float_cols.get(p, ()) and i not in eng.wide_cols.get(p, ())]
    if all(doms[root].ranged for root in out_roots):   # (a table: no rows)
        hd = [doms[root].shifted(off) for _, root, off in pl["head"]]
        if any(d.lo < 0 for d in hd):
            return None   # (a negative integer: the tensor path rebiases for it)
        order = sorted(range(len(pl["head"])), key=lambda j: pl["head"][j][0])
        res = res.permute(order)
        keys = [pl["head"][j][0] for j in order]
        hd = [hd[j] for j in order]
        mask = res != 0
        if packed:   # (new integers from index arithmetic may outgrow the key width)
            eng._check_widths([max(d.lo + 2 * (d.n - 1) for c, d in zip(keys, hd) if c in packed)])
        return Table(pl["arity"], keys, hd, {pl["pos"]: (res, "i" if pl["count"] else "f")}, mask, off0)
    at = torch.nonzero(res)
    tot = res[tuple(at.T)]
    out = torch.empty((len(at), pl["arity"]), dtype=I64, device=dev)
    for j, (i, root, off) in enumerate(pl["head"]):
        col = doms[root].ids(at[:, j]) + 2 * off
        if off and len(col) and bool((col < 0).any()):
            return None
        out[:, i] = col
    out[:, pl["pos"]] = _encode(tot, "i", off0) if pl["count"] else ids_of_float(tot)
    if len(out) and packed:
        eng._check_widths([int(out[:, packed].max())])
    return out


def _table_operand(eng, pa, T, doms, letter, letters, off0, dev):
    """A table's operand for the contraction: (tensor, its letters), "empty", or None."""
    # its dimensions cut to the roots' ranges; a constant selects; an extra key is summed over
    sel, newdoms, dims = [], [], []
    for j, c in enumerate(T.keys):
        kind, _, v = next(col for col in pa["cols"] if col[1] == c)
        d = T.doms[j]
        if kind == "idx":
            root, off, _ = v
            want = doms[root].shifted(off)
            sel.append(slice(d.at(want), d.at(want) + want.size()))
            newdoms.append(want)
            dims.append(letter[root])
        elif kind == "const":
            ident = eng.symbols.intern(v)
            k = (ident - d.lo) >> 1
            if (ident - d.lo) & 1 or not 0 <= k < d.n:
                return "empty"
            sel.append(k)
        else:   # (extra: a dimension of its own)
            sel.append(slice(None))
            newdoms.append(d)
            dims.append(next(letters))
    sl = tuple(sel)
    mask = None if T.mask is None else T.mask[sl]
    env = {}
    for kind, c, v in pa["cols"]:
        if c in T.vals:
            t, _ = T.vals[c]
            t = t[sl]
            if kind == "val":
                env[v] = t
            elif kind == "const":
                m = t == v
                mask = m if mask is None else mask & m
    for kind, c, v in pa["cols"]:   # (an index variable a factor reads: its values, broadcast)
        if kind == "idx" and c in T.keys:
            pos = [x for x in range(len(T.keys)) if not isinstance(sel[x], int)].index(T.keys.index(c))
            nums = newdoms[pos].numbers(dev, off0)
            shape = [1] * len(dims)
            shape[pos] = -1
            env[v[2]] = nums.reshape(shape)
    shape = [d.size() for d in newdoms]
    val = None
    for f in pa["factors"]:   # (one factor, a value as it is: the table's own tensor, no copy)
        x = _eval(f, env, dev)
        val = x if val is None else val * x
    if val is None:
        val = torch.ones(shape, dtype=torch.float32, device=dev)
    else:
        if val.dtype != torch.float32:
            val = val.to(torch.float32)
        if list(val.shape) != shape:
            val = val.expand(shape)
    if mask is not None:   # (an absent cell is a zero, whatever its value: exp's inf there too)
        val = torch.where(mask, val, torch.zeros((), dtype=val.dtype, device=dev))
    return val, "".join(dims)


def _flat(idx, sizes, n, dev):
    flat = torch.zeros(n, dtype=I64, device=dev)
    for x, d in zip(idx, sizes):
        flat = flat * d + x
    return flat


def _unique(flat, cells) -> bool:
    """Is every cell hit at most once?"""
    if len(flat) == 0:
        return True
    if cells > MAX_CELLS:
        return False
    return int(torch.bincount(flat, minlength=cells).max()) <= 1


# ------------------------------------------------------------------------------- unrolling
# A rule whose index arithmetic or bounds read a small table - a neighbourhood nb(DX, DY), a
# board's side(S) - is no contraction as it stands: X is X0 + DX - 1 adds two variables, and
# X =< S compares two. Copied once per row of the small atoms, their variables those rows'
# values, it is: X is X0 + 0 - 1 is X0 - 1, a constant shift, and X =< 256 a bound. Each copy is
# a contraction over the big atoms (a shifted slice of them), the copies' totals added - a
# stencil (Life's neighbour count: eight shifted copies of the board, summed).
SMALL_ATOM = 32   # an atom of at most so many rows is unrolled; at most so many copies in all


def _linear(t):
    """t as ({variable: coefficient}, constant) if it is integers and variables under + and -;
    else None."""
    if isinstance(t, Var):
        return {t.name: 1}, 0
    if isinstance(t, Const):
        return ({}, t.value) if type(t.value) is int else None
    if isinstance(t, Expr) and t.op in ("+", "-"):
        a, b = _linear(t.args[0]), _linear(t.args[1])
        if a is None or b is None:
            return None
        sg = 1 if t.op == "+" else -1
        co = dict(a[0])
        for v, k in b[0].items():
            co[v] = co.get(v, 0) + sg * k
        return {v: k for v, k in co.items() if k}, a[1] + sg * b[1]
    return None


def _fold(t):
    """t with its integer constants folded: a constant, or Y + c, where it is one."""
    lin = _linear(t)
    if lin is None:
        return t
    co, c = lin
    if not co:
        return Const(c)
    if len(co) == 1 and next(iter(co.values())) == 1:
        v = Var(next(iter(co)))
        return v if c == 0 else Expr("+", (v, Const(c)))
    return t


def _subst(t, env):
    if isinstance(t, Var):
        return env.get(t.name, t)
    if isinstance(t, Expr):
        return Expr(t.op, tuple(_subst(a, env) for a in t.args))
    return t


def _ground(t):
    """The number a ground term is (+ - * of numbers), or None."""
    if isinstance(t, Const):
        return t.value if isinstance(t.value, (int, float)) and not isinstance(t.value, bool) else None
    if isinstance(t, Expr) and t.op in ("+", "-", "*"):
        a, b = _ground(t.args[0]), _ground(t.args[1])
        if a is None or b is None:
            return None
        return a + b if t.op == "+" else a - b if t.op == "-" else a * b
    return None


_PY_CMP = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
           ">=": lambda a, b: a >= b, "=": lambda a, b: a == b, "!=": lambda a, b: a != b}


def unroll_plan(r):
    """The body atoms a rule may be unrolled over (see above): those with a variable of an
    equation or comparison that plan() takes no other way; or None."""
    loose = set()
    for lit in r.body:
        if isinstance(lit, Cmp):
            vl, vr = term_vars(lit.left), term_vars(lit.right)
            plain = lit.op == "=" and isinstance(lit.left, Var) and (_offset(lit.right) is not None or not vr) or \
                isinstance(lit.left, Var) and not vr or isinstance(lit.right, Var) and not vl
            if not plain:
                loose |= vl | vr
        elif not isinstance(lit, Atom):
            return None
    cands = [i for i, lit in enumerate(r.body) if isinstance(lit, Atom) and lit.split is None and
             lit.pred != r.head.pred and loose & {t.name for t in lit.args if isinstance(t, Var)}]
    return cands or None


def unroll_picks(eng, r, cands, sources):
    """The small atoms of cands (at most SMALL_ATOM rows each, not a delta) the rule is
    unrolled over, or None. (How many copies: those of their rows that agree - unrolled.)"""
    picks = []
    for i in cands:
        rel = eng.rels.get(r.body[i].pred)
        if i in sources or rel is None:
            continue
        if len(rel) <= SMALL_ATOM:
            picks.append(i)
    big = [i for i, lit in enumerate(r.body) if isinstance(lit, Atom) and i not in picks]
    if not big:   # (nothing big left to contract over: copies would only go to rows - a few sources)
        return None
    return picks or None


def unrolled(eng, r, picks):
    """The rule's copies, one per row of the small atoms picks: [(copy, {body position: its
    position in the copy})]; [] if a small atom has no row that fits; None: a comparison it
    cannot decide."""
    from .parser import Rule
    envs = [{}]
    for i in picks:   # (each row of each small atom: a derivation; the copies, one per combination)
        a = r.body[i]
        rows = [[eng.symbols.decode(v) for v in row] for row in eng.rels[a.pred].rows.cpu().tolist()]
        nxt = []
        for env in envs:
            for row in rows:
                e2 = dict(env)
                ok = True
                for t, v in zip(a.args, row):
                    if isinstance(t, Const):
                        ok = t.value == v and type(t.value) is type(v)
                    elif not _anon(t):
                        ok = e2.setdefault(t.name, v) == v
                    if not ok:
                        break
                if ok:
                    nxt.append(e2)
        envs = nxt
        if len(envs) > SMALL_ATOM:   # (the rows that agree: at most so many copies)
            return None
    out = []
    for env in envs:
        cenv = {k: Const(v) for k, v in env.items()}
        body, at, dead = [], {}, False
        for j, lit in enumerate(r.body):
            if j in picks:
                continue
            if isinstance(lit, Atom):
                at[j] = len(body)
                body.append(Atom(lit.pred, tuple(_subst(t, cenv) for t in lit.args), lit.split))
                continue
            left, right = _fold(_subst(lit.left, cenv)), _fold(_subst(lit.right, cenv))
            if not term_vars(left) and not term_vars(right):   # (decided by the row: kept or dropped)
                a, b = _ground(left), _ground(right)
                if a is None or b is None:
                    return None
                if not _PY_CMP[lit.op](a, b):
                    dead = True
                    break
                continue
            body.append(Cmp(lit.op, left, right))
        if not dead:
            out.append((Rule(Atom(r.head.pred, tuple(_subst(t, cenv) for t in r.head.args)), body), at))
    return out


# --------------------------------------------------------------------------------- maps
def map_plan(eng, r):
    """Can the rule be a map over a table (checked again when it runs)? The plan: its head and
    body as they are, or None."""
    if id(r) in eng.clp_rules:
        return None
    for t in r.head.args:
        if not (isinstance(t, Const) and isinstance(t.value, (int, str)) or isinstance(t, Var) and not _anon(t)):
            return None
    for lit in r.body:
        if isinstance(lit, Neg):
            lit = lit.atom
        if isinstance(lit, Atom):
            if lit.split is not None or any(not isinstance(t, (Var, Const)) for t in lit.args):
                return None
        elif isinstance(lit, Cmp):
            if not all(_supported(x) for x in (lit.left, lit.right)):
                return None
        else:
            return None
    if not any(isinstance(lit, Atom) for lit in r.body):
        return None
    return {"rule": r}


class _Box:
    """The driver's box while a map rule runs: its dimensions (Doms), the variables bound to
    them, values (tensors that broadcast to the box) and the mask so far."""

    def __init__(self, doms, dev, off):
        self.doms, self.dev, self.off = doms, dev, off
        self.dim = {}     # variable -> dimension
        self.alias = {}   # variable -> (dimension, offset)
        self.env = {}     # variable -> tensor (values; dimensions' numbers on demand)
        self.mask = None

    def shape(self):
        return [d.size() for d in self.doms]

    def numbers(self, j):
        shape = [1] * len(self.doms)
        shape[j] = -1
        return self.doms[j].numbers(self.dev, self.off).reshape(shape)

    def get(self, name):
        if name in self.env:
            return self.env[name]
        if name in self.dim:
            return self.numbers(self.dim[name])
        if name in self.alias:
            j, c = self.alias[name]
            return self.numbers(j) + c
        raise KeyError(name)

    def bound(self, name) -> bool:
        return name in self.env or name in self.dim or name in self.alias

    def restrict(self, m):
        self.mask = m if self.mask is None else self.mask & m

    def narrow(self, j, dom) -> bool:
        """Dimension j cut to the range dom (within its own): values and mask sliced along it.
        False: not done (a value of another shape)."""
        d, nd = self.doms[j], len(self.doms)
        ts = list(self.env.values()) + ([self.mask] if self.mask is not None else [])
        if any(t.dim() not in (0, nd) for t in ts):
            return False
        start, n = d.at(dom), dom.size()
        cut = lambda t: t.narrow(j, start, n) if t.dim() == nd and t.shape[j] == d.size() != 1 else t
        self.env = {k: cut(v) for k, v in self.env.items()}
        if self.mask is not None:
            self.mask = cut(self.mask)
        self.doms = self.doms[:j] + [dom] + self.doms[j + 1:]
        return True

    def add_dim(self, name, dom):
        """A new last dimension (a variable over dom): values and mask so far the same along it."""
        n = len(self.doms)
        grow = lambda t: t.unsqueeze(-1) if t.dim() == n else t
        self.env = {k: grow(v) for k, v in self.env.items()}
        if self.mask is not None:
            self.mask = grow(self.mask)
        self.doms = self.doms + [dom]
        self.dim[name] = n


def mapped(eng, r, sources, sum_pos=None, red="sum"):
    """A map rule's head rows as a Table, or None (it does not run as a map here). sum_pos:
    the head's aggregated column, red how dropped dimensions reduce into it (sum, max, min)."""
    dev = eng.device
    lits = list(r.body)
    # the driver: a table among the positive atoms - or a relation of rows made one (once per
    # contents), if the rule reads a table already (the update w1 = w - r * gw); the largest
    # first, then the others if the rule is no map over it (h(L, P, D, H) :- x(K, P, D, V),
    # L is K + 1, ss(L, P, Q), rms(L, D, G): over x, not the larger rms of every layer)
    tabled = False
    for i, lit in enumerate(lits):
        a = lit.atom if isinstance(lit, Neg) else lit
        if isinstance(a, Atom):
            src = _input(eng, a, i, sources)
            if isinstance(src, Table):
                tabled = True
            elif isinstance(lit, Atom) and (src is None or len(src) == 0):
                return _empty_like(eng, r)   # (an atom without rows: nothing derived, nothing read)
    # (rows may drive where the rule reads a table already, or on a GPU when they are many
    # base facts - densified once and kept, they spare the GPU-resident loop's reads; rows
    # derived afresh every stage are left alone)
    # (and a simulation's state, set by a carry: made a table once, it stays one - see _scatter;
    # and outside stages a large derived relation - a cave's floor: made a table once per contents,
    # on the CPU too, when the rule reads a few rows besides - a step's lights, a dimension of them
    # (_apply): one broadcast, not a copy of the rule per light)
    rows_ok = tabled or dev.type != "cpu" or _row_dim_rule(eng, lits, sources)
    cands = []
    for i, lit in enumerate(lits):
        if isinstance(lit, Atom):
            src = _input(eng, lit, i, sources)
            state = lit.pred in getattr(eng, "_carried_rows", ()) and getattr(eng, "dense_stencils", False)
            if not isinstance(src, Table) and (rows_ok or state) and i not in sources and len(src) and \
                    (tabled or len(src) >= MIN_WORK and (lit.pred in eng.base or not getattr(eng, "_in_stages", False))):
                src = _drive_rows(eng, eng.rels[lit.pred], lit)
            if isinstance(src, Table) and src._ranged():
                cands.append((src.cells(), i, src))
    if not cands:
        return None
    cands.sort(key=lambda c: -c[0])
    if sum_pos is not None and cands[0][0] < _min_work(dev):
        return None
    # (first as lookups over the driver, the largest first; then letting a table's keys add
    # dimensions to the box, the smallest driver first - fresh(P), token(P, T), emb(T, D, V):
    # over the positions, the embedding gathered, not over the whole embedding)
    for grow, order in ((False, cands), (True, cands[::-1])):
        for _, bi, T in order:
            try:
                out = _map_over(eng, r, lits, bi, T.to(dev), sources, sum_pos, grow, red)
            except _NotInt:
                out = None
            if out is not None:
                return out
    return None


def _row_dim_rule(eng, lits, sources) -> bool:
    """Does the rule read, besides large relations, an atom of a few rows (at most ROW_DIM) whose
    variables no other atom has - a dimension of its rows (see _apply)?"""
    atoms = [(i, lit) for i, lit in enumerate(lits) if isinstance(lit, Atom)]
    for i, lit in atoms:
        if i in sources or lit.pred not in eng.rels or not 0 < len(eng.rels[lit.pred]) <= ROW_DIM:
            continue
        mine = {t.name for t in lit.args if isinstance(t, Var) and not _anon(t)}
        others = set()
        for j, l in atoms:
            if j != i:
                others |= {t.name for t in l.args if isinstance(t, Var)}
        if mine and not mine & others:
            return True
    return False


def _map_over(eng, r, lits, bi, T, sources, sum_pos, grow=False, red="sum"):
    """The map rule over the driver T (the body's literal bi), or None. grow: a table's key
    with a new variable may add a dimension (when nothing else binds it)."""
    dev, off = eng.device, eng.symbols.off
    D = lits[bi]
    # the driver's columns: its keys are the box's dimensions (a constant selects one value)
    sel, doms = [], []
    box = _Box([], dev, off)
    for j, c in enumerate(T.keys):
        t = D.args[c]
        d = T.doms[j]
        if isinstance(t, Const):
            ident = eng.symbols.intern(t.value)
            k = (ident - d.lo) >> 1
            if (ident - d.lo) & 1 or not 0 <= k < d.n:
                return _empty_like(eng, r)
            sel.append(slice(k, k + 1))
            doms.append(Dom(ident, 1))
        else:
            if not _anon(t):
                if t.name in box.dim:
                    return None
                box.dim[t.name] = len(doms)
            sel.append(slice(None))
            doms.append(d)
    box.doms = doms
    sl = tuple(sel)
    if T.mask is not None:
        box.mask = T.mask[sl]
    for c, (tv, kind) in T.vals.items():
        t = D.args[c]
        if isinstance(t, Const):
            box.restrict(tv[sl] == t.value)
        elif isinstance(t, Var) and not _anon(t):
            if box.bound(t.name):
                return None
            box.env[t.name] = tv[sl]
    pending = [lit for i, lit in enumerate(lits) if i != bi]
    expand = False
    while pending:
        progress, rest = False, []
        for lit in pending:
            got = _apply(eng, box, lit, sources, lits.index(lit) if lit in lits else -1, expand and not progress)
            if got is None:
                return None
            if got == "later":
                rest.append(lit)
            elif got == "empty":
                return _empty_like(eng, r)
            else:
                progress = True
        if not progress and rest:
            if expand or not grow:
                return None
            expand = True   # (nothing else binds them: a table's key with a new variable adds a dimension)
        else:
            expand = False
        pending = rest
    return _head(eng, r, box, sum_pos, red)


def _drive_rows(eng, rel, atom):
    """A relation of rows as a driver: its integer columns that hold variables or constants
    the keys, the rest values (None: not dense, or a value is no number)."""
    kinds = rel_kinds(eng, rel)
    keys = [c for c, t in enumerate(atom.args) if kinds[c] == "i" and not _anon(t)]
    if any(kinds[c] is None and not _anon(t) for c, t in enumerate(atom.args)):
        return None
    # every integer column a key; else (too sparse, or not one row a cell) the first ones, the
    # rest values - token(P, T): a piece per position, keyed by the position
    for k in range(len(keys), 0, -1):
        t = densify(eng, rel, keys[:k])
        if t is not None:
            return t
    return None


def _aligned(eng, box, T, on, consts):
    """A lookup's table aligned to the box: (present, {column: values}) shaped to broadcast
    over the box, or None (not that shape). on: (column, box dimension, offset)."""
    if sorted(T.keys) != sorted([c for c, _, _ in on] + [c for c, _ in consts]) or not T._ranged():
        return None
    if len({j for _, j, _ in on}) < len(on) or any(not box.doms[j].ranged for _, j, _ in on):
        return None
    jof = {c: (j, k) for c, j, k in on}
    cof = dict(consts)
    have, want = [], []
    for c, d in zip(T.keys, T.doms):
        if c in jof:
            j, k = jof[c]
            target = box.doms[j].shifted(k)   # (the box's values in this column's ids)
            have.append(d.meet(target))
            want.append(target)
        else:
            ident = eng.symbols.intern(cof[c])
            if (ident - d.lo) & 1 or not d.lo <= ident <= d.lo + 2 * (d.n - 1):
                return "none"
            have.append(Dom(ident, 1))
            want.append(Dom(ident, 1))
    if any(h.size() == 0 for h in have):
        return "none"
    A = T.narrowed(have).placed(want)
    # its axes into the box's order (constants' axes dropped), the others of size one
    sel = tuple(0 if c in cof else slice(None) for c in T.keys)
    order = [jof[c][0] for c in T.keys if c in jof]
    perm = sorted(range(len(order)), key=lambda x: order[x])
    shape = [box.doms[j].size() if j in order else 1 for j in range(len(box.doms))]

    def fit(t):
        t = t[sel]
        return (t.permute(perm) if perm else t).reshape(shape)

    return fit(A.full_mask()), {c: fit(v) for c, (v, _) in A.vals.items()}


def _empty_like(eng, r):
    return torch.empty((0, len(r.head.args)), dtype=I64, device=eng.device)


def _apply(eng, box, lit, sources, i, expand=False):
    """One body literal on the box: True (done), "later" (unbound variables), "empty", None.
    expand: a table's key column holding a new variable adds a dimension to the box (else
    "later": another literal may bind it)."""
    dev, off = box.dev, box.off
    if isinstance(lit, Cmp):
        names = term_vars(lit.left) | term_vars(lit.right)
        unbound = [n for n in names if not box.bound(n)]
        if lit.op == "=" and isinstance(lit.left, Var) and unbound == [lit.left.name]:
            o = _offset(lit.right)
            if o is not None and o[0] in box.dim and not isinstance(lit.right, Var):
                box.alias[lit.left.name] = (box.dim[o[0]], o[1])   # (an offset dimension)
                return True
            box.env[lit.left.name] = _eval(lit.right, _Env(box), dev)
            return True
        if lit.op == "=" and isinstance(lit.right, Var) and unbound == [lit.right.name]:
            box.env[lit.right.name] = _eval(lit.left, _Env(box), dev)
            return True
        if unbound:
            return "later"
        a, b = _eval(lit.left, _Env(box), dev), _eval(lit.right, _Env(box), dev)
        if a.dtype != b.dtype:
            a, b = a.to(torch.float32), b.to(torch.float32)
        box.restrict(_CMP[lit.op](a, b))
        return True
    neg = isinstance(lit, Neg)
    atom = lit.atom if neg else lit
    # its columns: the box's dimensions (keys of the lookup), constants, new variables (its values)
    on, consts, new, byval = [], [], [], []
    for c, t in enumerate(atom.args):
        if isinstance(t, Const):
            consts.append((c, t.value))
        elif _anon(t):
            continue
        elif t.name in box.dim:
            on.append((c, box.dim[t.name], 0))
        elif t.name in box.alias:
            j, k = box.alias[t.name]
            on.append((c, j, k))
        elif box.bound(t.name):
            byval.append((c, t.name))   # (a value of the box: the table looked up at it - a gather)
        else:
            if neg:
                return None
            new.append((c, t.name))
    if sum(1 for _, n in new for _, m in new if n == m) > len(new):
        return None
    src = _input(eng, atom, i, sources) if i >= 0 else None
    T = src if isinstance(src, Table) else None
    if T is None and src is not None and i not in sources and len(src) and atom.pred in eng.rels:
        T = densify(eng, eng.rels[atom.pred], [c for c, _, _ in on] + [c for c, _ in consts] + [c for c, _ in byval],
                    None if new else "any")
    if T is not None and any(c in T.keys for c, _ in new):
        if not expand:
            return "later"
        return _gathered(eng, box, T, on, consts, byval, new, neg)
    if byval:
        return _gathered(eng, box, T, on, consts, byval, new, neg) if T is not None else None
    if T is not None and not neg and T._ranged():
        # (a cell whose key is outside the table's range has no row: the box cut to it - a
        # stencil's shifted copies stay within the board they read, run after run)
        for c, j, k in on:
            if c in T.keys and box.doms[j].ranged:
                m = box.doms[j].meet(T.doms[T.keys.index(c)].shifted(-k))
                if m.size() == 0:
                    return "empty"
                if m.size() < box.doms[j].size():
                    box.narrow(j, m)
    if T is not None:
        got = _aligned(eng, box, T, on, consts)
        if got == "none":   # (no row matches)
            if neg:
                return True
            return "empty"
        if got is not None and all(c in got[1] for c, _ in new):
            present, vals = got
            if neg:
                box.restrict(~present)
                return True
            for c, name in new:
                box.env[name] = vals[c]
            box.restrict(present)
            return True
    if not neg and not on and not byval and new and src is not None and not isinstance(src, Table) \
            and 0 < len(src) <= ROW_DIM:
        if not expand:
            return "later"   # (another literal may bind its columns; else a dimension of its rows)
        # (a few rows none of whose columns the box has - a step's lights: each row a place along a
        # new dimension, their columns its values; the head sums it away - every cell lit by every
        # light in one broadcast, not one copy of the rule a light)
        rel = eng.rels.get(atom.pred)
        rows = rel.host if i not in sources and rel is not None and rel.host is not None and \
            len(rel.host) == len(src) else src
        for c, v in consts:
            rows = rows[rows[:, c] == eng.symbols.intern(v)]
        n = len(rows)
        if n == 0:
            return "empty"
        if math.prod(box.shape()) * n > MAX_CELLS:
            return None
        vals = []
        for c, name in new:
            v = _numbers(rows[:, c], off)
            if v is None:
                return None
            vals.append((name, v))
        box.add_dim(f"__row{i}", Dom(0, n))
        at = [1] * len(box.doms)
        at[-1] = n
        for name, v in vals:
            box.env[name] = upload(v, dev).reshape(at) if v.device != dev else v.reshape(at)
        return True
    if src is None:
        rows = torch.empty((0, atom.arity), dtype=I64, device=dev)
    else:
        rows = src.rows() if isinstance(src, Table) else src
    rows = rows.to(dev)
    for c, v in consts:
        rows = rows[rows[:, c] == eng.symbols.intern(v)]
    shape = box.shape()
    sub = sorted({j for _, j, _ in on})
    sizes = [shape[j] for j in sub]
    keep = None
    idx = {}
    for c, j, k in on:
        col = rows[:, c] - 2 * k if k else rows[:, c]
        m = box.doms[j].has(col)
        keep = m if keep is None else keep & m
        idx.setdefault(j, []).append(col)
    if keep is not None:
        rows = rows[keep]
        idx = {j: [x[keep] for x in cs] for j, cs in idx.items()}
        for cs in idx.values():   # (the same dimension twice: equal values only)
            if len(cs) > 1:
                same = torch.ones(len(rows), dtype=torch.bool, device=dev)
                for x in cs[1:]:
                    same &= x == cs[0]
                rows = rows[same]
                idx = {jj: [x[same] for x in xs] for jj, xs in idx.items()}
    cells = math.prod(sizes)
    if cells > MAX_CELLS:
        return None
    flat = torch.zeros(len(rows), dtype=I64, device=dev)
    for j, n in zip(sub, sizes):
        flat = flat * n + box.doms[j].index(idx[j][0])
    cnt = torch.bincount(flat, minlength=cells) if len(rows) else torch.zeros(cells, dtype=I64, device=dev)
    bshape = [shape[j] if j in sub else 1 for j in range(len(shape))]
    present = (cnt > 0).reshape(bshape)
    if neg:
        box.restrict(~present)
        return True
    if new:
        if len(rows) and int(cnt.max()) > 1:
            return None   # (two rows for one cell: no lookup)
        for c, name in new:
            v = _numbers(rows[:, c], off)
            if v is None:
                return None
            z = torch.zeros(cells, dtype=v.dtype, device=dev)
            z[flat] = v
            box.env[name] = z.reshape(bshape)
    box.restrict(present)
    return True


def _gathered(eng, box, T, on, consts, byval, new, neg):
    """A lookup of the table T at the box's dimensions (on), constants and values (byval: the
    box's integer tensors, a cell's index computed from them - emb(T, D, V) at the piece T of
    each position), its key columns with new variables (new) added to the box as dimensions:
    True, "empty", or None (not that shape). Every key of T is one of them."""
    dev, off = box.dev, box.off
    if not T._ranged() or any(not box.doms[j].ranged for _, j, _ in on):
        return None
    newk = [(c, n) for c, n in new if c in T.keys]
    newv = [(c, n) for c, n in new if c not in T.keys]
    if neg and new or any(c not in T.vals for c, _ in newv):
        return None
    if any(d.size() == 0 for d in T.doms):   # (an empty table: nothing matches)
        return True if neg else "empty"
    if sorted(T.keys) != sorted([c for c, _, _ in on] + [c for c, _ in consts] + [c for c, _ in byval] + [c for c, _ in newk]):
        return None
    if math.prod(box.shape()) * math.prod(T.doms[T.keys.index(c)].size() for c, _ in newk) > MAX_CELLS:
        return None
    for c, n in newk:   # (a new dimension: everything so far is the same along it)
        box.add_dim(n, T.doms[T.keys.index(c)])
    at = {c: (j, k) for c, j, k in on}
    at.update({c: (box.dim[n], 0) for c, n in newk})
    cof, vof = dict(consts), dict(byval)
    idx, valid = [], None
    for c, d in zip(T.keys, T.doms):
        base = (d.lo >> 1) - off   # (the number of the first cell)
        if c in at:
            j, k = at[c]
            x = box.numbers(j) + (k - base)
        elif c in cof:
            v = cof[c]
            if type(v) is not int:
                return True if neg else "empty"
            x = torch.tensor(v - base, dtype=I64, device=dev)
        else:
            v = box.get(vof[c])
            if v.is_floating_point():
                return None
            x = v - base
        ok = (x >= 0) & (x < d.n)
        valid = ok if valid is None else valid & ok
        idx.append(x.clamp(0, d.n - 1))
    ix = tuple(idx)
    present = T.full_mask()[ix] & valid
    if neg:
        box.restrict(~present)
        return True
    for c, n in newv:
        box.env[n] = T.vals[c][0][ix]
    box.restrict(present)
    return True


class _Env(dict):
    """The box's variables for _eval (dimensions' numbers made on demand)."""

    def __init__(self, box):
        super().__init__()
        self.box = box

    def __getitem__(self, name):
        return self.box.get(name)


def _head(eng, r, box, sum_pos, red="sum"):
    """The head's table from the box: its keys the box's dimensions (an offset one, or a
    constant: one value), dropped dimensions summed (a sum head), or-ed (no values) or single."""
    dev, off = box.dev, box.off
    shape = box.shape()
    n = len(shape)
    p = r.head.pred
    if any(c != sum_pos and isinstance(t, Var) and t.name in box.env for c, t in enumerate(r.head.args)) and \
            (sum_pos is not None or any(j not in {box.dim.get(t.name, box.alias.get(t.name, (None,))[0])
                                                  for t in r.head.args if isinstance(t, Var)} for j in range(n))):
        return _scatter(eng, r, box, sum_pos) if red == "sum" else None   # (a head key is a looked-up value: cells moved)
    keys, kdoms, kdims, consts, vals = [], [], [], [], {}
    used = set()
    for c, t in enumerate(r.head.args):
        if c == sum_pos:
            continue
        if isinstance(t, Const):
            ident = eng.symbols.intern(t.value)
            d = Dom(ident, 1) if ident & 1 == 0 else Dom(vals=torch.tensor([ident], dtype=I64, device=dev))
            keys.append(c)
            kdoms.append(d)
            kdims.append(None)
            continue
        if t.name in box.dim or t.name in box.alias:
            j, k = (box.dim[t.name], 0) if t.name in box.dim else box.alias[t.name]
            if j in used:
                return None
            used.add(j)
            d = box.doms[j].shifted(k) if k else box.doms[j]
            if k and (not d.ranged or d.lo < 0):
                return None
            keys.append(c)
            kdoms.append(d)
            kdims.append(j)
        elif t.name in box.env:
            vals[c] = box.env[t.name]
        else:
            return None
    mask = box.mask
    full = torch.ones(shape, dtype=torch.bool, device=dev) if mask is None else mask.expand(shape)
    drop = [j for j in range(n) if j not in used]
    if sum_pos is not None:
        t = r.head.args[sum_pos]
        if not isinstance(t, Var) or not box.bound(t.name):
            return None
        if red != "sum":   # (a min or max: the best of the cells present, per group)
            v = box.get(t.name).expand(shape)
            fl = v.is_floating_point()
            big = float("inf") if fl else torch.iinfo(v.dtype).max
            fill = torch.tensor(-big if red == "max" else big, dtype=v.dtype, device=dev)
            v = torch.where(full, v, fill)
            if drop:
                v = v.amax(dim=drop) if red == "max" else v.amin(dim=drop)
                full = full.any(dim=drop)
            vals = {sum_pos: v}
        else:
            v = box.get(t.name).to(torch.float32).expand(shape)
            v = torch.where(full, v, torch.zeros((), dtype=torch.float32, device=dev))
            if drop:
                v = v.sum(dim=drop)
                full = full.any(dim=drop)
            full = full & (v != 0)
            vals = {sum_pos: v}
    else:
        if drop:
            if vals and any(shape[j] != 1 for j in drop):
                return None   # (a value per dropped cell: not one row per key)
            full = full.any(dim=drop)
        kept_shape = [shape[j] for j in range(n) if j in used]
        vals = {c: v.expand(shape).reshape(kept_shape) if drop else v.expand(shape) for c, v in vals.items()}
    # the head's dimension order: its key columns in order; constants as dimensions of one value
    kept = [j for j in range(n) if j in used]
    order = sorted(range(len(keys)), key=lambda x: keys[x])
    perm = [kept.index(kdims[x]) for x in order if kdims[x] is not None]
    full = full.permute(perm) if perm else full
    vals = {c: v.permute(perm) if perm else v for c, v in vals.items()}
    for pos, x in enumerate(order):   # (constants: a dimension of size one)
        if kdims[x] is None:
            full = full.unsqueeze(pos)
            vals = {c: v.unsqueeze(pos) for c, v in vals.items()}
    keys = [keys[x] for x in order]
    kdoms = [kdoms[x] for x in order]
    out = {}
    for c, v in vals.items():
        if v.is_floating_point() or c in eng.float_cols.get(p, ()):
            out[c] = (v.to(torch.float32).contiguous(), "f")
        else:
            out[c] = (v.contiguous(), "i")
    return Table(len(r.head.args), keys, kdoms, out, full.contiguous(), off)


def _scatter(eng, r, box, sum_pos):
    """The head's table when some of its keys are values, not the box's dimensions - a lookup
    says where each cell goes: f1(X2, Y2, J, P) :- post(X, Y, I, P), link(X, Y, I, X2, Y2, J)
    (a population streamed to its neighbour, or bounced back from a wall). Every present cell
    of the box is a row: its integer columns the head's keys (gathered), its float columns
    values, scattered into the box the keys span. A sum head adds the rows that land on one
    key; a set head must not have two (None: not a function of its keys). None also: a key is
    no integer, or the box is too big."""
    dev, off = box.dev, box.off
    shape = box.shape()
    p = r.head.pred
    full = torch.ones(shape, dtype=torch.bool, device=dev) if box.mask is None else box.mask.expand(shape)
    at = full.reshape(-1).nonzero().squeeze(1)
    cols = {}
    for c, t in enumerate(r.head.args):
        if isinstance(t, Const):
            if type(t.value) is not int:
                return None
            cols[c] = torch.full((len(at),), t.value, dtype=I64, device=dev)
        elif isinstance(t, Var) and box.bound(t.name):
            cols[c] = box.get(t.name).expand(shape).reshape(-1)[at]
        else:
            return None
    floats = eng.float_cols.get(p, ())
    keys = [c for c in cols if c != sum_pos and c not in floats]
    valc = [c for c in cols if c not in keys]
    if any(cols[c].is_floating_point() for c in keys) or not keys or sum_pos is not None and valc != [sum_pos]:
        return None
    doms, ids = [], []
    if len(at):
        lohi = torch.stack([torch.stack([cols[c].min(), cols[c].max()]) for c in keys]).tolist()
    else:
        lohi = [(0, -1)] * len(keys)
    for c, (lo, hi) in zip(keys, lohi):
        if lo + off < 0:
            return None   # (a negative id: the tensor path rebiases for it)
        doms.append(Dom(2 * (lo + off), hi - lo + 1 if hi >= lo else 0))
        ids.append(cols[c] - lo)
    hshape = [d.size() for d in doms]
    cells = math.prod(hshape)
    if cells > MAX_CELLS or len(at) * MIN_FILL < cells:
        return None
    flat = torch.zeros(len(at), dtype=I64, device=dev)
    for x, m in zip(ids, hshape):
        flat = flat * m + x
    cnt = torch.bincount(flat, minlength=cells)
    vals = {}
    if sum_pos is not None:
        tot = torch.zeros(cells, dtype=torch.float32, device=dev).index_add_(0, flat, cols[sum_pos].to(torch.float32))
        mask = (cnt > 0) & (tot != 0)
        vals[sum_pos] = (tot.reshape(hshape), "f")
    else:
        if len(at) and int(cnt.max()) > 1:
            return None
        mask = cnt > 0
        for c in valc:
            v = cols[c]
            fl = v.is_floating_point() or c in floats
            z = torch.zeros(cells, dtype=torch.float32 if fl else I64, device=dev)
            z[flat] = v.to(z.dtype)
            vals[c] = (z.reshape(hshape), "f" if fl else "i")
    return Table(len(r.head.args), keys, doms, vals, mask.reshape(hshape), off)
