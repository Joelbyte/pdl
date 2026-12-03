% brannoc_world.lp - what Brannoc knows, as facts and rules (talk_qa.lp answers from them):
% the things of his world and their names, what is true of them and why, what he thinks of
% them, and the sentences he says some of them with. His canned lines (knows/2) are the
% colour; these are what lets him answer what nobody wrote a line for.

here_is(shop). here_w(shop).   % ("is it safe here?", "is the shop safe?": his shop)
% ---------------------------------------------------------------- names (singular, plural)
name(self, "I", "I"). name(shop, "my shop", "my shop"). name(brother, "Corwin", "Corwin").
name(warden, "the warden", "the warden"). name(ember, "the ember", "the ember").
name(vaults, "the vaults", "the vaults"). plural(vaults). name(keep, "the keep", "the keep").
name(lord, "Lord Hathe", "Lord Hathe"). name(stairs, "the stairs", "the stairs"). plural(stairs).
name(monsters, "monster", "monsters"). plural(monsters).
name(kobold, "kobold", "kobolds"). name(rat, "rat", "rats"). name(spider, "spider", "spiders").
name(skeleton, "skeleton", "skeletons"). name(ghoul, "ghoul", "ghouls"). name(ogre, "ogre", "ogres").
name(wraith, "wraith", "wraiths"). name(dragons, "dragon", "dragons").
plural(kobold). plural(rat). plural(spider). plural(skeleton). plural(ghoul). plural(ogre). plural(wraith). plural(dragons).
name(cat, "Wick", "Wick"). name(village, "Hollin", "Hollin"). name(eye, "my eye", "my eye").
name(sign, "my sign", "my sign"). name(treasure, "treasure", "treasure"). name(lantern, "Corwin's lantern", "Corwin's lantern").
name(herbwife, "the herb-wife of Hollin", "the herb-wife of Hollin"). name(smith, "the smith", "the smith").
name(delver, "delver", "delvers"). name(person, "person", "people"). name(animal, "animal", "animals").
name(place, "place", "places"). name(undead, "undead thing", "undead things").

% ---------------------------------------------------------------- kinds
f(isa(self, person)). f(isa(brother, person)). f(isa(lord, person)). f(isa(self, delver)). f(isa(brother, delver)).
f(isa(kobold, monsters)). f(isa(rat, monsters)). f(isa(spider, monsters)). f(isa(skeleton, monsters)).
f(isa(ghoul, monsters)). f(isa(ogre, monsters)). f(isa(wraith, monsters)). f(isa(warden, monsters)).
f(isa(skeleton, undead)). f(isa(ghoul, undead)). f(isa(wraith, undead)). f(isa(undead, monsters)).
f(isa(cat, animal)). f(isa(rat, animal)). f(isa(spider, animal)).
f(isa(shop, place)). f(isa(vaults, place)). f(isa(keep, place)). f(isa(village, place)).

% ---------------------------------------------------------------- where things are
f(rel(rat, on_level, 1)). f(rel(kobold, on_level, 1)). f(rel(spider, on_level, 2)). f(rel(skeleton, on_level, 3)).
f(rel(ghoul, on_level, 4)). f(rel(wraith, on_level, 4)). f(rel(ogre, on_level, 4)). f(rel(warden, on_level, 5)).
f(rel(ember, on_level, 5)). f(rel(vaults, under, keep)). f(rel(shop, beside, vaults)). f(rel(village, beside, keep)).
f(rel(self, lives_in, shop)). f(rel(cat, lives_in, shop)). f(rel(lantern, on_level, 5)).
verb(under, "lie under", "lie under"). verb(beside, "is beside", "are beside").
says(rel(vaults, under, keep), "the vaults lie under the old keep, five levels deep").
says(rel(shop, beside, vaults), "my shop is the keep's old storeroom, right beside the vaults' first room").
says(rel(village, beside, keep), "Hollin is an hour up the road from the keep").
says(rel(self, lives_in, shop), "I live here, in the back, behind the counter").
says(rel(cat, lives_in, shop), "Wick lives here with me, under the counter mostly").
says(rel(lantern, on_level, 5), "Corwin's lantern hangs on the stairs of the fifth level").
d(prop(X, deep_dweller), [rel(X, on_level, L)]) :- k(rel(X, on_level, L), _), L >= 4.

