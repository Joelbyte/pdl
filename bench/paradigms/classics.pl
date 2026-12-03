:- use_module(library(gpu)).
:- use_module(library(clpfd), []).

nrev_rules([ app([], L, L),
             (app([H|T], L, [H|R]) :- app(T, L, R)),
             nrev([], []),
             (nrev([H|T], R) :- nrev(T, RT), app(RT, [H], R)) ]).

% symbolic differentiation (van Roy's deriv benchmark: ops8, divide10, log10, times10)
deriv_rules([ (d(U + V, X, DU + DV) :- d(U, X, DU), d(V, X, DV)),
              (d(U - V, X, DU - DV) :- d(U, X, DU), d(V, X, DV)),
              (d(U * V, X, DU * V + U * DV) :- d(U, X, DU), d(V, X, DV)),
              (d(U / V, X, (DU * V - U * DV) / (^(V, 2))) :- d(U, X, DU), d(V, X, DV)),
              (d(^(U, N), X, DU * N * (^(U, N1))) :- integer(N), N1 is N - 1, d(U, X, DU)),
              (d(-(U), X, -(DU)) :- d(U, X, DU)),
              (d(exp(U), X, exp(U) * DU) :- d(U, X, DU)),
              (d(log(U), X, DU / U) :- d(U, X, DU)),
              d(X, X, 1),
              (d(C, X, 0) :- atomic(C), C \== X) ]).

hanoi_rules([ hanoi(0, _, _, _, []),
              (hanoi(N, A, B, C, M) :- N > 0, N1 is N - 1, hanoi(N1, A, C, B, M1),
                                       hanoi(N1, C, B, A, M2), app(M1, [A-B|M2], M)),
              app([], L, L),
              (app([H|T], L, [H|R]) :- app(T, L, R)) ]).

% tak, shifted by 10 so that every value stays non-negative
tak_rules([ (tak(X, Y, Z, A) :- X =< Y, Z = A),
            (tak(X, Y, Z, A) :- X > Y, X1 is X - 1, tak(X1, Y, Z, A1), Y1 is Y - 1,
                                tak(Y1, Z, X, A2), Z1 is Z - 1, tak(Z1, X, Y, A3),
                                tak(A1, A2, A3, A)) ]).
