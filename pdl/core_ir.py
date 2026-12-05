"""A stratum's rules as the Rust core's IR (core/: the tuple-at-a-time path in Rust).

The plan is the small path's (pdl/small.py): per rule a first pass over the full relations and,
per body atom of the stratum, a variant that starts from one new tuple; the literals in the
small path's order (tests as soon as their variables are bound, then equations that bind, then
the atom with the most bound arguments - after the atoms of at most one fact: parser.single_rows).
Values are the engine's ids (integers 2(n + off),
strings and terms 4j+1, floats 4k+3), so rows go to Rust and back as they are.

An IR rule variant is a list of ops, run as nested loops:
  {"op": "delta", "m": M}                      the new tuple, matched (variants only, first)
  {"op": "scan", "pred": p, "m": M}            every row of p
  {"op": "probe", "pred": p, "cols": [c..], "key": [E..], "m": M}   the rows of p with those
                                               columns equal to the key
  {"op": "neg", "pred": p, "cols": [c..], "key": [E..]}   no row of p has them
  {"op": "test", "cmp": "=|!=|<|<=|>|>=|@<|@<=|@>|@>=", "a": E, "b": E}   (@: the standard order)
  {"op": "let", "reg": i, "e": E}              (fails if E has no value)
  {"op": "apart", "e": E, "code": c, "m": M}   E a term of functor code c, its arguments matched
  {"op": "call", "site": s, "args": [A..], "neg": bool}   a built-in (pdl/builtins.py) - between
                                               in Rust, the others through the host, once per
                                               distinct input; A: {"free": i} | E
  {"op": "collect", "pred": t, "k": k, "key": [E..], "m": M, "default": id | null}
                                               findall & co: t is the aux relation folded per
                                               group (keys, free variables, result), kept by
                                               pdl/core.py; no group: the default row (count 0)
  {"op": "head", "args": [E..]}
M, a row's match: [[column, "bind", register] | [column, "eq", E]].
E: {"r": i} | {"k": id} | {"f": op, "a": E, "b": E}  (a unary op repeats its operand; typeof
too) | {"t": code, "args": [E..]} (a term, made if new).
The IR's "calls": per site, {"name", "arity"}.

Aggregated heads: min / max heads keep the best row per group (recursion too); sum heads sum
every derivation per group, and in a recursion (linear: one atom of the stratum per rule) iterate
increments to the fixpoint as the tensor path does (Engine._sum_fixpoint) - "agg", "sums",
"tolerance" and "sum_cap" in the IR.
Built-ins: between/3, compare/3, msort/2, sort/2 and keysort/2 in Rust (the standard order:
CoreTerms.std_cmp), the others through the host.
What is not here (the stratum stays in Python): other head aggregates, recursive sums with
several atoms of the stratum in one rule, weights, constraints, external predicates.
"""
from __future__ import annotations

from .parser import Agg, Atom, Call, Cmp, Collect, Const, Expr, Neg, Struct, Var, binds, single_rows, solve_eq, term_vars

OPS = {"+", "-", "*", "/", "div", "mod", "min", "max",
       "bit", "range", "or", "and", "andn", "card", "smin", "smax",
       "abs", "sign", "neg", "float", "integer", "floor", "ceiling", "round", "truncate", "msb",
       "sqrt", "sin", "cos", "tan", "atan", "exp", "log",
       "**", "^", "atan2", "gcd", "<<", ">>", "xor", "//", "rem", "typeof"}
COLLECT = {"count", "sum", "min", "max", "bag", "set", "max_w", "min_w", "bagof", "setof"}
# built-ins that generate values (a loop over solutions), not compute one
GENERATORS = {"between", "member", "memberchk", "nth0", "nth1", "append", "select", "sub_atom", "sub_string",
              "numlist", "permutation", "msort"}


class Unsupported(Exception):
    pass


