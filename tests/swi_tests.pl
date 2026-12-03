% Test fixtures for library(gpu): the same rules as GPU programs and as tabled SWI-Prolog.
:- use_module(library(gpu)).
:- use_module(library(clpfd)).
:- discontiguous rules/2.
:- dynamic edge/2, alloc/2, assign/2, load/3, store/3, wedge/3.

rules(tc, [
    (path(X, Y) :- edge(X, Y)),
    (path(X, Z) :- path(X, Y), edge(Y, Z)),
    (node(X) :- edge(X, _)),
    (node(X) :- edge(_, X)),
    (unreach(X) :- node(X), \+ path(0, X), X \== 0),
    (fwd(X, Y) :- edge(X, Y), X < Y)
]).
rules(pta, [
    (pts(V, O) :- alloc(V, O)),
    (pts(V, O) :- assign(V, U), pts(U, O)),
    (hpts(O1, F, O2) :- store(U, F, V), pts(U, O1), pts(V, O2)),
    (pts(V, O2) :- load(V, U, F), pts(U, O1), hpts(O1, F, O2))
]).

rules(sp, [
    (dist(X, Y, min(D)) :- wedge(X, Y, D)),
    (dist(X, Z, min(D)) :- dist(X, Y, D1), wedge(Y, Z, D2), D is D1 + D2),
    (wide(X, Y, max(W)) :- wedge(X, Y, W)),
    (wide(X, Z, max(W)) :- wide(X, Y, W1), wedge(Y, Z, W2), W is min(W1, W2)),
    (near(X, Y) :- dist(X, Y, D), D + 1 =< 6),
    (hop2(X, Z, S) :- wedge(X, Y, A), wedge(Y, Z, B), S is A * 2 + B, S < 20)
]).

setup(Name) :- rules(Name, Rules), gpu_program(Name, Rules).

% reference: SWI-Prolog tabling
:- table r_path/2, r_pts/2, r_hpts/3.
:- table r_dist(_, _, min), r_wide(_, _, max).
r_dist(X, Y, D) :- wedge(X, Y, D).
r_dist(X, Z, D) :- r_dist(X, Y, D1), wedge(Y, Z, D2), D is D1 + D2.
r_wide(X, Y, W) :- wedge(X, Y, W).
r_wide(X, Z, W) :- r_wide(X, Y, W1), wedge(Y, Z, W2), W is min(W1, W2).
r_near(X, Y) :- r_dist(X, Y, D), D + 1 =< 6.
r_hop2(X, Z, S) :- wedge(X, Y, A), wedge(Y, Z, B), S is A * 2 + B, S < 20.
sp_assert(Fact) :- gpu_assert(sp, Fact), assertz(Fact), abolish_all_tables.
:- discontiguous r_pts/2.
r_path(X, Y) :- edge(X, Y).
r_path(X, Z) :- r_path(X, Y), edge(Y, Z).
r_node(X) :- edge(X, _) ; edge(_, X).
r_unreach(X) :- setof(N, r_node(N), Ns), member(X, Ns), \+ r_path(0, X), X \== 0.
r_fwd(X, Y) :- edge(X, Y), X < Y.
r_pts(V, O) :- alloc(V, O).
r_pts(V, O) :- assign(V, U), r_pts(U, O).
r_hpts(O1, F, O2) :- store(U, F, V), r_pts(U, O1), r_pts(V, O2).
r_pts(V, O2) :- load(V, U, F), r_pts(U, O1), r_hpts(O1, F, O2).

% sorted solution sets of a GPU goal and its reference
same(Goal, Ref) :-
    term_variables(Goal, Vs),
    findall(Vs, Goal, L1), msort(L1, S1),
    findall(Vs, Ref, L2), sort(L2, S2),
    S1 == S2.

% logical update view: an update made while path(0, Y) is being enumerated is not seen
luv(Before, During, After) :-
    findall(Y, path(0, Y), Before),
    nb_setval(luv_done, false),
    findall(Y, ( path(0, Y),
                 (   nb_getval(luv_done, false)
                 ->  nb_setval(luv_done, true), gpu_assert(tc, edge(0, 999))
                 ;   true
                 ) ),
            During),
    findall(Y, path(0, Y), After).

% like luv/3, but the update is also evaluated (incrementally) while the first query is open
luv_eval(C, Before, During, Seen) :-
    findall(Y, path(0, Y), Before),
    nb_setval(luv_done, false),
    findall(Y, ( path(0, Y),
                 (   nb_getval(luv_done, false)
                 ->  nb_setval(luv_done, true), gpu_assert(tc, edge(0, C)),
                     ( path(0, C) -> nb_setval(luv_seen, true) ; nb_setval(luv_seen, false) )
                 ;   true
                 ) ),
            During),
    nb_getval(luv_seen, Seen).

% assert a fact on both sides
both_assert(Fact) :- gpu_assert(tc, Fact), assertz(Fact), abolish_all_tables.
pta_assert(Fact) :- gpu_assert(pta, Fact), assertz(Fact), abolish_all_tables.

rules(cnt, [
    (np(X, Y, sum(N)) :- dedge(X, Y), N = 1),
    (np(X, Z, sum(N)) :- np(X, Y, N1), dedge(Y, Z), N = N1),
    (often(X, Y) :- np(X, Y, N), N >= 3)
]).
:- dynamic dedge/2.

rules(prob, [
    (visit(X, sum(P)) :- start(X, P)),
    (visit(Y, sum(P)) :- visit(X, P1), trans(X, Y, W), P is P1 * W),
    (often(X) :- visit(X, P), P > 0.5)
]).
:- dynamic trans/3, start/2.

% ---------------------------------------------------------------- demand mode and gpu_batch/1
:- dynamic dedge/2.
setup_demand :-
    gpu_program(dtc, text("
        path(X, Y) :- dedge(X, Y).
        path(X, Z) :- path(X, Y), dedge(Y, Z).
        node(X) :- dedge(X, _).
        node(Y) :- dedge(_, Y).
        lonely(X) :- node(X), \\+ path(X, _).
        far(X, max(N)) :- hops(X, _, N).
        hops(X, Y, min(N)) :- dedge(X, Y), N = 1.
        hops(X, Z, min(N)) :- hops(X, Y, N0), dedge(Y, Z), N is N0 + 1.
    "), [demand(true)]),
    gpu_program(ftc, text("
        fpath(X, Y) :- dedge(X, Y).
        fpath(X, Z) :- fpath(X, Y), dedge(Y, Z).
    ")),
    gpu_load(dtc, dedge/2), gpu_load(ftc, dedge/2).
% (fpath/2: the same relation, as a complete model)
% searches whose branches call the GPU (one after another in each branch)
two_hop(X, Z) :- node(X), path(X, Y), path(Y, Z).
two_hop_ref(X, Z) :- node(X), fpath(X, Y), fpath(Y, Z).
