/*  fastfd: an incremental finite-domain constraint store in C behind library(fastfd), a
    clpfd-compatible front end for SWI-Prolog.

    The store
      Variables have domains: a bitset when at most BITMAX values wide, else bounds with an
      optional list of intervals (holes). Constraints are propagators woken by domain events
      (any change, bounds change, fixed) from two queues (cheap ones first). Every change is
      recorded on a trail; the store is a stack of levels, each a trail position.

    Synchronisation with Prolog
      Prolog keeps the number of levels it believes in (the depth) in a backtrackable global
      variable and passes it to every call. A call first pops the store back to that depth
      (undoing what Prolog has backtracked over), then pushes a new level for its changes,
      and returns the new depth with the variables it fixed (Key-Value pairs), which Prolog
      binds. Labeling is a nondeterministic predicate whose search levels sit above the depth
      at the call; on backtracking into it the store is popped to its last solution and the
      search continues.

    Keys: a variable is known to Prolog by Key = Gen << 32 | Index; Gen (unique per created
    variable) detects keys copied out of their branch (findall/3, copy_term/2).

    Propagators
      linear  sum a_i x_i <= c, = c (bounds; domain consistent when binary), != c
      reified B <=> (linear comparison), B <=> (X in Set)
      functional  X*Y, X//Y, X div Y, X mod Y, X rem Y, min, max, X^Y, abs(X) = Z:
              domain consistent when the domains are small, bounds reasoning otherwise
      all_different (forward checking), all_distinct (Regin: domain consistent),
      tuples_in (compact table), element/3, global_cardinality, circuit (no subtours),
      cumulative (time tables)
    Search: depth first over the label variables (leftmost, ff, ffc, min, max, dom/wdeg;
    up/down; step, enum, bisect), and branch and bound for an objective.
*/
#include <SWI-Prolog.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>

typedef int64_t i64;
typedef uint64_t u64;
typedef __int128 i128;

#define INF ((i64)1 << 60)          /* inf / sup */
#define BITMAX ((i64)1 << 16)       /* bitset domains up to this width */
#define VCAP ((i64)1 << 24)         /* variables (reserved address space) */
#define CCAP ((i64)1 << 24)         /* constraints */
#define SMALLPAIRS 4096             /* functional constraints: domain consistency below */
#define ABLK ((i64)1 << 20)

enum { W_DOM = 0, W_BND = 1, W_FIX = 2 };

typedef struct { int con, req; } Watch;

typedef struct {
    i64 min, max, size;             /* trailed */
    i64 stamp;                      /* trailed: level id of the last save */
    u64 *bits; i64 off;             /* bitset mode (trailed when set) */
    i64 *iv; i64 niv;               /* interval mode with holes: pairs (trailed) */
    Watch *w; i64 nw, capw;         /* nw trailed */
    i64 gen;
} Var;

enum { C_LE, C_EQ, C_NE, C_REIF, C_FUN, C_ALLDIFF, C_DISTINCT, C_TABLE, C_ELEMENT, C_GCC,
       C_CIRCUIT, C_CUMUL };
enum { R_LE, R_EQ, R_NE, R_IN };
enum { F_TIMES, F_DIV, F_FDIV, F_MOD, F_REM, F_MIN, F_MAX, F_POW, F_ABS };

typedef struct {
    int type, n, prio, idem;
    int sub;                        /* reified / functional kind */
    int *x;
    i64 *a, *na;                    /* coefficients (and negated, reified) */
    i64 c;
    int b;                          /* reified: the 0/1 variable */
    void *p;                        /* propagator data */
    i64 *pi; i64 npi;               /* integer data */
    u64 weight;
    int inq;
    i64 dead;                       /* trailed */
} Con;

typedef struct {
    int k, ntuples, nwords;
    i64 *vmin, *vmax;
    u64 **sup;
    u64 hash; i64 *flat; i64 nflat;
} Table;

typedef struct { u64 *addr; u64 old; } TE;

typedef struct {
    Var *v; i64 nv;
    Con *c; i64 nc;
    TE *tr; i64 ntr, captr;
    i64 *lvt, *lvid; i64 nlv, caplv, next_id, cur_id;
    int *q[2]; i64 qh[2], qn[2], qcap;
    int *fix; i64 nfix, capfix;
    char **blk; i64 *blksz; i64 nblk, capblk; u64 atop;
    Table **tab; i64 ntab, captab;
    i64 gen, nchg;
    int cur;
    i64 *ivb; i64 capivb;           /* scratch for domain operations */
    i64 *sc[6]; i64 capsc[6];       /* scratch for propagators */
    long long nodes, fails, props;
} Store;

static __thread Store *ST;

/* ========================================================================= memory */
static void *xrealloc(void *p, size_t n) {
    void *q = realloc(p, n ? n : 1);
    if (!q) abort();
    return q;
}

static i64 *scratch(Store *s, int k, i64 n) {
    if (n > s->capsc[k]) {
        s->capsc[k] = n > 2 * s->capsc[k] ? n : 2 * s->capsc[k];
        s->sc[k] = xrealloc(s->sc[k], s->capsc[k] * sizeof(i64));
    }
    return s->sc[k];
}

static inline void trail(Store *s, void *addr) {
    if (s->ntr == s->captr) {
        s->captr = s->captr ? 2 * s->captr : 1 << 16;
        s->tr = xrealloc(s->tr, s->captr * sizeof(TE));
    }
    s->tr[s->ntr].addr = addr;
    s->tr[s->ntr].old = *(u64 *)addr;
    s->ntr++;
}

static inline void tset(Store *s, i64 *addr, i64 val) {
    if (*addr != val) { trail(s, addr); *addr = val; }
}

/* the arena: memory whose top is trailed, so popping a level frees what it allocated */
static void *aalloc(Store *s, size_t n) {
    n = (n + 15) & ~(size_t)15;
    if (!n) n = 16;
    i64 b = (i64)(s->atop >> 40), off = (i64)(s->atop & 0xffffffffffULL);
    if (off + (i64)n <= s->blksz[b]) {
        trail(s, &s->atop);
        s->atop += n;
        return s->blk[b] + off;
    }
    b++;
    while (b < s->nblk && s->blksz[b] < (i64)n) b++;
    if (b >= s->nblk) {
        if (s->nblk == s->capblk) {
            s->capblk *= 2;
            s->blk = xrealloc(s->blk, s->capblk * sizeof(char *));
            s->blksz = xrealloc(s->blksz, s->capblk * sizeof(i64));
        }
        i64 sz = (i64)n > ABLK ? (i64)n : ABLK;
        s->blk[s->nblk] = xrealloc(NULL, sz);
        s->blksz[s->nblk] = sz;
        b = s->nblk++;
    }
    trail(s, &s->atop);
    s->atop = ((u64)b << 40) | n;
    return s->blk[b];
}

static Store *store(void) {
    if (ST) return ST;
    Store *s = calloc(1, sizeof(Store));
    s->v = mmap(NULL, VCAP * sizeof(Var), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_NORESERVE, -1, 0);
    s->c = mmap(NULL, CCAP * sizeof(Con), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_NORESERVE, -1, 0);
    if (s->v == MAP_FAILED || s->c == MAP_FAILED) abort();
    s->capblk = 16;
    s->blk = xrealloc(NULL, s->capblk * sizeof(char *));
    s->blksz = xrealloc(NULL, s->capblk * sizeof(i64));
    s->blk[0] = xrealloc(NULL, ABLK);
    s->blksz[0] = ABLK;
    s->nblk = 1;
    s->cur = -1;
    s->qcap = 1024;
    s->q[0] = xrealloc(NULL, s->qcap * sizeof(int));
    s->q[1] = xrealloc(NULL, s->qcap * sizeof(int));
    ST = s;
    return s;
}

/* ========================================================================= levels */
static void qclear(Store *s) {
    for (int k = 0; k < 2; k++) {
        while (s->qn[k]) {
            s->c[s->q[k][s->qh[k]]].inq = 0;
            s->qh[k] = (s->qh[k] + 1) % s->qcap;
            s->qn[k]--;
        }
        s->qh[k] = 0;
    }
}

static void push_level(Store *s) {
    if (s->nlv == s->caplv) {
        s->caplv = s->caplv ? 2 * s->caplv : 1024;
        s->lvt = xrealloc(s->lvt, s->caplv * sizeof(i64));
        s->lvid = xrealloc(s->lvid, s->caplv * sizeof(i64));
    }
    s->lvt[s->nlv] = s->ntr;
    s->lvid[s->nlv] = ++s->next_id;
    s->nlv++;
    s->cur_id = s->next_id;
}

static void pop_to(Store *s, i64 d) {
    qclear(s);
    if (d < 0) d = 0;
    while (s->nlv > d) {
        s->nlv--;
        i64 to = s->lvt[s->nlv];
        while (s->ntr > to) {
            s->ntr--;
            *s->tr[s->ntr].addr = s->tr[s->ntr].old;
        }
    }
    s->cur_id = s->nlv ? s->lvid[s->nlv - 1] : 0;
}

/* ========================================================================= domains */
static inline i64 mn(i64 a, i64 b) { return a < b ? a : b; }
static inline i64 mx(i64 a, i64 b) { return a > b ? a : b; }

static inline int fixed(Var *v) { return v->size == 1; }

static i64 iv_find(Var *v, i64 x) {          /* first interval with hi >= x */
    i64 lo = 0, hi = v->niv;
    while (lo < hi) {
        i64 m = (lo + hi) / 2;
        if (v->iv[2 * m + 1] < x) lo = m + 1; else hi = m;
    }
    return lo;
}

static inline int has(Var *v, i64 x) {
    if (x < v->min || x > v->max) return 0;
    if (v->bits) { i64 i = x - v->off; return (v->bits[i >> 6] >> (i & 63)) & 1; }
    if (v->iv) { i64 k = iv_find(v, x); return k < v->niv && v->iv[2 * k] <= x; }
    return 1;
}

/* least value >= x, or max + 1 */
static i64 next_ge(Var *v, i64 x) {
    if (x < v->min) x = v->min;
    if (x > v->max) return v->max + 1;
    if (v->bits) {
        i64 i = x - v->off, last = v->max - v->off, wi = i >> 6;
        u64 w = v->bits[wi] & (~0ULL << (i & 63));
        for (;;) {
            if (w) {
                i64 r = (wi << 6) + __builtin_ctzll(w);
                return r <= last ? r + v->off : v->max + 1;
            }
            wi++;
            if ((wi << 6) > last) return v->max + 1;
            w = v->bits[wi];
        }
    }
    if (v->iv) {
        i64 k = iv_find(v, x);
        if (k >= v->niv) return v->max + 1;
        return mx(x, v->iv[2 * k]);
    }
    return x;
}

/* greatest value <= x, or min - 1 */
static i64 next_le(Var *v, i64 x) {
    if (x > v->max) x = v->max;
    if (x < v->min) return v->min - 1;
    if (v->bits) {
        i64 i = x - v->off, first = v->min - v->off, wi = i >> 6;
        u64 w = v->bits[wi] & (~0ULL >> (63 - (i & 63)));
        for (;;) {
            if (w) {
                i64 r = (wi << 6) + 63 - __builtin_clzll(w);
                return r >= first ? r + v->off : v->min - 1;
            }
            if (wi == 0 || (wi << 6) - 1 < first) return v->min - 1;
            wi--;
            w = v->bits[wi];
        }
    }
    if (v->iv) {
        i64 k = iv_find(v, x);                 /* hi >= x */
        if (k < v->niv && v->iv[2 * k] <= x) return x;
        return k > 0 ? v->iv[2 * k - 1] : v->min - 1;
    }
    return x;
}

/* the number of values in [lo, hi] */
static i64 count_in(Var *v, i64 lo, i64 hi) {
    lo = mx(lo, v->min); hi = mn(hi, v->max);
    if (lo > hi) return 0;
    if (v->bits) {
        i64 a = lo - v->off, b = hi - v->off, wa = a >> 6, wb = b >> 6, n = 0;
        for (i64 w = wa; w <= wb; w++) {
            u64 m = v->bits[w];
            if (w == wa) m &= ~0ULL << (a & 63);
            if (w == wb) m &= ~0ULL >> (63 - (b & 63));
            n += __builtin_popcountll(m);
        }
        return n;
    }
    if (v->iv) {
        i64 n = 0;
        for (i64 k = iv_find(v, lo); k < v->niv && v->iv[2 * k] <= hi; k++)
            n += mn(hi, v->iv[2 * k + 1]) - mx(lo, v->iv[2 * k]) + 1;
        return n;
    }
    return hi - lo + 1;
}

static void enqueue(Store *s, int ci) {
    Con *c = &s->c[ci];
    if (c->inq || c->dead) return;
    if (ci == s->cur && c->idem) return;
    c->inq = 1;
    int k = c->prio;
    if (s->qn[k] == s->qcap) {                 /* grow (unwrapping both queues) */
        i64 nc = 2 * s->qcap;
        for (int j = 0; j < 2; j++) {
            int *nq = xrealloc(NULL, nc * sizeof(int));
            for (i64 i = 0; i < s->qn[j]; i++) nq[i] = s->q[j][(s->qh[j] + i) % s->qcap];
            free(s->q[j]);
            s->q[j] = nq;
            s->qh[j] = 0;
        }
        s->qcap = nc;
    }
    s->q[k][(s->qh[k] + s->qn[k]) % s->qcap] = ci;
    s->qn[k]++;
}

