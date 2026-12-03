"""Gradients of a pdl program, derived from its rules: reverse-mode differentiation as a
program transformation.

    :- gradient(loss/1, w/4, gw/4).

asks for gw(L, I, J, G): the derivative of the objective (the sum of loss's values) by each
value of the parameter w (a relation whose last argument is its value, the others its keys).
The rules that compute the objective from the parameters are differentiated, and new rules
compute the adjoints - adj__p(Keys..., A), the derivative of the objective by each value of
p - from the objective back to the parameters.

The idea is semiring provenance (Green, Karvounarakis and Tannen 2007): a derivative is a sum
over derivations of products of local derivatives - the chain rule over a program's
derivations. For each rule on a way from the parameters to the objective, and each atom of its
body whose value the head's value depends on, one rule:

    h(Kh, P) :- ..., p(Kp, V), ..., P is f(..., V, ...).          (a sum, or a plain rule)
    adj__p(Kp, A) :- adj__h(Kh, G), ..., p(Kp, V), ..., A is G * df/dV.        (a sum)

So z(L, S, J, P) :- a(K, S, I, V), L is K + 1, w(L, I, J, W), P is W * V gives
adj__a(K, S, I, G * W) and adj__w(L, I, J, G * V); a(L, S, J, V) :- z(L, S, J, Z), V is tanh(Z)
gives adj__z(L, S, J, G * (1 - tanh(Z) * tanh(Z))). They are rules like any other: the dense
path evaluates them as contractions, and a layer recursion forward is one backward.

Values: a relation's value is the argument its sum (or min, max) aggregates, or - for a plain
rule - the head argument whose expression reads an active value (a parameter's, or one made
from one). Each value must be a function of its relation's other arguments, as a network's
are. Atoms of other relations (data, filters), negations and comparisons are constants of the
derivative: a derivation is kept or dropped as it is. min, max, abs: their subgradients
(at a tie, half of each). A rule of the parameters themselves is differentiated too (a training
loop would be differentiated through its steps).
"""
from __future__ import annotations

from .parser import Agg, Atom, Cmp, Const, Expr, Neg, ParseError, Rule, Var, term_vars

ADJ = "adj__"
_SMOOTH = {   # d f(a) / da, as an expression of a
    "tanh": lambda a: _sub(_c(1.0), _mul(_u("tanh", a), _u("tanh", a))),
    "exp": lambda a: _u("exp", a),
    "log": lambda a: _div(_c(1.0), a),
    "sqrt": lambda a: _div(_c(0.5), _u("sqrt", a)),
    "sin": lambda a: _u("cos", a),
    "cos": lambda a: _neg(_u("sin", a)),
    "sinh": lambda a: _u("cosh", a),
    "cosh": lambda a: _u("sinh", a),
    "atan": lambda a: _div(_c(1.0), _add(_c(1.0), _mul(a, a))),
    "abs": lambda a: _u("sign", a),
    "float": lambda a: _c(1.0),
}


def _c(v):
    return Const(float(v))


def _u(op, a):
    return Expr(op, (a, a))   # (unary operations repeat their operand)


def _is0(e):
    return isinstance(e, Const) and isinstance(e.value, (int, float)) and e.value == 0


def _is1(e):
    return isinstance(e, Const) and isinstance(e.value, (int, float)) and e.value == 1


def _add(a, b):
    if _is0(a):
        return b
    if _is0(b):
        return a
    return Expr("+", (a, b))


def _sub(a, b):
    if _is0(b):
        return a
    if _is0(a):
        return _neg(b)
    return Expr("-", (a, b))


def _neg(a):
    if isinstance(a, Const):
        return _c(-a.value)
    return _u("neg", a)


def _mul(a, b):
    if _is0(a) or _is0(b):
        return _c(0.0)
    if _is1(a):
        return b
    if _is1(b):
        return a
    return Expr("*", (a, b))


def _div(a, b):
    if _is0(a):
        return _c(0.0)
    if _is1(b):
        return a
    return Expr("/", (a, b))


def _step(a):
    """1 where a > 0, 0 where a < 0, 1/2 at 0 (a subgradient's choice)."""
    return _div(_add(_u("sign", a), _c(1.0)), _c(2.0))


