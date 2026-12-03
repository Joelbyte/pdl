% Conway's Game of Life - stage-indexed recursion.
%
% Every generation counts each cell's live neighbours in the one before: a cell is born with
% 3, survives with 2 or 3. GPUs run it as a stencil (a convolution per generation). In plain
% Datalog it cannot be written: the next generation compares a count of the current one, an
% aggregate inside the recursion. With the generation as every predicate's first argument,
% each generation is an ordinary program over the finished previous one (pdl evaluates them
% one after another, on the GPU).
%
% The board: side(S) x side(S) cells (1..S; cells beyond the edge stay dead), about a third
% of them alive at first (a quadratic hash decides), gens(G) generations.

% Pictures for pdl web (python -m pdl.web examples/gpu; see pdl/web/views.py):
% (the CPU: as fast as the GPU for 100 generations of 256 x 256, faster for the page's single
% generations)
%! device cpu
%! view grid alive t=1 x=2 y=3
%! view chart population x=1 y=2
%! view grid age x=1 y=2 value=3
%! view grid last x=1 y=2
%! app life.view

side(256).
gens(100).
dig(0). dig(1). dig(2). dig(3). dig(4). dig(5). dig(6). dig(7). dig(8). dig(9). dig(10).
dig(11). dig(12). dig(13). dig(14). dig(15). dig(16). dig(17). dig(18). dig(19). dig(20).
dig(21). dig(22). dig(23). dig(24). dig(25). dig(26). dig(27). dig(28). dig(29). dig(30). dig(31).
coord(X) :- side(S), dig(A), dig(B), X is 32 * A + B + 1, X =< S.
d(0). d(1). d(2).
nb(DX, DY) :- d(DX), d(DY), DX + 3 * DY =\= 4.        % the 8 neighbours (not the cell itself)

% generation 0: the file's own board (own/2) - unless a board is given (life.view, the page,
% gives one: what is drawn, or the last generation of one step carried into the next):
% start(X, Y) for its live cells, and kept (a board given, though it may have none alive).
% The file has neither.
own(X, Y) :- coord(X), coord(Y), Q is ((X * 1000 + Y) * 40503 + 12345) mod 1000003, 0 is Q * Q mod 1000003 mod 3.
:- dynamic start/2, kept/0.
alive(0, X, Y) :- own(X, Y), \+ given.
alive(0, X, Y) :- start(X, Y).
given :- start(_, _).
given :- kept.
last(X, Y) :- gens(G), alive(G, X, Y).        % the last generation (where the next run starts)

% @manual lifeStencil   (an excerpt in the manual)
% cnt(T, X, Y, N): cell X, Y has N live neighbours in generation T (not the last: no generation
% comes from it). pdl evaluates it as a stencil - the board shifted by each of nb's eight rows,
% the shifted boards added (side(S) and gens(G), one row each, are unrolled the same way: bounds).
:- table cnt(_, _, _, sum).
cnt(T, X, Y, N) :- alive(T, X0, Y0), gens(G), T < G, nb(DX, DY), X is X0 + DX - 1, Y is Y0 + DY - 1,
                        side(S), X >= 1, Y >= 1, X =< S, Y =< S, N = 1.
alive(T1, X, Y) :- cnt(T, X, Y, 3), gens(G), T < G, T1 is T + 1.
alive(T1, X, Y) :- alive(T, X, Y), cnt(T, X, Y, 2), gens(G), T < G, T1 is T + 1.
% @end

:- table population(_, sum).
population(T, N) :- alive(T, _, _), N = 1.
% how long cells live: the longest-lived ones
:- table age(_, _, sum).
age(X, Y, N) :- alive(_, X, Y), N = 1.
:- table oldest(max).
oldest(K) :- age(_, _, K).

% ?- population(0, N).
%    N = 21854.
% ?- population(10, N).
%    N = 14481.
% ?- population(100, N).
%    N = 6058.
% ?- oldest(K).
%    K = 97.