% ---------------------------------------------------------------- what things are like
f(prop(monsters, dangerous)).
f(not(prop(rat, dangerous))). says_not(prop(rat, dangerous), "a rat alone is nothing to fear - ten of them is another matter").
f(rel(monsters, wakes_at, sight)). says(rel(monsters, wakes_at, sight), "most of what lives down there sleeps light").
f(prop(shop, unseen)). says(prop(shop, unseen), "not one of them has ever come looking for this room").
d(prop(shop, safe), [rel(monsters, wakes_at, sight), prop(shop, unseen)]).
says(prop(shop, safe), "my shop is safe enough").
f(prop(vaults, dangerous)). f(prop(vaults, deep)). f(prop(vaults, dark)). f(prop(vaults, old)).
f(rel(vaults, has, levels(5))). says(rel(vaults, has, levels(5)), "there are five levels, each worse than the last").
d(prop(X, dangerous), [rel(X, on_level, L), prop(vaults, deeper_worse)]) :- f(rel(X, on_level, L)), L >= 3, \+ f(isa(X, monsters)).
says(prop(vaults, deeper_worse), "the deeper you go, the worse it gets").
f(prop(kobold, pack_hunter)). says(prop(kobold, pack_hunter), "kobolds come in packs - kill one and its cousins come to see why").
f(prop(spider, sneaky)). says(prop(spider, sneaky), "spiders drop from the ceiling, so look up now and then").
f(prop(skeleton, tireless)). says(prop(skeleton, tireless), "skeletons don't tire and they don't bleed").
f(prop(ghoul, fast)). f(prop(ghoul, hungry)). f(prop(ogre, big)). f(prop(ogre, slow)). f(prop(ogre, strong)).
f(prop(wraith, cold)). f(rel(wraith, took, eye)). says(rel(wraith, took, eye), "a wraith on the fourth level took my eye").
f(prop(warden, big)). f(prop(warden, patient)). f(prop(warden, strong)). f(rel(warden, guards, ember)).
f(not(prop(warden, tired))). says_not(prop(warden, tired), "the warden does not sleep and does not tire").
d(prop(warden, slow), [prop(warden, slow_to_turn)]) :- trust_now(K), K >= 4.
says(prop(warden, slow_to_turn), "it is slow to turn, and its front is where it kept Corwin").
f(rel(warden, kept, brother)). says(rel(warden, kept, brother), "the warden kept Corwin, on the fifth level").
f(prop(ember, hot)). f(prop(ember, magic)). f(prop(ember, dangerous)). says(prop(ember, hot), "the ember is a coal that never cools").
f(not(prop(ember, safe))). f(rel(lord, found, ember)). f(rel(lord, built, keep)).
says(rel(lord, found, ember), "Lord Hathe dug for silver under the keep and found the ember instead").
f(rel(lord, dug, vaults)). says(rel(lord, dug, vaults), "the lord dug too deep").
says(prop(ember, magic), "fools think the ember grants wishes").
f(prop(stairs, far)). says(prop(stairs, far), "the stairs down are never close to where you came down - the vaults like you to walk").
f(prop(dragons, unseen)). says(prop(dragons, unseen), "I have never seen a dragon, and I have one book that says they are real").
f(isa(dragons, monsters)).

