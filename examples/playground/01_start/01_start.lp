% Start here: a program of your own
%
% The playground is for your programs: change this one (Run: Ctrl/Cmd-Enter; Save writes the
% file), or make a new one (+ new program, in the list on the left). The tabs show any program:
%   program map    the predicates, and which feed which: click one for its rules and its rows
%   rule profile   what each rule derives in the model: a rule that never fires stands out
%   why · why not  a query's answers, each with the rules and facts that derive it (the rules
%                  used are marked in the source); no answer: the literal of each rule that fails
%   changes        after a Run: what your edit added and took away, relation by relation
%   + view         a picture of a relation - a graph, a grid, a chart - written into the source
% Ask the queries below (click one), then open "why · why not". A row of a relation (the
% relations tab) is a question too: click it for its proof.
%! app start.view

parent(ann, bob). parent(ann, cid). parent(bob, dan). parent(cid, eve). parent(dan, fay).

ancestor(X, Y) :- parent(X, Y).
ancestor(X, Z) :- parent(X, Y), ancestor(Y, Z).

sibling(X, Y) :- parent(P, X), parent(P, Y), X \= Y.
cousin(X, Y) :- parent(P, X), parent(Q, Y), sibling(P, Q).

generation(ann, 0).
generation(Y, G) :- generation(X, G0), parent(X, Y), G is G0 + 1.

% ?- ancestor(ann, fay).
%    true.
% ?- cousin(dan, X).
%    X = eve.
% ?- generation(fay, G).
%    G = 3.
% ?- ancestor(fay, X).
%    false.
