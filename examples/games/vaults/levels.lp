% levels.lp - Ember Vaults' five worlds, as data: what each level is, the numbers its making reads,
% and what must hold of it. Included by vaults.lp; its rules ("the dungeon") read only these facts,
% so a level is changed here, not there. EXTENDING.md "Worlds" says how to add a world, a parameter,
% a constraint kind; levels.py prints a seed's levels and, over many seeds, how they come out.
%
%   worlds        world(Depth, World), world_name/2, world_line/2 (said on arrival), recipe/2 (its
%                 landscape: rooms, caves - the others come with their worlds), roster/3 (the
%                 weights of the monster kinds at home at the depth; none: each alike)
%   parameters    param_def(Key, Index, Default): every parameter, the index its roll is keyed by
%                 (keep it), its default; pw(Key, World, Value) a world's, pd(Key, Depth, Value) a
%                 depth's - the depth's first, then the world's, then the default. A value is a
%                 number or roll(Low, High), rolled from the seed for each game and level. The
%                 grid's and cells' sizes and the attempts are fixed numbers, never ranges.
%   shapes        shape_def(Shape, Index); shape_w(World, Shape, Weight) (default: shape_w(default, ...))
%   constraints   require(Depth | all, Constraint): every attempt at a level is checked; the first
%                 that breaks none is kept, else the one that breaks fewest (and the report names
%                 them: gen_violation/1). Kinds: connected, rooms_min(N), stairs_min_rooms(N),
%                 loops_min(N), shape_min(Shape, N), floor_share(LowPercent, HighPercent), shop_room, gang_room
%                 terrain_share(Kind, LowPercent, HighPercent) (of the floor)
%                 (an unknown kind always fails: a typo shows in the report)
%   terrain       terrain_kind(Kind, Property) - the rules read the properties, not the names:
%                 slides (ice: a step carries on), slow (snow: every other step lost; a monster in
%                 it acts every other turn), packs (snow: stepped on, trodden flat - plain ground
%                 for the rest of the level); to come: blocks, opaque, narrow, burns_near.
%                 terrain_def(Kind, Tag) (Tag: its dice, 29-36; the lower wins where two meet);
%                 lay(World, Kind, Percent, RMin, RMax): Percent of the cells get an oval patch of
%                 it near their middle, RMin to RMax across (a kind that blocks: never on the paths,
%                 and ground it walls off is not the level's); on_paths(World, Kind): the paths
%                 between the rooms are that kind (the halls' bridges). edge_drawn(World, Kind): the page
%                 draws the rock round the floor as that kind (the forest: trees, no walls)

% ---------------------------------------------------------------- the worlds (deeper is warmer)
world(1, cellars). world(2, frost_caves). world(3, root_forest). world(4, drowned_halls). world(5, ember_hall).
world_name(cellars, "The Cellars").
world_name(frost_caves, "The Frost Caves").
world_name(root_forest, "The Root Forest").
world_name(drowned_halls, "The Drowned Halls").
world_name(ember_hall, "The Ember Hall").
world_line(cellars, "Hathe's cellars: stone, damp, and the shop's lamp behind you.").
world_line(frost_caves, "Cold breath, and ice underfoot: meltwater, frozen under the keep.").
world_line(root_forest, "Roots through the rock, and fungus glowing: the ember's first warmth.").
world_line(drowned_halls, "A black lake, warm as a bath, and halls drowned in it.").
world_line(ember_hall, "Heat, and a glow ahead. The ember is near, and so is its warden.").
% (each world's own landscape comes with it - caves, glades, a lake, rings: until then, rooms)
recipe(cellars, rooms). recipe(frost_caves, caves). recipe(root_forest, caves).   % (the forest: glades, the caves' way)
recipe(drowned_halls, rooms). recipe(ember_hall, rooms).

% ---------------------------------------------------------------- the parameters
param_def(attempts, 1, 6).          % layouts tried per level (the first that keeps every constraint wins)
param_def(grid_w, 2, 4).            % cells across (at most 16 cells in all: the ids count on it)
param_def(grid_h, 3, 3).            % cells down
param_def(cell_w, 4, 15).           % a cell's tiles across
param_def(cell_h, 5, 13).           % and down
param_def(room_fill, 6, 100).       % % of cells with a room (the rest: a crossing of corridors)
param_def(room_w_min, 7, 6).        % a room's width, tiles (at most the cell's less 3)
param_def(room_w_max, 8, 12).
param_def(room_h_min, 9, 4).        % and height
param_def(room_h_max, 10, 8).
param_def(loops, 11, roll(0, 1)).  % doors more than the tree needs: where they save most walking
param_def(loop_gain, 12, 3).        % ... and only where they save at least so many rooms of walking
param_def(bend_vertical, 13, 50).   % % of corridors that run down first, then across
param_def(start_corner, 14, 0).     % 1: the start in a corner cell
param_def(has_shop, 15, 0).         % 1: Brannoc's shop beside the start
param_def(monsters_min, 16, 1).     % monsters in a room, at the least (and up to two more, and one more each two levels down)
param_def(cave_fill, 17, 44).       % caves: % of the rock open before the automaton runs
param_def(ca_steps, 18, 3).         % caves: the automaton's steps (more: smoother, rounder)
param_def(cavern_r, 19, 3).         % caves: a cavern carved round each cell's middle, so many squares out
param_def(gang, 30, 0).             % 1: the kobold gang that robbed Brannoc (quest 1, vaults.lp "quests"), in a room of its own
param_def(gang_size, 31, roll(3, 4)).   % the gang's kobolds, its chief among them
param_def(gang_chief_hp, 32, 22).   % the chief's hit points (a kobold's: 10) - he carries what they stole

pw(has_shop, cellars, 1).
pw(gang, cellars, 1).
pw(start_corner, cellars, 1).
pw(loops, cellars, roll(0, 1)).
pw(attempts, frost_caves, 3).      pw(loops, frost_caves, roll(1, 2)).   pw(cave_fill, frost_caves, roll(36, 42)).
pw(cavern_r, frost_caves, roll(2, 4)).
pw(attempts, root_forest, 3).      pw(loops, root_forest, roll(1, 3)).   pw(cave_fill, root_forest, roll(44, 50)).
pw(cavern_r, root_forest, roll(3, 4)). pw(ca_steps, root_forest, 2).   % (glades: wider, their edges rougher)
pw(grid_w, drowned_halls, 5).      pw(cell_w, drowned_halls, 12).        pw(room_w_max, drowned_halls, 9).
pw(loops, drowned_halls, roll(2, 3)).  pw(monsters_min, drowned_halls, 0).   % (more rooms: fewer in each)
pw(room_fill, drowned_halls, 85).  pw(bend_vertical, drowned_halls, 50).   % (crossings: bridges meeting over the water)
pw(room_fill, ember_hall, 80).     pw(loops, ember_hall, roll(1, 2)).   pw(room_w_min, ember_hall, 7).
pw(room_h_min, ember_hall, 5).

% ---------------------------------------------------------------- room shapes
shape_def(rect, 1). shape_def(circle, 2). shape_def(cross, 3). shape_def(pillars, 4).
shape_w(default, rect, 1).
shape_w(cellars, rect, 6).        shape_w(cellars, pillars, 2).        shape_w(cellars, cross, 1).
shape_w(frost_caves, circle, 4).  shape_w(frost_caves, rect, 2).       shape_w(frost_caves, cross, 1).
shape_w(drowned_halls, pillars, 3). shape_w(drowned_halls, rect, 2).   shape_w(drowned_halls, circle, 1).
shape_w(ember_hall, circle, 2).   shape_w(ember_hall, pillars, 2).     shape_w(ember_hall, cross, 2).

% ---------------------------------------------------------------- what must hold
require(all, connected).
require(all, rooms_min(7)).
require(1, shop_room).
require(1, stairs_min_rooms(3)).
require(1, gang_room).             % (a room for the kobold gang: two rooms or more from the start, not by the shop, not the stairs')
require(2, stairs_min_rooms(4)).   require(2, terrain_share(ice, 4, 25)).   require(2, terrain_share(snow, 6, 35)).
require(2, floor_share(28, 60)).
require(3, stairs_min_rooms(4)).   require(3, terrain_share(tree, 4, 22)).   require(3, terrain_share(undergrowth, 4, 25)).
require(4, stairs_min_rooms(5)).   require(4, loops_min(2)).   require(4, terrain_share(bridge, 8, 45)).
require(4, terrain_share(steam, 3, 25)).
require(5, stairs_min_rooms(4)).   require(5, floor_share(18, 45)).   require(5, terrain_share(lava, 4, 25)).

% ---------------------------------------------------------------- monsters at home in each world
% (the Frost Caves: spiders' webs in the cold, kobolds hunting; no fire beetles)
roster(frost_caves, spider, 3). roster(frost_caves, kobold, 3). roster(frost_caves, rat, 1).
% (the Root Forest: the dead walk among the roots; spiders in the branches)
roster(root_forest, skeleton, 3). roster(root_forest, spider, 2). roster(root_forest, ghoul, 2).
% (the Drowned Halls: ghouls in the warm water, skeletons, ogres wading - an ogre cannot cross a bridge)
roster(drowned_halls, ghoul, 3). roster(drowned_halls, skeleton, 2). roster(drowned_halls, ogre, 2).
% (the Ember Hall: the ember's own - wraiths and ogres; a few of the dead from above)
roster(ember_hall, wraith, 3). roster(ember_hall, ogre, 2). roster(ember_hall, ghoul, 1). roster(ember_hall, skeleton, 1).

% ---------------------------------------------------------------- terrain kinds and what they do
terrain_def(ice, 30). terrain_def(snow, 31). terrain_def(tree, 32). terrain_def(undergrowth, 33).
terrain_def(bridge, 34). terrain_def(water, 35). terrain_def(steam, 36). terrain_def(lava, 29).
lay(frost_caves, ice, 45, 2, 4).
lay(frost_caves, snow, 55, 2, 5).
lay(root_forest, tree, 85, 1, 3).          % (clumps of trees in the glades - never on a path)
lay(root_forest, undergrowth, 75, 2, 4).
edge_drawn(root_forest, tree).             % (the forest has no walls: what is not ground is trees)
on_paths(drowned_halls, bridge).           % (the halls' paths: bridges over the lake, one plank wide)
lay(drowned_halls, water, 45, 1, 2).       % (warm pools in the halls - never on a path)
lay(drowned_halls, steam, 55, 1, 3).       % (steam off the water: hides what is behind it)
edge_drawn(drowned_halls, water).          % (round the halls and bridges: the lake)
lay(ember_hall, lava, 65, 2, 4).           % (lava through the halls - never on a path; its heat burns beside it)
terrain_kind(rubble, blocks).
terrain_kind(ice, slides).
terrain_kind(snow, slow).            terrain_kind(snow, packs).   % (trodden flat where stepped on)
terrain_kind(tree, blocks).          terrain_kind(tree, opaque).
terrain_kind(undergrowth, opaque).
terrain_kind(water, blocks).         terrain_kind(water, liquid).   % (liquid: light and sight cross it)
terrain_kind(bridge, narrow).          % (one square wide: an ogre, two by two, cannot cross - its width does that)
terrain_kind(steam, opaque).
terrain_kind(lava, liquid).          terrain_kind(lava, blocks).          terrain_kind(lava, burns_near).   % (the hero ending a move beside it: burnt, burn_dmg)

% ---------------------------------------------------------------- light
% Light limits sight: a square beyond the hero's own light is seen only where enough light falls
% on it (see_light). light_def(Kind, Radius, Power, R, G, B, Flicker): a source - how far it
% reaches (squares; 0: the whole room, from above), how strong at its middle (0-100), its colour,
% whether it flickers (1: fire) or is steady (0). A terrain kind or a monster kind with a
% light_def glows by itself (lava, ice, snow; fire beetles); the rest are placed below.
light_def(wall_torch, 6, 90, 255, 150, 60, 1).
light_def(hand_torch, 5, 85, 255, 165, 75, 1).
light_def(lava, 3, 70, 255, 90, 25, 1).
light_def(beetle, 2, 55, 255, 120, 40, 1).
light_def(ember, 4, 100, 255, 205, 120, 1).
light_def(ice, 1, 18, 150, 215, 255, 0).
light_def(snow, 1, 14, 215, 235, 255, 0).
light_def(fish, 4, 70, 90, 255, 215, 0).
light_def(undergrowth, 2, 18, 140, 255, 120, 0).   % (the Root Forest: fungus glowing in the undergrowth)
light_def(spell, 6, 80, 205, 225, 255, 0).
light_def(aurora, 0, 40, 80, 255, 170, 0).
see_light(15).        % (the light a square needs, to be seen beyond the hero's own light)
own_light(2).         % (how far the hero - and Lydia - sees in the dark)
% where the worlds put their light: wall torches in so many rooms (%, the start's and the shop's
% always); aurora over so many caverns; a glowing fish by so many halls
torch_rooms(cellars, 70).
aurora_rooms(frost_caves, 25).
fish_rooms(drowned_halls, 65).
fish_leash(3).        % (a fish swims no further than this from where it was spawned)