% ---------------------------------------------------------------- Brannoc himself
f(prop(self, old)). f(rel(self, age, 51)). says(rel(self, age, 51), "I am fifty-one, or fifty-two - I stopped counting").
f(prop(self, one_eyed)). says(prop(self, one_eyed), "I have one eye left, and it is the good one").
f(rel(self, delved, years(20))). says(rel(self, delved, years(20)), "I went down those stairs for twenty years").
f(rel(self, has, cat)). f(rel(self, has, shop)). f(rel(self, has, sign)). f(rel(self, has, books(3))).
says(rel(self, has, books(3)), "I have three books, and I have read them all twice").
f(rel(self, sells, potion)). f(rel(self, sells, blade)).
f(rel(self, brews, potion)). says(rel(self, brews, potion), "I brew my potions myself, from the deep forest's fruit").
f(rel(self, gets_from, delvers)). says(rel(self, gets_from, delvers), "my blades are what delvers bring down, trade, or leave behind").
f(not(prop(self, married))). says_not(prop(self, married), "I am not married - the vaults are a jealous wife").
f(not(prop(self, rich))). says_not(prop(self, rich), "I am not rich - the coin goes back into the stock").
f(prop(self, honest)). says(prop(self, honest), "I charge what it cost me to bring it here, and a little for my trouble").
f(not(prop(self, afraid))). says_not(prop(self, afraid), "I am not afraid - not up here, anyway").
f(prop(self, lonely_sometimes)). says(prop(self, lonely_sometimes), "I have Wick, and the customers, and the ones who come back").
d(prop(self, lonely), [prop(self, lonely_sometimes)]).
f(prop(self, tired)). says(prop(self, tired), "I am always a little tired - the stairs are long, even in memory").
f(rel(self, misses, brother)). says(rel(self, misses, brother), "I miss Corwin every day the stairs are quiet").
f(rel(self, wants, ember_gone)). says(rel(self, wants, ember_gone), "I want the ember thrown in the sea").
f(rel(self, likes, cat)). f(rel(self, likes, quiet)). f(rel(self, likes, books(3))).
d(rel(self, dislikes, X), [isa(X, monsters)]) :- isa_t(X, monsters), X \== rat.
d(rel(self, dislikes, ember), [rel(lord, found, ember), rel(warden, kept, brother)]).
d(rel(self, likes, player), [prop(player, polite)]) :- trust_now(K), K >= 3.
d(rel(self, dislikes, player), [prop(player, rude)]) :- mood_now(M), M < 0.
d(prop(player, polite), []) :- trust_now(K), K >= 3.
d(prop(player, rude), []) :- mood_now(M), M < 0.
says(prop(player, polite), "you have been decent to me"). says(prop(player, rude), "you have a rude tongue").
d(rel(self, trusts, player), [prop(player, polite)]) :- trust_now(K), K >= 3.
f(rel(self, fears, warden)). says(rel(self, fears, warden), "the warden is the one thing I still fear").
f(rel(self, believes_in, luck)). says(rel(self, believes_in, luck), "I believe in luck, and in carrying two potions").
says(isa(self, delver), "I was a delver, and a good one, until the wraith").
f(not(prop(self, delving))). says_not(prop(self, delving), "I do not go down any more").

% ---------------------------------------------------------------- Corwin, the cat, the village
f(prop(brother, brave)). f(prop(brother, careless)). f(prop(brother, kind)).
says(prop(brother, brave), "Corwin was the brave one"). says(prop(brother, kind), "he was kind, even to kobolds").
says(isa(brother, delver), "Corwin was a delver, like me"). f(rel(brother, older, years(2))).
says(prop(brother, careless), "Corwin was braver than me, and less careful").
says(rel(brother, older, years(2)), "Corwin was the elder, by two years").
maybe(prop(brother, alive), "I don't know. Nobody has found his bones, and I tell myself that means something.").
maybe(prop(brother, dead), "I don't know. Nobody has found his bones, and I tell myself that means something.").
f(prop(cat, grumpy)). f(rel(cat, eats, rat)).
says(prop(cat, grumpy), "Wick is cross with everyone, me included").
says(rel(cat, eats, rat), "Wick kills more rats than any delver I have sold to").
f(prop(village, small)). f(prop(village, safe)). says(prop(village, safe), "Hollin was safe when I left it - the vaults keep their own").

% ---------------------------------------------------------------- what he thinks
thinks(monsters, "Monsters are only hungry. That doesn't make them less dangerous.").
thinks(player, "You'll do. Probably. Come back and prove me right.").
thinks(ember, "It should be at the bottom of the sea, where nothing can wish on it.").
thinks(warden, "I hate it, and I respect it. Both are true.").
thinks(lord, "A greedy man who dug where he should have stopped.").

% ---------------------------------------------------------------- his voice
voice(yes, 0, "Aye."). voice(yes, 1, "Yes."). voice(yes, 2, "That's right.").
voice(no, 0, "No."). voice(no, 1, "Not so."). voice(no, 2, "No, no.").
voice(unsure, 0, "That I can't tell you.") . voice(unsure, 1, "Hm. I don't know, and I won't pretend.").
voice(bedrock, 0, "Because that is how the vaults are, and have always been.").
voice(bedrock, 1, "Some things just are. The vaults don't explain themselves.").
voice(not_known, 0, "Not that I know of.").
voice(not_known, 1, "Not as far as I know - and I'd know.").
voice(already, 0, "I've told you what I know of that. The rest the vaults kept.").
voice(already, 1, "That's all there is to it, as far as I know.").

