r"""Parser for pdl's Datalog dialect: the language, its syntax tree, safety checks and the
equation solving shared by the engine and the magic-set transformation. Text is read as
SWI-Prolog reads it (pdl/reader.py: tokens, operators, op/3); the terms read are translated
here into rules.

    edge(a, b).                              % fact
    path(X, Y) :- edge(X, Y).
    path(X, Z) :- path(X, Y), edge(Y, Z).
    lonely(X)  :- node(X), \+ edge(X, _).    % stratified negation (also not edge(X, _))
    near(X)    :- p(X), (q(X) ; r(X)).       % a disjunction: one rule per alternative
    free(X)    :- n(X), \+ (e(X, Y), Y > 3). % negating a conjunction: an auxiliary predicate
    tri(A,B,C) :- e(A,B), e(B,C), e(A,C), A < B, B < C.
    pair(P)    :- p(K, V), P = K - V.        % '=' unifies: P is the term K-V
    succ(N)    :- p(M), N is M + 1.          % is/2 evaluates
    next(I1)   :- step(I), I is I1 - 1.      % ... and is solved for one variable: I1 = I + 1
    dist(X, Y, min(D)) :- edge(X, Y, D).     % aggregated head: keep the least D per (X, Y)
    dist(X, Z, min(D)) :- dist(X, Y, D1), edge(Y, Z, D2), D is D1 + D2.
    raining.   wet :- raining.               % propositional atoms

Comparisons: of terms = \= == \== (also !=), never evaluated ('=' unifies; 1 and 1.0 differ);
of numbers is =:= =\= < =< > >= (also <=) and clpfd's #= #\= #< ..., both sides evaluated.
Type tests integer(X), float(X), number(X), atom(X) (also strings), compound(X), atomic(X), and
their negations, are comparisons too. fail and false never hold.

Arithmetic: Prolog's evaluable functions (pdl/arith.py) over integers -2^61 <= n < 2^61
and float32 floats (signed; / always gives a float), by is/2 and in the arithmetic
comparisons; an operation without a value (a negative integer, division by 0, sqrt(-1.0), a
string) fails. Arguments and the sides of '=' are terms: p(X + 1) holds the term X + 1.

Aggregates: a head argument min(V) / max(V) makes the predicate aggregated: one tuple per
value of the other arguments, with the least / greatest V derivable (the tropical (min, +) or
(max, ·) semiring, when the body combines values with + or *). Facts of an aggregated
predicate are aggregated too. A head argument sum(N) counts with weights (the counting
semiring): the group's value is the sum of N over all derivations — every combination of
matching body tuples — with recursion read as the least fixpoint (cycles give infinite counts
and are reported as errors). In a body, sum(T : literals), min(T : ...) and max(T : ...) is
the aggregate of T over the solutions of the literals, grouped by the variables they share with
the rest of the rule:  deg(X, N) :- node(X), N is sum(1 : edge(X, Y)).  (Desugared into an
auxiliary aggregated predicate; a group with no solutions has no value.)

Weighted constraints: an aggregate as the last argument of a constrained head gives a value per
assignment (finite domains): best(I ; W, max(V)); in bodies the last argument of such an atom is
its value at the atom's assignment. See pdl/weighted.py.

Constraints (CLP over integers, difference bounds): arguments after ';' are constrained —
a tuple stands for every value assignment satisfying its constraint:
    reach(l0 ; X, Y) :- X = 0, Y = 0.
    reach(L ; X, Y)  :- reach(L ; X0, Y0), D >= 0, X is X0 + D, Y is Y0 + D, X <= 5.
Every atom of a constrained predicate uses ';' at the same place. Comparisons involving
constrained variables are linear constraints (constants built from integers and ground
variables); which ones are allowed depends on the domain (pdl/clp.py: difference bounds,
octagons, finite domains). Body variables that do not reach the head are projected away.
A constrained atom may not be negated.

Finite sets (of integers 0..60, stored as bitmask integers): {} {X, Y} {A..B} (a range),
S \/ T (union), S /\ T (intersection), S \ T (difference), card(S), min(S) / max(S) (the
smallest / largest element; undefined on {}), and the comparisons
X in S, X notin S, S subset T. A set is a ground value like any integer (it can be a key
column, joined on, aggregated over); constant sets may appear in facts and atom arguments,
other sets are built with '='.

Compound terms (ground values): f(a, 1), [a, b], [H|T], nested. A term is a value like a
string: columns hold its id (pdl/engine.py interns terms). In rules, X = f(A, B) builds a
term (A, B bound), takes one apart (X bound: rows whose term has another functor or arity
drop out) or compares; a compound term in an atom stands for such an equation. Recursion
that builds ever larger terms does not terminate: evaluate such programs on demand (magic
sets), where the query's bindings bound them (a rule may then be safe only for calls that
bind some arguments: parse(text, conditional=True)). Arithmetic and aggregates may not occur
inside a compound term, nor compound terms inside arithmetic.

Terms: Variables start with an uppercase letter or '_' ('_' alone is anonymous),
constants are atoms (edge, 'New York'; "strings" read as atoms), integers (also
0'c, 0x1F), floats (0.5, -1e-3, 2e5, stored as float32). The cut, if-then-else, is/2 and
call/1 are refused.
Safety: every variable of the head, of a negated atom (but '_') or of a comparison must be
bound by a positive atom, or by '=' from bound variables.
by_arity() makes a name used with several arities one predicate per arity, as in Prolog
(demand evaluation and library(gpu) apply it).
Comments: '%' to end of line, /* ... */.
Directives: op/3, dynamic/1, discontiguous/1, multifile/1, table/1 (plain), module/2 and
set_prolog_flag(double_quotes, _) here; include, ensure_loaded, const, show and domain (also
written clingo's way, #include ...) before parsing, by pdl/program.py.
"""
from __future__ import annotations

import copy
import functools
import re
from dataclasses import dataclass, field

from . import arith
from .reader import NIL as RNIL, Ops, RAtom, RComp, ReadError, Reader, RNum, RStr, RVar, rlist


# ----------------------------------------------------------------------------- syntax tree
@dataclass(frozen=True)
class Var:
    """A variable. Anonymous ones ('_') are named _#n; the parser's own fresh variables
    start with '_' too (_T, _E, _A, _V), so none clash with user variables."""
    name: str


@dataclass(frozen=True)
class Const:
    """A constant: an int (also a set, as a bitmask), a float, a str or a Compound."""
    value: object


@dataclass(frozen=True, repr=False, eq=False)
class Compound:
    """A ground compound term (a constant): functor and argument values. [] is NIL. Equality
    and hashing walk the last argument (a list's spine) in a loop, so long lists do not
    recurse; the hash is computed once."""
    functor: str
    args: tuple

    def __hash__(self):
        h = self.__dict__.get("_h")
        if h is None:
            spine, t = [], self
            while isinstance(t, Compound) and t.args and "_h" not in t.__dict__:
                spine.append(t)
                t = t.args[-1]
            h = hash(t) if not isinstance(t, Compound) or t.args else hash((t.functor, ()))
            for c in reversed(spine):
                h = hash((c.functor, c.args[:-1], h))
                object.__setattr__(c, "_h", h)
        return h

    def __eq__(self, other):
        a, b = self, other
        while isinstance(a, Compound) and isinstance(b, Compound):
            if a is b:
                return True
            if a.functor != b.functor or len(a.args) != len(b.args) or a.args[:-1] != b.args[:-1]:
                return False
            if not a.args:
                return True
            a, b = a.args[-1], b.args[-1]
        return a == b if not (isinstance(a, Compound) or isinstance(b, Compound)) else False

    def __str__(self):
        return _value_text(self)

    __repr__ = __str__

    def __lt__(self, other):          # (an order for sorting answers: by their text)
        return str(self) < str(other)


NIL = Compound("[]", ())


@dataclass(frozen=True)
class String:
    """A string: "text" (with the flag double_quotes=string, SWI-Prolog 7's default), a
    constant of its own type - not an atom: atom("a") fails, string("a") holds - ordered
    after the atoms and before compound terms."""
    text: str

    def __str__(self):
        return _value_text(self)

    __repr__ = __str__

    def __lt__(self, other):
        return str(self) < str(other)


@dataclass(frozen=True)
class Struct:
    """A compound term with variables in a rule: functor and argument terms."""
    functor: str
    args: tuple


def _struct(functor: str, args) -> "Struct | Const":
    """A compound term; ground ones fold into constants."""
    args = tuple(args)
    if all(isinstance(a, Const) for a in args):
        return Const(Compound(functor, tuple(a.value for a in args)))
    return Struct(functor, args)


_SYMBOL_CHARS = "+-*/\\^<>=~:.?@#&$"
_SOLO_ATOMS = ("[]", "{}", "!", ";")


def atom_quoted(s: str) -> str:
    """An atom as writeq/1 writes it: bare when it reads back as the same atom, else quoted."""
    if (s[:1].isalpha() and s[:1].islower() and all(c.isalnum() or c == "_" for c in s)) \
            or s in _SOLO_ATOMS or (s and all(c in _SYMBOL_CHARS for c in s) and s != "."):
        return s
    esc = {"\\": "\\\\", "'": "\\'", "\n": "\\n", "\t": "\\t", "\r": "\\r", "\0": "\\0"}
    return "'" + "".join(esc.get(c, c) for c in s) + "'"


def _float_text(v: float) -> str:
    """A float as the toplevel prints it (values are float32: 7 significant digits)."""
    if v != v:
        return "nan"
    if v in (float("inf"), float("-inf")):
        return "inf" if v > 0 else "-inf"
    if v == int(v) and abs(v) < 1e15:
        return f"{v:.1f}"
    t = f"{v:.7g}"
    if "e" in t and "." not in t.split("e")[0]:   # 1e+20 -> 1.0e20, as Prolog writes floats
        m, e = t.split("e")
        t = f"{m}.0e{int(e)}"
    elif "e" in t:
        m, e = t.split("e")
        t = f"{m}e{int(e)}"
    return t


_TEXT_INFIX = {op: (p, k) for p, k, op in __import__("pdl.reader", fromlist=["DEFAULT_OPS"]).DEFAULT_OPS
               if k in ("xfx", "xfy", "yfx")}
_TEXT_PREFIX = {op: (p, k) for p, k, op in __import__("pdl.reader", fromlist=["DEFAULT_OPS"]).DEFAULT_OPS
                if k in ("fx", "fy")}


def _value_text(v, maxp: int = 999) -> str:
    """A value as Prolog writes it (writeq/1, with spaces after the commas of arguments):
    lists in brackets, operators in operator notation, atoms quoted when needed."""
    if isinstance(v, Compound):
        items, t = [], v
        while isinstance(t, Compound) and t.functor == "[|]" and len(t.args) == 2:
            items.append(t.args[0])
            t = t.args[1]
        if items or v == NIL:
            tail = "" if t == NIL else "|" + _value_text(t)
            return "[" + ", ".join(_value_text(x) for x in items) + tail + "]"
        f, args = v.functor, v.args
        if f == "{}" and len(args) == 1:
            return "{" + _value_text(args[0], 1200) + "}"
        if len(args) == 2 and f in _TEXT_INFIX:
            p, k = _TEXT_INFIX[f]
            left = _value_text(args[0], p - 1 if k in ("xfx", "xfy") else p)
            right = _value_text(args[1], p - 1 if k in ("xfx", "yfx") else p)
            op = atom_quoted(f)
            sep = op + " " if f == "," else f" {op} " if op[0].isalpha() or p >= 700 else op
            text = left + sep + right
            return f"({text})" if p > maxp else text
        if len(args) == 1 and f in _TEXT_PREFIX and f not in ("-", "+") or (
                len(args) == 1 and f in ("-", "+") and not isinstance(args[0], (int, float))):
            p, k = _TEXT_PREFIX[f]
            text = atom_quoted(f) + ("" if f in ("-", "+", "\\") and not isinstance(args[0], str) else " ") \
                + _value_text(args[0], p if k == "fy" else p - 1)
            return f"({text})" if p > maxp else text
        return f"{atom_quoted(f)}({', '.join(_value_text(x) for x in args)})"
    if isinstance(v, str):
        return atom_quoted(v)
    if isinstance(v, String):
        esc = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t", "\r": "\\r", "\0": "\\0"}
        return '"' + "".join(esc.get(c, c) for c in v.text) + '"'
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, float):
        return _float_text(v)
    return repr(v)


@dataclass(frozen=True)
class Expr:
    """An arithmetic, set or type expression."""
    op: str      # ARITH | SET_OPS: bit ({X}), range ({A..B}), or, and, andn, card, smin, smax | typeof
    args: tuple  # two terms (unary ones repeat their operand)


@dataclass(frozen=True)
class Agg:
    """min(V) / max(V) / sum(V) as a head argument."""
    op: str      # min | max | sum
    var: Var


@dataclass(frozen=True)
class BodyAgg:
    """op(T : literals) in a rule body: the ⊕ (sum / min / max) of T over the solutions of the
    literals, grouped by their variables that also occur outside it in the rule. Desugared by
    the parser into an auxiliary predicate with that aggregate in its head."""
    op: str
    term: object
    body: tuple


Term = Var | Const | Expr | Agg | Struct
ARITH = ("+", "-", "*", "/", "div", "mod", "min", "max")    # arithmetic Expr operators
SET_OPS = ("bit", "range", "or", "and", "andn", "card", "smin", "smax")
# Prolog's type tests, as comparisons on typeof(X): 0 integer, 1 atom (or string), 2 compound
# term, 3 float. (The type is in an id's tag bits; a compound needs one table lookup.)
TYPE_TESTS = {"integer": ("=", 0), "atom": ("=", 1), "compound": ("=", 2), "float": ("=", 3), "string": ("=", 4),
              "atomic": ("!=", 2), "number": ("number", None)}
SET_MAX = 60  # largest set element: a set over 0..60 is an integer below 2^61
_SET_SYM = {"or": "\\/", "and": "/\\", "andn": "\\"}
_SET_FN = {"card": "card", "smin": "min", "smax": "max"}   # unary set functions, as written
PROP = "#0"  # a propositional atom p is stored as p#0(0)


