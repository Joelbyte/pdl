% talk_attitude.lp - how a conversation moves a character's attitude to the player, and how the
% attitude colours the character's talk (included by talk_core.lp; every character has it).
%
% The character keeps the attitude, carried from line to line as trust and mood are, for the game
% it belongs to (its seed, chat_seed/1 - another game, a stranger again): att(Seed, Level, H) -
% the level 1 enemy, 2 despises you, 3 slight dislike, 4 neutral (att_start/1, else), 5 likes you,
% 6 friendship, 7 best friend (8 romantic: saved for later), and H from -1 to 1, how smoothly things
% go. Each line says what it did - att_event(Reason,
% Delta), Delta about -0.75 .. +0.15 - and the game's counts the character cares about (att_game/2:
% a game fact, so much for each one more since last counted, gseen/3) - all summed into H, gains counting for less the
% higher the level: past 1 a level up, past -1 a level down, the new level starting a little the
% way it came (0.2 up, -0.3 down). att_shift/3 is the last change of level (the seed, its way, the turn).
% The page draws it, plays it, and at level 1 the game makes the character a foe.
%
%   events   (1) what the character dislikes or likes (att_dislike/2, att_like/2: the character's
%            own rules, by intent, topic or word) and the general ones: an insult, thanks, praise,
%            sympathy, telling of yourself; a purchase (a little), an insulting offer;
%            (2) not being understood, only when it goes on: the third failed line in a row, the
%            same line pushed a third time (the engine is not perfect: one miss costs nothing);
%            (3) his own question - his last line ending in one, not an offer - answered (a
%            statement, a yes or no, telling of yourself) or ignored (a question of your own
%            instead); asks/0 says this line asks one (the page colours it apart);
%            and a line that went well (an answer from knowledge, the memory or the rules) a
%            little, when nothing went badly.
%   colour   the level sets what trust he shows (secrets, prices: att_trust/1), a surcharge when
%            he despises you, the face, the opener (att_opener/3), and at 2 or lower a jab now
%            and then before the answer (att_jab/2).
%
%   insults  counted over the last twelve lines (insulted/1): each one costs more than the last, and
%            is answered by the character's own lines for it (insult_line/3: first, again, last -
%            a warning, anger, the end of patience), Brannoc swearing, Lydia threatening; the
%            memory's own answer to a first insult when it has one
%
%   flattery praise, thanks and sympathy counted over the last ten lines (pleased/2), each kind
%            apart: the first in full, the second half, the third nothing, from the fourth a cost -
%            and the character sees through it (flattery_line/2)
%
% Carried from line to line (the page's program/4 lists, bench/talk_chat.py's CARRY): strain/1
% (failed lines in a row), pline/2 (the player's recent lines, as words), insulted/1 (the turns
% with an insult), pleased/2 (the turns with praise, thanks or sympathy, by kind).

:- dynamic att/3, att_shift/3, gseen/3, chat_seed/1, att_game/2, att_start/1, strain/1, pline/2, insulted/1, pleased/2, flattery_line/2, att_dislike/2, att_like/2, att_opener/3, att_jab/2, insult_line/3, chat_turn/1.

game_seed(S) :- chat_seed(S).
game_seed(0) :- \+ chat_seed(_).
% (for the page: the game and the turn this run was given - its opener is shown only from such a
% run, not from one in an earlier talk or game, which would ask after a quest never told)
seen_at(S, T) :- game_seed(S), chat_turn(T).
att_mine :- game_seed(S), att(S, _, _).
att_now(L, H) :- game_seed(S), att(S, L, H).
att_now(L, 0.0) :- \+ att_mine, att_start(L).
att_now(4, 0.0) :- \+ att_mine, \+ att_start(_).
att_level(L) :- att_now(L, _).
att_top(7).   % (8, romantic: no one reaches it yet)

