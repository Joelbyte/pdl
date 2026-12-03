"""Built-in predicates: SWI-Prolog's pure ones, computed on the host, a distinct input at a
time (the engine binds their outputs for every row with that input; engine._call_g).

A built-in has modes: the argument positions that must be bound for it to run. Its function
gets the arguments' values (None where unbound) and yields complete solutions (a value per
argument). Values are those of pdl: int, float, str (an atom), parser.Compound (lists are
'[|]'/2 cells ending in NIL).

A program's own predicate of the same name and arity wins (resolve_builtins in pdl/parser.py
turns only undefined ones into calls). Modes that would make non-ground terms (length(L, 3)
with L unbound, functor(T, f, 2)) are not built-ins: they are refused when no mode applies.
"""
from __future__ import annotations

import itertools

from .parser import NIL, Compound, String

MAX_SOLUTIONS = 1 << 24   # (one call: between(1, 10^12, X) is an error, not a hang)


class BuiltinError(ValueError):
    """A built-in called in a way it cannot run."""


# ----------------------------------------------------------------------------- values
def is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def to_list(v):
    """A proper list's elements (a Python list), or None."""
    out = []
    while isinstance(v, Compound) and v.functor == "[|]" and len(v.args) == 2:
        out.append(v.args[0])
        v = v.args[1]
    return out if v == NIL else None


def mk_list(items, tail=NIL):
    for x in reversed(list(items)):
        tail = Compound("[|]", (x, tail))
    return tail


def is_atom(v) -> bool:
    return isinstance(v, str) or v == NIL


def atom_text(v):
    """The text of an atom, a string, or a number (as atom_length/2 and friends take it)."""
    if isinstance(v, str):
        return v
    if hasattr(v, "text"):   # (a string)
        return v.text
    if v == NIL:
        return "[]"
    if is_num(v):
        return _num_text(v)
    return None


def _num_text(v) -> str:
    from .parser import _float_text
    return _float_text(v) if isinstance(v, float) else str(v)


def parse_number(text):
    """A number read from text (as atom_number/2 reads it), or None."""
    from .reader import Reader, RNum, ReadError
    try:
        t = Reader(text.strip()).read_term()
    except (ReadError, Exception):
        return None
    return t.value if isinstance(t, RNum) else None


# ----------------------------------------------------------------------------- registry
BUILTINS: dict = {}


def builtin(name, arity, *modes):
    """Register f as name/arity, runnable with any of the modes (sets of bound positions)."""
    def deco(f):
        BUILTINS[(name, arity)] = (tuple(frozenset(m) for m in modes), f)
        return f
    return deco


def mode_of(call, bound) -> frozenset | None:
    """The first mode of a call whose positions are bound (arguments ground under `bound`)."""
    from .parser import term_vars
    if getattr(call, "modes", None) is not None:   # (an external predicate: its declared mode)
        entry = ((call.modes,),)
    else:
        entry = BUILTINS.get((call.name, len(call.args)))
    if entry is None:
        return None
    ground = {i for i, a in enumerate(call.args) if term_vars(a) <= set(bound)}
    for m in entry[0]:
        if m <= ground:
            return m
    return None


def solutions(name, arity, vals):
    """The solutions of name/arity with these values (None: unbound)."""
    out = list(itertools.islice(BUILTINS[(name, arity)][1](*vals), MAX_SOLUTIONS + 1))
    if len(out) > MAX_SOLUTIONS:
        raise BuiltinError(f"{name}/{arity}: more than {MAX_SOLUTIONS} solutions for one call")
    return out


def _check(vals, sol):
    """A solution, if it agrees with the bound values."""
    from .order import compare
    for v, s in zip(vals, sol):
        if v is not None and (type(v) is not type(s) or compare(v, s) != 0):
            return None
    return sol


def _one(vals, *sol):
    s = _check(vals, sol)
    return [s] if s is not None else []


