"""Weighted constraints: semiring aggregates combined with (finite-domain) constraints.

A WEIGHTED constrained predicate has an aggregate as its last head argument:

    best(I ; W, max(V)) :- ...

A tuple is a ground key plus a TABLE: for every assignment of the constrained variables (each
in {0..D-1}) the ⊕ of the value over all derivations (D^k entries; absent = no derivation;
for sum, a total of 0 is absent too: the semiring's zero). In bodies, the last argument of a
weighted atom is its VALUE at the atom's assignment. Variables defined from values (or from
constrained variables) by '=' are values too; comparisons that involve values are per-
assignment filters. A rule's value is aggregated, per head assignment, over the variables the
head drops — ⊕ (max / min / sum) also projects. Tuples with one key merge pointwise by ⊕.
The meaning is exactly the ground program with every constrained variable over dom(0..D-1).

Rules evaluated here: those with a weighted head or a weighted body atom, and constrained
rules with an ordinary aggregated head (an ⊕ over all assignments: e.g. counting solutions).
Equations with a ±1 coefficient DETERMINE a variable from the others (I = I0 + 1 style), so
only the free variables are enumerated: a knapsack row is D assignments, not D².
"""
from __future__ import annotations

import torch

from .parser import Agg, Atom, Cmp, Const, Rule, Var, _isolate, _occurs, term_vars

I64 = torch.int64
ABSENT = -1        # a table entry with no value (values are ids, >= 0)
_SENT = (1 << 62)  # min: absent while reducing (above every id)


def weighted_preds(rules) -> dict:
    """pred -> 'max' | 'min' | 'sum' for predicates with an aggregate after ';' in a head."""
    out = {}
    for r in rules:
        h = r.head
        if h.split is not None and h.args and isinstance(h.args[-1], Agg):
            if out.setdefault(h.pred, h.args[-1].op) != h.args[-1].op:
                raise ValueError(f"{h.pred}: conflicting aggregates")
        elif h.split is not None and any(isinstance(t, Agg) for t in h.args):
            raise ValueError(f"rule {r}: the aggregate of a constrained head is its last argument")
    return out


