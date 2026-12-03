% Solving Chomp by retrograde analysis - stage-indexed recursion.
%
% A bar of chocolate, 10 columns by 10 rows; the bottom-left square is poisoned. A move
% takes a square and everything above and to the right of it; whoever must eat the poison
% loses. The first player always wins (a strategy-stealing argument), but the argument
% does not say how: which first move wins is unknown in general - except on square boards,
% where it is the square diagonally next to the poison (leaving an L). Endgame tablebases
% are computed like this, on GPUs too: backwards from the end, a stage per move.
%
% A position is its column heights, 4 bits each, in one integer: column j's height is
% S div 16^j mod 16. A move at column c, row R cuts every column from c on to height R.

% Pictures for pdl web (python -m pdl.web examples/gpu; see pdl/web/views.py):
%! device mps
%! view histogram won col=1
%! view histogram lost col=1
%! view grid first x=1 y=2
%! view histogram outdeg col=2
%! app chomp.view

start(733007751850).
row(0). row(1). row(2). row(3). row(4). row(5). row(6). row(7). row(8). row(9).
row(10). row(11). row(12). row(13). row(14). row(15).

% the positions, and the moves between them (one rule per column of the chosen square)
pos(S) :- start(S).
pos(S2) :- move(_, S2).
move(S, S2) :- pos(S), row(R), R >= 1, R < S div 1 mod 16,
    S2 is 0 + min(S div 1 mod 16, R) * 1 + min(S div 16 mod 16, R) * 16 + min(S div 256 mod 16, R) * 256 + min(S div 4096 mod 16, R) * 4096 + min(S div 65536 mod 16, R) * 65536 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
move(S, S2) :- pos(S), row(R), R < S div 16 mod 16,
    S2 is S mod 16 + min(S div 16 mod 16, R) * 16 + min(S div 256 mod 16, R) * 256 + min(S div 4096 mod 16, R) * 4096 + min(S div 65536 mod 16, R) * 65536 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
move(S, S2) :- pos(S), row(R), R < S div 256 mod 16,
    S2 is S mod 256 + min(S div 256 mod 16, R) * 256 + min(S div 4096 mod 16, R) * 4096 + min(S div 65536 mod 16, R) * 65536 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
move(S, S2) :- pos(S), row(R), R < S div 4096 mod 16,
    S2 is S mod 4096 + min(S div 4096 mod 16, R) * 4096 + min(S div 65536 mod 16, R) * 65536 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
move(S, S2) :- pos(S), row(R), R < S div 65536 mod 16,
    S2 is S mod 65536 + min(S div 65536 mod 16, R) * 65536 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
move(S, S2) :- pos(S), row(R), R < S div 1048576 mod 16,
    S2 is S mod 1048576 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
move(S, S2) :- pos(S), row(R), R < S div 16777216 mod 16,
    S2 is S mod 16777216 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
move(S, S2) :- pos(S), row(R), R < S div 268435456 mod 16,
    S2 is S mod 268435456 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
move(S, S2) :- pos(S), row(R), R < S div 4294967296 mod 16,
    S2 is S mod 4294967296 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
move(S, S2) :- pos(S), row(R), R < S div 68719476736 mod 16,
    S2 is S mod 68719476736 + min(S div 68719476736 mod 16, R) * 68719476736.
:- table outdeg(_, sum).
outdeg(S, N) :- move(S, _), N = 1.