def projections(engine) -> dict:
    """Predicates that are a projection of another: p(X1..Xk) :- q(..), its only rule, the body one
    atom of variables (each once) and constants, every head variable in it, p no facts of its own -
    p -> (q, the q column of each head argument, [(q column, constant)]). A negated p(..) is then
    a lookup in q (Plan.variant): the projection's stratum is not read, nor waited for."""
    m = engine.__dict__.get("_proj_memo")
    sig = engine._rules_sig()
    if m is not None and m[0] == sig:
        return m[1]
    by_head: dict = {}
    for r in engine.rules:
        by_head.setdefault(r.head.pred, []).append(r)
    out = {}
    for p, rs in by_head.items():
        if len(rs) != 1 or engine.base.get(p) or p in engine.agg or p in engine.sums or p in engine.clp \
                or p in engine.wclp:
            continue
        r = rs[0]
        if len(r.body) != 1 or not isinstance(r.body[0], Atom) or r.body[0].pred == p:
            continue
        b = r.body[0]
        if b.split is not None or r.head.split is not None:
            continue
        place, consts, ok = {}, [], True
        for c, t in enumerate(b.args):
            if isinstance(t, Const):
                consts.append((c, t.value))
            elif isinstance(t, Var):
                if t.name in place:
                    ok = False
                if not t.name.startswith("_#"):
                    place[t.name] = c
            else:
                ok = False
        hv = [t.name if isinstance(t, Var) else None for t in r.head.args]
        if not ok or None in hv or len(set(hv)) != len(hv) or not set(hv) <= place.keys():
            continue
        out[p] = (b.pred, [place[v] for v in hv], consts)
    engine._proj_memo = (sig, out)
    return out


def _term_ok(t) -> bool:
    if isinstance(t, (Var, Const)):
        return True
    if isinstance(t, Expr):
        return t.op in OPS and all(_term_ok(a) for a in t.args)
    if isinstance(t, Struct):
        return all(isinstance(a, (Var, Const)) for a in t.args)
    return False


def why_not(engine, scc, rules) -> str | None:
    """Why the stratum cannot go to Rust (None: it can)."""
    preds = set(scc)
    if any(engine.agg[p][1] not in ("min", "max") for p in preds & engine.agg.keys()):
        return "aggregate"
    if preds & (engine.clp.keys() | engine.wclp.keys()):
        return "weights/constraints"
    if preds & engine.sums.keys():   # (a sum head: summed whole; in a recursion, linear - increments iterated)
        if frozenset(scc) in getattr(engine, "_wskel", {}):
            return "weights"
        own = [sum(isinstance(lit, (Atom, Neg)) and (lit.atom if isinstance(lit, Neg) else lit).pred in preds
                   for lit in r.body) for r in rules]
        if any(own):
            if max(own) > 1:
                return "nonlinear recursive sum"
            try:   # (rules the product rule cannot count: refused where they are run, as ever)
                engine._check_sum_rules(scc, rules)
            except ValueError:
                return "sum rules"
    for r in rules:
        if id(r) in engine.clp_rules or r.head.split is not None:
            return "constraints"
        if not all(isinstance(t, (Var, Const)) or isinstance(t, Agg) and t.op in ("min", "max", "sum") for t in r.head.args):
            return "head term"
        for lit in r.body:
            if isinstance(lit, (Atom, Neg)):
                a = lit.atom if isinstance(lit, Neg) else lit
                if a.split is not None:
                    return "constraints"
                if isinstance(lit, Neg) and a.pred in preds:
                    return "negated own"
                for t in a.args:
                    if not isinstance(t, (Var, Const)):
                        return "term in atom"
            elif isinstance(lit, Cmp):
                if lit.op not in ("=", "!=", "<", "<=", ">", ">=", "@<", "@<=", "@>", "@>="):
                    return "cmp " + lit.op
                for t in (lit.left, lit.right):
                    if not _term_ok(t):
                        return "op " + _bad_op(t)
            elif isinstance(lit, Call):
                if lit.modes is not None:
                    return "external " + lit.name
                if not all(isinstance(t, (Var, Const)) for t in lit.args):
                    return "call argument"
            elif isinstance(lit, Collect):
                if lit.kind not in COLLECT:
                    return "collect " + lit.kind
                if not all(isinstance(t, (Var, Const)) for t in lit.args):
                    return "collect argument"
            else:
                return type(lit).__name__.lower()
    return None


