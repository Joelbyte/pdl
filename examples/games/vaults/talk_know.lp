% talk_know.lp - talking from knowledge, for talk_core.lp. The world is records with IDs
% (world_kb.lp: events, facts, claims, legends - who and what they are about, when, before what,
% because of what); a character knows some of them, each in its own way (<char>_kb.lp: saw it, was
% told by someone, found the signs, heard the talk, lived it), tells them when it will (trust,
% what it told first, the game), in its own words. The conversation is records too: what he said
% (said_rec/3, by turn, the main thing said first), what he asked (qud/2), what the player claimed (pclaim/3).
%
% So questions that are about a record are answered from it - who told you that, did you see it,
% when, was that before or after, why, what else, that's not true - and a player who misquotes him
% ("you said you saw it") is corrected from what he did say. When two records fit and the answer
% differs, he asks which; when it would be the same, he answers. What he does not know he says,
% and may ask the player back; the answer is kept as the player's claim, not as a fact.
%
%   1 the line      entities named or pointed to (a pronoun, talk_qa.lp / talk_discourse.lp);
%                   what it asks of a record (k_q/1)
%   2 the referent  the records that fit, each with a cost (min, +: the cheapest wins - the thing
%                   named, the main thing of the record, said lately, of the aspect asked)
%   3 the move      kb(Move): source, seen, when, order, why, more, correct, dispute,
%                   locked, claim (cand/2 of talk_core.lp: before the case memory where it fits)
%   4 the words     his telling of a record (ctell/3), his phrases for the move (cphrase/3) with
%                   who, what, when filled in; a seed and the turn pick among them

:- dynamic kent/2, kent_gender/2, kent_plural/1, kent_name/2, kent_say/2, krec/2, krec_about/3, krec_aspect/2,
   krec_say/2, krec_years/2, krec_age/2, krec_before/2, krec_because/2, krec_claimant/2, krec_unknown/2,
   kself/1, ktopic/2, kknows/3, kneed_trust/2, kneed_told/2, kneed_fact/4, ctell/3, cphrase/3, creact/3,
   creact_when/4, cagenda/2, cagenda_when/4, cls_rec/3, said_rec/3, qud/2, pclaim/3, gfact/2, pheard/2.

% ---------------------------------------------------------------- the game, as the page tells it
% gfact(Key, Value): depth (the deepest level reached), has (a thing carried), met (a character
% met), slain_<kind> (how many), hp_low (yes), class, level (vaults.view gives them)
k_cond(K, O, V) :- kneed_fact(_, K, O, V).
k_cond(K, O, V) :- creact_when(_, K, O, V).
k_cond(K, O, V) :- cagenda_when(_, K, O, V).
k_holds(K, eq, V) :- k_cond(K, eq, V), gfact(K, V).
k_holds(K, ge, V) :- k_cond(K, ge, V), gfact(K, X), integer(X), X >= V.
k_holds(K, le, V) :- k_cond(K, le, V), gfact(K, X), integer(X), X =< V.

% ---------------------------------------------------------------- what he may tell
k_open(R) :- kknows(R, _, _), \+ k_shut(R).
k_avail(R) :- k_open(R).
k_avail(R) :- kknows(R, _, _), said_rec(R, _, _).   % (said already: no secret any more)
k_shut(R) :- kneed_trust(R, N), trust_now(T), T < N.
k_shut(R) :- kneed_told(R, R2), \+ k_told(R2).
k_shut(R) :- kneed_fact(R, K, O, V), \+ k_holds(K, O, V).
k_told(R) :- said_rec(R, _, _).
k_ent_of(T, E) :- ktopic(T, E).
k_ent_of(T, T) :- kent(T, _), \+ ktopic(T, _).
k_topic_of(E, T) :- ktopic(T, E).
k_topic_of(E, E) :- kent(E, _), \+ ktopic(_, E).

