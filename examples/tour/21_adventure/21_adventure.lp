% 21 - Fun: a probabilistic parser for a text adventure
%
% The player types commands; the game must understand them. A probabilistic context-free
% grammar (PCFG) says how commands are built, and parsing finds the most likely tree.
% That is CKY parsing, the workhorse of statistical NLP (and of training grammars: the
% inside algorithm). On a GPU it is usually a page of batched tensor code - a padded chart,
% masks for different lengths, a loop over span lengths, einsums over split points and
% rules (bench/bench_parser.py has one, for comparison). Here it is a few rules, the same
% ones in two semirings, and the parse trees come out as terms. All commands are parsed
% at once, set-at-a-time. bench/bench_parser.py parses 32,000 commands in 0.33 s on MPS
% (0.56 s on the CPU); the hand-written batched PyTorch CKY takes 2.0 s, since its dense
% chart computes every span for every nonterminal, where the joins touch only what exists.

% Pictures for pdl web (python -m pdl.web; see pdl/web/views.py):
%! view tree parse
%! view grid best t=1 x=2 y=3 value=5
%! app 21_adventure.view

% ---------------------------------------------------------------- the grammar (CNF)
% bin(A, B, C, P): A -> B C with probability P;  lex(A, W, P): A -> word W
bin(cmd, v, np, 0.4).  bin(cmd, cmd, pp, 0.3).  bin(cmd, cmd, more, 0.15).  bin(cmd, go, dir, 0.15).
bin(more, and, cmd, 1.0).
bin(np, det, nom, 0.75).  bin(np, np, pp, 0.25).
bin(nom, adj, nom, 0.3).
bin(pp, p, np, 1.0).
lex(v, take, 0.3). lex(v, open, 0.25). lex(v, attack, 0.2). lex(v, put, 0.25).
lex(go, go, 1.0). lex(dir, north, 0.25). lex(dir, south, 0.25). lex(dir, east, 0.25). lex(dir, west, 0.25).
lex(and, and, 1.0).
lex(det, the, 0.7). lex(det, a, 0.3).
lex(adj, rusty, 0.2). lex(adj, red, 0.2). lex(adj, old, 0.2). lex(adj, golden, 0.2). lex(adj, sleeping, 0.2).
lex(nom, key, 0.1). lex(nom, door, 0.1). lex(nom, dragon, 0.1). lex(nom, sword, 0.1).
lex(nom, chest, 0.1). lex(nom, gem, 0.1). lex(nom, troll, 0.05). lex(nom, torch, 0.05).
lex(p, with, 0.5). lex(p, in, 0.3). lex(p, behind, 0.2).

% ---------------------------------------------------------------- what the player typed
% word(S, I, W): word I of command S;  len(S, N): its length
say(1, [take, the, rusty, key]).
say(2, [attack, the, troll, with, the, sword]).
say(3, [open, the, old, door, with, the, golden, key, and, go, north]).
say(4, [put, the, gem, in, the, chest, behind, the, sleeping, dragon]).
say(5, [take, the, door, the]).
word(S, 0, W) :- say(S, [W|_]).
rest(S, 1, T) :- say(S, [_|T]).
rest(S, I1, T) :- rest(S, I, [_|T]), I1 is I + 1.
word(S, I, W) :- rest(S, I, [W|_]).
len(S, N) :- rest(S, N, []).

% ---------------------------------------------------------------- parsing
% best(S, I, J, A, P): the most likely way A derives words I..J-1 of S (Viterbi: max, *)
:- table best(_, _, _, _, max).
best(S, I, J, A, P) :- word(S, I, W), lex(A, W, P), J is I + 1.
best(S, I, K, A, P) :- best(S, I, J, B, P1), best(S, J, K, C, P2), bin(A, B, C, Q), P is P1 * P2 * Q.

% inside(S, I, J, A, P): the same in the sum-product semiring: all the ways (inside algorithm)
:- table inside(_, _, _, _, sum).
inside(S, I, J, A, P) :- word(S, I, W), lex(A, W, P), J is I + 1.
inside(S, I, K, A, P) :- inside(S, I, J, B, P1), inside(S, J, K, C, P2), bin(A, B, C, Q), P is P1 * P2 * Q.

understood(S, P) :- len(S, N), best(S, 0, N, cmd, P).
probability(S, P) :- len(S, N), inside(S, 0, N, cmd, P).
nonsense(S) :- len(S, _), \+ understood(S, _).

% ---------------------------------------------------------------- the best tree, as a term
% the split that gave each best value (its backpointer), then the tree, top-down from the
% command: only the spans on the best tree are built
split(S, I, K, A, J, B, C) :- best(S, I, K, A, P), best(S, I, J, B, P1), best(S, J, K, C, P2),
                              bin(A, B, C, Q), P is P1 * P2 * Q.
:- table first(_, _, _, _, min).
first(S, I, K, A, J) :- split(S, I, K, A, J, _, _).
need(S, 0, N, cmd) :- understood(S, _), len(S, N).
need(S, I, J, B) :- need(S, I, K, A), first(S, I, K, A, J), split(S, I, K, A, J, B, _).
need(S, J, K, C) :- need(S, I, K, A), first(S, I, K, A, J), split(S, I, K, A, J, _, C).
tree(S, I, J, A, [A, W]) :- need(S, I, J, A), J is I + 1, word(S, I, W), lex(A, W, _).
tree(S, I, K, A, [A, T1, T2]) :- need(S, I, K, A), first(S, I, K, A, J), split(S, I, K, A, J, B, C),
                                 tree(S, I, J, B, T1), tree(S, J, K, C, T2).
parse(S, T) :- len(S, N), tree(S, 0, N, cmd, T).

% ?- parse(1, T).
%    T = [cmd, [v, take], [np, [det, the], [nom, [adj, rusty], [nom, key]]]].

% "with the sword": the weapon (cmd -> cmd pp), or a troll that has a sword (np -> np pp)?
% The grammar's probabilities decide: the weapon.
% ?- parse(2, T).
%    T = [cmd, [cmd, [v, attack], [np, [det, the], [nom, troll]]], [pp, [p, with], [np, [det, the], [nom, sword]]]].

% the best reading through each way of splitting the whole command
:- table reading(_, _, _, _, max).
reading(S, J, B, C, P) :- len(S, N), best(S, 0, J, B, P1), best(S, J, N, C, P2),
                               bin(cmd, B, C, Q), P is P1 * P2 * Q.
% ?- reading(2, J, B, C, P).
%    J = 1, B = v, C = np, P = 1.378125e-5 ;
%    J = 3, B = cmd, C = pp, P = 1.65375e-5.

% ?- understood(S, P).
%    S = 1, P = 0.0003780001 ;
%    S = 2, P = 1.65375e-5 ;
%    S = 3, P = 8.372111e-10 ;
%    S = 4, P = 4.688383e-9.

% the inside probability adds up all the parses: more than the best one for 2, 3 and 4
% (where do "with the golden key" and "behind the sleeping dragon" attach?), not for 1
% ?- probability(S, P).
%    S = 1, P = 0.0003780001 ;
%    S = 2, P = 3.031876e-5 ;
%    S = 3, P = 1.534887e-9 ;
%    S = 4, P = 1.9014e-8.

% ?- nonsense(S).
%    S = 5.