def _subterms(t):
    yield t
    if isinstance(t, (Expr, Struct)):
        for a in t.args:
            yield from _subterms(a)


def _bad_op(t) -> str:
    for x in _subterms(t):
        if isinstance(x, Expr) and x.op not in OPS:
            return x.op
    return "?"


class _Plan:
    def __init__(self, engine):
        self.e = engine
        self.calls = []   # per call site: {"name", "arity"}
        self.single = single_rows(engine)
        self.proj = projections(engine)

    def _native_consts(self, name, k):
        """compare/3: the ids of <, = and >; msort/2, sort/2: the list cell's code and []'s id;
        keysort/2: those and -/2's code."""
        from .parser import NIL
        s = self.e.symbols
        if (name, k) == ("compare", 3):
            return [int(s.intern(x)) for x in ("<", "=", ">")]
        if (name, k) in (("msort", 2), ("sort", 2)):
            return [s._code("[|]", 2), int(s.intern(NIL))]
        if (name, k) == ("keysort", 2):
            return [s._code("[|]", 2), int(s.intern(NIL)), s._code("-", 2)]
        return None

    def const(self, value) -> dict:
        return {"k": int(self.e.symbols.intern(value))}

    def variant(self, r, i) -> list:
        regs: dict = {}
        bound: set = set()
        ops = []

        def reg(name):
            if name not in regs:
                regs[name] = len(regs)
            return regs[name]

        def expr(t) -> dict:
            if isinstance(t, Var):
                return {"r": reg(t.name)}
            if isinstance(t, Const):
                return self.const(t.value)
            if isinstance(t, Expr):
                return {"f": t.op, "a": expr(t.args[0]), "b": expr(t.args[1])}
            if isinstance(t, Struct):
                return {"t": self.e.symbols._code(t.functor, len(t.args)), "args": [expr(a) for a in t.args]}
            raise Unsupported(f"term {t}")

        def match(atom, keyed: set) -> list:
            m, seen = [], set()
            for p, t in enumerate(atom.args):
                if p in keyed:
                    continue
                if isinstance(t, Const):
                    m.append([p, "eq", self.const(t.value)])
                elif t.name.startswith("_#"):
                    continue
                elif t.name in bound or t.name in seen:
                    m.append([p, "eq", {"r": reg(t.name)}])
                else:
                    m.append([p, "bind", reg(t.name)])
                    seen.add(t.name)
            bound.update(seen)
            return m

        if i is not None:
            ops.append({"op": "delta", "m": match(r.body[i], set())})
        rest = [lit for j, lit in enumerate(r.body) if j != i]
        while rest:
            lit = _next(rest, bound, self.single)
            rest.remove(lit)
            if isinstance(lit, Neg):
                a = lit.atom
                pj = self.proj.get(a.pred)
                if pj is not None and len(a.args) == len(pj[1]):
                    # (a projection, p(X..) :- q(.., X, ..): no p(..) is no q(..) with those columns - q
                    # looked up, p's own stratum not read)
                    q, pos, consts = pj
                    cols, key = [], []
                    for i, t in enumerate(a.args):
                        if not (isinstance(t, Var) and t.name.startswith("_#")):
                            cols.append(pos[i])
                            key.append(expr(t))
                    for c, v in consts:
                        cols.append(c)
                        key.append(self.const(v))
                    order = sorted(range(len(cols)), key=lambda j: cols[j])
                    ops.append({"op": "neg", "pred": q, "cols": [cols[j] for j in order], "key": [key[j] for j in order]})
                    continue
                cols = [p for p, t in enumerate(a.args) if not (isinstance(t, Var) and t.name.startswith("_#"))]
                ops.append({"op": "neg", "pred": a.pred, "cols": cols, "key": [expr(a.args[p]) for p in cols]})
            elif isinstance(lit, Atom):
                cols = [p for p, t in enumerate(lit.args)
                        if isinstance(t, Const) or (isinstance(t, Var) and t.name in bound)]
                if cols:
                    key = [expr(lit.args[p]) for p in cols]
                    ops.append({"op": "probe", "pred": lit.pred, "cols": cols, "key": key, "m": match(lit, set(cols))})
                else:
                    ops.append({"op": "scan", "pred": lit.pred, "m": match(lit, set())})
            elif isinstance(lit, Call):
                args = []
                for t in lit.args:
                    if isinstance(t, Var) and t.name not in bound:
                        args.append({"free": reg(t.name)})
                    else:
                        args.append(expr(t))
                bound.update(t.name for t in lit.args if isinstance(t, Var))
                self.calls.append({"name": lit.name, "arity": len(lit.args),
                                   "vars": [t.name if isinstance(t, Var) else None for t in lit.args]})
                consts = self._native_consts(lit.name, len(lit.args))
                if consts:   # (done in Rust: what its native form needs - eval.rs Native)
                    self.calls[-1]["consts"] = consts
                ops.append({"op": "call", "site": len(self.calls) - 1, "args": args, "neg": lit.neg})
            elif isinstance(lit, Collect):
                k = lit.nkeys
                table = f"@collect/{lit.aux}/{lit.kind}/{k}/{lit.nfree}"
                default = None
                if lit.nfree == 0 and lit.kind in ("bag", "set", "count", "sum"):
                    from .builtins import fold
                    default = int(self.e._intern(fold(lit.kind, [], None)))
                rest_m = []
                seen = set()
                for j, t in enumerate(lit.args[k:]):
                    if isinstance(t, Var) and t.name not in bound and t.name not in seen:
                        rest_m.append([k + j, "bind", reg(t.name)])
                        seen.add(t.name)
                    else:
                        rest_m.append([k + j, "eq", expr(t)])
                bound.update(seen)
                ops.append({"op": "collect", "pred": table, "k": k, "key": [expr(t) for t in lit.args[:k]],
                            "m": rest_m, "default": default})
            elif lit.op == "=" and not (term_vars(lit.left) | term_vars(lit.right)) <= bound:
                done = False
                for a, b in ((lit.left, lit.right), (lit.right, lit.left)):
                    if isinstance(b, Struct) and term_vars(a) <= bound and not term_vars(b) <= bound:
                        m, seen = [], set()
                        for q, t in enumerate(b.args):
                            if isinstance(t, Const):
                                m.append([q, "eq", self.const(t.value)])
                            elif t.name.startswith("_#"):
                                continue
                            elif t.name in bound or t.name in seen:
                                m.append([q, "eq", {"r": reg(t.name)}])
                            else:
                                m.append([q, "bind", reg(t.name)])
                                seen.add(t.name)
                        ops.append({"op": "apart", "e": expr(a),
                                    "code": self.e.symbols._code(b.functor, len(b.args)), "m": m})
                        bound.update(seen)
                        done = True
                        break
                if not done:
                    sol = solve_eq(lit, bound)
                    if sol is None:
                        raise Unsupported(f"equation {lit}")
                    name, e = sol
                    ops.append({"op": "let", "reg": reg(name), "e": expr(e)})
                    bound.add(name)
            else:
                ops.append({"op": "test", "cmp": lit.op, "a": expr(lit.left), "b": expr(lit.right)})
        head = [t.var if isinstance(t, Agg) else t for t in r.head.args]   # (min(C): C, kept per group)
        for t in head:
            if isinstance(t, Var) and t.name not in bound:
                raise Unsupported(f"{r}: head variable {t.name} unbound")
        ops.append({"op": "head", "args": [expr(t) for t in head]})
        return _hoist(ops)