def translate(e, rule: Rule):
    """A rule touching weighted constraints -> (join rule, plan). The join rule computes the
    ground part (ordinary atoms, stored constrained atoms as payload columns, ground filters);
    the plan says how finish() turns each join row into head rows: the constrained variables
    (free ones enumerated, determined ones solved for), the constraints, value definitions and
    filters, and the head's kind - table (weighted), set (constrained), agg (aggregated) or
    ground. e: the engine (its domain, symbols and predicate kinds)."""
    W, dom = e.wclp, e.dom
    if dom.name != "fd":
        raise ValueError(f"rule {rule}: semiring values over constraints need domain='fd' "
                         f"(a value per assignment); {dom.name} constraints have no exact ones")
    D = dom.D
    head = rule.head
    if not rule.body:
        raise ValueError(f"{rule}: a weighted fact needs a body (e.g. `p(a ; 0, max(V)) :- V = 5.`)")
    atoms = [l for l in rule.body if isinstance(l, Atom)]
    # positions: ground (key) / constrained / value
    ground, cvars, vals = set(), [], []

    def note_c(name):
        if name not in cvars:
            cvars.append(name)
    for a in atoms:
        if a.pred in e.clp:
            m, k = e.clp[a.pred]
            ground |= {t.name for t in a.args[:m] if isinstance(t, Var)}
            for t in a.args[m:m + k]:
                if isinstance(t, Var):
                    note_c(t.name)
            if a.pred in W and isinstance(a.args[-1], Var):
                vals.append(a.args[-1].name)
        else:
            ground |= {t.name for t in a.args if isinstance(t, Var)}
    hk = None
    if head.pred in e.clp:
        m, k = e.clp[head.pred]
        hk = (m, k)
        for t in head.args[m:m + k]:
            if isinstance(t, Var) and t.name not in ground:
                note_c(t.name)
    vals_set = set(vals)
    ground -= set(cvars) | vals_set
    pending = [l for l in rule.body if isinstance(l, Cmp)]
    # '=' propagation: ground definitions (stay in the join), value definitions, determined
    # constrained variables (equations solved for a ±1 variable) — to a fixpoint
    defs, gdefs = [], []
    changed = True
    while changed:
        changed = False
        for l in list(pending):
            if l.op != "=":
                continue
            for a, b in ((l.left, l.right), (l.right, l.left)):
                if not isinstance(a, Var) or a.name in ground or a.name in vals_set or a.name in cvars:
                    continue
                bv = term_vars(b)
                if bv <= ground and atoms:  # (no atoms, no join: definitions are values)
                    ground.add(a.name)
                    gdefs.append(l)
                elif bv <= ground | vals_set | set(cvars):
                    vals_set.add(a.name)
                    defs.append((a.name, b))
                else:
                    continue
                pending.remove(l)
                changed = True
                break
    hv = None  # the head's value variable
    if head.args and isinstance(head.args[-1], Agg):
        hv = head.args[-1].var.name
    elif head.pred in e.agg or head.pred in e.sums:
        pos = e.agg[head.pred][0] if head.pred in e.agg else e.sums[head.pred]
        hv = head.args[pos].name
    if hv is not None and hv not in vals_set and hv not in ground:
        raise ValueError(f"rule {rule}: the aggregated value {hv} is not defined")
    # constraints: any integer arithmetic over ground and constrained variables, tested per
    # assignment (finite domains enumerate them); value comparisons: per-assignment filters
    cons, vfilters, gfilters = [], [], []
    for l in pending:
        vs = term_vars(l.left) | term_vars(l.right)
        if vs <= ground:
            gfilters.append(l)
        elif vs & vals_set:
            vfilters.append(l)
        elif vs <= ground | set(cvars):
            cons.append(l)
        else:
            raise ValueError(f"rule {rule}: unsafe variables {sorted(vs - ground - set(cvars) - vals_set)}")
    # an equation DETERMINES a constrained variable occurring once in it under + and - (solved
    # for it). Greedy, in order: the solved expression may use only variables that are free (not
    # yet chosen) or determined earlier, and a variable chosen later never appears in an earlier
    # one's expression — so evaluating in this order is always possible. Only the rest are
    # enumerated; unused equations stay constraints.
    determined, order, used, mentioned = set(), [], set(), set()
    for ci, l in enumerate(cons):
        if l.op != "=":
            continue
        for a, b in ((l.left, l.right), (l.right, l.left)):
            cand = [x for x in cvars if x not in determined and x not in mentioned
                    and _occurs(a, x) == 1 and not _occurs(b, x)]
            expr = _isolate(a, cand[0], b) if cand else None
            if expr is not None:
                v = cand[0]
                determined.add(v)
                mentioned |= term_vars(expr) & set(cvars)
                order.append((cvars.index(v), expr))
                used.add(ci)
                break
    free = sorted(i for i, v in enumerate(cvars) if v not in determined)
    lins = [l for ci, l in enumerate(cons) if ci not in used]
    if D ** len(free) > dom.limit:
        raise ValueError(f"rule {rule}: {len(free)} free constrained variables over {{0..{D - 1}}} give "
                         f"{D ** len(free):,} assignments (limit {dom.limit:,})")
    # the join rule: ordinary atoms, physical constrained atoms (payload variables), ground
    # filters and definitions; its head: the ground variables needed after the join
    body, embeds = [], []
    for n_atom, l in enumerate(rule.body):
        if isinstance(l, Atom) and l.pred in e.clp:
            m, k = e.clp[l.pred]
            width = 1 if l.pred in W else dom.width(k)  # (weighted: its table id)
            evars = [f"_we{n_atom}_{j}" for j in range(width)]
            cmap = []
            for t in l.args[m:m + k]:
                if isinstance(t, Var) and t.name in cvars:
                    cmap.append(("v", cvars.index(t.name)))
                elif isinstance(t, Var):
                    cmap.append(("g", t.name))
                else:
                    cmap.append(("c", t.value))
            body.append(Atom(l.pred, tuple(l.args[:m]) + tuple(Var(x) for x in evars)))
            embeds.append({"cols": evars, "cmap": cmap, "kind": "table" if l.pred in W else "set", "pred": l.pred,
                           "value": l.args[-1].name if l.pred in W and isinstance(l.args[-1], Var) else None})
        elif isinstance(l, Cmp):
            if l in gfilters or l in gdefs:
                body.append(l)
        else:
            body.append(l)
    need = set()
    for _, b in defs:
        need |= term_vars(b) & ground
    for l in vfilters:
        need |= (term_vars(l.left) | term_vars(l.right)) & ground
    for l in lins:
        need |= (term_vars(l.left) | term_vars(l.right)) & ground
    for _, expr in order:
        need |= term_vars(expr) & ground
    hground = list(head.args[:hk[0]]) if hk else [t for t in head.args if not isinstance(t, Agg)]
    if hk is None and hv is not None:  # an ordinary aggregated head: its value column
        hground = list(head.args)
    for t in hground:
        if isinstance(t, Var) and t.name in ground:
            need.add(t.name)
    if hv in ground:
        need.add(hv)
    gnames = sorted(need)
    synth = [Var(g) for g in gnames] + [Var(x) for emb in embeds for x in emb["cols"]]
    col = {v.name: i for i, v in enumerate(synth)}
    for emb in embeds:
        emb["cols"] = [col[x] for x in emb["cols"]]
        emb["cmap"] = [(k_, col[x]) if k_ == "g" else (k_, x) for k_, x in emb["cmap"]]
    if hk is not None:
        m, k = hk
        hidx = []
        for t in head.args[m:m + k]:
            if isinstance(t, Var) and t.name in cvars:
                hidx.append(("v", cvars.index(t.name)))
            elif isinstance(t, Var):
                hidx.append(("g", col[t.name]))
            else:
                hidx.append(("c", t.value))
        kind = "table" if head.pred in W else "set"
        hgr = [("col", col[t.name]) if isinstance(t, Var) else ("const", e.symbols.intern(t.value))
               for t in head.args[:m]]
    else:
        hidx, k = None, 0
        if hv is not None:
            kind = "agg"
            pos = e.agg[head.pred][0] if head.pred in e.agg else e.sums[head.pred]
        else:
            kind, pos = "ground", None
        hgr = []
        for i, t in enumerate(head.args):
            if i == pos:
                hgr.append(("value", None))
            elif isinstance(t, Var):
                if t.name not in col:
                    raise ValueError(f"rule {rule}: head variable {t.name} is constrained or a value; "
                                     f"use a constrained or aggregated head")
                hgr.append(("col", col[t.name]))
            else:
                hgr.append(("const", e.symbols.intern(t.value)))
    op = W.get(head.pred) or (e.agg[head.pred][1] if head.pred in e.agg else "sum" if head.pred in e.sums else None)
    plan = {"weighted": True, "atoms": any(isinstance(l, Atom) for l in body), "nv": len(cvars), "cvars": cvars, "free": free,
            "order": order, "lins": lins,
            "embed": embeds, "defs": defs, "vfilters": vfilters, "col": col, "kind": kind, "hidx": hidx,
            "hk": k, "hgr": hgr, "hv": hv, "op": op, "head_pred": head.pred, "rule": rule,
            "ground": [x for x in hgr if x[0] != "value"], "head": hidx}
    return Rule(Atom(head.pred, tuple(synth)), body), plan


