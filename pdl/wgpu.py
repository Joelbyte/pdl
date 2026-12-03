"""Weighted strata on the GPU: semiring tables over a fixed key graph (Apple GPUs, Metal).

A stratum whose heads are all weighted (`p(K ; X, max(V))`) is evaluated in two phases:

  SKELETON  which ground keys can exist, and which rule instances connect them — an ordinary
            Datalog program (evaluated like any other stratum, GPU-resident when it can be):
                p__wk(0, K)        a key of p (an over-approximation: tables may still be empty)
                __wjN(0, G.., K..)  a join row of rule N: the ground values its step needs and
                                   the keys / table ids / constraint words of its atoms
            Each join row is an EDGE of the key graph: from its weighted body atoms' keys to its
            head key. Keys come from atom arguments only (rules whose head key is computed by
            arithmetic stay on the tensor path), so the skeleton is finite.
  TABLES    one dense table of D^k semiring values per key, updated in place with atomic ⊕
            (64-bit max / min; sums as two 32-bit halves with carry; float sums with float
            atomics). Keys are processed by LEVEL (the longest path from keys without weighted
            inputs): an edge runs once, when its inputs are final — exact for every semiring,
            and no delta tables. One launch per large level (a thread per edge × assignment);
            runs of small levels share one single-threadgroup launch with a barrier per level.
            Keys on or after a cycle form one remaining block: max / min iterate it in place
            until nothing improves (Gauss–Seidel); counting iterates delta tables (linear rules).

The edge step is the rule's constraint step compiled to Metal: free variables from the thread's
assignment, determined ones solved for, constraints, stored tables / constraint bitsets at the
atoms' assignments, value definitions and filters (engine arithmetic on ids), and the head's
⊕. The meaning is that of the tensor path (pdl/weighted.py): the ground program with every
constrained variable over dom(0..D-1).

Buffers of every launch: TAB (all tables, int64; max stored as v + 1 so that 0 is absent, min
starts at -1 = LONG_MAX unsigned), FT (float sums), INP (tables of earlier strata), E (edge
rows of all rules, EB: each rule's offset), DN / DC (counting: next / current delta tables),
FLAG (word 0: sum predicates that saw a float value, bit per predicate - the stratum is rerun
with float accumulators; 1: rounds run; 2.. : "something changed" flags), NE (keys written),
LV (per level and rule: the first edge of that level, edges sorted by level).

Entry points: prepare (before a run: add the skeleton rules), run_stratum (evaluate one
stratum, or Decline to the tensor path).
"""
from __future__ import annotations

import numpy as np
import torch

from . import fused
from .parser import Atom, Cmp, Const, Expr, Neg, Rule, Var, solve_eq, term_vars

I64 = torch.int64
FUSE_WORK = 1 << 12    # levels with less work (edges × assignments) than this share fused launches
FUSE_LEVELS = 1 << 12  # ... at most this many levels per launch
ROUNDS = 1 << 10       # cyclic block: rounds per fused launch / grid rounds between host checks: 8
TG = 1024              # threads of a fused (single-threadgroup) launch
GRID_MAX = 1 << 20     # threads of a grid launch (grid-stride loop beyond)
INNER_MAX = 16         # in-thread reduction over dropped variables: at most this many assignments
INNER_THREADS = 256    # ... and only while each edge keeps at least this many threads
_TAG = 1 << 62         # edge input slot: the key is in the cyclic block (delta tables there)


class Decline(Exception):
    """This stratum stays on the tensor path."""


# ----------------------------------------------------------------------------- skeleton
def prepare(e):
    """Before a run: the skeleton rules of every weighted stratum the GPU tables can evaluate
    (they join e.rules — so key widths, float and wide columns cover them — but are evaluated
    only on demand, by run_stratum)."""
    from .engine import stratify
    if e._wskel_ids:
        e.rules = [r for r in e.rules if id(r) not in e._wskel_ids]
    e._wskel_ids, e._wskel, e._wskel_wide = set(), {}, {}
    if not (e.wclp and e.weighted_gpu and e.device.type == "mps" and e.use_resident):
        return
    added = []
    for scc in stratify(e.rules):
        preds = set(scc)
        if not preds <= e.wclp.keys():
            continue
        try:
            info = _skeleton(e, sorted(preds), [r for r in e.rules if r.head.pred in preds], len(added))
            for fl in (frozenset(), frozenset(p for p in preds if e.wclp[p] == "sum")):
                _source(e, info, fl)  # (compiles to Metal later; any unsupported term declines now)
        except Decline:
            continue
        e._wskel[frozenset(scc)] = info
        added += info["rules"]
    e.rules.extend(added)
    e._wskel_ids = {id(r) for r in added}


