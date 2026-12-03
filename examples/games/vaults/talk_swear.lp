% talk_swear.lp - oaths put into a character's replies: where one fits, how often, how mean.
% Any character may use it: its own lexicon file (Brannoc's: brannoc_swear.lp) includes this one
% and gives the words, swear/6, and the two dials. Without a lexicon nothing changes (talk_core.lp's
% reply/1 passes the plain reply through: swears/0 is false).
%
%   lexicon  swear(Id, Text, Kind, Level, Direct, Note): Kind excl (leads: "Zounds! ..."), oath
%            (leads, or closes a statement: "..., confound it."), person (said to the player: "you
%            jackanapes"; "my hearty" as it stands), person_adj ("you SCURVY knave"), thing (before a
%            noun: "the BLASTED kobolds"); Level 0 warm, good-humoured .. 3 mean; Direct yes: aimed at
%            the listener ("rot you": only when cross); Note: source or period.
%            swear_excluded(Id, Why): authentic, never said. An entry with a word that names one of
%            the character's topics or wares (lex/2: topic, item) is left out too - the page would
%            mark it, the talk would take it for a mention.
%
%   the two dials (the character's lexicon file sets them; these are the defaults)
%            swear_density(P)  per cent of replies that get an oath at the neutral attitude (4)
%            swear_insult(I)   the meanest level (0-3) said at the neutral attitude
%   the attitude moves them (att_level/1, talk_attitude.lp): swear_level_density(Level, Pct) scales
%   the density (cross: more), swear_level_shift(Level, S) moves the ceiling (cross: meaner, glad:
%   warmer); cross, the floor rises with it (no terms of affection to an enemy); glad, the oaths
%   aimed at the listener are left out. A character may give its own table rows.
%
%   places   lead     before the reply: "Zounds! ...", or "Egad, the ..." when the first word may go small;
%                     never before an answer (an answer/1 move, a reply opening yes, no, that's ...)
%            trail    closing the last sentence, a statement: "..., hang it."
%            friend   ", friend" said to the player becomes the term: "Not for sale, you jackanapes."
%            voc      after the last sentence (more likely when it speaks to the player: you, your,
%                     an imperative): "Mind the stairs, you old rogue."
%            intens   before a noun of the character's (swear_noun/1) after the, those ...: "the blasted kobolds"
%            Never inside a number or a price (a trade move gets a lead only; trail and voc not after
%            a sentence with a digit), a name (only lower-case nouns), a quotation (no inner place
%            when the reply quotes), a list of wares (trade moves). A reply that already swears (a
%            move of swear_quiet/1 - rebuke, flatter - or an oath of the lexicon or a swear_marker/1
%            word in it) gets none, nor one with a sombre word of the character's (swear_hush/1).
%   chance   deterministic per line: the game's seed and the turn (mem_seed/1, turn_now/1), each
%            decision its own low-discrepancy sequence (no clumps); the oath picked strides through
%            its pool, and none said in the last ten turns is said again (swore/2, carried by the page
%            - vaults.view's carry list - as the rest of the talk's state).
:- dynamic swear/6, swear_excluded/2, swear_density/1, swear_insult/1, swear_noun/1, swear_marker/1,
    swear_level_density/2, swear_level_shift/2, swear_quiet/1, swear_hush/1, swore/2.

swears :- swear(_, _, _, _, _, _).

% ---------------------------------------------------------------- the dials, moved by the attitude
sw_base_density(D) :- swear_density(D).
sw_base_density(25) :- \+ swear_density(_).
sw_base_insult(I) :- swear_insult(I).
sw_base_insult(1) :- \+ swear_insult(_).
% (the defaults of the attitude's tables: level - per cent of the density, shift of the ceiling)
sw_level_density0(1, 200). sw_level_density0(2, 160). sw_level_density0(3, 130). sw_level_density0(4, 100).
sw_level_density0(5, 100). sw_level_density0(6, 110). sw_level_density0(7, 120). sw_level_density0(8, 120).
sw_level_shift0(1, 2). sw_level_shift0(2, 2). sw_level_shift0(3, 1). sw_level_shift0(4, 0).
sw_level_shift0(5, -1). sw_level_shift0(6, -1). sw_level_shift0(7, -2). sw_level_shift0(8, -2).
% (per level, computed once: the talk's attitude only picks a row)
sw_lvl(L) :- sw_level_density0(L, _).
sw_pct_at(L, P) :- sw_lvl(L), swear_level_density(L, P).
sw_pct_at(L, P) :- sw_lvl(L), \+ swear_level_density(L, _), sw_level_density0(L, P).
sw_shift_at(L, S) :- sw_lvl(L), swear_level_shift(L, S).
sw_shift_at(L, S) :- sw_lvl(L), \+ swear_level_shift(L, _), sw_level_shift0(L, S).
sw_hi_at(L, H) :- sw_base_insult(B), sw_shift_at(L, S), H0 is B + S, H is max(0, min(3, H0)).
sw_lo_at(L, Lo) :- sw_hi_at(L, H), L =< 3, Lo is max(0, H - 1).   % (cross: no warm words)
sw_lo_at(L, 0) :- sw_lvl(L), L > 3.
sw_density(D) :- sw_base_density(B), att_level(L), sw_pct_at(L, P), D0 is B * P // 100, D is min(95, D0).
sw_hi(H) :- att_level(L), sw_hi_at(L, H).
sw_lo(Lo) :- att_level(L), sw_lo_at(L, Lo).
sw_cross :- att_level(L), L =< 3.

% ---------------------------------------------------------------- the reply, read (by its words: no text search)
sw_text(T) :- plain_reply(T).
sw_len(N) :- sw_text(T), string_length(T, N).
% its words as written (cut at spaces: joined again by one space, so a word's place is its offset) and as
% looked up (small, the stops at its edges taken off)
sw_ws(Ws) :- sw_text(T), split_string(T, " ", "", Ws).
sw_w(I, R) :- sw_ws(Ws), nth1(I, Ws, R).
sw_core(I, C) :- sw_w(I, R), R \== "", split_string(R, "", ".,!?;:\"()", Cs), nth1(1, Cs, C), C \== "".
sw_wl(I, A) :- sw_core(I, C), string_lower(C, L), atom_string(A, L).
sw_small(I) :- sw_core(I, C), string_lower(C, L), L = C.   % (written small: not a name)
sw_nw(N) :- sw_ws(Ws), length(Ws, N).
sw_quiet_move(rebuke). sw_quiet_move(flatter).
sw_quiet :- move(M), functor(M, F, _), sw_quiet_move(F).
sw_quiet :- move(M), functor(M, F, _), swear_quiet(F).
sw_quiet :- sw_wl(_, A), swear_hush(A).   % (a sombre word of the character's: his dead brother - no oath)
% (already swearing: an oath of the lexicon or a word the character marks - its first one, two or three
% words, looked up word by word)
sw_has_oath :- sw_wl(_, A), sw_mark(A, '', '').
sw_has_oath :- sw_wl(I, A), J is I + 1, sw_wl(J, B), sw_mark(A, B, '').
sw_has_oath :- sw_wl(I, A), J is I + 1, sw_wl(J, B), K is I + 2, sw_wl(K, C), sw_mark(A, B, C).
sw_mark_ws(Ws) :- sw_mark_text(X), string_lower(X, XL), split_string(XL, " ", ",.!", Ws).
sw_mark(A, '', '') :- sw_mark_ws(Ws), length(Ws, 1), nth1(1, Ws, S), atom_string(A, S).
sw_mark(A, B, '') :- sw_mark_ws(Ws), length(Ws, 2), nth1(1, Ws, S), nth1(2, Ws, S2), atom_string(A, S), atom_string(B, S2).
sw_mark(A, B, C) :- sw_mark_ws(Ws), length(Ws, N), N >= 3, nth1(1, Ws, S), nth1(2, Ws, S2), nth1(3, Ws, S3), atom_string(A, S),
    atom_string(B, S2), atom_string(C, S3).
sw_mark_kind(excl). sw_mark_kind(oath).
sw_trade :- move(M), functor(M, F, _), sw_trade_move(F).
sw_trade_move(quote). sw_trade_move(sold). sw_trade_move(short). sw_trade_move(agree). sw_trade_move(counter).
sw_trade_move(last_word). sw_trade_move(explain). sw_trade_move(wares). sw_trade_move(basket). sw_trade_move(add_on).
sw_trade_move(sold_all). sw_trade_move(short_all). sw_trade_move(bundle_price). sw_trade_move(afford).
sw_trade_move(cannot_afford). sw_trade_move(patch_up). sw_trade_move(purse_left). sw_trade_move(no_stock).
sw_trade_move(refuse_more). sw_trade_move(confirm). sw_trade_move(not_for_sale). sw_trade_move(recall_fact).
sw_trade_move(noted). sw_trade_move(recall_name). sw_trade_move(clarify). sw_trade_move(let_go).
sw_quote :- sw_text(T), split_string(T, "\"", "", Xs), length(Xs, K), K > 1.
% the sentences (cut at . ? !), the last one, its first word
sw_piece(I, P) :- sw_text(T), split_string(T, ".?!", " ", Ps), nth1(I, Ps, P), P \== "".
sw_last(P) :- aggregate_all(max(I), sw_piece(I, _), M), sw_piece(M, P).
sw_last_digit :- sw_last(P), split_string(P, "0123456789", "", Xs), length(Xs, K), K > 1.
sw_last_ws(Ws) :- sw_last(P), string_lower(P, PL), split_string(PL, " ", ",;:\"()", Ws).
sw_last_words(N) :- sw_last_ws(Ws), length(Ws, N).
% (the text cut in two by string_concat - a split per place, never every substring: sub_string with only
% the text bound would list them all)
sw_cut(B, E) :- sw_text(T), string_concat(B, E, T), string_length(E, 1).
sw_end(C) :- sw_cut(_, C).
sw_body(B) :- sw_cut(B, _).
sw_ellipsis :- sw_text(T), string_concat(_, E, T), E = "...".
sw_last_first_w(A) :- sw_last_ws(Ws), nth1(1, Ws, S), atom_string(A, S).
sw_last_last_w(A) :- sw_last_ws(Ws), length(Ws, N), nth1(N, Ws, S), atom_string(A, S).
sw_last_has(W) :- sw_last_ws(Ws), member(S, Ws), atom_string(W, S).
% (said to the player: you, your ...; or an imperative)
sw_addressed :- sw_last_has(W), sw_you_w(W).
sw_addressed :- sw_last_first_w(W), sw_imp_w(W).
sw_you_w(you). sw_you_w(your). sw_you_w('you\'re'). sw_you_w('you\'ll'). sw_you_w('you\'ve'). sw_you_w('you\'d'). sw_you_w(yours).
sw_imp_w(mind). sw_imp_w(go). sw_imp_w(come). sw_imp_w(ask). sw_imp_w(sit). sw_imp_w(keep). sw_imp_w(buy).
sw_imp_w(look). sw_imp_w(say). sw_imp_w(drink). sw_imp_w(pay). sw_imp_w(take). sw_imp_w(get). sw_imp_w(strike).
sw_imp_w(rest). sw_imp_w(bring). sw_imp_w(tell). sw_imp_w(use). sw_imp_w(watch). sw_imp_w(leave). sw_imp_w(stay).
sw_imp_w(wait). sw_imp_w(listen). sw_imp_w('don\'t'). sw_imp_w(never). sw_imp_w(try). sw_imp_w(hold). sw_imp_w(run).
sw_imp_w(give). sw_imp_w(put). sw_imp_w(pick). sw_imp_w(think). sw_imp_w(remember). sw_imp_w(trust). sw_imp_w(fight).
sw_imp_w(spend). sw_imp_w(shake). sw_imp_w(make). sw_imp_w(be). sw_imp_w(do). sw_imp_w(help). sw_imp_w(stop).
sw_imp_w(move). sw_imp_w(fetch). sw_imp_w(out). sw_imp_w(off). sw_imp_w(enough). sw_imp_w(hush).
% (a first word that may go small after "Egad, ...": no name is in this list)
sw_lc_w(the). sw_lc_w(a). sw_lc_w(an). sw_lc_w(it). sw_lc_w(that). sw_lc_w(there). sw_lc_w(they). sw_lc_w(you).
sw_lc_w(we). sw_lc_w(he). sw_lc_w(she). sw_lc_w(this). sw_lc_w(these). sw_lc_w(those). sw_lc_w(no). sw_lc_w(yes).
sw_lc_w(aye). sw_lc_w(nothing). sw_lc_w(not). sw_lc_w(every). sw_lc_w(some). sw_lc_w(what). sw_lc_w(why).
sw_lc_w(how). sw_lc_w(now). sw_lc_w(well). sw_lc_w(then). sw_lc_w(so). sw_lc_w(and). sw_lc_w(but). sw_lc_w(all).
sw_lc_w('that\'s'). sw_lc_w('it\'s'). sw_lc_w('there\'s'). sw_lc_w('they\'re'). sw_lc_w('you\'re'). sw_lc_w(nobody). sw_lc_w(one).
sw_i_w(i). sw_i_w('i\'m'). sw_i_w('i\'ll'). sw_i_w('i\'ve'). sw_i_w('i\'d').
sw_det(the). sw_det(those). sw_det(these). sw_det(that). sw_det(this).

% ---------------------------------------------------------------- where an oath fits
sw_site(lead) :- sw_text(T), \+ sub_string(T, 0, 1, _, "\""), \+ sw_no_lead.
% (an answer leads with the answer: "That's right, botheration." - never "Botheration, that's right.")
sw_no_lead :- move(M), functor(M, F, _), sw_answer_move(F).
sw_no_lead :- sw_wl(1, A), sw_yesno_w(A).
sw_answer_move(answer).
sw_yesno_w(yes). sw_yesno_w(no). sw_yesno_w(aye). sw_yesno_w(nay). sw_yesno_w(yea). sw_yesno_w(nope). sw_yesno_w(right).
sw_yesno_w('that\'s'). sw_yesno_w(true). sw_yesno_w(not). sw_yesno_w(never).
sw_site(trail) :- \+ sw_trade, \+ sw_quote, sw_end("."), \+ sw_ellipsis, \+ sw_last_digit, sw_last_words(N), N >= 2.
sw_site(friend) :- sw_friend_at(_).
sw_site(voc) :- \+ sw_trade, \+ sw_quote, \+ sw_friend_at(_), sw_end(C), sw_voc_end(C), \+ sw_last_digit, \+ sw_ends_address,
    sw_last_words(N), N >= 2.
sw_site(intens) :- \+ sw_trade, \+ sw_quote, sw_intens_at(_).
sw_voc_end("."). sw_voc_end("?"). sw_voc_end("!").
% (", friend" and a stop: the player addressed - the word's place I)
sw_friend_at(I) :- sw_w(I, R), sw_friend_raw(R), H is I - 1, sw_w(H, P), string_length(P, L), B is L - 1, B >= 0,
    sub_string(P, B, 1, _, ",").
sw_friend_raw("friend."). sw_friend_raw("friend?"). sw_friend_raw("friend!").
sw_friend_first(I) :- aggregate_all(min(J), sw_friend_at(J), I), sw_friend_at(I).
% (the last sentence already ends on an address: "..., friend." - not twice)
sw_ends_address :- sw_last_last_w(A), sw_address_w(A).
sw_address_w(friend). sw_address_w(lad). sw_address_w(stranger).
% (the earliest noun of the character's, small, after a determiner: "the kobolds" - its place I)
sw_intens_hit(I) :- sw_wl(I, W), swear_noun(W), sw_small(I), H is I - 1, sw_wl(H, D), sw_det(D), sw_core(H, C), sw_w(H, R), C = R.   % (no stop between the two words)
sw_intens_at(I) :- aggregate_all(min(J), sw_intens_hit(J), I), sw_intens_hit(I).
% (a word's offset in the reply: the words before it, each with its space)
sw_at(I) :- sw_choice(intens), sw_intens_at(I).
sw_at(I) :- sw_choice(friend), sw_friend_first(I).
% (the reply cut before word I: the words before it and the words from it, each joined again)
sw_split(I, Pre, Post) :- sw_at(I), sw_ws(Ws), append(A, B, Ws), length(A, K), K =:= I - 1, atomic_list_concat(A, " ", Pre),
    atomic_list_concat(B, " ", Post).

% ---------------------------------------------------------------- what may be said there
sw_clash(Id) :- swear(Id, X, _, _, _, _), string_lower(X, XL), split_string(XL, " ", ",.!'", Ws), member(S, Ws), atom_string(A, S),
    sw_clash_w(A).
sw_clash_w(A) :- lex(A, topic(_)).
sw_clash_w(A) :- lex(A, item(_)).
% (the pools per level and place, computed once; a turn reads its level's row)
sw_fit(Id) :- swear(Id, _, _, _, _, _), \+ swear_excluded(Id, _), \+ sw_clash(Id).
sw_ok_at(L, Id) :- sw_fit(Id), swear(Id, _, _, Lv, _, _), sw_lo_at(L, Lo), sw_hi_at(L, Hi), Lv >= Lo, Lv =< Hi.
sw_aim_at(L, no) :- sw_lvl(L).
sw_aim_at(L, yes) :- sw_lvl(L), L =< 3.   % (aimed at the player: only when cross)
sw_pool_at(L, lead, Id) :- sw_ok_at(L, Id), swear(Id, _, K, _, D, _), sw_lead_kind(K), sw_aim_at(L, D).
sw_pool_at(L, trail, Id) :- sw_ok_at(L, Id), swear(Id, _, oath, _, no, _).
sw_pool_at(L, trail_aim, Id) :- sw_ok_at(L, Id), swear(Id, _, oath, _, yes, _), L =< 3.
sw_pool_at(L, friend, Id) :- sw_ok_at(L, Id), swear(Id, _, person, _, yes, _).
sw_pool_at(L, voc, Id) :- sw_ok_at(L, Id), swear(Id, _, person, _, yes, _).
sw_pool_at(L, adj, Id) :- sw_ok_at(L, Id), swear(Id, _, person_adj, _, yes, _).
sw_pool_at(L, intens, Id) :- sw_ok_at(L, Id), swear(Id, _, thing, _, _, _).
sw_pool_n_at(L, S, N) :- sw_lvl(L), sw_place(S), aggregate_all(count, sw_pool_at(L, S, _), N).
sw_place(lead). sw_place(trail). sw_place(trail_aim). sw_place(friend). sw_place(voc). sw_place(adj). sw_place(intens).
sw_lead_kind(excl). sw_lead_kind(oath).
% (this turn: "..., rot you." only after words to the player)
% (each pool also by the entry's level: the top of the window is said more often - 60 per cent - than
% the rest, else the many warm words would drown the few mean ones)
sw_list_at(L, S, Lv, Ids) :- sw_lvl(L), sw_place(S), sw_lv(Lv), findall(Id, sw_pool_lv(L, S, Lv, Id), Ids0), msort(Ids0, Ids).
sw_pool_lv(L, S, Lv, Id) :- sw_pool_at(L, S, Id), swear(Id, _, _, Lv, _, _).
sw_lv(0). sw_lv(1). sw_lv(2). sw_lv(3).
sw_want(Lv) :- sw_hi(Lv), sw_roll(lvl, R), R < 60.
sw_want(Lv) :- sw_hi(H), sw_lo(Lo), sw_roll(lvl, R), R >= 60, Lv is max(Lo, H - 1).
sw_ids_lv(S, Ids) :- sw_need(S), S \== trail, att_level(L), sw_want(Lv), sw_list_at(L, S, Lv, Ids).
sw_ids_lv(trail, Ids) :- sw_need(trail), \+ sw_addressed, att_level(L), sw_want(Lv), sw_list_at(L, trail, Lv, Ids).
sw_ids_lv(trail, Ids) :- sw_need(trail), sw_addressed, att_level(L), sw_want(Lv), sw_list_at(L, trail, Lv, A),
    sw_list_at(L, trail_aim, Lv, B), append(A, B, Ids).
sw_has_lv(S) :- sw_ids_lv(S, Ids), Ids \== [].
sw_ids(S, Ids) :- sw_ids_lv(S, Ids), Ids \== [].
% (none at that level: any of the window)
sw_ids(S, Ids) :- sw_need(S), \+ sw_has_lv(S), S \== trail, att_level(L), sw_list_any(L, S, Ids).
sw_ids(trail, Ids) :- sw_need(trail), \+ sw_has_lv(trail), \+ sw_addressed, att_level(L), sw_list_any(L, trail, Ids).
sw_ids(trail, Ids) :- sw_need(trail), \+ sw_has_lv(trail), sw_addressed, att_level(L), sw_list_any(L, trail, A),
    sw_list_any(L, trail_aim, B), append(A, B, Ids).
sw_list_any(L, S, Ids) :- sw_lvl(L), sw_place(S), findall(Id, sw_pool_at(L, S, Id), Ids0), msort(Ids0, Ids).
sw_pool_n(S, N) :- sw_site(S), att_level(L), sw_pool_n_at(L, S, N).

% ---------------------------------------------------------------- the chances (deterministic: seed and turn)
% each decision its own step (a fraction of 10007, an irrational's) - evenly spread, no clumps
sw_step(fire, 6185, 1009). sw_step(site, 4145, 2003). sw_step(lvl, 8284, 6007). sw_step(adj, 7321, 3001). sw_step(two, 2361, 4001). sw_step(comma, 5772, 5003).
sw_roll(K, R) :- sw_step(K, A, B), mem_seed(Sd), turn_now(Tn), X is (Tn * A + Sd * B + 17) mod 10007, R is X * 100 // 10007.
% the weight of each place, by the attitude: cross, aimed at you; glad, warm words and exclamations
sw_band(cross) :- att_level(L), L =< 2.
sw_band(sour) :- att_level(3).
sw_band(even) :- att_level(4).
sw_band(warm) :- att_level(L), L >= 5.
% (voc: after any statement; twice as likely after one that speaks to the player - you, your, an imperative)
sw_weight(cross, lead, 2). sw_weight(cross, trail, 3). sw_weight(cross, friend, 6). sw_weight(cross, voc, 3). sw_weight(cross, intens, 2).
sw_weight(sour, lead, 2). sw_weight(sour, trail, 2). sw_weight(sour, friend, 4). sw_weight(sour, voc, 2). sw_weight(sour, intens, 2).
sw_weight(even, lead, 3). sw_weight(even, trail, 2). sw_weight(even, friend, 2). sw_weight(even, voc, 1). sw_weight(even, intens, 3).
sw_weight(warm, lead, 3). sw_weight(warm, trail, 2). sw_weight(warm, friend, 4). sw_weight(warm, voc, 2). sw_weight(warm, intens, 1).
sw_wt(S, W) :- sw_band(Bd), sw_weight(Bd, S, W), S \== voc.
sw_wt(voc, W) :- sw_band(Bd), sw_weight(Bd, voc, W), \+ sw_addressed.
sw_wt(voc, W) :- sw_band(Bd), sw_weight(Bd, voc, W0), sw_addressed, W is 2 * W0.
sw_slot(S, I) :- sw_pool_n(S, N), N > 0, sw_wt(S, W), between(1, W, I).
sw_fire :- swears, sw_text(_), \+ sw_quiet, \+ sw_has_oath, sw_density(D), D > 0, sw_roll(fire, R), R < D.
sw_choice(S) :- sw_fire, findall(S0-I, sw_slot(S0, I), L0), msort(L0, L), length(L, N), N > 0, sw_roll(site, R), J is R * N // 100,
    nth0(J, L, S-_).
% a second oath, leading, when the density runs high (cross): what passes 60 per cent
sw_fire2 :- sw_choice(S), S \== lead, sw_pool_n(lead, N), N > 0, sw_density(D), D > 60, sw_roll(two, R), R < D - 60.
sw_need(S) :- sw_choice(S).
sw_need(lead) :- sw_fire2.
sw_need(adj) :- sw_choice(S), sw_voc_site(S), sw_roll(adj, R), R < 50.
sw_voc_site(friend). sw_voc_site(voc).
% the oath picked: its place in the pool (made once, in id order) - the game's seed a start, each turn a
% stride on (37, or 41 when 37 divides the pool: never back to the same one next turn)
sw_cand(S, K, Id) :- sw_ids(S, Ids), length(Ids, N), N > 0, turn_now(Tn), mem_seed(Sd), P is 37 + 4 * (1 - min(1, N mod 37)),
    between(0, 8, K), J is (Sd * 7 + Tn * P + K) mod N, nth0(J, Ids, Id), \+ sw_lately(Id).
sw_pick(S, Id) :- sw_need(S), aggregate_all(min(K), sw_cand(S, K, _), K0), sw_cand(S, K0, Id).
% (what was said lately: swore/2, carried by the page - none of it again within ten turns)
sw_lately(Id) :- swore(Id, T), turn_now(Now), T >= Now - 10.
swore1(Id, T) :- swore(Id, T), turn_now(Now), T >= Now - 10.
swore1(Id, Now) :- sworn(_, Id), turn_now(Now).
sw_word(S, X) :- sw_pick(S, Id), swear(Id, X, _, _, _, _).
% (capitalised, an apostrophe skipped: "'sblood" - "'Sblood")
sw_cap(S, C) :- sw_word(S, X), \+ sub_string(X, 0, 1, _, "'"), string_concat(F, R, X), string_length(F, 1), string_upper(F, FU),
    atomic_list_concat([FU, R], C).
sw_cap(S, C) :- sw_word(S, X), sub_string(X, 0, 1, _, "'"), string_concat(F0, R, X), string_length(F0, 2), string_concat("'", F, F0),
    string_upper(F, FU),
    atomic_list_concat(["'", FU, R], C).
% the vocative: "my hearty" as it is, else "you [adjective] noun"
sw_voc(V) :- sw_word(S, X), sw_voc_site(S), sub_string(X, 0, 3, _, "my "), V = X.
% (an adjective only before a one-word noun: "you scurvy knave", not "you sly jolly dog")
sw_voc(V) :- sw_adj_used, sw_word(S, X), sw_voc_site(S), sw_word(adj, A), atomic_list_concat(["you ", A, " ", X], V).
sw_voc(V) :- sw_word(S, X), sw_voc_site(S), \+ sub_string(X, 0, 3, _, "my "), \+ sw_adj_used, atomic_list_concat(["you ", X], V).
sw_adj_used :- sw_need(adj), sw_word(S, X), sw_voc_site(S), \+ sub_string(X, _, 1, _, " ").

% ---------------------------------------------------------------- the reply with its oath
sw_once(T) :- sw_choice(lead), sw_text(T0), sw_led_a(T0, T).
sw_once(T) :- sw_choice(trail), sw_body(B), sw_word(trail, X), atomic_list_concat([B, ", ", X, "."], T).
sw_once(T) :- sw_choice(voc), sw_body(B), sw_end(C), sw_voc(V), atomic_list_concat([B, ", ", V, C], T).
sw_once(T) :- sw_choice(friend), sw_friend_first(I), sw_split(I, Pre, Rest), sw_voc(V), string_concat("friend", Post, Rest),
    atomic_list_concat([Pre, " ", V, Post], T).
sw_once(T) :- sw_choice(intens), sw_intens_at(I), sw_split(I, Pre, Post), sw_word(intens, X), atomic_list_concat([Pre, " ", X, " ", Post], T).
% (leading: the reply (a), or the reply with its first oath (b) - two names, one stratum each)
sw_src_a(T) :- sw_choice(lead), sw_text(T).
sw_src_b(T) :- sw_fire2, sw_once(T).
sw_led_a(T0, T) :- sw_src_a(T0), sw_cap(lead, C), sw_comma_a(T0), string_concat(F, R, T0), string_length(F, 1), string_lower(F, FL),
    atomic_list_concat([C, ", ", FL, R], T).
sw_led_a(T0, T) :- sw_src_a(T0), sw_cap(lead, C), sw_i_a(T0), atomic_list_concat([C, ", ", T0], T).
sw_led_a(T0, T) :- sw_src_a(T0), sw_cap(lead, C), \+ sw_comma_a(T0), \+ sw_i_a(T0), atomic_list_concat([C, "! ", T0], T).
sw_first_a(T0, A) :- sw_src_a(T0), split_string(T0, " ", ".,!?;:", Ws), nth1(1, Ws, F), string_lower(F, FL), atom_string(A, FL).
sw_comma_a(T0) :- sw_first_a(T0, A), sw_lc_w(A), sw_roll(comma, R), R < 50.
sw_i_a(T0) :- sw_first_a(T0, A), sw_i_w(A), sw_roll(comma, R), R < 50.
sw_led_b(T0, T) :- sw_src_b(T0), sw_cap(lead, C), sw_comma_b(T0), string_concat(F, R, T0), string_length(F, 1), string_lower(F, FL),
    atomic_list_concat([C, ", ", FL, R], T).
sw_led_b(T0, T) :- sw_src_b(T0), sw_cap(lead, C), sw_i_b(T0), atomic_list_concat([C, ", ", T0], T).
sw_led_b(T0, T) :- sw_src_b(T0), sw_cap(lead, C), \+ sw_comma_b(T0), \+ sw_i_b(T0), atomic_list_concat([C, "! ", T0], T).
sw_first_b(T0, A) :- sw_src_b(T0), split_string(T0, " ", ".,!?;:", Ws), nth1(1, Ws, F), string_lower(F, FL), atom_string(A, FL).
sw_comma_b(T0) :- sw_first_b(T0, A), sw_lc_w(A), sw_roll(comma, R), R < 50.
sw_i_b(T0) :- sw_first_b(T0, A), sw_i_w(A), sw_roll(comma, R), R < 50.

swear_out(T0, T) :- plain_reply(T0), swears, \+ sw_once(_), T = T0.
swear_out(T0, T) :- plain_reply(T0), sw_once(T), \+ sw_fire2.
swear_out(T0, T) :- plain_reply(T0), sw_fire2, sw_once(T1), sw_led_b(T1, T).
% what was put in, for the tests and the stress tools: the place and the entry
sworn(S, Id) :- sw_choice(S), sw_pick(S, Id).
sworn(lead, Id) :- sw_fire2, sw_pick(lead, Id).
sworn(adj, Id) :- sw_adj_used, sw_pick(adj, Id).
