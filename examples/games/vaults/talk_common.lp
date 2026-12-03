% talk_common.lp - what any character's questions are made of (talk_qa.lp): the words that
% ask (is, do, can ...), properties and their opposites, relations and their verb forms, and
% common knowledge of a fantasy world that a character may add to or overrule (not(T)).

% ---------------------------------------------------------------- the words that ask
lex(is, aux). lex(are, aux). lex(am, aux). lex(was, aux). lex(were, aux). lex(do, aux). lex(does, aux).
lex(did, aux). lex(can, aux). lex(could, aux). lex(have, aux). lex(has, aux). lex(will, aux). lex(would, aux).
lex(shall, aux). lex(should, aux). lex(must, aux). lex(may, aux). lex(might, aux). lex(art, aux). lex(dost, aux).
lex(doth, aux). lex(hast, aux). lex(hath, aux). lex(wilt, aux). lex(canst, aux). lex(r, aux).
lex('isn\'t', aux). lex(isnt, aux). lex('aren\'t', aux). lex(arent, aux). lex('wasn\'t', aux). lex('weren\'t', aux).
lex('don\'t', aux). lex('doesn\'t', aux). lex(doesnt, aux). lex('didn\'t', aux). lex(didnt, aux). lex('can\'t', aux).
lex('haven\'t', aux). lex('hasn\'t', aux). lex('won\'t', aux). lex('wouldn\'t', aux). lex('couldn\'t', aux).
lex('isn\'t', neg). lex(isnt, neg). lex('aren\'t', neg). lex(arent, neg). lex('doesn\'t', neg). lex(doesnt, neg).
lex('didn\'t', neg). lex(didnt, neg). lex('haven\'t', neg). lex('hasn\'t', neg). lex('wasn\'t', neg).
lex(think, rel(thinks)). lex(thoughts, rel(thinks)). lex(opinion, rel(thinks)).

% ---------------------------------------------------------------- properties (and opposites)
lex(dangerous, prop(dangerous)). lex(danger, prop(dangerous)). lex(deadly, prop(dangerous)). lex(risky, prop(dangerous)).
lex(perilous, prop(dangerous)). lex(dangerus, prop(dangerous)). lex(scary, prop(dangerous)). lex(harmful, prop(dangerous)).
lex(safe, prop(safe)). lex(harmless, prop(safe)). lex(secure, prop(safe)).
lex(alive, prop(alive)). lex(living, prop(alive)). lex(dead, prop(dead)). lex(died, prop(dead)).
lex(lonely, prop(lonely)). lex(alone, prop(lonely)). lex(lonley, prop(lonely)).
lex(afraid, prop(afraid)). lex(scared, prop(afraid)). lex(frightened, prop(afraid)). lex(fearful, prop(afraid)).
lex(brave, prop(brave)). lex(fearless, prop(brave)). lex(courageous, prop(brave)).
lex(big, prop(big)). lex(large, prop(big)). lex(huge, prop(big)). lex(giant, prop(big)). lex(tall, prop(big)).
lex(small, prop(small)). lex(tiny, prop(small)). lex(little, prop(small)).
lex(strong, prop(strong)). lex(tough, prop(strong)). lex(powerful, prop(strong)). lex(weak, prop(weak)).
lex(fast, prop(fast)). lex(quick, prop(fast)). lex(slow, prop(slow)).
lex(rich, prop(rich)). lex(wealthy, prop(rich)). lex(poor, prop(poor)). lex(broke, prop(poor)).
lex(happy, prop(happy)). lex(glad, prop(happy)). lex(content, prop(happy)). lex(sad, prop(sad)). lex(unhappy, prop(sad)).
lex(old, prop(old)). lex(ancient, prop(old)). lex(young, prop(young)).
lex(deep, prop(deep)). lex(dark, prop(dark)). lex(hot, prop(hot)). lex(warm, prop(hot)). lex(cold, prop(cold)).
lex(clever, prop(clever)). lex(smart, prop(clever)). lex(wise, prop(clever)). lex(stupid, prop(stupid)). lex(dumb, prop(stupid)).
lex(evil, prop(evil)). lex(wicked, prop(evil)). lex(bad, prop(evil)). lex(friendly, prop(friendly)). lex(nice, prop(friendly)).
lex(real, prop(real)). lex(true, prop(real)). lex(fake, prop(fake)). lex(lying, prop(fake)).
lex(married, prop(married)). lex(single, prop(single)). lex(hungry, prop(hungry)). lex(tired, prop(tired)).
lex(magic, prop(magic)). lex(magical, prop(magic)). lex(enchanted, prop(magic)). lex(busy, prop(busy)). lex(open, prop(open)).
lex(lucky, prop(lucky)). lex(unlucky, prop(unlucky)). lex(honest, prop(honest)). lex(fair, prop(honest)).
lex(hurt, prop(hurt)). lex(wounded, prop(hurt)). lex(injured, prop(hurt)). lex(healthy, prop(healthy)).
antonym(dangerous, safe). antonym(alive, dead). antonym(afraid, brave). antonym(big, small). antonym(strong, weak).
antonym(fast, slow). antonym(rich, poor). antonym(happy, sad). antonym(old, young). antonym(hot, cold).
antonym(clever, stupid). antonym(evil, friendly). antonym(real, fake). antonym(married, single). antonym(lucky, unlucky).
antonym(hurt, healthy). antonym(lonely, happy).
attr_word(dangerous, "dangerous"). attr_word(afraid, "afraid").

