/*  0/1 knapsack with side constraints: the GPU computes a dynamic-programming bound, fastfd
    searches.

    Plain 0/1 knapsack is a (max, +) dynamic program (examples/lp/knapsack/knapsack.lp). Side
    constraints - here conflicts: pairs of items not both taken - break the dynamic program
    but not its use as a bound: without the conflicts,

        bound(I, C) = the best value of items I..N within capacity C

    is an upper bound on what the items I..N can still add. The GPU derives the whole table
    (one recursive weighted stratum); fastfd's branch and bound gets it through element/3:
    with R_I the capacity left before item I and P_I the value taken so far,

        P_I + bound(I, R_I) #>= Value        for every I,

    so a branch dies as soon as even the relaxation cannot beat the best solution found.

        ?- knapsack([3,4,5], [4,5,7], 8, [1-3], Xs, V).        % items 1 and 3 conflict
        Xs = [0, 1, 0]... (the optimum)

    The bound's rules are the text file knapsack_bound.lp; each instance is a list of facts (the
    items and the capacity), built here.

    Start with  pdl-swipl examples/lp/knapsack_bound/knapsack_bound.pl  (or python -m pdl.swi ...).
*/
%! app knapsack_bound.view
:- use_module(library(gpu)).
:- use_module('../../../fastfd/fastfd').
:- use_module(library(lists)).
:- use_module(library(apply)).
:- use_module(library(pairs)).

%!  knapsack(+Weights, +Values, +Capacity, +Conflicts, -Xs, -Value) is semidet.
%
%   Xs: 0/1 per item, Value: their total value, maximal under the capacity and the
%   conflicts (I-J pairs of 1-based item numbers, or [I, J] lists). With the GPU bound.

knapsack(Ws, Us, K, Conflicts, Xs, V) :-
    gpu_bounds(Ws, Us, K, Bounds),
    model(Ws, Us, K, Conflicts, Xs, V),
    length(Ws, N),
    prefix_bounds(Ws, Us, Xs, Bounds, K, 0, V, N),
    once(labeling([max(V)], Xs)).

%!  knapsack_plain(+Weights, +Values, +Capacity, +Conflicts, -Xs, -Value) is semidet.
%   The same without the bound: fastfd alone.

knapsack_plain(Ws, Us, K, Conflicts, Xs, V) :-
    model(Ws, Us, K, Conflicts, Xs, V),
    once(labeling([max(V)], Xs)).

model(Ws, Us, K, Conflicts, Xs, V) :-
    length(Ws, N), length(Xs, N), Xs ins 0..1,
    scalar_product(Ws, Xs, #=<, K),
    scalar_product(Us, Xs, #=, V),
    conflicts(Conflicts, Xs).

conflicts([], _).
conflicts([C|Cs], Xs) :-
    ( C = I-J -> true ; C = [I, J] ),                 % (I-J, or [I, J] from Python)
    nth1(I, Xs, A), nth1(J, Xs, B), A + B #=< 1,
    conflicts(Cs, Xs).

% bound(I, C) for I = 1..N (lists indexed by C + 1), from the GPU: knapsack_bound.lp's table
gpu_bounds(Ws, Us, K, Bounds) :-
    length(Ws, N),
    findall(item(I, W, U), ( nth1(I, Ws, W), nth1(I, Us, U) ), Items),
    gpu_program(kbound, ['knapsack_bound.lp', [cap(K)|Items]]),
    findall(I-C-B, bound(I, C, B), Triples0),
    msort(Triples0, Triples),
    group_rows(Triples, 1, N, Bounds).

group_rows(_, I, N, []) :- I > N, !.
group_rows(Ts, I, N, [Row|Rows]) :-
    take_row(Ts, I, Row, Rest),
    I1 is I + 1,
    group_rows(Rest, I1, N, Rows).

take_row([I-_-B|Ts], I, [B|Bs], Rest) :- !, take_row(Ts, I, Bs, Rest).
take_row(Ts, _, [], Ts).

% R: capacity left before item I; P: value so far
prefix_bounds([], [], [], [], _, _, _, _).
prefix_bounds([W|Ws], [U|Us], [X|Xs], [Row|Rows], R, P, V, N) :-
    Idx #= R + 1,
    element(Idx, Row, B),
    P + B #>= V,
    R1 #= R - W * X, R1 #>= 0,
    P1 #= P + U * X,
    prefix_bounds(Ws, Us, Xs, Rows, R1, P1, V, N).
