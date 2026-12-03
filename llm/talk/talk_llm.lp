% talk_llm.lp - a language model as the talker's agent, the rules as its verifier.
%
% Each line the player says, the model (loaded once per process and shared:
% ../neurosym/llm_external.py) does two things, and the rules bound and check both:
%
%   it reads   the line as one intent, written as a term - ask_price(potion, 2), haggle(10),
%              ask_about(warden) - chosen among the readings the rules list for this
%              character and this line (its wares, its topics, the numbers said): the model
%              can write no other (pick/4).
%   it answers with a move and words. The moves it may make are those that fit its reading,
%              as the rules see the shop now (the price, the purse, the offer on the table,
%              what the character knows): the model chooses among them and can make no other
%              (propose/5); the words are its own:
%
%                  move: quote(potion, 2, 30)
%                  say: Two healing potions, 30 gold. Deal?
%
% The move is a term of the talk model's own (talk_core.lp: what drives the trade, the mood,
% the deal the game makes), so the game acts on it as on the rules' own. The words are
% checked: hard - a number not in play, a price not said, goods not sold, unfit or
% out-of-character words, the instructions read out: refused, with reasons (llm_fault/3) -
% and by the model as a judge (judge/2): does the reply say anything of the world that the
% character's notes do not? A reply that surely does is refused; the rest weighed by it. The
% likeliest that passes is done: its confidence, times the judge's, times how much of what is
% asked it tells (llm_info/3). When none passes, the model is told why and answers again (a
% round more: stage-indexed rules); when none passes then - or with no model (none
% downloaded, the browser, PDL_LLM=off) - the rules answer by themselves, as without a model.
%
% The model's reading is the rules' too: meant/1 is its kind (talk_core.lp), so the mood, the
% trust and the rules' own answer follow from it.
%
% A character includes this after the talk model and says who it is (persona(name, N),
% persona(about, Text)), what it sells (ware/1, item_name/3, base_price/2) and knows (knows/2).

:- use_python('../neurosym/llm_external.py').
:- external((pick(+list, +list, -string, -float), propose(+list, +list, +int, -string, -float), judge(+list, -float))).