% ---------------------------------------------------------------- what this line did
att_ev(insult, D) :- felt(insult), insult_n(N), D is -0.45 - 0.1 * min(N, 3).   % (again and again: dearer each time)
att_ev(K, D) :- please_kind(K, V), felt(K), please_n(K, N), please_val(V, N, D).   % (praise, thanks, sympathy: less each time)
att_ev(shared, 0.06) :- felt(tell_self).
att_ev(bought, 0.08) :- moved(sold).
att_ev(bought, 0.08) :- moved(sold_all).
att_ev(lowball, -0.3) :- lowball.
att_ev(answered, 0.1) :- his_question, answered_him.
att_ev(ignored, -0.15) :- his_question, \+ answered_him.
att_ev(strain, -0.12) :- missed, strain_now(S), S >= 2.
att_ev(pushed, -0.15) :- pushed.
att_ev(dislike(N), D) :- att_dislike(N, W), D is 0 - W.
att_ev(like(N), W) :- att_like(N, W).
att_ev(game(K), D) :- att_game(K, W), gfact(K, N), number(N), gseen_n(K, N0), N > N0, D is W * (N - N0).   % (Lydia: fights won)
att_event(R, D) :- att_ev(R, D).
att_event(flow, 0.04) :- flowing, \+ att_sore, \+ spent.   % (a line that went well, and nothing badly - nor flattery)
att_sore :- att_ev(_, D), D < 0.

% an offer to insult him: less than half his lowest price
lowball :- meant(haggle), the_item(X), offer_qty(Q), price_num(N), floor_price(X, F), N * 2 < F * Q.

% (2) a line not understood: puzzled, never heard of it, "I could not say"; in a row, carried
missed :- move(puzzled).
missed :- move(no_idea(_)).
missed :- rule_reply(T), shrug_text(T).
shrug_text(T) :- voice_of(unsure, _, T).
shrug_text(T) :- voice_of(not_known, _, T).
flowing :- moved(kb), \+ missed.
flowing :- moved(mem), \+ missed.
flowing :- moved(answer), \+ missed.
strain_now(S) :- strain(S).
strain_now(0) :- \+ strain(_).
strain1(S1) :- missed, strain_now(S), S1 is S + 1.
strain1(0) :- heard(_), \+ missed.
% the same line again and again (three words or more: "what?" twice is confusion, not pushing)
line_key(K) :- heard(_), findall(I-W, tok(I, W), Ps), length(Ps, N), N >= 3, keysort(Ps, Ss), pairs_values(Ss, Ws),
    atomic_list_concat(Ws, ' ', K).
pushed :- line_key(K), aggregate_all(count, pline(K, _), C), C >= 2.
pline1(K, T) :- pline(K, T), turn_now(Now), T >= Now - 6.
pline1(K, Now) :- line_key(K), turn_now(Now).

% (3) his question, the line before: answered or not
his_question :- turn_now(Now), P is Now - 1, said_text(T, P), sub_string(T, _, 1, 0, "?"), \+ offer(_, _, _).
answered_him :- \+ asked.                       % (a statement: an answer, as far as words can tell)
answered_him :- meant(I), answer_intent(I).
answer_intent(accept). answer_intent(decline). answer_intent(tell_self). answer_intent(thanks).
answer_intent(sympathy). answer_intent(feeling). answer_intent(boast). answer_intent(promise).
% this line asks one (not an offer: "Shall I wrap it?" is trade) - the page colours it
asks :- reply(T), sub_string(T, _, 1, 0, "?"), \+ offer1(_, _, _).

% ---------------------------------------------------------------- how the level colours the talk
att_trust(-2) :- att_level(L), L =< 2.
att_trust(-1) :- att_level(3).
att_trust(0) :- att_level(4).
att_trust(B) :- att_level(L), L >= 5, B is min(3, L - 4).
att_pct(125) :- att_level(L), L =< 2.            % (prices: despised, dearer)
att_pct(100) :- att_level(L), L > 2.
% the opener: at 2 or lower his hostile one before anything; otherwise after a reaction to the game
att_open(O) :- att_level(L), aggregate_all(count, att_opener(L, _, _), C), C > 0, mem_seed(Sd), I is Sd mod C,
    att_opener(L, I, O).
att_open_first(O) :- att_level(L), L =< 2, att_open(O).
% a jab before every other answer, when he despises you
jab_now(J) :- att_level(L), L =< 2, turn_now(N), N mod 2 =:= 1, aggregate_all(count, att_jab(_, _), C), C > 0,
    I is (N // 2) mod C, att_jab(I, J).

% ---------------------------------------------------------------- insults, answered in the character's own way
insult_n(N) :- aggregate_all(count, insulted(_), N).
insulted1(T) :- insulted(T), turn_now(Now), T >= Now - 12.
insulted1(Now) :- felt(insult), turn_now(Now).
insult_stage(first) :- insult_n(0).
insult_stage(again) :- insult_n(1), \+ despising.
despising :- att_level(L), L =< 2.
insult_stage(last) :- insult_n(N), N >= 2.
insult_stage(last) :- att_level(L), L =< 2, insult_n(N), N >= 1.   % (despising you already: no second warning)
rebuke_ok(S) :- felt(insult), \+ trade, insult_stage(S), insult_line(S, _, _).
% a first insult: the memory's own answer to it when it has one; again, or at the end of patience,
% always the character's lines (the memory's would not grow angrier)
cand(1, rebuke(S)) :- rebuke_ok(S), S \== first.
cand(2, rebuke(first)) :- rebuke_ok(first), \+ mem_sure.
rebuke_n(S, N) :- move(rebuke(S)), aggregate_all(count, insult_line(S, _, _), N).
out(rebuke, 0, T) :- move(rebuke(S)), rebuke_n(S, N), turn_now(Tn), mem_seed(Sd), I is (Tn * 5 + Sd) mod N, insult_line(S, I, T0),
    atomic_list_concat([T0], T).

