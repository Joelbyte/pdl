
:- use_module(library(gpu)).
:- dynamic e/2, q/1.
:- table tpath/2.
tpath(X, Y) :- e(X, Y).
tpath(X, Z) :- tpath(X, Y), e(Y, Z).
setup :-
    gpu_program(full, text("fpath(X, Y) :- e(X, Y). fpath(X, Z) :- fpath(X, Y), e(Y, Z).")),
    gpu_program(dem, text("path(X, Y) :- e(X, Y). path(X, Z) :- path(X, Y), e(Y, Z)."), [demand(true)]),
    gpu_load(full, e/2), gpu_load(dem, e/2).
ms(G, T, N) :- statistics(walltime, [T0, _]), aggregate_all(count, G, N), statistics(walltime, [T1, _]), T is T1 - T0.
run(Rows) :-
    findall(V, q(V), Vs),
    ms((member(V, Vs), fpath(V, _)), TF, NF),
    gpu_program(dem, text("path(X, Y) :- e(X, Y). path(X, Z) :- path(X, Y), e(Y, Z)."), [demand(true)]), gpu_load(dem, e/2),
    ms((member(V, Vs), path(V, _)), TD, ND),
    gpu_program(dem, text("path(X, Y) :- e(X, Y). path(X, Z) :- path(X, Y), e(Y, Z)."), [demand(true)]), gpu_load(dem, e/2),
    ms(gpu_batch((member(V, Vs), path(V, _))), TB, NB),
    abolish_all_tables,
    ms((member(V, Vs), tpath(V, _)), TT, NT),
    Rows = [[full, TF, NF], [demand, TD, ND], [batch, TB, NB], [tabling, TT, NT]].
