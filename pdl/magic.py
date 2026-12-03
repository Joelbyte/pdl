"""Demand-driven evaluation: the magic-set transformation, and a query evaluator that adds
the bindings of calls as seed facts to one incrementally updated engine per call pattern.

For a call p(a, Y) (adornment "bf": first argument bound, second free) the program becomes

    p__bf(X, Y)   :- m__p__bf(X), <body of a rule for p, its IDB atoms adorned>.
    m__q__bb(...) :- m__p__bf(X), <the literals before the call to q>.      (one per call)
    p__bf(X, Y)   :- m__p__bf(X), p(X, Y).                (facts of p, loaded as p)

and a call is answered by adding m__p__bf(a) and reading p__bf(a, Y). Bindings pass left
to right through atoms and through equations (parser.binds: arithmetic solved for one
variable, and compound terms built or taken apart). With compound terms, demand is what
bounds a program: len([_|T], N) :- len(T, M), N is M + 1 has no finite model, but called
with its first argument bound, demand flows into the subterms and the rewritten program is
finite. A rule may thus be safe only on demand (Rule.demand_only); every rewritten rule is
checked again, so a call that binds too little is reported, not evaluated forever.

Constraint magic (Mumick et al. 1990, Srivastava & Ramakrishnan 1992): a call of a
constrained predicate p(X ; Y) carries a constraint on Y as well as its bound ground
arguments, and its magic predicate is constrained too, m__p__bc(X ; Y): a magic tuple is a
call, stored, subsumed and widened like any constrained tuple. Constrained argument
positions are adorned "c" (the call's constraint is passed, possibly `true`), so a
constrained predicate is evaluated on demand even with no ground argument bound: a
constraint alone may bound it. The magic rule of a body atom q carries, besides the
literals before q, every constraint of the rule it can evaluate - all ground variables bound
by those literals, every constrained one linked to its atoms - wherever it is written: a
conjunction has no order, and leaving a constraint out only weakens the demand. So

    word([C|W] ; N) :- word(W ; M), letter(C), N is M + 1.       called with N =< 3

gives m__word__fc(; M) :- m__word__fc(; N), N is M + 1, and the engine's projection makes
the demand on the recursive call M =< 2 (subsumed by N =< 3: one magic tuple).

Kept as in the original program (evaluated completely, not on demand): predicates under
negation, weighted predicates and constrained ones with aggregated heads, and everything they
depend on. A negated predicate is complete before it is used, so the transformed program is
stratified whenever the original is. A call that passes nothing (no bound argument, no
constraint) is still rewritten, with a nullary magic predicate: it only prunes what the call
does not reach. The value column of an
aggregated predicate (min / max / sum) is never bound by demand: demand selects groups, and
a demanded group's value is the aggregate over all of its derivations, which only use
demanded subgoals.
"""
from __future__ import annotations

import time

from .parser import (PROP, Agg, Atom, Cmp, Const, Neg, ParseError, Program, Rule, Struct, Var, _check_rule, binds,
                     Call, Collect, relational,
                     constrained_vars, term_vars)


def _adorned(p: str, a: str) -> str:
    """The name of p's answers for calls with adornment a."""
    return f"{p}__{a}"


def _magic(p: str, a: str) -> str:
    """The name of the magic (call) predicate of p for adornment a."""
    return f"m__{p}__{a}"


def _magic_atom(name: str, args: tuple, split) -> Atom:
    """A magic atom; a call that passes nothing has a nullary one (stored like a propositional
    atom), true once the call is demanded."""
    if not args and split is None:
        return Atom(name + PROP, (Const(0),))
    return Atom(name, args, split)


def _atom_vars(a: Atom) -> set:
    """The variables of an atom, aggregated head arguments included."""
    out = set()
    for t in a.args:
        if isinstance(t, Agg):
            out.add(t.var.name)
        else:
            out |= term_vars(t)
    return out


def _passes(adornment: str) -> bool:
    """Does a call with this adornment pass anything: a bound argument or a constraint?"""
    return "b" in adornment or "c" in adornment


def constrained_shapes(rules) -> dict:
    """pred -> ground arity, for the predicates written with ';' (constrained arguments)."""
    out = {}
    for r in rules:
        for a in [r.head] + [l.atom if isinstance(l, Neg) else l for l in r.body if relational(l)]:
            if a.split is not None:
                out[a.pred] = a.split
    return out