static void wake(Store *s, int vi, int ev) {
    Var *v = &s->v[vi];
    s->nchg++;
    if (ev == W_FIX) {
        if (s->nfix == s->capfix) {
            s->capfix = s->capfix ? 2 * s->capfix : 1024;
            s->fix = xrealloc(s->fix, s->capfix * sizeof(int));
        }
        trail(s, &s->nfix);
        s->fix[s->nfix++] = vi;
    }
    for (i64 k = 0; k < v->nw; k++)
        if (v->w[k].req <= ev) enqueue(s, v->w[k].con);
}

static inline void save(Store *s, Var *v) {
    if (v->stamp == s->cur_id) return;
    trail(s, &v->min); trail(s, &v->max); trail(s, &v->size); trail(s, &v->stamp);
    v->stamp = s->cur_id;
}

static void notify(Store *s, int vi, i64 omin, i64 omax, i64 osize) {
    Var *v = &s->v[vi];
    if (v->size == osize) return;
    wake(s, vi, v->size == 1 ? W_FIX : (v->min != omin || v->max != omax) ? W_BND : W_DOM);
}

/* bitset mode once the width allows (the var is saved) */
static void maybe_bits(Store *s, Var *v) {
    if (v->bits) return;
    i64 width = v->max - v->min + 1;
    if (width > BITMAX) return;
    i64 nw = (width + 63) / 64;
    u64 *b = aalloc(s, nw * sizeof(u64));
    memset(b, 0, nw * sizeof(u64));
    if (v->iv) {
        for (i64 k = 0; k < v->niv; k++)
            for (i64 x = v->iv[2 * k]; x <= v->iv[2 * k + 1]; x++) { i64 i = x - v->min; b[i >> 6] |= 1ULL << (i & 63); }
    } else {
        for (i64 i = 0; i < width; i++) b[i >> 6] |= 1ULL << (i & 63);
    }
    trail(s, &v->bits); trail(s, &v->off); trail(s, &v->iv); trail(s, &v->niv);
    v->bits = b; v->off = v->min; v->iv = NULL; v->niv = 0;
}

/* interval mode: the domain becomes the list (n >= 1 nonempty sorted disjoint pairs) */
static void iv_set(Store *s, Var *v, const i64 *l, i64 n) {
    i64 size = 0;
    for (i64 k = 0; k < n; k++) size += l[2 * k + 1] - l[2 * k] + 1;
    v->min = l[0]; v->max = l[2 * n - 1]; v->size = size;
    trail(s, &v->iv); trail(s, &v->niv);
    if (n == 1) { v->iv = NULL; v->niv = 0; }
    else {
        i64 *c = aalloc(s, 2 * n * sizeof(i64));
        memcpy(c, l, 2 * n * sizeof(i64));
        v->iv = c; v->niv = n;
    }
    maybe_bits(s, v);
}

static i64 *ivbuf(Store *s, i64 n) {
    if (n > s->capivb) { s->capivb = 2 * n + 16; s->ivb = xrealloc(s->ivb, s->capivb * sizeof(i64)); }
    return s->ivb;
}

/* the current domain as intervals (interval mode or plain bounds) */
static const i64 *cur_ivs(Var *v, i64 *n, i64 tmp[2]) {
    if (v->iv) { *n = v->niv; return v->iv; }
    tmp[0] = v->min; tmp[1] = v->max; *n = 1;
    return tmp;
}

static int d_setmin(Store *s, int vi, i64 lo) {
    Var *v = &s->v[vi];
    if (lo <= v->min) return 1;
    if (lo > v->max) return 0;
    i64 om = v->min, oM = v->max, os = v->size;
    save(s, v);
    if (v->bits) {
        i64 nm = next_ge(v, lo);
        v->size -= count_in(v, v->min, nm - 1);
        v->min = nm;
    } else if (v->iv) {
        i64 k = iv_find(v, lo), n = v->niv - k, *l = ivbuf(s, 2 * n);
        memcpy(l, v->iv + 2 * k, 2 * n * sizeof(i64));
        if (l[0] < lo) l[0] = lo;
        iv_set(s, v, l, n);
    } else {
        v->size -= lo - v->min;
        v->min = lo;
        maybe_bits(s, v);
    }
    notify(s, vi, om, oM, os);
    return 1;
}

static int d_setmax(Store *s, int vi, i64 hi) {
    Var *v = &s->v[vi];
    if (hi >= v->max) return 1;
    if (hi < v->min) return 0;
    i64 om = v->min, oM = v->max, os = v->size;
    save(s, v);
    if (v->bits) {
        i64 nM = next_le(v, hi);
        v->size -= count_in(v, nM + 1, v->max);
        v->max = nM;
    } else if (v->iv) {
        i64 k = iv_find(v, hi);               /* intervals 0..k, the k-th cut at hi */
        i64 n = (k < v->niv && v->iv[2 * k] <= hi) ? k + 1 : k;
        i64 *l = ivbuf(s, 2 * n);
        memcpy(l, v->iv, 2 * n * sizeof(i64));
        if (l[2 * n - 1] > hi) l[2 * n - 1] = hi;
        iv_set(s, v, l, n);
    } else {
        v->size -= v->max - hi;
        v->max = hi;
        maybe_bits(s, v);
    }
    notify(s, vi, om, oM, os);
    return 1;
}

/* remove the values in [lo, hi] */
static int d_exclude(Store *s, int vi, i64 lo, i64 hi) {
    Var *v = &s->v[vi];
    lo = mx(lo, v->min); hi = mn(hi, v->max);
    if (lo > hi) return 1;
    if (lo == v->min) return hi == v->max ? 0 : d_setmin(s, vi, hi + 1);
    if (hi == v->max) return d_setmax(s, vi, lo - 1);
    i64 om = v->min, oM = v->max, os = v->size;
    if (v->bits) {
        i64 cnt = count_in(v, lo, hi);
        if (!cnt) return 1;
        save(s, v);
        i64 a = lo - v->off, b = hi - v->off;
        for (i64 w = a >> 6; w <= b >> 6; w++) {
            u64 m = ~0ULL;
            if (w == a >> 6) m &= ~0ULL << (a & 63);
            if (w == b >> 6) m &= ~0ULL >> (63 - (b & 63));
            if (v->bits[w] & m) { trail(s, &v->bits[w]); v->bits[w] &= ~m; }
        }
        v->size -= cnt;
    } else {
        if (!count_in(v, lo, hi)) return 1;
        save(s, v);
        i64 n, tmp[2];
        const i64 *l = cur_ivs(v, &n, tmp);
        i64 *o = ivbuf(s, 2 * n + 2), m = 0;
        for (i64 k = 0; k < n; k++) {
            i64 a = l[2 * k], b = l[2 * k + 1];
            if (b < lo || a > hi) { o[2 * m] = a; o[2 * m + 1] = b; m++; continue; }
            if (a < lo) { o[2 * m] = a; o[2 * m + 1] = lo - 1; m++; }
            if (b > hi) { o[2 * m] = hi + 1; o[2 * m + 1] = b; m++; }
        }
        iv_set(s, v, o, m);
    }
    notify(s, vi, om, oM, os);
    return 1;
}

static inline int d_remove(Store *s, int vi, i64 x) {
    Var *v = &s->v[vi];
    if (!has(v, x)) return 1;
    if (v->size == 1) return 0;
    return d_exclude(s, vi, x, x);
}

static int d_assign(Store *s, int vi, i64 x) {
    Var *v = &s->v[vi];
    if (!has(v, x)) return 0;
    if (v->size == 1) return 1;
    i64 om = v->min, oM = v->max, os = v->size;
    save(s, v);
    v->min = v->max = x;
    v->size = 1;
    notify(s, vi, om, oM, os);
    return 1;
}

/* intersect with a list of n intervals (sorted, disjoint) */
static int d_restrict(Store *s, int vi, const i64 *l, i64 n) {
    if (n == 0) return 0;
    if (!d_setmin(s, vi, l[0]) || !d_setmax(s, vi, l[2 * n - 1])) return 0;
    for (i64 k = 0; k + 1 < n; k++)
        if (l[2 * k + 1] + 1 <= l[2 * k + 2] - 1 && !d_exclude(s, vi, l[2 * k + 1] + 1, l[2 * k + 2] - 1)) return 0;
    return 1;
}

/* remove the values of a list of intervals */
static int d_exclude_list(Store *s, int vi, const i64 *l, i64 n) {
    for (i64 k = 0; k < n; k++) if (!d_exclude(s, vi, l[2 * k], l[2 * k + 1])) return 0;
    return 1;
}

/* intersect the domain of a with that of b */
static int d_restrict_var(Store *s, int a, int b) {
    if (!d_setmin(s, a, s->v[b].min) || !d_setmax(s, a, s->v[b].max)) return 0;
    Var *va = &s->v[a], *vb = &s->v[b];
    if (!vb->bits && !vb->iv) return 1;
    if (va->size > 4 * BITMAX && !vb->bits) return 1;      /* (large: bounds only) */
    for (i64 x = va->min; x <= va->max; x = next_ge(va, x + 1))
        if (!has(vb, x) && !d_remove(s, a, x)) return 0;
    return 1;
}

/* ========================================================================= variables, constraints */
static int new_var(Store *s, i64 lo, i64 hi) {
    if (s->nv >= VCAP) return -1;
    trail(s, &s->nv);
    i64 i = s->nv++;
    Var *v = &s->v[i];
    Watch *w = v->w; i64 capw = v->capw;
    memset(v, 0, sizeof(Var));
    v->w = w; v->capw = capw;
    v->min = lo; v->max = hi; v->size = hi - lo + 1;
    v->stamp = s->cur_id;
    v->gen = ++s->gen;
    if (hi - lo + 1 <= BITMAX) {               /* (new: nothing to trail) */
        i64 width = hi - lo + 1, nw = (width + 63) / 64;
        u64 *b = aalloc(s, nw * sizeof(u64));
        for (i64 k = 0; k < nw; k++) b[k] = ~0ULL;
        if (width & 63) b[nw - 1] = (1ULL << (width & 63)) - 1;
        v->bits = b; v->off = lo;
    }
    return (int)i;
}

static Con *new_con(Store *s, int type, int n, int prio, int idem) {
    if (s->nc >= CCAP) return NULL;
    trail(s, &s->nc);
    Con *c = &s->c[s->nc++];
    memset(c, 0, sizeof(Con));
    c->type = type; c->n = n; c->prio = prio; c->idem = idem;
    c->x = aalloc(s, (n > 0 ? n : 1) * sizeof(int));
    c->b = -1;
    c->weight = 1;
    return c;
}

static inline int con_index(Store *s, Con *c) { return (int)(c - s->c); }

static void watch(Store *s, int vi, Con *c, int req) {
    Var *v = &s->v[vi];
    if (v->nw == v->capw) {
        v->capw = v->capw ? 2 * v->capw : 4;
        v->w = xrealloc(v->w, v->capw * sizeof(Watch));
    }
    trail(s, &v->nw);
    v->w[v->nw].con = con_index(s, c);
    v->w[v->nw].req = req;
    v->nw++;
}

static inline void kill(Store *s, Con *c) { tset(s, &c->dead, 1); }

/* ========================================================================= arithmetic */
static inline i128 fdiv128(i128 a, i128 b) { i128 q = a / b; if ((a % b != 0) && ((a < 0) != (b < 0))) q--; return q; }
static inline i128 cdiv128(i128 a, i128 b) { return -fdiv128(-a, b); }

static int setmax128(Store *s, int vi, i128 q) {
    Var *v = &s->v[vi];
    if (q >= v->max) return 1;
    if (q < v->min) return 0;
    return d_setmax(s, vi, (i64)q);
}

static int setmin128(Store *s, int vi, i128 q) {
    Var *v = &s->v[vi];
    if (q <= v->min) return 1;
    if (q > v->max) return 0;
    return d_setmin(s, vi, (i64)q);
}

/* ========================================================================= linear */
/* Infinite bounds (+-INF) are not numbers: a sum with an infinite part is infinite, and a
   bound is derived for a variable only from finite parts (else e.g. 2*X <= sup would give
   X a huge finite bound). */

/* sum a_i x_i <= c: one pass is a fixpoint (it moves only the bounds not in the minimum) */
static int lin_le(Store *s, const int *x, const i64 *a, int n, i64 c, Con *self) {
    i128 mins = 0, maxs = 0;
    int ninf = 0, infi = -1, maxinf = 0;
    for (int i = 0; i < n; i++) {
        Var *v = &s->v[x[i]];
        i64 lo = a[i] > 0 ? v->min : v->max, hi = a[i] > 0 ? v->max : v->min;
        if (lo <= -INF || lo >= INF) { ninf++; infi = i; } else mins += (i128)a[i] * lo;
        if (hi <= -INF || hi >= INF) maxinf = 1; else maxs += (i128)a[i] * hi;
    }
    if (ninf == 0 && mins > c) return 0;
    if (!maxinf && maxs <= c) { if (self) kill(s, self); return 1; }
    if (ninf >= 2) return 1;
    for (int i = 0; i < n; i++) {
        if (ninf == 1 && i != infi) continue;
        Var *v = &s->v[x[i]];
        i128 term = ninf ? 0 : (a[i] > 0 ? (i128)a[i] * v->min : (i128)a[i] * v->max);
        i128 room = (i128)c - (mins - term);
        if (a[i] > 0) { if (!setmax128(s, x[i], fdiv128(room, a[i]))) return 0; }
        else { if (!setmin128(s, x[i], cdiv128(room, a[i]))) return 0; }
    }
    return 1;
}

