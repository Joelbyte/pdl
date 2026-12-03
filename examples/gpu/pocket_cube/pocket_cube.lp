% The 2x2x2 Rubik's cube (pocket cube): God's number, by breadth-first search over all
% 3,674,160 positions - the computation GPU papers do with perfect hashing and bit-array
% frontiers. Here: one relation, one rule per move, the (min, +) semiring.
%
% A position is the 7 corners that move (the down-back-left corner stays put, which fixes
% the cube's orientation): column i holds 3 * cubie + twist of the corner in slot i. A move
% permutes 4 columns and twists corners: a twist t maps V to V - V mod 3 + (V + t) mod 3.
% Moves: U, R, F, each a quarter turn, a half turn (2) or a quarter turn back (').
%
% MPS: 0.28 s for the whole space (CPU 3.6 s). pocket_cube.pl solves scrambles with it from
% SWI-Prolog; bench/bench_gpu_examples.py compares it with a hand-written BFS.

% Pictures for pdl web (python -m pdl.web examples/gpu; see pdl/web/views.py), and a page to play
% the cube on and watch it solved (cube.view: the page as rules, this program beside it):
%! device mps
%! app cube.view
%! view chart depth x=1 y=2

start(0).

% d(C1, ..., C7, N): position C1..C7 is N moves from solved
:- table d(_, _, _, _, _, _, _, min).
d(0, 3, 6, 9, 12, 15, 18, N) :- start(_), N = 0.
d(C4, C1, C2, C3, C5, C6, C7, N) :- d(C1, C2, C3, C4, C5, C6, C7, N0),  % U
    N is N0 + 1.
d(C3, C4, C1, C2, C5, C6, C7, N) :- d(C1, C2, C3, C4, C5, C6, C7, N0),  % U2
    N is N0 + 1.
d(C2, C3, C4, C1, C5, C6, C7, N) :- d(C1, C2, C3, C4, C5, C6, C7, N0),  % U'
    N is N0 + 1.
d(T1, C2, C3, T4, T5, C6, T7, N) :- d(C1, C2, C3, C4, C5, C6, C7, N0),  % R
    N is N0 + 1, T1 is C5 - C5 mod 3 + (C5 + 2) mod 3, T4 is C1 - C1 mod 3 + (C1 + 1) mod 3, T5 is C7 - C7 mod 3 + (C7 + 1) mod 3, T7 is C4 - C4 mod 3 + (C4 + 2) mod 3.
d(C7, C2, C3, C5, C4, C6, C1, N) :- d(C1, C2, C3, C4, C5, C6, C7, N0),  % R2
    N is N0 + 1.
d(T1, C2, C3, T4, T5, C6, T7, N) :- d(C1, C2, C3, C4, C5, C6, C7, N0),  % R'
    N is N0 + 1, T1 is C4 - C4 mod 3 + (C4 + 2) mod 3, T4 is C7 - C7 mod 3 + (C7 + 1) mod 3, T5 is C1 - C1 mod 3 + (C1 + 1) mod 3, T7 is C5 - C5 mod 3 + (C5 + 2) mod 3.
d(T1, T2, C3, C4, T5, T6, C7, N) :- d(C1, C2, C3, C4, C5, C6, C7, N0),  % F
    N is N0 + 1, T1 is C2 - C2 mod 3 + (C2 + 1) mod 3, T2 is C6 - C6 mod 3 + (C6 + 2) mod 3, T5 is C1 - C1 mod 3 + (C1 + 2) mod 3, T6 is C5 - C5 mod 3 + (C5 + 1) mod 3.
d(C6, C5, C3, C4, C2, C1, C7, N) :- d(C1, C2, C3, C4, C5, C6, C7, N0),  % F2
    N is N0 + 1.
d(T1, T2, C3, C4, T5, T6, C7, N) :- d(C1, C2, C3, C4, C5, C6, C7, N0),  % F'
    N is N0 + 1, T1 is C5 - C5 mod 3 + (C5 + 1) mod 3, T2 is C1 - C1 mod 3 + (C1 + 2) mod 3, T5 is C6 - C6 mod 3 + (C6 + 2) mod 3, T6 is C2 - C2 mod 3 + (C2 + 1) mod 3.

% how many positions at each distance, and the farthest (God's number)
:- table depth(_, sum).
depth(N, K) :- d(_, _, _, _, _, _, _, N), K = 1.
:- table positions(sum).
positions(K) :- depth(_, K0), K = K0.
:- table gods_number(max).
gods_number(N) :- depth(N, _).

% each position as one integer (base 21), for looking positions up from Prolog
code(S, N) :- d(C1, C2, C3, C4, C5, C6, C7, N),
    S is C1 + 21 * (C2 + 21 * (C3 + 21 * (C4 + 21 * (C5 + 21 * (C6 + 21 * C7))))).

% for the page (cube.view): the distances of the positions it asks about. The page gives
% ask(K, C1, ..., C7) facts (the position it shows and its 9 neighbours, K numbering them) and
% reads at(K, N); with no ask facts (here) at is empty.
:- dynamic ask/8.
at(K, N) :- ask(K, C1, C2, C3, C4, C5, C6, C7), d(C1, C2, C3, C4, C5, C6, C7, N).

% ?- gods_number(N).
%    N = 11.

% ?- positions(K).
%    K = 3674160.

% ?- depth(N, K).
%    N = 0, K = 1 ;
%    N = 1, K = 9 ;
%    N = 2, K = 54 ;
%    N = 3, K = 321 ;
%    N = 4, K = 1847 ;
%    N = 5, K = 9992 ;
%    N = 6, K = 50136 ;
%    N = 7, K = 227536 ;
%    N = 8, K = 870072 ;
%    N = 9, K = 1887748 ;
%    N = 10, K = 623800 ;
%    N = 11, K = 2644.