# ----------------------------------------------------------------------------- loop-invariant arithmetic
_GENERATORS = ("scan", "probe", "collect")


def _is_gen(op) -> bool:
    return op["op"] in _GENERATORS or op["op"] == "call" and any("free" in a for a in op["args"])


def _binds(op) -> list:
    """The registers an op binds."""
    if op["op"] == "let":
        return [op["reg"]]
    if op["op"] == "call":
        return [a["free"] for a in op["args"] if "free" in a]
    return [m[2] for m in op.get("m", ()) if m[1] == "bind"]


def _slots(op):
    """(container, key) of every expression an op evaluates."""
    for k in ("e", "a", "b"):
        if k in op and isinstance(op[k], dict):
            yield op, k
    for k in ("key", "args"):
        for i, x in enumerate(op.get(k, ())):
            if isinstance(x, dict) and "free" not in x:
                yield op[k], i
    for m in op.get("m", ()):
        if m[1] == "eq":
            yield m, 2


def _regs(e) -> set:
    if "r" in e:
        return {e["r"]}
    out = set()
    for k in ("a", "b"):
        if k in e:
            out |= _regs(e[k])
    for x in e.get("args", ()):
        out |= _regs(x)
    return out


def _hoist(ops: list) -> list:
    """Arithmetic computed once where its variables are bound, not again in each turn of a loop
    within: an expression whose registers are all bound before a later scan, probe, collect or
    binding call, used after it, goes to a let right after its last register is bound
    (glow_veiled: 2 * (X - HX) out of the between(1, N1, K) loop). A value that fails cuts the
    branch there, as it would at its use. Terms (made through the host) and typeof stay."""
    top = max([r for op in ops for r in _binds(op)] + [-1])

    def hoistable(e):
        return "f" in e and e["f"] != "typeof" and "t" not in e and not _has(e, "t") and not _has_typeof(e)
    while True:
        pos = {}
        for i, op in enumerate(ops):
            for r in _binds(op):
                pos.setdefault(r, i)
        gens = [i for i, op in enumerate(ops) if _is_gen(op)]
        done = False
        for u, op in enumerate(ops):
            def worth(e):   # (bound before a loop that comes before its use)
                if not hoistable(e) or not all(r in pos and pos[r] < u for r in _regs(e)):
                    return False
                ready = max([pos[r] for r in _regs(e)] + [-1])
                return any(ready < g < u for g in gens)
            for box, key in _slots(op):
                for e, parent, pkey in _find(box[key], worth):
                    ready = max([pos[r] for r in _regs(e)] + [-1])
                    at = min(g for g in gens if ready < g < u)   # (just before the first loop it is outside:
                    same = [o for o in ops[:at] if o["op"] == "let" and o["e"] == e]   # the filters before it first)
                    if same:   # (the same value hoisted already: its register)
                        reg = same[0]["reg"]
                    else:
                        top += 1
                        reg = top
                        ops.insert(at, {"op": "let", "reg": reg, "e": e})
                    if parent is None:
                        box[key] = {"r": reg}
                    else:
                        parent[pkey] = {"r": reg}
                    done = True
                    break
                if done:
                    break
            if done:
                break
        if not done:
            return ops