def diff(e, x: str):
    """The derivative of expression e by variable x (other variables are constants)."""
    if isinstance(e, Var):
        return _c(1.0) if e.name == x else _c(0.0)
    if not isinstance(e, Expr):
        return _c(0.0)
    if x not in term_vars(e):
        return _c(0.0)
    op, (a, b) = e.op, e.args
    if op == "+":
        return _add(diff(a, x), diff(b, x))
    if op == "-":
        return _sub(diff(a, x), diff(b, x))
    if op == "neg":
        return _neg(diff(a, x))
    if op == "*":
        return _add(_mul(diff(a, x), b), _mul(a, diff(b, x)))
    if op == "/":
        da, db = diff(a, x), diff(b, x)
        if _is0(db):
            return _div(da, b)
        return _div(_sub(_mul(da, b), _mul(a, db)), _mul(b, b))
    if op in ("**", "^") and x not in term_vars(b):
        return _mul(_mul(b, Expr("**", (a, _sub(b, _c(1.0))))), diff(a, x))
    if op in ("max", "min"):
        s = _step(_sub(a, b) if op == "max" else _sub(b, a))
        return _add(_mul(s, diff(a, x)), _mul(_sub(_c(1.0), s), diff(b, x)))
    if op == "sign":
        return _c(0.0)
    if op in _SMOOTH:
        return _mul(_SMOOTH[op](a), diff(a, x))
    raise ParseError(f"gradient: cannot differentiate {op}(...) in {e}")


def _defs(rule) -> dict:
    """The rule's assignments X is E (X bound by no atom): variable -> expression."""
    bound = {v for lit in rule.body if isinstance(lit, Atom) for t in lit.args for v in term_vars(t)}
    out = {}
    for lit in rule.body:
        if isinstance(lit, Cmp) and lit.op == "=":
            for x, e in ((lit.left, lit.right), (lit.right, lit.left)):
                if isinstance(x, Var) and x.name not in bound and x.name not in out:
                    out[x.name] = e
                    break
    return out


def _inline(e, defs, seen=()):
    if isinstance(e, Var) and e.name in defs and e.name not in seen:
        return _inline(defs[e.name], defs, seen + (e.name,))
    if isinstance(e, Expr):
        return Expr(e.op, tuple(_inline(a, defs, seen) for a in e.args))
    return e


def _head_value(rule, col):
    """The expression of the head's value (column col), in the body's atom variables."""
    t = rule.head.args[col]
    if isinstance(t, Agg):
        t = t.var
    return _inline(t, _defs(rule))


def _prune(body: list, keep_vars: set) -> list:
    """Without the assignments X is E whose X nothing else reads (the forward rule's value:
    the adjoint rule does not need it), to a fixpoint."""
    body = list(body)
    while True:
        bound = {v for lit in body if isinstance(lit, Atom) for t in lit.args for v in term_vars(t)}
        drop = None
        for i, lit in enumerate(body):
            if isinstance(lit, Cmp) and lit.op == "=" and isinstance(lit.left, Var) and lit.left.name not in bound \
                    and lit.left.name not in keep_vars:
                x = lit.left.name
                others = [m for j, m in enumerate(body) if j != i]
                if not any(x in _lit_vars(m) for m in others):
                    drop = i
                    break
        if drop is None:
            return body
        del body[drop]


def _lit_vars(lit) -> set:
    if isinstance(lit, Neg):
        lit = lit.atom
    if isinstance(lit, Atom):
        return {v for t in lit.args for v in term_vars(t)}
    if isinstance(lit, Cmp):
        return term_vars(lit.left) | term_vars(lit.right)
    return set()


def derive(rules: list, requests: list) -> list:
    """The rules computing the gradients asked for: requests of (objective, its arity,
    parameter, its arity, gradient name)."""
    out, made = [], set()
    for obj, on, param, pn, grad in requests:
        new = _derive_one(rules, obj, on, param, pn, made)
        out += new
        keys = [Var(f"_K{i}") for i in range(pn - 1)]
        out.append(Rule(Atom(grad, tuple(keys) + (Var("_G"),)), [Atom(ADJ + param, tuple(keys) + (Var("_G"),))]))
    return out


