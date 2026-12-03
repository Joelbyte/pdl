% Exam timetabling: the constraints, derived from the enrolments (examples/prolog/exams/exams.pl)
%! app exams.view
:- dynamic takes/2, prereq/2.   % (given by the page, or by a Prolog host)
conflict(A, B) :- takes(S, A), takes(S, B), A \= B.          % some student takes both
after(B, A) :- prereq(A, B).                                  % B comes after A
after(C, A) :- after(B, A), prereq(B, C).
course(C) :- takes(_, C).
