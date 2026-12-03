/*  Exam timetabling: the GPU derives the constraints, fastfd solves them.

    Two exams conflict if some student takes both (a join over all enrolments: the part
    that grows with the data), and an exam comes after its prerequisites, directly or
    transitively. Those rules are the text file exams.lp; the instance (who takes what,
    the prerequisites) is a list of facts built from Prolog data. The timetable is a small
    CLP(FD) problem: the fewest slots such that conflicting exams differ and prerequisites
    come first.

        ?- timetable(T, Slots).

    Start with  pdl-swipl examples/prolog/exams/exams.pl  (or python -m pdl.swi ...).
*/
%! app exams.view
:- use_module(library(gpu)).
:- use_module('../../../fastfd/fastfd').

students([ ann-[algebra, analysis, physics],
           bob-[algebra, programming],
           cid-[analysis, programming, databases],
           dan-[physics, databases],
           eve-[algebra, databases] ]).

prerequisites([ algebra-analysis, analysis-physics, programming-databases ]).
% @manual examsProgram   (an excerpt in the manual)

instance(Facts) :-
    students(Ss), prerequisites(Ps),
    findall(takes(S, C), ( member(S-Cs, Ss), member(C, Cs) ), Takes),
    findall(prereq(A, B), member(A-B, Ps), Prereqs),
    append(Takes, Prereqs, Facts).

timetable(Timetable, Slots) :-
    instance(Facts),
    gpu_program(exams, ['exams.lp', Facts]),
% @end
    findall(C-_, course(C), Timetable),
    pairs_values(Timetable, Vs),
    length(Vs, N), Vs ins 1..N,
    forall_post(conflict(A, B), Timetable, A, B, #\=),
    forall_post(after(A, B), Timetable, A, B, #>),
    maplist(#>=(Slots), Vs),
    once(labeling([min(Slots), ff], Vs)).

% post X Rel Y for the slots X, Y of every answer A-B of Goal
forall_post(Goal, T, A, B, Rel) :-
    findall(A-B, Goal, Pairs),
    post(Pairs, T, Rel).

post([], _, _).
post([A-B|Ps], T, Rel) :-
    memberchk(A-X, T), memberchk(B-Y, T),
    G =.. [Rel, X, Y], call(G),
    post(Ps, T, Rel).
