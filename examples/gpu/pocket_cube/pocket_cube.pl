/*  Solving the pocket cube optimally: SWI-Prolog does the symbolic part (reading move
    notation with a DCG, applying moves, choosing the next one), pdl the bulk part (the
    distance of every one of the 3,674,160 positions, pocket_cube.lp, on the GPU).

        pdl-swipl examples/gpu/pocket_cube/pocket_cube.pl

    Then every scramble is solved by walking downhill: from a position at distance N, some
    move leads to one at N - 1. The answers are optimal (at most 11 moves: God's number).
*/
%! app cube.view
:- use_module(library(gpu)).
:- use_module(library(lists)).
:- use_module(library(apply)).

:- gpu_program(cube, ['pocket_cube.lp']).

% turn(Power, Face, Sources, Twists): slot I gets the corner from slot Sources[I], twisted
% by Twists[I] (the same moves as the rules of pocket_cube.lp)
turn(1, u, [3, 0, 1, 2, 4, 5, 6], [0, 0, 0, 0, 0, 0, 0]).
turn(2, u, [2, 3, 0, 1, 4, 5, 6], [0, 0, 0, 0, 0, 0, 0]).
turn(3, u, [1, 2, 3, 0, 4, 5, 6], [0, 0, 0, 0, 0, 0, 0]).
turn(1, r, [4, 1, 2, 0, 6, 5, 3], [2, 0, 0, 1, 1, 0, 2]).
turn(2, r, [6, 1, 2, 4, 3, 5, 0], [0, 0, 0, 0, 0, 0, 0]).
turn(3, r, [3, 1, 2, 6, 0, 5, 4], [2, 0, 0, 1, 1, 0, 2]).
turn(1, f, [1, 5, 2, 3, 0, 4, 6], [1, 2, 0, 0, 2, 1, 0]).
turn(2, f, [5, 4, 2, 3, 1, 0, 6], [0, 0, 0, 0, 0, 0, 0]).
turn(3, f, [4, 0, 2, 3, 5, 1, 6], [1, 2, 0, 0, 2, 1, 0]).

solved([0, 3, 6, 9, 12, 15, 18]).

apply_move(F-K, S, S2) :-
    turn(K, F, Sources, Twists),
    maplist(corner(S), Sources, Twists, S2).

corner(S, I, T, V2) :- nth0(I, S, V), V2 is V - V mod 3 + (V + T) mod 3.

% move notation: "R U2 F'"
moves([M|Ms]) --> blanks, move(M), !, moves(Ms).
moves([]) --> blanks.
move(F-K) --> face(F), power(K).
face(u) --> "U".
face(r) --> "R".
face(f) --> "F".
power(2) --> "2", !.
power(3) --> "'", !.
power(1) --> [].
blanks --> " ", !, blanks.
blanks --> [].

% the distance of a position: code/2 of pocket_cube.lp (the position as one integer)
cube_key([], 0).
cube_key([C|Cs], K) :- cube_key(Cs, K0), K is C + 21 * K0.

distance(S, N) :- cube_key(S, K), code(K, N).

downhill(S, []) :- solved(S), !.
downhill(S, [M|Ms]) :-
    distance(S, N), N1 is N - 1,
    turn(K, F, _, _), M = F-K,
    apply_move(M, S, S2), distance(S2, N1), !,
    downhill(S2, Ms).

solve(Scramble, Solution) :-
    string_codes(Scramble, Cs), phrase(moves(Ms), Cs),
    solved(S0), foldl(apply_move, Ms, S0, S),
    downhill(S, Sol),
    maplist(notation, Sol, Ws), atomic_list_concat(Ws, ' ', Solution).

notation(F-K, W) :- upcase_atom(F, U), nth1(K, ['', '2', ''''], P), atom_concat(U, P, W).

% ?- solve("R U2 F' R U' F2 R2 U F' R U2 F", S).
%    S = 'U2 R\' U2 R\' U2 F U R2 U2'.
% ?- solve("R U R' U'", S).
%    S = 'U R U\' R\''.
% the farthest positions (God's number), counted on the GPU without enumerating them
% ?- gods_number(N), gpu_count(cube, d(_, _, _, _, _, _, _, N), K).
%    N = 11, K = 2644.
