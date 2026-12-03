% Debug me: planning courses (two bugs to find)
%
% A student may take a course once every prerequisite of it is passed (and not a course passed
% already). The answers written under the queries are what the program SHOULD say: the page
% marks a query ≠ while the program says something else. Two rules are wrong. Find them with
% the tools:
%   - ?- can_take(ada, C). has no answer. Ask it (click it), open "why · why not", and follow
%     what fails: why not can_take(ada, compilers)? ... and why does the culprit hold?
%   - ?- needs(thesis, C). has a wrong answer. Ask it, pick the wrong answer in "why · why
%     not": its proof shows the rule and the facts that put it there.
% The rule profile and the program map help too. (The fixes are at the end of the file.)

course(intro). course(datalog). course(compilers). course(theory). course(thesis).

requires(datalog, intro).
requires(compilers, datalog).
requires(theory, intro).
requires(thesis, compilers).
requires(thesis, theory).

passed(ada, intro). passed(ada, datalog). passed(ada, theory).
passed(bob, intro).

student(S) :- passed(S, _).

% missing(S, C): S has not passed some prerequisite of C
missing(S, C) :- student(S), requires(C, P), \+ passed(S, C).

% can_take(S, C): every prerequisite of C passed, and C itself not yet
can_take(S, C) :- student(S), course(C), \+ missing(S, C), \+ passed(S, C).

% needs(C, P): P must be passed, sooner or later, before C
needs(C, P) :- requires(C, P).
needs(C, P) :- needs(C, Q), requires(P, Q).

% ?- can_take(ada, C).
%    C = compilers.
% ?- can_take(bob, C).
%    C = datalog ;
%    C = theory.
% ?- needs(thesis, C).
%    C = compilers ;
%    C = datalog ;
%    C = intro ;
%    C = theory.
% ?- needs(compilers, C).
%    C = datalog ;
%    C = intro.
%! app debug_me.view








































% The fixes (spoilers):
%   missing(S, C) :- student(S), requires(C, P), \+ passed(S, P).     (P, the prerequisite)
%   needs(C, P) :- needs(C, Q), requires(Q, P).                       (Q's prerequisite)
