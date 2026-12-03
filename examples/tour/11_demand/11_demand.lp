% 11 - Prolog programs, evaluated on demand
%
% Programs that build terms without a bound - append/3, reverse - have infinitely many
% facts, so they cannot be evaluated completely. The toplevel notices this and answers
% each query on demand (magic sets): the bound arguments of the call become seed facts,
% and only what the call needs is derived, still set-at-a-time. (set_prolog_flag(demand,
% true / false / auto) chooses; the GPU pays off on wide calls, not on long chains.)

app([], L, L).
app([H|T], L, [H|R]) :- app(T, L, R).

rev([], []).
rev([H|T], R) :- rev(T, RT), app(RT, [H], R).

len([], 0).
len([_|T], N) :- len(T, N0), N is N0 + 1.

member(X, [X|_]).
member(X, [_|T]) :- member(X, T).

% all the ways to split a list: one call, every answer at once
% ?- app(X, Y, [1, 2, 3]).
%    X = [1, 2, 3], Y = [] ;
%    X = [1, 2], Y = [3] ;
%    X = [1], Y = [2, 3] ;
%    X = [], Y = [1, 2, 3].

% ?- rev([a, b, c, d], R).
%    R = [d, c, b, a].

% ?- len([x, y, z], N).
%    N = 3.

% ?- member(X, [c, a, b]), X \= a.
%    X = b ;
%    X = c.

% the N-queens problem as a Prolog programmer writes it (one call answers all placements)
queens(0, []).
queens(R, [X|L]) :- R > 0, R1 is R - 1, queens(R1, L), col(X), safe(X, L, 1).
safe(_, [], _).
safe(X, [Y|L], D) :- X \= Y, X =\= Y + D, Y =\= X + D, D1 is D + 1, safe(X, L, D1).
col(0). col(1). col(2). col(3). col(4). col(5). 

% ?- queens(6, L).
%    L = [1, 3, 5, 0, 2, 4] ;
%    L = [2, 5, 1, 4, 0, 3] ;
%    L = [3, 0, 4, 1, 5, 2] ;
%    L = [4, 2, 0, 5, 3, 1].

% ?- aggregate_all(count, queens(6, _), N).
%    N = 4.