static int lin_ge(Store *s, const int *x, const i64 *a, int n, i64 c) {   /* sum a x >= c */
    i128 mins = 0, maxs = 0;
    int ninf = 0, infi = -1, mininf = 0;
    for (int i = 0; i < n; i++) {
        Var *v = &s->v[x[i]];
        i64 lo = a[i] > 0 ? v->min : v->max, hi = a[i] > 0 ? v->max : v->min;
        if (hi <= -INF || hi >= INF) { ninf++; infi = i; } else maxs += (i128)a[i] * hi;
        if (lo <= -INF || lo >= INF) mininf = 1; else mins += (i128)a[i] * lo;
    }
    if (ninf == 0 && maxs < c) return 0;
    if (!mininf && mins >= c) return 1;
    if (ninf >= 2) return 1;
    for (int i = 0; i < n; i++) {
        if (ninf == 1 && i != infi) continue;
        Var *v = &s->v[x[i]];
        i128 term = ninf ? 0 : (a[i] > 0 ? (i128)a[i] * v->max : (i128)a[i] * v->min);
        i128 room = (i128)c - (maxs - term);       /* a x >= room */
        if (a[i] > 0) { if (!setmin128(s, x[i], cdiv128(room, a[i]))) return 0; }
        else { if (!setmax128(s, x[i], fdiv128(room, a[i]))) return 0; }
    }
    return 1;
}

static int lin_eq(Store *s, const int *x, const i64 *a, int n, i64 c, Con *self) {
    for (;;) {
        i64 before = s->nchg;
        if (!lin_le(s, x, a, n, c, NULL) || !lin_ge(s, x, a, n, c)) return 0;
        if (s->nchg == before) break;
    }
    if (n == 2) {                                 /* binary: domain consistency */
        Var *u = &s->v[x[0]], *w = &s->v[x[1]];
        if (u->size <= 4096 && w->size <= 4096 && (u->size > 1 || w->size > 1)) {
            for (int side = 0; side < 2; side++) {
                int p = x[side], q = x[1 - side];
                i64 ap = a[side], aq = a[1 - side];
                Var *vp = &s->v[p];
                for (i64 val = vp->min; val <= vp->max; val = next_ge(vp, val + 1)) {
                    i128 r = (i128)c - (i128)ap * val;
                    int ok = (r % aq == 0) && r / aq >= -INF && r / aq <= INF && has(&s->v[q], (i64)(r / aq));
                    if (!ok) { if (!d_remove(s, p, val)) return 0; vp = &s->v[p]; }
                }
            }
        }
    }
    int all = 1;
    for (int i = 0; i < n && all; i++) all = fixed(&s->v[x[i]]);
    if (all && self) kill(s, self);
    return 1;
}

static int lin_ne(Store *s, const int *x, const i64 *a, int n, i64 c, Con *self) {
    int fi = -1;
    i128 sum = 0;
    for (int i = 0; i < n; i++) {
        Var *v = &s->v[x[i]];
        if (fixed(v)) sum += (i128)a[i] * v->min;
        else if (fi < 0) fi = i;
        else return 1;                            /* two free */
    }
    if (self) kill(s, self);
    if (fi < 0) return sum != c;
    i128 r = (i128)c - sum;
    if (r % a[fi] != 0) return 1;
    i128 val = r / a[fi];
    if (val < -INF || val > INF) return 1;
    return d_remove(s, x[fi], (i64)val);
}

/* entailment of a linear comparison: 1 true, 0 false, -1 unknown */
static int lin_entailed(Store *s, int sub, const int *x, const i64 *a, int n, i64 c) {
    i128 mins = 0, maxs = 0;
    int mininf = 0, maxinf = 0;
    for (int i = 0; i < n; i++) {
        Var *v = &s->v[x[i]];
        i64 lo = a[i] > 0 ? v->min : v->max, hi = a[i] > 0 ? v->max : v->min;
        if (lo <= -INF || lo >= INF) mininf = 1; else mins += (i128)a[i] * lo;
        if (hi <= -INF || hi >= INF) maxinf = 1; else maxs += (i128)a[i] * hi;
    }
    if (sub == R_LE) return (!maxinf && maxs <= c) ? 1 : (!mininf && mins > c) ? 0 : -1;
    int eq;
    if ((!mininf && mins > c) || (!maxinf && maxs < c)) eq = 0;
    else if (!mininf && !maxinf && mins == maxs) eq = 1;
    else if (n == 1) eq = ((i128)c % a[0] != 0 || !has(&s->v[x[0]], (i64)((i128)c / a[0]))) ? 0 : -1;
    else eq = -1;
    if (sub == R_EQ) return eq;
    return eq < 0 ? -1 : !eq;
}

/* ========================================================================= reification */
static int in_entailed(Var *v, const i64 *l, i64 n) {
    i64 cnt = 0;
    for (i64 k = 0; k < n; k++) cnt += count_in(v, l[2 * k], l[2 * k + 1]);
    return cnt == v->size ? 1 : cnt == 0 ? 0 : -1;
}

static int prop_reif(Store *s, Con *c) {
    Var *b = &s->v[c->b];
    int val;
    if (fixed(b)) val = (int)b->min;
    else {
        int e = c->sub == R_IN ? in_entailed(&s->v[c->x[0]], c->pi, c->npi)
                               : lin_entailed(s, c->sub, c->x, c->a, c->n, c->c);
        if (e < 0) return 1;
        if (!d_assign(s, c->b, e)) return 0;
        kill(s, c);
        return 1;
    }
    switch (c->sub) {
    case R_LE:
        if (val) return lin_le(s, c->x, c->a, c->n, c->c, c);
        return lin_le(s, c->x, c->na, c->n, -c->c - 1, c);
    case R_EQ:
        return val ? lin_eq(s, c->x, c->a, c->n, c->c, c) : lin_ne(s, c->x, c->a, c->n, c->c, c);
    case R_NE:
        return val ? lin_ne(s, c->x, c->a, c->n, c->c, c) : lin_eq(s, c->x, c->a, c->n, c->c, c);
    default:
        kill(s, c);
        return val ? d_restrict(s, c->x[0], c->pi, c->npi) : d_exclude_list(s, c->x[0], c->pi, c->npi);
    }
}

/* ========================================================================= functional */
static int fpow(i64 x, i64 y, i64 *r) {
    if (y < 0) {
        if (x == 1) { *r = 1; return 1; }
        if (x == -1) { *r = (y & 1) ? -1 : 1; return 1; }
        return 0;
    }
    if (x == 0) { *r = y == 0; return 1; }
    if (x == 1) { *r = 1; return 1; }
    if (x == -1) { *r = (y & 1) ? -1 : 1; return 1; }
    i128 acc = 1;
    for (i64 k = 0; k < y; k++) {
        acc *= x;
        if (acc > INF || acc < -INF) return 0;
    }
    *r = (i64)acc;
    return 1;
}

static inline i64 floordiv(i64 a, i64 b) { i64 q = a / b; if ((a % b != 0) && ((a < 0) != (b < 0))) q--; return q; }

static int fapply(int op, i64 x, i64 y, i64 *r) {
    i128 t;
    switch (op) {
    case F_TIMES: t = (i128)x * y; if (t > INF || t < -INF) return 0; *r = (i64)t; return 1;
    case F_DIV: if (!y) return 0; *r = x / y; return 1;
    case F_FDIV: if (!y) return 0; *r = floordiv(x, y); return 1;
    case F_MOD: if (!y) return 0; *r = x - floordiv(x, y) * y; return 1;
    case F_REM: if (!y) return 0; *r = x % y; return 1;
    case F_MIN: *r = mn(x, y); return 1;
    case F_MAX: *r = mx(x, y); return 1;
    case F_POW: return fpow(x, y, r);
    default: *r = x < 0 ? -x : x; return 1;
    }
}

static int cmp_i64(const void *p, const void *q) {
    i64 a = *(const i64 *)p, b = *(const i64 *)q;
    return a < b ? -1 : a > b;
}

/* sorted values -> intervals (in place into l) */
static i64 to_intervals(const i64 *vals, i64 m, i64 *l) {
    i64 n = 0;
    for (i64 i = 0; i < m; i++) {
        if (n && vals[i] <= l[2 * n - 1] + 1) { if (vals[i] > l[2 * n - 1]) l[2 * n - 1] = vals[i]; continue; }
        l[2 * n] = vals[i]; l[2 * n + 1] = vals[i]; n++;
    }
    return n;
}

/* domain consistency by enumeration (small domains) */
static int fun_gac(Store *s, Con *c) {
    int op = c->sub, xi = c->x[0], yi = c->x[1], zi = c->x[2];
    int same = xi == yi || op == F_ABS;
    Var *vx = &s->v[xi], *vy = &s->v[yi];
    i64 nx = vx->size, ny = same ? 1 : vy->size;
    i64 *xs = scratch(s, 0, nx), *ys = scratch(s, 1, ny), *sx = scratch(s, 2, nx), *sy = scratch(s, 3, ny);
    i64 *img = scratch(s, 4, nx * ny);
    i64 k = 0, m = 0;
    for (i64 v = vx->min; v <= vx->max; v = next_ge(vx, v + 1)) xs[k++] = v;
    if (!same) { k = 0; for (i64 v = vy->min; v <= vy->max; v = next_ge(vy, v + 1)) ys[k++] = v; }
    memset(sx, 0, nx * sizeof(i64)); memset(sy, 0, ny * sizeof(i64));
    Var *vz = &s->v[zi];
    int anyz = 0;                                    /* (partial: y = 0 allows every z) */
    for (i64 i = 0; i < nx; i++)
        for (i64 j = 0; j < ny; j++) {
            i64 r, y = same ? xs[i] : ys[j];
            if (c->c && y == 0) { sx[i] = 1; sy[j] = 1; anyz = 1; continue; }
            if (!fapply(op, xs[i], y, &r) || !has(vz, r)) continue;
            sx[i] = 1; sy[j] = 1;
            img[m++] = r;
        }
    if (!m && !anyz) return 0;
    for (i64 i = 0; i < nx; i++) if (!sx[i] && !d_remove(s, xi, xs[i])) return 0;
    if (!same) for (i64 j = 0; j < ny; j++) if (!sy[j] && !d_remove(s, yi, ys[j])) return 0;
    if (!anyz) {
        qsort(img, m, sizeof(i64), cmp_i64);
        i64 *l = scratch(s, 5, 2 * m);
        i64 n = to_intervals(img, m, l);
        if (!d_restrict(s, zi, l, n)) return 0;
    }
    return 1;                                        /* (not killed: z may be x or y) */
}

/* hull of f over the corners (monotone pieces; y excludes 0 where it divides) */
static void corners(int op, i64 xl, i64 xh, i64 yl, i64 yh, i128 *lo, i128 *hi) {
    i64 xsv[2] = {xl, xh}, ysv[2] = {yl, yh};
    *lo = (i128)INF * 4; *hi = -(i128)INF * 4;
    for (int i = 0; i < 2; i++)
        for (int j = 0; j < 2; j++) {
            i128 r;
            i64 x = xsv[i], y = ysv[j];
            switch (op) {
            case F_TIMES: r = (i128)x * y; break;
            case F_DIV: r = x / y; break;
            default: r = floordiv(x, y); break;
            }
            int xinf = x <= -INF || x >= INF, yinf = y <= -INF || y >= INF;
            if (r != 0 && (xinf || (op == F_TIMES && yinf))) r = r > 0 ? (i128)INF : -(i128)INF;
            if (r < *lo) *lo = r;
            if (r > *hi) *hi = r;
        }
}

