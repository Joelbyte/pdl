% Divisors, and partitions: two small lattices, their Hasse diagrams, and their laws
%
% An order is a lattice when every two elements have a least upper bound (their join) and a
% greatest lower bound (their meet). The rules start from the order alone - the divisors of
% n under divisibility, or the partitions of {1, 2, 3, 4} under refinement - and find the
% covers (the Hasse diagram's edges: x below y with nothing in between), each element's rank
% (its height: the longest chain below it), joins and meets, atoms and join-irreducibles, and
% check the laws: is it a lattice, distributive, modular? A failing law comes with a witness:
% the three elements that break it.
%
% use(divisors) below: the divisors of 60, a distributive lattice (gcd and lcm). Change it to
% use(partitions): 15 partitions, a lattice that is neither distributive nor modular.

%! view hasse cover rank label
%! app divisors.view

use(divisors).
n(60).

% ---------------------------------------------------------------- the two orders
% the divisors of n; x ≤ y iff x divides y
elem(D) :- use(divisors), n(N), between(1, N, D), N mod D =:= 0.
leq(X, Y) :- use(divisors), elem(X), elem(Y), Y mod X =:= 0.
label(D, T) :- use(divisors), elem(D), number_string(D, T).

% the partitions of {1, 2, 3, 4}, as restricted growth strings p(A, B, C, D): element i is in
% block number Ai, blocks numbered as they first appear. p ≤ q iff p refines q: elements in a
% block of p are in a block of q.
elem(p(0, B, C, D)) :- use(partitions), between(0, 1, B), M2 is B + 1, between(0, M2, C),
    M3 is max(B, C) + 1, between(0, M3, D).
apart(P, Q) :- elem(P), elem(Q), at(P, I, X), at(P, J, X), at(Q, I, U), at(Q, J, V), U =\= V.
leq(P, Q) :- use(partitions), elem(P), elem(Q), \+ apart(P, Q).
at(P, 1, A) :- elem(P), P = p(A, _, _, _).
at(P, 2, B) :- elem(P), P = p(_, B, _, _).
at(P, 3, C) :- elem(P), P = p(_, _, C, _).
at(P, 4, D) :- elem(P), P = p(_, _, _, D).
% its label, block by block: 12|34
block(P, K, S) :- elem(P), between(0, 3, K), bit(P, K, 1, A), bit(P, K, 2, B), bit(P, K, 3, C),
    bit(P, K, 4, D), string_concat(A, B, AB), string_concat(C, D, CD), string_concat(AB, CD, S), S \== "".
bit(P, K, I, S) :- at(P, I, K), number_string(I, S).
bit(P, K, I, "") :- elem(P), between(0, 3, K), between(1, 4, I), \+ at(P, I, K).
upto(P, 0, S) :- block(P, 0, S).
upto(P, K1, T) :- upto(P, K, S), K1 is K + 1, block(P, K1, B), string_concat(S, "|", S1), string_concat(S1, B, T).
label(P, T) :- use(partitions), upto(P, K, T), K1 is K + 1, \+ block(P, K1, _).

% ---------------------------------------------------------------- the Hasse diagram
lt(X, Y) :- leq(X, Y), X \== Y.
cover(X, Y) :- lt(X, Y), \+ inbetween(X, Y).
inbetween(X, Y) :- lt(X, Z), lt(Z, Y).
bottom(X) :- elem(X), \+ has_below(X).
has_below(X) :- lt(_, X).
:- table rank(_, max).
rank(X, 0) :- bottom(X).
rank(Y, R) :- cover(X, Y), rank(X, R0), R is R0 + 1.

% ---------------------------------------------------------------- joins, meets, the laws
upper(X, Y, Z) :- leq(X, Z), leq(Y, Z).
lower(X, Y, Z) :- leq(Z, X), leq(Z, Y).
join(X, Y, Z) :- upper(X, Y, Z), \+ not_least(X, Y, Z).
not_least(X, Y, Z) :- upper(X, Y, Z), upper(X, Y, W), \+ leq(Z, W).
meet(X, Y, Z) :- lower(X, Y, Z), \+ not_greatest(X, Y, Z).
not_greatest(X, Y, Z) :- lower(X, Y, Z), lower(X, Y, W), \+ leq(W, Z).
no_join(X, Y) :- elem(X), elem(Y), \+ has_join(X, Y).
has_join(X, Y) :- join(X, Y, _).
no_meet(X, Y) :- elem(X), elem(Y), \+ has_meet(X, Y).
has_meet(X, Y) :- meet(X, Y, _).
lattice :- \+ not_lattice.
not_lattice :- no_join(_, _).
not_lattice :- no_meet(_, _).
% distributive: x ∧ (y ∨ z) = (x ∧ y) ∨ (x ∧ z); a failure is the witness (x, y, z)
undistributive(X, Y, Z) :- join(Y, Z, J), meet(X, J, L), meet(X, Y, A), meet(X, Z, B), join(A, B, R), L \== R.
distributive :- lattice, \+ some_undistributive.
some_undistributive :- undistributive(_, _, _).
% modular: x ≤ z implies x ∨ (y ∧ z) = (x ∨ y) ∧ z; a failure is a pentagon x < z, y
unmodular(X, Y, Z) :- lt(X, Z), meet(Y, Z, M), join(X, M, L), join(X, Y, J), meet(J, Z, R), L \== R.
modular :- lattice, \+ some_unmodular.
some_unmodular :- unmodular(_, _, _).
% atoms (just above the bottom), join-irreducibles (exactly one element just below)
lattice_atom(X) :- bottom(B), cover(B, X).
:- table below_count(_, sum).
below_count(Y, 1) :- cover(_, Y).
join_irreducible(X) :- below_count(X, 1).

% ?- lattice.
%    true.
% ?- distributive.
%    true.
% ?- modular.
%    true.
% ?- lattice_atom(X).
%    X = 2 ;
%    X = 3 ;
%    X = 5.
% ?- join_irreducible(X).
%    X = 2 ;
%    X = 3 ;
%    X = 4 ;
%    X = 5.
% ?- join(4, 6, Z), meet(4, 6, W).
%    Z = 12, W = 2.
% ?- aggregate_all(count, cover(_, _), N).
%    N = 20.
