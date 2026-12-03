"""Constraint domains for constrained columns (CLP(D)-style Datalog, bottom-up).

A constrained tuple is (ground key, c) where c is a constraint over the predicate's k
constrained columns; it stands for every assignment that satisfies c. The engine needs, per
domain, a fixed-size canonical representation and batched operations on it. Rule variables
are numbered 1..v; a linear constraint is (coeffs {var: a}, op) meaning Σ a·v + rhs  op  0
with a per-row rhs (integer constants and ground values) and op one of "<=", "=", "!=".

    accepts(coeffs, op)      can the domain represent this constraint exactly? (load time)
    width(k)                 number of int64 payload columns that store one constraint
    unconstrained(n, v)      n constraints over v variables that allow everything
    embed(M, P, cmap)        conjoin stored payloads P (over k vars), renamed: var i -> cmap[i]
    add(M, coeffs, rhs, op)  conjoin a linear constraint
    close(M)                 canonical form; empty(M) after it tells unsatisfiable rows
    project(M, idx)          keep the variables idx (in that order) — existential elimination
    widen(M, K)              extrapolation (finitely many constraints over bounded constants)
    pack(M) / unpack(E, k)   payload columns <-> constraint
    entails(E1, E2)          E1 ⊆ E2 on payload rows of the same k (both canonical)
    points(E, k, lo, hi)     integer solutions inside a box (tests, small outputs)

Domains (make(name) gives one): DBM (difference bounds, x - y <= c), Octagon (±x ± y <= c),
FiniteDomain (any linear constraint and !=, over {0..D-1}, as a bitset of satisfying
assignments). DBM and Octagon are classes used as namespaces of static methods;
FiniteDomain is instantiated (its size and limit are parameters).

`DBM` — difference-bound matrices over the integers: a constraint over v variables is a
(v+1)×(v+1) matrix M with v_i - v_j <= M[i][j] (index 0 = zero); closure is Floyd–Warshall
(tight over the integers), emptiness a negative diagonal, projection a sub-matrix of the
closed matrix, entailment an elementwise <=, and widening k-normalization (bounds above K
become +inf, below -K become -K), which keeps the number of distinct constraints finite and
makes recursion terminate.

The rest of the module generates Metal (MPS) code: whole-step kernels for the batched
engine (finish, subsumed) and, for the GPU-resident loop, a domain's constraint step inlined
into the fused rule kernel (step_code, fd_coop_code, entails_c and the C helpers).
"""
from __future__ import annotations

import itertools

import torch

I64 = torch.int64
INF = 1 << 40   # "no bound"; finite bounds stay far below (|bound| <= K after widening)


class DBM:
    """Difference-bound matrices over the integers (see the module docstring)."""
    name = "dbm"
    syntax = ("linear",)   # constraint families it reads (parser.CONSTRAINT_FAMILIES)
    title = "difference-bound (x - y <= c)"

    # ------------------------------------------------------------ the neutral interface
    @staticmethod
    def accepts(coeffs: dict, op: str) -> bool:
        """x - y, x, -x or a constant, compared by <= or = (not !=: a disjunction)."""
        a = sorted(coeffs.values())
        return op != "!=" and (a in ([], [1], [-1], [-1, 1]))

    @staticmethod
    def _xy(coeffs):  # Σ a·v as v_x - v_y (index 0: the zero variable)
        x = next((i for i, a in coeffs.items() if a == 1), 0)
        y = next((i for i, a in coeffs.items() if a == -1), 0)
        return x, y

    @staticmethod
    def add(M, coeffs, rhs, op):
        """In place: v_x - v_y + rhs <= 0 (and >= 0 for '=')."""
        x, y = DBM._xy(coeffs)
        DBM.add_bound(M, x, y, -rhs)
        if op == "=":
            DBM.add_bound(M, y, x, rhs)
        return M

    @staticmethod
    def bounds(coeffs, c0, gs, op):
        """For the Metal kernel: [(x, y, const, [(sign, col)])] meaning v_x - v_y <= const + Σ sign·g."""
        x, y = DBM._xy(coeffs)
        out = [(x, y, -c0, [(-s, g) for s, g in gs])]
        if op == "=":
            out.append((y, x, c0, list(gs)))
        return out

    @staticmethod
    def embed(M, P, cmap):
        k = len(cmap) - 1
        for e, (i, j) in enumerate(DBM.offdiag(k)):
            DBM.add_bound(M, cmap[i], cmap[j], P[:, e])
        return M

    # ------------------------------------------------------------ layout
    @staticmethod
    def width(k: int) -> int:
        return k * (k + 1)                      # off-diagonal entries of a (k+1)×(k+1) matrix

    @staticmethod
    def offdiag(k: int) -> list[tuple[int, int]]:
        """The payload layout: matrix entries (i, j), i != j, row-major."""
        return [(i, j) for i in range(k + 1) for j in range(k + 1) if i != j]

    # ------------------------------------------------------------ construction
    @staticmethod
    def unconstrained(n: int, v: int, device) -> torch.Tensor:
        M = torch.full((n, v + 1, v + 1), INF, dtype=I64, device=device)
        idx = torch.arange(v + 1, device=device)
        M[:, idx, idx] = 0
        return M

    @staticmethod
    def add_bound(M: torch.Tensor, x: int, y: int, c: torch.Tensor):
        """In place: v_x - v_y <= c (c: per-row tensor or int)."""
        M[:, x, y] = torch.minimum(M[:, x, y], torch.as_tensor(c, dtype=I64, device=M.device))

    @staticmethod
    def unpack(E: torch.Tensor, k: int) -> torch.Tensor:
        n = len(E)
        M = DBM.unconstrained(n, k, E.device)
        for col, (i, j) in enumerate(DBM.offdiag(k)):
            M[:, i, j] = E[:, col]
        return M

    @staticmethod
    def pack(M: torch.Tensor) -> torch.Tensor:
        k = M.shape[1] - 1
        return torch.stack([M[:, i, j] for i, j in DBM.offdiag(k)], 1) if k else \
            torch.empty((len(M), 0), dtype=I64, device=M.device)

    # ------------------------------------------------------------ operations
    @staticmethod
    def close(M: torch.Tensor) -> torch.Tensor:
        """Shortest-path closure (batched Floyd–Warshall); +inf stays +inf."""
        for k in range(M.shape[1]):
            a, b = M[:, :, k:k + 1], M[:, k:k + 1, :]
            s = torch.where((a >= INF) | (b >= INF), INF, a + b)
            M = torch.minimum(M, s)
        return M

    @staticmethod
    def empty(M: torch.Tensor) -> torch.Tensor:
        return (torch.diagonal(M, dim1=1, dim2=2) < 0).any(1)

    @staticmethod
    def project(M: torch.Tensor, idx: list[int]) -> torch.Tensor:
        """Variables idx of a closed M (0 = the zero variable is always kept first)."""
        sel = torch.tensor([0] + list(idx), device=M.device)
        return M[:, sel][:, :, sel]

    @staticmethod
    def widen(M: torch.Tensor, K: int) -> torch.Tensor:
        M = torch.where(M > K, INF, M)
        return torch.where(M < -K, -K, M)

    @staticmethod
    def entails(a: torch.Tensor, b: torch.Tensor) -> torch.Tensor:
        """Row-wise: is constraint a contained in constraint b (canonical payload rows)?"""
        return (a <= b).all(1)

    # ------------------------------------------------------------ solutions
    @staticmethod
    def points(E: torch.Tensor, k: int, lo: int, hi: int) -> list[list[tuple]]:
        """Per row: the integer points in [lo, hi]^k that satisfy it."""
        M = DBM.unpack(E.cpu(), k).tolist()
        out = []
        grid = list(itertools.product(range(lo, hi + 1), repeat=k))
        for m in M:
            pts = []
            for p in grid:
                v = (0,) + p
                if all(m[i][j] >= INF or v[i] - v[j] <= m[i][j] for i in range(k + 1) for j in range(k + 1)):
                    pts.append(p)
            out.append(pts)
        return out