class Transformed:
    """A program transformed for one call pattern: the program, the predicate holding the
    answers, the seed (magic) predicate a call's bindings go to (None when evaluated
    completely), the bound argument positions, and the predicates evaluated completely."""

    def __init__(self, program: Program, pred: str, adornment: str, full: set, idb: set):
        self.program, self.pred, self.adornment, self.full, self.idb = program, pred, adornment, full, idb
        self.on_demand = pred in idb and pred not in full
        self.answer = _adorned(pred, adornment) if self.on_demand else pred
        self.seed = None
        if self.on_demand:   # (the magic predicate of the call; nullary if it passes nothing)
            xs = tuple(Var(f"_X{i}") for i in range(len(adornment)))
            self.seed = _magic_atom(_magic(pred, adornment), *_call_args(xs, adornment)).pred
        self.bound = [i for i, c in enumerate(adornment) if c == "b"]


def transform(program: Program, pred: str, adornment: str) -> Transformed:
    """The magic-set transformation of `program` for calls pred(adornment)."""
    rules = [r for r in program.rules if r.body or r.demand_only]   # (a fact with variables: a rule)
    facts = [r for r in program.rules if not r.body and not r.demand_only]
    idb = {r.head.pred for r in rules}
    split = constrained_shapes(program.rules)
    aggpos = {}
    for r in rules:
        for i, t in enumerate(r.head.args):
            if isinstance(t, Agg):
                aggpos[r.head.pred] = (i, t.op)
    if pred in aggpos:  # (demand selects groups: the value column is never bound)
        i = aggpos[pred][0]
        adornment = adornment[:i] + "f" + adornment[i + 1:]
    by_head: dict = {}
    for r in rules:
        by_head.setdefault(r.head.pred, []).append(r)
    deps = {p: {(l.atom if isinstance(l, Neg) else l).pred for r in rs for l in r.body if relational(l)}
            | {l.aux for r in rs for l in r.body if isinstance(l, Collect)}
            for p, rs in by_head.items()}
    roots = set()
    for r in rules:  # complete: negated predicates, constrained ones with aggregates (weighted)
        if r.head.split is not None and any(isinstance(t, Agg) for t in r.head.args):
            roots.add(r.head.pred)
        for l in r.body:
            if isinstance(l, Neg) and not _reaches_demand(l.atom.pred, deps, by_head):
                roots.add(l.atom.pred)   # (on demand only where it needs a call's bindings)
            elif isinstance(l, Collect) and not _reaches_demand(l.aux, deps, by_head):
                roots.add(l.aux)   # (findall & co: all solutions, as for negation; on demand
                #                     only where its goal needs a call's bindings: _rewrite)
    full, todo = set(), list(roots)
    while todo:  # (and everything a complete predicate depends on)
        p = todo.pop()
        if p in full:
            continue
        full.add(p)
        todo += [q for q in deps.get(p, ()) if q in idb]
    out, calls = _rewrite(rules, facts, by_head, idb, full, aggpos, split, pred, adornment)
    for p, a in sorted(calls):  # a call that binds nothing, of a rule safe only on demand
        bad = next((r for r in by_head.get(p, []) if r.demand_only and not _passes(a)), None)
        if bad is not None:
            raise ParseError(f"{p} is called with nothing bound (called as {pred}({adornment})), but its "
                             f"rule {bad} binds {', '.join(bad.demand_only)} only when a call binds its arguments")
    for r in rules:  # complete evaluation of a rule that is safe only on demand
        if r.head.pred in full and r.demand_only:
            why = "where it must be evaluated completely (negated, or constrained with an aggregate)"
            raise ParseError(f"{r.head.pred} is used {why}, but its rule {r} binds "
                             f"{', '.join(r.demand_only)} only when a call binds its arguments "
                             f"(called as {pred}({adornment}))")
    for r in out:  # (the rewritten rules must be safe outright)
        if r.body and not r.demand_only:
            try:
                _check_rule(r, "magic")
            except ParseError as e:
                raise ParseError(f"a call {pred}({adornment}) does not bind enough to evaluate on demand: "
                                 f"{e}") from None
    return Transformed(Program(out), pred, adornment, full, idb)


