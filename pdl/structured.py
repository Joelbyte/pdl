"""Programs as data: build pdl's syntax tree directly from a structured description of the
rules, without text or parsing. library(gpu) (pdl/prolog/gpu.pl) translates Prolog clauses into
this form; it arrives in Python as nested lists (janus).

    rule      [Head, [Literal, ...]]                 (a fact: an empty body)
    atom      ["a", Pred, [Term, ...]]               (Pred/0: a propositional atom)
            | ["a", Pred, [Term, ...], M]          (constrained: the arguments after the first M)
    literal   atom | ["neg", atom] | ["cmp", Op, Term, Term]          Op: = != < <= > >=
    term      ["v", Name] | ["c", Value] | ["e", Op, [Term, Term]]    Op: + - * / div mod min max
            | ["f", Functor, [Term, ...]]           (a compound term; ["nil"]: the empty list)
            | ["agg", Op, Name]          (head only: min | max | sum of the variable Name)
            | ["bagg", Op, Term, [Literal, ...]]   (a body aggregate: Op over the literals' solutions)

Constants are integers, floats or strings (Prolog atoms). The rules go through
the same post-processing as parsed ones (compound terms flattened, body aggregates lifted,
head expressions bound, safety)."""
from __future__ import annotations

from .parser import (ARITH, NIL, PROP, Agg, Atom, BodyAgg, Cmp, Const, Expr, Neg, ParseError, Program, Var,
                     _Parser, _struct)

OPS = {"=", "!=", "<", "<=", ">", ">="}


def _term(t):
    """A structured term -> a parser term (ground compound terms fold into constants)."""
    tag = t[0]
    if tag == "v":
        return Var(str(t[1]))
    if tag == "c":
        v = t[1]
        if isinstance(v, bool) or not isinstance(v, (int, float, str)):
            raise ParseError(f"unsupported constant {v!r}")
        if isinstance(v, int) and not -(1 << 61) <= v < 1 << 61:
            raise ParseError(f"integers must be -2^61 <= n < 2^61: {v}")
        return Const(v)
    if tag == "e":
        op = str(t[1])
        if op not in ARITH:
            raise ParseError(f"unsupported arithmetic operator {op!r}")
        a, b = t[2]
        return Expr(op, (_term(a), _term(b)))
    if tag == "f":
        return _struct(str(t[1]), [_term(a) for a in t[2]])
    if tag == "nil":
        return Const(NIL)
    if tag == "agg":
        return Agg(str(t[1]), Var(str(t[2])))
    if tag == "bagg":
        return BodyAgg(str(t[1]), _term(t[2]), tuple(_literal(l) for l in t[3]))
    raise ParseError(f"unknown term {t!r}")


def _atom(a):
    """A structured atom -> Atom (Pred/0 as a propositional atom, like the parser's)."""
    if a[0] != "a":
        raise ParseError(f"expected an atom, got {a!r}")
    pred, args = str(a[1]), a[2]
    split = int(a[3]) if len(a) > 3 else None
    if not args and split is None:
        return Atom(pred + PROP, (Const(0),))
    return Atom(pred, tuple(_term(x) for x in args), split)


def _literal(l):
    """A structured literal -> Atom | Neg | Cmp."""
    tag = l[0]
    if tag == "a":
        return _atom(l)
    if tag == "neg":
        return Neg(_atom(l[1]))
    if tag == "cmp":
        op = str(l[1])
        if op not in OPS:
            raise ParseError(f"unsupported comparison {op!r}")
        return Cmp(op, _term(l[2]), _term(l[3]))
    raise ParseError(f"unknown literal {l!r}")


def program(rules: list, conditional: bool = False) -> Program:
    """The Program of a list of structured rules (conditional: see parser.parse)."""
    p = _Parser("", conditional)
    out = []
    for i, (head, body) in enumerate(rules, 1):
        out.append(p.finish_rule(_atom(head), [_literal(l) for l in body], f"rule {i}"))
        out += p.extra
        p.extra = []
    return Program(out)