% ---------------------------------------------------------------- 1 the line
% the entities it names (a word of theirs, a topic word of the lexicon) or points to (a pronoun)
k_at(I, E) :- tok(I, W), kent_name(E, W).
k_at(I, E) :- sense(I, topic(T)), k_ent_of(T, E).
k_at(I, E) :- m(I, T), tok(I, W), it_word(W), k_ent_of(T, E), \+ kself(E).
k_named(E) :- k_at(I, E), tok(I, W), \+ it_word(W), \+ kself(E).
k_any_named :- k_named(_).
k_seq(A, B) :- tok(I, A), J is I + 1, tok(J, B).
k_seq3(A, B, C) :- tok(I, A), J is I + 1, tok(J, B), K is J + 1, tok(K, C).
k_not(W) :- tok(_, W), k_not_w(W).
k_not_w(dont). k_not_w('don\'t'). k_not_w(didnt). k_not_w('didn\'t'). k_not_w(not). k_not_w(never). k_not_w(isnt). k_not_w('isn\'t').
% what it asks of a record (each pattern its own predicate; one wins over another, k_q/1)
kq_source :- k_seq3(who, told, you).
kq_source :- k_seq(who, said).
kq_source :- k_seq(who, says).
kq_source :- k_seq(says, who).
kq_source :- k_seq(your, source).
kq_source :- k_seq(how, do), tok(_, know).
kq_source :- k_seq(how, did), tok(_, know).
kq_source :- k_seq(how, did), tok(_, find).
kq_source :- tok(I, where), tok(J, W), J > I, k_learn_w(W).
kq_source :- tok(I, who), tok(J, W), J > I, k_learn_w(W).
k_learn_w(hear). k_learn_w(heard). k_learn_w(learn). k_learn_w(learned). k_learn_w(learnt).
kq_seen :- k_seq3(did, you, see).
kq_seen :- k_seq3(have, you, seen).
kq_seen :- k_seq3(were, you, there).
kq_seen :- k_seq3(were, you, with).
kq_seen :- k_seq3(was, you, there).
kq_seen :- k_seq(you, saw), asked.
kq_seen :- k_seq(you, witness).
kq_seen :- k_seq(own, eyes).
kq_seen :- k_seq(own, eye).
kq_seen :- k_seq(see, it), tok(_, yourself).
kq_when :- tok(1, when).                 % (a question of when: "when was that?", "when?" -
kq_when :- k_seq(and, when).               % not "what do you do when they come?")
kq_when :- k_seq(since, when).
kq_when :- tok(I, when), \+ tok(J, _), J is I + 1, I > 1, \+ k_when_clause.
k_when_clause :- tok(I, when), I > 1, tok(J, _), J is I + 1.
kq_when :- k_seq(how, long), tok(_, ago).
kq_when :- k_seq(what, year).
kq_order(D) :- tok(_, D), k_order_w(D), asked.
k_order_w(before). k_order_w(after).
kq_why :- wh_q(why).
kq_why :- k_seq(what, caused).
kq_why :- k_seq(how, come).
kq_more :- k_seq(tell, me), tok(_, more).
kq_more :- k_seq(go, on).
kq_more :- k_seq(what, else).
kq_more :- k_seq(anything, else).
kq_more :- k_seq(and, then).
kq_more :- k_seq(more, about).
kq_misquote :- k_seq(you, said).
kq_misquote :- k_seq(you, told).
kq_misquote :- k_seq(you, mentioned).
kq_misquote :- k_seq(you, say), k_not(_).
kq_dispute :- k_seq(not, true).
kq_dispute :- k_seq(thats, nonsense).
kq_dispute :- tok(_, liar).
kq_dispute :- tok(_, lying).
kq_dispute :- k_seq(a, lie).
kq_dispute :- tok(_, believe), k_not(_).
kq_dispute :- tok(1, really), \+ tok(2, _).
kq_about(A) :- wh_q(W), k_wh_aspect(W, A), k_any_named.
kq_about(A) :- wh_q(W), k_wh_aspect(W, A), \+ k_any_named, k_pron_ent(E), \+ kself(E).   % ("where is it?")
kq_about(looks) :- k_seq(look, like).
kq_about(looks) :- k_seq(looks, like).
kq_about(what) :- qt(tell), k_any_named.
kq_about(fate) :- k_seq(what, happened), k_any_named.
kq_about(fate) :- k_seq(what, became), k_any_named.
k_wh_aspect(who, who). k_wh_aspect(who, what). k_wh_aspect(what, what). k_wh_aspect(where, where). k_wh_aspect(how, how).
k_wh_aspect(how, advice). k_wh_aspect(how, weakness).
k_wh_aspect(what, looks) :- k_seq(look, like).
k_wh_aspect(what, looks) :- k_seq(looks, like).
kq_other :- kq_source. kq_other :- kq_seen. kq_other :- kq_when. kq_other :- kq_why. kq_other :- kq_misquote.
kq_other :- kq_more. kq_other :- kq_dispute. kq_other :- kq_order(_).
k_q(misquote) :- kq_misquote, \+ kq_source, \+ kq_why, \+ kq_when.   % ("you said X - why?": the why)
k_q(about(A)) :- kq_about(A), \+ kq_other.
% any other question of a thing named, or of him/her/them: the records of that thing, by the line's words
k_q(about(any)) :- asked, \+ kq_other, \+ k_about_kind, k_ref_thing.
k_about_kind :- kq_about(_).
k_ref_thing :- k_named(E), \+ kself(E).
k_ref_thing :- k_pron_sure(E), \+ kself(E).
k_q(source) :- kq_source, \+ kq_seen.   % ("you said it never sleeps - how do you know?": the source)
k_q(seen) :- kq_seen, \+ kq_misquote.   % (with "how do you know" too: whether, then how)
k_q(when) :- kq_when, \+ kq_seen, \+ kq_source.
k_q(order(D)) :- kq_order(D), \+ kq_misquote.
k_q(why) :- kq_why, \+ kq_source, \+ k_seq(why, not).   % ("why not?": of a refusal, not a record)
k_q(more) :- kq_more, \+ kq_misquote.
k_q(dispute) :- kq_dispute, \+ kq_misquote.
k_asks :- k_q(_).
k_claims_seen :- tok(_, W), k_see_w(W).
k_see_w(saw). k_see_w(seen). k_see_w(see). k_see_w(watched). k_see_w(witnessed).