# ----------------------------------------------------------------------------- aggregates
def fold(kind, vals, wits=None):
    """findall / aggregate_all / bagof / setof: the result for one group's solutions (values,
    and witnesses for max_w / min_w), or None (no result: the group fails)."""
    from .order import compare, key
    if kind == "count":
        return len(vals)
    if kind == "sum":
        return sum(vals) if all(is_num(v) for v in vals) else None
    if kind in ("bag", "bagof"):
        return mk_list(sorted(vals, key=key)) if vals or kind == "bag" else None
    if kind in ("set", "setof"):
        out = []
        for v in sorted(vals, key=key):
            if not out or compare(out[-1], v) != 0:
                out.append(v)
        return mk_list(out) if out or kind == "set" else None
    if not vals:
        return None
    num = all(is_num(v) for v in vals)
    pick = max if kind.startswith("max") else min
    if kind in ("max", "min"):
        return pick(vals) if num else pick(vals, key=key)
    # max(X, W): the best value, with the first witness (standard order) among its ties
    best = pick(vals) if num else pick(vals, key=key)
    ws = sorted((w for v, w in zip(vals, wits) if (v == best if num else compare(v, best) == 0)), key=key)
    return Compound(kind[:3], (best, ws[0]))


def fold_group(kind, symbols, part):
    """fold() on a group of an aux relation's rows (ids): value[, witness], locals.."""
    vals = [symbols.decode(int(i)) for i in part[:, 0]]
    wits = [symbols.decode(int(i)) for i in part[:, 1]] if kind.endswith("_w") else None
    return fold(kind, vals, wits)


# ----------------------------------------------------------------------------- numbers
ARITH_FUNCTORS = {"+", "-", "*", "/", "//", "mod", "rem", "div", "min", "max", "abs", "sign", "**", "^", ">>", "<<",
                  "/\\", "\\/", "xor", "\\"}


NUMERIC = {("between", 3), ("succ", 2), ("plus", 3), ("numlist", 3)}   # (numbers in, numbers out: parser._check_calls too)


def numbers_only(name, *vals):
    """A number expected and an arithmetic term given (between(-R, R, X): the term -(R), as
    SWI-Prolog reads it too, which says so - a type error): an error naming the fix, not a
    silent failure. (Other wrong types fail, as before.)"""
    for v in vals:
        if isinstance(v, Compound) and v.functor in ARITH_FUNCTORS:
            raise BuiltinError(f"{name}: {v} is a term, not a number - built-ins do not evaluate arithmetic: "
                               f"compute it first (N is {v}) and pass N")


@builtin("between", 3, {0, 1})
def _between(lo, hi, x):
    numbers_only("between/3", lo, hi, x)
    if not (is_int(lo) and (is_int(hi) or hi in ("inf", "infinite"))):
        return
    if x is not None:
        if is_int(x) and lo <= x and (not is_int(hi) or x <= hi):
            yield (lo, hi, x)
        return
    if not is_int(hi):
        raise BuiltinError("between/3 with an infinite bound generates without end")
    for v in range(lo, hi + 1):
        yield (lo, hi, v)


@builtin("succ", 2, {0}, {1})
def _succ(a, b):
    numbers_only("succ/2", a, b)
    if a is not None:
        return _one((a, b), a, a + 1) if is_int(a) and a >= 0 else []
    return _one((a, b), b - 1, b) if is_int(b) and b > 0 else []


@builtin("plus", 3, {0, 1}, {0, 2}, {1, 2})
def _plus(a, b, c):
    numbers_only("plus/3", a, b, c)
    if not all(v is None or is_num(v) for v in (a, b, c)):
        return []
    if c is None:
        return _one((a, b, c), a, b, a + b)
    if b is None:
        return _one((a, b, c), a, c - a, c)
    return _one((a, b, c), c - b, b, c)


# ----------------------------------------------------------------------------- lists
@builtin("length", 2, {0})
def _length(lst, n):
    items = to_list(lst)
    return _one((lst, n), lst, len(items)) if items is not None else []


@builtin("is_list", 1, {0})
def _is_list(lst):
    return [(lst,)] if to_list(lst) is not None else []


@builtin("member", 2, {1})
def _member(x, lst):
    items = to_list(lst)
    for v in (items or []):
        s = _check((x, lst), (v, lst))
        if s is not None:
            yield s


@builtin("memberchk", 2, {0, 1})
def _memberchk(x, lst):
    items = to_list(lst) or []
    return [(x, lst)] if any(_check((x,), (v,)) for v in items) else []


