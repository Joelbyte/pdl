% 16 - Weighted tables: a semiring value per assignment
%
% A finite-domain constraint can carry a value per assignment (max, min or sum, as in an
% aggregated head): a whole table of a dynamic program in one stored tuple.

% Pictures for pdl web (python -m pdl.web; see pdl/web/views.py):
%! view grid best x=2 y=1 value=3
%! view grid ways x=2 y=1 value=3
%! view chart subsets x=1 y=2
%! view chart fewest x=1 y=2
%! app 16_tables.view

% @manual tables model opt/1 subsets/2 fewest/2   (the manual prints these lines, and their model)
:- use_module(library(clpfd)).

:- domain(fd(11)).

item(1, 3, 4). item(2, 4, 5). item(3, 2, 3). item(4, 5, 8).   % item(I, Weight, Value)

% (max, +): 0/1 knapsack with capacity 10; best(I, W, V): the best value of items 1..I
% of total weight W
:- table best(_, _, max).
:- constrained(best(_, #, _)).
best(0, W, V) :- W #= 0, V = 0.
best(I, W, V) :- item(I, _, _), I0 is I - 1, best(I0, W, V).
best(I, W, V) :- item(I, WI, VI), I0 is I - 1, best(I0, W0, V0), W is W0 + WI, V is V0 + VI.
:- table opt(max).
opt(V) :- best(4, _, V).
% @end

% ?- opt(V).
%    V = 15.

% @manual tables   (part 2)
% counting: the number of subsets of each total weight
:- table ways(_, _, sum).
:- constrained(ways(_, #, _)).
ways(0, W, N) :- W #= 0, N = 1.
ways(I, W, N) :- item(I, _, _), I0 is I - 1, ways(I0, W, N).
ways(I, W, N) :- item(I, WI, _), I0 is I - 1, ways(I0, W0, N), W is W0 + WI.
:- table subsets(_, sum).
:- constrained(subsets(#, _)).
subsets(W, N) :- ways(4, W, N).
% @end

% ?- subsets(W, N).
%    W = 0, N = 1 ;
%    W = 2, N = 1 ;
%    W = 3, N = 1 ;
%    W = 4, N = 1 ;
%    W = 5, N = 2 ;
%    W = 6, N = 1 ;
%    W = 7, N = 2 ;
%    W = 8, N = 1 ;
%    W = 9, N = 2 ;
%    W = 10, N = 1.

% @manual tables   (part 3)
% (min, +) through a cycle: the fewest coins (of 3 and 4) for each amount up to 10
coin(3). coin(4).
:- table fewest(_, min).
:- constrained(fewest(#, _)).
fewest(A, K) :- A #= 0, K = 0.
fewest(A, K) :- fewest(A0, K0), coin(C), A is A0 + C, K is K0 + 1.
% @end

% ?- fewest(A, K).
%    A = 0, K = 0 ;
%    A = 3, K = 1 ;
%    A = 4, K = 1 ;
%    A = 6, K = 2 ;
%    A = 7, K = 2 ;
%    A = 8, K = 2 ;
%    A = 9, K = 3 ;
%    A = 10, K = 3.
