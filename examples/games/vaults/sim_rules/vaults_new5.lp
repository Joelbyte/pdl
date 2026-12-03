% Ember Vaults - a dungeon crawl whose every rule is Datalog
%
% Five levels of vaults under a ruined keep; the ember lies on the fifth, guarded by its
% warden. The rules make everything: the dungeon (rooms, corridors, stairs, monsters and
% treasure, from the game's seed), the hero (a knight, a wizard or a barbarian, abilities rolled
% 4d6-drop-lowest), each turn, the monsters, experience and levels, what you see, and a log.
%
% A fight is a board, not a throw of dice: every blow lands, for a fixed amount, and every
% monster shows where it will strike - each kind its own pattern, as chess pieces have (a
% rat bites the four squares beside it, a kobold's spear reaches two off in a line, a spider
% leaps like a knight, a skeleton shoots along the diagonals, an ogre clubs all round it every
% other turn ...). End your move on such a square and it strikes; anywhere else, it comes on.
% Your own blow has a shape, and each hero has moves of their own: the knight raises his shield
% to one side (what strikes from there is stopped, all but 1; from anywhere else, it lands) or bashes with it
% (little hurt, but a small foe is thrown a square and loses its turn - into a wall or another: more
% hurt too); the wizard's staff throws a small bolt two squares (no spell spent), and his
% lightning burns along a line - from a spellbook, each spell so many times between rests; the
% barbarian's axe sweeps three squares, she leaps a square (then must catch her breath), and her
% kills charge a whirlwind that falls on all eight squares round her. Portals in some rooms send more, every third turn while you are
% there, out of a mouth shown the turn before (stand in it: nothing comes; strike the portal:
% it is sealed); the slain leave cinders, their experience, to be gathered by walking over them; and each new
% level stops the game for a choice of one gift in three.
%
% Dice are a hash of the seed and a key: the same seed plays the same way. The page is a view
% (vaults.view): it runs these rules beside it, gives them the seed and your action, and
% draws what they derive; the state stays in their engine from one turn to the next (carry:
% hero1 -> hero, mon1 -> mon, ...). Every number and name the page shows comes from here.

% (a snapshot of the new rules, fifth round: a bashed foe loses its blow, 2026-11-29, for vaults_sim.py --rules-file)

:- use_module(library(aggregate)).   % (aggregate_all: built in)

% given by the page: the seed, the hero's class and the action; the state, carried from turn to turn
:- dynamic game/1, cls/1, act/3, purchase/3, eat/2, depth/1, turn/1, hero/7, pack/2, abil/3, mon/6, taken/1, seen/2, over/1,
    cinder/4, portal/4, perk/2, pend/1, charge/2, food/2, feat/2,
    lyd/4, lstar/2, lcool/1, lgone/1, lhold/1, order/1.   % (Lydia: below; order/1 given by the page, from the talk)

% ---------------------------------------------------------------- the game's constants
last_depth(5).          % the ember lies on this level
blade_max(3).           % finer blades: at most +3
lvl_need(2, 50). lvl_need(3, 150). lvl_need(4, 350). lvl_need(5, 700). lvl_need(6, 1300). lvl_need(7, 2400).

% the character sheet's rules, as functions of a score, the level and the gifts
modifier(S, M) :- between(3, 18, S), M is (S - 10) // 2.
level_no(1).
level_no(L) :- lvl_need(L, _).
blade_no(W) :- blade_max(Mx), between(0, Mx, W).
first_hp(Cn, HP) :- hclass(C), hit_die(C, D), modifier(Cn, M), HP is D + max(0, M).   % (a poor constitution: no less than the die)

% ---------------------------------------------------------------- the classes
% the page says which (cls/1; none: a knight). Each its weapon (what a blow takes, before
% strength and the blade), its hit die (the first level's hit points; half of it and one more
% each new level), what its armour blocks of every blow, and where its best ability roll goes
class_def(knight, "Knight").  class_def(wizard, "Wizard").  class_def(barbarian, "Barbarian").
hclass(C) :- cls(C), class_def(C, _).
hclass(knight) :- \+ cls(_).
class_blow(knight, 5).           % a longsword
class_blow(wizard, 3).           % a quarterstaff
class_blow(barbarian, 6).        % a great axe
hit_die(knight, 10). hit_die(wizard, 8). hit_die(barbarian, 12).
guard_base(knight, 2). guard_base(wizard, 0). guard_base(barbarian, 0).
caster(wizard).                  % a spellbook (below); the others cast nothing
class_gear(knight, "longsword", "chain mail and a shield").
class_gear(wizard, "quarterstaff", "robes").
class_gear(barbarian, "great axe", "no armour: hide and nerve").
% what each does that the others cannot
class_feat(knight, "F: raise the shield to a side · G: shield bash").
class_feat(wizard, "F: a staff bolt, two squares (no spell) · spellbook").
class_feat(barbarian, "F: leap a square · G: whirlwind (kills charge it) · rage").
raging :- hclass(barbarian), hero(_, _, HP, Max, _, _, _), HP * 2 =< Max, HP > 0.
rage_bonus(2) :- raging.
rage_bonus(0) :- \+ raging.

% ---------------------------------------------------------------- gifts
% perk_def(Name, Class (any: every hero), Most, Title, What): one chosen at each new level,
% from three the seed offers of those the hero may still take
perk_def(might, any, 9, "Heavier blows", "+1 to every blow").
perk_def(tough, any, 9, "Toughness", "+5 hit points, now and for good").
perk_def(pull, any, 2, "Cinder pull", "gather cinders a square further off").
perk_def(bulwark, knight, 3, "Bulwark", "your shield blocks 1 more of every blow").
perk_def(slam, knight, 3, "Shield slam", "a foe bashed into a wall or another: +2 hurt").
perk_def(whirl, barbarian, 1, "Fury", "the whirlwind charges a kill sooner").
perk_def(thirst, barbarian, 3, "Bloodthirst", "+2 hit points back for every kill").
perk_def(storm, wizard, 9, "Storm caller", "+2 to every lightning bolt").
perk_def(well, wizard, 3, "Deep well", "every spell once more between rests, and once now").
perk_index(might, 1). perk_index(tough, 2). perk_index(pull, 3). perk_index(bulwark, 4). perk_index(slam, 5).
perk_index(whirl, 6). perk_index(thirst, 7). perk_index(storm, 8). perk_index(well, 9).
perk_n(P, N) :- perk_def(P, _, _, _, _), aggregate_all(sum(K), perk(P, K), N).
class_ok(any).
class_ok(C) :- hclass(C).

% the sheet: a blow, the guard, the spells - now (and after the turn, below)
blow_of(L, W, Mt, D) :- hclass(C), class_blow(C, B), abil(St, _, _), modifier(St, SM), level_no(L), blade_no(W),
    between(0, 9, Mt), D is max(1, B + SM + W + Mt).
guard(G) :- hclass(C), guard_base(C, G0), perk_n(bulwark, B), G is G0 + B.
% the spellbook, as D&D has it: the spells a caster knows, each cast so many times between
% rests (more with the level, and with Deep well) - spent, it waits for a rest. The course
% holds ten (their plates and symbols: portraits/spells/); a wizard begins with two
spell_def(lightning, "Lightning", "a bolt along a straight line, four squares at most: it burns every foe on it").
spell_def(heal, "Heal", "an open hand, and the light through it: three hit points back, and two a level").
known(wizard, lightning). known(wizard, heal).
knows(Sp) :- hclass(C), known(C, Sp).
spell_act(Sp) :- spell_def(Sp, _, _).
spell_uses(lightning, L, Wl, U) :- level_no(L), between(0, 3, Wl), U is 3 + L // 3 + Wl.
spell_uses(heal, L, Wl, U) :- level_no(L), between(0, 3, Wl), U is 1 + L // 4 + Wl.
bolt_of(L, F, P) :- level_no(L), between(0, 9, F), P is 4 + L + 2 * F.
heal_of(L, H) :- level_no(L), H is 3 + 2 * L.

% ---------------------------------------------------------------- the turn
have_hero :- hero(_, _, _, _, _, _, _).
fresh :- \+ have_hero.                          % a new game: no hero yet
arriving :- hero(0, 0, _, _, _, _, _).          % just down the stairs (placed now)
entering :- fresh.
entering :- arriving.
frozen :- over(_).
pend_n(N) :- pend(N).
pend_n(0) :- \+ pend(_).
choosing :- have_hero, \+ arriving, \+ frozen, pend_n(N), N > 0.   % (a new level: a gift to choose, the game still)
playing :- have_hero, \+ arriving, \+ frozen, \+ choosing.

d(D) :- depth(D).
d(1) :- fresh.
t(T) :- turn(T).
t(0) :- fresh.
seed(S) :- game(S).

% ---------------------------------------------------------------- dice
% rnd(K, R): a 31-bit hash of the seed and the key K (xorshift and Lehmer rounds)
rnd(K, R) :- key(K), seed(S),
    A is (S mod 2147483648 * 7919 + K * 2654435) mod 2147483647 + 1,
    B is A xor ((A << 13) /\ 2147483647), C is B xor (B >> 17), E is C xor ((C << 5) /\ 2147483647),
    F is E * 48271 mod 2147483647, G is F xor (F >> 11), R is G * 48271 mod 2147483647.
key(K) :- lkey(_, _, _, K).
key(K) :- tkey(_, _, K).
key(K) :- offer_key(_, _, _, K).
% the level's rolls: per depth, tag and cell
ltag(T, I, J) :- cell(I, J), between(1, 22, T).
lkey(T, I, J, K) :- ltag(T, I, J), d(D), K is 1000000000 + D * 10000000 + T * 100000 + I * 100 + J.
lr(T, I, J, R) :- lkey(T, I, J, K), rnd(K, R).
% the turn's rolls: per turn and slot
tslot(S, 0) :- between(1, 30, S).
tkey(S, A, K) :- tslot(S, A), t(T), K is (T mod 9000) * 100000 + S * 1000 + A.
tr(S, A, R) :- tkey(S, A, K), rnd(K, R).
% the gifts offered: per level reached, how many are owed, and the gift
offer_key(L, P, I, K) :- level_no(L), L > 1, between(1, 6, P), perk_index(_, I), K is 1900000000 + L * 10000 + P * 100 + I.

% ---------------------------------------------------------------- the dungeon
% a 4 x 3 grid of cells, 15 x 13 tiles each; a room in each, of random size (6-12 by 4-8) and place
cell(I, J) :- between(0, 3, I), between(0, 2, J).
start_cell(0, 0).
% a shop beside the start room on the first level (no monsters, no treasure): Brannoc's
shop_cell(1, 0) :- d(1).
npc(brannoc, X, Y) :- shop_cell(I, J), center(I, J, X, Y).
room(I, J, X0, Y0, W, H) :- cell(I, J), lr(1, I, J, R1), lr(2, I, J, R2), lr(3, I, J, R3), lr(4, I, J, R4),
    W is R1 mod 7 + 6, H is R2 mod 5 + 4,
    X0 is I * 15 + 1 + R3 mod (14 - W), Y0 is J * 13 + 1 + R4 mod (12 - H).
center(I, J, X, Y) :- room(I, J, X0, Y0, W, H), X is X0 + W // 2, Y is Y0 + H // 2.

% corridors: the binary-tree maze over the cells (each cell joins its west or its north
% neighbour: every room is reached), and now and then a second door (a loop)
link(I, J, I1, J) :- cell(I, J), I > 0, J = 0, I1 is I - 1.
link(I, J, I, J1) :- cell(I, J), I = 0, J > 0, J1 is J - 1.
link(I, J, I1, J) :- cell(I, J), I > 0, J > 0, lr(5, I, J, R), R mod 2 =:= 0, I1 is I - 1.
link(I, J, I, J1) :- cell(I, J), I > 0, J > 0, lr(5, I, J, R), R mod 2 =:= 1, J1 is J - 1.
link(I, J, I1, J) :- cell(I, J), I > 0, J > 0, lr(6, I, J, R), R mod 5 =:= 0, I1 is I - 1.
corr(X, Y) :- link(I, J, I2, J2), center(I, J, XA, YA), center(I2, J2, XB, _),
    X0 is min(XA, XB), X1 is max(XA, XB), between(X0, X1, X), Y = YA.
corr(X, Y) :- link(I, J, I2, J2), center(I, J, _, YA), center(I2, J2, XB, YB),
    Y0 is min(YA, YB), Y1 is max(YA, YB), between(Y0, Y1, Y), X = XB.
room_tile(X, Y) :- room(_, _, X0, Y0, W, H), X1 is X0 + W - 1, Y1 is Y0 + H - 1, between(X0, X1, X), between(Y0, Y1, Y).
floor(X, Y) :- room_tile(X, Y).
floor(X, Y) :- corr(X, Y).
room_of(X, Y, I, J) :- room_tile(X, Y), room(I, J, X0, Y0, W, H), X >= X0, X - X0 < W, Y >= Y0, Y - Y0 < H.
step(DX, DY) :- between(-1, 1, DX), between(-1, 1, DY), DX * DX + DY * DY > 0.
side(0, -1, n). side(0, 1, s). side(1, 0, e). side(-1, 0, w).
door(X, Y) :- corr(X, Y), \+ room_tile(X, Y), side(DX, DY, _), A is X + DX, B is Y + DY, room_tile(A, B).
door_of(I, J, X, Y) :- door(X, Y), side(DX, DY, _), A is X + DX, B is Y + DY, room_of(A, B, I, J).
nb(A, B, X, Y) :- floor(A, B), step(DX, DY), X is A + DX, Y is B + DY, floor(X, Y).
% the eight directions in turn round the compass (for a sweep: the squares either side of a blow)
ring(0, 1, 0). ring(1, 1, 1). ring(2, 0, 1). ring(3, -1, 1). ring(4, -1, 0). ring(5, -1, -1). ring(6, 0, -1). ring(7, 1, -1).

