# Games: programs with their own pages

    pdl web                 # then open http://127.0.0.1:8765/#games/siege/siege.lp or #games/vaults/vaults.lp

Programs whose rules run behind an interactive page:

- **King's Siege**, a real-time strategy game.
- **Ember Vaults**, a turn-based dungeon crawl whose fights are a board: every monster shows where it will strike.
- **Ember Rush**, a real-time stress test: Ember Vaults' delver in a cave, a horde of hundreds, a heat simulation on the GPU beside.

Each page is a view (`siege.view`, `vaults.view`, `rush.view`): rules too, which run the
program beside the page, give it what the player does and derive what the page draws (pdl's
renderer, `pdl/web/static/view.js`, knows no game; see `docs/pages.md`). Editing the rules - the
program's or the view's - on the page changes the running game. Simulations that run on their
own - Fire, Life, the flow field, a wildfire, squads, flocks - are in [`../simulation`](../simulation). To make a page
in the same PLATO look as these, see [docs/plato.md](../../docs/plato.md).

# King's Siege: a real-time game whose rules are Datalog

You command chess pieces on a 15 x 15 board with rocks. Swarms come in from the edges toward
your king. Each piece moves as in chess and then cools down for a moment (the knight is
quickest, the queen slowest). Take the enemies before they reach the king: he has three lives,
and an enemy that steps onto any other piece takes it. There are ten waves, which grow and
speed up. After each wave a reinforcement arrives, and a pawn that reaches the edge becomes a
queen. Enemies that touch form a swarm, and swarms of four or more are frenzied (claws raised, legs
scrabbling, their metal hotter): they move every tick instead of every other one and are worth
double.

The page is drawn in PLATO IV's look, one bit a dot (the PLATO kit, `docs/plato.md`; chess was
one of PLATO's own lessons): the board a lattice of lines with rocks drawn in outline, the
flow field as dither, the rays, jumps and swarm links as lines. The pieces and the swarm are
figures (`pieces.view`), molten: your pieces amber metal, white-hot when selected and cooled
to a dull red while they cool down (an arc round them runs out meanwhile), the swarm in a
foe's crimson.

