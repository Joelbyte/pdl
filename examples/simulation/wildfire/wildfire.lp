% A wildfire, stage-indexed recursion: burning(T, X, Y) - cell X, Y burns at tick T (for one
% tick), burnt(T, X, Y) - it has burnt by tick T. Fire spreads from a burning cell to each
% neighbour that has not burnt, with a chance per neighbour (forest 70%: above the
% percolation threshold, it runs; grass 40%: it dies out). The coin is a hash of the two
% cells, so the rules use the tick only to step it: the stages stop when the fire is out.
%! app wildfire.view
:- dynamic terrain/4, ignite/2.   % (given by the page, or by a Prolog host)
flammable(X, Y, 40) :- terrain(X, Y, 0, _).
flammable(X, Y, 70) :- terrain(X, Y, 1, _).
nb(X, Y, X2, Y) :- flammable(X, Y, _), X2 is X + 1, flammable(X2, Y, _).
nb(X, Y, X2, Y) :- flammable(X, Y, _), X is X2 + 1, flammable(X2, Y, _).
nb(X, Y, X, Y2) :- flammable(X, Y, _), Y2 is Y + 1, flammable(X, Y2, _).
nb(X, Y, X, Y2) :- flammable(X, Y, _), Y is Y2 + 1, flammable(X, Y2, _).
spreads(X, Y, X2, Y2) :- nb(X, Y, X2, Y2), flammable(X2, Y2, P),
    Q is ((X * 7919 + Y * 104729 + X2 * 1299709 + Y2 * 15485863) * 40503 + 12345) mod 1000003,
    Q * Q mod 1000003 mod 100 < P.

burning(0, X, Y) :- ignite(X, Y), flammable(X, Y, _).
burning(T1, X2, Y2) :- burning(T, X, Y), spreads(X, Y, X2, Y2), \+ burnt(T, X2, Y2), T1 is T + 1.
burnt(T, X, Y) :- burning(T, X, Y).
burnt(T1, X, Y) :- burnt(T, X, Y), T1 is T + 1.

:- table fire_time(_, _, min).
fire_time(X, Y, T) :- burning(T, X, Y).
