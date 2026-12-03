% (min, +) shortest distances over road/3 (loaded from Prolog: examples/lp/route/route.pl)
% SWI-Prolog, on your own machine: pdl-swipl examples/lp/route/route.pl runs the whole program -
% Prolog tries the visiting orders, these rules compute what it asks (library(gpu)). The page,
% here and in a browser, runs only these rules and needs no Prolog.
%! app route.view
:- dynamic road/3.   % (given by the page, or by a Prolog host)
:- table dist(_, _, min).
dist(X, Y, D) :- road(X, Y, D).
dist(X, Z, D) :- dist(X, Y, D1), road(Y, Z, D2), D is D1 + D2.
