% 02 - Rules
%
% A rule derives facts: the head holds for every assignment of the variables that makes
% the body true. The engine works set-at-a-time: a rule is a join of whole relations
% (tensors), not a search for one answer at a time.
%! app 02_rules.view

parent(tom, bob). parent(tom, liz). parent(bob, ann). parent(bob, pat). parent(pat, jim).
female(liz). female(ann). female(pat).
male(tom). male(bob). male(jim).

mother(M, C) :- parent(M, C), female(M).
father(F, C) :- parent(F, C), male(F).
grandparent(G, C) :- parent(G, P), parent(P, C).

% \= keeps a person from being their own sibling
sibling(X, Y) :- parent(P, X), parent(P, Y), X \= Y.
sister(S, X) :- sibling(S, X), female(S).

% several rules for one predicate: their union
person(X) :- male(X).
person(X) :- female(X).

% ?- grandparent(G, C).
%    G = bob, C = jim ;
%    G = tom, C = ann ;
%    G = tom, C = pat.

% ?- sibling(X, Y).
%    X = ann, Y = pat ;
%    X = bob, Y = liz ;
%    X = liz, Y = bob ;
%    X = pat, Y = ann.

% ?- sister(S, ann).
%    S = pat.

% ?- mother(M, C).
%    M = pat, C = jim.

% listing shows the clauses of a predicate (C-c C-o on a predicate in Emacs)
% ?- listing(sibling).
%    sibling(X, Y) :-
%        parent(P, X),
%        parent(P, Y),
%        X \= Y.
%    
%    true.

% model prints everything the program derives (as the command line pdl does)
% ?- aggregate_all(count, person(_), N).
%    N = 6.