@builtin("append", 3, {0, 1}, {2})
def _append(a, b, c):
    if c is None:
        la = to_list(a)
        return _one((a, b, c), a, b, mk_list(la, b)) if la is not None else []
    lc = to_list(c)
    if lc is None:
        return []
    return [s for s in (_check((a, b, c), (mk_list(lc[:i]), mk_list(lc[i:]), c)) for i in range(len(lc) + 1))
            if s is not None]


@builtin("reverse", 2, {0}, {1})
def _reverse(a, b):
    if a is not None:
        la = to_list(a)
        return _one((a, b), a, mk_list(reversed(la))) if la is not None else []
    lb = to_list(b)
    return _one((a, b), mk_list(reversed(lb)), b) if lb is not None else []


@builtin("nth0", 3, {0, 1}, {1})
def _nth0(i, lst, x, base=0):
    items = to_list(lst)
    if items is None:
        return
    if i is not None:
        if is_int(i) and 0 <= i - base < len(items):
            s = _check((i, lst, x), (i, lst, items[i - base]))
            if s is not None:
                yield s
        return
    for k, v in enumerate(items):
        s = _check((i, lst, x), (k + base, lst, v))
        if s is not None:
            yield s


@builtin("nth1", 3, {0, 1}, {1})
def _nth1(i, lst, x):
    return _nth0(i, lst, x, base=1)


@builtin("last", 2, {0})
def _last(lst, x):
    items = to_list(lst)
    return _one((lst, x), lst, items[-1]) if items else []


def _numbers(lst):
    items = to_list(lst)
    return items if items is not None and all(is_num(v) for v in items) else None


@builtin("sum_list", 2, {0})
def _sum_list(lst, s):
    items = _numbers(lst)
    return _one((lst, s), lst, sum(items) if items else 0) if items is not None else []


BUILTINS[("sumlist", 2)] = BUILTINS[("sum_list", 2)]


@builtin("max_list", 2, {0})
def _max_list(lst, m):
    items = _numbers(lst)
    return _one((lst, m), lst, max(items)) if items else []


@builtin("min_list", 2, {0})
def _min_list(lst, m):
    items = _numbers(lst)
    return _one((lst, m), lst, min(items)) if items else []


@builtin("max_member", 2, {1})
def _max_member(m, lst):
    from .order import key
    items = to_list(lst)
    return _one((m, lst), max(items, key=key), lst) if items else []


@builtin("min_member", 2, {1})
def _min_member(m, lst):
    from .order import key
    items = to_list(lst)
    return _one((m, lst), min(items, key=key), lst) if items else []


@builtin("numlist", 3, {0, 1})
def _numlist(lo, hi, lst):
    numbers_only("numlist/3", lo, hi)
    if not (is_int(lo) and is_int(hi)) or hi - lo > MAX_SOLUTIONS:
        return []
    return _one((lo, hi, lst), lo, hi, mk_list(range(lo, hi + 1)))


@builtin("msort", 2, {0})
def _msort(lst, out):
    from .order import key
    items = to_list(lst)
    return _one((lst, out), lst, mk_list(sorted(items, key=key))) if items is not None else []


@builtin("sort", 2, {0})
def _sort(lst, out):
    from .order import compare, key
    items = to_list(lst)
    if items is None:
        return []
    srt, uniq = sorted(items, key=key), []
    for v in srt:
        if not uniq or compare(uniq[-1], v) != 0:
            uniq.append(v)
    return _one((lst, out), lst, mk_list(uniq))


@builtin("sort", 4, {0, 1, 2})
def _sort4(k, order_, lst, out):
    from .order import compare, key
    items = to_list(lst)
    if items is None or not is_int(k) or order_ not in ("@<", "@>", "@=<", "@>="):
        return []

    def field(v):
        if k == 0:
            return v
        return v.args[k - 1] if isinstance(v, Compound) and len(v.args) >= k else None
    if any(field(v) is None for v in items):
        return []
    srt = sorted(items, key=lambda v: key(field(v)), reverse=order_ in ("@>", "@>="))
    if order_ in ("@<", "@>"):   # (duplicates of the key removed)
        uniq = []
        for v in srt:
            if not uniq or compare(field(uniq[-1]), field(v)) != 0:
                uniq.append(v)
        srt = uniq
    return _one((k, order_, lst, out), k, order_, lst, mk_list(srt))