def _derive_one(rules, obj, on, param, pn, made) -> list:
    arity = {}
    for r in rules:   # (from heads and bodies: a parameter's facts may come later)
        arity.setdefault(r.head.pred, len(r.head.args))
        for lit in r.body:
            lit = lit.atom if isinstance(lit, Neg) else lit
            if isinstance(lit, Atom):
                arity.setdefault(lit.pred, len(lit.args))
    if param not in arity or arity[param] != pn:
        raise ParseError(f"gradient: no relation {param}/{pn}")
    if obj not in arity or arity[obj] != on:
        raise ParseError(f"gradient: no relation {obj}/{on}")
    value = {param: pn - 1}
    for r in rules:   # (aggregated relations: their aggregated argument is their value)
        for c, t in enumerate(r.head.args):
            if isinstance(t, Agg):
                value.setdefault(r.head.pred, c)
    active = {param}
    proper = [r for r in rules if r.body]

    def reads(r):
        """the active atoms of r's body whose value the head reads: (position, atom, variable)"""
        out = []
        for i, lit in enumerate(r.body):
            if isinstance(lit, Atom) and lit.pred in active and lit.pred in value:
                t = lit.args[value[lit.pred]]
                if isinstance(t, Var) and not t.name.startswith("_#"):
                    out.append((i, lit, t.name))
        return out

    changed = True
    while changed:   # the active relations: values made from the parameter's
        changed = False
        for r in proper:
            rd = reads(r)
            if not rd:
                continue
            h = r.head.pred
            cols = [value[h]] if h in value else range(len(r.head.args))
            for c in cols:
                e = _head_value(r, c)
                if any(v in term_vars(e) for _, _, v in rd):
                    if h in value and value[h] != c:
                        raise ParseError(f"gradient: {h}'s value is argument {value[h] + 1} in one rule, {c + 1} in another")
                    if h not in active or h not in value:
                        value[h] = c
                        active.add(h)
                        changed = True
                    break
    if obj not in active:
        raise ParseError(f"gradient: {obj}/{on} does not depend on {param}/{pn}")
    # the relations on a way from the parameter to the objective
    needed, todo = {obj}, [obj]
    while todo:
        h = todo.pop()
        for r in proper:
            if r.head.pred != h:
                continue
            for _, lit, _ in reads(r):
                if lit.pred not in needed:
                    needed.add(lit.pred)
                    todo.append(lit.pred)
    out = []
    if obj not in made:   # the seed: each value of the objective counts once
        ks = [Var(f"_K{i}") for i in range(on)]
        a = Var("_A")
        out.append(Rule(Atom(ADJ + obj, tuple(k for i, k in enumerate(ks) if i != value[obj]) + (Agg("sum", a),)),
                        [Atom(obj, tuple(ks)), Cmp("=", a, _c(1.0))]))
        made.add(obj)
    for r in proper:
        h = r.head.pred
        if h not in needed or h not in active:
            continue
        hv = _head_value(r, value[h])
        hkeys = tuple(t.var if isinstance(t, Agg) else t for c, t in enumerate(r.head.args) if c != value[h])
        g = Var("_Gad")
        for i, lit, v in reads(r):
            if lit.pred not in needed:
                continue
            key = (id(r), i)
            if key in made:
                continue
            d = diff(hv, v)
            if _is0(d):
                continue
            made.add(key)
            # (the atom's anonymous arguments named: they are the adjoint's keys)
            named = tuple(Var(f"_N{i}_{c}") if isinstance(t, Var) and t.name.startswith("_#") else t
                          for c, t in enumerate(lit.args))
            body = list(r.body)
            body[i] = Atom(lit.pred, named, lit.split)
            a = Var("_Aad")
            pkeys = tuple(t for c, t in enumerate(named) if c != value[lit.pred])
            keep = set(term_vars(d)) | {v for t in hkeys + pkeys for v in term_vars(t)}
            out.append(Rule(Atom(ADJ + lit.pred, pkeys + (Agg("sum", a),)),
                            [Atom(ADJ + h, hkeys + (g,))] + _prune(body, keep) + [Cmp("=", a, _mul(g, d))]))
    return out
