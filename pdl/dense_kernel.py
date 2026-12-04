"""Dense rules compiled into Metal kernels (Apple GPUs, via torch.mps.compile_shader).

On the dense path (dense.py) a rule over tables is a few dozen tensor operations - every one a
launch, some 15-30 us on MPS whatever its size - so a simulation's step on a modest grid is
bound by launches, not by work. Here the rules of a counting predicate in a stratum without
recursion (a stencil's shifted copies, a cell's own value, every cell lit by every light, a
step's sources) become ONE kernel, a thread per cell of the head's box:

    for each rule, the cell's contribution, gathered: each table the rule reads looked up at
    the cell's keys (shifted by the rule's offsets - X is A + 1 reads A = X - 1), each small
    relation (a step's sources, its lights) looped over, comparisons and arithmetic on the way,
    the head's value summed into the cell

and the result is a dense.Table: the totals, and the cells holding a nonzero one (zero totals
dropped, as on every path). The tables' boxes are ranges known on the host (dense.Dom), so a
run reads nothing back to size the head's box: one launch, no read. Its numbers - ranges,
sizes, counts - go in a buffer (P), not in its source: a box that moves compiles nothing anew.

Integers: keys and indices are 32-bit (a box holds at most 2^24 cells, and every key's range is
known on the host: checked to fit), as is integer arithmetic on them; values read from tables
or small relations are 64-bit where they are integers (any size), 32-bit floats else.

What fits: a sum head (a float column) whose other arguments are distinct variables, the keys;
a body of atoms, comparisons and arithmetic. An atom is either a table - a dense relation, or a
relation made one once per its contents (a mask where it has no values: a cave's floor, its
vents) - whose key columns hold keys, offsets of keys or constants and whose other columns are
new variables (its values), or a negated one (a cell it lacks); or a small relation (at most
ROW_DIM rows, its columns numbers) looped over. Every key of a rule must be bounded by a table
it reads or by a small relation's values (known on the host). Arithmetic: + - * / // mod div rem
min max abs sign and the float functions; an integer division by zero fails that derivation, as
a row's does. A rule that does not fit is left to the dense path, its rows added to the table.
"""
from __future__ import annotations

import math
import sys

import torch

from .arith import FLOAT1
from .dense import MAX_CELLS, ROW_DIM, Dom, Table, _anon, _numbers, _offset
from .hostio import upload
from .parser import Atom, Cmp, Const, Expr, Neg, Var

I64 = torch.int64
LOOKUP_FILL = 64   # a relation made a table for lookups: its box at most this many cells a row
INT32 = 1 << 31

_LIBS: dict = {}
stats = {"kernels_compiled": 0, "launches": 0, "rules": 0}


def available(eng) -> bool:
    return eng.device.type == "mps" and hasattr(torch.mps, "compile_shader") and eng.dense_sums


class _No(Exception):
    """The rule does not fit (its shape), or not with these relations (this run)."""


# ------------------------------------------------------------------------------ inputs
def _table_of(eng, pred, keycols):
    """pred's relation as a Table keyed by keycols, with ranges: its own (dense), else made once
    per contents (rel.dense_cache) - a mask, and its other columns' values where they are
    numbers. None: it cannot be one."""
    rel = eng.rels.get(pred)
    if rel is None:
        return None
    t = rel.dense
    if isinstance(t, Table):
        return t.to(eng.device) if t._ranged() and sorted(t.keys) == sorted(keycols) else None
    key = ("kernel", tuple(keycols))
    if key in rel.dense_cache:
        return rel.dense_cache[key]
    t = None
    rows = rel.rows
    if len(rows):
        doms = Dom.each([rows[:, c] for c in keycols])   # (one read, once per contents)
        shape = [d.size() for d in doms]
        cells = math.prod(shape)
        if all(d.ranged for d in doms) and cells <= MAX_CELLS and cells <= LOOKUP_FILL * max(len(rows), 1024):
            flat = torch.zeros(len(rows), dtype=I64, device=rows.device)
            for c, d, n in zip(keycols, doms, shape):
                flat = flat * n + d.index(rows[:, c])
            cnt = torch.bincount(flat, minlength=cells)
            vals, ok = {}, True
            others = [c for c in range(rel.arity) if c not in keycols]
            fl = eng.float_cols.get(pred, ())
            if others and bool((cnt > 1).any()):   # (two rows a cell: not a function of its keys)
                ok = False
            for c in others if ok else ():
                v = _numbers(rows[:, c], eng.symbols.off, "f" if c in fl else None)
                if v is None:
                    ok = False
                    break
                z = torch.zeros(cells, dtype=v.dtype, device=rows.device)
                z[flat] = v
                vals[c] = (z.reshape(shape), "f" if v.is_floating_point() else "i")
            if ok:
                t = Table(rel.arity, list(keycols), doms, vals, (cnt > 0).reshape(shape), eng.symbols.off)
    rel.dense_cache[key] = t
    return t