% ---------------------------------------------------------------- his wares, as things
knows(potion, "Red, bitter, and it closes a wound while you watch. I brew them myself, from bitter fruit of the forest down deep.").
knows(blade, "Good steel, a hand longer than the usual, and it holds an edge. Delvers bring them down; some don't take them further.").
f(prop(potion, safe)). says(prop(potion, safe), "a potion is safe to drink - it tastes like a boot, but it is safe").
f(prop(potion, bitter)). f(prop(potion, red)). f(rel(potion, heals, player)). says(rel(potion, heals, player), "a potion closes wounds while you watch").
f(rel(self, made, potion)). says(rel(self, made, potion), "I brew my potions in my own still").
f(prop(blade, sharp)). f(prop(blade, strong)). f(rel(delvers, brought, blade)). says(rel(delvers, brought, blade), "delvers brought my blades down, and the dead left them").
says(prop(blade, sharp), "my blades are sharp enough to shave with, if you are brave").
f(not(prop(blade, magic))). says_not(prop(blade, magic), "my blades are not magic - only good steel").
f(not(prop(potion, dangerous))).
name(torch, "a torch", "torches").
% the torch (vaults.lp: held up, light five squares round; it takes the right hand - a knight's
% shield goes on his back, no block, no bash; a barbarian's axe needs only the other): a word for each
knows(torch, T) :- pc(knight, _, _, _, _), T = "Pitch and rag on a stick: a good ring of light round you. But it wants a hand, and for you that's the shield hand. Think on it.".
knows(torch, T) :- pc(barbarian, _, _, _, _), T = "Pitch and rag on a stick: a good ring of light round you. You swing that axe with one hand anyway, so you lose nothing by it.".
knows(torch, T) :- \+ torch_class_said, T = "Pitch and rag on a stick. Hold it up and you see round you; put it away and the dark comes back. Cheap, and worth more than it costs.".
torch_class_said :- pc(knight, _, _, _, _).
torch_class_said :- pc(barbarian, _, _, _, _).
f(rel(self, sells, torch)). f(rel(self, made, torch)). says(rel(self, made, torch), "I dip the torches myself, of an evening, in pitch from the keep's old stores").
f(not(prop(torch, magic))). says_not(prop(torch, magic), "a torch is not magic - pitch and rag, and it does its one job").
f(prop(torch, bright)). says(prop(torch, bright), "bright enough: a few paces round you, held up").

% ---------------------------------------------------------------- who is he and she; scales; measures
male(brother). male(lord). male(cat). male(smith). female(herbwife).
scale(dangerous, X, L) :- k(rel(X, on_level, L0), _), isa_t(X, monsters), bump(X, B), L is L0 * 10 + B.
scale(safe, X, V) :- scale(dangerous, X, D), V is 0 - D.
scale(strong, X, V) :- scale(dangerous, X, V).
scale(big, ogre, 40). scale(big, warden, 60). scale(big, kobold, 10). scale(big, rat, 2). scale(big, spider, 5).
scale(big, skeleton, 15). scale(big, ghoul, 15). scale(big, wraith, 15).
bump(warden, 9). bump(ogre, 3). bump(wraith, 2). bump(ghoul, 1). bump(rat, 0). bump(kobold, 1).
bump(spider, 0). bump(skeleton, 0).
f(rel(vaults, depth, levels(5))). says(rel(vaults, depth, levels(5)), "five levels deep, and every one worse than the last").
f(rel(self, duration, shop(11))). says(rel(self, duration, shop(11)), "I have kept this shop eleven years, and I delved twenty before that").
f(rel(shop, duration, shop(11))). says(rel(shop, duration, shop(11)), "eleven years this shop has stood").
f(rel(shop, age, shop(11))). says(rel(shop, age, shop(11)), "the shop is eleven years old; the building is older than the keep's last lord").
f(rel(cat, age, unknown)). says(rel(cat, age, unknown), "Wick won't say how old he is, and I didn't ask").
f(rel(brother, age, older2)). says(rel(brother, age, older2), "Corwin was two years older than me").
f(rel(village, distance, hour)). says(rel(village, distance, hour), "Hollin is an hour's walk up the road from the keep - from the top of it").

% (round two: things players asked that he should know)
f(rel(wraith, took, eye)). f(rel(self, fought, wraith)). says(rel(self, fought, wraith), "I fought it, and I lived; that is all the winning there was").
f(rel(self, went_back, brother)). says(rel(self, went_back, brother), "I went down after Corwin twice, and found only his lantern").
f(rel(self, reached, ember)). says(rel(self, reached, ember), "I saw the ember once, from the stairs of the fifth level, and turned back").
f(rel(lord, dug_for, silver)). says(rel(lord, dug_for, silver), "Lord Hathe dug for silver").
f(rel(miners, fled, keep)). name(miners, "the miners", "the miners"). plural(miners). says(rel(miners, fled, keep), "his miners ran when he did not come back up").
f(rel(people, want, ember)). says(rel(people, want, ember), "fools want the ember because they think it grants wishes").
f(rel(self, misses, delving)). says(rel(self, misses, delving), "I miss the stairs some days, and then my knees remind me why I stopped").

% (round three)
d(rel(lord, built, vaults), [rel(lord, dug, vaults)]). lex(lantern, thing(lantern)). lex(undead, thing(undead)).
f(rel(self, found, lantern)). says(rel(self, found, lantern), "I found Corwin's lantern on the fifth-level stairs, and nothing else").
f(not(rel(warden, leaves, level5))). f(rel(warden, never, sleeps)). says(rel(warden, never, sleeps), "the warden never sleeps, and never leaves the fifth level").

% ---------------------------------------------------------------- what became of them; how to beat them
f(rel(brother, fate, kept)). says(rel(brother, fate, kept), "the warden kept him, on the fifth level - nobody has found his bones").
f(rel(lord, fate, vanished)). says(rel(lord, fate, vanished), "he went down after the ember, and nobody saw him again").
f(rel(miners, fate, fled)). says(rel(miners, fate, fled), "they ran when he did not come back up, and never came back").
f(rel(eye, fate, wraith)). says(rel(eye, fate, wraith), "a wraith on the fourth level touched my face, and the eye went cold and dark").
f(rel(keep, fate, ruined)). says(rel(keep, fate, ruined), "the lord dug too deep, the miners ran, and the keep fell to ruin").
f(rel(monsters, beaten_by, corridors)). says(rel(monsters, beaten_by, corridors), "I fought them one at a time where I could, and drank before I needed to").
f(rel(wraith, beaten_by, speed)). says(rel(wraith, beaten_by, speed), "fight a wraith fast - the longer it lingers, the colder you get").
f(rel(skeleton, beaten_by, blunt)). says(rel(skeleton, beaten_by, blunt), "a heavy blade or a blunt one: break them, don't poke them").
f(rel(ogre, beaten_by, doorway)). says(rel(ogre, beaten_by, doorway), "an ogre in a doorway is a cork in a bottle - keep well clear of its club").
f(rel(kobold, beaten_by, corridor)). says(rel(kobold, beaten_by, corridor), "kobolds are only brave in a crowd, so never give them room to be one").
f(rel(rat, beaten_by, boot)). says(rel(rat, beaten_by, boot), "a boot does for one rat; ten want a corridor").
f(rel(spider, beaten_by, looking_up)). says(rel(spider, beaten_by, looking_up), "look up now and then - spiders like to come from above").
f(rel(ghoul, beaten_by, potion)). says(rel(ghoul, beaten_by, potion), "keep a potion close against ghouls - their claws leave you weak").
d(rel(warden, beaten_by, side), []) :- trust_now(K), K >= 4.
says(rel(warden, beaten_by, side), "since you have been decent: the warden is slow to turn, and its front is where it kept my brother").
guarded(warden, "That, I tell friends. Mind your manners, buy something, and ask me again some day.").
voice(no_advice, 0, "I never fought one, so I won't pretend to know.").
voice(unknown_fate, 0, "What became of it, I couldn't tell you.").
f(rel(stairs, in, far_room)). says(rel(stairs, in, far_room), "the stairs down are never close to where you came down - the vaults like you to walk").
lex(eye, thing(eye)). lex(eyes, thing(eye)). lex(patch, thing(eye)).