# ----------------------------------------------------------------------------- variables, equations
def term_vars(t) -> set[str]:
    """The variables of a term (a new set: callers may change it)."""
    if isinstance(t, Var):
        return {t.name}
    if isinstance(t, (Expr, Struct)):
        try:
            return set(_term_vars(t))
        except TypeError:   # (an unhashable value inside)
            return set().union(*(term_vars(a) for a in t.args))
    if isinstance(t, Agg):
        return {t.var.name}
    return set()


@functools.lru_cache(maxsize=1 << 16)
def _term_vars(t) -> frozenset:
    """The variables of an Expr / Struct, memoized: terms are immutable and rule evaluation
    asks at every iteration. (Terms equal in Python but not in pdl - 0 and 0.0 - have the
    same variables, so sharing a cache entry is fine.)"""
    return frozenset().union(*(term_vars(a) for a in t.args))


def _occurs(t, v) -> int:
    """How often variable v occurs in t."""
    if isinstance(t, Var):
        return int(t.name == v)
    if isinstance(t, (Expr, Struct)):
        return sum(_occurs(a, v) for a in t.args)
    return 0


def _isolate(t, v, rhs):
    """t = rhs, with v occurring once in t under + and - only: an expression for v, or None."""
    if isinstance(t, Var):
        return rhs if t.name == v else None
    if isinstance(t, Expr) and t.op in ("+", "-"):
        a, b = t.args
        if _occurs(a, v) and not _occurs(b, v):   # a ± b = rhs  ->  a = rhs ∓ b
            return _isolate(a, v, Expr("-" if t.op == "+" else "+", (rhs, b)))
        if _occurs(b, v) and not _occurs(a, v):   # a + b = rhs -> b = rhs - a;  a - b = rhs -> b = a - rhs
            return _isolate(b, v, Expr("-", (rhs, a)) if t.op == "+" else Expr("-", (a, rhs)))
    return None


def solve_eq(lit, bound) -> tuple[str, object] | None:
    """An '=' whose one side is computable from `bound` and whose other side has exactly one
    other variable, occurring once under + and -: (that variable, an expression for it).
    E.g. I0 is I - 1 (an internal = whose right side is arithmetic) with I0 bound gives I = I0 + 1. A plain variable is the simplest case."""
    if not isinstance(lit, Cmp) or lit.op != "=":
        return None
    # (not memoized: equal terms may differ in their constants' types - 0 == 0.0 in Python -
    # and the solution contains the constants)
    for a, b in ((lit.left, lit.right), (lit.right, lit.left)):
        if term_vars(b) <= bound:
            free = term_vars(a) - bound
            if len(free) == 1:
                v = next(iter(free))
                if _occurs(a, v) == 1:
                    e = _isolate(a, v, b)
                    if e is not None:
                        return v, e
    return None


def single_rows(engine) -> frozenset:
    """Predicates of at most one fact and no rule (a game's hero, its tick, its score): an atom of
    one costs nothing to scan and binds its variables at once - the tuple paths' planners take
    such atoms first (move(I, X2, Y) :- mon(I, X, Y), hero(HX, _), X2 is X + sign(HX - X),
    open(X2, Y): hero first, so X2 is computed and open probed on both columns)."""
    heads = {r.head.pred for r in engine.rules}
    return frozenset(p for p, ts in engine.base.items() if p not in heads and sum(len(t) for t in ts) <= 1)


def binds(lit, bound) -> set | None:
    """The variables an equation binds once the variables in `bound` are bound, or None if it
    binds nothing yet. (A literal whose variables are all bound is a test, not a binding.)
      V = f(A1, .., An)   (after flattening: V and the Ai are variables or constants)
                          V bound: binds the Ai (taking the term apart); the Ai bound: binds V
      arithmetic          solve_eq: one variable, under + and -
    Shared by the safety check, the engine's scheduling and the magic-set transformation, so
    they agree on how bindings flow."""
    if isinstance(lit, Collect):
        if not set().union(*map(term_vars, lit.args[:lit.nkeys])) <= set(bound):
            return None
        return set().union(*map(term_vars, lit.args[lit.nkeys:])) - set(bound) or None
    if isinstance(lit, Call):
        from .builtins import mode_of
        m = mode_of(lit, bound)
        if m is None or lit.neg:
            return None
        out = set().union(*(term_vars(a) for i, a in enumerate(lit.args) if i not in m)) - set(bound)
        return out or None
    if not isinstance(lit, Cmp) or lit.op != "=":
        return None
    for a, b in ((lit.left, lit.right), (lit.right, lit.left)):
        if isinstance(b, Struct):
            av, sv = term_vars(a), term_vars(b)
            if av <= bound and not sv <= bound:
                return sv - bound
            if sv <= bound and not av <= bound:
                return av - bound
            return None
    sol = solve_eq(lit, bound)
    return {sol[0]} if sol is not None else None


def term_consts(t):
    """The constants of a term (a generator)."""
    if isinstance(t, Const):
        yield t
    elif isinstance(t, (Expr, Struct)):
        for a in t.args:
            yield from term_consts(a)


# ----------------------------------------------------------------------------- literals, rules
@dataclass(frozen=True)
class Atom:
    """pred(args); a propositional atom p is p#0(0) (PROP)."""
    pred: str
    args: tuple[Term, ...]
    split: int | None = None   # constrained predicates: args[split:] are constrained

    @property
    def arity(self) -> int:
        return len(self.args)


@dataclass(frozen=True)
class Neg:
    """A negated atom (stratified negation)."""
    atom: Atom


@dataclass(frozen=True)
class Cmp:
    """A comparison or equation."""
    op: str  # one of = != < <= > >=
    left: Term
    right: Term


@dataclass(frozen=True)
class Call:
    """A built-in predicate (pdl/builtins.py) in a body: computed on the host from the
    arguments its mode needs bound (length(L, N): L), not joined with a relation. (Made from
    an atom of a predicate the program does not define: resolve_builtins.)"""
    name: str
    args: tuple
    neg: bool = False   # \+ length(L, 3): no solution (its variables bound, but _ ones)
    modes: frozenset | None = None   # an external predicate's (pdl/external.py): its + positions
    floats: frozenset = frozenset()  # (and its arguments declared float: -float)
    op = "call"   # (not a comparison, not a relation: code that skips both skips it)

    @property
    def arity(self) -> int:
        return len(self.args)


@dataclass(frozen=True)
class Collect:
    """findall/3, aggregate_all/3, bagof/3 or setof/3 in a body: the solutions of its goal are
    an auxiliary predicate's rows, aux(K1..Kk, F1..Ff, Value[, Witness], Locals..), folded on
    the host once the keys (the goal's variables shared with the rest of the clause) are
    bound. The aux predicate is complete first (stratified, as for negation).
      args: the keys (bound first), the free variables (bagof/setof: one solution per
            distinct binding of them), and the result (a list, a number, max(V, W), ...)
      kind: bag (findall, aggregate_all(bag)), set, bagof, setof, count, sum, max, min,
            max_w / min_w (max(X, W): the value and a witness)"""
    aux: str
    kind: str
    nkeys: int
    args: tuple
    op = "collect"

    @property
    def nfree(self) -> int:
        return len(self.args) - 1 - self.nkeys

    @property
    def arity(self) -> int:
        return len(self.args)


Literal = Atom | Neg | Cmp | Call | Collect


def relational(l) -> bool:
    """Is a body literal an atom or a negated atom (a relation joined or probed)?"""
    return isinstance(l, (Atom, Neg))


@dataclass
class Rule:
    """head :- body (a fact: an empty body). __str__ gives the rule in the dialect's syntax."""
    head: Atom
    body: list[Literal] = field(default_factory=list)
    demand_only: tuple = ()   # variables only bound when a call binds head arguments
    line: int | None = field(default=None, compare=False, repr=False)   # the clause's line in the source

    def __str__(self) -> str:
        def t(x):
            if isinstance(x, Struct):
                return _value_text_struct(x, t)
            if isinstance(x, Expr):
                if x.op == "bit":
                    return "{" + t(x.args[0]) + "}"
                if x.op == "range":
                    return "{" + t(x.args[0]) + ".." + t(x.args[1]) + "}"
                if x.op == "typeof":
                    return f"typeof({t(x.args[0])})"
                if x.op in _SET_FN:
                    return f"{_SET_FN[x.op]}({t(x.args[0])})"
                if x.op in _SET_SYM:
                    return f"({t(x.args[0])} {_SET_SYM[x.op]} {t(x.args[1])})"
                if x.op in ("min", "max"):
                    return f"{x.op}({t(x.args[0])}, {t(x.args[1])})"
                if x.op == "neg":
                    return f"-({t(x.args[0])})"
                if x.op in arith.OPS:
                    name, n = arith.SOURCE[x.op]
                    if n == 2 and not name[0].isalpha():
                        return f"({t(x.args[0])} {name} {t(x.args[1])})"
                    return f"{name}({', '.join(t(y) for y in x.args[:n])})"
                return f"({t(x.args[0])} {x.op} {t(x.args[1])})"
            if isinstance(x, Agg):
                return f"{x.op}({x.var.name})"
            if isinstance(x, Var):
                return "_" if x.name.startswith("_#") else x.name
            return _value_text(x.value)

        def a(x):
            if x.split is not None:
                g, c = x.args[:x.split], x.args[x.split:]
                return f"{x.pred}({', '.join(t(y) for y in g)}{' ' if g else ''}; {', '.join(t(y) for y in c)})"
            if x.pred.endswith(PROP):
                return x.pred[:-len(PROP)]
            return f"{x.pred}({', '.join(t(y) for y in x.args)})"

        def lit(x):
            if isinstance(x, Collect):
                return f"{x.kind}<{x.aux}>({', '.join(t(y) for y in x.args)})"
            if isinstance(x, Call):
                c = f"{x.name}({', '.join(t(y) for y in x.args)})" if x.args else x.name
                return "\\+ " + c if x.neg else c
            if isinstance(x, Atom):
                return a(x)
            if isinstance(x, Neg):
                return "\\+ " + a(x.atom)
            le, re_ = isinstance(x.left, Expr), isinstance(x.right, Expr)
            if x.op == "=" and (le or re_):      # evaluation: V is Expr (or both sides: #=)
                if re_ and not le:
                    return f"{t(x.left)} is {t(x.right)}"
                return f"{t(x.left)} #= {t(x.right)}"   # (an expression on the left: in order)
            if x.op == "!=" and (le or re_):
                return f"{t(x.left)} #\\= {t(x.right)}"
            return f"{t(x.left)} {({'<=': '=<', '@<=': '@=<'}).get(x.op, x.op)} {t(x.right)}"

        if not self.body:
            return a(self.head) + "."
        return f"{a(self.head)} :- {', '.join(lit(b) for b in self.body)}."


def _value_text_struct(x: Struct, t) -> str:
    """A Struct in the dialect's syntax (t: text of an argument). A list whose tail is a
    constant list (folded into a Compound) is printed as one list."""
    items, cur = [], x
    while isinstance(cur, Struct) and cur.functor == "[|]" and len(cur.args) == 2:
        items.append(t(cur.args[0]))
        cur = cur.args[1]
        if isinstance(cur, Const) and isinstance(cur.value, Compound) and cur.value.functor == "[|]":
            cur = Struct("[|]", tuple(Const(a) for a in cur.value.args))
    if items:
        tail = "" if isinstance(cur, Const) and cur.value == NIL else "|" + t(cur)
        return "[" + ", ".join(items) + tail + "]"
    return f"{x.functor}({', '.join(t(a) for a in x.args)})"


@dataclass
class Program:
    """A parsed program: its rules, facts included (rules with an empty body), and the
    predicates declared dynamic (name, arity): their facts may come later."""
    rules: list[Rule]
    dynamic: frozenset = frozenset()
    syntax: frozenset = frozenset()   # constraint families its constraints are written in
    hints: tuple = ()   # its path hints (%! path, %! realtime: pdl/paths.py)

    @property
    def facts(self) -> list[Atom]:
        return [r.head for r in self.rules if not r.body]

    @property
    def proper_rules(self) -> list[Rule]:
        return [r for r in self.rules if r.body]


EXTERNAL_TYPES = ("int", "float", "number", "atom", "string", "list", "term")   # (:- external p(+atom, -float))


class ParseError(Exception):
    """A syntax error or an unsafe rule (also raised for structured rules and by the magic-set
    transformation)."""


def _type_test(lit):
    """A body literal integer(X), atom(X), atomic(X), compound(X), number(X), float(X) (or its
    negation) as a comparison on typeof(X); other literals unchanged."""
    neg = isinstance(lit, Neg)
    a = lit.atom if neg else lit
    if not isinstance(a, Atom) or a.pred not in TYPE_TESTS or len(a.args) != 1:
        return lit
    x = a.args[0]
    ty = Expr("typeof", (x, x))
    op, code = TYPE_TESTS[a.pred]
    if op == "number":                       # integer or float: typeof(X) mod 3 = 0
        return Cmp("!=" if neg else "=", Expr("mod", (ty, Const(3))), Const(0))
    if neg:
        op = "!=" if op == "=" else "="
    return Cmp(op, ty, Const(code))


# ----------------------------------------------------------------------------- parser
_BINARY = {"+": "+", "-": "-", "*": "*", "/": "/", "div": "div", "mod": "mod", "//": "//", "rem": "rem",
           "\\/": "or", "/\\": "and", "\\": "andn"}
# comparisons of terms (structural: = unifies), of numbers (both sides evaluated), of sets
_TERM_CMP = {"=": "=", "\\=": "!=", "!=": "!=", "==": "=", "\\==": "!=",
             "@<": "@<", "@>": "@>", "@=<": "@<=", "@>=": "@>="}   # (@: the standard order of terms)
_ARITH_CMP = {"<": "<", ">": ">", "=<": "<=", "<=": "<=", ">=": ">=",
              "#=": "=", "#\\=": "!=", "#<": "<", "#>": ">", "#=<": "<=", "#>=": ">="}
