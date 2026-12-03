"""The standard order of terms (SWI-Prolog's): numbers < atoms < strings < compound terms.
Numbers compare by value (an integer and an equal float: the float first); atoms and strings
alphabetically (by character codes); compound terms by arity, then name, then arguments left
to right. [] is the atom '[]' here (SWI-Prolog 7 orders it among the atoms too).

compare(a, b) works on decoded values (int, float, str, parser.Compound, String) without
recursion along a list's spine, so long lists are fine. ranks() gives every distinct id of
some columns its rank in this order (the engine compares ranks: @<, compare/3, sort/2)."""
from __future__ import annotations

import functools

import numpy as np

from .parser import NIL, Compound


def _kind(v) -> int:
    if isinstance(v, bool):
        return 1
    if isinstance(v, (int, float)):
        return 0
    if isinstance(v, str):
        return 1
    if isinstance(v, Compound):
        return 1 if v == NIL or not v.args else 3
    return 2   # (a string)


def _text(v) -> str:
    if isinstance(v, str):
        return v
    if isinstance(v, Compound):
        return v.functor
    return v.text   # (a String)


def compare(a, b) -> int:
    """-1, 0 or 1: a before, equal to, or after b in the standard order."""
    stack = [(a, b)]
    while stack:
        x, y = stack.pop()
        kx, ky = _kind(x), _kind(y)
        if kx != ky:
            return -1 if kx < ky else 1
        if kx == 0:
            if x != y:
                return -1 if x < y else 1
            fx, fy = isinstance(x, float), isinstance(y, float)
            if fx != fy:
                return -1 if fx else 1
            continue
        if kx in (1, 2):
            tx, ty = _text(x), _text(y)
            if tx != ty:
                return -1 if tx < ty else 1
            continue
        if len(x.args) != len(y.args):
            return -1 if len(x.args) < len(y.args) else 1
        if x.functor != y.functor:
            return -1 if x.functor < y.functor else 1
        # arguments left to right: pushed in reverse (the last - a list's tail - last)
        for p, q in reversed(list(zip(x.args, y.args))):
            stack.append((p, q))
    return 0


key = functools.cmp_to_key(compare)


def ranks(symbols, ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(the distinct ids, sorted, and the rank of each in the standard order)."""
    uniq = np.unique(ids)
    vals = [symbols.decode(int(i)) for i in uniq]
    order = sorted(range(len(uniq)), key=lambda k: key(vals[k]))
    rank = np.empty(len(uniq), np.int64)
    r = 0
    for pos, k in enumerate(order):
        if pos and compare(vals[order[pos - 1]], vals[k]) != 0:
            r += 1
        rank[k] = r
    return uniq, rank