% ---------------------------------------------------------------- flattery: kind words, too many of them
please_kind(praise, 0.1). please_kind(thanks, 0.1). please_kind(sympathy, 0.15).
please_n(K, N) :- please_kind(K, _), aggregate_all(count, pleased(K, _), N).
please_val(V, 0, V) :- please_kind(_, V).
please_val(V, 1, D) :- please_kind(_, V), D is V / 2.
please_val(V, 2, 0.0) :- please_kind(_, V).
please_val(V, N, D) :- please_kind(_, V), please_n(_, N), N >= 3, D is -0.08 - 0.04 * min(N - 3, 3).
pleased1(K, T) :- pleased(K, T), turn_now(Now), T >= Now - 10.
pleased1(K, Now) :- please_kind(K, _), felt(K), turn_now(Now).
spent :- please_kind(K, _), felt(K), please_n(K, N), N >= 2.      % (the third of a kind: worth nothing, nor its answer)
flattering :- please_kind(K, _), felt(K), please_n(K, N), N >= 3.  % (the fourth: he sees through it)
cand(1, flatter) :- flattering, \+ felt(insult), \+ trade, flattery_line(_, _).
out(flatter, 0, T) :- move(flatter), aggregate_all(count, flattery_line(_, _), N), turn_now(Tn), mem_seed(Sd),
    I is (Tn * 3 + Sd) mod N, flattery_line(I, T0), atomic_list_concat([T0], T).

% ---------------------------------------------------------------- the attitude, carried
att_moved :- att_event(_, _).
att_gain(1.0) :- att_level(L), L =< 4.
att_gain(0.8) :- att_level(5).
att_gain(0.6) :- att_level(6).
att_gain(0.45) :- att_level(L), L >= 7.
att_h(H1) :- att_moved, att_now(_, H), att_gain(G), aggregate_all(sum(X), (att_event(_, D), D > 0, X is D * G), P),
    aggregate_all(sum(D2), (att_event(_, D2), D2 < 0), N), H1 is H + P + N.
att_up :- att_h(H1), H1 >= 1, att_level(L), att_top(T), L < T.
att_down :- att_h(H1), H1 =< -1, att_level(L), L > 1.
att1(S, L1, 0.2) :- game_seed(S), att_up, att_level(L), L1 is L + 1.
att1(S, L1, -0.3) :- game_seed(S), att_down, att_level(L), L1 is L - 1.
att1(S, L, H2) :- game_seed(S), att_h(H1), \+ att_up, \+ att_down, att_level(L), H2 is max(-1.0, min(1.0, H1)).
att1(S, L, H) :- game_seed(S), \+ att_moved, att_now(L, H).
att_dir(up) :- att_up.
att_dir(down) :- att_down.
att_shift1(S, D, T) :- game_seed(S), att_shift(S, D, T), \+ att_dir(_).
att_shift1(S, D, Now) :- game_seed(S), att_dir(D), turn_now(Now).
gseen_n(K, N) :- game_seed(S), gseen(S, K, N).
gseen_n(K, 0) :- att_game(K, _), game_seed(S), \+ gseen(S, K, _).
gseen1(S, K, N) :- game_seed(S), att_game(K, _), gfact(K, N).
gseen1(S, K, N) :- game_seed(S), gseen(S, K, N), \+ gfact(K, _).
% (the memory answers an insult only from a group of insults - its id says so, "social_insult_cheat",
% "lt_soc_insult_useless" - else, when the character has insult lines of its own, it gives way)
mem_off_topic :- felt(insult), insult_line(first, _, _), mem_top(G), \+ sub_atom(G, _, _, _, insult).
