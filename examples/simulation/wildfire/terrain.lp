% The world's terrain as rules: value noise (five octaves), sampled on a
% smaller map. The pages of wildfire.lp, squads.lp and flocks.lp (wildfire.view, squads.view, flocks.view)
% include it and give its ground/4 to the programs as terrain/4.
%
% ground(X, Y, Kind, Level): Kind 0 grass, 1 forest, 2 water, 3 rock; Level: the height in half
% metres. height(X, Y, H) in metres: water below 3.2, rock where it is steep or above 10.5,
% forest where a second noise is above 0.52.

%! view grid ground x=1 y=2 value=3

map_side(64).          % the map: side x side cells, each `zoom` of the world's cells
map_zoom(4).           % (64 x 4: a 256 x 256 world)
map_origin(0, 0).      % where the map starts in that world (its cells)

cell_xy(X, Y) :- map_side(S), S1 is S - 1, between(0, S1, X), between(0, S1, Y).
% the two noises: height (a 40-cell scale) and forest (18, shifted by 50)
probe(h, X, Y, U, V) :- cell_xy(X, Y), map_zoom(Z), map_origin(OX, OY), U is (OX + X * Z) / 40, V is (OY + Y * Z) / 40.
probe(f, X, Y, U, V) :- cell_xy(X, Y), map_zoom(Z), map_origin(OX, OY), U is (OX + X * Z) / 18 + 50, V is (OY + Y * Z) / 18 + 50.
octave(0, 0.5, 1). octave(1, 0.25, 2). octave(2, 0.125, 4). octave(3, 0.0625, 8). octave(4, 0.03125, 16).
% one octave of value noise: a hash of the four corners, smoothstep between them
corner(N, X, Y, O, IX, IY, FX, FY) :- probe(N, X, Y, U, V), octave(O, _, M), PX is U * M, PY is V * M,
    IX is floor(PX), IY is floor(PY), FX0 is PX - IX, FY0 is PY - IY,
    FX is FX0 * FX0 * (3 - 2 * FX0), FY is FY0 * FY0 * (3 - 2 * FY0).
lattice(IX, IY) :- corner(_, _, _, _, X0, Y0, _, _), between(0, 1, DX), between(0, 1, DY), IX is X0 + DX, IY is Y0 + DY.
hash01(IX, IY, R) :- lattice(IX, IY), H0 is (IX * 374761393 + IY * 668265263) /\ 4294967295,
    G is H0 xor (H0 >> 13), H1 is ((((G * 19441) /\ 65535) << 16) + G * 40801) /\ 4294967295,
    R is ((H1 xor (H1 >> 16)) /\ 16777215) / 16777216.   % (G * 1274126177 mod 2^32, in two halves: pdl's integers stop at 2^61)
part(N, X, Y, O, P) :- corner(N, X, Y, O, IX, IY, FX, FY), octave(O, A, _), IX1 is IX + 1, IY1 is IY + 1,
    hash01(IX, IY, HA), hash01(IX1, IY, HB), hash01(IX, IY1, HC), hash01(IX1, IY1, HD),
    P is A * ((HA * (1 - FX) + HB * FX) * (1 - FY) + (HC * (1 - FX) + HD * FX) * FY).
:- table fbm(_, _, _, sum).
fbm(N, X, Y, P) :- part(N, X, Y, _, P).
fbm(N, X, Y, 1) :- probe(N, X, Y, _, _).   % (one more: a sum of 0 would be no row; height and forest take it off)
height(X, Y, H) :- fbm(h, X, Y, F), H is 14 * (F - 1).
% the slope: measured across a cell each way (here across `zoom` of its cells)
inner(X, Y) :- cell_xy(X, Y), map_side(S), X > 0, Y > 0, X < S - 1, Y < S - 1.
slope(X, Y, D) :- inner(X, Y), map_zoom(Z), XA is X - 1, XB is X + 1, YA is Y - 1, YB is Y + 1,
    height(XA, Y, HA), height(XB, Y, HB), height(X, YA, HC), height(X, YB, HD), D is (abs(HB - HA) + abs(HD - HC)) / Z.
slope(X, Y, 0) :- cell_xy(X, Y), \+ inner(X, Y).
kind(X, Y, 2) :- height(X, Y, H), H < 3.2.
kind(X, Y, 3) :- height(X, Y, H), H >= 3.2, slope(X, Y, D), D > 2.2.
kind(X, Y, 3) :- height(X, Y, H), H > 10.5, slope(X, Y, D), D =< 2.2.
kind(X, Y, 1) :- height(X, Y, H), H >= 3.2, H =< 10.5, slope(X, Y, D), D =< 2.2, fbm(f, X, Y, F), F > 1.52.
kind(X, Y, 0) :- height(X, Y, H), H >= 3.2, H =< 10.5, slope(X, Y, D), D =< 2.2, fbm(f, X, Y, F), F =< 1.52.
ground(X, Y, K, L) :- kind(X, Y, K), height(X, Y, H), L is round(H * 2).

% ?- aggregate_all(count, ground(_, _, 1, _), N).
