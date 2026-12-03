"""Why a program's tuples hold, why others do not, and what each rule contributes: explanations
over a computed model, for debugging (pdl web's playground; the toplevel's why/1).

    ex = Explainer(session)              # a repl.Session whose program has a complete model
    ex.why("path", ("a", "d"))           # a proof tree: the rule (and its line) that derives
                                         # the tuple, with the bindings, and the tuples it used
    ex.why_not("path", ("d", "a"))       # each rule's first body literal that fails
    ex.query("path(a, X), X \\== b")     # the answers of a goal, each with its proof
    ex.profile()                         # per rule: the tuples it derives, those only it does
    ex.graph()                           # the predicates and which feed which

Everything is computed from the model the program already has: to explain a tuple, a rule's
body is evaluated again with the head's values bound - a small program of one rule over the
model's relations, as the toplevel answers a query (repl.Session.answers). A proof is
well-founded: no tuple is used to prove itself (a tuple on the way from the root is not used
again), so a recursive relation gets the derivation of its tuple, not a loop. Proofs and
searches are bounded (a budget of rule evaluations, a cap on nodes); what was cut is said.
"""
from __future__ import annotations

import re
import time

from .parser import (Agg, Atom, Call, Cmp, Collect, Const, Expr, Neg, Program, Rule, Struct, Var, _value_text,
                     by_arity, parse, term_vars)

QUERY = "query__"
MAX_NODES = 400          # nodes of one proof tree
MAX_SOLVES = 1500        # rule evaluations for one explanation
CONTRIBUTIONS = 6        # an aggregate's contributions shown
ALTERNATIVES = 12        # instantiations of a rule tried for a tuple
DROPPED = 5              # bindings a literal drops, shown in a why-not


def display(pred: str) -> str:
    """A predicate's name as the program writes it (p/2 when p has several arities: p)."""
    return pred.split("#")[0].rsplit("/", 1)[0] if "/" in pred.split("#")[0] else pred.split("#")[0]


def internal(pred: str) -> bool:
    return "__" in pred


