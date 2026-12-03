% talk_lexicon.lp - the general lexicon of talk_core.lp: a word and one of its senses, lex(Word,
% Sense). Senses gather synonyms, so that what is learned of one word holds for the others;
% a character adds its own (names, places, its wares). A seed, grown by distillation
% (bench/talk_distill: words players use, sorted by the senses the oracle gave them).

% greeting and parting, thanks and please
lex(hello, greet_w). lex(hi, greet_w). lex(hey, greet_w). lex(greetings, greet_w). lex(howdy, greet_w).
lex(hail, greet_w). lex(morning, greet_w). lex(evening, greet_w). lex(yo, greet_w). lex(hiya, greet_w).
lex(salutations, greet_w). lex(ahoy, greet_w). lex(afternoon, greet_w).
lex(bye, bye_w). lex(goodbye, bye_w). lex(farewell, bye_w). lex(later, bye_w). lex(cya, bye_w).
lex(leaving, bye_w). lex(leave, bye_w). lex(go, go_w). lex(going, go_w). lex(off, go_w). lex(adieu, bye_w).
lex(thanks, thanks_w). lex(thank, thanks_w). lex(thx, thanks_w). lex(cheers, thanks_w). lex(grateful, thanks_w).
lex(appreciate, thanks_w). lex(please, please_w). lex(pls, please_w). lex(kindly, please_w).

% questions
lex(what, wh(what)). lex(whats, wh(what)). lex('what\'s', wh(what)). lex(who, wh(who)). lex(whos, wh(who)).
lex('who\'s', wh(who)). lex(why, wh(why)). lex(how, wh(how)). lex(hows, wh(how)). lex('how\'s', wh(how)).
lex(where, wh(where)). lex(when, wh(when)). lex(which, wh(which)).
lex(much, much_w). lex(many, much_w).

% buying and the price of things
lex(cost, price_w). lex(costs, price_w). lex(price, price_w). lex(prices, price_w). lex(charge, price_w).
lex(worth, price_w). lex(pay, pay_w). lex(paying, pay_w). lex(gold, gold_w). lex(coins, gold_w). lex(coin, gold_w).
lex(expensive, dear_w). lex(pricey, dear_w). lex(steep, dear_w). lex(costly, dear_w). lex(robbery, dear_w).
lex(cheap, cheap_w). lex(cheaper, cheap_w). lex(discount, cheap_w). lex(lower, cheap_w). lex(less, cheap_w).
lex(bargain, cheap_w). lex(haggle, cheap_w). lex(offer, offer_w). lex(give, give_w).
lex(buy, buy_w). lex(purchase, buy_w). lex(take, buy_w). lex(want, want_w). lex(need, want_w). lex(get, buy_w).
lex(like, like_w). lex('i\'ll', will_w). lex(ill, will_w). lex(will, will_w). lex(would, will_w). lex('i\'d', will_w).
lex(sell, sell_w). lex(selling, sell_w). lex(sells, sell_w). lex(wares, sell_w). lex(goods, sell_w).
lex(stock, sell_w). lex(shop, sell_w). lex(store, sell_w). lex(items, sell_w). lex(merchandise, sell_w).
lex(have, have_w). lex(got, have_w). lex(carry, have_w).

% yes and no, and not
lex(yes, yes_w). lex(yeah, yes_w). lex(yep, yes_w). lex(yup, yes_w). lex(sure, yes_w). lex(ok, yes_w).
lex(okay, yes_w). lex(deal, yes_w). lex(agreed, yes_w). lex(alright, yes_w). lex(fine, yes_w). lex(aye, yes_w).
lex(certainly, yes_w). lex(absolutely, yes_w). lex(done, yes_w).
lex(no, no_w). lex(nope, no_w). lex(nah, no_w). lex(nay, no_w).
lex(not, neg). lex(never, neg). lex('don\'t', neg). lex(dont, neg). lex('won\'t', neg). lex(wont, neg).
lex('can\'t', neg). lex(cant, neg). lex(nothing, neg).
lex(maybe, maybe_w). lex(perhaps, maybe_w).

% who is who
lex(you, you). lex(your, you). lex(yours, you). lex(yourself, you). lex(ya, you). lex(u, you).
lex(i, me). lex(me, me). lex(my, me). lex(mine, me). lex(im, me). lex('i\'m', me).
lex(name, name_w). lex(called, name_w). lex(named, name_w).
lex(story, self_w). lex(life, self_w). lex(past, self_w). lex(history, self_w). lex(background, self_w).
lex(eye, eye_w).
lex(tell, tell_w). lex(know, tell_w). lex(about, about_w). lex(heard, tell_w). lex(explain, tell_w).
lex(rumour, tell_w). lex(rumours, tell_w). lex(rumor, tell_w). lex(rumors, tell_w). lex(news, tell_w).

% help
lex(help, help_w). lex(advice, help_w). lex(hint, help_w). lex(tip, help_w). lex(tips, help_w).
lex(suggest, help_w). lex(recommend, help_w). lex(should, help_w). lex(survive, help_w). lex(careful, help_w).