def _small_rows(eng, pred):
    """A small relation: ({column: (its numbers on the device, "f" | "i")}, its rows' count, its
    ids on the host or None) - from its rows on the host when it has them there (a step's
    sources: no read). None: too many rows, or a column holds other ids."""
    rel = eng.rels.get(pred)
    if rel is None or isinstance(rel.dense, Table) or len(rel) > ROW_DIM:
        return None
    rows = rel.host if rel.host is not None and len(rel.host) == len(rel) else rel.rows
    fl = eng.float_cols.get(pred, ())
    cols = {}
    for c in range(rel.arity):
        v = _numbers(rows[:, c], eng.symbols.off, "f" if c in fl else None)
        if v is None:
            return None
        cols[c] = (upload(v.contiguous(), eng.device) if v.device != eng.device else v.contiguous(),
                   "f" if v.is_floating_point() else "i")
    return cols, len(rows), (rows if rows.device.type == "cpu" else None)


# ------------------------------------------------------------------------------ the code
_IOPS = {"+": "+", "-": "-", "*": "*"}
_CMPS = {"<": "<", "<=": "<=", ">": ">", ">=": ">=", "=": "==", "!=": "!="}
_CT = {"i": "int", "l": "long", "f": "float"}


def _widest(a, b):
    """The type two operands are computed in: float if either is, long if either is, else int."""
    return "f" if "f" in (a, b) else "l" if "l" in (a, b) else "i"


def _as(x, ty):
    code, t = x
    return code if t == ty else f"({_CT[ty]})({code})"


class _Gen:
    """One rule's code inside the kernel: its statements and the braces it opened."""

    def __init__(self, k, args, params):
        self.k, self.args, self.params = k, args, params   # (buffers and P shared by all rules)
        self.lines, self.depth, self.tmp = [], 0, 0
        self.var = {}    # rule variable -> (C name, "i" | "l" | "f")
        self.form = {}   # rule variable -> (head key j, c) when it is key j + c

    def name(self, v):
        return f"r{self.k}_{''.join(ch if ch.isalnum() else '_' for ch in v)}"

    def emit(self, s):
        self.lines.append("    " * (self.depth + 1) + s)

    def open(self, cond):
        self.emit(f"if ({cond}) {{")
        self.depth += 1

    def buf(self, t, ctype):
        self.args.append((f"b{len(self.args)}", t, ctype))
        return self.args[-1][0]

    def param(self, v):
        self.params.append(int(v))
        return f"P[{len(self.params) - 1}]"

    def fresh(self):
        self.tmp += 1
        return f"r{self.k}_t{self.tmp}"

    def bind(self, v, code, ty, form=None):
        n = self.name(v)
        self.emit(f"{_CT[ty]} {n} = {code};")
        self.var[v] = (n, ty)
        if form is not None:
            self.form[v] = form

    def expr(self, e):
        """(C code, type) of a term over bound variables; raises _No."""
        if isinstance(e, Var):
            if e.name not in self.var:
                raise _No()
            return self.var[e.name]
        if isinstance(e, Const):
            v = e.value
            if isinstance(v, bool) or not isinstance(v, (int, float)) or isinstance(v, float) and not math.isfinite(v):
                raise _No()
            if isinstance(v, float):
                return f"{v!r}f", "f"
            return (f"{v}", "i") if -INT32 < v < INT32 else (f"{v}L", "l")
        if not isinstance(e, Expr):
            raise _No()
        a = [self.expr(x) for x in e.args]
        if e.op in _IOPS and len(a) == 2:
            ty = _widest(a[0][1], a[1][1])
            if ty == "i":   # (32-bit: keys and small integers - a product or sum that may outgrow it is long)
                ty = "l" if e.op == "*" else ty
            return f"({_as(a[0], ty)} {_IOPS[e.op]} {_as(a[1], ty)})", ty
        if e.op == "/" and len(a) == 2:
            return f"({_as(a[0], 'f')} / {_as(a[1], 'f')})", "f"
        if e.op in ("//", "mod", "div", "rem") and len(a) == 2:
            if "f" in (a[0][1], a[1][1]):
                raise _No()
            d = self.fresh()
            self.emit(f"long {d} = {_as(a[1], 'l')};")
            self.open(f"{d} != 0")   # (an integer division by zero: no derivation, as a row's)
            x = _as(a[0], "l")
            ty = "i" if a[0][1] == "i" else "l"   # (no larger than the dividend)
            code = {"//": f"({x} / {d})", "rem": f"({x} % {d})", "mod": f"pdk_mod({x}, {d})",
                    "div": f"pdk_div({x}, {d})"}[e.op]
            return (f"(int){code}", "i") if ty == "i" else (code, "l")
        if e.op in ("min", "max") and len(a) == 2:
            ty = _widest(a[0][1], a[1][1])
            fn = e.op if ty != "f" else ("fmin" if e.op == "min" else "fmax")
            return f"{fn}({_as(a[0], ty)}, {_as(a[1], ty)})", ty
        if e.op == "neg":   # (the parser's unary minus may carry its operand twice: the first, as dense.py reads it)
            return f"(-{a[0][0]})", a[0][1]
        if e.op == "abs":   # (unary: the parser may give the operand twice - the first)
            return (f"fabs({a[0][0]})" if a[0][1] == "f" else f"abs({a[0][0]})"), a[0][1]
        if e.op == "sign":
            x = a[0][0]
            return (f"sign({x})", "f") if a[0][1] == "f" else (f"(({x} > 0) - ({x} < 0))", "i")
        if e.op in FLOAT1:
            return f"{e.op}({_as(a[0], 'f')})", "f"
        raise _No()