def _skeleton(e, preds, rules, n0):
    """The skeleton of one weighted stratum: declares its key and join predicates and returns
    info = {preds, kp: key predicate per pred, rules: skeleton rules, steps: per rule its plan,
    ground column count G, embedded atoms emb [(kind same / prev / set, pred, join row
    positions)] and join predicate, seeds: constant keys of atom-free rules, jpreds, H: table
    size per key}. Raises Decline for what the GPU tables cannot evaluate. n0 numbers the join
    predicates apart across strata."""
    D = e.dom.D
    kp = {p: f"{p}__wk" for p in preds}
    for p in preds:
        e._declare(kp[p], e.clp[p][0] + 1)
    info = {"preds": preds, "kp": kp, "rules": [], "steps": [], "seeds": {p: [] for p in preds},
            "jpreds": [], "H": {p: D ** e.clp[p][1] for p in preds}}
    for n, r in enumerate(rules):
        plan = e.clp_rules.get(id(r))
        if plan is None or not plan.get("weighted") or plan["kind"] != "table":
            raise Decline(f"{r}: not a weighted rule")
        orig = plan["rule"]
        P = orig.head.pred
        m = e.clp[P][0]
        hkey = orig.head.args[:m]
        # keys only from atom arguments: the skeleton is finite
        bound = {t.name for l in orig.body if isinstance(l, Atom)
                 for t in (l.args if l.split is None else l.args[:l.split]) if isinstance(t, Var)}
        if any(isinstance(t, Var) and t.name not in bound for t in hkey):
            raise Decline(f"{orig}: a head key computed by arithmetic")
        if any(isinstance(l, Neg) and l.atom.pred in e.clp for l in r.body):
            raise Decline(f"{orig}: a negated constrained atom")
        nemb = sum(len(emb["cols"]) for emb in plan["embed"])
        G = len(r.head.args) - nemb
        step = {"rule": r, "plan": plan, "G": G, "emb": [], "jpred": None, "head": P}
        info["steps"].append(step)
        if not plan["atoms"]:  # one edge, no columns; its key: constants
            if any(not isinstance(t, Const) for t in hkey):
                raise Decline(f"{orig}: an atom-free rule with a variable key")
            info["seeds"][P].append(tuple(e.symbols.intern(t.value) for t in hkey))
            continue
        jp = f"__wj{n0 + n}_{P}"
        jhead = [Const(0)] + list(r.head.args[:G])
        body, k, anon = [], 0, 0
        # an atom of this stratum whose key the other atoms already bind (I0 is I - 1 with
        # item(I, ...)) is left out: the skeleton is then not recursive (one join, not one
        # iteration per stage); an edge whose input key has no table is dropped later
        bound = {t.name for l in r.body if isinstance(l, Atom) and l.pred not in preds
                 for t in l.args if isinstance(t, Var)}
        grew = True
        while grew:
            grew = False
            for l in r.body:
                sol = solve_eq(l, bound) if isinstance(l, Cmp) else None
                if sol is not None and sol[0] not in bound:
                    bound.add(sol[0])
                    grew = True
        relaxed = lambda l: all(not isinstance(t, Var) or t.name in bound for t in l.args[:e.clp[l.pred][0]])

        def named(t):
            nonlocal anon
            if isinstance(t, Var) and t.name.startswith("_#"):
                anon += 1
                return Var(f"_wk{anon}")
            return t
        for l in r.body:
            if isinstance(l, Atom) and l.pred in e.clp:
                mq = e.clp[l.pred][0]
                k += 1
                if l.pred in preds:  # a weighted atom of this stratum: its key
                    key = [named(t) for t in l.args[:mq]]
                    if not relaxed(l):
                        body.append(Atom(kp[l.pred], (Const(0),) + tuple(key)))
                    step["emb"].append(("same", l.pred, list(range(len(jhead), len(jhead) + mq))))
                    jhead += key
                elif l.pred in e.wclp:  # of an earlier stratum: its table id
                    body.append(l)
                    step["emb"].append(("prev", l.pred, [len(jhead)]))
                    jhead.append(l.args[mq])
                else:  # stored constraints: their bitset words
                    body.append(l)
                    pos = list(range(len(jhead), len(jhead) + len(l.args) - mq))
                    step["emb"].append(("set", l.pred, pos))
                    e._wskel_wide.setdefault(jp, set()).update(pos)
                    jhead += list(l.args[mq:])
            else:
                body.append(l)
        if e.wclp[P] == "sum":  # counting: one join row per binding (as the ground program)
            seen = {t.name for t in jhead if isinstance(t, Var)}
            for i, l in enumerate(body):
                if isinstance(l, Atom):
                    l = body[i] = Atom(l.pred, tuple(named(t) for t in l.args))
                    for t in l.args:
                        if isinstance(t, Var) and t.name not in seen:
                            seen.add(t.name)
                            jhead.append(t)
        e._declare(jp, len(jhead))
        step["jpred"] = jp
        info["jpreds"].append(jp)
        step["jrule"] = Rule(Atom(jp, tuple(jhead)), body)
        info["rules"].append(step["jrule"])
        info["rules"].append(Rule(Atom(kp[P], (Const(0),) + tuple(hkey)), [Atom(jp, tuple(jhead))]))
    return info


# ----------------------------------------------------------------------------- Metal source
_PRELUDE = r"""
#include <metal_stdlib>
using namespace metal;
""" + fused.ARITH + r"""
constant long OFFMASK = (1L << 62) - 1L;
static inline long pdl_fdiv(long a, long b, thread bool& bad) {
    if (b == 0) { bad = true; return 0; }
    long q = a / b;
    if ((a % b) != 0 && ((a < 0) != (b < 0))) q--;
    return q;
}
static inline long pdl_fmod(long a, long b, thread bool& bad) {
    if (b == 0) { bad = true; return 0; }
    long r = a % b;
    if (r != 0 && ((r < 0) != (b < 0))) r += b;
    return r;
}
// a program without floats: engine arithmetic on integer ids only (no float branches)
static inline long pdl_iadd(long a, long b) { return pdl_ints(a, b) ? a + b : -1L; }
static inline long pdl_isub(long a, long b) { return pdl_ints(a, b) && a >= b ? a - b : -1L; }
static inline long pdl_imul(long a, long b) { return pdl_ints(a, b) && ((a >> 1) == 0 || b <= 0x7fffffffffffffffL / (a >> 1)) ? (a >> 1) * b : -1L; }
static inline long pdl_imin(long a, long b) { return pdl_ints(a, b) ? min(a, b) : -1L; }
static inline long pdl_imax(long a, long b) { return pdl_ints(a, b) ? max(a, b) : -1L; }
static inline void pdl_add64(device long* p, long v) {    // 64-bit atomic add (two 32-bit halves)
    device atomic_uint* w = (device atomic_uint*)p;
    uint lo = (uint)((ulong)v & 0xFFFFFFFFul), hi = (uint)((ulong)v >> 32);
    uint old = atomic_fetch_add_explicit(w, lo, memory_order_relaxed);
    uint c = (old + lo < old) ? 1u : 0u;
    if (hi + c != 0u) atomic_fetch_add_explicit(w + 1, hi + c, memory_order_relaxed);
}
"""
_PARAMS = ("device long* TAB, device float* FT, device const long* INP, device const long* E, "
           "device long* DN, device const long* DC, device atomic_uint* FLAG, device uint* NE")
