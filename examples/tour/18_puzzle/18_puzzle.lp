% 18 - A larger problem: the 8-puzzle's whole state space
%
% Breadth-first distances from the solved board to all 181,440 reachable boards, as a
% (min, +) fixpoint: every round extends all boards of the frontier at once, which is
% where a GPU shines (set_prolog_flag(device, mps), then time(radius(R)) again).
%
% A board is one integer: the tile at position P (0..8, row by row) is digit P in base 9,
% 0 is the blank. A move swaps the blank at B with the tile T at a neighbour P:
% the board gains T * 9^B and loses T * 9^P.
%! app 18_puzzle.view

adj(B, P) :- pos(B), B mod 3 < 2, P is B + 1.      % right
adj(B, P) :- pos(B), P is B + 3, P =< 8.           % down
adj(B, P) :- adj(P, B).                           % left, up
pos(0). pos(1). pos(2). pos(3). pos(4). pos(5). pos(6). pos(7). pos(8).
pw(0, 1). pw(1, 9). pw(2, 81). pw(3, 729). pw(4, 6561). pw(5, 59049).
pw(6, 531441). pw(7, 4782969). pw(8, 43046721).

% the solved board 1 2 3 / 4 5 6 / 7 8 _ : tiles 1..8 at positions 0..7, the blank at 8
solved(S) :- S is 1 + 2 * 9 + 3 * 81 + 4 * 729 + 5 * 6561 + 6 * 59049 + 7 * 531441 + 8 * 4782969.

:- table d(_, _, min).
d(S, 8, D) :- solved(S), D = 0.
d(S2, P, D) :- d(S, B, D0), adj(B, P), pw(P, WP), pw(B, WB), T is (S div WP) mod 9,
                    S2 is S + T * WB - T * WP, D is D0 + 1.

:- table boards(sum).
boards(N) :- d(_, _, _), N = 1.
:- table radius(max).
radius(D) :- d(_, _, D).
hardest(S) :- radius(R), d(S, _, R).

% ?- adj(4, P).
%    P = 1 ;
%    P = 3 ;
%    P = 5 ;
%    P = 7.

% ?- boards(N).
%    N = 181440.

% ?- radius(R).
%    R = 31.

% the two hardest boards (31 moves), as integers
% ?- hardest(S).
%    S = 44912132 ;
%    S = 54246228.