static int fun_bounds(Store *s, Con *c) {
    int op = c->sub, xi = c->x[0], yi = c->x[1], zi = c->x[2];
    Var *vx = &s->v[xi], *vy = &s->v[yi], *vz;
    i64 xl = vx->min, xh = vx->max, yl = vy->min, yh = vy->max;
    switch (op) {
    case F_TIMES: {
        if (xi == yi) {                           /* square */
            i128 a = (i128)xl * xl, b = (i128)xh * xh;
            i128 lo = (xl <= 0 && xh >= 0) ? 0 : (a < b ? a : b), hi = a > b ? a : b;
            if (!setmin128(s, zi, lo) || !setmax128(s, zi, hi)) return 0;
            vz = &s->v[zi];
            if (vz->max >= INF) break;
            i64 r = 0;
            while ((i128)(r + 1) * (r + 1) <= vz->max) r++;
            if (!d_setmin(s, xi, -r) || !d_setmax(s, xi, r)) return 0;
            vz = &s->v[zi];
            i64 q = 0;
            while ((i128)q * q < vz->min) q++;
            if (q > 0 && !d_exclude(s, xi, -(q - 1), q - 1)) return 0;
            break;
        }
        i128 lo, hi;
        corners(F_TIMES, xl, xh, yl, yh, &lo, &hi);
        if (!setmin128(s, zi, lo) || !setmax128(s, zi, hi)) return 0;
        for (int side = 0; side < 2; side++) {    /* x in z / y when y excludes 0 */
            int p = side ? yi : xi, q = side ? xi : yi;
            Var *vq = &s->v[q];
            vz = &s->v[zi];
            if (vz->min <= -INF || vz->max >= INF) continue;
            if (vq->min > 0 || vq->max < 0) {
                i64 zv[2] = {vz->min, vz->max}, qv[2] = {vq->min, vq->max};
                i128 l = (i128)INF * 4, h = -(i128)INF * 4;
                for (int i = 0; i < 2; i++)
                    for (int j = 0; j < 2; j++) {
                        i128 cl = cdiv128(zv[i], qv[j]), fl = fdiv128(zv[i], qv[j]);
                        if (cl < l) l = cl;
                        if (fl > h) h = fl;
                    }
                if (!setmin128(s, p, l) || !setmax128(s, p, h)) return 0;
            } else if (vz->min > 0 || vz->max < 0) {               /* z != 0: x, y != 0 */
                if (!d_remove(s, p, 0) || !d_remove(s, q, 0)) return 0;
                vz = &s->v[zi];
                i64 bz = mx(vz->max, -vz->min);
                if (!d_setmin(s, p, -bz) || !d_setmax(s, p, bz)) return 0;
            }
        }
        break;
    }
    case F_DIV: case F_FDIV: {
        if (!d_remove(s, yi, 0)) return 0;
        vy = &s->v[yi]; yl = vy->min; yh = vy->max;
        i128 lo = (i128)INF * 4, hi = -(i128)INF * 4, l, h;
        if (yl < 0) { corners(op, xl, xh, yl, mn(yh, -1), &l, &h); if (l < lo) lo = l; if (h > hi) hi = h; }
        if (yh > 0) { corners(op, xl, xh, mx(yl, 1), yh, &l, &h); if (l < lo) lo = l; if (h > hi) hi = h; }
        if (!setmin128(s, zi, lo) || !setmax128(s, zi, hi)) return 0;
        vy = &s->v[yi]; vz = &s->v[zi];
        if (fixed(vy) && vz->min > -INF && vz->max < INF) {       /* x from z and y */
            i64 y = vy->min, ay = y < 0 ? -y : y;
            i128 zl = vz->min, zh = vz->max, xlo, xhi;
            if (op == F_FDIV) {
                if (y > 0) { xlo = zl * y; xhi = zh * y + y - 1; }
                else { xlo = -(zh * ay + ay - 1); xhi = -zl * ay; }
            } else {
                if (y < 0) { i128 t = -zh; zh = -zl; zl = t; }        /* trunc(x/y) = -trunc(x/|y|) */
                xlo = zl > 0 ? zl * ay : zl * ay - (ay - 1);
                xhi = zh < 0 ? zh * ay : zh * ay + (ay - 1);
            }
            if (!setmin128(s, xi, xlo) || !setmax128(s, xi, xhi)) return 0;
        }
        break;
    }
    case F_MOD: case F_REM: {
        if (!d_remove(s, yi, 0)) return 0;
        vy = &s->v[yi];
        i64 m = mx(vy->max, -vy->min);
        if (m < INF && (!d_setmin(s, zi, -(m - 1)) || !d_setmax(s, zi, m - 1))) return 0;
        vx = &s->v[xi]; vy = &s->v[yi];
        if (op == F_MOD) {
            if (vy->min > 0 && !d_setmin(s, zi, 0)) return 0;
            if (vy->max < 0 && !d_setmax(s, zi, 0)) return 0;
            if (vx->min >= 0 && vy->min > 0 && !d_setmax(s, zi, vx->max)) return 0;
        } else {
            if (vx->min >= 0 && !d_setmin(s, zi, 0)) return 0;
            if (vx->max <= 0 && !d_setmax(s, zi, 0)) return 0;
            i64 ax = mx(vx->max, -vx->min);
            if (!d_setmin(s, zi, -ax) || !d_setmax(s, zi, ax)) return 0;
        }
        break;
    }
    case F_MIN: case F_MAX: {
        int mi = op == F_MIN;
        i64 zl = mi ? mn(xl, yl) : mx(xl, yl), zh = mi ? mn(xh, yh) : mx(xh, yh);
        if (!d_setmin(s, zi, zl) || !d_setmax(s, zi, zh)) return 0;
        vz = &s->v[zi];
        if (mi) {                                   /* x, y >= z.min */
            if (!d_setmin(s, xi, vz->min) || !d_setmin(s, yi, s->v[zi].min)) return 0;
            vx = &s->v[xi]; vy = &s->v[yi]; vz = &s->v[zi];
            if (vy->min > vz->max && !d_setmax(s, xi, vz->max)) return 0;   /* then x = z */
            vx = &s->v[xi]; vz = &s->v[zi];
            if (vx->min > vz->max && !d_setmax(s, yi, vz->max)) return 0;
        } else {
            if (!d_setmax(s, xi, vz->max) || !d_setmax(s, yi, s->v[zi].max)) return 0;
            vx = &s->v[xi]; vy = &s->v[yi]; vz = &s->v[zi];
            if (vy->max < vz->min && !d_setmin(s, xi, vz->min)) return 0;
            vx = &s->v[xi]; vz = &s->v[zi];
            if (vx->max < vz->min && !d_setmin(s, yi, vz->min)) return 0;
        }
        break;
    }
    case F_POW: {
        if (xl >= 0 && yl >= 0) {
            i64 lo, hi;
            if (xl == 0) lo = 0; else if (!fpow(xl, yl, &lo)) lo = INF;
            if (!fpow(xh, yh, &hi)) hi = INF;
            if (hi < 1) hi = 1;
            if (!d_setmin(s, zi, lo) || !d_setmax(s, zi, hi)) return 0;
        }
        break;
    }
    default: {                                       /* abs */
        i64 lo = xl > 0 ? xl : xh < 0 ? -xh : 0, hi = mx(xh, -xl);
        if (!d_setmin(s, zi, lo) || !d_setmax(s, zi, hi)) return 0;
        vz = &s->v[zi];
        if (!d_setmin(s, xi, -vz->max) || !d_setmax(s, xi, s->v[zi].max)) return 0;
        vz = &s->v[zi];
        if (vz->min > 0 && !d_exclude(s, xi, -(vz->min - 1), vz->min - 1)) return 0;
    }
    }
    return 1;
}

static int prop_fun(Store *s, Con *c) {
    int xi = c->x[0], yi = c->x[1], zi = c->x[2];
    for (int it = 0; it < 64; it++) {
        Var *vx = &s->v[xi], *vy = &s->v[yi];
        if (c->c && has(vy, 0)) {                     /* partial (reified): undefined at y = 0 */
            if (fixed(vy)) { kill(s, c); return 1; }
            if (vx->size <= SMALLPAIRS && vy->size <= SMALLPAIRS && vx->size * vy->size <= SMALLPAIRS) return fun_gac(s, c);
            return 1;
        }
        if (fixed(vx) && fixed(vy)) {
            i64 r;
            if (!fapply(c->sub, vx->min, vy->min, &r) || !d_assign(s, zi, r)) return 0;
            kill(s, c);
            return 1;
        }
        int same = xi == yi || c->sub == F_ABS;
        i64 pairs = same ? vx->size : vx->size * vy->size;
        if (vx->size <= SMALLPAIRS && vy->size <= SMALLPAIRS && pairs <= SMALLPAIRS) return fun_gac(s, c);
        i64 before = s->nchg;
        if (!fun_bounds(s, c)) return 0;
        if (s->nchg == before) return 1;
    }
    return 1;
}

/* ========================================================================= all_different */
typedef struct { int *perm; i64 cnt; } AD;

static int prop_alldiff(Store *s, Con *c) {
    AD *d = c->p;
    int n = c->n, again = 1;
    while (again) {
        again = 0;
        for (i64 p = d->cnt; p < n; p++) {
            int vi = c->x[d->perm[p]];
            if (!fixed(&s->v[vi])) continue;
            int t = d->perm[p]; d->perm[p] = d->perm[d->cnt]; d->perm[d->cnt] = t;
            trail(s, &d->cnt);
            d->cnt++;
            i64 val = s->v[vi].min;
            for (i64 q = d->cnt; q < n; q++) if (!d_remove(s, c->x[d->perm[q]], val)) return 0;
            again = 1;
        }
    }
    if (d->cnt == n) kill(s, c);
    return 1;
}

/* ========================================================================= all_distinct (Regin) */
typedef struct { i64 *mate; } DS;

static int prop_distinct(Store *s, Con *c) {
    DS *d = c->p;
    int n = c->n;
    i64 lo = INT64_MAX, hi = INT64_MIN;
    for (int i = 0; i < n; i++) { Var *v = &s->v[c->x[i]]; lo = mn(lo, v->min); hi = mx(hi, v->max); }
    if (n == 0) return 1;
    if ((i128)hi - lo + 1 < n) return 0;          /* pigeonhole */
    i64 m = hi - lo + 1;
    if (m > 4 * BITMAX) {                          /* (wide: forward checking) */
        for (int i = 0; i < n; i++) {
            Var *v = &s->v[c->x[i]];
            if (!fixed(v)) continue;
            for (int j = 0; j < n; j++) if (j != i && !d_remove(s, c->x[j], v->min)) return 0;
        }
        return 1;
    }
    i64 N = n + m;
    i64 *vmate = scratch(s, 0, m);                 /* value -> var */
    i64 *stamp = scratch(s, 1, m);
    for (i64 a = 0; a < m; a++) { vmate[a] = -1; stamp[a] = -1; }
    for (int i = 0; i < n; i++) {                  /* keep the valid part of the old matching */
        i64 val = d->mate[i];
        if (val != INT64_MIN && has(&s->v[c->x[i]], val) && vmate[val - lo] < 0) vmate[val - lo] = i;
        else d->mate[i] = INT64_MIN;
    }
    /* augmenting paths (iterative DFS) */
    i64 *stk = scratch(s, 2, n + 1);
    i64 *cur = scratch(s, 3, n + 1);
    for (int r = 0; r < n; r++) {
        if (d->mate[r] != INT64_MIN) continue;
        i64 sp = 0;
        stk[sp++] = r;
        cur[r] = s->v[c->x[r]].min;
        int found = 0;
        while (sp > 0) {
            i64 i = stk[sp - 1];
            Var *v = &s->v[c->x[i]];
            i64 val = next_ge(v, cur[i]);
            if (val > v->max) { sp--; continue; }
            cur[i] = val + 1;
            i64 a = val - lo;
            if (stamp[a] == r) continue;
            stamp[a] = r;
            if (vmate[a] < 0) {                    /* augment: each stacked var takes the value it explores */
                i64 take = val;
                for (i64 k = sp - 1; k >= 0; k--) {
                    i64 vi = stk[k], prev = d->mate[vi];
                    d->mate[vi] = take;
                    vmate[take - lo] = vi;
                    take = prev;
                }
                found = 1;
                break;
            }
            i64 j = vmate[a];
            stk[sp++] = j;
            cur[j] = s->v[c->x[j]].min;
        }
        if (!found) return 0;
    }
    /* the residual graph: var i -> mate(i); value a -> var j (a in dom j, a != mate j) */
    i64 total = 0;
    for (int j = 0; j < n; j++) total += s->v[c->x[j]].size;
    i64 *offs = scratch(s, 4, m + 1), *fill = scratch(s, 5, m + 1);
    memset(fill, 0, (m + 1) * sizeof(i64));
    for (int j = 0; j < n; j++) {
        Var *v = &s->v[c->x[j]];
        for (i64 val = v->min; val <= v->max; val = next_ge(v, val + 1)) if (val != d->mate[j]) fill[val - lo]++;
    }
    offs[0] = 0;
    for (i64 a = 0; a < m; a++) offs[a + 1] = offs[a] + fill[a];
    i64 *edges = xrealloc(NULL, (total + 1) * sizeof(i64));
    for (i64 a = 0; a < m; a++) fill[a] = offs[a];
    for (int j = 0; j < n; j++) {
        Var *v = &s->v[c->x[j]];
        for (i64 val = v->min; val <= v->max; val = next_ge(v, val + 1)) if (val != d->mate[j]) edges[fill[val - lo]++] = j;
    }
    /* reached from free values: value a free -> its vars -> their mates -> ... */
    char *reach = calloc(m, 1);
    i64 *bfs = xrealloc(NULL, (m + 1) * sizeof(i64));
    i64 bh = 0, bt = 0;
    for (i64 a = 0; a < m; a++) if (vmate[a] < 0 && offs[a + 1] > offs[a]) { reach[a] = 1; bfs[bt++] = a; }
    while (bh < bt) {
        i64 a = bfs[bh++];
        for (i64 e = offs[a]; e < offs[a + 1]; e++) {
            i64 b = d->mate[edges[e]] - lo;
            if (!reach[b]) { reach[b] = 1; bfs[bt++] = b; }
        }
    }
    /* SCCs (iterative Tarjan); nodes: vars 0..n-1, values n..n+m-1 */
    i64 *idx = xrealloc(NULL, N * sizeof(i64)), *low = xrealloc(NULL, N * sizeof(i64));
    i64 *comp = xrealloc(NULL, N * sizeof(i64)), *tst = xrealloc(NULL, N * sizeof(i64));
    i64 *cs = xrealloc(NULL, (N + 1) * sizeof(i64)), *it = xrealloc(NULL, N * sizeof(i64));
    char *onst = calloc(N, 1);
    for (i64 u = 0; u < N; u++) { idx[u] = -1; comp[u] = -1; }
    i64 counter = 0, tsp = 0, ncomp = 0;
    for (i64 root = 0; root < N; root++) {
        if (idx[root] >= 0) continue;
        i64 csp = 0;
        cs[csp++] = root;
        idx[root] = low[root] = counter++;
        tst[tsp++] = root; onst[root] = 1;
        it[root] = 0;
        while (csp > 0) {
            i64 u = cs[csp - 1], w = -1;
            if (u < n) { if (it[u] == 0) { it[u] = 1; w = d->mate[u] - lo + n; } }
            else {
                i64 a = u - n;
                if (offs[a] + it[u] < offs[a + 1]) { w = edges[offs[a] + it[u]]; it[u]++; }
            }
            if (w >= 0) {
                if (idx[w] < 0) {
                    idx[w] = low[w] = counter++;
                    tst[tsp++] = w; onst[w] = 1;
                    it[w] = 0;
                    cs[csp++] = w;
                } else if (onst[w] && idx[w] < low[u]) low[u] = idx[w];
                continue;
            }
            if (low[u] == idx[u]) {
                i64 x;
                do { x = tst[--tsp]; onst[x] = 0; comp[x] = ncomp; } while (x != u);
                ncomp++;
            }
            csp--;
            if (csp > 0) { i64 p = cs[csp - 1]; if (low[u] < low[p]) low[p] = low[u]; }
        }
    }
    int ok = 1, allfixed = 1;
    for (int j = 0; j < n && ok; j++) {
        Var *v = &s->v[c->x[j]];
        i64 mt = d->mate[j];
        for (i64 val = v->min; val <= v->max; val = next_ge(v, val + 1)) {
            if (val == mt) continue;
            i64 a = val - lo;
            if (reach[a] || comp[a + n] == comp[j]) continue;
            if (!d_remove(s, c->x[j], val)) { ok = 0; break; }
            v = &s->v[c->x[j]];
        }
        if (!fixed(&s->v[c->x[j]])) allfixed = 0;
    }
    free(edges); free(reach); free(bfs); free(idx); free(low); free(comp); free(tst); free(cs); free(it); free(onst);
    if (ok && allfixed) kill(s, c);
    return ok;
}

