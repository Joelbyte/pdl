% 01 - Facts and queries
%
% A program is a list of clauses, each ended by a full stop. A fact says that a relation
% holds of some constants: atoms (lowercase), integers, floats and "strings".
%
% In Emacs (pdl-mode): C-c C-b loads this buffer as the program (unloading the one
% before), starting pdl's toplevel if needed;
% C-c C-e runs the query written on the current line after ?- and moves to the next one;
% C-c C-z switches between the buffer and the toplevel. Under each query is the answer
% the toplevel prints (tests/test_tour.py checks that it still does).
%! app 01_facts.view
%! queries off

parent(tom, bob).
parent(tom, liz).
parent(bob, ann).
parent(bob, pat).
parent(pat, jim).

age(tom, 72). age(bob, 45). age(liz, 41). age(ann, 19). age(pat, 17). age(jim, 1).

% A query asks for the values of its variables (capitalised) that make it true. Answers
% are sets: each distinct answer is printed once.
% ?- parent(tom, X).
%    X = bob ;
%    X = liz.

% ?- parent(X, ann).
%    X = bob.

% A query without variables is true or false.
% ?- parent(bob, jim).
%    false.

% A conjunction, joined on the shared variable Y: the grandchildren of tom.
% ?- parent(tom, Y), parent(Y, Z).
%    Y = bob, Z = ann ;
%    Y = bob, Z = pat.

% _ is anonymous: each _ is a different variable that is not reported.
% ?- parent(X, _).
%    X = bob ;
%    X = pat ;
%    X = tom.

% Comparisons: = \= == \== < =< > >= (pdl's older != and <= work too).
% ?- age(P, A), A < 20.
%    P = ann, A = 19 ;
%    P = jim, A = 1 ;
%    P = pat, A = 17.

% Some of SWI-Prolog's built-ins work at the prompt (help. lists them).
% ?- aggregate_all(count, parent(_, _), N).
%    N = 5.

% ?- findall(C, parent(bob, C), L).
%    L = [ann, pat].

% ?- aggregate_all(max(A), age(_, A), Oldest).
%    Oldest = 72.
