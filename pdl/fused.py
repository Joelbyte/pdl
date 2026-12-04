"""Whole-rule Metal kernels for Apple GPUs (via torch.mps.compile_shader).

A rule body is compiled, for a fixed join order, into ONE kernel:

    level 0   rows of the first atom (the delta in semi-naive iterations)
    level 1   first expanding join — load-balanced: candidates g ∈ [0, TOT) are spread over
              a grid-stride loop; START/LO (per-run prefix sums, computed on the GPU) map g to
              (run, left row, right row) with one binary search
    level ≥2  further expanding joins as nested loops over each run's [lo, hi) range
              (trip counts made uniform per SIMD group with simd_max, so collectives stay legal)
    filters   comparisons, '=' aliases, semi-/anti-join probes, placed at the shallowest level
              where their variables are bound
    head      pack → drop if already in the relation (aggregated heads: unless it improves on
              the group's best value) → SIMD-group-aggregated append to a shared output buffer
              (one atomic per 32 lanes; overflow is detected by the host)

Arithmetic terms (+ - * min max on ids: ints are 2v) evaluate to -1 on failure (string
operand, negative result); a bound value wider than the key encoding is reported through
CNT[1] (its bit length, atomic max) and makes the engine re-run with wider keys.

Nothing in the kernel needs a size on the host: TOT lives in GPU memory, the grid is fixed,
and all variants of one predicate append to the same buffer, whose counter the host reads
once per iteration.

The rule layout (CompiledRule, Level, Probe) is built by Engine._build_compiled; the
GPU-resident loop (pdl/resident.py) compiles the same layout into its own kernels and shares
ARITH, cterm and cfilter from here.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import threading

import torch

from .hostio import upload

I64 = torch.int64
MAX_RUNS = 4    # sorted runs per relation; each relation input gets this many buffer slots
MAX_SLOTS = 4   # inner join levels + probes per kernel: 15 fixed buffers + 4*MAX_SLOTS <= 31
RESIDENT_MAX_SLOTS = 16  # GPU-resident kernels bind each distinct buffer once (repeated atoms of one
                         # relation share theirs); they check Metal's 31-buffer limit themselves
GRID = 1 << 19  # threads per launch for load-balanced kernels (grid-stride loop)


NEG_CODE = 64   # a Widen report of 64 + b bits: a negative integer of b bits (no key is that wide)


class Widen(Exception):
    """Arithmetic produced an id wider than the key encoding: re-run with more bits."""

    def __init__(self, bits: int, node=None):
        super().__init__(bits)
        self.bits, self.node = bits, node  # node: the (pred, column) whose width class overflowed


# Arithmetic on ids (ints n are 2(n + PDL_OFF), floats 4·key(float32)+3 with key
# order-preserving, strings 4j+1): -1 marks failure (a string operand, a failed subterm, a
# result out of range, a non-finite float). An integer result below -PDL_OFF (which no id of
# this run can hold) is a marker -(4 + its bits), passed on by every function and reported
# by the kernels (cfilter): the run starts over with a larger offset (engine._rebias). With a
# float operand the operation is float32 (signed); / is always float32. PDL_OFF is the
# engine's offset, compiled in (see with_offset). Shared by the host-loop and GPU-resident
# kernels.
_OFF = threading.local()   # the offset kernels are compiled with now, per thread (set by the engine
# running there before it compiles: engines in other threads - a program beside running apart, with
# its own offset - compile with theirs)


def offset() -> int:
    """The integer offset kernels compiled now (in this thread) hold."""
    return getattr(_OFF, "v", 0)


def set_offset(v: int) -> int:
    """Kernels compiled from now on in this thread hold offset v; the offset before."""
    old = getattr(_OFF, "v", 0)
    _OFF.v = v
    return old


def with_offset(src: str) -> str:
    """A kernel source with the current integer offset compiled in."""
    off = offset()
    return src.replace("#define PDL_OFF 0L\n", f"#define PDL_OFF {off}L\n") if off else src


ARITH = r"""
#define PDL_OFF 0L
#define PDL_LIM (1L << 61)
static inline bool pdl_ints(long a, long b) { return a >= 0 && b >= 0 && ((a | b) & 1L) == 0; }
static inline bool pdl_isf(long a) { return a >= 0 && (a & 3L) == 3L; }
static inline bool pdl_num(long a) { return a >= 0 && ((a & 1L) == 0 || (a & 3L) == 3L); }
static inline long pdl_iv(long a) { return (a >> 1) - PDL_OFF; }
static inline uint pdl_bits(long v) { uint n = 0; for (ulong x = (ulong)v; x; x >>= 1) n++; return n; }
static inline long pdl_ie(long r) {
    if (r >= -PDL_OFF && r < PDL_LIM) return (r + PDL_OFF) << 1;
    if (r < -PDL_OFF && r >= -PDL_LIM) return -(4L + (long)pdl_bits(-r));
    return -1L;
}
static inline bool pdl_mk(long a, long b) { return a <= -4L || b <= -4L; }
static inline long pdl_abs(long x) { return x < 0 ? -x : x; }
static inline float pdl_fv(long a) {
    if ((a & 1L) == 0) return (float)pdl_iv(a);
    uint k = (uint)(a >> 2);
    return as_type<float>((k >> 31) ? (k & 0x7FFFFFFFu) : ~k);
}
static inline long pdl_fid(float x) {
    x = x + 0.0f;
    uint b = as_type<uint>(x);
    return isfinite(x) ? (((long)((b >> 31) ? ~b : (b | 0x80000000u))) << 2) | 3L : -1L;
}
static inline bool pdl_fl(long a, long b) { return pdl_num(a) && pdl_num(b); }
static inline long pdl_add(long a, long b) { if (pdl_mk(a, b)) return min(a, b); return pdl_ints(a, b) ? pdl_ie(pdl_iv(a) + pdl_iv(b)) : pdl_fl(a, b) ? pdl_fid(pdl_fv(a) + pdl_fv(b)) : -1L; }
static inline long pdl_sub(long a, long b) { if (pdl_mk(a, b)) return min(a, b); return pdl_ints(a, b) ? pdl_ie(pdl_iv(a) - pdl_iv(b)) : pdl_fl(a, b) ? pdl_fid(pdl_fv(a) - pdl_fv(b)) : -1L; }
static inline long pdl_mul(long a, long b) { if (pdl_mk(a, b)) return min(a, b);
    if (pdl_ints(a, b)) { long x = pdl_iv(a), y = pdl_iv(b); return x == 0 || pdl_abs(y) <= (PDL_LIM - 1L) / pdl_abs(x) ? pdl_ie(x * y) : -1L; }
    return pdl_fl(a, b) ? pdl_fid(pdl_fv(a) * pdl_fv(b)) : -1L; }
