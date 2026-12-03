% talk_discourse.lp - what the talk so far points to, for talk_core.lp: the line is read against the
% conversation, not alone. Three well-known pieces, as rules:
%
%   the register   every thing named - by the player, and by the character in his reply (his own
%                  words: a memory reply's topic, the things his sentence names) - is remembered
%                  with when (recent/2, talk_qa.lp: the player's at 2t, his at 2t+1 - his words
%                  are the later ones of a turn)
%   reference      a pronoun is resolved to the latest thing that fits it (talk_qa.lp: he, she,
%                  it, they, that ... by gender and number); a line that says "you said ...",
%                  "earlier ...", "what was that about ...", "go back to ..." is matched to the
%                  line of his it shares the most words with, and points to what that line named
%   retrieval      what the line points to (refers_to/1) steers the case memory (talk_mem.lp):
%                  groups about it count for more, groups about another thing for less, and its
%                  follow-ups are open (qprev/1)

% ---------------------------------------------------------------- what he named (the register)
said_ment(E) :- move(mem(G)), gtopic(G, E), \+ not_ref(E).
said_ment(E) :- reply(T), \+ moved(kb), said_word(T, A), lex(A, topic(E)), \+ not_ref(E), \+ loose_said(A).
% (a move of knowledge: the things its record is about, not the words of his phrases - "Hollin talk" names no Hollin)
said_ment(T) :- k_said_now(R), krec_about(R, E, _), k_topic_of(E, T), \+ not_ref(T).
said_word(T, A) :- reply(T), split_string(T, " ", ".,!?;:\"()-'", Ws), member(W0, Ws), W0 \== "", string_lower(W0, L),
    atom_string(A, L).
said_word(T, A) :- reply(T), split_string(T, " ", ".,!?;:\"()-", Ws), member(W0, Ws), string_lower(W0, L0),
    string_concat(L, "'s", L0), L \== "", atom_string(A, L).   % ("Corwin's lantern")
not_ref(none). not_ref(player). not_ref(self).
loose_said(down). loose_said(keep). loose_said(level). loose_said(levels). loose_said(guard). loose_said(rest).
loose_said(deep). loose_said(light). loose_said(dark). loose_said(gold). loose_said(family).
% (a character adds its own: a word of its replies that names one of its topics only loosely - Lydia's shop)

% ---------------------------------------------------------------- what the line points to
% a pronoun resolved (talk_qa.lp's m/2), when the line names no thing of its own
named_now :- m(I, E), \+ person(E), tok(I, W), \+ it_word(W).
pron_ent(E) :- m(I, E), tok(I, W), it_word(W), \+ person(E), \+ named_now.
% "you said ...": the line of his that shares the most words with this one
back_cue :- tok(I, you), J is I + 1, tok(J, W), back_verb(W).
back_cue :- tok(_, earlier).
back_cue :- tok(I, what), J is I + 1, tok(J, was), K is J + 1, tok(K, that).
back_cue :- tok(I, go), J is I + 1, tok(J, back).
back_cue :- tok(I, back), J is I + 1, tok(J, to).
back_cue :- tok(I, you), J is I + 1, tok(J, were), K is J + 1, tok(K, saying).
back_verb(said). back_verb(say). back_verb(mentioned). back_verb(mention). back_verb(told). back_verb(talked).
back_verb(spoke). back_verb(spoken).
back_word(St) :- back_cue, tok(_, W), atom_length(W, L), L >= 3, \+ dull_q(W), \+ back_noise(W), back_stem(W, St).   % ("sea": three letters are enough, the dull words aside)
back_stem(W, St) :- tok(_, W), atom_concat(St, s, W), atom_length(St, L), L >= 4.
back_stem(W, W) :- tok(_, W).
back_noise(said). back_noise(mentioned). back_noise(mention). back_noise(earlier). back_noise(told). back_noise(talked).
back_noise(back). back_noise(again). back_noise(then). back_noise(that). back_noise(something). back_noise(thing).
back_hit(A, St) :- said_text(A, _), back_word(St), downcase_atom(A, Lo), sub_atom(Lo, _, _, _, St).
back_n(A, Tn, N) :- said_text(A, Tn), aggregate_all(count, back_hit(A, _), N), N > 0.
back_top(N) :- aggregate_all(max(N2), back_n(_, _, N2), N).
back_when(Tn) :- back_top(N), aggregate_all(max(T2), back_n(_, T2, N), Tn).
back_line(A) :- back_when(Tn), back_top(N), back_n(A, Tn, N).
back_ent(E) :- back_line(A), atom_string(A, S), split_string(S, " ", ".,!?;:\"()-'", Ws), member(W0, Ws), string_lower(W0, L),
    atom_string(W, L), lex(W, topic(E)), \+ not_ref(E), \+ loose_said(W).
back_ent(E) :- back_line(A), atom_string(A, S), split_string(S, " ", ".,!?;:\"()-", Ws), member(W0, Ws), string_lower(W0, L0),
    string_concat(L, "'s", L0), atom_string(W, L), lex(W, topic(E)), \+ not_ref(E).
refers_to(E) :- pron_ent(E).
refers_to(E) :- back_ent(E).

% ---------------------------------------------------------------- "you said ..." when he did not
% the player says he said something, nothing he said matches, and it names nothing he knows of:
% he says so (not "I don't follow")
back_claim :- tok(I, you), J is I + 1, tok(J, W), back_verb(W).
back_claim :- tok(I, what), J is I + 1, tok(J, was), K is J + 1, tok(K, that), L is K + 1, tok(L, about).
cand(1, not_said) :- back_claim, back_word(_), \+ back_line(_), \+ claim_known.
claim_known :- m(_, E), \+ person(E), knows(E, _).   % (it names a thing he knows of: that, answered)
tpl(not_said, 1, 1, "I don't recall saying that.").