% ---------------------------------------------------------------- relations, and their verbs
lex(love, rel(likes)). lex(loves, rel(likes)). lex(enjoy, rel(likes)). lex(fond, rel(likes)).
lex(hate, rel(dislikes)). lex(hates, rel(dislikes)). lex(dislike, rel(dislikes)). lex(loathe, rel(dislikes)).
lex(fear, rel(fears)). lex(fears, rel(fears)).
lex(own, rel(has)). lex(owns, rel(has)).
lex(live, rel(lives_in)). lex(lives, rel(lives_in)). lex(dwell, rel(lives_in)). lex(dwells, rel(lives_in)).
lex(guard, rel(guards)). lex(guards, rel(guards)). lex(protect, rel(guards)). lex(protects, rel(guards)).
lex(eat, rel(eats)). lex(eats, rel(eats)). lex(kill, rel(killed)). lex(killed, rel(killed)). lex(kills, rel(killed)).
lex(miss, rel(misses)). lex(misses, rel(misses)). lex(trust, rel(trusts)). lex(trusts, rel(trusts)).
lex(made, rel(made)). lex(make, rel(made)). lex(built, rel(built)). lex(build, rel(built)).
lex(found, rel(found)). lex(find, rel(found)). lex(took, rel(took)). lex(stole, rel(took)).
lex(believe, rel(believes_in)). lex(pray, rel(believes_in)).
verb(likes, "likes", "like"). verb(dislikes, "dislikes", "dislike"). verb(fears, "fears", "fear").
verb(has, "has", "have"). verb(wants, "wants", "want"). verb(lives_in, "lives in", "live in").
verb(guards, "guards", "guard"). verb(eats, "eats", "eat"). verb(killed, "killed", "killed").
verb(misses, "misses", "miss"). verb(trusts, "trusts", "trust"). verb(made, "made", "made").
verb(built, "built", "built"). verb(found, "found", "found"). verb(took, "took", "took").
verb(on_level, "lives on level", "live on level"). verb(believes_in, "believes in", "believe in").
verb(sells, "sells", "sell"). verb(thinks, "thinks of", "think of").
antonym(likes, dislikes).

% ---------------------------------------------------------------- common knowledge
f(isa(player, adventurer)).
name(adventurer, "adventurer", "adventurers").
name(potion, "a healing potion", "healing potions"). name(blade, "a finer blade", "finer blades").
f(prop(potion, magic)). f(rel(potion, heals, player)). verb(heals, "heals", "heal").
d(prop(player, hurt), []) :- hurt.
d(prop(player, healthy), []) :- pc(_, HP, Max, _, _), HP * 2 > Max.
d(isa(player, C), []) :- pc(C, _, _, _, _).
d(prop(player, rich), [rel(player, has, gold(G))]) :- pc(_, _, _, G, _), G >= 100.
d(prop(player, poor), [rel(player, has, gold(G))]) :- pc(_, _, _, G, _), G < 10.
says(rel(player, has, gold(G)), S) :- pc(_, _, _, G, _), atomic_list_concat(["you have ", G, " gold"], S).
name(knight, "knight", "knights"). name(wizard, "wizard", "wizards"). name(barbarian, "barbarian", "barbarians").

% ---------------------------------------------------------------- degrees: worse, worst, most
lex(worse, cmp(dangerous)). lex(scarier, cmp(dangerous)). lex(deadlier, cmp(dangerous)). lex(harder, cmp(dangerous)).
lex(tougher, cmp(strong)). lex(stronger, cmp(strong)). lex(weaker, cmp(safe)). lex(easier, cmp(safe)).
lex(bigger, cmp(big)). lex(larger, cmp(big)). lex(smaller, cmp(small)). lex(faster, cmp(fast)). lex(quicker, cmp(fast)).
lex(worst, sup(dangerous)). lex(scariest, sup(dangerous)). lex(deadliest, sup(dangerous)). lex(hardest, sup(dangerous)).
lex(toughest, sup(strong)). lex(strongest, sup(strong)). lex(weakest, sup(safe)). lex(easiest, sup(safe)).
lex(biggest, sup(big)). lex(largest, sup(big)). lex(smallest, sup(small)). lex(fastest, sup(fast)).
lex(age, w(age)).

% ordinals (of levels and floors)
lex(first, ord(1)). lex(second, ord(2)). lex(third, ord(3)). lex(fourth, ord(4)). lex(fifth, ord(5)). lex('1st', ord(1)).
lex(sixth, ord(6)). lex(bottom, ord(5)). lex(last, ord(5)).
