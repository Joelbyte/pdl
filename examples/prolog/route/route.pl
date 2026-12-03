/*  Prolog searches, the GPU answers the heavy subqueries on demand: the best order to visit
    a few sites on a large road network.

    The (min, +) shortest distances are a demand-mode GPU program: only distances from the
    sites are derived (magic sets), and gpu_batch/1 asks for all of them in one GPU round.
    The search over visiting orders is ordinary Prolog.

        ?- grid(60), best_route(0, [1234, 2400, 3599, 777], Route, Cost).

    The program is the text file route.lp; the roads are loaded in bulk with gpu_load/3.

    Start with  pdl-swipl examples/prolog/route/route.pl  (or python -m pdl.swi ...).
*/
%! app route.view
:- use_module(library(gpu)).
:- use_module(library(lists)).
:- use_module(library(aggregate)).

:- gpu_program(roads, ['route.lp'], [demand(true)]).

%!  grid(+N) is det.
%
%   An N x N grid of one-way-both-ways roads with pseudo-random lengths 1..9.

grid(N) :-
    Last is N * N - 1,
    findall([A, B, W], ( between(0, Last, A), X is A mod N, Y is A // N,
                         (   X + 1 < N, B is A + 1 ; Y + 1 < N, B is A + N ),
                         W is 1 + (A * 7 + B * 13) mod 9 ), Fwd),
    findall([B, A, W], member([A, B, W], Fwd), Bwd),
    append(Fwd, Bwd, Roads),
    gpu_clear(roads, road/3),
    gpu_load(roads, road/3, Roads).

%!  best_route(+Start, +Sites, -Route, -Cost) is semidet.
%
%   The cheapest order to visit Sites from Start (and back).

best_route(Start, Sites, Route, Cost) :-
    All = [Start|Sites],
    findall(A-B-D, gpu_batch(( member(A, All), dist(A, B, D), memberchk(B, All) )), Ds),
    aggregate_all(min(C, R), ( permutation(Sites, R), append([Start|R], [Start], Tour),
                               tour_cost(Tour, Ds, C) ), min(Cost, Route)).

tour_cost([_], _, 0).
tour_cost([A, B|T], Ds, C) :-
    memberchk(A-B-D, Ds),
    tour_cost([B|T], Ds, C0),
    C is C0 + D.