/* ========================================================================= tables */
typedef struct { Table *t; u64 *curr; int *idx; i64 limit; i64 *last; int **res; } CT;

static u64 hash_flat(const i64 *f, i64 n, int k) {
    u64 h = 1469598103934665603ULL ^ (u64)k;
    for (i64 i = 0; i < n; i++) { h ^= (u64)f[i]; h *= 1099511628211ULL; }
    return h;
}

static Table *table_get(Store *s, int k, i64 *flat, i64 nflat, i64 *id) {
    u64 h = hash_flat(flat, nflat, k);
    for (i64 i = 0; i < s->ntab; i++) {
        Table *t = s->tab[i];
        if (t->hash == h && t->k == k && t->nflat == nflat && !memcmp(t->flat, flat, nflat * sizeof(i64))) { *id = i; return t; }
    }
    Table *t = calloc(1, sizeof(Table));
    t->k = k;
    t->ntuples = k ? (int)(nflat / k) : 0;
    t->nwords = (t->ntuples + 63) / 64;
    if (!t->nwords) t->nwords = 1;
    t->vmin = xrealloc(NULL, (k ? k : 1) * sizeof(i64));
    t->vmax = xrealloc(NULL, (k ? k : 1) * sizeof(i64));
    t->sup = xrealloc(NULL, (k ? k : 1) * sizeof(u64 *));
    for (int j = 0; j < k; j++) {
        i64 lo = INT64_MAX, hi = INT64_MIN;
        for (int r = 0; r < t->ntuples; r++) { i64 x = flat[(i64)r * k + j]; lo = mn(lo, x); hi = mx(hi, x); }
        if (!t->ntuples) { lo = 0; hi = -1; }
        if (hi - lo + 1 > BITMAX) { free(t->vmin); free(t->vmax); free(t->sup); free(t); return NULL; }
        t->vmin[j] = lo; t->vmax[j] = hi;
        t->sup[j] = calloc((size_t)((hi - lo + 1 > 0 ? hi - lo + 1 : 1) * t->nwords), sizeof(u64));
        for (int r = 0; r < t->ntuples; r++) {
            i64 x = flat[(i64)r * k + j];
            t->sup[j][(x - lo) * t->nwords + (r >> 6)] |= 1ULL << (r & 63);
        }
    }
    t->hash = h;
    t->flat = xrealloc(NULL, (nflat ? nflat : 1) * sizeof(i64));
    memcpy(t->flat, flat, nflat * sizeof(i64));
    t->nflat = nflat;
    if (s->ntab == s->captab) { s->captab = s->captab ? 2 * s->captab : 16; s->tab = xrealloc(s->tab, s->captab * sizeof(Table *)); }
    *id = s->ntab;
    s->tab[s->ntab++] = t;
    return t;
}

static int prop_table(Store *s, Con *c) {
    CT *ct = c->p;
    Table *t = ct->t;
    int W = t->nwords, k = t->k;
    u64 *mask = (u64 *)scratch(s, 0, W);
    for (int j = 0; j < k; j++) {                    /* update the valid tuples */
        Var *v = &s->v[c->x[j]];
        if (v->size == ct->last[j]) continue;
        for (i64 p = 0; p < ct->limit; p++) mask[ct->idx[p]] = 0;
        i64 lo = mx(v->min, t->vmin[j]), hi = mn(v->max, t->vmax[j]);
        for (i64 x = next_ge(v, lo); x <= hi; x = next_ge(v, x + 1)) {
            u64 *sp = t->sup[j] + (x - t->vmin[j]) * W;
            for (i64 p = 0; p < ct->limit; p++) { int w = ct->idx[p]; mask[w] |= sp[w]; }
        }
        for (i64 p = ct->limit - 1; p >= 0; p--) {
            int w = ct->idx[p];
            u64 nw = ct->curr[w] & mask[w];
            if (nw == ct->curr[w]) continue;
            trail(s, &ct->curr[w]);
            ct->curr[w] = nw;
            if (!nw) {
                ct->idx[p] = ct->idx[ct->limit - 1];
                ct->idx[ct->limit - 1] = w;
                trail(s, &ct->limit);
                ct->limit--;
            }
        }
        if (!ct->limit) return 0;
    }
    for (int j = 0; j < k; j++) {                    /* values without a valid tuple go */
        int vi = c->x[j];
        Var *v = &s->v[vi];
        for (i64 x = v->min; x <= v->max; x = next_ge(v, x + 1)) {
            if (x < t->vmin[j] || x > t->vmax[j]) { if (!d_remove(s, vi, x)) return 0; v = &s->v[vi]; continue; }
            i64 xi = x - t->vmin[j];
            u64 *sp = t->sup[j] + xi * W;
            int r = ct->res[j][xi];
            if (sp[r] & ct->curr[r]) continue;
            int found = 0;
            for (i64 p = 0; p < ct->limit; p++) {
                int w = ct->idx[p];
                if (sp[w] & ct->curr[w]) { ct->res[j][xi] = w; found = 1; break; }
            }
            if (!found) { if (!d_remove(s, vi, x)) return 0; v = &s->v[vi]; }
        }
    }
    for (int j = 0; j < k; j++) tset(s, &ct->last[j], s->v[c->x[j]].size);
    int all = 1;
    for (int j = 0; j < k && all; j++) all = fixed(&s->v[c->x[j]]);
    if (all) kill(s, c);
    return 1;
}

/* ========================================================================= element */
/* x[0] = I (1-based), x[1] = V, x[2..] = the list */
static int meets(Var *a, Var *b) {
    if (a->max < b->min || b->max < a->min) return 0;
    if (a->size > b->size) { Var *t = a; a = b; b = t; }
    if (a->size > 4096) return 1;
    for (i64 x = next_ge(a, mx(a->min, b->min)); x <= a->max; x = next_ge(a, x + 1)) if (has(b, x)) return 1;
    return 0;
}

static int prop_element(Store *s, Con *c) {
    int I = c->x[0], V = c->x[1], n = c->n - 2;
    for (int it = 0; it < 32; it++) {
        i64 before = s->nchg;
        Var *vi = &s->v[I];
        for (i64 i = vi->min; i <= vi->max; i = next_ge(vi, i + 1)) {
            if (i < 1 || i > n || !meets(&s->v[c->x[1 + i]], &s->v[V])) { if (!d_remove(s, I, i)) return 0; vi = &s->v[I]; }
        }
        vi = &s->v[I];
        if (fixed(vi)) {
            int L = c->x[1 + vi->min];
            if (!d_restrict_var(s, V, L) || !d_restrict_var(s, L, V)) return 0;
            Var *vv = &s->v[V], *vl = &s->v[L];
            vi = &s->v[I];
            if (fixed(vv) && fixed(vl) && fixed(vi) && vv->min == vl->min && c->x[1 + vi->min] == L) kill(s, c);
            if (s->nchg == before) return 1;
            continue;
        }
        int allfixed = 1;
        i64 lo = INT64_MAX, hi = INT64_MIN, cnt = 0;
        for (i64 i = vi->min; i <= vi->max; i = next_ge(vi, i + 1)) {
            Var *l = &s->v[c->x[1 + i]];
            lo = mn(lo, l->min); hi = mx(hi, l->max);
            if (!fixed(l)) allfixed = 0;
            cnt++;
        }
        if (!d_setmin(s, V, lo) || !d_setmax(s, V, hi)) return 0;
        if (allfixed) {
            i64 *vals = scratch(s, 0, cnt), m = 0;
            vi = &s->v[I];
            for (i64 i = vi->min; i <= vi->max; i = next_ge(vi, i + 1)) vals[m++] = s->v[c->x[1 + i]].min;
            qsort(vals, m, sizeof(i64), cmp_i64);
            i64 *l = scratch(s, 1, 2 * m);
            i64 k = to_intervals(vals, m, l);
            if (!d_restrict(s, V, l, k)) return 0;
        }
        if (s->nchg == before) return 1;
    }
    return 1;
}

/* ========================================================================= global_cardinality */
/* x[0..n-1] the variables, x[n..n+m-1] the counts, pi the m keys */
static int prop_gcc(Store *s, Con *c) {
    int m = (int)c->npi, n = c->n - m;
    for (int it = 0; it < 64; it++) {
        i64 before = s->nchg;
        for (int j = 0; j < m; j++) {
            i64 key = c->pi[j], fx = 0, pos = 0;
            for (int i = 0; i < n; i++) {
                Var *v = &s->v[c->x[i]];
                if (has(v, key)) { pos++; if (fixed(v)) fx++; }
            }
            int cv = c->x[n + j];
            if (!d_setmin(s, cv, fx) || !d_setmax(s, cv, pos)) return 0;
            Var *vc = &s->v[cv];
            if (vc->max == fx && pos > fx) {
                for (int i = 0; i < n; i++) {
                    Var *v = &s->v[c->x[i]];
                    if (!fixed(v) && has(v, key) && !d_remove(s, c->x[i], key)) return 0;
                }
            } else if (vc->min == pos && pos > fx) {
                for (int i = 0; i < n; i++)
                    if (has(&s->v[c->x[i]], key) && !d_assign(s, c->x[i], key)) return 0;
            }
        }
        if (s->nchg == before) break;
    }
    return 1;
}

/* ========================================================================= circuit */
static int prop_circuit(Store *s, Con *c) {
    int n = c->n;
    i64 *succ = scratch(s, 0, n), *haspred = scratch(s, 1, n), *seen = scratch(s, 2, n);
    for (int i = 0; i < n; i++) { haspred[i] = 0; seen[i] = 0; }
    for (int i = 0; i < n; i++) {
        Var *v = &s->v[c->x[i]];
        succ[i] = fixed(v) ? v->min - 1 : -1;
        if (succ[i] >= 0 && succ[i] < n) { if (haspred[succ[i]]) return 0; haspred[succ[i]] = 1; }
        else succ[i] = -1;
    }
    for (int st = 0; st < n; st++) {
        if (haspred[st] || succ[st] < 0) continue;
        i64 e = st, len = 1;
        seen[st] = 1;
        while (succ[e] >= 0) {
            e = succ[e];
            if (seen[e]) return 0;
            seen[e] = 1;
            len++;
        }
        if (len < n && !d_remove(s, c->x[e], st + 1)) return 0;
    }
    for (int i = 0; i < n; i++) {                    /* closed cycles */
        if (seen[i] || succ[i] < 0) continue;
        i64 e = i, len = 0;
        do { seen[e] = 1; e = succ[e]; len++; } while (e >= 0 && e != i && !seen[e]);
        if (e == i && len < n) return 0;
    }
    return 1;
}