def _has(e, k) -> bool:
    if k in e:
        return True
    return any(_has(e[x], k) for x in ("a", "b") if x in e) or any(_has(x, k) for x in e.get("args", ()))


def _has_typeof(e) -> bool:
    if e.get("f") == "typeof":
        return True
    return any(_has_typeof(e[x]) for x in ("a", "b") if x in e) or any(_has_typeof(x) for x in e.get("args", ()))


def _find(e, ok, parent=None, pkey=None) -> list:
    """The maximal subexpressions of e that ok accepts: [(subexpression, its parent, key)]."""
    if ok(e):
        return [(e, parent, pkey)]
    out = []
    for k in ("a", "b"):
        if k in e:
            out += _find(e[k], ok, e, k)
    return out


def _next(rest, bound, single=frozenset()):
    """small.Stratum._next (without the parts of terms), and built-in calls and collect: as
    tests once their variables are bound, as bindings once their inputs are."""
    def own(ts):
        return {t.name for t in ts if isinstance(t, Var) and not t.name.startswith("_#")}
    for lit in rest:
        if isinstance(lit, Neg):
            if own(lit.atom.args) <= bound:
                return lit
        elif isinstance(lit, Cmp) and (term_vars(lit.left) | term_vars(lit.right)) <= bound:
            return lit
        elif isinstance(lit, Call) and (own(lit.args) <= bound if lit.neg else
                                        {t.name for t in lit.args if isinstance(t, Var)} <= bound):
            return lit
        elif isinstance(lit, Collect) and {t.name for t in lit.args if isinstance(t, Var)} <= bound:
            return lit
    for k, lit in enumerate(rest):
        if isinstance(lit, Call) and binds(lit, bound) and not _waits(lit, rest[:k], bound):
            if lit.name in GENERATORS:   # (a loop: the atoms that do not need its values first - their
                outs = binds(lit, bound)  # tests then prune before it, glow_veiled's view_range(V))
                free = [a for a in rest if isinstance(a, Atom) and not (term_vars_of(a) & outs)]
                if free:
                    continue
            return lit
        if isinstance(lit, (Cmp, Collect)) and binds(lit, bound):
            return lit
    atoms = [lit for lit in rest if isinstance(lit, Atom)]
    if not atoms:
        raise Unsupported("no literal can run")
    return max(atoms, key=lambda a: (a.pred in single,
                                     sum(isinstance(t, Const) or (isinstance(t, Var) and t.name in bound)
                                         for t in a.args)))


