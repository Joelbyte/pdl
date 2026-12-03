% Finite sets with (min, +) and counting: Held-Karp for a 4-city tour, and the number of
% Hamiltonian paths from city 0. path(S, X, C): from 0 through the cities S, ending at X.
%! app tsp.view

:- op(450, xfx, ..).
:- op(700, xfx, notin).

n(4).
dist(0,1,3). dist(0,2,4). dist(0,3,2). dist(1,2,2). dist(1,3,5). dist(2,3,3).
d(X,Y,C) :- dist(X,Y,C).
d(Y,X,C) :- dist(X,Y,C).
:- table path(_, _, min).
path({0}, 0, C) :- n(_), C = 0.
path(S2, Y, C) :- path(S, X, C0), d(X, Y, D), Y notin S, S2 is S \/ {Y}, C is C0 + D.
:- table tour(min).
tour(C) :- n(N), path(S, X, C0), S is {0..N - 1}, d(X, 0, D), C is C0 + D.
% the same closing step as a body aggregate
tour2(T) :- n(N), T is min(C0 + D : path(S, X, C0), S is {0..N - 1}, d(X, 0, D)).
:- table ham(_, _, sum).
ham({0}, 0, K) :- n(_), K = 1.
ham(S2, Y, K) :- ham(S, X, K), d(X, Y, _), Y notin S, S2 is S \/ {Y}.
:- table hamiltonian(sum).
hamiltonian(K) :- n(N), ham(S, _, K), S is {0..N - 1}.
:- show(tour/1). :- show(tour2/1). :- show(hamiltonian/1).
