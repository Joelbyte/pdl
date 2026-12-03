/*  20 - pdl inside SWI-Prolog: library(gpu)

    Prolog does what it is good at (search, cuts, I/O, clpfd), and hands the set-at-a-time
    parts to the GPU engine: a pdl program becomes a set of ordinary Prolog predicates.

    Start SWI-Prolog with pdl embedded (janus), from a shell:

        pdl-swipl examples/tour/20_swi/20_swi.pl
        (or python -m pdl.swi examples/tour/20_swi/20_swi.pl)

    In Emacs, prolog-mode can run it as its Prolog (M-x run-prolog, then C-c C-b here):

        (setq prolog-program-name "pdl-swipl")

    The answers under the queries are SWI-Prolog's (tests/test_tour.py checks them).
*/
:- use_module(library(gpu)).
:- use_module(library(clpfd)).
:- use_module(library(lists)).

% 1. A program from Prolog clauses: path/2 becomes a Prolog predicate that backtracks over
%    the answers the engine derived (all at once, on first call).

:- gpu_program(tc, [[ (path(X, Y) :- edge(X, Y)),
                      (path(X, Z) :- path(X, Y), edge(Y, Z)),
                      edge(a, b), edge(b, c), edge(c, d) ]], [device(cpu)]).

% ?- path(a, X).
%    X = b ;
%    X = c ;
%    X = d.

% Facts added later are propagated incrementally at the next call (semi-naive from them).
% ?- gpu_assert(tc, edge(d, e)), findall(Y, path(a, Y), L).
%    L = [b,c,d,e].

% 2. A program from a pdl text file (all of pdl's language: here min-aggregates), and a
%    Prolog search on top of it: the cheapest order to visit some places and come back.

:- gpu_program(roads, ['../06_semirings/06_semirings.lp'], [device(cpu)]).

tour(Start, Places, [Start|Order], Cost) :-
    findall(C-O, ( permutation(Places, O),
                   append([Start|O], [Start], Stops),
                   legs(Stops, C) ), Tours),
    min_member(Cost-Order, Tours).

legs([_], 0).
legs([A, B|T], C) :- dist(A, B, D), legs([B|T], C0), C is C0 + D.

% ?- tour(a, [b, c, d], Route, Cost).
%    Route = [a,c,b,d], Cost = 7.

% 3. Prolog clause lists keep Prolog's terms and operators: symbolic differentiation,
%    answered on demand (only what the call d(Expr, x, D) needs is derived).

:- gpu_program(deriv,
       [[ (d(U + V, X, DU + DV) :- d(U, X, DU), d(V, X, DV)),
          (d(U * V, X, DU * V + U * DV) :- d(U, X, DU), d(V, X, DV)),
          (d(U ^ N, X, N * U ^ N1 * DU) :- integer(N), N1 is N - 1, d(U, X, DU)),
          (d(exp(U), X, exp(U) * DU) :- d(U, X, DU)),
          d(X, X, 1),
          (d(C, X, 0) :- atomic(C), C \== X) ]],
       [demand(true), device(cpu)]).

% ?- d(x ^ 3 + 2 * x, x, D).
%    D = 3*x^2*1+(0*x+2*1).

% 4. Constraints: a constrained pdl predicate posts its constraint with clpfd, so Prolog
%    can add its own and label.

:- gpu_program(timed, ['../13_timed/13_timed.lp'], [device(cpu)]).

% ?- finished(T), T #< 5, label([T]).
%    T = 3 ;
%    T = 4.

% ?- plan(A, B, C), A #= 1, label([B, C]).
%    A = 1, B = 4, C = 5 ;
%    A = 1, B = 4, C = 6 ;
%    A = 1, B = 5, C = 6.

% 5. Counting without enumerating, and engine statistics.
% ?- gpu_count(tc, path(_, _), N).
%    N = 10.