@builtin("predsort", 3)
def _predsort(*_):
    return []


del BUILTINS[("predsort", 3)]   # (a closure: not a built-in here)


@builtin("keysort", 2, {0})
def _keysort(lst, out):
    from .order import key
    items = to_list(lst)
    if items is None or not all(isinstance(v, Compound) and v.functor == "-" and len(v.args) == 2 for v in items):
        return []
    return _one((lst, out), lst, mk_list(sorted(items, key=lambda v: key(v.args[0]))))


@builtin("list_to_set", 2, {0})
def _list_to_set(lst, out):
    from .order import compare
    items = to_list(lst)
    if items is None:
        return []
    uniq = []
    for v in items:
        if not any(compare(u, v) == 0 for u in uniq):
            uniq.append(v)
    return _one((lst, out), lst, mk_list(uniq))


@builtin("select", 3, {1})
def _select(x, lst, rest):
    items = to_list(lst)
    for i, v in enumerate(items or []):
        s = _check((x, lst, rest), (v, lst, mk_list(items[:i] + items[i + 1:])))
        if s is not None:
            yield s


def _same(a, b):
    from .order import compare
    return type(a) is type(b) and compare(a, b) == 0


@builtin("subtract", 3, {0, 1})
def _subtract(a, b, c):
    la, lb = to_list(a), to_list(b)
    if la is None or lb is None:
        return []
    return _one((a, b, c), a, b, mk_list([v for v in la if not any(_same(v, w) for w in lb)]))


@builtin("intersection", 3, {0, 1})
def _intersection(a, b, c):
    la, lb = to_list(a), to_list(b)
    if la is None or lb is None:
        return []
    return _one((a, b, c), a, b, mk_list([v for v in la if any(_same(v, w) for w in lb)]))


@builtin("union", 3, {0, 1})
def _union(a, b, c):
    la, lb = to_list(a), to_list(b)
    if la is None or lb is None:
        return []
    return _one((a, b, c), a, b, mk_list([v for v in la if not any(_same(v, w) for w in lb)] + lb))


@builtin("delete", 3, {0, 1})
def _delete(a, x, c):
    la = to_list(a)
    if la is None:
        return []
    return _one((a, x, c), a, x, mk_list([v for v in la if not _same(v, x)]))


@builtin("exclude_one", 3)
def _unused(*_):
    return []


del BUILTINS[("exclude_one", 3)]


@builtin("pairs_keys_values", 3, {0}, {1, 2})
def _pkv(pairs, keys, values):
    if pairs is not None:
        items = to_list(pairs)
        if items is None or not all(isinstance(v, Compound) and v.functor == "-" and len(v.args) == 2 for v in items):
            return []
        return _one((pairs, keys, values), pairs, mk_list(v.args[0] for v in items), mk_list(v.args[1] for v in items))
    ks, vs = to_list(keys), to_list(values)
    if ks is None or vs is None or len(ks) != len(vs):
        return []
    return _one((pairs, keys, values), mk_list(Compound("-", (k, v)) for k, v in zip(ks, vs)), keys, values)


@builtin("pairs_keys", 2, {0})
def _pk(pairs, keys):
    items = to_list(pairs)
    if items is None or not all(isinstance(v, Compound) and v.functor == "-" and len(v.args) == 2 for v in items):
        return []
    return _one((pairs, keys), pairs, mk_list(v.args[0] for v in items))


@builtin("pairs_values", 2, {0})
def _pv(pairs, values):
    items = to_list(pairs)
    if items is None or not all(isinstance(v, Compound) and v.functor == "-" and len(v.args) == 2 for v in items):
        return []
    return _one((pairs, values), pairs, mk_list(v.args[1] for v in items))


@builtin("permutation", 2, {0})
def _permutation(a, b):
    items = to_list(a)
    if items is None:
        return
    if len(items) > 10:
        raise BuiltinError("permutation/2 of more than 10 elements: too many solutions")
    seen = set()
    for p in itertools.permutations(items):
        lst = mk_list(p)
        if lst not in seen:
            seen.add(lst)
            s = _check((a, b), (a, lst))
            if s is not None:
                yield s


