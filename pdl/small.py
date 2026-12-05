"""The small path: a stratum evaluated a tuple at a time while its deltas are tiny.

A semi-naive iteration on tensors has a fixed cost (joins, keys, deduplication, inserts) of
about 0.4 ms, which is nothing for a million rows and everything for one. Programs that walk
lists, interpret terms or are answered on demand (magic sets) iterate long chains of
derivations that each add one row or a few: quicksort of 200 numbers takes 7,000 such
iterations. The engine (Engine._semi_naive) switches a stratum here when its delta is small
(ENTER rows) and back to tensors when the work grows (EXIT pending tuples), per stratum and
per iteration, so the GPU-sized parts of a program keep their path.

Here a stratum's rules are compiled into Python code, one function per rule and recursive
body atom (the semi-naive variants), with the join order planned once: nested loops over
hash indexes, as Prolog's compiled clauses are nested calls. A FIFO worklist holds the
derived tuples not yet expanded; expanding a tuple runs the variants that can use it,
joining it with everything derived so far - the same fixpoint as semi-naive iteration, with
no iteration boundaries. Each tuple carries its depth (the iteration it would have been
derived in), so the iteration limit still stops programs whose terms grow for ever.

Values are the engine's ids: integers 2v, strings and terms 4j+1, floats 4k+3. Terms are
built and taken apart through Terms (dicts in front of the symbol table's sorted tables; new
terms are added at once and registered in those tables in one batch). The
derived rows go back to the tensor relations in one batch (Engine._insert_new), keys
widened first if new term ids need it.

The rules handled: atoms, stratified negation, comparisons, arithmetic, set operations,
type tests and terms (equations that build or take apart). Strata with aggregated heads,
constraints or weights stay on the tensor path."""
from __future__ import annotations

from collections import deque

import numpy as np

from . import arith
from .parser import SET_MAX, Atom, Cmp, Const, Expr, Neg, Struct, Var, binds, single_rows, solve_eq, term_vars

ENTER = 32           # a delta of at most this many rows: the small path, after a run of such
ROWS_PER_ITERATION = 2000   # iterations as long as the rows to copy to the host / this (copying
                            # a row costs ~1 us, a tensor iteration ~0.4 ms)
EXIT = 512            # more pending tuples than this (a level wider than a tensor iteration
                     # costs, ~200 steps): back to tensor iterations
LOWER_MAX = 1 << 21  # a stratum reading a relation of more rows stays on tensors
LIM = 1 << 61        # integers are -2^61 <= n < 2^61

_SUPPORTED = {"+", "-", "*", "/", "div", "mod", "min", "max", "typeof",
              "bit", "range", "or", "and", "andn", "card", "smin", "smax"} | arith.OPS