/* ========================================================================= cumulative */
/* x = starts[0..n-1], durations[n..2n-1], heights[2n..3n-1]; c = the limit */
typedef struct { i64 t, d; } Ev;
static int cmp_ev(const void *p, const void *q) {
    const Ev *a = p, *b = q;
    return a->t < b->t ? -1 : a->t > b->t ? 1 : (a->d < b->d ? -1 : a->d > b->d);
}

/* edge finding over the tasks that pairwise cannot overlap (heights > limit / 2): for every
   task interval Omega = {k : est_k >= est_a, lct_k <= lct_b}: overload check; a task i outside
   that cannot fit inside Omega's window together with it comes after (or before) all of Omega */
static int edge_find(Store *s, Con *c, int n, i64 L) {
    i64 *T = scratch(s, 2, n), *est = scratch(s, 3, n), *lct = scratch(s, 4, n), *p = scratch(s, 5, n);
    int nt = 0;
    for (int i = 0; i < n; i++) {
        Var *H = &s->v[c->x[2 * n + i]], *D = &s->v[c->x[n + i]];
        if (2 * H->min > L && D->min > 0) T[nt++] = i;
    }
    if (nt < 2) return 1;
    for (int it = 0; it < 8; it++) {
        i64 before = s->nchg;
        for (int k = 0; k < nt; k++) {
            int i = (int)T[k];
            Var *S = &s->v[c->x[i]], *D = &s->v[c->x[n + i]];
            if (S->min <= -INF || S->max >= INF || D->max >= INF) return 1;
            est[k] = S->min; lct[k] = S->max + D->max; p[k] = D->min;
        }
        char *in = (char *)scratch(s, 0, nt);
        for (int a = 0; a < nt; a++)
            for (int b = 0; b < nt; b++) {
                i64 ea = est[a], lb = lct[b];
                if (lb < ea) continue;
                i64 P = 0, cnt = 0;
                for (int k = 0; k < nt; k++) {
                    in[k] = est[k] >= ea && lct[k] <= lb;
                    if (in[k]) { P += p[k]; cnt++; }
                }
                if (!cnt) continue;
                if (ea + P > lb) return 0;                       /* overload */
                for (int k = 0; k < nt; k++) {
                    if (in[k]) continue;
                    int i = (int)T[k];
                    if (mn(est[k], ea) + P + p[k] > lb && ea + P > est[k]) {   /* after Omega */
                        if (!d_setmin(s, c->x[i], ea + P)) return 0;
                        est[k] = s->v[c->x[i]].min;
                    }
                    if (mx(lct[k], lb) - P - p[k] < ea && lb - P < lct[k]) {   /* before Omega */
                        /* completion by lct[b] - P: start at most that minus the duration */
                        if (!d_setmax(s, c->x[i], lb - P - s->v[c->x[n + i]].min)) return 0;
                        lct[k] = s->v[c->x[i]].max + s->v[c->x[n + i]].max;
                    }
                }
            }
        if (s->nchg == before) break;
    }
    return 1;
}

static int prop_cumul(Store *s, Con *c) {
    int n = c->n / 3;
    i64 L = c->c;
    if (!edge_find(s, c, n, L)) return 0;
    for (int it = 0; it < 16; it++) {
        i64 before = s->nchg;
        Ev *ev = (Ev *)scratch(s, 0, 4 * n + 2);
        int ne = 0;
        for (int i = 0; i < n; i++) {
            Var *S = &s->v[c->x[i]], *D = &s->v[c->x[n + i]], *H = &s->v[c->x[2 * n + i]];
            if (H->min > L && D->min > 0) return 0;
            i64 lst = S->max, ect = S->min + D->min;
            if (lst < ect && H->min > 0) { ev[ne].t = lst; ev[ne].d = H->min; ne++; ev[ne].t = ect; ev[ne].d = -H->min; ne++; }
        }
        qsort(ev, ne, sizeof(Ev), cmp_ev);
        i64 *seg = scratch(s, 1, 3 * ne + 3);           /* a, b, height */
        int ns = 0;
        i64 h = 0;
        for (int e = 0; e < ne; ) {
            i64 t = ev[e].t;
            while (e < ne && ev[e].t == t) h += ev[e++].d;
            if (h > L) return 0;
            if (h > 0 && e < ne) { seg[3 * ns] = t; seg[3 * ns + 1] = ev[e].t; seg[3 * ns + 2] = h; ns++; }
        }
        for (int i = 0; i < n && ns > 0; i++) {
            Var *S = &s->v[c->x[i]], *D = &s->v[c->x[n + i]], *H = &s->v[c->x[2 * n + i]];
            i64 d = D->min, hh = H->min;
            if (d <= 0 || hh <= 0) continue;
            i64 lst = S->max, ect = S->min + d;
            int comp = lst < ect;
            i64 t = S->min;
            for (int moved = 1; moved; ) {                 /* earliest start */
                moved = 0;
                for (int k = 0; k < ns; k++) {
                    i64 a = seg[3 * k], b = seg[3 * k + 1], ht = seg[3 * k + 2];
                    if (b <= t || a >= t + d) continue;
                    i64 own = (comp && lst <= a && b <= ect) ? hh : 0;
                    if (ht - own + hh > L) { t = b; moved = 1; }
                }
                if (t > S->max) return 0;
            }
            if (!d_setmin(s, c->x[i], t)) return 0;
            S = &s->v[c->x[i]];
            i64 e = S->max + d;
            for (int moved = 1; moved; ) {                 /* latest end */
                moved = 0;
                for (int k = ns - 1; k >= 0; k--) {
                    i64 a = seg[3 * k], b = seg[3 * k + 1], ht = seg[3 * k + 2];
                    if (a >= e || b <= e - d) continue;
                    i64 own = (comp && lst <= a && b <= ect) ? hh : 0;
                    if (ht - own + hh > L) { e = a; moved = 1; }
                }
                if (e - d < S->min) return 0;
            }
            if (!d_setmax(s, c->x[i], e - d)) return 0;
        }
        if (s->nchg == before) break;
    }
    return 1;
}

/* ========================================================================= propagation */
static int run(Store *s, Con *c) {
    switch (c->type) {
    case C_LE: return lin_le(s, c->x, c->a, c->n, c->c, c);
    case C_EQ: return lin_eq(s, c->x, c->a, c->n, c->c, c);
    case C_NE: return lin_ne(s, c->x, c->a, c->n, c->c, c);
    case C_REIF: return prop_reif(s, c);
    case C_FUN: return prop_fun(s, c);
    case C_ALLDIFF: return prop_alldiff(s, c);
    case C_DISTINCT: return prop_distinct(s, c);
    case C_TABLE: return prop_table(s, c);
    case C_ELEMENT: return prop_element(s, c);
    case C_GCC: return prop_gcc(s, c);
    case C_CIRCUIT: return prop_circuit(s, c);
    default: return prop_cumul(s, c);
    }
}

static int propagate(Store *s) {
    for (;;) {
        int k = s->qn[0] ? 0 : s->qn[1] ? 1 : -1;
        if (k < 0) return 1;
        int ci = s->q[k][s->qh[k]];
        s->qh[k] = (s->qh[k] + 1) % s->qcap;
        s->qn[k]--;
        Con *c = &s->c[ci];
        c->inq = 0;
        if (c->dead) continue;
        s->cur = ci;
        s->props++;
        int ok = run(s, c);
        s->cur = -1;
        if (!ok) {
            c->weight++;
            s->fails++;
            qclear(s);
            return 0;
        }
    }
}

/* ========================================================================= search */
enum { VS_LEFT, VS_FF, VS_FFC, VS_MIN, VS_MAX, VS_WDEG };
enum { BR_STEP, BR_ENUM, BR_BISECT };
enum { OP_EQ, OP_LE, OP_GE, OP_NE };

typedef struct { int var, op; i64 val, lvl; } Dec;

typedef struct {
    int n; int *vars;
    int vs, down, br;
    i64 base;
    Dec *dec; i64 ndec, capdec;
    i64 sol_nlv, fix0;
    int started, pref;
    int bb, bbvar, bbmin, found;
    i64 best;
} Search;

static int select_var(Store *s, Search *S) {
    if (S->br == BR_ENUM && S->pref >= 0 && !fixed(&s->v[S->pref])) return S->pref;
    int best = -1;
    double bs = 0;
    for (int k = 0; k < S->n; k++) {
        int vi = S->vars[k];
        Var *v = &s->v[vi];
        if (fixed(v)) continue;
        if (S->vs == VS_LEFT) return vi;
        double sc;
        switch (S->vs) {
        case VS_FF: sc = (double)v->size; break;
        case VS_FFC: {
            i64 deg = 0;
            for (i64 j = 0; j < v->nw; j++) deg += !s->c[v->w[j].con].dead;
            sc = (double)v->size - 1.0 / (2.0 + deg);
            break;
        }
        case VS_MIN: sc = (double)v->min; break;
        case VS_MAX: sc = -(double)v->max; break;
        default: {
            u64 w = 1;
            for (i64 j = 0; j < v->nw; j++) { Con *c = &s->c[v->w[j].con]; if (!c->dead) w += c->weight; }
            sc = (double)v->size / (double)w;
        }
        }
        if (best < 0 || sc < bs) { best = vi; bs = sc; }
    }
    return best;
}

static int apply_op(Store *s, int vi, int op, i64 val) {
    switch (op) {
    case OP_EQ: return d_assign(s, vi, val);
    case OP_LE: return d_setmax(s, vi, val);
    case OP_GE: return d_setmin(s, vi, val);
    default: return d_remove(s, vi, val);
    }
}

static int bound(Store *s, Search *S) {
    if (!S->bb || !S->found) return 1;
    return S->bbmin ? setmax128(s, S->bbvar, (i128)S->best - 1) : setmin128(s, S->bbvar, (i128)S->best + 1);
}

static int backtrack(Store *s, Search *S) {
    while (S->ndec > 0) {
        Dec d = S->dec[--S->ndec];
        pop_to(s, d.lvl - 1);
        int op = d.op == OP_EQ ? OP_NE : d.op == OP_LE ? OP_GE : OP_LE;
        i64 val = d.op == OP_EQ ? d.val : d.op == OP_LE ? d.val + 1 : d.val - 1;
        S->pref = d.var;
        if (apply_op(s, d.var, op, val) && bound(s, S) && propagate(s)) return 1;
    }
    return 0;
}

/* the next solution: 1, or 0 when exhausted (the store is then back at base), or -1 when a
   Prolog signal raised an exception (a time limit, an interrupt: polled every 4096 nodes) */
static int search_next(Store *s, Search *S) {
    int r = 0;
    if (!S->started) {
        S->started = 1;
        pop_to(s, S->base);
        push_level(s);
        S->fix0 = s->nfix;
        if (!bound(s, S) || !propagate(s)) goto done;
    } else {
        pop_to(s, S->sol_nlv);
        if (!backtrack(s, S)) goto done;
    }
    for (;;) {
        int vi = select_var(s, S);
        if (vi < 0) {
            if (!S->bb) { S->sol_nlv = s->nlv; return 1; }
            Var *o = &s->v[S->bbvar];
            S->best = S->bbmin ? o->min : o->max;
            S->found = 1;
            if (!backtrack(s, S)) goto done;
            continue;
        }
        Var *v = &s->v[vi];
        int op;
        i64 val;
        if (S->br == BR_BISECT) {
            i64 mid = floordiv(v->min + v->max, 2);
            if (S->down) { op = OP_GE; val = mid + 1; } else { op = OP_LE; val = mid; }
        } else { op = OP_EQ; val = S->down ? v->max : v->min; }
        push_level(s);
        if (S->ndec == S->capdec) {
            S->capdec = S->capdec ? 2 * S->capdec : 256;
            S->dec = xrealloc(S->dec, S->capdec * sizeof(Dec));
        }
        S->dec[S->ndec].var = vi; S->dec[S->ndec].op = op; S->dec[S->ndec].val = val; S->dec[S->ndec].lvl = s->nlv;
        S->ndec++;
        s->nodes++;
        if ((s->nodes & 4095) == 0 && PL_handle_signals() < 0) { r = -1; goto done; }
        if (apply_op(s, vi, op, val) && bound(s, S) && propagate(s)) continue;
        if (!backtrack(s, S)) goto done;
    }
done:
    pop_to(s, S->base);
    return r;
}

/* ========================================================================= Prolog interface */
static functor_t FUNCTOR_minus2;

static int bad_key(term_t t) {
    term_t ex = PL_new_term_ref();
    return PL_unify_term(ex, PL_FUNCTOR_CHARS, "error", 2,
                         PL_FUNCTOR_CHARS, "fastfd_error", 1, PL_CHARS, "stale_variable",
                         PL_TERM, t) && PL_raise_exception(ex);
}

static int get_var(Store *s, term_t t, int *vi) {
    int64_t k;
    if (!PL_get_int64(t, &k)) return PL_type_error("fastfd_key", t);
    i64 idx = k & 0xffffffffLL, gen = k >> 32;
    if (idx >= s->nv || s->v[idx].gen != gen) return bad_key(t);
    *vi = (int)idx;
    return TRUE;
}

