% King's Siege - the rules of a real-time chess defence, in Datalog.
%
% Swarms close in on your king from the edges of the board; you move chess pieces, each as
% in chess (and each with a cool-down), to take them before they reach it. Every rule is
% here: which moves your pieces have, which squares they threaten, how the swarm walks to
% the king around them, where the computer attacks next, which enemies form a swarm, a hint -
% and the game itself, a turn at a time (the swarm's steps and spawns, your moves and takes,
% the score, the waves, reinforcements, the end). The page (siege.view) runs these rules
% beside it, gives them the time and an action, and draws. Edit a rule on the page and press
% Run: the game plays by the new rules at once (a knight that jumps 3 + 1, rooks that move
% like queens...).
%
% The board: piece(Id, Kind, X, Y), enemy(Id, X, Y), ready(Id) (the pieces off their
% cool-down), tick(T); and the size and the rocks. The game's state carries from turn to turn
% (piece1 becomes piece, ...): see "the game" below.

%! app siege.view
%! view grid dist x=1 y=2 value=3
%! view graph touch

% ---------------------------------------------------------------- the board
size(15).
rock(4, 4). rock(10, 4). rock(4, 10). rock(10, 10).
rock(7, 2). rock(7, 12). rock(2, 7). rock(12, 7).
rock(3, 3). rock(11, 3). rock(3, 11). rock(11, 11).

dig(0). dig(1). dig(2). dig(3). dig(4). dig(5). dig(6). dig(7). dig(8). dig(9). dig(10).
dig(11). dig(12). dig(13). dig(14). dig(15). dig(16). dig(17). dig(18). dig(19).
coord(X) :- size(N), dig(X), X < N.
cell(X, Y) :- coord(X), coord(Y), \+ rock(X, Y).
mine(X, Y) :- piece(_, _, X, Y).
foe(X, Y) :- enemy(_, X, Y).
empty(X, Y) :- cell(X, Y), \+ mine(X, Y), \+ foe(X, Y).

% ---------------------------------------------------------------- how pieces move
% steps as offsets + 1 (values are non-negative): 0 left / up, 1 none, 2 right / down
orth(0, 1). orth(2, 1). orth(1, 0). orth(1, 2).
diag(0, 0). diag(0, 2). diag(2, 0). diag(2, 2).
line(rook, DX, DY) :- orth(DX, DY).
line(bishop, DX, DY) :- diag(DX, DY).
line(queen, DX, DY) :- orth(DX, DY).
line(queen, DX, DY) :- diag(DX, DY).
around(DX, DY) :- orth(DX, DY).
around(DX, DY) :- diag(DX, DY).

% @manual siegeMoves   (an excerpt in the manual)
% a slider's rays: square after square in each of its directions, on through empty squares
ray(P, X2, Y2, DX, DY) :- piece(P, K, X, Y), line(K, DX, DY), X2 is X + DX - 1, Y2 is Y + DY - 1, cell(X2, Y2).
ray(P, X2, Y2, DX, DY) :- ray(P, X, Y, DX, DY), empty(X, Y), X2 is X + DX - 1, Y2 is Y + DY - 1, cell(X2, Y2).

% knights jump (offsets + 2); kings step to the 8 squares around; pawns step straight
jump(1, 0). jump(3, 0). jump(0, 1). jump(4, 1). jump(0, 3). jump(4, 3). jump(1, 4). jump(3, 4).
reach(P, X, Y) :- ray(P, X, Y, _, _).
reach(P, X2, Y2) :- piece(P, knight, X, Y), jump(DX, DY), X2 is X + DX - 2, Y2 is Y + DY - 2, cell(X2, Y2).
reach(P, X2, Y2) :- piece(P, king, X, Y), around(DX, DY), X2 is X + DX - 1, Y2 is Y + DY - 1, cell(X2, Y2).
reach(P, X2, Y2) :- piece(P, pawn, X, Y), orth(DX, DY), X2 is X + DX - 1, Y2 is Y + DY - 1, cell(X2, Y2).