static inline long pdl_min(long a, long b) { if (pdl_mk(a, b)) return min(a, b); return pdl_ints(a, b) ? min(a, b) : pdl_fl(a, b) ? pdl_fid(min(pdl_fv(a), pdl_fv(b))) : -1L; }
static inline long pdl_max(long a, long b) { if (pdl_mk(a, b)) return min(a, b); return pdl_ints(a, b) ? max(a, b) : pdl_fl(a, b) ? pdl_fid(max(pdl_fv(a), pdl_fv(b))) : -1L; }
// an int against a float compares numerically; otherwise by id (numeric within a type)
static inline bool pdl_mixed(long a, long b) { return pdl_fl(a, b) && pdl_isf(a) != pdl_isf(b); }
// (of numbers only, as is/2's comparisons: an atom is neither less nor greater)
static inline bool pdl_lt(long a, long b) { return pdl_fl(a, b) && (pdl_mixed(a, b) ? pdl_fv(a) < pdl_fv(b) : a < b); }
static inline bool pdl_le(long a, long b) { return pdl_fl(a, b) && (pdl_mixed(a, b) ? pdl_fv(a) <= pdl_fv(b) : a <= b); }
static inline long pdl_quot(long a, long b) { if (pdl_mk(a, b)) return min(a, b); return pdl_fl(a, b) && pdl_fv(b) != 0.0f ? pdl_fid(pdl_fv(a) / pdl_fv(b)) : -1L; }
// div rounds down, mod takes the divisor's sign (as in Prolog)
static inline long pdl_div(long a, long b) { if (pdl_mk(a, b)) return min(a, b);
    if (!pdl_ints(a, b)) return -1L;
    long x = pdl_iv(a), y = pdl_iv(b);
    if (y == 0) return -1L;
    long q = x / y;
    if (x % y != 0 && ((x < 0) != (y < 0))) q -= 1L;
    return pdl_ie(q); }
