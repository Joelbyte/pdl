% 03 - Lamplight: a page in PLATO's look, made with the PLATO kit (docs/plato.md walks through it).
%
% The program says what the world is: a room, a lamp, the light on every square, and the round a
% walker makes along the walls. The page (lamplight.view) draws it as a PLATO IV terminal would -
% one bit a dot, orange on black - with the kit: a board of wall tiles, figures standing on it,
% the light as dither, the lamp flickering and the walker stepping round on a timer. The second
% page (onebit.view) shows how one bit a dot draws each kind of thing: ramps, series, tints, text.
%! app lamplight.view
%! app onebit.view

% the room: 10 x 7 squares, y down
room(X, Y) :- between(0, 9, X), between(0, 6, Y).

% a lamp, and its light on each square: 0.8 under it (a dot in five dark: what stands there still
% shows), falling off with the square of the distance
lamp(6, 3).
light(X, Y, V) :- room(X, Y), lamp(LX, LY), D2 is (X - LX) * (X - LX) + (Y - LY) * (Y - LY),
    V is 0.8 / (1.0 + 0.3 * D2).

% the walker's round: the squares along the walls, a step each, clockwise from the corner
round(K, X, 0) :- between(0, 9, X), K is X.
round(K, 9, Y) :- between(1, 6, Y), K is 9 + Y.
round(K, X, 6) :- between(0, 8, X), K is 24 - X.
round(K, 0, Y) :- between(1, 5, Y), K is 30 - Y.
laps(N) :- aggregate_all(count, round(_, _, _), N).

% ?- light(6, 3, V).
% V = 0.8.
% ?- laps(N).
% N = 30.
