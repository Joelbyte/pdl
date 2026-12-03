/*  SWI-Prolog baselines for bench/bench_paradigms.py: the same problems as plain Prolog,
    tabled Prolog, or CLP(FD) search (library(fastfd)).

        swipl baselines.pl Goal      prints the answer and the CPU seconds
*/
:- use_module('../../fastfd/fastfd').
:- use_module(library(lists)).
:- use_module(library(apply)).

% N-queens, all solutions, by fastfd search
queens_count(N, C) :-
    aggregate_all(count, queens(N, _), C).
queens(N, Qs) :-
    length(Qs, N), Qs ins 1..N, safe(Qs), labeling([ff], Qs).
safe([]).
safe([Q|Qs]) :- no_attack(Q, Qs, 1), safe(Qs).
no_attack(_, [], _).
no_attack(Q, [Q1|Qs], D) :-
    Q #\= Q1, abs(Q - Q1) #\= D, D1 is D + 1, no_attack(Q, Qs, D1).

% naive reverse
nrev([], []).
nrev([H|T], R) :- nrev(T, RT), append(RT, [H], R).
nrev_len(N, L) :- numlist(1, N, Xs), nrev(Xs, R), length(R, L).

% towers of Hanoi with the list of moves
hanoi(0, _, _, _, []) :- !.
hanoi(N, A, B, C, M) :- N1 is N - 1, hanoi(N1, A, C, B, M1), hanoi(N1, C, B, A, M2), append(M1, [A-B|M2], M).
hanoi_len(N, L) :- hanoi(N, a, b, c, M), length(M, L).

% tak, tabled (XSB's benchmark)
:- table tak/4.
tak(X, Y, Z, A) :- X =< Y, !, Z = A.
tak(X, Y, Z, A) :- X1 is X - 1, tak(X1, Y, Z, A1), Y1 is Y - 1, tak(Y1, Z, X, A2),
    Z1 is Z - 1, tak(Z1, X, Y, A3), tak(A1, A2, A3, A).

% MU puzzle, tabled: strings reachable from mi up to length L
:- table mu/2.
mu_count(L, C) :- abolish_all_tables, nb_setval(mu_l, L), aggregate_all(count, mu(_, _), C).
mu([m, i], 2).
mu(S, N) :- mu(S0, N0), nb_getval(mu_l, L), N is N0 + 1, N =< L, append(_, [i], S0), append(S0, [u], S).
mu([m|XX], N) :- mu([m|X], N0), nb_getval(mu_l, L), N is 2 * N0 - 1, N =< L, append(X, X, XX).
mu(S, N) :- mu(S0, N0), append(X, [i, i, i|Y], S0), append(X, [u|Y], S), N is N0 - 2.
mu(S, N) :- mu(S0, N0), append(X, [u, u|Y], S0), append(X, Y, S), N is N0 - 2.

% symbolic differentiation (van Roy)
d(U + V, X, DU + DV) :- !, d(U, X, DU), d(V, X, DV).
d(U - V, X, DU - DV) :- !, d(U, X, DU), d(V, X, DV).
d(U * V, X, DU * V + U * DV) :- !, d(U, X, DU), d(V, X, DV).
d(U / V, X, (DU * V - U * DV) / (^(V, 2))) :- !, d(U, X, DU), d(V, X, DV).
d(^(U, N), X, DU * N * (^(U, N1))) :- integer(N), !, N1 is N - 1, d(U, X, DU).
d(-(U), X, -(DU)) :- !, d(U, X, DU).
d(exp(U), X, exp(U) * DU) :- !, d(U, X, DU).
d(log(U), X, DU / U) :- !, d(U, X, DU).
d(X, X, 1) :- !.
d(_, _, 0).

:- initialization(main, main).
main :-
    current_prolog_flag(argv, [A|_]),
    term_string(G0, A, [variable_names(Vs)]),
    statistics(cputime, T0),
    (   call(G0) -> statistics(cputime, T1), T is T1 - T0,
        ( memberchk('Answer' = Ans, Vs) -> true ; Ans = true ),
        format("~q\t~6f~n", [Ans, T])
    ;   format("fail\t0~n")
    ).