def _reaches_demand(p, deps, by_head) -> bool:
    """Does p depend on a rule that is safe only on demand (it cannot be evaluated fully)?"""
    seen, todo = set(), [p]
    while todo:
        q = todo.pop()
        if q in seen:
            continue
        seen.add(q)
        if any(r.demand_only for r in by_head.get(q, ())):
            return True
        todo += deps.get(q, ())
    return False


def _adorn_call(atom: Atom, bound: set, aggpos: dict) -> str:
    """b / f per ground argument (bound or not), c per constrained one (a constraint is passed)."""
    pos = aggpos.get(atom.pred, (None,))[0]
    m = len(atom.args) if atom.split is None else atom.split
    return "".join("c" if i >= m else
                   "b" if i != pos and (isinstance(t, Const) or (isinstance(t, Var) and t.name in bound))
                   else "f" for i, t in enumerate(atom.args))


def _call_args(args: tuple, adornment: str) -> tuple[tuple, int | None]:
    """The arguments of a call's magic atom - the bound ones, then the constrained ones - and
    its split (None: no constrained arguments)."""
    bound = tuple(t for t, c in zip(args, adornment) if c == "b")
    cons = tuple(t for t, c in zip(args, adornment) if c == "c")
    return bound + cons, (len(bound) if "c" in adornment else None)


def _unused_builds(head: Atom, body: list) -> list:
    """body without the equations V = f(..) whose V occurs nowhere else: building a term never
    fails, so a magic rule need not intern terms only its original rule uses."""
    def occurs(name, skip):
        lits = [head] + [x for x in body if x is not skip]
        return any(name in (_atom_vars(x) if isinstance(x, Atom) else
                            _atom_vars(x.atom) if isinstance(x, Neg) else
                            set().union(*map(term_vars, x.args)) if isinstance(x, (Call, Collect)) else
                            term_vars(x.left) | term_vars(x.right))
                   for x in lits)
    out = list(body)
    for lit in body:
        if isinstance(lit, Cmp) and lit.op == "=":
            for v, t in ((lit.left, lit.right), (lit.right, lit.left)):
                if isinstance(v, Var) and isinstance(t, Struct) and not occurs(v.name, lit):
                    out.remove(lit)
                    break
    return out


def _evaluable(head: Atom, body: list, constraints: list, ground: set) -> list:
    """The constraints a magic rule head :- body can carry: those whose ground variables (of
    the original rule: `ground`) the body binds and whose constrained ones the engine links to
    the rule's constrained atoms - a fixpoint, since dropping one may unlink another. Sound in
    any case: a constraint left out only weakens the demand."""
    bodyvars = set().union(*(_atom_vars(l) for l in body if isinstance(l, Atom)),
                           *(term_vars(l.left) | term_vars(l.right) for l in body if isinstance(l, Cmp)))
    cs = [c for c in constraints if (term_vars(c.left) | term_vars(c.right)) & ground <= bodyvars]
    while cs:
        g, k = constrained_vars(Rule(head, list(body) + cs))
        keep = [c for c in cs if term_vars(c.left) | term_vars(c.right) <= g | k]
        if len(keep) == len(cs):
            break
        cs = keep
    return cs


