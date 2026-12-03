% 13 - Constraints: difference bounds (timed systems)
%
% Arguments that only constraints relate are constrained: linear constraints in braces,
% {T >= 1, T - R =< 5}, as SWI-Prolog's library(clpq) writes them. A stored tuple is a
% constraint over them, standing for all its (infinitely many) integer solutions.
% :- domain(dbm): conjunctions of bounds X - Y =< c and X =< c (difference-bound matrices,
% as in timed-automata checkers).
% A new constraint is kept only if no stored one already entails it, so the fixpoint of
% a timed system's zones is reached even though time is unbounded.
%! app 13_timed.view

% @manual timed model   (the manual prints these lines, and their model)
:- domain(dbm).

% a timed automaton: a state holds the time T and the time R of the clock's last reset
% (the clock is T - R). Wait in idle at most 5; go to busy after 1, resetting the clock;
% leave busy between 2 and 4 time units later.
at(idle, T, R) :- {T =:= 0, R =:= 0}.
at(idle, T, R) :- at(idle, T0, R), {T >= T0, T - R =< 5}.
at(busy, T, R) :- at(idle, T, R0), {T >= 1, R =:= T}.
at(busy, T, R) :- at(busy, T0, R), {T >= T0, T - R =< 4}.
at(done, T, R) :- at(busy, T, R0), {T - R0 >= 2, R =:= T}.
finished(T) :- at(done, T, _).
% @end

% the answer is a constraint: when can the job be done?
% ?- finished(T).
%    {T>=3}.

% ?- at(L, T, R).
%    L = idle, {0<=T<=5, R=0} ;
%    L = busy, {1<=R<=5, 0<=T-R<=4} ;
%    L = done, {T-R=0, T>=3}.

% a constrained body with an ordinary head: is done reachable before time 3?
early :- at(done, T, _), {T =< 2}.
reachable(L) :- at(L, _, _).

% ?- early.
%    false.

% ?- reachable(L).
%    L = busy ;
%    L = done ;
%    L = idle.

% scheduling with precedences and deadlines: start times as difference constraints
plan(A, B, C) :- {A >= 0, B - A >= 3, C - A >= 2, C - B >= 1, C =< 6}.
% ?- plan(A, B, C).
%    {C<=6, A>=0, B-C<=-1, A-B<=-3}.
