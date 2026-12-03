% 03 - Recursion
%
% A recursive rule is evaluated bottom-up to a fixpoint: semi-naive iteration joins only
% the facts that are new since the previous round, until nothing new appears. Unlike
% Prolog, left recursion is fine and cycles cannot loop: every answer is derived once.
%! app 03_recursion.view

edge(a, b). edge(b, c). edge(c, a). edge(c, d). edge(d, e). edge(f, g).

% transitive closure (left recursive: it would not terminate in Prolog without tabling)
path(X, Y) :- edge(X, Y).
path(X, Z) :- path(X, Y), edge(Y, Z).

node(X) :- edge(X, _).
node(Y) :- edge(_, Y).

on_cycle(X) :- path(X, X).
connected(X, Y) :- path(X, Y).
connected(X, Y) :- path(Y, X).

% ?- path(a, X).
%    X = a ;
%    X = b ;
%    X = c ;
%    X = d ;
%    X = e.

% ?- on_cycle(X).
%    X = a ;
%    X = b ;
%    X = c.

% ?- path(X, g).
%    X = f.

% ?- aggregate_all(count, path(_, _), N).
%    N = 17.

% Same generation (a classic Datalog benchmark): two nodes at the same depth below a
% common ancestor.
up(ann, bob). up(pat, bob). up(bob, tom). up(liz, tom). up(jim, pat).
sg(X, X) :- up(X, _).
sg(X, X) :- up(_, X).
sg(X, Y) :- up(X, P), sg(P, Q), up(Y, Q).

% ?- sg(jim, Y).
%    Y = jim.

% statistics shows the strata, iterations and relation sizes of the evaluation
% ?- statistics.
%    % device cpu, 5 strata (0 GPU-resident), 11 iterations, last evaluation N.NNN sec
%    %   connected                        25
%    %   edge                              6
%    %   node                              7
%    %   on_cycle                          3
%    %   path                             17
%    %   sg                               10
%    %   up                                5
%    true.