# ----------------------------------------------------------------------------- terms
class Terms:
    """Building and taking apart terms by id, a term at a time, on the engine's symbol table
    (kept on it: the caches outlive a stratum)."""

    def __init__(self, symbols):
        self.s = symbols
        self.made = {}     # (functor code, argument ids) -> id
        self.parts = {}    # id -> (functor code, argument ids), or None (not a term)
        self.pending = {}  # (functor, k) -> ([packed keys], [entries]): new terms to register
        self.tables = {}   # (functor, k) -> (version, {packed arguments: entry})
        self.base = len(symbols.strings)   # (a session's new terms: entries base, base + 1, ...,
        self.new = []                      #  written to the symbol table at flush: (code, args))

    @staticmethod
    def of(symbols) -> "Terms":
        t = getattr(symbols, "_small_terms", None)
        if t is None:
            t = symbols._small_terms = Terms(symbols)
        return t

    def begin(self):
        """A session: new terms are numbered from here, written at its flush."""
        self.base, self.new = len(self.s.strings), []

    def code(self, functor: str, k: int) -> int:
        return self.s._code(functor, k)

    def _table(self, functor: str, k: int) -> dict:
        """The sorted table of functor/k as a dict (packed arguments -> entry), copied again
        when the symbol table's tables have changed."""
        s = self.s
        got = self.tables.get((functor, k))
        if got is not None and got[0] == s._ctab_version:
            return got[1]
        tab = s._ctab.get((functor, k))
        d = {}
        if tab is not None:
            d = dict(zip(tab[0].tolist(), tab[1].tolist()))
            d.update(zip(tab[2].tolist(), tab[3].tolist()))
        self.tables[(functor, k)] = (s._ctab_version, d)
        return d

    def make(self, code: int, args: tuple) -> int:
        """The id of term (functor code, argument ids): found, or made."""
        i = self.made.get((code, args))
        if i is not None:
            return i
        s = self.s
        functor, k = s._fname[code]
        w = 63 // k
        if k <= 3 and max(args) < 1 << w:   # (a term of the sorted tables)
            key = 0
            for a in args:
                key = (key << w) | a
            tab = self._table(functor, k)
            j = tab.get(key)
            if j is None:   # (new: numbered now, written and registered at flush)
                j = self.base + len(self.new)
                self.new.append((code, args))
                tab[key] = j
                ks, es = self.pending.setdefault((functor, k), ([], []))
                ks.append(key)
                es.append(j)
            i = 4 * j + 1
        else:   # (the symbol table's dict: the session's new terms written first)
            self._write()
            i = 4 * s._entry((functor, args)) + 1
            self.base = len(s.strings)   # (_entry may have added one: the next new term after it)
        self.made[(code, args)] = i
        self.parts[i] = (code, args)
        return i

    def apart(self, i: int):
        """(functor code, argument ids) of term id i, or None if i is not a term."""
        p = self.parts.get(i, False)
        if p is not False:
            return p
        p = None
        if i & 3 == 1:
            s = self.s
            j = i >> 2
            if j < len(s.strings):
                code = int(s._funb[j])
                if code >= 0:
                    k = s._fname[code][1]
                    p = (code, tuple(int(s._argb[q][j]) for q in range(k)))
        self.parts[i] = p
        return p

    def _write(self):
        """The session's new terms into the symbol table (numbered base, base + 1, ...)."""
        if self.new:
            if len(self.s.strings) != self.base:   # (numbered from base: entries added since would
                raise RuntimeError(                #  be taken - wrong terms, a row lost or made up)
                    f"small path: {len(self.s.strings) - self.base} entries added under the session's new terms")
            self.s._add_terms([c for c, _ in self.new], [a for _, a in self.new])
        self.base, self.new = len(self.s.strings), []

    def flush(self):
        """Write the session's new terms, and register them in the sorted tables."""
        self._write()
        for (functor, k), (ks, es) in self.pending.items():
            self.s._register_packed(functor, k, ks, es)
        self.pending = {}


# ----------------------------------------------------------------------------- values
# Integer n has id 2(n + off) (engine.Symbols.off, fixed for a run: a stratum's functions are
# made for it); a result below -off raises engine._Rebias (the run starts over).
def _f(i, off=0):
    """The number of a numeric id (int or float), or None."""
    if i & 1 == 0:
        return (i >> 1) - off
    if i & 3 == 3:
        from .engine import f32_of_key
        return f32_of_key(i >> 2)
    return None


def _fid(x):
    """The id of a float (float32; None if not finite)."""
    from .engine import f32_key
    v = np.float32(x)
    if not np.isfinite(v):
        return None
    return 4 * f32_key(float(v)) + 3


def _iid(r, off):
    """The id of an integer result (None: out of range)."""
    if not -LIM <= r < LIM:
        return None
    if r < -off:
        from .engine import _Rebias
        raise _Rebias(r)
    return (r + off) << 1


def _arith(op, off=0):
    py = {"+": lambda x, y: x + y, "-": lambda x, y: x - y, "*": lambda x, y: x * y,
          "min": min, "max": max}[op]

    def f(a, b):
        if a is None or b is None:
            return None
        if not (a | b) & 1:   # (both integers)
            return _iid(py((a >> 1) - off, (b >> 1) - off), off)
        x, y = _f(a, off), _f(b, off)
        if x is None or y is None:
            return None
        with np.errstate(over="ignore", invalid="ignore"):
            return _fid(py(np.float32(x), np.float32(y)))
    return f


