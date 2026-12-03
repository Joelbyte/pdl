% Fire - a fluid with heat, buoyancy and combustion, in Datalog (lattice Boltzmann).
%
% The air is a lattice of cells, and in each cell nine populations of particles f(X, Y, I, F),
% one per direction I (at rest, 4 straight, 4 diagonal). A step: every cell's density and
% velocity are sums over its populations; each population relaxes toward the equilibrium of
% that density and velocity (collision); then it moves one cell on in its direction
% (streaming), bouncing back from walls. That is all of fluid dynamics at low speeds - the
% Navier-Stokes equations come out in the limit. Heat and smoke are two more lattices
% g(K, X, Y, I, G) (K: 0 heat, 1 smoke; five directions), carried by the flow and spreading;
% heat pushes the air up (buoyancy); fuel burns where it is hot enough, giving heat and smoke.
%
% Every relation here is a box of integers - cells, directions, kinds - and pdl keeps them as
% arrays (the manual's "Dense tables"): sums over a cell are array sums, collision is
% elementwise, streaming moves each population to where link/6 says (a scatter), and the rules
% that read a small table of directions are unrolled, one copy per direction.
%
% One evaluation is one time step: from the state (f, g, fuel) the rules derive the next state
% (f1, g1, fuel1). The page (fire.view) runs these rules beside it and makes that the state
% (carry - the state stays in the engine). From the page: block(X, Y) walls, add_fuel(X, Y, Q),
% clear(X, Y) (fuel taken away), spark(X, Y, E) heat, puff(X, Y, E) smoke, wind(V).

%! app fire.view
%! view grid amount x=2 y=3 value=4

% facts the page gives (its input), and the state it carries from one step to the next
:- dynamic block/2, puff/3, add_fuel/3, clear/2, f/4, g/5, fuel/3.

size(80, 60).
dig(0). dig(1). dig(2). dig(3). dig(4). dig(5). dig(6). dig(7). dig(8). dig(9). dig(10).
dig(11). dig(12). dig(13). dig(14). dig(15). dig(16). dig(17). dig(18). dig(19). dig(20).
dig(21). dig(22). dig(23). dig(24). dig(25). dig(26). dig(27). dig(28). dig(29). dig(30). dig(31).
cx(X) :- size(W, _), dig(A), dig(B), X is 32 * A + B, X < W.     % (lattices up to 1024 wide)
cy(Y) :- size(_, H), dig(A), dig(B), Y is 32 * A + B, Y < H.
wall(X, 0) :- cx(X).                       % floor and ceiling (left and right wrap around)
wall(X, Y) :- cx(X), size(_, H), Y is H - 1.
wall(X, Y) :- block(X, Y).                 % walls drawn on the page
air(X, Y) :- cx(X), cy(Y), \+ wall(X, Y).

% ---------------------------------------------------------------- the lattice
% direction I: its step (offsets + 1: 0 left/down, 1 none, 2 right/up), its weight, its
% velocity; directions 0-4 with weights w5 for heat and smoke; the opposite direction
d9(0, 1, 1, 0.44444445, 0.0, 0.0).
d9(1, 2, 1, 0.11111111, 1.0, 0.0).   d9(2, 1, 2, 0.11111111, 0.0, 1.0).
d9(3, 0, 1, 0.11111111, -1.0, 0.0).  d9(4, 1, 0, 0.11111111, 0.0, -1.0).
d9(5, 2, 2, 0.027777778, 1.0, 1.0).  d9(6, 0, 2, 0.027777778, -1.0, 1.0).
d9(7, 0, 0, 0.027777778, -1.0, -1.0). d9(8, 2, 0, 0.027777778, 1.0, -1.0).
w5(0, 0.33333334). w5(1, 0.16666667). w5(2, 0.16666667). w5(3, 0.16666667). w5(4, 0.16666667).
opp(0, 0). opp(1, 3). opp(2, 4). opp(3, 1). opp(4, 2). opp(5, 7). opp(6, 8). opp(7, 5). opp(8, 6).

% where a population moving from a cell in direction I lands, and its direction then: the
% next cell (left and right wrap around), or back into its own cell from a wall. (It
% changes only when the walls do: the engine keeps it from step to step.)
link(X, Y, I, X2, Y2, I) :- air(X, Y), d9(I, DX, DY, _, _, _), size(W, _),
    X2 is (X + DX + W - 1) mod W, Y2 is Y + DY - 1, air(X2, Y2).
link(X, Y, I, X, Y, J) :- air(X, Y), d9(I, DX, DY, _, _, _), size(W, _),
    X2 is (X + DX + W - 1) mod W, Y2 is Y + DY - 1, wall(X2, Y2), opp(I, J).

% ---------------------------------------------------------------- constants (lattice units)
omega(1.85).          % the flow's relaxation: viscosity (1 / omega - 0.5) / 3
buoyancy(0.0025).      % upward force per unit of heat
wind(0.0).            % sideways force (from the page)
relax(heat, 1.8, 0.985).     % heat and smoke: relaxation (spreading), share kept per step
relax(smoke, 1.95, 0.996).
ignition(0.15).        % fuel burns above this heat
rate(0.0015).           % fuel burnt per step
heat_value(40.0).      % heat per unit of fuel burnt
soot(5.0).            % smoke per unit of fuel burnt

% ---------------------------------------------------------------- the flow
% density, and momentum as what moves right minus what moves left (sums of populations,
% positive: a sum whose total is 0 has no row, as a count of 0 has none)
:- table rho(_, _, sum).
rho(X, Y, F) :- f(X, Y, _, F).
:- table right(_, _, sum).
right(X, Y, F) :- f(X, Y, I, F), d9(I, 2, _, _, _, _).
:- table left(_, _, sum).
left(X, Y, F) :- f(X, Y, I, F), d9(I, 0, _, _, _, _).
:- table up(_, _, sum).
up(X, Y, F) :- f(X, Y, I, F), d9(I, _, 2, _, _, _).
:- table down(_, _, sum).
down(X, Y, F) :- f(X, Y, I, F), d9(I, _, 0, _, _, _).
u(X, Y, R, UX, UY) :- rho(X, Y, R), right(X, Y, RI), left(X, Y, LE), up(X, Y, UP), down(X, Y, DO),
    UX is max(-0.25, min(0.25, (RI - LE) / R)), UY is max(-0.25, min(0.25, (UP - DO) / R)).

% collision: each population relaxes toward the equilibrium of its cell's density and
% velocity (BGK - the one formula of the method); forces push the populations along them
:- table post(_, _, _, sum).
post(X, Y, I, P) :- f(X, Y, I, F), u(X, Y, R, UX, UY), d9(I, _, _, W, CX, CY), omega(Om),
    EU is CX * UX + CY * UY,
    P is F + Om * (W * R * (1.0 + 3.0 * EU + 4.5 * EU * EU - 1.5 * (UX * UX + UY * UY)) - F).
post(X, Y, I, P) :- ga(0, X, Y, T), d9(I, _, _, W, _, CY), buoyancy(B), P is 3.0 * W * CY * B * T.
post(X, Y, I, P) :- wind(V), V \= 0.0, f(X, Y, I, _), d9(I, _, _, W, CX, _), P is 3.0 * W * CX * V.
% air without populations (the start; a wall taken away): at rest
stated(X, Y) :- f(X, Y, _, _).
post(X, Y, I, W) :- air(X, Y), \+ stated(X, Y), d9(I, _, _, W, _, _).

% streaming: each population moves on (or bounces back)
f1(X2, Y2, J, P) :- post(X, Y, I, P), link(X, Y, I, X2, Y2, J).

% ---------------------------------------------------------------- heat and smoke
% two scalars on a five-direction lattice, kept only where there is some; the kinds numbered
% (integer keys: arrays - the page reads amount(heat | smoke, X, Y, A))
kind(heat, 0). kind(smoke, 1).
:- table ga(_, _, _, sum).
ga(K, X, Y, G) :- g(K, X, Y, _, G).
:- table amount(_, _, _, sum).
amount(Kind, X, Y, A) :- ga(K, X, Y, A), kind(Kind, K).
krelax(K, Om, Keep) :- relax(Kind, Om, Keep), kind(Kind, K).
ksource(K, X, Y, E) :- source(Kind, X, Y, E), kind(Kind, K).
% collision as contributions per population: what stays of it (1 - omega), its share of the
% equilibrium W * A * (1 + 3 c.u) - in every direction, also where the cell had none - and
% the sources (burning fuel, the page's sparks)
:- table gpost(_, _, _, _, sum).
gpost(K, X, Y, I, P) :- g(K, X, Y, I, G), krelax(K, Om, Keep), P is Keep * (1.0 - Om) * G.
gpost(K, X, Y, I, P) :- ga(K, X, Y, A), u(X, Y, _, UX, UY), w5(I, W), d9(I, _, _, _, CX, CY),
    krelax(K, Om, Keep), P is Keep * Om * W * A * (1.0 + 3.0 * (CX * UX + CY * UY)).
gpost(K, X, Y, I, P) :- ksource(K, X, Y, E), w5(I, W), P is W * E.
% streaming; the tiniest populations are dropped (the lattices stay sparse)
g1(K, X2, Y2, J, P) :- gpost(K, X, Y, I, P), max(P, 0.0 - P) > 0.00001, link(X, Y, I, X2, Y2, J).

% ---------------------------------------------------------------- combustion
burn(X, Y, B) :- fuel(X, Y, Q), ga(0, X, Y, T), ignition(I), T > I, rate(R), B is min(Q, R).
source(heat, X, Y, E) :- burn(X, Y, B), heat_value(V), E is B * V.
source(smoke, X, Y, E) :- burn(X, Y, B), soot(S), E is B * S.
source(heat, X, Y, E) :- spark(X, Y, E), air(X, Y).
source(smoke, X, Y, E) :- puff(X, Y, E), air(X, Y).
fuel1(X, Y, Q2) :- fuel(X, Y, Q), burn(X, Y, B), Q2 is Q - B, Q2 > 0.001, \+ clear(X, Y).
fuel1(X, Y, Q) :- fuel(X, Y, Q), \+ burn(X, Y, _), air(X, Y), \+ clear(X, Y).
fuel1(X, Y, Q) :- add_fuel(X, Y, Q), air(X, Y), \+ fuel(X, Y, _).

% ---------------------------------------------------------------- a moment to try queries on
% (without a state the air is at rest: try a spark - the page sends these every step)
spark(40, 3, 1.0).

% ?- u(40, 3, R, UX, UY).
% ?- amount(K, 40, 3, A).
