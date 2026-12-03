% brannoc_kb.lp - what brannoc knows of the world, how, when it will tell it, and in its own words
% (bench/talk_kb.py writes it from examples/games/vaults/kb/brannoc.json; talk_know.lp reads it).
kself(brannoc).
ktopic(self, brannoc).
ktopic(brother, corwin).
ktopic(corwin_person, corwin).
ktopic(cat, wick).
ktopic(lord, hathe).
ktopic(village, hollin).
ktopic(neighbours, hollin_folk).
ktopic(children, hollin_children).
ktopic(sweetheart, baker_daughter).
ktopic(heroes, delvers).
ktopic(customers, delvers).
ktopic(ember, ember).
ktopic(warden, warden).
ktopic(vaults, vaults).
ktopic(deep, level_5).
ktopic(keep, keep).
ktopic(stairs, stairs).
ktopic(monsters, monsters).
ktopic(rat, rat).
ktopic(kobold, kobold).
ktopic(spider, spider).
ktopic(skeleton, skeleton).
ktopic(ghoul, ghoul).
ktopic(ogre, ogre).
ktopic(wraith, wraith).
ktopic(sea, sea).
ktopic(eye, brannoc_eye).
ktopic(sign, sign).
ktopic(light, lantern).
ktopic(prize, comb).
ktopic(music, old_songs).
ktopic(opened, shop).
ktopic(building, shop).
ktopic(torch, torch).
kknows(keep_on_hill, seen, none). ctell(keep_on_hill, 0, "The keep sits on a bare hill above the valley, and has done since before I was born. Ruined, but it still looks down on everyone."). ctell(keep_on_hill, 1, "Up on the hill, over the valley. Nothing grows near it worth mentioning. I live in its old storeroom, so I can't be too rude about it."). ctell(keep_on_hill, 2, "You walked past it to get here. The bare hill, the broken walls. That's the keep, and under it is where my trade begins.").
kknows(hathe_built_keep, heard, none). ctell(hathe_built_keep, 0, "Lord Hathe built the keep. Long before my time, so I have it from the old folk, but nobody argues the point."). ctell(hathe_built_keep, 1, "A lord called Hathe raised it. Good walls, once. He was better at building up than at knowing when to stop digging down."). ctell(hathe_built_keep, 2, "Hathe's keep, it was. His name is about all of him that stayed above ground.").
kknows(hathe_greedy, heard, none). ctell(hathe_greedy, 0, "Hathe was rich, and it wasn't enough. That's the whole story, really. The rest is just how deep it went."). ctell(hathe_greedy, 1, "Rich as a lord can be, and he wanted more. Hollin told it that way, and Hollin was hard to please."). ctell(hathe_greedy, 2, "He had plenty and wanted plenty more. I have met that sort in my shop. They don't buy rope.").
kknows(hathe_set_miners_dig, heard, none). ctell(hathe_set_miners_dig, 0, "He set miners to dig for silver under the keep. They were good at it. That was the trouble."). ctell(hathe_set_miners_dig, 1, "Silver was what Hathe wanted, so he put men to digging under his own floor. Folk have done stupider things. Not many."). ctell(hathe_set_miners_dig, 2, "Hathe's miners went down looking for silver. Every hall you walk through down there, somebody swung a pick for it.").
kknows(rock_warmer_deeper, heard, none). ctell(rock_warmer_deeper, 0, "The deeper the miners dug, the warmer the rock got. A sensible man would have taken the hint."). ctell(rock_warmer_deeper, 1, "Warm rock, the further down they went. Miners know that's wrong. They kept going anyway, because a lord was paying."). ctell(rock_warmer_deeper, 2, "Rock is meant to be cold underground. Hathe's got warmer with every level. I've felt it myself, and I didn't like it either.").
kknows(miners_found_ember, heard, none). ctell(miners_found_ember, 0, "In the deepest hall they didn't find silver. They found the ember. Worst bargain anyone ever dug up."). ctell(miners_found_ember, 1, "They went looking for silver and found a coal that never cools. I'd have filled the hole back in."). ctell(miners_found_ember, 2, "Down in the last hall the miners broke through to the ember. That's where the trouble starts, and it hasn't stopped since.").
kknows(hathe_vanished, heard, none). ctell(hathe_vanished, 0, "Hathe went down after the ember, and nobody saw him again. Fifty-five years back, near enough, before I was born."). ctell(hathe_vanished, 1, "He went down himself to fetch it. Nobody saw him come up. The vaults don't hand back lords any easier than delvers."). ctell(hathe_vanished, 2, "Lord Hathe followed his ember into the dark and that was the end of him, as far as anyone knows. Greed walks you a long way down.").
kknows(miners_ran, heard, none). kneed_told(miners_ran, hathe_vanished). ctell(miners_ran, 0, "His miners waited for him, then they ran, and never came back. I don't blame them."). ctell(miners_ran, 1, "They gave him a while. Then they ran. Not one of them came back for wages, which tells you something."). ctell(miners_ran, 2, "The miners had the sense their master lacked. They waited, they ran, and they kept running.").
kknows(keep_fell, heard, none). ctell(keep_fell, 0, "With no lord in it, the keep fell to ruin. Walls don't keep themselves."). ctell(keep_fell, 1, "Nobody stayed to mend it once Hathe was gone. Fifty-odd winters did the rest."). ctell(keep_fell, 2, "A keep needs a lord, or at least somebody with a ladder. It got neither, and now it gets me.").
kknows(keep_looks, seen, none). ctell(keep_looks, 0, "Half a roof, broken walls, leaves heaped in the courtyard every autumn. And the gate on the Hollin road, broken, like everything else."). ctell(keep_looks, 1, "It looks like what it is: a lord's house that lost its lord. The courtyard fills with leaves each autumn and nobody sweeps them."). ctell(keep_looks, 2, "Broken gate on the road, broken walls, half a roof. My half of the roof is the better half, mostly.").
kknows(hathe_greedy_verdict, own, none). ctell(hathe_greedy_verdict, 0, "A greedy man who dug where he should have stopped. That's my verdict, and it was most of Hollin's."). ctell(hathe_greedy_verdict, 1, "What do I think of Hathe? He dug where he should have stopped. I've paid for it, and so did my brother."). ctell(hathe_greedy_verdict, 2, "Greedy. There's no kinder word that's also true. He dug past where any sane man would stop.").
kknows(miners_heard_bell, heard, none). kneed_told(miners_heard_bell, hathe_vanished). ctell(miners_heard_bell, 0, "Old folk in Hollin used to say the miners heard a bell ringing far below on the day Hathe vanished. Then it stopped. Grandmothers' tales, but they all told it the same."). ctell(miners_heard_bell, 1, "There's a story of a bell. The day Hathe went down, the miners heard it ringing under their feet. Then nothing. I don't laugh at that one."). ctell(miners_heard_bell, 2, "Hollin said a bell rang deep down when Hathe disappeared, and then went quiet. Make of it what you like. Hollin did.").
kknows(who_dug_vaults, seen, none). ctell(who_dug_vaults, 0, "There's a room down there of bare stone and old dust, and someone built it long ago. Whether Hathe's miners dug it all or broke into something older, nobody knows."). ctell(who_dug_vaults, 1, "Most of it is miners' work. Then there's a room that's older than picks ought to be. I stood in it once and didn't stay."). ctell(who_dug_vaults, 2, "Did the miners dig every hall? Maybe. Maybe they broke into something already waiting. Nobody can say, and I'm not going back to ask.").
kknows(vaults_five_levels, seen, none). ctell(vaults_five_levels, 0, "Five levels under the keep, each worse than the last. Rooms joined by passages cut through the rock."). ctell(vaults_five_levels, 1, "Five of them. Corwin and I mapped every one. The fifth is where the maps stop being useful."). ctell(vaults_five_levels, 2, "Rooms and passages, five levels down, and every level teaches you the one above was easy.").
kknows(monsters_wake_at_sight, seen, none). ctell(monsters_wake_at_sight, 0, "Things sleep in the rooms down there, and they sleep light. Go quiet, and don't be seen till you mean it."). ctell(monsters_wake_at_sight, 1, "Most of them sleep, and not one has ever come looking for this room. That's why my shop's safe. Knock on wood."). ctell(monsters_wake_at_sight, 2, "Nothing down there stirs until it lays eyes on you. A quiet room isn't empty. It's waiting for you to walk in.").
kknows(stairs_farthest, seen, none). ctell(stairs_farthest, 0, "The stairs down are never anywhere near where you came in. The vaults like you to earn them."). ctell(stairs_farthest, 1, "Looking for the stairs? Keep walking. They're never close to where you came down, not once in twenty years."). ctell(stairs_farthest, 2, "The stairs down are always at the far end of things. Twenty years, and they never once did me a favour.").
kknows(rest_advice, seen, none). ctell(rest_advice, 0, "I never shut my eyes down there till it was quiet. Not nearly quiet. Quiet."). ctell(rest_advice, 1, "Sleep down there when every room near you is quiet, and not a minute before. I've known men who napped early. I've known them, past tense."). ctell(rest_advice, 2, "Tired? Everyone's tired down there. Sleep when it's safe, not when you want to. The vaults don't wait for you to finish yawning.").
kknows(corridor_advice, seen, none). ctell(corridor_advice, 0, "I always kept to the narrow places. A room is where you get surrounded."). ctell(corridor_advice, 1, "Find a passage and let them come to you. Single file is the only fair fight down there."). ctell(corridor_advice, 2, "One at a time, in a corridor. If you remember one thing I tell you, remember that. Then buy a potion.").
kknows(vaults_warmer_deeper, seen, none). ctell(vaults_warmer_deeper, 0, "Cool and damp near the top, warmer as you go down. By the fifth you'll want to take your coat off. Don't."). ctell(vaults_warmer_deeper, 1, "The first level smells like a wet cellar. The bottom smells like an oven left on. In between, it warms by degrees."). ctell(vaults_warmer_deeper, 2, "It gets warmer the deeper you go. Most holes in the ground do the opposite. That ought to worry people more than it does.").
kknows(vaults_noises, seen, none). ctell(vaults_noises, 0, "They drip and scratch all night, and something far below howls now and then. It's when they go quiet that you worry."). ctell(vaults_noises, 1, "Noise down there is normal. Silence isn't. If the dripping stops, look round."). ctell(vaults_noises, 2, "I can hear it from my cot some nights, the scratching and the odd howl. The quiet nights are the ones I don't sleep.").
kknows(every_blow_lands, seen, none). ctell(every_blow_lands, 0, "Nobody gets lucky down there. Not them, not you. A fight comes down to where you stand."). ctell(every_blow_lands, 1, "Luck doesn't live in the vaults. Get close and you'll get hurt. Stand somewhere better."). ctell(every_blow_lands, 2, "Down there nothing glances off. It's all a matter of footing. I believe in luck, mind, but only up here.").
kknows(each_kind_strikes, seen, none). ctell(each_kind_strikes, 0, "Each kind of creature has its own way of coming at you. Learn their habits and you'll live longer than most."). ctell(each_kind_strikes, 1, "A kobold doesn't hit like a spider, and a skeleton doesn't hit like either. Learn them all. It's cheaper than potions."). ctell(each_kind_strikes, 2, "Every beast down there has its habits, same as people. The careful delver learns them before he needs them.").
kknows(deeps_welcome, seen, none). ctell(deeps_welcome, 0, "The first time you go down somewhere new, the vaults offer you a gift. More strength, a tougher hide, that sort of thing."). ctell(deeps_welcome, 1, "Every time you go deeper, something down there offers you a gift. The vaults are generous like that, which is what worries me."). ctell(deeps_welcome, 2, "You'll be offered something on every new level. Strength, toughness, reach. Take it, by all means. Just don't thank it.").
kknows(gifts_kind_or_lure, heard, none). ctell(gifts_kind_or_lure, 0, "Delvers call those gifts the deep's welcome, and argue whether it's a kindness or a lure. They argue it in my shop, usually."). ctell(gifts_kind_or_lure, 1, "Some say the deep's welcome is the vaults being kind. Others say it's bait. Both sides have buried friends."). ctell(gifts_kind_or_lure, 2, "Kindness or lure: that's the argument every delver has about the gifts, sooner or later. Usually later, and lower down.").
kknows(gifts_lure, own, none). kneed_told(gifts_lure, deeps_welcome). ctell(gifts_lure, 0, "The deep's welcome is a lure. Nothing down there gives you anything for free. It wants you one level further."). ctell(gifts_lure, 1, "A lure, I say. A gift on every level, and every level deeper. Work it out."). ctell(gifts_lure, 2, "I took the gifts too, mind. Took them all the way to the fifth. That's how I know they're bait.").
kknows(rat_where, seen, none). ctell(rat_where, 0, "Giant rats, the first two levels. Quick teeth, never alone, and they bite whatever's beside them."). ctell(rat_where, 1, "Rats, of the cellars. One's nothing. Ten is a bad afternoon. They live up top, on the first and second."). ctell(rat_where, 2, "You'll meet rats first. Never one at a time, and they'll bite whatever's next to them, friend or foe. Keep your back to a wall.").
kknows(kobold_where, seen, none). ctell(kobold_where, 0, "Kobolds on the first two levels: small, scaled and spiteful, with spear and shield."). ctell(kobold_where, 1, "Small, scaly and mean, carrying a spear and a shield and a grudge. First and second levels. I carve them for the children, fiercer than life."). ctell(kobold_where, 2, "Kobolds live near the top. Small things, but the spite comes in a full-sized helping. One left me this scar on my arm.").
kknows(kobold_reach, seen, none). ctell(kobold_reach, 0, "A kobold's spear reaches further than you'd think. Don't stand where it points; get in close and it's done."). ctell(kobold_reach, 1, "Never stand square in front of a kobold, just out of reach. That's where the spear goes. Come at it from the side."). ctell(kobold_reach, 2, "Their spears are longer than they are. Get off the line it points along, close up, and it's just a small angry lizard.").
kknows(kobold_reinforce, seen, none). ctell(kobold_reinforce, 0, "Kill one kobold and its cousins come to see why. They're nosy, and they hold a grudge."). ctell(kobold_reinforce, 1, "Kobolds come in packs. You kill one, and its cousins turn up to complain."). ctell(kobold_reinforce, 2, "Never assume a kobold is alone. Kill one and more come looking. Count your potions before you start.").
kknows(beetle_where, seen, none). ctell(beetle_where, 0, "Fire beetles, on the first four levels. They glow as they creep, so at least you see them coming."). ctell(beetle_where, 1, "The glowing things crawling about the first few levels are fire beetles. Down to the fourth. Handy light, until it isn't."). ctell(beetle_where, 2, "Beetles that glow. First level to the fourth. Corwin used to say they saved on lamp oil. He didn't mean it kindly.").
kknows(beetle_burst, seen, none). ctell(beetle_burst, 0, "A fire beetle bursts when it dies. Don't be leaning over it when it does."). ctell(beetle_burst, 1, "Beetles go off when they die, and they take your eyebrows with them. Ask anyone who's stood too close."). ctell(beetle_burst, 2, "Kill a fire beetle from as far back as you can manage. It bursts. I have one eye left, and I mean to keep it.").
kknows(spider_where, seen, none). ctell(spider_where, 0, "On the second level the cave spiders join the rats, kobolds and beetles. That's where it stops being easy."). ctell(spider_where, 1, "Spiders start on the second level. Everything from the first is still there too. The vaults only add, they never subtract."). ctell(spider_where, 2, "Second level, you get spiders as well as the rest. Bound for the second? Look up now and then.").
kknows(spider_looks, seen, none). ctell(spider_looks, 0, "Cave spiders, of the deep dark: eight legs and patience. They drop from the ceiling."). ctell(spider_looks, 1, "Eight legs, and more patience than I ever had. They wait up on the ceiling and come down on your head."). ctell(spider_looks, 2, "Spiders down there aren't the kind you shoo out of a window. They sit in the dark above you and drop when you pass.").
kknows(spider_leap, seen, none). ctell(spider_leap, 0, "Spiders leap crooked, sideways and over. Never quite where you were looking."). ctell(spider_leap, 1, "Watch a spider's jump. Sideways, odd, never straight at you. Don't trust the gap between you."). ctell(spider_leap, 2, "They don't come at you straight. They hop sideways and over, like they're dancing. Ugly dancers.").
kknows(spider_look_up, seen, none). ctell(spider_look_up, 0, "Look up now and then. Spiders drop from the ceiling. I tell everyone bound for the second level."). ctell(spider_look_up, 1, "My advice for the second level: look up. Only now and then, mind. The other things come from the side."). ctell(spider_look_up, 2, "Mind the ceiling on the second level. Spiders drop. That's what I tell everyone, and some of them even listen.").
kknows(comb_found, own, none). ctell(comb_found, 0, "Best haul of my life: a silver comb, off a sleeping kobold on the second level. I gave it to my mother."). ctell(comb_found, 1, "A silver comb, pinched from a kobold that was fast asleep. Second level. Mother kept her hair in it and her opinions out of it, mostly."). ctell(comb_found, 2, "Twenty years of delving, and the best thing I found was a comb. Silver. It went to my mother, which was the only place it could go.").
kknows(skeleton_where, seen, none). ctell(skeleton_where, 0, "Skeletons begin on the third level. From there down you'll never be short of them."). ctell(skeleton_where, 1, "Third level is where the skeletons start. Before that, it's all things that bleed."). ctell(skeleton_where, 2, "Skeletons: third level and below. That's where the vaults stop pretending to be a cellar.").
kknows(skeleton_what, seen, none). ctell(skeleton_what, 0, "Skeletons are old archers that never laid down their bows. They shoot from angles you don't expect."). ctell(skeleton_what, 1, "Old bowmen, still shooting. Crooked shots, never straight at you. Keep your head down."). ctell(skeleton_what, 2, "Bones with bows. They never put them down, and they still shoot crooked. Mind where you stand.").
kknows(skeleton_tireless, seen, none). ctell(skeleton_tireless, 0, "Skeletons don't tire and they don't bleed. Break them, don't poke them."). ctell(skeleton_tireless, 1, "A heavy blade or a blunt one. You can't wear a skeleton down, so smash it."). ctell(skeleton_tireless, 2, "They'll outlast you if you let them. No tiring, no bleeding. Break them quick and move on.").
kknows(skeletons_hathe_guards, heard, none). ctell(skeletons_hathe_guards, 0, "Some in Hollin used to say the skeletons are Lord Hathe's own guards, still at their posts. Nobody can prove it."). ctell(skeletons_hathe_guards, 1, "There's a tale they're Hathe's guards, still standing watch. Loyal past dying. I've never asked one."). ctell(skeletons_hathe_guards, 2, "Hollin said the skeletons were Hathe's men. Could be. They certainly act like they're still being paid.").
kknows(ghoul_where_claim, seen, none). ctell(ghoul_where_claim, 0, "Ghouls start on the fourth level. Long arms, always hungry. Keep a potion close; their claws leave you weak."). ctell(ghoul_where_claim, 1, "Fourth level is where I met ghouls. You'll know them: long arms, and a hunger that doesn't stop for manners."). ctell(ghoul_where_claim, 2, "Ghouls, fourth level down. That's how I remember it, and I remember it more than I'd like.").
kknows(ogre_looks, seen, none). ctell(ogre_looks, 0, "Ogres begin on the fourth level. Big and slow, and one fills a passage by itself."). ctell(ogre_looks, 1, "Fourth level brings ogres. Wide as a cart and twice as slow. You'll see one before it sees you, if you're lucky."). ctell(ogre_looks, 2, "An ogre takes up half a room. Hard to miss. That's the good news about ogres. There isn't much other news.").
kknows(ogre_strikes, seen, none). ctell(ogre_strikes, 0, "An ogre hits like a falling door, but it takes its time about it. Make it chase you through a doorway."). ctell(ogre_strikes, 1, "That club comes down like a door off its hinges, and it's slow coming up again. Use that. And lead it through a doorway."). ctell(ogre_strikes, 2, "Ogres are slow but they hit hard. Get a doorway between you and it, so it has to squeeze. Then you've got a fair fight.").
kknows(level4_roamers, seen, none). ctell(level4_roamers, 0, "On the fourth level you'll find ghouls, skeletons and spiders roaming as well as ogres. And it's warmer."). ctell(level4_roamers, 1, "The fourth is busy. Ghouls, skeletons, spiders, ogres. It's warmer too, which sounds nice until you're there."). ctell(level4_roamers, 2, "Fourth level: everything from above that's still worth worrying about, plus ghouls and ogres, and the air getting warm.").
kknows(eye_lost, own, none). ctell(eye_lost, 0, "A wraith touched my face, and the eye went cold and dark. I still have the other. It's the good one."). ctell(eye_lost, 1, "The eye? A wraith. One touch, cold as a well in winter, and it never saw again."). ctell(eye_lost, 2, "I fought a wraith and lived. It cost me an eye. That's all the winning there was.").
kknows(eye_on_fourth, own, none). kneed_told(eye_on_fourth, eye_lost). ctell(eye_on_fourth, 0, "It was on the fourth level. A wraith, where I didn't expect one, and it took my eye."). ctell(eye_on_fourth, 1, "Fourth level, where it happened. I lost count of my age there and my eye along with it."). ctell(eye_on_fourth, 2, "Folk say wraiths keep to the fifth. The one that touched me was on the fourth. I know where I was standing.").
kknows(wraith_where, seen, none). ctell(wraith_where, 0, "Wraiths drift on the fifth level, like cold breath. Fight them fast. The longer they linger, the colder you get."). ctell(wraith_where, 1, "On the fifth you'll meet wraiths. Don't trade blows slowly with them. Quick, or not at all."). ctell(wraith_where, 2, "A wraith is cold breath with a grudge. Fifth level, mostly. Kill it fast, before the chill reaches your bones.").
kknows(level5_warden, seen, none). ctell(level5_warden, 0, "The fifth is the warden's level. Quiet and warm, with wraiths, ghouls, ogres and skeletons for company."). ctell(level5_warden, 1, "It's quiet on the fifth. Warm, too. That's the worst of it: the place feels almost kind, and it's full of wraiths and ogres."). ctell(level5_warden, 2, "The fifth belongs to the warden. Everything else down there is just keeping the chairs warm.").
kknows(embers_hall_where, seen, none). ctell(embers_hall_where, 0, "There are no stairs down from the fifth. Its farthest room is the Ember's Hall, the deepest room, where the fire under the keep burns."). ctell(embers_hall_where, 1, "The fifth is the bottom. Go to the farthest room and you're in the Ember's Hall. Then there's nowhere further to go, except up."). ctell(embers_hall_where, 2, "No stairs below the fifth. Just the Ember's Hall at the far end, warm as a forge. I saw it once, and turned back.").
kknows(ember_in_hall, seen, none). ctell(ember_in_hall, 0, "The ember rests in its cradle in the Ember's Hall, and the warden stands beside it."). ctell(ember_in_hall, 1, "Where's the ember? In its cradle, in the deepest hall, with the warden right beside it. Plan accordingly."). ctell(ember_in_hall, 2, "It sits in its cradle in the deepest hall, and the warden stands beside it. Nobody gets one without the other.").
kknows(lantern_on_stairs, found, none). ctell(lantern_on_stairs, 0, "I found Corwin's lantern on the stairs that come down into the fifth level. Hanging there. Nothing else."). ctell(lantern_on_stairs, 1, "His lantern hangs on the stairs into the fifth. That's where I found it, and that's all I found."). ctell(lantern_on_stairs, 2, "On the fifth-level stairs there's a lantern. It was Corwin's. He always held it high, and now it hangs there instead.").
kknows(ember_never_cools, seen, none). ctell(ember_never_cools, 0, "The ember's a coal that never cools. The fire under the keep, that never went out."). ctell(ember_never_cools, 1, "A coal that never cools. Fifty-odd years since Hathe's miners found it, and it hasn't so much as dimmed."). ctell(ember_never_cools, 2, "It's the fire under the keep, and it has never once gone out. I've had hearths I wished were half so loyal. Not that one.").
kknows(ember_looks, seen, none). ctell(ember_looks, 0, "A lump of black coal split by light, with a small flame standing on top. It sits in a squat iron cradle on three feet."). ctell(ember_looks, 1, "Looks like nothing much. Black coal with cracks of light in it, a little flame on top, in an iron cradle on three legs."). ctell(ember_looks, 2, "I saw it once, from far off. Black, split with light, a small flame on top, sitting in its squat cradle like a kettle on a hob.").
kknows(ember_not_safe, seen, none). ctell(ember_not_safe, 0, "It's hot, it's magic, and it's not safe. Any one of those would be enough."). ctell(ember_not_safe, 1, "Not safe. Not to hold, not to want, not to stand near. I don't know what it is, but I know that much."). ctell(ember_not_safe, 2, "The ember is hot and magic and dangerous. Folk hear the first two and forget the third.").
kknows(ember_wishes, heard, none). ctell(ember_wishes, 0, "Fools think the ember grants wishes. I've buried a few who thought so."). ctell(ember_wishes, 1, "There's talk it grants wishes. There's talk about a lot of things. Hathe wished, and look where he is."). ctell(ember_wishes, 2, "Wishes, they say. A coal that grants wishes. If it did, you'd think the vaults would be a nicer place.").
kknows(ember_to_sea, own, none). ctell(ember_to_sea, 0, "It should be thrown into the sea, where nothing can wish on it."). ctell(ember_to_sea, 1, "Put it at the bottom of the sea. Let the fish make what they like of it. Nobody else should get the chance."). ctell(ember_to_sea, 2, "I've never seen the sea, but I know what it's for. Drowning that ember.").
kknows(jar_reward, own, none). ctell(jar_reward, 0, "Under the counter there's a jar of coins for whoever finally deals with the ember. Call it a reward."). ctell(jar_reward, 1, "That jar? For the one who deals with the ember, at last. A reward, and a hope at once. Don't tell Wick, he thinks it's his."). ctell(jar_reward, 2, "I keep a jar under the counter. It fills slowly. It goes to whoever puts an end to that coal.").
kknows(vaults_warm_from_ember, heard, none). ctell(vaults_warm_from_ember, 0, "Folk say the ember's the reason the vaults are warm, and the reason anything lives down there at all."). ctell(vaults_warm_from_ember, 1, "They say it warms the whole place, and everything that lives there lives off it. I wouldn't bet against that."). ctell(vaults_warm_from_ember, 2, "The story goes that without the ember the vaults would be cold and empty. Sounds like a good reason to drown it.").
kknows(cinders_sparks, heard, none). ctell(cinders_sparks, 0, "Folk say cinders are the ember's sparks. Every creature down there carries a bit of its warmth, and spills it out as cinders when it falls."). ctell(cinders_sparks, 1, "Cinders, they say, are the ember's warmth coming back out of whatever you've just killed. Sounds right to me."). ctell(cinders_sparks, 2, "The story is every creature in the vaults has a little of the ember in it. Kill one, and out it comes as cinders.").
kknows(cinders_gather, seen, none). ctell(cinders_gather, 0, "Delvers swear cinders make them stronger. They don't last, though. Dawdle and they're gone."). ctell(cinders_gather, 1, "Cinders don't wait for you. Stop to look and they're gone, and your strength with them, like a candle."). ctell(cinders_gather, 2, "That's how delvers get stronger: cinders. Quick hands. Stop to admire them and they'll burn out before you do.").
kknows(rift_no_cinders, heard, none). ctell(rift_no_cinders, 0, "Things that come through a rift gate leave no cinders, they say, because the ember never warmed them. They belong to elsewhere."). ctell(rift_no_cinders, 1, "Kill something that came out of a gate, and you get nothing for it. Never warmed by the ember, so the story goes."). ctell(rift_no_cinders, 2, "Gate-born things leave no cinders. Folk say they belong somewhere else entirely. Fine. They can go back there.").
kknows(ember_breathing, heard, none). ctell(ember_breathing, 0, "Hollin children used to say if you listened at the top stair on a winter night, you could hear the ember breathing."). ctell(ember_breathing, 1, "There's a children's tale: put your ear to my top stair in winter and the ember breathes at you. They dare each other to try."). ctell(ember_breathing, 2, "On winter nights, so the children say, the ember breathes, and you can hear it from the top stair.").
kknows(ember_breathing_drafts, own, none). kneed_told(ember_breathing_drafts, ember_breathing). ctell(ember_breathing_drafts, 0, "That breathing at the top stair is the drafts. And Wick."). ctell(ember_breathing_drafts, 1, "Breathing ember? It's the wind in the old stairs, and a cat who snores. I've lived here eleven years; I'd know."). ctell(ember_breathing_drafts, 2, "The children hear the ember breathe. I hear drafts and Wick. One of us is right, and it's the one who lives here.").
kknows(warden_set_guard, seen, none). ctell(warden_set_guard, 0, "The warden was set to guard the ember, and it has not slept."). ctell(warden_set_guard, 1, "Set to guard it, and it's done nothing else since. Never slept. I've watched."). ctell(warden_set_guard, 2, "It guards the ember. That's all it does, and it does it better than anything I've ever met.").
kknows(warden_looks, seen, none). ctell(warden_looks, 0, "A towering shape in horned plate armour, with a long cruel-bladed polearm, and small flames lick round its feet."). ctell(warden_looks, 1, "Horned armour, taller than a door, and a polearm with a blade you don't want to look at twice. Little flames at its feet."). ctell(warden_looks, 2, "You'll know it. Horns, plate, a long blade on a pole, fire round its boots. Nothing else down there looks like that.").
kknows(warden_never_sleeps, seen, none). ctell(warden_never_sleeps, 0, "Big, patient, and it does not sleep. Never tires, never leaves the fifth level."). ctell(warden_never_sleeps, 1, "The warden never sleeps and never leaves the fifth. If you're waiting for it to nod off, pack for a long wait."). ctell(warden_never_sleeps, 2, "It doesn't tire. It doesn't sleep. It doesn't come up. That last one's the only comfort I've got.").
kknows(warden_strongest, seen, none). ctell(warden_strongest, 0, "Its blade reaches further than you'd believe, all the way round, and it's by far the strongest thing in the vaults."). ctell(warden_strongest, 1, "Nothing down there comes close to the warden. That blade on a pole sweeps all round it. There's no safe side up close."). ctell(warden_strongest, 2, "Strongest thing in the vaults, by a long way. Long reach, and on every side. Keep your distance till you're sure.").
kknows(corwin_went_fifth, seen, none). ctell(corwin_went_fifth, 0, "About twelve years ago Corwin went down to the fifth level. He'd been before. That time was different."). ctell(corwin_went_fifth, 1, "Corwin went to the fifth, twelve years back near enough. He went laughing. He always did."). ctell(corwin_went_fifth, 2, "Twelve years ago, Corwin took the stairs down to the fifth. I've counted the years since. I'm better at those than my own.").
kknows(corwin_kept, found, none). ctell(corwin_kept, 0, "The warden kept him. I went down after; I found his lantern on the stairs, and nothing else."). ctell(corwin_kept, 1, "Corwin? The warden kept him, on the fifth level. Kept. I choose that word."). ctell(corwin_kept, 2, "Twelve years ago the warden kept my brother. I went looking. The vaults gave me back a lantern.").
kknows(warden_keeps, own, none). kneed_told(warden_keeps, corwin_kept). ctell(warden_keeps, 0, "The warden keeps things. It does not always kill them. That's why I say kept."). ctell(warden_keeps, 1, "Kept, not killed. I know the difference, and I'm careful with it. The warden keeps things."). ctell(warden_keeps, 2, "Folk say the warden killed Corwin. I say it kept him. It keeps things; it doesn't always kill them.").
kknows(corwin_no_bones, found, none). ctell(corwin_no_bones, 0, "Nobody has found Corwin's bones. Whether he's alive, nobody knows."). ctell(corwin_no_bones, 1, "I looked, twice. No bones. Make of that what you will. I don't know, and I won't pretend."). ctell(corwin_no_bones, 2, "There are no bones of his, not that anyone's found. So I can't tell you he's dead, and I can't tell you he isn't.").
kknows(warden_side, seen, none). kneed_trust(warden_side, 3). ctell(warden_side, 0, "Since you've been decent: the warden is slow to turn. Strike from its side, never its front. Corwin learned that too late."). ctell(warden_side, 1, "Between us: get to its side. It's slow to turn. That's how I learned it, and how Corwin didn't."). ctell(warden_side, 2, "Never face the warden head on. It turns slowly; take its side and keep it. I tell friends. You'll do.").
kknows(warden_maker_unknown, heard, none). ctell(warden_maker_unknown, 0, "Who set the warden to guard the ember, nobody knows. Plenty say they do."). ctell(warden_maker_unknown, 1, "Who put it there? Nobody can tell you. Hollin had three answers, which means it had none."). ctell(warden_maker_unknown, 2, "That I can't tell you. Someone or something set it to guard the ember. I've never met anyone who knows which.").
kknows(warden_set_by_hathe, heard, none). ctell(warden_set_by_hathe, 0, "Some say Lord Hathe set the warden there, to keep his treasure. It would be like him."). ctell(warden_set_by_hathe, 1, "One story has it Hathe put the warden down there to guard what he'd found. Nobody's proved it."). ctell(warden_set_by_hathe, 2, "Hathe set it there, some say, to keep his treasure safe. If so, it's kept it fifty years past him.").
kknows(warden_made_by_ember, heard, none). ctell(warden_made_by_ember, 0, "Another story says the ember made the warden out of the deep's own heat, to keep itself."). ctell(warden_made_by_ember, 1, "Some folk say the ember made its own guard, out of heat and rock. I don't know. I'd rather not."). ctell(warden_made_by_ember, 2, "There's talk the ember built the warden itself, to keep itself. A coal that hires its own doorman. Maybe.").
kknows(warden_is_hathe, heard, none). kneed_told(warden_is_hathe, hathe_vanished). ctell(warden_is_hathe, 0, "Some whisper the warden is Lord Hathe himself, grown into his armour. Nobody can prove it."). ctell(warden_is_hathe, 1, "The worst of the stories: that the warden is Hathe, still down there, grown into his armour."). ctell(warden_is_hathe, 2, "Hollin used to whisper the warden is Hathe. Went down for his treasure and never left it. I don't repeat that one at night.").
kknows(gate_looks, seen, none). ctell(gate_looks, 0, "A rift gate's an old stone arch set in the wall of a room, opened onto elsewhere. It hums, and a little vortex turns in it."). ctell(gate_looks, 1, "Portals, some call them. Old stone arches, humming, with a little whirl turning inside. Built into a wall."). ctell(gate_looks, 2, "You'll hear it before you see it. An arch of old stone, a hum, and a small vortex spinning where the doorway ought to be.").
kknows(gate_spawns, seen, none). ctell(gate_spawns, 0, "A rift gate keeps sending creatures out, always the same kind, one after another, out of its mouth."). ctell(gate_spawns, 1, "A gate keeps sending. Give it a little while and another of the same kind steps out in front of it."). ctell(gate_spawns, 2, "Leave a gate open and it'll keep feeding you creatures, one after another. The vaults have a sense of humour.").
kknows(gate_mouth, seen, none). ctell(gate_mouth, 0, "Corwin used to stand square in a gate's mouth. Said nothing cared to come through with him in the way."). ctell(gate_mouth, 1, "Here's a trick Corwin had: stand right in the gate's way. Nothing much likes coming out past you."). ctell(gate_mouth, 2, "The gate's mouth is the safest spot in that room, odd as it sounds. Nothing wants to come through you.").
kknows(gate_sealed, seen, none). ctell(gate_sealed, 0, "Break a gate's stone and it closes, and leaves cinders. Left alone, it gutters out by itself after a while."). ctell(gate_sealed, 1, "Gates can be broken, if you've the arm for it, and they pay in cinders. Or wait, and it goes out on its own, eventually."). ctell(gate_sealed, 2, "Gates don't last. Break the stone and it seals, cinders and all. Ignore it and it gutters out, but not before it's sent you company.").
kknows(gate_no_rest, seen, none). ctell(gate_no_rest, 0, "You can't rest in a room with an open gate. The hum keeps you awake."). ctell(gate_no_rest, 1, "Don't bother lying down near a gate. That hum gets inside your head. Seal it or move on."). ctell(gate_no_rest, 2, "No sleep with a gate open. I've tried. The humming alone is worse than Corwin's singing.").
kknows(elsewhere_unknown, heard, none). ctell(elsewhere_unknown, 0, "Where elsewhere is, nobody knows. The gates open onto it, and that's all anyone can tell you."). ctell(elsewhere_unknown, 1, "Elsewhere? Nobody knows where it is. Not me, not the wise folk, not anyone who came back."). ctell(elsewhere_unknown, 2, "That I can't tell you. Elsewhere is where the gates go. Nobody's mapped it, and I mapped five levels.").
kknows(elsewhere_unpleasant, own, none). ctell(elsewhere_unpleasant, 0, "Elsewhere is somewhere even less pleasant than the fifth level. I don't want to find out."). ctell(elsewhere_unpleasant, 1, "Wherever it is, it's worse than the fifth. Look what it sends out."). ctell(elsewhere_unpleasant, 2, "I've been to the fifth level and I'll tell you this: elsewhere is worse. I'll take it on trust.").
kknows(shop_storeroom, own, none). ctell(shop_storeroom, 0, "This was the keep's old storeroom, right beside the vaults' first room. Nothing from down there has ever crossed my doorstep."). ctell(shop_storeroom, 1, "My shop was Hathe's storeroom once. It sits next to the first room of the vaults, and not one creature has come through that door."). ctell(shop_storeroom, 2, "Old storeroom, beside the first room. Closest you can get to the dark and still have a counter.").
kknows(shop_looks, own, none). ctell(shop_looks, 0, "Four walls, half a roof and one lintel with a temper. Mind the doorframe."). ctell(shop_looks, 1, "I patched it myself. It drips only when it wants attention. Like Wick."). ctell(shop_looks, 2, "It's not much: four walls and half a roof. But it's dry, mostly, and it's mine.").
kknows(sign_words, own, none). ctell(sign_words, 0, "Ashby's, Last Shop Before The Dark. I painted it with one eye, so the letters lean."). ctell(sign_words, 1, "The sign says Ashby's, Last Shop Before The Dark. The letters lean. So do I."). ctell(sign_words, 2, "Painted it myself. One eye makes for leaning letters. It still says what it needs to: last shop before the dark.").
kknows(slate_what, own, none). ctell(slate_what, 0, "Names go on the slate by the door when delvers go down, and come off when they come up. One has been on it eleven years. Corwin's."). ctell(slate_what, 1, "The slate? Down, your name goes on. Up, it comes off. I'd like yours to come off."). ctell(slate_what, 2, "Everyone who goes down gets chalked up. Most come off again. Corwin's has been on there eleven years.").
kknows(shop_fittings, own, none). ctell(shop_fittings, 0, "My old shield props up the counter, my old rope holds up a shelf, and there's a cot in the back."). ctell(shop_fittings, 1, "That shield under the counter went down with me for twenty years. Now it holds up the counter. Easier work."). ctell(shop_fittings, 2, "The rope on that shelf carried my brother and me five levels down. It holds up jars now. There's a cot in the back where I sleep.").
kknows(wick_under_counter, own, none). ctell(wick_under_counter, 0, "Wick lives under the counter. Don't reach under without asking."). ctell(wick_under_counter, 1, "The cat's under the counter. Most days, all day. He considers it his shop."). ctell(wick_under_counter, 2, "Under the counter, that's where Wick lives. I just keep the shop around him.").
kknows(shop_sells, own, none). ctell(shop_sells, 0, "Healing potions, finer blades, torches. I sell. I don't buy."). ctell(shop_sells, 1, "Potions, blades and torches, that's all I carry. Don't bring me what you've dragged up. I don't buy."). ctell(shop_sells, 2, "Potions from my own still, blades from what delvers trade or leave behind. I sell them on. I don't buy anything back, not even good stories.").
kknows(shop_opened, own, none). ctell(shop_opened, 0, "I opened the spring after I came up alone. Eleven years ago now."). ctell(shop_opened, 1, "Eleven springs this shop's been open. The first one came after the worst winter of my life."). ctell(shop_opened, 2, "I came up alone, sat a winter, and opened this place in the spring. Somebody had to sell the potions.").
kknows(hollin_where, seen, none). ctell(hollin_where, 0, "Hollin's an hour's walk up the road from the keep, past the broken gate."). ctell(hollin_where, 1, "Up the road, past the broken gate, an hour on foot. I walked it a thousand times. Not any more."). ctell(hollin_where, 2, "An hour up the road. That's Hollin. Close enough to see from the gate, too far once you're down the stairs.").
kknows(hollin_what, seen, none). ctell(hollin_what, 0, "One inn, one baker, one market day, and a great many opinions about me. That's how I left it. Safe. The vaults keep their own."). ctell(hollin_what, 1, "Hollin was small and safe when I left it. Nothing comes up out of the vaults. The opinions about me were the only danger."). ctell(hollin_what, 2, "It had an inn, a baker and a market day. And views on me, plenty. But nobody there got eaten, so it was a fair trade.").
kknows(carvings_bought, own, none). ctell(carvings_bought, 0, "Delvers get my carvings, little kobolds with fierce faces. For luck. Some come back for a second, which is luck enough."). ctell(carvings_bought, 1, "I carve kobolds. Fierce ones. Every delver who passes gets one for luck. Free. Cheaper than a funeral."). ctell(carvings_bought, 2, "The carvings sell better than the potions, some weeks. Little kobolds, fiercer than the real thing. The children love them.").
kknows(children_dare, own, none). ctell(children_dare, 0, "Children creep to the top stair and dare each other down. I send them home with a carved kobold and a fierce scowl."). ctell(children_dare, 1, "Hollin children used to dare each other down to the keep's top stair. I did it myself, once. Nobody dares now: these stairs don't go back up."). ctell(children_dare, 2, "The top stair was a dare in Hollin when I was small. Now it's a door that opens one way. Nobody dares that.").
kknows(hollin_sends_food, own, none). ctell(hollin_sends_food, 0, "I eat what the vaults give. Fruit from the forest deep down, and game I won't name. I don't starve, and I don't complain. Much."). ctell(hollin_sends_food, 1, "Fruit from the deep forest, and game. Don't ask which game. I'm not complaining. Wick catches most of it."). ctell(hollin_sends_food, 2, "The vaults feed me. Fruit from far below, and meat I don't name. Odd fare, but I don't go hungry.").
kknows(baker_daughter_married, own, none). ctell(baker_daughter_married, 0, "The baker's daughter was my sweetheart, once. She married a man with two eyes and no vaults. Her bread was the best thing up top."). ctell(baker_daughter_married, 1, "Long ago, there was the baker's daughter. She chose a man with both eyes and no stairs. Sensible. I still miss the bread."). ctell(baker_daughter_married, 2, "She married well: two eyes, no vaults. I'd have done the same in her place. Her bread I still dream about, some nights.").
kknows(coast_road_farthest, own, none). ctell(coast_road_farthest, 0, "The coast road beyond Hollin is the farthest I've ever been. I've never seen the sea."). ctell(coast_road_farthest, 1, "Never seen the sea. Walked the coast road a way once, and turned back. Vaults I know. Water I don't."). ctell(coast_road_farthest, 2, "Fifty-odd years, and the farthest I've been is the coast road past Hollin. The sea I know only from what folk say.").
kknows(coast_road_end, heard, none). ctell(coast_road_end, 0, "The coast road ends at the sea, at a little port called Saltmere. That's where the foreign ships put in."). ctell(coast_road_end, 1, "Follow the coast road to its end and you'll reach Saltmere, and the sea. So I'm told. I've never got that far."). ctell(coast_road_end, 2, "Saltmere, at the end of the coast road. Foreign ships come in there. I hear about it; I've never been.").
kknows(father_kept_by_sea, own, none). ctell(father_kept_by_sea, 0, "Our father sailed on the sea, and the sea kept him. Same as the vaults kept Corwin."). ctell(father_kept_by_sea, 1, "My father went to sea and the sea kept him. Ashbys get kept. I'm trying to break the habit."). ctell(father_kept_by_sea, 2, "The sea took our father. Kept him, I should say. I've never seen it, and it's had one of mine already.").
kknows(brannoc_born, own, none). ctell(brannoc_born, 0, "I was born on a goat farm two valleys over, about fifty-one years ago."). ctell(brannoc_born, 1, "Goats. That's where I started, two valleys over. Fifty-one years back, or near it."). ctell(brannoc_born, 2, "A goat farm, two valleys over. Mother had goats and opinions, and plenty of both.").
kknows(corwin_born, own, none). ctell(corwin_born, 0, "Corwin was born two years before me. He never let me forget it."). ctell(corwin_born, 1, "He came first, Corwin, by two years. Same goat farm. He was louder from the start, I'm told."). ctell(corwin_born, 2, "Two years older, my brother. Born on the same farm. He got there first, as with everything.").
kknows(corwin_found_stairs, seen, none). ctell(corwin_found_stairs, 0, "About thirty-one years ago Corwin found the stairs under the keep. I wish he'd found a nice field."). ctell(corwin_found_stairs, 1, "It was Corwin found the stairs, thirty-odd years back. He came running to fetch me like he'd found treasure."). ctell(corwin_found_stairs, 2, "Thirty-one years ago, my brother found those stairs. Everything since has been at the bottom of them, one way or another.").
kknows(brothers_delved, own, none). ctell(brothers_delved, 0, "Twenty years we delved, Corwin and I. He led the way down; I carried the rope and the sense. We mapped every level to the fifth."). ctell(brothers_delved, 1, "Corwin went first, always. I came behind with the rope and the sense. Twenty years, and every level mapped."). ctell(brothers_delved, 2, "Two brothers, twenty years, five levels. He had the courage. I had the rope. Between us we had one good delver.").
kknows(brannoc_climbed_alone, own, none). kneed_told(brannoc_climbed_alone, corwin_kept). ctell(brannoc_climbed_alone, 0, "After the warden kept Corwin, I climbed up alone. Longest climb of my life."). ctell(brannoc_climbed_alone, 1, "I came up by myself. Two of us went down. I don't recommend counting that way."). ctell(brannoc_climbed_alone, 2, "Every stair of the way up, I was alone. That's when the limp started, I think. The stairs always win.").
kknows(brannoc_went_back, own, none). kneed_told(brannoc_went_back, corwin_kept). ctell(brannoc_went_back, 0, "Twice I went back down. All I found was Corwin's lantern, on the fifth-level stairs."). ctell(brannoc_went_back, 1, "I went down after him two more times. The vaults gave me his lantern and kept the rest."). ctell(brannoc_went_back, 2, "Twice I went back for him. Found the lantern on the stairs into the fifth. Nothing else, either time.").
kknows(lydia_went_down, seen, none). ctell(lydia_went_down, 0, "A samurai came through this autumn, bought a potion, and went down. That one's name is on my slate. I'd like to see it come off."). ctell(lydia_went_down, 1, "Lydia went down a few days back. One potion, paid in a coin with a hole in it, and a bow for the cat. The cat allowed it."). ctell(lydia_went_down, 2, "Lydia was here, then took the stairs. Polite, quiet, in a hurry and careful about it. Rare combination. Still on my slate.").
kknows(player_came, seen, none). ctell(player_came, 0, "You came a few days after Lydia went down. Two in one autumn. That's busy, for me."). ctell(player_came, 1, "Lydia went down, and a few days later in you walked. The stairs are getting popular."). ctell(player_came, 2, "You're the second this autumn. Lydia was here a few days before you. Mind the doorframe, same as Lydia did.").
kknows(brannoc_who, own, none). ctell(brannoc_who, 0, "Brannoc Ashby. Twenty years delving, eleven keeping the last shop before the dark."). ctell(brannoc_who, 1, "I used to go down. Now I sell to those who still do. Twenty years one way, eleven the other."). ctell(brannoc_who, 2, "Who am I? A delver who came up one eye short and opened a shop. It's a living.").
kknows(brannoc_age, own, none). ctell(brannoc_age, 0, "Fifty-one, or fifty-two. I lost count somewhere on the fourth level."). ctell(brannoc_age, 1, "Fifty-one, I think. Maybe fifty-two. The fourth level took my eye and my arithmetic."). ctell(brannoc_age, 2, "Old enough. Fifty-one or two. Counting stopped mattering around the fourth level.").
kknows(brannoc_looks, own, none). ctell(brannoc_looks, 0, "One eye, a limp from the stairs, and a kobold scar on my arm. The stairs always win in the end."). ctell(brannoc_looks, 1, "What happened to me? A wraith took the eye, the stairs took the knee, and a kobold left me this on the arm."). ctell(brannoc_looks, 2, "I limp. The stairs did that. Twenty years of them, and they always win. The scar's a kobold. The eye's a wraith.").
kknows(brannoc_whittles, own, none). ctell(brannoc_whittles, 0, "I'm usually whittling a kobold. Keeps the hands busy and the children happy."). ctell(brannoc_whittles, 1, "This? Half a kobold. Give me an hour and it'll be a whole one, and fiercer than you."). ctell(brannoc_whittles, 2, "I whittle. Kobolds, mostly. I've looked at enough of them to get the faces right.").
kknows(brannoc_manner, own, none). ctell(brannoc_manner, 0, "I'm fair to the polite. The rude pay extra. And I talk to the cat; he doesn't answer, which suits us both."). ctell(brannoc_manner, 1, "Be civil and you'll get a fair price. Be rude and you'll get a fairer one, for me."). ctell(brannoc_manner, 2, "I talk to Wick more than to customers. He's ruder than any of them, and pays nothing at all.").
kknows(brannoc_wants, own, none). ctell(brannoc_wants, 0, "I want two things. The ember thrown into the sea, and Corwin accounted for."). ctell(brannoc_wants, 1, "Two things. The ember at the bottom of the sea, and my brother accounted for. That's the whole list."). ctell(brannoc_wants, 2, "What do I want? That coal drowned. And to know what became of Corwin. Not much to ask. Not little either.").
kknows(brannoc_dream_day, own, none). kneed_told(brannoc_dream_day, brannoc_wants). ctell(brannoc_dream_day, 0, "If both came true, I'd shut the shop for one day, watch the ember sink in the sea, and fetch my brother home. Then maybe a garden."). ctell(brannoc_dream_day, 1, "One day closed, the first in eleven years. Walk to the sea, watch it sink. Fetch Corwin. Then grow something that grows upward."). ctell(brannoc_dream_day, 2, "A garden, after. Something that grows up instead of down. But first the sea, the ember, and my brother home.").
kknows(brannoc_hopes, own, none). kneed_trust(brannoc_hopes, 3). ctell(brannoc_hopes, 0, "I still hope Corwin's alive. I'm a little ashamed of it. I dream of a lantern coming up the stairs."). ctell(brannoc_hopes, 1, "Since you ask, and you've been decent: I think he might be down there yet. Daft, I know. Nobody has found his bones."). ctell(brannoc_hopes, 2, "Some nights I dream of a lantern coming up the stairs, held high, the way he held it. Wick wakes me. I'm grateful, mostly.").
kknows(brannoc_keeps_lamp, own, none). kneed_trust(brannoc_keeps_lamp, 3). ctell(brannoc_keeps_lamp, 0, "I keep the lamp lit and his name on the slate. If Corwin ever climbs those stairs, someone ought to be at the top of them."). ctell(brannoc_keeps_lamp, 1, "Why is the lamp always lit? So someone's at the top of the stairs, if Corwin ever comes up them."). ctell(brannoc_keeps_lamp, 2, "His name stays on the slate and the lamp stays lit. Call it habit. It isn't.").
kknows(corwin_brother, own, none). ctell(corwin_brother, 0, "Corwin, my elder brother. Older by two years and louder by twenty."). ctell(corwin_brother, 1, "Corwin was the elder. Two years older, and twenty times louder. Braver than me, and less careful."). ctell(corwin_brother, 2, "My brother. Two years older and twice as loud, at least. He went first, everywhere.").
kknows(corwin_looks, seen, none). ctell(corwin_looks, 0, "Tall and quick, Corwin, with a laugh you could hear two rooms off. He always held his lantern high."). ctell(corwin_looks, 1, "You'd have heard him before you saw him. A laugh two rooms off. Then the lantern, held up high."). ctell(corwin_looks, 2, "Tall, quick on his feet, laughing. And that lantern up over his head, so the rest of us could see.").
kknows(corwin_sang, seen, none). ctell(corwin_sang, 0, "He sang all the way down the stairs and said the monsters liked it. They didn't."). ctell(corwin_sang, 1, "Corwin sang on the stairs. Every time. Claimed the monsters enjoyed it. I can tell you they did not."). ctell(corwin_sang, 2, "He'd sing going down. Loud. Said it put the monsters in a good mood. I said it woke them. I was right.").
kknows(corwin_laughed, seen, none). ctell(corwin_laughed, 0, "Corwin laughed at everything down there, the warden included. He said thank you to kobolds. They never once said it back."). ctell(corwin_laughed, 1, "He told the kobold joke better than I do. He did the faces. I only do the words, and the words were never the funny part."). ctell(corwin_laughed, 2, "Polite to kobolds, Corwin was. Thanked them. I never knew what for, and I don't think they did either.").
kknows(corwin_heard_bell, told, corwin). kneed_trust(corwin_heard_bell, 3). ctell(corwin_heard_bell, 0, "Corwin swore he heard a bell on the fifth level. Faint and sweet, he said, somewhere under the warden's hall."). ctell(corwin_heard_bell, 1, "Once, coming back up, my brother told me he'd heard a bell ringing below the warden's hall. I've told that to one other soul."). ctell(corwin_heard_bell, 2, "A bell, on the fifth level, faint and sweet. That's what Corwin said he heard. He wasn't a man who heard things, as a rule.").
kknows(bell_was_heat, own, none). kneed_told(bell_was_heat, corwin_heard_bell). ctell(bell_was_heat, 0, "I put Corwin's bell down to the heat. The fifth level does that to your ears, I told him. I'm less sure now."). ctell(bell_was_heat, 1, "The heat, I said. Warm rock rings in your head after a while. He let me think I'd won the argument."). ctell(bell_was_heat, 2, "Heat plays tricks down there. That was my answer to his bell, and I gave it quick, the way you do when you'd rather not think further.").
kknows(mother_ashby_what, own, none). ctell(mother_ashby_what, 0, "Our mother had goats and opinions. More of the second, and the goats knew better than to argue."). ctell(mother_ashby_what, 1, "Goats and opinions, that was our mother. She'd have had words for the pair of us going down those stairs."). ctell(mother_ashby_what, 2, "Mother? Goats and opinions. She had plenty of both, and gave the opinions away free.").
kknows(wick_cross, seen, none). ctell(wick_cross, 0, "Wick is cross with everyone. Me included, and I feed him."). ctell(wick_cross, 1, "That's Wick. He's mine, or I'm his. Either way he's cross about it."). ctell(wick_cross, 2, "Don't take it to heart. Wick is cross with the whole world, and I've been in it longest.").
kknows(wick_rats, seen, none). ctell(wick_rats, 0, "Wick kills more rats than any delver I've sold to. I've thought of putting him on the slate."). ctell(wick_rats, 1, "Most of my customers come back with rat bites. Wick comes back with rats."). ctell(wick_rats, 2, "Best ratter in the valley, and he works for scraps. Some of my customers could learn from him.").
kknows(wick_kind, own, none). ctell(wick_kind, 0, "He's cross, but he lends the warm end of the bench to tired folk. Sit, if he allows it."). ctell(wick_kind, 1, "When I dream badly, Wick sits on my chest till I wake. He'd deny it."). ctell(wick_kind, 2, "For all his temper, Wick knows a tired customer and a bad night when he meets one. Kinder than he lets on.").
kknows(wick_came_up, seen, none). ctell(wick_came_up, 0, "He came up the stairs one morning, alone and cross, and never left. Which stairs, I couldn't rightly say."). ctell(wick_came_up, 1, "One morning there he was, coming up the stairs like he owned them. He stayed. I wasn't consulted."). ctell(wick_came_up, 2, "Which stairs did he come up? I'll leave that to you. He came up cross, and he's stayed cross.").
kknows(wick_from_vaults, heard, none). ctell(wick_from_vaults, 0, "The children say Wick came up from the vaults, and that's why nothing scares him. I don't argue with children or cats."). ctell(wick_from_vaults, 1, "Delvers swear he came up from the deep levels. I neither agree nor argue. Ask him."). ctell(wick_from_vaults, 2, "Came up from the vaults, the children say, so he fears nothing. Could be. He's certainly never feared me.").
kknows(wick_fur_stone, told, lydia). ctell(wick_fur_stone, 0, "Lydia noticed Wick's fur smells of warm stone. I'd never thought about it. Now I can't stop."). ctell(wick_fur_stone, 1, "Warm stone, that's what he smells of. The samurai pointed it out. I'd been too close to notice."). ctell(wick_fur_stone, 2, "Sniff him if you dare. Warm stone, faintly. Lydia caught it in one visit, and I've lived with him for years.").
kknows(wick_age, own, none). ctell(wick_age, 0, "How old is Wick? He won't say, and I didn't ask."). ctell(wick_age, 1, "Older than he looks, younger than he acts, or the other way round. He's never said."). ctell(wick_age, 2, "I've never asked his age. Some things a cat keeps to himself, and I've learned not to pry.").
kknows(wick_sat_lydia, seen, none). ctell(wick_sat_lydia, 0, "Wick sat on Lydia's feet. Just walked over and sat, as if they'd agreed on it beforehand."). ctell(wick_sat_lydia, 1, "The samurai stood at my counter and Wick settled on those boots like a warm stone. Nobody moved till he did."). ctell(wick_sat_lydia, 2, "Lydia bowed to the cat, and the cat sat on Lydia's feet. Fair trade, I suppose.").
kknows(wick_never_before, own, none). kneed_told(wick_never_before, wick_sat_lydia). ctell(wick_never_before, 0, "He's never sat on anyone's feet before. Not mine, not anyone's."). ctell(wick_never_before, 1, "All the years I've had him, Wick never did that for a soul. I took note."). ctell(wick_never_before, 2, "Never once sat on a customer, that cat. Cats know things. Or he wanted warm feet.").
kknows(potion_from_herbwife, own, none). ctell(potion_from_herbwife, 0, "The potions I brew myself, in the still, from the deep forest's fruit. Red, bitter, tastes like a boot, and closes a wound quick."). ctell(potion_from_herbwife, 1, "Drink it fast and don't smell it. I brew them myself, and I've never cared much for taste."). ctell(potion_from_herbwife, 2, "Healing potion, out of my own still. Tastes like a boot. A boot that saves your life, mind.").
kknows(herbwife_name, seen, none). ctell(herbwife_name, 0, "Maudie Fenn, though nobody called her anything but the herb-wife. Small, round, and she saw everything."). ctell(herbwife_name, 1, "Green-stained fingers, a kitchen full of drying bundles, and eyes sharp as a skewer. That was the herb-wife, last I saw her."). ctell(herbwife_name, 2, "Her name's Maudie Fenn. Small and round and sharp-eyed. Don't let the size fool you.").
kknows(herbwife_scolds, own, none). ctell(herbwife_scolds, 0, "The herb-wife knew my mother, so she scolded me as if I were ten. I was near forty. She didn't care."). ctell(herbwife_scolds, 1, "Every time I went up the hill Maudie told me off. Our mother's friends never stop being our mother's friends."). ctell(herbwife_scolds, 2, "She knew our mother. So to her I'm still a boy with mud on him, and she says so.").
kknows(song_bell, heard, none). ctell(song_bell, 0, "The herb-wife knew the old songs about Lord Hathe. One's about a bell that went down singing."). ctell(song_bell, 1, "There was a song in Hollin about the bell that went down singing. Maudie knew it, if you asked nicely."). ctell(song_bell, 2, "Old folk in Hollin sang of Lord Hathe, and one verse has a bell going down singing. I used to think it was only a song.").
kknows(herbwife_mint, own, none). ctell(herbwife_mint, 0, "The herb-wife used to tie mint on every cork, for luck. I threw it away. Now I tie a leaf from the deep forest on mine. Habit."). ctell(herbwife_mint, 1, "Maudie tied mint to her corks for luck, back when. I threw it out. These days I tie a forest leaf on my own. Don't tell her."). ctell(herbwife_mint, 2, "The mint was the herb-wife's habit, back when. Luck, she said. Nonsense, I said. Now I tie a leaf from the deep forest on every cork anyway.").
kknows(herbwife_wants, told, herbwife). ctell(herbwife_wants, 0, "Maudie wanted me up the hill living like a person. She'd never come near the keep herself."). ctell(herbwife_wants, 1, "The herb-wife wanted the vaults quiet and me out of them. She was half right."). ctell(herbwife_wants, 2, "She wouldn't come near the keep, and every time I saw her she told me to come up the hill and live like a person.").
kknows(blade_from_smith, own, none). ctell(blade_from_smith, 0, "The finer blades come down with delvers, and stay when the delvers don't go on. A hand longer than usual, and they hold an edge."). ctell(blade_from_smith, 1, "Good steel, not magic. Delvers bring it down, the dead leave it behind, and I sell it to folk who want a hand more reach."). ctell(blade_from_smith, 2, "No enchantments on those, only good steel that keeps its edge. Down there, that's what you want.").
kknows(smith_name, seen, none). ctell(smith_name, 0, "The smith was Garrow. Broad, slow to speak, soot to the elbows."). ctell(smith_name, 1, "Garrow says one word where most say ten, and he's black to the elbows with soot."). ctell(smith_name, 2, "Broad man, slow-spoken, sooty as a chimney. That's Garrow, and you'll not hurry him.").
kknows(smith_grandfather, heard, none). ctell(smith_grandfather, 0, "Garrow's grandfather dug for Lord Hathe. One of the miners who ran."). ctell(smith_grandfather, 1, "His grandfather was one of Hathe's miners. Ran when the lord didn't come back up. Sensible man."). ctell(smith_grandfather, 2, "There's a miner in Garrow's blood. His grandfather dug under the keep for Lord Hathe, and left it quick.").
kknows(smith_grudge, told, smith). ctell(smith_grudge, 0, "Garrow won't come within a mile of the keep. His family never forgave it."). ctell(smith_grudge, 1, "The smith's people have held a grudge against this hill since his grandfather's day. Can't say I blame them."). ctell(smith_grudge, 2, "Garrow forges my blades and won't bring them here himself. A mile off is as close as he comes.").
kknows(buckle_made, told, lydia). ctell(buckle_made, 0, "Garrow made Lydia a new buckle for one of those western boots, and wouldn't take a coin for it."). ctell(buckle_made, 1, "The samurai's boot had Garrow's buckle on it. New. The smith wouldn't be paid, I'm told."). ctell(buckle_made, 2, "Lydia came down the stairs with a new buckle from Garrow, free of charge. He never did that for me.").
kknows(buckle_why, told, lydia). kneed_told(buckle_why, buckle_made). ctell(buckle_why, 0, "Garrow's reason: anyone walking toward the keep needs their coin more than he does. He's not wrong."). ctell(buckle_why, 1, "He said anyone headed for the keep needs the money more. Grim, but kindly meant."). ctell(buckle_why, 2, "That's Garrow. Thinks folk walking toward this hill need every coin they've got. Most of them do.").
kknows(lydia_who, told, lydia). ctell(lydia_who, 0, "A samurai, from Oshiren. Thirty or so, I'd guess. Came a long way."). ctell(lydia_who, 1, "Lydia's from a land called Oshiren. A samurai, which as I understand it is a sort of sworn sword."). ctell(lydia_who, 2, "Samurai from Oshiren. Not old, not young. Younger than me, anyway, which is most people.").
kknows(oshiren_where, told, lydia). ctell(oshiren_where, 0, "Oshiren is far to the east, a year's sailing. Islands in the mist, by Lydia's telling."). ctell(oshiren_where, 1, "A year at sea to get here, from islands somewhere east. I've never been past the coast road."). ctell(oshiren_where, 2, "East, past the sea I've never seen, a year's sailing. Mist-wrapped islands. Sounds damp.").
kknows(lydia_hunts_bell, told, lydia). ctell(lydia_hunts_bell, 0, "That one's down there hunting a bell. The Rain Bell. One bell, nothing else."). ctell(lydia_hunts_bell, 1, "A bronze bell is what the samurai's after. Came all the way from Oshiren for it."). ctell(lydia_hunts_bell, 2, "Lydia's hunting the Rain Bell. Asked me about it straight out. I went quiet, which is an answer of sorts.").
kknows(lydia_manner, seen, none). ctell(lydia_manner, 0, "Cautious, quiet, patient. And something pressing underneath, I'd say. You can see it in the eyes."). ctell(lydia_manner, 1, "The samurai doesn't waste words or move without thinking. But there's a hurry in there, held down tight."). ctell(lydia_manner, 2, "Quiet as a cellar and twice as careful. Something's driving that one, though. I didn't ask what.").
kknows(bell_looks, told, lydia). ctell(bell_looks, 0, "Bronze, the size of a lantern, green with age. Raindrops on the sides and one heron. That's how Lydia put it."). ctell(bell_looks, 1, "A bronze bell with a heron on it, gone green. Size of Corwin's lantern, near enough."). ctell(bell_looks, 2, "Old bronze gone green, raindrops cast falling down its sides, a single heron. I'd know it if I saw it.").
kknows(miners_heat, heard, none). ctell(miners_heat, 0, "Hathe's miners couldn't bear the heat of the deep in the end. I don't blame them. I've felt it."). ctell(miners_heat, 1, "The deeper they dug, the warmer it got, till the miners couldn't stand it. The fifth level still breathes like an oven."). ctell(miners_heat, 2, "In the end the heat beat Hathe's miners. Rock warm to the hand, air thick as soup. I know the feeling.").
kknows(hathe_carried_bell, heard, none). ctell(hathe_carried_bell, 0, "Old folk say Lord Hathe carried a bell down himself. The miners heard it ring below them, then stop."). ctell(hathe_carried_bell, 1, "Hathe took a bell down into the deep with his own hands, so the story goes. Then nobody saw him again."). ctell(hathe_carried_bell, 2, "The lord went down with a bell. The ringing stopped. So did Hathe. That's the Hollin version.").
kknows(bell_near_warden, told, lydia). kneed_told(bell_near_warden, corwin_heard_bell). ctell(bell_near_warden, 0, "Lydia thinks the bell lies near the warden's hall, maybe among the things it keeps. Corwin's ears would agree."). ctell(bell_near_warden, 1, "Among the warden's keepings, the samurai reckons. That's where things that go down that far end up."). ctell(bell_near_warden, 2, "Near the warden's hall, Lydia believes. I'd have said that's a bad place to look for anything. I still say it.").
kknows(bell_where_unknown, own, none). ctell(bell_where_unknown, 0, "Where's the bell exactly? I don't know. Nobody does. Somewhere below, past where sense goes."). ctell(bell_where_unknown, 1, "If I knew where that bell lay, I'd have told Lydia. I don't."). ctell(bell_where_unknown, 2, "Down there somewhere. That's all anyone can tell you about the bell, and anyone who says more is selling something.").
kknows(lydia_wants_only_bell, told, lydia). ctell(lydia_wants_only_bell, 0, "Lydia wants the bell and nothing else. Not the ember, not gold. Not even my jar, which is a first."). ctell(lydia_wants_only_bell, 1, "I mentioned the jar under the counter. The samurai didn't so much as glance at it. Only the bell."). ctell(lydia_wants_only_bell, 2, "Gold, the ember, my reward money: none of it. Just one old bell. I liked that.").
kknows(lydia_desperate, seen, none). ctell(lydia_desperate, 0, "Lydia wasted no time in here, but didn't rush either. A delver who dies on the second level gets nothing done."). ctell(lydia_desperate, 1, "In a hurry, that one, but careful about it. Whatever the hurry is, I wasn't told."). ctell(lydia_desperate, 2, "Some come in rushing and go down rushing. Lydia hurried slow, if you follow. That's how you come back.").
kknows(lydia_build, seen, none). ctell(lydia_build, 0, "Middle height, slender, still as a post. Masked over nose and mouth, so you only see the eyes. Dark, steady eyes."). ctell(lydia_build, 1, "Black hair tied high, a mask below the eyes, and a thin white scar across the back of the left hand."). ctell(lydia_build, 2, "Very still, the samurai. Doesn't fidget. You get a pair of dark eyes over a mask, and that's your lot.").
kknows(lydia_armour_looks, seen, none). ctell(lydia_armour_looks, 0, "Dark lacquered armour laced with faded blue cord, over grey travelling clothes. Not made anywhere near here."). ctell(lydia_armour_looks, 1, "Armour like a beetle's back, dark and glossy, tied with old blue cord. Lydia wears it like a second skin."). ctell(lydia_armour_looks, 2, "Faded blue lacing on dark lacquer. Some house's colour, I'd guess. Plain grey clothes under it.").
kknows(lydia_gear, seen, none). ctell(lydia_gear, 0, "Two swords at the left hip, one iron star at the right, and a little black case on the belt. Smelled of cedar smoke."). ctell(lydia_gear, 1, "Western boots, one with Garrow's buckle. Odd under that armour, but sensible."). ctell(lydia_gear, 2, "Two swords, a throwing star, a lacquer case, and a whiff of temple smoke. I've had stranger customers. Not many.").
kknows(lydia_visit_shop, seen, none). ctell(lydia_visit_shop, 0, "A samurai came through three days before you. Lydia, by name."). ctell(lydia_visit_shop, 1, "Three days back, Lydia came under my doorframe. Remembered to duck, too, which is more than most."). ctell(lydia_visit_shop, 2, "You're not the first stranger this week. Lydia was in, three days before you. A polite one.").
kknows(lydia_bought_potion, seen, none). ctell(lydia_bought_potion, 0, "One potion, no haggling, paid in a silver coin with a square hole in it. It's nailed up by the slate."). ctell(lydia_bought_potion, 1, "Never seen a coin like it: square hole, foreign silver. I nailed it up instead of spending it."). ctell(lydia_bought_potion, 2, "Lydia bought one healing potion and paid in Oshiren silver. Didn't haggle. I almost felt cheated of the sport.").
kknows(lydia_bowed_wick, seen, none). ctell(lydia_bowed_wick, 0, "Lydia bowed to Wick on the way in. The cat allowed it."). ctell(lydia_bowed_wick, 1, "First customer who ever bowed to my cat. Wick took it as his due."). ctell(lydia_bowed_wick, 2, "A proper bow, to Wick. Not to me, mind. No complaint; he's the senior partner.").
kknows(lydia_promise, seen, none). kneed_told(lydia_promise, corwin_heard_bell). ctell(lydia_promise, 0, "Lydia promised to look for Corwin, and give him a message if found: your brother waited."). ctell(lydia_promise, 1, "For the bell story, the samurai offered a promise: to look for my brother and tell him I waited. I hadn't asked."). ctell(lydia_promise, 2, "Your brother waited. That's the message Lydia carries down for Corwin. I'd not thought anyone would offer.").
kknows(lydia_on_slate, own, none). ctell(lydia_on_slate, 0, "LYDIA is on my slate now, in my leaning letters. That one means to wipe it off in person."). ctell(lydia_on_slate, 1, "I wrote the name up by the door. Lydia said the wiping would be done in person. I hope so."). ctell(lydia_on_slate, 2, "There's a new name on the slate. I'd like to see it come off, by its owner's own hand.").
kknows(sea_honest, told, lydia). ctell(sea_honest, 0, "Lydia told me about the sea. Very large, very cold, very honest. It would hold the ember."). ctell(sea_honest, 1, "I've never seen the sea. The samurai crossed a year of it. Says it's honest, and would hold the ember."). ctell(sea_honest, 2, "Very large, very cold, very honest. That's the sea, I'm told by one who crossed it. Big enough for a coal.").
kknows(brannoc_liked_sea, own, none). kneed_told(brannoc_liked_sea, sea_honest). ctell(brannoc_liked_sea, 0, "I liked that, about the sea being honest. More than I let on."). ctell(brannoc_liked_sea, 1, "Honest, and cold enough to hold the ember. I've been turning that over since. Don't tell anyone."). ctell(brannoc_liked_sea, 2, "It would hold the ember, the sea would. I nodded as if it were nothing. It wasn't nothing.").
kknows(lydia_polite, own, none). ctell(lydia_polite, 0, "Polite, quiet, in a hurry and careful about it. Rare combination."). ctell(lydia_polite, 1, "Best manners I've had across the counter this year. Quiet, too. Hurrying, but not foolishly."). ctell(lydia_polite, 2, "Polite to me, polite to the cat. Quiet. In a hurry, and careful with it. I could use more customers like that.").
kknows(lydia_falls, own, none). ctell(lydia_falls, 0, "If Lydia doesn't come back up, the name stays on the slate. Like Corwin's."). ctell(lydia_falls, 1, "Names come off when folk come up. If that one falls down there, it stays. I've one like that already."). ctell(lydia_falls, 2, "The vaults don't give second chances. If the samurai falls, the name stays up. That's what the slate is for.").
kknows(lydia_success_unknown, own, none). kneed_told(lydia_success_unknown, lydia_promise). ctell(lydia_success_unknown, 0, "Will Lydia find the bell? Or Corwin? I don't know. The slate will tell me."). ctell(lydia_success_unknown, 1, "Whether that one finds the bell, or finds my brother, nobody can say yet. I keep the lamp lit either way."). ctell(lydia_success_unknown, 2, "I've stopped guessing what comes up those stairs. Lydia might bring a bell, or news, or nothing.").
kknows(dark_below, seen, none). ctell(dark_below, 0, "Dark, mostly. The old lord's torches still burn in the cellars. Below that, only what glows by itself: ice, fungus, a few fish, and the ember at the bottom."). ctell(dark_below, 1, "Up here, the wall torches. In the caves, the ice gives a little. The roots have their glowing muck, the lake its fish. The rest is dark you bring your own light to."). ctell(dark_below, 2, "Twenty years I walked it. The deeper you go, the less there is to see by, until the fifth, where you'd rather not see.").
kknows(torch_light, seen, none). ctell(torch_light, 0, "Hold it up and you'll see the room round you. Put it away and you see what you saw before: not much."). ctell(torch_light, 1, "A good ring of light, held high. And they last; I dip them thick."). ctell(torch_light, 2, "Up, it lights the room round you. Down, it's a stick. It never goes out, which is more than I can say for most delvers.").
kknows(torch_hand, seen, none). ctell(torch_hand, 0, "It takes a hand. A knight gives up his shield to carry one, and feels the lack. A barbarian hardly notices; she's a hand to spare."). ctell(torch_hand, 1, "Mind which hand. A knight with a torch is a knight without his shield, and that's a poor trade in a tight spot. Barbarians don't care."). ctell(torch_hand, 2, "A torch is a hand you don't fight with. For a knight that's the shield hand. For a barbarian it's a hand she wasn't using.").
kknows(torch_made, own, none). ctell(torch_made, 0, "I dip them myself, of an evening, in pitch from the keep's old stores. Wick supervises."). ctell(torch_made, 1, "My own work. Rag, pitch, a good stick. The keep left barrels of pitch behind, and I'm putting them to use."). ctell(torch_made, 2, "Made them myself, here at the counter. Pitch from the old storeroom. They smell, but they burn.").
cphrase(attribute, 0, "{who} told me."). cphrase(attribute, 1, "That's {who}'s word, not mine."). cphrase(attribute, 2, "I had it from {who}."). cphrase(attribute, 3, "From {who}. I wasn't there."). cphrase(attribute, 4, "{who} said so, and I've no cause to doubt it.").
cphrase(seen, 0, "I saw it myself."). cphrase(seen, 1, "Aye, with my own eye."). cphrase(seen, 2, "Saw it with my own eye. The one I've still got."). cphrase(seen, 3, "I was there, more than once."). cphrase(seen, 4, "I saw it. Twenty years of stairs will show you most things.").
cphrase(not_seen, 0, "No, I didn't see it myself."). cphrase(not_seen, 1, "Not with my own eye, no."). cphrase(not_seen, 2, "I wasn't there for that."). cphrase(not_seen, 3, "Never saw it. But I know it all the same.").
cphrase(found, 0, "I found the signs of it myself."). cphrase(found, 1, "Nobody told me. I found it, down there."). cphrase(found, 2, "I worked it out the hard way, on the stairs."). cphrase(found, 3, "I found what was left. That told me enough."). cphrase(found, 4, "My own finding. Paid for in scars.").
cphrase(heard, 0, "It's what folk say."). cphrase(heard, 1, "That's old Hollin talk. Take it or leave it."). cphrase(heard, 2, "Rumour. Folk up the hill had plenty of it, and delvers bring the rest."). cphrase(heard, 3, "I heard it, same as everyone. Proves nothing."). cphrase(heard, 4, "Village talk. Some of it's even true.").
cphrase(own, 0, "That's my own life you're asking about."). cphrase(own, 1, "That's mine to know. I lived it."). cphrase(own, 2, "Nobody told me that. I was there for all of it."). cphrase(own, 3, "My own business, but I'll tell you.").
cphrase(unknown, 0, "I don't know {what}."). cphrase(unknown, 1, "{what}? That I couldn't tell you."). cphrase(unknown, 2, "Nobody ever told me {what}, and I never found out."). cphrase(unknown, 3, "I never learned {what}. The vaults don't explain themselves.").
cphrase(ask_back, 0, "I couldn't tell you. What do you make of it?"). cphrase(ask_back, 1, "You tell me. You've younger eyes, and two of them."). cphrase(ask_back, 2, "No idea. What's your guess?"). cphrase(ask_back, 3, "Beats me. What do you think?"). cphrase(ask_back, 4, "I've wondered that myself. What would you say?").
cphrase(correct, 0, "I never said that."). cphrase(correct, 1, "Not me. I'd remember saying that, and I don't."). cphrase(correct, 2, "I said no such thing. You'll be thinking of someone else."). cphrase(correct, 3, "That's not what I said. Listen closer."). cphrase(correct, 4, "Did I? I don't think I did.").
cphrase(confirm, 0, "Aye, I did."). cphrase(confirm, 1, "I did say it, and I meant it."). cphrase(confirm, 2, "Aye. I said it, and I'd say it again."). cphrase(confirm, 3, "That I did. My eye's bad, not my memory."). cphrase(confirm, 4, "Aye. I'll say it again if you like.").
cphrase(before, 0, "Before."). cphrase(before, 1, "Before. Years before."). cphrase(before, 2, "That came first."). cphrase(before, 3, "Before, as I reckon it."). cphrase(before, 4, "Before. Well before.").
cphrase(after, 0, "After."). cphrase(after, 1, "After. Some while after."). cphrase(after, 2, "That came later."). cphrase(after, 3, "After, as I reckon it."). cphrase(after, 4, "Later. Not by much, as these things go.").
cphrase(when, 0, "{when}."). cphrase(when, 1, "{when}, near enough."). cphrase(when, 2, "{when}, as I reckon it."). cphrase(when, 3, "{when}, give or take."). cphrase(when, 4, "{when}. I don't keep a calendar, but I keep that.").
cphrase(no_more, 0, "That's all I know of {what}."). cphrase(no_more, 1, "That's the lot on {what}. I've nothing more."). cphrase(no_more, 2, "I've told you all I have about {what}."). cphrase(no_more, 3, "There's no more to {what}, not from me."). cphrase(no_more, 4, "That's {what}, as far as I know it. The rest is dark.").
cphrase(locked, 0, "Ask me about {what} when I know you better."). cphrase(locked, 1, "{what}? Not today. Come back with a few more trips behind you."). cphrase(locked, 2, "Some things about {what} I keep for friends."). cphrase(locked, 3, "Not about {what}. Not yet."). cphrase(locked, 4, "I'll tell you more of {what} when you've been decent a while.").
cphrase(player_claim, 0, "Is that so. I'll remember you said it."). cphrase(player_claim, 1, "Hm. Your word for it, then."). cphrase(player_claim, 2, "Could be. I've heard stranger, and believed less."). cphrase(player_claim, 3, "If you say so. I'll not stake my roof on it."). cphrase(player_claim, 4, "That's news to me. I'll think on it.").
cphrase(agree, 0, "Aye. That's so."). cphrase(agree, 1, "Right enough."). cphrase(agree, 2, "Aye, you've got that right."). cphrase(agree, 3, "True. I'd not have said it better."). cphrase(agree, 4, "That's the size of it.").
cphrase(disagree, 0, "No. That's not how it is."). cphrase(disagree, 1, "You've got that wrong, friend."). cphrase(disagree, 2, "No. Whoever told you that was guessing."). cphrase(disagree, 3, "Not so. I'd know."). cphrase(disagree, 4, "That's not right. Ask me, and I'll tell you how it is.").
cphrase(already_heard, 0, "{who} told you that already, I'd wager."). cphrase(already_heard, 1, "You'll have had this from {who}. Here it is again."). cphrase(already_heard, 2, "{who} beat me to it, I expect."). cphrase(already_heard, 3, "I think {who} told you this. Still true."). cphrase(already_heard, 4, "Heard it from {who}, did you? Then hear it twice.").
cphrase(insist, 0, "It's true all the same."). cphrase(insist, 1, "I'll stand by it."). cphrase(insist, 2, "Say what you like. It's so."). cphrase(insist, 3, "I know what I know, and that's one of them."). cphrase(insist, 4, "I didn't learn that from a song. It's so.").
cphrase(concede, 0, "Could be. It's only what {who} said."). cphrase(concede, 1, "Maybe you're right. I only have it from {who}."). cphrase(concede, 2, "I won't swear to it. It came from {who}."). cphrase(concede, 3, "Could be wrong. I wasn't there, and {who} might have been guessing.").
cagenda(corridor_advice, 7).
cagenda(stairs_farthest, 6).
cagenda(monsters_wake_at_sight, 6). cagenda_when(monsters_wake_at_sight, depth, le, 1).
cagenda(rest_advice, 5).
cagenda(cinders_gather, 6).
cagenda(every_blow_lands, 5).
cagenda(kobold_reach, 7). cagenda_when(kobold_reach, depth, le, 2).
cagenda(kobold_reinforce, 6). cagenda_when(kobold_reinforce, depth, le, 2).
cagenda(beetle_burst, 6). cagenda_when(beetle_burst, depth, le, 4).
cagenda(spider_look_up, 7). cagenda_when(spider_look_up, depth, le, 3).
cagenda(spider_leap, 6). cagenda_when(spider_leap, depth, ge, 2). cagenda_when(spider_leap, depth, le, 4).
cagenda(gate_mouth, 7). cagenda_when(gate_mouth, depth, ge, 2).
cagenda(skeleton_tireless, 8). cagenda_when(skeleton_tireless, depth, ge, 2).
cagenda(skeleton_what, 7). cagenda_when(skeleton_what, depth, ge, 2).
cagenda(ogre_strikes, 9). cagenda_when(ogre_strikes, depth, ge, 3).
cagenda(wraith_where, 9). cagenda_when(wraith_where, depth, ge, 4).
cagenda(warden_strongest, 9). cagenda_when(warden_strongest, depth, ge, 4).
cagenda(level5_warden, 8). cagenda_when(level5_warden, depth, ge, 4).
cagenda(warden_never_sleeps, 7). cagenda_when(warden_never_sleeps, depth, ge, 4).
cagenda(embers_hall_where, 7). cagenda_when(embers_hall_where, depth, ge, 4).
cagenda(potion_from_herbwife, 8). cagenda_when(potion_from_herbwife, hp_low, eq, yes).
cagenda(ember_to_sea, 9). cagenda_when(ember_to_sea, has, eq, ember).
cagenda(ember_never_cools, 3).
cagenda(jar_reward, 3). cagenda_when(jar_reward, depth, ge, 3).
cagenda(corwin_kept, 3). cagenda_when(corwin_kept, depth, ge, 3).
cagenda(warden_keeps, 3). cagenda_when(warden_keeps, depth, ge, 4).
cagenda(brannoc_went_back, 3). cagenda_when(brannoc_went_back, depth, ge, 4).
cagenda(hathe_vanished, 2).
cagenda(miners_heard_bell, 2). cagenda_when(miners_heard_bell, depth, ge, 3).
cagenda(slate_what, 2).
cls_rec(brk_brother_alive, corwin_no_bones, 0). cls_rec(brk_brother_alive, warden_keeps, 1). cls_rec(brk_brother_alive, brannoc_keeps_lamp, 2).
cls_rec(brk_brother_alone, brannoc_climbed_alone, 0). cls_rec(brk_brother_alone, corwin_went_fifth, 1).
cls_rec(brk_brother_boys, corwin_found_stairs, 0).
cls_rec(brk_brother_carry, lantern_on_stairs, 0). cls_rec(brk_brother_carry, brannoc_went_back, 1).
cls_rec(brk_brother_delve_together, brothers_delved, 0).
cls_rec(brk_brother_fav_thing, corwin_laughed, 0). cls_rec(brk_brother_fav_thing, corwin_sang, 1).
cls_rec(brk_brother_found, brannoc_went_back, 0). cls_rec(brk_brother_found, lantern_on_stairs, 1). cls_rec(brk_brother_found, corwin_no_bones, 2).
cls_rec(brk_brother_kept_how, corwin_no_bones, 0). cls_rec(brk_brother_kept_how, warden_keeps, 1). cls_rec(brk_brother_kept_how, lantern_on_stairs, 2).
cls_rec(brk_brother_like, corwin_brother, 0). cls_rec(brk_brother_like, corwin_laughed, 1).
cls_rec(brk_brother_like_me, corwin_laughed, 0).
cls_rec(brk_brother_older, corwin_brother, 0). cls_rec(brk_brother_older, corwin_born, 1). cls_rec(brk_brother_older, brothers_delved, 2).
cls_rec(brk_brother_revenge, brannoc_wants, 0). cls_rec(brk_brother_revenge, ember_to_sea, 1).
cls_rec(brk_brother_search, brannoc_went_back, 0). cls_rec(brk_brother_search, lantern_on_stairs, 1).
cls_rec(brk_brother_story, comb_found, 0). cls_rec(brk_brother_story, corwin_sang, 1). cls_rec(brk_brother_story, corwin_laughed, 2).
cls_rec(brk_brother_what_happened, corwin_kept, 0). cls_rec(brk_brother_what_happened, corwin_no_bones, 1). cls_rec(brk_brother_what_happened, brannoc_climbed_alone, 2). cls_rec(brk_brother_what_happened, brannoc_went_back, 3).
cls_rec(brk_brother_when, corwin_went_fifth, 0). cls_rec(brk_brother_when, shop_opened, 1). cls_rec(brk_brother_when, slate_what, 2).
cls_rec(brk_brother_who, corwin_brother, 0). cls_rec(brk_brother_who, corwin_kept, 1). cls_rec(brk_brother_who, corwin_went_fifth, 2).
cls_rec(brk_brother_why_went, brannoc_climbed_alone, 0).
cls_rec(brk_carvings_what, carvings_bought, 0). cls_rec(brk_carvings_what, children_dare, 1).
cls_rec(brk_cat_age, wick_age, 0). cls_rec(brk_cat_age, wick_came_up, 1).
cls_rec(brk_cat_fear_wraith, wick_from_vaults, 0).
cls_rec(brk_cat_food, wick_rats, 0).
cls_rec(brk_cat_good, wick_cross, 0).
cls_rec(brk_cat_have, wick_under_counter, 0). cls_rec(brk_cat_have, wick_came_up, 1). cls_rec(brk_cat_have, wick_rats, 2).
cls_rec(brk_cat_hissed, wick_cross, 0).
cls_rec(brk_cat_likes_anyone, wick_cross, 0).
cls_rec(brk_cat_magic, wick_from_vaults, 0). cls_rec(brk_cat_magic, wick_came_up, 1).
cls_rec(brk_cat_origin, wick_from_vaults, 0). cls_rec(brk_cat_origin, wick_came_up, 1).
cls_rec(brk_cat_pet, wick_cross, 0).
cls_rec(brk_cat_rats, wick_rats, 0).
cls_rec(brk_cat_under_counter, wick_under_counter, 0).
cls_rec(brk_cat_vaults, wick_from_vaults, 0).
cls_rec(brk_ember_can_i_have, ember_in_hall, 0). cls_rec(brk_ember_can_i_have, shop_sells, 1). cls_rec(brk_ember_can_i_have, ember_to_sea, 2).
cls_rec(brk_ember_do, ember_never_cools, 0). cls_rec(brk_ember_do, vaults_warm_from_ember, 1). cls_rec(brk_ember_do, cinders_sparks, 2). cls_rec(brk_ember_do, rock_warmer_deeper, 3).
cls_rec(brk_ember_evil, ember_not_safe, 0). cls_rec(brk_ember_evil, ember_to_sea, 1).
cls_rec(brk_ember_fire, ember_never_cools, 0). cls_rec(brk_ember_fire, ember_looks, 1). cls_rec(brk_ember_fire, ember_not_safe, 2).
cls_rec(brk_ember_look, ember_looks, 0).
cls_rec(brk_ember_no_cap, ember_never_cools, 0).
cls_rec(brk_ember_origin, miners_found_ember, 0). cls_rec(brk_ember_origin, who_dug_vaults, 1). cls_rec(brk_ember_origin, smith_grandfather, 2). cls_rec(brk_ember_origin, rock_warmer_deeper, 3).
cls_rec(brk_ember_sea, ember_to_sea, 0). cls_rec(brk_ember_sea, sea_honest, 1). cls_rec(brk_ember_sea, father_kept_by_sea, 2). cls_rec(brk_ember_sea, jar_reward, 3).
cls_rec(brk_ember_seen, ember_in_hall, 0).
cls_rec(brk_ember_take, ember_to_sea, 0). cls_rec(brk_ember_take, jar_reward, 1).
cls_rec(brk_ember_touch, ember_not_safe, 0). cls_rec(brk_ember_touch, ember_never_cools, 1). cls_rec(brk_ember_touch, hathe_vanished, 2).
cls_rec(brk_ember_warm, rock_warmer_deeper, 0). cls_rec(brk_ember_warm, vaults_warmer_deeper, 1). cls_rec(brk_ember_warm, vaults_warm_from_ember, 2).
cls_rec(brk_ember_what, ember_never_cools, 0). cls_rec(brk_ember_what, ember_looks, 1). cls_rec(brk_ember_what, ember_not_safe, 2). cls_rec(brk_ember_what, vaults_warm_from_ember, 3).
cls_rec(brk_ember_where, embers_hall_where, 0). cls_rec(brk_ember_where, ember_in_hall, 1). cls_rec(brk_ember_where, level5_warden, 2).
cls_rec(brk_ember_why_want, ember_wishes, 0).
cls_rec(brk_ember_wishes, ember_wishes, 0). cls_rec(brk_ember_wishes, ember_to_sea, 1). cls_rec(brk_ember_wishes, gifts_lure, 2).
cls_rec(brk_ember_worse_deeper, vaults_warm_from_ember, 0). cls_rec(brk_ember_worse_deeper, cinders_sparks, 1). cls_rec(brk_ember_worse_deeper, vaults_five_levels, 2).
cls_rec(brk_eye_did_it_hurt, eye_lost, 0).
cls_rec(brk_eye_get_away, wraith_where, 0).
cls_rec(brk_eye_how, eye_lost, 0). cls_rec(brk_eye_how, eye_on_fourth, 1).
cls_rec(brk_eye_where, eye_on_fourth, 0).
cls_rec(brk_ghoul_beat, corridor_advice, 0).
cls_rec(brk_ghoul_what, ghoul_where_claim, 0).
cls_rec(brk_keep_name, sign_words, 0).
cls_rec(brk_keep_ruined, keep_fell, 0). cls_rec(brk_keep_ruined, miners_ran, 1). cls_rec(brk_keep_ruined, hathe_vanished, 2).
cls_rec(brk_kobold_clever, kobold_reinforce, 0).
cls_rec(brk_kobold_corwin_kind, corwin_laughed, 0).
cls_rec(brk_kobold_dangerous, kobold_reinforce, 0). cls_rec(brk_kobold_dangerous, corridor_advice, 1).
cls_rec(brk_kobold_fight, corridor_advice, 0). cls_rec(brk_kobold_fight, kobold_reinforce, 1).
cls_rec(brk_kobold_speak, corwin_laughed, 0).
cls_rec(brk_kobold_where, kobold_where, 0).
cls_rec(brk_lantern_what, lantern_on_stairs, 0).
cls_rec(brk_lantern_where_found, lantern_on_stairs, 0). cls_rec(brk_lantern_where_found, brannoc_went_back, 1).
cls_rec(brk_level1, rat_where, 0). cls_rec(brk_level1, kobold_where, 1). cls_rec(brk_level1, shop_storeroom, 2).
cls_rec(brk_level2, spider_where, 0). cls_rec(brk_level2, spider_look_up, 1). cls_rec(brk_level2, spider_looks, 2).
cls_rec(brk_level3, skeleton_where, 0). cls_rec(brk_level3, skeleton_tireless, 1).
cls_rec(brk_level4, ogre_looks, 0). cls_rec(brk_level4, eye_on_fourth, 1).
cls_rec(brk_level5, level5_warden, 0). cls_rec(brk_level5, embers_hall_where, 1). cls_rec(brk_level5, ember_in_hall, 2).
cls_rec(brk_level_hardest, level5_warden, 0).
cls_rec(brk_level_start, rat_where, 0). cls_rec(brk_level_start, kobold_where, 1). cls_rec(brk_level_start, corridor_advice, 2).
cls_rec(brk_levels_count, vaults_five_levels, 0). cls_rec(brk_levels_count, level5_warden, 1).
cls_rec(brk_levels_lore_dump, vaults_five_levels, 0). cls_rec(brk_levels_lore_dump, miners_found_ember, 1). cls_rec(brk_levels_lore_dump, stairs_farthest, 2). cls_rec(brk_levels_lore_dump, monsters_wake_at_sight, 3).
cls_rec(brk_lord_dug_himself, hathe_set_miners_dig, 0). cls_rec(brk_lord_dug_himself, miners_found_ember, 1). cls_rec(brk_lord_dug_himself, vaults_five_levels, 2).
cls_rec(brk_lord_fate, hathe_vanished, 0). cls_rec(brk_lord_fate, miners_ran, 1).
cls_rec(brk_lord_opinion, hathe_greedy_verdict, 0).
cls_rec(brk_lord_silver, miners_found_ember, 0). cls_rec(brk_lord_silver, hathe_vanished, 1). cls_rec(brk_lord_silver, comb_found, 2).
cls_rec(brk_lord_still_down, hathe_vanished, 0).
cls_rec(brk_lord_warden_took, hathe_vanished, 0). cls_rec(brk_lord_warden_took, corwin_kept, 1).
cls_rec(brk_lord_who, hathe_built_keep, 0). cls_rec(brk_lord_who, hathe_set_miners_dig, 1). cls_rec(brk_lord_who, miners_found_ember, 2). cls_rec(brk_lord_who, hathe_vanished, 3).
cls_rec(brk_lord_why_dig, hathe_set_miners_dig, 0). cls_rec(brk_lord_why_dig, miners_found_ember, 1). cls_rec(brk_lord_why_dig, hathe_greedy_verdict, 2).
cls_rec(brk_miners_where, miners_ran, 0).
cls_rec(brk_miners_why_run, miners_ran, 0). cls_rec(brk_miners_why_run, hathe_vanished, 1).
cls_rec(brk_monsters_count, rat_where, 0). cls_rec(brk_monsters_count, kobold_where, 1). cls_rec(brk_monsters_count, spider_where, 2). cls_rec(brk_monsters_count, skeleton_where, 3).
cls_rec(brk_monsters_weakest, rat_where, 0).
cls_rec(brk_monsters_why_wake, monsters_wake_at_sight, 0). cls_rec(brk_monsters_why_wake, shop_storeroom, 1).
cls_rec(brk_ogre_fight, ogre_strikes, 0).
cls_rec(brk_ogre_killed, ogre_strikes, 0).
cls_rec(brk_ogre_like, ogre_looks, 0). cls_rec(brk_ogre_like, ogre_strikes, 1).
cls_rec(brk_ogre_smart, ogre_looks, 0).
cls_rec(brk_parents_mother_like, mother_ashby_what, 0). cls_rec(brk_parents_mother_like, comb_found, 1).
cls_rec(brk_player_advice, rest_advice, 0). cls_rec(brk_player_advice, stairs_farthest, 1). cls_rec(brk_player_advice, corridor_advice, 2).
cls_rec(brk_player_age_seven, children_dare, 0).
cls_rec(brk_player_joke_told, corwin_laughed, 0). cls_rec(brk_player_joke_told, kobold_reinforce, 1).
cls_rec(brk_player_jokes_like, kobold_reinforce, 0). cls_rec(brk_player_jokes_like, corwin_laughed, 1).
cls_rec(brk_player_kobold_banter, kobold_reinforce, 0).
cls_rec(brk_player_lost_parent, father_kept_by_sea, 0).
cls_rec(brk_player_promise_back, slate_what, 0).
cls_rec(brk_player_scared_dark, monsters_wake_at_sight, 0).
cls_rec(brk_player_song_about_you, corwin_sang, 0).
cls_rec(brk_player_warden_has_them, warden_keeps, 0). cls_rec(brk_player_warden_has_them, corwin_no_bones, 1).
cls_rec(brk_player_why_people_go, ember_wishes, 0).
cls_rec(brk_player_will_get_ember, ember_to_sea, 0). cls_rec(brk_player_will_get_ember, warden_set_guard, 1). cls_rec(brk_player_will_get_ember, corwin_kept, 2).
cls_rec(brk_player_will_miss, slate_what, 0).
cls_rec(brk_self_age, brannoc_age, 0).
cls_rec(brk_self_before_delving, corwin_found_stairs, 0). cls_rec(brk_self_before_delving, brannoc_born, 1).
cls_rec(brk_self_best_day, comb_found, 0).
cls_rec(brk_self_bravest, brannoc_went_back, 0). cls_rec(brk_self_bravest, brothers_delved, 1).
cls_rec(brk_self_childhood_dream, father_kept_by_sea, 0). cls_rec(brk_self_childhood_dream, corwin_found_stairs, 1).
cls_rec(brk_self_come_with_me, brannoc_went_back, 0).
cls_rec(brk_self_cope, brannoc_went_back, 0). cls_rec(brk_self_cope, brannoc_keeps_lamp, 1).
cls_rec(brk_self_deepest, brothers_delved, 0).
cls_rec(brk_self_family, corwin_kept, 0). cls_rec(brk_self_family, corwin_went_fifth, 1).
cls_rec(brk_self_food, hollin_sends_food, 0).
cls_rec(brk_self_fun, carvings_bought, 0). cls_rec(brk_self_fun, brannoc_whittles, 1).
cls_rec(brk_self_go_back_down, brannoc_went_back, 0). cls_rec(brk_self_go_back_down, brannoc_keeps_lamp, 1).
cls_rec(brk_self_grew_up, brannoc_born, 0). cls_rec(brk_self_grew_up, corwin_found_stairs, 1). cls_rec(brk_self_grew_up, coast_road_farthest, 2).
cls_rec(brk_self_how_long_delved, brothers_delved, 0).
cls_rec(brk_self_if_not_shopkeeper, brannoc_wants, 0). cls_rec(brk_self_if_not_shopkeeper, brannoc_dream_day, 1).
cls_rec(brk_self_laugh, corwin_laughed, 0).
cls_rec(brk_self_live_hollin, hollin_where, 0). cls_rec(brk_self_live_hollin, carvings_bought, 1).
cls_rec(brk_self_name_ask, sign_words, 0).
cls_rec(brk_self_name_origin, mother_ashby_what, 0). cls_rec(brk_self_name_origin, sign_words, 1). cls_rec(brk_self_name_origin, brannoc_born, 2).
cls_rec(brk_self_parents, mother_ashby_what, 0). cls_rec(brk_self_parents, father_kept_by_sea, 1).
cls_rec(brk_self_pirate, eye_lost, 0). cls_rec(brk_self_pirate, eye_on_fourth, 1). cls_rec(brk_self_pirate, coast_road_farthest, 2).
cls_rec(brk_self_regrets, brannoc_climbed_alone, 0).
cls_rec(brk_self_scariest, eye_lost, 0). cls_rec(brk_self_scariest, eye_on_fourth, 1).
cls_rec(brk_self_secret, coast_road_farthest, 0). cls_rec(brk_self_secret, father_kept_by_sea, 1). cls_rec(brk_self_secret, ember_to_sea, 2).
cls_rec(brk_self_sing, corwin_sang, 0).
cls_rec(brk_self_sleep, brannoc_hopes, 0). cls_rec(brk_self_sleep, wick_kind, 1).
cls_rec(brk_self_still_go_down, brannoc_went_back, 0).
cls_rec(brk_self_tell_about, brannoc_who, 0).
cls_rec(brk_self_why_stop, brannoc_climbed_alone, 0). cls_rec(brk_self_why_stop, corwin_kept, 1). cls_rec(brk_self_why_stop, brannoc_went_back, 2). cls_rec(brk_self_why_stop, eye_lost, 3).
cls_rec(brk_self_wife, children_dare, 0).
cls_rec(brk_self_worst_day, brannoc_climbed_alone, 0). cls_rec(brk_self_worst_day, brannoc_went_back, 1).
cls_rec(brk_shop_doorframe_fix, shop_looks, 0).
cls_rec(brk_shop_hardest_part, slate_what, 0).
cls_rec(brk_shop_how_long, shop_opened, 0). cls_rec(brk_shop_how_long, brannoc_who, 1).
cls_rec(brk_shop_lovely, shop_looks, 0).
cls_rec(brk_shop_many_come_back, slate_what, 0).
cls_rec(brk_shop_monsters_come_up, monsters_wake_at_sight, 0). cls_rec(brk_shop_monsters_come_up, shop_storeroom, 1).
cls_rec(brk_shop_noise_night, vaults_noises, 0).
cls_rec(brk_shop_part_of_keep, shop_storeroom, 0). cls_rec(brk_shop_part_of_keep, shop_looks, 1).
cls_rec(brk_shop_what_is_this_place, shop_storeroom, 0).
cls_rec(brk_shop_what_was_it_before, shop_storeroom, 0). cls_rec(brk_shop_what_was_it_before, shop_looks, 1).
cls_rec(brk_shop_why_here, brannoc_keeps_lamp, 0).
cls_rec(brk_skeleton_blunt, skeleton_tireless, 0).
cls_rec(brk_skeleton_origin, skeleton_where, 0). cls_rec(brk_skeleton_origin, skeleton_tireless, 1).
cls_rec(brk_skeleton_scary, skeleton_where, 0). cls_rec(brk_skeleton_scary, skeleton_tireless, 1).
cls_rec(brk_skeleton_vs_ogre, skeleton_where, 0). cls_rec(brk_skeleton_vs_ogre, ogre_looks, 1).
cls_rec(brk_spider_advice, spider_look_up, 0).
cls_rec(brk_spider_big, spider_look_up, 0). cls_rec(brk_spider_big, spider_where, 1).
cls_rec(brk_spider_compare, spider_where, 0). cls_rec(brk_spider_compare, skeleton_where, 1). cls_rec(brk_spider_compare, vaults_five_levels, 2).
cls_rec(brk_spider_like, spider_look_up, 0).
cls_rec(brk_spider_poison, spider_look_up, 0).
cls_rec(brk_spider_where, spider_where, 0). cls_rec(brk_spider_where, spider_look_up, 1).
cls_rec(brk_stairs_where, stairs_farthest, 0). cls_rec(brk_stairs_where, shop_storeroom, 1).
cls_rec(brk_treasure, warden_set_guard, 0).
cls_rec(brk_village_avoid_stairs, children_dare, 0).
cls_rec(brk_village_baker, hollin_sends_food, 0).
cls_rec(brk_village_far, hollin_where, 0).
cls_rec(brk_village_inn, hollin_where, 0). cls_rec(brk_village_inn, hollin_what, 1).
cls_rec(brk_village_like, hollin_what, 0). cls_rec(brk_village_like, hollin_where, 1). cls_rec(brk_village_like, carvings_bought, 2).
cls_rec(brk_village_monsters_up, hollin_what, 0). cls_rec(brk_village_monsters_up, monsters_wake_at_sight, 1). cls_rec(brk_village_monsters_up, shop_storeroom, 2).
cls_rec(brk_village_think_of_you, carvings_bought, 0). cls_rec(brk_village_think_of_you, hollin_what, 1).
cls_rec(brk_village_who_lives, hollin_what, 0). cls_rec(brk_village_who_lives, potion_from_herbwife, 1). cls_rec(brk_village_who_lives, smith_grudge, 2).
cls_rec(brk_warden_after, eye_lost, 0).
cls_rec(brk_warden_beaten, warden_never_sleeps, 0). cls_rec(brk_warden_beaten, jar_reward, 1).
cls_rec(brk_warden_big, warden_strongest, 0). cls_rec(brk_warden_big, warden_looks, 1).
cls_rec(brk_warden_bring, blade_from_smith, 0). cls_rec(brk_warden_bring, cinders_gather, 1). cls_rec(brk_warden_bring, rest_advice, 2). cls_rec(brk_warden_bring, warden_strongest, 3).
cls_rec(brk_warden_can_i_beat, warden_strongest, 0). cls_rec(brk_warden_can_i_beat, each_kind_strikes, 1).
cls_rec(brk_warden_compare, ogre_strikes, 0). cls_rec(brk_warden_compare, warden_strongest, 1). cls_rec(brk_warden_compare, warden_never_sleeps, 2). cls_rec(brk_warden_compare, warden_looks, 3).
cls_rec(brk_warden_fear_more, eye_lost, 0). cls_rec(brk_warden_fear_more, corwin_kept, 1).
cls_rec(brk_warden_kill_me, warden_keeps, 0). cls_rec(brk_warden_kill_me, slate_what, 1).
cls_rec(brk_warden_leave, warden_never_sleeps, 0). cls_rec(brk_warden_leave, shop_storeroom, 1).
cls_rec(brk_warden_level, level5_warden, 0). cls_rec(brk_warden_level, embers_hall_where, 1). cls_rec(brk_warden_level, ember_in_hall, 2). cls_rec(brk_warden_level, warden_never_sleeps, 3).
cls_rec(brk_warden_look, warden_looks, 0).
cls_rec(brk_warden_other_weakness, warden_never_sleeps, 0). cls_rec(brk_warden_other_weakness, warden_looks, 1).
cls_rec(brk_warden_scary, warden_never_sleeps, 0). cls_rec(brk_warden_scary, corwin_kept, 1). cls_rec(brk_warden_scary, ogre_strikes, 2).
cls_rec(brk_warden_side_t0, warden_strongest, 0).
cls_rec(brk_warden_side_t4, warden_side, 0). cls_rec(brk_warden_side_t4, warden_strongest, 1).
cls_rec(brk_warden_sleep, warden_never_sleeps, 0). cls_rec(brk_warden_sleep, warden_set_guard, 1). cls_rec(brk_warden_sleep, rest_advice, 2). cls_rec(brk_warden_sleep, monsters_wake_at_sight, 3).
cls_rec(brk_warden_weak_t0, warden_strongest, 0). cls_rec(brk_warden_weak_t0, warden_never_sleeps, 1).
cls_rec(brk_warden_weak_t4, warden_side, 0).
cls_rec(brk_warden_weapons, blade_from_smith, 0). cls_rec(brk_warden_weapons, warden_strongest, 1). cls_rec(brk_warden_weapons, every_blow_lands, 2).
cls_rec(brk_warden_what, warden_looks, 0). cls_rec(brk_warden_what, warden_set_guard, 1). cls_rec(brk_warden_what, warden_maker_unknown, 2). cls_rec(brk_warden_what, corwin_kept, 3).
cls_rec(brk_warden_who_guards, warden_set_guard, 0). cls_rec(brk_warden_who_guards, ember_in_hall, 1). cls_rec(brk_warden_who_guards, warden_never_sleeps, 2). cls_rec(brk_warden_who_guards, warden_looks, 3).
cls_rec(brk_warden_why_guard, warden_maker_unknown, 0). cls_rec(brk_warden_why_guard, warden_set_guard, 1).
cls_rec(brk_warden_why_not_leave, warden_set_guard, 0). cls_rec(brk_warden_why_not_leave, warden_never_sleeps, 1).
cls_rec(brk_warden_worst, warden_strongest, 0). cls_rec(brk_warden_worst, skeleton_tireless, 1). cls_rec(brk_warden_worst, ogre_strikes, 2). cls_rec(brk_warden_worst, kobold_reinforce, 3).
cls_rec(brk_wares_blade_what, blade_from_smith, 0). cls_rec(brk_wares_blade_what, smith_grudge, 1).
cls_rec(brk_wares_potion_maker, potion_from_herbwife, 0).
cls_rec(brk_world_offworld, hollin_where, 0).
cls_rec(brk_world_who_made, brannoc_born, 0).
cls_rec(brk_wraith_dangerous, eye_lost, 0). cls_rec(brk_wraith_dangerous, wraith_where, 1).
cls_rec(brk_wraith_fight, wraith_where, 0). cls_rec(brk_wraith_fight, eye_lost, 1).
cls_rec(brk_wraith_took_eye, eye_lost, 0). cls_rec(brk_wraith_took_eye, eye_on_fourth, 1).
cls_rec(brk_wraith_vs_ogre, eye_lost, 0).
cls_rec(brk_wraith_where, eye_on_fourth, 0).
cls_rec(followup_brother_age, corwin_brother, 0). cls_rec(followup_brother_age, corwin_born, 1).
cls_rec(followup_brother_alive, corwin_no_bones, 0). cls_rec(followup_brother_alive, corwin_kept, 1).
cls_rec(followup_brother_alive_trusted, warden_keeps, 0). cls_rec(followup_brother_alive_trusted, corwin_no_bones, 1). cls_rec(followup_brother_alive_trusted, brannoc_keeps_lamp, 2). cls_rec(followup_brother_alive_trusted, slate_what, 3).
cls_rec(followup_brother_and_parents, mother_ashby_what, 0). cls_rec(followup_brother_and_parents, father_kept_by_sea, 1).
cls_rec(followup_brother_and_then, brannoc_went_back, 0). cls_rec(followup_brother_and_then, lantern_on_stairs, 1). cls_rec(followup_brother_and_then, shop_opened, 2). cls_rec(followup_brother_and_then, brannoc_keeps_lamp, 3).
cls_rec(followup_brother_how_know, brannoc_went_back, 0). cls_rec(followup_brother_how_know, lantern_on_stairs, 1). cls_rec(followup_brother_how_know, corwin_no_bones, 2). cls_rec(followup_brother_how_know, warden_keeps, 3).
cls_rec(followup_brother_kobolds, corwin_laughed, 0).
cls_rec(followup_brother_like, corwin_brother, 0). cls_rec(followup_brother_like, corwin_laughed, 1).
cls_rec(followup_brother_when, brannoc_climbed_alone, 0). cls_rec(followup_brother_when, shop_opened, 1). cls_rec(followup_brother_when, brannoc_went_back, 2). cls_rec(followup_brother_when, slate_what, 3).
cls_rec(followup_brother_where, corwin_kept, 0). cls_rec(followup_brother_where, corwin_no_bones, 1). cls_rec(followup_brother_where, lantern_on_stairs, 2).
cls_rec(followup_brother_why_go, corwin_found_stairs, 0).
cls_rec(followup_brother_why_not_save, brannoc_went_back, 0). cls_rec(followup_brother_why_not_save, lantern_on_stairs, 1).
cls_rec(followup_cat_age, wick_age, 0). cls_rec(followup_cat_age, wick_came_up, 1).
cls_rec(followup_cat_from, wick_came_up, 0). cls_rec(followup_cat_from, wick_from_vaults, 1).
cls_rec(followup_cat_grumpy, wick_cross, 0). cls_rec(followup_cat_grumpy, wick_from_vaults, 1).
cls_rec(followup_cat_name, wick_cross, 0).
cls_rec(followup_cat_nights, wick_kind, 0). cls_rec(followup_cat_nights, brannoc_hopes, 1).
cls_rec(followup_cat_pet, wick_cross, 0).
cls_rec(followup_cat_rats, wick_rats, 0).
cls_rec(followup_cat_vaults, wick_from_vaults, 0). cls_rec(followup_cat_vaults, monsters_wake_at_sight, 1).
cls_rec(followup_cat_where, wick_under_counter, 0).
cls_rec(followup_ember_afterward, brannoc_dream_day, 0). cls_rec(followup_ember_afterward, jar_reward, 1). cls_rec(followup_ember_afterward, coast_road_farthest, 2).
cls_rec(followup_ember_afterward_trusted, brannoc_dream_day, 0). cls_rec(followup_ember_afterward_trusted, brannoc_wants, 1). cls_rec(followup_ember_afterward_trusted, jar_reward, 2). cls_rec(followup_ember_afterward_trusted, corwin_no_bones, 3).
cls_rec(followup_ember_and_warden, warden_set_guard, 0). cls_rec(followup_ember_and_warden, warden_never_sleeps, 1). cls_rec(followup_ember_and_warden, warden_maker_unknown, 2). cls_rec(followup_ember_and_warden, corwin_kept, 3).
cls_rec(followup_ember_dangerous, ember_not_safe, 0). cls_rec(followup_ember_dangerous, ember_wishes, 1). cls_rec(followup_ember_dangerous, ember_never_cools, 2). cls_rec(followup_ember_dangerous, ember_to_sea, 3).
cls_rec(followup_ember_hot, ember_never_cools, 0). cls_rec(followup_ember_hot, vaults_warm_from_ember, 1). cls_rec(followup_ember_hot, rock_warmer_deeper, 2). cls_rec(followup_ember_hot, ember_to_sea, 3).
cls_rec(followup_ember_look, ember_looks, 0). cls_rec(followup_ember_look, ember_never_cools, 1).
cls_rec(followup_ember_origin, miners_found_ember, 0). cls_rec(followup_ember_origin, warden_maker_unknown, 1). cls_rec(followup_ember_origin, who_dug_vaults, 2).
cls_rec(followup_ember_really, ember_never_cools, 0). cls_rec(followup_ember_really, rock_warmer_deeper, 1). cls_rec(followup_ember_really, ember_breathing_drafts, 2).
cls_rec(followup_ember_sea, coast_road_farthest, 0). cls_rec(followup_ember_sea, father_kept_by_sea, 1). cls_rec(followup_ember_sea, ember_to_sea, 2).
cls_rec(followup_ember_seen, ember_in_hall, 0).
cls_rec(followup_ember_size, ember_looks, 0). cls_rec(followup_ember_size, ember_to_sea, 1).
cls_rec(followup_ember_take, ember_to_sea, 0).
cls_rec(followup_ember_where, embers_hall_where, 0). cls_rec(followup_ember_where, stairs_farthest, 1). cls_rec(followup_ember_where, miners_found_ember, 2). cls_rec(followup_ember_where, vaults_warmer_deeper, 3).
cls_rec(followup_ember_why_sea, ember_to_sea, 0). cls_rec(followup_ember_why_sea, sea_honest, 1). cls_rec(followup_ember_why_sea, father_kept_by_sea, 2). cls_rec(followup_ember_why_sea, coast_road_farthest, 3).
cls_rec(followup_ember_wishes, ember_wishes, 0).
cls_rec(followup_eye_and_wraith, wraith_where, 0).
cls_rec(followup_eye_how, eye_lost, 0). cls_rec(followup_eye_how, eye_on_fourth, 1).
cls_rec(followup_eye_hurt, eye_lost, 0).
cls_rec(followup_eye_really, eye_lost, 0).
cls_rec(followup_eye_see, eye_lost, 0).
cls_rec(followup_eye_when, eye_on_fourth, 0).
cls_rec(followup_ghoul_beat, corridor_advice, 0).
cls_rec(followup_ghoul_where, ghoul_where_claim, 0).
cls_rec(followup_keep_and_vaults, vaults_five_levels, 0). cls_rec(followup_keep_and_vaults, stairs_farthest, 1). cls_rec(followup_keep_and_vaults, shop_storeroom, 2).
cls_rec(followup_keep_explore, keep_looks, 0).
cls_rec(followup_keep_fate, keep_fell, 0). cls_rec(followup_keep_fate, miners_ran, 1). cls_rec(followup_keep_fate, hathe_vanished, 2). cls_rec(followup_keep_fate, miners_found_ember, 3).
cls_rec(followup_keep_old, hathe_built_keep, 0). cls_rec(followup_keep_old, keep_fell, 1).
cls_rec(followup_keep_safe, shop_storeroom, 0).
cls_rec(followup_keep_where, shop_storeroom, 0). cls_rec(followup_keep_where, hollin_where, 1).
cls_rec(followup_keep_who_built, hathe_built_keep, 0).
cls_rec(followup_kobold_and_spiders, spider_where, 0). cls_rec(followup_kobold_and_spiders, spider_look_up, 1).
cls_rec(followup_kobold_beat, corridor_advice, 0).
cls_rec(followup_kobold_dangerous, kobold_reinforce, 0). cls_rec(followup_kobold_dangerous, corridor_advice, 1).
cls_rec(followup_kobold_look, kobold_where, 0). cls_rec(followup_kobold_look, carvings_bought, 1).
cls_rec(followup_kobold_loot, comb_found, 0).
cls_rec(followup_kobold_where, kobold_where, 0).
cls_rec(followup_kobold_why_more, kobold_reinforce, 0).
cls_rec(followup_lantern_anything_else, corwin_no_bones, 0). cls_rec(followup_lantern_anything_else, lantern_on_stairs, 1).
cls_rec(followup_lantern_how_know, brothers_delved, 0).
cls_rec(followup_lantern_lamp, brannoc_keeps_lamp, 0).
cls_rec(followup_lantern_where_found, lantern_on_stairs, 0).
cls_rec(followup_lantern_why_keep, brannoc_keeps_lamp, 0).
cls_rec(followup_levels_count, vaults_five_levels, 0). cls_rec(followup_levels_count, brothers_delved, 1). cls_rec(followup_levels_count, embers_hall_where, 2).
cls_rec(followup_levels_fifth, level5_warden, 0). cls_rec(followup_levels_fifth, embers_hall_where, 1).
cls_rec(followup_levels_first, rat_where, 0). cls_rec(followup_levels_first, kobold_where, 1). cls_rec(followup_levels_first, corridor_advice, 2).
cls_rec(followup_levels_fourth, ogre_strikes, 0). cls_rec(followup_levels_fourth, eye_on_fourth, 1). cls_rec(followup_levels_fourth, ogre_looks, 2).
cls_rec(followup_levels_hardest, vaults_five_levels, 0). cls_rec(followup_levels_hardest, level5_warden, 1). cls_rec(followup_levels_hardest, rat_where, 2). cls_rec(followup_levels_hardest, kobold_where, 3).
cls_rec(followup_levels_second, spider_where, 0). cls_rec(followup_levels_second, spider_look_up, 1).
cls_rec(followup_levels_third, skeleton_where, 0). cls_rec(followup_levels_third, skeleton_tireless, 1).
cls_rec(followup_lord_and_keep, keep_fell, 0). cls_rec(followup_lord_and_keep, keep_looks, 1). cls_rec(followup_lord_and_keep, shop_storeroom, 2).
cls_rec(followup_lord_fate, hathe_vanished, 0). cls_rec(followup_lord_fate, miners_ran, 1).
cls_rec(followup_lord_like, hathe_greedy_verdict, 0). cls_rec(followup_lord_like, hathe_greedy, 1).
cls_rec(followup_lord_miners, miners_ran, 0). cls_rec(followup_lord_miners, keep_fell, 1).
cls_rec(followup_lord_who, hathe_built_keep, 0). cls_rec(followup_lord_who, hathe_set_miners_dig, 1). cls_rec(followup_lord_who, miners_found_ember, 2). cls_rec(followup_lord_who, hathe_vanished, 3).
cls_rec(followup_lord_why_dig, hathe_set_miners_dig, 0). cls_rec(followup_lord_why_dig, miners_found_ember, 1). cls_rec(followup_lord_why_dig, hathe_vanished, 2).
cls_rec(followup_monsters_come_up, monsters_wake_at_sight, 0). cls_rec(followup_monsters_come_up, hollin_what, 1). cls_rec(followup_monsters_come_up, shop_storeroom, 2).
cls_rec(followup_monsters_why_wake, monsters_wake_at_sight, 0).
cls_rec(followup_monsters_worst, warden_strongest, 0).
cls_rec(followup_ogre_and_warden, warden_strongest, 0). cls_rec(followup_ogre_and_warden, warden_looks, 1). cls_rec(followup_ogre_and_warden, level5_warden, 2). cls_rec(followup_ogre_and_warden, ogre_looks, 3).
cls_rec(followup_ogre_beat, ogre_strikes, 0).
cls_rec(followup_ogre_hit, ogre_strikes, 0).
cls_rec(followup_ogre_slow, ogre_looks, 0).
cls_rec(followup_ogre_where, ogre_looks, 0).
cls_rec(followup_rat_and_kobolds, kobold_reinforce, 0). cls_rec(followup_rat_and_kobolds, kobold_where, 1). cls_rec(followup_rat_and_kobolds, corridor_advice, 2).
cls_rec(followup_rat_beat, corridor_advice, 0).
cls_rec(followup_rat_where, rat_where, 0).
cls_rec(followup_self_age, brannoc_age, 0).
cls_rec(followup_self_from, brannoc_born, 0). cls_rec(followup_self_from, corwin_found_stairs, 1). cls_rec(followup_self_from, mother_ashby_what, 2).
cls_rec(followup_self_future, brannoc_dream_day, 0).
cls_rec(followup_self_good, brothers_delved, 0).
cls_rec(followup_self_hobby, brannoc_whittles, 0). cls_rec(followup_self_hobby, carvings_bought, 1).
cls_rec(followup_self_how_know, brothers_delved, 0). cls_rec(followup_self_how_know, brannoc_who, 1).
cls_rec(followup_self_how_long, brothers_delved, 0). cls_rec(followup_self_how_long, brannoc_who, 1).
cls_rec(followup_self_rich, jar_reward, 0).
cls_rec(followup_self_why_quit, brannoc_climbed_alone, 0). cls_rec(followup_self_why_quit, brannoc_went_back, 1). cls_rec(followup_self_why_quit, lantern_on_stairs, 2).
cls_rec(followup_self_why_stay, brannoc_keeps_lamp, 0). cls_rec(followup_self_why_stay, brannoc_wants, 1).
cls_rec(followup_shop_age, shop_opened, 0). cls_rec(followup_shop_age, shop_storeroom, 1).
cls_rec(followup_shop_and_cat, wick_under_counter, 0). cls_rec(followup_shop_and_cat, wick_came_up, 1).
cls_rec(followup_shop_before, shop_storeroom, 0). cls_rec(followup_shop_before, shop_looks, 1).
cls_rec(followup_shop_doorframe, shop_looks, 0).
cls_rec(followup_shop_really, monsters_wake_at_sight, 0). cls_rec(followup_shop_really, shop_storeroom, 1).
cls_rec(followup_shop_roof, shop_looks, 0).
cls_rec(followup_shop_safe, monsters_wake_at_sight, 0). cls_rec(followup_shop_safe, shop_storeroom, 1).
cls_rec(followup_shop_sign, sign_words, 0).
cls_rec(followup_shop_slate, slate_what, 0).
cls_rec(followup_shop_why_here, brannoc_keeps_lamp, 0).
cls_rec(followup_skeleton_and_ghouls, ghoul_where_claim, 0).
cls_rec(followup_skeleton_beat, skeleton_tireless, 0).
cls_rec(followup_skeleton_look, skeleton_tireless, 0).
cls_rec(followup_skeleton_where, skeleton_where, 0).
cls_rec(followup_skeleton_why_tire, skeleton_tireless, 0).
cls_rec(followup_spider_and_skeletons, skeleton_where, 0). cls_rec(followup_spider_and_skeletons, skeleton_tireless, 1).
cls_rec(followup_spider_beat, spider_look_up, 0).
cls_rec(followup_spider_bite, spider_look_up, 0).
cls_rec(followup_spider_where, spider_where, 0). cls_rec(followup_spider_where, spider_look_up, 1).
cls_rec(followup_spider_why_ceiling, spider_look_up, 0).
cls_rec(followup_stairs_how_know, stairs_farthest, 0). cls_rec(followup_stairs_how_know, brothers_delved, 1).
cls_rec(followup_stairs_long, brannoc_looks, 0).
cls_rec(followup_stairs_safe, monsters_wake_at_sight, 0). cls_rec(followup_stairs_safe, rest_advice, 1).
cls_rec(followup_stairs_where, stairs_farthest, 0).
cls_rec(followup_vaults_danger, vaults_five_levels, 0).
cls_rec(followup_vaults_deep, vaults_five_levels, 0). cls_rec(followup_vaults_deep, level5_warden, 1). cls_rec(followup_vaults_deep, ember_in_hall, 2).
cls_rec(followup_vaults_how_know, brothers_delved, 0).
cls_rec(followup_vaults_noise, vaults_noises, 0).
cls_rec(followup_vaults_rooms, vaults_five_levels, 0). cls_rec(followup_vaults_rooms, monsters_wake_at_sight, 1). cls_rec(followup_vaults_rooms, stairs_farthest, 2). cls_rec(followup_vaults_rooms, corridor_advice, 3).
cls_rec(followup_vaults_treasure, comb_found, 0).
cls_rec(followup_vaults_where, shop_storeroom, 0). cls_rec(followup_vaults_where, stairs_farthest, 1).
cls_rec(followup_vaults_who_dug, hathe_set_miners_dig, 0).
cls_rec(followup_vaults_why_worse, vaults_five_levels, 0).
cls_rec(followup_village_and_herbwife, potion_from_herbwife, 0).
cls_rec(followup_village_and_smith, blade_from_smith, 0). cls_rec(followup_village_and_smith, smith_grudge, 1).
cls_rec(followup_village_children, children_dare, 0). cls_rec(followup_village_children, carvings_bought, 1).
cls_rec(followup_village_like_you, carvings_bought, 0). cls_rec(followup_village_like_you, hollin_what, 1). cls_rec(followup_village_like_you, hollin_sends_food, 2).
cls_rec(followup_village_people, potion_from_herbwife, 0). cls_rec(followup_village_people, smith_grudge, 1). cls_rec(followup_village_people, children_dare, 2). cls_rec(followup_village_people, carvings_bought, 3).
cls_rec(followup_village_safe, hollin_what, 0). cls_rec(followup_village_safe, monsters_wake_at_sight, 1).
cls_rec(followup_village_size, hollin_what, 0).
cls_rec(followup_village_whats_there, hollin_what, 0). cls_rec(followup_village_whats_there, potion_from_herbwife, 1). cls_rec(followup_village_whats_there, blade_from_smith, 2).
cls_rec(followup_village_where, hollin_where, 0).
cls_rec(followup_village_why_not_live, brannoc_keeps_lamp, 0).
cls_rec(followup_warden_beat, warden_strongest, 0). cls_rec(followup_warden_beat, each_kind_strikes, 1). cls_rec(followup_warden_beat, rest_advice, 2). cls_rec(followup_warden_beat, corridor_advice, 3).
cls_rec(followup_warden_beat_trusted, warden_side, 0).
cls_rec(followup_warden_fought, brothers_delved, 0). cls_rec(followup_warden_fought, brannoc_went_back, 1).
cls_rec(followup_warden_hate, corwin_kept, 0). cls_rec(followup_warden_hate, warden_never_sleeps, 1).
cls_rec(followup_warden_how_know, brannoc_went_back, 0). cls_rec(followup_warden_how_know, lantern_on_stairs, 1). cls_rec(followup_warden_how_know, warden_looks, 2). cls_rec(followup_warden_how_know, brothers_delved, 3).
cls_rec(followup_warden_killed, warden_keeps, 0). cls_rec(followup_warden_killed, jar_reward, 1). cls_rec(followup_warden_killed, warden_never_sleeps, 2).
cls_rec(followup_warden_leave, warden_never_sleeps, 0). cls_rec(followup_warden_leave, shop_storeroom, 1).
cls_rec(followup_warden_look, warden_looks, 0).
cls_rec(followup_warden_origin, warden_maker_unknown, 0). cls_rec(followup_warden_origin, who_dug_vaults, 1).
cls_rec(followup_warden_really, warden_never_sleeps, 0). cls_rec(followup_warden_really, monsters_wake_at_sight, 1).
cls_rec(followup_warden_size, warden_strongest, 0). cls_rec(followup_warden_size, warden_looks, 1).
cls_rec(followup_warden_sleep, warden_never_sleeps, 0). cls_rec(followup_warden_sleep, monsters_wake_at_sight, 1). cls_rec(followup_warden_sleep, ember_in_hall, 2).
cls_rec(followup_warden_where, level5_warden, 0). cls_rec(followup_warden_where, embers_hall_where, 1). cls_rec(followup_warden_where, ember_in_hall, 2). cls_rec(followup_warden_where, warden_never_sleeps, 3).
cls_rec(followup_warden_why_guard, warden_maker_unknown, 0). cls_rec(followup_warden_why_guard, warden_set_guard, 1). cls_rec(followup_warden_why_guard, corwin_kept, 2).
cls_rec(followup_warden_why_side_trusted, warden_side, 0).
cls_rec(followup_wraith_and_ogres, ogre_strikes, 0). cls_rec(followup_wraith_and_ogres, ogre_looks, 1).
cls_rec(followup_wraith_beat, wraith_where, 0).
cls_rec(followup_wraith_cold, wraith_where, 0). cls_rec(followup_wraith_cold, eye_lost, 1).
cls_rec(followup_wraith_where, eye_on_fourth, 0).
cls_rec(followup_wraith_why_hate, eye_lost, 0). cls_rec(followup_wraith_why_hate, eye_on_fourth, 1).
cls_rec(life_afterward, brannoc_dream_day, 0).
cls_rec(life_age, brannoc_age, 0).
cls_rec(life_best_haul, comb_found, 0).
cls_rec(life_brother_alive, corwin_no_bones, 0). cls_rec(life_brother_alive, warden_keeps, 1). cls_rec(life_brother_alive, brannoc_keeps_lamp, 2).
cls_rec(life_brother_childhood, corwin_found_stairs, 0).
cls_rec(life_brother_hope, warden_keeps, 0). cls_rec(life_brother_hope, brannoc_keeps_lamp, 1). cls_rec(life_brother_hope, brannoc_hopes, 2).
cls_rec(life_brother_kind, corwin_laughed, 0).
cls_rec(life_brother_laugh, corwin_laughed, 0).
cls_rec(life_brother_like, corwin_brother, 0). cls_rec(life_brother_like, corwin_laughed, 1).
cls_rec(life_brother_message, brannoc_keeps_lamp, 0).
cls_rec(life_brother_older, corwin_brother, 0). cls_rec(life_brother_older, corwin_born, 1).
cls_rec(life_brother_sing, corwin_sang, 0).
cls_rec(life_brother_stop_looking, brannoc_keeps_lamp, 0). cls_rec(life_brother_stop_looking, brannoc_went_back, 1).
cls_rec(life_brother_team, brothers_delved, 0).
cls_rec(life_brother_warden_kill, corwin_kept, 0). cls_rec(life_brother_warden_kill, warden_keeps, 1). cls_rec(life_brother_warden_kill, corwin_no_bones, 2).
cls_rec(life_brother_went_after, brannoc_went_back, 0). cls_rec(life_brother_went_after, lantern_on_stairs, 1).
cls_rec(life_brother_what_happened, corwin_kept, 0). cls_rec(life_brother_what_happened, corwin_no_bones, 1). cls_rec(life_brother_what_happened, brannoc_went_back, 2). cls_rec(life_brother_what_happened, lantern_on_stairs, 3).
cls_rec(life_brother_when, shop_opened, 0). cls_rec(life_brother_when, slate_what, 1).
cls_rec(life_brother_who, corwin_brother, 0). cls_rec(life_brother_who, corwin_kept, 1). cls_rec(life_brother_who, corwin_went_fifth, 2). cls_rec(life_brother_who, brothers_delved, 3).
cls_rec(life_carving, brannoc_whittles, 0). cls_rec(life_carving, carvings_bought, 1).
cls_rec(life_carving_buyers, carvings_bought, 0). cls_rec(life_carving_buyers, children_dare, 1).
cls_rec(life_cat_age, wick_age, 0). cls_rec(life_cat_age, wick_came_up, 1).
cls_rec(life_cat_food, wick_rats, 0).
cls_rec(life_cat_from, wick_came_up, 0). cls_rec(life_cat_from, wick_from_vaults, 1).
cls_rec(life_cat_from_vaults, wick_from_vaults, 0).
cls_rec(life_cat_grumpy, wick_cross, 0). cls_rec(life_cat_grumpy, wick_from_vaults, 1).
cls_rec(life_cat_job, wick_rats, 0). cls_rec(life_cat_job, wick_kind, 1).
cls_rec(life_cat_pet, wick_cross, 0).
cls_rec(life_cat_rats, wick_rats, 0).
cls_rec(life_cat_sleep, wick_under_counter, 0). cls_rec(life_cat_sleep, wick_kind, 1).
cls_rec(life_cat_who, wick_under_counter, 0). cls_rec(life_cat_who, wick_came_up, 1). cls_rec(life_cat_who, wick_rats, 2).
cls_rec(life_childhood, mother_ashby_what, 0).
cls_rec(life_children, children_dare, 0).
cls_rec(life_comb_followup, comb_found, 0).
cls_rec(life_come_with_me, brannoc_keeps_lamp, 0).
cls_rec(life_delver_good, brothers_delved, 0).
cls_rec(life_dreams, brannoc_hopes, 0). cls_rec(life_dreams, wick_kind, 1).
cls_rec(life_dreams_wick, wick_kind, 0).
cls_rec(life_ember_turned_back, brothers_delved, 0).
cls_rec(life_eye_how, eye_lost, 0). cls_rec(life_eye_how, eye_on_fourth, 1).
cls_rec(life_eye_patch_compliment, coast_road_farthest, 0).
cls_rec(life_eye_see, eye_lost, 0).
cls_rec(life_eye_warden, eye_lost, 0). cls_rec(life_eye_warden, eye_on_fourth, 1).
cls_rec(life_father, father_kept_by_sea, 0).
cls_rec(life_father_sea, father_kept_by_sea, 0).
cls_rec(life_fear_most, corwin_kept, 0).
cls_rec(life_food, hollin_sends_food, 0).
cls_rec(life_future, brannoc_dream_day, 0).
cls_rec(life_garden, brannoc_dream_day, 0).
cls_rec(life_goats, mother_ashby_what, 0). cls_rec(life_goats, brannoc_born, 1).
cls_rec(life_hobbies, brannoc_whittles, 0). cls_rec(life_hobbies, carvings_bought, 1).
cls_rec(life_how_deep, brothers_delved, 0).
cls_rec(life_how_end_up_here, brannoc_climbed_alone, 0). cls_rec(life_how_end_up_here, brannoc_went_back, 1).
cls_rec(life_how_long_delved, brannoc_who, 0). cls_rec(life_how_long_delved, brothers_delved, 1).
cls_rec(life_jar, jar_reward, 0).
cls_rec(life_joke, kobold_reinforce, 0). cls_rec(life_joke, corwin_laughed, 1).
cls_rec(life_lamp, brannoc_keeps_lamp, 0).
cls_rec(life_lantern, lantern_on_stairs, 0). cls_rec(life_lantern, brannoc_went_back, 1).
cls_rec(life_lantern_where_found, lantern_on_stairs, 0).
cls_rec(life_leave, brannoc_keeps_lamp, 0).
cls_rec(life_limp, brannoc_looks, 0). cls_rec(life_limp, eye_lost, 1).
cls_rec(life_lintel, shop_looks, 0).
cls_rec(life_map, brothers_delved, 0). cls_rec(life_map, stairs_farthest, 1).
cls_rec(life_mother, mother_ashby_what, 0). cls_rec(life_mother, comb_found, 1).
cls_rec(life_name_slate_wipe, slate_what, 0).
cls_rec(life_neighbours, shop_storeroom, 0). cls_rec(life_neighbours, hollin_where, 1).
cls_rec(life_noise, vaults_noises, 0).
cls_rec(life_old_gear, shop_fittings, 0).
cls_rec(life_one_eye_life, sign_words, 0).
cls_rec(life_op_ember, jar_reward, 0). cls_rec(life_op_ember, ember_to_sea, 1). cls_rec(life_op_ember, father_kept_by_sea, 2).
cls_rec(life_op_ember_why, ember_to_sea, 0). cls_rec(life_op_ember_why, father_kept_by_sea, 1). cls_rec(life_op_ember_why, vaults_warm_from_ember, 2). cls_rec(life_op_ember_why, keep_fell, 3).
cls_rec(life_op_kobolds, corwin_laughed, 0). cls_rec(life_op_kobolds, brannoc_looks, 1).
cls_rec(life_op_lord, hathe_greedy_verdict, 0). cls_rec(life_op_lord, miners_found_ember, 1).
cls_rec(life_op_warden_feel, brannoc_wants, 0). cls_rec(life_op_warden_feel, slate_what, 1).
cls_rec(life_proud, comb_found, 0). cls_rec(life_proud, slate_what, 1).
cls_rec(life_retire, brannoc_wants, 0). cls_rec(life_retire, brannoc_keeps_lamp, 1).
cls_rec(life_rich, jar_reward, 0).
cls_rec(life_roof, shop_looks, 0).
cls_rec(life_saw_ember, ember_in_hall, 0). cls_rec(life_saw_ember, ember_looks, 1).
cls_rec(life_scariest, eye_lost, 0). cls_rec(life_scariest, eye_on_fourth, 1).
cls_rec(life_scars, brannoc_looks, 0). cls_rec(life_scars, eye_on_fourth, 1). cls_rec(life_scars, eye_lost, 2).
cls_rec(life_sea, coast_road_farthest, 0). cls_rec(life_sea, father_kept_by_sea, 1). cls_rec(life_sea, ember_to_sea, 2).
cls_rec(life_sea_warm, ember_to_sea, 0). cls_rec(life_sea_warm, ember_never_cools, 1).
cls_rec(life_shop_building, shop_storeroom, 0). cls_rec(life_shop_building, shop_looks, 1).
cls_rec(life_shop_how_long, shop_opened, 0). cls_rec(life_shop_how_long, shop_storeroom, 1).
cls_rec(life_shop_name, sign_words, 0).
cls_rec(life_shop_safe, monsters_wake_at_sight, 0). cls_rec(life_shop_safe, shop_storeroom, 1).
cls_rec(life_sign_leans, sign_words, 0).
cls_rec(life_sign_painter, sign_words, 0).
cls_rec(life_sign_why_dark, sign_words, 0). cls_rec(life_sign_why_dark, shop_storeroom, 1). cls_rec(life_sign_why_dark, monsters_wake_at_sight, 2).
cls_rec(life_slate, slate_what, 0).
cls_rec(life_slate_corwin, slate_what, 0).
cls_rec(life_slate_mine, slate_what, 0).
cls_rec(life_sleep_well, wick_kind, 0).
cls_rec(life_still_delve, brannoc_went_back, 0).
cls_rec(life_sweetheart, baker_daughter_married, 0).
cls_rec(life_sweetheart_more, baker_daughter_married, 0).
cls_rec(life_village_baker, hollin_sends_food, 0).
cls_rec(life_village_children, children_dare, 0). cls_rec(life_village_children, carvings_bought, 1).
cls_rec(life_village_herbwife, potion_from_herbwife, 0).
cls_rec(life_village_live, hollin_what, 0). cls_rec(life_village_live, brannoc_keeps_lamp, 1).
cls_rec(life_village_people, hollin_what, 0). cls_rec(life_village_people, carvings_bought, 1). cls_rec(life_village_people, hollin_sends_food, 2).
cls_rec(life_village_safe, hollin_what, 0). cls_rec(life_village_safe, monsters_wake_at_sight, 1).
cls_rec(life_village_smith, blade_from_smith, 0). cls_rec(life_village_smith, smith_grudge, 1).
cls_rec(life_village_what, hollin_where, 0). cls_rec(life_village_what, hollin_what, 1). cls_rec(life_village_what, carvings_bought, 2).
cls_rec(life_village_where, hollin_where, 0).
cls_rec(life_were_you_delver, brothers_delved, 0).
cls_rec(life_when_start_delving, corwin_found_stairs, 0). cls_rec(life_when_start_delving, brannoc_who, 1).
cls_rec(life_where_from, brannoc_born, 0). cls_rec(life_where_from, coast_road_farthest, 1).
cls_rec(life_who_are_you, brannoc_who, 0).
cls_rec(life_who_led, brothers_delved, 0).
cls_rec(life_why_quit, brannoc_climbed_alone, 0). cls_rec(life_why_quit, brannoc_went_back, 1). cls_rec(life_why_quit, lantern_on_stairs, 2).
cls_rec(life_why_start_delving, corwin_found_stairs, 0). cls_rec(life_why_start_delving, brothers_delved, 1).
cls_rec(life_why_stay, brannoc_keeps_lamp, 0).
cls_rec(life_wish, brannoc_wants, 0).
cls_rec(life_worst_day, brannoc_climbed_alone, 0). cls_rec(life_worst_day, brannoc_went_back, 1).
cls_rec(life_wraith_feel, wraith_where, 0). cls_rec(life_wraith_feel, eye_lost, 1).
cls_rec(life_wraith_opinion, wraith_where, 0). cls_rec(life_wraith_opinion, eye_lost, 1).
cls_rec(lore_cmp_easiest, rat_where, 0). cls_rec(lore_cmp_easiest, kobold_where, 1).
cls_rec(lore_cmp_ogre_warden, ogre_strikes, 0). cls_rec(lore_cmp_ogre_warden, warden_strongest, 1). cls_rec(lore_cmp_ogre_warden, warden_never_sleeps, 2).
cls_rec(lore_cmp_ogre_wraith, eye_lost, 0). cls_rec(lore_cmp_ogre_wraith, wraith_where, 1).
cls_rec(lore_cmp_rat_kobold, kobold_reinforce, 0). cls_rec(lore_cmp_rat_kobold, kobold_where, 1). cls_rec(lore_cmp_rat_kobold, rat_where, 2). cls_rec(lore_cmp_rat_kobold, corridor_advice, 3).
cls_rec(lore_cmp_spider_kobold, spider_where, 0).
cls_rec(lore_cmp_undead_worst, eye_lost, 0).
cls_rec(lore_cmp_worst, warden_strongest, 0). cls_rec(lore_cmp_worst, warden_never_sleeps, 1). cls_rec(lore_cmp_worst, corwin_kept, 2). cls_rec(lore_cmp_worst, eye_lost, 3).
cls_rec(lore_cmp_worst_besides_warden, ogre_strikes, 0). cls_rec(lore_cmp_worst_besides_warden, eye_lost, 1).
cls_rec(lore_danger_alone, brothers_delved, 0).
cls_rec(lore_danger_die, slate_what, 0).
cls_rec(lore_danger_tips, rest_advice, 0). cls_rec(lore_danger_tips, spider_look_up, 1). cls_rec(lore_danger_tips, corridor_advice, 2).
cls_rec(lore_danger_traps, spider_look_up, 0).
cls_rec(lore_ember_dangerous, ember_not_safe, 0). cls_rec(lore_ember_dangerous, ember_never_cools, 1). cls_rec(lore_ember_dangerous, jar_reward, 2).
cls_rec(lore_ember_destroy, ember_to_sea, 0). cls_rec(lore_ember_destroy, smith_grudge, 1). cls_rec(lore_ember_destroy, jar_reward, 2).
cls_rec(lore_ember_found, miners_found_ember, 0). cls_rec(lore_ember_found, hathe_vanished, 1). cls_rec(lore_ember_found, smith_grandfather, 2). cls_rec(lore_ember_found, rock_warmer_deeper, 3).
cls_rec(lore_ember_fu_alive, ember_breathing_drafts, 0). cls_rec(lore_ember_fu_alive, vaults_warm_from_ember, 1). cls_rec(lore_ember_fu_alive, ember_never_cools, 2).
cls_rec(lore_ember_fu_hot, ember_never_cools, 0). cls_rec(lore_ember_fu_hot, vaults_warm_from_ember, 1).
cls_rec(lore_ember_fu_where, embers_hall_where, 0). cls_rec(lore_ember_fu_where, ember_in_hall, 1). cls_rec(lore_ember_fu_where, vaults_warmer_deeper, 2).
cls_rec(lore_ember_fu_who_made, miners_found_ember, 0). cls_rec(lore_ember_fu_who_made, who_dug_vaults, 1).
cls_rec(lore_ember_fu_why_sea, ember_to_sea, 0). cls_rec(lore_ember_fu_why_sea, sea_honest, 1). cls_rec(lore_ember_fu_why_sea, father_kept_by_sea, 2). cls_rec(lore_ember_fu_why_sea, coast_road_farthest, 3).
cls_rec(lore_ember_fu_wishes, ember_wishes, 0).
cls_rec(lore_ember_fu_worth, jar_reward, 0). cls_rec(lore_ember_fu_worth, shop_sells, 1). cls_rec(lore_ember_fu_worth, ember_to_sea, 2).
cls_rec(lore_ember_looks, ember_looks, 0).
cls_rec(lore_ember_opinion, jar_reward, 0). cls_rec(lore_ember_opinion, ember_to_sea, 1). cls_rec(lore_ember_opinion, miners_ran, 2).
cls_rec(lore_ember_plea_guarded, ember_to_sea, 0).
cls_rec(lore_ember_plea_trusted, ember_to_sea, 0). cls_rec(lore_ember_plea_trusted, brannoc_dream_day, 1). cls_rec(lore_ember_plea_trusted, jar_reward, 2). cls_rec(lore_ember_plea_trusted, sea_honest, 3).
cls_rec(lore_ember_seen, ember_in_hall, 0).
cls_rec(lore_ember_take, ember_to_sea, 0). cls_rec(lore_ember_take, shop_sells, 1).
cls_rec(lore_ember_what, ember_never_cools, 0). cls_rec(lore_ember_what, miners_found_ember, 1). cls_rec(lore_ember_what, vaults_warm_from_ember, 2). cls_rec(lore_ember_what, cinders_sparks, 3).
cls_rec(lore_ember_where, embers_hall_where, 0). cls_rec(lore_ember_where, ember_in_hall, 1). cls_rec(lore_ember_where, ember_looks, 2). cls_rec(lore_ember_where, vaults_warmer_deeper, 3).
cls_rec(lore_ember_why_want, ember_wishes, 0). cls_rec(lore_ember_why_want, ember_never_cools, 1).
cls_rec(lore_ember_wishes, ember_wishes, 0). cls_rec(lore_ember_wishes, ember_to_sea, 1). cls_rec(lore_ember_wishes, hathe_vanished, 2).
cls_rec(lore_ghoul_fight, corridor_advice, 0).
cls_rec(lore_ghoul_what, ghoul_where_claim, 0).
cls_rec(lore_history_anyone_reached, corwin_kept, 0). cls_rec(lore_history_anyone_reached, hathe_vanished, 1). cls_rec(lore_history_anyone_reached, jar_reward, 2). cls_rec(lore_history_anyone_reached, slate_what, 3).
cls_rec(lore_history_first_delvers, corwin_found_stairs, 0). cls_rec(lore_history_first_delvers, brothers_delved, 1). cls_rec(lore_history_first_delvers, hathe_vanished, 2).
cls_rec(lore_history_story, hathe_built_keep, 0). cls_rec(lore_history_story, miners_found_ember, 1). cls_rec(lore_history_story, hathe_vanished, 2). cls_rec(lore_history_story, keep_fell, 3).
cls_rec(lore_keep_explore, keep_looks, 0).
cls_rec(lore_keep_fu_safe, shop_storeroom, 0).
cls_rec(lore_keep_fu_when, corwin_found_stairs, 0).
cls_rec(lore_keep_fu_who_lived, hathe_built_keep, 0). cls_rec(lore_keep_fu_who_lived, hathe_vanished, 1). cls_rec(lore_keep_fu_who_lived, hathe_greedy_verdict, 2).
cls_rec(lore_keep_what, hathe_built_keep, 0). cls_rec(lore_keep_what, keep_fell, 1). cls_rec(lore_keep_what, miners_ran, 2). cls_rec(lore_keep_what, shop_storeroom, 3).
cls_rec(lore_keep_where, shop_storeroom, 0). cls_rec(lore_keep_where, hollin_where, 1).
cls_rec(lore_keep_who_built, hathe_built_keep, 0). cls_rec(lore_keep_who_built, hathe_vanished, 1). cls_rec(lore_keep_who_built, hathe_greedy_verdict, 2).
cls_rec(lore_keep_why_ruined, keep_fell, 0). cls_rec(lore_keep_why_ruined, hathe_vanished, 1). cls_rec(lore_keep_why_ruined, miners_ran, 2).
cls_rec(lore_kobold_alone, kobold_reinforce, 0).
cls_rec(lore_kobold_danger, kobold_reinforce, 0). cls_rec(lore_kobold_danger, brannoc_looks, 1).
cls_rec(lore_kobold_fight, corridor_advice, 0).
cls_rec(lore_kobold_fu_kind, corwin_laughed, 0).
cls_rec(lore_kobold_fu_more, kobold_reinforce, 0). cls_rec(lore_kobold_fu_more, corridor_advice, 1).
cls_rec(lore_kobold_fu_where, kobold_where, 0).
cls_rec(lore_kobold_looks, kobold_where, 0). cls_rec(lore_kobold_looks, carvings_bought, 1).
cls_rec(lore_kobold_what, kobold_reinforce, 0). cls_rec(lore_kobold_what, kobold_where, 1). cls_rec(lore_kobold_what, carvings_bought, 2).
cls_rec(lore_level1_fu_below, spider_where, 0). cls_rec(lore_level1_fu_below, spider_look_up, 1).
cls_rec(lore_level1_fu_hard, kobold_reinforce, 0). cls_rec(lore_level1_fu_hard, corridor_advice, 1).
cls_rec(lore_level1_what, rat_where, 0). cls_rec(lore_level1_what, kobold_where, 1). cls_rec(lore_level1_what, corridor_advice, 2).
cls_rec(lore_level2_fu_below, skeleton_where, 0). cls_rec(lore_level2_fu_below, skeleton_tireless, 1).
cls_rec(lore_level2_fu_hard, spider_look_up, 0).
cls_rec(lore_level2_what, spider_where, 0). cls_rec(lore_level2_what, spider_look_up, 1).
cls_rec(lore_level3_fu_below, eye_on_fourth, 0).
cls_rec(lore_level3_fu_hard, skeleton_tireless, 0).
cls_rec(lore_level3_what, skeleton_where, 0). cls_rec(lore_level3_what, skeleton_tireless, 1).
cls_rec(lore_level4_fu_below, level5_warden, 0). cls_rec(lore_level4_fu_below, embers_hall_where, 1). cls_rec(lore_level4_fu_below, lantern_on_stairs, 2).
cls_rec(lore_level4_fu_eye, eye_lost, 0). cls_rec(lore_level4_fu_eye, eye_on_fourth, 1).
cls_rec(lore_level4_fu_why_bad, ogre_strikes, 0).
cls_rec(lore_level4_what, ogre_strikes, 0). cls_rec(lore_level4_what, eye_on_fourth, 1).
cls_rec(lore_level5_fu_been, brannoc_went_back, 0). cls_rec(lore_level5_fu_been, lantern_on_stairs, 1). cls_rec(lore_level5_fu_been, brannoc_climbed_alone, 2).
cls_rec(lore_level5_fu_below, vaults_five_levels, 0). cls_rec(lore_level5_fu_below, embers_hall_where, 1). cls_rec(lore_level5_fu_below, level5_warden, 2).
cls_rec(lore_level5_fu_hot, vaults_warm_from_ember, 0). cls_rec(lore_level5_fu_hot, ember_never_cools, 1). cls_rec(lore_level5_fu_hot, vaults_warmer_deeper, 2).
cls_rec(lore_level5_what, level5_warden, 0). cls_rec(lore_level5_what, embers_hall_where, 1). cls_rec(lore_level5_what, corwin_went_fifth, 2).
cls_rec(lore_level_first_room, rat_where, 0). cls_rec(lore_level_first_room, shop_storeroom, 1).
cls_rec(lore_level_hardest, level5_warden, 0). cls_rec(lore_level_hardest, eye_on_fourth, 1).
cls_rec(lore_level_rooms_count, stairs_farthest, 0).
cls_rec(lore_light_fu_low, monsters_wake_at_sight, 0).
cls_rec(lore_light_monsters, monsters_wake_at_sight, 0).
cls_rec(lore_lord_fate, hathe_vanished, 0). cls_rec(lore_lord_fate, miners_ran, 1).
cls_rec(lore_lord_fu_dead, hathe_vanished, 0).
cls_rec(lore_lord_fu_like, hathe_greedy_verdict, 0). cls_rec(lore_lord_fu_like, hathe_greedy, 1).
cls_rec(lore_lord_fu_silver, miners_found_ember, 0).
cls_rec(lore_lord_fu_why_down, hathe_vanished, 0).
cls_rec(lore_lord_opinion, hathe_greedy_verdict, 0).
cls_rec(lore_lord_who, hathe_built_keep, 0). cls_rec(lore_lord_who, hathe_set_miners_dig, 1). cls_rec(lore_lord_who, miners_found_ember, 2). cls_rec(lore_lord_who, hathe_vanished, 3).
cls_rec(lore_lord_why_dig, hathe_set_miners_dig, 0). cls_rec(lore_lord_why_dig, miners_found_ember, 1). cls_rec(lore_lord_why_dig, hathe_greedy, 2).
cls_rec(lore_miners_fate, miners_ran, 0).
cls_rec(lore_miners_fu_back, miners_ran, 0).
cls_rec(lore_miners_fu_why, miners_ran, 0). cls_rec(lore_miners_fu_why, hathe_vanished, 1).
cls_rec(lore_miners_who, hathe_set_miners_dig, 0). cls_rec(lore_miners_who, miners_ran, 1).
cls_rec(lore_monsters_come_up, monsters_wake_at_sight, 0). cls_rec(lore_monsters_come_up, shop_storeroom, 1).
cls_rec(lore_monsters_count, kobold_reinforce, 0).
cls_rec(lore_monsters_fight, corridor_advice, 0).
cls_rec(lore_monsters_friendly, corwin_laughed, 0). cls_rec(lore_monsters_friendly, wick_came_up, 1).
cls_rec(lore_monsters_fu_dangerous, vaults_five_levels, 0).
cls_rec(lore_monsters_fu_fight, corridor_advice, 0). cls_rec(lore_monsters_fu_fight, ogre_strikes, 1). cls_rec(lore_monsters_fu_fight, skeleton_tireless, 2).
cls_rec(lore_monsters_fu_where, rat_where, 0). cls_rec(lore_monsters_fu_where, kobold_where, 1). cls_rec(lore_monsters_fu_where, spider_where, 2). cls_rec(lore_monsters_fu_where, skeleton_where, 3).
cls_rec(lore_monsters_undead, skeleton_where, 0). cls_rec(lore_monsters_undead, ghoul_where_claim, 1).
cls_rec(lore_monsters_wake, monsters_wake_at_sight, 0). cls_rec(lore_monsters_wake, warden_never_sleeps, 1).
cls_rec(lore_ogre_danger, ogre_strikes, 0).
cls_rec(lore_ogre_fight, ogre_strikes, 0).
cls_rec(lore_ogre_fu_door, ogre_strikes, 0).
cls_rec(lore_ogre_fu_hurt, ogre_strikes, 0).
cls_rec(lore_ogre_fu_slow, ogre_looks, 0). cls_rec(lore_ogre_fu_slow, ogre_strikes, 1).
cls_rec(lore_ogre_what, ogre_strikes, 0). cls_rec(lore_ogre_what, ogre_looks, 1).
cls_rec(lore_rat_fight, corridor_advice, 0). cls_rec(lore_rat_fight, wick_rats, 1).
cls_rec(lore_rat_fu_where, rat_where, 0).
cls_rec(lore_rat_what, rat_where, 0).
cls_rec(lore_rest_fu_safe, rest_advice, 0). cls_rec(lore_rest_fu_safe, monsters_wake_at_sight, 1).
cls_rec(lore_rest_fu_why_corridor, corridor_advice, 0). cls_rec(lore_rest_fu_why_corridor, monsters_wake_at_sight, 1).
cls_rec(lore_rest_heal, rest_advice, 0).
cls_rec(lore_rest_shop, shop_storeroom, 0). cls_rec(lore_rest_shop, monsters_wake_at_sight, 1).
cls_rec(lore_rest_when, rest_advice, 0). cls_rec(lore_rest_when, corridor_advice, 1).
cls_rec(lore_rest_where, rest_advice, 0). cls_rec(lore_rest_where, corridor_advice, 1).
cls_rec(lore_skeleton_danger, skeleton_tireless, 0).
cls_rec(lore_skeleton_eat, skeleton_tireless, 0).
cls_rec(lore_skeleton_fight, skeleton_tireless, 0).
cls_rec(lore_skeleton_fu_blunt, skeleton_tireless, 0).
cls_rec(lore_skeleton_fu_tire, skeleton_tireless, 0).
cls_rec(lore_skeleton_fu_where, skeleton_where, 0). cls_rec(lore_skeleton_fu_where, skeleton_tireless, 1).
cls_rec(lore_skeleton_what, skeleton_where, 0). cls_rec(lore_skeleton_what, skeleton_tireless, 1).
cls_rec(lore_spider_danger, spider_look_up, 0).
cls_rec(lore_spider_fight, spider_look_up, 0).
cls_rec(lore_spider_fu_look_up, spider_look_up, 0).
cls_rec(lore_spider_what, spider_look_up, 0). cls_rec(lore_spider_what, spider_where, 1).
cls_rec(lore_spider_where, spider_look_up, 0). cls_rec(lore_spider_where, spider_where, 1).
cls_rec(lore_stairs_count, brannoc_age, 0).
cls_rec(lore_stairs_fu_cant_find, stairs_farthest, 0).
cls_rec(lore_stairs_fu_far, stairs_farthest, 0). cls_rec(lore_stairs_fu_far, corridor_advice, 1).
cls_rec(lore_stairs_safe, monsters_wake_at_sight, 0). cls_rec(lore_stairs_safe, lantern_on_stairs, 1).
cls_rec(lore_stairs_where, stairs_farthest, 0).
cls_rec(lore_treasure_best, comb_found, 0).
cls_rec(lore_treasure_fu_dead_owners, slate_what, 0).
cls_rec(lore_treasure_fu_worth, slate_what, 0).
cls_rec(lore_treasure_silver, hathe_set_miners_dig, 0). cls_rec(lore_treasure_silver, miners_found_ember, 1).
cls_rec(lore_vaults_bottom, embers_hall_where, 0). cls_rec(lore_vaults_bottom, ember_in_hall, 1). cls_rec(lore_vaults_bottom, level5_warden, 2).
cls_rec(lore_vaults_cold, vaults_warmer_deeper, 0). cls_rec(lore_vaults_cold, vaults_warm_from_ember, 1). cls_rec(lore_vaults_cold, level5_warden, 2).
cls_rec(lore_vaults_deeper_worse, vaults_five_levels, 0).
cls_rec(lore_vaults_fu_been, brothers_delved, 0). cls_rec(lore_vaults_fu_been, eye_lost, 1). cls_rec(lore_vaults_fu_been, corwin_kept, 2).
cls_rec(lore_vaults_fu_dangerous, vaults_five_levels, 0). cls_rec(lore_vaults_fu_dangerous, monsters_wake_at_sight, 1). cls_rec(lore_vaults_fu_dangerous, slate_what, 2).
cls_rec(lore_vaults_fu_long, stairs_farthest, 0).
cls_rec(lore_vaults_fu_lost, stairs_farthest, 0).
cls_rec(lore_vaults_fu_who_dug, hathe_set_miners_dig, 0). cls_rec(lore_vaults_fu_who_dug, miners_found_ember, 1). cls_rec(lore_vaults_fu_who_dug, miners_ran, 2).
cls_rec(lore_vaults_fu_why_go, ember_wishes, 0).
cls_rec(lore_vaults_layout, vaults_five_levels, 0). cls_rec(lore_vaults_layout, monsters_wake_at_sight, 1). cls_rec(lore_vaults_layout, stairs_farthest, 2). cls_rec(lore_vaults_layout, corridor_advice, 3).
cls_rec(lore_vaults_levels, vaults_five_levels, 0).
cls_rec(lore_vaults_map, brothers_delved, 0). cls_rec(lore_vaults_map, stairs_farthest, 1).
cls_rec(lore_vaults_name, ember_never_cools, 0). cls_rec(lore_vaults_name, miners_found_ember, 1).
cls_rec(lore_vaults_noise, vaults_noises, 0).
cls_rec(lore_vaults_other_people, slate_what, 0).
cls_rec(lore_vaults_what, vaults_five_levels, 0). cls_rec(lore_vaults_what, hathe_set_miners_dig, 1). cls_rec(lore_vaults_what, miners_found_ember, 2). cls_rec(lore_vaults_what, monsters_wake_at_sight, 3).
cls_rec(lore_vaults_what_lives, rat_where, 0). cls_rec(lore_vaults_what_lives, kobold_where, 1). cls_rec(lore_vaults_what_lives, spider_where, 2). cls_rec(lore_vaults_what_lives, skeleton_where, 3).
cls_rec(lore_vaults_where, shop_storeroom, 0).
cls_rec(lore_vaults_who_dug, hathe_set_miners_dig, 0). cls_rec(lore_vaults_who_dug, miners_found_ember, 1). cls_rec(lore_vaults_who_dug, hathe_vanished, 2).
cls_rec(lore_warden_beaten, jar_reward, 0).
cls_rec(lore_warden_can_i_win, every_blow_lands, 0). cls_rec(lore_warden_can_i_win, slate_what, 1). cls_rec(lore_warden_can_i_win, corwin_kept, 2).
cls_rec(lore_warden_fu_alive, warden_looks, 0). cls_rec(lore_warden_fu_alive, warden_never_sleeps, 1). cls_rec(lore_warden_fu_alive, corwin_kept, 2).
cls_rec(lore_warden_fu_corwin, corwin_kept, 0). cls_rec(lore_warden_fu_corwin, corwin_no_bones, 1). cls_rec(lore_warden_fu_corwin, brannoc_went_back, 2). cls_rec(lore_warden_fu_corwin, lantern_on_stairs, 3).
cls_rec(lore_warden_fu_eat, warden_keeps, 0).
cls_rec(lore_warden_fu_fast, warden_never_sleeps, 0). cls_rec(lore_warden_fu_fast, warden_strongest, 1).
cls_rec(lore_warden_fu_kill_guarded, warden_strongest, 0).
cls_rec(lore_warden_fu_kill_trusted, warden_side, 0). cls_rec(lore_warden_fu_kill_trusted, warden_strongest, 1).
cls_rec(lore_warden_fu_leave, warden_never_sleeps, 0). cls_rec(lore_warden_fu_leave, lantern_on_stairs, 1). cls_rec(lore_warden_fu_leave, level5_warden, 2). cls_rec(lore_warden_fu_leave, warden_strongest, 3).
cls_rec(lore_warden_fu_sleep, warden_never_sleeps, 0). cls_rec(lore_warden_fu_sleep, rest_advice, 1).
cls_rec(lore_warden_fu_why_slow_to_turn, warden_side, 0).
cls_rec(lore_warden_leave, warden_never_sleeps, 0).
cls_rec(lore_warden_looks, warden_looks, 0). cls_rec(lore_warden_looks, warden_strongest, 1).
cls_rec(lore_warden_opinion, corwin_kept, 0).
cls_rec(lore_warden_sleep, warden_never_sleeps, 0). cls_rec(lore_warden_sleep, monsters_wake_at_sight, 1). cls_rec(lore_warden_sleep, rest_advice, 2).
cls_rec(lore_warden_strong, warden_strongest, 0). cls_rec(lore_warden_strong, corwin_kept, 1). cls_rec(lore_warden_strong, warden_never_sleeps, 2).
cls_rec(lore_warden_weakness_trusted, warden_side, 0).
cls_rec(lore_warden_what, warden_set_guard, 0). cls_rec(lore_warden_what, warden_never_sleeps, 1). cls_rec(lore_warden_what, warden_keeps, 2). cls_rec(lore_warden_what, warden_looks, 3).
cls_rec(lore_warden_where, level5_warden, 0). cls_rec(lore_warden_where, embers_hall_where, 1). cls_rec(lore_warden_where, ember_in_hall, 2). cls_rec(lore_warden_where, warden_never_sleeps, 3).
cls_rec(lore_warden_why_guard, warden_maker_unknown, 0). cls_rec(lore_warden_why_guard, warden_set_guard, 1). cls_rec(lore_warden_why_guard, corwin_kept, 2).
cls_rec(lore_wraith_danger, eye_lost, 0). cls_rec(lore_wraith_danger, eye_on_fourth, 1). cls_rec(lore_wraith_danger, wraith_where, 2).
cls_rec(lore_wraith_eat, wraith_where, 0). cls_rec(lore_wraith_eat, eye_lost, 1).
cls_rec(lore_wraith_eye, eye_lost, 0). cls_rec(lore_wraith_eye, eye_on_fourth, 1).
cls_rec(lore_wraith_fight, wraith_where, 0).
cls_rec(lore_wraith_fu_cold, wraith_where, 0). cls_rec(lore_wraith_fu_cold, eye_lost, 1).
cls_rec(lore_wraith_fu_where, eye_on_fourth, 0).
cls_rec(lore_wraith_what, eye_lost, 0). cls_rec(lore_wraith_what, wraith_where, 1).
cls_rec(social_ask_message_corwin, brannoc_keeps_lamp, 0).
cls_rec(social_ask_remember_me, slate_what, 0).
cls_rec(social_ask_slate, slate_what, 0).
cls_rec(social_boast_ghoul, ghoul_where_claim, 0).
cls_rec(social_boast_kobolds, kobold_reinforce, 0).
cls_rec(social_boast_level, brothers_delved, 0).
cls_rec(social_boast_ogre, ogre_strikes, 0).
cls_rec(social_boast_skeleton, skeleton_tireless, 0). cls_rec(social_boast_skeleton, skeleton_where, 1).
cls_rec(social_boast_spider, spider_look_up, 0).
cls_rec(social_boast_treasure, comb_found, 0).
cls_rec(social_boast_wraith, eye_lost, 0). cls_rec(social_boast_wraith, wraith_where, 1).
cls_rec(social_bye, spider_look_up, 0).
cls_rec(social_bye_going_down, stairs_farthest, 0). cls_rec(social_bye_going_down, slate_what, 1).
cls_rec(social_bye_going_home, hollin_where, 0).
cls_rec(social_bye_goodnight, wick_kind, 0).
cls_rec(social_bye_last_advice, spider_look_up, 0). cls_rec(social_bye_last_advice, corridor_advice, 1).
cls_rec(social_bye_last_time, slate_what, 0).
cls_rec(social_bye_take_care, shop_storeroom, 0).
cls_rec(social_bye_wick, wick_cross, 0). cls_rec(social_bye_wick, wick_under_counter, 1).
cls_rec(social_compliment_age, brannoc_age, 0).
cls_rec(social_compliment_carvings, carvings_bought, 0). cls_rec(social_compliment_carvings, brannoc_whittles, 1).
cls_rec(social_compliment_cat, wick_came_up, 0). cls_rec(social_compliment_cat, wick_rats, 1). cls_rec(social_compliment_cat, wick_cross, 2).
cls_rec(social_compliment_delver, brothers_delved, 0). cls_rec(social_compliment_delver, brannoc_who, 1).
cls_rec(social_compliment_eyepatch, eye_lost, 0).
cls_rec(social_compliment_shop, shop_looks, 0). cls_rec(social_compliment_shop, shop_storeroom, 1).
cls_rec(social_compliment_sign, sign_words, 0).
cls_rec(social_compliment_tough, shop_fittings, 0).
cls_rec(social_condolence_eye, eye_lost, 0).
cls_rec(social_condolence_father, father_kept_by_sea, 0). cls_rec(social_condolence_father, mother_ashby_what, 1).
cls_rec(social_condolence_hope, corwin_no_bones, 0). cls_rec(social_condolence_hope, brannoc_keeps_lamp, 1).
cls_rec(social_condolence_not_fault, brannoc_went_back, 0).
cls_rec(social_feel_got_lost, stairs_farthest, 0).
cls_rec(social_feel_guilty, brannoc_went_back, 0).
cls_rec(social_feel_homesick, brannoc_born, 0).
cls_rec(social_feel_lost_parent, father_kept_by_sea, 0). cls_rec(social_feel_lost_parent, mother_ashby_what, 1).
cls_rec(social_feel_nightmare, brannoc_hopes, 0). cls_rec(social_feel_nightmare, wick_kind, 1).
cls_rec(social_feel_scared_spiders, spider_look_up, 0). cls_rec(social_feel_scared_spiders, spider_where, 1).
cls_rec(social_feel_scared_warden, wick_kind, 0).
cls_rec(social_feel_tired, rest_advice, 0). cls_rec(social_feel_tired, wick_kind, 1).
cls_rec(social_greet_first, wick_under_counter, 0).
cls_rec(social_greet_why_tired, brannoc_who, 0).
cls_rec(social_insult_cat, wick_cross, 0). cls_rec(social_insult_cat, wick_rats, 1). cls_rec(social_insult_cat, wick_under_counter, 2).
cls_rec(social_insult_coward, brannoc_went_back, 0).
cls_rec(social_insult_eye, eye_lost, 0). cls_rec(social_insult_eye, eye_on_fourth, 1).
cls_rec(social_insult_shop, shop_storeroom, 0).
cls_rec(social_invite_come_down, brannoc_went_back, 0).
cls_rec(social_joke_not_funny, corwin_laughed, 0).
cls_rec(social_joke_riddle, stairs_farthest, 0).
cls_rec(social_joke_tell, corwin_laughed, 0).
cls_rec(social_meta_creator, brannoc_born, 0). cls_rec(social_meta_creator, mother_ashby_what, 1).
cls_rec(social_meta_france, coast_road_farthest, 0).
cls_rec(social_meta_king, hathe_greedy_verdict, 0).
cls_rec(social_meta_poem, corwin_sang, 0).
cls_rec(social_place_food, hollin_sends_food, 0).
cls_rec(social_place_leak, shop_looks, 0). cls_rec(social_place_leak, shop_storeroom, 1).
cls_rec(social_place_news_hollin, hollin_what, 0). cls_rec(social_place_news_hollin, carvings_bought, 1). cls_rec(social_place_news_hollin, hollin_sends_food, 2).
cls_rec(social_place_noise, vaults_noises, 0). cls_rec(social_place_noise, monsters_wake_at_sight, 1).
cls_rec(social_place_pet_wick, wick_cross, 0).
cls_rec(social_place_sing, corwin_sang, 0).
cls_rec(social_place_sit, shop_storeroom, 0).
cls_rec(social_place_smell, hollin_sends_food, 0).
cls_rec(social_place_story, comb_found, 0). cls_rec(social_place_story, corwin_sang, 1).
cls_rec(social_place_story_next, comb_found, 0). cls_rec(social_place_story_next, corwin_sang, 1).
cls_rec(social_place_what_doing, brannoc_whittles, 0). cls_rec(social_place_what_doing, carvings_bought, 1).
cls_rec(social_place_wick_scratch, wick_cross, 0).
cls_rec(social_player_class_barbarian, skeleton_tireless, 0).
cls_rec(social_player_class_wizard, spider_look_up, 0).
cls_rec(social_player_farmer, mother_ashby_what, 0). cls_rec(social_player_farmer, brannoc_born, 1).
cls_rec(social_player_from_far, coast_road_farthest, 0). cls_rec(social_player_from_far, father_kept_by_sea, 1).
cls_rec(social_player_from_hollin, hollin_what, 0). cls_rec(social_player_from_hollin, hollin_where, 1). cls_rec(social_player_from_hollin, children_dare, 2).
cls_rec(social_player_here_ember, ember_never_cools, 0). cls_rec(social_player_here_ember, warden_set_guard, 1). cls_rec(social_player_here_ember, hathe_vanished, 2). cls_rec(social_player_here_ember, ember_to_sea, 3).
cls_rec(social_player_love_cats, wick_came_up, 0).
cls_rec(social_player_secret_warm, brannoc_dream_day, 0). cls_rec(social_player_secret_warm, jar_reward, 1).
cls_rec(social_player_young, children_dare, 0).
cls_rec(social_promise_avenge, corwin_brother, 0). cls_rec(social_promise_avenge, slate_what, 1). cls_rec(social_promise_avenge, corwin_laughed, 2). cls_rec(social_promise_avenge, ember_to_sea, 3).
cls_rec(social_promise_destroy_ember, ember_to_sea, 0).
cls_rec(social_promise_find_corwin, brannoc_went_back, 0). cls_rec(social_promise_find_corwin, lantern_on_stairs, 1).
cls_rec(social_sorry_broke, shop_fittings, 0).
cls_rec(social_sorry_corwin, brannoc_went_back, 0). cls_rec(social_sorry_corwin, corwin_no_bones, 1).
cls_rec(social_weather_hot, vaults_warmer_deeper, 0).
cls_rec(stress6_animals_know_sad, wick_kind, 0). cls_rec(stress6_animals_know_sad, wick_cross, 1).
cls_rec(stress6_anything_lucky, wick_came_up, 0).
cls_rec(stress6_beg_come_along, brannoc_went_back, 0).
cls_rec(stress6_best_sword, blade_from_smith, 0).
cls_rec(stress6_brother_fear, corwin_laughed, 0). cls_rec(stress6_brother_fear, corwin_sang, 1).
cls_rec(stress6_brother_message_if_found, brannoc_keeps_lamp, 0).
cls_rec(stress6_brother_what_happened_then, corwin_kept, 0). cls_rec(stress6_brother_what_happened_then, corwin_went_fifth, 1). cls_rec(stress6_brother_what_happened_then, brannoc_climbed_alone, 2). cls_rec(stress6_brother_what_happened_then, corwin_no_bones, 3).
cls_rec(stress6_can_i_live_here, hollin_where, 0).
cls_rec(stress6_cat_doing_now, wick_under_counter, 0).
cls_rec(stress6_cat_fear_rats, wick_rats, 0).
cls_rec(stress6_corwin_fav_say_hi, corwin_sang, 0).
cls_rec(stress6_day_corwin_lost, corwin_went_fifth, 0). cls_rec(stress6_day_corwin_lost, brannoc_climbed_alone, 1). cls_rec(stress6_day_corwin_lost, corwin_laughed, 2).
cls_rec(stress6_deepest_gone, brannoc_went_back, 0). cls_rec(stress6_deepest_gone, corwin_went_fifth, 1).
cls_rec(stress6_dream_mother, mother_ashby_what, 0).
cls_rec(stress6_ember_if_taken, vaults_warm_from_ember, 0). cls_rec(stress6_ember_if_taken, ember_to_sea, 1). cls_rec(stress6_ember_if_taken, warden_never_sleeps, 2).
cls_rec(stress6_ember_raises_skeletons, vaults_warm_from_ember, 0). cls_rec(stress6_ember_raises_skeletons, skeleton_tireless, 1).
cls_rec(stress6_ember_why_sea_you, ember_to_sea, 0). cls_rec(stress6_ember_why_sea_you, sea_honest, 1). cls_rec(stress6_ember_why_sea_you, ember_wishes, 2). cls_rec(stress6_ember_why_sea_you, coast_road_farthest, 3).
cls_rec(stress6_eye_nightmares, eye_lost, 0). cls_rec(stress6_eye_nightmares, wick_kind, 1).
cls_rec(stress6_fastest_way_down, stairs_farthest, 0).
cls_rec(stress6_fav_shopkeeping, slate_what, 0).
cls_rec(stress6_fifth_delvers_fate, warden_keeps, 0). cls_rec(stress6_fifth_delvers_fate, corwin_kept, 1). cls_rec(stress6_fifth_delvers_fate, hathe_vanished, 2).
cls_rec(stress6_garden_why, brannoc_who, 0).
cls_rec(stress6_ghosts_in_shop, shop_storeroom, 0).
cls_rec(stress6_ghoul_ogre_why, ogre_strikes, 0).
cls_rec(stress6_ghoul_vs_wraith, ghoul_where_claim, 0).
cls_rec(stress6_grandmother_ring, comb_found, 0).
cls_rec(stress6_greatest_find, comb_found, 0).
cls_rec(stress6_happiest, comb_found, 0).
cls_rec(stress6_hathe_woke, hathe_greedy_verdict, 0). cls_rec(stress6_hathe_woke, hathe_vanished, 1). cls_rec(stress6_hathe_woke, miners_ran, 2).
cls_rec(stress6_hello_again_name, slate_what, 0).
cls_rec(stress6_hello_name_ember, ember_to_sea, 0).
cls_rec(stress6_hollin_like_there, hollin_what, 0).
cls_rec(stress6_hope_you_get_it, brannoc_dream_day, 0).
cls_rec(stress6_how_many_eyes, eye_lost, 0). cls_rec(stress6_how_many_eyes, eye_on_fourth, 1).
cls_rec(stress6_joke_good_one, corwin_laughed, 0).
cls_rec(stress6_keep_anyone_there, miners_ran, 0). cls_rec(stress6_keep_anyone_there, hathe_vanished, 1). cls_rec(stress6_keep_anyone_there, shop_storeroom, 2).
cls_rec(stress6_knock_joke, kobold_reinforce, 0).
cls_rec(stress6_kobold_serve_warden, warden_never_sleeps, 0). cls_rec(stress6_kobold_serve_warden, kobold_where, 1).
cls_rec(stress6_kobold_small, kobold_where, 0).
cls_rec(stress6_kobold_smart, kobold_reinforce, 0).
cls_rec(stress6_level5_why_hardest, warden_never_sleeps, 0). cls_rec(stress6_level5_why_hardest, level5_warden, 1). cls_rec(stress6_level5_why_hardest, corridor_advice, 2).
cls_rec(stress6_lord_fate_after_dig, hathe_vanished, 0). cls_rec(stress6_lord_fate_after_dig, miners_ran, 1).
cls_rec(stress6_lord_who_and_fate, hathe_vanished, 0). cls_rec(stress6_lord_who_and_fate, miners_found_ember, 1). cls_rec(stress6_lord_who_and_fate, hathe_set_miners_dig, 2). cls_rec(stress6_lord_who_and_fate, hathe_greedy_verdict, 3).
cls_rec(stress6_lvl3_monsters, skeleton_where, 0). cls_rec(stress6_lvl3_monsters, skeleton_tireless, 1).
cls_rec(stress6_miners_found, miners_found_ember, 0). cls_rec(stress6_miners_found, hathe_set_miners_dig, 1). cls_rec(stress6_miners_found, miners_ran, 2). cls_rec(stress6_miners_found, hathe_vanished, 3).
cls_rec(stress6_mom_name, mother_ashby_what, 0).
cls_rec(stress6_monsters_follow_stairs, shop_storeroom, 0).
cls_rec(stress6_nearest_healer, potion_from_herbwife, 0). cls_rec(stress6_nearest_healer, hollin_where, 1).
cls_rec(stress6_new_what_monsters_danger, rat_where, 0). cls_rec(stress6_new_what_monsters_danger, kobold_where, 1). cls_rec(stress6_new_what_monsters_danger, level5_warden, 2). cls_rec(stress6_new_what_monsters_danger, monsters_wake_at_sight, 3).
cls_rec(stress6_ogre_blade_or_potion, ogre_strikes, 0).
cls_rec(stress6_ogre_count, ogre_looks, 0).
cls_rec(stress6_ogre_where_fourth, monsters_wake_at_sight, 0).
cls_rec(stress6_player_grew_up_sea, father_kept_by_sea, 0). cls_rec(stress6_player_grew_up_sea, coast_road_farthest, 1). cls_rec(stress6_player_grew_up_sea, ember_to_sea, 2).
cls_rec(stress6_player_sings, corwin_sang, 0).
cls_rec(stress6_potion_safe_drink, potion_from_herbwife, 0).
cls_rec(stress6_reached_fourth, eye_on_fourth, 0). cls_rec(stress6_reached_fourth, eye_lost, 1).
cls_rec(stress6_rooms_same, stairs_farthest, 0).
cls_rec(stress6_same_wraith_eye, eye_lost, 0). cls_rec(stress6_same_wraith_eye, eye_on_fourth, 1).
cls_rec(stress6_saw_wraith, eye_lost, 0). cls_rec(stress6_saw_wraith, eye_on_fourth, 1).
cls_rec(stress6_scared_spiders, spider_look_up, 0). cls_rec(stress6_scared_spiders, spider_where, 1).
cls_rec(stress6_see_carving, carvings_bought, 0).
cls_rec(stress6_seek_ember, rest_advice, 0). cls_rec(stress6_seek_ember, corridor_advice, 1). cls_rec(stress6_seek_ember, ember_to_sea, 2). cls_rec(stress6_seek_ember, slate_what, 3).
cls_rec(stress6_seen_ember_ever, ember_looks, 0).
cls_rec(stress6_shop_attacked, shop_storeroom, 0).
cls_rec(stress6_shop_how_got, shop_opened, 0).
cls_rec(stress6_shop_how_long_kept, shop_opened, 0). cls_rec(stress6_shop_how_long_kept, brannoc_who, 1). cls_rec(stress6_shop_how_long_kept, brothers_delved, 2).
cls_rec(stress6_shop_looks_old, shop_storeroom, 0). cls_rec(stress6_shop_looks_old, shop_looks, 1).
cls_rec(stress6_shop_safe_near_vaults, shop_storeroom, 0). cls_rec(stress6_shop_safe_near_vaults, monsters_wake_at_sight, 1).
cls_rec(stress6_skeleton_is_corwin, corwin_kept, 0). cls_rec(stress6_skeleton_is_corwin, corwin_went_fifth, 1). cls_rec(stress6_skeleton_is_corwin, corwin_no_bones, 2). cls_rec(stress6_skeleton_is_corwin, skeleton_where, 3).
cls_rec(stress6_skeleton_why_tire_thanks, skeleton_tireless, 0).
cls_rec(stress6_skeletons_nearly, skeleton_tireless, 0).
cls_rec(stress6_skip_level, stairs_farthest, 0).
cls_rec(stress6_spider_hit_me, spider_look_up, 0). cls_rec(stress6_spider_hit_me, spider_where, 1).
cls_rec(stress6_spider_vs_rat, spider_look_up, 0). cls_rec(stress6_spider_vs_rat, spider_where, 1).
cls_rec(stress6_spiders_level1, spider_where, 0).
cls_rec(stress6_stairs_about, stairs_farthest, 0).
cls_rec(stress6_stairs_who_dug, who_dug_vaults, 0).
cls_rec(stress6_storeroom_kept, shop_storeroom, 0).
cls_rec(stress6_strangest_below, wick_came_up, 0). cls_rec(stress6_strangest_below, ember_never_cools, 1).
cls_rec(stress6_strongest_besides_warden, ogre_strikes, 0). cls_rec(stress6_strongest_besides_warden, ogre_looks, 1).
cls_rec(stress6_thing_on_shelf, potion_from_herbwife, 0). cls_rec(stress6_thing_on_shelf, shop_fittings, 1).
cls_rec(stress6_under_keep, vaults_five_levels, 0). cls_rec(stress6_under_keep, shop_storeroom, 1).
cls_rec(stress6_village_fear_vaults, children_dare, 0). cls_rec(stress6_village_fear_vaults, carvings_bought, 1).
cls_rec(stress6_village_kin, brannoc_born, 0). cls_rec(stress6_village_kin, hollin_sends_food, 1). cls_rec(stress6_village_kin, carvings_bought, 2).
cls_rec(stress6_village_treat_well, hollin_sends_food, 0). cls_rec(stress6_village_treat_well, carvings_bought, 1).
cls_rec(stress6_warden_could_i, warden_never_sleeps, 0).
cls_rec(stress6_warden_like, warden_looks, 0). cls_rec(stress6_warden_like, warden_never_sleeps, 1). cls_rec(stress6_warden_like, warden_set_guard, 2).
cls_rec(stress6_warden_older, warden_maker_unknown, 0). cls_rec(stress6_warden_older, who_dug_vaults, 1).
cls_rec(stress6_warden_seen_own_eye, corwin_kept, 0). cls_rec(stress6_warden_seen_own_eye, brannoc_went_back, 1).
cls_rec(stress6_warden_spare_hathe, hathe_vanished, 0). cls_rec(stress6_warden_spare_hathe, miners_ran, 1). cls_rec(stress6_warden_spare_hathe, warden_keeps, 2). cls_rec(stress6_warden_spare_hathe, keep_fell, 3).
cls_rec(stress6_warden_what_weapon, blade_from_smith, 0). cls_rec(stress6_warden_what_weapon, smith_grudge, 1). cls_rec(stress6_warden_what_weapon, cinders_gather, 2).
cls_rec(stress6_what_chance, every_blow_lands, 0). cls_rec(stress6_what_chance, each_kind_strikes, 1).
cls_rec(stress6_what_kept_going, brannoc_keeps_lamp, 0).
cls_rec(stress6_where_is_wick, wick_under_counter, 0).
cls_rec(stress6_where_sleep, shop_fittings, 0).
cls_rec(stress6_which_wraith, eye_on_fourth, 0).
cls_rec(stress6_why_not_go_after, brannoc_went_back, 0). cls_rec(stress6_why_not_go_after, brannoc_keeps_lamp, 1).
cls_rec(stress6_why_stop_after_wraith, eye_lost, 0). cls_rec(stress6_why_stop_after_wraith, brannoc_climbed_alone, 1).
cls_rec(stress6_wick_today, wick_cross, 0).
cls_rec(stress6_with_him, corwin_went_fifth, 0). cls_rec(stress6_with_him, brannoc_climbed_alone, 1).
cls_rec(stress6_wraith_did_you_win, eye_lost, 0).
cls_rec(stress6_wraith_fu_kill, wraith_where, 0).
cls_rec(stress6_wraith_vs_skeleton, eye_lost, 0). cls_rec(stress6_wraith_vs_skeleton, eye_on_fourth, 1).
cls_rec(stress6_wraiths_first_level, rat_where, 0). cls_rec(stress6_wraiths_first_level, kobold_where, 1). cls_rec(stress6_wraiths_first_level, level5_warden, 2).
cls_rec(stress6x_blade_balance, smith_grudge, 0).
cls_rec(stress6x_blade_cursed, blade_from_smith, 0).
cls_rec(stress6x_blade_edge, blade_from_smith, 0).
cls_rec(stress6x_blade_ember, ember_to_sea, 0). cls_rec(stress6x_blade_ember, ember_never_cools, 1).
cls_rec(stress6x_blade_forging, blade_from_smith, 0). cls_rec(stress6x_blade_forging, smith_grudge, 1).
cls_rec(stress6x_blade_fu_length, blade_from_smith, 0).
cls_rec(stress6x_blade_fu_magic, blade_from_smith, 0).
cls_rec(stress6x_blade_fu_material, blade_from_smith, 0).
cls_rec(stress6x_blade_fu_ogre, ogre_strikes, 0).
cls_rec(stress6x_blade_fu_sharp, blade_from_smith, 0).
cls_rec(stress6x_blade_fu_skeleton, skeleton_tireless, 0).
cls_rec(stress6x_blade_fu_who_made, blade_from_smith, 0). cls_rec(stress6x_blade_fu_who_made, smith_grudge, 1).
cls_rec(stress6x_blade_fu_wraith, wraith_where, 0).
cls_rec(stress6x_blade_kobold, corridor_advice, 0).
cls_rec(stress6x_blade_length, blade_from_smith, 0).
cls_rec(stress6x_blade_magic_powers, blade_from_smith, 0).
cls_rec(stress6x_blade_material, blade_from_smith, 0).
cls_rec(stress6x_blade_ogre, ogre_strikes, 0).
cls_rec(stress6x_blade_plain, blade_from_smith, 0).
cls_rec(stress6x_blade_silver, hathe_set_miners_dig, 0).
cls_rec(stress6x_blade_skeleton, skeleton_tireless, 0).
cls_rec(stress6x_blade_spider, spider_look_up, 0).
cls_rec(stress6x_blade_vs_my_sword, blade_from_smith, 0).
cls_rec(stress6x_blade_warden_trusted, warden_side, 0).
cls_rec(stress6x_blade_why_not_magic, blade_from_smith, 0).
cls_rec(stress6x_blade_wraith, wraith_where, 0).
cls_rec(stress6x_blade_you_used, shop_fittings, 0).
cls_rec(stress6x_potion_bleeding, potion_from_herbwife, 0).
cls_rec(stress6x_potion_colour, potion_from_herbwife, 0).
cls_rec(stress6x_potion_deep_wounds, potion_from_herbwife, 0).
cls_rec(stress6x_potion_drink_or_pour, potion_from_herbwife, 0).
cls_rec(stress6x_potion_found_in_vaults, potion_from_herbwife, 0).
cls_rec(stress6x_potion_fu_colour, potion_from_herbwife, 0).
cls_rec(stress6x_potion_fu_fast, potion_from_herbwife, 0).
cls_rec(stress6x_potion_fu_heal_much, potion_from_herbwife, 0).
cls_rec(stress6x_potion_fu_magic, potion_from_herbwife, 0).
cls_rec(stress6x_potion_fu_taste, potion_from_herbwife, 0).
cls_rec(stress6x_potion_fu_whats_in, potion_from_herbwife, 0).
cls_rec(stress6x_potion_heal_amount, potion_from_herbwife, 0).
cls_rec(stress6x_potion_how_brewed, potion_from_herbwife, 0).
cls_rec(stress6x_potion_how_fast, potion_from_herbwife, 0).
cls_rec(stress6x_potion_ingredients, potion_from_herbwife, 0).
cls_rec(stress6x_potion_label, potion_from_herbwife, 0).
cls_rec(stress6x_potion_magic, potion_from_herbwife, 0).
cls_rec(stress6x_potion_never_fails, potion_from_herbwife, 0).
cls_rec(stress6x_potion_smell, potion_from_herbwife, 0).
cls_rec(stress6x_potion_taste, potion_from_herbwife, 0).
cls_rec(stress6x_potion_tired, rest_advice, 0).
cls_rec(stress6x_potion_undead, skeleton_tireless, 0).
cls_rec(stress6x_potion_why_bitter, potion_from_herbwife, 0).
cls_rec(stress6x_potion_why_red, potion_from_herbwife, 0).
cls_rec(stress6x_potion_you_drank, eye_lost, 0).
cls_rec(stress7_angry_if_you, brannoc_went_back, 0). cls_rec(stress7_angry_if_you, warden_never_sleeps, 1). cls_rec(stress7_angry_if_you, wick_kind, 2).
cls_rec(stress7_blade_maker_you, blade_from_smith, 0). cls_rec(stress7_blade_maker_you, smith_grudge, 1).
cls_rec(stress7_blade_vs_stick, blade_from_smith, 0).
cls_rec(stress7_brother_fight_alone, corwin_went_fifth, 0). cls_rec(stress7_brother_fight_alone, brannoc_went_back, 1). cls_rec(stress7_brother_fight_alone, brannoc_climbed_alone, 2).
cls_rec(stress7_brother_go_find_him, brannoc_went_back, 0). cls_rec(stress7_brother_go_find_him, brannoc_keeps_lamp, 1). cls_rec(stress7_brother_go_find_him, lantern_on_stairs, 2).
cls_rec(stress7_child_dog_pet, wick_came_up, 0). cls_rec(stress7_child_dog_pet, wick_cross, 1). cls_rec(stress7_child_dog_pet, wick_under_counter, 2). cls_rec(stress7_child_dog_pet, wick_rats, 3).
cls_rec(stress7_comb_where_found, comb_found, 0).
cls_rec(stress7_comb_where_now, comb_found, 0).
cls_rec(stress7_corwin_blade_like_this, corwin_went_fifth, 0).
cls_rec(stress7_corwin_said_of_warden, corwin_laughed, 0).
cls_rec(stress7_delve_with_whom, brothers_delved, 0). cls_rec(stress7_delve_with_whom, corwin_brother, 1).
cls_rec(stress7_ember_who_else_sought, corwin_kept, 0). cls_rec(stress7_ember_who_else_sought, brothers_delved, 1).
cls_rec(stress7_eye_sorry_hurts, eye_lost, 0).
cls_rec(stress7_family_nonnative, corwin_kept, 0).
cls_rec(stress7_good_brother, brannoc_went_back, 0).
cls_rec(stress7_heal_me_yourself, potion_from_herbwife, 0).
cls_rec(stress7_herbwife_friend, potion_from_herbwife, 0). cls_rec(stress7_herbwife_friend, herbwife_scolds, 1).
cls_rec(stress7_hollin_move_thought, brannoc_keeps_lamp, 0). cls_rec(stress7_hollin_move_thought, hollin_where, 1).
cls_rec(stress7_joke_your_turn, corwin_laughed, 0).
cls_rec(stress7_lantern_still_have, brannoc_keeps_lamp, 0).
cls_rec(stress7_level2_terse, spider_where, 0). cls_rec(stress7_level2_terse, spider_look_up, 1). cls_rec(stress7_level2_terse, corridor_advice, 2).
cls_rec(stress7_level3_terse, skeleton_where, 0). cls_rec(stress7_level3_terse, skeleton_tireless, 1).
cls_rec(stress7_level3_worse_than_second, skeleton_tireless, 0).
cls_rec(stress7_level4_terse, eye_on_fourth, 0). cls_rec(stress7_level4_terse, ogre_strikes, 1). cls_rec(stress7_level4_terse, ghoul_where_claim, 2). cls_rec(stress7_level4_terse, ogre_looks, 3).
cls_rec(stress7_level5_feel_there, level5_warden, 0).
cls_rec(stress7_level5_reach_yourself, brannoc_went_back, 0). cls_rec(stress7_level5_reach_yourself, ember_in_hall, 1).
cls_rec(stress7_level5_terse, level5_warden, 0). cls_rec(stress7_level5_terse, embers_hall_where, 1).
cls_rec(stress7_level5_who_last, brannoc_went_back, 0).
cls_rec(stress7_level5_why_not_fourth, level5_warden, 0). cls_rec(stress7_level5_why_not_fourth, warden_strongest, 1).
cls_rec(stress7_lord_built_keep_yn, hathe_built_keep, 0). cls_rec(stress7_lord_built_keep_yn, hathe_set_miners_dig, 1). cls_rec(stress7_lord_built_keep_yn, miners_found_ember, 2).
cls_rec(stress7_lord_dig_depth, who_dug_vaults, 0). cls_rec(stress7_lord_dig_depth, miners_found_ember, 1). cls_rec(stress7_lord_dig_depth, vaults_five_levels, 2).
cls_rec(stress7_lord_tomb, hathe_vanished, 0).
cls_rec(stress7_make_potions_yourself, potion_from_herbwife, 0).
cls_rec(stress7_miss_the_sea, father_kept_by_sea, 0). cls_rec(stress7_miss_the_sea, coast_road_farthest, 1). cls_rec(stress7_miss_the_sea, ember_to_sea, 2).
cls_rec(stress7_monsters_worst_of_them, warden_strongest, 0). cls_rec(stress7_monsters_worst_of_them, eye_lost, 1).
cls_rec(stress7_mother_kept_yours, comb_found, 0).
cls_rec(stress7_multi_cat_vaults, vaults_five_levels, 0).
cls_rec(stress7_novice_third_level, skeleton_tireless, 0). cls_rec(stress7_novice_third_level, skeleton_where, 1).
cls_rec(stress7_ogre_ghoul_faster, ogre_strikes, 0).
cls_rec(stress7_ogre_ghoul_harder, ogre_strikes, 0).
cls_rec(stress7_parents_fu_father, father_kept_by_sea, 0).
cls_rec(stress7_player_walked_from_hollin, hollin_where, 0). cls_rec(stress7_player_walked_from_hollin, hollin_what, 1).
cls_rec(stress7_potion_drink_now, potion_from_herbwife, 0).
cls_rec(stress7_potion_poison_spiders, spider_look_up, 0).
cls_rec(stress7_return_wounded_second, spider_where, 0).
cls_rec(stress7_shop_oldest_thing, shop_storeroom, 0). cls_rec(stress7_shop_oldest_thing, shop_fittings, 1).
cls_rec(stress7_skeleton_dead_already, skeleton_tireless, 0).
cls_rec(stress7_skeleton_kill_nonnative, skeleton_tireless, 0). cls_rec(stress7_skeleton_kill_nonnative, corridor_advice, 1).
cls_rec(stress7_skeleton_walk_without_flesh, skeleton_tireless, 0).
cls_rec(stress7_skip_warden, ember_in_hall, 0). cls_rec(stress7_skip_warden, warden_never_sleeps, 1). cls_rec(stress7_skip_warden, warden_set_guard, 2). cls_rec(stress7_skip_warden, brothers_delved, 3).
cls_rec(stress7_spider_nest, spider_where, 0).
cls_rec(stress7_spiders_you_were_right, spider_look_up, 0).
cls_rec(stress7_vaults_what_lies_below, vaults_five_levels, 0). cls_rec(stress7_vaults_what_lies_below, level5_warden, 1). cls_rec(stress7_vaults_what_lies_below, ember_in_hall, 2). cls_rec(stress7_vaults_what_lies_below, rat_where, 3).
cls_rec(stress7_village_think_of_vaults, carvings_bought, 0).
cls_rec(stress7_warden_hathe_made_it, warden_maker_unknown, 0). cls_rec(stress7_warden_hathe_made_it, hathe_vanished, 1).
cls_rec(stress7_warden_made_of, warden_looks, 0). cls_rec(stress7_warden_made_of, warden_never_sleeps, 1).
cls_rec(stress7_warden_serve, warden_maker_unknown, 0).
cls_rec(stress7_warden_size_fu, warden_looks, 0).
cls_rec(stress7_warden_skeleton_too, warden_looks, 0). cls_rec(stress7_warden_skeleton_too, skeleton_what, 1). cls_rec(stress7_warden_skeleton_too, skeleton_where, 2). cls_rec(stress7_warden_skeleton_too, skeleton_tireless, 3).
cls_rec(stress7_warden_who_made, warden_maker_unknown, 0).
cls_rec(stress7_what_keeps_you_here, brannoc_keeps_lamp, 0). cls_rec(stress7_what_keeps_you_here, brannoc_hopes, 1).
cls_rec(stress7_what_means_delver, brannoc_who, 0).
cls_rec(stress7_wraith_could_be_corwin, corwin_kept, 0). cls_rec(stress7_wraith_could_be_corwin, corwin_went_fifth, 1). cls_rec(stress7_wraith_could_be_corwin, corwin_no_bones, 2).
cls_rec(stress7x_big_city, hollin_what, 0).
cls_rec(stress7x_birthday_soon, shop_opened, 0). cls_rec(stress7x_birthday_soon, brannoc_age, 1).
cls_rec(stress7x_caves_as_kids, corwin_found_stairs, 0).
cls_rec(stress7x_cheesemaker, mother_ashby_what, 0).
cls_rec(stress7x_childhood_home_memory, brannoc_born, 0).
cls_rec(stress7x_dad_carpenter, brannoc_whittles, 0).
cls_rec(stress7x_dad_smith, smith_grudge, 0). cls_rec(stress7x_dad_smith, blade_from_smith, 1).
cls_rec(stress7x_father_fishes, father_kept_by_sea, 0).
cls_rec(stress7x_fisher_job, father_kept_by_sea, 0). cls_rec(stress7x_fisher_job, coast_road_farthest, 1).
cls_rec(stress7x_food_bread, hollin_sends_food, 0).
cls_rec(stress7x_food_cheese, brannoc_born, 0).
cls_rec(stress7x_food_soup, hollin_sends_food, 0).
cls_rec(stress7x_friend_dared, children_dare, 0).
cls_rec(stress7x_fu_sea_big, father_kept_by_sea, 0). cls_rec(stress7x_fu_sea_big, ember_to_sea, 1). cls_rec(stress7x_fu_sea_big, coast_road_farthest, 2).
cls_rec(stress7x_fu_sea_cold, ember_to_sea, 0). cls_rec(stress7x_fu_sea_cold, coast_road_farthest, 1).
cls_rec(stress7x_gardener, potion_from_herbwife, 0).
cls_rec(stress7x_gran_garden, brannoc_dream_day, 0). cls_rec(stress7x_gran_garden, brannoc_wants, 1).
cls_rec(stress7x_grandmother_pie, mother_ashby_what, 0).
cls_rec(stress7x_grandpa_stories, corwin_laughed, 0).
cls_rec(stress7x_grandpa_whittles, carvings_bought, 0).
cls_rec(stress7x_grew_up_valley, brannoc_born, 0).
cls_rec(stress7x_hate_turnips, hollin_sends_food, 0).
cls_rec(stress7x_healer_apprentice, potion_from_herbwife, 0).
cls_rec(stress7x_i_draw, brannoc_whittles, 0).
cls_rec(stress7x_i_whittle, brannoc_whittles, 0).
cls_rec(stress7x_island, father_kept_by_sea, 0). cls_rec(stress7x_island, coast_road_farthest, 1).
cls_rec(stress7x_mason, hathe_built_keep, 0). cls_rec(stress7x_mason, hathe_greedy_verdict, 1).
cls_rec(stress7x_miner, miners_ran, 0).
cls_rec(stress7x_mum_drawings, comb_found, 0).
cls_rec(stress7x_mum_sings, corwin_sang, 0).
cls_rec(stress7x_older_brother, corwin_brother, 0).
cls_rec(stress7x_pet_goat, brannoc_born, 0). cls_rec(stress7x_pet_goat, mother_ashby_what, 1).
cls_rec(stress7x_pet_mouse, wick_rats, 0). cls_rec(stress7x_pet_mouse, wick_under_counter, 1).
cls_rec(stress7x_play_flute, corwin_sang, 0).
cls_rec(stress7x_potter, ember_never_cools, 0).
cls_rec(stress7x_scribe, sign_words, 0).
cls_rec(stress7x_sister_bakes, hollin_sends_food, 0).
cls_rec(stress7x_small_village_gossip, hollin_what, 0).
cls_rec(stress7x_smith_apprentice, blade_from_smith, 0).
cls_rec(stress7x_stargazing, stairs_farthest, 0). cls_rec(stress7x_stargazing, spider_look_up, 1).
cls_rec(stress7x_swimming_river, father_kept_by_sea, 0).
cls_rec(stress7x_teacher, children_dare, 0).
cls_rec(stress7x_twin, corwin_born, 0).
cls_rec(stress7x_uncle_sailor, father_kept_by_sea, 0). cls_rec(stress7x_uncle_sailor, coast_road_farthest, 1).
creact(plain, 0, "Ah, a customer. Mind the doorframe."). creact(plain, 1, "Come in. Mind the lintel; it has a temper."). creact(plain, 2, "Last shop before the dark. What'll it be?").
creact_when(new_knight, class, eq, knight). creact_when(new_knight, depth, le, 1). creact(new_knight, 0, "Plate and a straight back. The kobolds will be impressed. Briefly."). creact(new_knight, 1, "A knight. Keep your shield up and your speeches short; nothing down there is listening."). creact(new_knight, 2, "Armour that clean has never been down my stairs. It will be soon.").
creact_when(new_wizard, class, eq, wizard). creact_when(new_wizard, depth, le, 1). creact(new_wizard, 0, "A wizard. Mind the robes on the stairs; they've tripped better folk than you."). creact(new_wizard, 1, "Books and a staff. Down there it's where you stand that counts, not what you've read."). creact(new_wizard, 2, "Wizards always ask about the ember first. Ask me about the rats instead.").
creact_when(new_barbarian, class, eq, barbarian). creact_when(new_barbarian, depth, le, 1). creact(new_barbarian, 0, "Big axe. Good. Fight in the corridors anyway; big isn't the same as many."). creact(new_barbarian, 1, "You'll want to charge. Don't. Let them come to you, one at a time."). creact(new_barbarian, 2, "A barbarian. Mind my doorframe, and my shelves, and my cat.").
creact_when(kobold_tally, slain_kobold, ge, 3). creact_when(kobold_tally, depth, le, 1). creact(kobold_tally, 0, "Kobold on your boots, and more than one by the look. They'll send more; they always do."). creact(kobold_tally, 1, "By the look of you, the kobolds have started learning your name."). creact(kobold_tally, 2, "You've been at the kobolds. Keep clear of the pointy end and they're half as clever.").
creact_when(bleeding, hp_low, eq, yes). creact_when(bleeding, depth, le, 3). creact(bleeding, 0, "You're bleeding on my floor. Sit, before you fall."). creact(bleeding, 1, "That's a lot of red for so early on. A potion, and thank me after."). creact(bleeding, 2, "Easy. Sit on the bench; the cat will move. Probably.").
creact_when(bleeding_deep, hp_low, eq, yes). creact_when(bleeding_deep, depth, ge, 4). creact(bleeding_deep, 0, "Up from the deep with that much blood out of you. Sit. Drink. Then talk."). creact(bleeding_deep, 1, "You look like the ogres took a vote on you. Sit, before the stairs finish the job."). creact(bleeding_deep, 2, "Deep down and nearly done in. I've worn that face myself. Drink something red.").
creact_when(back_from_two, depth, ge, 2). creact(back_from_two, 0, "Back from the second. Did you look up?"). creact(back_from_two, 1, "You've met the spiders, then. Or they've met you."). creact(back_from_two, 2, "Second level and still breathing. That's a start, not a finish.").
creact_when(back_from_three, depth, ge, 3). creact(back_from_three, 0, "The third, is it. You've met the bones that shoot. Break them; don't poke them."). creact(back_from_three, 1, "Third level. Warmer down there, isn't it. It only gets warmer."). creact(back_from_three, 2, "You've the look of someone who's been shot at by something with no eyes.").
creact_when(back_from_four, depth, ge, 4). creact(back_from_four, 0, "Up from the fourth. Not many stand at my counter and say that."). creact(back_from_four, 1, "The fourth. Ogres, and warm stone. Make them chase you through a doorway."). creact(back_from_four, 2, "Fourth level. That's where I left an eye, as I reckon it. You kept both. Good.").
creact_when(back_from_five, depth, ge, 5). creact(back_from_five, 0, "You've been on the fifth. I can see it on you. Did you see the warden?"). creact(back_from_five, 1, "The fifth. Quiet down there, isn't it. Too quiet. Sit a moment."). creact(back_from_five, 2, "Back from the fifth. My brother never managed that. Sit, and tell me what you saw.").
creact_when(lydia_met, met, eq, lydia). creact_when(lydia_met, depth, ge, 2). creact(lydia_met, 0, "So you found the samurai. That one bowed to my cat, and the cat allowed it."). creact(lydia_met, 1, "You met Lydia. That name's on my slate. I'd like to see it come off."). creact(lydia_met, 2, "You've met the samurai. Good. Nobody should be down there alone, whatever they tell you.").
creact_when(lydia_ally, ally, eq, lydia). creact_when(lydia_ally, met, eq, lydia). creact(lydia_ally, 0, "Two of you going down together. Good. Two come back more often than one."). creact(lydia_ally, 1, "You and the samurai, then. Watch each other's sides; the kobolds come from the side."). creact(lydia_ally, 2, "Glad you're not alone down there. Bring that name back up for my slate.").
creact_when(felled_warden, slain_warden, ge, 1). creact_when(felled_warden, depth, ge, 5). creact(felled_warden, 0, "You put the warden down. Eleven years I've waited to hear that. Say it again."). creact(felled_warden, 1, "The warden. Down. Give me a moment; my knees have opinions about this."). creact(felled_warden, 2, "Anything of my brother down there? Bones, a boot, anything. No - sit first.").
creact_when(carrying_ember, has, eq, ember). creact_when(carrying_ember, depth, ge, 5). creact(carrying_ember, 0, "That's the ember in your pack. I can feel it from here. Don't set it on my counter."). creact(carrying_ember, 1, "You lifted it. The vaults went quiet, didn't they? Now, about the sea."). creact(carrying_ember, 2, "Keep that thing away from the cat, and away from wishing. If the way out's real, the sea's down the coast road.").
creact_when(ember_bleeding, has, eq, ember). creact_when(ember_bleeding, hp_low, eq, yes). creact_when(ember_bleeding, depth, ge, 5). creact(ember_bleeding, 0, "You carried the ember up bleeding. Sit down. It can wait; you can't."). creact(ember_bleeding, 1, "Drink first, then we'll talk about the sea. And don't drip on the jar."). creact(ember_bleeding, 2, "Half dead and holding the fire under the keep. Corwin would have laughed. Sit.").