def _div(off=0):
    def f(a, b):
        if a is None or b is None or (a | b) & 1 or (b >> 1) == off:
            return None
        return _iid(((a >> 1) - off) // ((b >> 1) - off), off)
    return f


def _mod(off=0):
    def f(a, b):
        if a is None or b is None or (a | b) & 1 or (b >> 1) == off:
            return None
        return _iid(((a >> 1) - off) % ((b >> 1) - off), off)
    return f


def _quot(off=0):
    def f(a, b):
        if a is None or b is None:
            return None
        x, y = _f(a, off), _f(b, off)
        if x is None or y is None or y == 0:
            return None
        with np.errstate(over="ignore", invalid="ignore"):
            return _fid(np.float32(x) / np.float32(y))
    return f


def _math(op, off=0):
    """An evaluable function of pdl/arith.py on ids."""
    def f(a, b):
        if a is None or b is None:
            return None
        x, y = _f(a, off), _f(b, off)
        if x is None or y is None:
            return None
        r = arith.scalar(op, x, y)
        if r is None:
            return None
        return _iid(r, off) if type(r) is int else _fid(r)
    return f


def _setop(op, off=0):
    def f(a, b):
        if a is None or b is None or (a | b) & 1:
            return None
        x, y = (a >> 1) - off, (b >> 1) - off
        if x < 0 or y < 0:
            return None
        enc = lambda v: (v + off) << 1   # noqa: E731
        if op == "bit":
            return enc(1 << x) if x <= SET_MAX else None
        if op == "range":
            if x > y:
                return enc(0)
            if y > SET_MAX:
                return None
            return enc(((1 << (y + 1)) - 1) & ~((1 << x) - 1))
        if op == "or":
            return enc(x | y)
        if op == "and":
            return enc(x & y)
        if op == "andn":
            return enc(x & ~y)
        if op == "card":
            return enc(bin(x).count("1"))
        if op == "smin":
            return enc((x & -x).bit_length() - 1) if x else None
        return enc(x.bit_length() - 1) if x else None   # smax
    return f


def _cmp(op, off=0):
    """A comparison of ids: within a type as ids; an integer and a float numerically."""
    import operator
    py = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}[op]

    def f(a, b):
        if (a & 1 and a & 3 != 3) or (b & 1 and b & 3 != 3):
            return False   # (of numbers only)
        if (a & 1) != (b & 1):
            return py(_f(a, off), _f(b, off))
        return py(a, b)
    return f


# ----------------------------------------------------------------------------- compiling
class _Unplannable(Exception):
    """A rule the small path cannot run: the stratum stays on tensors."""


def _ok_term(t) -> bool:
    if isinstance(t, (Var, Const)):
        return True
    if isinstance(t, Expr):
        return t.op in _SUPPORTED and all(_ok_term(a) for a in t.args)
    if isinstance(t, Struct):
        return all(isinstance(a, (Var, Const)) for a in t.args)
    return False


def eligible(engine, scc, rules) -> bool:
    """Can the small path run this stratum (its rules' shapes; not its sizes)?"""
    preds = set(scc)
    if preds & (engine.agg.keys() | engine.sums.keys() | engine.clp.keys() | engine.wclp.keys()):
        return False
    for r in rules:
        if id(r) in engine.clp_rules or r.head.split is not None:
            return False
        if not all(isinstance(t, (Var, Const)) for t in r.head.args):
            return False
        for lit in r.body:
            if isinstance(lit, Atom):
                if lit.split is not None or not all(isinstance(t, (Var, Const)) for t in lit.args):
                    return False
            elif isinstance(lit, Neg):
                if lit.atom.pred in preds or not all(isinstance(t, (Var, Const)) for t in lit.atom.args):
                    return False
            elif isinstance(lit, Cmp):
                if lit.op not in ("=", "!=", "<", "<=", ">", ">=") or not (_ok_term(lit.left) and _ok_term(lit.right)):
                    return False
            else:
                return False
    return True