# ----------------------------------------------------------------------------- evaluation
def finish(e, rule, rows: torch.Tensor) -> torch.Tensor:
    """Join rows of a weighted rule -> head rows: ground key + table (weighted head), + bitset
    (constrained head), + value (aggregated head) or the ground tuple (ordinary head)."""
    plan, dom, dev = e.clp_rules[id(rule)], e.dom, e.device
    D = dom.D
    A = D ** len(plan["free"])
    width_out = _out_width(plan, dom)
    n = len(rows)
    chunk = max(1, int(e.mem_budget // 8 // max(1, A * (8 + len(plan["cvars"]) + len(plan["embed"]))
                                                  + width_out)))
    outs = [_finish_chunk(e, plan, rows[i:i + chunk]) for i in range(0, n, chunk)] if n else []
    outs = [o for o in outs if len(o)]
    if not outs:
        ncol = len(plan["hgr"]) + (width_out if plan["kind"] in ("table", "set") else 0)
        return torch.empty((0, ncol), dtype=I64, device=dev)
    return torch.cat(outs) if len(outs) > 1 else outs[0]


def _out_width(plan, dom):
    """Payload columns of a head row: a table (D^k values), a bitset, or none."""
    if plan["kind"] == "table":
        return dom.D ** plan["hk"]
    if plan["kind"] == "set":
        return dom.width(plan["hk"])
    return 0


