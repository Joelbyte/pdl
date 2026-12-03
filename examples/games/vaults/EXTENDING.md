# Extending Ember Vaults: what is shared, and what to abstract when

A redundancy review (2026-11-30: four reviewers, one per layer) found what is written more than
once. What paid off at once was abstracted then (below, "Shared now"); the rest is cheaper to do
when the content that needs it arrives - each item says when, and what to do. Read this before
adding a character, a companion, a class, a monster kind, a spell, an effect or a music mood.
The talking characters' own pipeline is [CHARACTERS.md](CHARACTERS.md).
A creature's pictures - its plate, its figure on the map, the molten look and its animated moves -
follow [ART.md](ART.md).

## Shared now

**Characters on the page (vaults.view, pdl/view.py).**
- One carry list for every talking character: `:- carries(mind, [...])`, used by
  `:- program(NAME, 'NAME.lp', mind, [heard, pc])`. bench/talk_chat.py reads the same list from
  vaults.view, so tests talk as the game does. A predicate a character must remember between
  lines goes into that one list.
- The cast: `:- cast(npc, [brannoc, lydia])`. A rule written once with `npc:p(W, Args)` - in its
  head or body - is one rule per member (`npc:p(W, Args)` becomes `m:p(Args)`, `W` becomes `m`).
  The program is named after the character (Brannoc's was `talk`, now `brannoc`), so `ran(W, _)`,
  `run(W, ...)` and `respond_later(W)` are generic too. All the readers (`t_reply`, `t_move`,
  `t_lex`, `t_lore`, `t_told`, `t_face`, `t_locked`, `t_heard`, `t_asks`, `att_now`, `att_shift`)
  and the inputs (`npc:heard`, `npc:pc`, `npc:met`, `npc:chat_seed`, `npc:gfact`, `npc:pheard`)
  are written once. tests/test_view.py checks every cast member has a program and a talker row.
- A new talking character on the page: its program line, its name in the cast, a `talker/3` row,
  `npc_glyph/2` and `npc_plate/2` rows (its figure on the map and its plate when it turns foe),
  plus whatever only it does (Lydia's scenes, orders and thanks stay hers).

**The page's tables.** Numbers over the map by event: `foe_hurt/1`, `took_hurt/4`, `took_heal/3`
(a new attack or heal is a fact). The title screen derives the number of classes (`n_classes/1`)
and each portrait's place from `class_slot/3`: a class more is a `class_slot` row and its plates.

**The worlds (levels.lp, vaults.lp "the dungeon", levels.py).** Each level is a world of its own
(the plan: the Cellars, the Frost Caves, the Root Forest, the Drowned Halls, the Ember Hall). What
a level is lives in levels.lp as facts; the rules in vaults.lp only read them.
- *Tune a level*: a parameter is `param_def(Key, Index, Default)`; a world overrides it with
  `pw(Key, World, Value)`, a depth with `pd(Key, Depth, Value)` (a dynamic input: tests and tools
  set it). A value is a number or `roll(Low, High)` (rolled from the seed, per game and level);
  the grid's and cells' sizes and `attempts` are numbers. The rules read `param(Key, V)` (and
  `fixed(Key, V)` for the sizes). A new parameter: a `param_def` line with a new index (keep old
  indexes: they key the dice), then read it in the rules.
- *Ask something of a level*: `require(Depth | all, Constraint)`. Each level is made `attempts`
  times over (each attempt its own rolls: `alr(A, Tag, I, J, R)`); the first attempt that breaks
  nothing is kept, else the one that breaks fewest, and `gen_violation/1` names what it breaks
  (levels.py prints it; tests/test_levels.py expects none). A new kind of constraint: one
  `holds(A, Kind(...))` rule in vaults.lp; using it: one `require` fact. An unknown kind never holds,
  so a typo shows in the report.
- *Room shapes*: `shape_def(Shape, Index)`, weights per world `shape_w(World, Shape, W)`; a shape is
  one `atile/5` rule (which squares of the room's box are its own; each must keep the middle, where
  corridors meet). Code that places things in a room uses `spot/6` (a rolled square of the room's
  own), never the box.
- *What the rest of the game reads* (unchanged names): `room/6` (a room's box), `room_tile/2`,
  `room_of/4`, `corr/2`, `floor/2`, `door/2`, `center/4`, `link/4`, `start_cell/2`, `shop_cell/2`,
  `stair_room/2`, `rcell/2` (a cell with a room: a cell without one is a crossing of corridors - loop
  over `rcell`, not `cell`), `size/2` (derived), `cdist/3`, `here_world/1`. At most 16 cells: monster,
  item and portal ids count on it.
- *Landscapes* (`recipe(World, R)`): `rooms` (the cellars) and `caves` (the Frost Caves: a cellular
  automaton - `cave_fill`, `ca_steps`, `cavern_r` - over rock with the tunnels and caverns carved
  first, so it is joined; the ground reached from the start is kept, as a tabled `min` distance:
  the engine solves that as a graph in a few tensor rounds, where a plain flood fill took a round a
  step, 1.5 s). A recipe gives `atile/5` (a cell's own squares), `node/5` (each cell's middle, on the
  floor: `center/4` is it), `acorr/4`, and `room_a/7` (a box). Rules of one recipe are gated by
  `recipe_here(R)`; keep a recipe's boxes and tiles apart from another's (`rroom` for rooms) or the
  strata tangle. New: one recipe's rules, its parameters, `recipe(World, R)`.
- *Terrain*: `terrain_kind(Kind, Property)`, laid by `lay(World, Kind, Percent, RMin, RMax)` (oval
  patches near cells' middles, never on a middle) with `terrain_def(Kind, Tag)` (its dice; lower
  wins). The rules read `ground(X, Y, Property)`, never the kinds: `slides` (ice: the hero's step
  carries on; monsters keep their feet; what lies on the squares crossed is picked up and the
  cinders near them gathered: `crossed/2`), `slow` (snow: a step into it lost on odd turns, event
  `wade`; a monster in it acts every other turn, `resting`), `packs` (snow: stepped on, trodden
  flat for the rest of the level - `trod/2`, carried; `laid/3` is the ground as made, `terrain/3`
  as it is, `terrain1/3` after the turn, for the page), `blocks` (trees: never floor, never laid
  on a path; the floor is what is reached from the start past them - `reached_sq/2`, a distance
  again, so a walled-off pocket is not the level's), `opaque` (trees, undergrowth: sight is a line
  - `veiled/4`: a square strictly between is opaque; only where the level has any, about 40 ms more
  a turn; steam too), `narrow` (bridges: one square wide, so an ogre, two by two, cannot cross -
  its width does it). Laid on the paths: `on_paths(World, Kind)` (the halls' bridges). `burns_near` (lava: the hero
  ending a move beside it takes `burn_dmg`, no guard - `scorched/1`, event `burnt(D)`; the fight
  lab's model too). What blocks is never laid on a path nor beside a cell's middle (`on_path/4`),
  and ground that does not block is only where the floor is reached (`laid/3`). The page draws each kind as a 16 x 16-dot picture `t_<kind>` (vaults_dots.py's `SPRITES`, then
  `python3 vaults_dots.py`, which writes them with pdl/dots.py; vaults.view: `ground_at`, `glyph(ground(X, Y), t_K)`): a new kind needs
  its picture, and
  the fight lab's model knows the properties (`Room(..., ground)`; check.py passes them).
- *Monsters per world*: `roster(World, Kind, Weight)` among the kinds at home at the depth (none:
  each alike - what the cellars do).
- *The edge's look*: a square beside seen floor that is not floor is drawn as a picture where it
  has a kind: laid there (a pool, a tree), or the world's `edge_drawn(World, Kind)` (the forest's
  trees, the halls' lake; not inside a room's box, where the rock is a pillar) - vaults.view
  `rim_kind/3`; the rest are wall lines (`wall_side/4`). A kind with no picture (steam) is drawn
  otherwise (a swarm rising). The bump says trees, or water.
- *Arrival*: the log says the world's name and `world_line`; the header names the world; a world
  with snow (`lay(W, snow, ...)`) has it falling where you see (a swarm, `flakes`).
- *Stairs, both ways*: `>` (act `descend`) on the stairs down (`stairs/2`, the far room's middle:
  `stair_xy`) goes a level down, arriving on that level's start; `<` (act `ascend`; Enter does
  whichever stair the hero stands on, the Down button reads Up there) on the way up (`up_stairs/2`:
  the start, levels 2-5) goes a level up, arriving on that level's stairs down. The first level has
  no way up: its way in has fallen in (`fallen_way/2`; the log "There is no way back", the start
  room's plate "NO WAY BACK"; the arrival line "You finally reach the ember vaults. There is no
  way back."). In the rules `descending` means *leaving by a stair, either way* - every rule
  that stops the turn's state at the stairs reads it - and `going_down` / `climbing` say which
  (`depth1`, the log's `descend(D)` / `ascend(D)`). The arrival is one more evaluation, as ever
  (`again`; the hero at (0, 0) between); `came(up)` (carried one turn) says it arrives from below:
  `arrival/2` is the square (the start, or `stair_xy`). The page draws the way up as `stairs_up`
  (vaults_dots.py) where seen (`shown_up_stairs/2`). Monsters do not follow; Lydia, an ally,
  comes either way as she comes down (to part on the next level, beside the arrival square). A
  summoned ally follows the hero either way too: `ally1(W, 0, 0, ...)` while `descending`, then
  placed round `arrival/2` when `arriving` (never kept with the level: only a companion with
  `ally_gone1(W, behind)` is).
- *Per-level state* (vaults.lp "the levels kept"): a level is made from the seed and its depth,
  so only what the hero changed must be kept. Leaving a level, its state is written into one
  carried relation `kept(Depth, Record)`: `left`, and a row per record - `mon(...)` (the living,
  as they stood; the slain are simply not there), `taken(Id)`, `seen(X, Y)` (the map remembered),
  `trod(X, Y)`, `portal(...)` (a sealed one is not there), `fish(...)`, `loot(...)`, and a
  companion left behind on it with its hold. Arriving on a depth with `kept(D, left)` is a
  `revisit`: the `*1` rules take that record instead of the dice (`spawn`, `portal_at`,
  `fish_home`, the companion's first placing are gated by `\+ revisit`), and the record is used
  up (`back_on(D)`: the live state is the level again; it is written anew at the next leaving).
  So `kept/2` holds only the levels other than the hero's, and a turn merely copies it (no step
  slower: a page step's median 127 ms before, 107-118 ms after, seed 7, other jobs running; the
  stairs' two evaluations 0.3-0.4 s either way). Cinders burn out on the stairs, as before.
  *A new per-level state*: a `kept1(D, rec(...)) :- descending, d(D), rec(...)` rule and a
  `rec1(...) :- back_on(D), kept(D, rec(...))` rule beside it in that section; its first making
  (on `entering`) gated by `\+ revisit`. Hero state (hit points, pack, gifts, gear) is carried
  across levels as before and needs nothing. Tests: tests/test_vaults_stairs.py.
- Built-ins do not evaluate arithmetic (as in Prolog): `between(-R, R, X)` is an error naming the
  line - write `N is -R, between(N, R, X)` (it once yielded nothing, silently, and hid every patch
  of ice and snow).
- *Play it*: on the title screen type the word `debug` (no single key opens it): a menu of the
  levels; a level's key (1-5) or button starts a new game there, a knight of level k + 1 with the
  gifts owed chosen at once (vaults.view "the debug menu"; vaults.lp `warp/1`, a once-input, and
  `start_lvl/1`). For agents: the same in a view session, or `warp(K)` set on a fresh engine.
- *See it*: `python examples/games/vaults/levels.py --seed 7` (the five maps and what each kept),
  `--seeds 0-99 --stats` (per depth: attempts, breaks, rooms, crossings, loops, floor share, shapes,
  monsters, time). Tests never walk fixed key presses through a map: tests/vaults_walk.py walks by
  query (where the hero is, the floor, the target).
- *After a change to the maps*: tests/test_levels.py, test_games, test_vaults_lydia, test_view,
  test_vaults_sound; the fight lab's `rooms.py` (rooms.json) and `check.py`; the combat session's
  balance runs (`vaults_sim.py`).
- `%! view hide ...` at the top of vaults.lp keeps the generator's workings out of pdl web's
  inferred tabs; a new internal relation that grows a tab goes there.

**Light (levels.lp "light", vaults.lp "light", vaults.view "light").** Sight is limited by light: a
square is seen when enough light falls on it (`see_light`, 15 of 100; as far as `view_range`, 12) or
it is within the viewer's own light (`own_light` 2; Lydia 3; a held torch 5; the Light spell 6), and
the line of sight to it is clear (`veiled/4`: rock or opaque ground strictly between) - a lit room is
seen from its doorway and down the corridor (no "same room" rule any more). Monsters notice the hero
by the same rule. The page draws what is seen in full light, and what was seen with a faint glow of
its light (`mem(L)` layers), so a lit room left behind still reads as lit.
- *A source*: `light_def(Kind, Radius, Power, R, G, B, Flicker)`. A terrain or monster kind with one
  glows by itself (lava, ice, snow, undergrowth's fungus; fire beetles while alive); placed ones:
  `wall_torch/2` (cellars, `torch_rooms/2`), `aurora_room/2` (frost, `aurora_rooms/2`: radius 0 = the
  whole cavern), the fish (`fish_rooms/2`, `fish_leash/1`, carried `fish/3`), the ember; the hero's
  own (`own_src/1`: `gear(torch, on)`, `spell_light(N)`). A new source: a `light_def` row (and, if
  placed, one `src/4` rule).
- *The light map*: `lc(Src, X, Y, I, Kind)` - falloff `P (Q - d^2) / Q`, `Q = (R + 1)^2`, a line of
  sight (`lshade/3`: a square strictly between that is not clear floor) - summed: `light(X, Y, I)`
  for the rules, `light_rgb(X, Y, Flicker, R, G, B)` (additive, 0-255) for the page, `own_glow_rgb`
  for the hero's own. All from the turn's starting state (`mon`, `fish`, `trod`, `gear`): the map is
  apart from the hero's move (a cycle through `hpos1` otherwise).
- *Aurora*: kept subtle (the user: "a nice visual effect, and provide some light ... nothing more"):
  its light is the light map's; on the page one faint `curtain/6` across each aurora cavern in
  sight (alpha 0.32, slow) - a view.js primitive, so a desktop renderer draws the same data.
- *Smooth, always* (the user: "Light is not blocky. This needs a general fix"): light and sight
  cross floor and liquid (`liquid/2`: water, lava, the lake - a fish lights the water round it),
  not rock nor what is opaque; the page draws the light of every square in line of sight however
  faint (`glow_seen/2`), what was seen at `mem_dim` %, a padding ring of no light, a soft tone curve
  (`tone/2`, no blow-out), and every light layer `soften`ed by the renderer (sampled four times a
  square, blurred about 0.9 square: gradients and soft shadow edges, never a square's block). A wall
  torch shines from the square below it (no false shadows along the top row). The aurora spills past
  its cavern, fading over `aurora_spill` squares.
- *For any renderer*: per square, numbers - vaults.view draws them as three additive `cells` layers
  (`light(fire)` flickering, `light(steady)`, `light(own)`), smooth and fading; another renderer
  (the desktop one to come) reads the same relations.
- *Gear and the spell*: `gear(torch, on | off)` (bought: `shop_item(torch)`; act(torch) / O); held up,
  a knight's shield is away (`shield_away`, no block/bash, guard - 1). The Light spell
  (`spell_def(light)`, 2 uses a rest, V): `spell_light(N)` 100 turns; `timid/1` monsters within it
  are `frightened/1` and move away (`mbest`), striking as ever when the hero comes in reach.

**Quests (vaults.lp "quests", vaults.view "quests", Brannoc's talk: brannoc_quest.lp).** Brannoc gives
two: the kobolds (a gang on the first level stole one of five things of his, rolled per game:
`stolen/1`; their chief carries it and drops it) and Corwin (his brother's remains, on the fifth level
in the room before the Ember Hall: `ante_cell/2`). The pieces, and what a new quest needs of each:
- *State, carried* (vaults.view's program line, so it survives every turn and every level):
  `quest(Q, S)` (S: `told`, `done`, and the quest's own - `gang_slain`, `reward(N)`, `paid(N)`,
  `gift(R)`; and `quest(shop, unlocked)`: his special wares opened, a journal line),
  `qitem(K)` (a quest's thing carried: never used, only carried), `qfloor(K, Depth, X, Y)` (a dropped
  thing, on its level till picked up). A new quest: a `quest_name/1` row, its `quest1` rules; a thing
  of it: a `quest_thing/1` row and a `qitem_id/2` (item ids from 921 up), its figure in
  things/quest.view and a plate `slide_item_<id>` (vaults.view finds both by the id).
- *What the talk says*: the character's program derives `quest_move(Q, What)` on the line it is said;
  the page gives it to the game as `qtalk(Q, What)` on a turn of waiting (as a deal is a purchase).
  What: `told` or `accept` (the quest is on), `agreed(N)` (coins for it, if the hero haggled), `handed`
  (the thing given over: the game checks it is carried - else nothing, `q_nothing` in the log - takes it
  and grants or pays). A new outcome: a `qtalk` rule in vaults.lp; the talk needs no new wiring.
- *What the talk is told* (`gfact_now/2`, as `gfact/2` in its program): `stolen`, `q_kobolds` and
  `q_corwin` (`untold`, `told`, `done`: `qstage1/2`), `has` (each quest thing carried), `q_reward` and
  `q_corwin_reward` (coins agreed), `q_corwin_paid` (Corwin brought home for coins: absent, for
  nothing), `q_kobolds_gift` (the gift granted), `gang` (`slain`), `quests_done` (a number).
- *Rewards*: the stolen thing earns the class's gift (`class_gift/2`: a spell through `learn/1`, gear
  through `grant/1` - one-turn inputs whose own rules, the spell's and the gear's, keep what is given);
  Corwin earns Brannoc's friendship - the talk's own attitude, two levels - unless the hero haggles, then
  only the coins agreed. Coins go through `quest_pay/1` (into the purse: `gold_gain`), and only when
  agreed. A friendship reward is the talk's: the game only tells it whether coins were paid.
- *Its foes*: a set piece is placed through the level's parameters and a constraint (levels.lp: `gang`,
  `gang_size`, `gang_chief_hp`; `require(1, gang_room)`), its monsters `spawn/5` rows with ids from the
  room's own (the room's ordinary monsters left out: `mcount`, and no portal there), a tougher one by
  its hit points (`mon_max/3`: what the page shows as its most). Weigh the fight in the fight lab
  (scenarios.py: `"kobold:22"` is a kobold of 22 hit points; the `gang3`, `gang4` fights).
- *On the page*: one colour for everything of a quest, the theme's `quest` tone (theme.css `--quest`,
  vec.js; a cold verdigris): its foes (`quest_mark/1`: `tone quest`, and `fig_tint quest` - view.js
  tints the molten metal that colour), its log lines (`said(..., quest)`) and its story at the head of
  "What you have learned" (`quest_line(Q, Text)`, one line a quest, as it stands now).
- tests/test_vaults_quests.py walks both quests by query, the talk's outcomes given directly.

**What flies in a straight line (vaults.lp "what flies in a straight line").** One ray for every
attack that travels: the staff's bolt (`zap`), lightning (`bolt`), Corwin's spear (`spear`) and
Lydia's shuriken (`lstar`).
- *A source*: `ray_src(Src, X0, Y0, DX, DY, Max)` - a row for each way it may go (lightning and
  Lydia: all eight; an aimed move: the one asked). `ray/6` walks it over the floor (a wall ends it);
  `ray_stop(Src, X, Y)` says what stops it (a monster's body or an open portal for every ray, via
  `on_sq/3`; a source adds its own - Lydia stops at the hero and at anyone in the way, the spear at
  Brannoc or Lydia); `ray_first/4` is the nearest stop (tabled `min`), `ray_end/5` where it ends
  (the first stop, else its last square, else where it began).
- *What it strikes*: `ray_hits(Src, X, Y)` - its first stop (`strikes_first(Src)`: the staff's bolt,
  the spear), or its own rule (lightning: the whole line to the nearest stop round the compass); then
  `hit_sq(Src, X, Y, mon(Id) | portal)` hurts monsters and portals in one clause each: `hurt(Id, Src,
  D)` and `portal_hurt(X, Y, Src, D)` by `ray_power(Src, D)` (`stone_half(Src)`: a portal takes half).
  A new attack that travels: a `ray_src` rule, a `ray_power` row, `strikes_first` (or its own
  `ray_hits`), and `hero_hurt(Src)` if it is the hero's (Lydia counts it as help).
- *Lydia's hurt stays her own*: she chooses her mark from the ray (`l_mark`: the first stop two to
  four squares off, a foe), but her choice reads where the hero's rays fling monsters (`thrown/3`,
  through `l_open`), so her hit cannot be a `hit_sq` row - Datalog's strata are whole predicates,
  and that would be a cycle through negation.
- *The danger marks* are the same walk over the state after the turn: `ray1/6`, `ray_src1`,
  `ray_stop1`, `ray_first1` (they read `mon1`, which the turn's rays decide: the `1` twin, as `hero1`
  is `hero`'s). A monster's own reach (`line/6`, `strikes/5`) is not a ray: it is worked out round
  every monster, wherever a kind could strike from.
- The refactor kept lightning, the staff's bolt, Lydia's throw and the marks as they were: 600 turns
  of random fights compared turn by turn against the old walks, no difference; tests/test_vaults_corwin.py.

**A throwable thing (Corwin's spear: vaults.lp, with the barbarian's moves).** It is a ray
(`ray_src(spear, ...)`, its reach `spear_reach`, its power `spear_by`), thrown with an aimed move
(`feat_act(barbarian, throw)`, the page's `feat_key('4', barbarian, throw)`), and it *lands where it
stops*: under the foe struck, or on the last square before a wall (`spear_lands/2`; someone in the
way: at their feet). While it lies there - carried, `spear_at(Depth, X, Y)`, so a level left and
come back to (the stairs up) still has it - there is no other throw (`spear_held`); the hero takes
it back by walking, sliding or leaping onto it (`crossed/2`: `spear_back`). Lydia's shuriken works
the same way (`ally_star`), chosen by her rules. Gifts that need a thing: `perk_need(Gift, Need)` with
`has_now(Need)` / `has_next(Need)` - the Long and Hard throw gifts (`far`, `hard`) are offered only
to a barbarian who has the spear. The page: the spear is one map point (`node(map, spear, ...)`),
hidden at the hero while held, so a throw glides it to where it lands in its flight's figure
(`spear_fly(DX, DY, Fig)`, things/quest.view) and a fetch glides it back.

**Corwin's plate (the knight's).** Owned (`owns(corwin_plate)`), it stores what the raised shield
stops (`plate_drink`: each shielded blow, all but the 1 that gets through), up to `plate_cap` (6),
cooling a point a turn the shield is down; the next bash lets it out on the bashed square and the
two either side of it (`plate_out`, `plate_sq`, `hurt(Id, plate, S)`; the fling takes it into
account, `bash_force`). Carried: `plate_store/1`. Both of Corwin's things are granted by the quest
(`grant/1` the turn it ends, `owns/1` for good); the fight lab (`--gear`) and the simulator
(`--grant`, `--prefer`, `--avoid`) measure them. Balance (2026-12-03, the lab, 144 fights a row, the
same fights): the plate takes the tactical player from 93% to 97% won (18.4 to 15.3 turns, hit
points lost 14% to 15%), the careful one 77% to 75%, the reckless none (it never blocks) - a little
better, for a player who blocks and then bashes; the spear's gifts: Long throw 74 / 76 / 58% won
(careful / tactical / reckless), Hard throw 76 / 80 / 60%, the spear alone 74 / 77 / 56%, none
69 / 78 / 56%.

**Armour and Brannoc's special wares (vaults.lp "the shop", vaults.view "the pack").** Each class
wears armour from the start (`class_armour/2`: chain mail, robes, hide - the guard is
`guard_base/2`: 2, 0, 1); the page shows it in the armour slot (`armour/3`). The special wares are
`shop_item` rows with a suggested `shop_price`, bought through `purchase/3` like any ware, and
carried as `goods(Ware, N)` up to `goods_cap`: `armour_up` (+1 guard to whatever is worn, 2 at
most; the slot's "+N"), `blade_fine` (+1 every blow past the ordinary blade's +3, 2 at most; added to
the weapon slot's "+N"), `strong_potion` (16 back; the potion key drinks it when the wound is deeper
than an ordinary potion heals, or none is left: `strong_first`). What Brannoc offers, and when, is
the talk's. A new ware of this kind: a `shop_item`, a `goods_cap`, its effect read from `goods_n`
(this turn) or `goods_after` (the sheet), its pack row. Balance (the lab, 2026-12-03): the hide takes
the barbarian from 69 / 78 / 56% won to 76 / 80 / 67% (careful / tactical / reckless); at their caps,
on every depth (more than a late buyer gets), armour_up +2 is the strongest ware (the knight 72 / 92 /
52% to 80 / 97 / 81%), blade_fine +2 and two strong potions add a few points each, all three
together 86 / 97 / 94% for the knight. Corwin's plate and spear granted on level 1 (quest 1): within
about 2 points of none at hero levels 1 and 2.

**Companions (vaults.lp "the companions", "Lydia", "the Summon spell"; vaults.view "the summoned").**
Who fights beside the hero on their own - Lydia, and the creature the wizard's Summon calls - is one
abstraction, keyed by name.
- *The state*, carried: `ally(Who, X, Y, HP, Mode)` ((0, 0): on the stairs, between levels), and what
  only some have: `ally_star/3` (Lydia's shuriken on the floor), `ally_cool/2` (Lydia's guard, the
  imp's dart back), `ally_gone/2` (Lydia's end: dead, left, behind, hostile - `behind` keeps her with
  the level), `ally_hold/2` (Lydia told to wait), `ally_stay/2` (a summoned one's turns left),
  `ally_wins/2` (fights won beside Lydia). `order(Who, O)` is the page's: what the talk told it
  (follow, hold, dismiss).
- *Shared*: `npc(W, ...)`, `gives_way(W)` and the hero walking into one (`a_swap(W)`, `swapping`);
  the board as a companion reads it - `foe_reach/2` (where awake monsters strike), `a_open`/`a_safe`
  (its free squares; never the stairs, nor where the hero or a companion goes), `a_foe`/`a_adj` (by its
  own `a_sees/3`); whom a monster strikes - `victim(Id, V)`: the hero if it reaches him, else the first
  companion it reaches by `ally_rank/2` (`strikes_ally(Id, W)`); whom it closes on (`a_chase(Id, W)`,
  the nearest companion nearer than the hero); what a companion takes (`a_felt`, `a_blast`, `a_dmg`),
  a rest's healing (`a_heal`), its hit points after the turn (`a_hp1`) and its fall (`a_fell`); for
  the page `ally_now(W, X, Y, HP, Max, Mode)` and `npc1/3`.
- *A new companion*: an `ally_rank(W, R)` row; its own `a_active(W)`, `apos1(W, X, Y)` (where it is
  after the move: a step, a swap, or where it stood), `a_max/2`, `a_guard/2`, `a_sees/3`
  (`a_parries(W)` if it can turn blows aside); its moves, its blows as `hurt(Id, Tag, D)` (its own
  hurt, not a `hit_sq` row: its choice reads the board the hero's moves change - a cycle through
  negation otherwise, as for Lydia); its next state (`ally1(W, ...)` and its kin, `still` included);
  its events. A choice must not read `apos1` of another companion through negation (`apos1` is one
  predicate: a cycle) - read that companion's own (`lpos1`), as the summoned do Lydia's, who moves
  first. On the page: `npc_glyph/2`, its moves (`npc_move/2`), its log lines (`said/3`), a row beside
  the sheet; its wounds come with `ally_shown/5`, its friendly tone with `ally_tone/1`.
- *The summoned* (the Summon spell: `learn(summon)` the turn Brannoc rewards a wizard, `learnt/1`
  carried; `spell_def(summon)`, once a rest, twice from level 6): `summon_def(Kind, Name, HP, Guard,
  Blow, Weight)`; the dice (`tr(30, 0, R)`, `s_span/3`) or `summon_force/1` (tests, the lab, the sim).
  Each kind is a small rule set over the shared movement (`s_open`, `s_safe`, `s_follow` along the
  hero's flow field within `s_leash/2`, `s_toward` a goal `s_goal/2`, `s_melee` by `s_melee_key/4`):
  the imp darts (`imp_dart`, then `imp_out`), the hound guards (`hound_guard`), the archer shoots (a
  ray, `ray_src(arrow, ...)`) and backs off (`ar_back`), the wisp chills (`chill/2`: the foe rests
  every other turn), the troll steps every other turn towards the strongest. 200 turns
  (`summon_stay`), counted on across levels; it follows up and down the stairs (never kept with a
  level). The page talks to it without a trained character: `s_line(Who, Intent, I, Line)` picked by
  `s_cue/3` over what you type (vaults.view "the summoned"). Measured: `fight_lab/summons.py` (the
  wizard's fights on the real game, alone and with each) and `vaults_sim.py --summon dice|KIND`.
  Over whole games (careful bot, 8 seeds, 600 turns; 2026-12-03) a summon is about even with none:
  depth 2.6-3.25 against 3.0, kills 40-53 against 49, deaths 0-1 against 1 - the careful bot rarely
  dies, so the help shows in the lab's fights, not here. A spell for a test or a tool is given as the
  quest does, `learn(Spell)` for one turn: setting `charge/2` before the first turn keeps the game from
  making the class's own charges (the wizard then had Summon alone - the first runs measured that).

**The game rules (vaults.lp)** and **the talk layer (talk_*.lp, bench/)**: see their own notes -
the shared helpers and constants are listed at the top of vaults.lp, and CHARACTERS.md lists the
talk tools by character.

## Abstract when the content arrives

| When you add | First do | Why it waits |
|---|---|---|
| A second *talking* companion (another Lydia, with a trained character) | The game and the page are done ("Companions", above: `ally(Who, ...)`, `victim/2`, `ally_shown`, `ally_tone`); left for the talk layer: a `talk_scene.lp` module (scenes, thanks, scene openers) and a `talk_orders.lp` module (Lydia's wait/follow/leave grammar, `o1`..`o4`, matched over mended words), and Lydia's view rules (`lyd_scene`, her orders, thanks, the sheet row) as `ally_*(N, ...)` tables | the summoned talk from a small rule table, not a trained character: only a second trained companion needs the talk modules |
| A third talking NPC that does not trade | Non-trader defaults in the core (`trader :- ware(_)`; "I do not trade" by default) if not done yet; derive its topic lexicon from the world records' names (`kent_name`) instead of hand lists | Brannoc and Lydia's topic ids are already used by the trained memories |
| A hero class | One feature table in the view: `feat(Class, Act, Key, Slot, Label, AimWord)` with generic button, note, readiness and status rules; in vaults.lp a `stat_rank` row for its ability rolls | today a class's moves are spread over ~12 places in the view |
| A new effect on the page | One table of effect kinds in view.js (duration, drawing, an optional tone and delay for every kind), and styles shared by an id's functor (`style(danger, ...)` for every `danger(X, Y)`) | the effect code is generic runtime: change it with the other views in mind |
| A music mood or a companion's theme | Let the view drive sound.js as data: `music_follow`, `music_drive`, `music_duck`, `music_theme`, `mood/3` facts; sound.js keeps the instruments and a generic conductor | needs listening; the weights now in sound.js are Ember Vaults' |
| Another balance round | Put the project under git and tag each round, instead of copying the rules into `sim_rules/vaults_newN.lp` (the copies are the version history today; the tactical bot reads `vaults_new5.lp`, one round behind) | a decision about version control |
