% 22 - Stages: recursion through negation and aggregates, a stage at a time
%
% Some computations go in rounds - compute all solutions, combine, compute all solutions,
% combine, ... - where combining compares a count, negates, or keeps a best value of the
% previous round. In one recursion that is not Datalog (no stratification orders it). But if
% every predicate of the recursion takes the round as its FIRST argument, and every rule
% reads either its own round or the one before (T1 = T + 1), pdl evaluates round after round,
% each an ordinary stratified program over the finished previous one (XY-stratification).
% The rounds stop when one derives nothing - or, if the rules only step the round (no
% T < 10 anywhere), when one derives exactly what the one before did.

% Pictures for pdl web (python -m pdl.web; see pdl/web/views.py):
%! view grid alive t=1 x=2 y=3
%! view chart value x=1 key=2 y=3
%! app 22_stages.view

% ---------------------------------------------------------------- the Game of Life
% A cell is born with 3 live neighbours and survives with 2 or 3: the next generation
% compares a count of the current one.
d(0). d(1). d(2).
nb(DX, DY) :- d(DX), d(DY), DX + 3 * DY =\= 4.
:- table cnt(_, _, _, sum).
cnt(T, X, Y, N) :- alive(T, X0, Y0), nb(DX, DY), X is X0 + DX - 1, Y is Y0 + DY - 1, N = 1.
alive(T1, X, Y) :- cnt(T, X, Y, 3), T < 4, T1 is T + 1.
alive(T1, X, Y) :- alive(T, X, Y), cnt(T, X, Y, 2), T < 4, T1 is T + 1.

% a glider: after 4 generations the same shape, one cell further down and to the right
alive(0, 6, 5). alive(0, 7, 6). alive(0, 5, 7). alive(0, 6, 7). alive(0, 7, 7).

% ?- alive(4, X, Y).
%    X = 6, Y = 8 ;
%    X = 7, Y = 6 ;
%    X = 7, Y = 8 ;
%    X = 8, Y = 7 ;
%    X = 8, Y = 8.

% ---------------------------------------------------------------- value iteration
% A robot on a corridor of 5 cells wants to reach cell 4 (reward 1); a step goes the way
% it chose with 80%, the other way with 20% (into a wall: it stays). The value of a cell
% after T + 1 sweeps: the best action's expected reward, from the values after T sweeps (a
% sum under a max).
step(S, A, S2, 0.8) :- cell(S), dir(A, D), S < 4, S2 is min(max(S + D, 1) - 1, 4).
step(S, A, S2, 0.2) :- cell(S), dir(A, D), S < 4, S2 is min(max(S + 2 - D, 1) - 1, 4).
cell(0). cell(1). cell(2). cell(3). cell(4).
dir(left, 0). dir(right, 2).
reward(4, 1.0).
:- table value(_, _, max).
value(0, S, V) :- cell(S), V = 0.0.
sweep(T) :- value(T, _, _).
:- table q(_, _, _, sum).
q(T, S, A, Q) :- sweep(T), step(S, A, S2, P), reward(S2, R), Q is P * R.
q(T, S, A, Q) :- step(S, A, S2, P), value(T, S2, V0), Q is 0.9 * P * V0.
value(T1, S, V) :- q(T, S, _, V), T1 is T + 1, T < 20.
policy(S, A) :- value(20, S, V), q(19, S, A, V).

% ?- value(20, S, V).
%    S = 0, V = 0.6034953 ;
%    S = 1, V = 0.6873903 ;
%    S = 2, V = 0.8038985 ;
%    S = 3, V = 0.9446955.
% ?- policy(S, A).
%    S = 0, A = right ;
%    S = 1, A = right ;
%    S = 2, A = right ;
%    S = 3, A = right.

% (examples/gpu/chomp/chomp.lp solves a game by retrograde analysis this way, and
% examples/simulation/life/life.lp runs a 256 x 256 board for 100 generations, with a page to
% draw on.)
