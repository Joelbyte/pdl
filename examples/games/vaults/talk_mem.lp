% talk_mem.lp - a case memory for talk_core.lp: the player's line is encoded as a vector and
% matched against groups of lines that mean the same thing; the best group's reply is said.
% Retrieval as attention, in joins and sums: no question forms, no frames.
%
%   pieces   each word (w:), each character trigram of each word with its edges (t:, so a typo
%            lands near the word), and the topic just talked of (p:, so "why?" finds the why
%            of the right thing) - as the trainer cut them (bench/talk_mem_train.py)
%   vector   the sum of the pieces' vectors (pvec/3, learned); its length, for the cosine
%   score    the cosine with each group's prototype (key/3); a group that follows a topic
%            (gprev/2) only after that topic, one that needs trust (gtrust/2) only with it
%   reply    the best group's replies (greply/3), one not said lately
%
% A character carries its memory (brannoc_memory.lp: memory_mode(on), the vectors, the
% groups); talk_core.lp says when it answers: a line not about trade, matched surely enough.

:- dynamic ambient_topic/1, scene/1, gscene/2, gdrop/1, gdefer/1, gword/2, chat_seed/1, gguard/2, memory_mode/1, mdim/1, pvec/3, key/3, gtopic/2, gprev/2, gtrust/2, greply/3, grate/3, mem_topic/1.

% ---------------------------------------------------------------- the line, in pieces
mpiece(P) :- memory_mode(on), tok(_, W), atom_concat('w:', W, P).
mpiece(P) :- memory_mode(on), tok(_, W), atom_concat('<', W, A1), atom_concat(A1, '>', A), atom_length(A, L), L3 is L - 3,
    between(0, L3, I), sub_atom(A, I, 3, _, T), atom_concat('t:', T, P).