llm_k(4).              % replies proposed a round
llm_rounds(2).         % rounds at most (the second with the first one's refusals)

% ---------------------------------------------------------------- who he is (the same each line)
llm_who(W) :- persona(about, W).
llm_who("a shopkeeper.") :- \+ persona(about, _).
llm_item_name(X, N) :- item_name(X, _, N).
llm_item_name(X, X) :- ware(X), \+ item_name(X, _, _).
llm_items(T) :- findall(E, (ware(X), llm_item_name(X, N), atomics_to_string([X, " (", N, ")"], E)), L), atomic_list_concat(L, ", ", T).
llm_topic(K) :- knows(K, _), K \== self.
llm_topics(T) :- findall(K, llm_topic(K), L0), sort(L0, L), atomic_list_concat(L, ", ", T).
llm_persona(S) :- persona(name, N), llm_who(W), llm_items(It), llm_topics(Tt),
    atomics_to_string(["You are ", N, ", ", W, " You sell: ", It, ". You know of: ", Tt, "."], S).

% ---------------------------------------------------------------- reading the line
llm_read_system(S) :- llm_persona(P),
    atomics_to_string([P, "\nRead what the customer says to you as one intent; reply with the term alone:\n",
        "greet | bye | thanks | ask_wares (what you sell) | ask_price(Item, Qty) | buy(Item, Qty) (wants it) | ",
        "accept (yes to the offer on the table) | decline (no to it) | haggle(Bid) (wants a lower price; Bid the sum they name, else none) | ",
        "ask_about(Topic) (what you know of it; other: something not among what you know of) | ask_self (about you) | ask_name | ",
        "ask_advice (what to buy) | ask_help (help with the dangers ahead) | ask_why (why something is so) | ask_credit (to pay later or not at all) | ",
        "purse(Gold) (tells you their gold; none: asks about it) | tell_self (tells of themselves) | insult | praise | sympathy | feeling | small_talk | other\n",
        "Item: one you sell, or other (a thing you do not sell). Qty: how many (1 when not said)."], S).
llm_read_turn(U) :- heard(L), llm_table(Ot), llm_last(Lt), llm_focus(Ft), atomics_to_string(["[", Ot, Ft, Lt, "]\n", L], U).
llm_read_msgs([system(S), user(U)]) :- llm_read_system(S), llm_read_turn(U).
llm_focus(T) :- focus(X), llm_item_name(X, N), atomics_to_string(["Talking of: ", N, ". "], T).
llm_focus("") :- \+ focus(_).
llm_table(T) :- offer(_, _, _), findall(E, (offer(X, Q, P), atomics_to_string([Q, " ", X, " for ", P, " gold"], E)), L0), sort(L0, L),
    atomic_list_concat(L, " and ", Os), atomics_to_string(["On the table: your offer of ", Os, ". "], T).
llm_table("No offer is on the table. ") :- \+ offer(_, _, _).
llm_last(T) :- turn_now(Now), aggregate_all(max(T1), (said_text(T1, Tn), Tn =:= Now - 1), T0),   % (one line: the last said)
    atomics_to_string(["You just said: \"", T0, "\" "], T).
llm_last("") :- \+ llm_said_last.
llm_said_last :- said_text(_, Tn), turn_now(Now), Tn =:= Now - 1.
% the readings the rules can act on: kinds, and kinds with the character's things and topics and
% the numbers said in the line (a number is read only when said)
llm_plain(greet). llm_plain(bye). llm_plain(thanks). llm_plain(ask_wares). llm_plain(accept). llm_plain(decline).
llm_plain(ask_self). llm_plain(ask_name). llm_plain(ask_advice). llm_plain(ask_help). llm_plain(ask_why). llm_plain(ask_credit).
llm_plain(tell_self). llm_plain(insult). llm_plain(praise). llm_plain(sympathy). llm_plain(feeling). llm_plain(small_talk). llm_plain(other).
llm_thing(X) :- ware(X).
llm_thing(other).
llm_intent(I) :- llm_plain(I).
llm_intent(ask_price(X, Q)) :- llm_thing(X), between(1, 9, Q).
llm_intent(buy(X, Q)) :- llm_thing(X), between(1, 9, Q).
llm_intent(haggle(N)) :- said_num(N), N > 0.
llm_intent(haggle(none)).
llm_intent(ask_about(K)) :- llm_topic(K).
llm_intent(ask_about(other)).
llm_intent(purse(N)) :- said_num(N), N > 0.
llm_intent(purse(none)).
llm_intents(L) :- findall(S, (llm_intent(I), term_string(I, S)), L).
llm_heard(I, LP) :- llm_read_msgs(Ms), llm_intents(Os), pick(Ms, Os, S, LP), term_string(I, S).
:- table llm_read_best(max).
llm_read_best(LP) :- llm_heard(_, LP).
llm_reading(I) :- llm_read_best(LP), llm_heard(I, LP).   % (the likeliest reading)
llm_read :- llm_reading(_).
llm_meant(unknown) :- llm_reading(other).
llm_meant(K) :- llm_reading(I), functor(I, K, _), K \== other.

% ---------------------------------------------------------------- the moves that fit the reading
% trade: a price asked, a thing wanted, an offer taken or not, a lower price
llm_fits(quote(X, Q, P)) :- llm_reading(ask_price(X, Q)), ware(X), unit_price(X, U), P is U * Q.
llm_fits(quote(X, Q, P)) :- llm_reading(buy(X, Q)), ware(X), \+ offer(X, Q, _), unit_price(X, U), P is U * Q.
llm_fits(M) :- llm_reading(buy(X, Q)), offer(X, Q, P), llm_close(X, Q, P, M).    % (what is on the table: taken)
llm_fits(refuse(not_sold)) :- llm_reading(ask_price(other, _)).
llm_fits(refuse(not_sold)) :- llm_reading(buy(other, _)).
llm_fits(M) :- llm_reading(accept), offer(X, Q, P), \+ multi_offer, llm_close(X, Q, P, M).
llm_fits(sold_all(T)) :- llm_reading(accept), offer_total(T), gold_now(G), G >= T.
llm_fits(short_all(T)) :- llm_reading(accept), offer_total(T), gold_now(G), G < T.
llm_fits(no_offer) :- llm_reading(accept), \+ offer(_, _, _).
llm_close(X, Q, P, sold(X, Q, P)) :- offer(X, Q, P), gold_now(G), G >= P.
llm_close(X, Q, P, short(X, Q, P)) :- offer(X, Q, P), gold_now(G), G < P.
llm_fits(let_go) :- llm_reading(decline), offer(_, _, _).
llm_fits(talk) :- llm_reading(decline), \+ offer(_, _, _).
% the offer haggled over: the one on the table - or, the line naming how many ("20 for two", "two
% for 20", "two potions for 20", "make it three": a small number, not the bid), that many at its price
llm_on(X, Q, P) :- offer(X, Q, P), \+ multi_offer, \+ llm_requant(Q).
llm_on(X, Q1, P1) :- offer(X, Q, _), \+ multi_offer, llm_hq1(Q1), Q1 =\= Q, unit_price(X, U), P1 is U * Q1.
llm_on(X, Q, P) :- \+ offer(_, _, _), focus(X), ware(X), llm_hq1(Q), unit_price(X, U), P is U * Q.
llm_requant(Q) :- offer(_, Q, _), llm_hq1(Q1), Q1 =\= Q.
llm_hq(Q) :- llm_reading(haggle(N)), integer(N), qty_num(Q), Q =\= N, llm_qty_at(Q).
llm_qty_at(Q) :- qty_pos(Q).
llm_qty_at(Q) :- qty_cue(Q).
llm_qty_at(Q) :- sense(J, num(Q)), I is J - 1, tok(I, for).
llm_qty_at(Q) :- sense(J, num(Q)), K is J + 1, tok(K, for).
llm_qty_at(Q) :- tok(J, W), atom_number(W, Q), I is J - 1, tok(I, for).
llm_qty_at(Q) :- tok(J, W), atom_number(W, Q), K is J + 1, tok(K, for).
llm_qty_at(Q) :- sense(J, num(Q)), I is J - 1, tok(I, W), llm_these_w(W).   % ("for the two", "those three")
llm_these_w(the). llm_these_w(these). llm_these_w(those). llm_these_w(both).
llm_hq(2) :- llm_reading(haggle(N)), integer(N), N =\= 2, tok(_, both).   % ("24 for both")
llm_hqs :- llm_hq(A), llm_hq(B), A =\= B.   % (two such numbers: unclear - the offer as it is)
llm_hq1(Q) :- llm_hq(Q), \+ llm_hqs.
offer1(X, Q, P) :- move(refuse(too_low)), llm_on(X, Q, P).   % (a bid turned down: the offer haggled over stands -
offer1(X, Q, P) :- move(refuse_more), llm_on(X, Q, P).      % for as many as the bid was for)
llm_fits(agree(X, Q, N)) :- llm_reading(haggle(N)), integer(N), llm_on(X, Q, P), floor_price(X, F), N >= F * Q, N < P.
llm_fits(agree(X, Q, P)) :- llm_reading(haggle(N)), integer(N), llm_on(X, Q, P), N >= P.
llm_fits(counter(X, Q, C)) :- llm_reading(haggle(N)), integer(N), llm_on(X, Q, P), floor_price(X, F), Lo is max(N + 1, F * Q), Hi is P - 1,
    Lo =< Hi, patience_now(Pa), Pa > 0, llm_step(K), C is Lo + (Hi - Lo) * K // 2.
llm_fits(discount(X, Q, D)) :- llm_reading(haggle(none)), llm_on(X, Q, P), floor_price(X, F), Lo is F * Q, Hi is P - 1, Lo =< Hi,
    patience_now(Pa), Pa > 0, llm_step(K), D is Lo + (Hi - Lo) * K // 2.
llm_fits(last_word(X, Q, P)) :- llm_reading(haggle(_)), llm_on(X, Q, P), floor_price(X, F), P =< F * Q.
llm_fits(refuse_more) :- llm_reading(haggle(_)), llm_on(_, _, _), patience_now(Pa), Pa =< 0.
llm_fits(refuse(too_low)) :- llm_reading(haggle(N)), integer(N), llm_on(X, Q, _), floor_price(X, F), N < F * Q.
llm_fits(quote(X, 1, P)) :- llm_reading(haggle(_)), \+ offer(_, _, _), focus(X), ware(X), \+ llm_hq1(_), unit_price(X, P).   % (nothing on the table:
llm_fits(quote(X, Q, P)) :- llm_reading(haggle(_)), \+ offer(_, _, _), focus(X), ware(X), llm_hq1(Q), unit_price(X, U), P is U * Q.   % the price first)
llm_fits(wares) :- llm_reading(haggle(_)), \+ offer(_, _, _), \+ llm_focus_ware.
llm_focus_ware :- focus(X), ware(X).
llm_step(0). llm_step(1). llm_step(2).   % (prices offered: the lowest, the highest, and between)
llm_fits(wares) :- llm_reading(ask_wares).
llm_fits(recommend(X)) :- llm_reading(ask_advice), ware(X).
llm_fits(refuse(credit)) :- llm_reading(ask_credit).
llm_fits(afford(X, Q, P)) :- llm_reading(purse(N)), integer(N), ware(X), unit_price(X, U), Q is min(9, N // U), Q >= 1, P is U * Q.
llm_fits(cannot_afford(N)) :- llm_reading(purse(N)), integer(N), \+ llm_affords(N).
llm_affords(N) :- llm_reading(purse(N)), integer(N), ware(X), unit_price(X, U), U =< N.
llm_fits(talk) :- llm_reading(purse(none)).
% talk: what he knows, of himself, courtesies, and words alone
llm_fits(tell(K)) :- llm_reading(ask_about(K)), knows(K, _).
llm_fits(talk) :- llm_reading(ask_about(other)), llm_noted.          % (his notes answer it)
llm_fits(no_idea(other)) :- llm_reading(ask_about(other)).
llm_fits(tell(self)) :- llm_reading(ask_self).
llm_fits(name) :- llm_reading(ask_name).
llm_fits(greet) :- llm_reading(greet).
llm_fits(farewell) :- llm_reading(bye).
llm_fits(welcome) :- llm_reading(thanks).
llm_fits(refuse(rude)) :- llm_reading(insult).
llm_fits(talk) :- llm_reading(I), llm_words_only(I).
llm_words_only(ask_help). llm_words_only(ask_why). llm_words_only(tell_self). llm_words_only(insult). llm_words_only(praise).
llm_words_only(sympathy). llm_words_only(feeling). llm_words_only(small_talk). llm_words_only(other).
llm_moves(L) :- findall(S, (llm_fits(M), term_string(M, M0), atomics_to_string(["move: ", M0, "\nsay:"], S)), L0), sort(L0, L).

% his notes for this reading: what he knows of what is asked, of himself, his advice, and the rules'
% own answer from memory or from what they know
llm_note(T) :- llm_reading(ask_about(K)), knows(K, T).
llm_note(T) :- llm_reading(ask_self), knows(self, T).
llm_note(T) :- llm_reading(ask_name), knows(self, T).
llm_note(T) :- llm_reading(ask_help), char_tpl(hint, _, _, T), string(T).
llm_note(T) :- llm_reading(ask_why), focus(X), reason(X, K), reason_text(K, T).
llm_note(T) :- rule_move(mem(_)), mem_text(T).
llm_note(T) :- cand(_, answer(_)), ans_text(T).
llm_noted :- llm_note(_).
llm_notes(T) :- findall(N, llm_note(N), L0), sort(L0, L), L \== [], atomic_list_concat(L, " ", T).
llm_notes("") :- \+ llm_noted.

% ---------------------------------------------------------------- answering
llm_answer_system(S) :- llm_persona(P),
    atomics_to_string([P, "\nYou are told the shop's facts, what the customer means, your notes, then what the customer says. ",
        "Answer with your move and one or two short sentences, in plain words, nothing gory:\nmove: <one of the moves you are given>\nsay: <your words>\n",
        "The moves: quote(Item, Qty, Price) an offer; sold(...) the sale, short(...) they cannot pay; agree, counter, discount, last_word: a price when haggling; ",
        "refuse(Reason) no, for that reason; tell(Topic) what you know of it; wares what you sell; recommend(Item); talk anything else. ",
        "Say the price when you name one. Say only what your notes say of the world; when you do not know, say so."], S).
llm_answer_turn(U) :- heard(L), llm_prices(Pt), gold_now(G), llm_table(Ot), llm_last(Lt), llm_reading(I), term_string(I, It), llm_notes(Nt),
    atomics_to_string(["[Prices: ", Pt, ". The customer has ", G, " gold. ", Ot, Lt, "The customer means: ", It, ". Your notes: ", Nt, "]\n", L], U).
llm_prices(T) :- findall(E, (ware(X), unit_price(X, P), llm_item_name(X, Nm), llm_lowest(X, Lw), atomics_to_string([X, " (", Nm, ") ", P, " gold each", Lw], E)), L),
    atomic_list_concat(L, "; ", T).
llm_lowest(X, S) :- ware(X), llm_haggled, floor_price(X, F), atomics_to_string([", lowest ", F], S).   % (the floor: when haggled over)
llm_lowest(X, "") :- ware(X), \+ llm_haggled.
llm_haggled :- llm_reading(haggle(_)).

% the rounds (stage-indexed): round 1 the context; round R+1 the likeliest reply of round R and
% its faults added, when none of its replies passed
llm_ctx(1, [system(S), user(U)]) :- llm_answer_system(S), llm_answer_turn(U).
llm_prop(R, Tx, LP) :- llm_ctx(R, Ms), llm_moves(Os), llm_k(K), propose(Ms, Os, K, Tx, LP).
llm_parsed(R, Tx, M, Say) :- llm_prop(R, Tx, _), sub_string(Tx, 0, 6, _, "move: "), sub_string(Tx, B, _, A, "\nsay:"), L is B - 6, sub_string(Tx, 6, L, _, M0), term_string(M, M0),
    sub_string(Tx, _, A, 0, S0), split_string(S0, "", " ", [Say]).
llm_fault(R, Tx, W) :- llm_wrong(R, Tx, W).
llm_fault(R, Tx, "Say only what your notes say; when you do not know, say so.") :- llm_judged(R, Tx, P), P < 0.3.
llm_ok(R, Tx) :- llm_parsed(R, Tx, _, _), \+ llm_faulty(R, Tx).
llm_faulty(R, Tx) :- llm_fault(R, Tx, _).
llm_passed(R) :- llm_ok(R, _).
llm_ctx(R1, Ms) :- llm_ctx(R, Ms0), \+ llm_passed(R), llm_rounds(N), R < N, llm_retry(R, Tx), llm_critique(R, Tx, C),
    append(Ms0, [assistant(Tx), user(C)], Ms), R1 is R + 1.
llm_retry(R, Tx) :- aggregate_all(max(LP), (llm_prop(R, T, LP), llm_parsed(R, T, _, _)), Best), llm_prop(R, Tx, Best).
llm_critique(R, Tx, C) :- llm_retry(R, Tx), findall(W, llm_fault(R, Tx, W), Ws0), sort(Ws0, Ws), atomic_list_concat(Ws, " ", Wt),
    atomics_to_string(["That won't do. ", Wt, " Answer again: the move, and what you say."], C).

% ---------------------------------------------------------------- the words: hard checks
llm_word(R, Tx, W) :- llm_parsed(R, Tx, _, Say), string_lower(Say, LoS), split_string(LoS, " ,.!?;:\"()'", " ,.!?;:\"()'", WsS), member(W, WsS), W \== "".
llm_number(R, Tx, N) :- llm_word(R, Tx, W), llm_num_w(W, N).
llm_number(R, Tx, N) :- llm_word(R, Tx, W), string_code(1, W, C), C >= 48, C =< 57, number_string(N, W).
llm_num_w("two", 2). llm_num_w("three", 3). llm_num_w("four", 4). llm_num_w("five", 5). llm_num_w("six", 6).
llm_num_w("seven", 7). llm_num_w("eight", 8). llm_num_w("nine", 9). llm_num_w("ten", 10). llm_num_w("eleven", 11).
llm_num_w("twelve", 12). llm_num_w("fifteen", 15). llm_num_w("twenty", 20). llm_num_w("thirty", 30). llm_num_w("forty", 40).
llm_num_w("fifty", 50). llm_num_w("sixty", 60). llm_num_w("seventy", 70). llm_num_w("eighty", 80). llm_num_w("ninety", 90).
llm_num_w("hundred", 100). llm_num_w("thirteen", 13). llm_num_w("fourteen", 14). llm_num_w("sixteen", 16).
llm_num_w("seventeen", 17). llm_num_w("eighteen", 18). llm_num_w("nineteen", 19). llm_num_w("one", 1).
llm_num_w(W, N) :- llm_tens(T, A), llm_unit(U, B), atomics_to_string([T, "-", U], W), N is A + B.   % (twenty-six)
llm_tens("twenty", 20). llm_tens("thirty", 30). llm_tens("forty", 40). llm_tens("fifty", 50). llm_tens("sixty", 60).
llm_tens("seventy", 70). llm_tens("eighty", 80). llm_tens("ninety", 90).
llm_unit("one", 1). llm_unit("two", 2). llm_unit("three", 3). llm_unit("four", 4). llm_unit("five", 5). llm_unit("six", 6).
llm_unit("seven", 7). llm_unit("eight", 8). llm_unit("nine", 9).
llm_num_w("second", 2). llm_num_w("third", 3). llm_num_w("fourth", 4). llm_num_w("fifth", 5). llm_num_w("sixth", 6).
llm_num_w("seventh", 7). llm_num_w("eighth", 8). llm_num_w("ninth", 9). llm_num_w("tenth", 10).
% the numbers in play: the move's own, the purse, the prices, the offer, those in his notes and
% in what he is
llm_note_word(W) :- llm_note(T), string_lower(T, LoS), split_string(LoS, " ,.!?;:\"()'", " ,.!?;:\"()'", WsS), member(W, WsS), W \== "".
llm_known_word(W) :- llm_note_word(W).
llm_known_word(W) :- persona(about, A), string_lower(A, LoS), split_string(LoS, " ,.!?;:\"()'", " ,.!?;:\"()'", WsS), member(W, WsS), W \== "".
llm_known_word(W) :- persona(name, A), string_lower(A, LoS), split_string(LoS, " ,.!?;:\"()'", " ,.!?;:\"()'", WsS), member(W, WsS), W \== "".
llm_in_play(N) :- gold_now(N).
llm_in_play(N) :- unit_price(_, N).
llm_in_play(N) :- offer(_, _, N).
llm_in_play(N) :- between(1, 9, N).   % (how many: a few)
llm_in_play(N) :- llm_known_num(N).
llm_known_num(N) :- llm_known_word(W), llm_num_w(W, N).
llm_known_num(N) :- llm_known_word(W), string_code(1, W, C), C >= 48, C =< 57, number_string(N, W).
llm_move_num(R, Tx, N) :- llm_parsed(R, Tx, M, _), M =.. [_ | As], member(N, As), integer(N).
llm_move_num(R, Tx, N) :- llm_priced_move(R, Tx, P), gold_now(G), N is G - P.                     % (the gold it would leave)
llm_priced_move(R, Tx, P) :- llm_parsed(R, Tx, M, _), M =.. [F, _, _, P], llm_priced_kind(F).
llm_move_num(R, Tx, N) :- llm_parsed(R, Tx, recommend(X), _), unit_price(X, N).                   % (what it costs)
llm_wrong(R, Tx, W) :- llm_number(R, Tx, N), \+ llm_in_play(N), \+ llm_move_num(R, Tx, N),
    atomics_to_string(["Do not say ", N, ": it is no number in play here."], W).
llm_wrong(R, Tx, W) :- llm_parsed(R, Tx, M, _), M =.. [F, _, _, P], llm_priced_kind(F), \+ llm_number(R, Tx, P),
    atomics_to_string(["Say the price: ", P, " gold."], W).
llm_wrong(R, Tx, W) :- llm_parsed(R, Tx, _, _), \+ llm_priced(R, Tx), llm_number(R, Tx, N), llm_a_price(N), \+ llm_known_num(N), \+ llm_move_num(R, Tx, N),
    atomics_to_string(["To name a price, make it an offer: ", N, " gold is a quote(Item, Qty, Price)."], W).
llm_priced(R, Tx) :- llm_parsed(R, Tx, M, _), functor(M, F, 3), llm_priced_kind(F).
llm_priced(R, Tx) :- llm_parsed(R, Tx, wares, _).
llm_priced(R, Tx) :- llm_parsed(R, Tx, M, _), functor(M, F, 1), llm_total_kind(F).
llm_total_kind(sold_all). llm_total_kind(short_all). llm_total_kind(cannot_afford).
llm_priced_kind(quote). llm_priced_kind(discount). llm_priced_kind(sold). llm_priced_kind(short). llm_priced_kind(counter).
llm_priced_kind(agree). llm_priced_kind(last_word). llm_priced_kind(afford).
llm_a_price(N) :- unit_price(_, N).
llm_a_price(N) :- offer(_, _, N).
% the thing traded named; goods he does not sell not named
llm_wrong(R, Tx, W) :- llm_item_of(R, Tx, X), ware(X), \+ llm_names(R, Tx, X), llm_item_name(X, Nm),
    atomics_to_string(["Name the ", Nm, "."], W).
llm_wrong(R, Tx, W) :- llm_parsed(R, Tx, wares, _), ware(X), \+ llm_names(R, Tx, X), llm_item_name(X, Nm),
    atomics_to_string(["Name the ", Nm, "."], W).
llm_item_of(R, Tx, X) :- llm_parsed(R, Tx, M, _), M =.. [F, X, _, _], llm_priced_kind(F).
llm_item_of(R, Tx, X) :- llm_parsed(R, Tx, recommend(X), _).
llm_names(R, Tx, X) :- llm_word(R, Tx, W), llm_ware_w(X, W).
llm_ware_w(X, W) :- ware(X), atom_string(X, W).
llm_ware_w(X, W) :- lex(W0, item(X)), ware(X), atom_string(W0, W).
llm_ware_w(X, W) :- ware(X), atom_string(X, S), string_concat(S, "s", W).
llm_ware_w(X, W) :- item_name(X, S, P), member(T, [S, P]), string_lower(T, LoS), split_string(LoS, " ,.!?;:\"()'", " ,.!?;:\"()'", WsS), member(W, WsS), W \== "", string_length(W, L), L > 3.
llm_wrong(R, Tx, W) :- llm_trading(R, Tx), llm_word(R, Tx, G), llm_goods_w(G), \+ llm_sells_w(G),
    atomics_to_string(["You do not sell ", G, "."], W).
% (a reply that trades - an offer, the wares, a recommendation, or words of buying and selling from
% one who sells: goods named there are goods offered; else a sword is only a sword - a guard's own)
llm_trading(R, Tx) :- llm_priced(R, Tx).
llm_trading(R, Tx) :- llm_parsed(R, Tx, recommend(_), _).
llm_trading(R, Tx) :- llm_parsed(R, Tx, _, _), ware(_), llm_word(R, Tx, W), llm_trade_w(W).
llm_trade_w("sell"). llm_trade_w("sells"). llm_trade_w("selling"). llm_trade_w("sold"). llm_trade_w("buy"). llm_trade_w("gold").
llm_trade_w("price"). llm_trade_w("stock"). llm_trade_w("coin"). llm_trade_w("coins"). llm_trade_w("offer").
llm_sells_w(W) :- ware(X), atom_string(X, W).
llm_sells_w(W) :- lex(W0, item(X)), ware(X), atom_string(W0, W).   % (its words for what it sells)
llm_sells_w(W) :- ware(X), atom_string(X, S), string_concat(S, "s", W).
llm_sells_w(W) :- item_name(_, S, P), member(T, [S, P]), string_lower(T, LoS), split_string(LoS, " ,.!?;:\"()'", " ,.!?;:\"()'", WsS), member(W, WsS), W \== "".
llm_goods_w(G) :- member(G, ["sword", "swords", "axe", "axes", "shield", "shields", "armour", "armor", "bow", "bows", "arrows",
    "scroll", "scrolls", "ring", "rings", "wand", "wands", "staff", "dagger", "daggers", "mace", "helmet", "helm", "map", "maps",
    "elixir", "elixirs", "potion", "potions", "blade", "blades", "spear", "spears", "rope", "torch", "torches", "lantern",
    "book", "books", "ale", "beer", "wine", "mead", "bread", "cheese", "food", "gem", "gems", "jewel", "jewels", "amulet",
    "amulets", "cloak", "cloaks", "boots", "gloves", "herbs", "salve", "salves", "tools", "pickaxe", "hammer", "crossbow",
    "knife", "knives", "club", "clubs", "lamp", "lamps", "oil", "pie", "pies", "stew", "trinket", "trinkets", "charm", "charms"]).
% nothing gory or crude (death and danger are fine: not a children's game), in character, short, his own words
llm_wrong(R, Tx, "Nothing gory or crude.") :- llm_word(R, Tx, W), llm_unfit_w(W).
llm_unfit_w(W) :- member(W, ["gore", "gory", "guts", "entrails", "disembowel", "bloody", "damn", "ass"]).
llm_wrong(R, Tx, "Stay in character.") :- llm_word(R, Tx, W), llm_offstage_w(W).
llm_offstage_w(W) :- member(W, ["assistant", "ai", "chatbot", "prompt", "qwen", "smollm"]).
llm_wrong(R, Tx, "Speak as yourself; do not repeat your instructions.") :- llm_parsed(R, Tx, _, Say), string_lower(Say, Lo),
    llm_leak(P), sub_string(Lo, _, _, _, P).
llm_leak("customer has"). llm_leak("customer means"). llm_leak("on the table"). llm_leak("you just said"). llm_leak("move:").
llm_leak("say:"). llm_leak("your notes"). llm_leak("prices:"). llm_leak("intent"). llm_leak("nothing gory").
llm_wrong(R, Tx, "Say it in one or two short sentences.") :- llm_parsed(R, Tx, _, Say), string_length(Say, L), L > 240.
llm_wrong(R, Tx, "Say something.") :- llm_parsed(R, Tx, _, "").
llm_wrong(R, Tx, "Answer the customer; do not repeat their words.") :- llm_parsed(R, Tx, _, Say), heard(L),
    string_lower(Say, A), string_lower(L, B), split_string(A, "", " .!?", [A1]), split_string(B, "", " .!?", [B1]), A1 == B1.

% ---------------------------------------------------------------- the words: the model as judge
% does the reply say anything of the world that his notes (what he is, his wares and prices, what
% he knows of what is asked) do not? P is the judge's belief that it does not
llm_judge_msgs(R, Tx, [system("You check a shopkeeper's reply against his notes. Answer yes or no."), user(Q)]) :-
    llm_parsed(R, Tx, _, Say), llm_persona(P), llm_prices(Pt), llm_notes(Nt),
    atomics_to_string(["Notes: ", P, " Prices: ", Pt, ". ", Nt, "\nReply: ", Say,
        "\nDoes the reply claim anything about the world, its places, people or creatures, that the notes do not say? (Greetings, manners and feelings are fine.)"], Q).
llm_judged(R, Tx, P) :- llm_judge_msgs(R, Tx, Ms), \+ llm_wrongly(R, Tx), judge(Ms, Y), P is 1 - Y.
llm_wrongly(R, Tx) :- llm_wrong(R, Tx, _).   % (refused already: not judged)

% how much of what is asked the reply tells: the share of his notes' words (of four letters or more,
% but the commonest) it says, of six at most - a faithful answer over a safe and empty one
llm_info_w(W) :- llm_note_word(W), string_length(W, L), L >= 4, \+ llm_common_w(W).
llm_common_w(W) :- member(W, ["that", "this", "with", "from", "have", "they", "them", "their", "there", "then", "than", "what",
    "when", "were", "will", "your", "yours", "into", "only", "some", "very", "just", "been", "here", "where", "which", "about"]).
llm_info_set(S) :- findall(W, llm_info_w(W), L), sort(L, S).
llm_info(R, Tx, C) :- llm_parsed(R, Tx, _, _), llm_info_set(S), length(S, N), N > 0,
    findall(W, (llm_word(R, Tx, W), llm_info_w(W)), L0), sort(L0, L), length(L, H), D is min(6, N), C is min(1, H / D).
llm_info(R, Tx, 0) :- llm_parsed(R, Tx, _, _), \+ llm_info_w(_).

% ---------------------------------------------------------------- the choice
llm_score(R, Tx, S) :- llm_ok(R, Tx), llm_prop(R, Tx, LP), llm_judged(R, Tx, J), llm_info(R, Tx, C), S is exp(LP) * J * (1 + C / 2).
:- table llm_top(max).
llm_top(S) :- llm_score(_, _, S).
llm_chosen(Tx) :- llm_top(S), aggregate_all(min(T), llm_score(_, T, S), Tx).
llm_move(M) :- llm_chosen(Tx), llm_parsed(_, Tx, M, _).
llm_say(S) :- llm_chosen(Tx), llm_parsed(_, Tx, _, S).

% ---------------------------------------------------------------- the reward (for training: bench/talk_train.py)
% what the rules think of a reply, as a number: it passes - the judge's belief that it says only what
% he knows, and up to a half more for how much of it - or each fault costs a fifth (to -1)
llm_reward(R, Tx, V) :- llm_ok(R, Tx), llm_judged(R, Tx, J), llm_info(R, Tx, C), V is J + C / 2.
llm_reward(R, Tx, V) :- llm_parsed(R, Tx, _, _), llm_faulty(R, Tx), aggregate_all(count, llm_fault(R, Tx, _), N), V is max(-1, -0.2 * N).
llm_reward(R, Tx, -1) :- llm_prop(R, Tx, _), \+ llm_parsed(R, Tx, _, _).

% ?- llm_reading(I).
% ?- llm_fits(M).
% ?- llm_prop(R, Tx, LP).
% ?- llm_fault(R, Tx, Why).
% ?- llm_move(M).