def _ids(v: torch.Tensor) -> torch.Tensor:
    """Natural numbers -> their ids (an integer n is the id 2n)."""
    return v * 2


def _whole_table(plan):
    """An aggregate over one stored table and nothing else (opt(max(V)) :- last(I), best(I ; W, V)):
    the table row itself is the value per assignment."""
    emb = plan["embed"]
    return (plan["kind"] == "agg" and len(emb) == 1 and emb[0]["kind"] == "table" and not plan["order"]
            and not plan["lins"] and not plan["defs"] and not plan["vfilters"] and emb[0]["value"] == plan["hv"]
            and emb[0]["cmap"] == [("v", i) for i in plan["free"]] and len(plan["free"]) == plan["nv"])


def _finish_chunk(e, plan, rows):
    """finish() for one chunk of join rows: an (n, A) grid of rows × free assignments."""
    dom, dev = e.dom, e.device
    D = dom.D
    n = len(rows)
    free = plan["free"]
    if _whole_table(plan):  # (no per-assignment step: reduce the stored rows)
        emb = plan["embed"][0]
        V = e._w_tables(emb["pred"], rows[:, emb["cols"][0]])
        return _agg_rows(e, plan, rows, reduce_rows(V, V >= 0, plan["op"]))
    A = D ** len(free)
    g = dom.grid(len(free), dev) if free else torch.zeros((1, 0), dtype=I64, device=dev)
    # values of the constrained variables per (row, assignment): free ones from the grid
    X = {}
    for j, v in enumerate(free):
        X[v] = g[:, j].reshape(1, A).expand(n, A)
    ok = torch.ones((n, A), dtype=torch.bool, device=dev)

    def gval(c):  # a ground column as an integer (non-integers: the row is infeasible)
        x = rows[:, c]
        return x, (x & 1) == 0

    cv = plan["cvars"]
    bad = torch.zeros((n, 1), dtype=torch.bool, device=dev)

    def ival(t):
        """Integer value of a constraint term per (row, assignment): true integers (negative
        intermediate values are fine, unlike the engine's natural-number arithmetic)."""
        nonlocal bad
        if isinstance(t, Var):
            if t.name in cv:
                return X[cv.index(t.name)]
            x, isint = gval(plan["col"][t.name])
            bad = bad | ~isint.reshape(n, 1)
            return ((x >> 1) - e.symbols.off).reshape(n, 1)
        if isinstance(t, Const):
            if not isinstance(t.value, int):
                raise ValueError(f"constraints are over integers, not {t.value!r}")
            return torch.full((1, 1), t.value, dtype=I64, device=dev)
        a, b = ival(t.args[0]), ival(t.args[1])
        if t.op == "+":
            return a + b
        if t.op == "-":
            return a - b
        if t.op == "*":
            return a * b
        if t.op == "min":
            return torch.minimum(a, b)
        if t.op == "max":
            return torch.maximum(a, b)
        if t.op in ("div", "mod"):
            bad = bad | (b == 0).any(1, keepdim=True) if b.shape[1] == 1 else bad
            bs = torch.where(b == 0, 1, b)
            return torch.div(a, bs, rounding_mode="floor") if t.op == "div" else torch.remainder(a, bs)
        raise ValueError(f"{t.op} is not allowed in a constraint")

    for v, expr in plan["order"]:  # determined variables, solved for
        val = ival(expr).expand(n, A)
        ok &= (val >= 0) & (val < D)
        X[v] = val.clamp(0, D - 1)
    for l in plan["lins"]:
        a, b = ival(l.left).expand(n, A), ival(l.right).expand(n, A)
        ok &= {"=": a == b, "!=": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[l.op]
    ok &= ~bad

    def index(cmap):
        """Per (row, assignment): the index of an atom's assignment in a table / bitset of
        D^k entries (cmap: per argument ("v", variable) | ("g", column) | ("c", constant));
        rows whose values fall outside {0..D-1} drop out of ok."""
        nonlocal ok
        idx = torch.zeros((n, A), dtype=I64, device=dev)
        for kind, x in cmap:
            if kind == "v":
                xv = X[x]
            elif kind == "g":
                gv, isint = gval(x)
                ok &= isint.reshape(n, 1)
                xv = ((gv >> 1) - e.symbols.off).reshape(n, 1).expand(n, A)
            else:
                xv = torch.full((n, A), int(x), dtype=I64, device=dev)
            ok &= (xv >= 0) & (xv < D)
            idx = idx * D + xv.clamp(0, D - 1)
        return idx

    vals = {}
    for emb in plan["embed"]:  # stored constraints / tables at the atom's assignment
        idx = index(emb["cmap"])
        P = e._w_tables(emb["pred"], rows[:, emb["cols"][0]]) if emb["kind"] == "table" else rows[:, emb["cols"]]
        if emb["kind"] == "table":
            t = torch.gather(P, 1, idx)
            ok &= t >= 0
            if emb["value"]:
                vals[emb["value"]] = t
        else:
            words = torch.gather(P, 1, idx // dom.BITS)
            ok &= ((words >> (idx % dom.BITS)) & 1) == 1
    # value definitions and filters, evaluated as the engine evaluates terms (ids)
    NA = n * A
    binding = {}

    def bind(name):
        if name in binding:
            return
        if name in vals:
            binding[name] = vals[name].reshape(NA)
        elif name in plan["cvars"]:
            binding[name] = _ids(X[plan["cvars"].index(name)]).reshape(NA)
        elif name in plan["col"]:
            binding[name] = rows[:, plan["col"][name]].reshape(n, 1).expand(n, A).reshape(NA)

    for name, expr in plan["defs"]:
        for v in term_vars(expr):
            bind(v)
        r = e._value(expr, binding, NA)
        binding[name] = r
        vals[name] = r.reshape(n, A)
        ok &= vals[name] >= 0
    for l in plan["vfilters"]:
        for v in term_vars(l.left) | term_vars(l.right):
            bind(v)
        a, b = e._value(l.left, binding, NA), e._value(l.right, binding, NA)
        ok &= e._compare(l.op, a, b).reshape(n, A) & (a >= 0).reshape(n, A) & (b >= 0).reshape(n, A)
    # the head
    kind, op = plan["kind"], plan["op"]
    hv = plan["hv"]
    if hv is not None:
        if hv in vals:
            V = vals[hv]
        else:
            bind(hv)
            V = binding[hv].reshape(n, A)
        ok &= V >= 0
    ground = []
    for k_, x in plan["hgr"]:
        if k_ == "col":
            ground.append(rows[:, x])
        elif k_ == "const":
            ground.append(torch.full((n,), x, dtype=I64, device=dev))
        else:
            ground.append(None)
    if kind in ("table", "set"):
        H = D ** plan["hk"]
        hidx = index(plan["hidx"])
        if kind == "set":
            bits = torch.zeros((n, H), dtype=torch.uint8, device=dev)
            bits = bits.scatter_reduce(1, hidx, ok.to(torch.uint8), "amax").bool()
            keep = bits.any(1)
            P = dom.pack(bits[keep])
        else:
            T = reduce_table(V, ok, hidx, H, op)
            keep = (T >= 0).any(1)
            P = T[keep]
        cols = [c[keep] for c in ground]
        return torch.cat([torch.stack(cols, 1), P], 1) if cols else P
    if kind == "agg":
        return _agg_rows(e, plan, rows, reduce_rows(V, ok, op))
    keep = ok.any(1)
    return torch.stack([c[keep] for c in ground], 1) if ground else torch.zeros((int(keep.sum()), 0), dtype=I64, device=dev)


def _agg_rows(e, plan, rows, v):
    """Head rows of an aggregated head: the ground columns and the value v per join row."""
    dev = e.device
    ground = [rows[:, x] if k_ == "col" else torch.full((len(rows),), x, dtype=I64, device=dev) if k_ == "const"
              else None for k_, x in plan["hgr"]]
    keep = v >= 0
    pos = next(i for i, (k_, _) in enumerate(plan["hgr"]) if k_ == "value")
    if pos not in e.wide_cols.get(plan["head_pred"], ()) and keep.any():  # a packed column:
        ints = v[keep & ((v & 1) == 0)]                                      # widen keys if needed
        if len(ints) and int(ints.max()).bit_length() > e.codec.B:
            from .fused import Widen
            raise Widen(int(ints.max()).bit_length())
    cols = [c[keep] if c is not None else v[keep] for c in ground]
    return torch.stack(cols, 1)


def _floaty(V):
    """Do the ids V hold a float (tag 3 in the low bits)? Sums of floats are float32 sums."""
    return bool(((V >= 0) & ((V & 3) == 3)).any())


def reduce_table(V, ok, hidx, H, op):
    """Per row: ⊕ of V over the assignments mapping to each head entry (ABSENT: none)."""
    n = len(V)
    if op == "max":
        T = torch.full((n, H), ABSENT, dtype=I64, device=V.device)
        return T.scatter_reduce(1, hidx, torch.where(ok, V, ABSENT), "amax")
    if op == "min":
        T = torch.full((n, H), _SENT, dtype=I64, device=V.device)
        T = T.scatter_reduce(1, hidx, torch.where(ok, V, _SENT), "amin")
        return torch.where(T == _SENT, ABSENT, T)
    if _floaty(V):  # float sum-product: float32 arithmetic
        from .engine import float_of_ids, ids_of_float
        f = torch.where(ok, float_of_ids(V), 0.0)
        T = torch.zeros((n, H), dtype=f.dtype, device=V.device).scatter_add(1, hidx, f)
        return torch.where(T > 0, ids_of_float(T), ABSENT)
    T = torch.zeros((n, H), dtype=I64, device=V.device).scatter_add(1, hidx, torch.where(ok, V, 0))
    return torch.where(T > 0, T, ABSENT)  # (ids 2v add up: 2a + 2b = 2(a + b); 0 is absent)


def reduce_rows(V, ok, op):
    """Per row: ⊕ of V over the assignments where ok (ABSENT: none)."""
    if op == "max":
        return torch.where(ok, V, ABSENT).amax(1)
    if op == "min":
        r = torch.where(ok, V, _SENT).amin(1)
        return torch.where(r == _SENT, ABSENT, r)
    if _floaty(V):
        from .engine import float_of_ids, ids_of_float
        f = torch.where(ok, float_of_ids(V), 0.0).sum(1)
        return torch.where(f > 0, ids_of_float(f), ABSENT)
    s = torch.where(ok, V, 0).sum(1)
    return torch.where(s > 0, s, ABSENT)


def combine(op, a, b):
    """Pointwise ⊕ of two tables (ABSENT = no value)."""
    if op == "max":
        return torch.maximum(a, b)
    if op == "min":
        x = torch.where(a < 0, _SENT, a)
        y = torch.where(b < 0, _SENT, b)
        r = torch.minimum(x, y)
        return torch.where(r == _SENT, ABSENT, r)
    if _floaty(a) or _floaty(b):
        from .engine import float_of_ids, ids_of_float
        f = torch.where(a >= 0, float_of_ids(a), 0.0) + torch.where(b >= 0, float_of_ids(b), 0.0)
        return torch.where(f > 0, ids_of_float(f), ABSENT)
    r = torch.where(a > 0, a, 0) + torch.where(b > 0, b, 0)
    return torch.where(r > 0, r, ABSENT)


def merge_by_key(op, keys, tables):
    """Rows with equal keys -> one row each: (unique keys, ⊕ of their tables)."""
    uk, inv = torch.unique(keys, return_inverse=True)
    n, H = len(uk), tables.shape[1]
    if op in ("max", "min"):
        x = tables if op == "max" else torch.where(tables < 0, _SENT, tables)
        T = torch.full((n, H), ABSENT if op == "max" else _SENT, dtype=I64, device=tables.device)
        T = T.scatter_reduce(0, inv.reshape(-1, 1).expand_as(x), x, "amax" if op == "max" else "amin")
        if op == "min":
            T = torch.where(T == _SENT, ABSENT, T)
        return uk, inv, T
    if _floaty(tables):
        from .engine import float_of_ids, ids_of_float
        f = torch.where(tables >= 0, float_of_ids(tables), 0.0)
        S = torch.zeros((n, H), dtype=f.dtype, device=tables.device).index_add(0, inv, f)
        return uk, inv, torch.where(S > 0, ids_of_float(S), ABSENT)
    S = torch.zeros((n, H), dtype=I64, device=tables.device).index_add(0, inv, torch.where(tables > 0, tables, 0))
    return uk, inv, torch.where(S > 0, S, ABSENT)