def _same(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if isinstance(a, float) or isinstance(b, float):
            import numpy as np
            return bool(np.float32(a) == np.float32(b))
        return a == b
    return a == b


def subst(t, b: dict):
    """Term t with the bound variables replaced by their values."""
    if isinstance(t, Var):
        return Const(b[t.name]) if t.name in b else t
    if isinstance(t, Expr):
        return Expr(t.op, tuple(subst(a, b) for a in t.args))
    if isinstance(t, Struct):
        return Struct(t.functor, tuple(subst(a, b) for a in t.args))
    return t


def lit_subst(l, b: dict):
    if isinstance(l, Atom):
        return Atom(l.pred, tuple(subst(a, b) for a in l.args), l.split)
    if isinstance(l, Neg):
        return Neg(lit_subst(l.atom, b))
    if isinstance(l, Cmp):
        return Cmp(l.op, subst(l.left, b), subst(l.right, b))
    if isinstance(l, Call):
        return Call(l.name, tuple(subst(a, b) for a in l.args), l.neg)
    if isinstance(l, Collect):
        return Collect(l.aux, l.kind, l.nkeys, tuple(subst(a, b) for a in l.args))
    return l


def lit_text(l) -> str:
    """A body literal as source text (the parser's own variables, unbound, as _)."""
    text = str(Rule(Atom("x__", ()), [l]))
    return re.sub(r"(?<![\w\"'])_[A-Z#][\w#]*", "_", text.split(":-", 1)[1].strip().rstrip("."))


def atom_text(pred: str, values) -> str:
    args = ", ".join("_" if v is None else _value_text(v) for v in values)
    return f"{display(pred)}({args})" if values else display(pred)


def lit_vars(l) -> set:
    if isinstance(l, Neg):
        l = l.atom
    if isinstance(l, Atom):
        return set().union(*(term_vars(a) for a in l.args)) if l.args else set()
    if isinstance(l, Cmp):
        return term_vars(l.left) | term_vars(l.right)
    if isinstance(l, (Call, Collect)):
        return set().union(*(term_vars(a) for a in l.args)) if l.args else set()
    return set()


def named(vs) -> list:
    return sorted(v for v in vs if not v.startswith("_#"))


class Budget(Exception):
    """An explanation ran out of rule evaluations."""


class Explainer:
    def __init__(self, session):
        self.s = session
        self.e = session.model()
        prog = session.program()
        multi = {p.rpartition("/")[0] for p in self.e.arity if "/" in p}
        self.prog = by_arity(prog, multi) if multi else prog
        self.rules: dict = {}
        for r in self.prog.rules:
            self.rules.setdefault(r.head.pred, []).append(r)
        self._rows: dict = {}
        self._solved: dict = {}
        self.solves = 0
        self.limit = MAX_SOLVES

    # ------------------------------------------------------------------ the model
    def arity(self, pred: str) -> int | None:
        return self.e.arity.get(pred)

    def rows(self, pred: str) -> list:
        if pred not in self._rows:
            self._rows[pred] = sorted(self.e.tuples(pred), key=_order) if pred in self.e.rels else []
        return self._rows[pred]

    def holds(self, pred: str, values) -> bool:
        return any(all(v is None or _same(v, x) for v, x in zip(values, row)) for row in self.rows(pred))

    def solve(self, body: list, bind: dict, out: list, limit: int | None = None) -> list[dict]:
        """The solutions of body (a rule body's literals) with bind's variables bound: dicts of
        out's variables (and bind's), at most limit of them, in order."""
        key = (tuple(map(str, body)), tuple(sorted((k, repr(v)) for k, v in bind.items())), tuple(out), limit)
        if key in self._solved:
            return self._solved[key]
        self.solves += 1
        if self.solves > self.limit:
            raise Budget()
        from .engine import Engine
        eqs = [Cmp("=", Var(x), Const(v)) for x, v in bind.items()]
        head = Atom("explain__", tuple(Var(v) for v in out) or (Const(0),))
        used: dict = {}
        for l in body:
            a = l.atom if isinstance(l, Neg) else l
            if isinstance(a, Atom):
                used[a.pred] = len(a.args)
            elif isinstance(a, Collect):
                used[a.aux] = self.arity(a.aux)
        q = Engine(Program([Rule(head, eqs + list(body))]), device="cpu", unknown="fail")
        for p, n in used.items():
            n = self.arity(p) if self.arity(p) is not None else n
            q.set_facts(p, self.rows(p), arity=n)
        q.run()
        sols = sorted(q.tuples("explain__"), key=_order)
        res = [dict(bind, **dict(zip(out, t))) for t in (sols if limit is None else sols[:limit])]
        self._solved[key] = res
        return res

    # ------------------------------------------------------------------ why
    def why(self, pred: str, values, budget: int = MAX_SOLVES) -> dict:
        """The proof tree of a tuple of the model (a dict: atom, kind, line, rule, bind, children)."""
        self.solves, self.limit, self.nodes = 0, budget, 0
        values = tuple(values)
        if pred != QUERY and not self.holds(pred, values):
            return {"atom": atom_text(pred, values), "kind": "absent", "children": []}
        try:
            node = self._prove(pred, values, frozenset())
        except Budget:
            node = None
        if node is None:
            return {"atom": atom_text(pred, values), "kind": "cut", "children": [],
                    "note": "the search for a proof was cut short (its budget spent)"}
        return node

    def _prove(self, pred: str, values: tuple, path: frozenset):
        """A proof of pred(values), using no tuple of path; None if there is none."""
        key = (pred, values)
        if key in path:
            return None
        self.nodes += 1
        if self.nodes > MAX_NODES:
            return {"atom": atom_text(pred, values), "kind": "more", "children": []}
        rules = self.rules.get(pred, [])
        for r in rules:   # (a fact of the program first)
            if not r.body and len(r.head.args) == len(values) and \
                    all(isinstance(t, Const) and _same(t.value, v) for t, v in zip(r.head.args, values)):
                return {"atom": atom_text(pred, values), "kind": "fact", "line": r.line, "children": []}
        proper = [r for r in rules if r.body]
        if not proper:
            return {"atom": atom_text(pred, values), "kind": "given", "children": []}
        path = path | {key}
        aggregated = any(isinstance(t, Agg) for r in proper for t in r.head.args)
        if aggregated:
            return self._prove_aggregate(pred, values, proper, path)
        for r in proper:
            b = self._unify(r.head, values)
            if b is None:
                continue
            out = named(set().union(*(lit_vars(l) for l in r.body)) - set(b))
            for sol in self.solve(r.body, b, out, ALTERNATIVES):
                children = self._children(r, sol, path)
                if children is not None:
                    atom = ", ".join(lit_text(lit_subst(l, sol)) for l in r.body) if pred == QUERY \
                        else atom_text(pred, values)
                    return {"atom": atom, "kind": "query" if pred == QUERY else "rule",
                            "line": r.line, "rule": str(r), "bind": _bind_text(sol, r), "children": children}
        return None

    def _prove_aggregate(self, pred, values, proper, path):
        """A tuple of an aggregate (sum, min, max): its group's contributions - all of a sum's
        (some), the winning ones of a min or max - each with its proof."""
        kids, total, op = [], 0, None
        for r in proper:
            ai = next(i for i, t in enumerate(r.head.args) if isinstance(t, Agg))
            op, var = r.head.args[ai].op, r.head.args[ai].var.name
            keys = values[:ai] + values[ai + 1:]
            b = self._unify(Atom(r.head.pred, r.head.args[:ai] + r.head.args[ai + 1:]), keys)
            if b is None:
                continue
            out = named(set().union(*(lit_vars(l) for l in r.body)) - set(b))
            sols = self.solve(r.body, b, out)
            if op in ("min", "max"):
                sols = [s for s in sols if _same(s.get(var), values[ai])]
            total += len(sols)
            if sols and not any(isinstance(l, (Atom, Neg, Collect)) for l in r.body):
                kids.append({"atom": atom_text(pred, values), "kind": "fact", "line": r.line, "children": []})
                continue   # (a fact of an aggregated predicate: dist(a, 0) under a table mode)
            for sol in sols[:max(0, CONTRIBUTIONS - len(kids))]:
                children = self._children(r, sol, path)
                if children is None:
                    continue
                kids.append({"atom": f"{var} = {_value_text(sol.get(var))}", "kind": "rule", "line": r.line,
                             "rule": str(r), "bind": _bind_text(sol, r), "children": children})
        if not kids:
            return None
        if total == 1 and kids[0]["kind"] == "fact":
            return kids[0]
        node = {"atom": atom_text(pred, values), "kind": "aggregate", "op": op, "children": kids,
                "note": (f"{op} of {total} contribution{'s' if total != 1 else ''}" if op == "sum"
                         else f"the {op}: {total} contribution{'s' if total != 1 else ''} reach it")}
        if total > len(kids):
            node["children"].append({"atom": f"… {total - len(kids)} more", "kind": "more", "children": []})
        return node

    def _children(self, r: Rule, sol: dict, path: frozenset):
        """The proofs of a rule's body literals under a solution (None: an atom has no proof
        here - it would need a tuple of the path)."""
        out = []
        for l in r.body:
            g = lit_subst(l, sol)
            if isinstance(g, Atom):
                vals = tuple(t.value if isinstance(t, Const) else None for t in g.args)
                if any(v is None for v in vals):   # (an anonymous variable: a witness)
                    w = self.solve([g], {}, sorted(lit_vars(g)), 1)
                    if not w:
                        return None
                    g = lit_subst(g, w[0])
                    vals = tuple(t.value if isinstance(t, Const) else None for t in g.args)
                p = self._prove(g.pred, vals, path)
                if p is None:
                    return None
                if internal(g.pred) and p.get("kind") == "rule":   # (an auxiliary rule: its body, in place)
                    out += p["children"]
                else:
                    out.append(p)
            elif isinstance(g, Neg):
                out.append({"atom": "\\+ " + lit_text(g.atom), "kind": "not", "children": [],
                            "pattern": _pattern(g.atom)})
            elif isinstance(g, Collect):
                out.append({"atom": self._collect_text(g, sol), "kind": "aggregate", "children": []})
            else:
                out.append({"atom": lit_text(g), "kind": "test", "children": []})
        return out

    def _collect_text(self, g: Collect, sol) -> str:
        res = g.args[-1]
        aux = self.rules.get(g.aux, [])
        goal = ", ".join(lit_text(lit_subst(l, sol)) for l in aux[0].body) if aux else g.aux
        val = _value_text(res.value) if isinstance(res, Const) else str(res)
        return f"{g.kind} of {goal}: {val}"

    def _unify(self, head: Atom, values) -> dict | None:
        b: dict = {}
        if len(head.args) != len(values):
            return None
        for t, v in zip(head.args, values):
            if v is None or isinstance(t, Agg):
                continue
            if isinstance(t, Var):
                if t.name.startswith("_#"):
                    continue
                if t.name in b and not _same(b[t.name], v):
                    return None
                b[t.name] = v
            elif isinstance(t, Const):
                if not _same(t.value, v):
                    return None
            else:
                return None
        return b

    # ------------------------------------------------------------------ why not
    def why_not(self, pred: str, values, budget: int = 400) -> dict:
        """Why pred(values) is not in the model (None: any value): for each rule of pred, the
        first body literal (in the source's order) that no longer has a solution, with examples
        of the bindings up to it."""
        self.solves, self.limit = 0, budget
        values = tuple(values)
        res = {"atom": atom_text(pred, values), "holds": self.holds(pred, values), "rules": []}
        rules = self.rules.get(pred, [])
        if not rules:
            res["note"] = (f"{display(pred)} is a relation of given facts (no rule derives it)"
                           if self.arity(pred) is not None else f"no rule or fact defines {display(pred)}")
            return res
        facts = [r for r in rules if not r.body]
        if facts:
            res["facts"] = {"count": len(facts), "lines": sorted({r.line for r in facts if r.line})[:12]}
        try:
            for r in rules:
                if r.body:
                    res["rules"].append(self._rule_fails(r, values))
        except Budget:
            res["note"] = "cut short (its budget spent)"
        return res

    def _rule_fails(self, r: Rule, values) -> dict:
        """A rule's funnel: literal by literal (in the source's order), how many bindings get
        past it, and some of those it drops, each with what to ask next (why not the atom it
        needed, why the atom whose negation it needed); then where they all are gone."""
        item = {"line": r.line, "rule": str(r), "steps": []}
        head = r.head
        if any(isinstance(t, Agg) for t in head.args):   # (an aggregate: its groups, not its value)
            ai = next(i for i, t in enumerate(head.args) if isinstance(t, Agg))
            values = values[:ai] + (None,) + values[ai + 1:]
        b = self._unify(head, values)
        if b is None:
            item.update(fails=-1, reason="its head does not match (a different constant)")
            return item
        last = [b]
        for k in range(1, len(r.body) + 1):
            prefix, lit = r.body[:k], r.body[k - 1]
            out = named(set().union(*(lit_vars(l) for l in prefix)) - set(b))
            try:
                sols = self.solve(prefix, b, out)
            except Budget:
                raise
            except Exception:   # (a prefix that cannot run alone: unsafe until a later literal)
                item["steps"].append({"literal": lit_text(lit), "count": None})
                continue
            keys = sorted(last[0]) if last else []
            past = {tuple(repr(s.get(v)) for v in keys) for s in sols}
            dropped = [s for s in last if tuple(repr(s.get(v)) for v in keys) not in past]
            step = {"literal": lit_text(lit), "count": len(sols), "before": len(last),
                    "dropped": [self._drop(lit, s, r) for s in dropped[:DROPPED]], "more": max(0, len(dropped) - DROPPED)}
            item["steps"].append(step)
            if not sols:
                g = lit_subst(lit, last[0])
                item.update(fails=k - 1, literal=lit_text(lit), instance=lit_text(g),
                            examples=[_bind_text(s, r) for s in last[:3]] if k > 1 else [], reason=_reason(g))
                if isinstance(g, Atom):
                    item["pattern"] = _pattern(g)
                elif isinstance(g, Neg):
                    item["holds_pattern"] = _pattern(g.atom)
                return item
            last = sols
        item.update(fails=None, reason="its body has solutions: the tuple is derived with other values "
                                       "(an aggregate's), or it is not in the model's last state")
        item["examples"] = [_bind_text(s, r) for s in last[:3]]
        return item

    def _drop(self, lit, s: dict, r: Rule) -> dict:
        """A binding a literal dropped, and the question that explains it."""
        g = lit_subst(lit, s)
        d = {"bind": _bind_text(s, r), "instance": lit_text(g)}
        if isinstance(g, Atom):
            d["whynot"] = _pattern(g)["text"]
        elif isinstance(g, Neg):
            w = self.solve([g.atom], {}, sorted(lit_vars(g.atom)), 1)   # (the tuple that holds)
            d["why"] = _pattern(lit_subst(g.atom, w[0]) if w else g.atom)["text"]
        return d

    # ------------------------------------------------------------------ queries
    def query(self, goal: str, limit: int = 12, budget: int = MAX_SOLVES) -> dict:
        """A goal's answers, each with its proof; if it has none, why not."""
        from . import repl
        names = repl.goal_vars(goal) or []
        head = f"{QUERY}({', '.join(names)})" if names else f"{QUERY}(0)"
        defined = {(display(p), n) for p, n in self.e.arity.items()}
        q = parse(f"{head} :- {goal}.", defined=defined)
        multi = {p.rpartition("/")[0] for p in self.e.arity if "/" in p}
        q = by_arity(q, multi) if multi else q
        qrules = [r for r in q.rules if r.head.pred == QUERY]
        aux = [r for r in q.rules if r.head.pred != QUERY]
        for r in aux:   # (the goal's own auxiliary rules: its aggregates, disjunctions)
            self.rules.setdefault(r.head.pred, []).append(r)
        self.rules[QUERY] = qrules
        for r in qrules:
            r.line = None
        out = {"goal": goal, "names": names, "answers": []}
        rows = set()
        try:
            for r in qrules:
                vs = named(set().union(*(lit_vars(l) for l in r.body)))
                for s in self.solve(r.body, {}, vs):
                    rows.add(tuple(s.get(n) for n in names) if names else (0,))
        except Budget:
            pass
        rows = sorted(rows, key=_order)
        out["count"] = len(rows)
        used: dict = {}
        for row in rows[:limit]:
            t0 = time.perf_counter()
            proof = self.why(QUERY, row, budget)
            _count_lines(proof, used)
            out["answers"].append({"row": list(row) if names else [], "proof": proof,
                                   "ms": round((time.perf_counter() - t0) * 1000, 1)})
        out["used"] = {str(k): v for k, v in sorted(used.items())}
        if not rows:
            wn = self.why_not(QUERY, tuple(None for _ in names) or (0,))
            wn["atom"] = goal
            for item in wn["rules"]:
                item["rule"] = "?- " + goal
            out["why_not"] = wn
        return out

    # ------------------------------------------------------------------ the rules' work
    def profile(self, seconds: float = 20.0) -> dict:
        """Per rule: the distinct tuples (groups, for an aggregate) its body derives in the
        model, and how many of them no other rule of its predicate derives."""
        t0 = time.perf_counter()
        derived: dict = {}
        out = []
        self.limit = 10 ** 9
        for r in self.prog.rules:
            if internal(r.head.pred) or not any(isinstance(l, (Atom, Neg, Collect)) for l in r.body):
                continue   # (a fact - dist(a, 0) under a table mode is a rule of an equation)
            item = {"line": r.line, "rule": str(r), "pred": display(r.head.pred)}
            if time.perf_counter() - t0 > seconds:
                item["skipped"] = True
                out.append(item)
                continue
            keys = [t for t in r.head.args if not isinstance(t, Agg)]
            vs = named(set().union(*(lit_vars(l) for l in r.body)))
            try:
                sols = self.solve(r.body, {}, vs)
            except Exception as ex:   # (a rule only safe on demand, a constrained one: not measured)
                item["error"] = str(ex).splitlines()[0][:200]
                out.append(item)
                continue
            heads = {tuple(s.get(t.name) if isinstance(t, Var) else t.value if isinstance(t, Const) else None
                           for t in keys) for s in sols}
            derived[id(r)] = heads
            item.update(solutions=len(sols), tuples=len(heads), id=id(r), head=r.head.pred)
            out.append(item)
        for item in out:
            if "id" not in item:
                continue
            others = set()
            for r in self.prog.rules:
                if r.head.pred == item["head"] and id(r) != item["id"] and id(r) in derived:
                    others |= derived[id(r)]
            item["only"] = len(derived[item["id"]] - others)
            del item["id"], item["head"]
        return {"rules": out, "seconds": round(time.perf_counter() - t0, 3)}

    # ------------------------------------------------------------------ the program's shape
    def graph(self) -> dict:
        return program_graph(self.prog, self.e)


def program_graph(prog: Program, e=None) -> dict:
    """The predicates (rows, rules' lines, whether recursive) and the edges body -> head:
    negated, through an aggregate, and inside a recursion. Auxiliary predicates are folded into
    the rules that use them."""
    rules: dict = {}
    for r in prog.rules:
        rules.setdefault(r.head.pred, []).append(r)

    def sources(l, seen=()):
        """(pred, negated, aggregated) for a body literal, through auxiliary predicates."""
        if isinstance(l, Neg):
            return [(p, True, a) for p, _, a in sources(l.atom, seen)]
        if isinstance(l, Collect):
            return [(p, n, True) for r in rules.get(l.aux, []) if l.aux not in seen
                    for b in r.body for p, n, _ in sources(b, seen + (l.aux,))]
        if isinstance(l, Atom):
            if internal(l.pred):
                if l.pred in seen:
                    return []
                return [(p, n, a or any(isinstance(t, Agg) for t in r.head.args)) for r in rules.get(l.pred, [])
                        for b in r.body for p, n, a in sources(b, seen + (l.pred,))]
            return [(l.pred, False, False)]
        return []
    preds: dict = {}
    edges: dict = {}

    def node(p):
        if p not in preds:
            preds[p] = {"name": display(p), "pred": p, "lines": [], "facts": 0, "rules": 0}
        return preds[p]
    for r in prog.rules:
        if internal(r.head.pred):
            continue
        n = node(r.head.pred)
        if r.body:
            n["rules"] += 1
        else:
            n["facts"] += 1
        if r.line and (r.body or len(n["lines"]) < 3) and r.line not in n["lines"]:
            n["lines"].append(r.line)
        agg = any(isinstance(t, Agg) for t in r.head.args)
        for l in r.body:
            for p, neg, a in sources(l):
                node(p)
                k = (p, r.head.pred)
                ed = edges.setdefault(k, {"from": p, "to": r.head.pred, "neg": False, "agg": False, "lines": []})
                ed["neg"] |= neg
                ed["agg"] |= a or agg
                if r.line and r.line not in ed["lines"]:
                    ed["lines"].append(r.line)
    # strongly connected components: recursion
    succ: dict = {}
    for (a, b) in edges:
        succ.setdefault(a, []).append(b)
    comp = _scc(list(preds), succ)
    for (a, b), ed in edges.items():
        ed["recursive"] = comp[a] == comp[b] and (a != b or a in succ.get(a, []))
    for p, n in preds.items():
        n["recursive"] = any(ed["recursive"] for (a, b), ed in edges.items() if b == p)
        n["component"] = comp[p]
        if e is not None:
            n["count"] = len(e.rels[p]) if p in e.rels else 0
            n["arity"] = e.arity.get(p)
    return {"preds": sorted(preds.values(), key=lambda n: n["name"]), "edges": list(edges.values())}


def _scc(nodes, succ) -> dict:
    """Tarjan's strongly connected components: node -> component number."""
    index, low, on, stack, comp = {}, {}, set(), [], {}
    counter = [0]

    def visit(v):
        work = [(v, iter(succ.get(v, [])))]
        index[v] = low[v] = counter[0]; counter[0] += 1
        stack.append(v); on.add(v)
        while work:
            u, it = work[-1]
            for w in it:
                if w not in index:
                    index[w] = low[w] = counter[0]; counter[0] += 1
                    stack.append(w); on.add(w)
                    work.append((w, iter(succ.get(w, []))))
                    break
                if w in on:
                    low[u] = min(low[u], index[w])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[u])
                if low[u] == index[u]:
                    c = len(set(comp.values()))
                    while True:
                        w = stack.pop(); on.discard(w); comp[w] = c
                        if w == u:
                            break
    for v in nodes:
        if v not in index:
            visit(v)
    return comp