static int get_vars(Store *s, term_t l, int **out, int *n) {
    size_t len;
    if (PL_skip_list(l, 0, &len) != PL_LIST) return PL_type_error("list", l);
    int *xs = xrealloc(NULL, (len ? len : 1) * sizeof(int));
    term_t h = PL_new_term_ref(), t = PL_copy_term_ref(l);
    int i = 0;
    while (PL_get_list(t, h, t)) if (!get_var(s, h, &xs[i++])) { free(xs); return FALSE; }
    *out = xs; *n = (int)len;
    return TRUE;
}

static int get_ints(term_t l, i64 **out, i64 *n) {
    size_t len;
    if (PL_skip_list(l, 0, &len) != PL_LIST) return PL_type_error("list", l);
    i64 *xs = xrealloc(NULL, (len ? len : 1) * sizeof(i64));
    term_t h = PL_new_term_ref(), t = PL_copy_term_ref(l);
    i64 i = 0;
    while (PL_get_list(t, h, t)) {
        int64_t x;
        if (!PL_get_int64(h, &x)) { free(xs); return PL_representation_error("fastfd_integer"); }
        xs[i++] = x;
    }
    *out = xs; *n = (i64)len;
    return TRUE;
}

/* a list of L-H intervals */
static int get_ivs(term_t l, i64 **out, i64 *n) {
    size_t len;
    if (PL_skip_list(l, 0, &len) != PL_LIST) return PL_type_error("list", l);
    i64 *xs = xrealloc(NULL, (2 * len + 2) * sizeof(i64));
    term_t h = PL_new_term_ref(), t = PL_copy_term_ref(l), a = PL_new_term_ref();
    i64 i = 0;
    while (PL_get_list(t, h, t)) {
        int64_t lo, hi;
        if (!PL_get_arg(1, h, a) || !PL_get_int64(a, &lo) || !PL_get_arg(2, h, a) || !PL_get_int64(a, &hi)) {
            free(xs); return PL_type_error("fastfd_interval", h);
        }
        xs[2 * i] = mx(lo, -INF); xs[2 * i + 1] = mn(hi, INF);
        i++;
    }
    *out = xs; *n = (i64)len;
    return TRUE;
}

static i64 depth_arg(Store *s, term_t d0, int *ok) {
    int64_t d;
    *ok = PL_get_int64(d0, &d);
    if (!*ok) { PL_type_error("integer", d0); return 0; }
    if (d > s->nlv) d = s->nlv;                  /* (a fresh store under an old depth) */
    return d;
}

/* the variables fixed since position f0 of the fixed log, as Key-Value pairs */
static int put_events(Store *s, i64 f0, term_t out) {
    term_t l = PL_new_term_ref(), k = PL_new_term_ref(), v = PL_new_term_ref(), p = PL_new_term_ref();
    if (!PL_put_nil(l)) return FALSE;
    for (i64 i = s->nfix - 1; i >= f0; i--) {
        int vi = s->fix[i];
        Var *x = &s->v[vi];
        if (!PL_put_int64(k, (x->gen << 32) | vi) || !PL_put_int64(v, x->min) ||
            !PL_cons_functor(p, FUNCTOR_minus2, k, v) || !PL_cons_list(l, p, l)) return FALSE;
    }
    return PL_unify(out, l);
}

static int finish(Store *s, i64 d, i64 f0, term_t d1, term_t evs) {
    if (!propagate(s)) { pop_to(s, d); return FALSE; }
    return PL_unify_int64(d1, s->nlv) && put_events(s, f0, evs);
}

/* ffd_new(+D0, +Specs, -D1, -Keys): new variables, Specs a list of Lo-Hi */
static foreign_t pl_new(term_t d0, term_t specs, term_t d1, term_t keys) {
    Store *s = store();
    i64 *iv, n;
    int ok;
    i64 d = depth_arg(s, d0, &ok);
    if (!ok || !get_ivs(specs, &iv, &n)) return FALSE;
    pop_to(s, d);
    push_level(s);
    term_t l = PL_new_term_ref(), k = PL_new_term_ref();
    PL_put_nil(l);
    int *made = xrealloc(NULL, (n ? n : 1) * sizeof(int));
    for (i64 i = 0; i < n; i++) {
        made[i] = iv[2 * i] > iv[2 * i + 1] ? -2 : new_var(s, iv[2 * i], iv[2 * i + 1]);
        if (made[i] < 0) {
            int empty = made[i] == -2;
            free(iv); free(made); pop_to(s, d);
            return empty ? FALSE : PL_resource_error("fastfd_variables");
        }
    }
    for (i64 i = n - 1; i >= 0; i--) {
        Var *x = &s->v[made[i]];
        if (!PL_put_int64(k, (x->gen << 32) | made[i]) || !PL_cons_list(l, k, l)) { free(iv); free(made); return FALSE; }
    }
    free(iv); free(made);
    return PL_unify_int64(d1, s->nlv) && PL_unify(keys, l);
}

/* ffd_in(+D0, +Key, +Ivs, -D1, -Evs): X in Ivs */
static foreign_t pl_in(term_t d0, term_t key, term_t ivs, term_t d1, term_t evs) {
    Store *s = store();
    int vi, ok;
    i64 *l, n;
    i64 d = depth_arg(s, d0, &ok);
    if (!ok || !get_ivs(ivs, &l, &n)) return FALSE;
    pop_to(s, d);
    if (!get_var(s, key, &vi)) { free(l); return FALSE; }
    push_level(s);
    i64 f0 = s->nfix;
    ok = d_restrict(s, vi, l, n);
    free(l);
    if (!ok) { pop_to(s, d); return FALSE; }
    return finish(s, d, f0, d1, evs);
}

/* ffd_assign(+D0, +Key, +Value, -D1, -Evs) */
static foreign_t pl_assign(term_t d0, term_t key, term_t val, term_t d1, term_t evs) {
    Store *s = store();
    int64_t x;
    int vi, ok;
    i64 d = depth_arg(s, d0, &ok);
    if (!ok) return FALSE;
    if (!PL_get_int64(val, &x)) return PL_representation_error("fastfd_integer");
    pop_to(s, d);
    if (!get_var(s, key, &vi)) return FALSE;
    Var *v = &s->v[vi];
    if (fixed(v) && v->min == x) return PL_unify_int64(d1, d) && PL_unify_nil(evs);
    if (!has(v, x)) return FALSE;
    push_level(s);
    i64 f0 = s->nfix;
    if (!d_assign(s, vi, x)) { pop_to(s, d); return FALSE; }
    return finish(s, d, f0, d1, evs);
}

static int sub_of(const char *nm) {
    return !strcmp(nm, "le") ? R_LE : !strcmp(nm, "eq") ? R_EQ : !strcmp(nm, "ne") ? R_NE : -1;
}

static int fun_of(const char *nm, int *partial) {
    static const char *names[] = {"times", "div", "fdiv", "mod", "rem", "min", "max", "pow", "abs"};
    *partial = 0;
    if (nm[0] == 'p' && strcmp(nm, "pow")) { *partial = 1; nm++; }    /* pdiv, pfdiv, pmod, prem */
    for (int i = 0; i < 9; i++) if (!strcmp(nm, names[i])) return i;
    return -1;
}

/* build and post one constraint: 1, 0 (inconsistent) or -1 (error) */
static int post(Store *s, term_t spec) {
    atom_t name;
    size_t arity;
    term_t a = PL_new_term_ref();
    if (!PL_get_name_arity(spec, &name, &arity)) { PL_type_error("fastfd_constraint", spec); return -1; }
    const char *nm = PL_atom_chars(name);
    int *xs = NULL, n = 0;
    i64 *as = NULL, na = 0;
    Con *c = NULL;
    int r = -1;
#define ARG(i, t) PL_get_arg(i, spec, t)
    if (!strcmp(nm, "lin") && arity == 4) {               /* lin(Op, Coefs, Keys, C) */
        char *op;
        int64_t cc;
        if (!ARG(1, a) || !PL_get_atom_chars(a, &op) || !ARG(2, a) || !get_ints(a, &as, &na) ||
            !ARG(3, a) || !get_vars(s, a, &xs, &n) || !ARG(4, a) || !PL_get_int64(a, &cc) || na != n) goto out;
        int sub = sub_of(op);
        if (sub < 0) goto out;
        if (n == 0) { r = sub == R_LE ? 0 <= cc : sub == R_EQ ? cc == 0 : cc != 0; goto out; }
        if (n == 1) {
            i64 a0 = as[0];
            if (sub == R_EQ) r = (cc % a0 == 0) && d_assign(s, xs[0], cc / a0);
            else if (sub == R_NE) r = (cc % a0 != 0) || d_remove(s, xs[0], cc / a0);
            else r = a0 > 0 ? setmax128(s, xs[0], fdiv128(cc, a0)) : setmin128(s, xs[0], cdiv128(cc, a0));
            goto out;
        }
        int type = sub == R_LE ? C_LE : sub == R_EQ ? C_EQ : C_NE;
        c = new_con(s, type, n, 0, type != C_NE);
        memcpy(c->x, xs, n * sizeof(int));
        c->a = aalloc(s, n * sizeof(i64));
        memcpy(c->a, as, n * sizeof(i64));
        c->c = cc;
        for (int i = 0; i < n; i++) watch(s, xs[i], c, type == C_NE ? W_FIX : (type == C_EQ && n == 2) ? W_DOM : W_BND);
    } else if (!strcmp(nm, "reif") && arity == 5) {       /* reif(Op, Coefs, Keys, C, B) */
        char *op;
        int64_t cc;
        int bv;
        if (!ARG(1, a) || !PL_get_atom_chars(a, &op) || !ARG(2, a) || !get_ints(a, &as, &na) ||
            !ARG(3, a) || !get_vars(s, a, &xs, &n) || !ARG(4, a) || !PL_get_int64(a, &cc) ||
            !ARG(5, a) || !get_var(s, a, &bv) || na != n) goto out;
        int sub = sub_of(op);
        if (sub < 0) goto out;
        c = new_con(s, C_REIF, n, 0, 0);
        c->sub = sub;
        memcpy(c->x, xs, n * sizeof(int));
        c->a = aalloc(s, (n ? n : 1) * sizeof(i64));
        c->na = aalloc(s, (n ? n : 1) * sizeof(i64));
        for (int i = 0; i < n; i++) { c->a[i] = as[i]; c->na[i] = -as[i]; }
        c->c = cc;
        c->b = bv;
        for (int i = 0; i < n; i++) watch(s, xs[i], c, (sub != R_LE && n <= 2) ? W_DOM : W_BND);
        watch(s, bv, c, W_FIX);
    } else if (!strcmp(nm, "rin") && arity == 3) {        /* rin(Key, Ivs, B) */
        int xv, bv;
        i64 *l, nl;
        if (!ARG(1, a) || !get_var(s, a, &xv) || !ARG(3, a) || !get_var(s, a, &bv) || !ARG(2, a) || !get_ivs(a, &l, &nl)) goto out;
        c = new_con(s, C_REIF, 1, 0, 0);
        c->sub = R_IN;
        c->x[0] = xv;
        c->b = bv;
        c->pi = aalloc(s, (2 * nl + 2) * sizeof(i64));
        memcpy(c->pi, l, 2 * nl * sizeof(i64));
        c->npi = nl;
        free(l);
        watch(s, xv, c, W_DOM);
        watch(s, bv, c, W_FIX);
    } else if (!strcmp(nm, "fun") && arity == 4) {        /* fun(Op, X, Y, Z) */
        char *op;
        int x, y, z;
        if (!ARG(1, a) || !PL_get_atom_chars(a, &op) || !ARG(2, a) || !get_var(s, a, &x) ||
            !ARG(3, a) || !get_var(s, a, &y) || !ARG(4, a) || !get_var(s, a, &z)) goto out;
        int partial;
        int f = fun_of(op, &partial);
        if (f < 0 || (partial && !(f == F_DIV || f == F_FDIV || f == F_MOD || f == F_REM))) goto out;
        c = new_con(s, C_FUN, 3, 0, 0);
        c->sub = f;
        c->c = partial;
        c->x[0] = x; c->x[1] = y; c->x[2] = z;
        watch(s, x, c, W_DOM);
        if (y != x) watch(s, y, c, W_DOM);
        watch(s, z, c, W_DOM);
    } else if ((!strcmp(nm, "alldiff") || !strcmp(nm, "distinct")) && arity == 1) {
        if (!ARG(1, a) || !get_vars(s, a, &xs, &n)) goto out;
        int dist = nm[0] == 'd';
        c = new_con(s, dist ? C_DISTINCT : C_ALLDIFF, n, dist, 1);
        memcpy(c->x, xs, n * sizeof(int));
        if (dist) {
            DS *d = aalloc(s, sizeof(DS));
            d->mate = aalloc(s, (n ? n : 1) * sizeof(i64));
            for (int i = 0; i < n; i++) d->mate[i] = INT64_MIN;
            c->p = d;
        } else {
            AD *d = aalloc(s, sizeof(AD));
            d->perm = aalloc(s, (n ? n : 1) * sizeof(int));
            for (int i = 0; i < n; i++) d->perm[i] = i;
            d->cnt = 0;
            c->p = d;
        }
        for (int i = 0; i < n; i++) watch(s, xs[i], c, dist ? W_DOM : W_FIX);
    } else if (!strcmp(nm, "t") && arity == 2) {          /* t(TableId, Keys) */
        int64_t id;
        if (!ARG(1, a) || !PL_get_int64(a, &id) || id < 0 || id >= s->ntab || !ARG(2, a) || !get_vars(s, a, &xs, &n)) goto out;
        Table *t = s->tab[id];
        if (n != t->k) goto out;
        for (int j = 0; j < n; j++)
            if (!d_setmin(s, xs[j], t->vmin[j]) || !d_setmax(s, xs[j], t->vmax[j])) { r = 0; goto out; }
        c = new_con(s, C_TABLE, n, 1, 1);
        memcpy(c->x, xs, n * sizeof(int));
        CT *ct = aalloc(s, sizeof(CT));
        ct->t = t;
        ct->curr = aalloc(s, t->nwords * sizeof(u64));
        memset(ct->curr, 0, t->nwords * sizeof(u64));
        for (int r2 = 0; r2 < t->ntuples; r2++) ct->curr[r2 >> 6] |= 1ULL << (r2 & 63);
        ct->idx = aalloc(s, t->nwords * sizeof(int));
        ct->limit = 0;
        for (int w = 0; w < t->nwords; w++) if (ct->curr[w]) ct->idx[ct->limit++] = w;
        ct->last = aalloc(s, (n ? n : 1) * sizeof(i64));
        ct->res = aalloc(s, (n ? n : 1) * sizeof(int *));
        for (int j = 0; j < n; j++) {
            ct->last[j] = -1;
            i64 w = t->vmax[j] - t->vmin[j] + 1;
            ct->res[j] = aalloc(s, (w > 0 ? w : 1) * sizeof(int));
            memset(ct->res[j], 0, (w > 0 ? w : 1) * sizeof(int));
        }
        c->p = ct;
        if (!ct->limit) { r = 0; goto out; }
        for (int j = 0; j < n; j++) watch(s, xs[j], c, W_DOM);
    } else if (!strcmp(nm, "element") && arity == 3) {    /* element(I, V, Keys) */
        int iv, vv;
        if (!ARG(1, a) || !get_var(s, a, &iv) || !ARG(2, a) || !get_var(s, a, &vv) || !ARG(3, a) || !get_vars(s, a, &xs, &n)) goto out;
        if (!d_setmin(s, iv, 1) || !d_setmax(s, iv, n)) { r = 0; goto out; }
        c = new_con(s, C_ELEMENT, n + 2, 0, 0);
        c->x[0] = iv; c->x[1] = vv;
        memcpy(c->x + 2, xs, n * sizeof(int));
        watch(s, iv, c, W_DOM);
        watch(s, vv, c, W_DOM);
        for (int i = 0; i < n; i++) watch(s, xs[i], c, W_DOM);
    } else if (!strcmp(nm, "gcc") && arity == 3) {        /* gcc(Keys, Values, CountKeys) */
        int *cs = NULL, m = 0;
        if (!ARG(1, a) || !get_vars(s, a, &xs, &n) || !ARG(2, a) || !get_ints(a, &as, &na) ||
            !ARG(3, a) || !get_vars(s, a, &cs, &m) || m != na) { free(cs); goto out; }
        c = new_con(s, C_GCC, n + m, 1, 0);
        memcpy(c->x, xs, n * sizeof(int));
        memcpy(c->x + n, cs, m * sizeof(int));
        c->pi = aalloc(s, (m ? m : 1) * sizeof(i64));
        memcpy(c->pi, as, m * sizeof(i64));
        c->npi = m;
        for (int i = 0; i < n; i++) watch(s, xs[i], c, W_DOM);
        for (int j = 0; j < m; j++) watch(s, cs[j], c, W_BND);
        free(cs);
    } else if (!strcmp(nm, "circuit") && arity == 1) {
        if (!ARG(1, a) || !get_vars(s, a, &xs, &n)) goto out;
        c = new_con(s, C_CIRCUIT, n, 1, 0);
        memcpy(c->x, xs, n * sizeof(int));
        for (int i = 0; i < n; i++) watch(s, xs[i], c, W_FIX);
    } else if (!strcmp(nm, "cumul") && arity == 4) {      /* cumul(Starts, Durations, Heights, Limit) */
        int *ds = NULL, *hs = NULL, nd = 0, nh = 0;
        int64_t lim;
        if (!ARG(1, a) || !get_vars(s, a, &xs, &n) || !ARG(2, a) || !get_vars(s, a, &ds, &nd) ||
            !ARG(3, a) || !get_vars(s, a, &hs, &nh) || !ARG(4, a) || !PL_get_int64(a, &lim) || nd != n || nh != n) {
            free(ds); free(hs); goto out;
        }
        c = new_con(s, C_CUMUL, 3 * n, 1, 0);
        memcpy(c->x, xs, n * sizeof(int));
        memcpy(c->x + n, ds, n * sizeof(int));
        memcpy(c->x + 2 * n, hs, n * sizeof(int));
        c->c = lim;
        for (int i = 0; i < 3 * n; i++) watch(s, c->x[i], c, W_BND);
        free(ds); free(hs);
    } else {
        PL_domain_error("fastfd_constraint", spec);
        goto out;
    }
#undef ARG
    if (!c) { PL_resource_error("fastfd_constraints"); goto out; }
    enqueue(s, con_index(s, c));
    r = 1;
out:
    free(xs); free(as);
    if (r < 0 && !PL_exception(0)) PL_domain_error("fastfd_constraint", spec);
    return r;
}

