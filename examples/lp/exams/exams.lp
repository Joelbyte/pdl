% Exam timetabling: the constraints, derived from the enrolments (examples/lp/exams/exams.pl)
% SWI-Prolog, on your own machine: pdl-swipl examples/lp/exams/exams.pl runs the whole program -
% Prolog finds the fewest slots with CLP(FD), these rules compute what it asks (library(gpu)).
% The page, here and in a browser, runs only these rules and needs no Prolog.
%! app exams.view
:- dynamic takes/2, prereq/2.   % (given by the page, or by a Prolog host)
conflict(A, B) :- takes(S, A), takes(S, B), A \= B.          % some student takes both
after(B, A) :- prereq(A, B).                                  % B comes after A
after(C, A) :- after(B, A), prereq(B, C).
course(C) :- takes(_, C).