@builtin("flatten", 2, {0})
def _flatten(a, b):
    out, stack = [], [a]
    while stack:
        x = stack.pop()
        items = to_list(x)
        if items is not None:
            stack.extend(reversed(items))
        else:
            out.append(x)
    return _one((a, b), a, mk_list(out))


@builtin("nextto", 3, {2})
def _nextto(x, y, lst):
    items = to_list(lst) or []
    for u, v in zip(items, items[1:]):
        s = _check((x, y, lst), (u, v, lst))
        if s is not None:
            yield s


def _ordset(v):
    from .order import compare, key
    items = to_list(v)
    if items is None:
        return None
    out = []
    for x in sorted(items, key=key):
        if not out or compare(out[-1], x) != 0:
            out.append(x)
    return out


@builtin("list_to_ord_set", 2, {0})
def _list_to_ord_set(a, b):
    o = _ordset(a)
    return _one((a, b), a, mk_list(o)) if o is not None else []


def _ord2(name, f):
    def run(a, b, c):
        oa, ob = _ordset(a), _ordset(b)
        if oa is None or ob is None:
            return []
        return _one((a, b, c), a, b, mk_list(_ordset(mk_list(f(oa, ob)))))
    BUILTINS[(name, 3)] = ((frozenset({0, 1}),), run)


_ord2("ord_union", lambda a, b: a + b)
_ord2("ord_subtract", lambda a, b: [x for x in a if not any(_same(x, y) for y in b)])
_ord2("ord_intersection", lambda a, b: [x for x in a if any(_same(x, y) for y in b)])
BUILTINS[("ord_add_element", 3)] = ((frozenset({0, 1}),), lambda a, x, c: _one(
    (a, x, c), a, x, mk_list(_ordset(mk_list((_ordset(a) or []) + [x])))) if _ordset(a) is not None else [])
BUILTINS[("ord_del_element", 3)] = ((frozenset({0, 1}),), lambda a, x, c: _one(
    (a, x, c), a, x, mk_list([y for y in _ordset(a) if not _same(x, y)])) if _ordset(a) is not None else [])
BUILTINS[("ord_memberchk", 2)] = BUILTINS[("memberchk", 2)]
BUILTINS[("ord_subset", 2)] = ((frozenset({0, 1}),), lambda a, b: [(a, b)] if _ordset(a) is not None and
                               _ordset(b) is not None and all(any(_same(x, y) for y in _ordset(b))
                                                              for x in _ordset(a)) else [])


# ----------------------------------------------------------------------------- terms
@builtin("compare", 3, {1, 2})
def _compare(o, a, b):
    from .order import compare
    c = compare(a, b)
    return _one((o, a, b), "<" if c < 0 else ">" if c > 0 else "=", a, b)


@builtin("functor", 3, {0}, {1, 2})
def _functor(t, name, n):
    if t is not None:
        if isinstance(t, Compound) and t.args:
            return _one((t, name, n), t, t.functor, len(t.args))
        return _one((t, name, n), t, t, 0)   # (atomic: itself, arity 0)
    if is_int(n) and n == 0 and (is_atom(name) or is_num(name)):
        return _one((t, name, n), name, name, 0)
    return []   # (a compound of fresh variables is not ground)


@builtin("arg", 3, {0, 1}, {1})
def _arg(n, t, a):
    if not (isinstance(t, Compound) and t.args):
        return
    for k, v in enumerate(t.args, 1):
        if n is None or n == k:
            s = _check((n, t, a), (k, t, v))
            if s is not None:
                yield s


@builtin("=..", 2, {0}, {1})
def _univ(t, lst):
    if t is not None:
        if isinstance(t, Compound) and t.args:
            return _one((t, lst), t, mk_list([t.functor, *t.args]))
        return _one((t, lst), t, mk_list([t]))
    items = to_list(lst)
    if not items:
        return []
    if len(items) == 1:
        return _one((t, lst), items[0], lst)
    if not is_atom(items[0]):
        return []
    return _one((t, lst), Compound(atom_text(items[0]), tuple(items[1:])), lst)


