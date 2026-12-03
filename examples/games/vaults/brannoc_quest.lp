% brannoc_quest.lp - Brannoc's two quests, and his life down here, as rules (included by brannoc.lp).
%
% QUEST 1, the kobolds. A kobold gang (three or four of them, their chief the biggest, on level 1) stole one of
% his things before the hero came; the game rolls which (gfact(stolen, I): copper_coil, cask_tap,
% tally_book, shop_bell, pewter_measure). His opener grumbles about the kobolds, with an oath, and
% hints at work; asked (what happened, can I help, any work ...) he tells the theft. Asked for a
% reward he complains about the world, then names a dead delver's gear by your class: a knight the
% plate (corwin_plate), a wizard the page with Summon (summon), a barbarian the throwing spear
% (corwin_spear). No haggling: "you'll take what I give you". Coming back, his opener asks whether
% you found it; "yes / here it is" with the thing in the pack hands it over (the game grants the
% gear; his attitude rises one level); without it in the pack, he calls the lie. Found before he
% ever asked: a pleasant surprise, the gear all the same.
%
% QUEST 2, Corwin. Once the kobold quest is done and he likes you (attitude 5 or more), pressing
% him about his brother - or asking whether he needs help with anything more - he asks you to
% bring Corwin's body home from the fifth level (the room before the Ember's Hall, where the
% warden keeps it), to bury him properly. Asked for a reward, or haggled with, he is angrier than
% the first time and offers fifty gold, flat - and then no friendship for it. Brought home for
% nothing, the body lifts his attitude two levels (one on the line, one on the next).
%
% THE BACK ROOM. Both quests done, his brother home for nothing, his attitude at the top (7) and a
% talk or two since (H 0.3): he opens up - the gear was Corwin's; two brothers, twenty years of
% stairs - and says he will now show his special wares: armour_up (a smith's work on your armour,
% twice at most), blade_fine (a master's edge, twice at most), strong_potion (a strong healing
% draught). Before that he refuses them. Food (the game's ten foods) is sold from the start.
%
% HIS LIFE DOWN HERE (asked in many ways): the only way out of the vaults is said to be on the
% fifth level; he makes his living off the fresh adventurers who keep coming; he will not say where
% the meat comes from (rats: hinted, never admitted); he makes his drinks himself, from fruit of
% the forest down deep and the water that leaks in from outside; he is content where he is.
%
% The game and the talk (vaults.view, vaults.lp - the quest agent's side):
%   in   gfact(stolen, I)              the thing the gang stole, always given
%        gfact(q_kobolds, S)           untold | told | done - what the game has acted on
%        gfact(q_kobolds_gift, R)      the gear granted for quest 1
%        gfact(has, I)                 the hero carries I (the stolen thing, corwin_remains)
%        gfact(gang, slain)            the gang's chief is dead
%        gfact(q_corwin, S)            untold | told | done
%        gfact(q_corwin_reward, N)     fifty agreed for his brother; q_corwin_paid(N): paid on handing
%        gfact(goods_armour_up, N), gfact(goods_blade_fine, N): bought so far (the caps)
%        pc/5                          the class (knight, wizard, barbarian)
%   out  quest_move(kobolds, told)     he told of the theft (the gang turns quest-coloured)
%        quest_move(kobolds, handed)   the thing handed over: the game takes it and grants the gear
%        quest_move(corwin, told)      he asked for Corwin's body
%        quest_move(corwin, agreed(50)) a reward asked for: fifty, flat (paid on handing)
%        quest_move(corwin, handed)    the body handed over: the game takes it (and pays, if agreed)
%        quest_move(shop, unlocked)    he opened up: the back room is for sale (the journal says so)
%        deal(X, Q, P)                 a purchase (brannoc.lp's wares: food, the back room)
%   carried bq(Seed, Key, Value)       his side of it (hinted, told, gift said, haggled, bonus, done,
%                                      unlocked), for this game (the seed): vaults.view's carries (bq - bq1)
%
% His moves here are rank 0 (talk_core.lp's cand/2: before anything else he might say), one a
% line (q_best/1: the most urgent). Their words: bt(Kind, Variant, Text) with {slots}; a variant not
% said lately (said/3), picked by the turn and the game's seed.

:- dynamic bq/3.

% ---------------------------------------------------------------- the state
q_seed(S) :- game_seed(S).
bqn(K, V) :- q_seed(S), bq(S, K, V).
q_item(I) :- gfact(stolen, I).
q_on :- q_item(_).
q_has_item :- q_item(I), gfact(has, I).
q_has_body :- gfact(has, corwin_remains).
kq_done :- q_on, gfact(q_kobolds, done).
kq_done :- q_on, bqn(kq_done, yes).
kq_told :- q_on, \+ kq_done, gfact(q_kobolds, told).
kq_told :- q_on, \+ kq_done, bqn(kq_told, yes).
kq_untold :- q_on, \+ kq_done, \+ kq_told.
kq_open :- q_on, \+ kq_done.
c_done :- gfact(q_corwin, done).
c_done :- bqn(c_done, yes).
c_told :- \+ c_done, gfact(q_corwin, told).
c_told :- \+ c_done, bqn(c_told, yes).
c_untold :- \+ c_done, \+ c_told.
% (he asks it of a friend: the kobolds dealt with, and he likes you)
c_open :- kq_done, att_level(L), L >= 5.
q_class(C) :- pc(C, _, _, _, _).
q_class(C) :- \+ pc(_, _, _, _, _), gfact(class, C).
% the reward for quest 1: what he last said, else what the game holds, else fifty
% quest 1's reward is a dead delver's gear by class (Corwin's, he admits later); quest 2's is his
% friendship - or fifty gold, flat, if asked for (and then no friendship)
kq_offered :- bqn(kq_gift_said, yes).
kq_offered :- gfact(q_kobolds_gift, _).
c_haggled :- bqn(c_haggled, yes).
c_haggled :- gfact(q_corwin_reward, _).
c_haggled :- gfact(q_corwin_paid, _).
c_gift(corwin_plate) :- q_class(knight).
c_gift(summon) :- q_class(wizard).
c_gift(corwin_spear) :- q_class(barbarian).

% ---------------------------------------------------------------- the words of a line
% each token without its apostrophes ("what's": whats, "I'll": ill)
bw0(I, W) :- tok(I, W0), atom_string(W0, S0), split_string(S0, "", "'’`", [S1]), split_string(S1, "'’`", "", Ps),
    atomic_list_concat(Ps, '', W).
% (and as said plainly: "u" you, "ur" your, "thy" your, "whence" where)
bw(I, W) :- bw0(I, W0), slang(W0, W).
bw(I, W) :- bw0(I, W), \+ slang(W, _).
slang(u, you). slang(ya, you). slang(ye, you). slang(thee, you). slang(thou, you). slang(ur, your). slang(yer, your). slang(thy, your).
slang(thine, your). slang(r, are). slang(art, are). slang(wat, what). slang(wot, what). slang(whut, what). slang(hw, how). slang(thru, through).
slang(da, the). slang(dat, that). slang(dis, this). slang(wanna, want). slang(cuz, because). slang(coz, because). slang(dost, do).
slang(doth, does). slang(hast, have). slang(whence, where). slang(whither, where). slang(mine, my). slang(prithee, please). slang(plz, please). slang(pls, please).
slang(thx, thanks). slang(ty, thanks). slang(rn, now). slang(bc, because). slang(watcha, what). slang(whatcha, what). slang(ppl, people).
qhit(G) :- qw1(G, A), bw(_, A).
qhit(G) :- qw2(G, A, B), bw(I, A), J is I + 1, bw(J, B).
qhit(G) :- qw3(G, A, B, C), bw(I, A), J is I + 1, bw(J, B), K is I + 2, bw(K, C).
qhit(G) :- qw4(G, A, B, C, D), bw(I, A), J is I + 1, bw(J, B), K is I + 2, bw(K, C), L is I + 3, bw(L, D).
% where in the line (for a claim: a "not" just before it undoes it, one in a later sentence does not)
qhit_at(G, I) :- qw1(G, A), bw(I, A).
qhit_at(G, I) :- qw2(G, A, B), bw(I, A), J is I + 1, bw(J, B).
qhit_at(G, I) :- qw3(G, A, B, C), bw(I, A), J is I + 1, bw(J, B), K is I + 2, bw(K, C).
qhit_at(G, I) :- qw4(G, A, B, C, D), bw(I, A), J is I + 1, bw(J, B), K is I + 2, bw(K, C), L is I + 3, bw(L, D).
neg_before(G, I) :- qhit_at(G, I), bw(J, W), negb(W), J < I, J >= I - 4.
neg_before(G, I) :- qhit_at(G, I), bw(J, W), negb(W), J >= I, J =< I + 1.
negb(not). negb(havent). negb(didnt). negb(dont). negb(cant). negb(couldnt). negb(never). negb(hasnt). negb(wasnt).
negb(nothing). negb(no). negb(nope). negb(nah). negb(wont). negb(aint). negb(failed). negb(nowhere). negb(doesnt). negb(isnt).
claim_ok(G) :- qhit_at(G, I), \+ neg_before(G, I), \+ fut_before(G, I).
fut_before(G, I) :- qhit_at(G, I), bw(J, W), future_w(W), J < I, J >= I - 4.
fut_before(G, I) :- qhit_at(G, I), J is I - 1, bw(J, V), to_v(V), K is J - 1, bw(K, to).
q_nw(N) :- ntoks(N).
q_short :- ntoks(N), N =< 4.
% a sum named: a number said, or one of the tens the lexicon lacks ("sixty", "sixty-five", "60g")
q_num(N) :- said_num(N), N >= 5, \+ q_said_count(N).
q_said_count(N) :- said_num(N), bw(I, W), atom_number(W, N), J is I + 1, bw(J, X), count_noun(X).
q_said_count(N) :- said_num(N), bw(I, W), q_numw(W, N), J is I + 1, bw(J, X), count_noun(X).
q_said_count(N) :- said_num(N), sense(I, num(N)), J is I + 1, bw(J, X), count_noun(X).
q_num(N) :- bw(_, W), q_numw(W, N), \+ q_num_count(W).
q_num(N) :- bw(I, T), q_tens(T, A), A < 100, J is I + 1, bw(J, U), q_unit(U, B), N is A + B.
% (a count, not a sum: "ten kobolds", "two potions")
q_num_count(W) :- bw(I, W), J is I + 1, bw(J, X), count_noun(X).
count_noun(X) :- kob_w(X). count_noun(rats). count_noun(potions). count_noun(torches). count_noun(blades). count_noun(levels).
count_noun(floors). count_noun(times). count_noun(days). count_noun(years). count_noun(men). count_noun(hands). count_noun(of).
count_noun(trips). count_noun(rooms). count_noun(monsters). count_noun(spiders). count_noun(stars).
q_num(N) :- bw(_, W), atom_concat(A, g, W), atom_number(A, N), integer(N).
q_num(N) :- bw(_, W), atom_concat(A, gold, W), atom_number(A, N), integer(N).
q_num(N) :- bw(_, W), atom_concat(A, coins, W), atom_number(A, N), integer(N).
q_numw(W, N) :- q_tens(W, N).
q_numw(W, N) :- q_tens(T, A), q_unit(U, B), atom_concat(T, U, W), N is A + B.
q_tens(twenty, 20). q_tens(thirty, 30). q_tens(forty, 40). q_tens(fourty, 40). q_tens(fifty, 50). q_tens(sixty, 60).
q_tens(seventy, 70). q_tens(eighty, 80). q_tens(ninety, 90). q_tens(hundred, 100).
q_unit(one, 1). q_unit(two, 2). q_unit(three, 3). q_unit(four, 4). q_unit(five, 5). q_unit(six, 6). q_unit(seven, 7).
q_unit(eight, 8). q_unit(nine, 9).
q_sum(N) :- aggregate_all(max(X), q_num(X), N), N > 0.
% a double asked for ("double it", "twice that"): a hundred
q_num(100) :- qhit(double).
qw1(double, double). qw1(double, doubled). qw1(double, twice). qw1(double, triple).

% the last turns: what he said of the quests (said/3 is carried: a move's kind, its variant, its turn)
q_recent(K) :- said(K, _, T), turn_now(N), T >= N - 2.
q_last(K) :- said(K, _, T), turn_now(N), T >= N - 1.
kq_recent :- q_recent(K), kq_kind(K).
c_recent :- q_recent(K), c_kind(K).
kq_kind(q_k_story). kq_kind(q_k_story_again). kq_kind(q_k_where). kq_kind(q_k_reward). kq_kind(q_k_reward_again).
kq_kind(q_k_nohaggle). kq_kind(q_k_accept). kq_kind(q_k_notyet).
kq_kind(q_k_lie). kq_kind(q_k_gang). kq_kind(q_k_paid). kq_kind(q_k_slain_no_item). kq_kind(q_k_see). kq_kind(q_k_early_claim). kq_kind(q_k_spotted). kq_kind(q_k_decline).
c_kind(q_c_story). c_kind(q_c_story_again). c_kind(q_c_reward). c_kind(q_c_reward_again). c_kind(q_c_nohaggle).
c_kind(q_c_accept). c_kind(q_c_notyet). c_kind(q_c_lie). c_kind(q_c_spotted). c_kind(q_c_decline).
% he has just put it to you: will you? (an offer of work or of coin, waiting for yes or no)
kq_put(q_k_story). kq_put(q_k_story_again). kq_put(q_k_reward). kq_put(q_k_reward_again). kq_put(q_k_nohaggle).
kq_put(q_k_see). kq_put(q_k_early_claim).
c_put(q_c_story). c_put(q_c_story_again). c_put(q_c_reward). c_put(q_c_reward_again). c_put(q_c_nohaggle).
kq_pending :- q_last(K), kq_put(K), kq_open.
c_pending :- q_last(K), c_put(K), \+ c_done.
% his last line asked something of another kind (not the quests): a bare yes or no answers that
q_other_q :- turn_now(N), P is N - 1, said_text(T, P), sub_string(T, _, 1, 0, "?"), \+ q_last_any.
q_last_any :- q_last(K), kq_kind(K).
q_last_any :- q_last(K), c_kind(K).

% the line names the stolen thing, or Corwin
kq_named :- q_item(I), bw(_, W), item_w(I, W).
kq_named :- bw(_, W), kob_w(W).
item_w(copper_coil, coil). item_w(copper_coil, coils). item_w(copper_coil, still). item_w(copper_coil, copper).
item_w(cask_tap, tap). item_w(cask_tap, spigot). item_w(cask_tap, spout). item_w(cask_tap, faucet). item_w(cask_tap, cask).
item_w(tally_book, tally). item_w(tally_book, book). item_w(tally_book, ledger). item_w(tally_book, debts).
item_w(shop_bell, bell). item_w(shop_bell, doorbell).
item_w(pewter_measure, measure). item_w(pewter_measure, pewter). item_w(pewter_measure, pint). item_w(pewter_measure, tankard).
item_w(pewter_measure, mug).
kob_w(kobold). kob_w(kobolds). kob_w(gang). kob_w(chief). kob_w(thieves). kob_w(thief). kob_w(kobbolds). kob_w(kobald).
kob_w(kobalds). kob_w(chiefs). kob_w(captain). kob_w(capn). kob_w(scallywags). kob_w(goblins). kob_w(gangs). kob_w(wretches). kob_w(knaves). kob_w(rascals). kob_w(scoundrels). kob_w(brigands). kob_w(chieftain). kob_w(leader). kob_w(boss).
c_named :- bw(_, W), cor_w(W).
c_named :- said_topic(brother).
cor_w(corwin). cor_w(brother). cor_w(kin). cor_w(kinsman). cor_w(family). cor_w(brothers). cor_w(corwins). cor_w(bro). cor_w(sibling).
% (him, his, the body: Corwin only where he is the matter in hand)
c_pron :- bw(_, W), cor_p(W).
cor_p(him). cor_p(his). cor_p(he). cor_p(hes). cor_p(himself). cor_p(lad). cor_p(body). cor_p(remains). cor_p(bones). cor_p(corpse). cor_p(grave). cor_p(burial). cor_p(bury).

% ---------------------------------------------------------------- what the line says
% asked for a reward
qw1(reward, reward). qw1(reward, boon). qw1(reward, guerdon). qw1(reward, prize). qw1(reward, compensation). qw1(reward, rewards). qw1(reward, rewarded). qw1(reward, bounty). qw1(reward, payment).
qw1(reward, compensation). qw1(reward, compensate). qw1(reward, fee). qw1(reward, wage). qw1(reward, wages).
qw1(reward, recompense). qw1(reward, payout). qw1(reward, paid). qw1(reward, payed). qw1(reward, renumeration). qw1(reward, remuneration).
qw2(reward, pay, me). qw2(reward, you, pay). qw2(reward, will, pay). qw2(reward, would, pay). qw2(reward, gonna, pay).
qw3(reward, in, it, for). qw3(reward, whats, in, it). qw3(reward, what, is, in). qw3(reward, worth, my, while). qw2(reward, my, cut). qw2(reward, you, paying). qw2(reward, you, offer). qw2(reward, to, offer). qw2(reward, your, offer). qw3(reward, would, you, give).
qw3(reward, what, you, give). qw3(reward, you, give, me). qw3(reward, give, to, me). qw2(reward, talk, money). qw2(reward, talk, pay).
qw2(reward, the, money). qw1(reward, renegotiate). qw2(reward, job, pay). qw3(reward, does, it, pay). qw2(reward, pay, for). qw1(reward, plunder).
qw1(reward, spoils). qw1(reward, doubloons). qw2(reward, in, return). qw2(reward, youre, paying). qw3(reward, remind, me, what). qw2(reward, paying, me). qw2(reward, the, pay). qw2(reward, the, reward). qw2(reward, what, pay). qw3(reward, for, my, trouble). qw3(reward, for, my, time). qw3(reward, for, my, help). qw3(reward, whats, it, worth). qw3(reward, is, it, worth). qw4(reward, what, do, i, get). qw3(reward, do, i, get). qw3(reward, will, i, get). qw3(reward, would, i, get). qw4(reward, what, would, i, get). qw4(reward, what, will, i, get). qw4(reward, what, can, i, expect). qw4(reward, what, do, i, earn). qw3(reward, get, paid, for). qw3(reward, do, i, earn). qw2(reward, i, earn). qw2(reward, me, paid). qw2(reward, my, share).
qw3(reward, how, much, gold). qw3(reward, how, much, coin). qw3(reward, how, much, money). qw3(reward, how, much, will).
qw3(reward, how, much, would). qw3(reward, how, much, do). qw2(reward, any, gold). qw2(reward, any, coin).
qw2(reward, any, money). qw2(reward, what, reward). qw2(reward, a, reward). qw3(reward, what, does, it). qw2(reward, it, pay).
qw3(reward, get, anything, for). qw2(reward, get, something). qw2(reward, get, anything). qw3(reward, what, about, payment).
q_reward_word :- qhit_at(reward, I), \+ neg_before(reward, I), \+ q_reward_noise, \+ said_item(_).
q_reward_word :- ntoks(N), N =< 2, bw(_, W), reward_single(W).
reward_single(pay). reward_single(reward). reward_single(money). reward_single(gold). reward_single(coin). reward_single(coins).
reward_single(payment). reward_single(paid). reward_single(cash). reward_single(fee). reward_single(bounty). reward_single(price).
q_reward_word :- qhit(howmuch), kq_recent, \+ said_item(_), \+ offer(_, _, _).
qw2(howmuch, how, much). qw3(howmuch, how, many, coins).
q_reward_noise :- qw3n(A, B, C), bw(I, A), J is I + 1, bw(J, B), K is I + 2, bw(K, C).   % ("what do I get for 10 gold": a purchase)
qw3n(i, get, a). qw3n(do, i, need). qw3n(get, out, of). qw3n(i, get, outta). qw3n(i, get, out). qw3n(i, get, back). qw3n(i, get, there).
qw3n(i, get, to). qw3n(i, get, home). qw3n(i, get, down). qw3n(i, get, up). qw3n(i, get, past). qw3n(i, get, in). qw3n(i, get, through).
% (the bare ones need the quest in view: "whats the" alone is nothing)
q_reward_plain :- qhit(reward_plain).
qw1(reward_plain, reward). qw1(reward_plain, rewards). qw1(reward_plain, bounty). qw1(reward_plain, payment). qw1(reward_plain, paid).
qw2(reward_plain, pay, me). qw3(reward_plain, in, it, for). qw3(reward_plain, worth, my, while). qw2(reward_plain, my, cut).
qw2(reward_plain, you, pay). qw3(reward_plain, do, i, get). qw4(reward_plain, what, do, i, get). qw2(reward_plain, will, pay).
% pushing for more
qw1(push, more). qw1(push, higher). qw1(push, raise). qw1(push, double). qw1(push, triple). qw1(push, extra).
qw1(push, sweeten). qw1(push, increase). qw1(push, stingy). qw1(push, cheapskate). qw1(push, miser).
qw1(push, tightwad). qw1(push, measly). qw1(push, paltry). qw1(push, insulting). qw1(push, pathetic). qw1(push, cheap).
qw1(push, twice). qw1(push, haggle). qw1(push, negotiate). qw1(push, lowball). qw1(push, peanuts).
qw2(push, not, enough). qw2(push, isnt, enough). qw2(push, aint, enough). qw2(push, too, cheap). qw2(push, too, stingy). qw2(push, too, little). qw2(push, too, low). qw2(push, come, on). qw2(push, at, least).
qw2(push, up, it). qw2(push, bump, it). qw2(push, little, more). qw2(push, bit, more). qw2(push, only, fifty).
qw2(push, worth, more). qw2(push, i, demand). qw2(push, or, else). qw2(push, no, less). qw2(push, better, offer).
qw2(push, better, deal). qw2(push, better, price). qw2(push, more, money). qw2(push, more, gold). qw2(push, more, coin).
qw2(push, more, coins). qw2(push, pay, more). qw2(push, give, more). qw2(push, want, more). qw2(push, need, more).
qw2(push, deserve, more). qw2(push, want, gold). qw2(push, want, money). qw2(push, want, coin). qw2(push, gold, too). qw2(push, money, too). qw2(push, thats, it). qw3(push, is, that, it). qw2(push, little, low). qw2(push, bit, low). qw2(push, bit, stingy). qw2(push, that, all).
qw2(push, thats, all). qw3(push, is, that, all). qw2(push, only, that).
q_push_noise :- qhit(push_noise).
qw2(push_noise, tell, me). qw2(push_noise, more, about). qw2(push_noise, know, more). qw2(push_noise, learn, more).
qw2(push_noise, more, kobolds). qw2(push_noise, more, info). qw2(push_noise, more, of). qw2(push_noise, say, more). qw2(push_noise, than, enough). qw2(push_noise, is, enough). qw1(push_noise, plenty). qw2(push_noise, more, than).
% asked nicely
qw1(polite, please). qw1(polite, pls). qw1(polite, plz). qw1(polite, could). qw1(polite, would). qw1(polite, perhaps).
qw1(polite, maybe). qw1(polite, kindly). qw1(polite, fair). qw1(polite, reasonable). qw1(polite, sir). qw1(polite, friend).
qw1(polite, respectfully). qw1(polite, couldst). qw1(polite, wouldst). qw1(polite, mayhap). qw1(polite, pray). qw1(polite, beg). qw1(polite, kind). qw1(polite, humbly). qw1(polite, possibly).
qw2(polite, how, about). qw2(polite, what, about). qw2(polite, if, you). qw2(polite, would, you). qw2(polite, is, it).
qw2(polite, i, wonder). qw2(polite, i, hoped). qw2(polite, i, was).
q_polite :- qhit(polite), \+ q_rude.
% rudely
qw1(rude, demand). qw1(rude, greedy). qw1(rude, stingy). qw1(rude, cheapskate). qw1(rude, miser). qw1(rude, tightwad).
qw1(rude, pathetic). qw1(rude, insulting). qw1(rude, joke). qw1(rude, laughable). qw1(rude, ridiculous).
qw2(rude, or, else). qw2(rude, no, less). qw2(rude, give, me). qw2(rude, i, want). qw2(rude, i, demand). qw2(rude, old, man).
q_rude :- qhit(rude).
q_rude :- felt(insult).
% yes, no
qw1(yes, yes). qw1(yes, yeah). qw1(yes, yea). qw1(yes, yep). qw1(yes, yup). qw1(yes, aye). qw1(yes, sure). qw1(yes, ok).
qw1(yes, okay). qw1(yes, deal). qw1(yes, agreed). qw1(yes, fine). qw1(yes, alright). qw1(yes, certainly). qw1(yes, absolutely).
qw1(yes, gladly). qw1(yes, done). qw1(yes, accept). qw1(yes, accepted). qw1(yes, yess). qw1(yes, ya). qw1(yes, k). qw1(yes, indeed). qw2(yes, of, course). qw2(yes, i, shall). qw1(yes, glad). qw2(yes, sounds, good). qw2(yes, sounds, fair). qw2(yes, sounds, fine). qw2(yes, sounds, right). qw1(yes, honoured). qw1(yes, honored). qw1(yes, willing). qw1(yes, happy). qw1(yes, ready). qw1(yes, aye). qw1(yes, agree). qw1(yes, definitely). qw1(yes, consider). qw2(yes, i, will). qw2(yes, ill, do). qw2(yes, i, accept). qw2(yes, you, got). qw2(yes, youre, on). qw2(yes, count, me).
qw2(yes, im, in). qw2(yes, ill, get). qw2(yes, ill, find). qw2(yes, ill, bring). qw2(yes, ill, help). qw2(yes, i, shall). qw2(yes, why, not). qw2(yes, will, do). qw2(yes, leave, it). qw2(yes, on, it). qw2(yes, ill, go).
qw2(yes, ill, try). qw2(yes, i, promise). qw2(yes, ill, take). qw2(yes, i, agree). qw2(yes, its, a). qw2(yes, i, accept).
qw1(no, no). qw1(no, nope). qw1(no, nah). qw1(no, nay). qw1(no, never). qw1(no, decline). qw1(no, pass).
qw2(no, not, interested). qw2(no, no, thanks). qw2(no, no, thank). qw2(no, forget, it). qw2(no, not, worth). qw2(no, find, someone).
qw2(no, not, for). qw2(no, i, wont). qw2(no, i, cant). qw2(no, ill, pass). qw2(no, not, now). qw2(no, too, dangerous).
qw2(no, do, it). qw2(no, im, out). qw2(no, not, me). qw2(no, i, refuse). qw2(no, no, way).
q_yes :- qhit_at(yes, I), \+ neg_before(yes, I).
q_no :- qhit(no).
% not (yet): "I haven't found it", "not yet", "no luck"
qw1(neg, not). qw1(neg, havent). qw1(neg, didnt). qw1(neg, dont). qw1(neg, cant). qw1(neg, couldnt). qw1(neg, never).
qw1(neg, hasnt). qw1(neg, wasnt). qw1(neg, nothing). qw1(neg, no). qw1(neg, nope). qw1(neg, nah). qw1(neg, yet).
qw1(neg, still). qw1(neg, nowhere). qw1(neg, nobody). qw1(neg, wont). qw1(neg, aint). qw1(neg, failed).
q_neg :- qhit(neg).
qw1(notyet, yet). qw2(notyet, no, luck). qw2(notyet, no, sign). qw2(notyet, not, yet). qw2(notyet, still, looking).
qw2(notyet, havent, found). qw2(notyet, didnt, find). qw2(notyet, couldnt, find). qw2(notyet, cant, find). qw2(notyet, not, found).
qw2(notyet, still, searching). qw2(notyet, working, on). qw2(notyet, sorry, no). qw2(notyet, no, sorry). qw2(notyet, i, havent).
qw2(notyet, i, didnt). qw2(notyet, not, really). qw2(notyet, nothing, yet). qw2(notyet, no, not). qw2(notyet, not, find). qw2(notyet, not, recovered). qw2(notyet, have, not). qw2(notyet, still, nothing).
qw3(notyet, hard, to, find). qw2(notyet, havent, got). qw2(notyet, no, bell). qw2(notyet, not, got). qw2(notyet, i, not). qw2(notyet, keep, looking). qw2(notyet, keep, searching). qw2(notyet, still, hunting). qw2(notyet, keep, trying). qw2(notyet, dont, have). qw2(notyet, i, lied). qw2(notyet, not, have).
q_notyet :- qhit(notyet).
q_notyet :- q_short, q_no, \+ q_yes.
% the thing in hand: "here it is", "I have it", "found your coil", "got it back", "is this your bell?"
qw3(have, here, it, is). qw3(have, here, you, go). qw3(have, here, you, are). qw2(have, heres, your). qw2(have, heres, the).
qw3(have, here, is, your). qw2(have, here, take). qw3(have, here, take, it). qw2(have, its, yours). qw3(have, i, have, it).
qw3(have, i, got, it). qw3(have, ive, got, it). qw2(have, found, it). qw2(have, got, it). qw2(have, got, your).
qw2(have, found, your). qw2(have, brought, it). qw2(have, brought, your). qw2(have, recovered, it). qw2(have, recovered, your).
qw2(have, retrieved, it). qw2(have, retrieved, your). qw2(have, have, your). qw2(have, have, it). qw3(have, give, it, back).
qw3(have, giving, it, back). qw3(have, hand, it, over). qw3(have, handing, it, over). qw2(have, returning, your).
qw2(have, return, your). qw2(have, returned, it). qw2(have, returned, your). qw2(have, got, back). qw3(have, look, what, i).
qw2(have, mission, accomplished). qw2(have, here, catch). qw2(have, catch, it). qw2(have, all, yours). qw3(have, got, it, back). qw3(have, have, it, back). qw3(have, brought, it, back). qw2(have, snatched, it). qw2(have, right, here). qw2(have, its, here). qw3(have, in, my, pack). qw3(have, in, my, bag). qw2(have, took, it). qw2(have, back, safe).
qw3(have_is, in, my, pack). qw3(have_is, in, my, bag). qw3(have_is, is, this, your). qw3(have_is, is, that, your). qw3(have_is, this, is, your). qw3(have_is, that, is, your).
qw3(have_is, this, your, coil). qw3(have_is, this, your, bell). qw3(have_is, this, your, tap). qw3(have_is, this, your, book).
qw3(have_is, this, your, measure). qw2(have_is, recognise, this). qw2(have_is, recognize, this).
q_have :- claim_ok(have), \+ q_claim_q.
q_have :- claim_ok(have_is).
q_have :- q_has_item, bw(I, your), J is I + 1, bw(J, W), q_item(It), item_w(It, W), \+ a_question, \+ neg_before_any.
neg_before_any :- bw(_, W), negb(W).
q_have :- bw(I, V), claim_v(V), kq_claim_named, \+ q_claim_q, \+ q_future, \+ claim_v_neg(I).
claim_v_neg(I) :- bw(I, V), claim_v(V), bw(J, W), negb(W), J < I, J >= I - 3.
claim_v(have). claim_v(got). claim_v(found). claim_v(brought). claim_v(recovered). claim_v(retrieved). claim_v(returned).
claim_v(returning). claim_v(carry). claim_v(carrying). claim_v(holding). claim_v(heres). claim_v(here).
claim_v(fetched). claim_v(rescued). claim_v(reclaimed). claim_v(taken).
% (a question of it is no claim: "do I have to find the coil?", "where did they take it back?")
q_claim_q :- bw(1, W), claim_q_w(W).
claim_q_w(do). claim_q_w(does). claim_q_w(did). claim_q_w(should). claim_q_w(can). claim_q_w(could). claim_q_w(where).
claim_q_w(how). claim_q_w(what). claim_q_w(why). claim_q_w(will). claim_q_w(shall). claim_q_w(must). claim_q_w(when).
claim_q_w(who). claim_q_w(which). claim_q_w(if). claim_q_w(would). claim_q_w(whats). claim_q_w(wheres). claim_q_w(hows).
% Corwin in hand: "I found him", "I brought your brother home"
qw2(chave, found, him). qw2(chave, brought, him). qw2(chave, have, him). qw2(chave, got, him). qw3(chave, here, he, is).
qw2(chave, heres, corwin). qw3(chave, heres, your, brother). qw2(chave, heres, him). qw2(chave, have, his). qw2(chave, got, his).
qw2(chave, found, his). qw2(chave, brought, his). qw2(chave, carrying, him). qw2(chave, carrying, his). qw2(chave, carry, him).
qw2(chave, found, corwin). qw2(chave, brought, corwin). qw3(chave, found, your, brother). qw3(chave, brought, your, brother).
qw2(chave, have, corwin). qw3(chave, have, your, brother). qw3(chave, is, this, him). qw3(chave, this, is, him). qw3(chave, this, is, corwin). qw2(chave, its, corwin).
qw2(chave, its, him). qw3(chave, here, is, corwin). qw2(chave, recovered, his). qw2(chave, retrieved, his). qw2(chave, rescued, his).
qw2(chave, his, body). qw2(chave, his, remains). qw2(chave, his, bones).
q_chave :- claim_ok(chave), \+ q_claim_q.
% a promise to fetch it, or him: yes to the job
q_neg_any :- bw(_, W), neg_any_w(W).
qw2(or_not, or, nah). qw2(or_not, or, not). qw2(or_not, or, no).
neg_any_w(not). neg_any_w(never). neg_any_w(didnt). neg_any_w(havent). neg_any_w(couldnt). neg_any_w(wasnt). neg_any_w(lied). neg_any_w(lie). neg_any_w(wont). neg_any_w(cant). neg_any_w(dont). neg_any_w(no). neg_any_w(nope).
qw3(kpromise, get, it, back). qw3(kpromise, bring, it, back). qw2(kpromise, find, it). qw2(kpromise, fetch, it). qw2(kpromise, ill, get).
qw2(kpromise, ill, find). qw2(kpromise, ill, bring). qw3(kpromise, ill, do, it). qw3(kpromise, id, do, it). qw3(kpromise, do, it, anyway). qw3(kpromise, i, will, get). qw3(kpromise, i, will, find).
qw3(kpromise, i, will, bring). qw2(kpromise, get, your). qw2(kpromise, find, your). qw2(kpromise, fetch, your). qw2(kpromise, recover, it).
qw2(kpromise, retrieve, it). qw2(kpromise, return, it). qw3(kpromise, on, my, way). qw2(kpromise, count, on). qw3(kpromise, leave, it, to).
qw3(kpromise, ill, take, care). qw2(kpromise, ill, help). qw3(kpromise, i, will, help). qw3(kpromise, take, what, you). qw3(kpromise, what, you, said). qw3(kpromise, what, you, offered). qw3(kpromise, i, accept, the). qw2(kpromise, consider, it).
qw3(cpromise, bring, him, home). qw3(cpromise, bring, him, back). qw2(cpromise, find, him). qw2(cpromise, fetch, him). qw2(cpromise, bring, corwin).
qw3(cpromise, bring, your, brother). qw3(cpromise, bring, his, body). qw3(cpromise, fetch, his, body). qw3(cpromise, ill, go, down).
qw3(cpromise, i, will, go). qw2(cpromise, ill, go). qw3(cpromise, bring, him, up). qw2(cpromise, get, him). qw2(cpromise, carry, him).
qw3(cpromise, ill, do, it). qw3(cpromise, id, do, it). qw3(cpromise, do, it, for). qw3(cpromise, do, it, anyway). qw3(cpromise, ill, find, him). qw2(cpromise, him, home). qw3(cpromise, ill, bring, him). qw2(cpromise, ill, fetch). qw3(cpromise, fetch, the, lad). qw3(cpromise, bring, the, lad).
% (a promise is no claim: "I'll get it back", "I'd be glad to bring him home")
q_future :- bw(_, W), future_w(W).
q_future :- bw(I, to), J is I + 1, bw(J, V), to_v(V).
to_v(bring). to_v(find). to_v(get). to_v(fetch). to_v(have). to_v(carry). to_v(return). to_v(recover). to_v(retrieve). to_v(go).
future_w(ill). future_w(id). future_w(gonna). future_w(shall). future_w(soon). future_w(try). future_w(hope). future_w(plan).
future_w(going). future_w(lets). future_w(promise). future_w(might). future_w(may). future_w(want).
future_w(wanna). future_w(intend). future_w(upon). future_w(once). future_w(after). future_w(if). future_w(confirm). future_w(would). future_w(gladly). future_w(happy). future_w(honoured). future_w(honored). future_w(swear). future_w(vow). future_w(tomorrow). future_w(later). future_w(when).
q_chave :- claim_ok(chave_is).
qw3(chave_is, is, this, him). qw3(chave_is, is, this, corwin). qw3(chave_is, is, that, him). qw3(chave_is, is, this, your).
% a job, help, trouble: the kobold quest asked after
qw3(story, do, you, need). qw3(story, you, need, help). qw3(story, you, need, a). qw2(story, need, any). qw2(story, need, anything).
qw3(story, can, i, help). qw3(story, could, i, help). qw3(story, may, i, help). qw3(story, i, can, help). qw2(story, ill, help). qw3(story, i, will, help). qw3(story, let, me, help). qw2(story, help, you).
qw3(story, help, with, what). qw2(story, what, help). qw2(story, any, work). qw2(story, any, jobs).
qw2(story, any, job). qw2(story, a, job). qw2(story, got, work). qw2(story, have, work). qw3(story, have, a, job). qw3(story, got, a, job).
qw2(story, a, task). qw2(story, any, task). qw2(story, any, tasks). qw2(story, a, quest). qw2(story, any, quest). qw2(story, any, quests).
qw2(story, a, favour). qw2(story, a, favor). qw2(story, an, errand). qw2(story, what, trouble). qw3(story, whats, the, trouble).
qw2(story, what, problem). qw3(story, whats, the, problem). qw2(story, whats, wrong). qw3(story, what, is, wrong). qw3(story, whats, the, matter).
qw3(story, what, did, they). qw3(story, what, they, took). qw3(story, what, they, stole). qw3(story, what, was, taken).
qw3(story, what, was, stolen). qw2(story, whats, missing). qw3(story, what, is, missing). qw3(story, what, did, kobolds).
qw2(story, they, take). qw2(story, they, steal). qw2(story, they, stole). qw2(story, they, took). qw2(story, got, robbed).
qw2(story, were, robbed). qw2(story, you, robbed). qw2(story, rob, you). qw2(story, robbed, you). qw2(story, stole, from).
qw2(story, stolen, from). qw2(story, what, kobolds). qw2(story, which, kobolds). qw2(story, kobold, trouble).
qw2(story, kobold, problem). qw2(story, kobolds, trouble). qw2(story, kobold, problems). qw3(story, been, at, your).
qw2(story, whatd, they). qw3(story, what, have, they). qw2(story, need, someone). qw2(story, can, help).
qw3(story, i, could, help). qw2(story, need, help). qw2(story, a, hand). qw2(story, what, job). qw2(story, the, job).
qw2(story, what, work). qw2(story, your, things). qw2(story, your, stuff). qw2(story, been, robbed). qw2(story, been, stolen).
qw3(story, what, about, the). qw2(story, tell, me). qw2(story, heard, something). qw2(story, i, heard). qw2(story, heard, about). qw3(story, need, a, hand).
% (that with kobolds, or the job, in it - or the line alone when it is plainly about the work)
kq_story_ask :- qhit(story), kq_named.
kq_story_ask :- qhit(story_alone), \+ q_other_topic.
kq_story_ask :- qhit(what_happened), \+ q_other_topic.
kq_story_ask :- qhit(story_theft).
qw3(story_theft, what, did, they). qw3(story_theft, what, was, stolen). qw3(story_theft, what, was, taken). qw2(story_theft, whats, missing).
qw3(story_theft, what, is, missing). qw3(story_theft, what, they, took). qw3(story_theft, what, they, stole). qw3(story_theft, what, did, kobolds).
qw2(story_theft, they, took). qw2(story_theft, they, stole). qw3(story_theft, did, they, take). qw3(story_theft, did, they, steal). qw2(story_theft, take, your). qw2(story_theft, took, your).
qw2(story_theft, stole, your). qw2(story_theft, stolen, your). qw2(story_theft, steal, your). qw2(story_theft, someone, took).
qw2(story_theft, someone, stole). qw2(story_theft, somebody, take). qw2(story_theft, somebody, took). qw2(story_theft, somebody, stole).
qw2(story_theft, taking, from). qw2(story_theft, was, taken). qw2(story_theft, was, stolen). qw2(story_theft, pinched, your).
qw2(story_theft, nicked, your). qw2(story_theft, made, off). qw2(story_theft, off, with).
kq_story_ask :- kq_named, bw(_, W), theft_w(W).
kq_story_ask :- kq_named, a_question, bw(_, W), trouble_w(W).
kq_story_ask :- kq_hinted_now, a_question, q_short, kq_named.
kq_story_ask :- kq_claim_named, a_question, \+ q_have.
% (a word or two: "job?", "kobolds?", "stolen?")
kq_story_ask :- ntoks(N), N =< 2, bw(_, W), story_single(W).
story_single(job). story_single(jobs). story_single(work). story_single(quest). story_single(quests). story_single(task).
story_single(tasks). story_single(errand). story_single(help). story_single(kobolds). story_single(kobold). story_single(stolen).
story_single(robbed). story_single(trouble). story_single(problem). story_single(gang). story_single(thieves). story_single(theft).
story_single(missing). story_single(favour). story_single(favor). story_single(quest).
qw2(what_happened, what, happened). qw2(what_happened, whatd, happen). qw3(what_happened, what, did, happen).
qw2(what_happened, what, happend). qw2(what_happened, what, happen). qw2(what_happened, is, happen). qw2(what_happened, you, scowling).
qw2(what_happened, you, frowning). qw2(what_happened, so, grumpy). qw2(what_happened, look, grumpy). qw2(what_happened, look, sad).
qw2(what_happened, look, upset). qw2(what_happened, look, troubled). qw2(what_happened, look, worried). qw2(what_happened, seem, troubled).
qw2(what_happened, seem, upset). qw2(what_happened, seem, sad). qw2(what_happened, bad, day). qw2(what_happened, not, happy).
qw2(what_happened, so, glum). qw2(what_happened, got, you). qw2(what_happened, what, troubles). qw2(what_happened, what, troubling).
qw2(what_happened, be, troubling). qw2(what_happened, be, troublin). qw2(what_happened, whats, troubling). qw2(what_happened, whats, eating).
qw2(what_happened, the, situation). qw2(what_happened, look, unhappy). qw2(what_happened, so, sad). qw2(what_happened, look, angry). qw2(what_happened, what, ails). qw2(what_happened, ails, you). qw3(what_happened, what, troubles, you). qw3(what_happened, what, bothers, you). qw3(what_happened, what, went, wrong).
% (about another thing: "what happened to your eye?", "what's wrong with the warden?")
q_other_topic :- said_topic(T), lore(T), T \== kobold.
q_other_topic :- c_named.
q_other_topic :- bw(_, W), other_w(W).
other_w(eye). other_w(arm). other_w(leg). other_w(scar). other_w(scars). other_w(lamp). other_w(lantern). other_w(sign).
other_w(roof). other_w(lintel). other_w(cat). other_w(wick). other_w(me). other_w(potion). other_w(potions). other_w(blade).
other_w(torch). other_w(lydia). other_w(level). other_w(stairs). other_w(warden). other_w(ember). other_w(keep). other_w(hathe).
qw3(story_alone, do, you, need). qw3(story_alone, you, need, help). qw3(story_alone, you, need, a). qw3(story_alone, can, i, help).
qw3(story_alone, could, i, help). qw3(story_alone, may, i, help). qw3(story_alone, i, can, help).
qw3(story_alone, let, me, help). qw2(story_alone, help, you). qw3(story_alone, help, with, what). qw2(story_alone, what, help).
qw2(story_alone, any, work). qw2(story_alone, any, jobs). qw2(story_alone, any, job). qw3(story_alone, have, a, job).
qw3(story_alone, got, a, job). qw2(story_alone, any, task). qw2(story_alone, any, tasks). qw2(story_alone, any, quest).
qw2(story_alone, any, quests). qw2(story_alone, a, quest). qw2(story_alone, a, favour). qw2(story_alone, a, favor).
qw2(story_alone, an, errand). qw2(story_alone, what, trouble). qw3(story_alone, whats, the, trouble). qw3(story_alone, whats, the, problem).
qw2(story_alone, whats, wrong). qw3(story_alone, what, is, wrong). qw3(story_alone, whats, the, matter). qw3(story_alone, what, did, they).
qw3(story_alone, what, was, stolen). qw3(story_alone, what, was, taken). qw2(story_alone, whats, missing). qw3(story_alone, what, is, missing).
qw2(story_alone, you, robbed). qw2(story_alone, rob, you). qw2(story_alone, robbed, you). qw2(story_alone, stole, from).
qw2(story_alone, got, robbed). qw2(story_alone, been, robbed). qw2(story_alone, what, job). qw2(story_alone, what, work).
qw3(story_alone, need, a, hand). qw2(story_alone, need, someone). qw3(story_alone, i, could, help). qw3(story_alone, anything, i, can). qw2(story_alone, the, job). qw3(story_alone, whats, the, job). qw2(story_alone, the, work). qw3(story_alone, i, can, do). qw3(story_alone, can, i, do). qw3(story_alone, do, to, help). qw3(story_alone, help, you, with). qw4(story_alone, how, can, i, help). qw4(story, how, can, i, help). qw3(story_alone, i, will, help). qw2(story_alone, ill, help). qw2(story_alone, need, anything).
theft_w(steal). theft_w(stole). theft_w(stolen). theft_w(stealing). theft_w(steals). theft_w(took). theft_w(taken). theft_w(take).
theft_w(rob). theft_w(robbed). theft_w(robbing). theft_w(theft). theft_w(nicked). theft_w(pinched). theft_w(swiped). theft_w(burgled).
theft_w(missing). theft_w(lost). theft_w(purloin). theft_w(purloined). theft_w(filch). theft_w(filched). theft_w(nab). theft_w(nabbed). theft_w(snatch). theft_w(snatched). theft_w(lift). theft_w(lifted). theft_w(swipe). theft_w(nick). theft_w(gone). theft_w(loot). theft_w(raid). theft_w(raided).
trouble_w(trouble). trouble_w(problem). trouble_w(problems). trouble_w(bother). trouble_w(help). trouble_w(hand). trouble_w(happened).
trouble_w(want). trouble_w(need). trouble_w(job). trouble_w(work). trouble_w(things). trouble_w(stuff).
trouble_w(mean). trouble_w(meant). trouble_w(said). trouble_w(saying). trouble_w(done).
% (but a plain question of kobolds - "how do I fight kobolds?", "what are kobolds?" - is lore: the records answer it)
kq_lore_q :- bw(_, W), lore_kob_w(W), \+ bw(_, steal), \+ bw(_, stole), \+ bw(_, stolen), \+ bw(_, took), \+ bw(_, robbed).
lore_kob_w(fight). lore_kob_w(kill). lore_kob_w(beat). lore_kob_w(defeat). lore_kob_w(dangerous). lore_kob_w(strong).
lore_kob_w(weak). lore_kob_w(weakness). lore_kob_w(attack). lore_kob_w(spear). lore_kob_w(shield). lore_kob_w(like). lore_kob_w(are).
lore_kob_w(scar). lore_kob_w(joke). lore_kob_w(carving). lore_kob_w(carvings). lore_kob_w(carve).
kq_hinted_now :- kq_untold, turn_now(N), P is N - 1, said_text(T, P), split_string(T, " ", ".,!?;:-", Ws), nth1(_, Ws, W), kob_text(W).
kob_text("kobolds"). kob_text("kobold"). kob_text("Kobolds"). kob_text("Kobold").
% where they are
kq_where_ask :- kq_told, bw(_, where), kq_where_obj, \+ a_meat_q, \+ a_drink_q, \+ a_living_q, \+ a_exit_q.
kq_where_ask :- kq_told, kq_recent, bw(_, where), ntoks(N), N =< 6, \+ a_exit_q, \+ c_named.
kq_where_obj :- kq_named.
kq_where_obj :- bw(_, W), it_w(W).
it_w(they). it_w(them). it_w(it). it_w(theyre). it_w(lair). it_w(nest). it_w(den). it_w(hideout).
% more help, after the first: "do you need help with anything else?", "any other work?"
qw2(more, anything, else). qw2(more, something, else). qw2(more, what, else). qw2(more, any, more). qw2(more, anything, more).
qw2(more, other, work). qw2(more, another, job). qw2(more, another, task). qw2(more, another, quest). qw2(more, other, job).
qw2(more, other, jobs). qw2(more, other, task). qw2(more, more, work). qw2(more, more, jobs). qw2(more, more, help).
qw2(more, further, help). qw2(more, else, i). qw2(more, more, i). qw2(more, other, quests). qw2(more, more, quests).
qw2(more, else, to). qw2(more, need, more). qw2(more, else, need). qw2(more, other, way). qw2(more, other, favour).
qw2(more, another, favour). qw2(more, another, favor). qw2(more, further, work). qw2(more, any, further). qw2(more, further, jobs). qw2(more, more, contracts). qw2(more, any, contracts). qw2(more, contracts, going). qw2(more, more, jobs). qw2(more, another, task). qw2(more, other, work). qw2(more, other, ways). qw2(more, help, again).
q_more_help :- qhit(more), q_helpish.
q_more_help :- qhit(more_full).
q_more_help :- ntoks(N), N =< 2, bw(_, W), more_single(W), \+ kq_open.
more_single(more). more_single(else). more_single(another). more_single(next).
q_helpish :- bw(_, W), helpish_w(W).
helpish_w(help). helpish_w(work). helpish_w(job). helpish_w(jobs). helpish_w(task). helpish_w(tasks). helpish_w(quest).
helpish_w(quests). helpish_w(favour). helpish_w(favor). helpish_w(errand). helpish_w(hand). helpish_w(assist). helpish_w(need). helpish_w(contracts). helpish_w(available). helpish_w(else).
qw4(more_full, anything, else, i, can). qw4(more_full, what, else, can, i). qw4(more_full, anything, more, i, can).
qw4(more_full, can, i, do, anything). qw3(more_full, else, i, can). qw4(more_full, do, anything, else, for).
qw4(more_full, anything, else, for, you). qw4(more_full, something, else, for, you). qw3(more_full, else, for, you).
qw3(more_full, more, for, you). qw3(more_full, else, to, do). qw3(more_full, anything, else, needed).
% his brother, pressed: what happened, is he dead, where is he, can I bring him back
c_press :- c_named, \+ felt(insult), bw(_, W), press_w(W).
c_press :- c_named, \+ felt(insult), a_question.
press_w(happened). press_w(happen). press_w(speak). press_w(talk). press_w(know). press_w(of). press_w(really). press_w(truth). press_w(dead). press_w(alive). press_w(body). press_w(bones).
press_w(remains). press_w(find). press_w(found). press_w(bring). press_w(help). press_w(grave). press_w(bury). press_w(need).
press_w(want). press_w(where). press_w(tell). press_w(story). press_w(fate). press_w(lost). press_w(died). press_w(die). press_w(kill).
press_w(killed). press_w(miss). press_w(missing). press_w(about). press_w(more). press_w(warden). press_w(rescue). press_w(save).
% offering, too early, to go after him
c_offer_help :- c_named, bw(_, W), c_help_w(W), \+ q_neg.
c_help_w(help). c_help_w(get). c_help_w(job). c_help_w(find). c_help_w(bring). c_help_w(fetch). c_help_w(look). c_help_w(search). c_help_w(rescue).
c_help_w(save). c_help_w(avenge). c_help_w(recover). c_help_w(retrieve). c_help_w(return).

% ---------------------------------------------------------------- his life down here
% the way out: "how do I get out?", "is there an exit?", "how do I leave the vaults?"
qw2(exit, way, out). qw2(exit, ways, out). qw1(exit, exit). qw1(exit, exits). qw1(exit, egress). qw2(exit, get, out).
qw2(exit, getting, out). qw2(exit, go, home). qw2(exit, going, home). qw2(exit, way, home). qw2(exit, way, back). qw2(exit, climb, out).
qw3(exit, go, back, up). qw2(exit, back, outside). qw2(exit, back, home). qw3(exit, out, of, here).
qw3(exit, out, of, this). qw3(exit, leave, the, vaults). qw3(exit, leave, the, dungeon). qw3(exit, leave, this, place).
qw2(exit, leave, here). qw4(exit, how, do, i, leave). qw4(exit, how, can, i, leave). qw3(exit, can, i, leave). qw3(exit, can, we, leave).
qw2(exit, the, surface). qw2(exit, see, daylight). qw2(exit, see, sunlight). qw2(exit, i, escape). qw2(exit, we, escape).
qw2(exit, to, escape). qw2(exit, escape, the). qw2(exit, escape, from). qw2(exit, escape, this). qw2(exit, the, exit).
qw2(exit, leave, the). qw2(exit, i, leave). qw2(exit, we, leave). qw2(exit, one, leave). qw2(exit, out, again).
qw3(exit, way, up, again). qw2(exit, return, home). qw3(exit, climb, back, up). qw2(exit, go, outside).
qw2(exit, get, home). qw3(exit, we, came, down). qw3(exit, i, came, down). qw2(exit, climb, it). qw2(exit, climb, them). qw2(exit, climb, up). qw3(exit, way, we, came). qw3(exit, way, i, came). qw3(exit, back, up, the). qw1(exit, oneway). qw2(exit, one, way). qw2(exit, get, outta). qw2(exit, outta, here). qw1(exit, exti). qw2(exit, back, upstairs). qw2(exit, go, upstairs).
qw2(exit, came, thru). qw2(exit, came, through). qw2(exit, came, in). qw2(exit, leave, how). qw2(exit, how, leave). qw2(exit, depart, these).
qw2(exit, depart, this). qw2(exit, depart, the). qw2(exit, back, out). qw2(exit, the, entrance). qw2(exit, climb, back). qw2(exit, way, out). qw2(exit, reach, home). qw2(exit, sunlight, again). qw2(exit, daylight, again). qw2(exit, outside, world).
qw3(exit, leave, this, dungeon). qw3(exit, leave, this, hole). qw3(exit, get, outta, here). qw2(exit, escape, route).
exit_go_w(out). exit_go_w(exit). exit_go_w(exits). exit_go_w(leave). exit_go_w(leaving). exit_go_w(escape). exit_go_w(home).
exit_go_w(surface). exit_go_w(daylight). exit_go_w(outta). exit_go_w(upstairs). exit_go_w(depart). exit_go_w(entrance). exit_go_w(came). exit_go_w(exti). exit_go_w(climb). exit_go_w(way). exit_go_w(came). exit_go_w(sunlight). exit_go_w(outside). exit_go_w(back). exit_go_w(up). exit_go_w(egress).
a_exit_q :- qhit(exit), bw(_, W), exit_go_w(W), \+ a_leave_q0, \+ q_shop_leave, \+ q_level_exit, \+ q_buy_say, \+ q_water_said.
q_water_said :- bw(_, W), water_w(W).
water_w(seepage). water_w(water). water_w(leak). water_w(leaks). water_w(filtered). water_w(drink). water_w(ale). water_w(supply).
% (the exit of a level - the stairs - is no way out of the vaults)
q_level_exit :- qhit(lvl_exit), \+ bw(_, vaults), \+ bw(_, dungeon), \+ bw(_, surface).
qw2(lvl_exit, this, level). qw2(lvl_exit, each, level). qw2(lvl_exit, every, level). qw2(lvl_exit, next, level). qw2(lvl_exit, this, floor).
qw2(lvl_exit, next, floor). qw2(lvl_exit, stairs, down). qw2(lvl_exit, the, stairs). qw2(lvl_exit, level, exit).
qw2(lvl_exit, this, room). qw2(lvl_exit, the, room). qw2(lvl_exit, level, two). qw2(lvl_exit, level, one).
% (leaving his shop is no leaving of the vaults)
q_shop_leave :- bw(_, W), shopword(W), \+ bw(_, vaults), \+ bw(_, dungeon), \+ bw(_, here).
shopword(shop). shopword(store). shopword(counter). shopword(room).
% he himself, leaving: "don't you want to get out?", "are you happy here?", "why do you stay?"
you_w(you). you_w(youre). you_w(ya). you_w(u). you_w(yourself). you_w(ye). you_w(thee). you_w(thou). you_w(brannoc).
leave_w(leave). leave_w(leaving). leave_w(escape). leave_w(stuck). leave_w(trapped). leave_w(retire). leave_w(retiring).
leave_w(surface). leave_w(sun). leave_w(sky). leave_w(sunlight). leave_w(outside). leave_w(lonely). leave_w(daylight).
leave_w(content). leave_w(homesick). leave_w(contentment). leave_w(long). leave_w(yearn). leave_w(longing).
a_leave_q0 :- bw(_, Y), you_w(Y), bw(_, W), leave_w(W), a_question, \+ qhit(exit_how), \+ bw(_, me), \+ bw(_, i), \+ bw(_, we),
    \+ q_shop_q.
a_leave_q0 :- qhit(leave_you2).
q_shop_q :- bw(_, W), shopword(W), bw(_, sell).
qw3(exit_how, how, do, you). qw3(exit_how, how, does, one). qw3(exit_how, how, would, one). qw3(exit_how, is, there, a).
qw3(exit_how, is, there, an). qw3(exit_how, where, is, the). qw2(exit_how, way, out). qw2(exit_how, the, exit). qw2(exit_how, an, exit).
qw3(leave_you, do, you, want). qw3(leave_you, dont, you, want). qw3(leave_you, you, ever, want). qw3(leave_you, why, do, you).
qw3(leave_you, why, dont, you). qw3(leave_you, would, you, ever). qw3(leave_you, do, you, ever). qw3(leave_you, are, you, happy).
qw3(leave_you, are, you, content). qw3(leave_you, are, you, stuck). qw3(leave_you, are, you, trapped). qw3(leave_you, do, you, miss).
qw3(leave_you, you, like, it). qw3(leave_you, you, like, living). qw3(leave_you, you, wish, you). qw2(leave_you, why, stay).
qw3(leave_you, you, ever, think). qw2(leave_you, you, retire). qw3(leave_you, want, to, leave). qw3(leave_you, want, to, escape).
qw2(leave_you, wanna, leave). qw3(leave_you, want, to, go). qw2(leave_you, you, stay). qw3(leave_you, ever, get, out).
qw3(leave_you, want, out, of). qw2(leave_you, you, happy). qw2(leave_you, you, content). qw2(leave_you, you, lonely).
a_leave_q :- a_leave_q0.
qw3(leave_you2, are, you, happy). qw3(leave_you2, are, you, content). qw3(leave_you2, do, you, like). qw2(leave_you2, you, retire).
qw4(leave_you2, why, do, you, stay). qw2(leave_you2, why, stay). qw3(leave_you2, are, you, lonely). qw2(leave_you2, you, stuck).
qw2(leave_you2, you, trapped). qw3(leave_you2, you, happy, here). qw2(leave_you2, happy, here).
qw3(leave_you2, happy, down, here). qw2(leave_you2, content, here). qw3(leave_you2, you, stay, here). qw3(leave_you2, stay, down, here).
qw3(leave_you2, like, it, here). qw3(leave_you2, like, living, here). qw2(leave_you2, miss, the). qw3(leave_you2, you, get, out).
qw3(leave_you2, you, want, out). qw4(leave_you2, want, to, get, out). qw4(leave_you2, want, to, leave, the).
qw3(leave_you2, you, ever, leave). qw3(leave_you2, you, never, leave). qw3(leave_you2, you, go, up). qw3(leave_you2, you, live, here).
qw3(leave_you2, why, live, here). qw4(leave_you2, why, do, you, live). qw3(leave_you2, you, miss, home). qw3(leave_you2, you, miss, the).
qw4(leave_you2, dont, you, want, out). qw4(leave_you2, you, want, to, leave). qw3(leave_you2, you, ever, think).
qw2(leave_you2, rather, be). qw3(leave_you2, not, want, go). qw3(leave_you2, want, go, out). qw4(leave_you2, want, to, go, out). qw3(leave_you2, would, you, come). qw3(leave_you2, you, come, with). qw3(leave_you2, will, you, come). qw3(leave_you2, you, coming, with).
% his living: "how do you make a living?", "who pays you?", "how is business?"
qw3(living, make, a, living). qw3(living, making, a, living). qw2(living, a, living). qw1(living, earn). qw1(living, earning).
qw1(living, earnings). qw1(living, income). qw1(living, livelihood). qw2(living, who, pays). qw2(living, pays, you).
qw3(living, pay, the, bills). qw2(living, pays, the). qw2(living, who, buys). qw2(living, making, money).
qw3(living, get, your, money). qw3(living, make, your, money). qw2(living, your, money).
qw2(living, money, from). qw2(living, stay, open). qw2(living, stay, afloat). qw3(living, stay, in, business). qw2(living, ends, meet).
qw2(living, how, business). qw2(living, hows, business). qw3(living, how, is, business). qw2(living, business, good).
qw2(living, any, customers). qw2(living, many, customers). qw2(living, more, customers). qw2(living, your, customers).
qw2(living, who, comes). qw2(living, who, shops). qw2(living, who, buys). qw2(living, your, profit). qw2(living, make, profit).
qw3(living, turn, a, profit). qw3(living, you, make, money). qw3(living, keep, the, shop). qw2(living, your, trade).
qw2(living, a, profit). qw1(living, solvent). qw1(living, profitable). qw1(living, revenue). qw1(living, afloat). qw2(living, coin, from). qw2(living, coin, come). qw2(living, money, come). qw2(living, buys, your). qw1(living, profit). qw1(living, profits). qw2(living, your, business). qw2(living, whos, buying). qw2(living, who, buying).
qw2(living, any, business).
qw4(living, how, do, you, survive). 
qw2(living, trade, good). qw2(living, sales, good). qw2(living, sell, much). qw2(living, sell, many). qw2(living, many, buyers).
a_living_q :- qhit(living), a_question_or_why, \+ q_reward_ctx, \+ offer(_, _, _), \+ q_buy_say.
a_living_q :- qhit(living), qhit(living_you), \+ offer(_, _, _), \+ said_item(_), \+ q_reward_ctx.
a_living_q :- bw(_, you), bw(_, V), earn_v(V), bw(_, M), earn_n(M), \+ q_reward_ctx, \+ q_buy_say.
earn_v(make). earn_v(making). earn_v(earn). earn_v(earning). earn_v(get). earn_v(turn). earn_n(money). earn_n(coin). earn_n(living). earn_n(profit). earn_n(gold).
qw2(living_you, you, make). qw2(living_you, you, earn). qw2(living_you, your, living). qw2(living_you, pays, you).
a_question_or_why :- a_question.
a_question_or_why :- bw(_, W), wh_w(W).
a_question_or_why :- bw(1, W), aux_w(W).
wh_w(how). wh_w(who). wh_w(what). wh_w(why). wh_w(where). wh_w(hows). wh_w(whos). wh_w(whats). wh_w(wheres).
aux_w(do). aux_w(does). aux_w(is). aux_w(are). aux_w(can). aux_w(any). aux_w(you). aux_w(tell).
q_buy_say :- bw(_, W), buy_say_w(W).
buy_say_w(buy). buy_say_w(price). buy_say_w(cost). buy_say_w(costs). buy_say_w(cheaper). buy_say_w(discount).
% the meat (rats, never said): "where does the meat come from?", "is this rat?", "what do you eat?"
meat_w(meat). meat_w(meats). meat_w(stew). meat_w(sausage). meat_w(sausages). meat_w(jerky). meat_w(steak). meat_w(roast).
meat_w(mutton). meat_w(pork). meat_w(beef). meat_w(chicken). meat_w(bacon). meat_w(ham). meat_w(pie). meat_w(broth). meat_w(soup).
meat_w(food). meat_w(meal). meat_w(meals). meat_w(dinner). meat_w(supper). meat_w(breakfast). meat_w(lunch). meat_w(grub).
meat_w(rations). meat_w(eat). meat_w(eats). meat_w(eating). meat_w(cook). meat_w(cooking). meat_w(cooked). meat_w(hungry).
meat_w(chewy). meat_w(tasty). meat_w(skewer). meat_w(skewers). meat_w(kebab). meat_w(stewpot). meat_w(pot). meat_w(feed).
meat_w(dish). meat_w(flesh). meat_w(mince). meat_w(meatballs). meat_w(sandwich). meat_w(dumplings). meat_w(gravy).
origin_w(where). origin_w(wheres). origin_w(from). origin_w(come). origin_w(comes). origin_w(get). origin_w(what). origin_w(whats).
origin_w(how). origin_w(made). origin_w(make). origin_w(kind). origin_w(source). origin_w(catch). origin_w(hunt). origin_w(find).
origin_w(this). origin_w(that). origin_w(it). origin_w(is). origin_w(really). origin_w(exactly). origin_w(type). origin_w(sort).
origin_w(animal). origin_w(taste). origin_w(tastes). origin_w(eat). origin_w(eating). origin_w(you). origin_w(manage).
a_meat_q :- bw(_, W), meat_w(W), bw(_, O), origin_w(O), O \== W, \+ q_buy_food, \+ q_beast_eats, \+ q_ware_said.
% (a ware other than the food he sells named: trade, not his kitchen)
q_ware_said :- said_item(X), \+ food_ware(X, _).
a_meat_q :- a_rat_q, \+ q_beast_eats, \+ q_buy_food, \+ q_food_order.
q_food_order :- said_item(F), food_ware(F, _), bw(_, W), order_w(W).
order_w(one). order_w(two). order_w(three). order_w(take). order_w(want). order_w(give). order_w(please). order_w(too).
order_w(also). order_w(buy). order_w(get). order_w(more). order_w(some). order_w(ill). order_w(id). order_w(sell).
a_meat_q :- q_ratq_said, bw(_, W), meat_w(W), \+ q_beast_eats, \+ q_buy_food, \+ q_food_order.
a_meat_q :- q_ratq_said, qhit(rat_insist), \+ q_beast_eats, \+ q_buy_food.
qw2(rat_insist, its, rats). qw2(rat_insist, its, rat). qw2(rat_insist, isnt, it). qw1(rat_insist, admit). qw2(rat_insist, say, it).
qw1(rat_insist, confess). qw1(rat_insist, honest). qw1(rat_insist, truth). qw2(rat_insist, be, honest).
a_meat_q :- ntoks(N), N =< 2, bw(_, W), meat_single(W).
meat_single(food). meat_single(meat). meat_single(stew). meat_single(dinner). meat_single(supper). meat_single(grub).
% (what the monsters or the cat eat is not his kitchen)
q_beast_eats :- bw(_, W), beast_w(W).
beast_w(kobold). beast_w(kobolds). beast_w(spider). beast_w(spiders). beast_w(ghoul). beast_w(ghouls). beast_w(ogre).
beast_w(ogres). beast_w(wick). beast_w(cat). beast_w(wraith). beast_w(wraiths). beast_w(skeleton). beast_w(skeletons).
beast_w(warden). beast_w(ember). beast_w(beetle). beast_w(beetles). beast_w(monsters). beast_w(monster). beast_w(lydia).
q_buy_food :- bw(_, W), buy_food_w(W).
buy_food_w(buy). buy_food_w(sell). buy_food_w(sells). buy_food_w(selling). buy_food_w(price). buy_food_w(cost). buy_food_w(much).
% (the rats as dinner, not as monsters)
a_rat_q :- qhit(ratq).
qw3(ratq, is, this, rat). qw3(ratq, this, is, rat). qw3(ratq, is, it, rat). qw3(ratq, is, that, rat). qw3(ratq, made, of, rat).
qw3(ratq, made, from, rat). qw3(ratq, made, of, rats). qw3(ratq, made, from, rats). qw2(ratq, rat, meat). qw2(ratq, rat, stew).
qw2(ratq, rat, pie). qw2(ratq, rat, soup). qw2(ratq, eat, rat). qw2(ratq, eat, rats). qw2(ratq, eating, rat). qw2(ratq, eating, rats).
qw2(ratq, cook, rat). qw2(ratq, cook, rats). qw2(ratq, cooked, rat). qw2(ratq, rats, taste). qw2(ratq, rat, taste). qw2(ratq, rat, sausage).
qw3(ratq, is, this, a). qw3(ratq, is, the, meat). qw3(ratq, the, meat, rat). qw2(ratq, meat, rat). qw2(ratq, rats, meat).
qw3(ratq, a, rat, in). qw2(ratq, serve, rat). qw2(ratq, serving, rat). qw2(ratq, eaten, rat).
qw3(ratq, is, this, rats). qw3(ratq, these, are, rats). qw3(ratq, it, was, rat). qw2(ratq, rat, jerky). qw2(ratq, rat, kebab).
qw2(ratq, rat, on). qw2(ratq, rats, in). qw2(ratq, isnt, rat). qw2(ratq, not, rat). qw2(ratq, this, rat). qw2(ratq, it, rat). qw1(ratq, rodent). qw1(ratq, rodents). qw1(ratq, vermin). qw2(ratq, like, rat).
q_ratq_said :- bw(_, rat). q_ratq_said :- bw(_, rats). q_ratq_said :- bw(_, ratmeat). q_ratq_said :- bw(_, rodent). q_ratq_said :- bw(_, vermin).
% the drinks: "what's in this ale?", "where do you get your drinks?", "how do you make potions?"
drink_w(ale). drink_w(ales). drink_w(beer). drink_w(beers). drink_w(drink). drink_w(drinks). drink_w(brew). drink_w(brews).
drink_w(brewing). drink_w(brewed). drink_w(cider). drink_w(wine). drink_w(mead). drink_w(booze). drink_w(liquor). drink_w(spirits).
drink_w(grog). drink_w(moonshine). drink_w(water). drink_w(stout). drink_w(lager). drink_w(drinking). drink_w(beverage).
drink_w(beverages). drink_w(whisky). drink_w(whiskey). drink_w(rum). drink_w(brandy). drink_w(hooch). drink_w(pint). drink_w(tankard).
drink_w(mug). drink_w(cup). drink_w(still).
d_origin_w(where). d_origin_w(wheres). d_origin_w(from). d_origin_w(come). d_origin_w(comes). d_origin_w(get). d_origin_w(whats).
d_origin_w(how). d_origin_w(made). d_origin_w(make). d_origin_w(makes). d_origin_w(brew). d_origin_w(brewed). d_origin_w(in).
d_origin_w(ingredients). d_origin_w(recipe). d_origin_w(taste). d_origin_w(tastes). d_origin_w(source). d_origin_w(own).
d_origin_w(who). d_origin_w(what). d_origin_w(distill). d_origin_w(distil). d_origin_w(ferment). d_origin_w(fruit). d_origin_w(inside).
d_origin_w(clean). d_origin_w(safe). d_origin_w(drinkable). d_origin_w(this). d_origin_w(yourself). d_origin_w(homemade).
d_origin_w(home). d_origin_w(supply). d_origin_w(supplies). d_origin_w(gets). d_origin_w(fill). d_origin_w(refill).
a_drink_q :- bw(_, W), drink_w(W), W \== still, bw(_, O), d_origin_w(O), O \== W, \+ q_buy_drink, \+ a_drink_noise, \+ kq_named_item.
a_drink_q :- qhit(stillq), \+ kq_named_item.
a_drink_q :- ntoks(N), N =< 2, bw(_, W), drink_single(W).
drink_single(ale). drink_single(beer). drink_single(drink). drink_single(drinks). drink_single(water). drink_single(booze).
drink_single(cider). drink_single(mead). drink_single(wine).
a_drink_q :- a_potion_q.
qw2(stillq, your, still). qw2(stillq, a, still). qw2(stillq, the, still). qw2(stillq, copper, still).
kq_named_item :- q_item(I), bw(_, W), item_w(I, W), W \== pint, W \== still.
q_buy_drink :- bw(_, W), buy_food_w(W).
q_buy_drink :- qhit(drink_req).
qw3(drink_req, can, i, get). qw2(drink_req, just, get). qw2(drink_req, get, some). qw3(drink_req, can, i, have). qw2(drink_req, give, me). qw2(drink_req, i, want). qw2(drink_req, i, need).
qw3(drink_req, id, like, a). qw2(drink_req, pour, me). qw2(drink_req, buy, you). qw2(drink_req, a, round).
% (drinking before the stairs, a toast: the memory's)
a_drink_noise :- bw(_, W), noise_drink_w(W).
noise_drink_w(toast). noise_drink_w(cheers). noise_drink_w(drunk). noise_drink_w(sober). noise_drink_w(health). noise_drink_w(potion).
noise_drink_w(potions). noise_drink_w(cross). noise_drink_w(swim). noise_drink_w(swimming). noise_drink_w(deep). noise_drink_w(drown).
noise_drink_w(drowned). noise_drink_w(halls). noise_drink_w(river). noise_drink_w(lake). noise_drink_w(ice). noise_drink_w(level).
noise_drink_w(should). noise_drink_w(before). noise_drink_w(fight). noise_drink_w(walk). noise_drink_w(wade). noise_drink_w(flood).
potion_w(potion). potion_w(potions). potion_w(elixir). potion_w(elixirs). potion_w(draught). potion_w(tonic). potion_w(tonics).
p_origin_w(made). p_origin_w(make). p_origin_w(makes). p_origin_w(come). p_origin_w(comes). p_origin_w(from). p_origin_w(brew).
p_origin_w(brews). p_origin_w(brewed). p_origin_w(ingredients). p_origin_w(recipe). p_origin_w(who). p_origin_w(source). p_origin_w(get).
p_origin_w(in). p_origin_w(where). p_origin_w(wheres). p_origin_w(mix). p_origin_w(distill). p_origin_w(yourself). p_origin_w(own).
p_origin_w(supply). p_origin_w(supplies).
a_potion_q :- bw(_, W), potion_w(W), bw(_, O), p_origin_w(O), \+ q_buy_food, \+ qhit(p_noise), \+ q_num(_).
qw2(p_noise, can, i). qw2(p_noise, throw, in). qw2(p_noise, at, least). qw2(p_noise, i, need). qw2(p_noise, i, want). qw2(p_noise, give, me). qw2(p_noise, how, many).

% ---------------------------------------------------------------- the moves, by what is most urgent
% (1) Corwin in hand, said to be in hand, or not
c_claim :- q_chave, c_named.
c_claim :- q_has_body, c_named, \+ a_question, \+ neg_before_any, \+ q_reward_word.
c_claim :- q_has_body, q_short, c_pron, \+ a_question, \+ neg_before_any.
c_claim :- q_has_body, c_named, bw(_, V), c_claim_v(V), \+ q_neg, \+ q_claim_q, \+ q_future.
c_claim_v(bear). c_claim_v(bring). c_claim_v(brought). c_claim_v(carry). c_claim_v(carrying). c_claim_v(carried). c_claim_v(have). c_claim_v(got). c_claim_v(found). c_claim_v(here). c_claim_v(heres). c_claim_v(home).
c_claim :- q_chave, c_pron, \+ kq_claim_named.
c_claim :- q_chave, q_has_body, \+ kq_claim_named.
c_claim :- q_have, q_has_body, \+ kq_claim_named, \+ q_has_item_open.
c_claim :- q_bare_yes_has, q_has_body, \+ c_done, \+ kq_pending, \+ c_pending, \+ q_has_item_open.
q_has_item_open :- q_has_item, kq_open.
kq_claim_named :- q_item(I), bw(_, W), item_w(I, W).
% a bare yes or no: to his question - did you find it? (the thing in the pack: yes means here it is;
% not in the pack: only when his last line was no other question, and no offer of the shop's stands)
q_bare_yes :- q_short, \+ q_after_bye, q_yes_plain, \+ any_wh, \+ q_other_q, \+ offer(_, _, _), \+ q_num(_), \+ felt(thanks).
q_yes_plain :- bw(_, W), yes_plain(W), \+ q_neg.
yes_plain(yes). yes_plain(yeah). yes_plain(yep). yes_plain(yup). yes_plain(aye). yes_plain(yea). yes_plain(ya). yes_plain(indeed). yes_plain(yess). yes_plain(here).
q_bare_yes_has :- q_short, q_yes_or_here, \+ any_wh, \+ q_offer_fresh, \+ q_num(_).
q_yes_or_here :- q_yes.
q_yes_or_here :- bw(_, here), \+ q_neg.
q_bare_no :- q_short, \+ q_after_bye, q_notyet, \+ any_wh, \+ q_other_q, \+ offer(_, _, _), \+ q_num(_).
q_bare_no_has :- q_short, q_notyet, \+ any_wh, \+ q_offer_fresh.
% (a ware offered on his last line: yes is to that)
q_offer_fresh :- offer(_, _, _), turn_now(N), P is N - 1, said(K, _, P), shop_put(K).
q_after_bye :- turn_now(N), P is N - 1, said(farewell, _, P).
shop_put(quote). shop_put(counter). shop_put(agree). shop_put(last_word). shop_put(patch_up). shop_put(afford).
shop_put(basket). shop_put(add_on). shop_put(confirm). shop_put(bundle_price).
q_try(1, q_c_handed) :- c_claim, q_has_body, \+ c_done.
c_gift_or_none(R) :- c_gift(R).
c_gift_or_none(none) :- \+ c_gift(_).
q_try(1, q_c_lie) :- c_claim, \+ q_has_body, \+ c_done, \+ q_bare_yes_only.
q_try(1, q_c_spotted) :- q_has_body, \+ c_done, q_bare_no_has, \+ kq_pending, \+ c_pending.
q_bare_yes_only :- \+ q_chave, \+ q_have.
% (2) the stolen thing
kq_claim :- q_have, \+ c_claim_only.
kq_claim :- q_bare_yes_has, kq_open, \+ kq_pending, \+ c_pending, q_has_item.
kq_claim :- q_bare_yes, kq_told, \+ kq_pending, \+ c_pending, \+ q_has_body.
c_claim_only :- c_named, \+ kq_claim_named.
c_claim_only :- c_pron, \+ kq_claim_named, \+ bw(_, it).
q_try(2, q_k_handed(R)) :- kq_claim, q_has_item, kq_told, c_gift_or_none(R), \+ c_claim_on.
q_try(2, q_k_surprise(R)) :- kq_claim, q_has_item, kq_untold, c_gift_or_none(R), \+ c_claim_on.
q_try(2, q_k_lie) :- kq_claim, \+ q_has_item, kq_told, \+ q_have_weak.
q_try(2, q_k_early_claim) :- q_have, \+ q_has_item, kq_untold, \+ c_claim_only.
q_try(2, q_k_see) :- q_has_item, kq_open, kq_named, \+ q_have, \+ q_bare_no_has, \+ c_claim_on, \+ kq_pending.
q_try(2, q_k_spotted) :- q_has_item, kq_open, q_bare_no_has, \+ kq_pending, \+ c_pending, \+ q_has_body.
c_claim_on :- c_claim, q_has_body, \+ c_done.
% (a weak claim - "here you go" with nothing in the pack - is no lie unless the thing is named or his question asked)
q_have_weak :- \+ kq_claim_named, \+ qhit(have_strong), \+ q_bare_yes.
qw2(have_strong, found, it). qw2(have_strong, got, it). qw2(have_strong, have, it). qw2(have_strong, brought, it).
qw3(have_strong, here, it, is). qw2(have_strong, heres, your). qw2(have_strong, got, your). qw2(have_strong, found, your).
qw2(have_strong, have, your). qw2(have_strong, recovered, it). qw2(have_strong, retrieved, it).
qw2(have_strong, its, yours). qw2(have_strong, right, here). qw2(have_strong, its, here). qw3(have_strong, in, my, pack). qw3(have_strong, in, my, bag). qw3(have_strong, got, it, back). qw3(have_strong, brought, it, back). qw3(have_strong, i, have, it). qw3(have_strong, ive, got, it). qw3(have_strong, i, got, it).
qw3(have_strong, is, this, your). qw3(have_strong, this, is, your).
% (3) Corwin: a reward, haggling, yes or no
c_ctx :- c_told, c_recent.
c_ctx :- c_told, c_named.
q_try(3, q_c_reward) :- c_ctx, q_reward_word, \+ c_haggled, \+ c_done.
q_try(3, q_c_reward) :- c_ctx, q_c_push, \+ c_haggled, \+ c_done.
q_yes_or_thanks :- q_yes. q_yes_or_thanks :- felt(thanks).
q_giftq :- bw(_, W), gift_w(W).
gift_w(spear). gift_w(plate). gift_w(armour). gift_w(armor). gift_w(summon). gift_w(spell). gift_w(javelin). gift_w(gear).
q_try(3, q_c_reward_again) :- c_ctx, q_reward_word, c_haggled, \+ q_c_push, \+ c_done.
q_try(3, q_c_nohaggle) :- c_ctx, c_haggled, q_c_push, \+ c_done.
q_c_push :- qhit(push), c_recent, \+ q_push_noise.
q_c_push :- q_num(_), c_recent, \+ q_have, q_reward_word.
q_c_push :- q_num(_), c_recent, c_haggled, \+ q_have, \+ said_item(_).
q_try(3, q_c_accept) :- c_pending, q_yes, \+ any_wh, \+ q_reward_word, \+ q_c_push, \+ q_has_body.
q_try(3, q_c_accept) :- c_told, promise_ok(cpromise), \+ any_wh, \+ yn_form, \+ q_has_body.
promise_ok(G) :- qhit_at(G, I), \+ neg_before(G, I).
q_try(3, q_c_decline) :- c_pending, q_no, \+ q_yes, \+ any_wh, \+ qhit(notyet), \+ q_more_help, \+ qhit(or_not), \+ q_notyet_words, \+ q_reward_word.
q_notyet_words :- qhit(notyet), \+ q_short.
% (4) the kobolds: a reward, haggling, yes or no
kq_ctx :- kq_told, kq_recent.
kq_ctx :- kq_told, kq_named.
kq_ctx :- kq_told, q_reward_plain, \+ c_ctx, \+ c_named.
kq_ctx :- kq_told, q_reward_word, \+ c_ctx, \+ c_named, \+ c_told.
q_reward_ctx :- kq_ctx, q_reward_word.
q_reward_ctx :- c_ctx, q_reward_word.
kq_push :- qhit(push), kq_recent, \+ q_push_noise, \+ said_item(_), \+ more_req, \+ q_more_help, \+ qhit(more).
kq_push :- q_sum(_), kq_ctx, \+ q_have, kq_item_ok, kq_recent.
kq_item_ok :- \+ said_item(_).
kq_item_ok :- kq_pending.
kq_push :- q_sum(_), kq_ctx, q_reward_word, \+ q_have, kq_item_ok.
kq_push :- q_sum(_), kq_told, kq_recent, \+ q_have, \+ said_item(_), ntoks(NT), NT =< 6.
q_try(4, q_k_reward(R)) :- kq_ctx, q_reward_word, \+ kq_offered, \+ q_sum(_), \+ c_named, c_gift_or_none(R).
q_try(4, q_k_reward_again(R)) :- kq_open, q_giftq, kq_offered, a_question, \+ q_yes, c_gift_or_none(R).
q_try(4, q_k_accept) :- kq_told, q_giftq, kq_offered, q_yes_or_thanks.
q_try(4, q_k_reward_again(R)) :- kq_ctx, q_reward_word, kq_offered, \+ kq_push, \+ c_named, c_gift_or_none(R).
% (a sum named, or more asked for: he'll not haggle over it)
q_try(4, q_k_nohaggle) :- kq_ctx, kq_push, \+ c_named.
q_try(4, q_k_nohaggle) :- kq_open, kq_offered, q_giftq, q_coin_too.
q_coin_too :- qhit(push), \+ q_push_noise.
q_coin_too :- bw(_, W), coin_w(W).
coin_w(gold). coin_w(coin). coin_w(coins). coin_w(money). coin_w(cash). coin_w(two). coin_w(both).
q_try(4, q_k_accept) :- kq_pending, q_yes, \+ any_wh, \+ yn_form, \+ kq_push, \+ q_reward_word, \+ q_have, \+ c_named.
q_try(4, q_k_accept) :- kq_told, promise_ok(kpromise), \+ any_wh, \+ yn_form, \+ kq_push, \+ q_have, \+ q_reward_word, \+ c_named.
q_try(4, q_k_decline) :- kq_pending, q_no, \+ q_yes, \+ any_wh, \+ qhit(notyet), \+ q_more_help, \+ q_reward_word, \+ q_notyet_words.
% (5) Corwin asked after
q_try(5, q_c_story) :- c_open, c_untold, c_press.
q_try(5, q_c_story) :- c_open, c_untold, q_more_help.
q_try(5, q_c_story) :- c_open, c_untold, promise_ok(cpromise).
q_try(5, q_c_story_again) :- c_told, bw(_, where), c_pron, \+ q_chave, \+ q_has_body.
q_try(5, q_c_story_again) :- c_told, c_press, \+ q_reward_word, \+ c_claim.
q_try(5, q_c_story_again) :- c_told, q_more_help.
q_try(5, q_c_story_again) :- c_told, c_pron, qhit(what_happened), \+ q_has_body.
q_try(5, q_c_story_again) :- c_told, ntoks(N), N =< 2, c_named, \+ q_has_body.
q_try(5, q_c_first) :- q_more_help, kq_told.
q_try(5, q_c_notrust) :- q_more_help, kq_done, \+ c_open, c_untold.
q_try(5, q_c_early) :- c_offer_help, \+ c_open, c_untold, \+ kq_story_ask.
q_try(5, q_c_early) :- q_reward_word, c_named, \+ c_open, c_untold.
q_try(5, q_c_done_talk) :- c_done, c_named, c_press_after.
q_try(5, q_c_done_talk) :- c_done, q_chave.
q_try(5, q_c_done_thanks) :- c_done, felt(sympathy), c_loss_said.
q_try(5, q_c_done_thanks) :- c_done, felt(sympathy), said(q_c_handed, _, T), turn_now(N), T >= N - 3.
% (after the burial, the memory's lines of a brother perhaps alive are stale)
mem_off_topic :- c_done, mem_top(G), gtopic(G, brother).
c_loss_said :- c_pron. c_loss_said :- c_named. c_loss_said :- bw(_, W), loss_w(W).
loss_w(loss). loss_w(passing). loss_w(grief). loss_w(peace). loss_w(rest). loss_w(condolences). loss_w(funeral).
q_try(5, q_c_done_talk) :- c_done, c_named, \+ q_reward_word.
q_try(5, q_c_done_talk) :- c_done, c_pron, bw(_, W), press_w(W), \+ bw(_, warden).
q_try(5, q_c_done_talk) :- c_done, c_pron, bw(_, W), burial_w(W).
burial_w(bury). burial_w(burial). burial_w(grave). burial_w(funeral). burial_w(rest). burial_w(buried). burial_w(mourn). burial_w(dig).
c_press_after :- bw(_, W), press_w(W).
% (6) the kobolds asked after
q_try(6, q_k_story) :- kq_untold, kq_story_ask, \+ kq_lore_q.
q_try(6, q_k_story) :- kq_untold, q_more_help.
q_try(6, q_k_story_reward(R)) :- kq_untold, q_reward_word, \+ c_named, c_gift_or_none(R).
q_try(6, q_k_story_again) :- kq_told, kq_story_ask, \+ kq_lore_q, \+ q_reward_word, \+ kq_where_ask, \+ qhit(notyet), \+ q_have.
q_try(6, q_k_where) :- kq_where_ask, \+ q_reward_word.
q_try(6, q_k_gang) :- kq_open, qhit(howmany), kq_named.
q_try(6, q_k_gang) :- kq_told, kq_recent, qhit(howmany).
q_try(6, q_k_gang) :- kq_open, a_question, bw(_, W), chief_w(W), \+ bw(_, where), \+ q_have.
qw2(howmany, how, many). qw2(howmany, how, big). qw2(howmany, how, strong). qw2(howmany, how, tough).
chief_w(chief). chief_w(chieftain). chief_w(leader). chief_w(boss). chief_w(captain). chief_w(capn). chief_w(biggest). chief_w(largest).
q_try(6, q_k_done_story) :- kq_done, qhit(what_happened), \+ q_other_topic, \+ c_pron.
q_try(6, q_k_done_story) :- kq_done, qhit(story_alone), kq_named.
q_try(6, q_k_done_talk) :- kq_done, kq_named, bw(_, W), theft_w(W).
q_try(6, q_k_done_talk) :- kq_done, q_have, \+ c_claim.
q_try(5, q_k_gift_whose) :- q_giftq, bw(_, W), whose_w(W), kq_offered.
q_try(5, q_k_gift_whose) :- q_giftq, bw(_, W), whose_w(W), kq_done.
whose_w(whose). whose_w(belong). whose_w(belonged). whose_w(owned). whose_w(owner). whose_w(before). whose_w(from). whose_w(who).
q_try(5, q_c_after_reward) :- c_done, \+ c_haggled, q_reward_word, c_after_ctx.
c_after_ctx :- c_recent. c_after_ctx :- c_named. c_after_ctx :- c_pron. c_after_ctx :- bw(_, that).
c_recent_done :- said(q_c_handed, _, T), turn_now(N), T >= N - 3.
c_after_ctx :- c_recent_done.
q_try(3, q_c_nohaggle) :- c_done, c_haggled, c_recent_done, q_num(_).
q_try(3, q_c_nohaggle) :- c_done, c_haggled, c_recent_done, qhit(push), \+ q_push_noise.
q_try(6, q_k_paid) :- kq_done, q_reward_word, \+ purse_said(_), \+ bw(_, afford), \+ c_ctx, \+ c_named, \+ c_recent, kq_paid_ctx, \+ felt(thanks).
kq_paid_ctx :- said(K, _, T), turn_now(N), T >= N - 3, paid_kind(K).
kq_paid_ctx :- kq_named.
kq_paid_ctx :- bw(_, W), paid_w(W).
paid_kind(q_k_handed). paid_kind(q_k_surprise). paid_kind(q_k_done_talk). paid_kind(q_k_paid). paid_kind(q_k_done_story).
q_try(6, q_k_paid) :- kq_done, bw(_, W), paid_w(W), \+ c_ctx, \+ c_named, \+ c_recent, \+ q_have, \+ felt(thanks).
paid_w(doubloons). paid_w(payment). paid_w(owe). paid_w(owed). paid_w(coins). paid_w(gold).
q_try(6, q_k_done_talk) :- kq_done, kq_named, qhit(story_alone).
% (7) not yet
q_try(7, q_k_slain_no_item) :- kq_open, \+ q_has_item, kq_named, bw(_, W), dead_w(W), \+ q_have.
dead_w(dead). dead_w(slain). dead_w(killed). dead_w(kill). dead_w(murdered). dead_w(gutted). dead_w(finished). dead_w(destroyed).
dead_w(defeated). dead_w(beat). dead_w(beaten). dead_w(lieth).
q_try(7, q_c_notyet) :- c_told, q_bare_no, \+ q_has_body, \+ c_pending, \+ kq_told, \+ kq_pending.
q_try(7, q_c_notyet) :- c_told, q_notyet, c_named, \+ q_has_body.
q_try(7, q_c_notyet) :- c_told, q_notyet, c_pron, \+ q_has_body.
q_try(7, q_k_notyet) :- kq_told, q_bare_no, \+ q_has_item, \+ kq_pending.
q_try(7, q_k_notyet) :- kq_told, q_notyet, kq_named, \+ q_has_item.
q_try(7, q_k_notyet) :- kq_told, qhit(notyet), \+ q_has_item, \+ c_named, \+ c_pron, \+ q_bare_no.
q_try(7, q_k_notyet) :- kq_told, q_notyet, bw(_, it), \+ q_has_item, \+ c_told.
% (8) his life down here
q_try(8, a_exit) :- a_exit_q.
q_try(8, a_leave) :- a_leave_q, \+ a_exit_q.
q_try(8, a_living) :- a_living_q.
q_try(8, a_meat) :- a_meat_q, \+ a_living_q.
q_try(8, a_drink) :- a_drink_q, \+ a_meat_q, \+ a_living_q, \+ a_fruit_q.
q_try(8, a_fruit) :- a_fruit_q.
q_try(8, a_supply) :- qhit(supply), \+ a_exit_q.
qw2(supply, supply, route). qw1(supply, supplies). qw1(supply, deliveries). qw1(supply, delivery). qw1(supply, caravan). qw2(supply, nobody, brings).
qw2(supply, brings, anything). qw2(supply, from, outside). qw2(supply, from, above). qw3(supply, from, up, top). qw2(supply, ingredients, from).
qw2(supply, bring, down). qw2(supply, brought, down). qw2(supply, sent, down). qw2(supply, send, down). qw2(supply, comes, down).
a_fruit_q :- bw(_, W), fruit_w(W), a_question_or_why, \+ q_buy_say.
fruit_w(fruit). fruit_w(fruits). fruit_w(forest). fruit_w(orchard). fruit_w(berries). fruit_w(berry). fruit_w(trees).
% (0) both quests done, his brother home for nothing, and a good talk or two since: he opens up, and
% shows his back-room wares (once; then they are for sale: brannoc.lp's ware/1)
unlock_ready :- kq_done, c_done, \+ c_haggled, att_now(7, H), H >= 0.3, \+ bqn(c_bonus, pending).
unlocked :- bqn(unlocked, yes).
q_try(0, q_unlock) :- unlock_ready, \+ unlocked, heard(_), \+ q_blocked0.
q_blocked0 :- meant(bye), sense(_, bye_w), q_short.
% the back-room wares asked for: quoted (the core's quote/3, so a yes sells them as any ware); locked, refused
q_try(3, quote(X, 1, P)) :- unlocked, q_special(X), X \== strong_potion, special_left(X), price(X, P).
q_try(3, quote(strong_potion, Q, P)) :- unlocked, q_special(strong_potion), qty(Q), price(strong_potion, U), P is U * Q.
q_try(3, q_special_full(X)) :- unlocked, q_special(X), \+ special_left(X).
q_try(3, q_special_locked) :- \+ unlocked, q_special(_), \+ kq_open_claim.
kq_open_claim :- q_have. kq_open_claim :- q_chave.
special_left(X) :- special_ware(X), \+ capped(X).
capped(armour_up) :- gfact(goods_armour_up, N), N >= 2.
capped(blade_fine) :- gfact(goods_blade_fine, N), N >= 2.
special_cap(armour_up, 2). special_cap(blade_fine, 2).
q_special_armour :- bw(_, A), armour_w(A), bw(_, U), upgrade_w(U).
q_special_armour :- qhit(armour_up_p).
q_special(armour_up) :- q_special_armour, \+ q_gift_desc_q.
q_gift_desc_q :- q_giftq, bw(_, W), desc_w(W), gear_known, \+ bw(_, upgrade), \+ bw(_, improve), \+ bw(_, better),
    \+ qhit(armour_up_p), \+ qhit(blade_fine_p).
q_special(blade_fine) :- bw(_, A), weapon_w(A), bw(_, U), upgrade_w(U), \+ q_special_armour, \+ q_gift_desc_q.
q_special(blade_fine) :- qhit(blade_fine_p).
q_special(strong_potion) :- bw(_, A), strong_w(A), bw(_, U), potion_w(U).
q_special(strong_potion) :- bw(_, E), elixir_w(E).
elixir_w(elixir). elixir_w(elixirs). elixir_w(elixer). elixir_w(elixers). elixir_w(elixir).
q_special(blade_fine) :- ntoks(N), N =< 2, bw(_, edge).
q_special(strong_potion) :- qhit(strong_p).
armour_w(armour). armour_w(armor). armour_w(mail). armour_w(plate). armour_w(hide). armour_w(robes). armour_w(guard).
armour_w(protection). armour_w(defence). armour_w(defense). armour_w(armours). armour_w(armors).
weapon_w(blade). weapon_w(weapon). weapon_w(sword). weapon_w(axe). weapon_w(greataxe). weapon_w(longsword). weapon_w(staff).
weapon_w(spear). weapon_w(javelin). weapon_w(edge). weapon_w(weapons). weapon_w(blades). weapon_w(swords).
upgrade_w(upgrade). upgrade_w(upgrades). upgrade_w(improve). upgrade_w(improvement). upgrade_w(improvements). upgrade_w(better).
upgrade_w(reinforce). upgrade_w(stronger). upgrade_w(fitting). upgrade_w(fittings). upgrade_w(tougher).
upgrade_w(sharpen). upgrade_w(sharper). upgrade_w(hone). upgrade_w(master). upgrade_w(masters). upgrade_w(enhance).
upgrade_w(boost). upgrade_w(special). upgrade_w(improved). upgrade_w(upgraded). upgrade_w(up). upgrade_w(beef). upgrade_w(plus).
strong_w(strong). strong_w(stronger). strong_w(strongest). strong_w(greater). strong_w(bigger). strong_w(big). strong_w(better).
strong_w(special). strong_w(super). strong_w(powerful). strong_w(potent). strong_w(major).
qw2(armour_up_p, armour, fitting). qw2(armour_up_p, smiths, work). qw2(armour_up_p, armour, work).
qw2(blade_fine_p, masters, edge). qw2(blade_fine_p, master, edge). qw2(blade_fine_p, a, master).
qw2(strong_p, strong, draught). qw2(strong_p, strong, pot). qw2(strong_p, strong, pots). qw2(strong_p, strong, healing). qw2(strong_p, strong, draughts). qw2(strong_p, strong, red). qw2(strong_p, healing, draught). qw2(strong_p, strong, red).
% what food he has, asked plainly ("do you sell food?", "what victuals dost thou sell?"): his wares, food and all
q_try(3, wares) :- bw(_, F), food_q_w(F), bw(_, V), food_ask_w(V), \+ said_item(_), \+ a_meat_origin.
food_q_w(food). food_q_w(victuals). food_q_w(provisions). food_q_w(grub). food_q_w(snacks). food_q_w(snack). food_q_w(menu).
food_q_w(eat). food_q_w(meals). food_q_w(edible). food_q_w(foodstuffs). food_q_w(supplies). food_q_w(viands).
food_ask_w(sell). food_ask_w(sells). food_ask_w(have). food_ask_w(got). food_ask_w(stock). food_ask_w(buy). food_ask_w(offer).
food_ask_w(any). food_ask_w(anything). food_ask_w(menu). food_ask_w(what). food_ask_w(whats). food_ask_w(sale).
a_meat_origin :- bw(_, O), meat_origin_w(O).
meat_origin_w(where). meat_origin_w(from). meat_origin_w(made). meat_origin_w(kind). meat_origin_w(really). meat_origin_w(rat).
% the back room asked after: shown to a friend, refused to the rest
q_try(3, wares) :- qhit(backroom), unlocked.
q_try(3, q_special_locked) :- qhit(backroom), \+ unlocked, \+ kq_open_claim.
qw2(backroom, back, room). qw2(backroom, the, back). qw2(backroom, special, wares). qw2(backroom, special, stock).
qw2(backroom, anything, special). qw2(backroom, something, special). qw2(backroom, hidden, away). qw2(backroom, finer, wares).
qw2(backroom, secret, stock). qw2(backroom, what, special). qw2(backroom, special, items). qw2(backroom, special, goods).
qw2(backroom, better, stuff). qw2(backroom, good, stuff). qw3(backroom, under, the, counter).
% "again", "another" of the back-room thing just quoted or sold
q_try(3, quote(X, 1, P)) :- unlocked, q_again_w, focus(X), special_ware(X), X \== strong_potion, special_left(X), price(X, P), \+ q_special(_).
q_try(3, q_special_full(X)) :- unlocked, q_again_w, focus(X), special_ware(X), \+ special_left(X), \+ q_special(_).
q_again_w :- ntoks(N), N =< 4, bw(_, W), again_w(W).
again_w(again). again_w(another). again_w(more). again_w(once). again_w(twice). again_w(second).
% the gear of quest 1 described ("what's the javelin like?", "how does the spear work?", "tell me about the plate")
q_try(4, q_k_gift_desc(R)) :- q_giftq, bw(_, W), desc_w(W), \+ q_coin_too, \+ bw(_, whose), gear_known, c_gift_or_none(R),
    \+ qhit(armour_up_p), \+ qhit(blade_fine_p), \+ q_upgrade_said.
q_upgrade_said :- bw(_, U), upgrade_w(U).
gear_known :- kq_offered. gear_known :- kq_done.
desc_w(like). desc_w(work). desc_w(works). desc_w(good). desc_w(about). desc_w(tell). desc_w(describe). desc_w(does).
desc_w(use). desc_w(how). desc_w(any). desc_w(strong). desc_w(what). desc_w(whats). desc_w(explain).
% bread and water asked for ("can I just get some bread and water", "a loaf and a skin of water", "some food and
% drink"): stale bread and a waterskin quoted together, one each unless a number is said (a yes buys both)
meal_req :- bw(_, B), bread_w(B), bw(_, W), water_w2(W), \+ q_water_origin, \+ a_meat_origin.
meal_req :- qhit(food_and_drink), \+ q_water_origin.
bread_w(bread). bread_w(loaf). bread_w(loaves). bread_w(crust). bread_w(food).
water_w2(water). water_w2(waterskin). water_w2(waterskins). water_w2(skin). water_w2(drink).
qw3(food_and_drink, food, and, drink). qw3(food_and_drink, eat, and, drink). qw4(food_and_drink, something, to, eat, and).
qw3(food_and_drink, food, and, water). qw3(food_and_drink, eat, and, water).
q_water_origin :- bw(_, O), water_origin_w(O).
water_origin_w(where). water_origin_w(come). water_origin_w(comes). water_origin_w(leak). water_origin_w(made). water_origin_w(clean).
water_origin_w(safe). water_origin_w(filtered). water_origin_w(brew). water_origin_w(still).
meal_n(K, Q) :- meal_qty(K, Q).
meal_n(K, 1) :- meal_kind(K), \+ meal_qty(K, _).
meal_kind(bread). meal_kind(water).
meal_qty(bread, Q) :- bw(I, W), bread_w(W), J is I - 1, bw(J, N), num_w2(N, Q).
meal_qty(water, Q) :- bw(I, W), water_w2(W), J is I - 1, bw(J, N), num_w2(N, Q).
meal_qty(water, Q) :- bw(I, skins), J is I - 1, bw(J, N), num_w2(N, Q).
num_w2(N, Q) :- bw(_, N), atom_number(N, Q), integer(Q), Q >= 1, Q =< 9.
num_w2(N, Q) :- q_unit(N, Q).
q_try(3, q_meal(B, W, T)) :- meal_req, meal_n(bread, B), meal_n(water, W), price(stale_bread, P1), price(waterskin, P2),
    T is P1 * B + P2 * W.
offer1(stale_bread, B, P) :- move(q_meal(B, _, _)), price(stale_bread, U), P is U * B.
offer1(waterskin, W, P) :- move(q_meal(_, W, _)), price(waterskin, U), P is U * W.
out(q_meal, V, T) :- move(q_meal(B, W, Tot)), turn_now(N), V is N mod 3, meal_line(V, A, C, D),
    atomic_list_concat([A, B, " stale bread and ", W, C, Tot, D], T).
meal_line(0, "", " waterskin, ", " gold the lot. The bread's seen better days; the water's seen the sky. Yours?").
meal_line(1, "Bread and water? ", " waterskin, then: ", " gold. Prison fare, but you're not in prison. Yet. Deal?").
meal_line(2, "Plain fare: ", " waterskin. ", " gold, and I'll not ask where you're taking it. Shake on it?").
% one a line: the most urgent, and of those the first by name
q_top(P) :- aggregate_all(min(X), q_try(X, _), P).
q_best(M) :- q_top(P), aggregate_all(min(K), (q_try(P, M2), term_to_atom(M2, K)), K0), q_try(P, M), term_to_atom(M, K0).
% (not over a goodbye said plainly, a name told, nor the trade of a ware named with a price)
kq_kind(q_unlock). kq_kind(q_k_story_reward). kq_put(q_k_story_reward).
q_blocked :- meant(bye), sense(_, bye_w), \+ q_have, \+ q_chave, q_short.
q_blocked :- told_name(_), q_top(P), P >= 8.   % ("I am available": no name, when the quests are spoken of)
cand(0, M) :- q_best(M), \+ q_blocked.

% ---------------------------------------------------------------- what the game hears
quest_move(kobolds, told) :- move(q_k_story), kq_untold.
quest_move(kobolds, told) :- move(q_k_early_claim), kq_untold.
quest_move(kobolds, told) :- move(q_k_story_reward(_)), kq_untold.
quest_move(corwin, agreed(50)) :- move(q_c_reward), \+ c_haggled.
quest_move(shop, unlocked) :- move(q_unlock).
quest_move(kobolds, handed) :- move(q_k_handed(_)).
quest_move(kobolds, handed) :- move(q_k_surprise(_)).
quest_move(corwin, told) :- move(q_c_story), c_untold.
quest_move(corwin, handed) :- move(q_c_handed).
% (the page's journal: the way out, as he tells it - talk_know.lp's heard_rec/2)
heard_rec(exit_rumour, "the only way out of the vaults is said to be on the fifth level") :- move(a_exit).

% ---------------------------------------------------------------- carried: his side of it
bq_set(kq_hint, yes) :- kq_untold, heard(_), \+ bqn(kq_hint, yes).
bq_set(kq_told, yes) :- move(q_k_story).
bq_set(kq_told, yes) :- move(q_k_early_claim).
bq_set(kq_gift_said, yes) :- move(q_k_reward(_)).
bq_set(kq_gift_said, yes) :- move(q_k_story_reward(_)).
bq_set(kq_told, yes) :- move(q_k_story_reward(_)).
bq_set(c_haggled, yes) :- move(q_c_reward).
bq_set(c_bonus, pending) :- move(q_c_handed), \+ c_haggled.
bq_set(c_bonus, done) :- bqn(c_bonus, pending), heard(_).
bq_set(unlocked, yes) :- move(q_unlock).
bq_set(kq_done, yes) :- move(q_k_handed(_)).
bq_set(kq_done, yes) :- move(q_k_surprise(_)).
bq_set(c_hint, yes) :- c_open, c_untold, heard(_), \+ bqn(c_hint, yes).
bq_set(c_told, yes) :- move(q_c_story).
bq_set(c_done, yes) :- move(q_c_handed).
bq1(S, K, V) :- q_seed(S), bq_set(K, V).
bq1(S, K, V) :- q_seed(S), bq(S, K, V), \+ bq_set(K, _).

% ---------------------------------------------------------------- how it moves his attitude (talk_attitude.lp)
% a quest done: one level up, sure (gains count for less the higher he likes you: 3.5 is past 1 at any level)
att_ev(quest(kobolds), 3.5) :- quest_move(kobolds, handed).
% (his brother home for nothing: two levels - one now, one on the next line; for coin, none)
att_ev(quest(corwin), 3.5) :- quest_move(corwin, handed), \+ c_haggled.
att_ev(quest(corwin_after), 3.5) :- bqn(c_bonus, pending), heard(_).
att_dislike(lied_thing, 0.15) :- move(q_k_lie).
att_dislike(lied_brother, 0.35) :- move(q_c_lie).
att_dislike(paid_for_brother, 0.1) :- move(q_c_reward).

% ---------------------------------------------------------------- his first words, when the quests are about
% (in place of the records' reactions, talk_know.lp's k_opener: one opener; the quests' first when
% something waits - the body or the thing carried, his question - else the records' reaction, else his)
q_open_kind(0, q_open_unlock) :- unlock_ready, \+ unlocked.
q_open_kind(1, q_open_c_has) :- q_has_body, \+ c_done.
q_open_kind(2, q_open_k_has) :- q_has_item, kq_open.
q_open_kind(3, q_open_c_ask) :- c_told, \+ q_has_item_open.
q_open_kind(4, q_open_k_slain) :- kq_told, \+ q_has_item, gfact(gang, slain).
q_open_kind(5, q_open_k_ask) :- kq_told, \+ q_has_item, \+ gfact(gang, slain).
q_open_kind(6, q_open_k_hint) :- kq_untold, \+ q_has_item, \+ bqn(kq_hint, yes).
q_open_kind(7, q_open_c_hint) :- c_open, c_untold, \+ bqn(c_hint, yes).
% (softer: only when the records have nothing to react to)
q_open_soft(1, q_open_k_again) :- kq_untold, \+ q_has_item, bqn(kq_hint, yes).
q_open_soft(2, q_open_c_again) :- c_open, c_untold, bqn(c_hint, yes).
q_open_soft(3, q_open_c_after) :- c_done.
q_open_strong :- q_open_kind(_, _).
q_open_one(K) :- aggregate_all(min(X), q_open_kind(X, _), P), q_open_kind(P, K).
q_open_one(K) :- \+ q_open_strong, \+ q_react_any, aggregate_all(min(X), q_open_soft(X, _), P), q_open_soft(P, K).
q_react_any :- creact(Id, _, _), \+ q_react_off0(Id).
q_react_off0(Id) :- creact_when(Id, K, O, V), \+ k_holds(K, O, V).
k_react_off(Id) :- creact(Id, _, _), q_open_strong.
k_opener(O) :- q_open_one(K), aggregate_all(count, bt(K, _, _), C), C > 0, mem_seed(Sd), turn_now(T), I is (Sd + T) mod C,
    bt(K, V, S0), aggregate_all(count, (bt(K, V2, _), V2 < V), I), q_fill_k(S0, O).
% (the opener's words have no move to fill from: the thing's name only)
q_fill_k(S0, O) :- q_open_one(K), bt(K, _, S0), q_item(I), item_short(I, A), item_long(I, B),
    atomic_list_concat(P1, '{item_long}', S0), atomic_list_concat(P1, B, S1), atomic_list_concat(P2, '{item}', S1), atomic_list_concat(P2, A, O).
q_fill_k(S0, S0) :- bt(_, _, S0), \+ q_item(_).

% ---------------------------------------------------------------- his words
% a variant not said lately (said/3), picked by the turn and the game's seed; some only when it fits
q_kind(K) :- move(M), functor(M, K, _), bt(K, _, _).
q_var(K, V) :- q_kind(K), bt(K, V, _), \+ q_unfit(K, V).
q_unfit(K, V) :- bt_when(K, V, C), \+ q_holds(C).
q_holds(ratq) :- q_ratq_said.
q_holds(not_ratq) :- \+ q_ratq_said.
q_holds(potionq) :- a_potion_q.
q_holds(not_potionq) :- \+ a_potion_q.
q_holds(haggled) :- c_haggled.
q_holds(not_haggled) :- \+ c_haggled.
q_holds(class(C)) :- q_class(C).
q_holds(no_class) :- \+ c_gift(_).
q_holds(untold) :- c_untold.
q_holds(told) :- \+ c_untold.
q_fresh(K, V) :- q_var(K, V), \+ said(K, V, _).
q_from(K, V) :- q_fresh(K, V).
q_from(K, V) :- q_var(K, V), \+ q_fresh(K, _).
q_n(K, N) :- q_kind(K), aggregate_all(count, q_from(K, _), N), N > 0.
q_chosen(K, V) :- q_n(K, N), turn_now(T), mem_seed(Sd), R is (T * 7 + Sd + 3) mod N, q_from(K, V),
    aggregate_all(count, (q_from(K, V2), V2 < V), R).
out(K, V, T) :- move(M), functor(M, K, _), q_chosen(K, V), bt(K, V, S0), q_fill(M, S0, T).
% the slots: {item} {item_long} {item_why} {coins} {coins_w} {Coins_w} {gift} {gift_hand} {gift_short}
q_fill(M, S0, T) :- q_slots(M, Ps), q_fill_all(Ps, S0, T).
q_slots(M, [I1, I2, I3, C1, C2, C3, G1, G2, G3]) :- move(M), q_s(M, item, I1), q_s(M, item_long, I2), q_s(M, item_why, I3),
    q_s(M, coins, C1), q_s(M, coins_w, C2), q_s(M, 'Coins_w', C3), q_s(M, gift, G1), q_s(M, gift_hand, G2), q_s(M, gift_short, G3).
q_fill_all([I1, I2, I3, C1, C2, C3, G1, G2, G3], S0, T) :- q_slots(_, [I1, I2, I3, C1, C2, C3, G1, G2, G3]), q_text(S0),
    atomic_list_concat(P7, '{gift_hand}', S0), atomic_list_concat(P7, G2, S1),
    atomic_list_concat(P8, '{gift_short}', S1), atomic_list_concat(P8, G3, S2),
    atomic_list_concat(P9, '{gift}', S2), atomic_list_concat(P9, G1, S3),
    atomic_list_concat(P1, '{item_long}', S3), atomic_list_concat(P1, I2, S4),
    atomic_list_concat(P2, '{item_why}', S4), atomic_list_concat(P2, I3, S5),
    atomic_list_concat(P3, '{item}', S5), atomic_list_concat(P3, I1, S6),
    atomic_list_concat(P4, '{coins_w}', S6), atomic_list_concat(P4, C2, S7),
    atomic_list_concat(P5, '{Coins_w}', S7), atomic_list_concat(P5, C3, S8),
    atomic_list_concat(P6, '{coins}', S8), atomic_list_concat(P6, C1, T).
q_text(S0) :- move(M), functor(M, K, _), q_chosen(K, V), bt(K, V, S0).
q_s(M, item, A) :- move(M), q_item(I), item_short(I, A).
q_s(M, item_long, A) :- move(M), q_item(I), item_long(I, A).
q_s(M, item_why, A) :- move(M), q_item(I), item_why(I, A).
q_s(M, item, "things") :- move(M), \+ q_item(_).
q_s(M, item_long, "my things") :- move(M), \+ q_item(_).
q_s(M, item_why, "") :- move(M), \+ q_item(_).
q_s(M, coins, N) :- move(M), q_coins(M, N).
q_s(M, coins_w, W) :- move(M), q_coins(M, N), coin_words(N, W).
q_s(M, 'Coins_w', W) :- move(M), q_coins(M, N), coin_words(N, W0), sub_atom(W0, 0, 1, _, F), upcase_atom(F, U),
    sub_atom(W0, 1, _, 0, R), atom_concat(U, R, W).
q_coins(M, N) :- move(M), q_num_move(M, N).
q_coins(M, 50) :- move(M), \+ q_num_move(M, _).
q_num_move(M, 50) :- move(M), M = q_c_handed, c_haggled.
q_s(M, gift, T) :- move(M), q_gift_kind(G), q_pick_line(kgift(G), T).
q_s(M, gift_hand, T) :- move(M), q_gift_kind(G), q_pick_line(khand(G), T).
q_s(M, gift_short, T) :- move(M), q_gift_kind(G), gift_short(G, T).
q_gift_kind(G) :- c_gift(G).
q_gift_kind(none) :- \+ c_gift(_).
q_pick_line(Key, T) :- q_line_key(Key), aggregate_all(count, ql(Key, _, _), C), C > 0, turn_now(Tn), mem_seed(Sd), I is (Tn + Sd) mod C,
    ql(Key, V, T), aggregate_all(count, (ql(Key, V2, _), V2 < V), I).
q_line_key(kgift(G)) :- q_gift_kind(G).
q_line_key(khand(G)) :- q_gift_kind(G).
coin_word0(N, W) :- q_tens(W, N).
coin_word0(N, W) :- q_tens(T, A), q_unit(U, B), N is A + B, atomic_list_concat([T, '-', U], W).
coin_words(N, W) :- coin_word0(N, W).
coin_words(N, W) :- q_coins(_, N), \+ coin_word0(N, _), number_string(N, W).

% the things the gang might have stolen
item_short(copper_coil, "copper coil"). item_short(cask_tap, "brass tap"). item_short(tally_book, "tally book").
item_short(shop_bell, "bell"). item_short(pewter_measure, "pint measure").
item_long(copper_coil, "the copper coil off my still"). item_long(cask_tap, "the brass tap out of my ale cask").
item_long(tally_book, "my tally book, with every delver's debt in it"). item_long(shop_bell, "the bell over my door").
item_long(pewter_measure, "my pewter measure, the stamped pint").
item_why(copper_coil, "No coil, no still. No still, no ale. No ale, and I'm a sad old man in a cold shop.").
item_why(cask_tap, "I've had the cask stopped with a rag and a prayer ever since, and the prayer leaks.").
item_why(tally_book, "Half the names in it still owe me, and I'll not remember which half without it.").
item_why(shop_bell, "Now any fool can walk in without my knowing. Present company excepted. Probably.").
item_why(pewter_measure, "I've poured by eye since, and I've only the one eye. Nobody's had a fair pint in days.").
% Corwin's things, by class
gift_short(corwin_plate, "The plate in the back, a dead delver's").
gift_short(summon, "The page with the word on it, Summon").
gift_short(corwin_spear, "The throwing spear off my wall").
gift_short(none, "Something from the back room").

% ---------------------------------------------------------------- the words: quest 1, the kobolds
bt(q_open_k_hint, 0, "Ah, a customer. Mind the doorframe. And mind the kobolds - damn their scaly hides, they've been at my things. I might need a hand with them.").
bt(q_open_k_hint, 1, "Come in, come in. Bloody kobolds have been at my shop, rot the lot of them. If you've a strong arm, I might have a job for it.").
bt(q_open_k_hint, 2, "A customer, and not a kobold. Good. Those thieving little bastards robbed me blind, spit and cinders on them. I could use someone handy with a blade.").
bt(q_open_k_hint, 3, "Welcome to the last shop before the dark. Mind the lintel. And if you meet a pack of kobolds, give them a kick from me, damn their eyes. I might need help with that lot.").
bt(q_open_k_hint, 4, "Ah. A living face. Hell's bells, I'm glad it's not another kobold. They've been at my shelves. Might be work in it for you, if you're asking.").
bt(q_open_k_again, 0, "Back again. Those cursed kobolds still have what's mine, if you're looking for work.").
bt(q_open_k_again, 1, "You again. Still no word from you about my kobold trouble. Ask, if you've the stomach for it.").
bt(q_open_k_again, 2, "Mind the doorframe. And if you're after work, my kobold trouble hasn't gone anywhere.").
bt(q_open_k_ask, 0, "Well? Did you find my {item}?").
bt(q_open_k_ask, 1, "Ah, you. Any luck with my {item}?").
bt(q_open_k_ask, 2, "There you are. Did you get my {item} back from those thieves?").
bt(q_open_k_ask, 3, "Back already? Tell me you've got my {item}.").
bt(q_open_k_ask, 4, "Still breathing, good. And my {item}? Did you find it?").
bt(q_open_k_slain, 0, "I heard the yapping stop. You got their chief, then? So where's my {item}?").
bt(q_open_k_slain, 1, "Word is the kobold chief's dead. Good. Did he have my {item} on him?").
bt(q_open_k_slain, 2, "Quiet out there, now the gang's done for. Did you bring back my {item}?").
bt(q_open_k_has, 0, "Hold on. Is that my {item} in your pack?").
bt(q_open_k_has, 1, "Wait. Wait. That's my {item} you're carrying, isn't it?").
bt(q_open_k_has, 2, "Well, well. Do I see my {item} poking out of your pack?").

bt(q_k_story, 0, "Since you ask: a gang of kobolds came through two nights back, three or four of the little wretches, their chief strutting at the front. They took {item_long}. {item_why} Will you get it back for me?").
bt(q_k_story, 1, "Kobolds, that's what. A whole gang, led by a chief with more scars than sense. Came in while I slept and walked off with {item_long}. {item_why} I'd go myself, but these knees have done their last fight. Will you?").
bt(q_k_story, 2, "I'll tell you. Kobolds robbed me. Bold as brass, a chief and his rabble, in at my door and out again with {item_long}. {item_why} They're holed up somewhere on this level. Would you fetch it back?").
bt(q_k_story, 3, "A kobold gang, that's my trouble. They nicked {item_long} while Wick was off hunting. {item_why} Their chief will have it; he keeps the shiny things. Fancy a little errand?").
bt(q_k_story, 4, "Thieves. Scaly, knee-high, yapping thieves. A gang of kobolds took {item_long} right off my shelf. {item_why} Their chief keeps the loot close. Will you get it back for me?").
bt(q_k_story, 5, "Kobolds got into the shop. Three or four of them, their chief twice the size of the rest. Wick got a bitten tail, I got a bruise, and they got {item_long}. {item_why} I want it back. Are you game?").
bt(q_k_early_claim, 0, "My {item}? So you've heard. Aye, a kobold gang took {item_long}; their chief has it. But you haven't got it, friend - I'd see it. Fetch it back and I'll pay you. Will you?").
bt(q_k_early_claim, 1, "Have you now? Then you're quicker than me, because I can't see it. Kobolds took {item_long}, and their chief carries it. Bring it in for real, and there's coin in it. Deal?").
bt(q_k_early_claim, 2, "Nice try, but your pack's no fuller than your purse. Still, you've heard right: kobolds have {item_long}. Their chief's got it. Fetch it, will you?").
bt(q_k_story_again, 0, "As I said: kobolds took {item_long}. A chief and his gang, somewhere on this level. Bring it back.").
bt(q_k_story_again, 1, "My {item}. The kobolds have it - their chief, most likely. Still on this level; they don't wander far.").
bt(q_k_story_again, 2, "The {item}, the kobolds, the chief. Same story as before, and it hasn't got a happier ending yet.").
bt(q_k_story_again, 3, "Still missing: {item_long}. A gang of kobolds, with a chief who thinks he's a king. Find him.").
bt(q_k_where, 0, "Somewhere on this level, not next door. They're cowards, not fools. Where there's yapping, there's kobolds.").
bt(q_k_where, 1, "They nest a couple of rooms off, never close enough for me to reach with a broom. Follow the yapping.").
bt(q_k_where, 2, "This level, somewhere. The chief keeps his lot together; you'll hear them before you see them.").
bt(q_k_where, 3, "Not far, not near. Somewhere on the first level a kobold bigger and uglier than the rest is very pleased with himself. That's your man.").
% a reward asked: the world has gone to market - and fifty
bt(q_k_accept, 0, "Good. Bring back my {item} and you'll not regret it.").
bt(q_k_accept, 1, "That's the spirit. Mind their chief; he bites.").
bt(q_k_accept, 2, "Good. Their chief has it, I'd wager. He'd not let a shiny thing out of his sight.").
bt(q_k_accept, 3, "Done, then. Wick will be pleased. Well, Wick's never pleased. I will be.").
bt(q_k_accept, 4, "Off you go, then. And come back with all your fingers and my {item}.").
bt(q_k_decline, 0, "Suit yourself. The {item} won't fetch itself, but it'll keep.").
bt(q_k_decline, 1, "No? Well. If you change your mind, the kobolds aren't going anywhere.").
bt(q_k_decline, 2, "Fair enough. Not everyone's cut out for chasing thieves.").
bt(q_k_decline, 3, "Your choice. The offer stands while my {item} is gone.").
bt(q_k_notyet, 0, "Hm. Well, the kobolds won't keep it polished. Keep looking.").
bt(q_k_notyet, 1, "No? Pity. Their chief has it, mark me.").
bt(q_k_notyet, 2, "Not yet, then. It's not going anywhere, unless they melt it down. Don't let them melt it down.").
bt(q_k_notyet, 3, "Ah well. Somewhere on this level a kobold is very pleased with himself. Fix that.").
bt(q_k_lie, 0, "Have you? Then where is it? Your hands are empty and your pack's no heavier. Don't spin me tales.").
bt(q_k_lie, 1, "Pull the other one. I've one eye, not none. I'd see my {item} if you had it.").
bt(q_k_lie, 2, "Liar. I say it kindly: liar. Come back when it's actually in your pack.").
bt(q_k_lie, 3, "You found it? Show me, then. ... No? Thought not. I've been lied to by better, and by kobolds.").
bt(q_k_lie, 4, "Nice try. I know my own {item}, and you're not carrying it.").
bt(q_k_spotted, 0, "No? Then what's that sticking out of your pack? That's my {item}, or I'm a goblin's aunt. Hand it over?").
bt(q_k_spotted, 1, "Funny. Because that looks a lot like my {item} in your pack. Well?").
bt(q_k_spotted, 2, "Don't tease an old man. I can see it from here. Is that my {item}, or isn't it?").
bt(q_k_see, 0, "Good riddance to him. And that's my {item} in your pack, isn't it? Hand it over?").
bt(q_k_see, 1, "So I heard. And unless my one eye's lying, that's my {item} you're carrying. Well?").
bt(q_k_see, 2, "Ha! And you've brought back my {item}, haven't you? I can see it from here.").
bt(q_k_slain_no_item, 0, "Good riddance to the chief. But my {item} wasn't in your hand when you walked in. It'll still be down there somewhere.").
bt(q_k_slain_no_item, 1, "Dead, is he? Good. Then my {item} is still down there somewhere, unless one of his friends ran off with it. Go and see.").
bt(q_k_slain_no_item, 2, "Ha! The chief's done for. And my {item}? Not in your pack, I see. It didn't walk off by itself, so it's down there yet.").
bt(q_k_gang, 0, "Three or four of them, and their chief the biggest by a head. He's the one with my {item}; the rest just yap.").
bt(q_k_gang, 1, "Not many: three, maybe four. The chief's twice the size of the others and twice as mean. The rest just follow him about.").
bt(q_k_gang, 2, "A small gang. Three or four kobolds, one of them a chief built like a barrel. Loud, the lot of them.").
bt(q_k_done_story, 0, "Kobolds, three or four and a chief, came in two nights back and walked off with {item_long}. You know the rest better than I do.").
bt(q_k_done_story, 1, "A gang of kobolds lifted {item_long} while I slept. Then you came along. That's the whole story, and it ends well.").
bt(q_k_done_talk, 0, "My {item} is back where it belongs. You did that. I've not forgotten.").
bt(q_k_done_talk, 1, "All square, you and I. Better than square.").
bt(q_k_done_talk, 2, "The kobolds keep away from my door now. Or the ones you left do.").

% ---------------------------------------------------------------- the words: quest 2, Corwin
bt(q_open_c_hint, 0, "Ah, my friend. Sit a moment. When you're ready, ask me about my brother. There's a thing I've never asked of anyone.").
bt(q_open_c_hint, 1, "There you are. Come in. I've been thinking about Corwin, and about you. Ask me about him, when you've a moment.").
bt(q_open_c_hint, 2, "Friend. I've something to ask you, and it's not about kobolds. It's about my brother. Whenever you're ready.").
bt(q_open_c_again, 0, "Friend. That thing about my brother is still waiting, when you're ready to ask.").
bt(q_open_c_again, 1, "Come in. Wick's in a mood, and I'm in a worse one. Ask me about Corwin some time.").
bt(q_open_c_ask, 0, "Any sign of him? Of Corwin?").
bt(q_open_c_ask, 1, "You're back. Did you... is there any sign of my brother?").
bt(q_open_c_ask, 2, "Well? Did the warden give him up?").
bt(q_open_c_has, 0, "Is that... is that him? Is that Corwin you're carrying?").
bt(q_open_c_has, 1, "Oh. Oh, no. You found him, didn't you? Is that him?").
bt(q_open_c_has, 2, "Put it down. Gently. Is that... is that my brother?").
bt(q_open_c_after, 0, "Friend. I told Corwin about you this morning. He'd have liked you.").
bt(q_open_c_after, 1, "There you are. The lamp's out, and I don't miss it. Come in.").
bt(q_open_c_after, 2, "Come in, come in. I sleep better these days. Not well. Better.").
bt(q_c_story, 0, "Corwin. You've earned the truth of it, so here. Twelve years ago he went to the fifth level and the warden kept him. I told myself kept isn't killed. I lit the lamp every night. I'm tired of lying to the lamp. He's down there, in the room before the Ember's Hall, where the warden keeps what it takes. Bring him home, so I can bury my brother properly. Will you?").
bt(q_c_story, 1, "You want to know about Corwin. All right. He's dead. Twelve years and I've not once said that out loud. The warden has him, what's left of him, in the room just before the Ember's Hall; it keeps things, it doesn't give them back. These legs won't carry me past the fourth level again. But you might. Bring him up to me, so I can put him in the ground like a brother should. Will you do it?").
bt(q_c_story, 2, "Since you're asking, and since you're a friend now: there is one more thing. My brother. The warden kept him on the fifth level, next door to the ember, like a dog keeps a bone. I went back twice and found only his lantern. I don't want him lying down there with that thing any longer. Bring his body home, and I'll bury him and say the words, and maybe then I'll sleep. Will you?").
bt(q_c_story, 3, "Corwin's still down there. Not alive; I'm old enough now to say it. The warden keeps him on the fifth level, in the room before the Ember's Hall, with the other things it won't let go. A man should be buried by his family, and I'm all the family he has. Will you fetch him home for me?").
bt(q_c_story_again, 0, "Corwin. The fifth level, the room before the Ember's Hall. The warden keeps him there. Bring him home.").
bt(q_c_story_again, 1, "My brother's body, on the fifth level, next to the Ember's Hall. Mind the warden. Corwin didn't.").
bt(q_c_story_again, 2, "Same as I said: Corwin, the fifth level, the warden's antechamber. I'll have the spade ready.").
bt(q_c_early, 0, "Kind of you. But that's not a thing I ask of someone I barely know.").
bt(q_c_early, 1, "Corwin is my business. Maybe one day I'll make him yours. Not today.").
bt(q_c_early, 2, "Hm. Ask me that again when I know you better. Some favours you only ask a friend.").
bt(q_c_early, 3, "That's... no. Not yet. Help me with smaller things first, and we'll see.").
bt(q_c_first, 0, "One thing at a time. My {item} first; the kobolds still have it.").
bt(q_c_first, 1, "Bring back my {item}, and then we'll talk about what else.").
bt(q_c_first, 2, "More? You've not finished the first. The {item}, friend.").
bt(q_c_notrust, 0, "Not right now. Maybe when we know each other better.").
bt(q_c_notrust, 1, "There is something. But I'm not ready to ask it of you. Not yet.").
bt(q_c_notrust, 2, "You've done me one good turn. Let's leave it at that for now.").
% a reward asked for his brother: angrier than before - and then Corwin's own thing, by your class
bt(q_c_nohaggle, 0, "There's no haggling over my brother. That's the offer, and that's the end of it.").
bt(q_c_nohaggle, 1, "No. Not over Corwin. Take it or don't go.").
bt(q_c_nohaggle, 2, "I'll not bargain with his bones. You've had my answer.").
bt(q_c_accept, 0, "Thank you. Mind the warden. Corwin laughed at it, and look where that got him. Don't you laugh.").
bt(q_c_accept, 1, "Good. I'll dig the grave while you're gone. Somewhere by the leak, where the outside comes in.").
bt(q_c_accept, 2, "Then I'll keep the lamp lit one more time. Come back, both of you.").
bt(q_c_decline, 0, "I understand. It's a long way down, and the warden doesn't forgive. If you change your mind, I'll still be here.").
bt(q_c_decline, 1, "Aye. I wouldn't go either, at your age. I did, mind. Look where it got us.").
bt(q_c_decline, 2, "Fair enough. He's waited twelve years. He'll wait.").
bt(q_c_notyet, 0, "No sign? Aye. The warden's not one for giving things back.").
bt(q_c_notyet, 1, "Take your time. He's waited twelve years; he can wait a few more days.").
bt(q_c_notyet, 2, "Hm. Mind yourself down there. I don't want two of you to bury.").
bt(q_c_lie, 0, "Don't. Don't joke about that. Not about him.").
bt(q_c_lie, 1, "You've not got him. I'd know. Don't do that to me again.").
bt(q_c_lie, 2, "That's a cruel thing to say to an old man. You've nothing in that pack but your own gear.").
bt(q_c_spotted, 0, "No? Then what are you carrying so carefully? ... Is it him?").
bt(q_c_spotted, 1, "Don't. I can see what's in your pack. Is that Corwin?").
bt(q_c_done_talk, 0, "He's in the ground by the leak now, and the lamp is out. I sleep better. Not well. Better.").
bt(q_c_done_talk, 1, "I say good morning to him most days. He doesn't answer, which is a first for Corwin.").
bt(q_c_done_talk, 5, "Loud, warm, braver than me, and he sang on every stair. Now he's home, and quiet for once. I'll get used to it.").
bt(q_c_done_talk, 6, "He's home. That's all I ever wanted for him, in the end. Thank you for it.").
bt(q_c_done_talk, 3, "No. This I do myself. You carried him; I'll dig. That's fair, and it's right.").
bt(q_c_done_talk, 4, "By the leak, where the outside comes in. I'll say the words our mother said for our father, and then I'll put the lamp out.").
bt(q_c_done_talk, 2, "Thanks to you he's home. I won't forget it, and I'll not let you forget I said so.").

% ---------------------------------------------------------------- the words: his life down here
bt(a_exit, 0, "Out? The stairs you came down only go one way; nobody climbs back up them. If there's a way out, it's on the fifth level. A door, a crack, a stair to daylight; folk say different things. Nobody's come back to tell me which.").
bt(a_exit, 1, "There's one way out of the vaults, they say, and it's at the bottom, not the top. The fifth level. Past the warden, likely. Rumour, mind; I've never seen it, and I've seen most things down there.").
bt(a_exit, 2, "Back up? Ha. The vaults don't work like that. Down's the only way, and the only door out is rumoured to be on the fifth level. So keep going down, and keep breathing.").
bt(a_exit, 3, "The way out is the way through. All the way to the fifth level, where there's an exit, if the old talk is true. I'd bet on it. I'd not bet much.").
bt(a_exit, 4, "You don't leave the way you came. Nobody does. The one exit anyone's ever whispered about is on the fifth level. Get there alive and see if the whispers were right.").
bt(a_exit, 5, "Leave? Get to the fifth floor. There's meant to be a way out down there, at the bottom of everything. That's the rumour, and it's the only one worth anything.").
bt(a_living, 0, "There are always fresh adventurers coming these ways. Fresh, eager, and carrying more gold than sense. I relieve them of the extra.").
bt(a_living, 1, "Business? There's always a new one coming down those stairs, every one of them sure they'll be the one who makes it. They all need potions. I sell potions.").
bt(a_living, 2, "Fresh delvers. There's no end to them. The vaults take them and the world sends more. A grim trade, but a steady one.").
bt(a_living, 3, "Same as any shop: customers. Mine come one way only, with full purses, and mostly don't come back. There's always another, though.").
bt(a_living, 4, "Who pays me? You do. And the one before you, and the one after. There's always someone fresh coming these ways, and they all reckon a potion's cheaper than a funeral. They're right.").
bt(a_living, 5, "I sit by the first room and wait. Adventurers come along as regular as rain, never short of gold or hope. I take the gold. They can keep the hope.").
bt(a_living, 6, "A living? There's always another hero coming these ways. Some buy a potion, some buy a blade. Most buy both, and wish they'd bought two.").
bt(a_living, 7, "Steady trade, the dead-or-glorious business. There's a fresh face at my counter every few days. Sometimes the face even comes back.").
bt(a_meat, 0, "Meat's meat. It was fresh this morning, and it's not complaining. Don't ask the cat; he's an accomplice.").
bt(a_meat, 1, "Where's it from? Around. There's plenty of it about on this level. Very plentiful. Eat up.").
bt(a_meat, 2, "Trade secret. Let's say Wick catches, I cook, and nobody asks questions.").
bt(a_meat, 3, "Rat? Who said rat? I never said rat. It's game. Small game. Quick game. Eat it while it's hot.").
bt(a_meat, 4, "You'll notice there aren't many rats this close to my shop. I'm sure that's a coincidence. Have some more stew.").
bt(a_meat, 5, "Squirrel. Underground squirrel. Long tail, pink feet, very rare. Lucky you.").
bt(a_meat, 6, "I don't tell you where the meat comes from, and you don't tell me what you did on the second level. A fair trade.").
bt(a_meat, 7, "It's the vaults' own bounty. The vaults have a lot of bounty, and most of it squeaks. The floorboards, I mean. Old boards.").
bt(a_meat, 8, "Is this rat, you ask. In my own shop. ... It's not not rat. Eat.").
bt(a_meat, 9, "I'll not have my cooking insulted. It's a delicacy. What kind is between me and the cat.").
bt_when(a_meat, 3, ratq). bt_when(a_meat, 8, ratq). bt_when(a_meat, 9, ratq). bt_when(a_meat, 5, not_ratq).
bt(a_drink, 0, "I brew it myself. There's a forest down below - roots and all, don't ask me how - and it grows a sour little fruit that ferments like a dream. The water's from the leak in my roof; it comes in from outside, clean as you like, and I catch it in a bucket.").
bt(a_drink, 1, "My own still, my own fruit. I picked it in the forest, deep down. Grows in the dark and tastes of it, too. The water drips in from outside through a crack in the roof. Best water in the vaults; only water in the vaults.").
bt(a_drink, 2, "What's in it? Fruit from the forest down deep, water from the leak, and patience. The patience is the strong part.").
bt(a_drink, 3, "Rain finds its way in through my roof, and I don't waste a drop: a bucket under every drip. Mash in some fruit from the forest down below, give it time in the still, and there's your ale.").
bt(a_drink, 4, "Everything I pour, I made. Fruit off the trees of the forest down deep, and water from outside that comes through the crack in my roof. I collect it. Simple, and nobody else's business.").
bt(a_drink, 5, "Fruit from the forest down below and the rain that leaks through my roof, collected drop by drop. You're drinking weather, friend. The only weather down here.").
bt(a_drink, 6, "Potions come out of the same still as the ale, near enough: the bitter fruit from the forest down deep instead of the sweet, water from the leak, and a few things I keep to myself. Tastes like a boot. Works, though.").
bt(a_drink, 7, "I make them. Bitter fruit from the deep forest, clean water from the leak, boiled long. The red's from the fruit. The taste is from the boot I'm fairly sure fell in once.").
bt_when(a_drink, 0, not_potionq). bt_when(a_drink, 1, not_potionq). bt_when(a_drink, 2, not_potionq). bt_when(a_drink, 3, not_potionq).
bt_when(a_drink, 4, not_potionq). bt_when(a_drink, 5, not_potionq). bt_when(a_drink, 6, potionq). bt_when(a_drink, 7, potionq).
bt(a_fruit, 0, "Aye, a forest. A couple of levels down the rock gives way to roots and trunks, trees that never saw the sun. They fruit anyway: small, sour, and they ferment like they were born to it.").
bt(a_fruit, 1, "Down deep there's a forest, roots through the ceiling and all. Don't ask me how; I only pick the fruit. Sour ones for the ale, bitter ones for the potions.").
bt(a_fruit, 2, "The forest down below. Trees in the dark, fruit like little fists. I went down with a sack years back and planted the seeds by the leak. Some took.").
bt(a_supply, 0, "Nothing comes down but delvers. Whatever I eat, brew or sell, I find down here, or it drips through my roof.").
bt(a_supply, 1, "Supply route? Ha. The only thing that comes down those stairs is you lot, and you never bring me anything but coin. The rest the vaults provide.").
bt(a_supply, 2, "Nobody brings me anything from up there. The forest below gives fruit, the roof gives water, the rats give... company. And delvers bring gold.").
bt(a_leave, 0, "Leave? And give up a dry corner, a cat who tolerates me and a steady stream of customers who can't go anywhere else? I'm as happy as a rat in a cheese. Happier: the rats down here get eaten.").
bt(a_leave, 1, "Why would I? Up there they've weather, taxes and neighbours. Down here I've a roof that only leaks where I want it, and nobody knocks unless they're buying.").
bt(a_leave, 2, "I've had twenty years of going places. Now I'm a man who stays put, and I'm better at it than I ever was at delving.").
bt(a_leave, 3, "Out? Ha. I've a still, a cat, a shop and a slate full of names. I'm content as a toad in a warm puddle.").
bt(a_leave, 4, "Leave? This is the best spot in the vaults: first room, and everything worse is below me. I'm a king down here. A small, one-eyed, leaking king.").
bt(a_leave, 5, "Not for all the ember's warmth. Folk come to me; I don't have to go to them. That's what I call retiring.").
bt(a_leave, 6, "Happy? As happy as a man gets who's lost an eye and a brother. Which is happier than you'd think. I stay.").
bt(a_leave, 7, "The world up there never missed me, and I've stopped missing it. Down here everything knows its place. Even the kobolds, mostly.").

% (a line that takes up the quests or his life down here answers his question well enough: no "ignored")
answered_him :- q_best(_).
% (no oath glued onto his brother's death, his burial or a lie about him: talk_swear.lp's swear_quiet/1)
swear_quiet(q_c_story). swear_quiet(q_c_story_again). swear_quiet(q_c_handed). swear_quiet(q_c_done_talk).
swear_quiet(q_c_notyet). swear_quiet(q_c_accept). swear_quiet(q_c_lie). swear_quiet(q_c_early). swear_quiet(q_c_spotted).

% ---------------------------------------------------------------- the words: the rewards (2026-12-03, swapped)
% quest 1: a dead delver's gear by class (Corwin's, he says when he opens up); no haggling over it
bt(q_k_reward, 0, "A reward. Of course. In my day you helped a man because his was the last shop before the dark and you might want a potion tomorrow. Now it's payment first and decency maybe. Fine. {gift}").
bt(q_k_reward, 1, "Hah. Everybody wants paying now. The young come down those stairs with their hands out before their swords. Nobody does a thing for nothing any more, not even the rats. All right. {gift}").
bt(q_k_reward, 2, "A reward, says you. Rot my boots. Time was, you did a neighbour a good turn and got a drink and a thank-you. Now it's contracts and cuts. {gift}").
bt(q_k_reward, 3, "Listen to it. 'What's in it for me.' The whole world's gone to market. Kindness has a price on it now, and the price keeps climbing. Very well. {gift}").
bt(q_k_reward, 4, "Spit and cinders, the state of things. Nobody lifts a finger these days without something hanging off the end of it. When I was your age we... never mind. {gift}").
bt(q_k_reward, 5, "Of course you want paying. Everybody does. The kobolds rob me, the stairs rob my knees, and now the heroes want their cut. Fine, fine. {gift}").
bt(q_k_reward, 6, "Money, gear, always something. Whatever happened to doing a thing because it's right? Died in the vaults with the rest of the good ideas, I suppose. {gift}").
bt(q_k_reward, 7, "Ah. A mercenary. The world's full of them now, every one with a price and not one with a conscience. Still. {gift}").
bt(q_k_reward_again, 0, "I told you: {gift_short}. My ears work, even if the eye doesn't.").
bt(q_k_reward_again, 1, "{gift_short}. Same as a moment ago. It hasn't grown while we talked.").
bt(q_k_reward_again, 2, "{gift_short}, when my {item} is back on the shelf. Not before.").
bt(q_k_nohaggle, 0, "Haggle? Over a gift? You'll take what I give you, and you'll say thank you. {gift_short}. That's all.").
bt(q_k_nohaggle, 1, "No. That's not a price, it's a present, and presents don't go up. {gift_short}, and be glad of it.").
bt(q_k_nohaggle, 2, "You'll take what I give you. There's nothing better in the back, and there's no coin in the jar for you either.").
bt(q_k_nohaggle, 3, "Spit and cinders, a haggler. It's gear, not a market stall. {gift_short}. Take it or leave it.").
bt(q_k_handed, 0, "My {item}! Bless your boots. And here, as promised: {gift_hand} You've done me a real good turn, and I don't forget those.").
bt(q_k_handed, 1, "Well, rot my... that's it. That's my {item}. {gift_hand} And my thanks, which are rarer.").
bt(q_k_handed, 2, "There it is, safe home. I'll drink to you tonight, and Wick will pretend not to care. {gift_hand}").
bt(q_k_handed, 3, "You did it. Kobold chief and all, I hope. {gift_hand} You've a friend behind this counter now.").
bt(q_k_surprise, 0, "Hold on, that's my {item}! The kobolds took that. You got it off them without my even asking? Then this is yours: {gift_hand}").
bt(q_k_surprise, 1, "My {item}! I hadn't even told you they took it. Where did you... never mind. {gift_hand}").
bt(q_k_surprise, 2, "Rot my boots, that's my {item}. A kobold gang lifted it two nights back, and here you are with it, unasked. {gift_hand}").
bt(q_k_paid, 0, "You've had your reward: the gear from the back. I'm old, not forgetful.").
bt(q_k_paid, 1, "Paid in steel and thanks, friend. There's no coin owed on top of it.").
bt(q_k_paid, 2, "You've had the best thing in my back room. If you want coin, sell your stories to someone else.").
% (the gear, offered and handed over, by class: a dead delver's, he says)
ql(kgift(corwin_plate), 0, "There's a suit of plate in the back room, off a delver who won't be needing it. Good steel, well kept. Bring my {item} home and it's yours.").
ql(kgift(corwin_plate), 1, "In the back there's plate armour, a dead man's, oiled every spring. It's kept someone alive before. Bring back my {item} and it's yours.").
ql(kgift(summon), 0, "There's a page in the back, torn from a dead delver's notebook. One word on it. Say it, and something answers from the deep and stands with you a while. Bring back my {item} and the page is yours.").
ql(kgift(summon), 1, "You're a wizard; you'll want a spell. I've a page from a dead man's notebook with one word on it: Summon. It calls something up out of the dark to fight at your side. Fetch my {item} and it's yours.").
ql(kgift(corwin_spear), 0, "There's a throwing spear on the wall behind me, a dead delver's. It flies true. Bring back my {item} and it's yours.").
ql(kgift(corwin_spear), 1, "See that javelin on the wall? Its owner won't want it back. Lovely balance. It's yours for my {item}.").
ql(kgift(none), 0, "There's something in the back room you can have. Bring my {item} home first.").
ql(khand(corwin_plate), 0, "Here's the plate from the back. Its owner won't miss it. Wear it well.").
ql(khand(corwin_plate), 1, "Take the plate. It fits like it was waiting for you.").
ql(khand(summon), 0, "Here: the page with the word on it. Say it when you need a friend.").
ql(khand(summon), 1, "Take the page. One word. Whatever answers, it's on your side.").
ql(khand(corwin_spear), 0, "Take the spear down off the wall. It's yours. It flies true.").
ql(khand(corwin_spear), 1, "The javelin's yours. Don't lose it down a hole.").
ql(khand(none), 0, "Take what you like from the back room. You've earned it.").
% quest 2: asked to be paid for his brother - angrier than before, and fifty gold, flat; no friendship for it
bt(q_c_reward, 0, "You want paying. For carrying my dead brother home. Damn me, I knew the world had gone sour, but not this sour. ... Fifty gold. That's all, and don't you dare haggle.").
bt(q_c_reward, 1, "A reward. For Corwin. Is there nothing left in this world that isn't for sale? Rot and ruin, I thought you were better than that. Fifty gold when he's home, and not a copper more.").
bt(q_c_reward, 2, "Bloody hell. A man asks you to bring his brother home and you ask what it pays. What happened to people? ... Fifty gold. You'll get your fifty, and that's the end of it.").
bt(q_c_reward, 3, "Have you no shame? None at all? ... Fine. Fifty gold, counted out when he's home. Don't ask me for anything else.").
bt(q_c_reward, 4, "Spit and cinders. My own brother, and you want a fee. In my day you'd have been thrown down the stairs for asking. Fifty gold. Take it or don't go.").
bt(q_c_reward_again, 0, "Fifty gold. You heard me the first time.").
bt(q_c_reward_again, 1, "Fifty. When he's home. That's the whole of it.").
bt(q_c_reward_again, 2, "I said fifty. I'm ashamed I said anything.").
bt(q_c_handed, 0, "That's... let me see him. Aye. That's Corwin. That's the buckle I made him. Twelve years, you old fool. Twelve years and not a word. ... Thank you. I'll bury him this evening, by the leak where the water comes in from outside; it's the nearest thing to sky down here. I'll not forget this, friend. Not ever.").
bt(q_c_handed, 1, "Corwin. Oh, Corwin. ... Sorry. Give me a moment. ... There. You've brought my brother home, and you never asked a copper for it. I'll put him in the ground tonight and say the words our mother said for our father, and then I'll put out that lamp. Whatever I have is yours to ask for.").
bt(q_c_handed, 2, "So the warden gave him up. Or you made it. Either way, he's here. ... Help me lay him on the cot. Gently. He always said he'd come back up those stairs singing. Well. He came back. Thank you, friend. I mean that more than I've meant anything in twelve years.").
bt(q_c_handed, 3, "Is that... you found him. Without my even asking, you found him. ... I'd given up hope and then given up giving up. Thank you. I'll bury him tonight, by the leak, and I'll sleep, I think, for the first time in twelve years.").
bt(q_c_handed, 4, "That's him. That's Corwin. ... Here. Fifty gold, as agreed. Count it if you like. Now leave me with him a while.").
bt(q_c_handed, 5, "Corwin. ... Your fifty's on the counter. Take it. I'll bury him myself tonight, by the leak. Go on.").
bt_when(q_c_done_talk, 3, bury_q). bt_when(q_c_done_talk, 4, bury_q).
q_holds(bury_q) :- bw(_, W), burial_w(W).
bt_when(q_c_handed, 0, not_haggled). bt_when(q_c_handed, 1, not_haggled). bt_when(q_c_handed, 2, not_haggled).
bt_when(q_c_handed, 3, not_haggled). bt_when(q_c_handed, 3, untold). bt_when(q_c_handed, 0, told). bt_when(q_c_handed, 1, told).
bt_when(q_c_handed, 2, told). bt_when(q_c_handed, 4, haggled). bt_when(q_c_handed, 5, haggled).

% ---------------------------------------------------------------- the words: opening up, and the back room
bt(q_open_unlock, 0, "Sit down, friend. There's a thing I should have told you, and a thing I should show you.").
bt(q_open_unlock, 1, "Come in. Shut the door. I've been meaning to talk to you properly.").
bt(q_unlock, 0, "Before anything else, friend: you've earned the truth. That gear I gave you for the kobold job wasn't a stranger's. It was Corwin's. He left it here the day he went down for the last time, because he said it slowed him. I couldn't say so then. I can now. And there's more: I keep a back room for the few I trust. A smith's work on your armour, a master's edge for your weapon, and the strong red. They're for sale to you now. Ask.").
bt(q_unlock, 1, "Hear me a moment. The plate, the page, the spear - whichever I gave you - was Corwin's. Twenty years we went down together; he did the singing, I carried the rope. I never told anyone his things were in my back room. Now you know. And since you do: I've special wares for friends. Armour work, a master's edge, a strong healing draught. Ask, and they're yours at a fair price.").
bt(q_unlock, 2, "You've been good to me, and to him. So here's my story, short: two brothers, twenty years of stairs, one came back. The gear I paid you with for the kobolds was Corwin's; I wanted it carried by someone who'd earn it, and you did. One more thing. From now on I'll show you my special wares: a smith's work on your armour, a master's edge, the strong red. Ask for them.").
bt(q_special_locked, 0, "Back-room stock? That's for friends. Ask me again when I know you better.").
bt(q_special_locked, 1, "I don't sell that to just anyone. Maybe one day. Not today.").
bt(q_special_locked, 2, "There are things in the back I keep for the few I trust. You're not there yet.").
bt(q_special_full, 0, "That's as good as I can make it. Any more and I'd be spoiling it.").
bt(q_special_full, 1, "No more. I've done all the work it'll take. Go and use it.").
kq_kind(q_special_locked). kq_kind(q_special_full).
swear_quiet(q_unlock).
bt(q_c_done_thanks, 0, "Thank you. He's home. That's what matters, in the end.").
bt(q_c_done_thanks, 1, "Kind of you. I'm sad, aye. But it's a clean kind of sad, now. Not the waiting kind.").
bt(q_c_done_thanks, 2, "Thank you, friend. Twelve years of a lamp in the window, and now I can put it out. That's a mercy, not a loss.").
swear_quiet(q_c_done_thanks).
% (a line his quests or his life down here answered well: the talk flows, as with the memory's answers)
flowing :- q_best(M), move(M), \+ q_sour(M).
q_sour(q_k_lie). q_sour(q_c_lie). q_sour(q_special_locked). q_sour(q_k_nohaggle). q_sour(q_c_nohaggle). q_sour(q_c_reward).
% the gear's past, asked after: a dead delver's - until he has opened up; then Corwin's
bt(q_k_gift_whose, 0, "A dead delver's. Someone who went down and didn't need it after. I'll tell you whose, one day.").
bt(q_k_gift_whose, 1, "Whose? Someone who'd want it used. That's all you get for now.").
bt(q_k_gift_whose, 2, "Corwin's. He left it in my back room the day he went down for the last time. Now it's yours, and he'd be glad.").
bt(q_k_gift_whose, 3, "My brother's. I couldn't say it when I gave it you. I can now. Wear it like he did: loud.").
bt_when(q_k_gift_whose, 0, locked). bt_when(q_k_gift_whose, 1, locked). bt_when(q_k_gift_whose, 2, unlocked_shop). bt_when(q_k_gift_whose, 3, unlocked_shop).
q_holds(locked) :- \+ unlocked.
q_holds(unlocked_shop) :- unlocked.
% (a reward asked for his brother after he came home for nothing: nothing taken back, nothing paid)
bt(q_c_after_reward, 0, "You brought him home for nothing. Don't spoil it now. You've a friend here; that's worth more than fifty.").
bt(q_c_after_reward, 1, "Paid? You've been paid, friend: you've my thanks and my door. Leave it at that.").
bt(q_c_after_reward, 2, "No coin for that one. You did it because it was right, and I'll remember it longer than I'd remember any fee.").
% (asked for a reward before he told what was taken: the story and the gear together)
bt(q_k_story_reward, 0, "A reward? Let me tell you the job first. Kobolds, a gang of them with a chief, took {item_long}. {item_why} As for what's in it for you: {gift}").
bt(q_k_story_reward, 1, "Kobolds robbed me, that's the job: {item_long}, gone with their chief. {item_why} Pay? {gift}").
bt(q_k_story_reward, 2, "Straight to the point. Fine. A kobold gang has {item_long}; their chief carries it. {item_why} And for your trouble: {gift}").
swear_quiet(q_c_after_reward).
% the gear of quest 1, described (gear agent's notes): a dead delver's - until he has opened up; then Corwin's
bt(q_k_gift_desc, 0, "That spear? Ash shaft, iron head, balanced so it wants to leave your hand. It flies true. Its owner won't be needing it; he'd want it thrown at something that deserves it.").
bt(q_k_gift_desc, 1, "Corwin's. He loved that spear more than he loved most people. It flies true, and it never once let him down. See it doesn't let you down either.").
bt(q_k_gift_desc, 2, "Good plate. Heavy, honest, dented in all the right places. It's kept somebody alive a long while. It'll do the same for you, if you let it take the knocks.").
bt(q_k_gift_desc, 3, "Corwin's plate. He wore it on every stair for twenty years and laughed inside it. It takes a beating and gives some back. Wear it like he did.").
bt(q_k_gift_desc, 4, "One word on a torn page. Say it, and something answers from below and stands with you a while. Don't ask me what; it was never the same thing twice, I'm told.").
bt(q_k_gift_desc, 5, "Corwin's word. He'd shout it like a greeting, and something would come up out of the dark to stand by him. Never the same thing twice. He found that funny.").
bt(q_k_gift_desc, 6, "Something from the back room. Use it well.").
bt_when(q_k_gift_desc, 0, class(barbarian)). bt_when(q_k_gift_desc, 0, locked). bt_when(q_k_gift_desc, 1, class(barbarian)). bt_when(q_k_gift_desc, 1, unlocked_shop).
bt_when(q_k_gift_desc, 2, class(knight)). bt_when(q_k_gift_desc, 2, locked). bt_when(q_k_gift_desc, 3, class(knight)). bt_when(q_k_gift_desc, 3, unlocked_shop).
bt_when(q_k_gift_desc, 4, class(wizard)). bt_when(q_k_gift_desc, 4, locked). bt_when(q_k_gift_desc, 5, class(wizard)). bt_when(q_k_gift_desc, 5, unlocked_shop).
bt_when(q_k_gift_desc, 6, no_class).