def _vars(t):
    if isinstance(t, Var):
        return set() if _anon(t) else {t.name}
    if isinstance(t, Expr):
        out = set()
        for x in t.args:
            out |= _vars(x)
        return out
    return set()


def _compile_rule(eng, r, k, keys, pos, args, params):
    """One rule's code (a _Gen) for the cell whose keys are d0, d1, ...: and per key the range of
    keys it can give a value for (from its tables, and its small relations' values), or raises
    _No."""
    g = _Gen(k, args, params)
    for j, v in enumerate(keys):
        g.var[v] = (f"d{j}", "i")
        g.form[v] = (j, 0)
    rng = [None] * len(keys)

    def cut(j, lo, n, c):
        """key j's values for which a column holding numbers lo .. lo + n - 1 holds key j + c"""
        a, b = lo - c, lo - c + n - 1
        rng[j] = (a, b) if rng[j] is None else (max(rng[j][0], a), min(rng[j][1], b))

    pending = list(r.body)
    while pending:
        for lit in pending:
            if _step(eng, g, lit, cut):
                pending.remove(lit)
                break
        else:
            raise _No()
    val = g.expr(r.head.args[pos])
    g.emit(f"acc += {_as(val, 'f')}; hit = 1;")
    while g.depth:
        g.depth -= 1
        g.emit("}")
    if any(x is None for x in rng):   # (a key nothing bounds: its rule is not one of these)
        raise _No()
    return g, rng


