% Neighbours and flocks, every few frames. at(CX, CY, A): unit A stands in grid cell CX, CY
% (cells 2 world units wide, numbered from 1). Units in the same or adjacent cells are near
% (the game checks the exact distance and pushes them apart); a flock is a connected
% component of the near graph (its smallest unit id names it).
%! app flocks.view
:- dynamic at/3.   % (given by the page, or by a Prolog host)
d(0). d(1). d(2).
near(A, B) :- at(CX, CY, A), d(DX), d(DY), CX2 is CX + DX - 1, CY2 is CY + DY - 1, at(CX2, CY2, B), A < B.

:- table flock(_, min).
flock(A, L) :- at(_, _, A), L = A.
flock(B, L) :- flock(A, L), near(A, B).
flock(A, L) :- flock(B, L), near(A, B).