% what a piece threatens (it would take an enemy there): what it reaches - but pawns take
% diagonally only
threat(P, X, Y) :- reach(P, X, Y), piece(P, K, _, _), K \= pawn.
threat(P, X2, Y2) :- piece(P, pawn, X, Y), diag(DX, DY), X2 is X + DX - 1, Y2 is Y + DY - 1, cell(X2, Y2).

% the moves: to an empty square it reaches, or onto an enemy it threatens (taking it)
move(P, X, Y) :- reach(P, X, Y), empty(X, Y).
move(P, X, Y) :- threat(P, X, Y), foe(X, Y).
takes(P, X, Y) :- threat(P, X, Y), foe(X, Y).
guarded(X, Y) :- threat(P, X, Y), piece(P, K, _, _), K \= king.
% @end

% ---------------------------------------------------------------- the swarm's mind
% @manual siegeFlow   (an excerpt in the manual)
% stepping onto a square costs 1, or 5 where one of your pieces threatens it: every square's
% cost of the way to the king, (min, +) - a flow field, the swarm goes around your pieces
cost(X, Y, 1) :- cell(X, Y), \+ guarded(X, Y).
cost(X, Y, 5) :- guarded(X, Y).
:- table dist(_, _, min).
dist(X, Y, D) :- piece(_, king, X, Y), D = 0.
dist(X2, Y2, D) :- dist(X, Y, D0), around(DX, DY), X2 is X + DX - 1, Y2 is Y + DY - 1,
                        cost(X2, Y2, C), D is D0 + C.

% each enemy wants the neighbouring square closest to the king (not another enemy's);
% one enemy per square: of those that want it, the lowest-numbered goes
:- table want(_, min).
want(E, Q) :- enemy(E, X, Y), dist(X, Y, D), around(DX, DY), X2 is X + DX - 1, Y2 is Y + DY - 1,
                   dist(X2, Y2, D2), D2 < D, \+ foe(X2, Y2), Q is D2 * 1024 + X2 * 32 + Y2.
:- table claim(_, _, min).
claim(X, Y, E) :- want(E, Q), X is Q div 32 mod 32, Y is Q mod 32.
go(E, X, Y) :- claim(X, Y, E).
hit(E, P) :- go(E, X, Y), piece(P, _, X, Y).        % an enemy that reaches a piece takes it
% @end

% @manual siegeSwarms   (an excerpt in the manual)
% swarms: enemies that touch (8 neighbours), named by their lowest number; swarms of 4 or
% more are frenzied - they move twice as fast
touch(E, F) :- enemy(E, X, Y), around(DX, DY), X2 is X + DX - 1, Y2 is Y + DY - 1, enemy(F, X2, Y2).
:- table swarm(_, min).
swarm(E, L) :- enemy(E, _, _), L = E.
swarm(F, L) :- swarm(E, L), touch(E, F).
:- table swarm_size(_, sum).
swarm_size(L, N) :- swarm(_, L), N = 1.
fast(E) :- swarm(E, L), swarm_size(L, N), N >= 4.
check(E) :- enemy(E, X, Y), piece(_, king, KX, KY), max(X, KX) - min(X, KX) =< 1, max(Y, KY) - min(Y, KY) =< 1.
% @end

% @manual siegeSpawn   (an excerpt in the manual)
% where the computer attacks next: the open edge squares farthest from all your pieces
% (a breadth-first search from every piece at once), ranked by distance, ties by a hash
:- table near_piece(_, _, min).
near_piece(X, Y, D) :- piece(_, _, X, Y), D = 0.
near_piece(X2, Y2, D) :- near_piece(X, Y, D0), around(DX, DY), X2 is X + DX - 1, Y2 is Y + DY - 1,
                              cell(X2, Y2), D is D0 + 1.
edge(X, Y) :- cell(X, Y), X = 0.
edge(X, Y) :- cell(X, Y), Y = 0.
edge(X, Y) :- cell(X, Y), size(N), X is N - 1.
edge(X, Y) :- cell(X, Y), size(N), Y is N - 1.
spawn(X, Y, Q) :- edge(X, Y), empty(X, Y), dist(X, Y, _), near_piece(X, Y, D), tick(T),
                  Q is (40 - D) * 1000 + (X * 7919 + Y * 104729 + T * 15485863) mod 1000.
% @end

% a hint: the take (by a ready piece, not the king) of the enemy closest to the king
:- table advice(min).
advice(Q) :- takes(P, X, Y), ready(P), piece(P, K, _, _), K \= king, dist(X, Y, D),
                  Q is D * 1048576 + P * 1024 + X * 32 + Y.

% ---------------------------------------------------------------- the game: a turn
% The state, carried from turn to turn (piece1 becomes piece, ...): the pieces, the enemies,
% each piece's cool-down (cool(P, Until): the page's time, ms), the tick, the wave, the score,
% the lives, the enemies still to come this wave, the next enemy's number, the wave's banner
% (until when), the end (over(fallen | won)). The page gives the time, now(T), and an action
% for one turn: act(tick) (the clock), act(move(P, X, Y)) (your move) or act(start).
:- dynamic enemy/3, act/1, now/1, cool/2, banner/1, over/1.
waves(10).
cool_ms(king, 1300). cool_ms(queen, 2200). cool_ms(rook, 1600). cool_ms(bishop, 1500).
cool_ms(knight, 1200). cool_ms(pawn, 900).
reinforce(0, knight). reinforce(1, bishop). reinforce(2, pawn). reinforce(3, rook).
reinforce(4, pawn). reinforce(5, queen).
cooling(P) :- cool(P, U), now(N), U > N.
ready(P) :- piece(P, _, _, _), \+ cooling(P).
playing :- \+ over(_).
tick_ms(Ms) :- wave(W), Ms is max(260, 700 - 42 * W).
banner_on :- banner(U), now(N), N < U.

