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
%
% Shared pieces (use these rather than write a formula or a number again):
%   constants   last_depth, blade_max, near_dist (6), every_other (2), portal_beat (3), burst_dmg (3),
%               summon_base (1000: portal newcomers' ids), bash_dmg, leap_cool, cinder_life, lyd_*
%   functions   blow_by, guard_by, zap_by, fury_by, bolt_of, heal_of, spell_uses (from spell_base),
%               modifier, cell_no (a grid cell's number), meal_pack (the meal search's packings)
%   the turn    still (game over, or a gift to choose: the state stands - X1 :- still, X)
%   the log     log_band(Band, Base): event(Base + Id, E); ids below 2000, the next band 5000 on
%   NPC foes    npc_mon(Id, Who), npc_here(Who, X, Y, HP), anchored(Who), turns(Who), npc_fell, drop
%   companions  ally(Who, X, Y, HP, Mode) and its kin keyed by name; a_active(Who), apos1(Who, X, Y),
%               strikes_ally(Id, Who), victim(Id, V) (whom a monster strikes: hero or a companion),
%               a_hp1, a_fell, a_open/a_safe/a_step (the shared movement) - "the companions", below
%   the level   levels.lp (each level's world, its parameters, what must hold of it); param(Key, V),
%               rcell (a cell with a room), spot (a rolled square of a room's own), here_world -
%               EXTENDING.md "The worlds"

%! app vaults.view
%! view hide atag akey alr pkey lrnd lkey_any cell_no nviol afloor_n afloor atile abox acorr adist tpd ard gedge gadj
%! view hide cstage ccount cave carve creach cfar cstep xkey cbx0 cbx1 cby0 cby1 aterr0 aterr aterr_under lower_terr
%! view hide lfar lstep level_open reached_sq blocked_laid in_view veiled opaque_at on_path scorched burn_dmg
%! view hide src lcand lshade lc light_sum light_ch light light_rgb clear_sq view_range viewer_r own_glow_rgb aurora_d aurora_spill liquid light_sq glow_seen glow_veiled near_floor in_box water_sq fish_pick torch_pick
%! view hide recipe world_line world_name terrain_kind shape_def shape_w
%! view hide ray ray_src ray_stop ray_first ray_last ray_end ray_hits on_sq strikes_first ray1 ray_src1 ray_stop1 ray_first1 past_stop1

:- use_module(library(aggregate)).   % (aggregate_all: built in)

% given by the page: the seed, the hero's class and the action; the state, carried from turn to turn
:- dynamic game/1, cls/1, act/3, purchase/3, eat/2, depth/1, turn/1, hero/7, pack/2, abil/3, mon/6, taken/1, seen/2, over/1,
    cinder/4, portal/4, perk/2, pend/1, charge/2, food/2, feat/2,
    ally/5, ally_star/3, ally_cool/2, ally_gone/2, ally_hold/2, ally_stay/2, order/2,   % (the companions, keyed by
    %   name - Lydia, a summoned creature: below; order(Who, O) given by the page, from the talk)
    learn/1, learnt/1, chill/2,   % (a spell learnt: learn/1 the turn of it, learnt/1 carried; a foe chilled by the frost wisp)
    hostile/1, loot/5, fallen_npc/1, ally_wins/2,
    trod/2,   % (the squares stepped on this level: snow trodden flat)
    warp/1,   % (given by the page's debug menu: a new game on this level - below)
    fish/3,   % (the Drowned Halls' glowing fish, where they swim: light, below)
    goods/2,   % (the special wares bought: armour_up, blade_fine, strong_potion - with the shop, below)
    owns/1, grant/1, plate_store/1, spear_at/3,   % (Corwin's things, Brannoc's second quest's rewards: owns/1 carried,
    %   grant(Item) given by the page the turn the quest ends; the plate's store; where the spear lies - below)
    kept/2, came/1,   % (the levels left, as they were left; came(up): just up the stairs - "the levels kept", below)
    gear/2, spell_light/1.   % (a torch bought: gear(torch, on | off) - held up or put away; the Light spell's turns left)   % (an NPC turned foe: below; hostile/1 given by the page, from the talk)

% ---------------------------------------------------------------- the game's constants
last_depth(5).          % the ember lies on this level
blade_max(3).           % finer blades: at most +3
near_dist(6).           % "near": a monster within so many squares (no rest; Lydia's foes, who chase Lydia)
every_other(2).         % a slow monster acts, and a ranged one backs off, one turn in so many
portal_beat(3).         % a portal sends one turn in so many
burst_dmg(3).           % a fire beetle's burst, to everything round it
summon_base(1000).      % portal newcomers' ids start here (they leave no cinders)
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
guard_base(knight, 2). guard_base(wizard, 0). guard_base(barbarian, 1).   % (her hide armour: 1)
caster(wizard).                  % a spellbook (below); the others cast nothing
class_gear(knight, "longsword", "chain mail and a shield").
class_gear(wizard, "quarterstaff", "robes").
class_gear(barbarian, "great axe", "hide armour").
% the armour each wears from the start (the page's armour slot; armour_up improves whichever it is)
class_armour(knight, chain_mail). class_armour(wizard, robes). class_armour(barbarian, hide).
% what each does that the others cannot
class_feat(knight, "1: raise the shield to a side · 2: shield bash").
class_feat(wizard, "1: a staff bolt, two squares (no spell) · 2: lightning · spellbook").
class_feat(barbarian, "1: leap a square · 2: whirlwind (kills charge it) · rage").
% who each is, in a line (the choice of a hero; two rows: the screen's two lines)
class_tale(knight, 1, "Iron on the shoulders,").    class_tale(knight, 2, "iron in the will.").
class_tale(wizard, 1, "Lean as a winter crow,").    class_tale(wizard, 2, "old tongues in the mouth.").
class_tale(barbarian, 1, "Out of the frozen north,"). class_tale(barbarian, 2, "no mail but old scars.").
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
perk_def(far, barbarian, 2, "Long throw", "your spear flies a square further").
perk_def(hard, barbarian, 2, "Hard throw", "+2 to your spear's throw").
perk_index(might, 1). perk_index(tough, 2). perk_index(pull, 3). perk_index(bulwark, 4). perk_index(slam, 5).
perk_index(whirl, 6). perk_index(thirst, 7). perk_index(storm, 8). perk_index(well, 9).
perk_index(far, 10). perk_index(hard, 11).
% (a gift that needs a thing: offered only while the hero has it - perk_need(Gift, Need), has_now/has_next)
perk_need(far, throwable). perk_need(hard, throwable).
perk_n(P, N) :- perk_def(P, _, _, _, _), aggregate_all(sum(K), perk(P, K), N).
class_ok(any).
class_ok(C) :- hclass(C).

% the sheet's numbers, as pure functions (one formula each, read both for the turn and for the
% sheet after it): a blow (the class, strength, the blade, Heavier blows), the guard (Bulwark),
% the staff bolt (level, quickness), the whirlwind's need (Fury)
blow_by(C, St, W, Mt, D) :- class_blow(C, B), modifier(St, SM), blade_no(W), between(0, 9, Mt), D is max(1, B + SM + W + Mt).
guard_by(C, B, G) :- guard_base(C, G0), between(0, 9, B), G is G0 + B.
zap_by(L, Dx, P) :- level_no(L), modifier(Dx, DM), P is max(3, 3 + DM + L // 2).
fury_by(P, N) :- between(0, 9, P), N is 2 - P.
% now
blow_of(L, W, Mt, D) :- hclass(C), abil(St, _, _), level_no(L), blow_by(C, St, W, Mt, D).
guard(G) :- hclass(C), perk_n(bulwark, B), guard_by(C, B, G0), goods_n(armour_up, A), G is G0 + A, \+ shield_away.
guard(G) :- hclass(C), guard_by(C, 0, G0), shield_away, goods_n(armour_up, A), G is max(0, G0 - 1) + A.   % (no shield: its block and Bulwark gone)
% the spellbook, as D&D has it: the spells a caster knows, each cast so many times between
% rests (more with the level, and with Deep well) - spent, it waits for a rest. The course
% holds ten (their plates and symbols: portraits/spells/); a wizard begins with two
spell_def(lightning, "Lightning", "a bolt along a straight line, four squares at most: it burns every foe on it").
spell_def(heal, "Heal", "an open hand, and the light through it: three hit points back, and two a level").
spell_def(light, "Light", "a cold white light round you for a hundred turns: the weakest shrink from it, and scatter - but strike if you come too close").
spell_def(summon, "Summon", "a word from the deep: one of five creatures comes - the dice choose - and fights beside you on its own for two hundred turns").
known(wizard, lightning). known(wizard, heal). known(wizard, light).
knows(Sp) :- hclass(C), known(C, Sp).
% a spell learnt in the game (Summon: Brannoc's reward, Corwin's spell - quests, below): learn/1 the
% turn of it, learnt/1 from then on (carried); a caster knows it, its uses full at once
knows(Sp) :- hclass(C), caster(C), learnt(Sp).
learn_now(Sp) :- playing, learn(Sp), hclass(C), caster(C), spell_def(Sp, _, _), \+ learnt(Sp), \+ knows(Sp).
learnt1(Sp) :- learnt(Sp), \+ fresh.
learnt1(Sp) :- learn_now(Sp).
spell_act(Sp) :- spell_def(Sp, _, _).
spell_base(summon, 1, 6).   % (Summon: once between rests; twice from the sixth level)
spell_base(lightning, 3, 3). spell_base(heal, 1, 4). spell_base(light, 2, 99).   % (Light: twice between rests, whatever the level)   % (Base + Level // Divisor uses, and one a Deep well)
spell_uses(Sp, L, Wl, U) :- spell_base(Sp, B, Dv), level_no(L), between(0, 3, Wl), U is B + L // Dv + Wl.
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
still :- frozen.     % (the state stands as it is: X1 :- still, X - the game over, or a gift to choose)
still :- choosing.

d(D) :- depth(D).
d(1) :- fresh, \+ warp(_).
% the page's debug menu (warp(K), K a level): the new game begins on level K, the hero already of
% level K + 1 - the hit points, experience and gifts owed of one who got there (the gifts chosen on
% arrival, as at any new level)
d(K) :- fresh, warp(K), last_depth(N), K >= 1, K =< N.
start_lvl(1) :- \+ warp(_).
start_lvl(L) :- warp(K), L is K + 1.
lvl1(L) :- fresh, start_lvl(L).   % (the level after the first step: the gifts owed are offered from it at once)
t(T) :- turn(T).
t(0) :- fresh.
seed(S) :- game(S).

% ---------------------------------------------------------------- dice
% rnd(K, R): a 31-bit hash of the seed and the key K (xorshift and Lehmer rounds) - the turn's rolls;
% lrnd(K, R) the same hash for the level's rolls (its making, its parameters): apart, so a new
% turn's rolls do not touch the level's - the engine keeps the level from turn to turn, unmade
rnd(K, R) :- key(K), seed(S),
    A is (S mod 2147483648 * 7919 + K * 2654435) mod 2147483647 + 1,
    B is A xor ((A << 13) /\ 2147483647), C is B xor (B >> 17), E is C xor ((C << 5) /\ 2147483647),
    F is E * 48271 mod 2147483647, G is F xor (F >> 11), R is G * 48271 mod 2147483647.
lrnd(K, R) :- lkey_any(K), seed(S),
    A is (S mod 2147483648 * 7919 + K * 2654435) mod 2147483647 + 1,
    B is A xor ((A << 13) /\ 2147483647), C is B xor (B >> 17), E is C xor ((C << 5) /\ 2147483647),
    F is E * 48271 mod 2147483647, G is F xor (F >> 11), R is G * 48271 mod 2147483647.
lkey_any(K) :- akey(_, _, _, _, K).
lkey_any(K) :- pkey(_, K).
key(K) :- tkey(_, _, K).
key(K) :- offer_key(_, _, _, K).
% the level's rolls: per depth, attempt, tag and cell (alr: any attempt's; lr: the level's, the attempt kept)
atag(A, T, I, J) :- attempt(A), cell(I, J), between(1, 39, T).
akey(A, T, I, J, K) :- atag(A, T, I, J), d(D), K is 1000000000 + D * 100000000 + A * 10000000 + T * 100000 + I * 100 + J.
alr(A, T, I, J, R) :- akey(A, T, I, J, K), lrnd(K, R).
lr(T, I, J, R) :- chosen(A), alr(A, T, I, J, R).
% a ranged parameter's roll: per depth and parameter (attempt 0)
pkey(Ix, K) :- param_def(_, Ix, _), d(D), K is 1000000000 + D * 100000000 + Ix * 100000.
% the turn's rolls: per turn and slot
tslot(S, 0) :- between(1, 30, S).
tslot(31, Id) :- fish(Id, _, _).   % (a fish's swim)
tkey(S, A, K) :- tslot(S, A), t(T), K is (T mod 9000) * 100000 + S * 1000 + A.
tr(S, A, R) :- tkey(S, A, K), rnd(K, R).
% the gifts offered: per level reached, how many are owed, and the gift
offer_key(L, P, I, K) :- level_no(L), L > 1, between(1, 6, P), perk_index(_, I), K is 1900000000 + L * 10000 + P * 100 + I.

% ---------------------------------------------------------------- the dungeon
% Each level is a world of its own (levels.lp: its name, its numbers, what must hold of it);
% these rules make it. A level is made several times over (attempts, each its own rolls) and
% the first that keeps every constraint is the level - else the one that breaks fewest, named
% by gen_violation/1. Everything after reads only what the kept attempt made: room/6,
% room_tile/2, corr/2, floor/2, room_of/4, center/4, door/2, link/4, start_cell/2, shop_cell/2,
% stair_room/2, rcell/2 (a cell with a room), size/2.
:- include('levels.lp').
:- dynamic pd/3.    % (a depth's own parameters: none yet - pd(Key, Depth, Value))
here_world(W) :- d(D), world(D, W).
recipe_here(R) :- here_world(W), recipe(W, R).     % (its landscape: rooms, caves)
own_param(K) :- d(D), pd(K, D, _).
world_param(K) :- here_world(W), pw(K, W, _).
pval(K, V) :- d(D), pd(K, D, V).
pval(K, V) :- here_world(W), pw(K, W, V), \+ own_param(K).
pval(K, V) :- param_def(K, _, V), here_world(_), \+ own_param(K), \+ world_param(K).
fixed(K, V) :- pval(K, V), integer(V).                    % (a number as given: the grid's, the attempts)
param(K, V) :- fixed(K, V).
param(K, V) :- pval(K, roll(L, H)), param_def(K, Ix, _), pkey(Ix, Kk), lrnd(Kk, R), V is L + R mod (H - L + 1).

% the grid: so many cells, each so many tiles; the map is the grid's size
cell(I, J) :- fixed(grid_w, GW), fixed(grid_h, GH), I1 is GW - 1, J1 is GH - 1, between(0, I1, I), between(0, J1, J).
cell_no(I, J, K) :- cell(I, J), fixed(grid_w, GW), K is J * GW + I.   % (a cell's number, row by row: at most 16 cells)
size(W, H) :- fixed(grid_w, GW), fixed(grid_h, GH), fixed(cell_w, CW), fixed(cell_h, CH), W is GW * CW, H is GH * CH.
attempt(A) :- fixed(attempts, N), between(1, N, A).

% the start: a cell (a corner, where the world says so); the shop beside it, where there is one
start_cell_a(A, I, J) :- param(start_corner, 1), alr(A, 28, 0, 0, R), fixed(grid_w, GW), fixed(grid_h, GH),
    C is R mod 4, I is (C mod 2) * (GW - 1), J is (C // 2) * (GH - 1).
start_cell_a(A, I, J) :- param(start_corner, 0), alr(A, 28, 0, 0, R), fixed(grid_w, GW), fixed(grid_h, GH),
    N is R mod (GW * GH), I is N mod GW, J is N // GW.

% the paths: a random spanning tree of the grid - each cell joined to the one before it on its
% shortest way from the start, the grid's edges weighed by the dice (a different tree each time)
gedge(A, I, J, I2, J, Wt) :- cell(I, J), I2 is I + 1, cell(I2, J), alr(A, 25, I, J, R), Wt is 1 + R mod 9.
gedge(A, I, J, I, J2, Wt) :- cell(I, J), J2 is J + 1, cell(I, J2), alr(A, 26, I, J, R), Wt is 1 + R mod 9.
gadj(A, I, J, I2, J2, Wt) :- gedge(A, I, J, I2, J2, Wt).
gadj(A, I2, J2, I, J, Wt) :- gedge(A, I, J, I2, J2, Wt).
:- table adist(_, _, _, min), apar(_, _, _, min), tpd(_, _, _, _, _, min), ard(_, _, _, min),
    astair_key(_, max), shop_key(_, min), chosen_key(min).
adist(A, I, J, 0) :- start_cell_a(A, I, J).
adist(A, I, J, N) :- adist(A, I0, J0, M), gadj(A, I0, J0, I, J, Wt), N is M + Wt.
apar(A, I, J, C) :- adist(A, I, J, N), N > 0, gadj(A, I0, J0, I, J, Wt), adist(A, I0, J0, M), M + Wt =:= N, cell_no(I0, J0, C).
tlink(A, I, J, I0, J0) :- apar(A, I, J, C), cell_no(I0, J0, C).          % (I, J's parent: I0, J0)
tadj(A, I, J, I2, J2) :- tlink(A, I, J, I2, J2).
tadj(A, I2, J2, I, J) :- tlink(A, I, J, I2, J2).
tpd(A, I, J, I, J, 0) :- attempt(A), cell(I, J).                          % (cells apart along the tree)
tpd(A, I, J, I2, J2, N) :- tpd(A, I, J, I1, J1, M), tadj(A, I1, J1, I2, J2), N is M + 1.
shop_key(A, K) :- param(has_shop, 1), start_cell_a(A, I0, J0), tadj(A, I0, J0, I, J), alr(A, 29, I, J, R), cell_no(I, J, C),
    K is (R mod 97) * 100 + C.
shop_cell_a(A, I, J) :- shop_key(A, K), C is K mod 100, cell_no(I, J, C).
% loops: a second way where it saves most walking (so many, by the world; only where they save
% at least loop_gain cells along the tree)
loop_cand(A, I, J, I2, J2, G) :- gedge(A, I, J, I2, J2, _), \+ tadj(A, I, J, I2, J2), tpd(A, I, J, I2, J2, N), G is N - 1,
    param(loop_gain, LG), G >= LG.
loop_key(A, I, J, I2, J2, K) :- loop_cand(A, I, J, I2, J2, G), alr(A, 6, I, J, R), K is (G * 1000 + R mod 500) * 2 + J2 - J.
loop_rank(A, I, J, I2, J2, Rk) :- loop_key(A, I, J, I2, J2, K), aggregate_all(count, (loop_key(A, _, _, _, _, K2), K2 > K), Rk).
aloop(A, I, J, I2, J2) :- loop_rank(A, I, J, I2, J2, Rk), param(loops, L), Rk < L.
alink(A, I, J, I2, J2) :- tlink(A, I, J, I2, J2).
alink(A, I, J, I2, J2) :- aloop(A, I, J, I2, J2).

% the rooms: in most cells (room_fill; always the start's and the shop's), of random size and
% place in the cell, each its shape (levels.lp: the world's weights); a cell without one is a
% crossing of the corridors (never at a path's end: no corridor leads nowhere)
has_room(A, I, J) :- param(room_fill, F), alr(A, 23, I, J, R), R mod 100 < F.
has_room(A, I, J) :- start_cell_a(A, I, J).
has_room(A, I, J) :- tlink(A, I, J, _, _), \+ tparent(A, I, J).
tparent(A, I, J) :- tlink(A, _, _, I, J).
has_room(A, I, J) :- shop_cell_a(A, I, J).
room_wmax(W) :- param(room_w_max, M), fixed(cell_w, CW), W is min(M, CW - 3).
room_hmax(H) :- param(room_h_max, M), fixed(cell_h, CH), H is min(M, CH - 3).
rroom(A, I, J, X0, Y0, W, H) :- recipe_here(rooms), has_room(A, I, J), alr(A, 1, I, J, R1), alr(A, 2, I, J, R2), alr(A, 3, I, J, R3), alr(A, 4, I, J, R4),
    param(room_w_min, WL), room_wmax(WM), param(room_h_min, HL), room_hmax(HM), fixed(cell_w, CW), fixed(cell_h, CH),
    W is WL + R1 mod (WM - WL + 1), H is HL + R2 mod (HM - HL + 1),
    X0 is I * CW + 1 + R3 mod (CW - 1 - W), Y0 is J * CH + 1 + R4 mod (CH - 1 - H).
own_shapes(W) :- shape_w(W, _, _).
shape_wt(S, Wt) :- here_world(W), shape_w(W, S, Wt).
shape_wt(S, Wt) :- here_world(W), \+ own_shapes(W), shape_w(default, S, Wt).
shape_total(T) :- aggregate_all(sum(Wt), shape_wt(_, Wt), T).
shape_span(S, Lo, Hi) :- shape_wt(S, Wt), shape_def(S, Ix), aggregate_all(sum(W2), (shape_wt(S2, W2), shape_def(S2, Ix2), Ix2 < Ix), Lo),
    Hi is Lo + Wt.
room_shape_a(A, I, J, S) :- recipe_here(rooms), has_room(A, I, J), \+ shop_cell_a(A, I, J), alr(A, 24, I, J, R), shape_total(T), V is R mod T,
    shape_span(S, Lo, Hi), V >= Lo, V < Hi.
room_shape_a(A, I, J, rect) :- shop_cell_a(A, I, J).                       % (Brannoc's counter wants a plain room)
abox(A, I, J, X, Y, DX, DY, W, H) :- rroom(A, I, J, X0, Y0, W, H), X1 is X0 + W - 1, Y1 is Y0 + H - 1,
    between(X0, X1, X), between(Y0, Y1, Y), DX is X - X0, DY is Y - Y0.
% a room's own squares, by its shape (each holds its middle, where the corridors meet)
atile(A, I, J, X, Y) :- abox(A, I, J, X, Y, _, _, _, _), room_shape_a(A, I, J, rect).
atile(A, I, J, X, Y) :- abox(A, I, J, X, Y, DX, DY, W, H), room_shape_a(A, I, J, circle),
    U is 2 * DX - W + 1, V is 2 * DY - H + 1, U * U * H * H + V * V * W * W =< W * W * H * H.
atile(A, I, J, X, Y) :- abox(A, I, J, X, Y, DX, _, W, _), room_shape_a(A, I, J, cross), DX >= W // 3, DX =< W - 1 - W // 3.
atile(A, I, J, X, Y) :- abox(A, I, J, X, Y, _, DY, _, H), room_shape_a(A, I, J, cross), DY >= H // 3, DY =< H - 1 - H // 3.
atile(A, I, J, X, Y) :- abox(A, I, J, X, Y, DX, DY, W, H), room_shape_a(A, I, J, pillars), \+ pillar(DX, DY, W, H).
pillar(DX, DY, W, H) :- abox(_, _, _, _, _, DX, DY, W, H), DX >= 1, DX =< W - 2, DY >= 1, DY =< H - 2,
    DX mod 3 =:= 1, DY mod 3 =:= 1, DX =\= W // 2, DY =\= H // 2.

% corridors: between the middles of joined cells (a room's, or a crossing's), across then down -
% or down then across (bend_vertical)
node(A, I, J, X, Y) :- rroom(A, I, J, X0, Y0, W, H), X is X0 + W // 2, Y is Y0 + H // 2.
node(A, I, J, X, Y) :- recipe_here(rooms), cell(I, J), attempt(A), \+ has_room(A, I, J), alr(A, 3, I, J, R), fixed(cell_w, CW),
    fixed(cell_h, CH), X is I * CW + 2 + R mod (CW - 4), Y is J * CH + 2 + (R // 1024) mod (CH - 4).
node(A, I, J, X, Y) :- recipe_here(caves), cell(I, J), attempt(A), alr(A, 3, I, J, R), fixed(cell_w, CW), fixed(cell_h, CH),
    X is I * CW + 3 + R mod (CW - 6), Y is J * CH + 3 + (R // 1024) mod (CH - 6).
abend(A, I, J, I2, J2, v) :- alink(A, I, J, I2, J2), alr(A, 27, I, J, R), param(bend_vertical, P), R mod 100 < P.
abend(A, I, J, I2, J2, h) :- alink(A, I, J, I2, J2), alr(A, 27, I, J, R), param(bend_vertical, P), R mod 100 >= P.
acorr(A, X, YA) :- abend(A, I, J, I2, J2, h), node(A, I, J, XA, YA), node(A, I2, J2, XB, _),
    X0 is min(XA, XB), X1 is max(XA, XB), between(X0, X1, X).
acorr(A, XB, Y) :- abend(A, I, J, I2, J2, h), node(A, I, J, _, YA), node(A, I2, J2, XB, YB),
    Y0 is min(YA, YB), Y1 is max(YA, YB), between(Y0, Y1, Y).
acorr(A, XA, Y) :- abend(A, I, J, I2, J2, v), node(A, I, J, XA, YA), node(A, I2, J2, _, YB),
    Y0 is min(YA, YB), Y1 is max(YA, YB), between(Y0, Y1, Y).
acorr(A, X, YB) :- abend(A, I, J, I2, J2, v), node(A, I, J, XA, _), node(A, I2, J2, XB, YB),
    X0 is min(XA, XB), X1 is max(XA, XB), between(X0, X1, X).
afloor(A, X, Y) :- atile(A, _, _, X, Y).
afloor(A, X, Y) :- acorr(A, X, Y).
room_a(A, I, J, X0, Y0, W, H) :- rroom(A, I, J, X0, Y0, W, H).
room_a(A, I, J, X0, Y0, W, H) :- recipe_here(caves), has_room(A, I, J), cbx0(A, I, J, X0), cbx1(A, I, J, X1), cby0(A, I, J, Y0),
    cby1(A, I, J, Y1), W is X1 - X0 + 1, H is Y1 - Y0 + 1.

% caves (the Frost Caves): rock eaten into by a cellular automaton - each square open at first by
% chance (cave_fill %), and where the tunnels and caverns are carved (the corridors above, three
% wide; a cavern round each cell's middle, cavern_r across), then ca_steps times over: open where at
% least five of the nine squares round it (itself too) are. The open ground reached from the start
% is the level (the tunnels' middle lines stay open: every cavern is reached); each square belongs
% to its cell's cavern (room_of)
cave_in(X, Y) :- recipe_here(caves), size(W, H), W1 is W - 2, H1 is H - 2, between(1, W1, X), between(1, H1, Y).
xkey(A, X, Y, K) :- attempt(A), cave_in(X, Y), d(D), K is 1000000000 + D * 100000000 + A * 10000000 + 5000000 + X * 100 + Y.
lkey_any(K) :- xkey(_, _, _, K).
carve(A, X, Y) :- recipe_here(caves), acorr(A, X0, Y0), step(DX, DY), X is X0 + DX, Y is Y0 + DY, cave_in(X, Y).
carve(A, X, Y) :- recipe_here(caves), node(A, I, J, NX, NY), has_room(A, I, J), param(cavern_r, Rx), Ry is max(1, Rx - 1), NRx is -Rx, NRy is -Ry,
    between(NRx, Rx, DX), between(NRy, Ry, DY), DX * DX * Ry * Ry + DY * DY * Rx * Rx =< Rx * Rx * Ry * Ry,
    X is NX + DX, Y is NY + DY, cave_in(X, Y).
cstage(0, A, X, Y) :- xkey(A, X, Y, K), lrnd(K, R), param(cave_fill, F), R mod 100 < F.
cstage(0, A, X, Y) :- carve(A, X, Y).
:- table ccount(_, _, _, _, sum).
ccount(S, A, X, Y, N) :- cstage(S, A, X0, Y0), fixed(ca_steps, G), S < G, between(-1, 1, DX), between(-1, 1, DY),
    X is X0 + DX, Y is Y0 + DY, cave_in(X, Y), N = 1.
cstage(S1, A, X, Y) :- ccount(S, A, X, Y, N), N >= 5, fixed(ca_steps, G), S < G, S1 is S + 1.
cave(A, X, Y) :- fixed(ca_steps, G), cstage(G, A, X, Y).
cave(A, X, Y) :- recipe_here(caves), acorr(A, X, Y).
% (reached: as a distance from the start over the steps between open squares - a shortest path,
% which the engine solves as a graph in a few tensor rounds, where a plain search takes a round a step)
cstep(A, X0, Y0, X, Y) :- cave(A, X0, Y0), step(DX, DY), X is X0 + DX, Y is Y0 + DY, cave(A, X, Y).
:- table cfar(_, _, _, min).
cfar(A, X, Y, 0) :- recipe_here(caves), start_cell_a(A, I, J), node(A, I, J, X, Y).
cfar(A, X, Y, D) :- cfar(A, X0, Y0, D0), cstep(A, X0, Y0, X, Y), D is D0 + 1.
creach(A, X, Y) :- cfar(A, X, Y, _).
atile(A, I, J, X, Y) :- creach(A, X, Y), fixed(cell_w, CW), fixed(cell_h, CH), I is X // CW, J is Y // CH.
:- table cbx0(_, _, _, min), cbx1(_, _, _, max), cby0(_, _, _, min), cby1(_, _, _, max).
cbx0(A, I, J, X) :- creach(A, X, Y), fixed(cell_w, CW), fixed(cell_h, CH), I is X // CW, J is Y // CH.
cbx1(A, I, J, X) :- creach(A, X, Y), fixed(cell_w, CW), fixed(cell_h, CH), I is X // CW, J is Y // CH.
cby0(A, I, J, Y) :- creach(A, X, Y), fixed(cell_w, CW), fixed(cell_h, CH), I is X // CW, J is Y // CH.
cby1(A, I, J, Y) :- creach(A, X, Y), fixed(cell_w, CW), fixed(cell_h, CH), I is X // CW, J is Y // CH.

% terrain (levels.lp: lay/5, terrain_def/2): the world lays each kind in patches - a cell with one
% (Percent of cells, by its roll) has an oval of it near its middle, RMin to RMax across, on the
% floor; never on a cell's middle (the start, the stairs, the shop, Lydia stand there); where two
% kinds meet, the one listed first (the lower tag) wins
aterr0(A, X, Y, K) :- here_world(W), lay(W, K, P, R0, R1), terrain_def(K, T), has_room(A, I, J), alr(A, T, I, J, R), R mod 100 < P,
    node(A, I, J, NX, NY), Rx is R0 + (R // 100) mod (R1 - R0 + 1), Ry is max(1, Rx - 1), NRx is -Rx, NRy is -Ry,
    CX is NX + (R // 1000) mod 7 - 3, CY is NY + (R // 10000) mod 5 - 2,
    between(NRx, Rx, DX), between(NRy, Ry, DY), DX * DX * Ry * Ry + DY * DY * Rx * Rx =< Rx * Rx * Ry * Ry,
    X is CX + DX, Y is CY + DY, afloor(A, X, Y), \+ node(A, _, _, X, Y), \+ on_path(A, X, Y, K).
on_path(A, X, Y, K) :- terrain_kind(K, blocks), acorr(A, X, Y).   % (what blocks is never laid on a path: the cells stay joined)
on_path(A, X, Y, K) :- terrain_kind(K, blocks), node(A, _, _, NX, NY), between(-1, 1, DX), between(-1, 1, DY), X is NX + DX, Y is NY + DY.
% (nor beside a cell's middle: room round the start, the stairs, the ember and its warden, Brannoc, Lydia)
aterr0(A, X, Y, K) :- here_world(W), on_paths(W, K), acorr(A, X, Y), \+ atile(A, _, _, X, Y).   % (the paths: bridges ...)
aterr_under(A, X, Y, T) :- aterr0(A, X, Y, K), terrain_def(K, T).
aterr(A, X, Y, K) :- aterr0(A, X, Y, K), terrain_def(K, T), \+ lower_terr(A, X, Y, T).
lower_terr(A, X, Y, T) :- aterr0(A, X, Y, K), terrain_def(K, T), aterr_under(A, X, Y, T2), T2 < T.

% the stairs: in the room with the most rooms between it and the start (along the tree)
ard(A, I, J, 0) :- start_cell_a(A, I, J).
ard(A, I, J, N) :- ard(A, I0, J0, M), tlink(A, I, J, I0, J0), has_room(A, I, J), N is M + 1.
ard(A, I, J, M) :- ard(A, I0, J0, M), tlink(A, I, J, I0, J0), \+ has_room(A, I, J).
astair_key(A, K) :- ard(A, I, J, N), N > 0, has_room(A, I, J), \+ shop_cell_a(A, I, J), cell_no(I, J, C), K is N * 100 + C.
astair(A, I, J) :- astair_key(A, K), C is K mod 100, cell_no(I, J, C).
astair_rooms(A, N) :- astair_key(A, K), N is K // 100.

% what must hold (levels.lp: require/2): an attempt breaks C when C is asked of this level and
% does not hold of it; the attempt kept breaks none, or fewest (and the first of those)
req(C) :- require(all, C).
req(C) :- d(D), require(D, C).
reached(A, I, J) :- start_cell_a(A, SI, SJ), tpd(A, SI, SJ, I, J, _).
unreached(A) :- has_room(A, I, J), \+ reached(A, I, J).
holds(A, connected) :- req(connected), attempt(A), \+ unreached(A).
holds(A, rooms_min(N)) :- req(rooms_min(N)), attempt(A), aggregate_all(count, has_room(A, _, _), C), C >= N.
holds(A, stairs_min_rooms(N)) :- req(stairs_min_rooms(N)), astair_rooms(A, R), R >= N.
holds(A, loops_min(N)) :- req(loops_min(N)), attempt(A), aggregate_all(count, aloop(A, _, _, _, _), C), C >= N.
holds(A, shape_min(S, N)) :- req(shape_min(S, N)), attempt(A), aggregate_all(count, room_shape_a(A, _, _, S), C), C >= N.
holds(A, floor_share(L, H)) :- req(floor_share(L, H)), afloor_n(A, F), size(W, Hm), P is F * 100 // (W * Hm), P >= L, P =< H.
holds(A, shop_room) :- req(shop_room), shop_cell_a(A, _, _).
holds(A, terrain_share(K, L, H)) :- req(terrain_share(K, L, H)), afloor_n(A, F), aggregate_all(count, aterr(A, _, _, K), N),
    P is N * 100 // F, P >= L, P =< H.
afloor_n(A, N) :- attempt(A), aggregate_all(count, afloor(A, _, _), N).
violates(A, C) :- attempt(A), req(C), \+ holds(A, C).
nviol(A, N) :- attempt(A), aggregate_all(count, violates(A, _), N).
chosen_key(K) :- nviol(A, N), K is N * 100 + A.
chosen(A) :- chosen_key(K), A is K mod 100.
% the report (levels.py, the page): the attempt kept, and what it breaks
gen_attempt(A) :- chosen(A).
gen_violation(C) :- chosen(A), violates(A, C).

% the level, as the kept attempt made it
rcell(I, J) :- chosen(A), has_room(A, I, J).
start_cell(I, J) :- chosen(A), start_cell_a(A, I, J).
shop_cell(I, J) :- chosen(A), shop_cell_a(A, I, J).
% a shop beside the start room on the first level (no monsters, no treasure): Brannoc's
npc(brannoc, X, Y) :- shop_cell(I, J), center(I, J, X, Y), \+ npc_foe(brannoc).
room(I, J, X0, Y0, W, H) :- chosen(A), room_a(A, I, J, X0, Y0, W, H).
room_shape(I, J, S) :- chosen(A), room_shape_a(A, I, J, S).
center(I, J, X, Y) :- chosen(A), has_room(A, I, J), node(A, I, J, X, Y).   % (a room's middle: where its corridors meet)
link(I, J, I2, J2) :- chosen(A), alink(A, I, J, I2, J2).
corr(X, Y) :- chosen(A), acorr(A, X, Y), reached_sq(X, Y).
% the floor: the ground the kept attempt made, less what blocks (trees), and of that only what is
% reached from the start (a clump of trees may wall a pocket off: not the level's) - a distance, as
% cfar: the engine's graph path
blocked_laid(X, Y) :- chosen(A), aterr(A, X, Y, K), blocks_kind(K).
blocks_kind(K) :- terrain_kind(K, blocks).
level_open(X, Y) :- chosen(A), afloor(A, X, Y), \+ blocked_laid(X, Y).
lstep(X0, Y0, X, Y) :- level_open(X0, Y0), step(DX, DY), X is X0 + DX, Y is Y0 + DY, level_open(X, Y).
:- table lfar(_, _, min).
lfar(X, Y, 0) :- start(X, Y).
lfar(X, Y, D) :- lfar(X0, Y0, D0), lstep(X0, Y0, X, Y), D is D0 + 1.
reached_sq(X, Y) :- lfar(X, Y, _).
room_tile(X, Y) :- chosen(A), atile(A, _, _, X, Y), reached_sq(X, Y).
room_of(X, Y, I, J) :- chosen(A), atile(A, I, J, X, Y), reached_sq(X, Y).
floor(X, Y) :- room_tile(X, Y).
floor(X, Y) :- corr(X, Y).
laid(X, Y, K) :- chosen(A), aterr(A, X, Y, K), blocks_kind(K).   % (the ground's kind as the level was made: ice, snow ...)
laid(X, Y, K) :- chosen(A), aterr(A, X, Y, K), \+ blocks_kind(K), reached_sq(X, Y).   % (on the floor reached: not a walled-off pocket)
terrain(X, Y, K) :- laid(X, Y, K), \+ flattened(X, Y, K).   % (and as it is now: snow trodden flat is gone)
terrain1(X, Y, K) :- laid(X, Y, K), \+ flattened1(X, Y, K). % (after this turn: for the page)
flattened(X, Y, K) :- trod(X, Y), laid(X, Y, K), terrain_kind(K, packs).
flattened1(X, Y, K) :- trod1(X, Y), laid(X, Y, K), terrain_kind(K, packs).
ground(X, Y, P) :- terrain(X, Y, K), terrain_kind(K, P).   % (what it does: the rules read this, never the kinds)
cdist(I, J, N) :- chosen(A), start_cell_a(A, SI, SJ), tpd(A, SI, SJ, I, J, N).   % (cells from the start, along the paths' tree)
step(DX, DY) :- between(-1, 1, DX), between(-1, 1, DY), DX * DX + DY * DY > 0.
side(0, -1, n). side(0, 1, s). side(1, 0, e). side(-1, 0, w).
door(X, Y) :- recipe_here(rooms), corr(X, Y), \+ room_tile(X, Y), side(DX, DY, _), A is X + DX, B is Y + DY, room_tile(A, B).
door_of(I, J, X, Y) :- door(X, Y), side(DX, DY, _), A is X + DX, B is Y + DY, room_of(A, B, I, J).
nb(A, B, X, Y) :- floor(A, B), step(DX, DY), X is A + DX, Y is B + DY, floor(X, Y).
% the eight directions in turn round the compass (for a sweep: the squares either side of a blow)
ring(0, 1, 0). ring(1, 1, 1). ring(2, 0, 1). ring(3, -1, 1). ring(4, -1, 0). ring(5, -1, -1). ring(6, 0, -1). ring(7, 1, -1).
% a square of a room by a roll (tag T): tried in its bounding box till one is the room's own
% (B = 1: and the three below and right of it too - an ogre's)
spot_tag(T) :- between(12, 17, T).
spot_try(I, J, T, B, Tr, X, Y) :- spot_tag(T), room(I, J, X0, Y0, W, H), lr(T, I, J, R), between(0, 1, B), between(0, 5, Tr),
    Rt is (R + Tr * 97531) * 48271 mod 2147483647, X is X0 + Rt mod (W - B), Y is Y0 + (Rt // 1024) mod (H - B).
spot_ok(I, J, T, 0, Tr, X, Y) :- spot_try(I, J, T, 0, Tr, X, Y), room_tile(X, Y).
spot_ok(I, J, T, 1, Tr, X, Y) :- spot_try(I, J, T, 1, Tr, X, Y), room_tile(X, Y), X1 is X + 1, Y1 is Y + 1,
    room_tile(X1, Y), room_tile(X, Y1), room_tile(X1, Y1).
:- table spot_first(_, _, _, _, min).
spot_first(I, J, T, B, Tr) :- spot_ok(I, J, T, B, Tr, _, _).
spot(I, J, T, B, X, Y) :- spot_first(I, J, T, B, Tr), spot_ok(I, J, T, B, Tr, X, Y).

% portals: in some rooms (not the first, the shop, nor the stairs' room), an old stone gate
% opened onto elsewhere, against the room's top wall - on the square of the top row nearest its
% middle that touches no door (a corridor comes in at a room's middle) - each sends one kind (of
% those at home at this depth), its hit points and how many it sends growing with the depth
portal_room(I, J) :- rcell(I, J), \+ start_cell(I, J), \+ shop_cell(I, J), \+ stair_room(I, J), \+ gang_cell(I, J), lr(19, I, J, R), R mod 3 =:= 0.
stair_room(I, J) :- chosen(A), astair(A, I, J).
near_door(X, Y) :- room_tile(X, Y), step(DX, DY), A is X + DX, B is Y + DY, door(A, B).
:- table portal_pick(_, _, min).
portal_pick(I, J, K) :- portal_room(I, J), room(I, J, X0, Y, W, _), X1 is X0 + W - 1, between(X0, X1, X), room_tile(X, Y), \+ near_door(X, Y),
    K is abs(2 * X - 2 * X0 - W + 1) * 100 + X.
portal_at(X, Y) :- portal_pick(I, J, K), X is K mod 100, room(I, J, _, Y, _, _).
portal_index(X, Y, P) :- portal_at(X, Y), room_of(X, Y, I, J), cell_no(I, J, P).
portal_kind(X, Y, K) :- portal_at(X, Y), room_of(X, Y, I, J), lr(20, I, J, R), pcount(E), Rk is R mod E, prank(K, Rk).
pelig(Name, N) :- elig(Name, N), Name \== beetle, \+ big(Name).   % (a portal sends fighters, not beetles; no ogre fits)
pcount(E) :- aggregate_all(count, pelig(_, _), E).
prank(Name, Rk) :- pelig(Name, N), aggregate_all(count, (pelig(_, M), M < N), Rk).
portal_hp(H) :- d(D), H is 10 + 4 * D.
portal_cap(C) :- d(D), C is 2 + D.          % (then it gutters out)
seal_xp(V) :- d(D), V is 20 + 10 * D.        % (its cinders, sealed)

% the stairs, and the start
stair_xy(X, Y) :- stair_room(I, J), center(I, J, X, Y).
stairs(X, Y) :- stair_xy(X, Y), d(D), last_depth(N), D < N.
start(X, Y) :- start_cell(I, J), center(I, J, X, Y).
% the way back up: where the hero came down (the start) - on the first level the way in has fallen
% in behind the hero (vaults_lore.md: no way back to the surface; the only way out is past the fifth)
up_stairs(X, Y) :- start(X, Y), d(D), D > 1.
fallen_way(X, Y) :- start(X, Y), d(1).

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
kind(warden,   8, 9, 9, 48, 7, 2000).   % (never at random: the ember's guard)
kind(beetle,   9, 1, 4,  5, 2,   15).   % (bursts when slain: below)
kind(brannoc, 10, 9, 9, 30, 6,  150).   % (never at random: an NPC turned foe - below)
kind(lydia,   11, 9, 9, 24, 7,  300).
% what the page calls them, and how they attack
monster(rat, "giant rat", "bites").        monster(kobold, "kobold", "stabs").
monster(spider, "cave spider", "bites").   monster(skeleton, "skeleton", "shoots").
monster(ghoul, "ghoul", "claws").          monster(ogre, "ogre", "clubs").
monster(wraith, "wraith", "touches").      monster(warden, "ember's warden", "strikes").
monster(beetle, "fire beetle", "nips").
monster(brannoc, "old Brannoc", "strikes").   monster(lydia, "samurai", "cuts").
% where each strikes from where it stands - as chess pieces move: along lines (from Min to Max
% squares off, the way clear of walls), or, the spider, a knight's leap; the ogre - big, two
% squares by two - clubs every square round its bulk, every other turn
reach(rat, 1, 1, orth).       reach(kobold, 2, 2, all).     reach(skeleton, 2, 4, diag).
reach(ghoul, 1, 1, all).      reach(wraith, 1, 3, orth).
reach(warden, 1, 2, all).     reach(beetle, 1, 1, orth).
reach(brannoc, 1, 3, all).    reach(lydia, 1, 2, all).
leaper(spider).
slow(ogre).
slow(brannoc).               % (old: every other turn, as the ogre)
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
reach_words(brannoc, "behind his counter, never leaving it: his old spear and crossbow, three squares every way, every other turn").
reach_words(lydia, "the sword: two squares out, every way").
dirs(orth, DX, DY) :- side(DX, DY, _).
dirs(diag, DX, DY) :- step(DX, DY), DX * DY =\= 0.
dirs(all, DX, DY) :- step(DX, DY).
jump(1, 2). jump(2, 1). jump(-1, 2). jump(-2, 1). jump(1, -2). jump(2, -1). jump(-1, -2). jump(-2, -1).

elig(Name, N) :- d(D), kind(Name, N, F, L, _, _, _), F =< D, D =< L.
% monsters_min (levels.lp) to two more per room (more deeper down), of the kinds at home at this depth
mcount(I, J, C) :- rcell(I, J), \+ start_cell(I, J), \+ shop_cell(I, J), \+ gang_cell(I, J), lr(7, I, J, R), d(D), param(monsters_min, M), C is R mod 3 + M + D // 2.
spawn_slot(I, J, K) :- mcount(I, J, C), between(0, 5, K), K < C.
% which kind: by the world's roster (levels.lp: roster/3, weights of the kinds at home at this
% depth), else each kind at home here alike
own_roster(W) :- roster(W, _, _).
kind_w(Name, Wt) :- elig(Name, _), here_world(W), roster(W, Name, Wt).
kind_w(Name, 1) :- elig(Name, _), here_world(W), \+ own_roster(W).
kind_total(T) :- aggregate_all(sum(Wt), kind_w(_, Wt), T).
kind_span(Name, Lo, Hi) :- kind_w(Name, Wt), elig(Name, N), aggregate_all(sum(W2), (kind_w(N2, W2), elig(N2, M), M < N), Lo),
    Hi is Lo + Wt.
spawn_kind(I, J, K, Name) :- spawn_slot(I, J, K), T is 8 + K, lr(T, I, J, R), kind_total(Tt), V is R mod Tt, kind_span(Name, Lo, Hi),
    V >= Lo, V < Hi.
spawn_pos(I, J, K, X, Y) :- spawn_kind(I, J, K, N), \+ big(N), \+ lyd_room(I, J), T is 12 + K, spot(I, J, T, 0, X, Y).
spawn_pos(I, J, K, X, Y) :- spawn_kind(I, J, K, N), big(N), \+ lyd_room(I, J), T is 12 + K, spot(I, J, T, 1, X, Y).
spawn_sq(I, J, K, X, Y) :- spawn_kind(I, J, K, N), spawn_pos(I, J, K, X0, Y0), fp(N, DX, DY), X is X0 + DX, Y is Y0 + DY.
spawn_clash(I, J, K) :- spawn_sq(I, J, K, X, Y), spawn_sq(I, J, K2, X, Y), K2 < K.
spawn_clash(I, J, K) :- spawn_sq(I, J, K, X, Y), stair_xy(X, Y).
spawn_clash(I, J, K) :- spawn_sq(I, J, K, X, Y), boss_at(X, Y).
spawn_clash(I, J, K) :- spawn_sq(I, J, K, X, Y), portal_at(X, Y).
spawn_clash(I, J, K) :- spawn_sq(I, J, K, X, Y), lyd_home(X, Y).
boss_at(X1, Y) :- d(D), last_depth(D), stair_xy(X, Y), X1 is X + 1.
spawn(Id, Name, X, Y, HP) :- spawn_kind(I, J, K, Name), spawn_pos(I, J, K, X, Y), \+ spawn_clash(I, J, K),
    d(D), cell_no(I, J, C), Id is D * 100 + C * 6 + K, kind(Name, _, _, _, HP, _, _).
spawn(599, warden, X, Y, HP) :- boss_at(X, Y), kind(warden, _, _, _, HP, _, _).

% ---------------------------------------------------------------- treasure
% a potion, gold (scarce, and little of it) or (from the second level) a finer blade in some
% rooms; the ember on the fifth
item_roll(I, J, R) :- rcell(I, J), \+ start_cell(I, J), \+ shop_cell(I, J), lr(16, I, J, R).
item_kind(I, J, potion) :- item_roll(I, J, R), R mod 8 < 2.
item_kind(I, J, gold) :- item_roll(I, J, R), M is R mod 8, M >= 2, M < 4.
item_kind(I, J, blade) :- item_roll(I, J, R), R mod 8 =:= 5, d(D), D >= 2.
item_amt(I, J, gold, A) :- item_kind(I, J, gold), lr(18, I, J, R), d(D), A is R mod 8 + 3 + 2 * D.
item_amt(I, J, blade, 1) :- item_kind(I, J, blade).                % (+1 to every blow)
item_amt(I, J, potion, 1) :- item_kind(I, J, potion).
item_kind(I, J, F) :- item_roll(I, J, R), M is R mod 8, M >= 4, M =\= 5, lr(21, I, J, R2), O is R2 mod 10 + 1, food_def(F, _, _, O).   % (food: three rooms in eight)
item_amt(I, J, F, A) :- item_kind(I, J, F), food_def(F, _, _, _), lr(22, I, J, R), A is 1 + R mod 2.
item(Id, K, X, Y, A) :- item_kind(I, J, K), item_amt(I, J, K, A), spot(I, J, 17, 0, X, Y), \+ stair_xy(X, Y), \+ portal_at(X, Y), cell_no(I, J, Id).
item(99, ember, X, Y, 1) :- d(D), last_depth(D), stair_xy(X, Y).
item(Id, K, X, Y, A) :- loot(Id, K, X, Y, A).   % (what a fallen NPC dropped: below)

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
hero_blow(D) :- lvl(L), pack(_, W), perk_n(might, Mt), blow_of(L, W, Mt, D0), rage_bonus(RB), goods_n(blade_fine, F), D is D0 + RB + F.

% what a place sees: what light shows it (light, below) - a square on which enough light falls, or
% within the viewer's own light (own_light: 2 squares in the dark; a torch, the Light spell: more)
% - along a clear line of sight. Monsters notice the hero by the same rule: in the dark, only
% close by; a lit room is seen from its doorway, down a corridor.
viewer(X, Y) :- hpos(X, Y).
viewer(X, Y) :- hpos1(X, Y).
viewer(X, Y) :- lpos(X, Y).
vis(HX, HY, X, Y) :- in_view(HX, HY, X, Y), \+ veiled(HX, HY, X, Y).
% in view: a square lit enough (see_light), as far as view_range, or within the viewer's own light
in_view(HX, HY, X, Y) :- viewer_r(HX, HY, _), light(X, Y, I), floor(X, Y), see_light(T), I >= T, view_range(V), max(abs(X - HX), abs(Y - HY)) =< V.
in_view(HX, HY, X, Y) :- viewer_r(HX, HY, R), NR is -R, between(NR, R, DX), between(NR, R, DY), DX * DX + DY * DY =< R * R + R,
    X is HX + DX, Y is HY + DY, floor(X, Y).
viewer_r(X, Y, R) :- hpos(X, Y), own_r(R).
viewer_r(X, Y, R) :- hpos1(X, Y), own_r(R).
viewer_r(X, Y, R) :- lpos(X, Y), \+ hpos(X, Y), \+ hpos1(X, Y), lyd_dark_sight(R).
lyd_dark_sight(3).   % (Lydia's keen eyes: a square further than the hero in the dark - as far as the shuriken flies)
view_range(12).      % (how far a lit square is seen, down a corridor or across a hall)
% ... along a line of sight: a square is veiled when a square strictly between it and the viewer
% is rock or opaque (trees, undergrowth, steam) - from a corridor, into a lit room through its door
opaque_at(X, Y) :- ground(X, Y, opaque).
veiled(HX, HY, X, Y) :- in_view(HX, HY, X, Y), N is max(abs(X - HX), abs(Y - HY)), N >= 2, N1 is N - 1,
    between(1, N1, K), PX is HX + (2 * (X - HX) * K + N) div (2 * N), PY is HY + (2 * (Y - HY) * K + N) div (2 * N),
    \+ clear_sq(PX, PY).

% ---------------------------------------------------------------- light
% Sources (levels.lp: light_def): wall torches (the cellars), lava, ice and snow (the ground's own
% glow, gone where snow is trodden), fire beetles (while they live), the glowing fish, the ember,
% and aurora over some caverns (the whole cavern, from above). Each lights the floor round it, as
% far as its radius, the less the farther, where nothing stands in the way (rock, what is opaque):
% src(Key, X, Y, Kind), lc(Key, X, Y, Intensity, Kind), summed: light(X, Y, I) for sight and
% light_rgb(X, Y, Flicker, R, G, B) for the page - additive light, 0-255 a channel, a layer for
% what flickers and one for what does not. The hero's own light (a torch, the Light spell) is the
% viewer's radius above, and own_glow_rgb/5 for the page. Everything from the state at the turn's
% start: the light map is apart from the hero's move (a turn late for what moves: a beetle, a fish).
src(t(X, Y), X, Y1, wall_torch) :- wall_torch(X, Y), Y1 is Y + 1.   % (its flame hangs into the room: light from the square below)
src(g(X, Y), X, Y, K) :- terrain(X, Y, K), light_def(K, _, _, _, _, _, _).
src(m(Id), X, Y, K) :- mon(Id, K, X, Y, H, _), H > 0, light_def(K, _, _, _, _, _, _).
src(f(Id), X, Y, fish) :- fish(Id, X, Y).
src(e, X, Y, ember) :- item(99, ember, X, Y, _), \+ taken(99).
% light (and sight) cross floor and liquid - water, lava: a lake does not stop a fish's glow, nor
% your eyes - but not rock, nor what is opaque; and liquid takes light as floor does
liquid(X, Y) :- laid(X, Y, K), terrain_kind(K, liquid).
liquid(X, Y) :- water_sq(X, Y).
light_sq(X, Y) :- floor(X, Y).
light_sq(X, Y) :- liquid(X, Y).
clear_sq(X, Y) :- light_sq(X, Y), \+ opaque_at(X, Y).
lcand(S, X, Y, D2, K) :- src(S, SX, SY, K), light_def(K, R, _, _, _, _, _), R > 0, NR is -R, between(NR, R, DX), between(NR, R, DY),
    D2 is DX * DX + DY * DY, D2 =< R * R + R, X is SX + DX, Y is SY + DY, light_sq(X, Y).
lshade(S, X, Y) :- lcand(S, X, Y, _, _), src(S, SX, SY, _), N is max(abs(X - SX), abs(Y - SY)), N >= 2, N1 is N - 1,
    between(1, N1, K), PX is SX + (2 * (X - SX) * K + N) div (2 * N), PY is SY + (2 * (Y - SY) * K + N) div (2 * N), \+ clear_sq(PX, PY).
lc(S, X, Y, I, K) :- lcand(S, X, Y, D2, K), \+ lshade(S, X, Y), light_def(K, R, P, _, _, _, _), Q is (R + 1) * (R + 1), I is P * (Q - D2) // Q.
lc(a(I, J), X, Y, P, aurora) :- aurora_room(I, J), room_of(X, Y, I, J), light_def(aurora, _, P, _, _, _, _).
% (and past the cavern's edge - in the caves a straight cut through open ground - it fades away
% over aurora_spill squares: no wall of light)
aurora_spill(4).
:- table aurora_d(_, _, _, _, min).
aurora_d(I, J, X, Y, D) :- aurora_room(I, J), room_of(AX, AY, I, J), aurora_spill(S), NS is -S, between(NS, S, DX), between(NS, S, DY),
    X is AX + DX, Y is AY + DY, floor(X, Y), \+ room_of(X, Y, I, J), D is max(abs(DX), abs(DY)).
lc(a(I, J), X, Y, V, aurora) :- aurora_d(I, J, X, Y, D), aurora_spill(S), light_def(aurora, _, P, _, _, _, _), V is P * (S + 1 - D) // (S + 1).
:- table light_sum(_, _, sum), light_ch(_, _, _, _, sum).
light_sum(X, Y, I) :- lc(_, X, Y, I, _).
light(X, Y, I) :- light_sum(X, Y, I0), I is min(100, I0).
light_ch(X, Y, F, 0, V) :- lc(_, X, Y, I, K), light_def(K, _, _, R, _, _, F), V is I * R.
light_ch(X, Y, F, 1, V) :- lc(_, X, Y, I, K), light_def(K, _, _, _, G, _, F), V is I * G.
light_ch(X, Y, F, 2, V) :- lc(_, X, Y, I, K), light_def(K, _, _, _, _, B, F), V is I * B.
light_rgb(X, Y, F, R, G, B) :- light_ch(X, Y, F, 0, VR), light_ch(X, Y, F, 1, VG), light_ch(X, Y, F, 2, VB),
    tone(VR, R), tone(VG, G), tone(VB, B).
% (a soft curve, not a hard cap: much light gathered - a thicket of glowing fungus, a field of lava -
% rises towards full and does not blow out to white; little is kept as it is)
tone(V, C) :- light_ch(_, _, _, _, V), Lin is V // 100, C is min(255, 400 * Lin // (Lin + 300)).
% the glow the page draws: any light at all (floor or liquid) in line of sight of the hero after the
% move, however faint - too dark to make anything out, but light fades into the dark, not off at
% the edge of what is seen
glow_seen(X, Y) :- hpos1(HX, HY), light(X, Y, I), I > 0, view_range(V), max(abs(X - HX), abs(Y - HY)) =< V, \+ glow_veiled(HX, HY, X, Y).
glow_veiled(HX, HY, X, Y) :- hpos1(HX, HY), light(X, Y, _), view_range(V), N is max(abs(X - HX), abs(Y - HY)), N =< V, N >= 2, N1 is N - 1,
    between(1, N1, K), PX is HX + (2 * (X - HX) * K + N) div (2 * N), PY is HY + (2 * (Y - HY) * K + N) div (2 * N), \+ clear_sq(PX, PY).
% the hero's own light: in the dark, own_light; holding a lit torch, or with the Light spell on, more
own_r(R) :- own_light(R0), aggregate_all(max(Rs), own_src_r(Rs), R1), R is max(R0, R1).
own_src_r(0).
own_src(hand_torch) :- gear(torch, on).
own_src(spell) :- spell_light(N), N > 0.
own_src_r(R) :- own_src(K), light_def(K, R, _, _, _, _, _).
% (for the page: the glow round the hero after the move, as light_rgb)
own_glow_rgb(X, Y, F, R, G, B) :- own_src(K), hpos1(HX, HY), light_def(K, Rd, P, CR, CG, CB, F), NR is -Rd, between(NR, Rd, DX), between(NR, Rd, DY),
    D2 is DX * DX + DY * DY, D2 =< Rd * Rd + Rd, X is HX + DX, Y is HY + DY, lit(X, Y), Q is (Rd + 1) * (Rd + 1), I is P * (Q - D2) // Q,
    R is CR * I // 100, G is CG * I // 100, B is CB * I // 100.

% the cellars' wall torches: in most rooms (the start's and the shop's always), on the room's top
% wall - the square above its top row nearest a third of the way along, where no corridor comes in
torch_room(I, J) :- rcell(I, J), here_world(W), torch_rooms(W, _), start_cell(I, J).
torch_room(I, J) :- rcell(I, J), here_world(W), torch_rooms(W, _), shop_cell(I, J).
torch_room(I, J) :- rcell(I, J), here_world(W), torch_rooms(W, P), lr(37, I, J, R), R mod 100 < P.
:- table torch_pick(_, _, min).
torch_pick(I, J, K) :- torch_room(I, J), room(I, J, X0, Y0, W, _), X1 is X0 + W - 1, between(X0, X1, X), Y is Y0 - 1, \+ floor(X, Y),
    room_tile(X, Y0), K is abs(3 * (X - X0) - W) * 100 + X.
wall_torch(X, Y) :- torch_pick(I, J, K), X is K mod 100, room(I, J, _, Y0, _, _), Y is Y0 - 1.
% the Frost Caves' aurora: over some caverns, the sky's light through the ice
aurora_room(I, J) :- rcell(I, J), here_world(W), aurora_rooms(W, P), lr(38, I, J, R), R mod 100 < P.

% the Drowned Halls' glowing fish: by some halls, one each, swimming in the water near it (the
% pools, and the lake round the halls), never more than fish_leash from where it was spawned; it
% lights the floor near it. Not a creature to fight (yet): it neither blocks nor is struck.
lake_world :- here_world(W), edge_drawn(W, water).
near_floor(X, Y) :- lake_world, floor(A, B), between(-2, 2, DX), between(-2, 2, DY), X is A + DX, Y is B + DY, \+ floor(X, Y),
    size(MW, MH), X >= 0, Y >= 0, X < MW, Y < MH.
in_box(X, Y) :- near_floor(X, Y), room(_, _, X0, Y0, W, H), X >= X0, X < X0 + W, Y >= Y0, Y < Y0 + H.
water_sq(X, Y) :- laid(X, Y, water).
water_sq(X, Y) :- near_floor(X, Y), \+ in_box(X, Y), \+ laid(X, Y, _).
:- table fish_pick(_, _, min).
fish_pick(I, J, K) :- rcell(I, J), here_world(W), fish_rooms(W, P), lr(39, I, J, R), R mod 100 < P, center(I, J, CX, CY),
    water_sq(X, Y), D2 is (X - CX) * (X - CX) + (Y - CY) * (Y - CY), D2 =< 100, K is D2 * 10000 + X * 100 + Y.
fish_home(Id, X, Y) :- fish_pick(I, J, K), cell_no(I, J, C), Id is C + 1, X is (K mod 10000) // 100, Y is K mod 100.
fish1(Id, X, Y) :- entering, \+ revisit, fish_home(Id, X, Y).
fish1(Id, X, Y) :- playing, \+ descending, fish(Id, X0, Y0), fish_step(Id, X0, Y0, X, Y).
fish1(Id, X, Y) :- playing, \+ descending, fish(Id, X, Y), \+ fish_moves(Id).
fish1(Id, X, Y) :- still, fish(Id, X, Y).
fish_step(Id, X0, Y0, X, Y) :- fish(Id, X0, Y0), tr(31, Id, R), M is R mod 9, M < 8, ring(M, DX, DY), X is X0 + DX, Y is Y0 + DY,
    water_sq(X, Y), fish_home(Id, HX, HY), fish_leash(L), max(abs(X - HX), abs(Y - HY)) =< L.
fish_moves(Id) :- fish_step(Id, _, _, _, _).
fish_beside(Id) :- fish1(Id, X, Y), hpos1(HX, HY), max(abs(X - HX), abs(Y - HY)) =< 1.

% ---------------------------------------------------------------- the hero's action
% act(move, DX, DY) (into a monster: a blow), act(rest, 0, 0), act(lightning, 0, 0), act(heal, 0, 0),
% act(quaff, 0, 0), act(descend, 0, 0), act(wait, 0, 0); a gift chosen: act(pick, 1..3, 0); and each
% hero's own moves (below): act(block, DX, DY), act(bash, DX, DY) the knight's; act(zap, DX, DY) the
% wizard's; act(leap, DX, DY), act(whirl, 0, 0) the barbarian's (and act(throw, DX, DY), with Corwin's spear)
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
in_way(N) :- target(X, Y), npc(N, X, Y), \+ swapping.   % (walking into someone: they are in the way - T talks, on the page)
% no one blocks the hero's way. One who can move gives way: walked into, they change places with
% the hero, whatever they are doing (a companion: a_swap/1). One who cannot (Brannoc, behind his counter)
% stands only where no way through is blocked: inside a room (a room is at least 6 by 4: there is
% always a way round), off the doors, the squares beside a door, and the stairs - npc_blocking/1
% names one who does not (none: tests/test_vaults_lydia.py checks it, and that the floor stays
% joined without such squares, over many seeds)
gives_way(W) :- ally(W, _, _, _, _).   % (a companion: Lydia, a summoned creature)
fixed_npc(N) :- npc(N, _, _), \+ gives_way(N).
npc_clear(N) :- npc(N, X, Y), room_tile(X, Y), \+ near_door(X, Y), \+ stairs(X, Y).
npc_blocking(N) :- fixed_npc(N), \+ npc_clear(N).
walk(X, Y) :- target(X, Y), floor(X, Y), \+ occupied(X, Y), \+ wading.
walk(X, Y) :- swapping, target(X, Y).   % (into a companion, at your side: you change places)
bumped :- target(X, Y), \+ floor(X, Y).
% the ground (levels.lp: terrain_kind): deep snow (slow) holds every other step into it - on an odd
% turn the step is lost; ice (slides) carries a step on, the same way, while the square under the
% hero is ice and the next is free floor (at most twelve squares). The caves' creatures keep their
% feet on the ice; in snow they too act only every other turn (resting, below)
wading :- target(X, Y), floor(X, Y), \+ occupied(X, Y), ground(X, Y, slow), t(T), T mod 2 =:= 1.
:- table slide_n(max).
slide_n(0) :- walk(_, _).
slide_n(N1) :- slide_n(N), N < 12, walk(X0, Y0), act(move, DX, DY), X is X0 + DX * N, Y is Y0 + DY * N, ground(X, Y, slides),
    X1 is X + DX, Y1 is Y + DY, floor(X1, Y1), \+ occupied(X1, Y1), \+ npc(_, X1, Y1), N1 is N + 1.
slid_to(X, Y) :- walk(X0, Y0), slide_n(N), act(move, DX, DY), X is X0 + DX * N, Y is Y0 + DY * N.
slid(N) :- slide_n(N), N > 0, \+ swapping.
% the squares the hero stands on this turn: where the move ends, and each square of a slide (what
% lies on them is picked up, the cinders within reach of them gathered: a slide misses nothing)
crossed(X, Y) :- hpos1(X, Y).
crossed(X, Y) :- slid(N), walk(X0, Y0), act(move, DX, DY), between(0, N, I), X is X0 + DX * I, Y is Y0 + DY * I.
% ground that packs (snow): stepped on, it is trodden flat - plain ground for the rest of the level
trod1(X, Y) :- trod(X, Y), \+ entering, \+ descending.
trod1(X, Y) :- crossed(X, Y), laid(X, Y, K), terrain_kind(K, packs), \+ descending.

% a blow: on the square walked into - and, the barbarian's axe, the squares either side of it
% round her (all eight, her whirlwind)
blow_sq(X, Y) :- swing, target(X, Y).
blow_sq(X, Y) :- leap_strike(X, Y).
blow_sq(X, Y) :- axe(HX, HY, DX, DY), ring(I, DX, DY), J is (I + 1) mod 8, ring(J, FX, FY), X is HX + FX, Y is HY + FY.
blow_sq(X, Y) :- axe(HX, HY, DX, DY), ring(I, DX, DY), J is (I + 7) mod 8, ring(J, FX, FY), X is HX + FX, Y is HY + FY.
axe(HX, HY, DX, DY) :- hclass(barbarian), blow_dir(DX, DY), hpos(HX, HY).   % (where she swings from, and which way:
axe(MX, MY, DX, DY) :- leap_strike(_, _), leaping(DX, DY), leap_mid(MX, MY).  %  where she stands, or where she lands)
blow_sq(X, Y) :- whirling, step(FX, FY), hpos(HX, HY), X is HX + FX, Y is HY + FY.
blow_on(Id, D) :- blow_sq(X, Y), body(Id, X, Y), hero_blow(D).

% ---------------------------------------------------------------- what flies in a straight line
% A ray: a walk from a square one way along a row, column or diagonal, over the floor (a wall ends
% it), Max squares at most - ray_src(Src, X0, Y0, DX, DY, Max), a row for each way it may go. What
% stops it is its own (ray_stop/3: a monster or an open portal, for every ray; someone in the way,
% for some); ray_first is its nearest stop that way, ray_end where it ends - the first stop, else its
% last square, else where it began (a wall at once). What it strikes on a square is hit_sq/4: each
% monster's body there, or an open portal (on_sq/3) - one clause hurts either (hurt/3 and
% portal_hurt/4, by ray_power/2; a portal's stone drinks half of lightning, stone_half/1).
% Its sources: the staff's bolt (zap: its first stop), lightning (bolt: every square of the line to
% the nearest), Corwin's spear (spear: its first stop) and Lydia's shuriken (lstar: Lydia's own rules
% choose her mark and keep her hurt - her choice reads what the hero's rays fling, so it cannot be
% one of the hero's hits: Datalog's strata are whole predicates).
% The danger marks are the same walk over the state after the turn, ray1/6 and ray_first1/4 (as
% hero1 is hero's: they read mon1, which the turn's rays decide). (A monster's own reach, line/6,
% is not a ray: it is worked out round every monster, where a kind could strike from.)
ray(Src, DX, DY, 1, X, Y) :- ray_src(Src, X0, Y0, DX, DY, _), X is X0 + DX, Y is Y0 + DY, floor(X, Y).
ray(Src, DX, DY, S1, X, Y) :- ray(Src, DX, DY, S, X0, Y0), ray_src(Src, _, _, DX, DY, Mx), S < Mx, S1 is S + 1,
    X is X0 + DX, Y is Y0 + DY, floor(X, Y).
:- table ray_first(_, _, _, min), ray_last(_, _, _, max).
ray_first(Src, DX, DY, S) :- ray(Src, DX, DY, S, X, Y), ray_stop(Src, X, Y).
ray_last(Src, DX, DY, S) :- ray(Src, DX, DY, S, _, _).
ray_end(Src, DX, DY, X, Y) :- ray_first(Src, DX, DY, S), ray(Src, DX, DY, S, X, Y).
ray_end(Src, DX, DY, X, Y) :- ray_last(Src, DX, DY, S), \+ ray_first(Src, DX, DY, _), ray(Src, DX, DY, S, X, Y).
ray_end(Src, DX, DY, X, Y) :- ray_src(Src, X, Y, DX, DY, _), \+ ray(Src, DX, DY, 1, _, _).
on_sq(X, Y, mon(Id)) :- body(Id, X, Y).
on_sq(X, Y, portal) :- portal_on(X, Y).
ray_stop(Src, X, Y) :- ray(Src, _, _, _, X, Y), on_sq(X, Y, _).
% what each strikes: the first stop (the staff's bolt, the spear), or lightning's whole line (below)
strikes_first(zap). strikes_first(spear).
ray_hits(Src, X, Y) :- strikes_first(Src), ray_first(Src, DX, DY, S), ray(Src, DX, DY, S, X, Y).
hit_sq(Src, X, Y, W) :- ray_hits(Src, X, Y), on_sq(X, Y, W).
ray_power(zap, P) :- zap_power(P).
ray_power(bolt, P) :- bolt_power(P).
ray_power(spear, D) :- spear_power(D).
stone_half(bolt).
% the danger marks' walk (below: danger/3), over the state after the turn
ray1(Src, DX, DY, 1, X, Y) :- ray_src1(Src, X0, Y0, DX, DY, _), X is X0 + DX, Y is Y0 + DY, floor(X, Y).
ray1(Src, DX, DY, S1, X, Y) :- ray1(Src, DX, DY, S, X0, Y0), ray_src1(Src, _, _, DX, DY, Mx), S < Mx, S1 is S + 1,
    X is X0 + DX, Y is Y0 + DY, floor(X, Y).
:- table ray_first1(_, _, _, min).
ray_first1(Src, DX, DY, S) :- ray1(Src, DX, DY, S, X, Y), ray_stop1(Src, X, Y).

% ---------------------------------------------------------------- each hero's own moves
% (F and G on the page; a move that is not the hero's does nothing, and the turn passes)
feat_act(knight, block). feat_act(knight, bash). feat_act(wizard, zap). feat_act(barbarian, leap). feat_act(barbarian, whirl).
feat_act(barbarian, throw).   % (Corwin's spear, once she has it: below)
doing(A, DX, DY) :- playing, act(A, DX, DY), hclass(C), feat_act(C, A), \+ shield_off(A).
% a torch held up is in the right hand: the knight's shield goes on his back - no block, no bash,
% a point less guard (the barbarian swings her axe with a torch in the other hand; the wizard too)
shield_away :- hclass(knight), gear(torch, on).
shield_act(block). shield_act(bash).
shield_off(A) :- shield_away, shield_act(A).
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
bash(Id, PX, PY) :- bash_on(Id), mon(Id, K, X, Y, HP, _), \+ heavy(K), bash_force(D), HP > D, bashing(DX, DY),
    PX is X + DX, PY is Y + DY.
thrown(Id, PX, PY) :- bash(Id, PX, PY), floor(PX, PY), \+ occupied(PX, PY).
slammed(Id) :- bash(Id, PX, PY), \+ floor(PX, PY).
slammed(Id) :- bash(Id, PX, PY), portal_on(PX, PY).
crashed(Id, Id2) :- bash(Id, PX, PY), body(Id2, PX, PY).
% Corwin's plate (owns(corwin_plate): a reward of Brannoc's second quest; a knight's): it drinks the
% blows his raised shield stops - the force of each, all but the 1 that gets through (plate_drink) -
% and holds it, up to plate_cap; the next shield bash lets it all out, that much hurt on the square
% bashed and on the two either side of it round him (the shield's own arc), even into empty air. Not
% let out, it cools, a point every turn the shield is not raised. (No more armour than the chain
% mail: guard as ever.) Carried: plate_store/1.
plate_cap(6).
plate_on :- hclass(knight), owns(corwin_plate).
plate_n(N) :- plate_store(N).
plate_n(0) :- \+ plate_store(_).
plate_out(S) :- plate_on, bashing(_, _), plate_n(S), S > 0.   % (let out this turn)
plate_sq(X, Y) :- plate_out(_), bashing(DX, DY), ring(I, DX, DY), arc(M), J is (I + M) mod 8, ring(J, FX, FY), hpos(HX, HY),
    X is HX + FX, Y is HY + FY.
bash_force(D) :- bash_dmg(B), plate_out(S), D is B + S.   % (what the bashed foe takes: does it stand, to be flung?)
bash_force(D) :- bash_dmg(D), \+ plate_out(_).
plate_drink(Id, V) :- plate_on, shielded(Id), mon(Id, K, _, _, _, _), kind(K, _, _, _, _, Dm, _), V is max(0, Dm - 1).
plate_drunk(D) :- plate_on, aggregate_all(sum(V), plate_drink(_, V), D).
plate_kept(0) :- plate_out(_).
plate_kept(S) :- plate_on, plate_n(S), blocking(_, _).
plate_kept(K) :- plate_on, plate_n(S), \+ blocking(_, _), \+ plate_out(_), K is max(0, S - 1).
% the wizard's staff (act(zap, DX, DY)): a small bolt along the line that way, two squares at
% most, the way clear: it strikes the first monster (or portal) on it - no spell spent, less
% than a fighter's blow (3, his quickness and half his level more) - and a small foe it leaves
% standing is knocked a square back, as the knight's shield throws one (into a wall or another:
% more hurt, and it loses its turn)
bash(Id, PX, PY) :- zap_on(Id, P), mon(Id, K, X, Y, HP, _), \+ heavy(K), HP > P, zapping(DX, DY),
    PX is X + DX, PY is Y + DY.
push_dir(DX, DY) :- bashing(DX, DY).   % (which way a foe is flung: for the page)
push_dir(DX, DY) :- zapping(DX, DY).
zap_power(P) :- lvl(L), abil(_, Dx, _), zap_by(L, Dx, P).
zapping(DX, DY) :- doing(zap, DX, DY), step(DX, DY).
zap_reach(2).
ray_src(zap, HX, HY, DX, DY, R) :- zapping(DX, DY), hpos(HX, HY), zap_reach(R).   % (a ray: what flies, above)
zap_at(X, Y) :- ray_hits(zap, X, Y).
zap_on(Id, P) :- hit_sq(zap, _, _, mon(Id)), zap_power(P).
zap_end(X, Y) :- ray_end(zap, _, _, X, Y).   % (where the bolt ends: for the page)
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
% onto a foe: the square beyond taken by a monster (or an open portal), she lands short - on the
% square between, if it is free floor - and her axe comes down on it, a blow as walking into it is
% (her axe's sweep with it)
leap_mid(MX, MY) :- leaping(DX, DY), hpos(HX, HY), MX is HX + DX, MY is HY + DY.
leap_strike(X, Y) :- leaping(DX, DY), hpos(HX, HY), X is HX + 2 * DX, Y is HY + 2 * DY, leap_foe(X, Y),
    leap_mid(MX, MY), floor(MX, MY), \+ occupied(MX, MY).
leap_foe(X, Y) :- body(_, X, Y).
leap_foe(X, Y) :- portal_on(X, Y).
leapt(MX, MY) :- leap_strike(_, _), leap_mid(MX, MY).
% her whirlwind (act(whirl, 0, 0)): the axe round all eight squares - once her kills have charged
% it (two since the last; Fury: one), and then it must charge again
fury_need(N) :- perk_n(whirl, P), fury_by(P, N).
whirling :- doing(whirl, _, _), hclass(barbarian), feat_n(fury, F), fury_need(N), F >= N.
% Corwin's spear (owns(corwin_spear): a reward of Brannoc's second quest; a barbarian's), thrown
% (act(throw, DX, DY)) along the line that way, spear_reach squares (Long throw: a square more each):
% a ray (what flies, above) - it strikes the first monster or open portal on it, for spear_by (4 and
% her strength; Hard throw: 2 more each), and lands where it stops: under the foe, or on its last
% square before a wall (someone in the way, Lydia or Brannoc: at their feet). It lies there
% (spear_at(Depth, X, Y), carried) till she walks over it (or slides, or leaps onto it): in her hand
% again. A wall at once: it stays in her hand, and the turn passes. Left on a level, it stays there.
% Once she has it, the Long and Hard throw gifts are offered (perk_need/2, below).
spear_on :- hclass(barbarian), owns(corwin_spear).
spear_held :- spear_on, \+ spear_at(_, _, _).
spear_reach_by(F, R) :- between(0, 9, F), R is 3 + F.
spear_reach(R) :- perk_n(far, F), spear_reach_by(F, R).
spear_by(St, H, D) :- modifier(St, SM), between(0, 9, H), D is max(1, 4 + SM + 2 * H).
spear_power(D) :- abil(St, _, _), perk_n(hard, H), spear_by(St, H, D).
throwing(DX, DY) :- doing(throw, DX, DY), step(DX, DY), spear_held.
ray_src(spear, HX, HY, DX, DY, R) :- throwing(DX, DY), hpos(HX, HY), spear_reach(R).
ray_stop(spear, X, Y) :- ray(spear, _, _, _, X, Y), npc(_, X, Y).
spear_flies(DX, DY) :- throwing(DX, DY), ray(spear, DX, DY, 1, _, _).
spear_lands(X, Y) :- spear_flies(DX, DY), ray_end(spear, DX, DY, X, Y), \+ npc(_, X, Y).
spear_lands(X, Y) :- spear_flies(DX, DY), ray_end(spear, DX, DY, A, B), npc(_, A, B), X is A - DX, Y is B - DY.
spear_back :- playing, \+ descending, spear_on, spear_at(D, X, Y), d(D), crossed(X, Y).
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
bolt_reach(4).
ray_src(bolt, HX, HY, DX, DY, R) :- casting(lightning), hpos(HX, HY), step(DX, DY), bolt_reach(R).   % (a ray each way)
:- table bolt_pick(min).
bolt_pick(K) :- ray_first(bolt, DX, DY, S), ring(I, DX, DY), K is S * 10 + I.   % (the nearest first stop, round the compass)
bolt_dir(DX, DY) :- bolt_pick(K), I is K mod 10, ring(I, DX, DY).
ray_hits(bolt, X, Y) :- bolt_dir(DX, DY), ray(bolt, DX, DY, _, X, Y).   % (the whole line, through every foe on it)
bolt_sq(X, Y) :- ray_hits(bolt, X, Y).
bolt_power(P) :- lvl(L), perk_n(storm, F), bolt_of(L, F, P).
bolt_on(Id, P) :- hit_sq(bolt, _, _, mon(Id)), bolt_power(P).
fizzle :- casting(lightning), \+ bolt_dir(_, _).
spell_used(heal) :- casting(heal).
spell_used(light) :- casting(light).
spell_used(lightning) :- bolt_dir(_, _).

% what the monsters suffer: each blow, slam, crash and ray - the staff's bolt, lightning, the spear
% (tagged: two of one size still add)
hurt(Id, blow, D) :- blow_on(Id, D).
hurt(Id, bash, D) :- bash_on(Id), bash_dmg(D).
hurt(Id, Src, D) :- hit_sq(Src, _, _, mon(Id)), ray_power(Src, D).   % (zap, bolt, spear: what flies, above)
hurt(Id, slam, B) :- slammed(Id), slam_hurt(B).
hurt(Id, crash, B) :- crashed(Id, _), slam_hurt(B).
hurt(Id2, crashed, B) :- crashed(_, Id2), slam_hurt(B).
hurt(Id, plate, S) :- plate_sq(X, Y), body(Id, X, Y), plate_out(S).   % (Corwin's plate let out: the knight's, above)
hurt(Id, lcut, D) :- l_cut_id(Id), lyd_cut(D).     % (and Lydia's: her sword, her shuriken - below)
hurt(Id, lstar, D) :- l_throw(Id, _, _, _), lyd_star(D).
damaged(Id) :- hurt(Id, _, _).
% and a portal: blows and rays on it; sealed when they reach its hit points
portal_hurt(X, Y, blow, D) :- blow_sq(X, Y), portal_on(X, Y), hero_blow(D).
portal_hurt(X, Y, Src, D) :- hit_sq(Src, X, Y, portal), ray_power(Src, P), \+ stone_half(Src), D is P.
portal_hurt(X, Y, Src, D) :- hit_sq(Src, X, Y, portal), ray_power(Src, P), stone_half(Src), D is P // 2.
portal_hurt(X, Y, bash, D) :- bash_sq(X, Y), portal_on(X, Y), bash_dmg(D).
portal_hurt(X, Y, plate, S) :- plate_sq(X, Y), portal_on(X, Y), plate_out(S).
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
all_hurt(V, burst(B), D) :- burst(B), at_end(B, BX, BY), end_sq(V, X, Y), V \== B, max(abs(X - BX), abs(Y - BY)) =< 1, burst_dmg(D).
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
rest_threat(Id) :- mon(Id, _, X, Y, H, _), H > 0, hpos(HX, HY), near_dist(R), max(abs(X - HX), abs(Y - HY)) =< R.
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
% (two alike: for the rest asked now, from the food now; and for the page, from the food after the
% turn - the second depends on the first, so they cannot be one predicate; they share the packings)
% (the packing knows the worths 1, 2, 3, 4 and 6: a food worth 5 would need a place of its own in it)
worth(V) :- food_def(_, _, V, _).
key_shift(1, 1, 16). key_shift(2, 16, 8). key_shift(3, 128, 8). key_shift(4, 1024, 4). key_shift(6, 4096, 4).
% every packing of a rest of cost C: so many of each worth, T supplies in all (C to C + 5), and its key
meal_pack(C, N1, N2, N3, N4, N6, Key) :- rest_def(_, _, _, C), Mx is C + 5, between(0, Mx, N1),
    M2 is Mx // 2, between(0, M2, N2), M3 is Mx // 3, between(0, M3, N3),
    M4 is Mx // 4, between(0, M4, N4), M6 is Mx // 6, between(0, M6, N6),
    T is N1 + 2 * N2 + 3 * N3 + 4 * N4 + 6 * N6, T >= C, T =< Mx,
    Key is T * 16384 + N6 * 4096 + N4 * 1024 + N3 * 128 + N2 * 16 + N1.
held_worth(V, A) :- rest_asked(_, 0), worth(V), aggregate_all(sum(N), (food(F, N), food_def(F, _, V, _)), A).
:- table meal_key(_, min).
meal_key(K, Key) :- rest_asked(_, 0), rest_def(K, _, _, C), meal_pack(C, N1, N2, N3, N4, N6, Key),
    held_worth(1, A1), N1 =< A1, held_worth(2, A2), N2 =< A2, held_worth(3, A3), N3 =< A3,
    held_worth(4, A4), N4 =< A4, held_worth(6, A6), N6 =< A6.
meal_worth(K, V, N) :- meal_key(K, Key), key_shift(V, D, M), N is (Key // D) mod M.
before_worth(F, B) :- food(F, _), food_def(F, _, V, O), aggregate_all(sum(N2), (food(F2, N2), food_def(F2, _, V, O2), O2 < O), B).
meal_of(K, F, N) :- meal_worth(K, V, M), M > 0, food(F, H), food_def(F, _, V, _), before_worth(F, B),
    N is min(H, max(0, M - B)), N > 0.
held_worth1(V, A) :- seed(_), worth(V), aggregate_all(sum(N), (food1(F, N), food_def(F, _, V, _)), A).
:- table meal_key1(_, min).
meal_key1(K, Key) :- seed(_), rest_def(K, _, _, C), meal_pack(C, N1, N2, N3, N4, N6, Key),
    held_worth1(1, A1), N1 =< A1, held_worth1(2, A2), N2 =< A2, held_worth1(3, A3), N3 =< A3,
    held_worth1(4, A4), N4 =< A4, held_worth1(6, A6), N6 =< A6.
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
quaffing :- playing, act(quaff, _, _), pack(P, _), P > 0, \+ strong_first.
quaff_heal(H) :- quaffing, quaff_heal_by(ordinary, H).
% a strong healing draught (strong_potion, a special ware): 16 back. The same act(quaff) drinks it
% when the wound is deeper than an ordinary potion heals, or no ordinary one is left
quaffing_strong :- playing, act(quaff, _, _), strong_first.
strong_first :- goods_n(strong_potion, S), S > 0, pack(0, _).
strong_first :- goods_n(strong_potion, S), S > 0, pack(P, _), P > 0, hero(_, _, HP, Mx, _, _, _), quaff_heal_by(ordinary, H),
    Mx - HP > H.
quaff_heal_by(ordinary, 8). quaff_heal_by(strong, 16).
quaff_heal(H) :- quaffing_strong, quaff_heal_by(strong, H).
thirst_heal(H) :- hclass(barbarian), perk_n(thirst, N), N > 0, own_kills(K), K > 0, H is 2 * N * K.
heal(rest, H) :- rest_heal(H).
heal(spell, H) :- healing(H).
heal(quaff, H) :- quaff_heal(H).
heal(thirst, H) :- thirst_heal(H).
heal_total(H) :- aggregate_all(sum(X), heal(_, X), H).

% the stairs, either way (from where the hero stands): down (act descend, on the stairs down), or
% back up (act ascend, on the way up - where the hero came down; not on the first level). In the
% rules `descending` is leaving the level by a stair, either way: the turn's state goes as it
% does going down, and the level is kept as it was left (below); going_down and climbing say which
going_down :- playing, act(descend, _, _), hpos(X, Y), stairs(X, Y).
climbing :- playing, act(ascend, _, _), hpos(X, Y), up_stairs(X, Y).
descending :- going_down.
descending :- climbing.

% ---------------------------------------------------------------- the levels kept
% A level is made from the seed and its depth; what the hero changed on it lives in the carried
% state (mon, taken, seen, ...). Leaving it by a stair, that state is kept by depth, in one carried
% relation kept(Depth, Record) - kept(D, left) and a record a row (mon(...), taken(Id), seen(X, Y),
% trod(X, Y), portal(...), fish(...), loot(...); the companions' own, below with them); returning
% (revisit), the level is that record instead of the dice's: the slain stay slain, what was taken
% stays taken, a sealed portal sealed, the map as remembered. The record is used up then (the live
% state is the level again) and written anew at the next leaving; so kept/2 holds the levels other
% than the hero's, and a turn only copies it. The cinders are lost on the stairs (as ever); the
% monsters stay where they were (none follows). came(up): the turn after climbing, the hero arrives
% on the level above's stairs down (arrival/2), else on its start (the way up).
came1(up) :- climbing.
came_up :- arriving, came(up).
arrival(X, Y) :- entering, \+ came_up, start(X, Y).
arrival(X, Y) :- came_up, stair_xy(X, Y).
revisit :- arriving, d(D), kept(D, left).
back_on(D) :- revisit, d(D).
kept1(D, R) :- kept(D, R), \+ back_on(D).
kept1(D, left) :- descending, d(D).
kept1(D, mon(Id, K, X, Y, H, W)) :- descending, d(D), mon(Id, K, X, Y, H, W).
kept1(D, taken(Id)) :- descending, d(D), taken(Id).
kept1(D, seen(X, Y)) :- descending, d(D), seen(X, Y).
kept1(D, trod(X, Y)) :- descending, d(D), trod(X, Y).
kept1(D, portal(X, Y, H, O)) :- descending, d(D), portal(X, Y, H, O).
kept1(D, fish(Id, X, Y)) :- descending, d(D), fish(Id, X, Y).
kept1(D, loot(L, K, X, Y, A)) :- descending, d(D), loot(L, K, X, Y, A).
mon1(Id, K, X, Y, H, W) :- back_on(D), kept(D, mon(Id, K, X, Y, H, W)).
taken1(Id) :- back_on(D), kept(D, taken(Id)).
seen1(X, Y) :- back_on(D), kept(D, seen(X, Y)).
trod1(X, Y) :- back_on(D), kept(D, trod(X, Y)).
portal1(X, Y, H, O) :- back_on(D), kept(D, portal(X, Y, H, O)).
fish1(Id, X, Y) :- back_on(D), kept(D, fish(Id, X, Y)).
loot1(L, K, X, Y, A) :- back_on(D), kept(D, loot(L, K, X, Y, A)).
% (a companion left behind - ally_gone(W, behind): waiting, fighting, told to wait - is kept with
% the level, where it stood, its hit points, its mode and hold; the hero back, it is there again)
kept1(D, ally(W, X, Y, H, M)) :- descending, d(D), ally(W, X, Y, H, M), ally_gone1(W, behind).
kept1(D, ally_hold(W, A)) :- descending, d(D), ally_hold(W, A), ally_gone1(W, behind).
ally1(W, X, Y, H, M) :- back_on(D), kept(D, ally(W, X, Y, H, M)).
ally_hold1(W, A) :- back_on(D), kept(D, ally_hold(W, A)).
ally_back(W, behind) :- back_on(D), kept(D, ally(W, _, _, _, _)).

% where the hero is after the move
moved :- walk(_, _).
moved :- leapt(_, _).
hpos1(X, Y) :- slid_to(X, Y), \+ descending.
hpos1(X, Y) :- leapt(X, Y), \+ descending.
hpos1(X, Y) :- hpos(X, Y), \+ moved, \+ descending.
hpos1(X, Y) :- arrival(X, Y).
picked(Id, K, A) :- playing, \+ descending, crossed(X, Y), item(Id, K, X, Y, A), \+ taken(Id), \+ guarded(K).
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
resting(Id, T) :- mon(Id, K, _, _, _, _), slow(K), t(T), every_other(E), (T + Id) mod E =\= 0.
resting(Id, T) :- mon(Id, _, X, Y, _, _), ground(X, Y, slow), t(T), every_other(E), (T + Id) mod E =\= 0.   % (in deep snow)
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
% (the knight's raised shield: a blow from the side it covers is stopped, all but 1, and the
% striker reels, losing its next turn (wake 2, below) - whence it comes, as
% seen from the hero: the striker's square, or the nearest of an ogre's)
from_dir(Id, SX, SY) :- strikes_hero(Id), mon(Id, K, X, Y, _, _), \+ big(K), hpos1(HX, HY), SX is sign(X - HX), SY is sign(Y - HY),
    SX * SX + SY * SY > 0.
from_dir(Id, SX, SY) :- strikes_hero(Id), mon(Id, K, _, _, _, _), big(K), body(Id, X, Y), hpos1(HX, HY),
    max(abs(X - HX), abs(Y - HY)) =:= 1, SX is X - HX, SY is Y - HY.
shielded(Id) :- from_dir(Id, SX, SY), covers(SX, SY).
felt(Id, D) :- strikes_hero(Id), \+ shielded(Id), mon(Id, K, _, _, _, _), kind(K, _, _, _, _, Dm, _), guard(G), D is max(1, Dm - G).
blast(B, D) :- burst(B), at_end(B, BX, BY), hpos1(HX, HY), max(abs(HX - BX), abs(HY - BY)) =< 1, burst_dmg(D).   % (a burst beside the hero: no guard)
hero_hit(felt(Id), D) :- felt(Id, D).
hero_hit(blast(B), D) :- blast(B, D).
hero_hit(chip(Id), 1) :- shielded(Id).   % (a blow on the raised shield: 1 gets through - no fortress lasts for ever)
hero_hit(heat, D) :- scorched(D).
% heat (burns_near: lava): the hero ending the move beside it - one of the eight squares round - is
% burnt, burn_dmg, no guard against it (the Ember Hall's creatures are its own: it spares them)
burn_dmg(1).
scorched(D) :- playing, \+ descending, hpos1(HX, HY), step(DX, DY), X is HX + DX, Y is HY + DY, ground(X, Y, burns_near), burn_dmg(D).
dmg_taken(D) :- aggregate_all(sum(X), hero_hit(_, X), D).

:- table hd(_, _, min), mbest(_, min), claim(_, _, min).
% (the distances from the hero, out to 24 steps: worked out only on a move that uses them - a
% monster awake, Lydia dodging or catching up, a summoned ally - not on the quiet ones)
hd_need :- mon(_, _, _, _, _, 1).   % (a monster awake: it may step this turn)
hd_need :- l_in_danger.
hd_need :- lmode(ally), l_far.
hd_need :- s_active(_).
hd(X, Y, 0) :- hd_need, playing, \+ descending, hpos1(X, Y).
hd(X, Y, N) :- hd(A, B, M), M < 24, nb(A, B, X, Y), N is M + 1.
mover(Id) :- acting(Id), \+ thrown(Id, _, _), \+ strikes_hero(Id), \+ strikes_an_ally(Id), mon(Id, K, _, _, _, _), \+ anchored(K).
occ_id(Id, X, Y) :- alive(Id), body(Id, X, Y), \+ thrown(Id, _, _).
occ_id(Id, X, Y) :- thrown(Id, X, Y).
occ_now(X, Y) :- occ_id(_, X, Y).
occ_now(X, Y) :- npc(_, X, Y).
occ_now(X, Y) :- newcomer(_, _, X, Y).
occ_now(X, Y) :- portal_on(X, Y).
occ_now(X, Y) :- apos1(_, X, Y).
% (an ogre steps first: its new place, top left square, where all four squares are free of all but
% itself - two ogres wanting one square: the lower id has it - and the others keep off them)
:- table bbest(_, min).
bcand(Id, A, B) :- mover(Id), mon(Id, K, X, Y, _, _), big(K), step(DX, DY), A is X + DX, B is Y + DY, floor(A, B).
bsq(Id, A, B, X, Y) :- bcand(Id, A, B), mon(Id, K, _, _, _, _), fp(K, DX, DY), X is A + DX, Y is B + DY.
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), \+ floor(X, Y).
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), hpos1(X, Y).
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), occ_id(V, X, Y), V \== Id.
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), npc(_, X, Y).
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), apos1(_, X, Y).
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
mbest(Id, K) :- mover(Id), \+ a_chase(Id, _),\+ frightened(Id), mon(Id, Kd, X, Y, _, _), \+ big(Kd), hd(X, Y, N0), nb(X, Y, A, B), open_sq(A, B), hpos1(HX, HY),
    strikes(Kd, A, B, HX, HY), hd(A, B, N), N =< N0, K is N * 100000 + A * 100 + B.
% (a spear, a bow, a spider's leap: caught too close, it backs off to a square it strikes from -
% every other turn: on the others it can be caught)
ranged(K) :- reach(K, Mn, _, _), Mn >= 2.
ranged(K) :- leaper(K).
mbest(Id, K) :- mover(Id), \+ a_chase(Id, _),\+ frightened(Id), mon(Id, Kd, X, Y, _, _), ranged(Kd), t(T), every_other(E), (T + Id) mod E =:= 0, nb(X, Y, A, B), open_sq(A, B), hpos1(HX, HY),
    strikes(Kd, A, B, HX, HY), hd(A, B, N), K is N * 100000 + A * 100 + B.
mbest(Id, K) :- mover(Id), \+ a_chase(Id, _),\+ frightened(Id), mon(Id, Kd, X, Y, _, _), \+ big(Kd), hd(X, Y, N0), nb(X, Y, A, B), open_sq(A, B), hd(A, B, N), N < N0,
    hpos1(HX, HY), \+ strikes(Kd, A, B, HX, HY), K is 10000000 + N * 100000 + A * 100 + B.
% (frightened by the Light: a step that takes it further off, if there is one)
mbest(Id, K) :- mover(Id), \+ a_chase(Id, _),frightened(Id), mon(Id, Kd, X, Y, _, _), \+ big(Kd), hd(X, Y, N0), nb(X, Y, A, B), open_sq(A, B),
    hd(A, B, N), N > N0, K is 20000000 + (99 - N) * 100000 + A * 100 + B.
claim(X, Y, Id) :- mbest(Id, K), X is (K mod 100000) // 100, Y is K mod 100.
mgo(Id, X, Y) :- claim(X, Y, Id).
mgo(Id, X, Y) :- bgo(Id, X, Y).
moving(Id) :- mgo(Id, _, _).
mnext(Id, X, Y) :- mgo(Id, X, Y).
mnext(Id, X, Y) :- thrown(Id, X, Y), alive(Id).
mnext(Id, X, Y) :- alive(Id), mon(Id, _, X, Y, _, _), \+ moving(Id), \+ thrown(Id, _, _).
wake(Id, 1) :- awake_now(Id), \+ shielded(Id).
wake(Id, 0) :- alive(Id), \+ awake_now(Id).
% (its blow on the knight's raised shield: it reels - off balance, it loses its next turn:
% wake 2, neither striking nor stepping, its squares not marked; then it acts again)
wake(Id, 2) :- alive(Id), shielded(Id).

% more of them: a portal sends one of its kind every third turn while the hero is in its room
% (by the turn and where it stands: the page shows it the turn before) - out of its mouth, the
% free square of its room beside it nearest the hero (then the first round the compass). Stand
% in the mouth and nothing comes through; seal the portal (it has hit points: blows and bolts)
% and it sends no more, and leaves cinders; after its number it gutters out by itself
portal_due(X, Y) :- playing, \+ descending, portal_on(X, Y), \+ sealed(X, Y), hpos(HX, HY), room_of(HX, HY, I, J),
    room_of(X, Y, I, J), t(T), portal_beat(Pb), (T + X + Y) mod Pb =:= 0.
:- table mouth_pick(_, _, min), mouth_next_pick(_, _, min).
mouth_pick(X, Y, K) :- portal_due(X, Y), hpos(HX, HY), ring(I, DX, DY), A is X + DX, B is Y + DY, room_tile(A, B),
    \+ body(_, A, B), \+ npc(_, A, B), \+ hpos(A, B), K is max(abs(A - HX), abs(B - HY)) * 10 + I.
mouth(X, Y, A, B) :- mouth_pick(X, Y, K), I is K mod 10, ring(I, DX, DY), A is X + DX, B is Y + DY.
choked(X, Y) :- mouth(X, Y, A, B), hpos1(A, B).
choked(X, Y) :- mouth(X, Y, A, B), thrown(_, A, B).
spawned(X, Y, Id, K, A, B) :- mouth(X, Y, A, B), \+ choked(X, Y), portal(X, Y, _, O), portal_kind(X, Y, K),
    portal_index(X, Y, P), d(D), summon_base(S), Id is S + D * 100 + P * 8 + O.
newcomer(Id, K, A, B) :- spawned(_, _, Id, K, A, B).
sent(X, Y, 1) :- spawned(X, Y, _, _, _, _).
sent(X, Y, 0) :- portal_on(X, Y), \+ spawned(X, Y, _, _, _, _).
guttered(X, Y) :- spawned(X, Y, _, _, _, _), portal(X, Y, _, O), portal_cap(C), O + 1 >= C.
% (for the page: the portals after the turn - where one sends from next turn, and its count)
due_next(X, Y) :- have_hero, \+ frozen, \+ descending, portal1(X, Y, _, _), hpos1(HX, HY), room_of(HX, HY, I, J), room_of(X, Y, I, J),
    turn1(T), portal_beat(Pb), (T + X + Y) mod Pb =:= 0.
mouth_next_pick(X, Y, K) :- due_next(X, Y), hpos1(HX, HY), ring(I, DX, DY), A is X + DX, B is Y + DY, room_tile(A, B),
    \+ mon_at1(A, B), \+ npc(_, A, B), \+ hpos1(A, B), K is max(abs(A - HX), abs(B - HY)) * 10 + I.
next_mouth(X, Y, A, B) :- mouth_next_pick(X, Y, K), I is K mod 10, ring(I, DX, DY), A is X + DX, B is Y + DY.

% ---------------------------------------------------------------- the companions
% Who fights beside the hero on their own: Lydia (below), and a creature the wizard summons (the
% Summon spell, below Lydia). Each is keyed by name; its state, carried from turn to turn:
%   ally(Who, X, Y, HP, Mode)   where it stands ((0, 0): on the stairs, between levels), its hit
%                               points and its mode (Lydia: wait, fight, alone, ally, part; a
%                               summoned one: ally)
%   ally_star(Who, X, Y), ally_cool(Who, C), ally_gone(Who, Why), ally_hold(Who, Away),
%   ally_stay(Who, Turns), ally_wins(Who, N)   - what only some of them have
% and order(Who, O), given by the page from the talk (follow, hold, dismiss). A companion's own
% rules give: a_active(Who) (it acts this turn), apos1(Who, X, Y) (where it is after the move),
% a_max(Who, M), a_guard(Who, G), a_parries(Who) (in guard: every blow on it turned aside), its
% blows as hurt(Id, Tag, D), its next state (ally1 ...). Shared here: the board as a companion reads
% it (foe_reach: where awake monsters strike; a_open, a_safe: the free squares round it; a_foe,
% a_adj: the foes it sees, those beside it), the hero walking into one (a_swap: they change places),
% whom a monster strikes (victim/2: the hero first, else the first companion it reaches by
% ally_rank), whom it closes on (a_chase/2: a companion nearer it than the hero, within six
% squares - the nearest), what a companion takes (a_felt, a_blast: a_dmg), a rest's healing, its hit
% points after the turn (a_hp1) and its fall (a_fell); for the page, ally_now/6 and npc1/3.
% A new companion: its ally_rank row, a_active/apos1/a_max/a_guard and its moves, its next state;
% the page: EXTENDING.md "Companions".
ally_rank(lydia, 1).
ally_rank(W, 2) :- summon_def(W, _, _, _, _, _).
npc(W, X, Y) :- ally(W, X, Y, _, _).
a_swap(W) :- playing, target(X, Y), ally(W, X, Y, _, _), gives_way(W).   % (in any state: waiting, fighting, at your side ...)
swapping :- a_swap(_).
swap_sq(X, Y) :- swapping, hpos(X, Y).   % (where the one walked into goes: the hero's square)
some_ally_active :- a_active(_).
foe_reach(X, Y) :- some_ally_active, mon(Id, K, MX, MY, H, 1), H > 0, \+ resting(Id, _), strikes(K, MX, MY, X, Y).
a_open(W, A, B) :- a_active(W), ally(W, X, Y, _, _), step(DX, DY), A is X + DX, B is Y + DY, floor(A, B), \+ body(_, A, B),
    \+ hpos1(A, B), \+ a_other_npc(W, A, B), \+ portal_on(A, B), \+ newcomer(_, _, A, B), \+ thrown(_, A, B), \+ swap_sq(A, B),
    \+ stairs(A, B).   % (never on the stairs: the hero's way down)
a_other_npc(W, A, B) :- a_active(W), npc(N, A, B), N \== W.
a_safe(W, A, B) :- a_open(W, A, B), \+ foe_reach(A, B).
a_ring(W, A, B, I) :- ally(W, X, Y, _, _), ring(I, DX, DY), A is X + DX, B is Y + DY.
a_foe(W, Id) :- a_active(W), mon(Id, _, X, Y, H, 1), H > 0, a_sees(W, X, Y).
a_adj(W, Id, H) :- a_foe(W, Id), mon(Id, _, _, _, H, _), body(Id, BX, BY), ally(W, LX, LY, _, _), max(abs(LX - BX), abs(LY - BY)) =:= 1.
% whom a monster strikes: the hero, if it reaches the hero (above); else the first companion it
% reaches (where the companion ends the move, from where it stood), by ally_rank - one blow a turn
a_reach(Id, W) :- acting(Id), \+ strikes_hero(Id), mon(Id, K, X, Y, _, _), apos1(W, AX, AY), strikes(K, X, Y, AX, AY).
a_later(Id, W) :- a_reach(Id, W), a_reach(Id, W2), ally_rank(W2, R2), ally_rank(W, R), R2 < R.
strikes_ally(Id, W) :- a_reach(Id, W), \+ a_later(Id, W).
strikes_an_ally(Id) :- strikes_ally(Id, _).
victim(Id, hero) :- strikes_hero(Id).
victim(Id, W) :- strikes_ally(Id, W).
% what it takes: each blow, less its guard (at least 1) - none in guard; a burst beside it
a_felt(W, Id, D) :- strikes_ally(Id, W), \+ a_parries(W), mon(Id, K, _, _, _, _), kind(K, _, _, _, _, Dm, _), a_guard(W, G),
    D is max(1, Dm - G).
a_blast(W, B, D) :- a_active(W), burst(B), at_end(B, BX, BY), apos1(W, LX, LY), max(abs(LX - BX), abs(LY - BY)) =< 1, burst_dmg(D).
a_hit(W, felt(Id), D) :- a_felt(W, Id, D).
a_hit(W, blast(B), D) :- a_blast(W, B, D).
a_dmg(W, D) :- a_active(W), aggregate_all(sum(X), a_hit(W, _, X), D).
% a rest heals a companion too, as much of its hit points as of the hero's
a_heal(W, H) :- a_active(W), camping(1), a_max(W, M), H is M // 4.
a_heal(W, H) :- a_active(W), camping(2), a_max(W, M), H is (M + 1) // 2.
a_heal(W, M) :- a_active(W), camping(3), a_max(W, M).
a_heal_n(W, H) :- a_active(W), aggregate_all(sum(X), a_heal(W, X), H).
a_hp1(W, H) :- a_active(W), ally(W, _, _, H0, _), a_dmg(W, D), a_heal_n(W, Hl), a_max(W, M), H is min(M, H0 - D + Hl).
a_fell(W) :- a_hp1(W, H), H =< 0.
% the monsters close on a companion nearer them than the hero (within six squares; an ogre keeps to
% the hero): the nearest, the first by ally_rank of two as near
:- table a_chase_k(_, min).
a_chase_k(Id, K) :- mover(Id), mon(Id, Kd, X, Y, _, _), \+ big(Kd), apos1(W, LX, LY), hpos1(HX, HY), DL is max(abs(X - LX), abs(Y - LY)),
    DH is max(abs(X - HX), abs(Y - HY)), DL < DH, near_dist(R), DL =< R, ally_rank(W, Rk), K is DL * 10 + Rk.
a_chase(Id, W) :- a_chase_k(Id, K), Rk is K mod 10, ally_rank(W, Rk), apos1(W, _, _).
mbest(Id, K) :- a_chase(Id, W), mon(Id, Kd, X, Y, _, _), nb(X, Y, A, B), open_sq(A, B), apos1(W, LX, LY), strikes(Kd, A, B, LX, LY),
    N is max(abs(A - LX), abs(B - LY)), K is N * 100000 + A * 100 + B.
mbest(Id, K) :- a_chase(Id, W), mon(Id, Kd, X, Y, _, _), nb(X, Y, A, B), open_sq(A, B), apos1(W, LX, LY), \+ strikes(Kd, A, B, LX, LY),
    N0 is max(abs(X - LX), abs(Y - LY)), N is max(abs(A - LX), abs(B - LY)), N < N0, K is 10000000 + N * 100000 + A * 100 + B.
% for the page: each after the turn (where, its hit points, of how many, its mode); where each stands
ally_now(W, X, Y, H, M, Md) :- ally1(W, X, Y, H, Md), X + Y > 0, a_max(W, M).
npc1(N, X, Y) :- npc(N, X, Y), \+ ally(N, _, _, _, _).   % (where each stands after the turn)
npc1(W, X, Y) :- ally1(W, X, Y, _, _), X + Y > 0.

% ---------------------------------------------------------------- Lydia
% A samurai hunting one treasure in the vaults (vaults_lore.md), met on the second level in a
% fight: in a room of its own, a few monsters round about. Lydia waits (the tableau) until the
% hero sees that room, then fights. Help - a blow of the hero's on a foe within four squares of
% Lydia - and Lydia is an ally on that level: follows the hero (within two squares, along the
% hero's flow field) and fights beside. Unhelped, Lydia stays where the fight was. Fallen: gone
% for good (ally_gone(lydia, dead)). Down the stairs as an ally, Lydia comes too as far as the next
% level's first room, says goodbye there (the page opens the talk: parting(lydia)) and is gone
% when the hero acts again (left); any other way, Lydia stays behind (behind).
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
    l_part_pick(min).
lyd_pick(K) :- d(D), lyd_depth(D), rcell(I, J), cdist(I, J, N), N >= 1, \+ stair_room(I, J), \+ portal_room(I, J), \+ shop_cell(I, J),
    cell_no(I, J, C), K is N * 100 + C.
lyd_room(I, J) :- lyd_pick(K), C is K mod 100, cell_no(I, J, C).
lyd_home(X, Y) :- lyd_room(I, J), center(I, J, X, Y).
% (that room's monsters stand round Lydia, two squares off - one square, where the room is too small)
spawn_pos(I, J, K, X, Y) :- lyd_room(I, J), spawn_kind(I, J, K, _), lyd_home(LX, LY), R is (K * 3) mod 8, ring(R, DX, DY),
    X is LX + 2 * DX, Y is LY + 2 * DY, room_tile(X, Y).
spawn_pos(I, J, K, X, Y) :- lyd_room(I, J), spawn_kind(I, J, K, _), lyd_home(LX, LY), R is (K * 3) mod 8, ring(R, DX, DY),
    X2 is LX + 2 * DX, Y2 is LY + 2 * DY, \+ room_tile(X2, Y2), X is LX + DX, Y is LY + DY, room_tile(X, Y).

lpos(X, Y) :- ally(lydia, X, Y, _, _).   % (Lydia's state: ally(lydia, ...) and its kin - the companions, above)
lmode(M) :- ally(lydia, _, _, _, M).
l_acts(fight). l_acts(ally). l_acts(alone).
l_active :- playing, \+ descending, lmode(M), l_acts(M), \+ l_dismiss, \+ l_turns.
a_active(lydia) :- l_active.
a_max(lydia, M) :- lyd_max(M).
a_guard(lydia, G) :- lyd_guard(G).
a_parries(lydia) :- l_stance.
apos1(lydia, X, Y) :- lpos1(X, Y).
l_swap :- a_swap(lydia).

% what Lydia reads of the board (the companions' own, above): where awake monsters strike this turn
% (from where they stand), the free squares round, the foes in sight (awake), the lines to them
l_danger(X, Y) :- l_active, foe_reach(X, Y).
l_other_npc(A, B) :- npc(N, A, B), N \== lydia.
l_open(A, B) :- a_open(lydia, A, B).
l_safe(A, B) :- a_safe(lydia, A, B).
l_ring(A, B, I) :- a_ring(lydia, A, B, I).
a_sees(lydia, X, Y) :- mon(_, _, X, Y, _, _), lpos(LX, LY), vis(LX, LY, X, Y).   % (Lydia sees as the hero does)
l_foe(Id) :- a_foe(lydia, Id).
l_adj(Id, H) :- a_adj(lydia, Id, H).
% (the shuriken's flight: a ray each way, four squares - what flies, with the hero's own moves; it
% stops at a monster or a portal, as every ray does, and at the hero or another in the way)
lyd_reach(4).
ray_src(lstar, X, Y, DX, DY, R) :- l_active, lpos(X, Y), step(DX, DY), lyd_reach(R).
ray_stop(lstar, A, B) :- ray(lstar, _, _, _, A, B), hpos1(A, B).
ray_stop(lstar, A, B) :- ray(lstar, _, _, _, A, B), l_other_npc(A, B).
l_mark(Id, S, DX, DY) :- ray_first(lstar, DX, DY, S), S >= 2, ray(lstar, DX, DY, S, A, B), body(Id, A, B), l_foe(Id).
l_ready :- l_active, \+ ally_cool(lydia, _).
l_in_danger :- lpos(X, Y), l_danger(X, Y).
l_can_dodge :- l_safe(_, _).
l_adj_threat :- l_adj(Id, _), mon(Id, K, MX, MY, _, 1), \+ resting(Id, _), lpos(LX, LY), strikes(K, MX, MY, LX, LY).
l_holds :- \+ ally_star(lydia, _, _).
l_far :- lpos(X, Y), hpos1(HX, HY), D is max(abs(X - HX), abs(Y - HY)), D > 2.
% the squares to step to, each the best of its kind
l_dodge_pick(K) :- l_safe(A, B), l_ring(A, B, I), l_by_foe(A, B, F), hd(A, B, N), K is F * 1000 + min(N, 90) * 10 + I.
l_dodge_pick(K) :- l_safe(A, B), l_ring(A, B, I), l_by_foe(A, B, F), \+ hd(A, B, _), K is F * 1000 + 900 + I.
l_by_foe(A, B, 0) :- l_beside_foe(A, B).   % (beside a foe: a cut next)
l_by_foe(A, B, 1) :- l_safe(A, B), \+ l_beside_foe(A, B).
l_beside_foe(A, B) :- l_safe(A, B), l_foe(Id), body(Id, X, Y), max(abs(X - A), abs(Y - B)) =:= 1.
l_dodge_sq(A, B) :- l_dodge_pick(K), I is K mod 10, l_ring(A, B, I).
l_fetch_pick(K) :- ally_star(lydia, SX, SY), l_safe(A, B), lpos(X, Y), D0 is max(abs(X - SX), abs(Y - SY)), D is max(abs(A - SX), abs(B - SY)), D < D0, l_ring(A, B, I),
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
l_star_lands(X, Y) :- l_throw(_, DX, DY, S), ray(lstar, DX, DY, S, X, Y).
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
% the monsters on Lydia (victim/2, the companions: above): in guard, turned aside (and one beside
% cut back); else for its damage, less Lydia's guard. A rest heals Lydia too (a_heal)
strikes_lyd(Id) :- strikes_ally(Id, lydia).
parried(Id) :- strikes_lyd(Id), l_stance.
countered(Id, D) :- parried(Id), body(Id, BX, BY), lpos1(LX, LY), max(abs(LX - BX), abs(LY - BY)) =:= 1, lyd_cut(D).
l_felt(Id, D) :- a_felt(lydia, Id, D).
l_blast(B, D) :- a_blast(lydia, B, D).
lhp1(H) :- a_hp1(lydia, H).
l_fell :- a_fell(lydia).
% helped: a blow of the hero's on a foe near Lydia
hero_hurt(blow). hero_hurt(bash). hero_hurt(zap). hero_hurt(slam). hero_hurt(crash). hero_hurt(bolt).
hero_hurt(spear). hero_hurt(plate).   % (Corwin's things)
l_helped :- l_active, hurt(Id, T, _), hero_hurt(T), mon(Id, _, X, Y, _, _), lpos(LX, LY), D is max(abs(X - LX), abs(Y - LY)), D =< 4.
l_foes_left :- l_active, mon1(_, _, X, Y, H, _), H > 0, lpos1(LX, LY), D is max(abs(X - LX), abs(Y - LY)), near_dist(R), D =< R.
lmode1(ally) :- l_active, lmode(ally).
lmode1(ally) :- l_active, lmode(M), M \== ally, l_helped.
lmode1(fight) :- l_active, lmode(M), M \== ally, \+ l_helped, l_foes_left.
lmode1(alone) :- l_active, lmode(M), M \== ally, \+ l_helped, \+ l_foes_left.
% the next state
ally1(lydia, X, Y, M, wait) :- entering, d(D), lyd_depth(D), lyd_home(X, Y), lyd_max(M), \+ ally_gone(lydia, _).
ally1(lydia, X, Y, H, wait) :- playing, \+ descending, ally(lydia, _, _, H, wait), l_wait_pos(X, Y), \+ lit(X, Y), \+ l_turns.
ally1(lydia, X, Y, H, fight) :- playing, \+ descending, ally(lydia, _, _, H, wait), l_wait_pos(X, Y), lit(X, Y), \+ l_turns.
l_wait_pos(X, Y) :- ally(lydia, X, Y, _, wait), \+ l_swap.
l_wait_pos(X, Y) :- ally(lydia, _, _, _, wait), l_swap, hpos(X, Y).
ally1(lydia, X, Y, H, M) :- l_active, \+ l_fell, lpos1(X, Y), lhp1(H), lmode1(M).
ally1(lydia, 0, 0, H, part) :- descending, ally(lydia, _, _, H, ally), \+ ally_hold(lydia, _).
ally1(lydia, X, Y, H, part) :- arriving, ally(lydia, 0, 0, H, part), l_part_sq(X, Y).
ally1(lydia, X, Y, H, M) :- still, ally(lydia, X, Y, H, M).
l_part_pick(I) :- arriving, arrival(SX, SY), ring(I, DX, DY), X is SX + DX, Y is SY + DY, room_tile(X, Y).   % (beside where the hero arrives: down or up)
l_part_sq(X, Y) :- l_part_pick(I), ring(I, DX, DY), arrival(SX, SY), X is SX + DX, Y is SY + DY.
ally_gone1(lydia, W) :- ally_gone(lydia, W), \+ ally_back(lydia, W).   % (left behind, and the hero back on that level: there again)
ally_gone1(lydia, hostile) :- l_turns.
ally_gone1(lydia, dead) :- l_fell.
ally_gone1(lydia, behind) :- descending, ally(lydia, _, _, _, M), M \== ally.
ally_gone1(lydia, behind) :- descending, ally(lydia, _, _, _, ally), ally_hold(lydia, _).   % (told to wait here: Lydia waits)
ally_gone1(lydia, left) :- l_dismiss.
ally_gone1(lydia, left) :- playing, ally(lydia, _, _, _, part).
ally_star1(lydia, X, Y) :- l_star_lands(X, Y), \+ l_fell.
ally_star1(lydia, X, Y) :- l_active, \+ l_fell, ally_star(lydia, X, Y), \+ lpos1(X, Y).
ally_star1(lydia, X, Y) :- still, ally_star(lydia, X, Y).
ally_cool1(lydia, C) :- l_stance, \+ l_fell, stance_cool(C).
ally_cool1(lydia, C) :- l_active, \+ l_fell, \+ l_stance, ally_cool(lydia, C0), C is C0 - 1, C > 0.
ally_cool1(lydia, C) :- still, ally_cool(lydia, C).
% for the page: what Lydia did (Lydia after the turn: ally_now/6, the companions)
l_fetched(X, Y) :- l_active, ally_star(lydia, X, Y), lpos1(X, Y).
event(1, l_swap) :- l_swap.
event(1, l_seen) :- playing, \+ descending, ally(lydia, X, Y, _, wait), lit(X, Y).
event(1, l_stance) :- l_stance, \+ parried(_).
event(O, l_cut(K, D)) :- l_cut_id(Id), lyd_cut(D), mon(Id, K, _, _, _, _), log_band(l_cut, Bd), O is Bd + Id.
event(O, l_throw(K, D)) :- l_throw(Id, _, _, _), lyd_star(D), mon(Id, K, _, _, _, _), log_band(l_throw, Bd), O is Bd + Id.
event(1, l_fetch) :- l_fetched(_, _).
event(O, l_parry(K)) :- parried(Id), \+ countered(Id, _), mon(Id, K, _, _, _, _), log_band(l_guard, Bd), O is Bd + Id.
event(O, l_counter(K, D)) :- countered(Id, D), mon(Id, K, _, _, _, _), log_band(l_guard, Bd), O is Bd + Id.
event(O, l_struck(K, D)) :- l_felt(Id, D), mon(Id, K, _, _, _, _), log_band(l_struck, Bd), O is Bd + Id.
event(O, l_blast(D)) :- l_blast(_, _), aggregate_all(sum(X), l_blast(_, X), D), log_band(l_blast, O).
event(O, l_ally) :- lmode1(ally), lmode(M), M \== ally, \+ l_fell, log_band(l_ally, O).
event(O, l_fell) :- l_fell, log_band(l_fell, O).
event(1, parting(lydia)) :- arriving, ally(lydia, 0, 0, _, part).
event(1, l_left) :- playing, ally(lydia, _, _, _, part).
% Told by the talk (vaults.view gives order(lydia, O) - from what you say to Lydia, lydia.lp):
%   dismiss  Lydia goes, for good (ally_gone(lydia, left)): asked first, and you said yes
%   hold     "wait here": Lydia stays (fights where Lydia stands, no longer follows) and waits for
%            you - ally_hold(lydia, Away): Away 1 once you have gone four squares or more; come back
%            beside Lydia then, and Lydia follows again. Down the stairs meanwhile, Lydia stays behind
%   follow   "follow me": Lydia follows again at once
l_dismiss :- playing, order(lydia, dismiss), ally(lydia, _, _, _, M), M \== part.
l_hold_on :- order(lydia, hold), \+ order(lydia, follow).
l_hold_on :- ally_hold(lydia, _), \+ order(lydia, follow), \+ order(lydia, hold).
l_back :- ally_hold(lydia, 1), lpos(X, Y), hpos1(HX, HY), max(abs(X - HX), abs(Y - HY)) =< 1.   % (you came back)
l_stays :- l_active, lmode(ally), l_hold_on, \+ l_back.
l_gone_off :- l_stays, lpos(X, Y), hpos1(HX, HY), max(abs(X - HX), abs(Y - HY)) >= 4.
ally_hold1(lydia, 1) :- l_stays, \+ l_fell, lmode1(ally), ally_hold(lydia, 1).
ally_hold1(lydia, 1) :- l_stays, \+ l_fell, lmode1(ally), l_gone_off.
ally_hold1(lydia, 0) :- l_stays, \+ l_fell, lmode1(ally), \+ ally_hold(lydia, 1), \+ l_gone_off.
ally_hold1(lydia, A) :- still, ally_hold(lydia, A).
l_holding :- ally_hold1(lydia, _).   % (for the page: Lydia waits)
event(1, l_hold) :- l_stays, \+ ally_hold(lydia, _), \+ l_fell.
event(1, l_rejoin) :- l_active, ally_hold(lydia, _), \+ l_stays, \+ l_fell.
event(1, l_dismissed) :- l_dismiss.
% the fight won beside you: an ally, no monster left within six squares (the page: Lydia speaks
% first, once - "Thank you for helping me, stranger.")
l_won :- l_active, lmode1(ally), \+ l_fell, \+ l_foes_left.
% a fight won beside Lydia: the last foe near Lydia falls this turn, Lydia your ally and standing
% (each one: the page passes it to Lydia's talk - talk_attitude.lp, att_game/2)
l_fight_won :- l_won, slain(_).
event(1, l_fight_won) :- l_fight_won.
lwin_n(N) :- ally_wins(lydia, N).
lwin_n(0) :- \+ ally_wins(lydia, _).
ally_wins1(lydia, N1) :- lwin_n(N), l_fight_won, N1 is N + 1.
ally_wins1(lydia, N) :- lwin_n(N), \+ l_fight_won.

% ---------------------------------------------------------------- the Summon spell
% The wizard's Summon (spell_def(summon)) is learnt, not known from the start: Brannoc's reward for
% bringing his brother Corwin home (learn(summon), quests below; learnt/1 from then on). Cast, it
% calls one of five creatures out of the deep - the dice choose, the stronger the rarer - onto a
% free square beside the wizard. It is a companion (above), as Lydia is: it fights beside the hero
% on its own, the monsters strike it and close on it as they do Lydia, a rest heals it, the hero
% walking into it changes places with it, and it follows up and down the stairs. It stays
% summon_stay (200) turns, counted on across levels, then goes back where it came from
% (s_leaves); slain, it is gone. One at a time: cast while one is here, nothing comes and the use
% is kept. Told by the talk (order(Who, O), as Lydia is): hold (it stays where it stands, fighting
% what comes), follow, dismiss. Each its own way of fighting, on the companions' shared moves:
%   ember_imp    small, quick, weak: darts to a square beside a foe and bites in the same move, and
%                the next turn darts back out to a square no monster strikes (ally_cool(W, 1))
%   stone_hound  sturdy: stays at the wizard's side (one square), bites what is beside it (a foe
%                beside the hero first), and steps between the hero and a foe that comes close
%   bone_archer  keeps its distance: a foe beside (or wounded to half, where a foe strikes), it
%                steps back to a safe square; else it shoots
%                the nearest foe two to five squares off along a line, the way clear; cornered, a jab
%   frost_wisp   touches a foe beside it - a little hurt, and the foe is chilled (chill(Id, T): six
%                turns it acts only every other turn, as an ogre does) - one not yet chilled first,
%                drifting to it
%   moss_troll   big, slow and strong: steps only every other turn, wades into the strongest foe in
%                sight (the most hit points) and clubs the strongest beside it
% A summoned creature sees what the hero sees, within six squares of itself (s_sight), and senses
% what is within two squares of it, in the dark too (s_sense).
% summon_def(Kind, Name, HitPoints, Guard, Blow, Weight): the five, the stronger the rarer (Weight: of 100)
summon_def(ember_imp, "ember imp", 8, 0, 2, 34).
summon_def(stone_hound, "stone hound", 28, 2, 3, 26).
summon_def(bone_archer, "bone archer", 12, 0, 3, 20).
summon_def(frost_wisp, "frost wisp", 14, 1, 2, 14).
summon_def(moss_troll, "moss troll", 40, 2, 6, 6).
summon_index(ember_imp, 1). summon_index(stone_hound, 2). summon_index(bone_archer, 3). summon_index(frost_wisp, 4).
summon_index(moss_troll, 5).
summon_stay(200). s_sight(6). s_sense(2). archer_range(5). archer_jab(1). chill_turns(6).
s_leash(ember_imp, 2). s_leash(stone_hound, 1). s_leash(bone_archer, 3). s_leash(frost_wisp, 2). s_leash(moss_troll, 2).
s_bold(stone_hound). s_bold(moss_troll).   % (they step where the monsters strike; the others keep to safe squares)
log_band(s_hit, 125000). log_band(s_blast, 214000). log_band(s_struck, 215000). log_band(s_gone, 296000).
:- dynamic summon_force/1.   % (tests, the fight lab: the creature the spell calls, instead of the dice)
:- table s_spot_pick(min), s_gd(_, _, _, min), s_toward_pick(_, min), s_follow_pick(_, min), s_melee_pick(_, min),
    s_goal_pick(_, min), imp_back_pick(min), imp_dart_pick(min), hound_guard_pick(min), ar_pick(min),
    ar_back_pick(min), s_arrive_pick(min).
is_summon(W) :- summon_def(W, _, _, _, _, _).
% the casting: the dice (turn slot 30), a free square beside the wizard (the first round the compass)
summoning :- casting(summon).
s_here(W) :- ally(W, _, _, _, _), is_summon(W).
summon_busy :- summoning, s_here(_).
s_spot_pick(I) :- summoning, \+ summon_busy, hpos1(HX, HY), ring(I, DX, DY), X is HX + DX, Y is HY + DY, floor(X, Y),
    \+ body(_, X, Y), \+ npc(_, X, Y), \+ portal_on(X, Y), \+ newcomer(_, _, X, Y), \+ stairs(X, Y), \+ thrown(_, X, Y),
    \+ lpos1(X, Y).
s_spot(X, Y) :- s_spot_pick(I), ring(I, DX, DY), hpos1(HX, HY), X is HX + DX, Y is HY + DY.
s_roll(V) :- summoning, \+ summon_force(_), tr(30, 0, R), V is R mod 100.
s_span(W, Lo, Hi) :- summon_def(W, _, _, _, _, Wt), summon_index(W, I),
    aggregate_all(sum(V), (summon_def(W2, _, _, _, _, V), summon_index(W2, I2), I2 < I), Lo), Hi is Lo + Wt.
s_kind(W) :- s_roll(V), s_span(W, Lo, Hi), V >= Lo, V < Hi.
s_kind(W) :- summoning, summon_force(W), is_summon(W).
s_called(W) :- s_kind(W), \+ summon_busy, s_spot(_, _).
summon_none :- summoning, \+ summon_busy, \+ s_spot(_, _).
spell_used(summon) :- s_called(_).
occ_now(X, Y) :- s_spot(X, Y), s_called(_).   % (the monsters keep off the square it comes to)
bfoul(Id, A, B) :- bsq(Id, A, B, X, Y), s_spot(X, Y), s_called(_).
% here: the companion's own (the companions, above)
s_active(W) :- playing, \+ descending, ally(W, X, Y, _, _), is_summon(W), X + Y > 0, \+ order(W, dismiss).
a_active(W) :- s_active(W).
a_max(W, M) :- summon_def(W, _, M, _, _, _).
a_guard(W, G) :- summon_def(W, _, _, G, _, _).
a_sees(W, X, Y) :- s_active(W), mon(_, _, X, Y, _, _), lit(X, Y), ally(W, SX, SY, _, _), s_sight(R), max(abs(X - SX), abs(Y - SY)) =< R.
a_sees(W, X, Y) :- s_active(W), mon(_, _, X, Y, _, _), ally(W, SX, SY, _, _), s_sense(R), max(abs(X - SX), abs(Y - SY)) =< R.
s_free(W) :- s_active(W), \+ a_swap(W).
s_mode1(W, stay) :- s_active(W), order(W, hold).
s_mode1(W, ally) :- s_active(W), order(W, follow), \+ order(W, hold).
s_mode1(W, M) :- s_active(W), ally(W, _, _, _, M), \+ order(W, hold), \+ order(W, follow).
s_roams(W) :- s_free(W), s_mode1(W, ally).   % (told to wait: it fights where it stands)
% the squares round it: free (and not where Lydia steps, who moves first), safe, beside a foe
s_open(W, A, B) :- a_open(W, A, B), \+ lpos1(A, B).
s_safe(W, A, B) :- s_open(W, A, B), \+ foe_reach(A, B).
s_near_foe(W, A, B) :- s_open(W, A, B), a_foe(W, Id), body(Id, X, Y), max(abs(X - A), abs(Y - B)) =< 1.
s_hd(W, A, B, N) :- s_open(W, A, B), hd(A, B, N).
s_hd(W, A, B, 90) :- s_open(W, A, B), \+ hd(A, B, _).
s_fstep(W, A, B) :- s_bold(W), s_open(W, A, B).
s_fstep(W, A, B) :- is_summon(W), \+ s_bold(W), s_safe(W, A, B).
% a step towards its goal (a foe: s_goal/2, each kind's own), on the squares it steps on
s_gd(W, A, B, D) :- s_goal(W, Id), s_open(W, A, B), body(Id, X, Y), D is max(abs(X - A), abs(Y - B)).
s_gd(W, A, B, D) :- s_goal(W, Id), ally(W, A, B, _, _), body(Id, X, Y), D is max(abs(X - A), abs(Y - B)).
s_toward_pick(W, K) :- s_goal(W, _), ally(W, X, Y, _, _), s_gd(W, X, Y, D0), s_fstep(W, A, B), s_gd(W, A, B, D), D < D0,
    a_ring(W, A, B, I), K is D * 10 + I.
s_toward(W, A, B) :- s_toward_pick(W, K), I is K mod 10, a_ring(W, A, B, I).
% following the hero (along the flow field, as Lydia does) when further off than its leash
s_far(W) :- s_roams(W), ally(W, X, Y, _, _), hpos1(HX, HY), s_leash(W, L), max(abs(X - HX), abs(Y - HY)) > L.
s_follow_pick(W, K) :- s_far(W), ally(W, X, Y, _, _), hd(X, Y, N0), s_fstep(W, A, B), hd(A, B, N), N < N0, a_ring(W, A, B, I),
    K is N * 10 + I.
s_follow_pick(W, K) :- s_far(W), ally(W, X, Y, _, _), \+ hd(X, Y, _), hpos1(HX, HY), D0 is max(abs(X - HX), abs(Y - HY)),
    s_fstep(W, A, B), D is max(abs(A - HX), abs(B - HY)), D < D0, a_ring(W, A, B, I), K is D * 10 + I.
s_follow(W, A, B) :- s_follow_pick(W, K), I is K mod 10, a_ring(W, A, B, I).
% the foe beside it it strikes: each kind its own order (s_melee_key), the lowest first
s_melee_pick(W, K) :- s_free(W), a_adj(W, Id, H), s_melee_key(W, Id, H, K0), K is K0 * 10000 + Id.
s_melee(W, Id) :- s_melee_pick(W, K), Id is K mod 10000.
s_melee_key(W, Id, H, K) :- a_adj(W, Id, H), W \== moss_troll, W \== frost_wisp, W \== stone_hound, mon(Id, Kd, _, _, _, _),
    s_beetle_last(Kd, B), K is B + H.                                          % (the weakest: finish it)
s_melee_key(moss_troll, Id, H, K) :- a_adj(moss_troll, Id, H), K is 999 - H.   % (the strongest)
s_melee_key(frost_wisp, Id, H, K) :- a_adj(frost_wisp, Id, H), s_chilled_k(Id, C), K is C * 1000 + 999 - H.   % (not chilled, the strongest)
s_melee_key(stone_hound, Id, H, K) :- a_adj(stone_hound, Id, H), s_by_hero(Id, B), K is B * 1000 + H.   % (beside the hero first)
s_beetle_last(Kd, 0) :- monster(Kd, _, _), Kd \== beetle.
s_beetle_last(beetle, 1000).
s_chilled_k(Id, 1) :- chill(Id, _).
s_chilled_k(Id, 0) :- mon(Id, _, _, _, _, _), \+ chill(Id, _).
s_by_hero(Id, 0) :- s_hero_beside(Id).
s_by_hero(Id, 1) :- a_adj(stone_hound, Id, _), \+ s_hero_beside(Id).
s_hero_beside(Id) :- a_adj(stone_hound, Id, _), body(Id, X, Y), hpos1(HX, HY), max(abs(X - HX), abs(Y - HY)) =< 1.
% the ember imp: back out after a bite; a bite beside; a dart in and a bite; closer, safely
imp_back :- s_free(ember_imp), ally_cool(ember_imp, _).
imp_back_pick(K) :- imp_back, s_safe(ember_imp, A, B), \+ s_near_foe(ember_imp, A, B), a_ring(ember_imp, A, B, I),
    s_hd(ember_imp, A, B, N), K is N * 10 + I.
imp_out(A, B) :- imp_back_pick(K), I is K mod 10, a_ring(ember_imp, A, B, I).
imp_retreat :- imp_out(_, _).
imp_bite :- s_free(ember_imp), \+ imp_retreat, s_melee(ember_imp, _).
imp_dart_pick(K) :- s_free(ember_imp), \+ imp_back, \+ imp_bite, s_open(ember_imp, A, B), a_foe(ember_imp, Id), body(Id, X, Y),
    max(abs(X - A), abs(Y - B)) =:= 1, mon(Id, _, _, _, H, _), a_ring(ember_imp, A, B, I), K is H * 100000 + Id * 10 + I.
imp_dart(Id, A, B) :- imp_dart_pick(K), I is K mod 10, Id is (K // 10) mod 10000, a_ring(ember_imp, A, B, I).
imp_hunts :- s_roams(ember_imp), \+ imp_back, \+ imp_bite, \+ imp_dart_pick(_).
s_goal_pick(ember_imp, K) :- imp_hunts, a_foe(ember_imp, Id), mon(Id, _, X, Y, _, _), ally(ember_imp, SX, SY, _, _),
    K is max(abs(X - SX), abs(Y - SY)) * 10000 + Id.
s_step(ember_imp, A, B) :- imp_out(A, B).
s_step(ember_imp, A, B) :- imp_dart(_, A, B).
s_step(ember_imp, A, B) :- imp_hunts, s_toward(ember_imp, A, B).
s_step(ember_imp, A, B) :- imp_idle, s_follow(ember_imp, A, B).
imp_idle :- s_free(ember_imp), \+ imp_retreat, \+ imp_bite, \+ imp_dart_pick(_), \+ s_toward_pick(ember_imp, _).
s_hit(ember_imp, Id, D) :- imp_bite, s_melee(ember_imp, Id), summon_def(ember_imp, _, _, _, D, _).
s_hit(ember_imp, Id, D) :- imp_dart(Id, _, _), summon_def(ember_imp, _, _, _, D, _).
% the stone hound: a bite beside; else between the hero and a foe within two squares of the hero
hound_bite :- s_melee(stone_hound, _).
hound_guard_pick(K) :- s_roams(stone_hound), \+ hound_bite, hpos1(HX, HY), a_foe(stone_hound, Id), body(Id, X, Y),
    DH is max(abs(X - HX), abs(Y - HY)), DH =< 2, s_open(stone_hound, A, B), max(abs(A - HX), abs(B - HY)) =< 1,
    max(abs(A - X), abs(B - Y)) =:= 1, a_ring(stone_hound, A, B, I), K is DH * 100000 + Id * 10 + I.
hound_guard(A, B) :- hound_guard_pick(K), I is K mod 10, a_ring(stone_hound, A, B, I).
s_step(stone_hound, A, B) :- hound_guard(A, B).
s_step(stone_hound, A, B) :- s_free(stone_hound), \+ hound_bite, \+ hound_guard_pick(_), s_follow(stone_hound, A, B).
s_hit(stone_hound, Id, D) :- s_melee(stone_hound, Id), summon_def(stone_hound, _, _, _, D, _).
% the bone archer: back from a foe beside; a shot along a line (two to five squares, the way clear:
% a ray - what flies in a straight line, above - its arrow stopping at the first in the way, as
% Lydia's throw does, its hurt its own as hers is); cornered, a jab
ar_pressed :- a_adj(bone_archer, _, _).
ar_pressed :- s_free(bone_archer), ally(bone_archer, X, Y, H, _), foe_reach(X, Y), a_max(bone_archer, M), H * 2 =< M.   % (wounded, in reach)
ar_back_pick(K) :- s_free(bone_archer), ar_pressed, s_safe(bone_archer, A, B), \+ s_near_foe(bone_archer, A, B),
    a_ring(bone_archer, A, B, I), s_hd(bone_archer, A, B, N), K is N * 10 + I.
ar_back(A, B) :- ar_back_pick(K), I is K mod 10, a_ring(bone_archer, A, B, I).
ray_src(arrow, X, Y, DX, DY, R) :- s_free(bone_archer), ally(bone_archer, X, Y, _, _), step(DX, DY), archer_range(R).
ray_stop(arrow, A, B) :- ray(arrow, _, _, _, A, B), hpos1(A, B).
ray_stop(arrow, A, B) :- ray(arrow, _, _, _, A, B), npc(N, A, B), N \== bone_archer.
ar_mark(Id, S, DX, DY) :- ray_first(arrow, DX, DY, S), S >= 2, ray(arrow, DX, DY, S, A, B), body(Id, A, B), a_foe(bone_archer, Id).
ar_pick(K) :- s_free(bone_archer), \+ ar_back_pick(_), ar_mark(Id, S, DX, DY), ring(I, DX, DY), K is S * 100000 + I * 10000 + Id.
ar_shot(Id, DX, DY, S) :- ar_pick(K), S is K // 100000, I is (K // 10000) mod 10, ring(I, DX, DY), Id is K mod 10000.
ar_jab :- s_free(bone_archer), \+ ar_back_pick(_), \+ ar_pick(_), s_melee(bone_archer, _).
s_step(bone_archer, A, B) :- ar_back(A, B).
s_step(bone_archer, A, B) :- s_free(bone_archer), \+ ar_back_pick(_), \+ ar_pick(_), \+ ar_jab, s_follow(bone_archer, A, B).
s_hit(bone_archer, Id, D) :- ar_shot(Id, _, _, _), summon_def(bone_archer, _, _, _, D, _).
s_hit(bone_archer, Id, D) :- ar_jab, s_melee(bone_archer, Id), archer_jab(D).
% the frost wisp: a touch beside (it chills); else drifting to a foe not yet chilled
wisp_touch :- s_melee(frost_wisp, _).
wisp_drifts :- s_roams(frost_wisp), \+ wisp_touch.
s_goal_pick(frost_wisp, K) :- wisp_drifts, a_foe(frost_wisp, Id), \+ chill(Id, _), mon(Id, _, X, Y, _, _),
    ally(frost_wisp, SX, SY, _, _), K is max(abs(X - SX), abs(Y - SY)) * 10000 + Id.
s_step(frost_wisp, A, B) :- wisp_drifts, s_toward(frost_wisp, A, B).
s_step(frost_wisp, A, B) :- s_free(frost_wisp), \+ wisp_touch, \+ s_toward_pick(frost_wisp, _), s_follow(frost_wisp, A, B).
s_hit(frost_wisp, Id, D) :- s_melee(frost_wisp, Id), summon_def(frost_wisp, _, _, _, D, _).
s_chills(Id) :- s_hit(frost_wisp, Id, _).
% the moss troll: clubs the strongest beside it; steps (one turn in two) towards the strongest in sight
troll_club :- s_melee(moss_troll, _).
troll_moves :- s_free(moss_troll), t(T), every_other(E), T mod E =:= 0.
troll_wades :- troll_moves, s_roams(moss_troll), \+ troll_club.
s_goal_pick(moss_troll, K) :- troll_wades, a_foe(moss_troll, Id), mon(Id, _, _, _, H, _), K is (999 - H) * 10000 + Id.
s_step(moss_troll, A, B) :- troll_wades, s_toward(moss_troll, A, B).
s_step(moss_troll, A, B) :- troll_moves, \+ troll_club, \+ s_toward_pick(moss_troll, _), s_follow(moss_troll, A, B).
s_hit(moss_troll, Id, D) :- troll_club, s_melee(moss_troll, Id), summon_def(moss_troll, _, _, _, D, _).
s_goal(W, Id) :- s_goal_pick(W, K), Id is K mod 10000.
% what it does to the monsters, where it is after the move
hurt(Id, summon, D) :- s_hit(_, Id, D).
s_moves(W) :- s_step(W, _, _).
apos1(W, X, Y) :- s_step(W, X, Y).
apos1(W, X, Y) :- s_active(W), a_swap(W), hpos(X, Y).
apos1(W, X, Y) :- s_free(W), \+ s_moves(W), ally(W, X, Y, _, _).
% the frost: a chilled foe acts every other turn only (resting), six turns
chill1(Id, T) :- s_chills(Id), alive(Id), chill_turns(T).
chill1(Id, T1) :- playing, \+ descending, chill(Id, T), T > 1, \+ s_chills(Id), alive(Id), T1 is T - 1.
chill1(Id, T) :- still, chill(Id, T).
resting(Id, T) :- chill(Id, C), C > 0, mon(Id, _, _, _, _, _), t(T), every_other(E), (T + Id) mod E =\= 0.
rests_next(Id) :- chill1(Id, _), mon1(Id, _, _, _, _, _), turn1(T), every_other(E), (T + Id) mod E =\= 0.
% the next state: here (unless slain, or its time is up), come; up or down the stairs with the hero
% (whatever it was told: it is bound to the wizard, not to the level - never kept with a level) and
% placed beside where the hero arrives, following again; still. Its turns count on across levels
s_leaves(W) :- s_active(W), ally_stay(W, T), T =< 1, \+ a_fell(W).
ally1(W, X, Y, H, M) :- s_active(W), \+ a_fell(W), \+ s_leaves(W), apos1(W, X, Y), a_hp1(W, H), s_mode1(W, M).
ally1(W, X, Y, H, ally) :- s_called(W), s_spot(X, Y), summon_def(W, _, H, _, _, _).
ally1(W, 0, 0, H, M) :- descending, ally(W, _, _, H, M), is_summon(W).
ally1(W, X, Y, H, ally) :- arriving, ally(W, 0, 0, H, _), is_summon(W), s_arrive_sq(X, Y).
ally1(W, X, Y, H, M) :- still, ally(W, X, Y, H, M), is_summon(W).
s_arrive_pick(I) :- arriving, s_here(_), arrival(SX, SY), ring(I, DX, DY), X is SX + DX, Y is SY + DY, room_tile(X, Y),
    \+ l_part_sq(X, Y), \+ stairs(X, Y).
s_arrive_sq(X, Y) :- s_arrive_pick(I), ring(I, DX, DY), arrival(SX, SY), X is SX + DX, Y is SY + DY.
ally_stay1(W, T) :- s_called(W), summon_stay(T).
ally_stay1(W, T1) :- s_active(W), \+ a_fell(W), \+ s_leaves(W), ally_stay(W, T), T1 is T - 1.
ally_stay1(W, T) :- descending, ally_stay(W, T), s_here(W).
ally_stay1(W, T) :- arriving, ally_stay(W, T).
ally_stay1(W, T) :- still, ally_stay(W, T).
ally_cool1(ember_imp, 1) :- s_hit(ember_imp, _, _), \+ a_fell(ember_imp), \+ s_leaves(ember_imp).
ally_cool1(W, C) :- still, ally_cool(W, C), is_summon(W).
% the log
event(1, summoned(W)) :- s_called(W).
event(1, summon_busy(W)) :- summon_busy, s_here(W).
event(1, summon_none) :- summon_none.
event(1, learnt(Sp)) :- learn_now(Sp).
event(O, s_hit(W, K, D)) :- s_hit(W, Id, D), mon(Id, K, _, _, _, _), log_band(s_hit, Bd), O is Bd + Id.
event(O, s_struck(W, K, D)) :- a_felt(W, Id, D), is_summon(W), mon(Id, K, _, _, _, _), log_band(s_struck, Bd), O is Bd + Id.
event(O, s_blast(W, D)) :- a_blast(W, _, _), is_summon(W), aggregate_all(sum(X), a_blast(W, _, X), D), log_band(s_blast, O).
event(O, s_fell(W)) :- a_fell(W), is_summon(W), log_band(s_gone, O).
event(O, s_leaves(W)) :- s_leaves(W), log_band(s_gone, O).
event(1, s_swap(W)) :- a_swap(W), is_summon(W).
event(1, s_dismissed(W)) :- playing, order(W, dismiss), s_here(W).
event(1, s_hold(W)) :- s_active(W), order(W, hold), ally(W, _, _, _, ally).
event(1, s_follow(W)) :- s_active(W), order(W, follow), ally(W, _, _, _, stay).

% ---------------------------------------------------------------- cinders, experience and levels
% the slain leave cinders where they fell - their experience, gathered by walking over them
% (Cinder pull: from a square or two off); left behind on the stairs, they are lost
cinder_life(4).   % (cinders burn out: so many turns, then gone - a fresh one on the square: the count again)
cinder_part(X, Y, old, V) :- cinder(X, Y, V, _), playing, \+ descending.
% (one that came through a portal leaves none: a portal is not to be farmed - seal it instead)
summoned(Id) :- mon(Id, _, _, _, _, _), summon_base(S), Id >= S.
slain_xp(Id, 0) :- slain(Id), summoned(Id).
slain_xp(Id, V) :- slain(Id), \+ summoned(Id), mon(Id, K, _, _, _, _), kind(K, _, _, _, _, _, V).
cinder_part(X, Y, Id, V) :- slain_xp(Id, V), V > 0, mon(Id, _, X, Y, _, _).
cinder_part(X, Y, portal, V) :- sealed(X, Y), seal_xp(V).
cinder_sq(X, Y) :- cinder_part(X, Y, _, _).
cinder_sum(X, Y, S) :- cinder_sq(X, Y), aggregate_all(sum(V), cinder_part(X, Y, _, V), S).
gathered(X, Y, S) :- cinder_sum(X, Y, S), crossed(HX, HY), perk_n(pull, R), max(abs(X - HX), abs(Y - HY)) =< R.
xp_gain(G) :- aggregate_all(sum(S), gathered(_, _, S), G).

xp1(X) :- hero(_, _, _, _, _, X0, _), xp_gain(G), X is X0 + G.
lvl1(L) :- lvl(L0), xp1(X), aggregate_all(count, (lvl_need(_, Need), Need =< X), C), L is max(L0, C + 1).
leveled :- playing, lvl1(L), lvl(L0), L > L0.
gain_hp(G) :- leveled, lvl1(L), lvl(L0), mods(_, _, CM), hclass(C), hit_die(C, HD), G is (L - L0) * max(1, HD // 2 + 1 + CM).
gain_hp(0) :- lvl(L), lvl1(L).

% the gifts: offered from those the hero may still take (now, or as they will be after this
% turn: what the page shows), three, by the seed's order; one chosen with act(pick, Slot, _)
perk_next(P, N) :- perk_def(P, _, _, _, _), aggregate_all(sum(K), perk1(P, K), N).
open_now(P) :- perk_def(P, C, Most, _, _), class_ok(C), perk_n(P, N), N < Most, \+ unmet_now(P).
open_next(P) :- perk_def(P, C, Most, _, _), class_ok(C), perk_next(P, N), N < Most, \+ unmet_next(P).
unmet_now(P) :- perk_need(P, R), \+ has_now(R).
unmet_next(P) :- perk_need(P, R), \+ has_next(R).
has_now(throwable) :- spear_on.   % (Corwin's spear: the Long and Hard throw gifts)
has_next(throwable) :- hclass(barbarian), owns1(corwin_spear).
roll_now(P, R) :- choosing, lvl(L), pend_n(Pn), open_now(P), perk_index(P, I), offer_key(L, Pn, I, K), rnd(K, R).
roll_next(P, R) :- lvl1(L), pend1(Pn), Pn > 0, open_next(P), perk_index(P, I), offer_key(L, Pn, I, K), rnd(K, R).
offer_now(S, P) :- roll_now(P, R), aggregate_all(count, (roll_now(_, R2), R2 < R), C), S is C + 1, S =< 3.
offer(S, P) :- roll_next(P, R), aggregate_all(count, (roll_next(_, R2), R2 < R), C), S is C + 1, S =< 3.   % (what the page offers)
picked_perk(P) :- choosing, act(pick, S, _), offer_now(S, P).
won_gift :- picked_perk(_).

% ---------------------------------------------------------------- the next state
depth1(D) :- d(D), \+ descending.
depth1(D1) :- going_down, d(D), D1 is D + 1.
depth1(D1) :- climbing, d(D), D1 is D - 1.
turn1(T1) :- t(T), \+ still, T1 is T + 1.
turn1(T) :- t(T), still.
abil1(St, Dx, Cn) :- abil(St, Dx, Cn).
abil1(St, Dx, Cn) :- fresh, rolled(St, Dx, Cn).

hero1(X, Y, HP, HP, 1, 0, G) :- fresh, \+ warp(_), start(X, Y), rolled(_, _, Cn), first_hp(Cn, HP), purse(G).
hero1(X, Y, HP, HP, L, XP, G) :- fresh, warp(_), start_lvl(L), start(X, Y), rolled(_, _, Cn), first_hp(Cn, HP1), modifier(Cn, CM),
    hclass(C), hit_die(C, HD), HP is HP1 + (L - 1) * max(1, HD // 2 + 1 + CM), lvl_need(L, XP), purse(G).
purse(20).   % (a new hero's gold: enough for a potion at the shop beside the start)
hero1(X, Y, HP, Max, L, XP, G) :- arriving, arrival(X, Y), hero(0, 0, HP, Max, L, XP, G).
hero1(0, 0, HP, Max, L, XP, G) :- descending, hero(_, _, HP, Max, L, XP, G).
hero1(X, Y, HP, Max, L, XP, G) :- playing, \+ descending, hpos1(X, Y), hero(_, _, HP0, Max0, _, _, G0),
    lvl1(L), xp1(XP), gain_hp(GH), dmg_taken(DT), heal_total(HT), gold_gain(GG),
    Max is Max0 + GH, HP is min(Max, HP0 - DT + HT + GH), G is G0 + GG.
hero1(X, Y, HP, Max, L, XP, G) :- frozen, hero(X, Y, HP, Max, L, XP, G).
hero1(X, Y, HP, Max, L, XP, G) :- choosing, hero(X, Y, HP0, Max0, L, XP, G), gift_hp(B), Max is Max0 + B, HP is HP0 + B.
gift_hp(5) :- picked_perk(tough).
gift_hp(0) :- choosing, \+ picked_perk(tough).
gold_gain(G) :- aggregate_all(sum(A), picked(_, gold, A), G0), spent(S), quest_pay(P), G is G0 - S + P.   % (quest_pay: Brannoc's reward - quests)
% buying from a shopkeeper (the page gives purchase(Item, Qty, Price) for the turn of the deal)
% (the game checks the purse: a deal the hero cannot pay for is no deal, whatever the talk said)
deal_total(T) :- aggregate_all(sum(P), (playing, purchase(_, _, P)), T).
affordable :- deal_total(T), hero(_, _, _, _, _, _, G), T =< G.
paid(K, Q, P) :- playing, purchase(K, Q, P), shop_item(K), Q > 0, P >= 0, affordable.
spent(S) :- aggregate_all(sum(P), paid(_, _, P), S).
bought(K, N) :- shop_item(K), aggregate_all(sum(Q), paid(K, Q, _), N).
shop_item(potion). shop_item(blade). shop_item(torch).
% food, always on his shelves: bought, it is in the pack as found food is (food1, below)
shop_item(F) :- food_def(F, _, _, _).
shop_price(waterskin, 2). shop_price(wineskin, 3). shop_price(stale_bread, 2). shop_price(hardtack, 3).
shop_price(coarse_cheese, 4). shop_price(sausage, 5). shop_price(salted_fish, 5). shop_price(dried_meat, 6).
shop_price(roast_game, 8). shop_price(iron_rations, 12).   % (suggested: the talk sets the deal)
% the special wares (Brannoc sells them once his friendship opens his story: the talk decides what he
% offers; the game takes any deal paid): goods(Ware, N) carried, each to its cap -
%   armour_up      a smith's work on the armour worn (whatever it is): +1 guard each, at most 2
%   blade_fine     a master's edge on the weapon, past the ordinary blade's +3: +1 every blow each, at most 2
%   strong_potion  a strong healing draught: 16 back (drunk as a potion is: act(quaff) - above)
shop_item(armour_up). shop_item(blade_fine). shop_item(strong_potion).
shop_price(armour_up, 70). shop_price(blade_fine, 110). shop_price(strong_potion, 35).   % (suggested: the talk sets the deal)
goods_cap(armour_up, 2). goods_cap(blade_fine, 2). goods_cap(strong_potion, 9).
goods_n(K, N) :- goods(K, N).
goods_n(K, 0) :- goods_cap(K, _), \+ goods(K, _).
goods1(K, N) :- playing, \+ descending, goods_cap(K, C), goods_n(K, N0), bought(K, B), drunk_strong(K, U), N is min(C, N0 + B - U), N > 0.
goods1(K, N) :- goods(K, N), \+ playing, \+ fresh.
goods1(K, N) :- goods(K, N), descending.
drunk_strong(strong_potion, 1) :- quaffing_strong.
drunk_strong(K, 0) :- goods_cap(K, _), \+ quaffing_strong.
drunk_strong(K, 0) :- goods_cap(K, _), K \== strong_potion.

quaffs(N) :- aggregate_all(count, quaffing, N).
pots(N) :- aggregate_all(count, picked(_, potion, _), N).
blades(N) :- aggregate_all(sum(A), picked(_, blade, A), N).
pack1(2, 0) :- fresh.                                             % (two potions)
pack1(P, W) :- arriving, pack(P, W).
pack1(P, W) :- descending, pack(P, W).
pack1(P, W) :- playing, \+ descending, pack(P0, W0), quaffs(Q), pots(N), blades(B),
    blade_max(Mx), bought(potion, BP), bought(blade, BB), P is P0 - Q + N + BP, W is min(Mx, W0 + B + BB).
pack1(P, W) :- still, pack(P, W).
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
charge1(Sp, N) :- fresh, knows(Sp), start_lvl(L), spell_uses(Sp, L, 0, N).
charge1(Sp, N) :- arriving, charge(Sp, N).
charge1(Sp, N) :- descending, charge(Sp, N).
charge1(Sp, N) :- playing, \+ descending, charge(Sp, N0), used_n(Sp, U), rest_back(Sp, R), lvl(L0), lvl1(L),
    uses_max(Sp, L0, M0), uses_max(Sp, L, M), N is min(M, N0 - U + R + M - M0).
charge1(Sp, N) :- learn_now(Sp), lvl1(L), perk_n(well, Wl), spell_uses(Sp, L, Wl, N).   % (a spell learnt: its uses full)
charge1(Sp, N) :- frozen, charge(Sp, N).
charge1(Sp, N1) :- choosing, charge(Sp, N), picked_perk(well), N1 is N + 1.
charge1(Sp, N) :- choosing, charge(Sp, N), \+ picked_perk(well).
recall :- spells_back, knows(Sp), charge(Sp, N), lvl(L), uses_max(Sp, L, M), N < M.
% the food: found, and eaten at a rest
had(F, H) :- food(F, H).
had(F, 0) :- food_def(F, _, _, _), \+ food(F, _).
found_food(F, G) :- food_def(F, _, _, _), aggregate_all(sum(A), picked(_, F, A), G0), bought(F, B), G is G0 + B.   % (found, or bought from Brannoc)
ate_n(F, E) :- food_def(F, _, _, _), aggregate_all(sum(X), (camped, eaten(F, X)), E).
food1(F, N) :- fresh, start_food(F, N).
food1(F, N) :- arriving, food(F, N).
food1(F, N) :- descending, food(F, N).
food1(F, N) :- still, food(F, N).
food1(F, N) :- playing, \+ descending, had(F, H), found_food(F, G), ate_n(F, E), N is H + G - E, N > 0.

mon1(Id, K, X, Y, H, 0) :- entering, \+ revisit, spawn(Id, K, X, Y, H).
mon1(Id, K, X, Y, H, W) :- playing, \+ descending, alive(Id), mon(Id, K, _, _, _, _), mhp(Id, H), mnext(Id, X, Y), wake(Id, W).
mon1(Id, K, X, Y, H, 1) :- newcomer(Id, K, X, Y), kind(K, _, _, _, H, _, _).
mon1(Id, K, X, Y, H, W) :- still, mon(Id, K, X, Y, H, W).

fresh_cinder(X, Y) :- cinder_part(X, Y, P, _), P \== old.
cinder_left(X, Y, L) :- fresh_cinder(X, Y), cinder_life(L).
cinder_left(X, Y, L) :- cinder(X, Y, _, L0), playing, \+ descending, \+ fresh_cinder(X, Y), L is L0 - 1.
cinder1(X, Y, S, L) :- playing, cinder_sum(X, Y, S), \+ gathered(X, Y, _), \+ descending, cinder_left(X, Y, L), L > 0.
cinder1(X, Y, S, L) :- still, cinder(X, Y, S, L).
portal1(X, Y, H, 0) :- entering, \+ revisit, portal_at(X, Y), portal_hp(H).
portal1(X, Y, H1, O1) :- playing, \+ descending, portal(X, Y, H, O), portal_dmg(X, Y, D), H1 is H - D, H1 > 0,
    sent(X, Y, S), O1 is O + S, portal_cap(C), O1 < C.
portal1(X, Y, H, O) :- still, portal(X, Y, H, O).
% the barbarian's breath and fury: the leap's turns to wait (counting down), the whirlwind's
% charge (her kills, up to what it needs; spent by a whirlwind)
feat1(leap, C) :- leapt(_, _), leap_cool(C).
feat1(leap, C) :- playing, \+ leapt(_, _), feat(leap, C0), C is C0 - 1, C > 0.
feat1(fury, F) :- playing, hclass(barbarian), \+ whirling, feat_n(fury, F0), own_kills(K), fury_need(N), F is min(N, F0 + K), F > 0.
feat1(F, N) :- still, feat(F, N).
feat1(F, N) :- arriving, feat(F, N).
perk1(P, N) :- perk(P, N), \+ picked_perk(P).
perk1(P, N1) :- picked_perk(P), perk_n(P, N), N1 is N + 1.
pend1(N) :- playing, pend_n(N0), lvl1(L), lvl(L0), N is N0 + L - L0.
pend1(N1) :- choosing, pend_n(N), won_gift, N1 is N - 1.
pend1(N) :- choosing, pend_n(N), \+ won_gift.
pend1(N) :- frozen, pend_n(N).
pend1(N) :- arriving, pend_n(N).
% the torch: bought (Brannoc), it is the hero's for good; act(torch, 0, 0) holds it up or puts it away
torch_toggle :- playing, act(torch, 0, 0), gear(torch, _).
gear1(torch, off) :- bought(torch, N), N > 0, \+ gear(torch, _).
gear1(torch, on) :- gear(torch, off), torch_toggle.
gear1(torch, off) :- gear(torch, on), torch_toggle.
gear1(torch, S) :- gear(torch, S), \+ torch_toggle, \+ fresh.
% Corwin's things (Brannoc's second quest): granted (grant/1, given by the page the turn the quest
% ends), the hero's for good - his plate (the knight's) and its store, his spear (the barbarian's)
% and where it lies when thrown (each above, with the hero's own moves)
corwin_item(corwin_plate). corwin_item(corwin_spear).
owns1(I) :- owns(I), \+ fresh.
owns1(I) :- grant(I), corwin_item(I).
plate_store1(N) :- playing, \+ descending, plate_kept(K), plate_drunk(D), plate_cap(C), N is min(C, K + D), N > 0.
plate_store1(N) :- plate_store(N), \+ playing, \+ fresh.
plate_store1(N) :- plate_store(N), descending.
spear_at1(D, X, Y) :- spear_lands(X, Y), d(D).
spear_at1(D, X, Y) :- spear_at(D, X, Y), \+ spear_back, \+ fresh.
event(1, got(I)) :- grant(I), corwin_item(I), \+ owns(I).
% the Light spell: cast, a hundred turns of light round the wizard (light_def spell); the weakest
% monsters (timid/1) within it are frightened: they keep away (the flight below), but strike as
% ever if the hero comes within their reach
light_turns(100).
spell_light1(N) :- casting(light), light_turns(N).
spell_light1(N1) :- playing, \+ descending, spell_light(N), N > 1, \+ casting(light), N1 is N - 1.
spell_light1(N) :- spell_light(N), N > 0, \+ playing.
spell_light1(N) :- spell_light(N), N > 0, descending.
timid(rat). timid(kobold). timid(beetle).
frightened(Id) :- spell_light(N), N > 0, mon(Id, K, X, Y, _, _), timid(K), hpos(HX, HY), light_def(spell, R, _, _, _, _, _),
    max(abs(X - HX), abs(Y - HY)) =< R.
pend1(0) :- fresh, \+ warp(_).
pend1(K) :- fresh, warp(K).   % (a gift for each level gained)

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
% the log: what happened this turn, in order - event(Order, E). The hero's own doings first
% (orders 0, 1, 2), then each kind in its band, log_band(Band, Base); in a band, by the monster's id
% (Base + Id: ids are below 2000 - spawned below 600, the NPCs 990 and 991, portal newcomers
% 1000 + ... below 1600) or the portal's room (Base + 0..11). A band that adds an id lies 5000 or
% more below the next, so no id runs into the next band.
log_band(blow, 100000).      log_band(l_cut, 110000).    log_band(l_throw, 115000).   log_band(bolt, 120000).
log_band(portal_hit, 138000). log_band(flung, 140000).   log_band(burst, 159000).     log_band(slain, 160000).
log_band(npc_slain, 165000). log_band(sealed, 178000).   log_band(gathered, 180000).  log_band(thirst, 181000).
log_band(level, 185000).     log_band(found, 190000).    log_band(deal, 195000).      log_band(struck, 200000).
log_band(l_struck, 205000).  log_band(blast, 209000).    log_band(l_blast, 209500).   log_band(shot, 210000).
log_band(guard, 220000).     log_band(l_guard, 225000).  log_band(wakes, 240000).     log_band(comes, 260000).
log_band(guttered, 280000).  log_band(l_ally, 294000).   log_band(l_fell, 295000).    log_band(over, 300000).
log_band(gift, 310000).
event(0, arrive(D)) :- entering, \+ came_up, \+ revisit, d(D).
event(0, back(D, up)) :- came_up, d(D).                    % (back up the stairs: the level as it was left)
event(0, back(D, down)) :- revisit, \+ came_up, d(D).
event(O, blow(K, D)) :- blow_on(Id, D), mon(Id, K, _, _, _, _), log_band(blow, Bd), O is Bd + Id.
event(O, bolt(K, P)) :- bolt_on(Id, P), mon(Id, K, _, _, _, _), log_band(bolt, Bd), O is Bd + Id.
event(1, fizzle) :- fizzle.
event(1, spent(Sp)) :- playing, act(Sp, _, _), knows(Sp), \+ can_cast(Sp).
event(1, no_magic(C)) :- playing, act(A, _, _), spell_act(A), \+ knows(A), hclass(C).
event(1, healed(H)) :- healing(H).
event(1, quaff(H)) :- quaffing, quaff_heal(H).
event(1, no_potion) :- playing, act(quaff, _, _), \+ quaffing, \+ quaffing_strong.
event(1, quaff_strong(H)) :- quaffing_strong, quaff_heal_by(strong, H).
event(1, camp(K, H, S)) :- camping(K), rest_heal(H), meal(S).
event(2, recalled) :- recall.
event(1, restless(N)) :- rest_asked(_, _), too_near, aggregate_all(count, rest_threat(_), N).
event(1, hungry(C, S)) :- hungry(K), rest_def(K, _, _, C), meal(S).
event(1, bump) :- bumped.
event(1, wade) :- wading.
event(1, burnt(D)) :- scorched(D).
event(1, torch_up) :- torch_toggle, gear(torch, off).
event(1, torch_down) :- torch_toggle, gear(torch, on).
event(1, no_torch) :- playing, act(torch, 0, 0), \+ gear(torch, _).
event(1, shield_back) :- playing, act(A, _, _), shield_off(A).
event(1, light_cast(N)) :- casting(light), light_turns(N).
event(1, light_out) :- playing, spell_light(1), \+ casting(light).
event(1, slid(N)) :- slid(N), \+ descending.
event(1, in_way(N)) :- in_way(N).
event(O, bought(K, Q, P)) :- paid(K, Q, P), log_band(deal, O).
event(O, unpaid(K, Q, P)) :- playing, purchase(K, Q, P), \+ paid(K, Q, P), log_band(deal, O).
event(1, no_stairs) :- playing, act(descend, _, _), \+ descending.
event(1, descend(D1)) :- going_down, depth1(D1).
event(1, ascend(D1)) :- climbing, depth1(D1).
event(1, no_way_up) :- playing, act(ascend, _, _), \+ climbing, hpos(X, Y), \+ fallen_way(X, Y).
event(1, no_way_back) :- playing, act(ascend, _, _), hpos(X, Y), fallen_way(X, Y).   % (the first level's way in: fallen in)
event(0, rage(B)) :- raging, swing, rage_bonus(B).
event(0, rage(B)) :- raging, whirling, rage_bonus(B).
event(0, rage(B)) :- raging, leap_strike(_, _), rage_bonus(B).
event(1, shield(DX, DY)) :- blocking(DX, DY).
event(O, shielded(K)) :- shielded(Id), mon(Id, K, _, _, _, _), log_band(guard, Bd), O is Bd + Id.
event(O, bashed(K, D)) :- bash_on(Id), bash_dmg(D), mon(Id, K, _, _, _, _), log_band(blow, Bd), O is Bd + Id.
event(1, bash_air) :- bashing(_, _), \+ bash_on(_), bash_sq(X, Y), \+ portal_on(X, Y).
event(O, zapped(K, P)) :- zap_on(Id, P), mon(Id, K, _, _, _, _), log_band(bolt, Bd), O is Bd + Id.
event(1, zap_miss) :- zapping(_, _), \+ zap_at(_, _).
event(1, leapt) :- leapt(_, _).
event(1, no_leap(C)) :- doing(leap, _, _), \+ leapt(_, _), feat_n(leap, C).
event(1, whirl) :- whirling.
event(1, no_whirl(F, N)) :- doing(whirl, _, _), \+ whirling, feat_n(fury, F), fury_need(N).
event(1, plate_out(S)) :- plate_out(S).   % (Corwin's plate: what it held let out with the bash, and on whom)
event(O, plate_hit(K, S)) :- hurt(Id, plate, S), mon(Id, K, _, _, _, _), log_band(blow, Bd), O is Bd + Id.
event(1, plate_drank(N)) :- plate_drunk(D), D > 0, plate_store1(N).
event(O, spear_hit(K, D)) :- hit_sq(spear, _, _, mon(Id)), spear_power(D), mon(Id, K, _, _, _, _), log_band(bolt, Bd), O is Bd + Id.   % (Corwin's spear)
event(1, spear_lies) :- spear_flies(_, _), \+ hit_sq(spear, _, _, _).
event(1, spear_wall) :- throwing(DX, DY), \+ spear_flies(DX, DY).
event(1, spear_away) :- doing(throw, _, _), spear_on, \+ spear_held.
event(1, no_spear) :- doing(throw, _, _), \+ spear_on.
event(1, spear_back) :- spear_back.
event(1, not_yours(A)) :- playing, act(A, _, _), feat_act(_, A), \+ doing(A, _, _).
event(O, thrown(K)) :- thrown(Id, _, _), alive(Id), mon(Id, K, _, _, _, _), log_band(flung, Bd), O is Bd + Id.
event(O, slammed(K, B)) :- slammed(Id), slam_hurt(B), mon(Id, K, _, _, _, _), log_band(flung, Bd), O is Bd + Id.
event(O, crashed(K, K2, B)) :- crashed(Id, Id2), slam_hurt(B), mon(Id, K, _, _, _, _), mon(Id2, K2, _, _, _, _), log_band(flung, Bd), O is Bd + Id.
event(O, slain(K, X)) :- slain_xp(Id, X), mon(Id, K, _, _, _, _), log_band(slain, Bd), O is Bd + Id.
event(O, gathered(G)) :- xp_gain(G), G > 0, log_band(gathered, O).
event(O, thirst(H)) :- thirst_heal(H), log_band(thirst, O).
event(O, level(L, H)) :- leveled, lvl1(L), gain_hp(H), log_band(level, O).
event(O, found(K, A)) :- picked(_, K, A), log_band(found, O).   % (gold: how much; a blade: its bonus)
event(O, ember_guarded) :- playing, \+ descending, hpos1(X, Y), item(Id, ember, X, Y, _), \+ taken(Id), guarded(ember), log_band(found, O).
event(O, struck(K, D)) :- felt(Id, D), mon(Id, K, _, _, _, _), log_band(struck, Bd), O is Bd + Id.
event(O, blocked(K, B)) :- felt(Id, D), mon(Id, K, _, _, _, _), kind(K, _, _, _, _, Dm, _), B is Dm - D, B > 0, log_band(guard, Bd), O is Bd + Id.
event(O, wakes(K)) :- awake_now(Id), mon(Id, K, _, _, _, 0), \+ damaged(Id), log_band(wakes, Bd), O is Bd + Id.
event(O, comes(K)) :- newcomer(Id, K, _, _), log_band(comes, Bd), O is Bd + Id.
event(O, shot(K, K2, D)) :- shot(V, Id, D), mon(Id, K, _, _, _, _), mon(V, K2, _, _, _, _), log_band(shot, Bd), O is Bd + Id.
event(O, burst(N)) :- aggregate_all(count, burst(_), N), N > 0, log_band(burst, O).
event(O, blast(D)) :- dmg_blast(D), D > 0, log_band(blast, O).
dmg_blast(D) :- aggregate_all(sum(X), blast(_, X), D).
event(O, portal_hit(D)) :- portal_hurt(X, Y, _, D), portal_index(X, Y, P), \+ sealed(X, Y), log_band(portal_hit, Bd), O is Bd + P.
event(O, sealed(V)) :- sealed(X, Y), seal_xp(V), portal_index(X, Y, P), log_band(sealed, Bd), O is Bd + P.
event(O, choked) :- choked(X, Y), hpos1(A, B), mouth(X, Y, A, B), portal_index(X, Y, P), log_band(comes, Bd), O is Bd + P.
event(O, guttered) :- guttered(X, Y), portal_index(X, Y, P), log_band(guttered, Bd), O is Bd + P.
event(O, gift(P)) :- picked_perk(P), log_band(gift, O).
event(1, gift_first) :- choosing, act(A, _, _), A \== pick.
event(O, died) :- over1(dead), \+ frozen, log_band(over, O).
event(O, won) :- over1(won), \+ frozen, log_band(over, O).

% the map: the outline of what was seen (a wall where a seen floor tile has none beside
% it), doors, what is lit now, and what is in sight or remembered
edge(X, Y, S) :- seen1(X, Y), side(DX, DY, S), A is X + DX, B is Y + DY, \+ floor(A, B).
shown_door(X, Y) :- door(X, Y), seen1(X, Y).
shown_stairs(X, Y) :- stairs(X, Y), seen1(X, Y).
shown_up_stairs(X, Y) :- up_stairs(X, Y), seen1(X, Y).
shown_item(K, X, Y) :- item(Id, K, X, Y, _), seen1(X, Y), \+ taken1(Id).
shown_mon(Id, K, X, Y, H, M) :- mon1(Id, K, X, Y, H, _), lit_body1(Id), mon_max(Id, K, M).   % (the kind's most; a gang chief's more - quests)
lit_body1(Id) :- mon1(Id, K, X0, Y0, _, _), fp(K, DX, DY), X is X0 + DX, Y is Y0 + DY, lit(X, Y).
shown_npc(N, X, Y) :- npc1(N, X, Y), seen1(X, Y).   % (npc1/3: where each stands after the turn - the companions)
shown_cinder(X, Y, S) :- cinder1(X, Y, S, _), seen1(X, Y).
cinder_life_left(X, Y, L) :- cinder1(X, Y, _, L), seen1(X, Y).
shown_portal(X, Y, H, M, K, L) :- portal1(X, Y, H, O), seen1(X, Y), portal_hp(M), portal_kind(X, Y, K), portal_cap(C), L is C - O.
seen_portal(X, Y) :- shown_portal(X, Y, _, _, _, _), lit(X, Y).
% where each monster in sight will strike next turn (awake, not resting then): the danger
% squares - end a move on one and it strikes
rests_next(Id) :- mon1(Id, K, _, _, _, _), slow(K), turn1(T), every_other(E), (T + Id) mod E =\= 0.
rests_next(Id) :- mon1(Id, _, X, Y, _, _), ground(X, Y, slow), turn1(T), every_other(E), (T + Id) mod E =\= 0.
% (a line stops at the first monster on it, as cover does: that one marked, none beyond)
mon_at1(X, Y) :- mon1(_, K, X0, Y0, H, _), H > 0, fp(K, DX, DY), X is X0 + DX, Y is Y0 + DY.
% (a ray after the turn: ray1, what flies above - from each monster in sight, each way it reaches)
ray_src1(mark(Id), X, Y, DX, DY, Mx) :- shown_mon(Id, K, X, Y, H, _), H > 0, mon1(Id, K, X, Y, _, 1), reach(K, _, Mx, Ds), dirs(Ds, DX, DY).
ray_stop1(mark(Id), X, Y) :- ray1(mark(Id), _, _, _, X, Y), mon_at1(X, Y).
past_stop1(Src, DX, DY, S) :- ray1(Src, DX, DY, S, _, _), ray_first1(Src, DX, DY, F), S > F.
danger(Id, X, Y) :- ray1(mark(Id), DX, DY, S, X, Y), \+ past_stop1(mark(Id), DX, DY, S), \+ rests_next(Id),
    shown_mon(Id, K, _, _, _, _), reach(K, Mn, _, _), S >= Mn.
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
foe(Id, K, H, M, Dm) :- shown_mon(Id, K, _, _, H, M), mon1(Id, K, _, _, _, W), W >= 1, kind(K, _, _, _, _, Dm, _).
dazed1(Id) :- mon1(Id, _, _, _, _, 2).   % (off balance, its next turn lost: for the page)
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
sheet(blow, D) :- abil1(St, _, _), hclass(C), pack1(_, W), perk_next(might, Mt), blow_by(C, St, W, Mt, D0), goods_after(blade_fine, F),
    D is D0 + F.
sheet(guard, G) :- hclass(C), perk_next(bulwark, B), guard_by(C, B, G0), goods_after(armour_up, A), G is G0 + A.
% the special wares after the turn: armour_up and blade_fine (their +N on the page's slots), strong potions
goods_after(K, N) :- goods1(K, N).
goods_after(K, 0) :- goods_cap(K, _), \+ goods1(K, _).
sheet(K, N) :- goods_cap(K, _), goods_after(K, N).
sheet(armour, A) :- hclass(C), class_armour(C, A).
sheet(bolt, P) :- hclass(C), caster(C), hero1(_, _, _, _, L, _, _), perk_next(storm, F), bolt_of(L, F, P).
sheet(heal, H) :- hclass(C), caster(C), hero1(_, _, _, _, L, _, _), heal_of(L, H).
sheet(pull, R) :- perk_next(pull, R).
sheet(zap, P) :- hclass(wizard), abil1(_, Dx, _), hero1(_, _, _, _, L, _, _), zap_by(L, Dx, P).
sheet(leap, C) :- hclass(barbarian), feat1(leap, C).
sheet(leap, 0) :- hclass(barbarian), \+ feat1(leap, _).
sheet(fury, F) :- hclass(barbarian), feat1(fury, F).
sheet(fury, 0) :- hclass(barbarian), \+ feat1(fury, _).
sheet(fury_need, N) :- hclass(barbarian), perk_next(whirl, P), fury_by(P, N).
% Corwin's things after the turn: the plate's store (of how much), the spear's throw (its hurt, its
% reach, 1 while in hand) and where it lies on this level, seen
sheet(plate, N) :- hclass(knight), owns1(corwin_plate), plate_store1(N).
sheet(plate, 0) :- hclass(knight), owns1(corwin_plate), \+ plate_store1(_).
sheet(plate_cap, C) :- hclass(knight), owns1(corwin_plate), plate_cap(C).
sheet(spear, D) :- hclass(barbarian), owns1(corwin_spear), abil1(St, _, _), perk_next(hard, H), spear_by(St, H, D).
sheet(spear_reach, R) :- hclass(barbarian), owns1(corwin_spear), perk_next(far, F), spear_reach_by(F, R).
sheet(spear_held, 1) :- hclass(barbarian), owns1(corwin_spear), \+ spear_at1(_, _, _).
sheet(spear_held, 0) :- hclass(barbarian), owns1(corwin_spear), spear_at1(_, _, _).
shown_spear(X, Y) :- spear_at1(D, X, Y), depth1(D), seen1(X, Y).
sheet(next, N) :- hero1(_, _, _, _, L, _, _), L1 is L + 1, lvl_need(L1, N).
% the food after the turn, and the supplies it makes
food_value1(F, V) :- food1(F, N), food_def(F, _, U, _), V is N * U.
supplies1(S) :- aggregate_all(sum(V), food_value1(_, V), S).
% whether the hero may rest next turn: what is near (as rest_threat, after the turn)
near1(Id) :- mon1(Id, _, X, Y, H, _), H > 0, hpos1(HX, HY), near_dist(R), max(abs(X - HX), abs(Y - HY)) =< R.
near1(Id) :- mon1(Id, _, X, Y, H, _), H > 0, lit(X, Y).
portal_near1 :- portal1(X, Y, _, _), hpos1(HX, HY), room_of(HX, HY, I, J), room_of(X, Y, I, J).
rest_bar(monsters(N)) :- aggregate_all(count, near1(_), N), N > 0.
rest_bar(portal) :- portal_near1.
% what each rest would eat, chosen for the page (as act(rest, K, 0) chooses, from the food after the turn)
auto_plan(K, F, N) :- meal_of1(K, F, N).
% the spellbook after the turn: each spell known, its uses left, of how many
spell_left(Sp, N, M) :- charge1(Sp, N), hero1(_, _, _, _, L, _, _), perk_next(well, Wl), spell_uses(Sp, L, Wl, M).
sheet(choosing, 1) :- pend1(N), N > 0.

% ---------------------------------------------------------------- an NPC turned foe
% Talked down to the lowest of attitudes (the page's talk: an enemy), Brannoc or Lydia turns on
% the hero: while the page gives hostile(Who), that one, where it stands, becomes a foe to strike
% and kill - Brannoc (id 990) an old delver who keeps behind his counter, never leaving it, his
% old spear and crossbow reaching three squares every way, every other turn (slow, as the ogre); Lydia (991) the samurai, the sword
% two squares out. Lydia leaves her own rules for good (ally_gone(lydia, hostile)); Brannoc's shop is shut
% while he is a foe, and for good once he has fallen (fallen_npc/1). Slain, each drops loot on
% the square where it fell - Brannoc his gold and wares (60 gold, two potions, a finer blade),
% Lydia 25 gold, a potion and the spare blade - picked up as any thing is; left on the level
% when the hero goes down.
% Another who may turn: a monster id (npc_mon), where it stands and its hit points (npc_here),
% its kind/monster/reach_words rows (and reach, leaper, slow, heavy as fits), its drop rows, and
% anchored(Kind) if it never leaves its place; the page's talk gives hostile(Who).
npc_mon(990, brannoc). npc_mon(991, lydia).
anchored(brannoc).   % (behind his counter: a foe, he strikes from there and never steps)
npc_here(brannoc, X, Y, H) :- npc(brannoc, X, Y), kind(brannoc, _, _, _, H, _, _).
npc_here(lydia, X, Y, H) :- ally(lydia, X, Y, H, M), M \== part, X + Y > 0.
npc_foe(W) :- mon(Id, W, _, _, _, _), npc_mon(Id, W).
npc_foe(W) :- fallen_npc(W).
turns(W) :- playing, \+ descending, hostile(W), npc_here(W, _, _, _).
l_turns :- turns(lydia).
mon1(Id, W, X, Y, H, 1) :- turns(W), npc_mon(Id, W), npc_here(W, X, Y, H).
event(1, turns_hostile(W)) :- turns(W).
npc_fell(W, Id, X, Y) :- slain(Id), npc_mon(Id, W), mon(Id, W, X, Y, _, _).
event(O, npc_slain(W)) :- npc_fell(W, Id, _, _), log_band(npc_slain, Bd), O is Bd + Id.
fallen_npc1(W) :- fallen_npc(W), \+ fresh.
fallen_npc1(W) :- npc_fell(W, _, _, _).
drop(brannoc, 901, gold, 60). drop(brannoc, 902, potion, 1). drop(brannoc, 903, potion, 1). drop(brannoc, 904, blade, 1).
drop(lydia, 911, gold, 25). drop(lydia, 912, potion, 1). drop(lydia, 913, blade, 1).
loot1(L, K, X, Y, A) :- npc_fell(W, _, X, Y), drop(W, L, K, A), \+ descending.
loot1(L, K, X, Y, A) :- playing, \+ descending, loot(L, K, X, Y, A).
loot1(L, K, X, Y, A) :- still, loot(L, K, X, Y, A).

% ---------------------------------------------------------------- quests (Brannoc's)
% Two quests Brannoc gives - his talk tells of them, and the page gives the game what was said, the
% turn it was said: qtalk(Quest, What), What told | accept | agreed(Coins) | handed (EXTENDING.md
% "Quests": how to add one).
%  kobolds  a gang on the first level (levels.lp: gang, gang_size, gang_chief_hp; require gang_room)
%           robbed his shop of one thing, rolled per game (stolen/1: one of stolen_def/4). Their
%           chief - a kobold with more hit points - carries it, and slain drops it where he fell
%           (qfloor/4: on that level till picked up, whatever else is lost); picked up, it is carried
%           (qitem/1), never used. Handed over (with it carried): the class's gift (class_gift/2) - a
%           wizard learns summon (learn/1), a knight is granted corwin_plate, a barbarian corwin_spear,
%           the javelin (grant/1).
%  corwin   his brother's remains lie on the last level, in the room before the Ember Hall on the
%           way from the stairs (ante_cell/2), the warden's keeping. Carried up (qitem(corwin_remains))
%           and handed over: no thing - Brannoc's friendship (his talk's attitude).
%  Either quest pays coins only if the talk agreed a sum for it (agreed(N), at most quest_cap): the
%  hero who haggles for Corwin gets the coins, not the friendship - quest_pay, into the purse.
% Carried: quest(Q, S) - S told, done, gang_slain, reward(N), paid(N), gift(R); qitem(K); qfloor(K, Depth, X, Y). For the
% page and the talk: qstage1(Q, untold | told | done), quests_done1(N), gang_mon/1 (the gang's ids),
% stolen/1, stolen_def/4, quest_pay/1.
:- dynamic quest/2, qitem/1, qfloor/4, qtalk/2.
quest_name(kobolds). quest_name(corwin).
stolen_def(copper_coil, 1, "copper coil", "the copper coil of his still").
stolen_def(cask_tap, 2, "cask tap", "the brass tap of his ale cask").
stolen_def(tally_book, 3, "tally book", "his tally book of delvers' debts").
stolen_def(shop_bell, 4, "shop bell", "the bell over his shop door").
stolen_def(pewter_measure, 5, "pewter measure", "his stamped pint measure").
quest_thing(K) :- stolen_def(K, _, _, _).
quest_thing(corwin_remains).
quest_key(1950000001).          % (the thing stolen: rolled once a game, from the seed)
key(K) :- quest_key(K).
stolen(K) :- quest_key(Kk), rnd(Kk, R), I is R mod 5 + 1, stolen_def(K, I, _, _).
quest_cap(80).   % (the most he will pay for a quest)
qitem_id(K, 921) :- stolen(K).
qitem_id(corwin_remains, 922).

% the gang's room (per attempt at the level: require gang_room): two rooms or more from the start
% along the paths, not beside the shop, not the stairs' room (nor, so, a portal's - portal_room)
agang_cand(A, I, J) :- param(gang, 1), has_room(A, I, J), \+ start_cell_a(A, I, J), \+ shop_cell_a(A, I, J), \+ astair(A, I, J),
    start_cell_a(A, SI, SJ), tpd(A, SI, SJ, I, J, N), N >= 2, \+ by_shop(A, I, J).
by_shop(A, I, J) :- shop_cell_a(A, SI, SJ), tadj(A, SI, SJ, I, J).
by_shop(A, I, J) :- shop_cell_a(A, SI, SJ), alink(A, SI, SJ, I, J).   % (nor a loop's door away: from the shop,
by_shop(A, I, J) :- shop_cell_a(A, SI, SJ), alink(A, I, J, SI, SJ).   % or from the start)
by_shop(A, I, J) :- start_cell_a(A, SI, SJ), alink(A, SI, SJ, I, J).
by_shop(A, I, J) :- start_cell_a(A, SI, SJ), alink(A, I, J, SI, SJ).
:- table agang_key(_, min).
agang_key(A, K) :- agang_cand(A, I, J), alr(A, 5, I, J, R), cell_no(I, J, C), K is (R mod 997) * 100 + C.
agang(A, I, J) :- agang_key(A, K), C is K mod 100, cell_no(I, J, C).
holds(A, gang_room) :- req(gang_room), agang(A, _, _).
gang_cell(I, J) :- chosen(A), agang(A, I, J).
% its kobolds (in place of the room's own monsters: mcount), the chief the first; asleep at first, as
% any; gone for good once the chief has fallen (a level made again, the stairs up: none)
gang_slot(K) :- gang_cell(_, _), param(gang_size, N), N1 is min(5, N - 1), between(0, N1, K).
% (the chief on a rolled square of the room; the others round him, two squares off - the first of
% gang_off's places that are the room's own, in order)
chief_pos(X, Y) :- gang_slot(0), gang_cell(I, J), spot(I, J, 12, 0, X, Y).
gang_pos(0, X, Y) :- chief_pos(X, Y).
gang_off(1, 2, 0). gang_off(2, -2, 0). gang_off(3, 0, 2). gang_off(4, 0, -2). gang_off(5, 2, 2). gang_off(6, -2, -2).
gang_off(7, 2, -2). gang_off(8, -2, 2). gang_off(9, 3, 1). gang_off(10, -3, -1). gang_off(11, 1, 3). gang_off(12, -1, -3).
gang_sq(N, X, Y) :- chief_pos(X0, Y0), gang_cell(I, J), gang_off(N, DX, DY), X is X0 + DX, Y is Y0 + DY, room_of(X, Y, I, J).
gang_pos(K, X, Y) :- gang_sq(N, X, Y), aggregate_all(count, (gang_sq(N2, _, _), N2 < N), K0), K is K0 + 1, gang_slot(K).
gang_clash(K) :- gang_pos(K, X, Y), stair_xy(X, Y).
gang_id(K, Id) :- gang_slot(K), gang_cell(I, J), d(D), cell_no(I, J, C), Id is D * 100 + C * 6 + K.
gang_mon(Id) :- gang_id(_, Id).
gang_chief(Id) :- gang_id(0, Id).
gang_hp(0, H) :- param(gang_chief_hp, H).
gang_hp(K, H) :- gang_slot(K), K > 0, kind(kobold, _, _, _, H, _, _).
spawn(Id, kobold, X, Y, H) :- gang_pos(K, X, Y), \+ gang_clash(K), \+ quest(kobolds, gang_slain), gang_id(K, Id), gang_hp(K, H).
mon_max(Id, K, M) :- mon1(Id, K, _, _, _, _), \+ gang_chief(Id), kind(K, _, _, _, M, _, _).
mon_max(Id, K, M) :- mon1(Id, K, _, _, _, _), gang_chief(Id), param(gang_chief_hp, M).
% the chief slain: the thing drops where he fell
chief_fell(X, Y) :- slain(Id), gang_chief(Id), mon(Id, _, X, Y, _, _).
qfloor1(K, D, X, Y) :- chief_fell(X, Y), stolen(K), d(D), \+ qitem(K), \+ quest(kobolds, done).
qfloor1(K, D, X, Y) :- qfloor(K, D, X, Y), \+ qpicked(K).
item(Id, K, X, Y, 1) :- qfloor(K, D, X, Y), d(D), qitem_id(K, Id).
shown_item(K, X, Y) :- chief_fell(X, Y), stolen(K), seen1(X, Y).   % (seen as it falls)
% Corwin's remains: in the room before the Ember Hall, on the way from the stairs (the room on the
% path from the start to the stairs' room nearest it), at its middle - till carried off
:- table ante_key(max).
ante_key(K) :- d(D), last_depth(D), chosen(A), astair(A, SI, SJ), start_cell_a(A, I0, J0), has_room(A, I, J), \+ astair(A, I, J),
    \+ start_cell_a(A, I, J), tpd(A, I0, J0, I, J, N1), tpd(A, I, J, SI, SJ, N2), tpd(A, I0, J0, SI, SJ, N), N1 + N2 =:= N,
    cell_no(I, J, C), K is N1 * 100 + C.
ante_cell(I, J) :- ante_key(K), C is K mod 100, cell_no(I, J, C).
remains_at(X, Y) :- ante_cell(I, J), center(I, J, X, Y).
item(922, corwin_remains, X, Y, 1) :- remains_at(X, Y), \+ qitem(corwin_remains), \+ quest(corwin, done).
% picked up (as any thing: walked over), carried; handed over, gone
qpicked(K) :- picked(_, K, _), quest_thing(K).
qitem1(K) :- qitem(K), \+ handed_in(K).
qitem1(K) :- qpicked(K), \+ qitem(K).
% what the talk said (the page: qtalk/2, the turn it was said - a turn of waiting)
told_now(Q) :- playing, qtalk(Q, told), quest_name(Q).
told_now(Q) :- playing, qtalk(Q, accept), quest_name(Q).
agreed_now(Q, N) :- playing, qtalk(Q, agreed(N0)), quest_name(Q), integer(N0), quest_cap(C), N is max(0, min(C, N0)).
handed_in(K) :- playing, qtalk(kobolds, handed), stolen(K), qitem(K), \+ quest(kobolds, done).
handed_in(corwin_remains) :- playing, qtalk(corwin, handed), qitem(corwin_remains), \+ quest(corwin, done).
handed_q(kobolds) :- handed_in(K), stolen(K).
handed_q(corwin) :- handed_in(corwin_remains).
% coins: only what was agreed for that quest (on the line it is handed over, or before) - none, none
% (the stolen thing earns the class's gift; Corwin brought home earns Brannoc's friendship - his talk's
% to give - unless the hero haggled for coins)
reward_now(Q, N) :- handed_q(Q), agreed_now(Q, N).
reward_now(Q, N) :- handed_q(Q), \+ agreed_now(Q, _), quest(Q, reward(N)).
quest_pay(P) :- aggregate_all(sum(N), reward_now(_, N), P).
% the class's gift, for the stolen thing (Corwin's own things: the spell's and the gear's rules take it from here)
class_gift(knight, corwin_plate). class_gift(wizard, summon). class_gift(barbarian, corwin_spear).
gift_now(R) :- handed_q(kobolds), hclass(C), class_gift(C, R).
learn(summon) :- gift_now(summon).
grant(corwin_plate) :- gift_now(corwin_plate).
grant(corwin_spear) :- gift_now(corwin_spear).
% the quests' state after the turn
quest1(Q, S) :- quest(Q, S), \+ replaced(Q, S).
replaced(Q, reward(N)) :- quest(Q, reward(N)), agreed_now(Q, _).
quest1(Q, told) :- told_now(Q).
quest1(Q, reward(N)) :- agreed_now(Q, N).
quest1(kobolds, gang_slain) :- chief_fell(_, _).
quest1(Q, done) :- handed_q(Q).
quest1(Q, paid(P)) :- reward_now(Q, P), P > 0.   % (what he paid: the page and the talk tell it)
quest1(kobolds, gift(R)) :- gift_now(R).
quest1(shop, unlocked) :- playing, qtalk(shop, unlocked).   % (his special wares open to you - the talk's say; the page tells it)
qstage1(Q, done) :- quest1(Q, done).
qstage1(Q, told) :- quest1(Q, told), \+ quest1(Q, done).
qstage1(Q, untold) :- quest_name(Q), \+ quest1(Q, told), \+ quest1(Q, done).
quests_done1(N) :- aggregate_all(count, quest1(_, done), N).
% the log
log_band(quest, 196000).
event(O, q_told(Q)) :- told_now(Q), \+ quest(Q, told), \+ quest(Q, done), log_band(quest, O).
event(O, chief_fell(K)) :- chief_fell(_, _), stolen(K), log_band(quest, Bd), O is Bd + 1.
event(O, q_given(K, R)) :- gift_now(R), stolen(K), log_band(quest, Bd), O is Bd + 2.
event(O, q_home) :- handed_q(corwin), log_band(quest, Bd), O is Bd + 3.
event(O, q_nothing(Q)) :- playing, qtalk(Q, handed), \+ quest(Q, done), \+ handed_q(Q), log_band(quest, Bd), O is Bd + 4.
event(O, q_paid(Q, P)) :- reward_now(Q, P), P > 0, quest_index(Q, I), log_band(quest, Bd), O is Bd + 5 + I.
quest_index(kobolds, 0). quest_index(corwin, 1).
