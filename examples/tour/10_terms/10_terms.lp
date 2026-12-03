% 10 - Compound terms and lists
%
% Arguments may be terms: f(X, Y), [H|T], [1, 2, 3]. A term is interned: it becomes one
% integer id, so relations of terms are still tensors of integers, and a join through a
% term's arguments (L = [H|T] with L in a relation) uses an index on them. Rules that take
% terms apart terminate by themselves; rules that build new terms must be bounded (as
% with arithmetic), or be evaluated on demand (11_demand.lp).
%! app 10_terms.view

% routes as lists of places, at most 4 roads long
road(a, b). road(b, c). road(c, d). road(b, d). road(d, a).
route(X, Y, [X, Y], 1) :- road(X, Y).
route(X, Z, [X|R], N) :- road(X, Y), route(Y, Z, R, N0), N is N0 + 1, N =< 4.

% ?- route(a, d, R, N).
%    R = [a, b, c, d], N = 3 ;
%    R = [a, b, d], N = 2.

% taking terms apart: the suffixes and members of the routes (no new terms are made)
suffix(R, R) :- route(_, _, R, _).
suffix(T, R) :- suffix([_|T], R).
visits(R, X) :- suffix([X|_], R).
simple(R) :- route(_, _, R, _), \+ repeated(R).
repeated(R) :- suffix([X|T], R), visits(T, X).

% routes that come back: they visit a twice, so they are not simple
% ?- route(a, a, R, N).
%    R = [a, b, c, d, a], N = 4 ;
%    R = [a, b, d, a], N = 3.

% ?- route(a, X, R, _), simple(R), X \= a.
%    X = b, R = [a, b] ;
%    X = c, R = [a, b, c] ;
%    X = d, R = [a, b, c, d] ;
%    X = d, R = [a, b, d].

% ?- aggregate_all(count, simple(_), N).
%    N = 15.

% terms as records: shapes, and type tests (integer/1, float/1, atom/1, atomic/1,
% compound/1, number/1) on values
shape(circle(2)). shape(rect(3, 4)). shape(square(5)). shape(label(big)).
area(circle(R), A) :- shape(circle(R)), A is 3 * R * R.
area(rect(W, H), A) :- shape(rect(W, H)), A is W * H.
area(square(S), A) :- shape(square(S)), A is S * S.
named(T) :- shape(T), T = label(X), atom(X).

% ?- area(S, A), A > 10.
%    S = circle(2), A = 12 ;
%    S = rect(3, 4), A = 12 ;
%    S = square(5), A = 25.

% ?- named(T).
%    T = label(big).