static inline long pdl_mod(long a, long b) { if (pdl_mk(a, b)) return min(a, b);
    if (!pdl_ints(a, b)) return -1L;
    long x = pdl_iv(a), y = pdl_iv(b);
    if (y == 0) return -1L;
    long r = x % y;
    if (r != 0 && ((r < 0) != (y < 0))) r += y;
    return pdl_ie(r); }
// finite sets: bitmask integers over elements 0..60 (never negative; below 2^61)
static inline bool pdl_sets(long a, long b) { return pdl_ints(a, b) && pdl_iv(a) >= 0 && pdl_iv(b) >= 0; }
static inline long pdl_sbit(long a, long b) { if (pdl_mk(a, b)) return -1L; return pdl_sets(a, a) && pdl_iv(a) <= 60 ? pdl_ie(1L << pdl_iv(a)) : -1L; }
static inline long pdl_srange(long a, long b) { if (pdl_mk(a, b)) return -1L;
    if (!pdl_sets(a, b)) return -1L;
    long x = pdl_iv(a), y = pdl_iv(b);
    if (x > y) return pdl_ie(0L);
    if (y > 60) return -1L;
    return pdl_ie(((1L << (y + 1)) - 1L) & ~((1L << x) - 1L));
}
static inline long pdl_sor(long a, long b) { if (pdl_mk(a, b)) return -1L; return pdl_sets(a, b) ? pdl_ie(pdl_iv(a) | pdl_iv(b)) : -1L; }
static inline long pdl_sand(long a, long b) { if (pdl_mk(a, b)) return -1L; return pdl_sets(a, b) ? pdl_ie(pdl_iv(a) & pdl_iv(b)) : -1L; }
static inline long pdl_sandn(long a, long b) { if (pdl_mk(a, b)) return -1L; return pdl_sets(a, b) ? pdl_ie(pdl_iv(a) & ~pdl_iv(b)) : -1L; }
static inline long pdl_scard(long a, long b) { if (pdl_mk(a, b)) return -1L; return pdl_sets(a, a) ? pdl_ie((long)popcount((ulong)pdl_iv(a))) : -1L; }
static inline long pdl_ssmin(long a, long b) { if (pdl_mk(a, b)) return -1L; return pdl_sets(a, a) && pdl_iv(a) != 0 ? pdl_ie((long)ctz((ulong)pdl_iv(a))) : -1L; }
static inline long pdl_ssmax(long a, long b) { if (pdl_mk(a, b)) return -1L; return pdl_sets(a, a) && pdl_iv(a) != 0 ? pdl_ie((long)(63 - clz((ulong)pdl_iv(a)))) : -1L; }
"""
_FN = {"+": "pdl_add", "-": "pdl_sub", "*": "pdl_mul", "min": "pdl_min", "max": "pdl_max",
       "div": "pdl_div", "/": "pdl_quot", "mod": "pdl_mod", "bit": "pdl_sbit", "range": "pdl_srange", "or": "pdl_sor", "and": "pdl_sand", "andn": "pdl_sandn",
       "card": "pdl_scard", "smin": "pdl_ssmin", "smax": "pdl_ssmax"}


def cterm(t, names) -> str:
    """C expression for a compiled term: ("const", id) | ("var", name) | ("expr", op, a, b)."""
    if t[0] == "const":
        return f"((long){t[1]})"
    if t[0] == "expr":
        return f"{_FN[t[1]]}({cterm(t[2], names)}, {cterm(t[3], names)})"
    return names[t[1]]


def cfilter(f, ok, ind, names, B, widen, nowiden=()) -> list[str]:
    """Code for a ("cmp", op, a, b) or ("alias", var, term) filter. `ok` is the C boolean the
    filter clears, `ind` the indentation, `names` maps variables to C expressions (an alias
    adds its variable), `B` the packed key width (or a function of the variable: per-column
    widths). `widen(bits, var)` is the statement that reports an over-wide arithmetic result
    (not checked for variables in `nowiden`: counts, which never become part of a packed key)."""
    if f[0] == "cmp":
        a, b = cterm(f[2], names), cterm(f[3], names)
        sides = [(x, t) for x, t in ((a, f[2]), (b, f[3])) if t[0] == "expr"]
        if not sides:
            test = {"=": f"{a} == {b}", "!=": f"{a} != {b}", "<": f"pdl_lt({a}, {b})", "<=": f"pdl_le({a}, {b})",
                    ">": f"pdl_lt({b}, {a})", ">=": f"pdl_le({b}, {a})"}[f[1]]
            return [f"{ind}if ({ok}) {ok} = {test};"]
        # arithmetic sides: computed once; a negative integer marker (<= -4) is reported
        k = len(names)
        ta, tb = (f"c{k}a" if f[2][0] == "expr" else a), (f"c{k}b" if f[3][0] == "expr" else b)
        decl = "".join(f"long {tv} = {x}; " for tv, (x, t) in ((ta, (a, f[2])), (tb, (b, f[3]))) if t[0] == "expr")
        mk = f"min({ta}, {tb})" if f[2][0] == "expr" and f[3][0] == "expr" else (ta if f[2][0] == "expr" else tb)
        guard = "".join(f"{tv} >= 0 && " for tv, t in ((ta, f[2]), (tb, f[3])) if t[0] == "expr")
        test = {"=": f"{ta} == {tb}", "!=": f"{ta} != {tb}", "<": f"pdl_lt({ta}, {tb})", "<=": f"pdl_le({ta}, {tb})",
                ">": f"pdl_lt({tb}, {ta})", ">=": f"pdl_le({tb}, {ta})"}[f[1]]
        return [f"{ind}if ({ok}) {{ {decl}if ({mk} <= -4L) {{ {widen(f'(uint)({NEG_CODE} - 4 - {mk})', None)} }} "
                f"{ok} = {guard}{test}; }}"]
    v = f"a{len(names)}"
    if callable(B):  # per-variable packed widths (GPU-resident: Layout); 63 = never packed
        B = B(f[1])
    out = [f"{ind}long {v} = {cterm(f[2], names)};"]
    if f[2][0] == "expr":   # (a negative integer below -PDL_OFF: reported, with its bits)
        out.append(f"{ind}if ({ok} && {v} <= -4L) {{ {widen(f'(uint)({NEG_CODE} - 4 - {v})', f[1])} }}")
    if f[2][0] == "expr" and f[1] in nowiden:
        out.append(f"{ind}if ({ok}) {ok} = {v} >= 0;")
    elif f[2][0] == "expr" and B >= 63:
        out.append(f"{ind}if ({ok}) {ok} = {v} >= 0;")
    elif f[2][0] == "expr":
        out.append(f"{ind}if ({ok}) {{ {ok} = {v} >= 0; "   # floats never go into packed keys here
                   f"if ({ok} && !pdl_isf({v}) && ({v} >> {B}) != 0) {{ {widen('pdl_bits(' + v + ')', f[1])} {ok} = false; }} }}")
    names[f[1]] = v
    return out


_HELPERS = r"""
#include <metal_stdlib>
using namespace metal;
""" + ARITH + r"""

