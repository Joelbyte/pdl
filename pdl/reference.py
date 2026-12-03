"""Naive tuple-at-a-time reference evaluator (pure Python, for testing only).

Covers the core language - negation, comparisons and arithmetic (integers, float32 floats,
sets), min / max / sum aggregates (body aggregates arrive desugared) - but not constraints
(';' is ignored) or compound terms in rules (ground ones are plain values). Strata are
evaluated in order (engine.stratify); min / max and plain predicates by naive iteration to a
fixpoint, summed strata by Kleene iteration.
"""
from __future__ import annotations

import operator

import numpy as np

from .engine import stratify
from . import arith
from . import builtins
from .builtins import mode_of
from .parser import SET_OPS, Agg, Atom, Call, Collect, Compound, String, Const, Struct, Neg, Program, Var, _vars, parse, set_op, solve_eq, term_vars


def _same(a, b):  # '=' is structural: 1 and 1.0 differ (as in Prolog unification)
    return type(a) is type(b) and a == b


def _unify_val(t, x, env) -> bool:
    """Bind a variable argument of a built-in call to a value (env changes), or check it."""
    if isinstance(t, Var):
        if t.name not in env:
            env[t.name] = x
            return True
        return _same(env[t.name], x)
    return isinstance(t, Const) and _same(t.value, x)


def _numeric(op):
    return lambda a, b: _num(a) and _num(b) and op(a, b)   # (arithmetic comparison: numbers only)


def _std(op):
    from . import order
    return lambda a, b: op(order.compare(a, b), 0)


_OPS = {"=": _same, "!=": lambda a, b: not _same(a, b), "<": _numeric(operator.lt), "<=": _numeric(operator.le),
        ">": _numeric(operator.gt), ">=": _numeric(operator.ge), "@<": _std(operator.lt),
        "@<=": _std(operator.le), "@>": _std(operator.gt), "@>=": _std(operator.ge)}


def _num(x):
    return type(x) in (int, float)


def _close(new, old, rtol=1e-12):
    """Kleene convergence: equal groups; equal ints; floats within rtol (they converge only in
    the limit on cyclic systems)."""
    if new.keys() != old.keys():
        return False
    for p in new:
        a, b = new[p], old[p]
        if a.keys() != b.keys():
            return False
        for g, x in a.items():
            y = b[g]
            if x != y and not (isinstance(x, float) and abs(x - y) <= rtol * abs(x)):
                return False
    return True


