% talk_core.lp - a general "symbolic language model" for game characters, in Datalog.
%
% A character is this core plus a fine-tune (brannoc.lp: who they are, what they know and sell,
% their voice). How the parts fit, and the steps (and retraining) of adding a character:
% examples/games/vaults/CHARACTERS.md. One turn: the player's words (heard/1) go through
%
%   words      the text in lower case, split into clauses and tokens (tok/2, clause_of/2)
%   senses     each token's meanings from the lexicon (talk_lexicon.lp: lex/2): synonyms,
%              numbers, items, topics; an unknown word mended by one letter (a deletion each
%              way) to a known one, else itself; phrases of two or three words (words/3,4)
%   features   the senses, each adjacent pair, a question, a negation (lfeat/1)
%   intent     learned: the examples (ex/3, talk_corpus.lp and the character's own) are
%              tokenized and counted the same way, and each intent scores the words by naive
%              Bayes - a prior and a sum of log probabilities (score/2), the best one meant;
%              what the conversation expects tilts it (a pending offer: yes or no); each
%              clause sure of itself counts on its own, a request before yes or no before
%              goodbye before the courtesies
%   slots      the items, numbers and topics named
%   abduction  what is not said but meant, as the cheapest explanation: an item from the
%              words (cost 0), what we were talking about (1), the player's need - hurt: a
%              ware that heals (2: heal_ware/1), the only thing for sale (3); a close second: ask which
%   state      carried from turn to turn: the focus, mood, trust, patience, an offer made,
%              what was said and told (focus/1 ... said/3)
%   move       what to do (move/1): the rules below, by intent, slots and state
%   words out  a template of the move (tpl/4 in parts: text and $slots), the character's own
%              before the core's, a different variant from the last ones said
%
% The corpus is counted once: it does not change from turn to turn, so the engine's run
% cache keeps it - a turn computes only the new words' rows.

% what it knows of words and of players, written by hand and distilled
:- include('talk_lexicon.lp').
:- include('talk_lexicon_distilled.lp').
:- include('talk_vocab.lp').              % (the words players use, and the common ones: from the corpus)
% the intents' weights, learned from the corpus (bench/talk_intents_train.py), are the character's to include:
% talk_weights.lp, the general ones, or its own fine-tuned ones (brannoc_weights.lp) - not both, they are
% the bulk of the program
:- include('talk_english.lp').            % (real words, not to be mended)
:- include('talk_words.lp').              % (word lists every character shares: stop words, the vaults' words ...)
% questions answered from knowledge, and what any character knows
:- include('talk_qa.lp').
:- include('talk_common.lp').
:- include('talk_mem.lp').                % (a case memory, when the character has one)
:- include('talk_discourse.lp').          % (what the talk so far points to: pronouns, "you said ...")
:- include('talk_know.lp').               % (talking from knowledge: records, sources, misquotes - kb/README.md)
:- include('talk_attitude.lp').           % (the attitude to the player: what a line does to it, how it colours the talk)

:- dynamic pfact/2, mem_min/1, heard/1, pc/5, turn/1, focus/1, about/1, claimed/1, said_text/2, recent/2, last_q/1, pname/1, mood/1, trust/1, patience/1, offer/3, said/3, told/1, met/0.
:- dynamic english/1, vocab_w/1, common_w/1, gw/3, gb/2, cw/3, cb/2, ex/3, lex/2, words/3, words/4, tpl/4, base_price/2, ware/1, persona/2, knows/2, reason_text/2.
:- dynamic heal_ware/1, one_ware/1.   % (a trader's ware that heals - Brannoc's potion: what the hurt need, and are offered)

% ---------------------------------------------------------------- words
% what was heard, in clauses (split at . , ! ? ;), each in words; a word's place counts across them
clause_text(C, Cl) :- heard(T), string_lower(T, Lo), split_string(Lo, ".,!?;:", " \t", P0), nth1(C, P0, Cl), Cl \== "".
raw(P, X) :- clause_text(C, Cl), split_string(Cl, " \t", "\"()", Ws), nth1(I, Ws, X0), split_string(X0, "-", "", Hs),
    atomic_list_concat(Hs, "", X1), atom_string(X1, X), X \== "", P is 100 * C + I.   % ("herb-wife": herbwife; a lone dash: none)
tok(J, W) :- raw(P, X), aggregate_all(count, (raw(P2, _), P2 < P), K), J is K + 1, atom_string(W, X).
clause_of(J, C) :- raw(P, _), aggregate_all(count, (raw(P2, _), P2 < P), K), J is K + 1, C is P // 100.
clause_of(J, 0) :- tok(J, _).   % (clause 0: all of it)
asked :- heard(T), sub_string(T, _, 1, _, "?").
ntoks(N) :- aggregate_all(count, tok(_, _), N).

% ---------------------------------------------------------------- senses (and mending)
vocab(W) :- lex(W, _).
vocab(W) :- vocab_w(W).
vocab(W) :- world_w(W).   % (the vaults' words, known as they are: talk_words.lp)
known(W) :- vocab(W).
dele(W, D) :- vocab(W), atom_length(W, N), N >= 4, between(1, N, I), I0 is I - 1,
    sub_atom(W, 0, I0, _, A), sub_atom(W, I, _, 0, B), atom_concat(A, B, D).
odd(W) :- tok(_, W), \+ known(W), \+ english(W), atom_length(W, N), N >= 5, \+ sub_atom(W, _, _, _, '\'').   % (she's, it's: left alone)
odd_del(W, D) :- odd(W), atom_length(W, N), between(1, N, I), I0 is I - 1,
    sub_atom(W, 0, I0, _, A), sub_atom(W, I, _, 0, B), atom_concat(A, B, D).
mend_to(W, V) :- odd(W), dele(V, W).            % (a letter too few)
mend_to(W, V) :- odd_del(W, V), vocab(V).       % (a letter too many)
mend_to(W, V) :- odd_del(W, D), dele(V, D).     % (a letter wrong, or two swapped)
% a letter held down ("byee", "nooo", "hiii"): a short word too
held(W) :- tok(_, W), \+ known(W), \+ english(W), atom_length(W, N), N >= 3, N < 5.
odd_del(W, D) :- held(W), atom_length(W, N), between(2, N, I), I0 is I - 1, I1 is I - 2,
    sub_atom(W, I1, 1, _, C), sub_atom(W, I0, 1, _, C), sub_atom(W, 0, I0, _, A), sub_atom(W, I, _, 0, B), atom_concat(A, B, D).
mend_to(W, V) :- held(W), odd_del(W, V), vocab(V).
mend_to(W, V) :- held(W), odd_del(W, D), odd_del2(D, V), vocab(V).
odd_del2(D, V) :- held(W), odd_del(W, D), atom_length(D, N), between(2, N, I), I0 is I - 1, I1 is I - 2,
    sub_atom(D, I1, 1, _, C), sub_atom(D, I0, 1, _, C), sub_atom(D, 0, I0, _, A), sub_atom(D, I, _, 0, B), atom_concat(A, B, V).
same_start(W, V) :- mend_to(W, V), sub_atom(W, 0, 1, _, C), sub_atom(V, 0, 1, _, C).
:- table mend(_, min).
mend(W, V) :- same_start(W, V).   % (the first letter is seldom the one mistyped)
word_as(W, W) :- tok(_, W), known(W).
word_as(W, V) :- tok(_, W), mend(W, V).
word_as(W, W) :- tok(_, W), \+ known(W), \+ mend(W, _), \+ poss_form(W, _).
word_as(W, V) :- poss_form(W, V).
poss_form(W, V) :- tok(_, W), \+ known(W), atom_concat(V, '\'s', W), known(V).   % ("cat's": cat)
poss_form(W, V) :- tok(_, W), \+ known(W), atom_concat(V0, s, W), \+ mend(W, _), atom_concat(V0, '', V), lex(V, thing(_)).
% a word's senses: the lexicon's, else itself
% phrases: two or three words with a sense of their own ("so long", "shake on it"), on the first
sense(I, M) :- words(A, B, M), tok(I, A0), word_as(A0, A), tok(J, B0), J is I + 1, word_as(B0, B).
sense(I, M) :- words(A, B, C, M), tok(I, A0), word_as(A0, A), tok(J, B0), J is I + 1, word_as(B0, B),
    tok(K, C0), K is I + 2, word_as(C0, C).
sense(I, M) :- tok(I, W), word_as(W, V), lex(V, M).
sense(I, w(V)) :- tok(I, W), word_as(W, V), \+ lex(V, _).
mended(W, V) :- word_as(W, V), W \== V.

% ---------------------------------------------------------------- features
% (the senses the questions' reader uses - aux, prop, rel - are not features: the word is)
qa_only(M) :- lex(_, M), functor(M, F, _), qa_f(F).
qa_f(aux). qa_f(prop). qa_f(rel).
nb_word(W) :- lex(W, M), \+ qa_only(M).
nsense(I, M) :- sense(I, M), \+ qa_only(M).
nsense(I, w(V)) :- tok(I, W), word_as(W, V), lex(V, _), \+ nb_word(V).
% (each clause its own)
clause(C) :- clause_of(_, C).
lfeat(C, M) :- nsense(I, M), clause_of(I, C).
lfeat(C, pair(A, B)) :- nsense(I, A), nsense(J, B), J is I + 1, clause_of(I, C), clause_of(J, C).
lfeat(C, question) :- asked, clause(C).
% the line's shape: its first word, a number in it, a question's form
lfeat(C, lead(W)) :- clause(C), aggregate_all(min(J), clause_of(J, C), J0), tok(J0, W0), word_as(W0, W).
lfeat(C, has_num) :- said_num(_), clause(C).
lfeat(C, yn_form) :- yn_form, clause(C).

% ---------------------------------------------------------------- intent: learned weights
% a softmax over the intents, trained offline on the corpus (bench/talk_intents_train.py) with these
% same features; its weights are facts - the general ones (gw/3, gb/2, talk_weights.lp), or a
% character's own, fine-tuned on its examples too (cw/3, cb/2)
fine_tuned :- cb(_, _).
w_of(I, F, X) :- cw(I, F, X), fine_tuned.
w_of(I, F, X) :- gw(I, F, X), \+ fine_tuned.
b_of(I, X) :- cb(I, X), fine_tuned.
b_of(I, X) :- gb(I, X), \+ fine_tuned.
intent(I) :- b_of(I, _).
seen_feat(F) :- w_of(_, F, _).
useful(C, F) :- lfeat(C, F), seen_feat(F).
cwt(C, I, F, X) :- useful(C, F), w_of(I, F, X).
evidence(C, I, E) :- clause(C), intent(I), aggregate_all(sum(X), cwt(C, I, _, X), E).
bias(I, B) :- intent(I), aggregate_all(sum(X), tilt(I, X), B).
score(C, I, S) :- b_of(I, P), evidence(C, I, E), bias(I, B), S is P + E + B.
informed(C) :- useful(C, _).
ctop(C, S) :- informed(C), aggregate_all(max(X), score(C, _, X), S).
act(C, I) :- ctop(C, S), score(C, I, S).
other_score(C, X) :- act(C, I), score(C, J, X), J \== I.
cmargin(C, M) :- ctop(C, S), aggregate_all(max(X), other_score(C, X), S2), M is S - S2.
% several clauses, each sure of itself ("thanks, goodbye"; "no, thanks"; "ok, i'll take it"):
% the one that asks for something wins, then yes or no, then leaving, then the courtesies;
% of equals, the surer. Otherwise all of it, as one.
strong(C) :- clause(2), clause(C), C > 0, cmargin(C, M), M >= 2.0, whole_unsure.
whole_unsure :- cmargin(0, M), M < 2.5.   % (the whole line read with confidence: that reading stands)
any_strong :- strong(_).
use(C) :- strong(C).
use(0) :- \+ any_strong.
act_rank(I, 1) :- intent(I), \+ courtesy(I, _).
courtesy(accept, 2). courtesy(decline, 2). courtesy(bye, 3). courtesy(insult, 4).
courtesy(thanks, 5). courtesy(praise, 5). courtesy(greet, 5). courtesy(small_talk, 5).
courtesy(tell_self, 4). courtesy(feeling, 4). courtesy(sympathy, 4). courtesy(boast, 4). courtesy(promise, 4).
act_rank(I, R) :- courtesy(I, R).
act_rank(I, 0) :- intent(I), offer(_, _, _), expected(I), \+ any_wh.   % (an offer standing: yes, no or a bid first)
expected(accept). expected(decline). expected(haggle).
act_key(C, K) :- use(C), act(C, I), act_rank(I, R), cmargin(C, M), K is 100 * R - M.
main_key(K) :- aggregate_all(min(X), act_key(_, X), K).
main_clause(C) :- main_key(K), act_key(C, K).
informed :- act(_, _).
best(I) :- main_clause(C), act(C, I).
top(S) :- main_clause(C), ctop(C, S).
margin(M) :- main_clause(C), cmargin(C, M).
also(I) :- use(C), act(C, I), \+ main_clause(C), \+ best(I).   % (what else was said)
% what the conversation expects: an offer made - yes or no; a question of ours - an answer
tilt(accept, 2.0) :- offer(_, _, _).
tilt(decline, 1.0) :- offer(_, _, _).
tilt(haggle, 1.0) :- offer(_, _, _).
% what the line's shape and the moment rule out, softly (the corpus cannot know the moment)
tilt(I, -2.0) :- a_question, telling(I).                   % (a question is not a statement)
telling(tell_self). telling(boast). telling(promise). telling(feeling).
tilt(accept, -1.5) :- \+ offer(_, _, _).                   % (nothing offered: little to agree to)
tilt(decline, -1.0) :- \+ offer(_, _, _).
tilt(haggle, -2.0) :- \+ offer(_, _, _), \+ price_num(_), \+ haggle_word.
haggle_word :- sense(_, M), haggle_w(M).
tilt(ask_self, 1.5) :- lf_c(_, F), lf_subj(F, self).       % (the question's subject decides: him, or a thing)
tilt(ask_about, 1.5) :- lf_c(_, F), lf_subj(F, E), \+ person(E).
tilt(ask_self, 1.5) :- sense(I, you), a_question, \+ owner(I, self), \+ taken_you(I).   % ("you" asked of)
tilt(ask_self, 1.0) :- owner(_, self), a_question.                                  % ("your eye", "your brother")
taken_you(I) :- tok(I, _), J is I + 1, tok(J, W), you_taker(W).
you_taker(sell). you_taker(have). you_taker(got). you_taker(know).
tilt(ask_why, -2.0) :- \+ trade_word_said, \+ offer(_, _, _), \+ haggle_word.   % (why, of a price)
% a sum named with an offer standing: below it, a bid; the same, a yes
price_like(N) :- said_num(N), offer(X, _, _), base_price(X, B), N * 2 >= B, \+ qty_pos(N), \+ qty_cue(N).
price_like(N) :- said_num(N), \+ offer(_, _, _), said_item(X), base_price(X, B), N * 2 >= B, \+ qty_pos(N), \+ qty_cue(N).
% ("make it four", "all five", "just one": how many, not how much)
qty_cue(N) :- said_num(N), sense(J, num(N)), I is J - 1, tok(I, W), qty_cue_w(W).
qty_cue(N) :- said_num(N), sense(J, num(N)), I is J - 2, tok(I, make), K is J - 1, tok(K, it).
qty_cue_w(all). qty_cue_w(just). qty_cue_w(only). qty_cue_w(another).
qty_pos(N) :- sense(I, item(_)), J is I - 1, sense(J, num(N)).      % ("two loaves": how many, not a price)
qty_pos(N) :- sense(I, item(_)), J is I - 1, tok(J, W), atom_number(W, N).
tilt(haggle, 3.0) :- offer(_, _, P), price_like(N), N < P.
tilt(accept, 3.0) :- offer(_, _, P), said_num(P).
tilt(ask_about, 1.0) :- said_topic(T), knows(T, _), T \== self.
tilt(ask_about, 1.0) :- asked, said_topic(T), knows(T, _), T \== self.   % (and asked: more so)
tilt(ask_about, 3.0) :- rare(_), sense(_, tell_w).   % ("heard of the unicorn?": a thing asked about)   % (a thing the character knows of, named)
% what was meant: the rules' reading - or, when a language model reads the line (llm/talk/talk_llm.lp, parked), its
% reading's kind
meant(I) :- llm_meant(I).
meant(I) :- rule_meant(I), \+ llm_read.
rule_meant(I) :- best(I), heard(_).
rule_meant(unknown) :- heard(_), \+ informed.

% ---------------------------------------------------------------- slots
said_item(X) :- sense(_, item(X)).
said_num(N) :- sense(J, num(N)), \+ level_no(J).
said_num(N) :- tok(J, W), atom_number(W, N), integer(N), \+ level_no(J).
level_no(J) :- tok(I, W), lvl_word(W), J is I + 1.   % ("level five": a place, not five of something)
lvl_word(level). lvl_word(lvl). lvl_word(floor).
said_topic(T) :- sense(_, topic(T)).
anaphor :- sense(_, anaphor).
negated :- sense(_, neg).
% how many: a number before the thing ("two potions"), else a small number said, else one
qty(N) :- item_qty(_, N), N > 1.
qty(N) :- \+ multi_q, qty_num(N).
qty(1) :- \+ multi_q, \+ qty_num(_).
multi_q :- item_qty(_, N), N > 1.

% ---------------------------------------------------------------- abduction: the item meant
% the cheapest explanation of an item the words need but may not name
needs_item(ask_price). needs_item(buy). needs_item(haggle). needs_item(ask_why).
hurt :- pc(_, HP, Max, _, _), HP * 2 =< Max.
:- table expl(_, min).
expl(X, 0) :- said_item(X).
expl(X, 0.5) :- anaphor, focus(X).
expl(X, 1) :- focus(X), \+ said_item(_).
expl(X, 1.5) :- offer(X, _, _), \+ said_item(_).
expl(X, 2) :- hurt, the_heal_ware(X), \+ said_item(_).
the_heal_ware(X) :- heal_ware(Y0), ware(Y0), aggregate_all(min(Y), (heal_ware(Y), ware(Y)), X).   % (one, if a trader has several)
expl(X, 3) :- ware(X), aggregate_all(count, ware(_), 1).
cheapest(C) :- aggregate_all(min(K), expl(_, K), C).
the_item(X) :- cheapest(C), expl(X, C), ware(X), aggregate_all(count, (expl(Y, C), ware(Y)), 1).
unclear_item :- meant(I), needs_item(I), \+ the_item(_), trade, \+ purse_said(_), \+ not_stocked(_), \+ two_items, \+ multi_offer.
% talk of trade: an offer or a thing in hand, or words of buying and paying
trade :- offer(_, _, _), \+ a_question.
trade :- offer(_, _, _), a_question, \+ lf_c(_, _).   % (a question in the middle of a deal is still a question)
trade :- focus(_), said_item(_).
trade :- said_num(_).
trade :- sense(I, M), trade_w(M), tok(I, W), \+ shop_word(W), \+ come_down_to(I).
come_down_to(I) :- tok(I, come), J is I + 2, tok(J, W), place_after(W).   % ("come down here": a going, not a price)
place_after(here). place_after(there). place_after(to). place_after(into). place_after(the). place_after(from).
shop_word(shop). shop_word(store). shop_word(items). shop_word(stock).   % (the shop named: not yet trade)
trade_w(price_w). trade_w(pay_w). trade_w(gold_w). trade_w(dear_w). trade_w(cheap_w). trade_w(buy_w).
trade_w(sell_w). trade_w(want_w). trade_w(offer_w).

% ---------------------------------------------------------------- prices (the character's base)
price(X, P) :- base_price(X, B), mood_now(M), trust_now(T), att_pct(A), P is max(1, round(B * (100 - 6 * T + 12 * max(0, 0 - M)) * A / 10000)).
floor_price(X, P) :- base_price(X, B), trust_now(T), att_pct(A), P is round(B * (80 - 3 * T) * A / 10000).
reason(X, base) :- base_price(X, _).
reason(X, rude) :- base_price(X, _), mood_now(M), M < 0.
reason(X, trusted) :- base_price(X, _), trust_now(T), T >= 2.

% ---------------------------------------------------------------- the state now, and next
turn_now(T) :- turn(T).
turn_now(0) :- \+ turn(_).
mood_now(M) :- mood(M).
mood_now(0) :- \+ mood(_).
trust_raw(T) :- trust(T).
trust_raw(1) :- \+ trust(_).
trust_now(T) :- trust_raw(T0), att_trust(B), T is max(0, min(5, T0 + B)).   % (as the attitude lets him show it: talk_attitude.lp)
patience_now(P) :- patience(P).
patience_now(3) :- \+ patience(_).
gold_now(G) :- pc(_, _, _, G, _).
gold_now(0) :- \+ pc(_, _, _, _, _).
% how the player's words move the character
feel(insult, -2, -1). feel(praise, 1, 0). feel(sympathy, 1, 1). feel(tell_self, 0, 1). feel(thanks, 1, 1). feel(greet, 0, 0). feel(bye, 0, 0).
felt(I) :- meant(I).
felt(I) :- also(I).
mood_delta(D) :- aggregate_all(sum(X), (felt(I), feel(I, X, _)), D).
trust_delta(D) :- aggregate_all(sum(X), (felt(I), feel(I, _, X)), D0), sold_bonus(B), D is D0 + B.
sold_bonus(1) :- moved(sold).
sold_bonus(0) :- \+ moved(sold).
turn1(T1) :- turn_now(T), T1 is T + 1.
mood1(M1) :- mood_now(M), mood_delta(D), M1 is max(-3, min(3, M + D)).
trust1(T1) :- trust_raw(T), trust_delta(D), T1 is max(0, min(5, T + D)).
patience1(P1) :- patience_now(P), move(counter(_, _, _)), P1 is P - 1.
patience1(P1) :- patience_now(P), \+ moved(counter), P1 is min(3, P + 0).
focus1(X) :- the_item(X).
focus1(X) :- move(recommend(X)), \+ the_item(_).            % (a language model's move: llm/talk/talk_llm.lp, parked)
focus1(X) :- focus(X), \+ the_item(_), \+ moved(recommend).
offer1(X, Q, P) :- move(quote(X, Q, P)).
offer1(X, Q, P) :- move(counter(X, Q, P)).
offer1(X, Q, P) :- move(agree(X, Q, P)).
offer1(X, Q, P) :- move(last_word(X, Q, P)).
offer1(X, Q, P) :- move(discount(X, Q, P)).                  % (a language model's move: llm/talk/talk_llm.lp, parked)
offer1(X, Q, P) :- offer(X, Q, P), keep_offer.
keep_offer :- meant(I), I \== accept, I \== decline, I \== buy, I \== ask_price, I \== haggle, I \== bye,
    \+ moved(quote), \+ moved(counter), \+ moved(agree), \+ moved(discount).
met1 :- heard(_).
met1 :- met.
told1(T) :- told(T).
told1(T) :- move(tell(T)).
told1(E) :- move(answer(describe(E))).
told1(T) :- move(mem(G)), gtopic(G, T), knows(T, _).   % (told from his case memory: told all the same)
% what we are talking of (for "it"), and what the last answer claimed (for "why?")
last_thing(E) :- aggregate_all(max(I), thing_at(I, _), I0), aggregate_all(min(E2), thing_at(I0, E2), E).
thing_at(I, E) :- m(I, E), \+ person(E), tok(I, W), \+ it_word(W).
about1(E) :- last_thing(E).
about1(E) :- \+ last_thing(_), move(answer(F)), lf_subj(F, E), \+ person(E).
about1(E) :- \+ last_thing(_), move(tell(E)), E \== self.
about1(E) :- \+ last_thing(_), about(E), \+ moved(answer), \+ moved(tell).
claimed1(T) :- move(answer(_)), claim(T).
claimed1(T) :- claimed(T), move(answer(why_last)).
said1(M, K, T) :- said(M, K, T), turn_now(Now), T >= Now - 6.
said1(M, K, Now) :- out(M, K, _), turn_now(Now).

% ---------------------------------------------------------------- moves
% the rules, most specific first (rank: the lowest number wins)
haggle_ok :- price_num(_).
price_num(N) :- said_num(N), \+ qty_pos(N).   % (a sum - not the number of things)
haggle_ok :- sense(_, M), haggle_w(M).
haggle_ok :- margin(M), M >= 2.
haggle_w(cheap_w). haggle_w(dear_w). haggle_w(price_w). haggle_w(offer_w). haggle_w(much_w). haggle_w(pay_w). haggle_w(gold_w).
haggling :- meant(haggle), haggle_ok.
haggling :- meant(accept), offer(_, _, P), price_like(N), N < P.          % ("ok 12", to 14: a bid)
haggling :- meant(buy), price_like(N), the_item(X), unit_price(X, P), N < P. % ("one for 10")
cand(1, refuse_more) :- haggling, offer(_, _, _), patience_now(P), P =< 0.
cand(2, clarify) :- unclear_item.
% yes to an offer: said so, or asked to buy what is offered ("i'll take it")
agrees :- meant(accept), sure_yes, \+ sense(_, bye_w), \+ sense(_, go_w), \+ other_qty_small, \+ other_price.
% gold changes hands only on a clear yes: a word of yes, of buying, or a sure reading
sure_yes :- sense(_, yes_w).
sure_yes :- sense(_, buy_w).
sure_yes :- sense(_, will_w).
sure_yes :- margin(M), M >= 1.5.
cand(3, confirm) :- meant(accept), offer(_, _, _), \+ sure_yes, \+ bare_item(_).   % (unsure: ask, do not sell)
offer1(X, Q, P) :- move(confirm), offer(X, Q, P).
% a ware named and little else ("blade", "potion x2"): that one, quoted
bare_item(X) :- said_item(X), ware(X), ntoks(N), N =< 3, \+ sense(_, yes_w), \+ sense(_, no_w), \+ a_question_wh.
a_question_wh :- any_wh.
cand(3, quote(X, Q, P)) :- bare_item(X), \+ two_items, qty(Q), unit_price(X, U), P is U * Q.
% one more of the same ("one more", "another", "same again")
more_req :- tok(I, more), J is I - 1, tok(J, W), more_w(W).
more_req :- tok(_, another).
more_req :- tok(I, same), J is I + 1, tok(J, again).
more_w(one). more_w('1'). more_w(two). more_w(a).
cand(3, quote(X, Q, P)) :- more_req, \+ said_item(_), focus(X), ware(X), qty(Q), unit_price(X, U), P is U * Q.
cand(3, quote(X, Q, P)) :- more_req, said_item(X), ware(X), qty(Q), unit_price(X, U), P is U * Q.
other_qty_small :- offer(_, Q, _), qty_num(N), N \== Q, \+ price_like(N).
other_price :- offer(_, _, P), price_like(N), N < P.   % (less than offered: a bid; as much or more: a yes)
cand(6, quote(X, Q, P)) :- meant(accept), offer(X, Q0, _), qty_num(Q), Q \== Q0, \+ price_like(Q), unit_price(X, U), P is U * Q.
% how much gold the player has; several things at once; the offer again
cand(3, purse_left) :- sense(_, me), sense(_, gold_w), a_question, \+ said_item(_), \+ said_num(_).
cand(3, purse_left) :- tok(_, purse), a_question, \+ said_item(_).
item_at(I, X) :- sense(I, item(X)), ware(X).
item_qty(X, Q) :- item_at(I, X), J is I - 1, sense(J, num(Q)).
item_qty(X, Q) :- item_at(I, X), J is I - 1, tok(J, W), atom_number(W, Q), integer(Q), Q =< 9.
item_qty(X, 1) :- item_at(I, X), J is I - 1, \+ num_sense(J), \+ num_tok(J), \+ times_after(I).
item_qty(X, Q) :- item_at(I, X), J is I + 1, tok(J, W), atom_concat(x, NA, W), atom_number(NA, Q), integer(Q).   % ("potion x2")
times_after(I) :- item_at(I, _), J is I + 1, tok(J, W), atom_concat(x, NA, W), atom_number(NA, _).
num_sense(J) :- sense(J, M), functor(M, num, 1).
num_tok(J) :- tok(J, W), atom_number(W, _).
two_items :- item_at(_, X), item_at(_, Y), X @< Y.
basket_part(X, P) :- two_items, item_qty(X, Q), unit_price(X, U), P is U * Q.
basket_item(X, Q, P) :- two_items, item_qty(X, Q), unit_price(X, U), P is U * Q.
offer1(X, Q, P) :- move(basket(_)), basket_item(X, Q, P).   % (several things offered at once: an offer each)
offer1(X, Q, P) :- move(basket(_)), \+ two_items, offer(X, Q, P).   % (the lot asked about again: kept)
cand(4, basket(T)) :- multi_offer, \+ said_item(_), \+ agrees_all, offer_total(T), basket_ask.
basket_ask :- meant(ask_price).
basket_ask :- total_said.
basket_ask :- sense(_, price_w).
multi_offer :- offer(X, _, _), offer(Y, _, _), X \== Y.
offer_total(T) :- multi_offer, aggregate_all(sum(P), offer(_, _, P), T).
cand(3, sold_all(T)) :- multi_offer, agrees_all, offer_total(T), gold_now(G), G >= T.
cand(3, short_all(T)) :- multi_offer, agrees_all, offer_total(T), gold_now(G), G < T.
agrees_all :- meant(accept), sure_yes, \+ sense(_, bye_w), \+ sense(_, go_w).
agrees_all :- meant(buy), sure_yes, \+ said_item(_).
deal(X, Q, P) :- move(sold_all(_)), offer(X, Q, P).
slot(M, price, T) :- move(M), M = sold_all(T).
slot(M, price, T) :- move(M), M = short_all(T).
% one thing more ("and a potion besides?", "a potion too"): added to what is offered
add_word :- tok(_, W), add_w(W).
add_w(also). add_w(too). add_w(besides). add_w(plus). add_w(another). add_w(well).
add_word :- tok(_, and), sense(_, M), buy_sign(M).   % ("and a potion": priced; "and i'll take a potion": added)
buy_sign(buy_w). buy_sign(want_w). buy_sign(will_w). buy_sign(give_w).
cand(4, add_on(X, Q, P, T)) :- add_word, offer(Y, _, _), said_item(X), X \== Y, ware(X), \+ two_items, \+ offer(X, _, _),
    qty(Q), unit_price(X, U), P is U * Q, aggregate_all(sum(P2), offer(_, _, P2), T0), T is T0 + P.
offer1(X, Q, P) :- move(add_on(X, Q, P, _)).
offer1(Y, Q, P) :- move(add_on(_, _, _, _)), offer(Y, Q, P).
item_move(add_on). qty_move(add_on).
slot(M, total, T) :- move(M), M = add_on(_, _, _, T).
slot(M, total, T) :- move(M), M = bundle_price(T).
% a bid for the lot: one price a thing
cand(4, bundle_price(T)) :- haggling, multi_offer, offer_total(T).
offer1(X, Q, P) :- move(bundle_price(_)), offer(X, Q, P).
% the number changed ("make that one", "just one", "three, then"): quoted again
cand(3, quote(X, N, P)) :- offer(X, Q0, _), \+ multi_offer, qty_num(N), N \== Q0, \+ price_like(N), \+ other_item(X), \+ meant(bye),
    \+ meant(haggle), unit_price(X, U), P is U * N.
cand(3, quote(X, N, P)) :- offer(X, Q0, _), \+ multi_offer, qty_num(N), N < Q0, meant(haggle), \+ price_like(N), unit_price(X, U), P is U * N.
cand(5, basket(T)) :- two_items, aggregate_all(sum(P), basket_part(_, P), T).
total_said :- tok(_, W), total_w(W).
total_w(altogether). total_w(total). total_w(together). total_w(everything).
cand(5, quote(X, Q, P)) :- total_said, \+ two_items, offer(X, Q, P).
slot(M, price, T) :- move(M), M = basket(T).
% what is not for sale ("can i buy wick?")
cand(5, not_for_sale(E)) :- tok(_, W), purchase_w(W), m(_, E), name(E, _, _), \+ ware(E), \+ person(E), \+ said_item(_), \+ plural(E).
purchase_w(buy). purchase_w(purchase). purchase_w(sell). purchase_w(buying). purchase_w(price).
slot(M, thing, N) :- move(M), M = not_for_sale(E), name(E, N0, _), sub_atom(N0, 0, 1, _, F), upcase_atom(F, U), sub_atom(N0, 1, _, 0, R), atomic_list_concat([U, R], N).
agrees :- meant(buy), sure_yes, offer(X, Q, _), \+ other_item(X), \+ other_qty(Q).
other_item(X) :- offer(X, _, _), said_item(Y), Y \== X.
other_qty(Q) :- offer(_, Q, _), said_num(N), N \== Q.
cand(3, sold(X, Q, P)) :- agrees, \+ multi_offer, offer(X, Q, P), gold_now(G), G >= P.
cand(3, short(X, Q, P)) :- agrees, \+ multi_offer, offer(X, Q, P), gold_now(G), G < P.
cand(3, no_offer) :- meant(accept), \+ offer(_, _, _).
cand(4, let_go) :- meant(decline), offer(_, _, _).
cand(5, agree(X, Q, N)) :- haggling, the_item(X), offer_qty(Q), price_num(N), asking(X, Q, A), floor_price(X, F), N >= F * Q, N < A.
cand(5, agree(X, Q, A)) :- haggling, the_item(X), offer_qty(Q), price_num(N), asking(X, Q, A), N >= A.
cand(5, counter(X, Q, C)) :- haggling, the_item(X), offer_qty(Q), price_num(N), floor_price(X, F), N < F * Q,
    asking(X, Q, A), C is max(F * Q, min(A - 1, round((F * Q + A) / 2))), C < A.
cand(5, counter(X, Q, C)) :- haggling, offer(X, Q, _), the_item(X), \+ price_num(_), floor_price(X, F),
    asking(X, Q, A), C is max(F * Q, min(A - 1, round((F * Q + A) / 2))), C < A.
cand(5, last_word(X, Q, A)) :- haggling, offer(X, Q, _), the_item(X), offer_qty(Q), floor_price(X, F), asking(X, Q, A), A =< F * Q,
    \+ said_num_at_least(X).
said_num_at_least(X) :- floor_price(X, F), price_num(N), N >= F.
asking(X, Q, A) :- offer(X, Q, A).
asking(X, Q, A) :- \+ offer(X, _, _), price(X, P), offer_qty(Q), A is P * Q.
cand(6, quote(X, Q, P)) :- meant(buy), the_item(X), qty(Q), unit_price(X, P0), P is P0 * Q.
cand(6, quote(X, 1, P)) :- haggling, \+ offer(_, _, _), \+ said_num(_), the_item(X), price(X, P).
% read as a bid, but no sum and no word of price: an item named is asked about - quote it
cand(6, quote(X, Q, P)) :- meant(haggle), \+ haggling, said_item(X), the_item(X), qty(Q), unit_price(X, U), P is U * Q.
unit_price(X, U) :- offer(X, Q, P), price(X, P0), U is min(P0, P // Q).
unit_price(X, P) :- price(X, P), \+ offer(X, _, _).
cand(6, quote(X, Q, P)) :- meant(ask_price), the_item(X), ask_qty(X, Q), unit_price(X, U), P is U * Q.
ask_qty(X, Q) :- the_item(X), qty(Q), Q > 1.
ask_qty(X, Q) :- the_item(X), qty(1), offer(X, Q, _).
ask_qty(X, 1) :- the_item(X), qty(1), \+ offer(X, _, _).
qty_num(N) :- said_num(N), N >= 1, N =< 9.
cand(6, explain(X)) :- meant(ask_why), the_item(X).
cand(7, wares) :- meant(ask_wares), \+ not_stocked(_), \+ selling_to_me.
% a character with no wares (Lydia): "which one do you mean?" is a shopkeeper's question - a line of
% buying or selling gets its "I do not trade" (its wares template; the core's below if it has none)
trader :- ware(_).
cand(1, wares) :- \+ trader, unclear_item, tok(_, W), trade_talk_w(W).
% the case memory answers a line not about trade, matched surely enough (talk_mem.lp)
mem_floor(X) :- mem_min(X).
mem_floor(0.6) :- \+ mem_min(_).
mem_sure :- mem_top_s(S), mem_floor(F), S >= F, mem_raw(R), R >= F - 0.08, \+ mem_off_topic.   % (talk_know.lp: of another thing)   % (what the talk points to picks among groups;
%   it does not make a weak match sure)
% (a goodbye goes to the rules: the page closes the talk on the rules' farewell move only; and the
% player's name, told, to the rules, which remember it - a memory group cannot)
mem_off_topic :- meant(bye), \+ a_question, sense(_, bye_w).   % (a goodbye said in words: "lets go down together" is no goodbye)
mem_off_topic :- told_name(_).
trade_i(buy). trade_i(haggle). trade_i(accept). trade_i(decline). trade_i(ask_price). trade_i(ask_wares). trade_i(purse).
trade_i(ask_why).
trade_meant :- meant(I), trade_i(I), I \== ask_why.        % (read as trade at all: the rules, which know the prices)
trade_meant :- meant(ask_why), trader.                     % ("why?" of a price - only where something is sold)
trade_meant :- said_item(X), ware(X), \+ a_question_wh, \+ ware_question(X).     % (a ware named, not asked about)
% (but a question about the ware that the memory has a group for - "I'm a knight, should I buy a torch?" - and
% no buying, price or haggling meant: the memory answers it)
ware_question(X) :- a_question, mem_top(G), gtopic(G, X), \+ meant(buy), \+ meant(ask_price), \+ meant(haggle).
cand(2, mem(G)) :- mem_sure, mem_top(G), \+ trade, \+ trade_meant, \+ hurt_said, \+ purse_said(_), \+ bare_item(_), \+ asked_my_name,
    \+ asked_fact(_).
out(mem, 0, T) :- move(mem(_)), mem_text(T0), atomic_list_concat([T0], T).
mem_topic1(T) :- move(mem(_)), last_thing(T).                          % (what the player named sets the topic)
mem_topic1(T) :- move(mem(G)), \+ last_thing(_), gtopic(G, T), T \== none.   % (else what was matched)
mem_topic1(T) :- \+ moved(mem), \+ moved(kb), about1(T).
mem_topic1(T) :- moved(kb), \+ k_kb_topic, about1(T).
k_kb_topic :- move(kb(_)), k_rank(R, 0), krec_about(R, _, 0).
% money said ("i only have 5 gold", "what can i get for 10"): what it buys
purse_said(N) :- sense(_, me), sense(_, have_w), said_num(N), sense(_, gold_w), \+ sense(_, give_w), \+ yn_form, \+ haggle_now, poor_or_only.
poor_or_only :- tok(_, only).
poor_or_only :- tok(_, just).
poor_or_only :- poor_word.
poor_or_only :- a_question.
haggle_now :- offer(_, _, _), price_num(_), \+ tok(_, only).
purse_said(N) :- tok(_, only), said_num(N), sense(_, gold_w), \+ sense(_, give_w), \+ qty_pos(N).
purse_said(N) :- sense(_, wh(what)), sense(_, buy_w), said_num(N), \+ offer(_, _, _).
purse_said(G) :- sense(_, me), poor_word, gold_now(G), \+ said_num(_), \+ offer(_, _, _).
poor_word :- tok(_, W), poor_w(W).
poor_w(poor). poor_w(broke). poor_w(skint). poor_w(afford).
buys_for(N, X, Q) :- purse_said(N), ware(X), price(X, P), P =< N, \+ one_ware(X), \+ purse_skip(X), Q is min(9, N // P).
:- dynamic purse_skip/1.   % (a ware a purse is not offered for, unasked - Brannoc's food: sold, not suggested)
buys_for(N, X, 1) :- purse_said(N), one_ware(X), price(X, P), P =< N.   % (one is enough of it - Brannoc's torch: never by the dozen)
cheapest_ware(X, P) :- aggregate_all(min(P2), (ware(X2), price(X2, P2)), P), ware(X), price(X, P).
% what a purse buys: what heals, if it reaches that far (what a delver needs most); else the cheapest
afford_heal :- heal_ware(X), buys_for(_, X, _).
cand(3, afford(X, Q, P)) :- afford_heal, heal_ware(X), buys_for(_, X, Q), price(X, U), P is U * Q.
cand(3, afford(X, Q, P)) :- \+ afford_heal, purse_said(N), aggregate_all(min(P0), (buys_for(N, X0, _), price(X0, P0)), P1), buys_for(N, X, Q),
    price(X, P1), P is P1 * Q.
cand(3, cannot_afford(N)) :- purse_said(N), \+ buys_for(N, _, _).
item_move(afford). qty_move(afford).
offer1(X, Q, P) :- move(afford(X, Q, P)).
slot(M, gold, N) :- move(M), M = cannot_afford(N).
% asked for what is not sold ("do you sell shields?"), or to buy from the player
% (the thing named after "sell", "have" or "buy" that is no ware of his and no thing he knows)
not_stocked(W) :- trade_verb(I), obj_word(I, W), \+ atom_concat(_, ing, W).
trade_verb(I) :- sense(I, sell_w), tok(I, T), \+ shop_word(T).
trade_verb(I) :- sense(I, have_w), a_question.
trade_verb(I) :- sense(I, buy_w), a_question.
obj_word(I, W) :- trade_verb(I), sense(J, w(W)), J > I, J =< I + 3, atom_length(W, L), L >= 4, \+ fn_word(W), \+ said_item(_), \+ thing_named.
fn_word(with). fn_word(from). fn_word(them). fn_word(they). fn_word(some). fn_word(that). fn_word(this). fn_word(what).
fn_word(here). fn_word(there). fn_word(your). fn_word(else). fn_word(more). fn_word(other). fn_word(things). fn_word(stuff).
fn_word(anything). fn_word(something). fn_word(today). fn_word(please). fn_word(sale). fn_word(cheap). fn_word(good).
fn_word(those). fn_word(these). fn_word(much). fn_word(many). fn_word(left). fn_word(back). fn_word(time). fn_word(money).
cand(5, no_stock(W)) :- not_stocked(W), \+ said_item(_).
slot(M, topic, W) :- move(M), M = no_stock(W).
selling_to_me :- tok(I, sell), sense(J, me), J < I, sense(K, you), K > I.
selling_to_me :- tok(I, buy), sense(J, you), J < I, a_question, \+ said_item(_).
selling_to_me :- tok(I, buy), clause_of(I, C), C > 0, tok(J, W), want_word(W), J < I, clause_of(J, C), \+ me_in(C).   % ("found a ring, want to buy it?")
want_word(want). want_word(wanna). want_word(wish).
me_in(C) :- sense(K, me), clause_of(K, C), C > 0.
cand(5, no_buying) :- selling_to_me.
% a question answered from knowledge (talk_qa.lp): when the line asks, and is not about trade
qa_intent(ask_about). qa_intent(ask_self). qa_intent(ask_why). qa_intent(ask_help). qa_intent(ask_how).
qa_intent(small_talk). qa_intent(unknown). qa_intent(ask_name). qa_intent(praise). qa_intent(insult).
qa_on :- meant(I), qa_intent(I), \+ trade.
qa_on :- a_question, \+ trade, meant(I), social(I).
social(boast). social(sympathy). social(promise). social(feeling). social(tell_self). social(thanks).
qa_on :- \+ trade, lf_c(_, F), lf_ent(F, E), known_ent(E), \+ ware(E), \+ person(E).   % (a thing he knows, asked of)
qa_on :- \+ trade, lf_c(_, F), lf_ent(F, E), ware(E), item_q, \+ meant(buy).   % ("what does the potion do?")
item_q :- attr(_).
item_q :- any_vb.
item_q :- qt(what), \+ sense(_, much_w), \+ sense(_, price_w).
qa_on :- \+ trade, lf_c(_, F), functor(F, N, _), plain_q(N).   % (unmistakably a question of fact)
plain_q(why_last). plain_q(fate). plain_q(advice). plain_q(is_top).
plain_q(superlative). plain_q(compare). plain_q(value). plain_q(count). plain_q(name_of). plain_q(where).
lf_ent(F, E) :- lf_subj(F, E).
lf_ent(F, O) :- lf_c(_, F), F = yn(rel(_, _, O)).
known_ent(E) :- knows(E, _).
known_ent(E) :- f(T), arg(1, T, E).
cand(4, answer(F)) :- qa_on, lf(F), answered, \+ meant(ask_name), \+ courtesy_only, \+ unknown_named.
unknown_named :- stranger(_), \+ thing_named.
cand(5, no_idea(W)) :- stranger(W), \+ thing_named, sense(_, tell_w), \+ trade.   % ("heard of the unicorn?")   % (a thing nobody named before: "never heard of it")
cand(4, answer(F)) :- qa_on, lf(F), answered, meant(ask_name), F \== describe(self), F \== name_of(self), \+ unknown_named.
cand(6, tell(T)) :- meant(ask_help), said_topic(T), knows(T, _), T \== self.   % ("how do i beat the warden")
courtesy_only :- meant(I), courtesy(I, _), \+ asked.
% unsure what was meant (a close second), but a thing he knows was named: speak of that
unsure :- margin(M), M < 1.5.
cand(6, tell(T)) :- unsure, said_topic(T), knows(T, _), T \== self, \+ said_item(_), \+ meant(ask_about).
% a question that wants a ware, with no ware and no trade in sight: misheard, likely
cand(9, puzzled) :- meant(I), needs_item(I), \+ the_item(_), \+ trade.
cand(7, tell(T)) :- meant(ask_about), said_topic(T), knows(T, _).
cand(6, quote(X, Q, P)) :- meant(ask_about), \+ said_topic(_), said_item(X), ware(X), qty(Q), unit_price(X, U), P is U * Q.   % ("what about the potion?")
cand(7, no_idea(T)) :- meant(ask_about), said_topic(T), \+ knows(T, _).
% asked about a thing no word of the lexicon names, seldom said by players: not known
rare(W) :- sense(_, w(W)), atom_length(W, L), L >= 5, \+ common_w(W), \+ kent_name(_, W).   % (a name in his knowledge: no stranger)
stranger(W) :- aggregate_all(max(L), (rare(W2), atom_length(W2, L)), L), rare(W), atom_length(W, L).
cand(7, no_idea(W)) :- meant(ask_about), \+ said_topic(_), \+ said_item(_), stranger(W).
cand(7, tell(self)) :- meant(ask_self), plain_self.
cand(7, personal) :- meant(ask_self), \+ plain_self.
plain_self :- \+ any_vb, \+ attr(_), \+ odd_word.            % ("tell me about yourself", "who are you")
odd_word :- sense(_, w(W)), \+ dull(W).
dull(W) :- sense(_, w(W)), atom_length(W, L), L =< 3.
dull(W) :- sense(_, w(W)), dull_w(W).
dull_w(about). dull_w(yourself). dull_w(story). dull_w(more). dull_w(tell). dull_w(before). dull_w(were). dull_w(what).
cand(7, name) :- meant(ask_name), \+ name_q.
name_q :- lf(F), functor(F, name_of, 1).
cand(4, name) :- lf(name_of(self)).
cand(7, hint) :- meant(ask_help), \+ hurt.
cand(6, quote(X, 1, P)) :- meant(ask_help), hurt, the_heal_ware(X), price(X, P).   % (hurt: drink first)
hurt_said :- tok(I, W), hurt_verb(W), tok(J, me), J is I + 1.
hurt_said :- sense(_, hurt_w), sense(_, me).
hurt_said :- sense(_, prop(hurt)), sense(_, me).
hurt_verb(bit). hurt_verb(hit). hurt_verb(clawed). hurt_verb(stabbed). hurt_verb(stung). hurt_verb(scratched).
hurt_verb(burned). hurt_verb(bitten). hurt_verb(cut). hurt_verb(slashed). hurt_verb(got).
cand(5, patch_up(P)) :- hurt_said, \+ a_question, the_heal_ware(X), price(X, P), \+ offer(_, _, _).
cand(5, patch_up(P)) :- meant(feeling), hurt, \+ a_question, the_heal_ware(X), price(X, P), \+ offer(_, _, _).   % (hurt, and telling of it)
cand(5, patch_up(P)) :- hurt_said, a_question, \+ any_wh, the_heal_ware(X), price(X, P), \+ offer(_, _, _).
offer1(X, 1, P) :- move(patch_up(P)), the_heal_ware(X).
slot(M, price, P) :- move(M), M = patch_up(P).
slot(M, heal, W) :- move(M), M = patch_up(_), the_heal_ware(X), item_word(X, 1, W).   % (the ware that heals, named)
item_move(patch_up).
cand(7, how_am_i) :- meant(ask_how).
cand(8, greet_again) :- meant(greet), met.
cand(8, greet_first) :- meant(greet), \+ met.
cand(8, farewell) :- meant(bye).
cand(8, welcome) :- meant(thanks).
cand(8, hurt_by) :- meant(insult).
cand(8, pleased) :- meant(praise).
cand(8, ok_then) :- meant(decline), \+ offer(_, _, _).
cand(9, small) :- meant(small_talk).
% the player telling: who they are, how they feel, sorrow for his, deeds, promises, the world outside
name_said :- name_tok(_), \+ trade_word_said, \+ said_num(_).
trade_word_said :- sense(I, M), trade_w(M), tok(I, W), \+ shop_word(W).
cand(8, greet_name) :- meant(tell_self), told_name(_).
cand(8, greet_name) :- meant(greet), told_name(_), met.
cand(7, greet_name) :- meant(greet), told_name(_), \+ met.
cand(8, greet_class) :- meant(tell_self), \+ told_name(_), told_class(_).
cand(8, cheer) :- meant(tell_self), \+ told_name(_), \+ told_class(_).
cand(8, back_again) :- meant(feeling), back_said.
cand(8, back_again) :- meant(greet), back_said.
cand(8, comfort) :- meant(feeling), \+ back_said, \+ glad_said.
cand(8, cheer) :- meant(feeling), \+ back_said, glad_said.
cand(8, thank_sympathy) :- meant(sympathy), \+ a_question.
a_question :- any_wh.
a_question :- yn_form.
a_question :- asked.
cand(8, admire) :- meant(boast), \+ a_question, \+ hurt_said.
cand(8, promise_ack) :- meant(promise), \+ a_question.
cand(8, offworld) :- meant(offworld).
back_said :- tok(_, back).
back_said :- tok(_, again), tok(_, made).
glad_said :- sense(_, prop(happy)), \+ sense(_, neg).
glad_said :- tok(_, W), glad_word(W), \+ sense(_, neg).
glad_word(excited). glad_word(great). glad_word(yay). glad_word(awesome). glad_word(ready). glad_word(wonderful).
% the player's name: after "my name is", "call me", "i'm", "i am" - a word that is not a common one
name_cue(J) :- tok(J, _), J1 is J - 1, J2 is J - 2, J3 is J - 3, tok(J1, is), tok(J2, name), tok(J3, W), my_word(W).   % (my name: not his, not my dog's)
name_cue(J) :- tok(J, _), J1 is J - 1, J2 is J - 2, tok(J1, me), tok(J2, call).
name_cue(J) :- tok(J, _), J1 is J - 1, tok(J1, W), i_am(W).
name_cue(J) :- tok(J, _), J1 is J - 1, J2 is J - 2, tok(J1, am), tok(J2, i).
name_cue(J) :- tok(J, _), J1 is J - 1, J2 is J - 2, tok(J1, is), tok(J2, naem).
i_am('i\'m'). i_am(im).
name_tok(W) :- name_cue(J), tok(J, W), \+ lex(W, _), \+ not_name(W), atom_length(W, L), L >= 2, L =< 12, \+ title_next(J), \+ numberish(W).
numberish(W) :- tok(_, W), sub_atom(W, _, _, _, '-').
numberish(W) :- tok(_, W), atom_number(W, _).
numberish(W) :- tok(_, W), sense(_, num(_)), lex(W, num(_)).
name_tok(W) :- name_cue(J), tok(J, T), title(T), K is J + 1, tok(K, W), \+ lex(W, _), \+ not_name(W).
title_next(J) :- tok(J, T), title(T).
title(sir). title(lady). title(lord). title(dame). title(master). title(mistress). title(the).
not_name(W) :- tok(_, W), stop_word(W).
stop_word(a). stop_word(an). stop_word(from). stop_word(here). stop_word(back). stop_word(so). stop_word(very).
stop_word(just). stop_word(new). stop_word(going). stop_word(looking). stop_word(sorry). stop_word(fine). stop_word(ok).
stop_word(hurt). stop_word(scared). stop_word(tired). stop_word(lost). stop_word(and). stop_word(called).
told_name(N) :- name_said, aggregate_all(min(W), name_tok(W), W0), sub_atom(W0, 0, 1, _, F), upcase_atom(F, U),
    sub_atom(W0, 1, _, 0, R), atom_concat(U, R, N).
told_class(C) :- meant(tell_self), tok(_, C), class_word(C).
class_word(knight). class_word(wizard). class_word(barbarian). class_word(mage). class_word(warrior). class_word(thief).
pname1(N) :- told_name(N).
pname1(N) :- pname(N), \+ told_name(_).
% asked their own name
lf_c(1, my_name) :- asked_my_name.
asked_my_name :- sense(J, name_w), tok(I, W), my_word(W), I is J - 1, \+ told_name(_), asked.   % ("my name": not "my dog called")
asked_my_name :- sense(J, name_w), tok(I, W), my_word(W), I is J - 1, \+ told_name(_), any_wh.
cand(0, recall_name) :- asked_my_name, pname(_).   % (before what he knows of names)
% what the player tells of themselves ("my favourite food is apple pie", "my dog is called pepper"),
% kept (pfact/2), and told back when asked ("what's my favourite food?")
my_at(I) :- tok(I, W), my_word(W).
said_fact(K, V) :- my_at(I), J is I + 1, tok(J, K0), \+ K0 == name, fact_key(I, K0, K, E), tok(E, is), \+ asked,
    \+ any_wh, E1 is E + 1, \+ tok(E1, called), fact_val(E, V).
said_fact(K, V) :- my_at(I), J is I + 1, tok(J, K0), \+ K0 == name, fact_key(I, K0, K, E), tok(E, is), tok(E1, called),
    E1 is E + 1, \+ asked, fact_val(E1, V).
fact_key(I, K0, K0, E) :- my_at(I), J is I + 1, tok(J, K0), E is I + 2.
fact_key(I, K0, K, E) :- my_at(I), J is I + 1, tok(J, K0), J2 is I + 2, tok(J2, K1), K1 \== is, atomic_list_concat([K0, ' ', K1], K), E is I + 3.
fact_val(E, V) :- tok(E, _), findall(X-W, (tok(X, W), X > E), Ps), Ps \== [], keysort(Ps, Ss), pairs_values(Ss, Ws), atomic_list_concat(Ws, ' ', V).
pfact1(K, V) :- said_fact(K, V).
pfact1(K, V) :- pfact(K, V), \+ said_fact(K, _).
asked_fact(K) :- my_at(I), any_wh, J is I + 1, tok(J, K), pfact(K, _).
asked_fact(K) :- my_at(I), any_wh, J is I + 1, J2 is I + 2, tok(J, K0), tok(J2, K1), atomic_list_concat([K0, ' ', K1], K), pfact(K, _).
cand(3, recall_fact(K)) :- asked_fact(K), \+ asked_my_name.
slot(M, fkey, K) :- move(M), M = recall_fact(K).
slot(M, fval, V) :- move(M), M = recall_fact(K), pfact(K, V).
cand(7, noted(K)) :- said_fact(K, _), \+ a_question, \+ told_name(_), \+ trade.
slot(M, fkey, K) :- move(M), M = noted(K).
slot(M, fval, V) :- move(M), M = noted(K), said_fact(K, V).
cand(0, forgot_name) :- asked_my_name, \+ pname(_).
cand(9, puzzled) :- meant(unknown).
% asked for news without a topic: the first thing not told yet
untold(T) :- knows(T, _), T \== self, \+ told(T).
cand(7, tell(T)) :- meant(ask_about), news_asked, \+ said_topic(_), \+ rare(_), aggregate_all(min(K), (untold(T2), term_to_atom(T2, K)), Km),
    untold(T), term_to_atom(T, Km).
news_asked :- tok(_, W), news_w(W).   % ("any news?": only then the first thing not told)
news_w(news). news_w(rumour). news_w(rumours). news_w(rumor). news_w(rumors). news_w(gossip). news_w(tidings).
offer_qty(Q) :- offer(_, Q, _).
offer_qty(1) :- \+ offer(_, _, _).
first_rank(R) :- aggregate_all(min(K), cand(K, _), R).
moved(K) :- move(M), functor(M, K, _).
rule_move(M) :- first_rank(R), cand(R, M), aggregate_all(count, cand(R, _), 1).
rule_move(M) :- first_rank(R), aggregate_all(count, cand(R, _), N), N > 1, aggregate_all(min(K), (cand(R, M2), term_to_atom(M2, K)), Km),
    cand(R, M), term_to_atom(M, Km).
any_cand :- cand(_, _).
rule_move(puzzled) :- heard(_), \+ any_cand.
% the move made: the rules' own - or, when a language model talks for the character
% (llm/talk/talk_llm.lp, parked), the one it proposed and the rules verified; its words are then its own
move(M) :- llm_move(M).
move(M) :- rule_move(M), \+ llm_moved.
llm_moved :- llm_move(_).
% a first meeting: the greeting comes before the answer
greet_first_too :- \+ met, heard(_), \+ meant(greet), \+ meant(bye).

% ---------------------------------------------------------------- words out
% a move's kind (its template's name) and its slots' words
kind(M, K) :- move(M), functor(M, K, _).
slot(M, item, W) :- move(M), functor(M, F, _), item_move(F), arg(1, M, X), how_many(M, Q), item_word(X, Q, W).
how_many(M, Q) :- move(M), functor(M, F, _), qty_move(F), arg(2, M, Q).
how_many(M, 1) :- move(M), functor(M, F, _), \+ qty_move(F).
slot(M, qty, Q) :- move(M), functor(M, F, _), qty_move(F), arg(2, M, Q).
slot(M, price, P) :- move(M), functor(M, F, _), qty_move(F), arg(3, M, P).
slot(M, gold, G) :- move(M), gold_now(G), \+ functor(M, cannot_afford, 1).
slot(M, topic, T) :- move(tell(T)), M = tell(T).
slot(M, topic, T) :- move(no_idea(T)), M = no_idea(T).
slot(wares, wares, W) :- move(wares), findall(N, (ware(X), item_word(X, 2, N)), L), atomic_list_concat(L, " and ", W).
slot(M, reasons, R) :- move(explain(X)), M = explain(X), findall(T, (reason(X, K), reason_text(K, T)), L), atomic_list_concat(L, " ", R).
slot(M, name, N) :- move(M), persona(name, N).
slot(M, knows, K) :- move(tell(T)), M = tell(T), knows(T, K).
slot(M, pcclass, C) :- move(M), pc(C, _, _, _, _).
slot(M, pclass, C) :- move(M), told_class(C).
slot(M, pclass, C) :- move(M), \+ told_class(_), pc(C, _, _, _, _).
slot(M, pname, N) :- move(M), pname1(N).
slot(M, pname, "friend") :- move(M), \+ pname1(_).
item_move(quote). item_move(sold). item_move(short). item_move(agree). item_move(counter). item_move(explain). item_move(last_word).
qty_move(quote). qty_move(sold). qty_move(short). qty_move(agree). qty_move(counter). qty_move(last_word).
item_word(X, 1, W) :- item_name(X, W, _).
item_word(X, Q, W) :- item_name(X, _, W), between(2, 99, Q).
item_word(X, Q, X) :- ware(X), between(1, 99, Q), \+ item_name(X, _, _).
% templates: the character's (char_tpl) before the core's (tpl), a variant not said lately
tpl_of(K, V, I, P) :- kind(_, K), char_tpl(K, _, _, _), char_tpl(K, V, I, P).
tpl_of(K, V, I, P) :- kind(_, K), \+ char_tpl(K, _, _, _), \+ no_trade_says(K), tpl(K, V, I, P).
tpl_of(K, V, I, P) :- kind(_, K), \+ char_tpl(K, _, _, _), no_trade_says(K), no_trade_tpl(K, V, I, P).
no_trade_says(K) :- \+ trader, no_trade_tpl(K, _, _, _).   % (no wares: the core's words of a trade refused)
variant(K, V) :- tpl_of(K, V, _, _), \+ unfit(K, V).
% a variant may fit only some turns: tpl_when(Kind, Variant, Condition)
unfit(K, V) :- tpl_when(K, V, C), \+ holds(C).
holds(bid) :- said_num(_).
holds(no_bid) :- \+ said_num(_).
holds(hurt) :- hurt.
fresh(K, V) :- variant(K, V), \+ said(K, V, _).
pick_from(K, V) :- fresh(K, V).
pick_from(K, V) :- variant(K, V), \+ fresh(K, _).
n_pick(K, N) :- kind(_, K), aggregate_all(count, pick_from(K, _), N), N > 0.
chosen_v(K, V) :- n_pick(K, N), turn_now(T), R is (T * 7 + 3) mod N, pick_from(K, V),
    aggregate_all(count, (pick_from(K, V2), V2 < V), R).
part_text(M, K, I, S) :- kind(M, K), chosen_v(K, V), tpl_of(K, V, I, P), fill(M, P, S).
fill(M, P, P) :- kind(M, K), tpl_of(K, _, _, P), string(P).
fill(M, P, S) :- atom(P), slot(M, P, X), atom_string(X, S0), S = S0.
fill(M, P, S) :- atom(P), slot(M, P, X), number(X), number_string(X, S).
out(K, V, Text) :- kind(M, K), chosen_v(K, V), findall(I-S, part_text(M, K, I, S), Ps), keysort(Ps, Sorted),
    pairs_values(Sorted, Ss), atomic_list_concat(Ss, Text).
out(answer, 0, T) :- move(answer(_)), ans_text(T0), atomic_list_concat([T0], T).
% never the same words twice running: what was said lately is kept (said_text/2), and said again
% only as a reminder
said_text1(T, Tn) :- said_text(T, Tn), turn_now(Now), Tn >= Now - 40.   % (the talk so far: "you said ..." finds it)
said_text1(T, Now) :- out(_, _, T), turn_now(Now), \+ llm_said.   % (what was said: the rules' words, or the model's)
said_text1(T, Now) :- llm_say(T), turn_now(Now).
again(T0) :- out(_, _, T0), said_text(T0, _), atom_length(T0, L), L >= 60, same_q.   % (a short line may come round again)
same_q :- q_now(F), last_q(F).
same_q :- move(tell(T)), told(T).
stale(T0) :- out(K, _, T0), said_text(T0, _), atom_length(T0, L), L >= 60, \+ same_q, knowing(K).
knowing(answer). knowing(tell).
reply(T) :- llm_say(T).
reply(T) :- plain_reply(T0), swear_out(T0, T).   % (oaths put in, when the character swears: talk_swear.lp)
plain_reply(T) :- rule_reply(T), \+ llm_said, \+ jab_now(_).
plain_reply(T) :- rule_reply(T0), \+ llm_said, jab_now(J), atomic_list_concat([J, " ", T0], T).   % (a jab first, when he despises you)
swear_out(T, T) :- plain_reply(T), \+ swears.
:- dynamic swears/0.
llm_said :- llm_say(_).
rule_reply(T) :- out(_, _, T0), stale(T0), pick_voice(unsure, T).   % (another question, the same answer: he does not know)
rule_reply(T) :- out(_, _, T0), again(T0), atomic_list_concat(["As I told you: ", T0], T).
rule_reply(T) :- out(_, _, T0), \+ again(T0), \+ stale(T0), \+ greet_first_too, T = T0.
rule_reply(T) :- out(_, _, T0), \+ again(T0), \+ stale(T0), greet_first_too, opener(O), atomic_list_concat([O, " ", T0], T).
opener(O) :- att_open_first(O).                 % (despising you: that first - talk_attitude.lp)
opener(O) :- \+ att_open_first(_), k_opener(O).   % (a reaction to the game: talk_know.lp)
opener(O) :- \+ att_open_first(_), \+ k_opener(_), att_open(O).   % (his opener for the attitude)
opener(O) :- \+ k_opener(_), \+ att_open(_), char_opener(O).
opener("Well met.") :- \+ k_opener(_), \+ att_open(_), \+ char_opener(_).
% the deal for the game, and a face
deal(X, Q, P) :- move(sold(X, Q, P)).
face0(glad) :- mood1(M), M >= 2.
face0(calm) :- mood1(M), M >= 0, M < 2.
face0(cross) :- mood1(M), M < 0.
% (the attitude under the mood: despising you, cross; a friend, glad unless crossed just now)
face(cross) :- att_level(L), L =< 2.
face(F) :- att_level(L), L > 2, L < 6, face0(F).
face(glad) :- att_level(L), L >= 6, face0(F0), F0 \== cross.
face(cross) :- att_level(L), L >= 6, face0(cross).

% ---------------------------------------------------------------- the core's own words
% (a character's char_tpl replace them; $slots: item qty price gold topic wares reasons name knows)
tpl(greet_first, 1, 1, "Hello, traveller.").
tpl(greet_again, 1, 1, "Hello again.").
tpl(farewell, 1, 1, "Farewell.").
tpl(welcome, 1, 1, "You are welcome.").
tpl(hurt_by, 1, 1, "There is no need for that.").
tpl(pleased, 1, 1, "Kind of you.").
tpl(ok_then, 1, 1, "As you wish.").
tpl(small, 1, 1, "Hm.").
tpl(puzzled, 1, 1, "I do not follow you.").
tpl(clarify, 1, 1, "Which one do you mean?").
tpl(quote, 1, 1, "That is "). tpl(quote, 1, 2, price). tpl(quote, 1, 3, " gold for ").
tpl(quote, 1, 4, qty). tpl(quote, 1, 5, " "). tpl(quote, 1, 6, item). tpl(quote, 1, 7, ". Agreed?").
tpl(sold, 1, 1, "Done: "). tpl(sold, 1, 2, item). tpl(sold, 1, 3, " for "). tpl(sold, 1, 4, price). tpl(sold, 1, 5, " gold.").
tpl(short, 1, 1, "That is "). tpl(short, 1, 2, price). tpl(short, 1, 3, " gold, and you have "). tpl(short, 1, 4, gold). tpl(short, 1, 5, ".").
tpl(no_offer, 1, 1, "Agreed to what?").
tpl(let_go, 1, 1, "Another time, then.").
tpl(agree, 1, 1, "Fine: "). tpl(agree, 1, 2, price). tpl(agree, 1, 3, " gold. Agreed?").
tpl(counter, 1, 1, "I could do "). tpl(counter, 1, 2, price). tpl(counter, 1, 3, " gold.").
tpl(refuse_more, 1, 1, "My last word stands.").
tpl(last_word, 1, 1, price). tpl(last_word, 1, 2, " gold is as low as I go.").
tpl(explain, 1, 1, reasons).
tpl(wares, 1, 1, "I have "). tpl(wares, 1, 2, wares). tpl(wares, 1, 3, ".").
tpl(tell, 1, 1, knows).
tpl(no_idea, 1, 1, "I know nothing of that.").
tpl(name, 1, 1, "I am "). tpl(name, 1, 2, name). tpl(name, 1, 3, ".").
tpl(hint, 1, 1, "Be careful down there.").
tpl(how_am_i, 1, 1, "Well enough.").
tpl(greet_name, 1, 1, "Well met, "). tpl(greet_name, 1, 2, pname). tpl(greet_name, 1, 3, ".").
tpl(greet_class, 1, 1, "A "). tpl(greet_class, 1, 2, pclass). tpl(greet_class, 1, 3, ". Good.").
tpl(comfort, 1, 1, "Take heart. It passes."). tpl(cheer, 1, 1, "Good to hear.").
tpl(back_again, 1, 1, "Welcome back."). tpl(thank_sympathy, 1, 1, "Thank you. That is kind.").
tpl(admire, 1, 1, "Well done."). tpl(promise_ack, 1, 1, "I will hold you to that.").
tpl(offworld, 1, 1, "I do not know what that is.").
tpl(personal, 1, 1, "That is a longer story than I have breath for.").
tpl(patch_up, 1, 1, "You need this, then: "). tpl(patch_up, 1, 2, heal). tpl(patch_up, 1, 3, ", "). tpl(patch_up, 1, 4, price).
tpl(patch_up, 1, 5, " gold, and use it now.").
tpl(afford, 1, 1, "For that you can have "). tpl(afford, 1, 2, qty). tpl(afford, 1, 3, " "). tpl(afford, 1, 4, item).
tpl(afford, 1, 5, ", "). tpl(afford, 1, 6, price). tpl(afford, 1, 7, " gold. Shall I?").
tpl(cannot_afford, 1, 1, "With "). tpl(cannot_afford, 1, 2, gold). tpl(cannot_afford, 1, 3, " gold? Nothing here, I am afraid.").
tpl(no_stock, 1, 1, "I do not sell "). tpl(no_stock, 1, 2, topic). tpl(no_stock, 1, 3, " - only what you see.").
tpl(no_buying, 1, 1, "I do not buy. I only sell.").
tpl(recall_fact, 1, 1, "Your "). tpl(recall_fact, 1, 2, fkey). tpl(recall_fact, 1, 3, "? "). tpl(recall_fact, 1, 4, fval). tpl(recall_fact, 1, 5, ", you said.").
tpl(noted, 1, 1, ""). tpl(noted, 1, 2, fval). tpl(noted, 1, 3, ". I'll remember that.").
tpl(confirm, 1, 1, "Is that a yes? Say so, and it is yours.").
tpl(sold_all, 1, 1, "Done: all of it for "). tpl(sold_all, 1, 2, price). tpl(sold_all, 1, 3, " gold.").
tpl(short_all, 1, 1, "That comes to "). tpl(short_all, 1, 2, price). tpl(short_all, 1, 3, " gold, and you have "). tpl(short_all, 1, 4, gold). tpl(short_all, 1, 5, ".").
tpl(add_on, 1, 1, ""). tpl(add_on, 1, 2, qty). tpl(add_on, 1, 3, " "). tpl(add_on, 1, 4, item). tpl(add_on, 1, 5, " as well: ").
tpl(add_on, 1, 6, price). tpl(add_on, 1, 7, " more, "). tpl(add_on, 1, 8, total). tpl(add_on, 1, 9, " gold in all. Agreed?").
tpl(bundle_price, 1, 1, "One price a thing: "). tpl(bundle_price, 1, 2, total). tpl(bundle_price, 1, 3, " gold for the lot. Yes or no?").
tpl(purse_left, 1, 1, "You have "). tpl(purse_left, 1, 2, gold). tpl(purse_left, 1, 3, " gold.").
tpl(basket, 1, 1, "All together, "). tpl(basket, 1, 2, price). tpl(basket, 1, 3, " gold. Agreed?").
tpl(not_for_sale, 1, 1, ""). tpl(not_for_sale, 1, 2, thing). tpl(not_for_sale, 1, 3, " is not for sale."). tpl(recall_name, 1, 1, "You are "). tpl(recall_name, 1, 2, pname).
tpl(recall_name, 1, 3, "."). tpl(forgot_name, 1, 1, "You have not told me your name.").
% (a character with no wares, and no words of its own for these: talk_core.lp's trader/0)
no_trade_tpl(wares, 1, 1, "I do not trade.").
no_trade_tpl(no_buying, 1, 1, "I do not trade.").
no_trade_tpl(no_stock, 1, 1, "I have nothing to sell.").
no_trade_tpl(no_offer, 1, 1, "I offered nothing. I do not trade.").
no_trade_tpl(not_for_sale, 1, 1, ""). no_trade_tpl(not_for_sale, 1, 2, thing). no_trade_tpl(not_for_sale, 1, 3, "? Not for sale.").
:- dynamic char_tpl/4, char_opener/1, item_name/3.
:- dynamic llm_move/1, llm_say/1, llm_meant/1, llm_read/0.   % (a language model's reading, verified move and words: llm/talk/talk_llm.lp, when included)
