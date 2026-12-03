% 09 - Finite sets
%
% A set of integers 0..60 is a value (a bitmask), usable as a key, a join column and a
% group of an aggregate. Set terms {}, {X, Y}, {A..B}; operators S \/ T, S /\ T, S \ T,
% card(S), min(S), max(S); tests X in S, X notin S, S subset T. Sets make subset dynamic
% programs direct (NP-hard problems on small instances).

% Pictures for pdl web (python -m pdl.web; see pdl/web/views.py):
%! view graph d nodes=member
%! app 09_sets.view

% cliques of a graph, grown in increasing vertex order; C: the vertices adjacent to all

% @manual sets model largest/1 member/2   (the manual prints these lines, and their model)
:- op(450, xfx, ..).
:- op(700, xfx, in).
:- op(700, xfx, notin).

nb(0, {1, 2}). nb(1, {0, 2, 3}). nb(2, {0, 1, 3}). nb(3, {1, 2, 4}). nb(4, {3}).
clique(V1, N) :- nb(X, N), V1 is {X}.
clique(S2, C2) :- clique(S, C), nb(Y, N), Y in C, Y > max(S), S2 is S \/ {Y}, C2 is C /\ N.
:- table largest(max).
largest(K) :- clique(S, _), K is card(S).
member(X, S) :- clique(S, _), largest(K), K is card(S), nb(X, _), X in S.
% @end

% ?- largest(K).
%    K = 3.

% (a set prints as its bitmask: {1, 2, 3} is 14)
% ?- member(X, S).
%    X = 0, S = 7 ;
%    X = 1, S = 7 ;
%    X = 1, S = 14 ;
%    X = 2, S = 7 ;
%    X = 2, S = 14 ;
%    X = 3, S = 14.

% the travelling salesman problem by Held-Karp: the cheapest path through the set S of
% cities, from city 0 to city V; then back to 0
d(0, 1, 3). d(0, 2, 4). d(0, 3, 2). d(1, 2, 1). d(1, 3, 5). d(2, 3, 2).
d(X, Y, C) :- d(Y, X, C).
n(4).
:- table hk(_, _, min).
hk({0}, 0, C) :- n(_), C = 0.
hk(S2, W, C) :- hk(S, V, C0), d(V, W, D), W notin S, S2 is S \/ {W}, C is C0 + D.
:- table tour(min).
tour(C) :- n(N), hk(S, V, C0), S is {0..N - 1}, d(V, 0, D), C is C0 + D.

% ?- tour(C).
%    C = 8.