% the clock: the swarm steps (frenzied swarms every tick, the rest every other); one that
% reaches the king wounds it and is spent, one that reaches a piece takes it
ticking :- act(tick), playing.
tick1(T1) :- tick(T), ticking, T1 is T + 1.
tick1(T) :- tick(T), \+ ticking.
steps(E) :- ticking, go(E, _, _), fast(E).
steps(E) :- ticking, go(E, _, _), tick1(T), T mod 2 =:= 0.
wounds(E) :- steps(E), go(E, X, Y), piece(_, king, X, Y).
lost(P) :- steps(E), go(E, X, Y), piece(P, K, X, Y), K \= king.
moves_to(E, X, Y) :- steps(E), go(E, X, Y), \+ wounds(E).
% and the computer attacks where you are weakest: up to 1 + wave / 2 (at most 5) new enemies
% every other tick, on the best spawn squares not stepped onto now
spawning(K) :- ticking, left(N), N > 0, tick1(T), T mod 2 =:= 0, wave(W), K is min(N, min(1 + W // 2, 5)).
spawn_key(X, Y, K) :- spawn(X, Y, Q), \+ moves_to(_, X, Y), K is Q * 1024 + X * 32 + Y.
spawned(Id, X, Y) :- spawning(K), spawn_key(X, Y, Q), aggregate_all(count, (spawn_key(_, _, Q2), Q2 < Q), R), R < K,
    next_id(I), Id is I + R.
n_spawned(N) :- aggregate_all(count, spawned(_, _, _), N).

% your move: a ready piece to a square it moves to (onto an enemy: taken, 10 points, 20 from
% a frenzied swarm); a pawn on the edge becomes a queen; the piece cools down
moving(P, X, Y) :- act(move(P, X, Y)), playing, move(P, X, Y), ready(P).
taken(E) :- moving(_, X, Y), enemy(E, X, Y).
big(E) :- swarm(E, L), swarm_size(L, N), N >= 4.
gain(E, 20) :- taken(E), big(E).
gain(E, 10) :- taken(E), \+ big(E).
promote(P, queen) :- moving(P, X, Y), piece(P, pawn, _, _), edge(X, Y).
promote(P, K) :- moving(P, X, Y), piece(P, K, _, _), \+ edge(X, Y).
promote(P, K) :- moving(P, X, Y), piece(P, K, _, _), K \= pawn.
turned :- ticking.
turned :- moving(_, _, _).

% the next state
piece_next(P, K2, X, Y) :- moving(P, X, Y), promote(P, K2).
piece_next(P, K, X, Y) :- piece(P, K, X, Y), \+ moving(P, _, _), \+ lost(P).
enemy1(E, X, Y) :- moves_to(E, X, Y).
enemy1(E, X, Y) :- enemy(E, X, Y), \+ steps(E), \+ taken(E).
enemy1(E, X, Y) :- spawned(E, X, Y).
cool1(P, U) :- moving(P, _, _), now(N), piece(P, K, _, _), cool_ms(K, C), U is N + C.
cool1(P, U) :- cool(P, U), \+ moving(P, _, _), \+ lost(P), now(N), U > N.
lives1(L1) :- lives(L), aggregate_all(count, wounds(_), W), L1 is L - W.
score1(S1) :- score(S), aggregate_all(sum(G), gain(_, G), A), S1 is S + A.
left_after(L1) :- left(L), n_spawned(S), L1 is L - S.
next1(I1) :- next_id(I), n_spawned(S), I1 is I + S.
% a wave is over when none is left to come and none is on the board: the next, with a
% reinforcement on the empty square nearest the king; after the tenth, the siege is broken
cleared :- turned, left_after(0), \+ enemy1(_, _, _).
next_wave :- cleared, wave(W), waves(M), W < M.
wave1(W1) :- wave(W), next_wave, W1 is W + 1.
wave1(W) :- wave(W), \+ next_wave.
left1(L) :- next_wave, wave1(W), L is 6 + 4 * W.
left1(L) :- left_after(L), \+ next_wave.
banner1(U) :- next_wave, now(N), U is N + 2200.
banner1(U) :- act(start), now(N), U is N + 2200.
banner1(U) :- banner(U), \+ next_wave, \+ act(start).
occupied_next(X, Y) :- piece_next(_, _, X, Y).
occupied_next(X, Y) :- enemy1(_, X, Y).
:- table reinforce_at(min).
reinforce_at(Q) :- next_wave, dist(X, Y, D), D >= 2, \+ occupied_next(X, Y), Q is D * 1024 + X * 32 + Y.
reinforcement(Id, K, X, Y) :- reinforce_at(Q), X is Q div 32 mod 32, Y is Q mod 32, wave1(W), I is (W - 2) mod 6,
    reinforce(I, K), aggregate_all(max(P), piece(P, _, _, _), M), Id is M + 1.
piece1(P, K, X, Y) :- piece_next(P, K, X, Y).
piece1(P, K, X, Y) :- reinforcement(P, K, X, Y).
over1(R) :- over(R).
over1(fallen) :- lives1(L), L =< 0, playing.
over1(won) :- cleared, wave(W), waves(W), playing.
% what happened (for the page: sparks, words)
event(taken(X, Y, G)) :- taken(E), enemy(E, X, Y), gain(E, G).
event(lost(K, X, Y)) :- lost(P), piece(P, K, X, Y).
event(wound(X, Y)) :- wounds(E), go(E, X, Y).
event(promoted(X, Y)) :- promote(P, queen), piece(P, pawn, _, _), moving(P, X, Y).
event(reinforced(K, X, Y)) :- reinforcement(_, K, X, Y).

% the start (and a position to try queries on)
piece(0, king, 7, 7). piece(1, queen, 7, 9). piece(2, rook, 5, 7). piece(3, rook, 9, 7).
piece(4, bishop, 6, 9). piece(5, bishop, 8, 9). piece(6, knight, 6, 5). piece(7, knight, 8, 5).
piece(8, pawn, 6, 6). piece(9, pawn, 8, 6). piece(10, pawn, 6, 8). piece(11, pawn, 8, 8).
tick(0). wave(1). score(0). lives(3). left(10). next_id(1000).

% ?- move(3, X, Y).
% ?- takes(P, X, Y).
% ?- go(E, X, Y).
% ?- swarm_size(L, N).
% ?- advice(Q).
