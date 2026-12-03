% A flow field for a real-time strategy game: thousands of units head for the same goal,
% so instead of one path search per unit the game computes, once, every cell's distance
% to the goal over the terrain and the direction to walk from it; each unit then just reads
% the arrow under its feet. Games compute these on the GPU (a compute shader spreads the
% distance as a wavefront, pass after pass). Here: four rules in the (min, +) semiring.
%
% The map is made procedurally, in rules: grass (cost 1), forest (cost 3, in 16x16
% blocks chosen by a hash), lakes (impassable discs). side(S) sets its size.
%
% Its page (flow.view: open it from pdl web) streams a few thousand units along the arrows and
% lets you move the goal and build walls; each change replaces facts in a pdl session, and the
% field is computed again. The page supplies wall(X, Y): cells made impassable (this file has
% none, so wall/2 is empty here); it also replaces goal/2.
:- dynamic wall/2.

% Pictures for pdl web (python -m pdl.web examples/gpu; see pdl/web/views.py):
%! app flow.view
%! device mps
%! view grid dist x=1 y=2 value=3
%! view grid route t=1 x=2 y=3
%! view grid cost x=1 y=2 value=3

side(256).
dig(0). dig(1). dig(2). dig(3). dig(4). dig(5). dig(6). dig(7). dig(8). dig(9). dig(10).
dig(11). dig(12). dig(13). dig(14). dig(15). dig(16). dig(17). dig(18). dig(19). dig(20).
dig(21). dig(22). dig(23). dig(24). dig(25). dig(26). dig(27). dig(28). dig(29). dig(30). dig(31).
coord(X) :- side(S), dig(A), dig(B), X is 32 * A + B, X < S.

lake(60, 70, 30).  lake(170, 40, 22).  lake(120, 160, 40).  lake(220, 210, 25).  lake(40, 210, 18).
water(X, Y) :- lake(CX, CY, R), coord(X), coord(Y), DX is max(X, CX) - min(X, CX),
               DY is max(Y, CY) - min(Y, CY), DX * DX + DY * DY < R * R.
forest(X, Y) :- coord(X), coord(Y), 0 is (X div 16 * 7919 + Y div 16 * 104729) mod 5.
cost(X, Y, 3) :- forest(X, Y), \+ water(X, Y), \+ wall(X, Y).
cost(X, Y, 1) :- coord(X), coord(Y), \+ forest(X, Y), \+ water(X, Y), \+ wall(X, Y).

goal(250, 128).

% dist(X, Y, D): the cheapest walk from cell X, Y to the goal (the cost of a walk: of the
% cells it leaves; the wavefront spreads from the goal into passable cells only)
:- table dist(_, _, min).
dist(X, Y, D) :- goal(X, Y), D = 0.
dist(X2, Y, D) :- dist(X, Y, D0), X2 is X + 1, cost(X2, Y, C), D is D0 + C.
dist(X2, Y, D) :- dist(X, Y, D0), X2 is X - 1, cost(X2, Y, C), D is D0 + C.
dist(X, Y2, D) :- dist(X, Y, D0), Y2 is Y + 1, cost(X, Y2, C), D is D0 + C.
dist(X, Y2, D) :- dist(X, Y, D0), Y2 is Y - 1, cost(X, Y2, C), D is D0 + C.

% the flow field: per cell, the neighbour to step to (0 east, 1 west, 2 south, 3 north),
% the one nearest the goal (ties: the lowest direction)
nb(X, Y, X2, Y, 0) :- dist(X, Y, _), X2 is X + 1.
nb(X, Y, X2, Y, 1) :- dist(X, Y, _), X2 is X - 1.
nb(X, Y, X, Y2, 2) :- dist(X, Y, _), Y2 is Y + 1.
nb(X, Y, X, Y2, 3) :- dist(X, Y, _), Y2 is Y - 1.
:- table best(_, _, min).
best(X, Y, K) :- nb(X, Y, X2, Y2, Dir), dist(X2, Y2, D2), dist(X, Y, D), D2 < D, K is D2 * 4 + Dir.
arrow(X, Y, Dir) :- best(X, Y, K), Dir is K mod 4.

:- table reachable(sum).
reachable(N) :- dist(_, _, _), N = 1.
:- table farthest(max).
farthest(D) :- dist(_, _, D).

% units on the map: how far each is, which way it goes first, and the route it walks by
% following the arrows (the cells it passes, the goal included)
unit(1, 5, 5).  unit(2, 60, 70).  unit(3, 128, 100).  unit(4, 10, 250).  unit(5, 200, 40).
orders(U, D, Dir) :- unit(U, X, Y), dist(X, Y, D), arrow(X, Y, Dir).
stranded(U) :- unit(U, X, Y), \+ dist(X, Y, _).
route(U, X, Y) :- unit(U, X, Y), dist(X, Y, _).
route(U, X2, Y) :- route(U, X, Y), arrow(X, Y, 0), X2 is X + 1.
route(U, X2, Y) :- route(U, X, Y), arrow(X, Y, 1), X2 is X - 1.
route(U, X, Y2) :- route(U, X, Y), arrow(X, Y, 2), Y2 is Y + 1.
route(U, X, Y2) :- route(U, X, Y), arrow(X, Y, 3), Y2 is Y - 1.
:- table route_length(_, sum).
route_length(U, N) :- route(U, _, _), N = 1.

% ?- reachable(N).
%    N = 53255.
% ?- farthest(D).
%    D = 418.
% ?- orders(U, D, Dir).
%    U = 1, D = 398, Dir = 0 ;
%    U = 3, D = 154, Dir = 0 ;
%    U = 4, D = 378, Dir = 0 ;
%    U = 5, D = 142, Dir = 0.
% unit 2 stands in a lake
% ?- stranded(U).
%    U = 2.
% ?- route_length(U, N).
%    U = 1, N = 369 ;
%    U = 3, N = 151 ;
%    U = 4, N = 365 ;
%    U = 5, N = 139.