@builtin("copy_term", 2, {0}, {1})
def _copy_term(a, b):
    v = a if a is not None else b
    return _one((a, b), v, v)


def _test(f):
    def run(v):
        return [(v,)] if f(v) else []
    return run


BUILTINS[("callable", 1)] = ((frozenset({0}),), _test(lambda v: is_atom(v) or (isinstance(v, Compound) and bool(v.args))))
BUILTINS[("ground", 1)] = ((frozenset({0}),), _test(lambda v: True))
BUILTINS[("nonvar", 1)] = ((frozenset({0}),), _test(lambda v: True))


# ----------------------------------------------------------------------------- atoms
def _chars(text):
    return mk_list(list(text))


@builtin("atom_length", 2, {0})
def _atom_length(a, n):
    t = atom_text(a)
    return _one((a, n), a, len(t)) if t is not None else []


@builtin("atom_concat", 3, {0, 1}, {2})
def _atom_concat(a, b, c):
    if c is None:
        ta, tb = atom_text(a), atom_text(b)
        return _one((a, b, c), a, b, ta + tb) if ta is not None and tb is not None else []
    tc = atom_text(c)
    if tc is None:
        return []
    return [s for s in (_check((a, b, c), (tc[:i], tc[i:], c)) for i in range(len(tc) + 1)) if s is not None]


@builtin("sub_atom", 5, {0, 4}, {0})
def _sub_atom(a, before, length, after, sub):
    t = atom_text(a)
    if t is None:
        return
    n, vals = len(t), (a, before, length, after, sub)
    if sub is not None and atom_text(sub) is not None:   # (a known part: its occurrences, found -
        st = atom_text(sub)                               # str.find, not every place tried)
        m = len(st)
        if type(before) is int:   # (and where it starts: one place to look)
            starts = [before] if 0 <= before <= n and t.startswith(st, before) else []
        else:
            starts, i = [], t.find(st)
            while i != -1:
                starts.append(i)
                i = t.find(st, i + 1)
        for i in starts:
            s = _check(vals, (a, i, m, n - i - m, sub))
            if s is not None:
                yield s
        return
    # The part unknown: two of Before, Length, After fix it (one substring); one of them, a line of
    # them; none, every substring (n^2, as it must be). (A bound one not an integer: nothing.)
    if any(v is not None and type(v) is not int for v in (before, length, after)):
        return
    if before is not None and length is not None:
        cands = [(before, length)]
    elif before is not None and after is not None:
        cands = [(before, n - before - after)]
    elif length is not None and after is not None:
        cands = [(n - length - after, length)]
    elif before is not None:
        cands = ((before, k) for k in range(n - before + 1))
    elif length is not None:
        cands = ((i, length) for i in range(n - length + 1))
    elif after is not None:
        cands = ((i, n - after - i) for i in range(n - after + 1))
    else:
        cands = ((i, k) for i in range(n + 1) for k in range(n - i + 1))
    for i, k in cands:
        if 0 <= i and 0 <= k and i + k <= n:
            s = _check(vals, (a, i, k, n - i - k, t[i:i + k]))
            if s is not None:
                yield s


@builtin("atom_chars", 2, {0}, {1})
def _atom_chars(a, cs):
    if a is not None:
        t = atom_text(a)
        return _one((a, cs), a, _chars(t)) if t is not None else []
    items = to_list(cs)
    if items is None or not all(isinstance(c, str) and len(c) == 1 for c in items):
        return []
    return _one((a, cs), "".join(items), cs)


@builtin("atom_codes", 2, {0}, {1})
def _atom_codes(a, cs):
    if a is not None:
        t = atom_text(a)
        return _one((a, cs), a, mk_list(ord(c) for c in t)) if t is not None else []
    items = to_list(cs)
    if items is None or not all(is_int(c) and 0 <= c < 0x110000 for c in items):
        return []
    return _one((a, cs), "".join(map(chr, items)), cs)


@builtin("char_code", 2, {0}, {1})
def _char_code(c, n):
    if c is not None:
        return _one((c, n), c, ord(c)) if isinstance(c, str) and len(c) == 1 else []
    return _one((c, n), chr(n), n) if is_int(n) and 0 <= n < 0x110000 else []


def _number_from(text):
    v = parse_number(text) if text is not None else None
    return v