% ---------------------------------------------------------------- 2 the referent, by cost
% the records that fit what is asked, each with a cost (min, +): the thing named (as the record's
% main thing: cheaper), a thing a pronoun points to (dearer by one), what he said lately (cheaper
% the later); known but not yet said dearer than said
k_now(N) :- turn_now(N).
k_last_t(T) :- aggregate_all(max(T2), said_rec(_, T2, _), T).
k_last(R) :- k_last_t(T), said_rec(R, T, 0).   % (the main thing he said last)
k_last1(R) :- aggregate_all(min(K), (k_last(X), term_to_atom(X, K)), K0), k_last(R), term_to_atom(R, K0).
k_pron_ent(E) :- k_at(I, E), tok(I, W), it_word(W).
k_fits(R, C) :- k_named(E), krec_about(R, E, I), kknows(R, _, _), k_said_cost(R, S), C is min(I, 1) + S.
k_fits(R, C) :- \+ k_any_named, k_pron_ent(E), krec_about(R, E, 0), kknows(R, _, _), k_said_cost(R, S), C is S + 1.
k_fits(R, C) :- \+ k_any_named, \+ k_self_line, said_rec(R, T, K), kknows(R, _, _), k_now(N), C is N - T + min(K, 1).
% a why or when asked of him ("why are you here?", "when did you open the shop?"), naming nothing
% else and pointing at nothing said: his own records
k_fits(R, C) :- k_self_line, kself(E), krec_about(R, E, 0), kknows(R, _, _), k_said_cost(R, C).
k_self_line :- tok(_, W), k_you_w(W), \+ k_any_named, \+ k_it_tok, k_self_asked.
k_self_asked :- kq_why, \+ kq_source.
k_self_asked :- kq_when, \+ kq_seen, \+ kq_source.
k_you_w(you). k_you_w(your). k_you_w(yours). k_you_w(yourself). k_you_w(ye). k_you_w(thou). k_you_w(thee).
k_it_tok :- tok(_, W), it_word(W).
k_said_cost(R, C) :- kknows(R, _, _), k_said_last(R, T), k_now(N), k_said_rank(R, K), C is min(2, N - T) + min(K, 1).   % (said: cheaper the later, the main thing cheaper)
k_said_rank(R, K) :- said_rec(R, _, _), aggregate_all(min(K2), said_rec(R, _, K2), K).
k_said_last(R, T) :- said_rec(R, _, _), aggregate_all(max(T2), said_rec(R, T2, _), T).
k_said_cost(R, 3) :- kknows(R, _, _), \+ said_rec(R, _, _).
k_fit(R) :- k_fits(R, _).
% the words of the line found in the record's words (its clause, his tellings): each word missing
% costs, up to three - "who told you the warden kept him?" is about the record that says kept
k_cw(St) :- tok(_, W), atom_length(W, L), L >= 4, \+ dull_q(W), \+ it_word(W), \+ k_stop(W), k_stem(W, St).
k_stem(W, St) :- tok(_, W), atom_length(W, L), L >= 5, atom_concat(St, s, W).
k_stem(W, St) :- tok(_, W), atom_length(W, L), L >= 6, atom_concat(St, ed, W).
k_stem(W, W) :- tok(_, W).
k_stop(W) :- stop_w(W, _).   % (talk_words.lp: the same list bench/talk_mem_train.py leaves out of a group's words)
k_rtext(R, L) :- k_fit(R), krec_say(R, S), downcase_atom(S, L).
k_rtext(R, L) :- k_fit(R), ctell(R, 0, T), downcase_atom(T, L).
k_rtext(R, L) :- k_q(misquote), said_rec(R, _, _), \+ k_fit(R), krec_say(R, S), downcase_atom(S, L).
k_rtext(R, L) :- k_q(misquote), said_rec(R, _, _), \+ k_fit(R), ctell(R, 0, T), downcase_atom(T, L).
k_hit(R, St) :- k_cw(St), k_rtext(R, L), sub_atom(L, _, _, _, St).
k_ov(R, N) :- k_fit(R), aggregate_all(count, k_hit(R, _), N).
k_ov_cost(R, C) :- k_ov(R, N), C is 3 - min(3, N).
% a pronoun beside a name ("the warden kept him"): the records about both cost less
k_pron_cost(R, 1) :- k_fit(R), k_any_named, k_pron_sure(_), \+ k_about_pron(R).
k_pron_cost(R, 0) :- k_fit(R), k_any_named, k_about_pron(R).
k_pron_cost(R, 0) :- k_fit(R), \+ k_pron_both.
% the thread: what was talked of in the last three turns, by either (talk_qa.lp's register)
k_thread(E) :- recent(T, Tm), k_now(N), Tm >= 2 * N - 6, k_ent_of(T, E).
k_thread_cost(R, 0) :- k_fit(R), krec_about(R, E, _), k_thread(E).
k_thread_cost(R, 1) :- k_fit(R), \+ k_on_thread(R).
k_on_thread(R) :- k_fit(R), krec_about(R, E, _), k_thread(E).
k_pron_both :- k_any_named, k_pron_sure(_).
% (he, she, they: a person or a kind, as talk_qa.lp resolves them; "it", "that" too loose to steer)
k_pron_sure(E) :- k_at(I, E), tok(I, W), k_sure_pron(W).
k_sure_pron(he). k_sure_pron(him). k_sure_pron(his). k_sure_pron(she). k_sure_pron(her). k_sure_pron(they). k_sure_pron(them).
k_sure_pron(their).
k_about_pron(R) :- k_fit(R), k_pron_sure(E), krec_about(R, E, _).
% the aspect asked counts: a "when" wants a record with a time, a "why" one with a cause
k_aspect_cost(R, when, 0) :- k_fit(R), krec_years(R, _).
k_aspect_cost(R, when, 0) :- k_fit(R), krec_age(R, _), \+ krec_years(R, _).
k_aspect_cost(R, when, 2) :- k_fit(R), \+ krec_years(R, _), \+ krec_age(R, _).
k_aspect_cost(R, why, 0) :- k_fit(R), krec_because(R, _).
k_aspect_cost(R, why, 0) :- k_fit(R), krec_unknown(R, why), \+ krec_because(R, _).

k_aspect_cost(R, A, 0) :- k_fit(R), k_asp(A), A \== when, A \== why, A \== about, A \== misquote.
k_aspect_cost(R, misquote, 0) :- k_fit(R), said_rec(R, _, _), k_asp(misquote).
k_asp(source) :- k_q(source). k_asp(seen) :- k_q(seen). k_asp(when) :- k_q(when). k_asp(why) :- k_q(why).
k_asp(misquote) :- k_q(misquote).
k_asp(about) :- k_q(about(_)).
k_aspect_cost(R, about, C) :- k_fit(R), k_q(about(A)), krec_aspect(R, A), k_about_extra(R, C).
k_aspect_cost(R, about, C) :- k_fit(R), k_q(about(any)), k_about_extra(R, C).
k_about_extra(R, C) :- k_fit(R), k_main_cost(R, C1), k_kind_cost(R, C2), C is C1 + C2.
k_main_cost(R, 0) :- k_fit(R), k_named(E), krec_about(R, E, 0).
k_main_cost(R, 2) :- k_fit(R), \+ k_main_named(R).
k_main_named(R) :- k_fit(R), k_named(E), krec_about(R, E, 0).
k_kind_cost(R, 1) :- k_fit(R), krec(R, K), k_hearsay(K).
k_kind_cost(R, 0) :- k_fit(R), krec(R, K), \+ k_hearsay(K).
k_hearsay(legend). k_hearsay(claim).
k_aspect_cost(R, about, 0) :- k_fit(R), k_q(about(fate)), krec(R, event), \+ krec_aspect(R, fate).
k_aspect_cost(R, about, 1) :- k_fit(R), k_q(about(A)), A \== any, \+ krec_aspect(R, A), \+ k_event_fate(R).
k_event_fate(R) :- k_q(about(fate)), krec(R, event).
k_cost(R, A, C) :- k_asp(A), k_fits(R, C0), k_aspect_cost(R, A, C1), k_ov_cost(R, C2), k_pron_cost(R, C3), k_thread_cost(R, C4),
    C is C0 + C1 + C2 + C3 + C4.
k_best(A, C) :- k_asp(A), aggregate_all(min(X), k_cost(_, A, X), C).
k_top(A, R) :- k_best(A, C), k_cost(R, A, C).
% the answer each would get: the same answer - give it; different answers - ask which
k_key(R, source, K) :- k_top(source, R), kknows(R, H, W), term_to_atom(H-W, K).
k_key(R, seen, K) :- k_top(seen, R), kknows(R, H, _), term_to_atom(H, K).
k_key(R, when, K) :- k_top(when, R), krec_years(R, Y), term_to_atom(Y, K).
k_key(R, when, unknown) :- k_top(when, R), \+ krec_years(R, _).
k_key(R, misquote, K) :- k_top(misquote, R), kknows(R, H, _), term_to_atom(H, K).
k_key(R, A, K) :- k_top(A, R), A \== source, A \== seen, A \== when, A \== misquote, term_to_atom(R, K).
k_ntop(A, N) :- k_best(A, _), aggregate_all(count, k_top(A, _), N).
k_differ(A) :- k_key(R1, A, K1), k_key(R2, A, K2), R1 \== R2, K1 \== K2.
k_two(A) :- k_ntop(A, 2), k_differ(A), \+ k_weak_top(A).
k_lost(A) :- k_ntop(A, N), N > 2, k_differ(A).   % (many fit, with other answers: he would only guess)
k_lost(A) :- k_ntop(A, 2), k_differ(A), k_weak_top(A).   % (two, one sharing no word with the line: no question to ask)
k_weak_top(A) :- k_top(A, R), k_ov(R, 0), k_any_named.
k_weak_top(A) :- k_top(A, R), k_ov(R, 0), \+ k_any_named, \+ k_pron_ent(_).
k_pick(A, R) :- k_top(A, _), \+ k_two(A), \+ k_lost(A), aggregate_all(min(K), (k_top(A, R2), term_to_atom(R2, K)), K0), k_top(A, R),
    term_to_atom(R, K0).
% (two fit, with different answers: no move - the memory and the rules answer; asking "do you mean X or
% Y" quoted records at the player, and taking the later one answered "why" with "when")
% an order ("was that before the keep fell?"): what he said last, and the main record of the other
% thing named that has a time or an order
k_ord1(R) :- k_q(order(_)), k_last1(R).
k_ord2(R2) :- k_ord1(R1), k_named(E), krec_about(R2, E, 0), kknows(R2, _, _), R2 \== R1, k_timed(R2).
k_ord2_1(R2) :- aggregate_all(min(K), (k_ord2(X), term_to_atom(X, K)), K0), k_ord2(R2), term_to_atom(R2, K0).
k_timed(R) :- krec_years(R, _).
k_timed(R) :- krec_before(R, _).
k_timed(R) :- krec_before(_, R).
k_before(A, B) :- krec_before(A, B).
k_before(A, C) :- krec_before(A, B), k_before(B, C).
k_before(A, B) :- k_ord1(A), k_ord2_1(B), krec_years(A, YA), krec_years(B, YB), YA > YB.
k_before(A, B) :- k_ord1(B), k_ord2_1(A), krec_years(A, YA), krec_years(B, YB), YA > YB.
% the thing talked of now, for "tell me more": named, else the main thing of what he said last
k_more_ent(E) :- k_q(more), k_named(E).
k_more_ent(E) :- k_q(more), \+ k_any_named, k_pron_ent(E), \+ kself(E).
k_more_ent(E) :- k_q(more), \+ k_any_named, \+ k_pron_other, k_last1(R), krec_about(R, E, 0).
k_pron_other :- k_pron_ent(E), \+ kself(E).
k_next(E, R, 0) :- k_more_ent(E), krec_about(R, E, 0), k_open(R), \+ said_rec(R, _, _), ctell(R, _, _).
k_more_rec(R) :- aggregate_all(min(K), (k_next(_, X, I), term_to_atom(I-X, K)), K0), k_next(_, R, I), term_to_atom(I-R, K0).

% ---------------------------------------------------------------- 3 the move
% only from a record that is solid: said lately, or sharing two words with the line - a guess is worse
% than leaving the line to the memory and the rules
k_solid(R) :- k_any_named, said_rec(R, T, _), k_now(N), N - T =< 6.
k_solid(R) :- \+ k_any_named, said_rec(R, T, _), k_now(N), N - T =< 2.   % (nothing named: what was said just now)
k_solid(R) :- k_ov(R, V), V >= 2.
k_move(tell(R)) :- k_q(about(A)), A \== any, k_about1(R), k_mem_unsure, \+ k_qa_real.   % (after the memory and the fact rules' real answers)
% (any other question of a thing: a record of it sharing a word with the line beyond the names - "where
% are his bones then?" is Corwin's bones never found, not the skeletons of level three)
k_move(tell(R)) :- k_q(about(any)), k_about1(R), k_own_ov(R), k_mem_unsure.
% (or a person named outright, and the record is of that person: "does the herb-wife come down here?")
k_move(tell(R)) :- k_q(about(any)), k_about1(R), k_named(E), kent(E, person), krec_about(R, E, 0), \+ kself(E), k_mem_unsure.
k_own_hit(R) :- k_about_ok(R), k_cw(St), \+ k_name_word(St), k_rtext(R, L), sub_atom(L, _, _, _, St).
k_own_ov(R) :- k_own_hit(R).
k_name_word(St) :- k_cw(St), kent_name(_, St).
k_name_word(St) :- k_cw(St), lex(St, topic(_)).
% the memory unsure - or sure of a group about something else than the thing named ("tell me about the
% bell": no group of the bell, a confident one of the shop)
k_mem_unsure :- \+ mem_sure.
% the memory's group is of another thing than the line names ("tell me about the bell": no group of the
% bell, a near one of the shop): not sure (talk_core.lp's mem_sure) - the records, the rules answer
mem_off_topic :- k_named(_), mem_top(G), gtopic(G, T), k_ent_of(T, _), \+ k_mem_names_one.
k_mem_names_one :- k_named(E), mem_top(G), gtopic(G, T), k_ent_of(T, E).
k_mem_names_one :- k_named(E), mem_top(G), gprev(G, T), k_ent_of(T, E).
k_mem_names_one :- k_at(I, E), \+ kself(E), tok(I, W), \+ it_word(W), mem_top(G), greply(G, _, T), downcase_atom(T, L),
    sub_atom(L, _, _, _, W).   % (its answers name it: "why the sea?" in a group of the ember)
k_mem_names_one :- refers_to(T0), k_ent_of(T0, E), mem_top(G), gtopic(G, T), k_ent_of(T, E).
% (nothing named, "he" or "they" of something: a group of another thing is off too)
mem_off_topic :- \+ k_any_named, k_pron_sure(E), \+ kself(E), mem_top(G), gtopic(G, T), k_ent_of(T, E2), E2 \== E, \+ k_mem_of_pron.
k_mem_of_pron :- k_pron_sure(E), mem_top(G), gtopic(G, T), k_ent_of(T, E).
% the lore is told from the records (who told it, whether he saw it, when, what more - and the page's
% journal): where the memory's group only says again what a record says (gdefer/1, from the character's
% defer_*.txt: bench/talk_mem_scene.py) and a record answers, the memory gives way
mem_off_topic :- mem_top(G), gdefer(G), k_q(about(A)), A \== any, k_about1(_), \+ k_qa_real.
% (and a plain question of a thing - "what happened to Corwin?", "tell me about the incense" - with no
% word of an aspect the records may miss (talk_words.lp's aspect_w: where, why, alive, think ...): the
% records first, unless the group is a follow-up)
mem_off_topic :- k_q(about(A)), A \== any, k_about1(_), \+ k_qa_real, \+ aspect_word, mem_top(G), \+ gprev(G, _).
aspect_word :- tok(_, W), aspect_w(W).
k_mem_of_pron :- k_pron_sure(E), mem_top(G), gprev(G, T), k_ent_of(T, E).
k_move(locked(R)) :- k_q(about(_)), \+ k_about1(_), k_about_shut1(R), k_mem_unsure, \+ k_qa_real.
% what the fact rules answered, not counting their shrugs ("That I cannot say": talk_qa.lp's voices)
k_qa_real :- ans_text(T), \+ k_shrug(T).
k_shrug(T) :- ans_text(T), voice_of(K, _, T), k_shrug_voice(K).
k_shrug_voice(unsure). k_shrug_voice(already). k_shrug_voice(personal). k_shrug_voice(bedrock). k_shrug_voice(not_known).
k_shrug_voice(unknown_where). k_shrug_voice(unknown_value). k_shrug_voice(unknown_count). k_shrug_voice(unknown_name).
k_shrug_voice(unknown_fate). k_shrug_voice(unknown_thing). k_shrug_voice(no_advice).
k_move(locked(R)) :- k_asp(A), k_main(A), k_pick(A, R), k_shut(R), \+ said_rec(R, _, _), \+ mem_sure, k_solid(R).   % (not over an answer the memory is sure of)
k_move(source(R)) :- k_q(source), k_pick(source, R), k_avail(R), k_solid(R).
k_move(seen(R)) :- k_q(seen), k_pick(seen, R), k_avail(R), k_solid(R), \+ k_side_named(R).
% ("did you see the sea?": of a record where the sea is the main thing - not one it only passes through)
k_side_named(R) :- k_named(E), krec_about(R, E, I), I > 0, \+ k_main_named(R).
k_move(when(R)) :- k_q(when), k_pick(when, R), k_avail(R), k_solid(R).
k_move(order(R1, R2)) :- k_ord1(R1), k_avail(R1), k_ord2_1(R2), k_avail(R2).
k_move(why(R)) :- k_q(why), k_pick(why, R), k_avail(R), k_why_ok(R), k_solid(R), \+ mem_sure.   % (a sure memory first)
k_why_ok(R) :- k_why_rec(R, _).   % (a cause he can tell, or one nobody knows: else the telling again is no why)
k_why_ok(R) :- krec_unknown(R, why).
k_move(more(R)) :- k_more_rec(R).
k_move(no_when) :- k_q(when), \+ tok(3, _), \+ k_when_move.   % (a bare "when?" with nothing solid: he doesn't know when)
k_when_move :- k_q(when), k_pick(when, R), k_avail(R), k_solid(R).
k_move(no_more(E)) :- k_q(more), k_more_ent(E), \+ k_more_rec(_).
k_move(correct(R)) :- k_q(misquote), k_claims_seen, k_pick(misquote, R), said_rec(R, _, _), kknows(R, H, _), \+ k_was_there(H), H \== own.
k_move(confirm(R)) :- k_q(misquote), k_claims_seen, k_pick(misquote, R), said_rec(R, _, _), kknows(R, H, _), k_was_there(H).
k_move(dispute(R)) :- k_q(dispute), \+ k_any_named, k_last1(R), kknows(R, _, _).
k_move(never_said) :- k_q(misquote), k_any_named, \+ k_claims_seen, k_claim_w(_), \+ k_claim_said(_), \+ back_line(_).   % (a claim of its own words)
k_move(never_said) :- k_q(misquote), k_any_named, k_claims_seen, \+ k_top(misquote, _), \+ back_line(_).
k_move(confirm(R)) :- k_q(misquote), \+ k_claims_seen, k_claim_said1(R).
% the said record the claim matches best: its words in the line (two, or one and the thing named)
% (the claim's words beyond the names: "you said Hathe built the warden" matches no record for "warden")
k_claim_w(St) :- k_q(misquote), k_cw(St), \+ k_name_w(St).
k_name_w(St) :- k_cw(St), kent_name(_, St).
k_name_w(St) :- k_cw(St), lex(St, topic(_)).
k_claim_hit(R, St) :- k_claim_w(St), said_rec(R, _, _), kknows(R, _, _), k_rtext(R, L), sub_atom(L, _, _, _, St).
k_claim_n(R, V) :- said_rec(R, _, _), kknows(R, _, _), k_q(misquote), aggregate_all(count, k_claim_hit(R, _), V), V > 0.
k_claim_said(R) :- k_claim_n(R, V), k_any_named, V >= 1.
k_claim_said(R) :- k_claim_n(R, V), \+ k_any_named, V >= 2.
% (a claim of names only - "you said he came up from the vaults": a record he said of both things)
k_claim_said(R) :- k_q(misquote), \+ k_claim_w(_), said_rec(R, _, _), kknows(R, _, _), k_named(E), krec_about(R, E, _),
    k_pron_sure(P), krec_about(R, P, _).
k_claim_n(R, 1) :- k_q(misquote), \+ k_claim_w(_), k_claim_said(R).
k_claim_said1(R) :- aggregate_all(max(V2), (k_claim_said(X), k_claim_n(X, V2)), V), aggregate_all(min(K), (k_claim_said(X2), k_claim_n(X2, V),
    term_to_atom(X2, K)), K0), k_claim_said(R), term_to_atom(R, K0).
k_move(claim(Q)) :- qud(Q, T), k_now(N), T >= N - 1, \+ asked, \+ k_asks, heard(_).
k_main(source). k_main(seen). k_main(when). k_main(why).
k_about_ok(R) :- k_top(about, R), ctell(R, _, _), k_avail(R).
k_about1(R) :- aggregate_all(min(K), (k_about_ok(X), term_to_atom(X, K)), K0), k_about_ok(R), term_to_atom(R, K0).
k_about_shut(R) :- k_top(about, R), k_shut(R), \+ said_rec(R, _, _).
k_about_shut1(R) :- aggregate_all(min(K), (k_about_shut(X), term_to_atom(X, K)), K0), k_about_shut(R), term_to_atom(R, K0).
% before the case memory and the rules' answers - but not over trade, which knows the prices
cand(1, kb(M)) :- k_move(M), \+ trade, \+ trade_meant, \+ k_lesser(M).
% the memory's topic after a move of knowledge: the main thing of the record (so its next answer
% follows the talk - talk_core.lp's mem_topic1)
mem_topic1(T) :- move(kb(_)), k_kb_ent(E), aggregate_all(min(T2), k_mem_topic(E, T2), T).
k_kb_ent(E) :- move(kb(_)), k_rank(R, 0), krec_about(R, E, 0).
k_mem_topic(E, T) :- k_kb_ent(E), k_topic_of(E, T), gtopic(_, T).   % (one topic: one the memory has groups for)
k_mem_topic(E, T) :- k_kb_ent(E), k_topic_of(E, T), \+ k_mem_topic_any(E).
k_mem_topic_any(E) :- k_kb_ent(E), k_topic_of(E, T), gtopic(_, T).
k_lesser(M) :- k_move(M), \+ k_lock(M), k_any_lock.
k_lock(M) :- k_move(M), M = locked(_).
k_any_lock :- k_lock(_).

% ---------------------------------------------------------------- 4 the words
% the kinds of phrase a move is said with
k_kinds(M, K) :- move(kb(M)), k_kind_of(M, K).
k_kind_of(M, attribute) :- move(kb(M)), k_rec_of(M, R), kknows(R, told, _).
k_kind_of(M, H) :- move(kb(M)), M = source(R), kknows(R, H, _), H \== told.
k_kind_of(M, seen) :- move(kb(M)), M = seen(R), kknows(R, H, _), k_was_there(H).
k_kind_of(M, not_seen) :- move(kb(M)), M = seen(R), kknows(R, H, _), \+ k_was_there(H), H \== own.
k_was_there(seen).
k_kind_of(M, H) :- move(kb(M)), M = seen(R), kknows(R, H, _), H \== told, \+ k_was_there(H), H \== own.
k_kind_of(M, when) :- move(kb(M)), M = when(R), krec_years(R, _).
k_kind_of(M, when) :- move(kb(M)), M = when(R), krec_age(R, _).
k_kind_of(M, unknown) :- move(kb(M)), M = when(R), \+ krec_years(R, _), \+ krec_age(R, _).
k_kind_of(M, before) :- move(kb(M)), M = order(R1, R2), k_before(R1, R2).
k_kind_of(M, after) :- move(kb(M)), M = order(R1, R2), k_before(R2, R1).
k_kind_of(M, unknown) :- move(kb(M)), M = order(R1, R2), \+ k_before(R1, R2), \+ k_before(R2, R1).
k_kind_of(M, unknown) :- move(kb(M)), M = why(R), krec_unknown(R, why), \+ k_why_rec(R, _).

k_kind_of(M, no_more) :- move(kb(M)), M = no_more(_).
k_kind_of(M, unknown) :- move(kb(M)), M = no_when.
k_kind_of(M, correct) :- move(kb(M)), M = correct(_).
k_kind_of(M, correct) :- move(kb(M)), M = never_said.
k_kind_of(M, H) :- move(kb(M)), M = correct(R), kknows(R, H, _), H \== told, H \== seen, H \== own.
k_kind_of(M, confirm) :- move(kb(M)), M = confirm(_).
k_kind_of(M, insist) :- move(kb(M)), M = dispute(R), k_sure(R).
k_kind_of(M, concede) :- move(kb(M)), M = dispute(R), \+ k_sure(R).
k_kind_of(M, locked) :- move(kb(M)), M = locked(_).
k_kind_of(M, player_claim) :- move(kb(M)), M = claim(_).
k_rec_of(source(R), R) :- move(kb(source(R))).
k_rec_of(seen(R), R) :- move(kb(seen(R))).
k_rec_of(correct(R), R) :- move(kb(correct(R))).
k_sure(R) :- kknows(R, H, _), k_sure_how(H), krec(R, K), K \== legend, K \== claim.
k_sure_how(seen). k_sure_how(own). k_sure_how(found).
k_why_rec(R, R2) :- krec_because(R, R2), k_open(R2), ctell(R2, _, _).
k_why_one(R, R2) :- aggregate_all(min(K), (k_why_rec(R, X), term_to_atom(X, K)), K0), k_why_rec(R, R2), term_to_atom(R2, K0).
k_wants(K) :- k_kinds(_, K).
% his phrase for a kind (the character's, else the plain one), picked by the seed and the turn
k_pn(K, N) :- k_wants(K), aggregate_all(count, cphrase(K, _, _), N), N > 0.
k_phrase(K, T) :- k_pn(K, N), turn_now(Tn), mem_seed(Sd), I is (Tn + Sd) mod N, cphrase(K, I, T).
k_phrase(K, T) :- k_wants(K), \+ k_pn(K, _), kplain(K, T).
% the slots of a move: who told it, the time, what is not known, the two things
k_slot(M, who, S) :- move(kb(M)), k_rec_of(M, R), kknows(R, told, W), kent_say(W, S).
k_slot(M, who, S) :- move(kb(M)), M = dispute(R), kknows(R, told, W), kent_say(W, S).
k_slot(M, who, "folk") :- move(kb(M)), M = dispute(R), kknows(R, H, _), H \== told.
k_slot(M, when, S) :- move(kb(M)), M = when(R), krec_years(R, Y), k_years_text(Y, S).
k_slot(M, when, S) :- move(kb(M)), M = when(R), krec_age(R, S), \+ krec_years(R, _).
k_slot(M, what, "when") :- move(kb(M)), M = when(_).
k_slot(M, what, "when") :- move(kb(M)), M = no_when.
k_slot(M, what, "why") :- move(kb(M)), M = why(_).
k_slot(M, what, "which came first") :- move(kb(M)), M = order(_, _).
k_slot(M, a, S) :- move(kb(M)), M = order(R1, _), krec_say(R1, S).
k_slot(M, b, S) :- move(kb(M)), M = order(_, R2), krec_say(R2, S).
% (what he will not tell of, named as the player named it - not by a name he may not know)
k_slot(M, what, S) :- move(kb(M)), M = locked(_), k_said_word(S).
k_slot(M, what, "that") :- move(kb(M)), M = locked(_), \+ k_said_word(_).
k_said_word(S) :- aggregate_all(min(I), (k_at(I, E), \+ kself(E), tok(I, W), \+ it_word(W)), I0), tok(I0, W0), atom_string(W0, S).
k_slot(M, what, S) :- move(kb(M)), M = no_more(E), kent_say(E, S).
% filled in, slot by slot ({who}, {when}, {what}, {a}, {b}), and the first letter a capital
k_f0(M, K, T) :- k_kinds(M, K), k_phrase(K, T).
k_f1(M, K, T) :- k_f0(M, K, T0), k_slot(M, who, V), atomic_list_concat(Ps, '{who}', T0), atomic_list_concat(Ps, V, T).
k_f1(M, K, T) :- k_f0(M, K, T), \+ k_slot(M, who, _).
k_f2(M, K, T) :- k_f1(M, K, T0), k_slot(M, when, V), atomic_list_concat(Ps, '{when}', T0), atomic_list_concat(Ps, V, T).
k_f2(M, K, T) :- k_f1(M, K, T), \+ k_slot(M, when, _).
k_f3(M, K, T) :- k_f2(M, K, T0), k_slot(M, what, V), atomic_list_concat(Ps, '{what}', T0), atomic_list_concat(Ps, V, T).
k_f3(M, K, T) :- k_f2(M, K, T), \+ k_slot(M, what, _).
k_f4(M, K, T) :- k_f3(M, K, T0), k_slot(M, a, V), atomic_list_concat(Ps, '{a}', T0), atomic_list_concat(Ps, V, T).
k_f4(M, K, T) :- k_f3(M, K, T), \+ k_slot(M, a, _).
k_f5(M, K, T) :- k_f4(M, K, T0), k_slot(M, b, V), atomic_list_concat(Ps, '{b}', T0), atomic_list_concat(Ps, V, T).
k_f5(M, K, T) :- k_f4(M, K, T), \+ k_slot(M, b, _).
k_said_as(K, T) :- k_f5(_, K, T0), sub_atom(T0, 0, 1, _, F), upcase_atom(F, U), sub_atom(T0, 1, _, 0, Rest), atomic_list_concat([U, Rest], T).
% his telling of a record, picked the same way - not one said lately if another is there
k_tells(R) :- move(kb(more(R))).
k_tells(R) :- move(kb(seen(R))).        % (how he knows it, then the thing itself in his words)
k_tells(R) :- move(kb(source(R))), k_fresh_any(R).   % (a telling not said lately: how he knows, then the thing)
k_fresh_any(R) :- move(kb(source(R))), ctell(R, _, T), atom_string(A, T), \+ said_text(A, _).
k_tells(R) :- move(kb(confirm(R))).
k_said_just(R) :- said_rec(R, T, _), k_now(N), N - T =< 1.
k_tells(R) :- move(kb(tell(R))).
k_tells(R2) :- move(kb(why(R))), k_why_one(R, R2).
k_tells(R) :- move(kb(gambit(R))).
k_fresh(R, K) :- k_tells(R), ctell(R, K, T), atom_string(A, T), \+ said_text(A, _).
k_tn(R, N) :- k_tells(R), aggregate_all(count, k_fresh(R, _), N), N > 0.
k_tell(R, T) :- k_tn(R, N), turn_now(Tn), mem_seed(Sd), I is (Tn + Sd) mod N, k_fresh(R, K),
    aggregate_all(count, (k_fresh(R, K2), K2 < K), I), ctell(R, K, T).
k_tell(R, T) :- k_tells(R), \+ k_tn(R, _), aggregate_all(min(K), ctell(R, K, _), K0), ctell(R, K0, T).
% the reply: its phrases in order, then the telling
k_order(correct, 0). k_order(not_seen, 1). k_order(seen, 1). k_order(attribute, 2). k_order(found, 2). k_order(heard, 2).
k_order(own, 2). k_order(K, 1) :- k_wants(K), \+ k_fixed(K).
k_fixed(correct). k_fixed(not_seen). k_fixed(seen). k_fixed(attribute). k_fixed(found). k_fixed(heard). k_fixed(own).
k_part(O, T) :- k_kinds(_, K), k_order(K, O), k_said_as(K, T), \+ sub_atom(T, _, _, _, '{').   % (a slot unfilled: not said)
k_part(5, T) :- k_tells(R), k_tell(R, T).
k_text(T) :- move(kb(_)), findall(O-P1, k_part(O, P1), Ps), keysort(Ps, S), pairs_values(S, L), L \== [],
    atomic_list_concat(L, ' ', T).
out(kb, 0, T) :- move(kb(_)), k_text(T).

% the plain phrases, for a character with none of its own
kplain(attribute, "{who} told me."). kplain(seen, "I saw it myself."). kplain(not_seen, "I didn't see it myself.").
kplain(found, "I found the signs of it myself."). kplain(heard, "It's what folk say.").
kplain(own, "That's my own life you're asking about."). kplain(unknown, "I don't know {what}.").
kplain(ask_back, "I couldn't tell you. What do you make of it?"). kplain(correct, "I never said that.").
kplain(confirm, "Aye, I did."). kplain(before, "Before."). kplain(after, "After."). kplain(when, "{when}.").
kplain(no_more, "That's all I know of {what}."). kplain(locked, "Ask me about {what} when I know you better.").
kplain(player_claim, "Is that so. I'll remember you said it.").
kplain(insist, "It's true all the same."). kplain(concede, "Could be. It's only what {who} said.").
kplain(already_heard, "{who} told you that already, I'd wager.").
% years in words
k_years_text(1, "A year ago"). k_years_text(N, T) :- krec_years(_, N), N > 1, k_num_w(N, W), atomics_to_string([W, " years ago"], T0),
    sub_atom(T0, 0, 1, _, F), upcase_atom(F, U), sub_atom(T0, 1, _, 0, Rest), atomics_to_string([U, Rest], T).
k_years_text(N, T) :- krec_years(_, N), N > 20, N < 100, \+ k_num_w(N, _), Tens is N // 10 * 10, U is N mod 10, k_num_w(Tens, TW),
    k_num_w(U, UW), atomics_to_string([TW, "-", UW, " years ago"], T0), sub_atom(T0, 0, 1, _, F), upcase_atom(F, Up),
    sub_atom(T0, 1, _, 0, Rest), atomics_to_string([Up, Rest], T).
k_years_text(N, T) :- krec_years(_, N), N > 1, \+ k_num_w(N, _), \+ k_compound(N), atomics_to_string([N, " years ago"], T).
k_compound(N) :- krec_years(_, N), N > 20, N < 100, U is N mod 10, U > 0.
k_num_w(2, two). k_num_w(3, three). k_num_w(4, four). k_num_w(5, five). k_num_w(6, six). k_num_w(7, seven). k_num_w(8, eight).
k_num_w(9, nine). k_num_w(10, ten). k_num_w(11, eleven). k_num_w(12, twelve). k_num_w(13, thirteen). k_num_w(14, fourteen).
k_num_w(15, fifteen). k_num_w(16, sixteen). k_num_w(17, seventeen). k_num_w(18, eighteen). k_num_w(19, nineteen).
k_num_w(1, one). k_num_w(20, twenty). k_num_w(30, thirty). k_num_w(40, forty). k_num_w(50, fifty). k_num_w(60, sixty). k_num_w(70, seventy).
k_num_w(80, eighty). k_num_w(90, ninety).

% ---------------------------------------------------------------- the conversation, as records
% what he said: the records his move told or answered of (and, from the case memory, the records
% its class tells, the main one first: cls_rec/3); kept 40 turns
k_says(R) :- move(kb(source(R))).
k_says(R) :- move(kb(seen(R))).
k_says(R) :- move(kb(when(R))).
k_says(R) :- move(kb(order(R, _))).
k_says(R) :- move(kb(order(_, R))).
k_says(R) :- move(kb(why(R))).
k_says(R) :- move(kb(correct(R))).
k_says(R) :- move(kb(confirm(R))).
k_says(R) :- move(kb(dispute(R))).
k_says_k(R, I) :- move(mem(G)), cls_rec(G, R, I), k_open(R).   % (not a secret it only brushed past)
k_says(R) :- k_tells(R).
k_says_k(R, 0) :- k_says(R).
k_said_now(R) :- k_says_k(R, _).
k_rank(R, K) :- k_said_now(R), aggregate_all(min(I), k_says_k(R, I), K).
said_rec1(R, T, K) :- said_rec(R, T, K), \+ k_said_now(R), k_now(N), T >= N - 40.
said_rec1(R, N, K) :- k_rank(R, K), k_now(N).
told1(T) :- k_said_now(R), krec_about(R, E, 0), k_topic_of(E, T).
% what he asked: what he could not tell, put back to the player; the answer, the player's claim
qud1(why(R), N) :- move(kb(why(R))), k_kinds(why(R), ask_back), k_now(N).
qud1(Q, T) :- qud(Q, T), k_now(N), T >= N - 1, \+ move(kb(claim(Q))).
pclaim1(Q, Tx, N) :- move(kb(claim(Q))), heard(Tx), k_now(N).
pclaim1(Q, Tx, T) :- pclaim(Q, Tx, T).

% ---------------------------------------------------------------- the game, met: reactions, initiative
% his opener: the reaction whose game facts all hold, the most specific (the most facts) first
k_react_ok(Id) :- creact(Id, _, _), \+ k_react_off(Id).
k_react_off(Id) :- creact_when(Id, K, O, V), \+ k_holds(K, O, V).
k_react_n(Id, N) :- k_react_ok(Id), aggregate_all(count, creact_when(Id, _, _, _), N).
k_react_best(Id) :- aggregate_all(max(N2), k_react_n(_, N2), N), aggregate_all(min(K), (k_react_n(X, N), term_to_atom(X, K)), K0),
    k_react_n(Id, N), term_to_atom(Id, K0).
k_opener(O) :- k_react_best(Id), aggregate_all(count, creact(Id, _, _), C), C > 0, mem_seed(Sd), I is Sd mod C, creact(Id, I, O).
% initiative: the player gives him nothing to answer ("ok", "hmm", small talk) - he raises the
% thing on his agenda most worth raising now (salience; its game facts holding), not yet told
k_idle :- meant(accept), \+ offer(_, _, _).   % ("ok" with nothing on offer)
k_idle :- tok(1, W), k_back_w(W), \+ tok(3, _).
k_back_w(ok). k_back_w(okay). k_back_w(hmm). k_back_w(right). k_back_w(interesting). k_back_w(cool). k_back_w(nice).
k_back_w(i). k_back_w(huh). k_back_w(oh). k_back_w(ah).
k_agenda(R, S) :- cagenda(R, S), k_open(R), \+ said_rec(R, _, _), \+ k_agenda_off(R), ctell(R, _, _).
k_agenda_off(R) :- cagenda_when(R, K, O, V), \+ k_holds(K, O, V).
k_gambit(R) :- k_idle, aggregate_all(max(S2), k_agenda(_, S2), S), aggregate_all(min(K), (k_agenda(X, S), term_to_atom(X, K)), K0),
    k_agenda(R, S), term_to_atom(R, K0).
cand(2, kb(gambit(R))) :- k_gambit(R), \+ k_asks, \+ offer(_, _, _).
% ("ok bye", "cool thanks": a goodbye, thanks - not the moment for the next thing on his agenda)
cand(1, farewell) :- k_idle, meant(bye).
cand(1, welcome) :- k_idle, meant(thanks).

% ---------------------------------------------------------------- shared with the page and the others
% what the player heard from others (pheard/2, given by the page): told again, he says so
k_kind_of(M, already_heard) :- move(kb(M)), k_tells(R), pheard(R, W), \+ kself(W).
k_slot(M, who, S) :- move(kb(M)), k_tells(R), pheard(R, W), \+ kself(W), kent_say(W, S), \+ k_rec_of(M, _).
k_order(already_heard, 0).
k_fixed(already_heard).
% the records said this turn (the page keeps them: the journal, and what the others know you heard)
heard_rec(R, S) :- k_said_now(R), krec_say(R, S).
% a topic of his lore he can talk of: an old line of its own (knows/2), or records about its main thing
% (the page marks its words)
lore_topic(T) :- lore(T), knows(T, _).
lore_topic(T) :- lore(T), k_ent_of(T, E), kknows(R, _, _), krec_about(R, E, 0).
% a topic whose untold records are all locked (the page: a padlock on its word)
locked_topic(T) :- kknows(R, _, _), k_shut(R), \+ said_rec(R, _, _), krec_about(R, E, 0), k_topic_of(E, T), \+ k_untold_open(E).
k_untold_open(E) :- kknows(R, _, _), k_open(R), \+ said_rec(R, _, _), krec_about(R, E, 0).

% many, by the knowledge (kent_plural: "the children", "his carvings"): "they" can point to them
plural(T) :- kent_plural(E), k_topic_of(E, T).
