
:- use_module(library(gpu)).
:- dynamic par/2, q/1.
:- table tsg/2.
tsg(X, Y) :- par(X, P), par(Y, P), X \== Y.
tsg(X, Y) :- par(X, A), tsg(A, B), par(Y, B).
sgms(G, T, N) :- statistics(walltime, [T0, _]), aggregate_all(count, G, N), statistics(walltime, [T1, _]), T is T1 - T0.
sgprog("sg(X, Y) :- par(X, P), par(Y, P), X != Y. sg(X, Y) :- par(X, A), sg(A, B), par(Y, B). cnt(X, sum(N)) :- sg(X, Y), N = 1.").
sg_run(Full, Tab, R) :- findall(V, q(V), Vs), sgprog(T),
    ( Full == yes -> gpu_program(sgfull, text(T)), gpu_load(sgfull, par/2),
      sgms((member(V, Vs), gpu:gpu_call(sgfull, cnt, [V, _])), TF, _) ; TF = none ),
    gpu_program(sgdem, text(T), [demand(true)]), gpu_load(sgdem, par/2),
    sgms(gpu_batch((member(V, Vs), cnt(V, _))), TB, _),
    ( Tab == yes -> abolish_all_tables, sgms((member(V, Vs), aggregate_all(count, tsg(V, _), _)), TT, _) ; TT = none ),
    R = [[full, TF, 0], [batch, TB, 0], [tabling, TT, 0]].