def _rewrite(rules, facts, by_head, idb, full, aggpos, split, pred, adornment):
    """The rewritten rules for a call pred(adornment), and the call patterns (pred, adornment)
    it reaches. Complete predicates and facts are kept; for every reached pattern of an
    on-demand predicate: its facts through the magic filter, its rules with adorned body calls,
    and one magic rule per on-demand body call (sideways information passing left to right)."""
    on_demand = lambda p: p in idb and p not in full  # noqa: E731
    out = list(facts) + [r for r in rules if r.head.pred in full]
    if not on_demand(pred):
        return out, set()
    seen, work = set(), [(pred, adornment)]
    while work:
        p, a = work.pop()
        if (p, a) in seen:
            continue
        seen.add((p, a))
        head_p, magic_p = _adorned(p, a), _magic(p, a)
        ar, sp = len(a), split.get(p)
        # facts of p (loaded as p): through the magic filter
        xs = tuple(Var(f"_X{i}") for i in range(ar))
        ap = aggpos.get(p)
        hargs = tuple(Agg(ap[1], xs[i]) if ap and i == ap[0] else xs[i] for i in range(ar))
        out.append(Rule(Atom(head_p, hargs, sp), [_magic_atom(magic_p, *_call_args(xs, a)), Atom(p, xs, sp)]))
        for r in by_head.get(p, []):
            h = r.head
            margs, msplit = _call_args(h.args, a)
            magic_atom = _magic_atom(magic_p, margs, msplit)
            bound = set().union(*(term_vars(t) for t, c in zip(h.args, a) if c == "b"))
            if any(isinstance(l, Atom) and l.split is not None for l in [h] + list(r.body)):
                ground, cvars = constrained_vars(r)     # (the rule's two sorts)
            else:
                ground, cvars = set(), set()
            constraints = [l for l in r.body if isinstance(l, Cmp) and (term_vars(l.left) | term_vars(l.right)) & cvars]
            prefix = [magic_atom]
            pending = [l for l in r.body if isinstance(l, (Cmp, Call)) and l not in constraints]
            body = [magic_atom]

            def settle():  # comparisons whose variables are bound (equations may bind one)
                changed = True
                while changed:
                    changed = False
                    for l in list(pending):
                        vs = set().union(*map(term_vars, l.args)) if isinstance(l, (Call, Collect)) else \
                            term_vars(l.left) | term_vars(l.right)
                        if vs <= bound:
                            prefix.append(l)
                            pending.remove(l)
                            changed = True
                        else:
                            new = binds(l, bound)
                            if new:
                                prefix.append(l)
                                pending.remove(l)
                                bound.update(new)
                                changed = True
            settle()
            for l in r.body:
                if isinstance(l, (Cmp, Call)):
                    body.append(l)
                    continue
                if isinstance(l, Collect):   # findall & co: all solutions for the bound keys
                    new = l
                    if on_demand(l.aux):     # (on demand: the keys are the aux call's binding)
                        ar = len(by_head[l.aux][0].head.args)
                        b = "b" * l.nkeys + "f" * (ar - l.nkeys)
                        cargs = tuple(l.args[:l.nkeys]) + tuple(Var(f"_#c{i}") for i in range(ar - l.nkeys))
                        mhead = _magic_atom(_magic(l.aux, b), *_call_args(cargs, b))
                        mbody = list(prefix) + _evaluable(mhead, prefix, constraints, ground)
                        out.append(Rule(mhead, _unused_builds(mhead, mbody)))
                        work.append((l.aux, b))
                        new = Collect(_adorned(l.aux, b), l.kind, l.nkeys, l.args)
                    body.append(new)
                    prefix.append(new)
                    bound |= set().union(*map(term_vars, l.args))
                    settle()
                    continue
                if isinstance(l, Neg):
                    new = l   # (complete: unchanged)
                    if on_demand(l.atom.pred):   # (its bound arguments seed it, as for a collection)
                        na = l.atom
                        b = "".join("f" if isinstance(t, Var) and t.name.startswith("_#") else "b" for t in na.args)
                        mhead = _magic_atom(_magic(na.pred, b), *_call_args(na.args, b))
                        mbody = list(prefix) + _evaluable(mhead, prefix, constraints, ground)
                        out.append(Rule(mhead, _unused_builds(mhead, mbody)))
                        work.append((na.pred, b))
                        new = Neg(Atom(_adorned(na.pred, b), na.args, na.split))
                    body.append(new)
                    continue
                if on_demand(l.pred):
                    b = _adorn_call(l, bound, aggpos)
                    mhead = _magic_atom(_magic(l.pred, b), *_call_args(l.args, b))
                    mbody = list(prefix) + _evaluable(mhead, prefix, constraints, ground)
                    out.append(Rule(mhead, _unused_builds(mhead, mbody)))
                    work.append((l.pred, b))
                    new = Atom(_adorned(l.pred, b), l.args, l.split)
                else:
                    new = l
                body.append(new)
                prefix.append(new)
                bound |= _atom_vars(l)
                settle()
            out.append(Rule(Atom(head_p, h.args, h.split), body))
    return out, seen


