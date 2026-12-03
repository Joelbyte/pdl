% Flow fields for every squad at once: dist(S, X, Y, D) - the walking cost from cell X, Y to
% the goal of squad S - for all squads and all cells in one fixpoint (the squads' wavefronts
% advance side by side on the GPU). terrain(X, Y, Kind, Level) comes from the map's cell
% array, goal(S, X, Y) and blocked(X, Y) (cells on fire) from the game too. A step costs the
% kind of the cell it enters (grass 2, forest 5, rock 8; water: impassable) plus the climb
% (levels of half a metre).
%! app squads.view
% (on the GPU where there is one: new orders recompute every field, a wavefront of a hundred or
% more small rounds - 40-55 ms in the GPU-resident loop, 230-250 ms on the CPU, a pause the
% walking units would show; their ticks are the same either way)
%! device mps
:- dynamic terrain/4, blocked/2, goal/3, unit/4.   % (given by the page, or by a Prolog host)
kcost(0, 2). kcost(1, 5). kcost(3, 8).
pass(X, Y, C, H) :- terrain(X, Y, K, H), kcost(K, C), \+ blocked(X, Y).

:- table dist(_, _, _, min).
dist(S, X, Y, D) :- goal(S, X, Y), pass(X, Y, _, _), D = 0.
dist(S, X2, Y, D) :- dist(S, X, Y, D0), X2 is X + 1, pass(X2, Y, _, H2), pass(X, Y, C, H), D is D0 + C + max(H, H2) - H2.
dist(S, X2, Y, D) :- dist(S, X, Y, D0), X is X2 + 1, pass(X2, Y, _, H2), pass(X, Y, C, H), D is D0 + C + max(H, H2) - H2.
dist(S, X, Y2, D) :- dist(S, X, Y, D0), Y2 is Y + 1, pass(X, Y2, _, H2), pass(X, Y, C, H), D is D0 + C + max(H, H2) - H2.
dist(S, X, Y2, D) :- dist(S, X, Y, D0), Y is Y2 + 1, pass(X, Y2, _, H2), pass(X, Y, C, H), D is D0 + C + max(H, H2) - H2.

% Each unit's next step: the neighbouring cell closest to its squad's goal (Dir 0: east,
% 1: west, 2: south, 3: north; a tie goes to the lower Dir). unit(U, S, X, Y): the units'
% cells. Only these answers go back to the game: the fields stay on the GPU between runs,
% so a run with only new unit positions computes just this rule.
step(0, 2, 1). step(1, 0, 1). step(2, 1, 2). step(3, 1, 0).
:- table way(_, min).
way(U, Q) :- unit(U, S, X, Y), dist(S, X, Y, D), step(Dir, DX, DY),
    X2 is X + DX - 1, Y2 is Y + DY - 1, dist(S, X2, Y2, D2), D2 < D, Q is D2 * 4 + Dir.