static inline bool pdl_contains(device const long* a, long n, long key) {
    long lo = 0, hi = n;
    while (lo < hi) { long mid = (lo + hi) >> 1; if (a[mid] < key) lo = mid + 1; else hi = mid; }
    return lo < n && a[lo] == key;
}
static inline long pdl_upper(device const long* a, long n, long key) {
    long lo = 0, hi = n;
    while (lo < hi) { long mid = (lo + hi) >> 1; if (a[mid] <= key) lo = mid + 1; else hi = mid; }
    return lo;
}
"""

_LIBS: dict[str, object] = {}
stats = {"kernels_compiled": 0, "launches": 0}


def _lib(src: str):
    """The compiled library of a Metal source (compiled once per distinct source)."""
    src = with_offset(src)
    lib = _LIBS.get(src)
    if lib is None:
        lib = _LIBS[src] = torch.mps.compile_shader(src)
        stats["kernels_compiled"] += 1
    return lib


@dataclass
class Level:
    """An expanding join: rows of `atom` matching on `keypos` (terms bound earlier)."""
    atom: int                   # body index
    keypos: tuple
    key_terms: list             # ("var", name) | ("const", id) per key position
    newvars: dict               # var -> column of first occurrence
    eqchecks: list              # (col, col) for variables repeated inside the atom
    arity: int
    slot: int = -1              # buffer slot (inner levels only)


@dataclass
class Probe:
    """Semi-join (negated=False) or anti-join probe into sorted packed index keys."""
    pred: str
    keypos: tuple
    key_terms: list
    negated: bool
    slot: int


@dataclass
class CompiledRule:
    """A rule variant laid out for one kernel: the level-0 atom, the expanding joins in order,
    the probes, the filters by level and the head. Its Metal source is generated per key
    width B (cached)."""
    first: int                  # body index of the level-0 atom
    terms0: list                # per column of level 0: ("var", n) | ("const", id) | ("anon",)
    arity0: int
    level1: Level | None
    inner: list[Level]
    probes: list[Probe]
    filters: dict               # level -> [("cmp", op, a, b) | ("probe", slot) | ("alias", v, t)]
    head: list
    head_pred: str
    agg: tuple | None = None    # aggregated head: (value position, "min" | "max")
    _src: dict = field(default_factory=dict)

    @property
    def nslot(self) -> int:
        return max([lv.slot for lv in self.inner] + [p.slot for p in self.probes] + [-1]) + 1

    def source(self, B: int) -> str:
        if B not in self._src:
            self._src[B] = _generate(self, B)
        return self._src[B]


# --------------------------------------------------------------------------- code generation
def _generate(cr: CompiledRule, B: int) -> str:
    """The kernel of a compiled rule for key width B. Buffers: R0 (level-0 rows), START / LO /
    TOT (level-1 load balancing), OUT / CNT (appended head keys; CNT[1]: widen report), META,
    then MAX_RUNS slots each for level 1's runs, the head relation's full keys (F) and every
    inner level / probe (X<slot>_<run>). META = [N0, CAP, GRID, len(START), F run lengths,
    slot run lengths...]; an aggregated head reads F0 / F1 (sorted group keys / best values)."""
    names: dict[str, str] = {}

    def T(t):
        return cterm(t, names)

    def pack(exprs):
        k = exprs[0]
        for e in exprs[1:]:
            k = f"(({k} << {B}) | {e})"
        return k

    def widen(bits, var=None):
        return f"atomic_fetch_max_explicit(CNT + 1, {bits}, memory_order_relaxed);"

    def in_runs(prefix, meta_at, key):
        return "(" + " || ".join(f"pdl_contains({prefix}{r}, META[{meta_at + r}], {key})"
                                 for r in range(MAX_RUNS)) + ")"

    def filters(level, ok, ind):
        out = []
        for f in cr.filters.get(level, []):
            if f[0] in ("cmp", "alias"):
                out += cfilter(f, ok, ind, names, B, widen)
            else:
                p = next(p for p in cr.probes if p.slot == f[1])
                c = in_runs(f"X{p.slot}_", 8 + MAX_RUNS * p.slot, "pk")
                out.append(f"{ind}if ({ok}) {{ long pk = {pack([T(t) for t in p.key_terms])}; "
                           f"{ok} = {'!' if p.negated else ''}{c}; }}")
        return out

    def load_level(level, lv, src, row, ok, ind):
        out = []
        for v, c in lv.newvars.items():
            n = f"v{len(names)}"
            names[v] = n
            out.append(f"{ind}long {n} = 0; if ({ok}) {n} = {src}[{row} * {lv.arity} + {c}];")
        for a, b in lv.eqchecks:
            out.append(f"{ind}if ({ok}) {ok} = {src}[{row} * {lv.arity} + {a}] == {src}[{row} * {lv.arity} + {b}];")
        return out + filters(level, ok, ind)

    def known():
        if cr.agg is None:  # drop tuples already in the relation
            return f"e = !{in_runs('F', 4, 'hk')};"
        # aggregated head: F0 = sorted group keys of the current best rows, F1 = their values;
        # drop unless the candidate strictly improves on its group's best
        pos, op = cr.agg
        g = [T(t) for i, t in enumerate(cr.head) if i != pos]
        gk = pack(g) if g else "0L"
        return (f"long gk = {gk}, v = {T(cr.head[pos])}, nb = META[4], lo = 0, hi = nb; "
                f"while (lo < hi) {{ long mid = (lo + hi) >> 1; if (F0[mid] < gk) lo = mid + 1; else hi = mid; }} "
                f"if (lo < nb && F0[lo] == gk) e = v {'<' if op == 'min' else '>'} F1[lo];")

    def emit(ok, ind):
        return [
            f"{ind}{{ bool e = {ok}; long hk = 0;",
            f"{ind}  if (e) {{ hk = {pack([T(t) for t in cr.head])}; {known()} }}",
            f"{ind}  uint f = e ? 1u : 0u; uint s = simd_sum(f);",
            f"{ind}  if (s > 0) {{ uint px = simd_prefix_exclusive_sum(f); uint b = 0;",
            f"{ind}    if (simd_is_first()) b = atomic_fetch_add_explicit(CNT, s, memory_order_relaxed);",
            f"{ind}    b = simd_broadcast_first(b);",
            f"{ind}    if (e && (long)(b + px) < CAP) OUT[b + px] = hk; }} }}",
        ]

    def inner(k, ok_prev, level, ind):
        # inner level k: for each sorted run of its relation, binary-search the key's range,
        # then loop over it (uniform trip count per SIMD group: simd_max)
        if k == len(cr.inner):
            return emit(ok_prev, ind)
        lv = cr.inner[k]
        s = lv.slot
        sel = " : ".join(f"r{s} == {r} ? X{s}_{r}" for r in range(MAX_RUNS - 1)) + f" : X{s}_{MAX_RUNS - 1}"
        rowkey = pack([f"Xs{s}[mid * {lv.arity} + {c}]" for c in lv.keypos])
        ok = f"ok{level}"
        code = [
            f"{ind}for (int r{s} = 0; r{s} < {MAX_RUNS}; r{s}++) {{",
            f"{ind}  long n{s} = META[{8 + MAX_RUNS * s} + r{s}];",
            f"{ind}  device const long* Xs{s} = {sel};",
            f"{ind}  long lo{s} = 0, hi{s} = 0;",
            f"{ind}  if ({ok_prev} && n{s} > 0) {{",
            f"{ind}    long kk = {pack([T(t) for t in lv.key_terms])};",
            f"{ind}    long a = 0, b = n{s};",
            f"{ind}    while (a < b) {{ long mid = (a + b) >> 1; if ({rowkey} < kk) a = mid + 1; else b = mid; }}",
            f"{ind}    lo{s} = a; b = n{s};",
            f"{ind}    while (a < b) {{ long mid = (a + b) >> 1; if ({rowkey} <= kk) a = mid + 1; else b = mid; }}",
            f"{ind}    hi{s} = a;",
            f"{ind}  }}",
            f"{ind}  uint m{s} = simd_max((uint)(hi{s} - lo{s}));",
            f"{ind}  for (uint j{s} = 0; j{s} < m{s}; j{s}++) {{",
            f"{ind}    long row{s} = lo{s} + (long)j{s};",
            f"{ind}    bool {ok} = {ok_prev} && row{s} < hi{s};",
        ]
        code += load_level(level, lv, f"Xs{s}", f"row{s}", ok, ind + "    ")
        code += inner(k + 1, ok, level + 1, ind + "    ")
        code += [f"{ind}  }}", f"{ind}}}"]
        return code

    # level 0
    body = []
    ind = "        "
    for p, t in enumerate(cr.terms0):
        if t[0] == "const":
            body.append(f"{ind}if (ok0) ok0 = R0[i0 * {cr.arity0} + {p}] == ((long){t[1]});")
        elif t[0] == "var":
            if t[1] in names:
                body.append(f"{ind}if (ok0) ok0 = R0[i0 * {cr.arity0} + {p}] == {names[t[1]]};")
            else:
                n = f"v{len(names)}"
                names[t[1]] = n
                body.append(f"{ind}long {n} = 0; if (ok0) {n} = R0[i0 * {cr.arity0} + {p}];")
    body += filters(0, "ok0", ind)
    level, ok = 1, "ok0"
    if cr.level1:
        body.append(f"{ind}bool ok1 = ok0;")
        body += load_level(1, cr.level1, "R1p", "r1", "ok1", ind)
        level, ok = 2, "ok1"
    body += inner(0, ok, level, ind)

    params = ["device const long* R0", "device const long* START", "device const long* LO",
              "device const long* TOT", "device long* OUT", "device atomic_uint* CNT",
              "device const long* META"] + \
             [f"device const long* R1_{r}" for r in range(MAX_RUNS)] + \
             [f"device const long* F{r}" for r in range(MAX_RUNS)] + \
             [f"device const long* X{s}_{r}" for s in range(cr.nslot) for r in range(MAX_RUNS)]
    sig = ",\n    ".join(f"{p} [[buffer({i})]]" for i, p in enumerate(params))
    r1sel = " : ".join(f"part == {r} ? R1_{r}" for r in range(MAX_RUNS - 1)) + f" : R1_{MAX_RUNS - 1}"
    locate = (f"""            long idx = pdl_upper(START, META[3], g) - 1;
            long part = idx / N0;
            i0 = idx - part * N0;
            r1 = LO[idx] + (g - START[idx]);
            R1p = {r1sel};""" if cr.level1 else "            i0 = g;")
    nl = "\n"
    return f"""{_HELPERS}
