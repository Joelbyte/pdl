% 0/1 knapsack as dynamic programming in the (max, +) semiring. st(I, W, V): V is the best
% value of a choice among items 1..I of total weight W (the GPU derives every reachable
% (I, W) state in one recursive weighted stratum).
%! app knapsack.view
item(1, 5, 10). item(2, 4, 40). item(3, 6, 30). item(4, 3, 50).
cap(10). n(4).
:- table st(_, _, max).
st(0, 0, V) :- V = 0.
st(I, W, V) :- st(I0, W, V), I is I0 + 1, item(I, _, _).
st(I, W, V) :- st(I0, W0, V0), I is I0 + 1, item(I, Wi, Ui), cap(K),
                    W is W0 + Wi, W =< K, V is V0 + Ui.
:- table best(max).
best(V) :- n(N), st(N, _, V).
:- show(best/1).