def _order(row):
    return tuple((0, x) if isinstance(x, (int, float)) and not isinstance(x, bool) else (1, str(x)) for x in row)


def _bind_text(sol: dict, r: Rule) -> dict:
    """The bindings of a rule's named variables (as source text)."""
    vs = named(set().union(*(lit_vars(l) for l in r.body)) | set().union(*(term_vars(t) for t in r.head.args)))
    return {v: _value_text(sol[v]) for v in vs if v in sol and not v.startswith("_")}


def _pattern(a: Atom) -> dict:
    """An atom with constants and unbound places, for a page to ask about (why / why not)."""
    vals = [t.value if isinstance(t, Const) else None for t in a.args]
    return {"pred": a.pred, "values": vals, "text": atom_text(a.pred, vals)}


def _reason(g) -> str:
    if isinstance(g, Atom):
        return f"no {display(g.pred)} tuple matches"
    if isinstance(g, Neg):
        return f"{lit_text(g.atom)} holds, so its negation fails"
    if isinstance(g, Collect):
        return "the aggregate's condition fails"
    return "the test fails"


def _count_lines(node: dict, used: dict):
    if node.get("line") and node.get("kind") in ("rule", "fact", "aggregate"):
        used[node["line"]] = used.get(node["line"], 0) + 1
    for c in node.get("children", []):
        _count_lines(c, used)


def tree_text(node: dict, indent: str = "") -> list[str]:
    """A proof tree as indented lines (the toplevel's why/1)."""
    where = f"   [line {node['line']}]" if node.get("line") else ""
    kind = {"fact": "  (fact)", "given": "  (given)", "not": "  (not derivable)", "test": "", "more": "",
            "aggregate": f"  ({node['note']})" if node.get("note") else "", "cut": "  (search cut short)",
            "absent": "  (not in the model)"}.get(node.get("kind"), "")
    out = [f"{indent}{node['atom']}{kind}{where}"]
    for c in node.get("children", []):
        out += tree_text(c, indent + "   ")
    return out
