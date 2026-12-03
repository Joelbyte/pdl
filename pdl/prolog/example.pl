% Example for library(gpu). Run with:
%   pdl-swipl pdl/prolog/example.pl     (or: python -m pdl.swi pdl/prolog/example.pl,
%                                        with the Python pdl is installed in)
% then e.g.  ?- path(a, X).   ?- unreachable(X).   ?- gpu_assert(tc, edge(d, e)), path(a, e).
:- use_module(library(gpu)).
:- dynamic edge/2.

edge(a, b). edge(b, c). edge(c, a). edge(c, d). edge(x, y).

:- gpu_program(tc, [
       (path(X, Y) :- edge(X, Y)),
       (path(X, Z) :- path(X, Y), edge(Y, Z)),
       (node(X) :- edge(X, _)),
       (node(X) :- edge(_, X)),
       (unreachable(X) :- node(X), \+ path(a, X), X \== a)
   ]).
:- gpu_load(tc, edge/2).