class Stratum:
    """A stratum compiled for the small path: per predicate of the stratum, the functions of
    the rule variants that read it; the relations and indexes they use."""

    def __init__(self, engine, scc, rules, full: bool = False):
        self.e = engine
        self.scc = list(scc)
        self.preds = set(scc)
        self.single = single_rows(engine)   # (atoms of at most one fact: first - _next)
        self.terms = Terms.of(engine.symbols)
        self.ns = {"MAKE": self.terms.make, "APART": self.terms.apart, "PG": self.terms.parts.get,
                   "MG": self.terms.made.get}
        self.indexes = {}     # (pred, cols, comps) -> its name in ns (comps: parts of terms in the key)
        self.lists = {}       # pred -> the name of its row list (a full scan)
        self.sets = {}        # pred -> the name of its row set (a negation of a full atom)
        self.consts = {}      # id -> name (constants as globals: no rebuilding)
        self.variants = {p: [] for p in scc}
        self.full = []        # (full: per rule, its whole body over the full relations - a first pass:
                              # (function, its output list's name, its head's pid, the rule))
        self.kept = {}        # (output name -> (the rule's key, its rows): Engine._rule_key)
        self.kept_in = None   # (the run cache they belong to)
        src = []
        for r in rules:
            for i, lit in enumerate(r.body):
                if isinstance(lit, Atom) and lit.pred in self.preds:
                    src.append(self._variant(r, i, len(src)))
            if full:
                src.append(self._variant(r, None, len(src), rule=r))
        src.extend(self._adders())
        exec(compile("\n".join(src), f"<small {','.join(self.scc)}>", "exec"), self.ns)
        for p, names in self.variants.items():
            self.variants[p] = [self.ns[n] for n in names]
        self.full = [(self.ns[n], o, pid, r) for n, o, pid, r in self.full]
        self.code = "\n".join(src)

    # -- names in the generated code
    def _const(self, value) -> str:
        i = self.e.symbols.intern(value)
        name = self.consts.get(i)
        if name is None:
            name = self.consts[i] = f"K{len(self.consts)}"
            self.ns[name] = i
        return name

    def _index(self, pred, cols, comps=()) -> str:
        key = (pred, tuple(cols), tuple(comps))
        if key not in self.indexes:
            self.indexes[key] = f"IX{len(self.indexes)}"
        return self.indexes[key]

    def _list(self, pred) -> str:
        if pred not in self.lists:
            self.lists[pred] = f"L{len(self.lists)}"
        return self.lists[pred]

    def _set(self, pred) -> str:
        if pred not in self.sets:
            self.sets[pred] = f"S{len(self.sets)}"
        return self.sets[pred]

    def _fn(self, op) -> str:
        name = "F_" + {"+": "add", "-": "sub", "*": "mul", "/": "quot", "<": "lt", "<=": "le",
                       ">": "gt", ">=": "ge"}.get(op, op)
        if not name.isidentifier():          # (** ^ << >>: named by their bytes)
            name = "F_x" + op.encode().hex()
        if name not in self.ns:
            off = self.e.symbols.off
            if op in ("+", "-", "*", "min", "max"):
                self.ns[name] = _arith(op, off)
            elif op == "div":
                self.ns[name] = _div(off)
            elif op == "mod":
                self.ns[name] = _mod(off)
            elif op == "/":
                self.ns[name] = _quot(off)
            elif op == "typeof":   # (the type's code, an integer: 0 integer, 3 float, 2 term, 1 atom)
                terms = self.terms
                self.ns[name] = lambda a, b: ((0 if a & 1 == 0 else 3 if a & 3 == 3
                                               else 2 if terms.apart(a) is not None
                                               else 4 if terms.s._funb[a >> 2] == -2 else 1) + off) << 1 \
                    if a is not None else None
            elif op in ("<", "<=", ">", ">="):
                self.ns[name] = _cmp(op, off)
            elif op in arith.OPS:
                self.ns[name] = _math(op, off)
            else:
                self.ns[name] = _setop(op, off)
        return name

    # -- one rule variant: rule r, its body atom i reading the new tuple (i None: no new tuple,
    # the whole body over the full relations - the rule's first pass)
    def _variant(self, r, i, k, rule=None) -> str:
        names = {}

        def v(name):
            if name not in names:
                names[name] = f"v{len(names)}"
            return names[name]

        bound: set = set()
        out = [f"def V{k}(t, d):"]
        ind = ["    "]
        loops = [0]
        fail = lambda: "continue" if loops[0] else "return"   # noqa: E731

        def line(s):
            out.append(ind[0] + s)

        def expr(t) -> str:
            """Python for a term's id (None if it fails); its variables are bound."""
            if isinstance(t, Var):
                return v(t.name)
            if isinstance(t, Const):
                return self._const(t.value)
            if isinstance(t, Struct):
                code = self.terms.code(t.functor, len(t.args))
                key = f"({code}, ({''.join(expr(a) + ', ' for a in t.args)}))"
                return f"(MG({key}) or MAKE(*{key}))"
            return f"{self._fn(t.op)}({expr(t.args[0])}, {expr(t.args[1])})"

        def match_atom(atom, row, first):
            """Bind the atom's variables from row (a tuple expression), checking constants and
            repeated or bound variables."""
            seen = set()
            for p, t in enumerate(atom.args):
                if isinstance(t, Const):
                    if not first:
                        continue   # (in the index key)
                    line(f"if {row}[{p}] != {self._const(t.value)}: {fail()}")
                elif t.name.startswith("_#"):
                    continue
                elif t.name in bound or t.name in seen:
                    if first or t.name in seen:
                        line(f"if {row}[{p}] != {v(t.name)}: {fail()}")
                else:
                    line(f"{v(t.name)} = {row}[{p}]")
                    seen.add(t.name)
            bound.update(seen)

        delta = r.body[i] if i is not None else None
        if delta is not None:
            match_atom(delta, "t", True)
        else:
            out[0] = f"def V{k}(d):"
        rest = [lit for j, lit in enumerate(r.body) if j != i]
        while rest:
            lit = self._next(rest, bound)
            rest.remove(lit)
            if isinstance(lit, Neg):
                a = lit.atom
                cols = [p for p, t in enumerate(a.args) if not (isinstance(t, Var) and t.name.startswith("_#"))]
                if len(cols) == len(a.args):
                    line(f"if ({''.join(expr(t) + ', ' for t in a.args)}) in {self._set(a.pred)}: {fail()}")
                else:
                    key = self._key([a.args[p] for p in cols], expr)
                    line(f"if {key} in {self._index(a.pred, cols)}: {fail()}")
            elif isinstance(lit, Atom):
                cols = [p for p, t in enumerate(lit.args)
                        if isinstance(t, Const) or (isinstance(t, Var) and t.name in bound)]
                comps = self._comps(lit, rest, bound)
                row = f"r{len(out)}"
                if cols or comps:
                    key = self._key([lit.args[p] for p in cols] + [t for *_, t in comps], expr)
                    name = self._index(lit.pred, cols, [c[:3] for c in comps])
                    line(f"for {row} in {name}.get({key}, ()):")
                else:
                    line(f"for {row} in {self._list(lit.pred)}:")
                ind[0] += "    "
                loops[0] += 1
                match_atom(lit, row, False)
            elif lit.op == "=" and not (term_vars(lit.left) | term_vars(lit.right)) <= bound:
                self._equation(lit, bound, v, expr, line, fail)
            else:   # a test
                a, b = expr(lit.left), expr(lit.right)
                tmp_a, tmp_b = f"x{len(out)}", f"y{len(out)}"
                line(f"{tmp_a} = {a}")
                line(f"if {tmp_a} is None: {fail()}")
                line(f"{tmp_b} = {b}")
                line(f"if {tmp_b} is None: {fail()}")
                if lit.op in ("=", "!="):
                    line(f"if {tmp_a} {'!=' if lit.op == '=' else '=='} {tmp_b}: {fail()}")
                else:
                    line(f"if not {self._fn(lit.op)}({tmp_a}, {tmp_b}): {fail()}")
        for t in r.head.args:
            if isinstance(t, Var) and t.name not in bound:
                raise _Unplannable(f"{r}: head variable {t.name} unbound")
        fl = self.e.float_cols.get(r.head.pred, ())   # (an integer in a column that may hold floats: a float,
        head = "".join((f"FLOATIFY({expr(t)})" if c in fl else expr(t)) + ", "   # as tensors store it)
                       for c, t in enumerate(r.head.args))
        if fl and "FLOATIFY" not in self.ns:
            off = self.e.symbols.off
            self.ns["FLOATIFY"] = lambda a: _fid(_f(a, off)) if a & 1 == 0 else a
        if delta is None:   # (a first pass: into its own list - kept for the next run, see run_full)
            line(f"O{k}.append(({head}))")
            self.full.append((f"V{k}", f"O{k}", self._pid(r.head.pred), rule))
        else:
            line(f"A_{self._pid(r.head.pred)}(({head}), d)")
            self.variants[delta.pred].append(f"V{k}")
        return "\n".join(out)

    def _key(self, terms, expr) -> str:
        return expr(terms[0]) if len(terms) == 1 else "(" + "".join(expr(t) + ", " for t in terms) + ")"

    def _pid(self, pred) -> int:
        return self.scc.index(pred)

    def _comps(self, atom, rest, bound) -> list:
        """Parts of the atom's terms the key can hold: an argument V, unbound, that an
        equation V = f(..., T, ...) of the rest takes apart where T is bound (or a constant):
        [(argument position, functor code, part position, T)]."""
        out = []
        for p, t in enumerate(atom.args):
            if not isinstance(t, Var) or t.name in bound or t.name.startswith("_#"):
                continue
            for lit in rest:
                if not (isinstance(lit, Cmp) and lit.op == "="):
                    continue
                for a, b in ((lit.left, lit.right), (lit.right, lit.left)):
                    if a == t and isinstance(b, Struct):
                        code = self.terms.code(b.functor, len(b.args))
                        for q, u in enumerate(b.args):
                            if isinstance(u, Const) or (isinstance(u, Var) and u.name in bound):
                                out.append((p, code, q, u))
        return out

    def _next(self, rest, bound):
        """The next literal to run: a test whose variables are bound, else an equation that
        binds, else the atom with the most bound arguments (after the atoms of at most one fact:
        parser.single_rows)."""
        for lit in rest:
            if isinstance(lit, Neg):
                if {t.name for t in lit.atom.args if isinstance(t, Var) and not t.name.startswith("_#")} <= bound:
                    return lit
            elif isinstance(lit, Cmp) and (term_vars(lit.left) | term_vars(lit.right)) <= bound:
                return lit
        for lit in rest:
            if isinstance(lit, Cmp) and binds(lit, bound):
                return lit
        atoms = [lit for lit in rest if isinstance(lit, Atom)]
        if not atoms:
            raise _Unplannable("no literal can run")
        return max(atoms, key=lambda a: (a.pred in self.single,
                                         sum(isinstance(t, Const) or (isinstance(t, Var) and t.name in bound)
                                             for t in a.args) + len(self._comps(a, rest, bound))))

    def _equation(self, lit, bound, v, expr, line, fail):
        """An equation that binds: a term taken apart or built, or arithmetic solved."""
        for a, b in ((lit.left, lit.right), (lit.right, lit.left)):
            if isinstance(b, Struct) and term_vars(a) <= bound and not term_vars(b) <= bound:
                tmp = f"p{id(lit) % 100000}"
                x = expr(a)
                line(f"{tmp} = PG({x}) or APART({x})")
                code = self.terms.code(b.functor, len(b.args))
                line(f"if {tmp} is None or {tmp}[0] != {code}: {fail()}")
                seen = set()
                for q, t in enumerate(b.args):
                    if isinstance(t, Const):
                        line(f"if {tmp}[1][{q}] != {self._const(t.value)}: {fail()}")
                    elif t.name.startswith("_#"):
                        continue
                    elif t.name in bound or t.name in seen:
                        line(f"if {tmp}[1][{q}] != {v(t.name)}: {fail()}")
                    else:
                        line(f"{v(t.name)} = {tmp}[1][{q}]")
                        seen.add(t.name)
                bound.update(seen)
                return
        sol = solve_eq(lit, bound)
        if sol is None:
            raise _Unplannable(f"equation {lit}")
        name, e = sol
        line(f"{v(name)} = {expr(e)}")
        line(f"if {v(name)} is None: {fail()}")
        bound.add(name)

    # -- the head adders: a new tuple goes to the stratum's relations, indexes and worklist
    def _adders(self) -> list:
        out = []
        for p in self.scc:
            pid = self._pid(p)
            lines = [f"def A_{pid}(h, d):",
                     f"    if h in {self._set(p)}: return",
                     f"    {self._set(p)}.add(h)",
                     f"    NEW_{pid}.append(h)",
                     f"    WORK.append(({pid}, h, d + 1))"]
            if p in self.lists:
                lines.append(f"    {self.lists[p]}.append(h)")
            for (q, cols, comps), name in self.indexes.items():
                if q != p:
                    continue
                parts = [f"h[{c}]" for c in cols] + [f"a{c}[1][{k}]" for c, _, k in comps]
                key = parts[0] if len(parts) == 1 else "(" + "".join(x + ", " for x in parts) + ")"
                if not comps:
                    lines.append(f"    {name}.setdefault({key}, []).append(h)")
                    continue
                for c in dict.fromkeys(c for c, _, _ in comps):
                    lines.append(f"    a{c} = PG(h[{c}]) or APART(h[{c}])")
                cond = " and ".join(f"a{c} is not None and a{c}[0] == {code}" for c, code in dict.fromkeys((c, code) for c, code, _ in comps))
                lines.append(f"    if {cond}: {name}.setdefault({key}, []).append(h)")
            out.append("\n".join(lines))
        return out

    # -- running
    def mirror_rows(self) -> int:
        """How many rows the small path would copy to the host to start."""
        preds = self.preds | {q for q, _, _ in self.indexes} | set(self.lists) | set(self.sets)
        return sum(len(self.e.rels[p]) for p in preds if p in self.e.rels)

    def run(self, delta: dict, depth0: int, limit):
        """Expand the delta to the fixpoint, or until the work grows past EXIT. Returns (the
        depth reached, {pred: new rows}, {pred: rows left to expand: the next delta}), or None
        if the stratum reads a relation too large to index on the host."""
        e, ns = self.e, self.ns
        rows_of = {}

        def rows(pred):
            if pred not in rows_of:
                rel = e.rels.get(pred)
                rows_of[pred] = [tuple(x) for x in rel.rows.cpu().tolist()] if rel is not None and len(rel) else []
            return rows_of[pred]
        for p in self.preds | {q for q, _, _ in self.indexes} | set(self.lists) | set(self.sets):
            rel = e.rels.get(p)
            if p not in self.preds and rel is not None and len(rel) > LOWER_MAX:
                return None   # (not worth host indexes: tensors)
        self.terms.begin()
        for p in set(self.sets) | self.preds:
            ns[self._set(p)] = set(rows(p))
        for p, name in self.lists.items():
            ns[name] = list(rows(p))
        apart = self.terms.apart
        for (p, cols, comps), name in self.indexes.items():
            ix = {}
            if not comps and len(cols) == 1:
                c = cols[0]
                for t in rows(p):
                    ix.setdefault(t[c], []).append(t)
            else:
                for t in rows(p):
                    key = [t[c] for c in cols]
                    for c, code, k in comps:
                        a = apart(t[c])
                        if a is None or a[0] != code:
                            break
                        key.append(a[1][k])
                    else:
                        ix.setdefault(key[0] if len(key) == 1 else tuple(key), []).append(t)
            ns[name] = ix
        work = deque()
        ns["WORK"] = work
        new = {p: [] for p in self.scc}
        for p in self.scc:
            ns[f"NEW_{self._pid(p)}"] = new[p]
        for p, d in delta.items():
            if len(d):
                pid = self._pid(p)
                work.extend((pid, tuple(t), depth0) for t in d.cpu().tolist())
        variants = [self.variants[p] for p in self.scc]
        top, processed = depth0, bool(work)
        try:   # (the session's new terms written even if it stops: their ids are in the caches)
            while work:
                if len(work) > EXIT:
                    break
                pid, t, d = work.popleft()
                if d > top:
                    top = d
                    e._tick()   # (a run's deadline: checked at each level)
                    if limit is not None and d > limit:
                        raise RuntimeError(f"no fixpoint for {self.scc} after {d} iterations "
                                           "(diverging arithmetic, max over a growing cycle, or terms that "
                                           "keep growing: bound the recursion, or evaluate on demand?)")
                for f in variants[pid]:
                    f(t, d)
        finally:
            self.terms.flush()
        left = {p: [] for p in self.scc}
        for pid, t, _ in work:
            left[self.scc[pid]].append(t)
        return (top - depth0 + 1 if processed else 0), new, left   # (levels: tensor iterations)


    # -- a whole stratum here (its first pass too: Engine._eval_small_first)
    def _host(self, pred, cols=None, comps=(), as_set=False):
        """A relation read, not written, by the stratum, on the host: its rows (a list), its
        row set, or its index on cols (and parts of terms): kept on the engine for the next run
        while the relation is the same object (unchanged relations are reused from run to run)."""
        rel = self.e.rels.get(pred)
        memo = self.e._run_cache.setdefault("small_host", {})   # (gone with the run cache: update(), rules)
        m = memo.get(pred)
        if m is None or m[0] is not rel or (rel is not None and m[1] != len(rel)):
            rows = [tuple(x) for x in rel.rows.cpu().tolist()] if rel is not None and len(rel) else []
            m = memo[pred] = [rel, len(rel) if rel is not None else 0, rows, None, {}]
        if as_set:
            if m[3] is None:
                m[3] = set(m[2])
            return m[3]
        if cols is None:
            return m[2]
        key = (tuple(cols), tuple(comps))
        ix = m[4].get(key)
        if ix is None:
            ix = m[4][key] = self._make_index(m[2], cols, comps)
        return ix

    def _make_index(self, rows, cols, comps):
        ix = {}
        if not comps and len(cols) == 1:
            c = cols[0]
            for t in rows:
                ix.setdefault(t[c], []).append(t)
            return ix
        apart = self.terms.apart
        for t in rows:
            key = [t[c] for c in cols]
            for c, code, k in comps:
                a = apart(t[c])
                if a is None or a[0] != code:
                    break
                key.append(a[1][k])
            else:
                ix.setdefault(key[0] if len(key) == 1 else tuple(key), []).append(t)
        return ix

    def reads_rows(self) -> int:
        """The rows of the relations it reads that are not on the host yet (what a first pass
        here would copy over)."""
        memo = (self.e._run_cache or {}).get("small_host", {})
        n = 0
        for p in {q for q, _, _ in self.indexes} | set(self.lists) | set(self.sets) | self.preds:
            rel = self.e.rels.get(p)
            if rel is None:
                continue
            m = memo.get(p)
            if p in self.preds or m is None or m[0] is not rel or m[1] != len(rel):
                n += len(rel)
        return n

    def sizes(self) -> tuple[int, int]:
        """(reads_rows, mirror_rows), in one pass."""
        memo = (self.e._run_cache or {}).get("small_host", {})
        reads = every = 0
        rels = self.e.rels
        for p in {q for q, _, _ in self.indexes} | set(self.lists) | set(self.sets) | self.preds:
            rel = rels.get(p)
            if rel is None:
                continue
            n = len(rel)
            every += n
            m = memo.get(p)
            if p in self.preds or m is None or m[0] is not rel or m[1] != n:
                reads += n
        return reads, every

    def run_full(self, limit, budget: int):
        """The stratum from its base facts to the fixpoint, a tuple at a time: each rule's first
        pass over the full relations, then the new tuples expanded. Returns (the levels, {pred:
        new rows}), or None if it derived more than budget rows (then: tensors)."""
        e, ns = self.e, self.ns
        own = {}
        for p in self.preds:   # (the stratum's own relations: its base facts, written as it runs)
            rel = e.rels.get(p)
            own[p] = [tuple(x) for x in rel.rows.cpu().tolist()] if rel is not None and len(rel) else []
        self.terms.begin()
        try:
            for p in set(self.sets) | self.preds:
                ns[self._set(p)] = set(own[p]) if p in self.preds else self._host(p, as_set=True)
            for p, name in self.lists.items():
                ns[name] = list(own[p]) if p in self.preds else self._host(p)
            for (p, cols, comps), name in self.indexes.items():
                ns[name] = self._make_index(own[p], cols, comps) if p in self.preds else self._host(p, cols, comps)
            work = deque()
            ns["WORK"] = work
            new = {p: [] for p in self.scc}
            for p in self.scc:
                ns[f"NEW_{self._pid(p)}"] = new[p]
            for p in self.scc:   # (base facts: expanded as derived ones are)
                pid = self._pid(p)
                work.extend((pid, t, 1) for t in own[p])
            # (a rule none of whose inputs changed since its last first pass: the rows it gave -
            # a stratum that does not recurse, Engine._rule_key)
            keep = e.rule_reuse and not any(self.variants.values())
            if self.kept_in is not e._run_cache:   # (kept rows go with the run cache, as the engine's do)
                self.kept, self.kept_in = {}, e._run_cache
            # (the first passes all read the base facts only - as a semi-naive iteration's rules
            # do - their rows added together after: tuples' depths are the iterations they would
            # have been derived in, and the levels the iterations)
            firsts = []
            for f, o, pid, r in self.full:
                k = e._rule_key(r) if keep else None
                got = self.kept.get(o) if keep else None
                if got is not None and got[0] == k:
                    rows = got[1]
                    e.rules_reused += 1
                else:
                    rows = ns[o] = []
                    f(0)
                    if keep:
                        self.kept[o] = (k, rows)
                firsts.append((pid, rows))
                if sum(len(x) for _, x in firsts) > 4 * budget:
                    return None
            for pid, rows in firsts:
                add = ns[f"A_{pid}"]
                for h in rows:
                    add(h, 0)
            if sum(len(x) for x in new.values()) > budget:
                return None
            variants = [self.variants[p] for p in self.scc]
            top, expanded = 1, False
            while work:
                pid, t, d = work.popleft()
                if not variants[pid]:
                    continue
                expanded = True
                if d > top:
                    top = d
                    e._tick()
                    if limit is not None and d > limit:
                        raise RuntimeError(f"no fixpoint for {self.scc} after {d} iterations "
                                           "(diverging arithmetic, max over a growing cycle, or terms that "
                                           "keep growing: bound the recursion, or evaluate on demand?)")
                    if sum(len(x) for x in new.values()) > budget:
                        return None
                for f in variants[pid]:
                    f(t, d)
            return (top + 1 if expanded else top), new   # (the iterations semi-naive would count: its last, empty one too)
        finally:
            self.terms.flush()
            for name in [k for k in ns if k[:1] in ("L", "S") and k[1:].isdigit() or k.startswith("IX")]:
                ns[name] = None   # (no copies kept here: the engine keeps the host ones)


def compile_stratum(engine, scc, rules, full: bool = False) -> Stratum | None:
    """The stratum compiled for the small path, or None if it cannot run there (full: also
    its rules' first passes, for Stratum.run_full)."""
    if not eligible(engine, scc, rules):
        return None
    try:
        return Stratum(engine, scc, rules, full)
    except _Unplannable:
        return None