@builtin("number_codes", 2, {0}, {1})
def _number_codes(x, cs):
    if x is not None:
        return _one((x, cs), x, mk_list(ord(c) for c in _num_text(x))) if is_num(x) else []
    items = to_list(cs)
    if items is None or not all(is_int(c) for c in items):
        return []
    v = _number_from("".join(map(chr, items)))
    return _one((x, cs), v, cs) if v is not None else []


@builtin("number_chars", 2, {0}, {1})
def _number_chars(x, cs):
    if x is not None:
        return _one((x, cs), x, _chars(_num_text(x))) if is_num(x) else []
    items = to_list(cs)
    if items is None or not all(isinstance(c, str) for c in items):
        return []
    v = _number_from("".join(items))
    return _one((x, cs), v, cs) if v is not None else []


@builtin("atom_number", 2, {0}, {1})
def _atom_number(a, x):
    if a is not None:
        t = atom_text(a) if isinstance(a, str) else None
        v = _number_from(t) if t is not None else None
        return _one((a, x), a, v) if v is not None else []
    return _one((a, x), _num_text(x), x) if is_num(x) else []


@builtin("upcase_atom", 2, {0})
def _upcase(a, b):
    t = atom_text(a)
    return _one((a, b), a, t.upper()) if t is not None else []


@builtin("downcase_atom", 2, {0})
def _downcase(a, b):
    t = atom_text(a)
    return _one((a, b), a, t.lower()) if t is not None else []


@builtin("term_to_atom", 2, {0}, {1})
def _term_to_atom(t, a):
    from .parser import _value_text
    if t is not None:
        return _one((t, a), t, _value_text(t))
    v = _read_ground(atom_text(a))
    return _one((t, a), v, a) if v is not None else []


def _read_ground(text):
    """A ground term read from text (the value), or None."""
    if text is None:
        return None
    from .parser import Const, ParseError, _Parser
    from .reader import Reader, ReadError
    try:
        rt = Reader(text, double_quotes="string").read_term()
        p = _Parser("")
        v = p.term(rt)
    except (ReadError, ParseError, Exception):
        return None
    return v.value if isinstance(v, Const) else None


# ----------------------------------------------------------------------------- strings
def _text_of(v):
    """The text of an atom, string, number, or code or char list (as SWI's string
    predicates take text), or None."""
    t = atom_text(v)
    if t is not None:
        return t
    items = to_list(v)
    if items is None:
        return None
    if all(is_int(c) and 0 <= c < 0x110000 for c in items):
        return "".join(map(chr, items))
    if all(isinstance(c, str) and len(c) == 1 for c in items):
        return "".join(items)
    return None


@builtin("string_concat", 3, {0, 1}, {2})
def _string_concat(a, b, c):
    if c is None:
        ta, tb = _text_of(a), _text_of(b)
        return _one((a, b, c), a, b, String(ta + tb)) if ta is not None and tb is not None else []
    tc = _text_of(c)
    if tc is None:
        return []
    return [s for s in (_check((a, b, c), (String(tc[:i]), String(tc[i:]), c)) for i in range(len(tc) + 1))
            if s is not None]


@builtin("string_length", 2, {0})
def _string_length(s, n):
    t = _text_of(s)
    return _one((s, n), s, len(t)) if t is not None else []


@builtin("string_chars", 2, {0}, {1})
def _string_chars(s, cs):
    if s is not None:
        t = _text_of(s)
        return _one((s, cs), s, mk_list(list(t))) if t is not None else []
    t = _text_of(cs)
    return _one((s, cs), String(t), cs) if t is not None else []


@builtin("string_codes", 2, {0}, {1})
def _string_codes(s, cs):
    if s is not None:
        t = _text_of(s)
        return _one((s, cs), s, mk_list(ord(c) for c in t)) if t is not None else []
    t = _text_of(cs)
    return _one((s, cs), String(t), cs) if t is not None else []


@builtin("string_to_atom", 2, {0}, {1})
def _string_to_atom(s, a):
    if s is not None:
        t = _text_of(s)
        return _one((s, a), s, t) if t is not None else []
    t = atom_text(a)
    return _one((s, a), String(t), a) if t is not None else []


