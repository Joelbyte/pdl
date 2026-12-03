% 15 - Constraints: finite domains
%
% :- domain(fd(N)): constrained arguments range over 0..N-1, and a stored constraint is the
% set of its solutions (a table). Comparisons, #\= and linear arithmetic over them are
% exact. One stored tuple can stand for many assignments: a dynamic program over a path
% decomposition keeps one table per stage instead of one tuple per partial solution.
%! app 15_finite_domains.view

% @manual colouring model colourable/0 colourings/1   (the manual prints these lines, and their model)
:- use_module(library(clpfd)).

:- domain(fd(3)).

% 3-colourings of a graph whose vertices 1..6 are numbered so that edges join vertices at
% most 2 apart (bandwidth 2). adj(I, E1, E2): is vertex I adjacent to vertex I-1 / I-2?
% C + 3 * (1 - E) #\= B means C #\= B where E = 1, and no constraint where E = 0.
adj(1, 0, 0). adj(2, 1, 0). adj(3, 1, 1). adj(4, 1, 1). adj(5, 0, 1). adj(6, 1, 1).

% w(I, A, B): A, B can be the colours of vertices I-1, I in a proper colouring of 1..I
w(1, A, B) :- adj(1, _, _), A #= 0.
w(I, B, C) :- w(I0, A, B), adj(I, E1, E2), I0 is I - 1,
               C + 3 * (1 - E1) #\= B, C + 3 * (1 - E2) #\= A.
colourable :- w(6, _, _).
% @end

% ?- colourable.
%    true.

% ?- w(6, A, B).
%    A = 0, B = 1 ;
%    A = 0, B = 2 ;
%    A = 1, B = 0 ;
%    A = 1, B = 2 ;
%    A = 2, B = 0 ;
%    A = 2, B = 1.

% @manual colouring   (part 2)
% the same recurrence in the counting semiring: how many colourings (vertex 1 fixed to 0)
:- table cnt(_, _, _, sum).
cnt(1, A, B, N) :- adj(1, _, _), A #= 0, N = 1.
cnt(I, B, C, N) :- cnt(I0, A, B, N), adj(I, E1, E2), I0 is I - 1,
                         C + 3 * (1 - E1) #\= B, C + 3 * (1 - E2) #\= A.
:- table colourings(sum).
colourings(N) :- cnt(6, _, _, N).
% @end

% ?- colourings(N).
%    N = 18.