def _step(eng, g, lit, cut) -> bool:
    """Emit lit if its variables allow it now: True; False: later; raises _No."""
    off = eng.symbols.off
    if isinstance(lit, Cmp):
        unbound = [n for n in _vars(lit.left) | _vars(lit.right) if n not in g.var]
        if lit.op == "=" and len(unbound) == 1:
            u = unbound[0]
            for side, other in ((lit.left, lit.right), (lit.right, lit.left)):
                if isinstance(side, Var) and side.name == u:   # (u = other)
                    code, ty = g.expr(other)
                    o = _offset(other)
                    form = None
                    if o is not None and o[0] in g.form:
                        j, c = g.form[o[0]]
                        form = (j, c + o[1])
                    g.bind(u, code, ty, form)
                    return True
                o = _offset(side)   # (u + c = other: an offset read backwards - A from X is A + 1)
                if o is not None and o[0] == u:
                    code, ty = g.expr(other)
                    if ty == "f":
                        raise _No()
                    form = None
                    o2 = _offset(other)
                    if o2 is not None and o2[0] in g.form:
                        j, c = g.form[o2[0]]
                        form = (j, c - o[1])
                    g.bind(u, f"({code} - {o[1]})", ty, form)
                    return True
            return False
        if unbound:
            return False
        if lit.op not in _CMPS:
            raise _No()
        a, b = g.expr(lit.left), g.expr(lit.right)
        ty = _widest(a[1], b[1])
        g.open(f"{_as(a, ty)} {_CMPS[lit.op]} {_as(b, ty)}")
        return True
    neg = isinstance(lit, Neg)
    a = lit.atom if neg else lit
    if not isinstance(a, Atom) or a.pred not in eng.rels:
        raise _No()
    rel = eng.rels[a.pred]
    lookup = all(isinstance(t, Const) or isinstance(t, Var) and (_anon(t) or t.name in g.var) for t in a.args)
    if not isinstance(rel.dense, Table) and len(rel) <= ROW_DIM and not neg and \
            not (lookup and any(isinstance(t, Var) and t.name in g.form for t in a.args)):
        return _loop(eng, g, a, cut)   # (a small relation looped over - unless it is a lookup of keys:
                                       #  the game cells' columns gx(GX) - a table, which bounds them)
    keyed = [c for c, t in enumerate(a.args) if isinstance(t, Const) or isinstance(t, Var) and not _anon(t)
             and t.name in g.var]
    free = [c for c, t in enumerate(a.args) if isinstance(t, Var) and not _anon(t) and t.name not in g.var]
    if neg and free:
        return False
    if not keyed:
        return False
    T = _table_of(eng, a.pred, keyed)
    if T is None:
        if free:
            return False   # (its other columns bound later: perhaps a table then)
        raise _No()
    if sorted(T.keys) != sorted(keyed) or any(c not in T.vals for c in free):
        raise _No()
    idx = g.fresh()
    g.emit(f"int {idx} = 0; bool {idx}_in = true;")
    for j, c in enumerate(T.keys):
        d = T.doms[j]
        lo = (d.lo >> 1) - off
        if not -INT32 < lo < INT32 - d.n:
            raise _No()   # (keys beyond 32 bits: not this kernel's)
        x, xt = g.expr(a.args[c])
        if xt == "f":
            raise _No()
        pl, pn = g.param(lo), g.param(d.n)
        g.emit(f"{{ long q = (long)({x}) - {pl}; {idx}_in = {idx}_in && q >= 0 && q < {pn}; "
               f"{idx} = {idx} * (int){pn} + (int)q; }}")
        t = a.args[c]
        if not neg and isinstance(t, Var) and t.name in g.form:
            kj, kc = g.form[t.name]
            cut(kj, lo, d.n, kc)
    present = f"{idx}_in"
    if T.mask is not None:
        m = g.buf(T.mask.reshape(-1).contiguous().view(torch.uint8), "uchar")
        present = f"({idx}_in && {m}[{idx}] != 0)"
    if neg:
        g.open(f"!{present}")
        return True
    g.open(present)
    for c in free:
        v, kind = T.vals[c]
        b = g.buf(v.reshape(-1).contiguous(), "float" if kind == "f" else "long")
        if a.args[c].name in g.var:   # (the same variable twice in the atom)
            g.open(f"{b}[{idx}] == {_as(g.var[a.args[c].name], 'f' if kind == 'f' else 'l')}")
        else:
            g.bind(a.args[c].name, f"{b}[{idx}]", "f" if kind == "f" else "l")
    return True


def _loop(eng, g, a, cut) -> bool:
    """A small relation, looped over: its columns bound or compared, row by row."""
    got = _small_rows(eng, a.pred)
    if got is None:
        raise _No()
    cols, n, host = got
    i = g.fresh()
    g.emit(f"for (int {i} = 0; {i} < (int){g.param(n)}; {i}++) {{")
    g.depth += 1
    off = eng.symbols.off
    for c, t in enumerate(a.args):
        if isinstance(t, Var) and _anon(t):
            continue
        v, kind = cols[c]
        ty = "f" if kind == "f" else "l"
        b = g.buf(v, "float" if kind == "f" else "long")
        if isinstance(t, Var) and t.name not in g.var:
            g.bind(t.name, f"{b}[{i}]", ty)
            continue
        if isinstance(t, Var) and t.name in g.form:   # (a key compared with its rows: their range, from the host)
            if kind != "i" or host is None:
                raise _No()
            col = (host[:, c] >> 1) - off
            kj, kc = g.form[t.name]
            lo, hi = (int(col.min()), int(col.max())) if n else (0, -1)
            cut(kj, lo, hi - lo + 1, kc)
        x = g.expr(t)
        tt = _widest(ty, x[1])
        g.open(f"{_as((f'{b}[{i}]', ty), tt)} == {_as(x, tt)}")
    return True