# integer arithmetic (-2^61 <= n < 2^61: a result outside fails; div / mod by 0 fail too). div
# rounds down and mod takes the divisor's sign, as in Prolog (and Python).
_ARITH = {"+": operator.add, "-": operator.sub, "*": operator.mul, "min": min, "max": max,
          "div": lambda a, b: a // b if b != 0 else None, "mod": lambda a, b: a % b if b != 0 else None}


def agg_specs(rules) -> dict[str, tuple[int, str]]:
    """pred -> (position, 'min' | 'max' | 'sum') for aggregated predicates."""
    out = {}
    for r in rules:
        for i, t in enumerate(r.head.args):
            if isinstance(t, Agg):
                if out.setdefault(r.head.pred, (i, t.op)) != (i, t.op):
                    raise ValueError(f"{r.head.pred}: conflicting min/max declarations")
    return out


def evaluate(program: Program | str, extra: dict[str, set[tuple]] | None = None,
             max_iterations: int = 10000) -> dict[str, set[tuple]]:
    """pred -> its set of tuples (values: int, float, str), for a program and extra base
    facts. max_iterations bounds the Kleene iteration of summed strata."""
    if isinstance(program, str):
        program = parse(program)
    db: dict[str, set[tuple]] = {}
    for f in program.facts:
        db.setdefault(f.pred, set()).add(tuple(t.value for t in f.args))
    for p, rows in (extra or {}).items():
        db.setdefault(p, set()).update(rows)
    rules = program.proper_rules
    aggs = agg_specs(rules)

    def better(op, a, b):
        """Is value a better than b for aggregate op (min / max)?"""
        return a < b if op == "min" else a > b

    def reduce(pred, rows):
        """Keep the best row per group (the non-aggregated columns)."""
        pos, op = aggs[pred]
        best = {}
        for row in rows:
            g = row[:pos] + row[pos + 1:]
            if g not in best or better(op, row[pos], best[g][pos]):
                best[g] = row
        return best

    sums = {p for p, (_, op) in aggs.items() if op == "sum"}
    base_sum = {}
    for p in sums:  # distinct facts of a summed predicate: their values add up
        acc = {}
        pos = aggs[p][0]
        for row in db.pop(p, set()):
            if _num(row[pos]):
                g = row[:pos] + row[pos + 1:]
                acc[g] = acc.get(g, 0) + row[pos]
        base_sum[p] = acc
    for p in aggs:
        if p in db and p not in sums:
            db[p] = set(reduce(p, db[p]).values())

    def rows_of(p, vals):
        """Rows of summed predicate p from {group: value} (a zero sum is no row)."""
        pos = aggs[p][0]
        return {g[:pos] + (v,) + g[pos:] for g, v in vals.items() if v != 0}

    def val(t, env):
        """The value of a term under env; None if it is undefined (the literal fails)."""
        if isinstance(t, Const):
            return t.value
        if isinstance(t, Var):
            return env[t.name]
        if isinstance(t, Agg):
            return env[t.var.name]
        if isinstance(t, Struct):
            args = [val(a, env) for a in t.args]
            return None if any(a is None for a in args) else Compound(t.functor, tuple(args))
        a, b = val(t.args[0], env), val(t.args[1], env)
        if t.op == "typeof":
            return None if a is None else 0 if type(a) is int else 3 if type(a) is float else \
                1 if isinstance(a, str) else 4 if isinstance(a, String) else 2
        if not (_num(a) and _num(b)):
            return None  # arithmetic on strings (or on a failed subterm) fails
        if t.op in arith.OPS:
            return arith.scalar(t.op, a, b)
        if t.op in ("div", "mod") and not (type(a) is int and type(b) is int):
            return None  # integers only
        if t.op in SET_OPS:  # sets: bitmask integers only
            return set_op(t.op, a, b) if type(a) is int and type(b) is int else None
        if t.op == "/":   # always float32; by 0 fails
            if b == 0:
                return None
            with np.errstate(over="ignore", invalid="ignore"):
                r = np.float32(np.float32(a) / np.float32(b))
            return float(r) + 0.0 if np.isfinite(r) else None
        if type(a) is int and type(b) is int:
            r = _ARITH[t.op](a, b)
            return r if r is not None and -(1 << 61) <= r < 1 << 61 else None
        with np.errstate(over="ignore", invalid="ignore"):  # float32, one rounding per operation
            r = np.float32(_ARITH[t.op](np.float32(a), np.float32(b)))
        return float(r) + 0.0 if np.isfinite(r) else None

    def match(atom, row, env):
        """env extended to unify atom with row, or None."""
        env = dict(env)
        for t, v in zip(atom.args, row):
            if isinstance(t, Const):
                if t.value != v:
                    return None
            elif t.name in env:
                if env[t.name] != v:
                    return None
            else:
                env[t.name] = v
        return env

    def solve(body, env):
        """The solutions (envs) of a body: join the atoms, then run the other literals in
        whatever order their variables become bound."""
        pos = [l for l in body if isinstance(l, Atom)]

        def rec(i, env):
            if i == len(pos):
                yield env
                return
            for row in db.get(pos[i].pred, ()):
                e = match(pos[i], row, env)
                if e is not None:
                    yield from rec(i + 1, e)

        def settle(env, rest):
            """The environments that pass (and extend env through) the literals in rest."""
            ok = True
            while rest and ok:  # '=' may bind; iterate until all checks are done
                progress = False
                for l in list(rest):
                    if isinstance(l, Collect):   # findall & co: the aux predicate's rows, folded
                        k, f = l.nkeys, l.nfree
                        if not _vars(l.args[:k]) <= env.keys():
                            continue
                        rest.remove(l)
                        keyv = [val(t, env) for t in l.args[:k]]
                        groups: dict = {}
                        for row in db.get(l.aux, ()):
                            if all(_same(a, b) for a, b in zip(row[:k], keyv)):
                                groups.setdefault(row[k:k + f], []).append(row[k + f:])
                        if not groups and f == 0 and l.kind in ("bag", "set", "count", "sum"):
                            groups[()] = []
                        for fr, part in groups.items():
                            res = builtins.fold(l.kind, [p[0] for p in part],
                                                [p[1] for p in part] if l.kind.endswith("_w") else None)
                            e2 = dict(env)
                            if res is not None and all(_unify_val(t, x, e2) for t, x in zip(l.args[k:], fr + (res,))):
                                yield from settle(e2, list(rest))
                        return
                    if isinstance(l, Call):   # a built-in (pdl/builtins.py): per solution
                        if mode_of(l, env.keys()) is None or l.neg and not \
                                {v for v in _vars(l.args) if not v.startswith("_#")} <= env.keys():
                            continue
                        rest.remove(l)
                        vals = [val(t, env) if term_vars(t) <= env.keys() else None for t in l.args]
                        found = False
                        for sol in builtins.solutions(l.name, len(l.args), vals):
                            e2 = dict(env)
                            if all(_unify_val(t, x, e2) for t, x in zip(l.args, sol)):
                                found = True
                                if l.neg:
                                    break
                                yield from settle(e2, list(rest))
                        if l.neg and not found:
                            yield from settle(env, rest)
                        return
                    if isinstance(l, Neg):
                        names = {t.name for t in l.atom.args if isinstance(t, Var) and not t.name.startswith("_#")}
                        if names <= env.keys():
                            rest.remove(l)
                            progress = True
                            if any(match(l.atom, row, env) is not None for row in db.get(l.atom.pred, ())):
                                ok = False
                                break
                        continue
                    lb = term_vars(l.left) <= env.keys()
                    rb = term_vars(l.right) <= env.keys()
                    if lb and rb:
                        rest.remove(l)
                        progress = True
                        a, b = val(l.left, env), val(l.right, env)
                        if a is None or b is None or not _OPS[l.op](a, b):
                            ok = False
                            break
                    elif l.op == "=" and (lb or rb) and isinstance(l.right if lb else l.left, Struct):
                        rest.remove(l)   # (a term taken apart)
                        progress = True
                        env = dict(env)
                        v, st = (val(l.left, env), l.right) if lb else (val(l.right, env), l.left)
                        if not (isinstance(v, Compound) and v.functor == st.functor and len(v.args) == len(st.args)
                                and all(_unify_val(t, x, env) for t, x in zip(st.args, v.args))):
                            ok = False
                            break
                    elif l.op == "=" and ((lb and isinstance(l.right, Var)) or (rb and isinstance(l.left, Var))):
                        rest.remove(l)
                        progress = True
                        env = dict(env)
                        v = val(l.left, env) if lb else val(l.right, env)
                        if v is None:
                            ok = False
                            break
                        env[(l.right if lb else l.left).name] = v
                    elif (sol := solve_eq(l, set(env))) is not None:  # e.g. I0 is I - 1, I0 known
                        rest.remove(l)
                        progress = True
                        env = dict(env)
                        v = val(sol[1], env)
                        env[sol[0]] = v
                        if v is None or val(l.left, env) is None or val(l.left, env) != val(l.right, env):
                            ok = False
                            break
                if not progress:
                    raise ValueError("unsafe rule")
            if ok:
                yield env

        for env in rec(0, env):
            yield from settle(env, [l for l in body if not isinstance(l, Atom)])

    for scc in stratify(rules):
        srules = [r for r in rules if r.head.pred in scc]
        if set(scc) & sums:  # Kleene iteration from 0: V <- facts + F(V), summing derivations
            vals = {p: {} for p in scc}
            for p in scc:
                db[p] = set()
            for _ in range(max_iterations + 1):
                new = {p: dict(base_sum.get(p, {})) for p in scc}
                for r in srules:
                    pos = aggs[r.head.pred][0]
                    acc = new[r.head.pred]
                    for env in solve(r.body, {}):  # every derivation, not just distinct heads
                        row = tuple(val(t, env) for t in r.head.args)
                        if _num(row[pos]):
                            g = row[:pos] + row[pos + 1:]
                            acc[g] = acc.get(g, 0) + row[pos]
                new = {p: {g: v for g, v in d.items() if v != 0} for p, d in new.items()}
                if _close(new, vals):
                    break
                vals = new
                for p in scc:
                    db[p] = rows_of(p, vals[p])
            else:
                raise RuntimeError(f"no fixpoint for {scc} (infinite counts?)")
            continue
        changed = True
        while changed:
            changed = False
            for r in srules:
                new = {tuple(val(t, env) for t in r.head.args) for env in solve(r.body, {})}
                tgt = db.setdefault(r.head.pred, set())
                if r.head.pred in aggs:  # replace a group's row only by a strictly better one
                    pos, op = aggs[r.head.pred]
                    cur = reduce(r.head.pred, tgt)
                    for g, row in reduce(r.head.pred, new).items():
                        if g not in cur or better(op, row[pos], cur[g][pos]):
                            if g in cur:
                                tgt.discard(cur[g])
                            tgt.add(row)
                            cur[g] = row
                            changed = True
                elif not new <= tgt:
                    tgt |= new
                    changed = True
    return db