% feelings: insults and praise, how one is
lex(idiot, insult_w). lex(fool, insult_w). lex(stupid, insult_w). lex(ugly, insult_w). lex(thief, insult_w).
lex(cheat, insult_w). lex(crook, insult_w). lex(liar, insult_w). lex(scam, insult_w). lex(swindler, insult_w).
lex(hate, insult_w). lex(shut, insult_w). lex(dumb, insult_w). lex(old, old_w). lex(rip, insult_w).
lex(nice, praise_w). lex(great, praise_w). lex(kind, praise_w). lex(friend, praise_w). lex(wonderful, praise_w).
lex(brilliant, praise_w). lex(love, praise_w). lex(good, good_w). lex(best, praise_w). lex(fine, good_w).
lex(awesome, praise_w). lex(amazing, praise_w). lex(handsome, praise_w). lex(honest, praise_w).
lex(doing, doing_w). lex(feeling, doing_w). lex(feel, doing_w). lex(well, good_w).
lex(weather, small_w). lex(rain, small_w). lex(cold, small_w). lex(dark, small_w). lex(quiet, small_w).
lex(day, small_w). lex(busy, small_w). lex(lonely, small_w).

% pointing back
lex(it, anaphor). lex(that, anaphor). lex(this, anaphor). lex(them, anaphor). lex(those, anaphor).
lex(these, anaphor). lex(one, num(1)). lex(ones, anaphor).

% numbers
lex(two, num(2)). lex(three, num(3)). lex(four, num(4)). lex(five, num(5)). lex(six, num(6)).
lex(seven, num(7)). lex(eight, num(8)). lex(nine, num(9)). lex(ten, num(10)). lex(twenty, num(20)).
lex(thirty, num(30)). lex(forty, num(40)). lex(fifty, num(50)). lex(couple, num(2)). lex(pair, num(2)).
lex(few, num(3)). lex(dozen, num(12)). lex(hundred, num(100)).

% things for sale anywhere (a character says which it has: ware/1)
lex(potion, item(potion)). lex(potions, item(potion)). lex(flask, item(potion)). lex(flasks, item(potion)).
lex(healing, item(potion)). lex(heal, item(potion)). lex(elixir, item(potion)). lex(draught, item(potion)).
lex(brew, item(potion)). lex(remedy, item(potion)). lex(medicine, item(potion)). lex(bottle, item(potion)).
lex(blade, item(blade)). lex(blades, item(blade)). lex(sword, item(blade)). lex(swords, item(blade)).
lex(weapon, item(blade)). lex(weapons, item(blade)). lex(steel, item(blade)). lex(sharpen, item(blade)).
lex(whetstone, item(blade)). lex(edge, item(blade)). lex(upgrade, item(blade)). lex(finer, item(blade)).

% being hurt (in a shop: wanting healing)
lex(hurt, hurt_w). lex(wounded, hurt_w). lex(injured, hurt_w). lex(bleeding, hurt_w). lex(dying, hurt_w).
lex(weak, hurt_w). lex(sick, hurt_w). lex(poisoned, hurt_w). lex(health, hurt_w).

% phrases: words(Word, Word, Sense), words(Word, Word, Word, Sense) - a sense of the whole
words(so, long, bye_w). words(see, you, bye_w). words(be, seeing, bye_w). words(take, care, bye_w).
words(gotta, run, bye_w). words(gotta, go, bye_w). words(must, go, bye_w). words(fare, well, bye_w).
words(au, revoir, bye_w). words(good, night, bye_w). words(im, out, bye_w).
words('i\'m', out, bye_w). words(until, next, bye_w). words(next, time, bye_w). words(be, off, bye_w).
words(well, met, greet_w). words(good, morrow, greet_w). words(what, ho, greet_w). words(how, do, you, greet_w).
words(anybody, home, greet_w). words(anyone, here, greet_w).
words(shake, on, it, yes_w). words(take, my, coin, yes_w). words(take, my, money, yes_w). words(here, is, my, yes_w).
words(you, have, a, yes_w). words('it\'s', a, deal, yes_w). words(sounds, good, yes_w). words(why, not, yes_w).
words(no, thank, you, no_w). words(no, thanks, no_w). words(not, today, no_w). words(forget, it, no_w).
words(keep, it, no_w). words(pass, on, no_w). words(never, mind, no_w).
words(a, little, cheap_w). words(bit, less, cheap_w). words(more, off, cheap_w). words(come, down, cheap_w).
words(too, much, dear_w). words(too, rich, dear_w). words(rip, off, dear_w). words(killing, me, dear_w).
words(how, much, price_w). words(what, for, price_w). words(go, for, price_w).
words(saved, my, life, thanks_w). words(much, obliged, thanks_w). words(bless, you, thanks_w).
words(bless, thee, thanks_w). words(owe, you, thanks_w).
words(shut, up, insult_w). words(get, lost, insult_w). words(hurry, up, insult_w). words(move, it, insult_w).
words(heard, of, tell_w). words(know, of, tell_w). words(what, of, tell_w). words(what, about, tell_w).

% parting slang
lex(peace, bye_w). lex(peaceout, bye_w). lex(laters, bye_w). lex(ciao, bye_w). lex(gtg, bye_w). lex(bai, bye_w).
lex(y, yes_w). lex(ye, yes_w). lex(k, yes_w). lex(kk, yes_w).
words(magic, drink, item(potion)). words(red, drink, item(potion)). words(healing, drink, item(potion)). lex(les, cheap_w). lex(cheeper, cheap_w).
lex(bloodied, hurt_w). lex(bleed, hurt_w). lex(bloody, hurt_w). lex(clawed, hurt_w). lex(bitten, hurt_w).