def term_vars_of(a) -> set:
    return set().union(*(term_vars(t) for t in a.args)) if a.args else set()


def _waits(lit, before, bound) -> bool:
    """Does a call wait for an atom written before it (still to join) that binds more of its
    arguments, so that it runs in the mode Prolog's order gives it (as the engine's _eval_rule_g
    waits: f(F), functor(F, rel, 3) tests F, it does not build one)?"""
    from .builtins import mode_of
    atoms = [a for a in before if isinstance(a, Atom)]
    if not atoms:
        return False
    later = set(bound).union(*(term_vars(t) for a in atoms for t in a.args))
    return mode_of(lit, later) != mode_of(lit, bound)


def stratum_ir(engine, scc, rules) -> dict:
    """The stratum's IR: {"preds", "rules": [{"head", "full", "deltas": [{"pred", "ops"}]}]};
    raises Unsupported."""
    why = why_not(engine, scc, rules)
    if why is not None:
        raise Unsupported(why)
    plan, preds = _Plan(engine), set(scc)
    out = []
    for r in rules:
        deltas = [{"pred": lit.pred, "ops": plan.variant(r, i)}
                  for i, lit in enumerate(r.body) if isinstance(lit, Atom) and lit.pred in preds]
        out.append({"head": r.head.pred, "full": plan.variant(r, None), "deltas": deltas})
    agg = {p: list(engine.agg[p]) for p in scc if p in engine.agg}   # (pred: [column, min | max])
    floats = {p: sorted(engine.float_cols[p]) for p in scc if engine.float_cols.get(p)}   # (integers there: as floats)
    sums = {p: [engine.sums[p], engine.sums[p] in engine.float_cols.get(p, ())] for p in scc if p in engine.sums}
    return {"preds": list(scc), "rules": out, "calls": plan.calls, "agg": agg, "floats": floats, "sums": sums,
            "tolerance": [engine.tolerance, engine.abs_tolerance], "sum_cap": engine.max_iterations or 10_000}