_SET_CMP = ("in", "notin", "subset")
# libraries whose (pure) predicates pdl has built in: :- use_module(library(L)) is accepted
PURE_LIBRARIES = {"lists", "apply", "aggregate", "pairs", "clpfd", "apply_macros", "strings", "tabling",
                  "error", "ordsets"}


def _lib_name(t) -> str:
    """lists, or dcg/basics: a library's name as written in library(...)."""
    if isinstance(t, RComp) and t.name == "/" and len(t.args) == 2:
        return f"{_lib_name(t.args[0])}/{_lib_name(t.args[1])}"
    return t.name if isinstance(t, RAtom) else str(t)


_APPLY = {("maplist", n) for n in range(2, 8)} | {("foldl", n) for n in range(4, 8)} | \
    {("include", 3), ("exclude", 3)}
_COLLECT = {("findall", 3), ("aggregate_all", 3), ("bagof", 3), ("setof", 3)}
_CMP = {**_TERM_CMP, **_ARITH_CMP, "=:=": "=", "=\\=": "!=", "is": "=", **{c: c for c in _SET_CMP}}
_IMPURE = {"random", "random_float", "cputime", "realtime", "e_random"}
_NEG_CMP = {"=": "!=", "!=": "=", "<": ">=", ">=": "<", ">": "<=", "<=": ">",
            "@<": "@>=", "@>=": "@<", "@>": "@<=", "@<=": "@>"}
