% library(gpu): GPU-evaluated programs in pdl's own syntax, queried from Prolog.
% Start with:   pdl-swipl examples/prolog/constraints/constraints.pl     (or python -m pdl.swi ...)
%! app constraints.view
:- use_module(library(gpu)).
:- use_module(library(clpfd)).

% A program file (difference bounds, the tour's lesson 13): its answers carry clpfd constraints.
:- gpu_consult(timed, '../../tour/13_timed/13_timed.lp').  % (relative to this file)

% A program file with options: weighted finite domains (a knapsack table, constraints.lp).
:- gpu_program(knap, ['constraints.lp'], [domain(fd), fd_size(11)]).
:- gpu_load(knap, item/3, [[1,3,4], [2,4,5], [3,2,3], [4,5,8]]).

% Prolog clauses, translated (aggregate_all/3 becomes a body aggregate).
:- dynamic link/2.
link(a, b). link(b, c). link(a, c). link(c, d).
:- gpu_program(graph, [
       (reach(X, Y) :- link(X, Y)),
       (reach(X, Z) :- reach(X, Y), link(Y, Z)),
       (fanout(X, N) :- link(X, _), aggregate_all(count, reach(X, _), N))
   ]).
:- gpu_load(graph, link/2).

% ?- at(busy, T, R), T #= 6.          % R in 2..5: a constraint, not 4 answers
% ?- finished(T), T #< 3.             % false: done is reached at time 3 at the earliest
% ?- best(4, 10, V).                   % V = 15: the table's entry for weight 10
% ?- fanout(a, N).                    % N = 3