% Stage T decides the positions whose game lasts T moves with perfect play: won(T, S) /
% lost(T, S), the player to move from S wins / loses. Stage 0: only the poison is left
% (S = 1). A position is won as soon as a move leads to a lost one; lost once all its moves
% lead to won ones - counted (cnt: its successors won so far), and the count compared with
% its number of moves. That count inside the recursion is what plain Datalog strata cannot
% do; with the stage as first argument each stage is an ordinary program over the previous
% one. Each stage looks only at the moves into positions decided by the one before (as
% tablebase builders do) and carries what is decided; the stages stop when one decides
% nothing new.
lost(0, 1).
won(T1, S) :- move(S, S2), lost(T, S2), T1 is T + 1, \+ decided(T, S).
:- table hits(_, _, sum).
hits(T1, S, N) :- move(S, S2), won(T, S2), T1 is T + 1, N = 1.
:- table cnt(_, _, sum).
cnt(T1, S, N) :- cnt(T, S, N0), T1 is T + 1, N = N0.
cnt(T, S, N) :- hits(T, S, N0), N = N0.
lost(T1, S) :- cnt(T1, S, K), outdeg(S, K), \+ decided(T, S), T1 is T + 1.
decided(T, S) :- won(T, S).
decided(T, S) :- lost(T, S).
decided(T1, S) :- decided(T, S), T1 is T + 1.

% the first moves (column, row of the square taken), and which of them win
first(0, R, S2) :- start(S), row(R), R >= 1, R < S div 1 mod 16, S2 is 0 + min(S div 1 mod 16, R) * 1 + min(S div 16 mod 16, R) * 16 + min(S div 256 mod 16, R) * 256 + min(S div 4096 mod 16, R) * 4096 + min(S div 65536 mod 16, R) * 65536 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
first(1, R, S2) :- start(S), row(R), R < S div 16 mod 16, S2 is S mod 16 + min(S div 16 mod 16, R) * 16 + min(S div 256 mod 16, R) * 256 + min(S div 4096 mod 16, R) * 4096 + min(S div 65536 mod 16, R) * 65536 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
first(2, R, S2) :- start(S), row(R), R < S div 256 mod 16, S2 is S mod 256 + min(S div 256 mod 16, R) * 256 + min(S div 4096 mod 16, R) * 4096 + min(S div 65536 mod 16, R) * 65536 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
first(3, R, S2) :- start(S), row(R), R < S div 4096 mod 16, S2 is S mod 4096 + min(S div 4096 mod 16, R) * 4096 + min(S div 65536 mod 16, R) * 65536 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
first(4, R, S2) :- start(S), row(R), R < S div 65536 mod 16, S2 is S mod 65536 + min(S div 65536 mod 16, R) * 65536 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
first(5, R, S2) :- start(S), row(R), R < S div 1048576 mod 16, S2 is S mod 1048576 + min(S div 1048576 mod 16, R) * 1048576 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
first(6, R, S2) :- start(S), row(R), R < S div 16777216 mod 16, S2 is S mod 16777216 + min(S div 16777216 mod 16, R) * 16777216 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
first(7, R, S2) :- start(S), row(R), R < S div 268435456 mod 16, S2 is S mod 268435456 + min(S div 268435456 mod 16, R) * 268435456 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
first(8, R, S2) :- start(S), row(R), R < S div 4294967296 mod 16, S2 is S mod 4294967296 + min(S div 4294967296 mod 16, R) * 4294967296 + min(S div 68719476736 mod 16, R) * 68719476736.
first(9, R, S2) :- start(S), row(R), R < S div 68719476736 mod 16, S2 is S mod 68719476736 + min(S div 68719476736 mod 16, R) * 68719476736.
winning(C, R) :- first(C, R, S2), lost(_, S2).

:- table positions(sum).
positions(N) :- pos(_), N = 1.
:- table won_positions(sum).
won_positions(N) :- won(_, _), N = 1.
:- table lost_positions(sum).
lost_positions(N) :- lost(_, _), N = 1.
% how long the game lasts with perfect play, and the longest game from any position
length(T) :- start(S), won(T, S).
:- table longest_game(max).
longest_game(T) :- won(T, _).
longest_game(T) :- lost(T, _).

% ?- positions(N).
%    N = 184755.
% ?- won_positions(N).
%    N = 182143.
% ?- lost_positions(N).
%    N = 2612.
% the unique winning first move on a square board: column 1, row 1
% ?- winning(C, R).
%    C = 1, R = 1.
% ?- length(T).
%    T = 19.