@builtin("atom_string", 2, {0}, {1})
def _atom_string(a, s):
    if a is not None:
        t = atom_text(a)
        return _one((a, s), a, String(t)) if t is not None else []
    t = _text_of(s)
    return _one((a, s), t, s) if t is not None else []


@builtin("number_string", 2, {1}, {0})
def _number_string(x, s):
    if s is not None:
        t = _text_of(s)
        v = parse_number(t) if t is not None else None
        return _one((x, s), v, s) if v is not None else []
    return _one((x, s), x, String(_num_text(x))) if is_num(x) else []


@builtin("term_string", 2, {0}, {1})
def _term_string(t, s):
    from .parser import _value_text
    if t is not None:
        return _one((t, s), t, String(_value_text(t)))
    v = _read_ground(_text_of(s))
    return _one((t, s), v, s) if v is not None else []


@builtin("string_lower", 2, {0})
def _string_lower(s, out):
    t = _text_of(s)
    return _one((s, out), s, String(t.lower())) if t is not None else []


@builtin("string_upper", 2, {0})
def _string_upper(s, out):
    t = _text_of(s)
    return _one((s, out), s, String(t.upper())) if t is not None else []


@builtin("string_code", 3, {0, 1})
def _string_code(i, s, c):
    t = _text_of(s)
    if t is None or not is_int(i) or not 1 <= i <= len(t):
        return []
    return _one((i, s, c), i, s, ord(t[i - 1]))


@builtin("sub_string", 5, {0, 4}, {0})   # (the part given: its occurrences, as given - an atom too)
def _sub_string(s, before, length, after, sub):
    t = _text_of(s)
    if t is None:
        return
    vals = (s, before, length, after, None if sub is None else String(_text_of(sub) or ""))
    for sol in _sub_atom(t, before, length, after, None if sub is None else _text_of(sub)):
        res = (s, sol[1], sol[2], sol[3], String(sol[4]))
        if _check(vals, res) is not None:   # (a part given - an atom, as SWI takes text: given back as it came,
            yield res if sub is None else res[:4] + (sub,)   # or the row would not match the value bound)


@builtin("split_string", 4, {0, 1, 2})
def _split_string(s, seps, pad, out):
    t, sp, pd = _text_of(s), _text_of(seps), _text_of(pad)
    if t is None or sp is None or pd is None:
        return []
    parts, cur = [], ""
    for ch in t:
        if ch in sp:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return _one((s, seps, pad, out), s, seps, pad, mk_list(String(p.strip(pd) if pd else p) for p in parts))


@builtin("text_concat", 3, {0, 1}, {2})
def _text_concat(a, b, c):
    if isinstance(a, String) or isinstance(b, String) or isinstance(c, String):
        return _string_concat(a, b, c)
    return _atom_concat(a, b, c)


def _texts(lst):
    """The texts of a proper list of atoms, strings and numbers (atomic_list_concat's), or None."""
    items = to_list(lst)
    if items is None:
        return None
    texts = [atom_text(x) for x in items]
    return None if any(t is None for t in texts) else texts


@builtin("atomics_to_string", 2, {0})
def _atomics_to_string(lst, s):
    """atomics_to_string([N, " clones of ", K], S): the parts' texts, one after another, a string."""
    ts = _texts(lst)
    return _one((lst, s), lst, String("".join(ts))) if ts is not None else []


@builtin("atomic_list_concat", 2, {0})
def _atomic_list_concat2(lst, a):
    ts = _texts(lst)
    return _one((lst, a), lst, "".join(ts)) if ts is not None else []


@builtin("atomic_list_concat", 3, {0, 1}, {1, 2})
def _atomic_list_concat3(lst, sep, a):
    """The parts joined by Sep, an atom; or (Atom and Sep given) Atom split at Sep, as atoms."""
    sp = atom_text(sep)
    if sp is None:
        return []
    if lst is not None and to_list(lst) is not None and all(atom_text(x) is not None for x in to_list(lst)):
        return _one((lst, sep, a), lst, sep, sp.join(_texts(lst)))
    t = atom_text(a)
    if t is None or not sp:
        return []
    return _one((lst, sep, a), mk_list(t.split(sp)), sep, a)
