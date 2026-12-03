% 06 - Aggregated predicates: semirings
%
% :- table dist(_, _, min). (SWI-Prolog's mode-directed tabling; or a head argument
% min(V), max(V) or sum(V)) keeps one value per group of the other arguments: the least,
% the greatest, or the sum over all derivations. With recursion this is a dynamic program
% in a semiring, solved by the same fixpoint:
%   min with +   (tropical)       shortest paths
%   max with min (bottleneck)     widest paths
%   sum with *   (counting)       numbers of paths or derivations
% min / max recursion converges on cyclic graphs; sum needs acyclic derivations.
%! app 06_semirings.view

% @manual shortest model dist/3   (the manual prints these lines, and their model)
road(a, b, 4). road(a, c, 1). road(c, b, 2). road(b, d, 1). road(c, d, 5). road(d, a, 3).

:- table dist(_, _, min).
dist(X, Y, D) :- road(X, Y, D).
dist(X, Z, D) :- dist(X, Y, D1), road(Y, Z, D2), D is D1 + D2.
% @end

% ?- dist(a, Y, D).
%    Y = a, D = 7 ;
%    Y = b, D = 3 ;
%    Y = c, D = 1 ;
%    Y = d, D = 4.

% widest path: the best bottleneck capacity between two places
% @manual widest model wide/3   (the manual prints these lines, and their model)
pipe(s, a, 10). pipe(s, b, 5). pipe(a, b, 15). pipe(a, t, 4). pipe(b, t, 9).
:- table wide(_, _, max).
wide(X, Y, C) :- pipe(X, Y, C).
wide(X, Z, C) :- wide(X, Y, C1), pipe(Y, Z, C2), C is min(C1, C2).
% @end

% ?- wide(s, t, C).
%    C = 9.

% counting: the number of paths in a DAG (the sum over all derivations)
% @manual count model paths/3   (the manual prints these lines, and their model)
link(1, 2). link(1, 3). link(2, 3). link(2, 4). link(3, 4). link(3, 5). link(4, 5).
:- table paths(_, _, sum).
paths(X, Y, N) :- link(X, Y), N = 1.
paths(X, Z, N) :- paths(X, Y, N), link(Y, Z).
% @end

% ?- paths(1, 5, N).
%    N = 5.

% an aggregate over a whole relation: the longest of the shortest distances
:- table diameter(max).
diameter(D) :- dist(_, _, D).

% ?- diameter(D).
%    D = 7.
