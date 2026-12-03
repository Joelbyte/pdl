% The bound of examples/lp/knapsack_bound/knapsack_bound.pl: 0/1 knapsack as a (max, +) dynamic
% program, run from the last item back. bound(I, C, V): V is the best value of items I..N within capacity
% C, the conflicts ignored - an upper bound on what items I..N can still add (the GPU derives
% the whole table, C = 0..cap, in one recursive weighted stratum).
% SWI-Prolog, on your own machine: pdl-swipl examples/lp/knapsack_bound/knapsack_bound.pl runs
% the whole program - Prolog searches with fastfd's branch and bound, these rules compute what
% it asks (library(gpu)). The page, here and in a browser, runs only these rules and needs no
% Prolog.
%! app knapsack_bound.view
:- dynamic item/3, cap/1.   % item(I, Weight, Value), cap(K) (given by knapsack_bound.pl, or by the page)
:- table last_item(max).
last_item(I) :- item(I, _, _).
top(T) :- last_item(N), T is N + 1.
cval(C) :- cap(K), between(0, K, C).
:- table bound(_, _, max).
bound(I, C, V) :- top(I), cval(C), V = 0.
bound(I, C, V) :- bound(I1, C, V), item(I, _, _), I1 is I + 1.
bound(I, C, V) :- bound(I1, C0, V0), item(I, W, U), I1 is I + 1, cap(K),
                  C is C0 + W, C =< K, V is V0 + U.