_PRELUDE = r"""
#include <metal_stdlib>
using namespace metal;
static inline long pdk_mod(long a, long b) { long m = a % b; return (m != 0 && ((m < 0) != (b < 0))) ? m + b : m; }
static inline long pdk_div(long a, long b) { long q = a / b; return (q * b != a && ((a < 0) != (b < 0))) ? q - 1 : q; }
"""


def _lib(src):
    """The compiled kernel of a source (once per source); None: it does not compile (kept so)."""
    if src in _LIBS:
        return _LIBS[src]
    try:
        lib = torch.mps.compile_shader(src)
        stats["kernels_compiled"] += 1
    except Exception as x:   # (a construct this compiler gets wrong: the dense path, every time)
        print(f"pdl: a dense kernel did not compile ({str(x).splitlines()[0][:300]})", file=sys.stderr)
        lib = None
    _LIBS[src] = lib
    return lib


# ------------------------------------------------------------------------------ a predicate
def sum_table(eng, p, rules):
    """p's rules (of a stratum without recursion) that fit, as one kernel: (their Table, the
    rules it holds), or None (none fits, or the box would not)."""
    pos = eng.sums.get(p)
    if pos is None or pos not in eng.float_cols.get(p, ()) or not rules:
        return None
    keycols = [i for i in range(len(rules[0].head.args)) if i != pos]
    nkeys = len(keycols)
    if nkeys == 0:
        return None
    args, params, gens, ranges, held = [], [], [], [], []
    for k, r in enumerate(rules):
        ks = [r.head.args[i] for i in keycols]
        if any(not isinstance(t, Var) or _anon(t) for t in ks) or len({t.name for t in ks}) < nkeys:
            continue
        mark, pmark = len(args), len(params)
        try:
            g, rng = _compile_rule(eng, r, k, [t.name for t in ks], pos, args, params)
        except _No:
            del args[mark:], params[pmark:]
            continue
        gens.append(g)
        ranges.append(rng)
        held.append(r)
    if not gens:
        return None
    box = []   # (per key: the hull of the rules' ranges)
    for j in range(nkeys):
        lo, hi = min(rg[j][0] for rg in ranges), max(rg[j][1] for rg in ranges)
        box.append((lo, hi))
    shape = [max(0, hi - lo + 1) for lo, hi in box]
    cells = math.prod(shape)
    if cells == 0 or cells > MAX_CELLS or any(not -INT32 < lo < INT32 - n for (lo, _), n in zip(box, shape)):
        return None
    base = len(params)
    params += [cells] + [b[0] for b in box] + [math.prod(shape[j + 1:]) for j in range(nkeys)] + shape
    dims = "\n".join(f"    int d{j} = (int)(P[{base + 1 + j}] + ((long)t / P[{base + 1 + nkeys + j}]) % "
                     f"P[{base + 1 + 2 * nkeys + j}]);" for j in range(nkeys))
    body = []
    for r, g in zip(held, gens):
        body.append("    { // " + str(r).replace("\n", " ")[:110])
        body += g.lines
        body.append("    }")
    bufs = [("out_v", "float", False), ("out_h", "uchar", False), ("P", "long", True)] + \
        [(n, ct, True) for n, _, ct in args]
    params_c = ",\n    ".join(f"device {'const ' if ro else ''}{ct}* {n} [[buffer({i})]]"
                              for i, (n, ct, ro) in enumerate(bufs))
    src = _PRELUDE + f"""
kernel void pdk_sum({params_c},
    uint t [[thread_position_in_grid]]) {{
    if ((long)t >= P[{base}]) return;
{dims}
    float acc = 0.0f; uchar hit = 0;
""" + "\n".join(body) + """
    out_v[t] = acc; out_h[t] = hit;
}
"""
    lib = _lib(src)
    if lib is None:
        return None
    dev = eng.device
    out_v = torch.empty(cells, dtype=torch.float32, device=dev)
    out_h = torch.empty(cells, dtype=torch.uint8, device=dev)
    ins = [b if b.device == dev else upload(b, dev) for _, b, _ in args]
    lib.pdk_sum(out_v, out_h, upload(torch.tensor(params, dtype=I64), dev), *ins, threads=cells)
    stats["launches"] += 1
    stats["rules"] += len(held)
    off = eng.symbols.off
    doms = [Dom(2 * (lo + off), n) for (lo, _), n in zip(box, shape)]
    mask = ((out_h != 0) & (out_v != 0)).reshape(shape)
    return Table(len(rules[0].head.args), keycols, doms, {pos: (out_v.reshape(shape), "f")}, mask, off), held
