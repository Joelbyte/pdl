"""The model of an evaluated program as atoms (for the command line, JSON and Prolog).

Plain and aggregated predicates: ground atoms, as clingo prints them.
Finite-domain constrained predicates: their ground instances (every satisfying assignment).
Weighted predicates: one atom per key and assignment with a value, the value last — the
    atoms of the ground program.
Difference-bound and octagon predicates (possibly infinite sets of instances): one
    constrained atom per stored constraint, p(g;X1,X2|X1-X2<=3,X2<=5), with redundant bounds
    left out; or their integer instances in a given range (points=(lo, hi)).
"""
from __future__ import annotations

import math
import re

from .clp import INF
from .parser import NIL, PROP, Compound

_IDENT = re.compile(r"[a-z][A-Za-z0-9_]*\Z")


def internal(pred: str) -> bool:
    """Auxiliary predicates (body aggregates, weighted skeletons): never shown."""
    return "__" in pred


def value_text(v) -> str:
    """A value as clingo prints it: lists in brackets, compound terms, integers, floats
    (whole ones with .0), symbols as they are when they are identifiers, else quoted."""
    if isinstance(v, Compound):
        items, t = [], v
        while isinstance(t, Compound) and t.functor == "[|]" and len(t.args) == 2:
            items.append(t.args[0])
            t = t.args[1]
        if items or v == NIL:
            tail = "" if t == NIL else "|" + value_text(t)
            return "[" + ",".join(value_text(x) for x in items) + tail + "]"
        return f"{v.functor}({','.join(value_text(a) for a in v.args)})"
    if isinstance(v, bool):
        return str(v).lower()
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isfinite(v) and v == int(v) and abs(v) < 1e15:
            return f"{v:.1f}"
        return f"{v:.7g}"
    s = str(v)
    if _IDENT.match(s):
        return s
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def base_name(pred: str) -> str:
    """The name a predicate is written with: the engine's name, less #0 (a propositional
    atom) or /N (one arity of a name used with several: parser.by_arity)."""
    if pred.endswith(PROP):
        return pred[:-len(PROP)]
    name, slash, n = pred.rpartition("/")
    return name if slash and n.isdigit() else pred


def atom_text(pred: str, args) -> str:
    """The atom pred(args...) (the engine's name pred, or name#0 for a propositional atom)."""
    if pred.endswith(PROP):  # a propositional atom
        return pred[:-len(PROP)]
    pred = base_name(pred)
    return f"{pred}({','.join(value_text(a) for a in args)})" if len(args) else pred


def shown_arity(e, pred: str) -> int:
    """The number of arguments pred's atoms are printed with (ground, constrained and a
    weighted predicate's value)."""
    if pred.endswith(PROP):
        return 0
    if pred in e.clp:
        m, k = e.clp[pred]
        return m + k + (pred in e.wclp)
    return e.arity[pred]


def predicates(e, show=None) -> list[str]:
    """The predicates to print, sorted: those with a relation, but for internal ones and, if
    show is given ({(name, arity)} from #show), those not shown."""
    preds = [p for p in sorted(e.arity) if not internal(p) and p in e.rels]
    if show is not None:
        preds = [p for p in preds if (base_name(p), shown_arity(e, p)) in show]
    return preds


# ----------------------------------------------------------------------------- constraints
def _reduce(nodes: int, bounds: dict) -> dict:
    """Leave out bounds implied by paths through the others (sound; keeps the meaning)."""
    kept = dict(bounds)
    for e in sorted(bounds, key=lambda x: (bounds[x], x), reverse=True):
        c = kept.pop(e)
        d = [[0 if i == j else INF for j in range(nodes)] for i in range(nodes)]
        for (i, j), w in kept.items():
            d[i][j] = min(d[i][j], w)
        for m in range(nodes):
            for i in range(nodes):
                if d[i][m] >= INF:
                    continue
                for j in range(nodes):
                    if d[m][j] < INF and d[i][m] + d[m][j] < d[i][j]:
                        d[i][j] = d[i][m] + d[m][j]
        if d[e[0]][e[1]] > c:
            kept[e] = c
    return kept


def _lin(coeffs: dict, c: int) -> tuple:
    """Σ a·x <= c as (sorted terms, op, rhs), preferring a positive leading coefficient."""
    terms = sorted((v, a) for v, a in coeffs.items() if a)
    if terms and terms[0][1] < 0:  # a positive leading coefficient: -x + y <= c as x - y >= -c
        return tuple((v, -a) for v, a in terms), ">=", -c
    return tuple(terms), "<=", c


def _term_text(terms, names) -> str:
    """((variable index, coefficient), ...) as 2*X1-X2."""
    out = ""
    for v, a in terms:
        sign = "-" if a < 0 else ("+" if out else "")
        mag = "" if abs(a) == 1 else f"{abs(a)}*"
        out += f"{sign}{mag}{names[v]}"
    return out or "0"