kernel void pdl_rule(
    {sig},
    uint t [[thread_position_in_grid]],
    uint lane [[thread_index_in_simdgroup]]) {{
    long N0 = META[0], CAP = META[1], GRID = META[2];
    long total = {"TOT[0]" if cr.level1 else "N0"};
    for (long base = (long)t - (long)lane; base < total; base += GRID) {{
        long g = base + (long)lane;
        bool ok0 = g < total;
        long i0 = 0, r1 = 0;
        device const long* R1p = R1_0;
        if (ok0) {{
{locate}
        }}
{nl.join(body)}
    }}
}}
"""


# --------------------------------------------------------------------------- launch
def launch(cr: CompiledRule, *, B: int, rows0, level1, slot_runs, full_keys, out, cnt, cap, device):
    """level1: None or (start, lo, tot, [row runs]); slot_runs: slot -> [row runs] for inner
    levels / [key runs] for probes; full_keys: [key runs] of the head relation.
    Results are appended to `out`, counted in `cnt` — nothing is read back here."""
    lib = _lib(cr.source(B))
    dummy = torch.zeros(1, dtype=I64, device=device)

    def slots(runs):
        runs = [r for r in runs if len(r)]
        assert len(runs) <= MAX_RUNS
        return runs + [dummy] * (MAX_RUNS - len(runs)), [len(r) for r in runs] + [0] * (MAX_RUNS - len(runs))

    n0 = len(rows0)
    fbufs, flens = slots(full_keys)
    sbufs, slens = [], []
    for s in range(cr.nslot):
        b, l = slots(slot_runs.get(s, []))
        sbufs += b
        slens += l
    if level1 is not None:
        start, lo, tot, r1runs = level1
        r1bufs = list(r1runs) + [dummy] * (MAX_RUNS - len(r1runs))
        nstart, grid = len(start), GRID
    else:
        start = lo = tot = dummy
        r1bufs = [dummy] * MAX_RUNS
        nstart, grid = 0, min(GRID, max(256, (n0 + 255) // 256 * 256))
    meta = upload(torch.tensor([n0, cap, grid, nstart] + flens + slens, dtype=I64), device)
    lib.pdl_rule(rows0, start, lo, tot, out, cnt, meta, *r1bufs, *fbufs, *sbufs,
                 threads=grid, group_size=256)
    stats["launches"] += 1
