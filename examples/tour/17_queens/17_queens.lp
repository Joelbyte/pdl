% 17 - A larger problem: counting N-queens solutions, three ways
%
% CSPLib problem 54. The same problem in three encodings shows what each feature costs
% (bench/results_paradigms.md has the numbers for N up to 13):
%   q/5: a dynamic program over sets of used columns and diagonals, counting with sum:
%        the states of a row are merged, so it never lists the solutions (fastest);
%   p/2: the placements as lists, built and checked bottom-up (complete evaluation);
%   11_demand.lp: the Prolog programmer's version, answered on demand.
% Change the 8s to try other sizes (time(Goal) reports how long a query took).
%! app 17_queens.view

:- op(700, xfx, notin).

col(0). col(1). col(2). col(3). col(4). col(5). col(6). col(7).

:- table q(_, _, _, _, sum).
q(0, {}, {}, {}, N) :- col(0), N = 1.
q(R2, C2, A2, B2, N) :- q(R, C, A, B, N0), R < 8, col(X), X notin C,
    Y is X + R, Y notin A, Z is X + 8 - R, Z notin B,
    R2 is R + 1, C2 is C \/ {X}, A2 is A \/ {Y}, B2 is B \/ {Z}, N = N0.
:- table solutions(sum).
solutions(N) :- q(8, _, _, _, N0), N = N0.

% ?- solutions(N).
%    N = 92.

% the placements themselves, as lists of columns (row 8 first)
p(0, []) :- col(0).
p(R2, [X|L]) :- p(R, L), R < 8, col(X), safe(X, L, 1), R2 is R + 1.
safe(X, [], D) :- col(X), dist(D).
safe(X, [Y|L], D) :- p(_, [Y|L]), col(X), dist(D), D1 is D + 1, safe(X, L, D1),
                     X \= Y, X =\= Y + D, Y =\= X + D.
dist(1). dist(2). dist(3). dist(4). dist(5). dist(6). dist(7). dist(8).

% ?- aggregate_all(count, p(8, _), N).
%    N = 92.

% ?- p(8, [0, 4|L]).
%    L = [7, 5, 2, 6, 1, 3].