_PASS = "TAB, FT, INP, E, DN, DC, FLAG, NE"


class _Names(dict):
    """C names of the ids of variables; ground columns are loaded on first use."""
    def __init__(self, resolve):
        super().__init__()
        self.resolve = resolve

    def __missing__(self, k):
        return self.resolve(k)


def _source(e, info, floats: frozenset, wide: bool = False) -> str:
    """The stratum's kernels: one step function per rule, a dispatcher over a level's work,
    and the grid / fused / rounds entry points. `floats`: sum predicates accumulated as floats;
    `wide`: 64-bit work indices (a level with 2^31 or more edge × assignment items)."""
    key = ("src", floats, wide, e.has_floats)  # (integer-only arithmetic without floats)
    if key in info:
        return info[key]
    pi = {p: i for i, p in enumerate(info["preds"])}
    fns, disp, total = [], [], []
    for ri, step in enumerate(info["steps"]):
        src, A = _step_source(e, info, step, ri, floats, pi, wide)
        step["A"] = A
        fns.append(src)
        total.append(f"    W += (ulong)(LV[(L + 1) * NR + {ri}] - LV[L * NR + {ri}]) * {A}ul;")
        disp.append(f"""    s = (IDX)LV[L * NR + {ri}]; wr = (IDX)(LV[(L + 1) * NR + {ri}] - LV[L * NR + {ri}]) * ({A});
    if (w < c + wr) {{ IDX x = w - c; pdl_step{ri}(TAB, FT, INP, E + EB[{ri}], DN, DC, FLAG, NE, s + x / ({A}), x % ({A}), dm, fs); return; }}
    c += wr;""")
    NR = len(info["steps"])
    src = _PRELUDE + f"typedef {'ulong' if wide else 'uint'} IDX;\nconstant long NR = {NR};\n" + "\n".join(fns) + f"""
static inline ulong pdl_total(device const long* LV, long L) {{
    ulong W = 0;
{chr(10).join(total)}
    return W;
}}
static inline void pdl_work({_PARAMS}, device const long* LV, device const long* EB, long L, IDX w, long dm, long fs) {{
    IDX c = 0, s, wr;
{chr(10).join(disp)}
}}
kernel void wg_grid({_PARAMS}, device const long* LV [[buffer(8)]], device const long* EB [[buffer(9)]],
                    constant long& L [[buffer(10)]], constant long& dm [[buffer(11)]], constant long& fs [[buffer(12)]],
                    uint gid [[thread_position_in_grid]], uint gsz [[threads_per_grid]]) {{
    ulong W = pdl_total(LV, L);
    for (IDX w = gid; w < W; w += gsz) pdl_work({_PASS}, LV, EB, L, w, dm, fs);
}}
kernel void wg_fused({_PARAMS}, device const long* LV [[buffer(8)]], device const long* EB [[buffer(9)]],
                     constant long& L0 [[buffer(10)]], constant long& L1 [[buffer(11)]],
                     uint tid [[thread_index_in_threadgroup]], uint tsz [[threads_per_threadgroup]]) {{
    for (long L = L0; L < L1; L++) {{        // consecutive small levels: a barrier between levels
        ulong W = pdl_total(LV, L);
        for (IDX w = tid; w < W; w += tsz) pdl_work({_PASS}, LV, EB, L, w, 0, -1);
        threadgroup_barrier(mem_flags::mem_device);
    }}
}}
kernel void wg_rounds({_PARAMS}, device const long* LV [[buffer(8)]], device const long* EB [[buffer(9)]],
                      constant long& L [[buffer(10)]], constant long& maxr [[buffer(11)]],
                      uint tid [[thread_index_in_threadgroup]], uint tsz [[threads_per_threadgroup]]) {{
    long r = 0;                              // max / min: rounds until one improves nothing
    for (; r < maxr; r++) {{
        long fs = 2 + (r & 1);
        if (tid == 0) atomic_store_explicit(FLAG + (2 + ((r + 1) & 1)), 0u, memory_order_relaxed);
        threadgroup_barrier(mem_flags::mem_device);
        ulong W = pdl_total(LV, L);
        for (IDX w = tid; w < W; w += tsz) pdl_work({_PASS}, LV, EB, L, w, 0, fs);
        threadgroup_barrier(mem_flags::mem_device);
        uint ch = atomic_load_explicit(FLAG + fs, memory_order_relaxed);
        threadgroup_barrier(mem_flags::mem_device);
        if (ch == 0u) break;
    }}
    if (tid == 0) atomic_store_explicit(FLAG + 1, (uint)r, memory_order_relaxed);
}}
"""
    info[key] = src
    return src


