% 04 - Negation
%
% Stratified negation: \+ p(X), as in Prolog (also not p(X)). A negated predicate
% is evaluated completely first (in an earlier stratum), so it cannot depend on the rule
% that negates it. Every variable of a negated atom must be bound elsewhere in the body
% (or be _).
%! app 04_negation.view

% @manual reach model reach/1 unreachable/1 sink/1 source/1   (the manual prints these lines, and their model)
edge(a, b). edge(b, c). edge(c, a). edge(c, d). edge(e, f).
start(a).

reach(X) :- start(X).
reach(Y) :- reach(X), edge(X, Y).
node(X) :- edge(X, _).
node(Y) :- edge(_, Y).

unreachable(X) :- node(X), \+ reach(X).
sink(X) :- node(X), \+ edge(X, _).
source(X) :- node(X), \+ edge(_, X).
% @end

% two levels of negation: three strata
safe(X) :- reach(X), \+ dangerous(X).
dangerous(X) :- reach(X), sink(X).

% ?- unreachable(X).
%    X = e ;
%    X = f.

% ?- sink(X).
%    X = d ;
%    X = f.

% ?- source(X).
%    X = e.

% ?- safe(X).
%    X = a ;
%    X = b ;
%    X = c.

% pdl's older spellings of the comparisons work too: <= for =<, != for \= and \==.
% ?- node(X), node(Y), X \= Y, edge(X, Y), \+ edge(Y, X).
%    X = a, Y = b ;
%    X = b, Y = c ;
%    X = c, Y = a ;
%    X = c, Y = d ;
%    X = e, Y = f.

% check lists predicates that are used but defined nowhere (none here)
% ?- check.
%    % No undefined predicates
%    true.
