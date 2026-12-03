% Weighted finite domains with float sums (sum-product): the distribution of a random walk
% on 0..5 that steps +1 with probability P(I) and stays otherwise.
%! app walk.view

:- use_module(library(clpfd)).

:- domain(fd(6)).
p(1,0.5). p(2,0.25). p(3,0.75).
:- table pos(_, _, sum).
:- constrained(pos(_, #, _)).
pos(0, X, Q) :- X #= 0, Q = 1.0.
pos(I, X, Q) :- p(I, P), I0 is I - 1, pos(I0, X, Q0), Q is Q0 * (1.0 - P).
pos(I, X, Q) :- p(I, P), I0 is I - 1, pos(I0, X0, Q0), X is X0 + 1, Q is Q0 * P.
:- table mean(_, sum).
mean(I, M) :- pos(I, X, Q), M is Q * X.
:- show(pos/3). :- show(mean/2).
