% Ember Rush's heat and light - beside the game, a step a run. The heat is a diffusion over the
% whole floor: every cell's heat becomes a share of its own and of its neighbours', less what it
% loses, plus what the game puts in (the hero's torch, the bolts' embers, a monster burning out).
% The light: every floor cell lit by every lamp the game gives, falling off with the distance.
% The same arithmetic in every cell: pdl keeps these relations as arrays (dense tables: the
% manual's "Dense tables"), and with `%! device mps` each counting predicate's rules are one GPU
% kernel, a thread a cell (pdl/dense_kernel.py).
%
% The heat runs at a finer grain than the game: scale(F) heat cells a game cell each way (4 on
% one's own machine: the medium cave's 96 x 60 cells are 384 x 240 here, 92 160 heat cells), as
% a game runs its fluids apart from its logic. It gives back coarse/3 and lit/3, the heat and the
% light at each game cell's middle: what the game reads. heat, around, heat1, coarse, light and
% lit stay tables from step to step (the vents and sources added into them, the carry no rows).
% A step on MPS is about 4 ms however many lamps; on the CPU 4 ms with one lamp, 8 with 16, 11
% with 64.
%
% The page (rush.view) runs it beside the game, at its own rate (a step every few ticks) and
% apart (a time limit: in a thread of its own) - the game's ticks never wait for it, and use the
% heat of the last step done, as a game uses its last physics or lighting pass. src/3 holds for
% one step (what the page puts in, in heat cells), heat/3 is carried to heat1/3 from step to step.
%! app rush.view
%! device mps
:- dynamic wall/2, src/3, heat/3, size/2, scale/1, lamp/3.

dig(0). dig(1). dig(2). dig(3). dig(4). dig(5). dig(6). dig(7). dig(8). dig(9). dig(10).
dig(11). dig(12). dig(13). dig(14). dig(15). dig(16). dig(17). dig(18). dig(19). dig(20).
dig(21). dig(22). dig(23). dig(24). dig(25). dig(26). dig(27). dig(28). dig(29). dig(30). dig(31).
fine(F) :- scale(F).
fine(1) :- \+ scale(_).
cx(X) :- size(W, _), fine(F), dig(A), dig(B), X is 32 * A + B, X < W * F.     % (up to 1024 heat cells wide)
cy(Y) :- size(_, H), fine(F), dig(A), dig(B), Y is 32 * A + B, Y < H * F.
rock(X, Y) :- cx(X), cy(Y), fine(F), GX is X // F, GY is Y // F, wall(GX, GY).
floor(X, Y) :- cx(X), cy(Y), \+ rock(X, Y).

keep(0.6).       % a cell keeps this share of its heat
spread(0.09).    % and gets this share of each neighbour's (walls hold none)
loss(0.96).      % what is left of it all after a step

% the neighbours' heat, summed
:- table around(_, _, sum).
around(X, Y, T) :- heat(A, Y, T), X is A + 1, floor(X, Y).
around(X, Y, T) :- heat(A, Y, T), X is A - 1, floor(X, Y).
around(X, Y, T) :- heat(X, B, T), Y is B + 1, floor(X, Y).
around(X, Y, T) :- heat(X, B, T), Y is B - 1, floor(X, Y).

% the cave's own heat: every floor cell next to rock warms a little (the rock glows from the
% ember below) - the whole floor carries heat, as a fluid fills its whole domain
vent(X, Y) :- floor(X, Y), rock(A, Y), X is A + 1.
vent(X, Y) :- floor(X, Y), rock(A, Y), X is A - 1.
vent(X, Y) :- floor(X, Y), rock(X, B), Y is B + 1.
vent(X, Y) :- floor(X, Y), rock(X, B), Y is B - 1.
glow(0.35).

% the next step's heat
:- table heat1(_, _, sum).
heat1(X, Y, V) :- heat(X, Y, T), floor(X, Y), keep(K), loss(L), V is T * K * L.
heat1(X, Y, V) :- around(X, Y, S), spread(P), loss(L), V is S * P * L.
heat1(X, Y, V) :- vent(X, Y), glow(V).
heat1(X, Y, V) :- src(X, Y, V).   % (in heat cells, on open ground: the page's hero, bolts, burning monsters)

% the game's cells, and the heat at each one's middle (what the game reads): a gather - each game
% cell reads its heat cell, so it is a kernel's lookup on a GPU, as the rest is
gx(X) :- size(W, _), dig(A), dig(B), X is 32 * A + B, X < W.
gy(Y) :- size(_, H), dig(A), dig(B), Y is 32 * A + B, Y < H.
:- table coarse(_, _, sum).
coarse(GX, GY, T) :- gx(GX), gy(GY), fine(F), X is GX * F + F // 2, Y is GY * F + F // 2, heat1(X, Y, T).

% the light: every floor cell lit by every lamp the page gives (the hero's torch, the bolts, a
% monster burning out) - lamp(X, Y, P) in heat cells - falling off with the distance, within 20
% game cells. Every cell times every lamp: arithmetic a GPU does in one pass (a kernel, a thread
% a cell, looping over the lamps), as a game's lighting pass; lit/3 the light at each game cell.
:- table light(_, _, sum).
light(X, Y, V) :- floor(X, Y), lamp(LX, LY, P), fine(F), DX is X - LX, DY is Y - LY,
    D2 is DX * DX + DY * DY, D2 < 400 * F * F, V is P * exp(-D2 / (60.0 * F * F)) / (1 + sqrt(D2) / F).
:- table lit(_, _, sum).
lit(GX, GY, L) :- gx(GX), gy(GY), fine(F), X is GX * F + F // 2, Y is GY * F + F // 2, light(X, Y, L).
