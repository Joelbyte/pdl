% lydia_site.lp - written by bench/talk_site.py from lydia.lp (do not edit: edit lydia.lp and run
% it again). The character's rules as a visitor's browser runs them: no case memory (the rules
% answer alone), and a smaller intent reader (lydia_weights_site.lp). vaults.view chooses it there.
%
% lydia.lp - Lydia, the samurai met fighting on the vaults' second level: the general talk model
% (talk_core.lp, its lexicon and corpus, the general intent weights) fine-tuned to one character -
% who Lydia is, what Lydia knows, how Lydia sounds, and what players say to Lydia.
%
% Lydia's story is in vaults_lore.md (section 3; the lines come from its section 4): a samurai of
% Oshiren hunting the Rain Bell of House Ensai, which Lord Hathe carried down to the ember. Lydia's
% life is bound to a stick of incense that runs out at midwinter unless the bell rings over it:
% the last quest. Short, effective sentences; never wastes time; cautious. Whether Lydia is a man
% or a woman is never said - no he or she for Lydia anywhere, only the subtle hints of the lore's
% "Gender" section, and only at trust.
%
% Run beside Ember Vaults' page (vaults.view): the page gives heard/1 (what you typed), pc/5 (your
% class, hit points, gold, level) and scene/1 - where Lydia is in the game: wait (not yet in the
% fight), fight (monsters about), alone (the fight over, unhelped), ally (beside you), part (the
% next level's first room: the goodbye). Lydia does not trade.
:- include('talk_core.lp').          % the general model (it includes its lexicon and corpus)
:- include('lydia_weights_site.lp').      % the intent reader, fine-tuned to Lydia (bench/talk_intents_char.py lydia)
:- include('lydia_mem_scene.lp').    % (which of its groups fit only some scenes: gscene/2, gdefer/1, gdrop/1 - bench/talk_mem_scene.py lydia)
:- include('lydia_world.lp').        % what Lydia knows, as facts
:- include('world_kb.lp').           % the world, as records (kb/world.json; bench/talk_kb.py)
:- include('lydia_kb.lp').           % what Lydia knows of it, how, when Lydia tells it, in Lydia's words (kb/lydia.json)
:- dynamic scene/1, thanks/1.
% Lydia's scene is a game fact too, so the reactions of kb/lydia.json can be keyed on it (scene:part ...);
% the fight just won beside you, and Lydia speaking first (the page opens the talk: thanks(yes)),
% it is the scene won - Lydia's thanks, before anything else ("Thank you for helping me, stranger.")
gfact(scene, S) :- scene(S), \+ thanks_due.
gfact(scene, won) :- thanks_due.
thanks_due :- thanks(yes).
seen_scene(S) :- scene(S).   % (for the page: what this run of Lydia's program was given)
seen_thanks :- thanks_due.
words(looking, for, topic(treasure)).   % ("what are you looking for?")

persona(name, "Lydia").
persona(about, "a samurai from Oshiren, far to the east, hunting one treasure in the vaults: the Rain Bell of House Ensai, which Lord Hathe carried down to the ember. An oath with a deadline makes it Lydia's last quest. Short, effective sentences; never wastes time; cautious. Never says whether Lydia is a man or a woman.").

% ---------------------------------------------------------------- what Lydia knows
% (the lore itself - the bell, the oath, home, the swords, Brannoc, the vaults - is told from the
% records, kb/lydia.json, so who told it, when and what else can be asked of it; here only the
% deflections and the hints the lore allows about Lydia's own person)
lex(lydia, topic(self)). lex(yourself, topic(self)). lex(samurai, topic(self)).
lex(name, topic(name)). lex(called, topic(name)). lex(aruya, topic(name)). lex(asuro, topic(name)).
lex(treasure, topic(treasure)). lex(bell, topic(treasure)). lex(bells, topic(treasure)). lex(rain, topic(treasure)).
lex(seeking, topic(treasure)). lex(prize, topic(treasure)).
lex(oath, topic(oath)). lex(quest, topic(oath)). lex(promise, topic(oath)). lex(deadline, topic(oath)).
lex(incense, topic(oath)). lex(die, topic(oath)). lex(dying, topic(oath)). lex(death, topic(oath)).
lex(home, topic(homeland)). lex(homeland, topic(homeland)). lex(oshiren, topic(homeland)). lex(country, topic(homeland)).
lex(island, topic(homeland)). lex(islands, topic(homeland)). lex(east, topic(homeland)).
lex(sea, topic(sea)). lex(ship, topic(sea)). lex(voyage, topic(sea)).
lex(lord, topic(lord)). lex(ensai, topic(lord)). lex(daimyo, topic(lord)). lex(service, topic(lord)).
lex(teacher, topic(teacher)). lex(master, topic(teacher)). lex(hoyu, topic(teacher)). lex(sensei, topic(teacher)).
lex(school, topic(teacher)). lex(taught, topic(teacher)). lex(training, topic(teacher)).
lex(sword, topic(sword)). lex(swords, topic(sword)). lex(katana, topic(sword)). lex(heron, topic(sword)). lex(wren, topic(sword)).
lex(shuriken, topic(shuriken)). lex(star, topic(shuriken)). lex(throwing, topic(shuriken)).
lex(stance, topic(stance)). lex(parry, topic(stance)). lex(guard, topic(stance)). lex(block, topic(stance)).
lex(brannoc, topic(brannoc)). lex(ashby, topic(brannoc)). lex(shopkeeper, topic(brannoc)). lex(shop, topic(brannoc)).
lex(slate, topic(brannoc)). lex(wick, topic(brannoc)). lex(cat, topic(brannoc)).
lex(corwin, topic(corwin)). lex(brother, topic(corwin)).
lex(warden, topic(warden)). lex(guardian, topic(warden)).
lex(ember, topic(ember)). lex(embers, topic(ember)). lex(coal, topic(ember)).
lex(vault, topic(vaults)). lex(vaults, topic(vaults)). lex(dungeon, topic(vaults)). lex(levels, topic(vaults)). lex(floors, topic(vaults)).
lex(hathe, topic(hathe)). lex(keep, topic(hathe)). lex(miners, topic(hathe)).
lex(kobold, topic(kobold)). lex(kobolds, topic(kobold)).
lex(spider, topic(spider)). lex(spiders, topic(spider)).
lex(rat, topic(rat)). lex(rats, topic(rat)). lex(beetle, topic(rat)). lex(beetles, topic(rat)).
lex(stairs, topic(stairs)). lex(stair, topic(stairs)).
lex(fear, topic(fear)). lex(afraid, topic(fear)). lex(scared, topic(fear)). lex(frightened, topic(fear)).
lex(family, topic(family)). lex(mother, topic(family)). lex(father, topic(family)). lex(parents, topic(family)).
lex(married, topic(family)). lex(marry, topic(family)). lex(wife, topic(family)). lex(husband, topic(family)).
lex(man, topic(man)). lex(boy, topic(man)). lex(male, topic(man)). lex(sir, topic(man)). lex(gentleman, topic(man)).
lex(woman, topic(woman)). lex(girl, topic(woman)). lex(female, topic(woman)). lex(lady, topic(woman)). lex(madam, topic(woman)).
lex(face, topic(face)). lex(mask, topic(face)). lex(helmet, topic(face)). lex(hair, topic(face)).
lex(voice, topic(voice)).

knows(self, "Lydia. A samurai, a long way from home. That is enough for now.").
knows(fear, "Yes, I am afraid. Fear is a good scout. I let it walk ahead. I do not let it lead.").
knows(man, "Man, samurai, kobold. The kobolds did not ask. Lydia will do.").
knows(woman, T) :- trust_now(K), K < 3, T = "... That question has an edge. Leave it in its sheath.".
knows(woman, T) :- trust_now(K), K >= 3, T = "... In my land some doors are shut to some people. I came in by the window. Ask me nothing more.".
knows(face, T) :- trust_now(K), K < 3, T = "Cloth, wound tight. It keeps out dust and questions. Most of both.".
knows(face, T) :- trust_now(K), K >= 3, T = "Behind it is a face my mother would know. That is enough faces.".
knows(voice, "Master Hoyu taught me to speak from the belly. For the sword, he said. Also for other things.").
% what is worth asking Lydia about (the page marks their words in Lydia's lines: vaults.view); the
% rest - fear, the gender questions - is talk, and is not marked
lore(self). lore(treasure). lore(oath). lore(homeland). lore(sea). lore(lord). lore(teacher). lore(sword).
lore(shuriken). lore(stance). lore(brannoc). lore(corwin). lore(warden). lore(ember). lore(vaults). lore(hathe).
lore(kobold). lore(spider). lore(rat). lore(stairs).

% ---------------------------------------------------------------- how Lydia sounds
% the first words when the talk opens: by where Lydia is in the game (scene/1, from the page)
char_opener("Not now. Help, or stand clear.") :- scene(fight).
char_opener("Late. The fight is over. Lydia.") :- scene(alone).
char_opener("I am here. Say it short.") :- scene(ally).
char_opener("Here our roads part. An oath walks alone. Live long, friend.") :- scene(part).
char_opener("Careful. Not every fight is yours.") :- scene(wait).
char_opener("Lydia. Say it short.") :- \+ scene(_).
% the last words, when Lydia goes on alone (the page adds them after Lydia's answer, then Lydia is gone)
parting_last("Do not wait for me. Go down when you are ready, not before.").
char_tpl(greet_first, 1, 1, "Lydia. Speak. Briefly.").
char_tpl(greet_first, 2, 1, "Good timing. One more spear and I would be resting a long time. I am Lydia.").
char_tpl(greet_again, 1, 1, "You again. Good.").
char_tpl(greet_again, 2, 1, "Still standing. Both of us.").
char_tpl(farewell, 1, 1, "Go well. Watch the dark.").
char_tpl(farewell, 2, 1, "Thank you. If the vaults are kind, we meet again at the top of the stairs.").
char_tpl(welcome, 1, 1, "No thanks. We both lived. That is payment.").
char_tpl(welcome, 2, 1, "Keep your thanks. Spend it on the next fight.").
char_tpl(welcome, 3, 1, "Thanks? For what? Thank me when we have both lived.").
tpl_when(welcome, 1, helped). tpl_when(welcome, 2, helped). tpl_when(welcome, 3, unhelped).   % ("we both lived": only beside you)
lyd_helped :- scene(ally).
lyd_helped :- scene(part).
holds(helped) :- lyd_helped.
holds(unhelped) :- \+ lyd_helped.
char_tpl(hurt_by, 1, 1, "Words do not cut. Kobolds do. Choose which to fight.").
char_tpl(hurt_by, 2, 1, "I have been called worse, by better fighters. Watch the dark.").
char_tpl(pleased, 1, 1, "Kind. Do not let it slow you.").
char_tpl(pleased, 2, 1, "Master Hoyu would say the cut was late. But thank you.").
char_tpl(ok_then, 1, 1, "Good.").
char_tpl(small, 1, 1, "Weather is for the surface. Down here it only snows. Watch the dark.").
char_tpl(small, 2, 1, "Later. Over tea, if there is a later.").
char_tpl(small, 3, 1, "I do not chat well. I fight better. Let us do that.").
char_tpl(puzzled, 1, 1, "Say it plainer.").
char_tpl(puzzled, 2, 1, "Fewer words. Which do you mean?").
char_tpl(puzzled, 3, 1, "I do not follow. The bell, the vaults, the fight: those I can speak to.").
char_tpl(wares, 1, 1, "I do not trade. Brannoc does, up at the first stairs.").
char_tpl(no_stock, 1, 1, "Nothing I carry is for sale. Not the swords. Not the star.").
char_tpl(no_buying, 1, 1, "I do not trade. Brannoc does, up at the first stairs.").
char_tpl(no_offer, 1, 1, "I offered nothing. I do not trade.").
char_tpl(not_for_sale, 1, 1, ""). char_tpl(not_for_sale, 1, 2, thing). char_tpl(not_for_sale, 1, 3, "? Not for sale. Nothing I carry is.").
char_tpl(tell, 1, 1, knows).
char_tpl(no_idea, 1, 1, "That I do not know. I know the bell, the vaults, and the fight.").
char_tpl(no_idea, 2, 1, "Ask me that plainer. What I know of it, I will tell.").
tpl_when(no_idea, 1, not_lore). tpl_when(no_idea, 2, lore_asked).   % (a topic Lydia knows, from the records: never "I do not know")
holds(lore_asked) :- move(no_idea(T)), lore(T).
holds(not_lore) :- \+ lyd_lore_asked.
lyd_lore_asked :- move(no_idea(T)), lore(T).
char_tpl(name, 1, 1, "Lydia. It will do.").
char_tpl(how_am_i, 1, 1, "Alive. Slower than I like. Not finished.").
char_tpl(hint, 1, 1, "Let them come to you. A narrow passage is a gate you hold.").
char_tpl(hint, 2, 1, "Never fight two in the open. Draw one away.").
char_tpl(hint, 3, 1, "Watch where they will strike. Stand only where nothing reaches.").
char_tpl(hint, 4, 1, "Beetles burst when they die. I learned to stand back from a dying one.").
char_tpl(hint, 5, 1, "Rest when it is quiet. Truly quiet. Not before.").
char_tpl(hint, 6, 1, "Cinders burn out fast. I do not leave them lying.").
% in the Frost Caves (game fact world:frost_caves - vaults.lp: ice carries your step on, deep snow
% loses one, and holds a monster standing in it to every other turn)
char_tpl(hint, 7, 1, "Ice carries you farther than you meant. Step on it only if you mean to go.").
char_tpl(hint, 8, 1, "Deep snow holds them. A beast in snow is half a beast. Strike it there.").
char_tpl(hint, 9, 1, "Snow holds you too. Go around it, if you can.").
tpl_when(hint, 4, not_caves). tpl_when(hint, 7, caves). tpl_when(hint, 8, caves). tpl_when(hint, 9, caves).   % (no beetles in the caves)
holds(caves) :- gfact(world, frost_caves).
holds(not_caves) :- \+ lyd_in_caves.
lyd_in_caves :- gfact(world, frost_caves).
char_tpl(personal, 1, 1, "... Look around, not at me.").
char_tpl(personal, 2, 1, "The sword does not ask. Why do you?").
char_tpl(personal, 3, 1, "That question has an edge. Leave it in its sheath.").
char_tpl(comfort, 1, 1, "Breathe. Then stand up. That is all the vaults ask.").
char_tpl(admire, 1, 1, "Good.").
voice(unknown_where, 0, "Where? I do not know. Deeper, likely.").
voice(unknown_value, 0, "I do not count such things.").
voice(unknown_count, 0, "Too many to count. Fewer, soon.").
voice(unknown_name, 0, "If it has a name, it did not give it.").

% ---------------------------------------------------------------- what players say to Lydia
ex(ly1, "what are you looking for", ask_about). ex(ly2, "tell me about the bell", ask_about).
ex(ly3, "why are you down here", ask_about). ex(ly4, "where are you from", ask_about).
ex(ly5, "who taught you to fight", ask_about). ex(ly6, "what is that star you throw", ask_about).
ex(ly7, "do you know brannoc", ask_about). ex(ly8, "what happened to corwin", ask_about).
ex(ly9, "who are you", ask_name). ex(ly10, "nice sword", praise). ex(ly11, "you are slow", insult).
ex(ly12, "are you a man or a woman", ask_about). ex(ly13, "what is under the mask", ask_about).

% ---------------------------------------------------------------- orders: wait here, follow me, leave me be
% What you may tell Lydia, an ally, to do - the page passes it on to the game (vaults.view:
% order/1; vaults.lp: Lydia):
%   "wait here", "stay put", "hold this passage" ...   Lydia stays and waits for you (stay_here)
%   "follow me", "come along", "let's go" ...        Lydia follows again (follow_me)
%   "leave me be", "go away", "we part here" ...     Lydia asks first - yes or no (the page shows the
%       two as buttons too); yes: Lydia's farewell, and Lydia is gone from the level (leave_yes); no:
%       Lydia stays (leave_no); anything else: asked once more, and then Lydia stays
% Not an ally (fighting alone, or the fight over unhelped), Lydia follows nobody: not_ally.
% The words: each line's tokens, lower case, apostrophes dropped ("don't" is dont); a phrase
% counts unless a "not" comes before it, or a question word, or it is said of yourself ("should
% I wait here?", "we go away").
% (where the case memory gives way to the records - gdefer/1, from bench/talk_memory_lydia/defer_*.txt - and
% the scene gating of its groups - gscene/2, gdrop/1: lydia_mem_scene.lp, bench/talk_mem_scene.py lydia - are the
% core's: talk_know.lp, talk_mem.lp)
:- dynamic holding/0.
holding :- gfact(hold, lydia).   % (the page: Lydia is waiting, as told)
ow(I, W) :- tok(I, W0), atom_string(W0, S0), split_string(S0, "", "'’`", [S1]), split_string(S1, "'’`", "", Ps),
    atomic_list_concat(Ps, '', W).
o_at(G, I, I) :- ow(I, A), o1(G, A).
o_at(G, I, J) :- ow(I, A), o2(G, A, B), J is I + 1, ow(J, B).
o_at(G, I, K) :- ow(I, A), o3(G, A, B, C), J is I + 1, ow(J, B), K is I + 2, ow(K, C).
o_at(G, I, L) :- ow(I, A), o4(G, A, B, C, D), J is I + 1, ow(J, B), K is I + 2, ow(K, C), L is I + 3, ow(L, D).
o_void(G, I) :- o_at(G, I, _), ow(J, W), J < I, o_neg(W).
o_void(G, I) :- o_at(G, I, _), ow(J, W), J < I, o_wh(W), \+ o_why_not_you(J).
o_void(G, I) :- o_at(G, I, _), G \== leave, J is I - 1, ow(J, W), o_self(W).   % ("should I wait here?" - but "I don't need you")
o_why_not_you(J) :- ow(J, why), J1 is J + 1, ow(J1, dont), J2 is J + 2, ow(J2, you).   % ("why don't you go away?")
o_said(G) :- o_at(G, I, _), \+ o_void(G, I).
o_said(G) :- ntoks(1), ow(1, W), o_alone(G, W).
o_said(follow) :- ntoks(N), N =< 3, ow(I, with), J is I + 1, ow(J, me).   % ("with me", "with me now")
% (gone for a while is not gone for good: "leave me alone for a while" - wait here)
o_said(stay) :- o_at(leave, I, J), \+ o_void(leave, I), ow(K, W), K > J, K =< J + 4, o_for_a_while(W).
o_for_a_while(while). o_for_a_while(awhile). o_for_a_while(moment). o_for_a_while(minute). o_for_a_while(minutes).
o_for_a_while(bit). o_for_a_while(sec). o_for_a_while(second). o_for_a_while(little).
o_neg(dont). o_neg(not). o_neg(never). o_neg(wont). o_neg(cant). o_neg(shouldnt). o_neg(mustnt). o_neg(dare).
o_wh(what). o_wh(where). o_wh(when). o_wh(who). o_wh(how). o_wh(which). o_wh(why). o_wh(whom).
o_self(he). o_self(she). o_self(they). o_self(it). o_self(who).   % ("did he come back?": not an order)
o_self(i). o_self(we). o_self(us). o_self(lets). o_self(ill). o_self(im). o_self(should). o_self(shall). o_self(did). o_self(does).
% leave: go, for good
o_alone(leave, leave). o_alone(leave, away). o_alone(leave, begone). o_alone(leave, scram). o_alone(leave, shoo).
o1(leave, begone). o1(leave, scram). o1(leave, shoo). o1(leave, skedaddle). o1(leave, vamoose). o1(leave, dismissed).
o2(leave, go, away). o2(leave, get, lost). o2(leave, buzz, off). o2(leave, piss, off). o2(leave, bugger, off). o2(leave, sod, off).
o2(leave, shove, off). o2(leave, push, off). o2(leave, clear, off). o2(leave, bog, off). o2(leave, naff, off). o2(leave, beat, it).
o2(leave, be, gone). o2(leave, be, off). o2(leave, dismiss, you). o2(leave, release, you). o2(leave, please, leave). o2(leave, just, leave).
o2(leave, leave, already). o2(leave, leave, us). o2(leave, part, ways). o2(leave, parting, ways). o2(leave, separate, ways).
o2(leave, split, up). o2(leave, ways, part). o2(leave, part, here). o2(leave, stop, following). o2(leave, quit, following).
o2(leave, travel, alone). o2(leave, walk, alone). o2(leave, fight, alone). o2(leave, work, alone). o2(leave, go, alone).
o2(leave, explore, alone). o2(leave, continue, alone). o2(leave, proceed, alone). o2(leave, be, alone). o2(leave, by, myself).
o2(leave, not, needed). o2(leave, leave, party). o2(leave, go, solo).
o3(leave, leave, me, alone). o3(leave, leave, me, be). o3(leave, leave, me, now). o3(leave, leave, me, here).
o3(leave, away, with, you). o3(leave, off, with, you). o3(leave, go, your, way). o3(leave, go, your, own). o3(leave, be, on, your).
o3(leave, on, your, way). o3(leave, go, on, alone). o3(leave, go, on, without). o3(leave, continue, without, me). o3(leave, on, my, own).
o3(leave, dont, need, you). o3(leave, dont, need, your). o3(leave, dont, need, help). o3(leave, not, need, you). o3(leave, need, you, anymore).
o3(leave, no, longer, need). o3(leave, no, longer, needed). o3(leave, no, longer, required). o3(leave, need, no, help).
o3(leave, you, can, go). o3(leave, you, may, go). o3(leave, you, can, leave). o3(leave, you, may, leave). o3(leave, you, should, go).
o3(leave, you, should, leave). o3(leave, you, must, go). o3(leave, you, must, leave). o3(leave, free, to, go). o3(leave, free, to, leave).
o3(leave, time, to, part). o3(leave, want, you, gone). o3(leave, we, part, here). o3(leave, follow, me, no).
o3(leave, leave, the, party). o3(leave, leave, my, party). o3(leave, leave, our, party). o3(leave, quit, the, party). o3(leave, leave, the, group).
o4(leave, why, dont, you, leave). o4(leave, why, dont, you, go). o4(leave, want, you, to, leave). o4(leave, want, you, to, go).
o4(leave, go, your, separate, ways). o4(leave, time, for, you, to). o4(leave, i, release, you, from).
% stay: wait here, for you
o_alone(stay, stay). o_alone(stay, halt).
o2(stay, stay, here). o2(stay, wait, here). o2(stay, hold, here). o2(stay, remain, here). o2(stay, stay, put). o2(stay, stay, back).
o2(stay, stay, there). o2(stay, wait, there). o2(stay, hold, position). o2(stay, hold, this). o2(stay, guard, this). o2(stay, guard, here).
o2(stay, wait, for). o2(stay, stay, behind). o2(stay, stand, here). o2(stay, stand, guard). o2(stay, keep, watch). o2(stay, hold, back).
o2(stay, hang, back). o2(stay, wait, behind). o2(stay, remain, behind). o2(stay, stay, where). o2(stay, wait, where). o2(stay, keep, guard).
o3(stay, hold, the, door). o3(stay, hold, the, passage). o3(stay, guard, the, passage). o3(stay, watch, the, passage).
o3(stay, hold, the, cave). o3(stay, guard, the, cave). o3(stay, hold, this, passage). o3(stay, hold, this, cave). o3(stay, hold, the, room). o3(stay, hold, the, line). o3(stay, hold, your, ground). o3(stay, hold, the, fort).
o3(stay, guard, the, door). o3(stay, guard, the, room). o3(stay, watch, the, door). o3(stay, dont, follow, me). o3(stay, do, not, follow).
o3(stay, stay, right, here). o3(stay, wait, right, here). o3(stay, wait, until, i). o3(stay, wait, till, i). o3(stay, until, i, return).
o3(stay, till, i, return). o3(stay, until, i, come). o3(stay, ill, be, back). o3(stay, will, be, back). o3(stay, be, right, back).
o3(stay, i, will, return). o2(stay, rest, here). o3(stay, and, come, back). o3(stay, ill, scout, ahead).
o3(stay, ill, check, the). o3(stay, ill, look, around). o3(stay, ill, look, ahead). o2(stay, scout, ahead). o2(stay, hang, here). o3(stay, back, for, you). o3(stay, wait, a, moment). o3(stay, stay, in, here). o3(stay, wait, in, here).
% follow: come along again
o_alone(follow, follow). o_alone(follow, come). o_alone(follow, onward). o_alone(follow, onwards). o_alone(follow, forward).
o2(follow, follow, me). o2(follow, come, along). o2(follow, lets, go). o2(follow, lets, move). o2(follow, come, here).
o2(follow, join, me). o2(follow, rejoin, me). o2(follow, stay, close). o2(follow, keep, up). o2(follow, catch, up).
o2(follow, come, back). o2(follow, move, out). o2(follow, keep, close). o2(follow, fall, in). o2(follow, walk, with). o2(follow, you, follow).
o3(follow, let, us, go). o3(follow, let, us, move). o3(follow, come, with, me). o3(follow, stay, with, me). o3(follow, on, we, go).
o3(follow, we, go, together). o3(follow, lets, go, together). o2(follow, dont, leave). o3(follow, do, not, leave). o2(follow, never, leave). o3(follow, dont, go, away). o3(follow, walk, with, me). o3(follow, at, my, side). o3(follow, by, my, side).
order_said(stay) :- o_said(stay).
order_said(follow) :- o_said(follow), \+ o_said(stay).
order_said(leave) :- o_said(leave), \+ o_said(stay), \+ o_said(follow).
% the question pending: asked on Lydia's last turn
asks_leave(ask_leave). asks_leave(ask_leave_again).
leave_asked(K) :- said(K, _, T), asks_leave(K), turn_now(N), T >= N - 1.
leave_pending :- leave_asked(_), \+ leave_other_q.
leave_other_q :- a_question, ntoks(N), N >= 3, \+ o_yes(_), \+ o_no(_), \+ o_said(_).   % (asked something else: answered; the question dropped)
% the answer: yes, no, or neither (a no wins over a yes - unless you said again to go)
o_yes(W) :- ow(_, W), yes1(W), \+ any_wh.   % ("what would you do if I said yes?" is no yes)
o_yes(p) :- ow(I, A), yes2(A, B), J is I + 1, ow(J, B), \+ any_wh.
o_no(W) :- ow(_, W), no1(W), \+ any_wh.
o_no(p) :- ow(I, A), no2(A, B), J is I + 1, ow(J, B), \+ any_wh.
yes1(yes). yes1(y). yes1(ye). yes1(yeah). yes1(yea). yes1(yep). yes1(yup). yes1(ya). yes1(yes). yes1(aye). yes1(sure).
yes1(ok). yes1(okay). yes1(k). yes1(kk). yes1(certainly). yes1(absolutely). yes1(definitely). yes1(indeed). yes1(affirmative).
yes1(correct). yes1(right). yes1(please). yes1(go). yes1(leave). yes1(true). yes1(exactly). yes1(gladly). yes1(agreed).
yes1(alright). yes1(fine). yes1(bye). yes1(goodbye). yes1(farewell). yes1(begone). yes1(yessir). yes1(surely). yes1(positive).
yes2(i, am). yes2(im, sure). yes2(i, do). yes2(do, it). yes2(go, ahead). yes2(of, course). yes2(thats, right). yes2(i, insist).
yes2(i, meant). yes2(why, not). yes2(it, is). yes2(so, be). yes2(i, mean).
no1(no). no1(n). no1(nope). no1(nah). no1(nay). no1(stay). no1(wait). no1(cancel). no1(never). no1(dont). no1(nevermind).
no1(kidding). no1(joking). no1(joke). no1(jest). no1(remain). no1(hold). no1(nono). no1(negative). no1(mistake). no1(undo).
no2(not, really). no2(do, not). no2(never, mind). no2(forget, it). no2(second, thought). no2(second, thoughts). no2(changed, my).
no2(not, yet). no2(not, now). no2(not, sure). no2(take, back). no2(with, me). no2(by, my).
leave_yes_said :- leave_pending, o_said(leave), \+ o_said(stay), \+ o_said(follow).
leave_yes_said :- leave_pending, o_yes(_), \+ o_no(_), \+ yes_no_both.
yes_no_both :- o_yes(_), o_no(_).
leave_no_said :- leave_pending, o_no(_), \+ leave_yes_said.
leave_no_said :- leave_pending, o_said(stay).
leave_no_said :- leave_pending, o_said(follow).
leave_unclear :- leave_pending, \+ leave_yes_said, \+ leave_no_said.
% the moves (rank 0: before anything else Lydia might say)
cand(0, leave_yes) :- leave_yes_said, scene(ally).
cand(0, leave_no) :- leave_no_said, scene(ally).
cand(0, ask_leave_again) :- leave_unclear, scene(ally), leave_asked(ask_leave).
cand(0, leave_unsure) :- leave_unclear, scene(ally), \+ leave_asked(ask_leave).
cand(0, ask_leave) :- order_said(leave), \+ leave_pending, scene(ally).
cand(0, stay_here) :- order_said(stay), \+ leave_pending, scene(ally), \+ holding.
cand(0, stay_already) :- order_said(stay), \+ leave_pending, scene(ally), holding.
cand(0, follow_me) :- order_said(follow), \+ leave_pending, scene(ally), holding.
cand(0, follow_already) :- order_said(follow), \+ leave_pending, scene(ally), \+ holding.
cand(0, not_ally_fight) :- order_said(_), scene(fight).
cand(0, not_ally) :- order_said(_), scene(S), not_with_you(S).
not_with_you(alone). not_with_you(wait).
% (no greeting before these: Lydia answers the order)
char_tpl(ask_leave, 1, 1, "You want me gone? Say yes or no.").
char_tpl(ask_leave, 2, 1, "Part here, then? Yes, or no.").
char_tpl(ask_leave, 3, 1, "You walk alone from here? Say yes, and I go. Say no, and I stay.").
char_tpl(ask_leave, 4, 1, "Our roads part now? Yes or no. Choose once.").
char_tpl(ask_leave_again, 1, 1, "Yes or no. Do I go?").
char_tpl(ask_leave_again, 2, 1, "Plainly, please. Do I go? Yes, or no.").
char_tpl(leave_yes, 1, 1, "Then this is farewell. Thank you for your help. Watch the dark.").
char_tpl(leave_yes, 2, 1, "So be it. Our roads part here. Live long, stranger.").
char_tpl(leave_yes, 3, 1, "Understood. I go my own way. May the vaults be kind to you.").
char_tpl(leave_no, 1, 1, "Good. I stay at your side.").
char_tpl(leave_no, 2, 1, "Then I stay. Lead on.").
char_tpl(leave_no, 3, 1, "Good. Two blades are better than one.").
char_tpl(leave_unsure, 1, 1, "No answer is a no. I stay.").
char_tpl(stay_here, 1, 1, "I wait here. Come back for me.").
char_tpl(stay_here, 2, 1, "Here, then. I hold this ground until you return.").
char_tpl(stay_here, 3, 1, "Go. I wait here, and I watch the passage.").
char_tpl(stay_already, 1, 1, "I am waiting already. Call me when you want me.").
char_tpl(follow_me, 1, 1, "I follow.").
char_tpl(follow_me, 2, 1, "Good. Lead on.").
char_tpl(follow_me, 3, 1, "Together, then. Lead.").
char_tpl(follow_already, 1, 1, "I am with you already. Lead.").
char_tpl(follow_already, 2, 1, "I am at your side. Walk.").
char_tpl(not_ally_fight, 1, 1, "Not now. Help, or stand clear.").
char_tpl(not_ally, 1, 1, "I do not follow you. Go your way. I go mine.").
char_tpl(not_ally, 2, 1, "I walk with nobody. Not yet.").

% ---------------------------------------------------------------- what the general rules get wrong for Lydia
% (the vaults' words - talk_words.lp's world_w, known to every character - are a sense of their own for
% Lydia: the intent reader was trained on it, lydia_weights.lp)
lex(W, vault_w) :- world_w(W).
% (the shop in Lydia's words is Brannoc's only loosely: "Brannoc's shop" names him, "the shop" does not)
loose_said(shop).


% ---------------------------------------------------------------- the attitude to you (talk_attitude.lp)
% what Lydia minds and what Lydia values, past the general ones; a fight won beside you is the
% page's (vaults.view: att_game/3)
att_dislike(pry, 0.2) :- said_topic(woman).                                     % (an edge: leave it in its sheath)
att_dislike(pry_face, 0.1) :- said_topic(face), \+ said_topic(woman).
att_dislike(idle, 0.2) :- scene(fight), meant(I), idle_intent(I).               % (talk while blades are out)
idle_intent(small_talk). idle_intent(praise). idle_intent(boast). idle_intent(feeling).
att_dislike(haggler, 0.08) :- meant(I), trade_intent(I).                        % (Lydia does not trade)
trade_intent(buy). trade_intent(ask_price). trade_intent(haggle). trade_intent(ask_wares).
att_like(bell_asked, 0.06) :- said_topic(treasure), \+ felt(insult).
att_like(oath, 0.05) :- tok(_, W), oath_w(W), \+ felt(insult).
oath_w(oath). oath_w(honour). oath_w(honor). oath_w(promise). oath_w(duty).
% openers by the attitude - not over the scene's own (the fight, the goodbye: Lydia's char_opener)
att_opener(2, 0, "You. Speak, then go.") :- \+ lyd_scene_says.
att_opener(3, 0, "Say it short. Shorter than before.") :- \+ lyd_scene_says.
att_opener(5, 0, "You. Good. Speak.") :- \+ lyd_scene_says.
att_opener(6, 0, "Friend. The bell can wait a breath. Speak.") :- \+ lyd_scene_says.
att_opener(7, 0, "My friend. Sit a moment. Even the incense can wait that long.") :- \+ lyd_scene_says.
lyd_scene_says :- scene(fight). lyd_scene_says :- scene(part). lyd_scene_says :- thanks_due.
att_jab(0, "Hm.").
att_jab(1, "Quickly.").
att_jab(2, "You waste my incense.").
% insulted (talk_attitude.lp: insult_line/3 - first, again, last): Lydia does not swear. Lydia
% threatens, plainly, and means it
insult_line(first, 0, "Careful. My patience is shorter than my blade.").
insult_line(first, 1, "Say that again. Say it to my sword.").
insult_line(first, 2, "Words are cheap. Steel is not.").
insult_line(first, 3, "I have cut down better for less. Not today. Do not make it today.").
insult_line(first, 4, "Your tongue is loose. I can fix that.").
insult_line(first, 5, "That is one. There will not be three.").
insult_line(first, 6, "Mind your mouth near steel.").
insult_line(first, 7, "A fool talks. A wise one listens for the blade.").
insult_line(again, 0, "Twice. The next answer is the edge.").
insult_line(again, 1, "Speak like that again and you will not speak for long.").
insult_line(again, 2, "My hand is on the hilt. Choose your next word well.").
insult_line(again, 3, "You test steel. Steel does not lose.").
insult_line(again, 4, "Once more, and I leave you to the ghouls. Unarmed.").
insult_line(again, 5, "I warned you. I do not warn three times.").
insult_line(again, 6, "Your throat is two steps away. I need one.").
insult_line(again, 7, "Say it again. Slowly. So I know where to strike.").
insult_line(last, 0, "Enough. Draw, or walk away. Now.").
insult_line(last, 1, "Next word, and I end you.").
insult_line(last, 2, "I have killed for less, and slept well after.").
insult_line(last, 3, "Leave. Before my oath forgives what my blade will not.").
insult_line(last, 4, "The incense burns. So does my patience. Both are almost gone.").
insult_line(last, 5, "You will not insult me a fourth time. You will not be able to.").
insult_line(last, 6, "Go. Or your tongue pays for the bell.").
insult_line(last, 7, "Last warning. After this, only the blade speaks.").
% too many kind words in a row (talk_attitude.lp: flattery_line/2): Lydia distrusts honey
flattery_line(0, "Enough honey. What do you want?").
flattery_line(1, "Praise is wind. Speak plainly.").
flattery_line(2, "You said that. Say something new, or nothing.").
flattery_line(3, "Flattery is a blade held by the wrong end.").
flattery_line(4, "I do not need thanks. I need the bell.").
flattery_line(5, "Stop. Words like that are bait.").
flattery_line(6, "One thanks is courtesy. Five is a hook.").
flattery_line(7, "Hm. Sweet words. Whose purse are they for?").
att_game(fights_won, 0.12).   % (each fight won beside you: vaults.lp ally_wins(lydia, N), the page's game fact)
