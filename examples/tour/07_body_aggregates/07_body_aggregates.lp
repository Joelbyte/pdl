% 07 - Aggregates in rule bodies
%
% Op(E : literals), with Op one of sum, min, max: E summed / minimised / maximised over
% the solutions of the literals, per binding of the rest of the body. sum(1 : ...) counts.
% The literals are evaluated in an earlier stratum (like a negation).
%! app 07_body_aggregates.view

% @manual aggregates model sp/3 outdeg/2 hub/1 ecc/2 radius/1 max_load/1   (the manual prints these lines, and their model)
node(a). node(b). node(c). node(d).
edge(a, b, 2). edge(b, c, 3). edge(a, c, 7). edge(c, d, 1). edge(b, d, 9).

outdeg(X, N) :- node(X), N is sum(1 : edge(X, _, _)).
hub(X) :- node(X), sum(1 : edge(X, _, _)) >= 2.
% @end
heaviest(X, W) :- node(X), W is max(C : edge(X, _, C)).

% ?- outdeg(X, N).
%    X = a, N = 2 ;
%    X = b, N = 2 ;
%    X = c, N = 1.

% ?- hub(X).
%    X = a ;
%    X = b.

% ?- heaviest(X, W).
%    X = a, W = 7 ;
%    X = b, W = 9 ;
%    X = c, W = 1.

% @manual aggregates   (part 2)
% shortest paths written with a body aggregate: one step of the (min, +) product
:- table sp(_, _, min).
sp(X, Y, D) :- edge(X, Y, D).
sp(X, Y, D) :- node(X), node(Y), D is min(D1 + D2 : sp(X, Z, D1), edge(Z, Y, D2)).
ecc(X, E) :- node(X), E is max(D : sp(X, _, D)).

% aggregates of aggregates, in more semirings: the radius, a min of ecc's maxima (of sp's
% minima); the most weight leaving one node, a max of sums
:- table radius(min).
radius(E) :- ecc(_, E).
:- table max_load(max).
max_load(S) :- node(X), S is sum(W : edge(X, _, W)).
% @end

% ?- sp(a, Y, D).
%    Y = b, D = 2 ;
%    Y = c, D = 5 ;
%    Y = d, D = 6.

% ?- ecc(X, E).
%    X = a, E = 6 ;
%    X = b, E = 4 ;
%    X = c, E = 1.

% ?- radius(E).
%    E = 1.

% ?- max_load(S).
%    S = 12.
