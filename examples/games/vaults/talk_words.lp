% talk_words.lp - word lists every character shares (talk_core.lp includes it): one place, so the
% rules and the trainers read the same lists.
%
%   stop_w(W, Kind)   words too common to tell one line from another. dull: the question's filler
%                     (talk_qa.lp's dull_q/1: not a word to match a fact by, nor a "you said ..."
%                     by); plain: the rest of the records' stop list (talk_know.lp's k_stop/1 is
%                     both kinds). bench/talk_mem_train.py parses this file: a memory group's words
%                     (gword/2) leave out every stop_w, as the line's words (k_cw/1) do.
%   world_w(W)        words of the vaults a player uses, known as they are: never mended to
%                     another word ("level" is not "leave"), though no character has a topic for them
%   aspect_w(W)       words that ask an aspect of a thing the records may miss (where, why, alive,
%                     what one thinks ...): with none, a plain question of a thing goes to the
%                     records before the case memory (talk_know.lp)
%   trade_talk_w(W)   words of buying and selling: a character with no wares answers them with its
%                     "I do not trade" (talk_core.lp)

stop_w(that, dull). stop_w(this, dull). stop_w(what, dull). stop_w(with, dull). stop_w(have, dull).
stop_w(does, dull). stop_w(were, dull). stop_w(your, dull). stop_w(they, dull). stop_w(there, dull).
stop_w(about, dull). stop_w(thou, dull). stop_w(thee, dull). stop_w(thine, dull). stop_w(didst, dull).
stop_w(dost, dull). stop_w(ever, dull). stop_w(still, dull). stop_w(would, dull). stop_w(could, dull).
stop_w(should, dull). stop_w(from, dull). stop_w(them, dull). stop_w(been, dull).
stop_w(told, plain). stop_w(tell, plain). stop_w(know, plain). stop_w(said, plain). stop_w(where, plain).
stop_w(when, plain). stop_w(which, plain). stop_w(happen, plain). stop_w(happened, plain).
stop_w(really, plain). stop_w(true, plain). stop_w(down, plain). stop_w(here, plain). stop_w(then, plain).
stop_w('ain\'t', plain). stop_w(aint, plain). stop_w(also, plain). stop_w('aren\'t', plain).
stop_w(arent, plain). stop_w(came, plain). stop_w('can\'t', plain). stop_w(cant, plain). stop_w(come, plain).
stop_w('couldn\'t', plain). stop_w(couldnt, plain). stop_w('didn\'t', plain). stop_w(didnt, plain).
stop_w('don\'t', plain). stop_w(dont, plain). stop_w(even, plain). stop_w(find, plain). stop_w(found, plain).
stop_w(gave, plain). stop_w(give, plain). stop_w(goes, plain). stop_w(going, plain). stop_w(gone, plain).
stop_w(good, plain). stop_w('hasn\'t', plain). stop_w(hasnt, plain). stop_w('haven\'t', plain).
stop_w(havent, plain). stop_w(into, plain). stop_w('isn\'t', plain). stop_w(isnt, plain).
stop_w(just, plain). stop_w(like, plain). stop_w(look, plain). stop_w(made, plain). stop_w(make, plain).
stop_w(many, plain). stop_w(more, plain). stop_w(most, plain). stop_w(much, plain). stop_w(only, plain).
stop_w(over, plain). stop_w(says, plain). stop_w('shouldn\'t', plain). stop_w(shouldnt, plain).
stop_w(some, plain). stop_w(take, plain). stop_w(than, plain). stop_w(took, plain). stop_w(very, plain).
stop_w(want, plain). stop_w('wasn\'t', plain). stop_w(wasnt, plain). stop_w(well, plain).
stop_w('weren\'t', plain). stop_w(werent, plain). stop_w(while, plain). stop_w(will, plain).
stop_w('won\'t', plain). stop_w(wont, plain). stop_w('wouldn\'t', plain). stop_w(wouldnt, plain).

world_w(level). world_w(ghoul). world_w(ghouls). world_w(skeleton). world_w(skeletons).
world_w(ogre). world_w(ogres). world_w(wraith). world_w(wraiths). world_w(chest).
world_w(exit). world_w(loot). world_w(potion). world_w(potions). world_w(diary). world_w(boring).
world_w(inn). world_w(safer). world_w(paint). world_w(sleep). world_w(nightmare). world_w(nightmares).

aspect_w(where). aspect_w(when). aspect_w(how). aspect_w(why). aspect_w(far). aspect_w(long).
aspect_w(alive). aspect_w(dead). aspect_w(think). aspect_w(feel). aspect_w(like). aspect_w(worse).
aspect_w(better). aspect_w(which). aspect_w(old). aspect_w(big). aspect_w(heavy). aspect_w(look).
aspect_w(seen). aspect_w(see). aspect_w(miss). aspect_w(love). aspect_w(hate). aspect_w(fear). aspect_w(afraid).
aspect_w(who). aspect_w(whom). aspect_w(whose). aspect_w(many). aspect_w(whither). aspect_w(whence).
aspect_w(bane). aspect_w(weakness). aspect_w(weak).

trade_talk_w(buy). trade_talk_w(sell). trade_talk_w(price). trade_talk_w(cost). trade_talk_w(gold). trade_talk_w(coin).
trade_talk_w(coins). trade_talk_w(trade). trade_talk_w(pay). trade_talk_w(much). trade_talk_w(give). trade_talk_w(swap).