# ----------------------------------------------------------------------------- evaluation
class Demand:
    """Answers calls on demand: one engine per (predicate, adornment), seeded with the calls'
    bindings and updated incrementally as new calls arrive (seeds only grow).

        d = Demand(program_text, make_engine)        # make_engine(Program) -> loaded Engine
        d.answers("path", [(0, None), (5, None)])    # -> [[rows of path(0, _)], [rows of path(5, _)]]
    """

    def __init__(self, program, make_engine):
        from .parser import by_arity, disjoint_unions, parse
        self.program = disjoint_unions(by_arity(parse(program, conditional=True)) if isinstance(program, str) else program)
        self.make_engine = make_engine
        self.split = constrained_shapes(self.program.rules)   # constrained pred -> ground arity
        self.plans: dict = {}   # (pred, adornment) -> {"t": Transformed, "e": Engine, "seeds": set, "snap": ...}
        self.stats = {"rounds": 0, "seeds": 0, "engines": 0, "seconds": 0.0}

    def _plan(self, pred, adornment):
        key = (pred, adornment)
        if key not in self.plans:
            t = transform(self.program, pred, adornment)
            if not t.on_demand:  # (complete evaluation: one shared engine)
                key2 = (pred, None)
                if key2 not in self.plans:
                    self.plans[key2] = {"t": t, "e": None, "seeds": set(), "snap": None}
                self.plans[key] = self.plans[key2]
            else:
                self.plans[key] = {"t": t, "e": None, "seeds": set(), "snap": None}
        return self.plans[key]

    def answers(self, pred: str, patterns: list, constraints: list | None = None) -> list[list[list]]:
        """For each pattern (a list with None for a free argument): its answers, decoded. For a
        constrained predicate the pattern covers its ground arguments (further entries are
        ignored), constraints[i] is call i's constraint on the constrained ones - bounds
        [[a_1..a_k], c] meaning Σ a_j·Y_j =< c, or None - and an answer is [[ground...], C]
        (pdl.swi.generalized: the tuples consistent with the call)."""
        from .swi import Snapshot, generalized
        t0 = time.perf_counter()
        m = self.split.get(pred)
        if m is not None:
            arity = next(len(a.args) for r in self.program.rules for a in [r.head] + list(r.body)
                         if isinstance(a, Atom) and a.pred == pred)
            constraints = constraints or [None] * len(patterns)
            calls = [tuple((tuple(int(a) for a in cf), int(c)) for cf, c in (b or ())) for b in constraints]
        groups: dict = {}
        for k, pat in enumerate(patterns):
            if m is None:
                ad = "".join("f" if v is None else "b" for v in pat)
            else:
                ad = "".join("f" if v is None else "b" for v in pat[:m]) + "c" * (arity - m)
            groups.setdefault(ad, []).append(k)
        out = [None] * len(patterns)
        for ad, ks in groups.items():
            plan = self._plan(pred, ad)
            t = plan["t"]
            new = []
            if t.on_demand:  # a seed: the bound values (and the constraint) of a call
                for k in ks:
                    s = tuple(patterns[k][i] for i in t.bound)
                    if m is not None:
                        s = (s, calls[k])
                    if s not in plan["seeds"]:
                        plan["seeds"].add(s)
                        new.append(s)

            def seed(e):
                if m is None:
                    e.add_facts(t.seed, [(0,)] if t.seed.endswith(PROP) else new)
                else:  # (a constrained magic predicate: constrained base facts)
                    e.add_constrained(t.seed, [(g, [list(b) for b in bs]) for g, bs in new])
            if plan["e"] is None:
                plan["e"] = self.make_engine(t.program)
                if new:
                    seed(plan["e"])
                plan["e"].run()
                self.stats["engines"] += 1
                self.stats["rounds"] += 1
                plan["snap"] = Snapshot(plan["e"])
            elif new:
                seed(plan["e"])
                plan["e"].update()
                self.stats["rounds"] += 1
                plan["snap"] = Snapshot(plan["e"])
            self.stats["seeds"] += len(new)
            snap = plan["snap"]
            for k in ks:
                if m is not None:
                    out[k] = generalized(plan["e"], t.answer, list(patterns[k][:m]), constraints[k])
                    continue
                rows = snap.lookup(t.answer, list(patterns[k]))
                out[k] = [list(r) for r in snap.decode(rows)]
        self.stats["seconds"] += time.perf_counter() - t0
        return out