_CONTROL = {",", ";", "->", "*->", ":-", "|", "!"}
# The lines of a data file: ground facts, their arguments numbers, atoms (plain, or quoted with
# no escape but \' and \\), double-quoted strings (no escape) and compounds of those (cmp(big),
# pair(about_w, num(2))); several facts may share a line.
_SIMPLE_ = (r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|[a-z][A-Za-z0-9_]*(?!\()|'(?:[^'\\\n]|\\['\\])*'|"
            + r'"[^"\\\n]*"')
_FACT_LINES = re.compile(r"^[a-z][A-Za-z0-9_]*\([^\n]*\)\.[ \t]*(?:%[^\n]*)?$", re.M)
_LEX = re.compile(r"[ \t]*(?:([a-z][A-Za-z0-9_]*)\(|(" + _SIMPLE_ + r")|([),])|(\.)(?=[ \t%]|$)|(%.*))")


def _numeric_facts(text: str):
    """The lines that are ground facts alone - name(A1, ..., Ak). at the line's start, after a
    finished clause, the arguments numbers, atoms and strings (_ARG_), one fact or several - as
    rules, read without the general reader (they are the bulk of a data file: llm_weights.lp's
    260,000 weights, a character's memory vectors), and the text without them (blank lines in
    their place: line numbers stay). Values as the reader reads them: 2 an integer, 2.0 a float,
    'a b' the atom, "a b" a string (unless the program sets the flag double_quotes: then the
    reader reads those lines)."""
    atoms, lines, rest = _numeric_atoms(text)
    return [Rule(a, [], line=n) for a, n in zip(atoms, lines)], rest


def _finished(gap: str, boundary: bool) -> bool:
    """After the text gap (whole lines), does a clause start (boundary: before it, one did)?"""
    for line in gap.split("\n"):
        s = line.strip()
        if not s or s[0] == "%":
            continue
        if not any(q in s for q in "'\"`") and "%" in s:   # (a comment after the clause)
            s = s[:s.index("%")].rstrip()
        boundary = s.endswith(".") and not s.endswith("0'.")
    return boundary


@functools.lru_cache(maxsize=4)
def _numeric_atoms(text: str):
    """(_numeric_facts: the facts' atoms - frozen, shared by the callers of one text - and the
    rest of the text)"""
    atoms, lines, pieces, at, boundary, line = [], [], [], 0, True, 1
    quotes = "double_quotes" in text   # (the flag may be set: strings are left to the reader)
    for m in _FACT_LINES.finditer(text):
        gap = text[at:m.start()]
        line += gap.count("\n")
        boundary = boundary if not gap.strip() else _finished(gap, boundary)
        if not boundary:
            continue
        found = _ground_facts(m.group(0))
        if found and quotes and '"' in m.group(0):
            found = None
        if not found:
            boundary = True   # (facts all the same: read by the reader, they end with '.')
            continue
        atoms += found
        lines += [line] * len(found)
        pieces.append(gap)
        at = m.end()
    pieces.append(text[at:])
    return atoms, lines, "".join(pieces)


def _plain_facts_apart(text: str) -> bool:
    """May _numeric_facts take a text's numeric facts out (a large text, no block comment and
    no operator defined: a line is then a clause's start or a fact's as it reads)?"""
    return len(text) > 1 << 16 and "/*" not in text and not _OP_CALL.search(text)


_OP_CALL = re.compile(r"(?<![A-Za-z0-9_])op\(")
_QUOTED = re.compile(r"'(?:[^'\\\n]|\\.)*'|" + r'"(?:[^"\\\n]|\\.)*"')


def _ground_value(x: str):
    """(_numeric_atoms: a simple argument's value: a number, an atom (str) or a String; None: an
    integer too large, left to the reader)"""
    c = x[0]
    if c == "'":
        return re.sub(r"\\(.)", r"\1", x[1:-1]) if "\\" in x else x[1:-1]
    if c == '"':
        return String(x[1:-1])
    if c.isalpha():
        return x
    if "." in x or "e" in x or "E" in x:
        return float(x) + 0.0   # (-0.0 as the reader reads it: 0.0)
    n = int(x)
    return n if -(1 << 61) <= n < 1 << 61 else None


def _ground_facts(line: str):
    """(_numeric_atoms: the facts of a line of ground facts, as atoms; None: the line is left to
    the reader - anything else in it, or an integer too large)"""
    toks, at, n = [], 0, len(line)
    while at < n:
        m = _LEX.match(line, at)
        if m is None:
            if line[at:].strip():
                return None
            break
        if m.lastindex != 5:   # (a comment ends the line)
            toks.append((m.lastindex, m.group(m.lastindex)))
        at = m.end()
    facts, i = [], 0

    def term(i):   # (a term from token i: its value, and the next token)
        kind, x = toks[i]
        if kind == 2:
            return _ground_value(x), i + 1
        if kind != 1:
            return None, i
        args, i = [], i + 1
        while True:
            v, i = term(i) if i < len(toks) else (None, i)
            if v is None:
                return None, i
            args.append(v)
            if i < len(toks) and toks[i] == (3, ","):
                i += 1
                continue
            if i < len(toks) and toks[i] == (3, ")"):
                return Compound(x, tuple(args)), i + 1
            return None, i
    try:
        while i < len(toks):
            if toks[i][0] != 1:
                return None
            head, i = term(i)
            if head is None or i >= len(toks) or toks[i][0] != 4:
                return None
            facts.append(Atom(head.functor, tuple(Const(a) for a in head.args)))
            i += 1
    except RecursionError:
        return None
    return facts


def _unquoted(text: str) -> str:
    """The text without its quoted atoms and strings (a '{' in "Hello, {pname}" is no
    constraint); as it is when it has character codes (0'c), which a quote would misread."""
    return text if _CHAR_CODE.search(text) else _QUOTED.sub("''", text)


_CHAR_CODE = re.compile(r"(?<![A-Za-z0-9_'])0'")


def _negate_cmp(c):
    """\\+ of a comparison: the opposite comparison (all values are ground)."""
    return Cmp(_NEG_CMP[c.op], c.left, c.right)


def _rvars_ordered(t) -> list:
    """The variable names of a reader term, in order of first appearance."""
    out = []
    def go(x):
        if isinstance(x, RVar):
            if x.name != "_" and x.name not in out:
                out.append(x.name)
        elif isinstance(x, RComp):
            for y in x.args:
                go(y)
    go(t)
    return out


def _rename_vars(t, names: dict):
    """A read term with its variables renamed by names."""
    if isinstance(t, RVar):
        return RVar(names.get(t.name, t.name))
    if isinstance(t, RComp) and t.args:
        return RComp(t.name, tuple(_rename_vars(a, names) for a in t.args), t.split, op=t.op)
    return t


def _rvars(t) -> set:
    """The named variables of a read term."""
    out, stack = set(), [t]
    while stack:
        x = stack.pop()
        if isinstance(x, RVar):
            if x.name != "_":
                out.add(x.name)
        elif isinstance(x, RComp):
            stack.extend(x.args)
    return out


_CLP_CMP = ("#=", "#\\=", "#<", "#>", "#=<", "#>=")

# Constraint syntax families: the forms of body goals that are constraints. A constraint
# domain (pdl/clp.py: Domain.syntax) names the families it reads, so a new kind of constraint
# (clp(Q) over rationals, say) is a family here and a domain there.
#   clpfd    X #= Y + 1, X #< 3 ...     SWI-Prolog's library(clpfd), with its meaning: an
#                                        equation from bound values binds (X #= 0 binds X)
#   linear   {X + Y =:= 10, X >= 0}     library(clpq) / clpr's braces with Prolog's comparisons:
#                                        a variable inside is constrained unless an atom binds it
CONSTRAINT_FAMILIES = {
    "clpfd": {"binds": True, "example": "X #>= 2", "library": "clpfd"},
    "linear": {"binds": False, "example": "{X - Y =< 3}", "library": "clpq"},
}
_LINEAR_OPS = {"=": "#=", "=:=": "#=", "=\\=": "#\\=", "\\=": "#\\=", "!=": "#\\=", "<": "#<", ">": "#>",
               "=<": "#=<", "<=": "#=<", ">=": "#>="}


def constraint_family(g) -> str | None:
    """The constraint family of a body goal (CONSTRAINT_FAMILIES), or None."""
    if isinstance(g, RComp) and len(g.args) == 2 and g.name in _CLP_CMP:
        return "clpfd"
    if isinstance(g, RComp) and g.name == "{}" and len(g.args) == 1:
        return "linear"
    return None


def constraint_goals(g) -> list:
    """The comparisons of a constraint goal, as clpfd ones ({X >= 2, Y =:= X + 1} gives
    X #>= 2, Y #= X + 1: pdl evaluates every family's comparisons alike, in the domain)."""
    if constraint_family(g) == "clpfd":
        return [g]
    out, stack = [], [g.args[0]]
    while stack:
        x = stack.pop()
        if isinstance(x, RComp) and x.name == "," and len(x.args) == 2:
            stack += [x.args[1], x.args[0]]
        elif isinstance(x, RComp) and len(x.args) == 2 and x.name in _LINEAR_OPS:
            out.append(RComp(_LINEAR_OPS[x.name], x.args, op=True))
        else:
            raise ParseError(f"{{...}} holds linear constraints: comparisons (=:=, =\\=, <, =<, >, >=) "
                             f"joined by ',', not {x}")
    return out


def _goal_leaves(g, neg=False) -> list:
    """The leaf goals of a body (through , ; -> \\+), each with whether it is negated."""
    out, stack = [], [(g, neg)]
    while stack:
        x, n = stack.pop()
        if isinstance(x, RComp) and x.name in (",", ";", "->", "*->") and len(x.args) == 2:
            stack += [(x.args[1], n), (x.args[0], n)]
        elif isinstance(x, RComp) and x.name in ("\\+", "not") and len(x.args) == 1:
            stack.append((x.args[0], True))
        else:
            out.append((x, n))
    return out


def _lit_vars(l) -> set:
    if isinstance(l, (Call, Collect)):
        return _vars(l.args)
    if isinstance(l, Cmp):
        return term_vars(l.left) | term_vars(l.right)
    a = l.atom if isinstance(l, Neg) else l
    return _vars(a.args)


def _split_at(t, op: str, reader):
    """t read as A op B, though op bound less tightly than the operators around it: the term
    left of op and the term right of it (re-associating the operators on the way), or None.
    sum(1 : X > 0) reads as sum((1 : X) > 0); {0..N - 1} reads as {(0..N) - 1}."""
    if not isinstance(t, RComp):
        return None
    if t.name == op and len(t.args) == 2:
        return t.args
    ops = reader.ops if reader is not None else Ops()
    if len(t.args) == 2 and t.name in ops.infix:
        sp = _split_at(t.args[0], op, reader)
        if sp is not None:
            return sp[0], RComp(t.name, (sp[1], t.args[1]), op=True)
        sp = _split_at(t.args[1], op, reader)
        if sp is not None:
            return RComp(t.name, (t.args[0], sp[0]), op=True), sp[1]
    if len(t.args) == 1 and t.name in ops.prefix:
        sp = _split_at(t.args[0], op, reader)
        if sp is not None:
            return RComp(t.name, (sp[0],), op=True), sp[1]
    return None


def _split_colon(t, reader):
    return _split_at(t, ":", reader)


class _Parser:
    """Clauses read by pdl/reader.py, translated into rules. Also post-processes rules built
    without text (finish_rule, used by pdl/structured.py)."""

    def __init__(self, text: str, conditional: bool = False, ops: Ops | None = None):
        self.text = text
        self.ops = ops
        self.reader: Reader | None = None
        self.line = 1                   # the line of the clause being translated
        self.anon = 0                   # counter for fresh variable names
        self.conditional = conditional  # accept rules safe only for calls binding head arguments
        self.extra: list[Rule] = []     # auxiliary rules (body aggregates, negated goals)
        self.naux = 0                   # counter for auxiliary predicate names
        self.dynamic: set = set()       # predicates declared dynamic (name, arity)
        self.externals: dict = {}       # :- external p(+, -float): (name, arity) -> (+ positions, float positions)
        self.tabled: dict = {}          # (name, arity) -> (position, min | max | sum): :- table
        self.constrained: dict = {}     # (name, arity) -> where its constrained arguments start
        self.declared: dict = {}        # (name, arity) -> constrained positions: :- constrained(p(_, #))
        self.syntax: set = set()        # constraint families the program constrains with (CONSTRAINT_FAMILIES)
        self._apply_aux: dict = {}      # (maplist | foldl | .., closure, k, n) -> its auxiliary predicate
        self.gradients: list = []       # :- gradient(Obj/N, Param/M, Grad/M) (pdl/autodiff.py)

    def error(self, msg: str):
        raise ParseError(f"line {self.line}: {msg}")

    def program(self) -> Program:
        # clpfd comparisons (#>=, ...) may make arguments constrained (_infer_constrained):
        # then every clause is read first (directives run as they come), and translated after
        bare = _unquoted(self.text)
        constraints = re.search(r"#(=|\\=|<|>)|:-\s*constrained\b", bare) or "{" in bare
        text, rules = self.text, []
        if _plain_facts_apart(text) and not constraints:
            rules, text = _numeric_facts(text)   # (facts of numbers: read directly)
        self.reader = Reader(text, copy.deepcopy(self.ops) if self.ops is not None else None,
                             double_quotes="string")
        held = [] if constraints or ";" in text else None
        while True:
            try:
                c = self.reader.read_clause()
            except ReadError as e:
                raise ParseError(str(e)) from None
            if c is None:
                break
            t, self.line = c
            if held is None or isinstance(t, RComp) and t.name == ":-" and len(t.args) == 1:
                rules += self.clause(t)
            else:
                held.append((self._dcg_rule(t) if isinstance(t, RComp) and t.name == "-->" and len(t.args) == 2
                             else t, self.line))
        if held:
            self.constrained = self._infer_constrained(held)
            for t, self.line in held:
                rules += self.clause(self._constrain_clause(t) if self.constrained else t)
        rules = self._apply_table_modes(rules)
        if self.gradients:   # (the backward pass: rules derived from the forward ones)
            from .autodiff import derive
            for r in derive(rules, self.gradients):
                _check_rule(r, self.line, self.conditional)
                rules.append(r)
        prog = resolve_builtins(Program(rules, frozenset(self.dynamic)), getattr(self, "defined", ()),
                                conditional=self.conditional, externals=self.externals)
        prog.syntax = frozenset(self.syntax)
        return prog

    # ---------------------------------------------------------------- inferred constrained arguments
    def _infer_constrained(self, clauses) -> dict:
        """The constrained arguments of each predicate. A variable of a clause is constrained
        when a constraint goal (CONSTRAINT_FAMILIES: clpfd's X #>= 2, a linear {X >= 2}) or a
        constrained argument of an atom relates it, and no atom's ground argument (nor an
        equation from ground values, outside braces) binds it; a head argument that is a
        constrained variable makes that argument of its predicate constrained (to a
        fixpoint). start(job, T) :- T #>= 2, T #=< 5. is SWI's meaning too: T in 2..5. Explicit
        p(k ; X) atoms and :- constrained declarations say it themselves. The constrained
        arguments of a predicate must come last (before a tabled min/max/sum argument).
        Records in self.syntax the families that constrain some variable."""
        from .builtins import BUILTINS
        parts = []
        for t, line in clauses:
            head, body = (t.args if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 2 else (t, None))
            parts.append((head, _goal_leaves(body) if body is not None else [], line))
        def agg_last(h):   # (a weighted head: its last argument is the value, after the constrained ones)
            return isinstance(h, RComp) and isinstance(h.args[-1], RComp) and h.args[-1].name in ("min", "max", "sum") \
                and len(h.args[-1].args) == 1 and isinstance(h.args[-1].args[0], RVar)
        valued = {(h.name, len(h.args)) for h, _, _ in parts if agg_last(h)} | \
            {k for k, (i, _) in self.tabled.items() if i == k[1] - 1}
        cons: dict = {k: set(v) for k, v in self.declared.items() if v}
        for head, leaves, _ in parts:   # explicit ';'
            for a, _neg in [(head, False)] + leaves:
                if isinstance(a, RComp) and a.split is not None:
                    n = len(a.args) - ((a.name, len(a.args)) in valued)
                    cons.setdefault((a.name, len(a.args)), set()).update(range(a.split, n))
        defined = {(h.name, len(h.args)) if isinstance(h, RComp) else (getattr(h, "name", None), 0)
                   for h, _, _ in parts}
        def analyse(head, leaves):
            """(ground variables, constrained ones, [(family, goal variables)]) of a clause."""
            ground, clp, eqs, uses = set(), set(), [], []
            for g, neg in leaves:
                if neg or not isinstance(g, RComp):
                    continue
                key = (g.name, len(g.args))
                fam = constraint_family(g)
                if fam is not None:
                    goals = constraint_goals(g)
                    vs = set().union(*(_rvars(x) for x in goals))
                    clp |= vs
                    uses.append((fam, vs))
                    eqs += [(x, CONSTRAINT_FAMILIES[fam]["binds"]) for x in goals]
                elif len(g.args) == 2 and g.name in _CMP:
                    eqs.append((g, True))
                elif g.name in _CONTROL:
                    continue
                else:
                    cp = cons.get(key, set()) if key in defined or key not in BUILTINS else set()
                    val = len(g.args) - 1 if key in valued else None
                    for i, a in enumerate(g.args):
                        (clp if i in cp or g.split is not None and i >= g.split and i != val
                         else ground).update(_rvars(a))
            for i in cons.get((head.name, len(head.args)), ()):
                clp |= _rvars(head.args[i])
            grew = True
            while grew:   # equations from ground values bind; relations with constrained ones constrain
                grew = False
                for g, binds_ in eqs:
                    l, r = _rvars(g.args[0]) - ground, _rvars(g.args[1]) - ground
                    if binds_ and g.name in ("=", "is", "#=", "=:=") and (not l and len(r) == 1 or not r and len(l) == 1):
                        ground |= l | r
                        grew = True
                    elif (l | r) & clp and (l | r) - clp:
                        clp |= l | r
                        grew = True
            return ground, clp, uses

        changed = True
        while changed:
            changed = False
            for head, leaves, _ in parts:
                if not isinstance(head, RComp):
                    continue
                ground, clp, _uses = analyse(head, leaves)
                hk = (head.name, len(head.args))
                moded = self.tabled.get(hk, (None,))[0]   # (an aggregated argument is a value)
                for i, a in enumerate(head.args):
                    if hk in self.declared:
                        break   # (declared: as it says)
                    if i != moded and isinstance(a, RVar) and a.name in clp - ground and i not in cons.get(hk, ()):
                        cons.setdefault(hk, set()).add(i)
                        changed = True
        self.inferred = cons   # (all positions: constrained_query_vars reads a query's)
        for head, leaves, _ in parts:   # the families that constrain something
            if any(isinstance(g, RComp) and g.split is not None for g in [head] + [x for x, _ in leaves]):
                continue   # (the explicit p(k ; X) form says what is constrained: any comparisons)
            if isinstance(head, RComp):
                ground, clp, uses = analyse(head, leaves)
                self.syntax |= {fam for fam, vs in uses if vs & (clp - ground)}
        out = {}
        for (name, n), pos in cons.items():
            if name in getattr(self, "relaxed", ()):
                continue
            k = len(pos)
            mode = self.tabled.get((name, n))
            last = n - 1 if (name, n) in valued else n   # (a weighted value after them)
            if pos != set(range(last - k, last)):
                self.error(f"the constrained arguments of {name}/{n} (positions {', '.join(str(i + 1) for i in sorted(pos))}, "
                           f"related by clpfd comparisons) must be its last arguments")
            out[(name, n)] = last - k
        return out

    def _constrain_clause(self, t):
        """A clause with the inferred ';' on the atoms of constrained predicates; a constant (or
        a term) in a constrained argument becomes a variable equal to it."""
        def fix(a):
            if not isinstance(a, RComp) or a.split is not None:
                return a, []
            k = self.constrained.get((a.name, len(a.args)))
            if k is None:
                return a, []
            args, eqs = list(a.args), []
            for i in range(k, len(args)):
                if not isinstance(args[i], RVar) or args[i].name == "_":
                    if args[i] == RVar("_"):
                        continue
                    v = self._dcg_var()
                    eqs.append(RComp("#=", (v, args[i]), op=True))
                    args[i] = v
            return RComp(a.name, tuple(args), k), eqs

        def conj(goals):
            out = goals[-1]
            for g in reversed(goals[:-1]):
                out = RComp(",", (g, out), op=True)
            return out

        def walk(g):
            if isinstance(g, RComp) and g.name in (",", ";", "->", "*->") and len(g.args) == 2:
                return RComp(g.name, (walk(g.args[0]), walk(g.args[1])), op=True)
            if isinstance(g, RComp) and g.name in ("\\+", "not") and len(g.args) == 1:
                return RComp(g.name, (walk(g.args[0]),), op=True)
            a, eqs = fix(g)
            return conj([a] + eqs) if eqs else a
        head, body = (t.args if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 2 else (t, None))
        h, eqs = fix(head)
        if body is None and not eqs and h is head:
            return t
        body = walk(body) if body is not None else None
        goals = ([body] if body is not None else []) + eqs
        return RComp(":-", (h, conj(goals)), op=True) if goals else h

    # ---------------------------------------------------------------- clauses
    def clause(self, t) -> list[Rule]:
        """The rules of a clause read (several when its body has disjunctions), with their
        auxiliary rules; a directive gives none."""
        if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 1:
            self.directive(t.args[0])
            return []
        if isinstance(t, RComp) and t.name == "?-" and len(t.args) == 1:
            self.error("a query in a program: write it as a comment, % ?- Goal.")
        if isinstance(t, RComp) and t.name == "-->" and len(t.args) == 2:
            return self.clause(self._dcg_rule(t))
        if isinstance(t, RComp) and t.split is None and t.name not in _CONTROL and t.name not in ("[|]", "{}") \
                and t.args and all(type(a) is RAtom and a.name != "{}" or type(a) is RNum and (
                    type(a.value) is int and -(1 << 61) <= a.value < 1 << 61 or type(a.value) is float) for a in t.args):
            # a fact of constants (the bulk of data files): no rule machinery
            return [Rule(Atom(t.name, tuple(Const(a.name) if type(a) is RAtom else Const(a.value + 0.0)
                                            if type(a.value) is float else Const(a.value) for a in t.args)), [],
                         line=self.line)]
        head_t, body_t = (t.args if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 2
                          else (t, None))
        out = []
        for goals in (self.alternatives(body_t) if body_t is not None else [[]]):
            head = self.atom(head_t, head=True)
            body = self.body(goals, head_t)
            out.append(self.finish_rule(head, body, self.line))
            out += self.extra
            self.extra = []
        return out

    def directive(self, d):
        name = d.name if isinstance(d, (RAtom, RComp)) else None
        args = d.args if isinstance(d, RComp) else ()
        if name == "op" and len(args) == 3:
            p, kind, names = args
            if not isinstance(p, RNum) or not isinstance(p.value, int) or not isinstance(kind, RAtom):
                self.error("op(Priority, Type, Name) expected")
            for n in self._items(names):
                if not isinstance(n, RAtom):
                    self.error(f"op/3: an operator name must be an atom: {n}")
                try:
                    self.reader.ops.add(p.value, kind.name, n.name)
                except ReadError as e:
                    self.error(str(e))
            return
        if name == "set_prolog_flag" and len(args) == 2:
            flag, val = args
            if flag == RAtom("double_quotes") and isinstance(val, RAtom) and \
                    val.name in ("codes", "chars", "atom", "string"):
                self.reader.double_quotes = val.name
                return
            self.error(f"set_prolog_flag/2: unsupported flag or value in a program: {flag}, {val}")
        if name in ("dynamic", "discontiguous", "multifile", "table", "public") and len(args) == 1:
            for pi in self._items(args[0]):
                if name == "table" and isinstance(pi, RComp) and pi.name == ":" and len(pi.args) == 2:
                    pi = pi.args[1]   # (Module:Spec: one name space)
                if name == "table" and isinstance(pi, RComp) and pi.args and pi.name not in ("/", "//"):
                    self._table_modes(pi)
                    continue
                if not (isinstance(pi, RComp) and pi.name in ("/", "//") and len(pi.args) == 2
                        and isinstance(pi.args[0], RAtom) and isinstance(pi.args[1], RNum)):
                    self.error(f"{name}: a predicate indicator Name/Arity expected, got {pi}")
                if name == "dynamic":
                    self.dynamic.add((pi.args[0].name, pi.args[1].value))
            return   # (every predicate is tabled; clause order never matters)
        if name == "module" and len(args) == 2:
            return   # (one name space)
        if name == "external" and len(args) == 1:
            # :- external chat(+, -): chat/2 is computed by Python (pdl/external.py), its first
            # argument bound when it is called, its second what it gives; an argument may name
            # its type (+int, -float, -atom, ...): a float one is stored as a float
            plus, fl = set(), set()
            for spec in self._items(args[0]):
                ok = isinstance(spec, RComp) and spec.args and spec != RNIL and spec.name not in ("/", "[|]")
                plus, fl = set(), set()
                for i, a in enumerate(spec.args if ok else ()):
                    if a in (RAtom("+"), RAtom("-")):
                        sign, ty = a.name, None
                    elif isinstance(a, RComp) and a.name in ("+", "-") and len(a.args) == 1 and \
                            isinstance(a.args[0], RAtom) and a.args[0].name in EXTERNAL_TYPES:
                        sign, ty = a.name, a.args[0].name
                    else:
                        ok = False
                        break
                    if sign == "+":
                        plus.add(i)
                    if ty == "float":
                        fl.add(i)
                if not ok:
                    self.error(f"external: a predicate with + (bound) or - (given) for each argument, each "
                               f"maybe with a type ({', '.join(EXTERNAL_TYPES)}), expected, got {spec}")
                self.externals[(spec.name, len(spec.args))] = (frozenset(plus), frozenset(fl))
            return
        if name in ("include", "ensure_loaded", "const", "show", "domain", "use_python"):
            self.error(f":- {name}(...) is handled when files are read (pdl/program.py), "
                       "not in a program text given directly")
        if name == "constrained" and len(args) == 1:
            # :- constrained(p(_, #, #)): p's arguments marked # are constrained, whatever
            # its clauses' clpfd comparisons would make of them (X #= 0 binds X, for one)
            for spec in self._items(args[0]):
                if not (isinstance(spec, RComp) and spec.args and spec != RNIL):
                    self.error(f"constrained/1: a predicate with # for each constrained argument expected, got {spec}")
                pos = {i for i, a in enumerate(spec.args) if a == RAtom("#")}
                self.declared[(spec.name, len(spec.args))] = pos
            return
        if name == "gradient" and len(args) == 3:
            # :- gradient(loss/1, w/4, gw/4): gw, the derivative of loss by each value of w
            # (its last argument), from rules derived by pdl/autodiff.py
            pis = []
            for pi in args:
                if not (isinstance(pi, RComp) and pi.name == "/" and len(pi.args) == 2
                        and isinstance(pi.args[0], RAtom) and isinstance(pi.args[1], RNum)):
                    self.error(f"gradient/3: Objective/Arity, Parameter/Arity, Gradient/Arity expected, got {pi}")
                pis.append((pi.args[0].name, pi.args[1].value))
            (o, on), (p, pn), (g, gn) = pis
            if gn != pn:
                self.error(f"gradient/3: {g}/{gn} must have {p}'s arity, {pn}")
            self.gradients.append((o, on, p, pn, g))
            return
        if name in ("use_module", "autoload") and len(args) in (1, 2):
            lib = args[0]
            if isinstance(lib, RComp) and lib.name == "library" and len(lib.args) == 1:
                lname = _lib_name(lib.args[0])
                if lname in PURE_LIBRARIES:
                    return   # (their pure predicates are built in: pdl/builtins.py, findall & co)
                self.error(f"library({lname}) is not available in pdl (available: "
                           f"{', '.join(sorted(PURE_LIBRARIES))}); pdl programs are pure")
            self.error(f":- {name}({lib}): pdl has one name space: load a program file with "
                       f":- ensure_loaded({lib}).")
        if name in ("initialization", "use_module", "load_files", "consult"):
            self.error(f":- {name}(...) is not supported in pdl programs")
        self.error(f"unknown directive {name or d}")

    # ---------------------------------------------------------------- library(apply)
    def _apply_call(self, t):
        """maplist/2..7, foldl/4..7, include/3, exclude/3 with a closure known when the program
        is read: a call of an auxiliary recursive predicate over the lists (as SWI-Prolog's
        apply_macros expands them), whose first arguments are the closure's own. Like any
        list recursion it runs on demand: the call binds the input lists."""
        g = t.args[0]
        while isinstance(g, RComp) and g.name == ":" and len(g.args) == 2:
            g = g.args[1]
        if isinstance(g, RAtom):
            name, cargs = g.name, ()
        elif isinstance(g, RComp) and g != RNIL and g.name not in ("[|]", "/", ">>"):
            name, cargs = g.name, g.args
        else:
            self.error(f"{t.name}/{len(t.args)}: the closure must be known when the program is read "
                       f"(a predicate name, possibly with arguments), got {g}")
        kind, lists = t.name, t.args[1:]
        key = (kind, name, len(cargs), len(lists))
        aux = self._apply_aux.get(key)
        if aux is None:
            aux = self._apply_aux[key] = f"{kind}__{name}{self.naux}"
            self.naux += 1
            self._apply_rules(aux, kind, name, len(cargs), len(lists))
        return RComp(aux, tuple(cargs) + tuple(lists))

    def _apply_rules(self, aux, kind, name, k, n):
        e = tuple(RVar(f"_E{i}") for i in range(k))
        x = [RVar(f"_X{i}") for i in range(n)]
        tl = [RVar(f"_L{i}") for i in range(n)]

        def cons(h, tail):
            return RComp("[|]", (h, tail))

        def call(*args):
            return RComp(name, e + tuple(args))
        rec = RComp(aux, e + tuple(cons(a, b) for a, b in zip(x, tl)))
        if kind == "maplist":
            clauses = [RComp(aux, e + (RNIL,) * n),
                       RComp(":-", (rec, RComp(",", (call(*x), RComp(aux, e + tuple(tl)))))) ]
        elif kind == "foldl":   # foldl(G, L1, .., Lm, V0, V)
            m = n - 2
            v0, v1, v = RVar("_V0"), RVar("_V1"), RVar("_V")
            clauses = [RComp(aux, e + (RNIL,) * m + (v, v)),
                       RComp(":-", (RComp(aux, e + tuple(cons(a, b) for a, b in zip(x[:m], tl[:m])) + (v0, v)),
                                    RComp(",", (call(*x[:m], v0, v1), RComp(aux, e + tuple(tl[:m]) + (v1, v))))))]
        else:                   # include / exclude: (G, List, Kept)
            h, rest, kept = x[0], tl[0], RVar("_R")
            keep = RComp(aux, e + (cons(h, rest), cons(h, kept)))
            drop = RComp(aux, e + (cons(h, rest), kept))
            test, neg = call(h), RComp("\\+", (call(h),))
            yes, no = (test, neg) if kind == "include" else (neg, test)
            clauses = [RComp(aux, e + (RNIL, RNIL)),
                       RComp(":-", (keep, RComp(",", (yes, RComp(aux, e + (rest, kept)))))),
                       RComp(":-", (drop, RComp(",", (no, RComp(aux, e + (rest, kept))))))]
        saved = self.extra
        self.extra = []
        made = []
        for c in clauses:
            made += self.clause(c)
        self.extra = saved + made

    # ---------------------------------------------------------------- grammar rules (DCGs)
    def _dcg_var(self) -> RVar:
        self.anon += 1
        return RVar(f"_S{self.anon}")

    def _dcg_rule(self, t):
        """Head --> Body as SWI-Prolog translates it: Head(S0, S) :- Body over the list
        difference S0 - S. Pure grammar bodies only: terminals ([a], "ab": codes), nonterminals,
        {Goal}, ',', ';', \\+, call//N and []; no pushback, no ! or ->. The rules are
        evaluated on demand: phrase(G, List) binds the list."""
        head, body = t.args
        if isinstance(head, RComp) and head.name == "," and len(head.args) == 2:
            self.error("pushback in a grammar rule (Head, List --> Body) is not supported")
        s0, s = self._dcg_var(), self._dcg_var()
        return RComp(":-", (self._dcg_nt(head, s0, s, "head"), self._dcg_body(body, s0, s)), op=True)

    def _dcg_nt(self, t, s0, s, what="body"):
        if isinstance(t, RVar):
            self.error("a variable as a grammar body (phrase/2 of an unknown nonterminal) is not supported")
        if isinstance(t, RAtom):
            return RComp(t.name, (s0, s))
        if isinstance(t, RComp) and t != RNIL and t.name not in ("[|]",):
            return RComp(t.name, t.args + (s0, s))
        self.error(f"not a nonterminal in a grammar rule {what}: {t}")

    def _dcg_body(self, b, s0, s):
        def eq(x, y):
            return RComp("=", (x, y), op=True)
        if isinstance(b, RComp) and len(b.args) == 2 and b.name == ",":
            mid = self._dcg_var()
            return RComp(",", (self._dcg_body(b.args[0], s0, mid), self._dcg_body(b.args[1], mid, s)), op=True)
        if isinstance(b, RComp) and len(b.args) == 2 and b.name in (";", "|"):
            return RComp(";", (self._dcg_body(b.args[0], s0, s), self._dcg_body(b.args[1], s0, s)), op=True)
        if isinstance(b, RComp) and b.name in ("->", "*->") or b == RAtom("!"):
            self.error(f"'{b.name}' in a grammar rule is not supported")
        if isinstance(b, RComp) and b.name in ("\\+", "not") and len(b.args) == 1:
            inner = RComp(",", (self._dcg_body(b.args[0], s0, self._dcg_var()), RAtom("true")), op=True)
            return RComp(",", (RComp("\\+", (inner,), op=True), eq(s0, s)), op=True)
        if isinstance(b, RComp) and b.name == "{}" and len(b.args) == 1:
            return RComp(",", (b.args[0], eq(s0, s)), op=True)
        if b == RNIL:
            return eq(s0, s)
        if isinstance(b, RStr):     # (a string in a grammar body: its codes, as in SWI-Prolog)
            b = rlist([RNum(ord(c)) for c in b.text])
        if isinstance(b, RComp) and b.name == "[|]" and len(b.args) == 2:
            items, tail = [], b
            while isinstance(tail, RComp) and tail.name == "[|]" and len(tail.args) == 2:
                items.append(tail.args[0])
                tail = tail.args[1]
            if tail != RNIL:
                self.error(f"a terminal list must be proper: {b}")
            return eq(s0, rlist(items, s))
        if isinstance(b, RComp) and b.name == "call" and b.args:
            return RComp("call", b.args + (s0, s))
        if b == RAtom("true"):
            return eq(s0, s)
        return self._dcg_nt(b, s0, s)

    def _table_modes(self, spec):
        """:- table p(_, _, min): SWI-Prolog's mode-directed tabling. An argument moded min,
        max or sum is the predicate's aggregated argument (as min(V) in its heads: the best
        value per binding of the others, or the sum over derivations); _ and index arguments
        are its keys."""
        moded = []
        for i, m in enumerate(spec.args):
            if isinstance(m, RVar) or m == RAtom("index"):
                continue
            if isinstance(m, RAtom) and m.name in ("min", "max", "sum"):
                moded.append((i, m.name))
            elif isinstance(m, RAtom) and m.name in ("first", "last", "-"):
                self.error(f":- table {spec}: mode {m.name} keeps an answer by its order: not supported "
                           f"(answers have no order)")
            else:
                self.error(f":- table {spec}: mode {m} is not supported (supported: _, index, min, max, sum)")
        if len(moded) > 1:
            self.error(f":- table {spec}: at most one min, max or sum argument")
        key = (spec.name, len(spec.args))
        if moded and self.tabled.get(key, moded[0]) != moded[0]:
            self.error(f":- table {spec}: {spec.name}/{len(spec.args)} is tabled with another mode")
        if moded:
            self.tabled[key] = moded[0]

    def _apply_table_modes(self, rules: list) -> list:
        """Rules of predicates tabled with a mode: the moded head argument aggregated (a fact's
        value moves into its body: a fact has no aggregate)."""
        if not self.tabled:
            return rules
        out = []
        for r in rules:
            mode = self.tabled.get((r.head.pred, len(r.head.args)))
            if mode is None:
                out.append(r)
                continue
            i, op = mode
            args, body = list(r.head.args), list(r.body)
            t = args[i]
            if isinstance(t, Agg):
                if t.op != op:
                    raise ParseError(f"near line {self.line}: {r.head.pred} is tabled with {op}, "
                                     f"but its rule {r} has {t.op}")
                out.append(r)
                continue
            if not isinstance(t, Var) or sum(t.name in term_vars(a) for a in args) > 1:
                v = self._fresh()
                body.append(Cmp("=", v, t))
                t = v
            args[i] = Agg(op, t)
            rule = Rule(Atom(r.head.pred, tuple(args), r.head.split), body, r.demand_only, r.line)
            _check_rule(rule, self.line, self.conditional)
            out.append(rule)
        return out

    def _items(self, t) -> list:
        """The elements of a list, or of a comma-separated sequence."""
        out = []
        while True:
            if isinstance(t, RComp) and t.name in (",", "[|]") and len(t.args) == 2:
                out.append(t.args[0])
                t = t.args[1]
            elif t == RNIL:
                return out
            else:
                out.append(t)
                return out

    # ---------------------------------------------------------------- goals
    def alternatives(self, t, limit: int = 256) -> list[list]:
        """A body as the bodies of a disjunctive normal form: one list of goals per rule."""
        if constraint_family(t) == "linear":   # {C1, ..., Cn}: linear constraints (clp(Q) style)
            goals = constraint_goals(t)
            conj = goals[-1]
            for g in reversed(goals[:-1]):
                conj = RComp(",", (g, conj), op=True)
            return self.alternatives(conj)
        if isinstance(t, RComp) and (t.name, len(t.args)) in _APPLY:
            return [[self._apply_call(t)]]
        if isinstance(t, RComp) and t.name == "phrase" and len(t.args) in (2, 3):
            # phrase(G, L[, R]): G's grammar body over the list difference L - R
            return self.alternatives(self._dcg_body(t.args[0], t.args[1], t.args[2] if len(t.args) == 3 else RNIL))
        if isinstance(t, RComp) and len(t.args) == 2:
            if t.name == ",":
                out = [a + b for a in self.alternatives(t.args[0]) for b in self.alternatives(t.args[1])]
                if len(out) > limit:
                    self.error("too many alternatives (';') in one clause: use auxiliary predicates")
                return out
            if t.name == ";":
                if isinstance(t.args[0], RComp) and t.args[0].name in ("->", "*->") and len(t.args[0].args) == 2:
                    self.error("if-then-else (->) is not supported: write the cases as separate clauses")
                return self.alternatives(t.args[0]) + self.alternatives(t.args[1])
            if t.name in ("->", "*->"):
                self.error(f"'{t.name}' (if-then) is not supported: write the cases as separate clauses")
        return [[t]]

    def body(self, goals: list, head_t) -> list:
        """The literals of one alternative. A negated goal that is not a single atom or
        comparison becomes the negation of an auxiliary predicate (after the others, which may
        bind its variables)."""
        goals = self._collects_apart(goals, head_t)
        out, later, colls = [], [], []
        for g in goals:
            neg = self._negated(g)
            if neg is not None and not self._simple(neg):
                later.append(neg)
            elif isinstance(g, RComp) and (g.name, len(g.args)) in _COLLECT:
                colls.append(g)
            else:
                out += self.literal(g)
        for g in colls:
            others = [head_t] + [x for x in goals if x is not g]
            out.append(self._collect(g, others, out))
        for inner in later:
            others = [head_t] + [g for g in goals if self._negated(g) is not inner]
            out.append(self._negate_aux(inner, others, out))
        return out

    def _collect(self, g, others, outer) -> "Collect":
        """findall(T, G, L), aggregate_all(Spec, G, R), bagof(T, V^G, L), setof(T, V^G, L):
        an auxiliary predicate aux(Keys, Free, Value[, Witness], Locals) :- G (see Collect).
        Keys: G's variables that occur elsewhere in the clause (bound first, as Prolog binds
        them before the call; for bagof/setof, elsewhere in the body); Free (bagof/setof): G's others, but the template's and V^'s;
        Locals: the rest (distinct solutions count apart, as in a bag; _ is a variable too)."""
        name = g.name
        g = self._name_anon(g)
        wit, exist = None, set()
        if name == "aggregate_all":
            spec, goal, result = g.args
            if spec == RAtom("count"):
                kind, tmpl = "count", RNum(0)
            elif isinstance(spec, RComp) and len(spec.args) == 1 and spec.name in ("count", "sum", "max", "min",
                                                                                   "bag", "set"):
                kind, tmpl = spec.name, spec.args[0]
            elif isinstance(spec, RComp) and len(spec.args) == 2 and spec.name in ("max", "min"):
                kind, (tmpl, wit) = spec.name + "_w", spec.args
            else:
                self.error(f"aggregate_all/3: unknown aggregate {spec}")
        else:
            tmpl, goal, result = g.args
            kind = {"findall": "bag", "bagof": "bagof", "setof": "setof"}[name]
            while kind != "bag" and isinstance(goal, RComp) and goal.name == "^" and len(goal.args) == 2:
                exist |= _rvars(goal.args[0])
                goal = goal.args[1]
        # (bagof/setof: the head's variables are free unless the body binds them - the
        # answers are the same either way, and a call may leave them unbound)
        outside = set().union(*(_rvars(o) for o in (others[1:] if kind in ("bagof", "setof") else others)))
        mine = _rvars(goal) | _rvars(tmpl) | (_rvars(wit) if wit is not None else set())
        keys = [v for v in dict.fromkeys(_rvars_ordered(goal) + _rvars_ordered(tmpl)) if v in mine & outside]   # (in
        # order of appearance: a stage-indexed goal's stage first, as stage-indexed recursion reads it)
        free = sorted(_rvars(goal) - _rvars(tmpl) - exist - outside) if kind in ("bagof", "setof") else []
        loc = sorted(_rvars(goal) - set(keys) - set(free)) if kind in ("bag", "bagof", "count", "sum") else []
        pred = f"aux__coll{self.naux}"
        self.naux += 1
        if kind in ("sum", "max", "min", "max_w", "min_w"):   # (an evaluated value)
            v = RVar(f"_Val{self.naux}")
            goal = RComp(",", (goal, RComp("is", (v, tmpl), op=True)), op=True)
            tmpl = v
        head_r = RComp(pred, tuple(RVar(k) for k in keys + free) + (tmpl,) + ((wit,) if wit is not None else ())
                       + tuple(RVar(x) for x in loc))
        for goals in self.alternatives(goal):
            body = self.body(goals, head_r)
            context = []
            while True:
                missing = set(keys) - bound_by(context + body)
                more = [l for l in outer if l not in context and isinstance(l, (Atom, Cmp)) and _lit_vars(l) & missing]
                if not missing or not more:
                    break
                context += more
            self.extra.append(self.finish_rule(self.atom(head_r, head=True), context + body, self.line))
        return Collect(pred, kind, len(keys), tuple(Var(k) for k in keys + free) + (self.term(result, eq=True),))

    def _collects_apart(self, goals: list, head_t) -> list:
        """goals with the variables that occur only inside one findall/aggregate_all/bagof/setof
        renamed apart: they are local to it (Prolog leaves them unbound), so two aggregates
        may use the same name. Shared: the head's, the other goals', each collection's result
        and bagof/setof's free variables (these the call binds)."""
        idx = [i for i, g in enumerate(goals) if isinstance(g, RComp) and (g.name, len(g.args)) in _COLLECT]
        if len(idx) < 2:
            return goals
        shared = _rvars(head_t)
        for i, g in enumerate(goals):
            if i not in idx:
                shared |= _rvars(g)
                continue
            tmpl, goal, result = g.args
            shared |= _rvars(result)
            if g.name in ("bagof", "setof"):
                exist = set()
                while isinstance(goal, RComp) and goal.name == "^" and len(goal.args) == 2:
                    exist |= _rvars(goal.args[0])
                    goal = goal.args[1]
                shared |= _rvars(goal) - _rvars(tmpl) - exist
        out = list(goals)
        for i in idx:
            self.anon += 1
            names = {v: f"_{v}__c{self.anon}" for v in _rvars(goals[i]) - shared}
            if names:
                out[i] = _rename_vars(goals[i], names)
        return out

    def _name_anon(self, t):
        """t with each anonymous variable _ named apart (a solution per binding of it)."""
        if isinstance(t, RVar) and t.name == "_":
            self.anon += 1
            return RVar(f"_Anon{self.anon}")
        if isinstance(t, RComp) and t.args:
            return RComp(t.name, tuple(self._name_anon(a) for a in t.args), t.split, op=t.op)
        return t

    @staticmethod
    def _negated(g):
        if isinstance(g, RComp) and g.name in ("\\+", "not") and len(g.args) == 1:
            return g.args[0]
        return None

    @staticmethod
    def _simple(g) -> bool:
        """An atom (or a comparison): negated directly."""
        if isinstance(g, RComp) and (g.name in (",", ";", "->", "*->", "\\+", "not") and len(g.args) in (1, 2)):
            return False
        return isinstance(g, (RAtom, RComp))

    def _negate_aux(self, inner, others, outer: list) -> Neg:
        """\\+ G for a conjunction or disjunction G: aux(V1, .., Vk) :- G, with V the variables
        of G that occur elsewhere in the clause; the outer literals that bind them join the
        auxiliary rule when G alone does not."""
        mine = _rvars(inner)
        outside = set().union(*(_rvars(o) for o in others))
        group = sorted(v for v in mine & outside)
        pred = f"aux__not{self.naux}"
        self.naux += 1
        args = tuple(Var(v) for v in group)
        for goals in self.alternatives(inner):
            body = self.body(goals, RComp(pred, tuple(RVar(v) for v in group)))
            context = []
            while True:
                missing = set(group) - bound_by(context + body)
                more = [l for l in outer if l not in context and isinstance(l, (Atom, Cmp))
                        and not isinstance(l, Neg) and _lit_vars(l) & missing]
                if not missing or not more:
                    break
                context += more
            self.extra.append(self.finish_rule(Atom(pred, args), context + body, self.line))
        return Neg(Atom(pred, args))

    def literal(self, g) -> list:
        """The literals of a goal: an atom, a negated atom, a comparison, or nothing (true)."""
        if isinstance(g, RVar):
            self.error("a variable as a goal (call/1) is not supported")
        if isinstance(g, (RNum, RStr)):
            self.error(f"not a goal: {g}")
        if isinstance(g, RAtom):
            if g.name == "true":
                return []
            if g.name == "!":
                self.error("'!' (cut) is not supported")
            if g.name in ("fail", "false"):
                return [Cmp("=", Const(0), Const(1))]
            return [self.atom(g)]
        name, args = g.name, g.args
        if name == "call" and args:      # call(G, A1, ...): G known when the program is read
            goal, extra = args[0], tuple(args[1:])
            if isinstance(goal, RVar):
                self.error("call/N with a variable goal is not supported")
            if isinstance(goal, RAtom):
                return self.literal(RComp(goal.name, extra) if extra else goal)
            if isinstance(goal, RComp):
                return self.literal(RComp(goal.name, goal.args + extra) if extra else goal)
            self.error(f"call/N: not a goal: {goal}")
        if name in ("\\+", "not") and len(args) == 1:
            inner = args[0]
            if isinstance(inner, RComp) and len(inner.args) == 2 and inner.name == "=\\=":
                return self.literal(RComp("=:=", inner.args, op=True))      # \\+ A =\\= B: A =:= B
            if isinstance(inner, RComp) and len(inner.args) == 2 and inner.name in _CMP and inner.name != "=:=":
                lits = self.literal(inner)
                if len(lits) == 1 and isinstance(lits[0], Cmp):
                    return [_negate_cmp(lits[0])]
            if isinstance(inner, RVar):
                self.error("a variable as a goal (call/1) is not supported")
            lits = self.literal(inner)
            if len(lits) != 1 or not isinstance(lits[0], Atom):
                self.error(f"cannot negate {inner}")
            return [Neg(lits[0])]
        if name in ("->", "*->"):
            self.error(f"'{name}' (if-then) is not supported: write the cases as separate clauses")
        if len(args) == 2 and name in _CMP:
            left, right = args
            if name in _SET_CMP:                     # set comparisons, as = / != 0
                l, r = self.expr(left), self.expr(right)
                if name == "subset":
                    return [Cmp("=", Expr("andn", (l, r)), Const(0))]
                return [Cmp("!=" if name == "in" else "=", _fold(Expr("and", (_fold(Expr("bit", (l, l))), r))), Const(0))]
            if name in _TERM_CMP:                    # terms: = unifies, never evaluates
                for x in (left, right):
                    if self._is_bodyagg(x):
                        self.error(f"an aggregate is evaluated: write V is {x.name}(...), not V = {x.name}(...)")
                return [Cmp(_TERM_CMP[name], self.term(left, eq=True), self.term(right, eq=True))]
            if name == "is":                         # (also solved for one unknown: I0 is I - 1)
                return [Cmp("=", self.term(left, eq=True), self.expr(right))]
            if name == "=:=":                        # numerically equal: neither less nor greater
                l, r = self.expr(left), self.expr(right)
                return [Cmp("<=", l, r), Cmp(">=", l, r)]
            if name == "=\\=":     # (the values differ: an integer and an equal float do too)
                return [Cmp("!=", self.expr(left), self.expr(right))]
            return [Cmp(_ARITH_CMP[name], self.expr(left), self.expr(right))]
        if name.startswith("#") and len(args) in (1, 2):
            self.error(f"{name}/{len(args)} is not supported")
        return [self.atom(g)]

    # ---------------------------------------------------------------- atoms and terms
    def atom(self, t, head: bool = False) -> Atom:
        """pred(args), pred(ground ; constrained) or a propositional atom."""
        if isinstance(t, RAtom):
            if t.name in _CONTROL:
                self.error(f"{t.name} cannot be a predicate")
            return Atom(t.name + PROP, (Const(0),))
        if not isinstance(t, RComp) or t == RNIL or t.name in ("[|]", "{}"):
            self.error(f"an atom (a predicate name, possibly with arguments) expected, got {t}")
        if t.name in _CONTROL and len(t.args) == 2:
            self.error(f"'{t.name}' cannot be used here")
        conv = self.head_term if head else self.term
        args = [conv(a) for a in t.args]
        mode = self.tabled.get((t.name, len(t.args))) if head else None
        if mode is not None and isinstance(args[mode[0]], Var) and not args[mode[0]].name.startswith("_#") \
                and sum(args[mode[0]].name in term_vars(a) for a in args) == 1:
            args[mode[0]] = Agg(mode[1], args[mode[0]])   # (:- table p(_, min): as p(X, min(V)))
        return Atom(t.name, tuple(args), t.split)

    def head_term(self, t):
        """A head argument: an aggregate min(V) / max(V) / sum(V), or an expression."""
        if isinstance(t, RComp) and t.name in ("min", "max", "sum") and len(t.args) == 1 and \
                _split_colon(t.args[0], self.reader) is None:
            v = t.args[0]
            if not isinstance(v, RVar) or v.name == "_":
                self.error(f"{t.name}(...) in a head takes one named variable")
            return Agg(t.name, Var(v.name))
        return self.term(t)   # (a term, as in Prolog: p(X + 1) holds the term X + 1)

    def var(self, t: RVar) -> Var:
        if t.name == "_":
            self.anon += 1
            return Var(f"_#{self.anon}")  # cannot clash with user variables
        return Var(t.name)

    def number(self, t: RNum) -> Const:
        if isinstance(t.value, int) and not -(1 << 61) <= t.value < 1 << 61:
            self.error(f"integers must be -2^61 <= n < 2^61: {t.value}")
        return Const(t.value + 0.0 if isinstance(t.value, float) else t.value)  # (+ 0.0: -0.0 is 0.0)

    def term(self, t, eq: bool = False):
        """A variable, a constant, a constant set, a compound term or a list (arguments of
        atoms and of compound terms, and the sides of =: never evaluated)."""
        if isinstance(t, RVar):
            return self.var(t)
        if isinstance(t, RNum):
            return self.number(t)
        if isinstance(t, RStr):
            return Const(String(t.text))
        if isinstance(t, RAtom):
            return Const(0) if t.name == "{}" else Const(t.name)
        if t == RNIL:
            return Const(NIL)
        if t.name == "[|]" and len(t.args) == 2:     # a list (its spine in a loop: long lists)
            items = []
            while isinstance(t, RComp) and t.name == "[|]" and len(t.args) == 2:
                items.append(t.args[0])
                t = t.args[1]
            tail = self.term(t)
            for x in reversed(items):
                tail = _struct("[|]", (self.term(x), tail))
            return tail
        if t.name == "{}" and len(t.args) == 1:
            s = self.set_term(t)
            if not isinstance(s, Const):
                self.error("a set with variables is computed: bind it with is (S is {X, Y})")
            return s
        return _struct(t.name, [self.term(a) for a in t.args])

    def set_term(self, t):
        """{T, ...} or {A..B}: an or of singletons, or a range (constants fold)."""
        inner = t.args[0]
        rng = _split_at(inner, "..", self.reader)
        if rng is not None:
            a, b = self.expr(rng[0]), self.expr(rng[1])
            return _fold(Expr("range", (a, b)))
        out = None
        for x in self._items_comma(inner):
            e = self.expr(x)
            bit = _fold(Expr("bit", (e, e)))
            out = bit if out is None else _fold(Expr("or", (out, bit)))
        return out

    @staticmethod
    def _items_comma(t) -> list:
        out = []
        while isinstance(t, RComp) and t.name == "," and len(t.args) == 2:
            out.append(t.args[0])
            t = t.args[1]
        return out + [t]

    @staticmethod
    def _is_bodyagg(t) -> bool:
        return isinstance(t, RComp) and t.name in ("sum", "min", "max") and bool(t.args) and \
            _split_colon(t.args[0], None) is not None

    def expr(self, t):
        """An arithmetic expression (the right side of is, both sides of comparisons): numbers,
        variables, evaluable functions, set operations, body aggregates."""
        if isinstance(t, RAtom) and t.name in arith.CONSTANTS:
            return Const(arith.CONSTANTS[t.name])
        if isinstance(t, RAtom) and t.name in _IMPURE:
            self.error(f"{t.name} is not pure: not supported")
        if isinstance(t, RComp) and t != RNIL:
            name, args = t.name, t.args
            if name == "{}" and len(args) == 1:
                return self.set_term(t)
            if name in ("sum", "min", "max") and args:
                sp = _split_colon(args[0], self.reader)
                if sp is not None:                    # a body aggregate: op(T : literals)
                    goals = self._items_comma(sp[1]) + list(args[1:])
                    lits = []
                    for g in goals:
                        lits += self.literal(g)
                    return BodyAgg(name, self.expr(sp[0]), tuple(lits))
            if len(args) == 2 and name in _BINARY:
                return _fold(Expr(_BINARY[name], (self.expr(args[0]), self.expr(args[1]))))
            if len(args) == 2 and name in ("min", "max"):
                return _fold(Expr(name, (self.expr(args[0]), self.expr(args[1]))))
            if len(args) == 1 and name in ("min", "max", "card"):
                a = self.expr(args[0])
                return _fold(Expr("card" if name == "card" else "s" + name, (a, a)))
            if len(args) == 1 and name == "+":
                return self.expr(args[0])
            if len(args) == 1 and name == "typeof":      # (internal: the type tests, printed)
                a = self.expr(args[0])
                return Expr("typeof", (a, a))
            op = arith.FROM_SOURCE.get((name, len(args)))
            if op is not None:
                xs = [self.expr(a) for a in args]
                return _fold(Expr(op, (xs[0], xs[-1])))
            if name in _IMPURE:
                self.error(f"{name} is not pure: not supported")
            if name not in ("[|]",):
                self.error(f"{name}/{len(args)} is not an arithmetic function")
        return self.term(t)

    def finish_rule(self, head: Atom, body: list, line) -> Rule:
        """A parsed (or built, pdl/structured.py) rule: compound terms flattened into equations,
        body aggregates lifted into auxiliary rules (self.extra), head expressions bound in the
        body, safety checked."""
        body = [_type_test(l) for l in body]
        head, body = self._flatten(head, body)
        body = self._lift_aggregates(head, body)
        if body or any(isinstance(a, Expr) for a in head.args):
            # an expression in a head argument (a fact's too: size(3 + 4).): a fresh variable
            # bound in the body
            k = len(head.args) if head.split is None else head.split
            args = list(head.args)
            for i in range(k):
                if isinstance(args[i], Expr):
                    v = Var(f"_E{self.anon}_{i}")
                    self.anon += 1
                    body.append(Cmp("=", v, args[i]))
                    args[i] = v
            head = Atom(head.pred, tuple(args), head.split)
        rule = Rule(head, body, line=line)
        _check_rule(rule, line, self.conditional)
        return rule

    # ---------------------------------------------------------------- compound terms
    def _fresh(self) -> Var:
        self.anon += 1
        return Var(f"_T{self.anon}")

    def _flat_struct(self, t: Struct, out: list) -> Struct:
        """t with its compound arguments replaced by fresh variables (their equations to out)."""
        args = []
        for a in t.args:
            if isinstance(a, Struct):
                v = self._fresh()
                out.append(Cmp("=", v, self._flat_struct(a, out)))
                args.append(v)
            elif isinstance(a, (Expr, Agg, BodyAgg)):
                raise ParseError(f"arithmetic or aggregate inside a compound term: {t.functor}(...)")
            else:
                args.append(a)
        return Struct(t.functor, tuple(args))

    def _flat_arg(self, t, out: list):
        """An atom argument: a compound term becomes a fresh variable and an equation."""
        if isinstance(t, Struct):
            v = self._fresh()
            out.append(Cmp("=", v, self._flat_struct(t, out)))
            return v
        if isinstance(t, Expr) and any(isinstance(x, Struct) for x in t.args):
            raise ParseError("a compound term inside arithmetic")
        return t

    def _flat_atom(self, a: Atom, out: list) -> Atom:
        """An atom with its compound arguments flattened (their equations to out)."""
        return Atom(a.pred, tuple(self._flat_arg(t, out) for t in a.args), a.split)

    def _flat_literal(self, l, out: list):
        """A body literal with compound terms flattened: equations V = f(..) over variables
        and constants, placed after the literal (an atom binds what they take apart)."""
        if isinstance(l, Collect):   # (keys: variables; the result: taken apart after)
            eqs = []
            out.append(Collect(l.aux, l.kind, l.nkeys, tuple(self._flat_arg(t, eqs) for t in l.args)))
            out.extend(eqs)
            return
        if isinstance(l, Call):
            eqs = []
            c = Call(l.name, tuple(self._flat_arg(t, eqs) for t in l.args), l.neg)
            out.extend(eqs if l.neg else [c])
            out.extend([c] if l.neg else eqs)
            return
        if isinstance(l, Atom):
            eqs = []
            a = self._flat_atom(l, eqs)
            out.append(a)
            out.extend(eqs)
        elif isinstance(l, Neg):
            eqs = []
            a = self._flat_atom(l.atom, eqs)
            out.extend(eqs)
            out.append(Neg(a))
        else:
            eqs = []
            left, right = l.left, l.right
            if l.op == "=" and isinstance(left, Struct) and not isinstance(right, Struct):
                left, right = right, left
            if l.op == "=" and isinstance(right, Struct) and not isinstance(left, Struct):
                left = self._flat_arg(left, eqs) if isinstance(left, Expr) else left
                lit = Cmp("=", left, self._flat_struct(right, eqs))
            else:
                lit = Cmp(l.op, self._flat_arg(left, eqs), self._flat_arg(right, eqs))
            out.extend(eqs)
            out.append(lit)

    def _flatten(self, head: Atom, body: list):
        """A rule without compound terms in atoms or comparisons: each becomes a fresh
        variable and an equation V = f(X1, .., Xn) over variables and constants. The head's
        equations go to the end of the body; constrained head arguments are left alone."""
        if not any(_has_struct(l) for l in [head] + list(body)):
            return head, body
        out = []
        for l in body:
            if isinstance(l, Cmp) and (isinstance(l.left, BodyAgg) or isinstance(l.right, BodyAgg)):
                agg = l.left if isinstance(l.left, BodyAgg) else l.right
                inner = []
                for x in agg.body:
                    self._flat_literal(x, inner)
                agg2 = BodyAgg(agg.op, agg.term, tuple(inner))
                out.append(Cmp(l.op, agg2 if l.left is agg else l.left, agg2 if l.right is agg else l.right))
            else:
                self._flat_literal(l, out)
        eqs = []
        head = self._flat_atom(head, eqs) if head.split is None else Atom(
            head.pred, tuple(self._flat_arg(t, eqs) if i < head.split else t for i, t in enumerate(head.args)),
            head.split)
        return head, out + eqs

    def _lift_aggregates(self, head, body):
        """Replace every body aggregate by an atom of a fresh auxiliary predicate:
            aux(G1, .., Gk, op(V)) :- literals, V = T.
        G: the aggregate's variables that also occur outside it in the rule (its group)."""
        found = []

        def lift(t):
            if isinstance(t, BodyAgg):
                v = Var(f"_A{self.anon}")
                self.anon += 1
                found.append((v, t))
                return v
            if isinstance(t, Expr):
                return Expr(t.op, tuple(lift(a) for a in t.args))
            return t

        new = [Cmp(l.op, lift(l.left), lift(l.right)) if isinstance(l, Cmp) else l for l in body]
        if not found:
            return body

        def lit_vars(l):
            return _lit_vars(l)

        # global: occurs in the head or an ordinary literal (not only inside aggregates)
        outside = _vars(head.args).union(*(lit_vars(l) for l in new))
        for v, a in found:
            seen = []
            for l in a.body:
                for x in sorted(lit_vars(l)):
                    if x not in seen and not x.startswith("_#"):
                        seen.append(x)
            group = [x for x in seen if x in outside and x not in term_vars(a.term)]
            pred = f"{head.pred}__agg{self.naux}"
            self.naux += 1
            inner = list(a.body)
            # a group variable that only the rest of the body binds (n(N), ... S = {0..N - 1}
            # inside the aggregate): the aux rule joins the outer atoms that bind it
            context = []
            while True:
                bound = set().union(*(lit_vars(l) for l in context + inner if isinstance(l, Atom)))
                grew = True
                while grew:
                    grew = False
                    for l in context + inner:
                        if isinstance(l, Cmp) and l.op == "=":
                            for x, y in ((l.left, l.right), (l.right, l.left)):
                                if isinstance(x, Var) and x.name not in bound and term_vars(y) <= bound:
                                    bound.add(x.name)
                                    grew = True
                missing = [g for g in group if g not in bound]
                more = [l for l in new if isinstance(l, Atom) and l not in context and lit_vars(l) & set(missing)]
                if not missing or not more:
                    break
                context += more
            inner = context + inner
            if isinstance(a.term, Var) and not a.term.name.startswith("_#"):
                val = a.term
            else:
                val = Var(f"_V{self.anon}")
                self.anon += 1
                inner.append(Cmp("=", val, a.term))
            ahead = Atom(pred, tuple(Var(g) for g in group) + (Agg(a.op, val),))
            aux = Rule(ahead, self._lift_aggregates(ahead, inner), line=self.line)
            _check_rule(aux, self.line)
            self.extra.append(aux)
            new.append(Atom(pred, tuple(Var(g) for g in group) + (v,)))
        return new


def _has_struct(l) -> bool:
    """Does a literal contain a compound term with variables (to flatten)?"""
    if isinstance(l, (Atom, Call, Collect)):
        return any(isinstance(t, Struct) or (isinstance(t, Expr) and _has_struct_t(t)) for t in l.args)
    if isinstance(l, Neg):
        return _has_struct(l.atom)
    if isinstance(l, Cmp):
        return any(_has_struct_t(t) for t in (l.left, l.right))
    return False


def _has_struct_t(t) -> bool:
    if isinstance(t, Struct):
        return True
    if isinstance(t, Expr):
        return any(_has_struct_t(a) for a in t.args)
    if isinstance(t, BodyAgg):
        return any(_has_struct(l) for l in t.body)
    return False


def set_op(op: str, a: int, b: int) -> int | None:
    """Set operators on bitmask integers; None where the result is undefined."""
    if op == "bit":
        return 1 << a if 0 <= a <= SET_MAX else None
    if op == "range":
        if a > b:
            return 0
        return ((1 << (b + 1)) - 1) & ~((1 << a) - 1) if 0 <= a and b <= SET_MAX else None
    if op == "or":
        return a | b
    if op == "and":
        return a & b
    if op == "andn":
        return a & ~b
    if op == "smin":
        return (a & -a).bit_length() - 1 if a else None
    if op == "smax":
        return a.bit_length() - 1 if a else None
    return bin(a).count("1")  # card


def _fold(e: Expr):
    """Constant set expressions become constants (so {1, 2} can appear in facts), and so do
    evaluable functions of constants that have a value; other expressions are unchanged."""
    if e.op in SET_OPS and all(isinstance(x, Const) and type(x.value) is int and x.value >= 0 for x in e.args):
        r = set_op(e.op, *(x.value for x in e.args))
        if r is None:
            raise ParseError(f"set element out of range 0..{SET_MAX} in {e}")
        return Const(r)
    if e.op in arith.OPS and all(isinstance(x, Const) for x in e.args):
        r = arith.scalar(e.op, e.args[0].value, e.args[1].value)
        if r is not None:
            return Const(r)
    return e


# ----------------------------------------------------------------------------- safety
def _vars(terms) -> set[str]:
    """The variables of several terms."""
    return set().union(*(term_vars(t) for t in terms)) if terms else set()


def _check_rule(rule: Rule, line, conditional: bool = False) -> None:
    """Range restriction / safety: head vars, negated vars and compared vars
    must be bound by a positive atom (or by '=' from a bound term). With `conditional`, a
    rule that is safe once its head arguments are bound is accepted and marked
    Rule.demand_only (evaluated only on demand, pdl/magic.py)."""
    aggs = [t for t in rule.head.args if isinstance(t, Agg)]
    if len(aggs) > 1:
        raise ParseError(f"near line {line}: at most one min/max/sum argument per head: {rule}")
    if aggs and sum(aggs[0].var.name in term_vars(t) for t in rule.head.args) > 1:
        raise ParseError(f"near line {line}: the aggregated variable occurs twice in the head: {rule}")
    atoms = [rule.head] + [l if isinstance(l, Atom) else l.atom for l in rule.body if relational(l)]
    if any(a.split is not None for a in atoms):
        return _check_constrained(rule, line, aggs)
    if not rule.body:
        if aggs:
            raise ParseError(f"near line {line}: min/max/sum in a fact: {rule}")
        if _vars(rule.head.args):
            if conditional:  # (a call binding its arguments makes it a ground fact: on demand)
                rule.demand_only = tuple(sorted(_vars(rule.head.args)))
                return
            raise ParseError(f"near line {line}: fact {rule} contains variables")
        return
    need = set(_vars(rule.head.args))
    for lit in rule.body:
        if isinstance(lit, Neg):
            need |= {v for v in _vars(lit.atom.args) if not v.startswith("_#")}
        elif isinstance(lit, Cmp):
            need |= _vars([lit.left, lit.right])
        elif isinstance(lit, Collect):
            need |= _vars(lit.args)
    unsafe = need - bound_by(rule.body)
    if unsafe and conditional:  # safe if a call binds the head's arguments (demand mode)?
        if not need - bound_by(rule.body, _vars(rule.head.args)):
            rule.demand_only = tuple(sorted(unsafe))
            return
    if unsafe:
        raise ParseError(f"near line {line}: unsafe variable(s) {sorted(unsafe)} in rule {rule}")


def bound_by(body, bound=()) -> set:
    """The variables a body binds (atoms, then equations, see binds()), from `bound`."""
    bound = set(bound)
    for lit in body:
        if isinstance(lit, Atom):
            bound |= _vars(lit.args)
    changed = True
    while changed:
        changed = False
        for lit in body:
            new = binds(lit, bound)
            if new:
                bound |= new
                changed = True
    return bound


def constrained_vars(rule: Rule) -> tuple[set, set]:
    """(ground-bound variables, constrained variables) of a rule with constrained atoms."""
    ground = set()
    cpos = set()
    for a in [rule.head] + [l for l in rule.body if isinstance(l, Atom)]:
        k = len(a.args) if a.split is None else a.split
        if a is not rule.head:
            ground |= _vars(a.args[:k])
        cpos |= _vars(a.args[k:])
    changed = True
    while changed:  # '=' propagates ground bindings between ground terms; so do builtins (between/3)
        changed = False
        for lit in rule.body:
            if isinstance(lit, Call):
                new = binds(lit, ground)   # (by its mode, as the safety check and the engine bind: a value
                if new:                     # bound so is ground, and a constraint on it is checked)
                    ground |= new
                    changed = True
                continue
            if isinstance(lit, Cmp) and lit.op == "=":
                if isinstance(lit.left, Struct) or isinstance(lit.right, Struct):
                    new = binds(lit, ground)  # (terms are ground: building or taking one apart)
                    if new:
                        ground |= new
                        changed = True
                    continue
                for a, b in ((lit.left, lit.right), (lit.right, lit.left)):
                    if isinstance(a, Var) and a.name not in ground:
                        bv = term_vars(b)
                        if bv and bv <= ground:
                            ground.add(a.name)
                            changed = True
    constrained = cpos - ground
    changed = True
    while changed:  # a comparison touching a constrained variable is a constraint
        changed = False
        for lit in rule.body:
            if isinstance(lit, Cmp):
                vs = _vars([lit.left, lit.right])
                if vs & constrained and not vs - ground <= constrained:
                    constrained |= vs - ground
                    changed = True
    return ground, constrained


def _check_constrained(rule: Rule, line: int, aggs) -> None:
    """Safety of a rule with constrained atoms: ground variables as in _check_rule; variables
    linked to constrained arguments are constrained and need no binding."""
    h = rule.head
    if aggs and h.split is not None and not (isinstance(h.args[-1], Agg) and len(h.args) > h.split):
        raise ParseError(f"near line {line}: the aggregate of a constrained head is its last "
                         f"argument, after ';' (a value per assignment): {rule}")
    for l in rule.body:
        if isinstance(l, Neg) and l.atom.split is not None:
            raise ParseError(f"near line {line}: a negated constrained atom is not a constraint "
                             f"(its complement is a disjunction): {rule}")
    ground, constrained = constrained_vars(rule)
    for lit in rule.body:  # two sorts: compound terms are ground, constrained values integers
        if isinstance(lit, Cmp) and (isinstance(lit.left, Struct) or isinstance(lit.right, Struct)):
            inside = sorted((term_vars(lit.left) | term_vars(lit.right)) & constrained)
            if inside:
                raise ParseError(f"near line {line}: the constrained variable(s) {', '.join(inside)} occur in "
                                 f"a term (a compound term is a ground value; constrained arguments are "
                                 f"integers): {rule}")
    k = len(h.args) if h.split is None else h.split
    need = {v for v in _vars(h.args[:k]) if not v.startswith("_#")}
    for lit in rule.body:
        if isinstance(lit, Neg):
            need |= {v for v in _vars(lit.atom.args) if not v.startswith("_#")}
        elif isinstance(lit, Cmp):
            vs = _vars([lit.left, lit.right])
            if not vs & constrained:
                need |= vs
    unsafe = need - ground - {a.var.name for a in aggs}  # (an aggregated value: per assignment)
    if unsafe:
        raise ParseError(f"near line {line}: unsafe variable(s) {sorted(unsafe)} in rule {rule}")


def by_arity(program: Program, multi: set | None = None) -> Program:
    """As in Prolog, a predicate is a name and an arity: a name used with several arities
    becomes one predicate per arity, named name/arity ('/' cannot occur in a parsed name).
    multi: the names to split (a query's, for a loaded program that split them); default:
    those this program uses with several arities."""
    if multi is None:
        arities: dict = {}
        for r in program.rules:
            for a in [r.head] + [l.atom if isinstance(l, Neg) else l for l in r.body if relational(l)]:
                arities.setdefault(a.pred, set()).add(len(a.args))
        multi = {p for p, s in arities.items() if len(s) > 1}
    if not multi:
        return program

    def ren(a: Atom) -> Atom:
        return Atom(f"{a.pred}/{len(a.args)}", a.args, a.split) if a.pred in multi else a

    def lit(l):
        return ren(l) if isinstance(l, Atom) else Neg(ren(l.atom)) if isinstance(l, Neg) else l
    return Program([Rule(ren(r.head), [lit(l) for l in r.body], r.demand_only, r.line) for r in program.rules],
                   program.dynamic, hints=program.hints)


def disjoint_unions(program: Program) -> Program:
    """A union of disjoint sets can be undone: with V = A \\/ S and A /\\ S = {} in a body (the
    guard of the usual set extension, I notin A, B = A \\/ {I}), A = V \\ S. Each such rule gets
    that equation too: it holds in every solution, and it binds A when V is bound first, which
    the union cannot (a semi-naive delta in V's atom would otherwise join A's atom on its other
    arguments alone). Once A is bound the union and the guard are tests, so S subset V is
    checked as well."""
    def zero(c):
        return isinstance(c, Const) and c.value == 0 and not isinstance(c.value, bool)

    def guards(body):
        out = []
        for l in body:
            if isinstance(l, Cmp) and l.op == "=":
                for e, z in ((l.left, l.right), (l.right, l.left)):
                    if zero(z) and isinstance(e, Expr) and e.op == "and":
                        out.append(e.args)
        return out

    changed = False
    rules = []
    for r in program.rules:
        body = r.body
        if any(isinstance(l, Cmp) and l.op == "=" for l in body):
            gs = guards(body)
            new = list(body)
            for i, l in enumerate(body):
                if not (isinstance(l, Cmp) and l.op == "=" and gs):
                    continue
                for v, u in ((l.left, l.right), (l.right, l.left)):
                    if not (isinstance(v, Var) and isinstance(u, Expr) and u.op == "or"):
                        continue
                    for a, s in ((u.args[0], u.args[1]), (u.args[1], u.args[0])):
                        if not isinstance(a, Var) or a.name == v.name or v.name in term_vars(s) \
                                or a.name in term_vars(s) or not any(g in ((a, s), (s, a)) for g in gs):
                            continue
                        eq = Cmp("=", a, Expr("andn", (v, s)))
                        if eq not in new:
                            new.insert(new.index(l) + 1, eq)
                            changed = True
            body = new
        rules.append(r if body is r.body else Rule(r.head, body, r.demand_only, r.line))
    return Program(rules, program.dynamic, hints=program.hints) if changed else program


def resolve_builtins(program: Program, defined: set | None = None, conditional: bool = False,
                     externals: dict | None = None) -> Program:
    """Body atoms of built-in predicates (pdl/builtins.py) the program does not define (no
    rule, no fact, no dynamic declaration; `defined`: more such (name, arity)) become Calls,
    \\+ of one a negated Call. A rule whose calls cannot all run (no mode of one is ever
    bound: length(L, N) with neither bound) is an instantiation error, as in Prolog."""
    from .builtins import BUILTINS, mode_of
    have = {(r.head.pred, len(r.head.args)) for r in program.rules} | set(program.dynamic) | set(defined or ())
    externals = externals or {}
    for k in externals:
        if k in have:
            raise ParseError(f"{k[0]}/{k[1]} is declared external and also has clauses or is dynamic")

    def conv(l):
        a = l.atom if isinstance(l, Neg) else l
        if isinstance(a, Atom) and (a.pred, len(a.args)) in externals and a.split is None:
            plus, fl = externals[(a.pred, len(a.args))]
            return Call(a.pred, a.args, isinstance(l, Neg), plus, fl)
        if isinstance(a, Atom) and (a.pred, len(a.args)) in BUILTINS and (a.pred, len(a.args)) not in have \
                and a.split is None:
            return Call(a.pred, a.args, isinstance(l, Neg))
        return l
    rules, changed = [], False
    for r in program.rules:
        body = [conv(l) for l in r.body]
        if any(x is not y for x, y in zip(body, r.body)):
            changed = True
            r = Rule(r.head, body, r.demand_only, r.line)
            _check_calls(r, conditional)
        rules.append(r)
    return Program(rules, program.dynamic, hints=program.hints) if changed else program


def _check_calls(rule: Rule, conditional: bool) -> None:
    """Can every built-in call of a rule run (a mode of it bound, see binds())? With
    `conditional`, once a call binds the head's arguments too (Rule.demand_only)."""
    from .builtins import ARITH_FUNCTORS, NUMERIC, BuiltinError, mode_of
    terms = {l.left.name: l.right for l in rule.body if isinstance(l, Cmp) and l.op == "=" and isinstance(l.left, Var)
             and isinstance(l.right, Struct)}   # (an argument written as a term: the parser's _T = term)
    for c in rule.body:
        if isinstance(c, Call) and (c.name, len(c.args)) in NUMERIC:
            for a in c.args:
                t = terms.get(a.name) if isinstance(a, Var) else a if isinstance(a, Struct) else None
                if isinstance(t, Struct) and t.functor in ARITH_FUNCTORS:
                    tx = str(Rule(Atom("t", (t,)), []))[2:-2]   # (the term as the source writes it)
                    raise BuiltinError(f"line {rule.line}: {c.name}/{len(c.args)} is given the term {tx} where a number "
                                       f"belongs (built-ins do not evaluate arithmetic, as in Prolog): compute it first "
                                       f"(N is {tx}) and pass N")

    def stuck(bound):
        b = bound_by(rule.body, bound)
        out = [l for l in rule.body if isinstance(l, Call) and
               (mode_of(l, b) is None or l.neg and not
                {v for v in _vars(l.args) if not v.startswith("_#")} <= b)]
        return out, b
    out, b = stuck(set(rule.demand_only))
    if out and conditional:
        out2, _ = stuck(set(rule.demand_only) | _vars(rule.head.args))
        if not out2:
            rule.demand_only = tuple(sorted(set(rule.demand_only) | (_vars(rule.head.args) - b)))
            return
    if out:
        from .builtins import BuiltinError
        c = out[0]
        raise BuiltinError(f"instantiation error: {c.name}/{len(c.args)} needs more arguments bound "
                           f"in {rule}")


def collect_locals(goal: str, ops: Ops | None = None) -> set:
    """The variables of a goal that occur only as the template, goal or ^ variables of its
    findall/aggregate_all/bagof/setof calls (Prolog leaves them unbound: not answers)."""
    try:
        c = Reader(goal + " .", copy.deepcopy(ops) if ops else None, double_quotes="string").read_clause()
    except ReadError:
        return set()
    if c is None:
        return set()
    local, outside = set(), set()

    def walk(t):
        if isinstance(t, RComp) and t.name in (",", ";", "->", "*->", "\\+", "not") and len(t.args) in (1, 2):
            for a in t.args:
                walk(a)
        elif isinstance(t, RComp) and (t.name, len(t.args)) in _COLLECT:
            spec, goal_t, result = t.args
            outside.update(_rvars(result))
            if t.name in ("bagof", "setof"):
                exist = set()
                while isinstance(goal_t, RComp) and goal_t.name == "^" and len(goal_t.args) == 2:
                    exist |= _rvars(goal_t.args[0])
                    goal_t = goal_t.args[1]
                local.update(_rvars(spec) | exist)
                outside.update(_rvars(goal_t) - _rvars(spec) - exist)
            else:
                local.update(_rvars(spec) | _rvars(goal_t))
        else:
            outside.update(_rvars(t))
    walk(c[0])
    return local - outside


def constrained_query_vars(text: str, names: list, goal: str) -> set:
    """Which of a query's variables are constrained (clpfd), with the program text: inferred
    as for a rule query(Names) :- Goal (pdl/repl.py answers such a goal with a rule)."""
    if not re.search(r"#(=|\\=|<|>)", text + goal) and ";" not in text + goal and "{" not in text + goal:
        return set()
    head = f"query__probe({', '.join(names)})" if names else "query__probe"
    if _plain_facts_apart(text):   # (facts of numbers constrain nothing: not read)
        text = _numeric_facts(text)[1]
    p = _Parser(text + f"\n{head} :- {goal}.\n", False, None)
    p.relaxed = {"query__probe"}
    p.reader = Reader(p.text, double_quotes="string")
    held = []
    while (c := p.reader.read_clause()) is not None:
        t, p.line = c
        if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 1:
            p.clause(t)
        else:
            held.append((p._dcg_rule(t) if isinstance(t, RComp) and t.name == "-->" and len(t.args) == 2 else t,
                         p.line))
    p._infer_constrained(held)
    return {names[i] for i in p.inferred.get(("query__probe", len(names)), ())}


def parse(text: str, conditional: bool = False, ops: Ops | None = None, defined=()) -> Program:
    """The Program of a text (without directives: see pdl/program.py). Raises ParseError.
    conditional: accept rules that are safe only for calls binding head arguments (for
    demand-driven evaluation); they carry Rule.demand_only. ops: the operator table to start
    from (a copy is changed by the text's op/3 directives). defined: predicates (name, arity)
    defined elsewhere (a query's program: those win over built-ins of the same name)."""
    p = _Parser(text, conditional, ops)
    p.defined = set(defined)
    prog = p.program()
    if "%!" in text:
        from .paths import scan
        prog.hints = scan(text)
    return prog


def program_ops(text: str) -> Ops | None:
    """The operator table after a program's op/3 directives (None: it has none), for
    reading goals in its terms (the toplevel's queries)."""
    if not re.search(r":-\s*op\s*\(", text):
        return None
    p = _Parser(text, True)
    p.program()
    return p.reader.ops