# --------------------------------------------------------------------------- Metal kernels (MPS)
# The DBM step and the entailment check as single kernels: on MPS the batched tensor version
# is dominated by launch overhead (dozens of small operations per step).
_LIBS: dict[str, object] = {}
GRID = 1 << 16


def _lib(src: str):
    """The compiled Metal library of a source (cached)."""
    lib = _LIBS.get(src)
    if lib is None:
        lib = _LIBS[src] = torch.mps.compile_shader(src)
    return lib


def _threads(n: int) -> int:
    """Threads for a grid-stride kernel over n items."""
    return max(256, min(GRID, (n + 255) // 256 * 256))


# DBM closure in thread memory (Floyd–Warshall; INF: no bound)
_FW = """
static inline void pdl_close(thread long* M, int V) {
    for (int k = 0; k < V; k++)
        for (int i = 0; i < V; i++) {
            long a = M[i * V + k];
            if (a >= INF) continue;
            for (int j = 0; j < V; j++) {
                long b = M[k * V + j];
                if (b < INF && a + b < M[i * V + j]) M[i * V + j] = a + b;
            }
        }
}
"""


def finish_source(plan: dict, ncols: int, K: int, ground: list) -> tuple[str, int]:
    """Kernel for one rule plan: join rows (ncols) -> head rows; returns (source, out width).
    ground: per head ground column ("col", c) | ("const", id). (The same step as _dbm_step,
    as a kernel of its own for the batched engine.)"""
    V = plan["nv"] + 1
    body = [f"for (int i = 0; i < {V * V}; i++) M[i] = INF;",
            f"for (int i = 0; i < {V}; i++) M[i * {V} + i] = 0;"]
    for c, i, j in plan["entries"]:
        body.append(f"M[{i * V + j}] = min(M[{i * V + j}], R[r + {c}]);")
    for x, y, c0, gs in plan["cons"]:
        g = "".join(f" g = R[r + {gc}]; bad = bad || (g & 1L) != 0; c += {sg}L * (g >> 1);" for sg, gc in gs)
        body.append(f"{{ long g = 0, c = {c0}L;{g} M[{x * V + y}] = min(M[{x * V + y}], c); }}")
    body.append(f"pdl_close(M, {V});")
    body.append(f"for (int i = 0; i < {V}; i++) bad = bad || M[i * {V} + i] < 0;")
    out = []
    for kind, v in ground:
        out.append(f"O[o + {len(out)}] = {'R[r + ' + str(v) + ']' if kind == 'col' else str(v) + 'L'};")
    head = plan["head"]
    if head is not None:
        idx = [0] + list(head)
        W = len(idx)
        proj = [f"long P[{W * W}];"]
        for a, ia in enumerate(idx):
            for b, ib in enumerate(idx):
                proj.append(f"P[{a * W + b}] = M[{ia * V + ib}];")
        proj += [f"for (int i = 0; i < {W * W}; i++) {{ if (P[i] > {K}L) P[i] = INF; else if (P[i] < -{K}L) P[i] = -{K}L; }}",
                 f"pdl_close(P, {W});"]
        n = len(ground)
        for a in range(W):
            for b in range(W):
                if a != b:
                    proj.append(f"O[o + {n}] = P[{a * W + b}];")
                    n += 1
        out = proj + out
        width = len(ground) + W * (W - 1)
    else:
        width = len(ground)
    nl = "\n            "
    src = f"""#include <metal_stdlib>
using namespace metal;
constant long INF = {INF}L;
{_FW}
kernel void clp_finish(device const long* R [[buffer(0)]], device long* O [[buffer(1)]],
                       device int* OK [[buffer(2)]], device const long* META [[buffer(3)]],
                       uint t [[thread_position_in_grid]], uint gsize [[threads_per_grid]]) {{
    long n = META[0];
    for (long q = t; q < n; q += gsize) {{
        long r = q * {ncols}, o = q * {max(width, 1)};
        long M[{V * V}];
        bool bad = false;
        {nl.join(body)}
        OK[q] = bad ? 0 : 1;
        if (bad) continue;
        {nl.join(out)}
    }}
}}"""
    return src, width


def finish(plan, rows: torch.Tensor, K: int, ground: list) -> torch.Tensor:
    """Run the finish_source kernel (DBM, MPS): the head rows of the satisfiable join rows."""
    n, ncols = rows.shape
    src, width = finish_source(plan, ncols, K, ground)
    out = torch.empty((n, max(width, 1)), dtype=I64, device=rows.device)
    ok = torch.empty(n, dtype=torch.int32, device=rows.device)
    if n:
        meta = torch.tensor([n], dtype=I64).to(rows.device)
        _lib(src).clp_finish(rows.contiguous(), out, ok, meta, threads=_threads(n), group_size=256)
    return out[ok.bool()][:, :width]


_SUBSUMED = """#include <metal_stdlib>
using namespace metal;
// For each row a of A: is there a row b of B (sorted by key; a's key range is [LO, LO+CNT))
// whose payload contains a's (elementwise <=)? With SAME (B is A): not itself, and of two
// equal payloads only the one with the larger original index counts as entailed.
kernel void clp_subsumed(device const long* A [[buffer(0)]], device const long* Bs [[buffer(1)]],
                         device const long* LO [[buffer(2)]], device const long* CNT [[buffer(3)]],
                         device const long* PERM [[buffer(4)]], device int* OUT [[buffer(5)]],
                         device const long* META [[buffer(6)]],
                         uint t [[thread_position_in_grid]], uint gsize [[threads_per_grid]]) {
    long na = META[0], w = META[1], same = META[2], off = META[3], stride = META[4];
    for (long a = t; a < na; a += gsize) {
        long lo = LO[a], cnt = CNT[a];
        int hit = 0;
        for (long q = 0; q < cnt && !hit; q++) {
            long b = lo + q;
            bool le = true, ge = true;
            for (long e = 0; e < w && le; e++) {
                long x = A[a * stride + off + e], y = Bs[b * stride + off + e];
                le = LE(x, y);
                ge = ge && LE(y, x);
            }
            if (!le) continue;
            if (same) {
                long pb = PERM[b];
                if (pb == a || (ge && pb > a)) continue;
            }
            hit = 1;
        }
        OUT[a] = hit;
    }
}
"""


def subsumed(A: torch.Tensor, B: torch.Tensor, ka: torch.Tensor, kb: torch.Tensor, m: int, same: bool,
             fd: bool = False, kb_sorted: bool = False) -> torch.Tensor:
    """Mask over A: entailed by a row of B with the same key (bounds: elementwise <=; fd:
    bitset inclusion). kb_sorted: B is already sorted by key (stably: then PERM is the identity
    and, with same, the earlier of two equal rows stays)."""
    if kb_sorted:
        perm = torch.arange(len(kb), device=kb.device)
        Bs = B.contiguous()
    else:
        kb, perm = torch.sort(kb)
        Bs = B[perm].contiguous()
    lo = torch.searchsorted(kb, ka)
    cnt = torch.searchsorted(kb, ka, right=True) - lo
    out = torch.empty(len(A), dtype=torch.int32, device=A.device)
    meta = torch.tensor([len(A), A.shape[1] - m, int(same), m, A.shape[1]], dtype=I64).to(A.device)
    le = "#define LE(x, y) (((x) & ~(y)) == 0)\n" if fd else "#define LE(x, y) ((x) <= (y))\n"
    _lib(_SUBSUMED.replace("using namespace metal;\n", "using namespace metal;\n" + le, 1)).clp_subsumed(
        A.contiguous(), Bs, lo, cnt, perm, out, meta, threads=_threads(len(A)), group_size=256)
    return out.bool()


# --------------------------------------------------------------------------- octagons
class Octagon:
    """Octagons over the integers: conjunctions of ±x ± y <= c and ±x <= c (Miné). A
    constraint over v variables is a 2v×2v matrix over the signed variables V_2i = +x_i,
    V_2i+1 = -x_i with V_j - V_i <= m[i][j]; unary bounds are stored doubled (x <= c as
    V_2i - V_2i+1 = 2x <= 2c). The canonical form is the integer TIGHT closure (Bagnara, Hill
    and Zaffanella): shortest-path closure, then tightening (unary bounds to even numbers),
    then strengthening (m[i][j] <= (m[i][i^1] + m[j^1][j]) / 2)."""

    name = "oct"
    syntax = ("linear",)   # constraint families it reads (parser.CONSTRAINT_FAMILIES)
    title = "octagon (±x ± y <= c)"

    @staticmethod
    def accepts(coeffs: dict, op: str) -> bool:
        return op != "!=" and len(coeffs) <= 2 and all(a in (1, -1) for a in coeffs.values())

    @staticmethod
    def width(k: int) -> int:
        return 2 * k * (2 * k - 1)

    @staticmethod
    def offdiag(k: int):
        return [(i, j) for i in range(2 * k) for j in range(2 * k) if i != j]

    @staticmethod
    def unconstrained(n: int, v: int, device) -> torch.Tensor:
        return DBM.unconstrained(n, 2 * v - 1, device) if v else torch.zeros((n, 0, 0), dtype=I64, device=device)

    _bound = staticmethod(DBM.add_bound)    # in place: V_j - V_i <= c, stored at m[i][j]

    @staticmethod
    def _le(M, coeffs, c):
        """Σ a·x <= c  (a in ±1, at most two variables; variables are 1-based)."""
        terms = [(2 * (v - 1) + (0 if a == 1 else 1)) for v, a in coeffs.items()]  # index of a·x
        if len(terms) == 1:  # a·x <= c:  V_t - V_t^1 = 2·a·x <= 2c
            t = terms[0]
            Octagon._bound(M, t ^ 1, t, 2 * c)
        else:                # V_s + V_t <= c, i.e. V_t - V_s^1 <= c (and its coherent twin)
            s_, t = terms
            Octagon._bound(M, s_ ^ 1, t, c)
            Octagon._bound(M, t ^ 1, s_, c)

    @staticmethod
    def add(M, coeffs, rhs, op):
        Octagon._le(M, coeffs, -rhs)
        if op == "=":
            Octagon._le(M, {v: -a for v, a in coeffs.items()}, rhs)
        return M

    @staticmethod
    def embed(M, P, cmap):
        k = len(cmap) - 1
        sig = [2 * (cmap[i // 2 + 1] - 1) + (i % 2) for i in range(2 * k)]  # atom index -> rule index
        for e, (i, j) in enumerate(Octagon.offdiag(k)):
            Octagon._bound(M, sig[i], sig[j], P[:, e])
        return M

    @staticmethod
    def close(M):
        if M.shape[1] == 0:
            return M
        M = DBM.close(M)
        n2 = M.shape[1]
        idx = torch.arange(n2, device=M.device)
        un = M[:, idx, idx ^ 1]                                     # m[i][i^1]: bounds on 2·(-x_i) etc.
        un = torch.where(un >= INF, INF, torch.div(un, 2, rounding_mode="floor") * 2)   # tighten
        M = M.clone()
        M[:, idx, idx ^ 1] = un
        half = torch.where(un >= INF, INF, torch.div(un, 2, rounding_mode="floor"))
        a = half[:, :, None]                                        # m[i][i^1] / 2
        b = half[:, idx ^ 1][:, None, :]                            # m[j^1][j] / 2
        s = torch.where((a >= INF) | (b >= INF), INF, a + b)
        return torch.minimum(M, s)                                  # strengthen

    @staticmethod
    def empty(M):
        if M.shape[1] == 0:
            return torch.zeros(M.shape[0], dtype=torch.bool, device=M.device)
        idx = torch.arange(M.shape[1], device=M.device)
        un = M[:, idx, idx ^ 1]
        both = torch.where((un >= INF) | (un[:, idx ^ 1] >= INF), INF, un + un[:, idx ^ 1])
        return (torch.diagonal(M, dim1=1, dim2=2) < 0).any(1) | (both < 0).any(1)

    @staticmethod
    def project(M, idx):
        sel = torch.tensor([2 * (i - 1) + s for i in idx for s in (0, 1)], device=M.device, dtype=torch.long)
        return M[:, sel][:, :, sel]

    @staticmethod
    def widen(M, K):
        M = torch.where(M > 2 * K, INF, M)
        return torch.where(M < -2 * K, -2 * K, M)

    @staticmethod
    def pack(M):
        k2 = M.shape[1]
        return torch.stack([M[:, i, j] for i in range(k2) for j in range(k2) if i != j], 1) if k2 else \
            torch.empty((len(M), 0), dtype=I64, device=M.device)

    @staticmethod
    def unpack(E, k):
        M = Octagon.unconstrained(len(E), k, E.device)
        for col, (i, j) in enumerate(Octagon.offdiag(k)):
            M[:, i, j] = E[:, col]
        return M

    entails = staticmethod(DBM.entails)

    @staticmethod
    def points(E, k, lo, hi):
        M = Octagon.unpack(E.cpu(), k).tolist()
        grid = list(itertools.product(range(lo, hi + 1), repeat=k))
        out = []
        for m in M:
            pts = []
            for p in grid:
                V = [x for v in p for x in (v, -v)]
                if all(m[i][j] >= INF or V[j] - V[i] <= m[i][j] for i in range(2 * k) for j in range(2 * k)):
                    pts.append(p)
            out.append(pts)
        return out


# --------------------------------------------------------------------------- finite domains
class FiniteDomain:
    """Variables over {0..D-1}; a constraint over v variables is the set of its satisfying
    assignments, a bitset of D^v bits (row-major, the first variable most significant). Every
    linear constraint — any coefficients — and != are exact; conjunction is AND, projection an
    OR over the eliminated axes, entailment a subset test; no widening is needed (finitely
    many sets). Sizes grow as D^v: rules may have at most `limit` assignments."""

    name = "fd"
    syntax = ("clpfd",)   # constraint families it reads (parser.CONSTRAINT_FAMILIES)
    title = "finite-domain"
    BITS = 62  # bits per stored int64 word (non-negative words)

    def __init__(self, D: int = 8, limit: int = 1 << 16):
        self.D, self.limit = D, limit
        self.title = f"finite-domain {{0..{D - 1}}}"
        self._grids = {}

    def accepts(self, coeffs, op):
        return True

    def _nvars(self, M) -> int:
        """The number of variables of constraints M (D^v columns)."""
        v = 0
        while self.D ** v < M.shape[1]:
            v += 1
        return v

    def check_vars(self, v: int, rule):
        """Refuse a rule whose v constrained variables have more than `limit` assignments."""
        if self.D ** v > self.limit:
            raise ValueError(f"rule {rule}: {v} constrained variables over {{0..{self.D - 1}}} "
                             f"give {self.D ** v:,} assignments (limit {self.limit:,})")

    def width(self, k: int) -> int:
        return -(-self.D ** k // self.BITS)

    def grid(self, v: int, device):
        """All D^v assignments of v variables, one per row (cached)."""
        key = (v, str(device))
        if key not in self._grids:
            # row-major digits (the first variable most significant); no cartesian_prod: MPS
            # allows at most 16 dimensions
            idx = torch.arange(self.D ** v, device=device, dtype=I64).reshape(-1, 1)
            pw = torch.tensor([self.D ** (v - 1 - j) for j in range(v)], device=device, dtype=I64)
            self._grids[key] = (idx // pw) % self.D if v else torch.zeros((1, 0), dtype=I64, device=device)
        return self._grids[key]

    def unconstrained(self, n, v, device):
        return torch.ones((n, self.D ** v), dtype=torch.bool, device=device)

    def _bits(self, E, k):
        """Payload words -> the bitset of D^k booleans."""
        n, w = E.shape
        pos = torch.arange(self.BITS, device=E.device, dtype=I64)
        bits = ((E[:, :, None] >> pos) & 1).bool().reshape(n, w * self.BITS)
        return bits[:, :self.D ** k]

    def embed(self, M, P, cmap):
        k = len(cmap) - 1
        g = self.grid(self._nvars(M), M.device)
        idx = torch.zeros(len(g), dtype=I64, device=M.device)
        for i in range(1, k + 1):
            idx = idx * self.D + g[:, cmap[i] - 1]
        return M & self._bits(P, k)[:, idx]

    def add(self, M, coeffs, rhs, op):
        g = self.grid(self._nvars(M), M.device)
        val = torch.zeros(len(g), dtype=I64, device=M.device)
        for v, a in coeffs.items():
            val = val + a * g[:, v - 1]
        tot = val[None, :] + rhs.reshape(-1, 1)
        ok = tot <= 0 if op == "<=" else tot == 0 if op == "=" else tot != 0
        return M & ok

    @staticmethod
    def close(M):
        return M

    @staticmethod
    def empty(M):
        return ~M.any(1)

    def project(self, M, idx):
        n = len(M)
        if n == 0:
            return torch.zeros((0, self.D ** len(idx)), dtype=torch.bool, device=M.device)
        V = self._nvars(M)
        T = M.reshape([n] + [self.D] * V) if V else M
        keep = sorted(set(idx))
        drop = [a + 1 for a in range(V) if a + 1 not in keep]
        if drop:
            T = T.any(dim=drop)
        R = T.reshape(n, -1)                       # over `keep`, in increasing variable order
        h = self.grid(len(idx), M.device)          # head assignments
        flat = torch.zeros(len(h), dtype=I64, device=M.device)
        valid = torch.ones(len(h), dtype=torch.bool, device=M.device)
        first = {}
        for pos, a in enumerate(idx):
            if a in first:                         # a repeated head variable: equal values
                valid &= h[:, pos] == h[:, first[a]]
            else:
                first[a] = pos
        for a in keep:
            flat = flat * self.D + h[:, first[a]]
        return R[:, flat] & valid

    @staticmethod
    def widen(M, K):
        return M

    def pack(self, M):
        n, size = M.shape
        w = -(-size // self.BITS)
        bits = torch.zeros((n, w * self.BITS), dtype=I64, device=M.device)
        bits[:, :size] = M.to(I64)
        pos = torch.arange(self.BITS, device=M.device, dtype=I64)
        return (bits.reshape(n, w, self.BITS) << pos).sum(2)

    def unpack(self, E, k):
        return self._bits(E, k)

    @staticmethod
    def entails(a, b):
        return ((a & ~b) == 0).all(1)

    def points(self, E, k, lo, hi):
        bits = self._bits(E.cpu(), k)
        g = self.grid(k, "cpu").tolist()
        return [[tuple(g[i]) for i in torch.nonzero(row).flatten().tolist()
                 if all(lo <= x <= hi for x in g[i])] for row in bits]


DOMAINS = {"dbm": DBM, "oct": Octagon, "fd": FiniteDomain}


def make(name: str, fd_size: int = 8, fd_limit: int | None = None):
    """The domain named dbm | oct | fd (fd: values 0..fd_size-1, at most fd_limit assignments
    per rule)."""
    if name == "fd":
        return FiniteDomain(fd_size, fd_limit or 1 << 16)
    return DOMAINS[name]


# --------------------------------------------------------------------------- in-kernel constraint step
# For the GPU-resident loop: the rule's constraint built, closed, tested, projected, widened and
# packed in thread memory, generated per domain. `val(col)` is the C expression of a join
# column (a ground id or a stored payload entry); the code sets `cbad` (unsatisfiable, or a
# ground value in a constraint that is not an integer) and fills the head payload `cp[]`.
OCT_CLOSE = """
static inline void pdl_oct_close(thread long* M, int N) {      // integer tight closure
    for (int k = 0; k < N; k++)
        for (int i = 0; i < N; i++) {
            long a = M[i * N + k];
            if (a >= INF) continue;
            for (int j = 0; j < N; j++) {
                long b = M[k * N + j];
                if (b < INF && a + b < M[i * N + j]) M[i * N + j] = a + b;
            }
        }
    for (int i = 0; i < N; i++) {                              // tighten: unary bounds even
        long u = M[i * N + (i ^ 1)];
        if (u < INF) M[i * N + (i ^ 1)] = (u >= 0 ? u / 2 : -((-u + 1) / 2)) * 2;
    }
    for (int i = 0; i < N; i++)                                // strengthen
        for (int j = 0; j < N; j++) {
            long a = M[i * N + (i ^ 1)], b = M[(j ^ 1) * N + j];
            if (a < INF && b < INF) {
                long h = (a >= 0 ? a / 2 : -((-a + 1) / 2)) + (b >= 0 ? b / 2 : -((-b + 1) / 2));
                if (h < M[i * N + j]) M[i * N + j] = h;
            }
        }
}
"""


def _rhs(c0, gs, val):
    """C for the per-row constant c0 + Σ s·(g >> 1), plus the oddness test of the ground ids."""
    expr = f"{c0}L" + "".join(f" + ({s}L) * ({val(g)} >> 1)" for s, g in gs)
    odd = " || ".join(f"(({val(g)}) & 1L) != 0" for _, g in gs) or "false"
    return expr, odd


def _c_test(e: str, op: str) -> str:
    """C: the linear form e compared with 0 (op: <= = !=)."""
    return {"<=": f"({e}) <= 0", "=": f"({e}) == 0", "!=": f"({e}) != 0"}[op]


def kernel_ok(dom, plan) -> bool:
    """Is the rule's constraint small enough for thread memory (the in-kernel step)?"""
    nv = plan["nv"]
    if dom.name == "dbm":
        return nv + 1 <= 16
    if dom.name == "oct":
        return 2 * nv <= 16
    return dom.D ** nv <= 4096 and (plan["head"] is None or dom.width(len(plan["head"])) <= 64)


def step_code(dom, plan, val, K: int) -> tuple[list[str], int]:
    """C lines of the rule's constraint step (one thread per join row) and the width of the
    head payload they write to cp[]."""
    if dom.name == "dbm":
        return _dbm_step(plan, val, K)
    if dom.name == "oct":
        return _oct_step(plan, val, K)
    return _fd_step(dom, plan, val)


def _dbm_step(plan, val, K):
    """DBM: build the matrix, close, test the diagonal, project, widen, close and pack."""
    V = plan["nv"] + 1
    L = [f"long M[{V * V}];", f"for (int i = 0; i < {V * V}; i++) M[i] = INF;",
         f"for (int i = 0; i < {V}; i++) M[i * {V} + i] = 0;"]
    for cols, cmap in plan["embed"]:
        for c, (i, j) in zip(cols, DBM.offdiag(len(cmap) - 1)):
            L.append(f"M[{cmap[i] * V + cmap[j]}] = min(M[{cmap[i] * V + cmap[j]}], {val(c)});")
    for coeffs, c0, gs, op in plan["lins"]:
        if not coeffs:   # (a test on ground values only)
            e, odd = _rhs(c0, gs, val)
            L.append(f"cbad = cbad || {odd} || !({_c_test(e, op)});")
            continue
        for x, y, c, g in DBM.bounds(coeffs, c0, gs, op):
            e, odd = _rhs(c, g, val)
            L.append(f"cbad = cbad || {odd}; M[{x * V + y}] = min(M[{x * V + y}], {e});")
    L += [f"pdl_close(M, {V});", f"for (int i = 0; i < {V}; i++) cbad = cbad || M[i * {V} + i] < 0;"]
    head = plan["head"]
    if head is None:
        return L, 0
    idx = [0] + list(head)
    W = len(idx)
    L.append(f"long P[{W * W}];")
    L += [f"P[{a * W + b}] = M[{ia * V + ib}];" for a, ia in enumerate(idx) for b, ib in enumerate(idx)]
    L += [f"for (int i = 0; i < {W * W}; i++) {{ if (P[i] > {K}L) P[i] = INF; else if (P[i] < -{K}L) P[i] = -{K}L; }}",
          f"pdl_close(P, {W});"]
    L += [f"cp[{n}] = P[{a * W + b}];" for n, (a, b) in enumerate(DBM.offdiag(W - 1))]
    return L, W * (W - 1)


def _oct_step(plan, val, K):
    """Octagon: as _dbm_step over the 2v signed variables, with the tight closure."""
    N = 2 * plan["nv"]
    L = [f"long M[{max(N * N, 1)}];", f"for (int i = 0; i < {N * N}; i++) M[i] = INF;",
         f"for (int i = 0; i < {N}; i++) M[i * {N} + i] = 0;"]
    for cols, cmap in plan["embed"]:
        k = len(cmap) - 1
        sig = [2 * (cmap[i // 2 + 1] - 1) + (i % 2) for i in range(2 * k)]
        for c, (i, j) in zip(cols, Octagon.offdiag(k)):
            L.append(f"M[{sig[i] * N + sig[j]}] = min(M[{sig[i] * N + sig[j]}], {val(c)});")

    def le(coeffs, cexpr):  # Σ a·x <= cexpr
        terms = [2 * (v - 1) + (0 if a == 1 else 1) for v, a in coeffs.items()]
        if len(terms) == 1:
            t = terms[0]
            return [f"M[{(t ^ 1) * N + t}] = min(M[{(t ^ 1) * N + t}], 2 * ({cexpr}));"]
        s_, t = terms
        return [f"M[{(s_ ^ 1) * N + t}] = min(M[{(s_ ^ 1) * N + t}], {cexpr});",
                f"M[{(t ^ 1) * N + s_}] = min(M[{(t ^ 1) * N + s_}], {cexpr});"]

    for coeffs, c0, gs, op in plan["lins"]:
        e, odd = _rhs(c0, gs, val)
        if not coeffs:
            L.append(f"cbad = cbad || {odd} || !({_c_test(e, op)});")
            continue
        L.append(f"cbad = cbad || {odd};")
        L += le(coeffs, f"-({e})")
        if op == "=":
            L += le({v: -a for v, a in coeffs.items()}, f"({e})")
    if N:
        L += [f"pdl_oct_close(M, {N});",
              f"for (int i = 0; i < {N}; i++) cbad = cbad || M[i * {N} + i] < 0 || "
              f"(M[i * {N} + (i ^ 1)] < INF && M[(i ^ 1) * {N} + i] < INF && M[i * {N} + (i ^ 1)] + M[(i ^ 1) * {N} + i] < 0);"]
    head = plan["head"]
    if head is None:
        return L, 0
    sel = [2 * (i - 1) + s for i in head for s in (0, 1)]
    W = len(sel)
    L.append(f"long P[{max(W * W, 1)}];")
    L += [f"P[{a * W + b}] = M[{ia * N + ib}];" for a, ia in enumerate(sel) for b, ib in enumerate(sel)]
    L += [f"for (int i = 0; i < {W * W}; i++) {{ if (P[i] > {2 * K}L) P[i] = INF; else if (P[i] < -{2 * K}L) P[i] = -{2 * K}L; }}",
          f"pdl_oct_close(P, {W});"]
    L += [f"cp[{n}] = P[{a * W + b}];" for n, (a, b) in enumerate(Octagon.offdiag(len(head)))]
    return L, W * (W - 1)


def _fd_step(dom, plan, val):
    """One pass over the D^V assignments of the rule's variables, as an odometer (the last
    variable fastest): every embedded payload index, linear sum and the head index change by
    a fixed amount per digit step, so no assignment is decoded. An assignment survives on its
    own, so it is tested and projected in the same pass; a ground head (a satisfiability
    test) stops at the first survivor."""
    D, V = dom.D, plan["nv"]
    size = D ** V
    embeds, lins = plan["embed"], plan["lins"]
    L = []
    qs = []                                     # (name, per-variable weights, initial value C)
    for e, (cols, cmap) in enumerate(embeds):
        k = len(cmap) - 1
        w = [0] * (V + 1)
        for i in range(1, k + 1):
            w[cmap[i]] += D ** (k - i)
        L.append(f"long pw{e}[{len(cols)}] = {{{', '.join(val(c) for c in cols)}}};")
        qs.append((f"q{e}", w, "0L"))
    for n, (coeffs, c0, gs, op) in enumerate(lins):
        e, odd = _rhs(c0, gs, val)
        L.append(f"cbad = cbad || {odd};")
        w = [0] * (V + 1)
        for v, a in coeffs.items():
            w[v] += a
        qs.append((f"t{n}", w, f"({e})"))
    head = plan["head"]
    if head is not None:
        kh = len(head)
        w = [0] * (V + 1)
        for pos, v in enumerate(head):
            w[v] += D ** (kh - 1 - pos)
        qs.append(("h", w, "0L"))
        width = dom.width(kh)
        L.append(f"for (int q = 0; q < {width}; q++) cp[q] = 0;")
    else:
        width = 0
    L += [f"long {name} = {init};" for name, _, init in qs]
    L.append(f"int dg[{max(V, 1)}];" + "".join(f" dg[{i}] = 0;" for i in range(V)))
    tests = [f"((pw{e}[q{e} / {dom.BITS}] >> (q{e} % {dom.BITS})) & 1L) != 0" for e in range(len(embeds))]
    tests += [{"<=": f"t{n} <= 0", "=": f"t{n} == 0", "!=": f"t{n} != 0"}[op]
              for n, (_, _, _, op) in enumerate(lins)]
    alive = " && ".join(tests) or "true"
    hit = (f"cp[h / {dom.BITS}] |= (1L << (h % {dom.BITS}));" if head is not None
           else "break;")                       # a satisfiability test: one survivor suffices
    L += ["bool any_ = false;",
          f"for (int a = 0; a < {size}; a++) {{",
          f"  if ({alive}) {{ any_ = true; {hit} }}"]
    for v in range(V, 0, -1):                   # odometer step on variable v (1-based)
        inc = " ".join(f"{name} += {w[v]}L;" for name, w, _ in qs if w[v])
        back = " ".join(f"{name} -= {w[v] * D}L;" for name, w, _ in qs if w[v])
        L.append(f"  {inc} if (++dg[{v - 1}] < {D}) continue; dg[{v - 1}] = 0; {back}")
    L += ["}", "cbad = cbad || !any_;"]
    return L, width


def entails_c(dom, a: str, b: str, w: int) -> str:
    """C: is the payload at a (w words) contained in the one at b?"""
    if dom.name == "fd":
        return f"pdl_fd_sub({a}, {b}, {w})"
    return f"pdl_le_all({a}, {b}, {w})"


# entailment of two payloads in device memory: bounds elementwise <=, bitsets inclusion
ENTAIL_HELPERS = """
static inline bool pdl_le_all(device const long* a, device const long* b, int w) {
    for (int e = 0; e < w; e++) if (a[e] > b[e]) return false;
    return true;
}
static inline bool pdl_fd_sub(device const long* a, device const long* b, int w) {
    for (int e = 0; e < w; e++) if ((a[e] & ~b[e]) != 0) return false;
    return true;
}
"""


# 64-bit simd_shuffle / simd_or, from two 32-bit halves
SIMD_HELPERS = """
static inline long pdl_shfl_l(long v, ushort L) {
    return ((long)simd_shuffle((uint)((ulong)v >> 32), L) << 32) | (long)simd_shuffle((uint)v, L);
}
static inline long pdl_or_l(long v) {
    return ((long)simd_or((uint)((ulong)v >> 32)) << 32) | (long)simd_or((uint)v);
}
"""


def fd_coop_code(dom, plan, val, ind: str) -> tuple[list[str], int]:
    """The finite-domain step for every lane of a SIMD group that has a candidate, one candidate
    at a time, with the assignments split over the 32 lanes: the candidate's inputs are
    broadcast, each lane tests a strided share of the assignments, and simd_any / a bitwise
    simd_or combine the results into the owning lane's `cbad` / `cp`. Called with uniform
    control flow (all lanes of the SIMD group present)."""
    D, V = dom.D, plan["nv"]
    size = D ** V
    head = plan["head"]
    width = dom.width(len(head)) if head is not None else 0
    used = list(dict.fromkeys([c for cols, _ in plan["embed"] for c in cols] +
                              [g for _, _, gs, _ in plan["lins"] for _, g in gs]))
    xs = {c: f"x{i}_" for i, c in enumerate(used)}
    L = [f"ulong pend_ = (ulong)simd_ballot(!cbad);",
         f"while (pend_ != 0UL) {{",
         f"  ushort Lr_ = (ushort)ctz(pend_); pend_ &= pend_ - 1UL;"]
    L += [f"  long {xs[c]} = pdl_shfl_l({val(c)}, Lr_);" for c in used]
    bad = " || ".join(f"((({xs[g]}) & 1L) != 0)" for _, _, gs, _ in plan["lins"] for _, g in gs) or "false"
    L.append(f"  bool bad_ = {bad};")
    pw = [D ** (V - i) for i in range(1, V + 1)]

    def dg(v):
        return f"((a / {pw[v - 1]}) % {D})"

    tests = []
    for e, (cols, cmap) in enumerate(plan["embed"]):
        k = len(cmap) - 1
        idx = " + ".join(f"{dg(cmap[i])} * {D ** (k - i)}" for i in range(1, k + 1)) or "0"
        words = ", ".join(xs[c] for c in cols)
        L.append(f"  long w{e}_[{len(cols)}] = {{{words}}};")
        tests.append(f"((w{e}_[({idx}) / {dom.BITS}] >> (({idx}) % {dom.BITS})) & 1L) != 0")
    for coeffs, c0, gs, op in plan["lins"]:
        rhs = f"{c0}L" + "".join(f" + ({s}L) * ({xs[g]} >> 1)" for s, g in gs)
        s_ = " + ".join(f"({a}L) * {dg(v)}" for v, a in coeffs.items()) or "0"
        tests.append(_c_test(f"{s_} + {rhs}", op))
    alive = " && ".join(tests) or "true"
    L.append(f"  bool any_ = false; long acc_[{max(width, 1)}];")
    L.append(f"  for (int q = 0; q < {max(width, 1)}; q++) acc_[q] = 0;")
    hidx = " + ".join(f"{dg(v)} * {D ** (len(head) - 1 - pos)}" for pos, v in enumerate(head)) if head else "0"
    set_bit = f"long h = {hidx}; acc_[h / {dom.BITS}] |= (1L << (h % {dom.BITS}));" if head is not None else ""
    L += [f"  for (int a = (int)lane; a < {size}; a += 32) {{",
          f"    if ({alive}) {{ any_ = true; {set_bit} }}",
          "  }",
          "  bool anyall_ = simd_any(any_);"]
    if head is not None:
        L.append(f"  for (int q = 0; q < {width}; q++) acc_[q] = pdl_or_l(acc_[q]);")
        L.append(f"  if (lane == Lr_) {{ cbad = bad_ || !anyall_; for (int q = 0; q < {width}; q++) cp[q] = acc_[q]; }}")
    else:
        L.append("  if (lane == Lr_) cbad = bad_ || !anyall_;")
    L.append("}")
    return [ind + x for x in L], width