def _step_source(e, info, step, ri, floats, pi, wide=False):
    """Metal for one rule's step on one (edge, assignment): returns (source, assignments).
    The step function pdl_step<ri>(..., e, a, dm, fs) reads edge row e (ground ids, input
    table offsets / bitset words, head table offset, head key), decodes assignment a into the
    outer free variables (inner ones: a loop inside the thread), and ⊕-writes the head value.
    dm != 0: counting rounds (read DC for cyclic inputs, write DN); fs >= 0: the FLAG word set
    on a change. Also sets step["EW"], the edge row width."""
    D, BITS = e.dom.D, e.dom.BITS
    plan, G = step["plan"], step["G"]
    cv, free = plan["cvars"], plan["free"]
    F = len(free)
    A = D ** F
    used_g, used_i = set(), set()
    vals = {}

    def gcol(name):
        c = plan["col"].get(name)
        if c is None or c >= G:
            raise Decline(f"variable {name}")
        return c

    def gid(c):
        used_g.add(c)
        return f"g{c}"

    def gint(c):
        used_g.add(c)
        used_i.add(c)
        return f"gi{c}"

    def ival(t):  # true integer arithmetic (constraints)
        if isinstance(t, Var):
            return f"x{cv.index(t.name)}" if t.name in cv else gint(gcol(t.name))
        if isinstance(t, Const):
            if not isinstance(t.value, int) or isinstance(t.value, bool):
                raise Decline(f"constraints are over integers, not {t.value!r}")
            return f"({t.value}L)"
        if isinstance(t, Expr):
            a, b = ival(t.args[0]), ival(t.args[1])
            if t.op in ("+", "-", "*"):
                return f"({a} {t.op} {b})"
            if t.op in ("min", "max"):
                return f"{t.op}({a}, {b})"
            if t.op == "div":
                return f"pdl_fdiv({a}, {b}, bad)"
            if t.op == "mod":
                return f"pdl_fmod({a}, {b}, bad)"
        raise Decline(f"{t} in a constraint")

    def resolve(name):  # ids for engine arithmetic: values, constrained variables, ground columns
        if name in vals:
            return vals[name]
        if name in cv:
            return f"(2L * x{cv.index(name)})"
        c = plan["col"].get(name)
        if c is None or c >= G:
            raise Decline(f"variable {name} has no value here")
        return gid(c)
    names = _Names(resolve)

    def vterm(t):  # engine arithmetic on ids (integer-only functions when nothing is a float)
        from .engine import _has_minus
        if _has_minus(t):   # (a negative value would need the integer offset: the tensor path)
            raise Decline("a subtraction")
        c = fused.cterm(e._term(t), names)
        if not e.has_floats:
            for f in ("add", "sub", "mul", "min", "max"):
                c = c.replace(f"pdl_{f}(", f"pdl_i{f}(")
        return c

    def digits(cmap, var):
        st = [f"long {var} = 0;"]
        for k_, x in cmap:
            if k_ == "v":
                d = f"x{x}"
            elif k_ == "g":
                d = gint(x)
                st.append(f"if ({d} < 0 || {d} >= {D}) RET;")
            else:
                if not isinstance(x, int) or isinstance(x, bool):
                    raise Decline(f"constant {x!r} at a constrained position")
                if not 0 <= x < D:
                    st.append("RET;")
                d = f"({x}L)"
            st.append(f"{var} = {var} * {D} + {d};")
        return st

    # free variables the head does not depend on (not even through a solved one) are reduced
    # inside the thread: fewer threads and fewer atomic writes (when enough threads remain)
    det = dict(plan["order"])

    def deps(i):
        if i not in det:
            return {i}
        return set().union(set(), *(deps(cv.index(v)) for v in term_vars(det[i]) if v in cv))
    head_dep = set().union(set(), *(deps(x) for k_, x in plan["hidx"] if k_ == "v"))
    inner, K = [], 1
    for i in reversed(free):
        if i not in head_dep and K * D <= INNER_MAX and A // (K * D) >= INNER_THREADS:
            inner.append(i)
            K *= D
    outer = [i for i in free if i not in inner]
    body = []
    for j, i in enumerate(inner):
        body.append(f"long x{i} = (long)((q / {D ** (len(inner) - 1 - j)}u) % {D}u);")
    for i, expr in plan["order"]:  # determined variables, in the order they were solved
        body.append(f"long x{i} = {ival(expr)}; if (bad || x{i} < 0 || x{i} >= {D}) RET;")
    for l in plan["lins"]:
        op = {"=": "==", "!=": "!=", "<": "<", "<=": "<=", ">": ">", ">=": ">="}[l.op]
        body.append(f"if (!(({ival(l.left)}) {op} ({ival(l.right)})) || bad) RET;")
    slot = G
    for k, emb in enumerate(plan["embed"]):
        kind, Q, _ = step["emb"][k]
        body += digits(emb["cmap"], f"i{k}")
        if kind == "set":
            body.append(f"{{ long wd = row[{slot} + i{k} / {BITS}]; if (((wd >> (i{k} % {BITS})) & 1L) == 0) RET; }}")
            slot += -(-D ** len(emb["cmap"]) // BITS)
            continue
        if kind == "same":
            body.append(f"long o{k} = row[{slot}]; device const long* s{k} = (dm != 0 && ((o{k} >> 62) & 1L)) ? DC : TAB; "
                        f"o{k} &= OFFMASK;")
            op = e.wclp[Q]
            if op == "max":
                body.append(f"long t{k} = s{k}[o{k} + i{k}] - 1L;")
            elif op == "min":
                body.append(f"long t{k} = s{k}[o{k} + i{k}];")
            elif Q in floats:
                body.append(f"float f{k} = FT[o{k} + i{k}]; long t{k} = f{k} > 0.0f ? pdl_fid(f{k}) : -1L;")
            else:
                body.append(f"long t{k} = s{k}[o{k} + i{k}]; t{k} = t{k} > 0 ? t{k} : -1L;")
        else:
            body.append(f"long t{k} = INP[row[{slot}] + i{k}];")
        body.append(f"if (t{k} < 0) RET;")
        slot += 1
        if emb["value"]:
            if emb["value"] in vals:  # one value variable on two atoms: equal values
                body.append(f"if (t{k} != {vals[emb['value']]}) RET;")
            else:
                vals[emb["value"]] = f"t{k}"
    for n, (name, expr) in enumerate(plan["defs"]):
        c = f"d{n}"
        body.append(f"long {c} = {vterm(expr)}; if ({c} < 0) RET;")
        vals[name] = c
    for l in plan["vfilters"]:
        a, b = vterm(l.left), vterm(l.right)
        test = {"=": "fa == fb", "!=": "fa != fb", "<": "pdl_lt(fa, fb)", "<=": "pdl_le(fa, fb)",
                ">": "pdl_lt(fb, fa)", ">=": "pdl_le(fb, fa)"}[l.op]
        body.append(f"{{ long fa = {a}, fb = {b}; if (fa < 0 || fb < 0 || !({test})) RET; }}")
    if plan["hv"] is None:
        raise Decline("no head value")
    body.append(f"long V = {names[plan['hv']]}; if (V < 0) RET;")
    body += digits(plan["hidx"], "hi")
    P = step["head"]
    op = e.wclp[P]
    if inner:  # ⊕ over the inner assignments, then one write
        fl = P in floats
        acc0 = {"max": "-1L", "min": "LONG_MAX"}.get(op, "0.0f" if fl else "0L")
        fold = {"max": "acc = max(acc, V);", "min": "acc = min(acc, V);"}.get(
            op, "acc += pdl_fv(V);" if fl else
            f"if ((V & 3L) == 3L) {{ atomic_fetch_or_explicit(FLAG, 1u << {pi[P]}u, memory_order_relaxed); return; }} acc += V;")
        unrolled = [f"{'float' if fl else 'long'} acc = {acc0}; long hs = -1;"]
        for q in range(K):  # (unrolled: a loop around a large step body is much slower)
            unrolled += [f"{{ const uint q = {q}u; do {{", "bad = false;"] + \
                [x.replace("RET", "break") for x in body] + [fold, "hs = hi;", "} while (0); }"]
        body = unrolled + ["if (hs < 0) return;"]
        if op in ("max", "min") or not fl:
            body.append("long V2 = acc; long hi2 = hs;")
        else:
            body.append("float hf2 = acc; long hi2 = hs;")
    else:
        body = [x.replace("RET", "return") for x in body]
        body.append("long V2 = V; long hi2 = hi;" if not (op == "sum" and P in floats) else "float hf2 = pdl_fv(V); long hi2 = hi;")
    for j, i in enumerate(outer):
        body.insert(0, f"long x{i} = (long)((a / ({D ** (len(outer) - 1 - j)})) % ({D}));")
    body.append(f"long ho = row[{slot}] + hi2; device long* T = dm != 0 ? DN : TAB;")
    # a write marks the key non-empty (NE: no pass over the tables to find empty ones)
    ch = f"NE[row[{slot + 1}]] = 1u; if (fs >= 0) atomic_store_explicit(FLAG + fs, 1u, memory_order_relaxed);"
    if op in ("max", "min"):
        x, cmp, fn = ("(ulong)(V2 + 1L)", ">", "max") if op == "max" else ("(ulong)V2", "<", "min")
        body.append(f"ulong hx = {x}; device ulong* hp = (device ulong*)(T + ho);")
        body.append(f"if (hx {cmp} *hp) {{ atomic_{fn}_explicit((device atomic_ulong*)hp, hx, memory_order_relaxed); {ch} }}")
    elif P in floats:
        body.append(f"if (hf2 > 0.0f) {{ "
                    f"atomic_fetch_add_explicit((device atomic_float*)(FT + ho), hf2, memory_order_relaxed); {ch} }}")
    else:
        if not inner:
            body.append(f"if ((V2 & 3L) == 3L) {{ atomic_fetch_or_explicit(FLAG, 1u << {pi[P]}u, memory_order_relaxed); return; }}")
        body.append(f"if (V2 > 0) {{ pdl_add64(T + ho, V2); {ch} }}")
    step["EW"] = slot + 2
    head = [f"long g{c} = row[{c}];" for c in sorted(used_g)]
    head += [f"long gi{c} = g{c} >> 1; if (g{c} < 0 || (g{c} & 1L)) return;" for c in sorted(used_i)]
    ix = "ulong" if wide else "uint"
    src = (f"static inline void pdl_step{ri}({_PARAMS}, {ix} e, {ix} a, long dm, long fs) {{\n"
           f"    device const long* row = E + (ulong)e * {slot + 2}ul;\n    bool bad = false;\n"
           + "".join(f"    {s}\n" for s in head + body) + "}\n")
    return src, A // K


# ----------------------------------------------------------------------------- evaluation
def _levels(N, inc_in, inc_head):
    """Longest-path levels of the key graph (inputs → head); -1: on or after a cycle (Kahn's
    algorithm: a key is ready when all its incoming edges' inputs are)."""
    if len(inc_in) + N <= 1 << 16:  # small graphs: plain Python (no per-level numpy calls)
        out = [[] for _ in range(N)]
        pending = [0] * N
        for a, h in zip(inc_in.tolist(), inc_head.tolist()):
            out[a].append(h)
            pending[h] += 1
        level = [-1] * N
        F = [i for i in range(N) if pending[i] == 0]
        for i in F:
            level[i] = 0
        L = 0
        while F:
            L += 1
            nxt = []
            for u in F:
                for h in out[u]:
                    pending[h] -= 1
                    if pending[h] == 0:
                        level[h] = L
                        nxt.append(h)
            F = nxt
        return np.array(level, np.int64)
    pending = np.bincount(inc_head, minlength=N).astype(np.int64)
    order = np.argsort(inc_in, kind="stable")
    ins, hs = inc_in[order], inc_head[order]
    start = np.searchsorted(ins, np.arange(N + 1))
    level = np.full(N, -1, np.int64)
    F = np.nonzero(pending == 0)[0]
    level[F] = 0
    L = 0
    while len(F):
        lo, hi = start[F], start[F + 1]
        lens = hi - lo
        tot = int(lens.sum())
        if tot == 0:
            break
        idx = np.repeat(lo - (np.cumsum(lens) - lens), lens) + np.arange(tot)
        u, c = np.unique(hs[idx], return_counts=True)
        pending[u] -= c
        F = u[pending[u] == 0]
        L += 1
        level[F] = L
    return level


def run_stratum(e, scc, rules):
    """Evaluate a weighted stratum on the GPU; its iterations, or None (declined: the tensor
    path evaluates it — nothing of this stratum was stored)."""
    from .engine import stratify
    info = e._wskel.get(frozenset(scc))
    if info is None:
        return None
    dev, D = e.device, e.dom.D
    preds, kp, H = info["preds"], info["kp"], info["H"]
    # 1. the skeleton: join rows (their head keys are the keys)
    steps = info["steps"]
    skel = info["rules"]
    kps = set(kp.values())
    Js = []
    if not any(isinstance(l, Atom) and l.pred in kps for r in skel if r.head.pred not in kps for l in r.body):
        # not recursive (every key is bound by other atoms): one join per rule. (No dedup: a
        # counting rule's join rows carry all its variables, so they are distinct bindings;
        # for max / min a repeated edge changes nothing)
        for st in steps:
            if st["jpred"] is None:
                Js.append(torch.zeros((1, 1), dtype=I64, device=dev))
                continue
            rows = e._eval_rule(st["jrule"], None, e.rels, {})
            Js.append(rows if rows is not None else torch.zeros((0, e.arity[st["jpred"]]), dtype=I64, device=dev))
    else:
        for p in list(kp.values()) + info["jpreds"]:
            e.rels[p] = e._base_relation(p)
        for p, seeds in info["seeds"].items():
            if seeds:
                rows = torch.tensor([(0,) + s_ for s_ in seeds], dtype=I64, device=dev)
                e.rels[kp[p]].set_base(*e._dedup(rows))
        for sscc in stratify(skel):
            e._eval_stratum(sscc, [r for r in skel if r.head.pred in set(sscc)])
        Js = [torch.zeros((1, 1), dtype=I64, device=dev) if st["jpred"] is None else e.rels[st["jpred"]].rows
              for st in steps]
    # 2. keys: per predicate, the distinct head keys of its join rows (one encoding per
    # predicate for heads and for the inputs that read it); edges: per rule [ground ids,
    # input slots, head table offset, head key]; the key graph
    def wide(pred, cols):  # may these columns hold ids wider than the key width?
        w = e.wide_cols.get(pred, frozenset()) | e.float_cols.get(pred, frozenset())
        return any(c in w for c in cols)
    groups = {p: [] for p in preds}  # p -> [(step, input number or None for the head, columns)]
    for si, (st, J) in enumerate(zip(steps, Js)):
        n = len(J)
        hk, hpos = [], []
        for k_, x in st["plan"]["hgr"]:
            if k_ == "col" and st["jpred"] is not None:
                hk.append(J[:, 1 + x])
                hpos.append(1 + x)
            else:
                hk.append(torch.full((n,), x, dtype=I64, device=dev))
        groups[st["head"]].append((si, None, hk, hpos))
        j = 0
        for kind, Q, pos in st["emb"]:
            if kind == "same":
                groups[Q].append((si, j, [J[:, c] for c in pos], pos))
                j += 1
    keys, hidx_of, in_of = {}, {}, {}
    for p in preds:
        gs = groups[p]
        m = e.clp[p][0]
        if m == 0:
            codes = [torch.zeros(len(Js[si]), dtype=I64, device=dev) for si, _, _, _ in gs]
        else:
            rank = wide(kp[p], range(1, m + 1)) or any(
                steps[si]["jpred"] is not None and wide(steps[si]["jpred"], pos) for si, _, _, pos in gs)
            codes = e.codec.encode([cols for _, _, cols, _ in gs], dev, rank=rank)
        heads = [(c, g) for c, g in zip(codes, gs) if g[1] is None]
        hc = torch.cat([c for c, _ in heads]) if heads else torch.zeros(0, dtype=I64, device=dev)
        uk, inv = torch.unique(hc, return_inverse=True)
        first = torch.zeros(len(uk), dtype=I64, device=dev).scatter_(0, inv, torch.arange(len(hc), device=dev))
        rows = torch.cat([torch.stack(g[2], 1) if m else torch.zeros((len(c), 0), dtype=I64, device=dev)
                          for c, g in heads]) if heads else torch.zeros((0, m), dtype=I64, device=dev)
        keys[p] = rows[first]
        o = 0
        for c, g in heads:
            hidx_of[g[0]] = inv[o:o + len(c)]
            o += len(c)
        for c, g in zip(codes, gs):
            if g[1] is not None:
                i = torch.searchsorted(uk, c).clamp_(max=max(len(uk) - 1, 0))
                in_of[(g[0], g[1])] = torch.where(uk[i] == c, i, -1) if len(uk) else torch.full_like(c, -1)
    nk = {p: len(keys[p]) for p in preds}
    tab_off, node_off, tot, nodes = {}, {}, 0, 0
    for p in preds:
        tab_off[p], node_off[p] = tot, nodes
        tot += nk[p] * H[p]
        nodes += nk[p]
    e._check_budget(tot, 1)
    # tables of earlier strata read here: one input buffer
    prev = sorted({Q for st in steps for kind, Q, _ in st["emb"] if kind == "prev"})
    inp_off, chunks, o = {}, [], 0
    for Q in prev:
        st = e.wstore.get(Q)
        if st is None or st["n"] == 0:
            inp_off[Q] = 0
            continue
        buf = st["buf"][:st["n"]].reshape(-1)
        if st.get("off"):
            buf = buf - st["off"]
        inp_off[Q] = o
        chunks.append(buf)
        o += len(buf)
    INP = torch.cat(chunks) if chunks else torch.zeros(1, dtype=I64, device=dev)
    edges, inc_in, inc_head, heads_of, ins_of = [], [], [], [], []
    for si, (step, J) in enumerate(zip(steps, Js)):
        G, P = step["G"], step["head"]
        cols = [J[:, 1 + c] for c in range(G)]
        ins, live, j = [], None, 0
        for kind, Q, pos in step["emb"]:
            if kind == "same":
                idx = in_of[(si, j)]
                j += 1
                cols.append(tab_off[Q] + idx * H[Q])
                ins.append(node_off[Q] + idx)
                live = idx >= 0 if live is None else live & (idx >= 0)
            elif kind == "prev":
                cols.append(inp_off[Q] + (J[:, pos[0]] >> 1) * (D ** e.clp[Q][1]))
            else:
                cols += [J[:, c] for c in pos]
        hidx = hidx_of[si]
        cols.append(tab_off[P] + hidx * H[P])
        cols.append(node_off[P] + hidx)
        E = torch.stack(cols, 1) if len(J) else torch.zeros((0, len(cols)), dtype=I64, device=dev)
        h = node_off[P] + hidx
        if live is not None:  # (an input key that is no rule's head: no table, no edge)
            E, h, ins = E[live], h[live], [x[live] for x in ins]
        edges.append(E)
        heads_of.append(h)
        ins_of.append(ins)
    # (one host read: the graph)
    flat = torch.cat([x for h, ins in zip(heads_of, ins_of) for x in [h] + ins]).cpu().numpy()
    o, heads_np, ins_np = 0, [], []
    for step, h, ins in zip(info["steps"], heads_of, ins_of):
        heads_np.append(flat[o:o + len(h)])
        o += len(h)
        cur = []
        for x in ins:
            cur.append(flat[o:o + len(x)])
            o += len(x)
        ins_np.append(cur)
        for x in cur:
            inc_in.append(x)
            inc_head.append(heads_np[-1])
    if any((h < 0).any() for h in heads_np) or any((x < 0).any() for c in ins_np for x in c):
        raise RuntimeError("weighted skeleton: a key is missing")  # (cannot happen)
    level = _levels(nodes, np.concatenate(inc_in) if inc_in else np.zeros(0, np.int64),
                    np.concatenate(inc_head) if inc_head else np.zeros(0, np.int64))
    NL = int(level.max()) + 1 if nodes else 0
    cyc = level < 0
    has_cyc = bool(cyc.any())
    # edge levels: the head's; in the cyclic block NL (no cyclic input) or NL + 1 (rounds)
    NR = len(info["steps"])
    LV = np.zeros((NL + 3, NR), np.int64)
    for ri, (step, h, ins) in enumerate(zip(info["steps"], heads_np, ins_np)):
        lv = level[h].copy()
        if has_cyc:
            ncyc = sum((cyc[x].astype(np.int64) for x in ins), np.zeros(len(h), np.int64))
            lv = np.where(cyc[h], np.where(ncyc > 0, NL + 1, NL), lv)
            if e.wclp[step["head"]] == "sum" and (ncyc > 1).any():
                raise Decline("counting through a nonlinear cycle")  # (tensor path)
        order = np.argsort(lv, kind="stable")
        LV[:, ri] = np.searchsorted(lv[order], np.arange(NL + 3))
        if len(order) and not (order == np.arange(len(order))).all():
            edges[ri] = edges[ri][torch.as_tensor(order, device=dev)]
        info["steps"][ri]["_lv"] = (lv[order], order)
    if has_cyc:
        _tag_cyclic(info, edges, ins_np, cyc, dev)
    floats = frozenset()
    for _attempt in range(len(preds) + 1):
        res = _tables(e, info, edges, LV, NL, has_cyc, floats, tab_off, nk, tot, INP)
        if isinstance(res, frozenset):  # values were floats: accumulate those sums as floats
            if has_cyc:
                raise Decline("float sums through a cycle")
            floats = floats | res
            continue
        iters, TAB, FT, NE = res
        break
    else:
        raise RuntimeError("weighted GPU tables: float detection did not settle")
    # 3. results: one table per key with a value; ids as on the tensor path
    from .engine import ids_of_float
    for p in preds:  # (in place: the tables can be most of memory)
        n = nk[p]
        seg = TAB[tab_off[p]:tab_off[p] + n * H[p]].reshape(n, H[p])
        op = e.wclp[p]
        off = 0
        if op == "max":  # (kept as v + 1, ABSENT = 0: the offset is subtracted when read)
            T, off = seg, 1
        elif op == "min":
            T = seg
        elif p in floats:
            f = FT[tab_off[p]:tab_off[p] + n * H[p]].reshape(n, H[p])
            T = torch.where(f > 0, ids_of_float(f), -1)
        else:
            T = seg.masked_fill_(seg <= 0, -1)
        keep = NE[node_off[p]:node_off[p] + n] != 0
        if not bool(keep.all()):
            T = T[keep]
        g = keys[p][keep]
        e.wstore[p] = {"buf": T, "n": len(T), "off": off}
        rel = e._base_relation(p)
        rel.set_base(torch.cat([g, (torch.arange(len(T), dtype=I64, device=dev) * 2).reshape(-1, 1)], 1), None)
        e.rels[p] = rel
        e.wbest.pop(p, None)
    for jp in info["jpreds"]:  # (join rows: no longer needed)
        e.rels[jp] = e._base_relation(jp)
    e.weighted_gpu_info.append({"preds": preds, "keys": nodes, "edges": int(sum(len(x) for x in edges)),
                                "levels": NL, "cyclic": has_cyc, "iterations": iters,
                                "floats": sorted(floats)})
    return iters


def _tag_cyclic(info, edges, ins_np, cyc, dev):
    """Mark input slots whose key is in the cyclic block (bit 62)."""
    for ri, step in enumerate(info["steps"]):
        _, order = step["_lv"]
        G = step["G"]
        slot, j = G, 0
        for kind, Q, pos in step["emb"]:
            if kind == "same":
                flag = cyc[ins_np[ri][j][order]]
                if flag.any():
                    t = torch.as_tensor(flag, device=dev)
                    edges[ri][:, slot] = torch.where(t, edges[ri][:, slot] | _TAG, edges[ri][:, slot])
                j += 1
                slot += 1
            elif kind == "prev":
                slot += 1
            else:
                slot += len(pos)


def _lib(e, info, floats, wide=False):
    """The compiled kernels of a stratum (sources cached in info, libraries in fused)."""
    return fused._lib(_source(e, info, floats, wide))


def _tables(e, info, edges, LV, NL, has_cyc, floats, tab_off, nk, tot, INP):
    """Run the level schedule (and the cyclic block). Returns (iterations, TAB, FT, NE: keys
    written), or the set of sum predicates that received float values (rerun with float
    accumulators)."""
    dev = e.device
    preds, H = info["preds"], info["H"]
    A = np.array([st["A"] for st in info["steps"]], np.int64)
    work = ((LV[1:] - LV[:-1]) * A).sum(1)  # per level (NL acyclic, then the cyclic block's two)
    lib = _lib(e, info, floats, bool(len(work) and work.max() >= 1 << 31))
    TAB = torch.zeros(max(tot, 1), dtype=I64, device=dev)
    for p in preds:
        if e.wclp[p] == "min":
            TAB[tab_off[p]:tab_off[p] + nk[p] * H[p]] = -1
    FT = torch.zeros(max(tot, 1) if floats else 1, dtype=torch.float32, device=dev)
    counting = has_cyc and any(e.wclp[p] == "sum" for p in preds)
    DN = torch.zeros_like(TAB) if counting else torch.zeros(1, dtype=I64, device=dev)
    DC = torch.zeros_like(TAB) if counting else torch.zeros(1, dtype=I64, device=dev)
    FLAG = torch.zeros(4 + 64, dtype=torch.int32, device=dev)
    NE = torch.zeros(max(sum(nk.values()), 1), dtype=torch.int32, device=dev)
    sizes = [len(E) * E.shape[1] for E in edges]
    EB = torch.tensor(np.concatenate([[0], np.cumsum(sizes)[:-1]]) if sizes else [0], dtype=I64, device=dev)
    Ebuf = torch.cat([E.reshape(-1) for E in edges]) if sum(sizes) else torch.zeros(1, dtype=I64, device=dev)
    LVt = torch.as_tensor(LV.reshape(-1), device=dev)
    bufs = (TAB, FT, INP, Ebuf, DN, DC, FLAG, NE, LVt, EB)
    use_fused = e.fused and FUSE_WORK > 0

    def grid(L, dm=0, fs=-1):
        th = int(min(max(work[L], 1), GRID_MAX))
        th = -(-th // 256) * 256
        lib.wg_grid(*bufs, L, dm, fs, threads=th, group_size=256)

    def fused_run(L0, L1):
        tg = info.setdefault("tg", TG)
        try:
            lib.wg_fused(*bufs, L0, L1, threads=tg, group_size=tg)
        except RuntimeError:
            if tg <= 256:
                raise
            info["tg"] = 256
            lib.wg_fused(*bufs, L0, L1, threads=256, group_size=256)

    L, iters = 0, NL
    while L < NL:
        if use_fused and work[L] < FUSE_WORK:
            L1 = L
            while L1 < NL and work[L1] < FUSE_WORK and L1 - L < FUSE_LEVELS:
                L1 += 1
            fused_run(L, L1)
            L = L1
        else:
            if work[L]:
                grid(L)
            L += 1
    if has_cyc:
        iters += _cyclic(e, info, lib, bufs, work, NL, counting, use_fused, grid)
    bits = int(FLAG[0].item())  # (the one sync of an acyclic stratum)
    if bits:
        fl = frozenset(p for i, p in enumerate(preds) if bits >> i & 1)
        if fl - floats:
            return fl - floats
    return iters, TAB, FT, NE


def _cyclic(e, info, lib, bufs, work, NL, counting, use_fused, grid):
    """The block of keys on or after a cycle: edges without a cyclic input once (level NL), then
    rounds of the others (level NL + 1) until nothing changes. Returns the rounds run."""
    TAB, FT, INP, Ebuf, DN, DC, FLAG, NE, LVt, EB = bufs
    cap = e.max_iterations if e.max_iterations is not None else 10000
    if not counting:  # max / min: in place
        if work[NL]:
            grid(NL)
        rounds = 0
        if not work[NL + 1]:
            return 1
        while True:
            if use_fused and work[NL + 1] < FUSE_WORK:
                FLAG[2:4] = 0
                tg = info.setdefault("tg", TG)
                lib.wg_rounds(*bufs, NL + 1, ROUNDS, threads=tg, group_size=tg)
                r = int(FLAG[1].item())
                rounds += min(r + 1, ROUNDS)
                if r < ROUNDS:
                    return rounds
            else:
                k = 8
                FLAG[4:4 + k] = 0
                for j in range(k):
                    grid(NL + 1, 0, 4 + j)
                ch = FLAG[4:4 + k].tolist()
                if 0 in ch:
                    return rounds + ch.index(0) + 1
                rounds += k
            if rounds >= cap:
                raise RuntimeError(f"no fixpoint for {info['preds']} after {rounds} rounds")
    # counting: semi-naive rounds over delta tables (each cyclic edge reads one delta)
    def fold():
        TAB.add_(DN)
        DC.copy_(DN)
        DN.zero_()
    if work[NL]:
        grid(NL, 1)
    fold()
    rounds = 1
    while True:
        k = 8
        FLAG[4:4 + k] = 0
        for j in range(k):
            grid(NL + 1, 1, 4 + j)
            fold()
        ch = FLAG[4:4 + k].tolist()
        if 0 in ch:
            return rounds + ch.index(0) + 1
        rounds += k
        if rounds >= cap:
            raise RuntimeError(f"no fixpoint for {info['preds']} after {rounds} rounds "
                               "(cyclic derivations give infinite counts)")