Mouse: click a piece to see its move pattern (dotted beams along its rays, arcs for the
knight's jumps, bright rings on what it can take), then click a highlighted square. Keys:
**G** threatened squares, **F** the swarm's flow field, **H** a hint, **space** pause, **R**
restart.

## The rules and the page

`siege.lp` holds every rule of the game, the turn too: from the board (`piece(Id, Kind, X, Y)`,
`enemy(Id, X, Y)`, the cool-downs, the tick, the wave, the score) and an action (`act(tick)`,
`act(go(Piece, X, Y))`, `act(start)`) it derives the next board, carried in its engine from
turn to turn. `siege.view` runs it beside the page: the clock's ticks and your clicks become
its `act`, and what it derives becomes the picture (beams, arcs, rings, the flow field, the
swarms, the waves' banners). The questions the rules answer:

| question | relation | the algorithm in the rules |
|---|---|---|
| where can each piece go? | `ray`, `reach`, `move` | sliders: a recursion along each direction through empty squares; knight, king, pawn: offset tables |
| what can it take, what is defended? | `threat`, `takes`, `guarded` | pawns take diagonally; the rest take where they move |
| how does the swarm walk to the king? | `dist` | a flow field, the shortest-path distance to the king under (min, +), where squares your pieces threaten cost 5; the same as `../simulation/flow_field.lp` |
| who steps where? | `want`, `claim`, `go` | each enemy wants its neighbour nearest the king; a min aggregate per square resolves conflicts (one enemy per square, never two) |
| which enemies form a swarm? | `touch`, `swarm`, `swarm_size`, `fast` | connected components (min label propagation), then a count aggregate |
| where does the computer attack? | `near_piece`, `spawn` | a multi-source BFS from all your pieces at once; the open edge squares farthest from them come first |
| a hint | `advice` | the capture, by a ready piece other than the king, of the enemy nearest the king: one min aggregate |
| is the king in danger? | `check` | adjacency |

There is no JavaScript of the game's own: the page's clock is a `timer/2` in the view, the
animation the renderer's (pieces glide, taken ones burst), and moving, taking, scoring and
the waves are rules of the turn.

## Edit the rules while you play

The game is the first tab of the program's page in `pdl web`, next to its source. Edit a rule
and press ▶ Run: the game reloads the rules and keeps the board. Some examples:

- `jump(...)` facts with other offsets: a knight that jumps 3 + 1;
- `line(rook, DX, DY) :- diag(DX, DY).`: rooks that also move diagonally;
- `cost(X, Y, 5)` changed to `cost(X, Y, 50)`: enemies that avoid your threats far more;
- `N >= 4` in `fast` changed to `N >= 2`: frenzy sooner;
- a different `spawn` ranking: attacks nearest your pieces instead of farthest;
- `size(15).` changed to `size(11).` and the `rock` facts: another board.

A rule that does not load shows its error in the game and in the page, and the game goes on
with the old rules.

## A page of your own (`pdl.js`)

A page may also be JavaScript that uses a program through `pdl.js` (the views do, under the hood):

```js
const rules = await pdl.open("games/siege/siege.lp");   // compiled once on the server
const a = await rules.run({ piece: [[0, "king", 7, 7]], enemy: [], ready: [], tick: [[0]] },
                          ["move", "go", "dist"]);  // replace these facts, read these relations
// a.move -> [[0, 6, 7], ...]   a.ms -> {set, run, read, total}
await rules.reload(editedSource);                 // new rules, same session place
```

A session holds one `Engine` on the server (`Engine.set_facts` replaces a predicate's facts).
A run evaluates the rules again from the new facts. The same API works for any program served
by `pdl web`: put `%! app NAME.html` in the program and the page is served next to it (from the
program's own directory) as the first tab.

## Cost per tick

A tick evaluates 45 rules, including three recursions (`ray`, `dist`, `near_piece`) and
the swarm components. Measured with the full opening position and 4–23 enemies:

| | median | 90th percentile |
|---|---|---|
| evaluation on the CPU (set facts, run, read 13 relations) | 11.8 ms | 12.4 ms |
| evaluation on MPS | 58.5 ms | 121 ms |
| in the browser, mid-game, including HTTP and JSON | about 22 ms | |

The game ticks every 660 ms in wave 1, falling to 280 ms by wave 10, so one evaluation per
change costs a few percent of a tick. A whole step of the page - the view's rules, the turn,
the scene's changes - takes about 33 ms on the CPU (`bench/results_views.md`). The board is tiny (225 squares), so the GPU's launch
overhead dominates its recursion steps. `pdl web` therefore runs programs on the CPU unless
they ask for the GPU. `tests/test_games.py` checks the rules (moves, rocks blocking rays, the
flow field's costs, one enemy per square, swarms, spawns, the hint), the session API, the
served page, and the speed of a tick.

# Ember Vaults: a dungeon crawl whose every rule is Datalog

Five levels of vaults lie under a ruined keep, and the ember waits on the fifth with its
warden. You explore room by room, fight what you meet, gain levels, and take the stairs
down. The page is a view, `vaults.view`: rules that run `vaults.lp` beside the page (its
state carried from turn to turn, the action given for one turn), turn keys and taps into
actions, and say what is drawn - the map around the hero, the log's sentences, the sheet,
the cards. No JavaScript of its own: no rule, no state, no die and no sentence.

First choose a hero - **1** a knight, **2** a wizard, **3** a barbarian (or the arrows, or a
click on a portrait) - and **Enter** begins. Keys: the arrow keys or WASD move (diagonals Q E
Z C, Y U B N, or the keypad); walking into a monster strikes it. Each hero's own moves are **1**
and **2**; **3** a potion, **R** make camp (rest, on food), **>** stairs, **.** wait, **M** the whole map,
**I** the pack (your hero, what is worn in slots round them, the rest in a grid: choose a thing to
read of it); a wizard casts **2** lightning and **X** heal, and **G** opens the spellbook. On a touch screen, tap the map to
step that way, or use the keys under it.

A fight is a board, not a throw of dice - chess with a horde coming. Every blow lands, for a
fixed amount, and every monster in sight marks on the map, in red, the squares it will strike
next turn: end your move on one and it strikes (for its kind's damage, less your guard);
anywhere else, it comes on. Each kind reaches as a chess piece moves: a rat the four squares
beside it, a kobold's spear two off in a line (caught close, it backs off every other turn to
where its spear reaches), a spider a knight's leap, a skeleton along the diagonals 2 to 4 off, a
ghoul all round it, an ogre - big, two squares by two, too broad for a corridor - all round its
bulk every other turn, a wraith three along a row or column, the warden two out every way.
A monster just woken only notices you; one awake from the turn before acts. Your blow has a
shape, and each hero has moves of their own (**1** and **2**, then a direction - an arrow or a
tap; the squares it may go are marked): the knight raises his shield to one side (a blow from
there, or either side of it round him, is stopped all but 1, and the striker reels: its next
turn lost, drawn sky blue and turning, "DAZED" - from anywhere else it lands) or
bashes with it (2 hurt; a small foe flies a square on and loses the blow it was to strike - into
a wall or another monster, 2 more hurt); the wizard's staff throws a bolt two
squares (no spell spent; a small foe knocked a square back - it keeps its turn, from where it lands), and his
lightning burns every monster on the straight line to the nearest one on a line, four squares
at most; the barbarian's great axe falls on three squares (the one walked into and those either
side), she leaps over a square (then five turns to catch her breath), and two of her kills
charge a whirlwind on all eight squares round her. Each has its animation: the shield's curve
raised, sparks where it turns a blow, speed lines behind a flung foe, an orb off the staff, an
arc of embers for the leap, blades of light spinning for the whirlwind. Rooms are 6 to 12
squares by 4 to 8, one to three monsters in each (more deeper down); gold is scarce, food a
little less so. Low on hit points (under two fifths), the card beside the map bleeds, beating
with the music's heartbeat (`pdlSound.pulse()`, `sound.js`). Some rooms hold a portal, an old stone arch with a
vortex turning in it: while you are in its room it sends one of its kind every third turn, out
of its mouth - the free square beside it nearest you, marked with a dashed square the turn
before. Stand in the mouth and nothing comes through; walk into the portal to strike it (its
stone drinks half of a lightning bolt), and when its hit points are gone it is sealed, sends no more and leaves
cinders; left alone, it gutters out after a few (two more than the depth). What comes through
a portal leaves no cinders when slain: a portal is sealed, not farmed. The slain leave cinders, their experience, gathered by walking over them - before they burn
out: four turns, the ember shrinking and its count beside it (left behind on the stairs, they
are lost); and each new level stops the
game for a choice of one gift in three (heavier blows, toughness, a further pull on cinders,
and each class's own: a stronger shield or slam, a whirlwind axe or bloodthirst, a stronger
bolt or a deeper well), each gift with its emblem in plasma dots, a gleam crossing it, and
rays flung out round the hero as the level comes and as the gift is taken. The nearest
monster's plate is in a card beside the map (a portal's, when no monster faces you, or when
you strike it); blows sweep an arc across what they strike, the hero and the monsters lean
into their blows, lightning flies as bolts, healing rises in rings (`effect/5`).

A wizard casts from a spellbook, as D&D's wizards do: each spell known can be cast so many times
between rests (Lightning twice at first, Heal once; more with the level and with Deep well),
and a spell spent does nothing till the wizard rests - a partial rest brings half of each
back, a full rest all of them (making camp, below). **C** opens the book: two pages side by side,
the spells' symbols in a grid on the left (16 x 16 dots each, `sp_<spell>`), their uses under
them, browsed as the pack is - a click, or the arrows from page to page - and what the chosen
one does under the grid; only the chosen spell's plate is projected on the right page. Enter
(or the spell's key) casts it. The course's sheet of spells (`portraits/spells/_sheet.webp`)
holds ten - fireball, lightning, mend, heal, frost, arcane shield, poison cloud, teleport,
summon, darkness - each cut out to `portraits/spells/<spell>.png`, made a plate
(`slide_spell_<spell>.png`) and given a symbol; a wizard begins with two, Lightning and Heal
(`spell_def/3`, `known/2` in `vaults.lp`), and the other pages of the book wait.

Moving is meant to be a pleasure in itself. A step sets off at once and settles into its
square (`tween_ease(out)`); with a key held, the hero strides on from square to square at a
steady pace - a step in about a quarter of a second, the next only when the last is nearly
done - and stops when it is let go. Each stride lifts her a little, and dust puffs where she
set off (`style` hop, dust; `trail` would add afterimages); the window follows her as she is drawn, not where she is going (`camera_on/2`); a bump
into a wall is a lean towards it and back (`lunge`). What comes into sight fades in and what
leaves it fades out - the floor, the walls, the red squares, the monsters (`style` appear).

The heroes, Brannoc and the monsters are *plates* projected behind the panel, as PLATO IV's
microfiche selector projected colour slides onto the back of its screen: ink drawings on a cream
ground, soft and grainy through a rounded aperture, the panel's dot grid faint across them -
and live: the lamp breathes and now and then flutters, its hot spot drifts, a faint bar of mains
hum rolls down (`style(Id, hum, 1)`, drawn by `view.js`; still for a reader who asks for less motion).
`vaults_slides.py` makes them from the drawings in `portraits/` (black ink on white, any size:
each cropped to its figure, scaled into one common 480 x 672 frame under a title and over a
caption, then projected), adds a plate of a large question mark for a monster with no drawing,
and writes their geometry and anchors into the view (`docs/plato_display.md` has the terminal's
facts behind the choice). The pack is an equipment screen, as role-playing games have it: the hero in
the middle on a plate of their own, without weapons; what is worn in slots round them - armour
and the weapon on one side, the off hand on the other - each a cell of its own
(`pdl/views/inventory.view`); the rest in a grid beside. One thing is chosen at a time, wherever
it is, and said under the hero. The pack's plates come from `portraits/<hero>_neutral.png` -
the hero without weapons - and, while there is none, from the hero's drawing with its weapon
taken out (`barbarian_apart`, `wizard_apart`, `knight_apart`). Every thing in a slot or the grid is
shown by its symbol, a picture of 16 x 16 plasma dots as the spellbook's are (`inv_glyph/2`,
`pdl/views/inventory.view`: the weapons, the armour, the shield, potions, the pouch, and each
food), its count in the corner. The plate in the middle is the pack's viewer: choose a thing
with a plate of its own - every thing has one: the food and drink, and the weapons, armour, shield,
potion and pouch, each a drawing in `portraits/items/<thing>.png` made a plate by `vaults_slides.py`
(its title and caption in `ITEM_TEXT`) - and its plate is projected in the hero's place; choose it
again, and the hero is back. A thing just picked up - gold, a potion, food, a finer blade, the
ember - shows its plate in the card beside the map till the next step, when nothing faces you;
the ember's stays there when it is won. In a fight - an awake monster in sight (`foe/5` in `vaults.lp`) - its plate is in a card
beside the map, with its hit points and its blow; the card is there all through play (nothing
faces you: the plate of where the hero stands - the start room's stairs up, a passage, a plain room,
Brannoc's shop, the far room's stairs down, on the last level the ember's hall; drawings in
`portraits/rooms/`, `room_*` in `SLIDES`; below the cellars a plain room and a passage are
the level's world's own - the Frost Caves, the Root Forest, the Drowned Halls, the Ember Hall:
`portraits/worlds/`, `world_*` and `passage_*`, and its own stairs up and down, `portraits/stairs/`;
and on a level's terrain - ice, snow, ... - in a plain room or a passage, the terrain's plate:
`portraits/terrain/`, `terrain_*`, one for every kind), so the map keeps its size, and nothing covers the board.
A new drawing: save it as `portraits/<kind>.png`, add it to `SLIDES` in `vaults_slides.py`, run
`python3 examples/games/vaults/vaults_slides.py`. Every monster has one now (none is left on the question mark): the cave spider, the
skeleton (an archer, as it shoots), the ghoul, the ogre, the wraith, the ember's warden and the
fire beetle were drawn on this machine by `imagegen.py` - FLUX.2 klein 4B, 4-bit, through mflux,
in its own venv (`~/.venvs/imagegen`) - each after an existing plate as its style reference, under
a memory guard; the candidates are in `imagegen_trials/`.

Resting takes food. The pack holds food and drink (the course's sheet VIII,
`portraits/food/_sheet.webp`: dried meat, stale bread, coarse cheese, salted fish, a waterskin,
sausage, roast game, hardtack, a wineskin, iron rations - each cut out, made a plate
`slide_food_<food>.png`, and given a symbol `fd_<food>`), each worth so many supplies (a skin of
water 1, iron rations 6); a hero sets out with hardtack, water and dried meat, 8 supplies, and
finds more in the rooms. **R** opens the camp: what the food makes, and three rests - a small
rest (2 supplies: a quarter of the hit points back), a partial rest (4: half of them, and half
of each spell's uses) and a full rest (7: everything). *Auto* shows what each rest would eat:
of every meal that pays for it, the one with the fewest supplies to spare, then the one that
keeps the richer food (iron rations last); *manual* (**M**) lets the food be set out by hand, a
click a portion, and the rests are what it pays for. **1 2 3** makes camp. There is no rest with
a monster near (in sight, or within six squares) or a portal open in the room, and none without
the food; the stairs no longer give a free night's rest.

The fights are puzzles to be read. A blow along a line - a kobold's spear, a skeleton's arrow, a
wraith's reach, the warden's - stops at the first creature in the way, and a monster standing
between the striker and the hero takes it instead, the whole of it: stand behind one, and its
friend's blow falls on it. The red squares stop there too (no square marked past a monster on
the line). Fire beetles (from the first level to the fourth) burst when slain: 3 to everything
round them - the hero too, past the guard - and a beetle beside a burst bursts as well, one
setting off the next; the squares a beetle would burn are dashed round it on the map. Slay a
beetle among its friends from afar, or let another's blow fall on it; never beside it when
hurt. Portals send fighters, not beetles.

The map is drawn as a PLATO lesson drew a movable picture: each thing on it - the hero,
Brannoc, the monsters, what lies on the floor, the stairs - is 16 x 16 plasma dots, two of the
terminal's 8 x 16 characters side by side, a tile each, so the map's window of 26 x 18 tiles
is 416 x 288 dots and fits the panel (`vaults_dots.py` holds them, drawn by hand a row of
text at a time, and writes them into the view as `dots/3`; 52 pictures, 104 characters - the
portal's arch, the gifts' emblems and the spells' symbols among them; the portal's vortex is a line glyph of its own,
turning).

## What the rules do

> What is shared (the game's helpers and constants, the page's tables, the cast of talking
> characters) and what to abstract first when you add a companion, class, spell or mood:
> [EXTENDING.md](vaults/EXTENDING.md).

| part | relations | how |
|---|---|---|
| dice | `rnd`, `lr`, `tr` | a hash of the seed and a key (the level, the turn, a slot, who rolls): a few xorshift and Lehmer rounds in `is`. The same seed plays the same game |
| the dungeon | `room`, `link`, `corr`, `floor` | a room of random size in each cell of a 4 x 3 grid. Corridors follow the binary-tree maze over the cells (each joins its west or north neighbour, so every room is reached), plus a few extra corridors that make loops |
| the stairs | `cdist`, `farthest`, `stair_cell` | breadth first over the rooms (a min-tabled recursion); the stairs go in the farthest room |
| monsters and treasure | `kind`, `spawn`, `item` | per room, rolled counts and kinds from the monsters at home at that depth (`aggregate_all(count, ...)` ranks them); potions, gold, finer blades; on the fifth level the ember and its warden |
| the hero | `hclass`, `rolled`, `mods`, `hero_blow`, `guard` | a class the page gives (`cls/1`): a knight (longsword: 5 a blow, chain mail and a shield: guard 2, d10 hit points), a wizard (quarterstaff: 3, robes: guard 0, d6, a spellbook: Lightning and Heal) or a barbarian (great axe: 6, no armour, d12, rage: +2 when badly hurt). Abilities rolled 4d6, the lowest die dropped, the best roll where the class needs it; modifiers (score - 10) // 2; a blow is the weapon + Str + the blade + Heavier blows |
| your turn | `blow_sq`, `bash`, `bolt_sq`, `hurt`, `heal` | the blow's squares (the axe's three; the shield's throw, slam or crash), lightning's line (rays from the hero, four squares at most, the nearest monster on one picked by a min-tabled key), every hurt summed per monster. Heal, potions, rest and Bloodthirst heal |
| spells | `spell_def`, `known`, `spell_uses`, `charge1` | each spell known its uses between rests (`charge/2`, carried): one spent a cast, one of each back with a rest (nothing awake), all on the stairs, more at a new level and with Deep well |
| their turn | `strikes`, `strikes_hero`, `hd`, `mbest`, `claim` | each kind's squares from a square (lines from Min to Max, the way clear of walls; a knight's leap), worked out only round each monster. One awake since the turn before strikes if the hero ends the move on one of its squares from where it stood; else it steps to a square it would strike from, no farther off, or nearer along a flow field (a min-tabled distance), one monster per square; a thrown one loses its turn, an ogre rests every other |
| more of them | `portal_at`, `portal_due`, `mouth`, `spawned`, `sealed`, `portal1` | portals in about a third of the rooms (not the first, the shop or the stairs' room), on the top row's square nearest its middle that touches no door; one sends its kind every third turn while the hero is in its room, out of its mouth (the free square beside it nearest the hero: a min-tabled pick, shown the turn before as `next_mouth`), unless the hero stands in it; blows and bolts (half) on it are summed, and at its hit points it is sealed and leaves cinders; it gutters out after two more than the depth |
| food and rest | `food_def`, `rest_def`, `meal_key`, `meal_of`, `camping`, `rest_bar` | food worth supplies (`food/2`, carried); a rest asked for (`act(rest, Kind, Mode)`) eats them: auto, the meal with least to spare (every count of each worth that pays, ranked by a min-tabled key: spare supplies, then the richer foods), or what the page sets out (`eat/2`); a monster near or a portal in the room bars it |
| cover and bursts | `aim`, `cover_s`, `shot`, `burst`, `blast` | a line's blow stops at the first creature on it (a min-tabled step), which takes it; a slain beetle bursts, and a beetle beside a burst bursts (a positive recursion), 3 to all round |
| progress | `cinder_part`, `gathered`, `lvl1`, `offer`, `picked_perk` | the slain leave cinders (their experience, summed per square, burning out in four turns: `cinder/4`); gathered by walking over them (or a square or two off, with Cinder pull). Levels at fixed thresholds: half the hit die + 1 + Con more hit points, the new spell uses, and a gift owed - the game waits (`choosing`) while three are offered (ranked by a hash of the seed, the level and how many are owed, of those the hero may still take) and one is picked |
| the next state | `hero1`, `mon1`, `seen1`, ... | the page carries each into the state for the next turn (`carry` in pdl.js) |
| the picture | `edge`, `lit`, `shown_mon`, `danger_sq`, `shown_cinder`, `event` | the walls of what you have seen, what is lit, what is in sight, where it will strike next turn, the cinders, and the turn's events, which the page writes as the log |

Shared pieces (listed at the top of `vaults.lp`). Each number the sheet shows is one pure
function, read both for the turn and for the sheet after it: `blow_by(Class, Str, Blade, Might,
D)`, `guard_by`, `zap_by`, `fury_by`, `bolt_of`, `heal_of`, and `spell_uses` from the rows
`spell_base(Spell, Base, Divisor)`. A class's stats are rows: `class_def`, `class_blow`, `hit_die`,
`guard_base`, `class_gear`, `class_feat`, `class_tale` (its line on the choice of a hero) (and `caster`, `known` for a spellbook); a new class adds
one row to each and a placement in `rolled`. The repeated numbers are facts: `near_dist(6)`,
`every_other(2)`, `portal_beat(3)`, `burst_dmg(3)`, `summon_base(1000)`; a grid cell's number is
`cell_no(I, J, K)`. `still` (the game over, or a gift to choose) is the one test for "the state
stands as it is" (`X1 :- still, X`). The log's order is `event(Base + Id, E)` with
`log_band(Band, Base)`: every id below 2000, and a band with ids 5000 or more below the next. An NPC who may turn foe is
a monster id `npc_mon(Id, Who)` (Brannoc 990, Lydia 991), `npc_here(Who, X, Y, HP)`, its
`kind`/`monster`/`reach` rows, its `drop` rows, and `anchored(Who)` if it never leaves its place;
`turns(Who)` makes it a monster (`mon1`), logs `turns_hostile(Who)` and, slain, `npc_slain(Who)`
and its loot.

## Brannoc, who talks: a symbolic language model in Datalog

> The engine's architecture and the checklist for adding or retraining a character (records,
> intent weights, case memory, the page, tests, stress rounds): [CHARACTERS.md](vaults/CHARACTERS.md).

**How they stand to you.** Every character has an attitude to you, shown beside their name: enemy,
despises you, slight dislike, neutral (where it starts), likes you, friendship, best friend. Under
their portrait a curve runs while you talk: a clean sine when it goes well, a sawtooth that
jitters and buzzes when it does not, and the music follows it. Insults (each one dearer than the last, and
answered angrier: Brannoc swears like the vaults taught him, Lydia threatens), prying, an insulting
offer, ignoring a question they asked you (their questions are coloured apart), or pushing the
same line again and again make it worse; thanks, sympathy, a purchase from Brannoc, a fight won
beside Lydia make it better. When the curve has been smooth long enough, the attitude rises a
level (the curve throbs warm); when it goes badly enough, it falls (it throbs red). Liked, they
trust you with more and charge you less; despised, they jab at you and charge you more; an enemy
fights you.

Beside the first room is a shop with no monsters in it. Walk into its keeper, Brannoc Ashby
(a one-eyed former delver whose brother the warden kept), and type to him; **Escape** ends
the talk. He sells potions and finer blades, haggles, takes offence, warms to the polite, and
tells what he knows of the vaults - the warden's weakness only to those he trusts. He has work
for you (`brannoc_quest.lp`): a kobold gang stole one of his things (rolled each game) - ask, haggle
over the reward (fifty; a polite counter gets up to sixty-five, greed gets thirty, final), bring it
back; then, once he likes you, his brother Corwin's body from the fifth level, for something of
Corwin's by your class. Ask him how anyone gets out, how he makes a living, what is in the stew
(he won't say) and the ale, and whether he'd ever leave.

He is a program beside the page, `brannoc.lp` (a tab beside `vaults.view` in pdl web, with
the files it includes): a *general* model, `talk_core.lp`, fine-tuned to one character. The
core knows nothing of shops or vaults; a character adds who it is (`persona`), what it sells
(`ware`, `base_price`, `item_name`), what it knows (`knows`, and words naming each topic) and
how it sounds (`char_tpl`: its own templates before the core's). `bench/talk_chat.py` talks
to it from the terminal; a baker made in six facts is in `tests/test_talk.py`.

**A mini game of asking.** On the page your line shows at once, a glowing cursor waits for his,
and in his words the things of his lore (`lore/1` in `brannoc.lp`) are marked: glowing while he
has not yet told of them, quieter once he has - what is worth asking him about next. Everything
he says comes from the rules: in the browser, on a server, with nothing to download.

**Talking from knowledge** (`talk_know.lp`; the knowledge in `kb/`, its format in `kb/README.md`).
The world is records with IDs - events, facts, claims, legends; what each is about, the question
it answers, when, before what, because of what (`kb/world.json`, 250 records drawn from
`vaults_lore.md`) - and a character knows some of them, each its own way: saw it, was told it by
someone, found the signs, heard the talk, lived it; tells it when it will (trust, a story told
first, the game) and in its own words (`kb/brannoc.json`). `python bench/talk_kb.py` compiles both
to facts (`world_kb.lp`, `brannoc_kb.lp`). The conversation is records too: what he said, by turn
(`said_rec/2` - his memory's answers count, through the records each class tells), what he asked
(`qud/2`), what the player claimed (`pclaim/3`). A line is read against them:

- what it asks of a record - who told you, did you see it, when, was that before X, why, tell me
  more, that's not true, you said you saw it - and which record: the thing named, a pronoun's
  thing, what he said last, each with a cost (min, +), the cheapest winning;
- two records that fit with *different* answers: he asks which ("Which do you mean - the warden
  kept Corwin, or Corwin heard a bell?"); with the same answer, he answers;
- the move made from the record: the source ("Corwin told me"), whether he saw it ("I didn't see
  it myself. I found his lantern"), the time, the order, the cause or that nobody knows it - and
  then he may ask the player back, keeping the answer as the player's claim, never as a fact; a
  misquote corrected from what he did say ("I never said I saw it");
- the words: his telling of the record and his phrases for the move, with who, what and when
  filled in, picked by the turn and the game's seed.

The game is told to him (`gfact/2`: the deepest level, monsters slain by kind, the ember carried,
Lydia met): his first words are the most specific of his reactions that holds; when the player
gives him nothing to answer ("ok", "hmm", small talk) he raises the most salient thing on his
agenda not yet told. The page keeps a journal of every record told (and each character knows what
you heard from the others: "Brannoc told you that already, I'd wager"), and a word whose untold
records are all locked wears a padlock.

(A language model as his agent - it reads the line and proposes replies, the rules bound and
check both - was built, trained and measured, and is parked in `llm/` for now: `llm/README.md`
says what is there and how to bring it back.)

| stage | relations | how |
|---|---|---|
| words | `clause_text`, `tok` | lower case, split into clauses (at `. , ! ? ;`) and words |
| senses | `lex`, `words`, `mend` | a word's senses from the lexicon (synonyms share one: `cheaper`, `discount` and `lower` are `cheap_w`), phrases of two or three words (`so long`, `shake on it`), an unknown word mended by one letter to a known one with the same first letter (`potoin`, `farwell`; a letter held down, `byee`), else itself |
| intent | `w_of`, `b_of`, `score`, `act` | learned: a softmax over 25 intents, trained offline (`bench/talk_intents_train.py`) on about 17,000 labelled lines with the very features the model reads a line with - its senses, adjacent pairs, its first word, a number, a question's form - and written back as facts (`talk_weights.lp`: a bias per intent, a weight per intent and feature). A line's score for an intent is its bias plus the weights of its features; nothing is counted at play. A character includes the general ones or its own, fine-tuned on its examples as well (`brannoc_weights.lp`) |
| several clauses | `strong`, `act_rank`, `also` | a clause sure of itself (a margin of 2) counts on its own: a request beats yes or no, which beat leaving, which beats the courtesies (`thank you, goodbye` is goodbye; `no, thanks` is no). The others still move his mood |
| context | `tilt` | what the moment knows and the corpus cannot: an offer standing makes yes, no and a bid likelier, a sum below it a bid and the offer's own sum a yes; with nothing offered, agreeing and bidding are unlikely; a question is not a statement (a boast, a promise); a question whose subject is *you* is about him, one about a thing about the world; *why* is about prices only when trade is in the line. Gold changes hands only on a clear yes: a yes-word, a word of buying, or a sure reading - else he asks |
| abduction | `expl`, `cheapest`, `the_item` | the item meant, as the cheapest explanation: named (cost 0), pointed at (`it`, 0.5), the one talked about (1), the one offered (1.5), a potion if the player is hurt (2), the only ware (3). A tie: he asks which |
| state | `offer1`, `mood1`, `trust1`, ... | carried from line to line by the page: the focus, an offer, mood, trust, patience, what was said and told |
| moves | `cand(Rank, Move)`, `move` | ranked rules: refuse to haggle further, ask which, sell or say you are short, counter towards a floor price (mood and trust set the prices), quote, tell, greet ... `i'll take it` to an offer is a yes |
| words out | `tpl_of`, `chosen_v`, `reply` | a template in parts (text and slots: `price`, `item`, `qty`, `topic`, ...), a variant not said in the last six turns, some only on some turns (`tpl_when`: a counter that says "too low" needs a sum named) |

**Questions answered from knowledge** (`talk_qa.lp`, with `talk_common.lp`; his facts in
`brannoc_world.lp`). Canned lines cover only what someone wrote a line for, so a question is
also read as a small logical form and answered by querying what the character knows:

| part | relations | how |
|---|---|---|
| knowledge | `f/1`, `d/2`, `k/2` | facts about entities - `prop(kobold, pack_hunter)`, `rel(warden, guards, ember)`, `isa(kobold, monsters)`, exceptions `not(prop(rat, dangerous))` - and rules `d(Fact, Reasons) :- ...` that derive more, with the facts they rest on. Kinds pass their properties to their members unless an exception says otherwise; `k(Fact, Reasons)` is what is known and why, the shortest proof first |
| reading | `qt`, `subj`, `the_vb`, `attr`, `lf` | the kind of question (yes/no from a leading *is, do, can, isn't*; why, where, what, who; "tell me about"), its subject (a thing named, *you*, *I*, *here*, or *it*: what we were talking of, carried as `about/1`), a property word (`prop(dangerous)`: dangerous, risky, perilous, ...) or a relation (`has`, `likes`, `guards`, `lives_in`, ...) and its object. "And the rats?" asks the last question again of something else |
| answer | `verdict`, `piece` | yes, with the proof's facts as reasons; no, with the opposite (an antonym: safe for dangerous) or the exception and its reasons; "why?" goes one step down the last answer's proof (`claimed/1`); not known: his own line about the thing, else he says he cannot say |
| more questions | `fate`, `advice`, `is_top`, `ask_of` | what became of it ("what happened to Corwin?": `rel(E, fate, V)`), how to beat it (`rel(E, beaten_by, V)`, a kind's advice for its members, a secret one only for friends - `guarded/2` for strangers), is it the worst of its kind, which of two is worse in any phrasing (a yes or no first when asked so); and a question none of these fit: the fact about its subject that shares the most words with it, said as it is - else "I don't know", never the thing's description again |
| words | `say`, `gen`, `np`, `vp` | each fact by its own sentence where he has one (`says/2`), else built: the entity's name and number (`name/3`, `plural/1`), the verb's forms and agreement (`verb/3`), *not* where denied; his yes and no (`voice/3`) |

So "isn't it dangerous?" after "what are you doing here?" is `yn(prop(shop, dangerous))`, and
the answer is the proof of the opposite: *No, no. My shop is safe enough: nothing down there
wakes until it sees you, and not one of them has ever seen this room.* "Are kobolds
dangerous?" - *Yes. Kobolds are monsters, and monsters are dangerous.* "And rats?" - the
exception. "Do you like spiders?" - *No. I dislike spiders: spiders are monsters.* About 150
facts and rules answer what would take hundreds of canned lines, and a new character brings
its own facts, names and voice; the reading and the words are shared.

**What a conversation remembers** (carried by the page from line to line, with the trade
state): the things talked of lately (`recent/2`: *he* is the most recent male, *she* a female,
*it* a thing, *they* many - Wick for "what's his name?" after the cat), the last question
(`last_q/1`: "and the warden?" after "where is the ember?" asks where the warden is), the last
claim and its proof (`claimed/1`, for "why?"), what he said in the last six turns
(`said_text/2`: the same words again only as "As I told you: ..."), and the player's name
(`pname/1`, from "my name is", "i'm", "call me").

**Orders.** Several things at once ("a blade and two potions") are offered together and sold
together (`sold_all`: a deal row each, the game takes them all); one more added ("a potion
besides?"); a bid for the lot refused ("one price a thing"); the number changed ("make that
one") quoted again; "one more" of the same. A thing named alone ("blade") is quoted.

**A case memory** (`talk_mem.lp`, his in `brannoc_memory.lp`; an experiment beside the rules).
Retrieval in the manner of attention: about 1,200 groups of player lines that mean the same
thing (about 13,400 lines, written by agents from his facts and from the stress tests' breaks),
each with his replies; a line is a vector - the sum of the learned vectors of its words, of
each word's character trigrams (so a typo lands near its word) and of the topic just talked of
(so "why?" finds the why of the right thing) - and the group whose prototype is nearest (the
cosine, a join and two sums) answers, if near enough; follow-ups only after their topic,
secrets only with trust. Trade stays with the rules, which know the prices.
`python bench/talk_mem_train.py DIR` trains the encoder (PyTorch, seconds) and writes the
vectors and groups as facts (32 dimensions, about 5,400 pieces). In a blind test on 200
held-out lines a judge found the hybrid's reply acceptable for 137, the rules' alone for 63.

**The loop that teaches him.** `bench/talk_loop.workflow.js` (run with Claude Code's Workflow
tool, args `{from, to, extra}`) is one cycle: what broke in a stress round
(`bench/talk_stress/<round>/*.jsonl` - the line, the talk before, what he said, what he should
have said) becomes groups of the memory (`bench/talk_memory/<round>.jsonl`), checked against his
facts; `extra` names a gap to fill as well; the memory is retrained (seconds) and the talk
tests run; four fresh players (lore, personal, trade, chaotic) play the next round and log its
breaks. Mending him is adding examples, not rules - and a new character is facts, a voice and
a memory: the encoder, the retrieval and the trade rules are shared.

**Answer pools** (`bench/talk_pools.py`). A group of the memory is a class of lines that mean the
same thing; it should have many good answers, not two, so that he does not go stale. For a
character, `bench/talk_pools/<char>/spec.md` says who he is and how he sounds (written by
whoever adds the character; the lore is `vaults_lore.md`). Then: agents playing players write more
lines per class; agents roleplaying the character write a dozen answers per class from the spec
and the lore; a rater who wrote none of them rates every candidate, old and new, blind - tone,
relevance, novelty against the others (1-5 each), true to the lore or not; the pool keeps the
best (score tone + relevance + novelty/2, near-repeats dropped, at most 10) and takes the place of
the group when the memory is trained (`bench/talk_memory/pool_<char>.jsonl`, the ratings as
`grate/3`). The pilot, Brannoc's 156 classes about the warden and the ember: 2 answers a class ->
10, 8 more lines a class; of 2,190 candidates rated, 15 broke the lore (a legend told as fact, a
secret told to a stranger). Which answer he gives turns with the turn and the game's seed
(`chat_seed/1`, given by the page): another game, other words; the same question again, another
answer.

**What the talk points to** (`talk_discourse.lp`). A line is read against the conversation: what
he names in his replies goes into the register of things talked of, after what the player named
(`recent/2`); a pronoun goes to the latest thing that fits it (he, she, it, they: gender and
number) and steers the memory to groups about it - "tell me about your brother", then "how old
was he?" and "where did he die?" stay with Corwin; "you said ...", "earlier ...", "what was that
about ...", "go back to ..." are matched to the line of his that shares the most words, and point
to what it named ("you said it should go in the sea - why?": the ember); and a claim he never
made he denies ("you said something about a unicorn" - *Did I? Not that I recall*).

**Players telling him things** - their name or class (`tell_self`), how they feel
(`feeling`), sorrow for his loss (`sympathy`), deeds (`boast`), promises (`promise`), and
questions from outside his world (`offworld`: "what's the capital of France?" - *Sounds like
something from a far country*) - each with a move and his lines; a question is never taken
for one of them. Hurt and said so ("a rat bit me"): a potion, now. Money said ("I only have 5
gold"): what it buys, or nothing. What he does not sell ("shields?"), and players selling to
him, get a plain no.

**Stress-tested by players.** Agents played four kinds of player against him - a lore-seeker
and role-player, a warm and personal talker, a customer mixing trade and talk, and a chaotic
mix (a child spelling badly, a non-native speaker, a terse speed-runner, a rude teenager,
off-topic and meta questions) - and logged every reply that broke the illusion, with what he
should have said and whether the fix is general or his. Almost all were general (the reading
of questions, discourse, trade safety), so the fixes went into the core and every character
inherits them; the rest went into `brannoc_world.lp`.

The page gives `heard/1` (the line) and `pc/5` (the hero's class, hit points, gold, level);
a deal (`deal/3`) becomes the game's `purchase/3` for that turn - the gold taken, the potion in
the pack - and `face/1` (glad, calm, cross) dresses his portrait (one drawing, its lamp warmer
when he is glad and redder when he is cross).

**Training the reader.** `python bench/talk_intents_train.py CORPUS_DIR --eval LABELED.jsonl`: the
corpus lines (the hand-written seed, the distilled ones, and any `*.jsonl` of `{"text",
"intent"}` lines in the folder) go through the engine one at a time (`heard/1` in, `lfeat(0,
F)` out - only the reading rules run, 6 ms a line); a softmax is fitted (PyTorch, Adam, light
L2, features seen once dropped); weights under 0.05 are pruned and the rest written as facts.
It also writes `talk_vocab.lp`, the corpus's words, for mending typos. A new character gets
the general reader; with examples of its own it can be fine-tuned like Brannoc.

**Distilled.** The lexicon, corpus and his voice were grown by language models
(`bench/talk_distill.py` checks what they wrote and writes `talk_lexicon_distilled.lp`,
`talk_corpus_distilled.lp`, `brannoc_distilled.lp`): about 600 more words (misspellings, slang,
archaic forms), 2167 player lines of 18 intents written in twelve personas (polite,
rude, haggler, child, role-player, non-native, ...), 120 of his lines, 12 more topics.
A fifth of the corpus is held out, and 120 conversations (728 turns) were written apart, with
the reply each turn should get. `bench/talk_eval.py`: 82% of held-out lines read right,
81% of turns answered with the right move, 23 ms a line (median, CPU).

A turn takes about 30 ms on the CPU. `tests/test_games.py` checks the dungeon (every floor
tile reached, nothing on a wall or on another monster); plays games, a careless player and a
careful one, and checks that the hero is struck only on a square marked the turn before, for
the kind's damage less the guard, that experience comes only from cinders gathered, that a new
level waits for its gift, and that a newcomer steps out only where a mouth was shown the turn
before and a portal keeps to its number; a portal's mouth, its choking and its sealing, set up
by hand; that a careful player comes
through the first level; the shield bash's throw and slam, the shield raised to one side, the
staff bolt's two squares, the leap and the whirlwind, an ogre's four squares, the ember not
lifted while its warden stands, the axe's three squares and lightning's line, each set up by hand; a spell spent, and given back by rests; a rest eating its food (auto
and by hand) and barred by a monster near; cover, a beetle's chain of bursts, and cinders
burning out; and that the same seed plays the same way.


# Ember Rush: a real-time stress test

    pdl web examples/games      # then open #rush/rush.lp, its page: rush.view (add ?perf=1 for the meter)

The delver of Ember Vaults in a cave under the keep, a horde pouring in from gates on the edges,
bolts fired every few ticks, and the heat of the hero's torch, the bolts' embers and burning
monsters spreading over the floor. It is there to find out how fast a game whose every rule is
Datalog can tick, and what it takes: the sliders set the horde (up to 3000), the clock (4 to 33 ms
a tick) and the cave (64 x 40, 96 x 60 or 160 x 100 cells).

It does what a real-time game does - not everything every tick:

| | how often | how |
|---|---|---|
| the clock, bolts, bites | every tick | the view's rules (`rush.view`) |
| the hero's step | every 4 ticks | `heading/1`, the arrows or WASD |
| each monster's step | every 8 ticks, staggered by its number | to a free neighbour nearer the hero along the flow field, else one as near; one a cell |
| the flow field (`dist/3`, every cell's walking distance to the hero) | when the hero changes cell | a `min` table; the scheduler runs it only then |
| the horde made up | every 30 ticks | newcomers near the gates, off cells claimed by a move |
| the heat (`rush.lp`, beside) | every 4 ticks, in a thread of its own | a diffusion on a grid 4 x finer than the cave (92 160 cells in the medium cave): `%! device mps`; the game reads the last step done, as a game uses its last physics pass |
| the light (`rush.lp`, beside) | with the heat | every floor cell lit by every lamp (the torch, the bolts, monsters burning out): cells times lamps, a GPU's kind of work |
| drawing | every frame | the page tweens between ticks; embers are a swarm the page moves |

Measured on an M-series Mac (pdl web, the medium cave, 400 monsters):

| | |
|---|---|
| a tick on the server | 6-8 ms: Python 5-6 (the view's run 3-4, reading 1), HTTP 1-2 |
| ticks a second | 62 on the 16 ms clock; 189 on the 4 ms clock (the server is then the limit) |
| drawing a frame | 1.1-1.4 ms (400 monsters, 1000 rock cells, 700 heat cells, the swarm) |
| a heat and light step | about 4 ms on MPS whatever the lamps (each counting predicate one GPU kernel); on the CPU 4 ms with one lamp, 8 with 16, 11 with 64; 6-8 ms in the page, sharing Python with the ticks |
| in a browser (the site: Pyodide, the Rust core) | a tick 3.7 ms (median); a heat and light step 4.7 ms on the site's smaller cave (96 x 60 heat cells, 7 lamps) - the light a map over the floor, the lamps a dimension, not a cell at a time - in the tick it falls on (no threads there) |

`tests/test_rush.py` plays it through the server: one monster a cell, on open ground, the horde
no larger than asked, the flow field reaching the cave, heat from the program beside, and the run
loop in Rust and in Python giving the same game tick for tick.
