"""The programs of bench/bench_paradigms.py: one problem in several encodings each.
Each function returns (program text, facts) or runs the problem and returns its answer."""
from __future__ import annotations

import random

from pdl.parser import NIL, Compound


def lst(xs):
    t = NIL
    for x in reversed(xs):
        t = Compound("[|]", (x, t))
    return t


# ----------------------------------------------------------------------------- N-queens
# CSPLib prob054, counting all solutions.

def queens_sets(n):
    """Bitmask sets of used columns and diagonals, counting semiring: a DP over states."""
    return f"""
q(0, {{}}, {{}}, {{}}, sum(N)) :- start(_), N = 1.
q(R2, C2, A2, B2, sum(N)) :- q(R, C, A, B, N0), R < {n}, col(X), X notin C, Y is X + R, Y notin A,
    Z is X + {n} - R, Z notin B, R2 is R + 1, C2 is C \\/ {{X}}, A2 is A \\/ {{Y}}, B2 is B \\/ {{Z}}, N = N0.
answer(sum(N)) :- q({n}, _, _, _, N0), N = N0.
""", {"start": [(0,)], "col": [(i,) for i in range(n)]}


def queens_terms(n):
    """Placements as lists, safety checked against the list (complete evaluation)."""
    return f"""
p(0, []) :- start(_).
p(R2, [X|L]) :- p(R, L), R < {n}, col(X), safe(X, L, 1), R2 is R + 1.
safe(X, [], D) :- col(X), dist(D).
safe(X, [Y|L], D) :- p(_, [Y|L]), col(X), dist(D), D1 is D + 1, safe(X, L, D1), X != Y, X =\\= Y + D, Y =\\= X + D.
answer(sum(N)) :- p({n}, _), N = 1.
""", {"start": [(0,)], "col": [(i,) for i in range(n)], "dist": [(i,) for i in range(1, n + 1)]}


# the same as a Prolog programmer writes it: on demand (a call p(n, L))
QUEENS_DEMAND = """
p(0, []).
p(R2, [X|L]) :- R2 > 0, R is R2 - 1, p(R, L), col(X), safe(X, L, 1).
safe(_, [], _).
safe(X, [Y|L], D) :- X != Y, X =\\= Y + D, Y =\\= X + D, D1 is D + 1, safe(X, L, D1).
"""


# ----------------------------------------------------------------------------- 8-puzzle
# The state space of the 8-puzzle (181,440 states, radius 31): BFS distances by (min, +).