% portals: in some rooms (not the first, the shop, nor the stairs' room), an old stone gate
% opened onto elsewhere, against the room's top wall - on the square of the top row nearest its
% middle that touches no door (a corridor comes in at a room's middle) - each sends one kind (of
% those at home at this depth), its hit points and how many it sends growing with the depth
portal_room(I, J) :- cell(I, J), \+ start_cell(I, J), \+ shop_cell(I, J), \+ stair_room(I, J), lr(19, I, J, R), R mod 3 =:= 0.
stair_room(I, J) :- stair_cell(K), I is K mod 4, J is K // 4.
near_door(X, Y) :- room_tile(X, Y), step(DX, DY), A is X + DX, B is Y + DY, door(A, B).
:- table portal_pick(_, _, min).
portal_pick(I, J, K) :- portal_room(I, J), room(I, J, X0, Y, W, _), X1 is X0 + W - 1, between(X0, X1, X), \+ near_door(X, Y),
    K is abs(2 * X - 2 * X0 - W + 1) * 100 + X.
portal_at(X, Y) :- portal_pick(I, J, K), X is K mod 100, room(I, J, _, Y, _, _).
portal_index(X, Y, P) :- portal_at(X, Y), room_of(X, Y, I, J), P is J * 4 + I.
portal_kind(X, Y, K) :- portal_at(X, Y), room_of(X, Y, I, J), lr(20, I, J, R), pcount(E), Rk is R mod E, prank(K, Rk).
pelig(Name, N) :- elig(Name, N), Name \== beetle, \+ big(Name).   % (a portal sends fighters, not beetles; no ogre fits)
pcount(E) :- aggregate_all(count, pelig(_, _), E).
prank(Name, Rk) :- pelig(Name, N), aggregate_all(count, (pelig(_, M), M < N), Rk).
portal_hp(H) :- d(D), H is 10 + 4 * D.
portal_cap(C) :- d(D), C is 2 + D.          % (then it gutters out)
seal_xp(V) :- d(D), V is 20 + 10 * D.        % (its cinders, sealed)

% the stairs: in the room farthest from the start (breadth first over the rooms)
adj(A, B, C, E) :- link(A, B, C, E).
adj(C, E, A, B) :- link(A, B, C, E).
:- table cdist(_, _, min), farthest(max), stair_cell(min).
cdist(0, 0, 0).
cdist(I, J, N) :- cdist(A, B, M), adj(A, B, I, J), N is M + 1.
farthest(N) :- cdist(_, _, N).
stair_cell(K) :- farthest(N), cdist(I, J, N), K is J * 4 + I.
stair_xy(X, Y) :- stair_cell(K), I is K mod 4, J is K // 4, center(I, J, X, Y).
stairs(X, Y) :- stair_xy(X, Y), d(D), last_depth(N), D < N.
start(X, Y) :- center(0, 0, X, Y).

% ---------------------------------------------------------------- monsters
% kind(Name, Rank, FirstDepth, LastDepth, HP, Damage, XP): a blow always lands, for Damage
% (less what the hero's guard blocks, at least 1)
kind(rat,      1, 1, 2,  6, 3,   10).
kind(kobold,   2, 1, 3, 10, 4,   25).
kind(spider,   3, 2, 4, 14, 5,   50).
kind(skeleton, 4, 3, 5, 15, 5,   60).
kind(ghoul,    5, 3, 5, 22, 6,  120).
kind(ogre,     6, 4, 5, 40, 10, 220).   % (big: it fills four squares)
kind(wraith,   7, 5, 5, 26, 7,  350).
kind(warden,   8, 9, 9, 64, 8, 2000).   % (never at random: the ember's guard)
kind(beetle,   9, 1, 4,  5, 2,   15).   % (bursts when slain: below)
% what the page calls them, and how they attack
monster(rat, "giant rat", "bites").        monster(kobold, "kobold", "stabs").
monster(spider, "cave spider", "bites").   monster(skeleton, "skeleton", "shoots").
monster(ghoul, "ghoul", "claws").          monster(ogre, "ogre", "clubs").
monster(wraith, "wraith", "touches").      monster(warden, "ember's warden", "strikes").
monster(beetle, "fire beetle", "nips").
% where each strikes from where it stands - as chess pieces move: along lines (from Min to Max
% squares off, the way clear of walls), or, the spider, a knight's leap; the ogre - big, two
% squares by two - clubs every square round its bulk, every other turn
reach(rat, 1, 1, orth).       reach(kobold, 2, 2, all).     reach(skeleton, 2, 4, diag).
reach(ghoul, 1, 1, all).      reach(wraith, 1, 3, orth).
reach(warden, 1, 2, all).     reach(beetle, 1, 1, orth).
leaper(spider).
slow(ogre).
big(ogre).                    % (two squares by two: its place is its top left square)
heavy(ogre). heavy(warden).   % (too heavy for a shield to throw)
% the squares a monster fills: its own, and an ogre's three more
fp(K, 0, 0) :- kind(K, _, _, _, _, _, _).
fp(K, DX, DY) :- big(K), between(0, 1, DX), between(0, 1, DY), DX + DY > 0.
inside(DX, DY) :- between(0, 1, DX), between(0, 1, DY).
body(Id, X, Y) :- mon(Id, K, X0, Y0, _, _), fp(K, DX, DY), X is X0 + DX, Y is Y0 + DY.
reach_words(rat, "bites the four squares beside it").
reach_words(kobold, "its spear: two squares off, in a line").
reach_words(spider, "leaps as a chess knight does").
reach_words(skeleton, "shoots along the diagonals, 2 to 4 off").
reach_words(ghoul, "claws all eight squares round it").
reach_words(ogre, "fills four squares; clubs every square round it, every other turn").
reach_words(wraith, "reaches 3 squares along a row or column").
reach_words(warden, "strikes two squares out, every way").
reach_words(beetle, "nips the four squares beside it; slain, it bursts: 3 to all round it").
dirs(orth, DX, DY) :- side(DX, DY, _).
dirs(diag, DX, DY) :- step(DX, DY), DX * DY =\= 0.
dirs(all, DX, DY) :- step(DX, DY).
jump(1, 2). jump(2, 1). jump(-1, 2). jump(-2, 1). jump(1, -2). jump(2, -1). jump(-1, -2). jump(-2, -1).

elig(Name, N) :- d(D), kind(Name, N, F, L, _, _, _), F =< D, D =< L.
ecount(E) :- aggregate_all(count, elig(_, _), E).
erank(Name, Rk) :- elig(Name, N), aggregate_all(count, (elig(_, M), M < N), Rk).
% one to three per room (more deeper down: up to five), of the kinds at home at this depth
mcount(I, J, C) :- cell(I, J), \+ start_cell(I, J), \+ shop_cell(I, J), lr(7, I, J, R), d(D), C is R mod 3 + 1 + D // 2.
spawn_slot(I, J, K) :- mcount(I, J, C), between(0, 5, K), K < C.
spawn_kind(I, J, K, Name) :- spawn_slot(I, J, K), T is 8 + K, lr(T, I, J, R), ecount(E), Rk is R mod E, erank(Name, Rk).
spawn_pos(I, J, K, X, Y) :- spawn_kind(I, J, K, N), \+ big(N), \+ lyd_room(I, J), room(I, J, X0, Y0, W, H), T is 12 + K, lr(T, I, J, R),
    X is X0 + R mod W, Y is Y0 + (R // 1024) mod H.
spawn_pos(I, J, K, X, Y) :- spawn_kind(I, J, K, N), big(N), \+ lyd_room(I, J), room(I, J, X0, Y0, W, H), T is 12 + K, lr(T, I, J, R),
    X is X0 + R mod (W - 1), Y is Y0 + (R // 1024) mod (H - 1).
spawn_sq(I, J, K, X, Y) :- spawn_kind(I, J, K, N), spawn_pos(I, J, K, X0, Y0), fp(N, DX, DY), X is X0 + DX, Y is Y0 + DY.
spawn_clash(I, J, K) :- spawn_sq(I, J, K, X, Y), spawn_sq(I, J, K2, X, Y), K2 < K.
spawn_clash(I, J, K) :- spawn_sq(I, J, K, X, Y), stair_xy(X, Y).
spawn_clash(I, J, K) :- spawn_sq(I, J, K, X, Y), boss_at(X, Y).
spawn_clash(I, J, K) :- spawn_sq(I, J, K, X, Y), portal_at(X, Y).
spawn_clash(I, J, K) :- spawn_sq(I, J, K, X, Y), lyd_home(X, Y).
boss_at(X1, Y) :- d(D), last_depth(D), stair_xy(X, Y), X1 is X + 1.
spawn(Id, Name, X, Y, HP) :- spawn_kind(I, J, K, Name), spawn_pos(I, J, K, X, Y), \+ spawn_clash(I, J, K),
    d(D), Id is D * 100 + (J * 4 + I) * 6 + K, kind(Name, _, _, _, HP, _, _).
spawn(599, warden, X, Y, HP) :- boss_at(X, Y), kind(warden, _, _, _, HP, _, _).

% ---------------------------------------------------------------- treasure
% a potion, gold (scarce, and little of it) or (from the second level) a finer blade in some
% rooms; the ember on the fifth
item_roll(I, J, R) :- cell(I, J), \+ start_cell(I, J), \+ shop_cell(I, J), lr(16, I, J, R).
item_kind(I, J, potion) :- item_roll(I, J, R), R mod 8 < 2.
item_kind(I, J, gold) :- item_roll(I, J, R), M is R mod 8, M >= 2, M < 4.
item_kind(I, J, blade) :- item_roll(I, J, R), R mod 8 =:= 5, d(D), D >= 2.
item_amt(I, J, gold, A) :- item_kind(I, J, gold), lr(18, I, J, R), d(D), A is R mod 8 + 3 + 2 * D.
item_amt(I, J, blade, 1) :- item_kind(I, J, blade).                % (+1 to every blow)
item_amt(I, J, potion, 1) :- item_kind(I, J, potion).
item_kind(I, J, F) :- item_roll(I, J, R), M is R mod 8, M >= 4, M =\= 5, lr(21, I, J, R2), O is R2 mod 10 + 1, food_def(F, _, _, O).   % (food: three rooms in eight)
item_amt(I, J, F, A) :- item_kind(I, J, F), food_def(F, _, _, _), lr(22, I, J, R), A is 1 + R mod 2.
item(Id, K, X, Y, A) :- item_kind(I, J, K), item_amt(I, J, K, A), room(I, J, X0, Y0, W, H), lr(17, I, J, R),
    X is X0 + R mod W, Y is Y0 + (R // 1024) mod H, \+ stair_xy(X, Y), \+ portal_at(X, Y), Id is J * 4 + I.
item(99, ember, X, Y, 1) :- d(D), last_depth(D), stair_xy(X, Y).

% ---------------------------------------------------------------- the hero
% abilities: 4d6, the lowest die dropped (rolled once, on the first turn)
ab_die(A, K, V) :- between(0, 2, A), between(0, 3, K), S is 13 + A * 4 + K, tr(S, 0, R), V is R mod 6 + 1.
ab_score(A, Sc) :- ab_die(A, 0, V0), ab_die(A, 1, V1), ab_die(A, 2, V2), ab_die(A, 3, V3),
    Sc is V0 + V1 + V2 + V3 - min(min(V0, V1), min(V2, V3)).
% the three rolls, best first, placed where the class needs them: a knight's strength, a
% wizard's quick hands, a barbarian's endurance first
ranked(Hi, Mid, Lo) :- ab_score(0, A), ab_score(1, B), ab_score(2, C),
    Hi is max(A, max(B, C)), Lo is min(A, min(B, C)), Mid is A + B + C - Hi - Lo.
rolled(St, Dx, Cn) :- hclass(knight), ranked(St, Cn, Dx).
rolled(St, Dx, Cn) :- hclass(wizard), ranked(Dx, Cn, St).
rolled(St, Dx, Cn) :- hclass(barbarian), ranked(Cn, St, Dx).
mods(SM, DM, CM) :- abil(St, Dx, Cn), modifier(St, SM), modifier(Dx, DM), modifier(Cn, CM).
lvl(L) :- hero(_, _, _, _, L, _, _).
hpos(X, Y) :- hero(X, Y, _, _, _, _, _), \+ arriving.
hero_blow(D) :- lvl(L), pack(_, W), perk_n(might, Mt), blow_of(L, W, Mt, D0), rage_bonus(RB), D is D0 + RB.

% what a place sees: its room, and the tiles within two steps
viewer(X, Y) :- hpos(X, Y).
viewer(X, Y) :- hpos1(X, Y).
vis(HX, HY, X, Y) :- viewer(HX, HY), room_of(HX, HY, I, J), room_of(X, Y, I, J).
vis(HX, HY, X, Y) :- viewer(HX, HY), floor(X, Y), max(abs(X - HX), abs(Y - HY)) =< 2.

% ---------------------------------------------------------------- the hero's action
% act(move, DX, DY) (into a monster: a blow), act(rest, 0, 0), act(lightning, 0, 0), act(heal, 0, 0),
% act(quaff, 0, 0), act(descend, 0, 0), act(wait, 0, 0); a gift chosen: act(pick, 1..3, 0); and each
% hero's own moves (below): act(block, DX, DY), act(bash, DX, DY) the knight's; act(zap, DX, DY) the
% wizard's; act(leap, DX, DY), act(whirl, 0, 0) the barbarian's
target(TX, TY) :- playing, act(move, DX, DY), hpos(X, Y), TX is X + DX, TY is Y + DY.
melee(Id) :- target(X, Y), body(Id, X, Y).
portal_on(X, Y) :- portal(X, Y, H, _), H > 0.   % (a portal open at the start of the turn)
strikes_portal(X, Y) :- target(X, Y), portal_on(X, Y).   % (walking into one: a blow on it)
swing :- melee(_).
swing :- strikes_portal(_, _).
blow_dir(DX, DY) :- swing, act(move, DX, DY).
occupied(X, Y) :- body(_, X, Y).
occupied(X, Y) :- npc(_, X, Y).
occupied(X, Y) :- portal_on(X, Y).
in_way(N) :- target(X, Y), npc(N, X, Y), \+ l_swap.   % (walking into someone: they are in the way - T talks, on the page)
% no one blocks the hero's way. One who can move gives way: walked into, they change places with
% the hero, whatever they are doing (Lydia: l_swap). One who cannot (Brannoc, behind his counter)
% stands only where no way through is blocked: inside a room (a room is at least 6 by 4: there is
% always a way round), off the doors, the squares beside a door, and the stairs - npc_blocking/1
% names one who does not (none: tests/test_vaults_lydia.py checks it, and that the floor stays
% joined without such squares, over many seeds)
gives_way(lydia).
fixed_npc(N) :- npc(N, _, _), \+ gives_way(N).
npc_clear(N) :- npc(N, X, Y), room_tile(X, Y), \+ near_door(X, Y), \+ stairs(X, Y).
npc_blocking(N) :- fixed_npc(N), \+ npc_clear(N).
walk(X, Y) :- target(X, Y), floor(X, Y), \+ occupied(X, Y).
walk(X, Y) :- l_swap, target(X, Y).   % (into Lydia, at your side: you change places)
bumped :- target(X, Y), \+ floor(X, Y).

% a blow: on the square walked into - and, the barbarian's axe, the squares either side of it
% round her (all eight, her whirlwind)
blow_sq(X, Y) :- swing, target(X, Y).
blow_sq(X, Y) :- hclass(barbarian), blow_dir(DX, DY), ring(I, DX, DY), J is (I + 1) mod 8, ring(J, FX, FY),
    hpos(HX, HY), X is HX + FX, Y is HY + FY.
blow_sq(X, Y) :- hclass(barbarian), blow_dir(DX, DY), ring(I, DX, DY), J is (I + 7) mod 8, ring(J, FX, FY),
    hpos(HX, HY), X is HX + FX, Y is HY + FY.
blow_sq(X, Y) :- whirling, step(FX, FY), hpos(HX, HY), X is HX + FX, Y is HY + FY.
blow_on(Id, D) :- blow_sq(X, Y), body(Id, X, Y), hero_blow(D).

% ---------------------------------------------------------------- each hero's own moves
% (F and G on the page; a move that is not the hero's does nothing, and the turn passes)
feat_act(knight, block). feat_act(knight, bash). feat_act(wizard, zap). feat_act(barbarian, leap). feat_act(barbarian, whirl).
doing(A, DX, DY) :- playing, act(A, DX, DY), hclass(C), feat_act(C, A).
% the knight's shield raised to one side (act(block, DX, DY)): he stands; a blow from that side
% - the square that way or either beside it, round him - is stopped, all but 1; from any other, it lands
blocking(DX, DY) :- doing(block, DX, DY), step(DX, DY).
arc(0). arc(1). arc(7).
covers(SX, SY) :- blocking(DX, DY), ring(I, DX, DY), ring(J, SX, SY), M is (J - I + 8) mod 8, arc(M).
% the knight's shield driven into the square beside him (act(bash, DX, DY)): little hurt; a
% small foe it leaves standing is thrown a square on - onto open floor; into a wall (slammed)
% or another (crashed: both hurt), and either way it loses its turn. An ogre or the warden only
% takes the hurt
bash_dmg(2).
bashing(DX, DY) :- doing(bash, DX, DY), step(DX, DY).
bash_sq(X, Y) :- bashing(DX, DY), hpos(HX, HY), X is HX + DX, Y is HY + DY.
bash_on(Id) :- bash_sq(X, Y), body(Id, X, Y).
bash(Id, PX, PY) :- bash_on(Id), mon(Id, K, X, Y, HP, _), \+ heavy(K), bash_dmg(D), HP > D, bashing(DX, DY),
    PX is X + DX, PY is Y + DY.
thrown(Id, PX, PY) :- bash(Id, PX, PY), floor(PX, PY), \+ occupied(PX, PY).
slammed(Id) :- bash(Id, PX, PY), \+ floor(PX, PY).
slammed(Id) :- bash(Id, PX, PY), portal_on(PX, PY).
crashed(Id, Id2) :- bash(Id, PX, PY), body(Id2, PX, PY).
% the wizard's staff (act(zap, DX, DY)): a small bolt along the line that way, two squares at
% most, the way clear: it strikes the first monster (or portal) on it - no spell spent, less
% than a fighter's blow (3, his quickness and half his level more) - and a small foe it leaves
% standing is knocked a square back, as the knight's shield throws one (into a wall or another:
% more hurt, and it loses its turn)
bash(Id, PX, PY) :- zap_on(Id, P), mon(Id, K, X, Y, HP, _), \+ heavy(K), HP > P, zapping(DX, DY),
    PX is X + DX, PY is Y + DY.
push_dir(DX, DY) :- bashing(DX, DY).   % (which way a foe is flung: for the page)
push_dir(DX, DY) :- zapping(DX, DY).
zap_power(P) :- lvl(L), mods(_, DM, _), P is max(3, 3 + DM + L // 2).
zapping(DX, DY) :- doing(zap, DX, DY), step(DX, DY).
zsq(S, X, Y) :- zapping(DX, DY), between(1, 2, S), hpos(HX, HY), X is HX + DX * S, Y is HY + DY * S.
zray1 :- zsq(1, X, Y), floor(X, Y).
zstop1 :- zray1, zsq(1, X, Y), body(_, X, Y).
zstop1 :- zray1, zsq(1, X, Y), portal_on(X, Y).
zray2 :- zray1, \+ zstop1, zsq(2, X, Y), floor(X, Y).
zstop2 :- zray2, zsq(2, X, Y), body(_, X, Y).
zstop2 :- zray2, zsq(2, X, Y), portal_on(X, Y).
zap_at(X, Y) :- zstop1, zsq(1, X, Y).
zap_at(X, Y) :- zstop2, zsq(2, X, Y).
zap_on(Id, P) :- zap_at(X, Y), body(Id, X, Y), zap_power(P).
zap_end(X, Y) :- zap_at(X, Y).                                             % (where the bolt ends: for the page)
zap_end(X, Y) :- zapping(_, _), \+ zap_at(_, _), zray2, zsq(2, X, Y).
zap_end(X, Y) :- zapping(_, _), \+ zray2, zray1, zsq(1, X, Y).
zap_end(X, Y) :- zapping(_, _), \+ zray1, hpos(X, Y).
% the barbarian's leap (act(leap, DX, DY)): over the square that way (anything but a wall) onto
% the free square beyond; then she must catch her breath - five turns before the next
leap_cool(5).
feat_name(leap). feat_name(fury).
feat_n(F, N) :- feat(F, N).
feat_n(F, 0) :- feat_name(F), \+ feat(F, _).
leap_ready :- feat_n(leap, 0).
leaping(DX, DY) :- doing(leap, DX, DY), step(DX, DY), leap_ready.
leapt(X, Y) :- leaping(DX, DY), hpos(HX, HY), MX is HX + DX, MY is HY + DY, floor(MX, MY),
    X is HX + 2 * DX, Y is HY + 2 * DY, floor(X, Y), \+ occupied(X, Y).
% her whirlwind (act(whirl, 0, 0)): the axe round all eight squares - once her kills have charged
% it (two since the last; Fury: one), and then it must charge again
fury_need(N) :- perk_n(whirl, P), N is 2 - P.
whirling :- doing(whirl, _, _), hclass(barbarian), feat_n(fury, F), fury_need(N), F >= N.
slam_hurt(B) :- perk_n(slam, N), B is 2 + 2 * N.
staggered(Id) :- slammed(Id).
staggered(Id) :- thrown(Id, _, _), bashing(_, _).   % (flung by the shield: its blow that turn is lost; knocked back by
                                                    % the wizard's bolt, it keeps its turn, from where it lands)
staggered(Id) :- crashed(Id, _).
staggered(Id2) :- crashed(_, Id2).

% casting, a use of the spell spent (none left: nothing happens). Lightning: a bolt along the
% straight line (row, column or diagonal) to the nearest monster (or portal) on one, the way
% clear, four squares at most, burning every monster on that line - a portal's stone drinks
% half of it; none on a line, it fizzles and the use is kept. Heal: hit points back
can_cast(Sp) :- charge(Sp, N), N > 0.
casting(Sp) :- playing, act(Sp, _, _), spell_act(Sp), can_cast(Sp).
ray(DX, DY, 1) :- casting(lightning), hpos(HX, HY), step(DX, DY), X is HX + DX, Y is HY + DY, floor(X, Y).
ray(DX, DY, S1) :- ray(DX, DY, S), S < 4, S1 is S + 1, hpos(HX, HY), X is HX + DX * S1, Y is HY + DY * S1, floor(X, Y).
:- table bolt_pick(min).
bolt_pick(K) :- ray(DX, DY, S), hpos(HX, HY), X is HX + DX * S, Y is HY + DY * S, body(_, X, Y), ring(I, DX, DY),
    K is S * 10 + I.
bolt_pick(K) :- ray(DX, DY, S), hpos(HX, HY), X is HX + DX * S, Y is HY + DY * S, portal_on(X, Y), ring(I, DX, DY),
    K is S * 10 + I.
bolt_dir(DX, DY) :- bolt_pick(K), I is K mod 10, ring(I, DX, DY).
bolt_sq(X, Y) :- bolt_dir(DX, DY), ray(DX, DY, S), hpos(HX, HY), X is HX + DX * S, Y is HY + DY * S.
bolt_power(P) :- lvl(L), perk_n(storm, F), bolt_of(L, F, P).
bolt_on(Id, P) :- bolt_sq(X, Y), body(Id, X, Y), bolt_power(P).
fizzle :- casting(lightning), \+ bolt_dir(_, _).
spell_used(heal) :- casting(heal).
spell_used(lightning) :- bolt_dir(_, _).

% what the monsters suffer: each blow, slam, crash and bolt (tagged: two of one size still add)
hurt(Id, blow, D) :- blow_on(Id, D).
hurt(Id, bash, D) :- bash_on(Id), bash_dmg(D).
hurt(Id, zap, P) :- zap_on(Id, P).
hurt(Id, slam, B) :- slammed(Id), slam_hurt(B).
hurt(Id, crash, B) :- crashed(Id, _), slam_hurt(B).
hurt(Id2, crashed, B) :- crashed(_, Id2), slam_hurt(B).
hurt(Id, bolt, P) :- bolt_on(Id, P).
hurt(Id, lcut, D) :- l_cut_id(Id), lyd_cut(D).     % (and Lydia's: her sword, her shuriken - below)
hurt(Id, lstar, D) :- l_throw(Id, _, _, _), lyd_star(D).
damaged(Id) :- hurt(Id, _, _).
% and a portal: blows and bolts on it; sealed when they reach its hit points
portal_hurt(X, Y, blow, D) :- blow_sq(X, Y), portal_on(X, Y), hero_blow(D).
portal_hurt(X, Y, bolt, P) :- bolt_sq(X, Y), portal_on(X, Y), bolt_power(P0), P is P0 // 2.
portal_hurt(X, Y, bash, D) :- bash_sq(X, Y), portal_on(X, Y), bash_dmg(D).
portal_hurt(X, Y, zap, P) :- zap_at(X, Y), portal_on(X, Y), zap_power(P).
portal_dmg(X, Y, D) :- portal_on(X, Y), aggregate_all(sum(V), portal_hurt(X, Y, _, V), D).
sealed(X, Y) :- portal(X, Y, H, _), portal_dmg(X, Y, D), D >= H.
% (the hero's own: what fells a monster before the others strike)
hero_total(Id, D) :- damaged(Id), aggregate_all(sum(X), hurt(Id, _, X), D).
fallen(Id) :- mon(Id, _, _, _, HP, _), hero_total(Id, D), D >= HP.
% and what the monsters do to each other: a line's blow taken by one in the way (cover, below),
% a fire beetle's burst - slain, it bursts, 3 to everything round it, and a beetle beside a burst
% bursts too
all_hurt(Id, T, D) :- hurt(Id, T, D).
all_hurt(V, shot(Id), D) :- shot(V, Id, D).
all_hurt(V, counter, D) :- countered(V, D).   % (Lydia's cut back, from her guard: below)
all_hurt(V, burst(B), 3) :- burst(B), at_end(B, BX, BY), end_sq(V, X, Y), V \== B, max(abs(X - BX), abs(Y - BY)) =< 1.
struck_by(Id) :- all_hurt(Id, _, _).
total_hurt(Id, D) :- struck_by(Id), aggregate_all(sum(X), all_hurt(Id, _, X), D).
direct_hurt(Id, D) :- mon(Id, _, _, _, _, _), aggregate_all(sum(X), hurt(Id, _, X), A), aggregate_all(sum(Y), shot(Id, _, Y), B),
    D is A + B.
at_end(Id, X, Y) :- thrown(Id, X, Y).
at_end(Id, X, Y) :- mon(Id, _, X, Y, _, _), \+ thrown(Id, _, _).
end_sq(Id, X, Y) :- thrown(Id, X, Y).                          % (every square it fills, at the end)
end_sq(Id, X, Y) :- body(Id, X, Y), \+ thrown(Id, _, _).
burst(B) :- mon(B, beetle, _, _, HP, _), direct_hurt(B, D), D >= HP.
burst(B2) :- burst(B), at_end(B, BX, BY), mon(B2, beetle, _, _, _, _), at_end(B2, X, Y), B2 \== B, max(abs(X - BX), abs(Y - BY)) =< 1.
mhp(Id, H) :- mon(Id, _, _, _, HP, _), total_hurt(Id, D), H is HP - D.
mhp(Id, HP) :- mon(Id, _, _, _, HP, _), \+ struck_by(Id).
slain(Id) :- mhp(Id, H), H =< 0.
slain(Id) :- burst(Id).
alive(Id) :- mhp(Id, H), H > 0, \+ burst(Id).
kills(N) :- aggregate_all(count, slain(_), N).
own_kills(N) :- aggregate_all(count, (slain(Id), \+ summoned(Id)), N).   % (what came through a portal charges nothing)

% food and rest: each food so many supplies; a rest eats supplies - a small one (a quarter of
% the hit points back), a partial one (half of them, and half of each spell's uses) or a full
% one (everything) - and only with no monster near (in sight, or within six squares) and no
% portal open in the room. act(rest, Kind, 0): the food chosen for it, as little to spare as can be, till its
% cost is met; act(rest, Kind, 1): the food the page gives, eat(Food, N)
food_def(waterskin, "Waterskin", 1, 1).      food_def(wineskin, "Wineskin", 1, 2).
food_def(stale_bread, "Stale bread", 2, 3).  food_def(hardtack, "Hardtack", 2, 4).
food_def(coarse_cheese, "Coarse cheese", 2, 5).  food_def(sausage, "Sausage", 3, 6).
food_def(salted_fish, "Salted fish", 3, 7).  food_def(dried_meat, "Dried meat", 3, 8).
food_def(roast_game, "Roast game", 4, 9).    food_def(iron_rations, "Iron rations", 6, 10).
start_food(hardtack, 2). start_food(waterskin, 1). start_food(dried_meat, 1).   % (8 supplies: one full rest)
rest_def(1, small, "Small rest", 2).
rest_def(2, partial, "Partial rest", 4).
rest_def(3, full, "Full rest", 7).
food_value(F, V) :- food(F, N), food_def(F, _, U, _), V is N * U.
supplies(S) :- aggregate_all(sum(V), food_value(_, V), S).
rest_threat(Id) :- mon(Id, _, X, Y, H, _), H > 0, hpos(HX, HY), max(abs(X - HX), abs(Y - HY)) =< 6.
rest_threat(Id) :- mon(Id, _, X, Y, H, _), H > 0, hpos(HX, HY), vis(HX, HY, X, Y).
rest_portal :- portal_on(X, Y), hpos(HX, HY), room_of(HX, HY, I, J), room_of(X, Y, I, J).
too_near :- rest_threat(_).
too_near :- rest_portal.
rest_asked(K, M) :- playing, act(rest, K, M), rest_def(K, _, _, _).
% the meal set out for a rest (auto): of every meal the food allows that pays for it, the one with
% the fewest supplies to spare - then the fewest of the richer foods (the rations kept for
% later). Foods of one worth are alike in this: of those, the first in the course's order is
% eaten first. Worked out by the worth (1, 2, 3, 4, 6 supplies a portion): how many of each,
% every way that pays (a rest costs at most 7, so no meal need spare more than 5), the best by
% a min-tabled key - spare supplies first, then the counts of the richer foods
% (two alike: for the rest asked now, from the food now; and for the page, from the food after the turn)
worth(V) :- food_def(_, _, V, _).
key_shift(1, 1, 16). key_shift(2, 16, 8). key_shift(3, 128, 8). key_shift(4, 1024, 4). key_shift(6, 4096, 4).
held_worth(V, A) :- rest_asked(_, 0), worth(V), aggregate_all(sum(N), (food(F, N), food_def(F, _, V, _)), A).
meal_try(K, N1, N2, N3, N4, N6, T) :- rest_asked(_, 0), rest_def(K, _, _, C), Mx is C + 5,
    held_worth(1, A1), M1 is min(A1, Mx), between(0, M1, N1),
    held_worth(2, A2), M2 is min(A2, Mx // 2), between(0, M2, N2),
    held_worth(3, A3), M3 is min(A3, Mx // 3), between(0, M3, N3),
    held_worth(4, A4), M4 is min(A4, Mx // 4), between(0, M4, N4),
    held_worth(6, A6), M6 is min(A6, Mx // 6), between(0, M6, N6),
    T is N1 + 2 * N2 + 3 * N3 + 4 * N4 + 6 * N6, T >= C, T =< Mx.
:- table meal_key(_, min).
meal_key(K, Key) :- meal_try(K, N1, N2, N3, N4, N6, T), Key is T * 16384 + N6 * 4096 + N4 * 1024 + N3 * 128 + N2 * 16 + N1.
meal_worth(K, V, N) :- meal_key(K, Key), key_shift(V, D, M), N is (Key // D) mod M.
before_worth(F, B) :- food(F, _), food_def(F, _, V, O), aggregate_all(sum(N2), (food(F2, N2), food_def(F2, _, V, O2), O2 < O), B).
meal_of(K, F, N) :- meal_worth(K, V, M), M > 0, food(F, H), food_def(F, _, V, _), before_worth(F, B),
    N is min(H, max(0, M - B)), N > 0.
held_worth1(V, A) :- seed(_), worth(V), aggregate_all(sum(N), (food1(F, N), food_def(F, _, V, _)), A).
meal_try1(K, N1, N2, N3, N4, N6, T) :- seed(_), rest_def(K, _, _, C), Mx is C + 5,
    held_worth1(1, A1), M1 is min(A1, Mx), between(0, M1, N1),
    held_worth1(2, A2), M2 is min(A2, Mx // 2), between(0, M2, N2),
    held_worth1(3, A3), M3 is min(A3, Mx // 3), between(0, M3, N3),
    held_worth1(4, A4), M4 is min(A4, Mx // 4), between(0, M4, N4),
    held_worth1(6, A6), M6 is min(A6, Mx // 6), between(0, M6, N6),
    T is N1 + 2 * N2 + 3 * N3 + 4 * N4 + 6 * N6, T >= C, T =< Mx.
:- table meal_key1(_, min).
meal_key1(K, Key) :- meal_try1(K, N1, N2, N3, N4, N6, T), Key is T * 16384 + N6 * 4096 + N4 * 1024 + N3 * 128 + N2 * 16 + N1.
meal_worth1(K, V, N) :- meal_key1(K, Key), key_shift(V, D, M), N is (Key // D) mod M.
before_worth1(F, B) :- food1(F, _), food_def(F, _, V, O), aggregate_all(sum(N2), (food1(F2, N2), food_def(F2, _, V, O2), O2 < O), B).
meal_of1(K, F, N) :- meal_worth1(K, V, M), M > 0, food1(F, H), food_def(F, _, V, _), before_worth1(F, B),
    N is min(H, max(0, M - B)), N > 0.
eaten(F, N) :- rest_asked(K, 0), meal_of(K, F, N).
eaten(F, N) :- rest_asked(_, 1), eat(F, N0), food(F, H), N is min(N0, H), N > 0.
eaten_value(F, V) :- eaten(F, N), food_def(F, _, U, _), V is N * U.
meal(S) :- aggregate_all(sum(V), eaten_value(_, V), S).
camping(K) :- rest_asked(K, _), \+ too_near, rest_def(K, _, _, C), meal(S), S >= C.
hungry(K) :- rest_asked(K, _), \+ too_near, rest_def(K, _, _, C), meal(S), S < C.
camped :- camping(_).
rest_heal(H) :- camping(1), hero(_, _, _, Mx, _, _, _), H is max(1, Mx // 4).
rest_heal(H) :- camping(2), hero(_, _, _, Mx, _, _, _), H is max(1, (Mx + 1) // 2).
rest_heal(H) :- camping(3), hero(_, _, HP, Mx, _, _, _), H is max(0, Mx - HP).
healing(H) :- casting(heal), lvl(L), heal_of(L, H).
quaffing :- playing, act(quaff, _, _), pack(P, _), P > 0.
quaff_heal(8) :- quaffing.
thirst_heal(H) :- hclass(barbarian), perk_n(thirst, N), N > 0, own_kills(K), K > 0, H is 2 * N * K.
heal(rest, H) :- rest_heal(H).
heal(spell, H) :- healing(H).
heal(quaff, H) :- quaff_heal(H).
heal(thirst, H) :- thirst_heal(H).
heal_total(H) :- aggregate_all(sum(X), heal(_, X), H).

% down the stairs (from where the hero stands)
descending :- playing, act(descend, _, _), hpos(X, Y), stairs(X, Y).

% where the hero is after the move
moved :- walk(_, _).
moved :- leapt(_, _).
hpos1(X, Y) :- walk(X, Y), \+ descending.
hpos1(X, Y) :- leapt(X, Y), \+ descending.
hpos1(X, Y) :- hpos(X, Y), \+ moved, \+ descending.
hpos1(X, Y) :- entering, start(X, Y).
picked(Id, K, A) :- playing, \+ descending, hpos1(X, Y), item(Id, K, X, Y, A), \+ taken(Id), \+ guarded(K).
% (the ember is not lifted while its warden stands)
guarded(ember) :- mon(Id, warden, _, _, H, _), H > 0, \+ slain(Id).
lit(X, Y) :- hpos1(HX, HY), vis(HX, HY, X, Y).

% ---------------------------------------------------------------- the monsters' turn
% awake: once it saw the hero (or was hurt). A monster awake since the turn before, not
% staggered (and, an ogre, not resting this turn), strikes if the hero ends the move on a square it reaches from
% where it stood - else it steps: to a free square from which it would reach the hero, if
% there is one beside it no farther off, else nearer along the flow field (distance to the hero, at most 24
% steps); two wanting one square: the lower id has it
awake_now(Id) :- playing, \+ descending, mon(Id, _, _, _, _, 1), \+ fallen(Id).
awake_now(Id) :- playing, \+ descending, damaged(Id), \+ fallen(Id).
awake_now(Id) :- playing, \+ descending, body(Id, X, Y), \+ fallen(Id), hpos1(HX, HY), vis(HX, HY, X, Y).
resting(Id, T) :- mon(Id, K, _, _, _, _), slow(K), t(T), (T + Id) mod 2 =:= 1.
acting(Id) :- awake_now(Id), mon(Id, _, _, _, _, 1), \+ staggered(Id), \+ resting(Id, _).   % (one just woken: only notices you)

% where a kind reaches from a square (worked out only where it matters: round each monster,
% and where a newcomer steps out of a portal)
sq(K, X, Y) :- mon(_, K, X0, Y0, _, _), between(-1, 1, DX), between(-1, 1, DY), X is X0 + DX, Y is Y0 + DY, floor(X, Y).
sq(K, X, Y) :- newcomer(_, K, X, Y).
line(K, X0, Y0, DX, DY, 1) :- sq(K, X0, Y0), reach(K, _, _, Ds), dirs(Ds, DX, DY), X is X0 + DX, Y is Y0 + DY, floor(X, Y).
line(K, X0, Y0, DX, DY, S1) :- line(K, X0, Y0, DX, DY, S), reach(K, _, Mx, _), S < Mx, S1 is S + 1,
    X is X0 + DX * S1, Y is Y0 + DY * S1, floor(X, Y).
strikes(K, X0, Y0, X, Y) :- line(K, X0, Y0, DX, DY, S), reach(K, Mn, _, _), S >= Mn, X is X0 + DX * S, Y is Y0 + DY * S.
strikes(K, X0, Y0, X, Y) :- sq(K, X0, Y0), leaper(K), jump(DX, DY), X is X0 + DX, Y is Y0 + DY, floor(X, Y).
strikes(K, X0, Y0, X, Y) :- big(K), sq(K, X0, Y0), between(-1, 2, DX), between(-1, 2, DY), \+ inside(DX, DY),
    X is X0 + DX, Y is Y0 + DY, floor(X, Y).

% cover: a blow along a line stops at the first creature in the way - a monster standing between
% the striker and the hero (where it stood, or was thrown; not felled by the hero) takes it
% instead, the whole of it. (The marks on the map stop there too.)
blocker(X, Y, V) :- end_sq(V, X, Y), \+ fallen(V).
aim(Id, DX, DY, S) :- acting(Id), mon(Id, K, X, Y, _, _), hpos1(HX, HY), line(K, X, Y, DX, DY, S), reach(K, Mn, _, _), S >= Mn,
    HX =:= X + DX * S, HY =:= Y + DY * S.
:- table cover_s(_, min).
cover_s(Id, S2) :- aim(Id, DX, DY, S), mon(Id, _, X, Y, _, _), S1 is S - 1, between(1, S1, S2), A is X + DX * S2, B is Y + DY * S2,
    blocker(A, B, V), V \== Id.
shot(V, Id, Dm) :- cover_s(Id, S2), aim(Id, DX, DY, _), mon(Id, K, X, Y, _, _), A is X + DX * S2, B is Y + DY * S2,
    blocker(A, B, V), V \== Id, kind(K, _, _, _, _, Dm, _).
strikes_hero(Id) :- acting(Id), mon(Id, K, X, Y, _, _), \+ thrown(Id, _, _), hpos1(HX, HY), strikes(K, X, Y, HX, HY), \+ cover_s(Id, _).
strikes_hero(Id) :- acting(Id), thrown(Id, X, Y), mon(Id, K, _, _, _, _), hpos1(HX, HY), strikes(K, X, Y, HX, HY).   % (flung: from where it lands)
% what the hero feels of each blow: the guard blocks some (at least 1 gets through)
% (the knight's raised shield: a blow from the side it covers is stopped - whence it comes, as
% seen from the hero: the striker's square, or the nearest of an ogre's)
from_dir(Id, SX, SY) :- strikes_hero(Id), mon(Id, K, X, Y, _, _), \+ big(K), hpos1(HX, HY), SX is sign(X - HX), SY is sign(Y - HY),
    SX * SX + SY * SY > 0.
from_dir(Id, SX, SY) :- strikes_hero(Id), mon(Id, K, _, _, _, _), big(K), body(Id, X, Y), hpos1(HX, HY),
    max(abs(X - HX), abs(Y - HY)) =:= 1, SX is X - HX, SY is Y - HY.
shielded(Id) :- from_dir(Id, SX, SY), covers(SX, SY).
felt(Id, D) :- strikes_hero(Id), \+ shielded(Id), mon(Id, K, _, _, _, _), kind(K, _, _, _, _, Dm, _), guard(G), D is max(1, Dm - G).
blast(B, 3) :- burst(B), at_end(B, BX, BY), hpos1(HX, HY), max(abs(HX - BX), abs(HY - BY)) =< 1.   % (a burst beside the hero: no guard)
hero_hit(felt(Id), D) :- felt(Id, D).
hero_hit(blast(B), D) :- blast(B, D).
hero_hit(chip(Id), 1) :- shielded(Id).   % (a blow on the raised shield: 1 gets through - no fortress lasts for ever)
dmg_taken(D) :- aggregate_all(sum(X), hero_hit(_, X), D).

:- table hd(_, _, min), mbest(_, min), claim(_, _, min).
hd(X, Y, 0) :- playing, \+ descending, hpos1(X, Y).
hd(X, Y, N) :- hd(A, B, M), M < 24, nb(A, B, X, Y), N is M + 1.
mover(Id) :- acting(Id), \+ thrown(Id, _, _), \+ strikes_hero(Id), \+ strikes_lyd(Id).
occ_id(Id, X, Y) :- alive(Id), body(Id, X, Y), \+ thrown(Id, _, _).
occ_id(Id, X, Y) :- thrown(Id, X, Y).
occ_now(X, Y) :- occ_id(_, X, Y).
occ_now(X, Y) :- npc(_, X, Y).
occ_now(X, Y) :- newcomer(_, _, X, Y).
occ_now(X, Y) :- portal_on(X, Y).
occ_now(X, Y) :- lpos1(X, Y).
% (an ogre steps first: its new place, top left square, where all four squares are free of all but
% itself - two ogres wanting one square: the lower id has it - and the others keep off them)
:- table bbest(_, min).
bcand(Id, A, B) :- mover(Id), mon(Id, K, X, Y, _, _), big(K), step(DX, DY), A is X + DX, B is Y + DY, floor(A, B).
bsq(Id, A, B, X, Y) :- bcand(Id, A, B), mon(Id, K, _, _, _, _), fp(K, DX, DY), X is A + DX, Y is B + DY.
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), \+ floor(X, Y).
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), hpos1(X, Y).
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), occ_id(V, X, Y), V \== Id.
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), npc(_, X, Y).
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), lpos1(X, Y).
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), newcomer(_, _, X, Y).
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), portal_on(X, Y).
bok(Id, A, B) :- bcand(Id, A, B), \+ bfoul(Id, A, B).
bbest(Id, K) :- bok(Id, A, B), mon(Id, Kd, X, Y, _, _), hd(X, Y, N0), hd(A, B, N), N =< N0, hpos1(HX, HY),
    strikes(Kd, A, B, HX, HY), K is N * 100000 + A * 100 + B.
bbest(Id, K) :- bok(Id, A, B), mon(Id, Kd, X, Y, _, _), hd(X, Y, N0), hd(A, B, N), N < N0, hpos1(HX, HY),
    \+ strikes(Kd, A, B, HX, HY), K is 10000000 + N * 100000 + A * 100 + B.
bwant(Id, A, B) :- bbest(Id, K), A is (K mod 100000) // 100, B is K mod 100.
bwant_sq(Id, X, Y) :- bwant(Id, A, B), mon(Id, K, _, _, _, _), fp(K, DX, DY), X is A + DX, Y is B + DY.
bclash(Id) :- bwant_sq(Id, X, Y), bwant_sq(Id2, X, Y), Id2 < Id.
bgo(Id, A, B) :- bwant(Id, A, B), \+ bclash(Id).
big_dest(X, Y) :- bgo(Id, _, _), bwant_sq(Id, X, Y).
open_sq(A, B) :- floor(A, B), \+ occ_now(A, B), \+ hpos1(A, B), \+ big_dest(A, B).
mbest(Id, K) :- mover(Id), \+ l_chase(Id), mon(Id, Kd, X, Y, _, _), \+ big(Kd), hd(X, Y, N0), nb(X, Y, A, B), open_sq(A, B), hpos1(HX, HY),
    strikes(Kd, A, B, HX, HY), hd(A, B, N), N =< N0, K is N * 100000 + A * 100 + B.
% (a spear, a bow, a spider's leap: caught too close, it backs off to a square it strikes from -
% every other turn: on the others it can be caught)
ranged(K) :- reach(K, Mn, _, _), Mn >= 2.
ranged(K) :- leaper(K).
mbest(Id, K) :- mover(Id), \+ l_chase(Id), mon(Id, Kd, X, Y, _, _), ranged(Kd), t(T), (T + Id) mod 2 =:= 0, nb(X, Y, A, B), open_sq(A, B), hpos1(HX, HY),
    strikes(Kd, A, B, HX, HY), hd(A, B, N), K is N * 100000 + A * 100 + B.
mbest(Id, K) :- mover(Id), \+ l_chase(Id), mon(Id, Kd, X, Y, _, _), \+ big(Kd), hd(X, Y, N0), nb(X, Y, A, B), open_sq(A, B), hd(A, B, N), N < N0,
    hpos1(HX, HY), \+ strikes(Kd, A, B, HX, HY), K is 10000000 + N * 100000 + A * 100 + B.
claim(X, Y, Id) :- mbest(Id, K), X is (K mod 100000) // 100, Y is K mod 100.
mgo(Id, X, Y) :- claim(X, Y, Id).
mgo(Id, X, Y) :- bgo(Id, X, Y).
moving(Id) :- mgo(Id, _, _).
mnext(Id, X, Y) :- mgo(Id, X, Y).
mnext(Id, X, Y) :- thrown(Id, X, Y), alive(Id).
mnext(Id, X, Y) :- alive(Id), mon(Id, _, X, Y, _, _), \+ moving(Id), \+ thrown(Id, _, _).
wake(Id, 1) :- awake_now(Id).
wake(Id, 0) :- alive(Id), \+ awake_now(Id).

% more of them: a portal sends one of its kind every third turn while the hero is in its room
% (by the turn and where it stands: the page shows it the turn before) - out of its mouth, the
% free square of its room beside it nearest the hero (then the first round the compass). Stand
% in the mouth and nothing comes through; seal the portal (it has hit points: blows and bolts)
% and it sends no more, and leaves cinders; after its number it gutters out by itself
portal_due(X, Y) :- playing, \+ descending, portal_on(X, Y), \+ sealed(X, Y), hpos(HX, HY), room_of(HX, HY, I, J),
    room_of(X, Y, I, J), t(T), (T + X + Y) mod 3 =:= 0.
:- table mouth_pick(_, _, min), mouth_next_pick(_, _, min).
mouth_pick(X, Y, K) :- portal_due(X, Y), hpos(HX, HY), ring(I, DX, DY), A is X + DX, B is Y + DY, room_tile(A, B),
    \+ body(_, A, B), \+ npc(_, A, B), \+ hpos(A, B), K is max(abs(A - HX), abs(B - HY)) * 10 + I.
mouth(X, Y, A, B) :- mouth_pick(X, Y, K), I is K mod 10, ring(I, DX, DY), A is X + DX, B is Y + DY.
choked(X, Y) :- mouth(X, Y, A, B), hpos1(A, B).
choked(X, Y) :- mouth(X, Y, A, B), thrown(_, A, B).
spawned(X, Y, Id, K, A, B) :- mouth(X, Y, A, B), \+ choked(X, Y), portal(X, Y, _, O), portal_kind(X, Y, K),
    portal_index(X, Y, P), d(D), Id is 1000 + D * 100 + P * 8 + O.
newcomer(Id, K, A, B) :- spawned(_, _, Id, K, A, B).
sent(X, Y, 1) :- spawned(X, Y, _, _, _, _).
sent(X, Y, 0) :- portal_on(X, Y), \+ spawned(X, Y, _, _, _, _).
guttered(X, Y) :- spawned(X, Y, _, _, _, _), portal(X, Y, _, O), portal_cap(C), O + 1 >= C.
% (for the page: the portals after the turn - where one sends from next turn, and its count)
due_next(X, Y) :- have_hero, \+ frozen, \+ descending, portal1(X, Y, _, _), hpos1(HX, HY), room_of(HX, HY, I, J), room_of(X, Y, I, J),
    turn1(T), (T + X + Y) mod 3 =:= 0.
mouth_next_pick(X, Y, K) :- due_next(X, Y), hpos1(HX, HY), ring(I, DX, DY), A is X + DX, B is Y + DY, room_tile(A, B),
    \+ mon_at1(A, B), \+ npc(_, A, B), \+ hpos1(A, B), K is max(abs(A - HX), abs(B - HY)) * 10 + I.
next_mouth(X, Y, A, B) :- mouth_next_pick(X, Y, K), I is K mod 10, ring(I, DX, DY), A is X + DX, B is Y + DY.

% ---------------------------------------------------------------- Lydia
% A samurai hunting one treasure in the vaults (vaults_lore.md), met on the second level in a
% fight: in a room of its own, a few monsters round about. Lydia waits (the tableau) until the
% hero sees that room, then fights. Help - a blow of the hero's on a foe within four squares of
% Lydia - and Lydia is an ally on that level: follows the hero (within two squares, along the
% hero's flow field) and fights beside. Unhelped, Lydia stays where the fight was. Fallen: gone
% for good (lgone(dead)). Down the stairs as an ally, Lydia comes too as far as the next
% level's first room, says goodbye there (the page opens the talk: parting(lydia)) and is gone
% when the hero acts again (lgone(left)); any other way, Lydia stays behind (lgone(behind)).
%
% Lydia plays cautiously, as a careful player does: each turn, of these, the first that holds -
%   swapped   the hero walked into Lydia (an ally, or not yet: any but waiting): they change places
%   stance    in danger (a square an awake monster strikes this turn), the guard ready, and a foe
%             beside that would strike, or nowhere safe to step: Lydia stands in guard - every
%             blow that would land is turned aside, and a striker beside is cut back (3 turns
%             before the guard is ready again)
%   dodge     in danger: a step to a free square no monster strikes (nearest the hero first)
%   cut       a foe beside: the sword
%   throw     the shuriken in hand and a foe two to four squares off along a line, the way clear:
%             it lands under the foe, and must be fetched - walked onto - before the next throw
%   fetch     a step towards the shuriken lying on the floor, where no monster strikes
%   follow    an ally more than two squares from the hero: a safe step nearer along the flow field
% and otherwise waits. The monsters strike Lydia as they strike the hero (where Lydia ends the
% move, from where they stood) - one blow a turn each, the hero first - and those nearer Lydia
% than the hero (within six squares) close on Lydia instead.
lyd_depth(2).
lyd_max(24). lyd_guard(1). lyd_cut(4). lyd_star(3). stance_cool(3).
:- table lyd_pick(min), l_dodge_pick(min), l_fetch_pick(min), l_follow_pick(min), l_cut_pick(min), l_throw_pick(min),
    l_first(_, _, min), l_part_pick(min).
lyd_pick(K) :- d(D), lyd_depth(D), cell(I, J), cdist(I, J, N), N >= 1, \+ stair_room(I, J), \+ portal_room(I, J), \+ shop_cell(I, J),
    K is N * 100 + J * 4 + I.
lyd_room(I, J) :- lyd_pick(K), C is K mod 100, I is C mod 4, J is C // 4.
lyd_home(X, Y) :- lyd_room(I, J), center(I, J, X, Y).
% (that room's monsters stand round Lydia, two squares off - one square, where the room is too small)
spawn_pos(I, J, K, X, Y) :- lyd_room(I, J), spawn_kind(I, J, K, _), lyd_home(LX, LY), R is (K * 3) mod 8, ring(R, DX, DY),
    X is LX + 2 * DX, Y is LY + 2 * DY, room_tile(X, Y).
spawn_pos(I, J, K, X, Y) :- lyd_room(I, J), spawn_kind(I, J, K, _), lyd_home(LX, LY), R is (K * 3) mod 8, ring(R, DX, DY),
    X2 is LX + 2 * DX, Y2 is LY + 2 * DY, \+ room_tile(X2, Y2), X is LX + DX, Y is LY + DY.

lpos(X, Y) :- lyd(X, Y, _, _).
lmode(M) :- lyd(_, _, _, M).
npc(lydia, X, Y) :- lpos(X, Y).
l_acts(fight). l_acts(ally). l_acts(alone).
l_active :- playing, \+ descending, lmode(M), l_acts(M), \+ l_dismiss.
l_swap :- playing, target(X, Y), lpos(X, Y), gives_way(lydia).   % (in any state: waiting, fighting, at your side, saying goodbye)

% what Lydia reads of the board: where awake monsters strike this turn (from where they stand),
% the free squares round, the foes in sight (awake), the lines to them
l_danger(X, Y) :- l_active, mon(Id, K, MX, MY, H, 1), H > 0, \+ resting(Id, _), strikes(K, MX, MY, X, Y).
l_other_npc(A, B) :- npc(N, A, B), N \== lydia.
l_open(A, B) :- l_active, lpos(X, Y), step(DX, DY), A is X + DX, B is Y + DY, floor(A, B), \+ body(_, A, B), \+ hpos1(A, B),
    \+ l_other_npc(A, B), \+ portal_on(A, B), \+ newcomer(_, _, A, B), \+ thrown(_, A, B),
    \+ stairs(A, B).   % (never on the stairs: the hero's way down)
l_safe(A, B) :- l_open(A, B), \+ l_danger(A, B).
l_ring(A, B, I) :- lpos(X, Y), ring(I, DX, DY), A is X + DX, B is Y + DY.
l_sees(X, Y) :- lpos(LX, LY), room_of(LX, LY, I, J), room_of(X, Y, I, J).
l_sees(X, Y) :- lpos(LX, LY), floor(X, Y), D is max(abs(LX - X), abs(LY - Y)), D =< 2.
l_foe(Id) :- l_active, mon(Id, _, X, Y, H, 1), H > 0, l_sees(X, Y).
l_adj(Id, H) :- l_foe(Id), mon(Id, _, _, _, H, _), body(Id, BX, BY), lpos(LX, LY), max(abs(LX - BX), abs(LY - BY)) =:= 1.
l_ray(DX, DY, 1) :- l_active, lpos(X, Y), step(DX, DY), A is X + DX, B is Y + DY, floor(A, B).
l_ray(DX, DY, S1) :- l_ray(DX, DY, S), S < 4, S1 is S + 1, lpos(X, Y), A is X + DX * S1, B is Y + DY * S1, floor(A, B).
l_rsq(DX, DY, S, A, B) :- l_ray(DX, DY, S), lpos(X, Y), A is X + DX * S, B is Y + DY * S.
l_stop(A, B) :- body(_, A, B).
l_stop(A, B) :- hpos1(A, B).
l_stop(A, B) :- portal_on(A, B).
l_stop(A, B) :- l_other_npc(A, B).
l_first(DX, DY, S) :- l_rsq(DX, DY, S, A, B), l_stop(A, B).
l_mark(Id, S, DX, DY) :- l_first(DX, DY, S), S >= 2, l_rsq(DX, DY, S, A, B), body(Id, A, B), l_foe(Id).
l_ready :- l_active, \+ lcool(_).
l_in_danger :- lpos(X, Y), l_danger(X, Y).
l_can_dodge :- l_safe(_, _).
l_adj_threat :- l_adj(Id, _), mon(Id, K, MX, MY, _, 1), \+ resting(Id, _), lpos(LX, LY), strikes(K, MX, MY, LX, LY).
l_holds :- \+ lstar(_, _).
l_far :- lpos(X, Y), hpos1(HX, HY), D is max(abs(X - HX), abs(Y - HY)), D > 2.
% the squares to step to, each the best of its kind
l_dodge_pick(K) :- l_safe(A, B), l_ring(A, B, I), l_by_foe(A, B, F), hd(A, B, N), K is F * 1000 + min(N, 90) * 10 + I.
l_dodge_pick(K) :- l_safe(A, B), l_ring(A, B, I), l_by_foe(A, B, F), \+ hd(A, B, _), K is F * 1000 + 900 + I.
l_by_foe(A, B, 0) :- l_safe(A, B), l_foe(Id), body(Id, X, Y), max(abs(X - A), abs(Y - B)) =:= 1.   % (beside a foe: a cut next)
l_by_foe(A, B, 1) :- l_safe(A, B), \+ l_beside_foe(A, B).
l_beside_foe(A, B) :- l_safe(A, B), l_foe(Id), body(Id, X, Y), max(abs(X - A), abs(Y - B)) =:= 1.
l_dodge_sq(A, B) :- l_dodge_pick(K), I is K mod 10, l_ring(A, B, I).
l_fetch_pick(K) :- lstar(SX, SY), l_safe(A, B), lpos(X, Y), D0 is max(abs(X - SX), abs(Y - SY)), D is max(abs(A - SX), abs(B - SY)), D < D0, l_ring(A, B, I),
    K is D * 10 + I.
l_fetch_sq(A, B) :- l_fetch_pick(K), I is K mod 10, l_ring(A, B, I).
l_follow_pick(K) :- lmode(ally), l_far, lpos(X, Y), hd(X, Y, N0), l_safe(A, B), hd(A, B, N), N < N0, l_ring(A, B, I), K is N * 10 + I.
l_follow_pick(K) :- lmode(ally), l_far, lpos(X, Y), \+ hd(X, Y, _), hpos1(HX, HY), D0 is max(abs(X - HX), abs(Y - HY)), l_safe(A, B),
    D is max(abs(A - HX), abs(B - HY)), D < D0, l_ring(A, B, I), K is D * 10 + I.
l_follow_sq(A, B) :- l_follow_pick(K), I is K mod 10, l_ring(A, B, I).
% the choice: the first that holds
c_stance :- l_active, \+ l_swap, l_in_danger, l_ready, l_adj_threat.
c_stance :- l_active, \+ l_swap, l_in_danger, l_ready, \+ l_can_dodge.
c_dodge :- l_active, \+ l_swap, l_in_danger, \+ c_stance, l_can_dodge.
c_cut :- l_active, \+ l_swap, \+ c_stance, \+ c_dodge, l_adj(_, _).
c_throw :- l_active, \+ l_swap, \+ c_stance, \+ c_dodge, \+ c_cut, l_holds, l_mark(_, _, _, _).
c_fetch :- l_active, \+ l_swap, \+ c_stance, \+ c_dodge, \+ c_cut, \+ c_throw, l_fetch_sq(_, _).
c_follow :- l_active, \+ l_swap, \+ c_stance, \+ c_dodge, \+ c_cut, \+ c_throw, \+ c_fetch, l_follow_sq(_, _), \+ l_stays.
l_stance :- c_stance.
l_cut_pick(K) :- l_adj(Id, H), mon(Id, Kd, _, _, _, _), Kd \== beetle, K is H * 10000 + Id.
l_cut_pick(K) :- l_adj(Id, H), mon(Id, beetle, _, _, _, _), K is 1000000 + H * 10000 + Id.   % (a fire beetle last: it bursts)
l_cut_id(Id) :- c_cut, l_cut_pick(K), Id is K mod 10000.
l_throw_pick(K) :- l_mark(Id, S, DX, DY), ring(I, DX, DY), K is S * 100000 + I * 10000 + Id.
l_throw(Id, DX, DY, S) :- c_throw, l_throw_pick(K), S is K // 100000, I is (K // 10000) mod 10, ring(I, DX, DY), Id is K mod 10000.
l_star_lands(X, Y) :- l_throw(_, DX, DY, S), l_rsq(DX, DY, S, X, Y).
% where Lydia is after the move
l_moves :- l_swap.
l_moves :- c_dodge.
l_moves :- c_fetch.
l_moves :- c_follow.
lpos1(X, Y) :- l_swap, hpos(X, Y).
lpos1(X, Y) :- c_dodge, l_dodge_sq(X, Y).
lpos1(X, Y) :- c_fetch, l_fetch_sq(X, Y).
lpos1(X, Y) :- c_follow, l_follow_sq(X, Y).
lpos1(X, Y) :- l_active, lpos(X, Y), \+ l_moves.
% the monsters on Lydia: each that does not strike the hero strikes Lydia where it reaches; in
% guard, turned aside (and one beside cut back); else for its damage, less Lydia's guard
strikes_lyd(Id) :- acting(Id), \+ strikes_hero(Id), mon(Id, K, X, Y, _, _), lpos1(LX, LY), strikes(K, X, Y, LX, LY).
parried(Id) :- strikes_lyd(Id), l_stance.
countered(Id, D) :- parried(Id), body(Id, BX, BY), lpos1(LX, LY), max(abs(LX - BX), abs(LY - BY)) =:= 1, lyd_cut(D).
l_felt(Id, D) :- strikes_lyd(Id), \+ l_stance, mon(Id, K, _, _, _, _), kind(K, _, _, _, _, Dm, _), lyd_guard(G), D is max(1, Dm - G).
l_blast(B, 3) :- l_active, burst(B), at_end(B, BX, BY), lpos1(LX, LY), D is max(abs(LX - BX), abs(LY - BY)), D =< 1.
l_hit(felt(Id), D) :- l_felt(Id, D).
l_hit(blast(B), D) :- l_blast(B, D).
l_dmg(D) :- l_active, aggregate_all(sum(X), l_hit(_, X), D).
l_chase(Id) :- mover(Id), mon(Id, K, X, Y, _, _), \+ big(K), lpos1(LX, LY), hpos1(HX, HY), DL is max(abs(X - LX), abs(Y - LY)), DH is max(abs(X - HX), abs(Y - HY)),
    DL < DH, DL =< 6.
mbest(Id, K) :- l_chase(Id), mon(Id, Kd, X, Y, _, _), nb(X, Y, A, B), open_sq(A, B), lpos1(LX, LY), strikes(Kd, A, B, LX, LY),
    N is max(abs(A - LX), abs(B - LY)), K is N * 100000 + A * 100 + B.
mbest(Id, K) :- l_chase(Id), mon(Id, Kd, X, Y, _, _), nb(X, Y, A, B), open_sq(A, B), lpos1(LX, LY), \+ strikes(Kd, A, B, LX, LY),
    N0 is max(abs(X - LX), abs(Y - LY)), N is max(abs(A - LX), abs(B - LY)), N < N0, K is 10000000 + N * 100000 + A * 100 + B.
% a rest heals Lydia too, as much of Lydia's hit points as of the hero's
l_heal(H) :- l_active, camping(1), lyd_max(M), H is M // 4.
l_heal(H) :- l_active, camping(2), lyd_max(M), H is (M + 1) // 2.
l_heal(M) :- l_active, camping(3), lyd_max(M).
l_heal_n(H) :- l_active, aggregate_all(sum(X), l_heal(X), H).
lhp1(H) :- l_active, lyd(_, _, H0, _), l_dmg(D), l_heal_n(Hl), lyd_max(M), H is min(M, H0 - D + Hl).
l_fell :- lhp1(H), H =< 0.
% helped: a blow of the hero's on a foe near Lydia
hero_hurt(blow). hero_hurt(bash). hero_hurt(zap). hero_hurt(slam). hero_hurt(crash). hero_hurt(bolt).
l_helped :- l_active, hurt(Id, T, _), hero_hurt(T), mon(Id, _, X, Y, _, _), lpos(LX, LY), D is max(abs(X - LX), abs(Y - LY)), D =< 4.
l_foes_left :- l_active, mon1(_, _, X, Y, H, _), H > 0, lpos1(LX, LY), D is max(abs(X - LX), abs(Y - LY)), D =< 6.
lmode1(ally) :- l_active, lmode(ally).
lmode1(ally) :- l_active, lmode(M), M \== ally, l_helped.
lmode1(fight) :- l_active, lmode(M), M \== ally, \+ l_helped, l_foes_left.
lmode1(alone) :- l_active, lmode(M), M \== ally, \+ l_helped, \+ l_foes_left.
% the next state
lyd1(X, Y, M, wait) :- entering, d(D), lyd_depth(D), lyd_home(X, Y), lyd_max(M), \+ lgone(_).
lyd1(X, Y, H, wait) :- playing, \+ descending, lyd(_, _, H, wait), l_wait_pos(X, Y), \+ lit(X, Y).
lyd1(X, Y, H, fight) :- playing, \+ descending, lyd(_, _, H, wait), l_wait_pos(X, Y), lit(X, Y).
l_wait_pos(X, Y) :- lyd(X, Y, _, wait), \+ l_swap.
l_wait_pos(X, Y) :- lyd(_, _, _, wait), l_swap, hpos(X, Y).
lyd1(X, Y, H, M) :- l_active, \+ l_fell, lpos1(X, Y), lhp1(H), lmode1(M).
lyd1(0, 0, H, part) :- descending, lyd(_, _, H, ally), \+ lhold(_).
lyd1(X, Y, H, part) :- arriving, lyd(0, 0, H, part), l_part_sq(X, Y).
lyd1(X, Y, H, M) :- frozen, lyd(X, Y, H, M).
lyd1(X, Y, H, M) :- choosing, lyd(X, Y, H, M).
l_part_pick(I) :- arriving, start(SX, SY), ring(I, DX, DY), X is SX + DX, Y is SY + DY, room_tile(X, Y).
l_part_sq(X, Y) :- l_part_pick(I), ring(I, DX, DY), start(SX, SY), X is SX + DX, Y is SY + DY.
lgone1(W) :- lgone(W).
lgone1(dead) :- l_fell.
lgone1(behind) :- descending, lyd(_, _, _, M), M \== ally.
lgone1(behind) :- descending, lyd(_, _, _, ally), lhold(_).   % (told to wait here: Lydia waits)
lgone1(left) :- l_dismiss.
lgone1(left) :- playing, lyd(_, _, _, part).
lstar1(X, Y) :- l_star_lands(X, Y), \+ l_fell.
lstar1(X, Y) :- l_active, \+ l_fell, lstar(X, Y), \+ lpos1(X, Y).
lstar1(X, Y) :- frozen, lstar(X, Y).
lstar1(X, Y) :- choosing, lstar(X, Y).
lcool1(C) :- l_stance, \+ l_fell, stance_cool(C).
lcool1(C) :- l_active, \+ l_fell, \+ l_stance, lcool(C0), C is C0 - 1, C > 0.
lcool1(C) :- frozen, lcool(C).
lcool1(C) :- choosing, lcool(C).
% for the page: Lydia after the turn (where, hit points of how many, as what), and what was done
ally1(X, Y, H, M, Md) :- lyd1(X, Y, H, Md), X + Y > 0, lyd_max(M).
l_fetched(X, Y) :- l_active, lstar(X, Y), lpos1(X, Y).
event(1, l_swap) :- l_swap.
event(1, l_seen) :- playing, \+ descending, lyd(X, Y, _, wait), lit(X, Y).
event(1, l_stance) :- l_stance, \+ parried(_).
event(O, l_cut(K, D)) :- l_cut_id(Id), lyd_cut(D), mon(Id, K, _, _, _, _), O is 11000 + Id.
event(O, l_throw(K, D)) :- l_throw(Id, _, _, _), lyd_star(D), mon(Id, K, _, _, _, _), O is 11500 + Id.
event(1, l_fetch) :- l_fetched(_, _).
event(O, l_parry(K)) :- parried(Id), \+ countered(Id, _), mon(Id, K, _, _, _, _), O is 22500 + Id.
event(O, l_counter(K, D)) :- countered(Id, D), mon(Id, K, _, _, _, _), O is 22500 + Id.
event(O, l_struck(K, D)) :- l_felt(Id, D), mon(Id, K, _, _, _, _), O is 20500 + Id.
event(20950, l_blast(D)) :- l_blast(_, _), aggregate_all(sum(X), l_blast(_, X), D).
event(29400, l_ally) :- lmode1(ally), lmode(M), M \== ally, \+ l_fell.
event(29500, l_fell) :- l_fell.
event(1, parting(lydia)) :- arriving, lyd(0, 0, _, part).
event(1, l_left) :- playing, lyd(_, _, _, part).
% Told by the talk (vaults.view gives order/1 - from what you say to Lydia, lydia.lp):
%   dismiss  Lydia goes, for good (lgone(left)): asked first, and you said yes
%   hold     "wait here": Lydia stays (fights where Lydia stands, no longer follows) and waits for
%            you - lhold(Away): Away 1 once you have gone four squares or more; come back beside
%            Lydia then, and Lydia follows again. Down the stairs meanwhile, Lydia stays behind
%   follow   "follow me": Lydia follows again at once
l_dismiss :- playing, order(dismiss), lyd(_, _, _, M), M \== part.
l_hold_on :- order(hold), \+ order(follow).
l_hold_on :- lhold(_), \+ order(follow), \+ order(hold).
l_back :- lhold(1), lpos(X, Y), hpos1(HX, HY), max(abs(X - HX), abs(Y - HY)) =< 1.   % (you came back)
l_stays :- l_active, lmode(ally), l_hold_on, \+ l_back.
l_gone_off :- l_stays, lpos(X, Y), hpos1(HX, HY), max(abs(X - HX), abs(Y - HY)) >= 4.
lhold1(1) :- l_stays, \+ l_fell, lmode1(ally), lhold(1).
lhold1(1) :- l_stays, \+ l_fell, lmode1(ally), l_gone_off.
lhold1(0) :- l_stays, \+ l_fell, lmode1(ally), \+ lhold(1), \+ l_gone_off.
lhold1(A) :- frozen, lhold(A).
lhold1(A) :- choosing, lhold(A).
l_holding :- lhold1(_).   % (for the page: Lydia waits)
event(1, l_hold) :- l_stays, \+ lhold(_), \+ l_fell.
event(1, l_rejoin) :- l_active, lhold(_), \+ l_stays, \+ l_fell.
event(1, l_dismissed) :- l_dismiss.
% the fight won beside you: an ally, no monster left within six squares (the page: Lydia speaks
% first, once - "Thank you for helping me, stranger.")
l_won :- l_active, lmode1(ally), \+ l_fell, \+ l_foes_left.

% ---------------------------------------------------------------- cinders, experience and levels
% the slain leave cinders where they fell - their experience, gathered by walking over them
% (Cinder pull: from a square or two off); left behind on the stairs, they are lost
cinder_life(4).   % (cinders burn out: so many turns, then gone - a fresh one on the square: the count again)
cinder_part(X, Y, old, V) :- cinder(X, Y, V, _), playing, \+ descending.
% (one that came through a portal leaves none: a portal is not to be farmed - seal it instead)
summoned(Id) :- mon(Id, _, _, _, _, _), Id >= 1000.
slain_xp(Id, 0) :- slain(Id), summoned(Id).
slain_xp(Id, V) :- slain(Id), \+ summoned(Id), mon(Id, K, _, _, _, _), kind(K, _, _, _, _, _, V).
cinder_part(X, Y, Id, V) :- slain_xp(Id, V), V > 0, mon(Id, _, X, Y, _, _).
cinder_part(X, Y, portal, V) :- sealed(X, Y), seal_xp(V).
cinder_sq(X, Y) :- cinder_part(X, Y, _, _).
cinder_sum(X, Y, S) :- cinder_sq(X, Y), aggregate_all(sum(V), cinder_part(X, Y, _, V), S).
gathered(X, Y, S) :- cinder_sum(X, Y, S), hpos1(HX, HY), perk_n(pull, R), max(abs(X - HX), abs(Y - HY)) =< R.
xp_gain(G) :- aggregate_all(sum(S), gathered(_, _, S), G).

xp1(X) :- hero(_, _, _, _, _, X0, _), xp_gain(G), X is X0 + G.
lvl1(L) :- lvl(L0), xp1(X), aggregate_all(count, (lvl_need(_, Need), Need =< X), C), L is max(L0, C + 1).
leveled :- playing, lvl1(L), lvl(L0), L > L0.
gain_hp(G) :- leveled, lvl1(L), lvl(L0), mods(_, _, CM), hclass(C), hit_die(C, HD), G is (L - L0) * max(1, HD // 2 + 1 + CM).
gain_hp(0) :- lvl(L), lvl1(L).

% the gifts: offered from those the hero may still take (now, or as they will be after this
% turn: what the page shows), three, by the seed's order; one chosen with act(pick, Slot, _)
perk_next(P, N) :- perk_def(P, _, _, _, _), aggregate_all(sum(K), perk1(P, K), N).
open_now(P) :- perk_def(P, C, Most, _, _), class_ok(C), perk_n(P, N), N < Most.
open_next(P) :- perk_def(P, C, Most, _, _), class_ok(C), perk_next(P, N), N < Most.
roll_now(P, R) :- choosing, lvl(L), pend_n(Pn), open_now(P), perk_index(P, I), offer_key(L, Pn, I, K), rnd(K, R).
roll_next(P, R) :- lvl1(L), pend1(Pn), Pn > 0, open_next(P), perk_index(P, I), offer_key(L, Pn, I, K), rnd(K, R).
offer_now(S, P) :- roll_now(P, R), aggregate_all(count, (roll_now(_, R2), R2 < R), C), S is C + 1, S =< 3.
offer(S, P) :- roll_next(P, R), aggregate_all(count, (roll_next(_, R2), R2 < R), C), S is C + 1, S =< 3.   % (what the page offers)
picked_perk(P) :- choosing, act(pick, S, _), offer_now(S, P).
won_gift :- picked_perk(_).

% ---------------------------------------------------------------- the next state
depth1(D) :- d(D), \+ descending.
depth1(D1) :- descending, d(D), D1 is D + 1.
turn1(T1) :- t(T), \+ frozen, \+ choosing, T1 is T + 1.
turn1(T) :- t(T), frozen.
turn1(T) :- t(T), choosing.
abil1(St, Dx, Cn) :- abil(St, Dx, Cn).
abil1(St, Dx, Cn) :- fresh, rolled(St, Dx, Cn).

hero1(X, Y, HP, HP, 1, 0, G) :- fresh, start(X, Y), rolled(_, _, Cn), first_hp(Cn, HP), purse(G).
purse(20).   % (a new hero's gold: enough for a potion at the shop beside the start)
hero1(X, Y, HP, Max, L, XP, G) :- arriving, start(X, Y), hero(0, 0, HP, Max, L, XP, G).
hero1(0, 0, HP, Max, L, XP, G) :- descending, hero(_, _, HP, Max, L, XP, G).
hero1(X, Y, HP, Max, L, XP, G) :- playing, \+ descending, hpos1(X, Y), hero(_, _, HP0, Max0, _, _, G0),
    lvl1(L), xp1(XP), gain_hp(GH), dmg_taken(DT), heal_total(HT), gold_gain(GG),
    Max is Max0 + GH, HP is min(Max, HP0 - DT + HT + GH), G is G0 + GG.
hero1(X, Y, HP, Max, L, XP, G) :- frozen, hero(X, Y, HP, Max, L, XP, G).
hero1(X, Y, HP, Max, L, XP, G) :- choosing, hero(X, Y, HP0, Max0, L, XP, G), gift_hp(B), Max is Max0 + B, HP is HP0 + B.
gift_hp(5) :- picked_perk(tough).
gift_hp(0) :- choosing, \+ picked_perk(tough).
gold_gain(G) :- aggregate_all(sum(A), picked(_, gold, A), G0), spent(S), G is G0 - S.
% buying from a shopkeeper (the page gives purchase(Item, Qty, Price) for the turn of the deal)
spent(S) :- aggregate_all(sum(P), (playing, purchase(_, _, P)), S).
bought(K, N) :- shop_item(K), aggregate_all(sum(Q), (playing, purchase(K, Q, _)), N).
shop_item(potion). shop_item(blade).

quaffs(N) :- aggregate_all(count, quaffing, N).
pots(N) :- aggregate_all(count, picked(_, potion, _), N).
blades(N) :- aggregate_all(sum(A), picked(_, blade, A), N).
pack1(2, 0) :- fresh.                                             % (two potions)
pack1(P, W) :- arriving, pack(P, W).
pack1(P, W) :- descending, pack(P, W).
pack1(P, W) :- playing, \+ descending, pack(P0, W0), quaffs(Q), pots(N), blades(B),
    blade_max(Mx), bought(potion, BP), bought(blade, BB), P is P0 - Q + N + BP, W is min(Mx, W0 + B + BB).
pack1(P, W) :- frozen, pack(P, W).
pack1(P, W) :- choosing, pack(P, W).
% the spells' uses: one spent a cast; a partial rest brings half of each back, a full rest all;
% a new level its new uses, Deep well one more now
used_n(Sp, 1) :- spell_used(Sp).
used_n(Sp, 0) :- knows(Sp), \+ spell_used(Sp).
spells_back :- camping(2).
spells_back :- camping(3).
rest_back(Sp, R) :- knows(Sp), camping(2), lvl(L), uses_max(Sp, L, M), R is (M + 1) // 2.
rest_back(Sp, R) :- knows(Sp), camping(3), lvl(L), uses_max(Sp, L, R).
rest_back(Sp, 0) :- knows(Sp), \+ spells_back.
uses_max(Sp, L, M) :- knows(Sp), perk_n(well, Wl), spell_uses(Sp, L, Wl, M).
charge1(Sp, N) :- fresh, knows(Sp), spell_uses(Sp, 1, 0, N).
charge1(Sp, N) :- arriving, charge(Sp, N).
charge1(Sp, N) :- descending, charge(Sp, N).
charge1(Sp, N) :- playing, \+ descending, charge(Sp, N0), used_n(Sp, U), rest_back(Sp, R), lvl(L0), lvl1(L),
    uses_max(Sp, L0, M0), uses_max(Sp, L, M), N is min(M, N0 - U + R + M - M0).
charge1(Sp, N) :- frozen, charge(Sp, N).
charge1(Sp, N1) :- choosing, charge(Sp, N), picked_perk(well), N1 is N + 1.
charge1(Sp, N) :- choosing, charge(Sp, N), \+ picked_perk(well).
recall :- spells_back, knows(Sp), charge(Sp, N), lvl(L), uses_max(Sp, L, M), N < M.
% the food: found, and eaten at a rest
had(F, H) :- food(F, H).
had(F, 0) :- food_def(F, _, _, _), \+ food(F, _).
found_food(F, G) :- food_def(F, _, _, _), aggregate_all(sum(A), picked(_, F, A), G).
ate_n(F, E) :- food_def(F, _, _, _), aggregate_all(sum(X), (camped, eaten(F, X)), E).
food1(F, N) :- fresh, start_food(F, N).
food1(F, N) :- arriving, food(F, N).
food1(F, N) :- descending, food(F, N).
food1(F, N) :- frozen, food(F, N).
food1(F, N) :- choosing, food(F, N).
food1(F, N) :- playing, \+ descending, had(F, H), found_food(F, G), ate_n(F, E), N is H + G - E, N > 0.

mon1(Id, K, X, Y, H, 0) :- entering, spawn(Id, K, X, Y, H).
mon1(Id, K, X, Y, H, W) :- playing, \+ descending, alive(Id), mon(Id, K, _, _, _, _), mhp(Id, H), mnext(Id, X, Y), wake(Id, W).
mon1(Id, K, X, Y, H, 1) :- newcomer(Id, K, X, Y), kind(K, _, _, _, H, _, _).
mon1(Id, K, X, Y, H, W) :- frozen, mon(Id, K, X, Y, H, W).
mon1(Id, K, X, Y, H, W) :- choosing, mon(Id, K, X, Y, H, W).

fresh_cinder(X, Y) :- cinder_part(X, Y, P, _), P \== old.
cinder_left(X, Y, L) :- fresh_cinder(X, Y), cinder_life(L).
cinder_left(X, Y, L) :- cinder(X, Y, _, L0), playing, \+ descending, \+ fresh_cinder(X, Y), L is L0 - 1.
cinder1(X, Y, S, L) :- playing, cinder_sum(X, Y, S), \+ gathered(X, Y, _), \+ descending, cinder_left(X, Y, L), L > 0.
cinder1(X, Y, S, L) :- frozen, cinder(X, Y, S, L).
cinder1(X, Y, S, L) :- choosing, cinder(X, Y, S, L).
portal1(X, Y, H, 0) :- entering, portal_at(X, Y), portal_hp(H).
portal1(X, Y, H1, O1) :- playing, \+ descending, portal(X, Y, H, O), portal_dmg(X, Y, D), H1 is H - D, H1 > 0,
    sent(X, Y, S), O1 is O + S, portal_cap(C), O1 < C.
portal1(X, Y, H, O) :- frozen, portal(X, Y, H, O).
portal1(X, Y, H, O) :- choosing, portal(X, Y, H, O).
% the barbarian's breath and fury: the leap's turns to wait (counting down), the whirlwind's
% charge (her kills, up to what it needs; spent by a whirlwind)
feat1(leap, C) :- leapt(_, _), leap_cool(C).
feat1(leap, C) :- playing, \+ leapt(_, _), feat(leap, C0), C is C0 - 1, C > 0.
feat1(fury, F) :- playing, hclass(barbarian), \+ whirling, feat_n(fury, F0), own_kills(K), fury_need(N), F is min(N, F0 + K), F > 0.
feat1(F, N) :- frozen, feat(F, N).
feat1(F, N) :- choosing, feat(F, N).
feat1(F, N) :- arriving, feat(F, N).
perk1(P, N) :- perk(P, N), \+ picked_perk(P).
perk1(P, N1) :- picked_perk(P), perk_n(P, N), N1 is N + 1.
pend1(N) :- playing, pend_n(N0), lvl1(L), lvl(L0), N is N0 + L - L0.
pend1(N1) :- choosing, pend_n(N), won_gift, N1 is N - 1.
pend1(N) :- choosing, pend_n(N), \+ won_gift.
pend1(N) :- frozen, pend_n(N).
pend1(N) :- arriving, pend_n(N).
pend1(0) :- fresh.

taken1(Id) :- taken(Id), \+ entering, \+ descending.
taken1(Id) :- picked(Id, _, _).
seen1(X, Y) :- seen(X, Y), \+ entering, \+ descending.
seen1(X, Y) :- lit(X, Y), \+ descending.

over1(R) :- over(R).
over1(dead) :- hero1(_, _, HP, _, _, _, _), HP =< 0, \+ frozen.
over1(won) :- picked(_, ember, _).

% ---------------------------------------------------------------- what the page shows
% down the stairs, the hero is placed on the new level by one more evaluation: the page runs again
again :- descending.
% the log: what happened this turn, in order
event(0, arrive(D)) :- entering, d(D).
event(O, blow(K, D)) :- blow_on(Id, D), mon(Id, K, _, _, _, _), O is 10000 + Id.
event(O, bolt(K, P)) :- bolt_on(Id, P), mon(Id, K, _, _, _, _), O is 12000 + Id.
event(1, fizzle) :- fizzle.
event(1, spent(Sp)) :- playing, act(Sp, _, _), knows(Sp), \+ can_cast(Sp).
event(1, no_magic(C)) :- playing, act(A, _, _), spell_act(A), \+ knows(A), hclass(C).
event(1, healed(H)) :- healing(H).
event(1, quaff(H)) :- quaff_heal(H).
event(1, no_potion) :- playing, act(quaff, _, _), \+ quaffing.
event(1, camp(K, H, S)) :- camping(K), rest_heal(H), meal(S).
event(2, recalled) :- recall.
event(1, restless(N)) :- rest_asked(_, _), too_near, aggregate_all(count, rest_threat(_), N).
event(1, hungry(C, S)) :- hungry(K), rest_def(K, _, _, C), meal(S).
event(1, bump) :- bumped.
event(1, in_way(N)) :- in_way(N).
event(19500, bought(K, Q, P)) :- playing, purchase(K, Q, P).
event(1, no_stairs) :- playing, act(descend, _, _), \+ descending.
event(1, descend(D1)) :- descending, depth1(D1).
event(0, rage(B)) :- raging, swing, rage_bonus(B).
event(0, rage(B)) :- raging, whirling, rage_bonus(B).
event(1, shield(DX, DY)) :- blocking(DX, DY).
event(O, shielded(K)) :- shielded(Id), mon(Id, K, _, _, _, _), O is 22000 + Id.
event(O, bashed(K, D)) :- bash_on(Id), bash_dmg(D), mon(Id, K, _, _, _, _), O is 10000 + Id.
event(1, bash_air) :- bashing(_, _), \+ bash_on(_), bash_sq(X, Y), \+ portal_on(X, Y).
event(O, zapped(K, P)) :- zap_on(Id, P), mon(Id, K, _, _, _, _), O is 12000 + Id.
event(1, zap_miss) :- zapping(_, _), \+ zap_at(_, _).
event(1, leapt) :- leapt(_, _).
event(1, no_leap(C)) :- doing(leap, _, _), \+ leapt(_, _), feat_n(leap, C).
event(1, whirl) :- whirling.
event(1, no_whirl(F, N)) :- doing(whirl, _, _), \+ whirling, feat_n(fury, F), fury_need(N).
event(1, not_yours(A)) :- playing, act(A, _, _), feat_act(_, A), \+ doing(A, _, _).
event(O, thrown(K)) :- thrown(Id, _, _), alive(Id), mon(Id, K, _, _, _, _), O is 14000 + Id.
event(O, slammed(K, B)) :- slammed(Id), slam_hurt(B), mon(Id, K, _, _, _, _), O is 14000 + Id.
event(O, crashed(K, K2, B)) :- crashed(Id, Id2), slam_hurt(B), mon(Id, K, _, _, _, _), mon(Id2, K2, _, _, _, _), O is 14000 + Id.
event(O, slain(K, X)) :- slain_xp(Id, X), mon(Id, K, _, _, _, _), O is 16000 + Id.
event(18000, gathered(G)) :- xp_gain(G), G > 0.
event(18100, thirst(H)) :- thirst_heal(H).
event(18500, level(L, H)) :- leveled, lvl1(L), gain_hp(H).
event(19000, found(K, A)) :- picked(_, K, A).   % (gold: how much; a blade: its bonus)
event(19000, ember_guarded) :- playing, \+ descending, hpos1(X, Y), item(Id, ember, X, Y, _), \+ taken(Id), guarded(ember).
event(O, struck(K, D)) :- felt(Id, D), mon(Id, K, _, _, _, _), O is 20000 + Id.
event(O, blocked(K, B)) :- felt(Id, D), mon(Id, K, _, _, _, _), kind(K, _, _, _, _, Dm, _), B is Dm - D, B > 0, O is 22000 + Id.
event(O, wakes(K)) :- awake_now(Id), mon(Id, K, _, _, _, 0), \+ damaged(Id), O is 24000 + Id.
event(O, comes(K)) :- newcomer(Id, K, _, _), O is 26000 + Id.
event(O, shot(K, K2, D)) :- shot(V, Id, D), mon(Id, K, _, _, _, _), mon(V, K2, _, _, _, _), O is 21000 + Id.
event(15900, burst(N)) :- aggregate_all(count, burst(_), N), N > 0.
event(20900, blast(D)) :- dmg_blast(D), D > 0.
dmg_blast(D) :- aggregate_all(sum(X), blast(_, X), D).
event(O, portal_hit(D)) :- portal_hurt(X, Y, _, D), portal_index(X, Y, P), \+ sealed(X, Y), O is 13800 + P.
event(O, sealed(V)) :- sealed(X, Y), seal_xp(V), portal_index(X, Y, P), O is 17800 + P.
event(O, choked) :- choked(X, Y), hpos1(A, B), mouth(X, Y, A, B), portal_index(X, Y, P), O is 26000 + P.
event(O, guttered) :- guttered(X, Y), portal_index(X, Y, P), O is 28000 + P.
event(31000, gift(P)) :- picked_perk(P).
event(1, gift_first) :- choosing, act(A, _, _), A \== pick.
event(30000, died) :- over1(dead), \+ frozen.
event(30000, won) :- over1(won), \+ frozen.

% the map: the outline of what was seen (a wall where a seen floor tile has none beside
% it), doors, what is lit now, and what is in sight or remembered
edge(X, Y, S) :- seen1(X, Y), side(DX, DY, S), A is X + DX, B is Y + DY, \+ floor(A, B).
shown_door(X, Y) :- door(X, Y), seen1(X, Y).
shown_stairs(X, Y) :- stairs(X, Y), seen1(X, Y).
shown_item(K, X, Y) :- item(Id, K, X, Y, _), seen1(X, Y), \+ taken1(Id).
shown_mon(Id, K, X, Y, H, M) :- mon1(Id, K, X, Y, H, _), lit_body1(Id), kind(K, _, _, _, M, _, _).
lit_body1(Id) :- mon1(Id, K, X0, Y0, _, _), fp(K, DX, DY), X is X0 + DX, Y is Y0 + DY, lit(X, Y).
shown_npc(N, X, Y) :- npc1(N, X, Y), seen1(X, Y).
npc1(N, X, Y) :- npc(N, X, Y), N \== lydia.   % (where each stands after the turn)
npc1(lydia, X, Y) :- lyd1(X, Y, _, _), X + Y > 0.
shown_cinder(X, Y, S) :- cinder1(X, Y, S, _), seen1(X, Y).
cinder_life_left(X, Y, L) :- cinder1(X, Y, _, L), seen1(X, Y).
shown_portal(X, Y, H, M, K, L) :- portal1(X, Y, H, O), seen1(X, Y), portal_hp(M), portal_kind(X, Y, K), portal_cap(C), L is C - O.
seen_portal(X, Y) :- shown_portal(X, Y, _, _, _, _), lit(X, Y).
% where each monster in sight will strike next turn (awake, not resting then): the danger
% squares - end a move on one and it strikes
rests_next(Id) :- mon1(Id, K, _, _, _, _), slow(K), turn1(T), (T + Id) mod 2 =:= 1.
% (a line stops at the first monster on it, as cover does: that one marked, none beyond)
mon_at1(X, Y) :- mon1(_, K, X0, Y0, H, _), H > 0, fp(K, DX, DY), X is X0 + DX, Y is Y0 + DY.
dline(Id, DX, DY, 1) :- shown_mon(Id, K, X, Y, H, _), H > 0, mon1(Id, K, X, Y, _, 1), reach(K, _, _, Ds), dirs(Ds, DX, DY),
    A is X + DX, B is Y + DY, floor(A, B).
dline(Id, DX, DY, S1) :- dline(Id, DX, DY, S), shown_mon(Id, K, X, Y, _, _), reach(K, _, Mx, _), S < Mx, A is X + DX * S, B is Y + DY * S,
    \+ mon_at1(A, B), S1 is S + 1, A1 is X + DX * S1, B1 is Y + DY * S1, floor(A1, B1).
danger(Id, X, Y) :- dline(Id, DX, DY, S), shown_mon(Id, K, MX, MY, _, _), \+ rests_next(Id), reach(K, Mn, _, _), S >= Mn,
    X is MX + DX * S, Y is MY + DY * S.
danger(Id, X, Y) :- shown_mon(Id, K, MX, MY, H, _), H > 0, mon1(Id, K, MX, MY, _, 1), \+ rests_next(Id), leaper(K),
    jump(DX, DY), X is MX + DX, Y is MY + DY, floor(X, Y).
danger(Id, X, Y) :- shown_mon(Id, K, MX, MY, H, _), big(K), H > 0, mon1(Id, K, MX, MY, _, 1), \+ rests_next(Id),
    between(-1, 2, DX), between(-1, 2, DY), \+ inside(DX, DY), X is MX + DX, Y is MY + DY, floor(X, Y).
% (where a beetle would burst: the squares round it)
burst_sq(Id, X, Y) :- shown_mon(Id, beetle, MX, MY, H, _), H > 0, step(DX, DY), X is MX + DX, Y is MY + DY, floor(X, Y).
danger_sq(X, Y) :- danger(_, X, Y).
% (and of every awake monster, seen or not: what the rules hold the telegraph to)
threat_sq(X, Y) :- mon1(Id, K, MX, MY, H, 1), H > 0, \+ rests_next(Id), strikes(K, MX, MY, X, Y).
% a fight: an awake monster in sight - what the hero faces (its hit points, of how many, its blow)
foe(Id, K, H, M, Dm) :- shown_mon(Id, K, _, _, H, M), mon1(Id, K, _, _, _, 1), kind(K, _, _, _, _, Dm, _).
% the hero's sheet, after the turn
sheet(str, St) :- abil1(St, _, _).
sheet(dex, Dx) :- abil1(_, Dx, _).
sheet(con, Cn) :- abil1(_, _, Cn).
sheet(str_mod, M) :- abil1(St, _, _), modifier(St, M).
sheet(dex_mod, M) :- abil1(_, Dx, _), modifier(Dx, M).
sheet(con_mod, M) :- abil1(_, _, Cn), modifier(Cn, M).
sheet(class, N) :- hclass(C), class_def(C, N).
sheet(caster, 1) :- hclass(C), caster(C).
sheet(rage, 1) :- hclass(barbarian), hero1(_, _, HP, Max, _, _, _), HP * 2 =< Max, HP > 0.
sheet(blow, D) :- abil1(St, _, _), hclass(C), class_blow(C, B), modifier(St, SM), pack1(_, W), perk_next(might, Mt),
    D is max(1, B + SM + W + Mt).
sheet(guard, G) :- hclass(C), guard_base(C, G0), perk_next(bulwark, B), G is G0 + B.
sheet(bolt, P) :- hclass(C), caster(C), hero1(_, _, _, _, L, _, _), perk_next(storm, F), bolt_of(L, F, P).
sheet(heal, H) :- hclass(C), caster(C), hero1(_, _, _, _, L, _, _), heal_of(L, H).
sheet(pull, R) :- perk_next(pull, R).
sheet(zap, P) :- hclass(wizard), abil1(_, Dx, _), modifier(Dx, DM), hero1(_, _, _, _, L, _, _), P is max(3, 3 + DM + L // 2).
sheet(leap, C) :- hclass(barbarian), feat1(leap, C).
sheet(leap, 0) :- hclass(barbarian), \+ feat1(leap, _).
sheet(fury, F) :- hclass(barbarian), feat1(fury, F).
sheet(fury, 0) :- hclass(barbarian), \+ feat1(fury, _).
sheet(fury_need, N) :- hclass(barbarian), perk_next(whirl, P), N is 2 - P.
sheet(next, N) :- hero1(_, _, _, _, L, _, _), L1 is L + 1, lvl_need(L1, N).
% the food after the turn, and the supplies it makes
food_value1(F, V) :- food1(F, N), food_def(F, _, U, _), V is N * U.
supplies1(S) :- aggregate_all(sum(V), food_value1(_, V), S).
% whether the hero may rest next turn: what is near (as rest_threat, after the turn)
near1(Id) :- mon1(Id, _, X, Y, H, _), H > 0, hpos1(HX, HY), max(abs(X - HX), abs(Y - HY)) =< 6.
near1(Id) :- mon1(Id, _, X, Y, H, _), H > 0, lit(X, Y).
portal_near1 :- portal1(X, Y, _, _), hpos1(HX, HY), room_of(HX, HY, I, J), room_of(X, Y, I, J).
rest_bar(monsters(N)) :- aggregate_all(count, near1(_), N), N > 0.
rest_bar(portal) :- portal_near1.
% what each rest would eat, chosen for the page (as act(rest, K, 0) chooses, from the food after the turn)
auto_plan(K, F, N) :- meal_of1(K, F, N).
% the spellbook after the turn: each spell known, its uses left, of how many
spell_left(Sp, N, M) :- charge1(Sp, N), hero1(_, _, _, _, L, _, _), perk_next(well, Wl), spell_uses(Sp, L, Wl, M).
sheet(choosing, 1) :- pend1(N), N > 0.
size(60, 39).