def _merge(lins: list, names) -> list[str]:
    """x<=c and x>=d into d<=x<=c (or x=c); a-b<=c and a-b>=c into a-b=c."""
    by = {}
    for terms, op, c in lins:
        by.setdefault(terms, {})[op] = c
    out = []
    for terms, ops in by.items():
        t = _term_text(terms, names)
        lo, hi = ops.get(">="), ops.get("<=")
        if lo is not None and hi is not None:
            out.append(f"{t}={hi}" if lo == hi else f"{lo}<={t}<={hi}")
        elif hi is not None:
            out.append(f"{t}<={hi}")
        else:
            out.append(f"{t}>={lo}")
    return out


def dbm_bounds(M, k: int) -> list[tuple[dict, int]]:
    """A closed difference-bound matrix (index 0: the constant 0) as Σ a·x <= c bounds
    ({variable index: a}, c), redundant ones left out."""
    b = {(i, j): M[i][j] for i in range(k + 1) for j in range(k + 1) if i != j and M[i][j] < INF}
    out = []
    for (i, j), c in _reduce(k + 1, b).items():  # v_i - v_j <= c
        coeffs = {}
        if i:
            coeffs[i - 1] = coeffs.get(i - 1, 0) + 1
        if j:
            coeffs[j - 1] = coeffs.get(j - 1, 0) - 1
        out.append((coeffs, c))
    return out


def oct_bounds(M, k: int) -> list[tuple[dict, int]]:
    """A closed octagon over V_2a = x_a, V_2a+1 = -x_a (V_j - V_i <= M[i][j]) as bounds."""
    b = {}
    for i in range(2 * k):
        for j in range(2 * k):
            if i != j and M[i][j] < INF:
                key = min((i, j), (j ^ 1, i ^ 1))  # coherent twins are one constraint
                b[key] = min(b.get(key, INF), M[i][j])
    out = []
    for (i, j), c in _reduce(2 * k, b).items():
        coeffs = {}
        for node, sgn in ((j, 1), (i, -1)):  # + V_j - V_i
            a, neg = node // 2, node % 2
            coeffs[a] = coeffs.get(a, 0) + (-sgn if neg else sgn)
        coeffs = {v: x for v, x in coeffs.items() if x}
        if any(abs(x) == 2 for x in coeffs.values()):  # a unary bound, stored doubled
            coeffs = {v: x // 2 for v, x in coeffs.items()}
            c = math.floor(c / 2)
        out.append((coeffs, c))
    return out


def bounds_text(bounds, names) -> list[str]:
    """Bounds ({variable index: a}, c) as text over the variable names, merged where they
    can be (0<=X1<=5, X1-X2=3)."""
    return _merge([_lin(coeffs, c) for coeffs, c in bounds], names)


def constraint_bounds(e, pred: str):
    """(ground values, [({variable: a}, c)]) per stored tuple of a DBM / octagon predicate."""
    k = e.clp[pred][1]
    out = []
    for g, M in e.constraints(pred):
        M = M.tolist()
        out.append((g, dbm_bounds(M, k) if e.dom.name == "dbm" else oct_bounds(M, k)))
    return out


def constraint_rows(e, pred: str):
    """(ground values, [constraint text]) per stored tuple of a DBM / octagon predicate."""
    names = [f"X{i + 1}" for i in range(e.clp[pred][1])]
    return [(g, bounds_text(b, names)) for g, b in constraint_bounds(e, pred)]


# ----------------------------------------------------------------------------- the model
def atoms(e, pred: str, points: tuple | None = None) -> list[str]:
    """The atoms of one predicate, sorted."""
    if pred not in e.clp:
        return sorted(atom_text(pred, t) for t in e.tuples(pred))
    k = e.clp[pred][1]
    if pred in e.wclp:  # (key..., assignment..., value)
        return sorted(atom_text(pred, t) for t in e.solutions(pred, 0, e.dom.D - 1))
    if e.dom.name == "fd" or points is not None:
        lo, hi = points if points is not None else (0, e.dom.D - 1)
        return sorted(atom_text(pred, t) for t in e.solutions(pred, lo, hi))
    names = [f"X{i + 1}" for i in range(k)]
    out = []
    for g, cs in constraint_rows(e, pred):
        head = ",".join(value_text(v) for v in g)
        out.append(f"{pred}({head};{','.join(names)}" + (f"|{','.join(cs)})" if cs else ")"))
    return sorted(out)


def model(e, show=None, points=None) -> dict:
    """{pred: [atom text]} for the shown predicates."""
    return {p: atoms(e, p, points) for p in predicates(e, show)}