ADJ = [(b, p) for b in range(9) for p in range(9) if abs(b // 3 - p // 3) + abs(b % 3 - p % 3) == 1]
GOAL = [1, 2, 3, 4, 5, 6, 7, 8, 0]
PUZ_TAIL = "answer(sum(N)) :- d(_, _, _), N = 1.\nradius(max(D)) :- d(_, _, D).\n"


def puzzle_int():
    """A state is one integer (base 9); a move moves a digit with div / mod."""
    return """
d(S, B, min(D)) :- start(S, B), D = 0.
d(S2, P, min(D)) :- d(S, B, D0), adj(B, P), pw(P, WP), pw(B, WB), T is (S div WP) mod 9,
                    S2 is S + T * WB - T * WP, D is D0 + 1.
""" + PUZ_TAIL, {"start": [(sum(t * 9**i for i, t in enumerate(GOAL)), GOAL.index(0))],
                 "pw": [(i, 9**i) for i in range(9)], "adj": ADJ}


def puzzle_cols():
    """A state is 9 columns; one rule per move (24 rules, generated)."""
    A = [f"A{i}" for i in range(9)]
    rules = ["d(" + ", ".join(A) + ", min(D)) :- start(" + ", ".join(A) + "), D = 0."]
    for b, p in ADJ:
        new = list(A); new[b], new[p] = A[p], "0"
        body = list(A); body[b] = "0"
        rules.append("d(" + ", ".join(new) + ", min(D)) :- d(" + ", ".join(body) + ", D0), D = D0 + 1.")
    u = ", ".join("_" for _ in A)
    return "\n".join(rules) + f"\nanswer(sum(N)) :- d({u}, _), N = 1.\nradius(max(D)) :- d({u}, D).\n", \
        {"start": [tuple(GOAL)]}


def puzzle_terms(depth):
    """A state is a list; a move rebuilds it (generic list predicates). Depth-bounded."""
    return f"""
d(S, B, min(D)) :- start(S, B), D = 0.
d(S2, P, min(D)) :- d(S, B, D0), D0 < {depth}, adj(B, P), swap(S, B, P, S2), D is D0 + 1.
st(S) :- d(S, _, _).
suf(S, 0, S) :- st(S).
suf(T, I, L) :- suf([_|T], I0, L), I is I0 + 1.
nth(S, I, X) :- suf([X|_], I, S).
swap(S, B, P, S2) :- st(S), adj(B, P), nth(S, P, T), rebuild(S, 0, B, P, T, S2).
rebuild(S, I, B, P, T, []) :- st(S), adj(B, P), nth(S, P, T), I = 9.
rebuild(S, I, B, P, T, [Y|R]) :- rebuild(S, I1, B, P, T, R), I1 > 0, I is I1 - 1, nth(S, I, X), pick(I, B, P, T, X, Y).
pick(B, B, P, T, X, T) :- adj(B, P), tile(T), tile(X).
pick(P, B, P, T, X, 0) :- adj(B, P), tile(T), tile(X).
pick(I, B, P, T, X, X) :- adj(B, P), tile(T), tile(X), pos(I), I != B, I != P.
""" + PUZ_TAIL, {"start": [(lst(GOAL), GOAL.index(0))], "adj": ADJ,
                 "tile": [(i,) for i in range(9)], "pos": [(i,) for i in range(9)]}


def puzzle_reference(depth=99):
    from collections import deque
    s0 = tuple(GOAL); dist = {s0: 0}; q = deque([s0])
    while q:
        s = q.popleft()
        if dist[s] >= depth:
            continue
        b = s.index(0)
        for bb, p in ADJ:
            if bb == b:
                t = list(s); t[b], t[p] = t[p], 0; t = tuple(t)
                if t not in dist:
                    dist[t] = dist[s] + 1; q.append(t)
    return len(dist), max(dist.values())


# ----------------------------------------------------------------------------- points-to
# k-call-site-sensitive points-to with a heap context (Doop style), on a generated program.

def program(n_types, seed=1):
    """A layered program: the methods of type t allocate objects of types t+1..t+8 and call
    methods on them (and on this), so the call graph is a DAG of depth ~n/4 with many paths."""
    rng = random.Random(seed)
    sigs = list(range(4))
    meths, lookup = [], []
    for t in range(n_types):
        for s in rng.sample(sigs, 3):
            m = len(meths); meths.append((t, s)); lookup.append((t, s, m))
    F = {k: [] for k in ("alloc", "move", "load", "store", "vcall", "actual", "formal", "this",
                         "ret", "callret", "htype")}
    var = [0]; heap = [0]; site = [0]
    def nv(): var[0] += 1; return var[0]
    for m in range(len(meths) + 1):              # (method len(meths) is main, of type -1)
        t = meths[m][0] if m < len(meths) else -1
        th, f1, f2, rv = nv(), nv(), nv(), nv()
        loc = [th, f1, f2, rv] + [nv() for _ in range(4)]
        if m < len(meths):
            F["this"].append((m, th)); F["formal"] += [(m, 1, f1), (m, 2, f2)]; F["ret"].append((m, rv))
        allocd = []
        for _ in range(2):
            u = t + 1 + rng.randrange(8)
            if u >= n_types:
                continue
            heap[0] += 1; h = heap[0]; v = rng.choice(loc[4:])
            allocd.append(v)
            F["alloc"].append((v, h, m)); F["htype"].append((h, u))
        F["move"].append((rv, rng.choice(loc[4:])))
        if rng.random() < 0.3:                   # field accesses: sparse, many fields
            F["store"].append((rng.choice(loc), rng.randrange(64), rng.choice(loc)))
        if rng.random() < 0.3:
            F["load"].append((rng.choice(loc[4:]), rng.choice(loc), rng.randrange(64)))
        for v in allocd:                         # calls on the objects made here
            site[0] += 1; i = site[0]
            F["vcall"].append((i, v, rng.choice(sigs), m))
            F["actual"] += [(i, 1, rng.choice(allocd + [th, f1])), (i, 2, rng.choice(allocd + [f2]))]
            F["callret"].append((i, rng.choice(loc[4:])))
    F["lookup"] = lookup; F["entry"] = [(len(meths),)]
    return F


PTS_COLS = """
reach(M, C1, C2) :- entry(M), C1 = 0, C2 = 0.
pt(V, C1, C2, H, C1) :- alloc(V, H, M), reach(M, C1, C2).
pt(To, C1, C2, H, HC) :- move(To, From), pt(From, C1, C2, H, HC).
pt(To, C1, C2, H, HC) :- load(To, B, F), pt(B, C1, C2, BH, BHC), hpt(BH, BHC, F, H, HC).
hpt(BH, BHC, F, H, HC) :- store(B, F, From), pt(B, C1, C2, BH, BHC), pt(From, C1, C2, H, HC).
invoke(I, C1, C2, M, H, HC) :- vcall(I, R, S, _), pt(R, C1, C2, H, HC), htype(H, T), lookup(T, S, M).
callee(I, C1, C2, M) :- invoke(I, C1, C2, M, _, _).
reach(M, I, C1) :- callee(I, C1, _, M).
pt(This, I, C1, H, HC) :- invoke(I, C1, _, M, H, HC), this(M, This).
pt(F, I, C1, H, HC) :- callee(I, C1, C2, M), actual(I, K, A), formal(M, K, F), pt(A, C1, C2, H, HC).
pt(V, C1, C2, H, HC) :- callee(I, C1, C2, M), callret(I, V), ret(M, R), pt(R, I, C1, H, HC).
vpt(V, H) :- pt(V, _, _, H, _).
"""

PTS_TERMS = """
reach(M, []) :- entry(M).
pt(V, C, H, HC) :- alloc(V, H, M), reach(M, C), hctx(C, HC).
pt(To, C, H, HC) :- move(To, From), pt(From, C, H, HC).
pt(To, C, H, HC) :- load(To, B, F), pt(B, C, BH, BHC), hpt(BH, BHC, F, H, HC).
hpt(BH, BHC, F, H, HC) :- store(B, F, From), pt(B, C, BH, BHC), pt(From, C, H, HC).
invoke(I, C, M, H, HC) :- vcall(I, R, S, _), pt(R, C, H, HC), htype(H, T), lookup(T, S, M).
calls(I, C, M) :- invoke(I, C, M, _, _).
callee(I, C, M, C2) :- calls(I, C, M), push(I, C, C2).
reach(M, C2) :- callee(_, _, M, C2).
pt(This, C2, H, HC) :- invoke(I, C, M, H, HC), push(I, C, C2), this(M, This).
pt(F, C2, H, HC) :- callee(I, C, M, C2), actual(I, K, A), formal(M, K, F), pt(A, C, H, HC).
pt(V, C, H, HC) :- callee(I, C, M, C2), callret(I, V), ret(M, R), pt(R, C2, H, HC).
% contexts: a call at I pushes I and keeps the k most recent sites; heap contexts keep h
ctx(C) :- reach(_, C).
ctx(C) :- ctx([_|C]).
push(I, C, [I|T]) :- calls(I, C, _), k(K), K1 is K - 1, take(K1, C, T).
hctx(C, HC) :- ctx(C), h(N), take(N, C, HC).
take(0, C, []) :- ctx(C).
take(N, [], []) :- len(N), N > 0.
take(N, [X|C], [X|T]) :- ctx([X|C]), len(N), N > 0, N1 is N - 1, take(N1, C, T).
vpt(V, H) :- pt(V, _, H, _).
"""


# ----------------------------------------------------------------------------- MU puzzle
# Hofstadter's MIU system: the strings reachable from mi, up to length L.

def mu_programs(L):
    DEMAND = f"""
    str([m, i], 2).
    str(S, N) :- str(S0, N0), app(X, [i], S0), app(S0, [u], S), N is N0 + 1, N =< {L}.
    str([m|XX], N) :- str([m|X], N0), app(X, X, XX), N is N0 + N0 - 1, N =< {L}.
    str(S, N) :- str(S0, N0), app(X, [i, i, i|Y], S0), app(X, [u|Y], S), N is N0 - 2.
    str(S, N) :- str(S0, N0), app(X, [u, u|Y], S0), app(X, Y, S), N is N0 - 2.
    app([], L, L).
    app([H|T], L, [H|R]) :- app(T, L, R).
    """
    
    FULL = f"""
    str([m, i], 2).
    str(S, N) :- split(S0, X, [i]), str(S0, N0), cat(S0, [u], S), N is N0 + 1, N =< {L}.
    str([m|XX], N) :- str([m|X], N0), cat(X, X, XX), N is N0 + N0 - 1, N =< {L}.
    str(S, N) :- str(S0, N0), split(S0, X, [i, i, i|Y]), cat(X, [u|Y], S), N is N0 - 2.
    str(S, N) :- str(S0, N0), split(S0, X, [u, u|Y]), cat(X, Y, S), N is N0 - 2.
    % split(S, X, Y): S = X ++ Y, for the reachable strings S
    split(S, [], S) :- suffix(S).
    split([H|T], [H|X], Y) :- split(T, X, Y), suffix([H|T]).
    suffix(S) :- str(S, _).
    suffix(T) :- suffix([_|T]).
    % cat(X, Y, Z): Z = X ++ Y, for the pairs the rules ask for
    want(S0, [u]) :- str(S0, _).
    want(X, X) :- str([m|X], N), N + N - 1 =< {L}.
    want(X, [u|Y]) :- str(S0, _), split(S0, X, [i, i, i|Y]).
    want(X, Y) :- str(S0, _), split(S0, X, [u, u|Y]).
    want(T, Y) :- want([_|T], Y).
    cat([], Y, Y) :- want([], Y).
    cat([H|T], Y, [H|Z]) :- want([H|T], Y), cat(T, Y, Z).
    """
    
    return DEMAND, FULL


def mu_reference(L):
    seen, todo = {"mi"}, ["mi"]
    while todo:
        s = todo.pop(); nxt = []
        if s.endswith("i"):
            nxt.append(s + "u")
        nxt.append("m" + s[1:] * 2)
        for k in range(len(s)):
            if s[k:k + 3] == "iii":
                nxt.append(s[:k] + "u" + s[k + 3:])
            if s[k:k + 2] == "uu":
                nxt.append(s[:k] + s[k + 2:])
        for t in nxt:
            if len(t) <= L and t not in seen:
                seen.add(t); todo.append(t)
    return len(seen)


# ----------------------------------------------------------------------------- CHC safety
# CHC-COMP style loops as constrained Horn clauses: err derivable = unsafe.
# name: (domain it needs, unsafe?, program)
CHC_PROGS = {
    # x = 0; while (x < 100) x++;  assert x == 100            (safe)
    "counter": ("dbm", False, """
        inv(; X) :- X = 0.
        inv(; X1) :- inv(; X), X < 100, X1 is X + 1.
        err :- inv(; X), X >= 100, X != 100.
        err :- inv(; X), X > 100."""),
    # x = y = 0; while (*) { x++; y++ }; assert x == y           (safe; needs widening)
    "sync": ("dbm", False, """
        inv(; X, Y) :- X = 0, Y = 0.
        inv(; X1, Y1) :- inv(; X, Y), X1 is X + 1, Y1 is Y + 1.
        err :- inv(; X, Y), X >= Y + 1.
        err :- inv(; X, Y), Y >= X + 1."""),
    # x = 0; y = 50; while (*) { x++; y-- }; assert x + y == 50  (safe; an octagon)
    "octagon": ("oct", False, """
        inv(; X, Y) :- X = 0, Y = 50.
        inv(; X1, Y1) :- inv(; X, Y), X1 is X + 1, Y1 is Y - 1.
        err :- inv(; X, Y), X + Y >= 51.
        err :- inv(; X, Y), X + Y <= 49."""),
    # x = 0; while (*) { if (x < 10) x++ else x = 0 }; assert x <= 9   (unsafe: x reaches 10)
    "wrap": ("dbm", True, """
        inv(; X) :- X = 0.
        inv(; X1) :- inv(; X), X < 10, X1 is X + 1.
        inv(; X1) :- inv(; X), X >= 10, X1 = 0.
        err :- inv(; X), X >= 10."""),
    # two processes, Peterson-style counters: lock held by at most one (safe)
    "lock": ("dbm", False, """
        st(free ; A, B) :- A = 0, B = 0.
        st(held ; A2, B) :- st(free ; A, B), A2 is A + 1.
        st(free ; A2, B) :- st(held ; A, B), A >= 1, A2 is A - 1.
        err :- st(free ; A, B), A >= 1.
        err :- st(held ; A, B), A >= 2."""),
}