mpiece(P) :- memory_mode(on), qprev(T), atom_concat('p:', T, P).
mpiece(P) :- memory_mode(on), mfa(A), atom_concat('f:', A, P).   % (the reader's features: senses, their pairs, the shape)
mfa(A) :- lfeat(0, F), term_to_atom(F, A).
qprev(T) :- mem_topic(T).
qprev(T) :- \+ mem_topic(_), about(T).
qprev(T) :- refers_to(T).   % (what the line points to: its follow-ups open - talk_discourse.lp)

% ---------------------------------------------------------------- its vector, and the scores
mpv(D, P, V) :- mpiece(P), pvec(P, D, V).
qv(D, X) :- mdim(D), aggregate_all(sum(V), mpv(D, _, V), X).
qsq(D, Y) :- qv(D, X), Y is X * X.
qnorm(N) :- aggregate_all(sum(Y), qsq(_, Y), S), S > 0, N is sqrt(S).
gd(G, D, P) :- key(G, D, K), qv(D, X), P is K * X.
mem_group(G) :- gtopic(G, _).
g_ok(G) :- mem_group(G), \+ g_off(G).
g_off(G) :- gprev(G, T), \+ qprev(T).                       % (a follow-up of another topic)
g_off(G) :- gtrust(G, N), trust_now(K), K < N.              % (a secret, to a stranger)
g_off(G) :- gguard(G, G2), gtrust(G2, N), trust_now(K), K >= N.   % (a friend: the secret, not its guard)
% a character with scenes (scene/1, from the page): a group that fits only some scenes is off in the others
% ("on this floor, yes" is an ally's answer), and a group dropped is off always (NAME_mem_scene.lp:
% gscene/2, gdrop/1 - bench/talk_mem_scene.py NAME)
g_off(G) :- gscene(G, _), \+ g_scene_ok(G).
g_scene_ok(G) :- gscene(G, S), scene(S).
g_off(G) :- gdrop(G).
graw(G, S) :- g_ok(G), qnorm(N), aggregate_all(sum(P), gd(G, _, P), S0), S is S0 / N.
gscore(G, S) :- graw(G, S0), gbonus(G, B), S is S0 + B.
mem_raw(S) :- mem_top(G), graw(G, S).   % (how well the line matches the group chosen, by its words alone)
% a line that points back ("is it older?", "did he fear anything?") and names nothing new: the
% topic of the talk counts for more than a word it happens to share with another group
% and a line that points to a thing - a pronoun resolved, "you said ..." matched to his line
% (talk_discourse.lp: refers_to/1): groups about it count for more, groups about another for less
points_back :- tok(_, W), it_word(W), \+ thing_named.
gbonus(G, B) :- g_ok(G), aggregate_all(sum(X), gboost(G, X), B).
gboost(G, 0.0) :- g_ok(G).
gboost(G, 0.08) :- g_ok(G), points_back, \+ refers_to(_), qprev(T), gtopic(G, T).
gboost(G, 0.2) :- g_ok(G), refers_to(E), gtopic(G, E).
% the line's own words among the words a group's lines are made of (gword/2, bench/talk_mem_train.py):
% the group of what was asked counts for more than one of its shape - "what does it look like?" is a
% question of looks, not of tea and ale
gboost(G, 0.1) :- g_ok(G), mem_word_support(G).
mem_word_support(G) :- g_ok(G), tok(_, W), atom_length(W, L), L >= 4, gword(G, W).
mem_word_support(G) :- g_ok(G), k_cw(St), gword(G, St).
% (a group of another thing than the one pointed to counts for less - but not one of the character's
% ambient topics, always about: Brannoc's shop, ambient_topic/1)
gboost(G, -0.1) :- g_ok(G), refers_to(_), gtopic(G, T), \+ refers_to(T), \+ not_ref(T), \+ ambient_topic(T).
gboost(G, -0.15) :- g_ok(G), refers_to(E), gtopic(G, T), \+ refers_to(T), rival(E, T).   % (another who could be
rival(E, T) :- refers_to(E), male(E), male(T), T \== E.                                     % "he": not the one meant)
rival(E, T) :- refers_to(E), female(E), female(T), T \== E.
mem_top_s(S) :- aggregate_all(max(X), gscore(_, X), S).
mem_top(G) :- mem_top_s(S), aggregate_all(min(G2), gscore(G2, S), G).
mem_second(S2) :- mem_top(G), aggregate_all(max(X), other_gs(G, X), S2).
other_gs(G, X) :- mem_top(G), gscore(G2, X), G2 \== G.
mem_margin(M) :- mem_top_s(S), mem_second(S2), M is S - S2.

% ---------------------------------------------------------------- the reply: one not said lately
mem_reply_k(G, K, T) :- mem_top(G), greply(G, K, T).
mem_fresh(G, K) :- mem_reply_k(G, K, T), atom_string(A, T), \+ said_text(A, _).   % (said lately: kept as atoms)
mem_n(G, N) :- mem_top(G), aggregate_all(count, mem_fresh(G, _), N), N > 0.
mem_pick(G, K) :- mem_n(G, N), turn_now(Tn), mem_seed(Sd), R is (Tn + Sd) mod N, mem_fresh(G, K), aggregate_all(count, earlier_fresh(G, K, _), R).
mem_seed(Sd) :- chat_seed(S), Sd is S mod 9973.   % (the game's seed, given by the page: another game, other words)
mem_seed(0) :- \+ chat_seed(_).
earlier_fresh(G, K, K2) :- mem_fresh(G, K), mem_fresh(G, K2), K2 < K.
mem_pick(G, K) :- mem_top(G), \+ mem_n(G, _), aggregate_all(min(K2), greply(G, K2, _), K).
mem_text(T) :- mem_top(G), mem_pick(G, K), greply(G, K, T0), fill_name(T0, T).
fill_name(T0, T) :- mem_reply_k(_, _, T0), \+ sub_atom(T0, _, _, _, '{pname}'), T = T0.
fill_name(T0, T) :- mem_reply_k(_, _, T0), sub_atom(T0, B, 7, A, '{pname}'), sub_atom(T0, 0, B, _, X), sub_atom(T0, _, A, 0, Y),
    the_pname(N), atomic_list_concat([X, N, Y], T).
the_pname(N) :- pname1(N).
the_pname("friend") :- \+ pname1(_).
