% 12 - Symbolic computation: terms, type tests and demand
%
% Symbolic differentiation (after van Roy's deriv benchmark), with the operators written
% as functors: plus/2, times/2, pow/2, exp/1, ln/1. In a text program, + and * are
% arithmetic; Prolog clause lists keep Prolog's operators (19_swi.pl). d/3 builds new
% terms, so it is answered on demand: d(Expr, x, D) derives what that Expr needs.

d(plus(U, V), X, plus(DU, DV)) :- d(U, X, DU), d(V, X, DV).
d(times(U, V), X, plus(times(DU, V), times(U, DV))) :- d(U, X, DU), d(V, X, DV).
d(pow(U, N), X, times(times(N, pow(U, N1)), DU)) :- integer(N), N > 0, N1 is N - 1, d(U, X, DU).
d(exp(U), X, times(exp(U), DU)) :- d(U, X, DU).
d(ln(U), X, times(inv(U), DU)) :- d(U, X, DU).
d(X, X, 1) :- atom(X).
d(C, X, 0) :- atomic(C), C \= X.

% ?- d(plus(pow(x, 3), times(2, x)), x, D).
%    D = plus(times(times(3, pow(x, 2)), 1), plus(times(0, x), times(2, 1))).

% ?- d(exp(times(x, x)), x, D).
%    D = times(exp(times(x, x)), plus(times(1, x), times(x, 1))).

% simplification, bottom-up over the subterms of a given term: s(T, S) for every subterm
% T of a term to simplify (taken apart: no unbounded building)
todo(plus(times(0, x), times(1, plus(y, 0)))).
sub(T) :- todo(T).
sub(A) :- sub(plus(A, _)).
sub(B) :- sub(plus(_, B)).
sub(A) :- sub(times(A, _)).
sub(B) :- sub(times(_, B)).
s(T, T) :- sub(T), atomic(T).
s(T, S) :- sub(T), T = plus(A, B), s(A, SA), s(B, SB), sp(SA, SB, S).
s(T, S) :- sub(T), T = times(A, B), s(A, SA), s(B, SB), st(SA, SB, S).
sp(0, B, B) :- val(B).
sp(A, 0, A) :- val(A), A \= 0.
sp(A, B, plus(A, B)) :- val(A), val(B), A \= 0, B \= 0.
st(0, B, 0) :- val(B).
st(A, 0, 0) :- val(A), A \= 0.
st(1, B, B) :- val(B), B \= 0.
st(A, 1, A) :- val(A), A \= 0, A \= 1.
st(A, B, times(A, B)) :- val(A), val(B), A \= 0, A \= 1, B \= 0, B \= 1.
val(V) :- s(_, V).
val(T) :- sub(T), atomic(T).

% ?- todo(T), s(T, S).
%    T = plus(times(0, x), times(1, plus(y, 0))), S = y.
goal(exp(times(x, x))).
goal(plus(pow(x, 3), times(2, x))).
ans(E, D) :- goal(E), d(E, x, D).
#show ans/2.
