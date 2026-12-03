% (min, +) shortest distances over road/3 (loaded from Prolog: examples/prolog/route/route.pl)
%! app route.view
:- dynamic road/3.   % (given by the page, or by a Prolog host)
:- table dist(_, _, min).
dist(X, Y, D) :- road(X, Y, D).
dist(X, Z, D) :- dist(X, Y, D1), road(Y, Z, D2), D is D1 + D2.