/* ffd_post(+D0, +Spec, -D1, -Evs) */
static foreign_t pl_post(term_t d0, term_t spec, term_t d1, term_t evs) {
    Store *s = store();
    int ok;
    i64 d = depth_arg(s, d0, &ok);
    if (!ok) return FALSE;
    pop_to(s, d);
    push_level(s);
    i64 f0 = s->nfix;
    int r = post(s, spec);
    if (r <= 0) { pop_to(s, d); return FALSE; }
    return finish(s, d, f0, d1, evs);
}

/* ffd_table(+K, +Flat, -Id): register a relation (once per content) */
static foreign_t pl_table(term_t kt, term_t flat, term_t id) {
    Store *s = store();
    int k;
    i64 *f, n, i;
    if (!PL_get_integer_ex(kt, &k) || !get_ints(flat, &f, &n)) return FALSE;
    Table *t = table_get(s, k, f, n, &i);
    free(f);
    if (!t) return PL_domain_error("fastfd_table_width", kt);
    return PL_unify_int64(id, i);
}

static int read_at(Store *s, term_t d0, term_t key, int *vi) {
    int ok;
    i64 d = depth_arg(s, d0, &ok);
    if (!ok) return FALSE;
    pop_to(s, d);
    return get_var(s, key, vi);
}

/* ffd_dom(+D0, +Key, -Ivs) */
static foreign_t pl_dom(term_t d0, term_t key, term_t out) {
    Store *s = store();
    int vi;
    if (!read_at(s, d0, key, &vi)) return FALSE;
    Var *v = &s->v[vi];
    term_t l = PL_new_term_ref(), p = PL_new_term_ref(), a = PL_new_term_ref(), b = PL_new_term_ref();
    PL_put_nil(l);
    i64 x = v->max;
    while (x >= v->min) {                            /* intervals, back to front */
        i64 hi = x, lo = x;
        if (v->bits) {
            while (lo - 1 >= v->min && has(v, lo - 1)) lo--;
        } else if (v->iv) {
            lo = v->iv[2 * iv_find(v, x)];
        } else lo = v->min;
        if (!PL_put_int64(a, lo) || !PL_put_int64(b, hi) || !PL_cons_functor(p, FUNCTOR_minus2, a, b) || !PL_cons_list(l, p, l)) return FALSE;
        x = next_le(v, lo - 1);
    }
    return PL_unify(out, l);
}

/* ffd_bounds(+D0, +Key, -Min, -Max, -Size, -Degree) */
static foreign_t pl_bounds(term_t d0, term_t key, term_t mi, term_t ma, term_t sz, term_t dg) {
    Store *s = store();
    int vi;
    if (!read_at(s, d0, key, &vi)) return FALSE;
    Var *v = &s->v[vi];
    i64 deg = 0;
    for (i64 j = 0; j < v->nw; j++) deg += !s->c[v->w[j].con].dead;
    return PL_unify_int64(mi, v->min) && PL_unify_int64(ma, v->max) && PL_unify_int64(sz, v->size) && PL_unify_int64(dg, deg);
}

static int get_opts(term_t o, Search *S) {         /* o(VarSel, Down, Branch) */
    term_t a = PL_new_term_ref();
    int vs, down, br;
    if (!PL_get_arg(1, o, a) || !PL_get_integer(a, &vs) || !PL_get_arg(2, o, a) || !PL_get_integer(a, &down) ||
        !PL_get_arg(3, o, a) || !PL_get_integer(a, &br)) return PL_type_error("fastfd_options", o);
    S->vs = vs; S->down = down; S->br = br;
    return TRUE;
}

static void search_free(Search *S) { if (S) { free(S->vars); free(S->dec); free(S); } }

static int finite_vars(Store *s, Search *S, term_t keys) {
    for (int i = 0; i < S->n; i++) {
        Var *v = &s->v[S->vars[i]];
        if (v->min <= -INF || v->max >= INF) return PL_instantiation_error(keys);
    }
    return TRUE;
}

/* ffd_label(+D0, +Keys, +Opts, -D1, -Evs): nondeterministic */
static foreign_t pl_label(term_t d0, term_t keys, term_t opts, term_t d1, term_t evs, control_t h) {
    Store *s = store();
    Search *S;
    switch (PL_foreign_control(h)) {
    case PL_FIRST_CALL: {
        int ok;
        i64 d = depth_arg(s, d0, &ok);
        if (!ok) return FALSE;
        pop_to(s, d);
        S = calloc(1, sizeof(Search));
        S->pref = -1;
        if (!get_vars(s, keys, &S->vars, &S->n) || !get_opts(opts, S) || !finite_vars(s, S, keys)) { search_free(S); return FALSE; }
        S->base = d;
        break;
    }
    case PL_REDO:
        S = PL_foreign_context_address(h);
        break;
    case PL_PRUNED:
        search_free(PL_foreign_context_address(h));
        return TRUE;
    default:
        return FALSE;
    }
    if (search_next(s, S) <= 0) { search_free(S); return FALSE; }    /* (exhausted, or an exception) */
    if (!PL_unify_int64(d1, s->nlv) || !put_events(s, S->fix0, evs)) { search_free(S); return FALSE; }
    PL_retry_address(S);
}

/* ffd_optimize(+D0, +Keys, +Opts, +ObjKey, +Min, -Best): branch and bound; the store is
   left as it was */
static foreign_t pl_optimize(term_t d0, term_t keys, term_t opts, term_t obj, term_t mint, term_t best) {
    Store *s = store();
    int mi, ok;
    i64 d = depth_arg(s, d0, &ok);
    if (!ok) return FALSE;
    pop_to(s, d);
    Search *S = calloc(1, sizeof(Search));
    S->pref = -1;
    if (!get_vars(s, keys, &S->vars, &S->n) || !get_opts(opts, S) || !get_var(s, obj, &S->bbvar) ||
        !PL_get_integer(mint, &mi) || !finite_vars(s, S, keys)) { search_free(S); return FALSE; }
    S->base = d; S->bb = 1; S->bbmin = mi;
    if (search_next(s, S) < 0) { search_free(S); pop_to(s, d); return FALSE; }
    int found = S->found;
    i64 b = S->best;
    search_free(S);
    pop_to(s, d);
    return found && PL_unify_int64(best, b);
}

static foreign_t pl_stats(term_t out) {
    Store *s = store();
    return PL_unify_term(out, PL_FUNCTOR_CHARS, "stats", 5,
                         PL_INT64, (int64_t)s->nodes, PL_INT64, (int64_t)s->fails, PL_INT64, (int64_t)s->props,
                         PL_INT64, (int64_t)s->nv, PL_INT64, (int64_t)s->nc);
}

install_t install_fastfd(void) {
    FUNCTOR_minus2 = PL_new_functor(PL_new_atom("-"), 2);
    PL_register_foreign("ffd_new", 4, pl_new, 0);
    PL_register_foreign("ffd_in", 5, pl_in, 0);
    PL_register_foreign("ffd_assign", 5, pl_assign, 0);
    PL_register_foreign("ffd_post", 4, pl_post, 0);
    PL_register_foreign("ffd_table", 3, pl_table, 0);
    PL_register_foreign("ffd_dom", 3, pl_dom, 0);
    PL_register_foreign("ffd_bounds", 6, pl_bounds, 0);
    PL_register_foreign("ffd_label", 5, pl_label, PL_FA_NONDETERMINISTIC);
    PL_register_foreign("ffd_optimize", 6, pl_optimize, 0);
    PL_register_foreign("ffd_stats", 1, pl_stats, 0);
}
