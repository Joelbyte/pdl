# Simulations: worlds that run on their own

    pdl web                 # then open http://127.0.0.1:8765/#simulation/life/life.lp (or fire, flow_field, wildfire, squads, flocks)

Programs whose rules advance a world tick by tick, with a page that keeps it running - you watch
it, and draw into it. Each page is a view (`NAME.view`, see `docs/pages.md`) that runs the
program beside it and carries its state from tick to tick in the engine.

| example | what runs | in Datalog |
|---|---|---|
| [`fire/`](fire) | a fluid with heat, buoyancy and combustion (lattice Boltzmann) | a step of collision and streaming over nine populations per cell; heat and smoke as two more lattices |
| [`life/`](life) | Conway's Game of Life, 256 x 256 | stage-indexed recursion: the next generation counts the current one |
| [`flow_field/`](flow_field) | thousands of units of a real-time strategy game streaming to a goal | every cell's distance to the goal under (min, +), and the way to walk from it |
| [`wildfire/`](wildfire) | a wildfire spreading over forest and grass on a generated terrain, forecast tick by tick until it is out | stage-indexed recursion, a stage per tick, with a coin per pair of cells (forest 70 %, grass 40 %: around the percolation threshold) |
| [`squads/`](squads) | squads of units walking to their goals over the same terrain, each squad's flow field computed at once | all squads' (min, +) fields in one fixpoint: terrain costs, climbs, water impassable |
| [`flocks/`](flocks) | units kept apart and grouped into flocks as they walk | neighbours by a spatial join over grid cells; flocks as connected components |

A small Life is also the tour's lesson on stages ([`../tour/22_stages`](../tour/22_stages)).

## Life

- `life.view`: Life for as long as you like. `life.lp` runs beside the page with `gens(1)`, a
  few generations a tick (speed: 1 to 240 a second), its board carried in its engine. It is
  drawn as PLATO IV's plasma panel would (the PLATO kit, one bit a dot: `docs/plato.md`): the
  newborn solid and blooming, the others alive with a dot of four dark where a cell has room,
  the just dead fading as dither. Draw on the board, load a pattern (a glider gun, an
  acorn, pulsars, spaceships, random, or `life.lp`'s own), change the board's size.
- On a GPU, Life is a stencil (a convolution per generation); here each generation is a stage.
  `bench/bench_gpu_examples.py` compares it with PyTorch.

## The flow field

- `flow.view`: a few thousand units streaming along the flow field's arrows; click to move
  the goal, paint walls (`wall/2`, the program's input), and the field is computed again
  (a wall stroke about 0.2 s, the goal 0.25 s, on the CPU: `dist` starts from its last table).
  Drawn in PLATO's one bit (the kit, `docs/plato.md`): the field as dither on open ground, more
  dots lit near the goal, forest short dashes, lakes rows, the goal a target of dots.
- Games compute flow fields on the GPU with a compute shader spreading a wavefront, pass after
  pass; here it is four rules under (min, +), plus the procedural map. King's Siege's swarm
  walks to the king the same way ([`../games`](../games)).

## Wildfire, squads and flocks

Three programs on one generated world (`wildfire/terrain.lp`: value noise as rules, a 64 x 64
sample), each with its page: `wildfire.view` lights a fire where you click and plays
wildfire.lp's forecast back a tick at a time (the ash does not burn again); `squads.view` walks
squads of units a cell a tick along squads.lp's `way`, with new orders every 15 s or where you
click, cells you block, each squad's field and arrows; `flocks.view` moves squads to their
beacons, keeps near units apart and groups flocks.lp's flocks (the near pairs drawn: the flocks
are their connected components). All three are drawn in PLATO's one bit (the kit,
`docs/plato.md`), with no hues: the ground's kinds are textures (wildfire: grass a few dots,
forest hatched, water rows, rock columns, ash bare; the fire a flickering raster, where it
started a flame; a key beside the map), and a squad or a flock is a shape - a disc, a block, a
triangle, a diamond, a ring, an open square, a cross, a star - its goal or beacon a flag with
that shape on it.

## Fire: fluid dynamics, heat and combustion in Datalog

`fire.lp` is a lattice Boltzmann fluid, the method many GPU fluid solvers use. Each cell of
an 80 x 60 lattice holds nine populations of particles `f(X, Y, I, F)`, one per direction. A
time step is one evaluation of the rules:

| physics | rules | |
|---|---|---|
| density and velocity of each cell | `rho`, `right`, `left`, `up`, `down`, `u` | sums over the cell's populations; momentum is what moves right minus what moves left |
| collision (BGK) | `post` | each population relaxes toward the equilibrium `W·ρ·(1 + 3 c·u + 4.5 (c·u)² − 1.5 u²)`: one formula |
| forces | `post` | heat pushes the populations upward (buoyancy), wind pushes them sideways |
| streaming, walls | `link`, `f1` | each population moves one cell on in its direction, or bounces back from a wall (no slip); `link` is computed once per wall layout |
| heat and smoke | `amount`, `gpost`, `g1` | two more lattices (five directions), carried by the flow (equilibrium `W·A·(1 + 3 c·u)`) and spreading, kept only where there is some |
| combustion | `burn`, `source`, `fuel1` | fuel above the ignition heat burns at a fixed rate, giving heat and smoke |
| boundary and start | `wall`, `air`, `post` | floor and ceiling are walls; left and right wrap around; air without a state starts at rest |

That is about 30 rules. Mass is conserved exactly (the populations only move and relax),
which the tests check, along with rest staying at rest and heat rising.

The page (`fire.view`) runs `fire.lp` beside it, two steps a tick, and gives it what the user
changes: walls, fuel, sparks, smoke sources and wind, as facts. It is drawn as a PLATO lesson
(the kit, `docs/plato.md`), one bit a dot: each cell's heat and smoke are densities shown as a
share of lit dots, heat as dispersed dots and smoke as dashes in rows, each cell the stronger of
the two; wood is hatched (sparse dots when nearly spent), walls solid (a thick one outlined,
checkered inside); a flickering flame figure stands on what burns, one for every four columns;
the flow is plain lines, and the embers a swarm the renderer carries along pdl's velocity
field. The tools are fuel, torch,
wall, smoke and erase. The three scenes are a campfire, a chimney (two fires in a furnace,
drawing up a flue) and a wind tunnel (smoke streaks around an obstacle and its wake).

### The state stays in the engine

A simulation's state is large: 43,000 populations plus the heat and smoke. So it never travels
to the page. The rules derive the next state (`f1`, `g1`, `fuel1`) from the state (`f`, `g`,
`fuel`), and the session makes it the state for the next step on the server:

```js
const sim = await pdl.open("simulation/fire/fire.lp");
const a = await sim.run({ spark: [[40, 3, 1.0]] }, ["u", "amount", "fuel", "burn"],
                        { carry: { f: "f1", g: "g1", fuel: "fuel1" },   // next state -> state
                          steps: 2,                                      // steps per request
                          once: ["spark", "add_fuel", "clear"],          // facts for one step only
                          columns: true });                              // typed arrays, not JSON values
// a.u -> {n: 4640, cols: [Int32Array X, Int32Array Y, Float32Array R, Float32Array UX, Float32Array UY]}
```

(`Engine.carry({"f": "f1"})` in Python; `Engine.steps({"f": "f1"}, n)` takes n steps, the loop in
Rust where every stratum the state reaches runs there.) Editing a rule on the page and pressing ▶ Run starts a
session on the new rules and moves the state across. For example, `buoyancy(-0.0025).` makes
heat sink. A larger lattice, a stickier fluid (`omega`), fuel that burns hotter
(`heat_value`) or slower (`rate`), or another combustion rule all work the same way.

### What the engine needed

Physics needs signed numbers and division. pdl's floats were non-negative, and a negative result
failed. Now:
- floats are signed float32, encoded so that ids still order like values (min, max and
  comparisons work on ids as before);
- `/` divides (always giving a float; by zero it fails);
- negative float constants are written `-1.0`.

Integers stay non-negative. A `sum` whose total is exactly 0 still has no row (as a count of 0).
That is why momentum is written as what moves right minus what moves left: both sums are
positive.

Speed came from three general changes:
- an arithmetic term is evaluated as a whole: its leaves are decoded once, each operation is
  one tensor operation, and the result is encoded once (before, every `+` or `*` converted
  ids to floats and back);
- rows with float columns pack into 63-bit keys when they fit (a float id has at most 34 bits),
  where before they were ranked column by column;
- non-recursive sums stop after their first pass.

Measured on the same program each time: the whole-term arithmetic took the collision rule
from 44 ms to 23 ms (at 96 x 72), and the packed keys took a step from 45 ms to 35 ms (at
80 x 60). Restating the rules for fewer joins and strata mattered as much: a `link` table for
streaming, and fresh cells created as rest populations instead of through a separate state.

### Cost per step

| lattice | CPU | MPS |
|---|---|---|
| 80 x 60 (the page) | 34 ms | 83 ms |
| 128 x 96 | 55 ms | 98 ms |
| 192 x 144 | 92 ms | 78 ms |

At 80 x 60 the page runs about 25 steps a second, with 2 steps per request and about 80 ms per
request including HTTP. A step evaluates about 20 strata over 43,000 populations. At this size
it is bound by the cost of each tensor operation, not by the data: the CPU time grows slowly
with the lattice, and the GPU's time stays nearly flat, so the GPU is ahead from about 192 x 144
on. A hand-written NumPy step is far faster. pdl pays for generality: joins, deduplication,
types. The point is that the physics is 30 rules a person can read and change while it runs.

**How hard is it?** `vaults_sim.py` plays the game by bots (`sim_bots/`: `reckless` charges
everything; `careful` reads the board, a turn ahead by its own model of the rules; `tactical`
plays the heroes' own moves as well as it can) on any version of the rules (`sim_rules/`: the
rules before the combat changes, and each round of them after), all three heroes on twenty
seeds each; `sim_results/` holds every run. A reckless player dies on the first or second
level, a few rooms in (the knight and barbarian a little later than the wizard).

**The fight lab** (`fight_lab/`): one fight at a time, fast. `model.py` is the combat of
`vaults.lp` in plain Python (about 55 µs a turn), with a switch for each design choice
(`Rules`: monster numbers and reaches, the shield's arc and chip, the bash's and the bolt's
throws, the back-off, the leap's breath, the whirlwind's charge, ...); `check.py` plays random
fights in real rooms in it and in the engine and compares every turn. `rooms.py` takes 648
rooms (with their corridors and doors) from real dungeons; `scenarios.py` sets fights of a kind
in them (rats, kobolds, beetles, spiders, skeletons, ghouls, an ogre, wraiths, the warden, or
the game's own mix at a depth), the hero at a door, the same fights for every class and every
set of rules. `players.py` plays them by classical search - the game is deterministic, so a
fight is planning: `reckless` (greedy), `careful` (one turn ahead), `tactical` (two, a
heuristic beyond), `perfect` (iterative deepening with a transposition table, two seconds a
move), each also `_plain` (without the class's own moves). `lab.py` runs them and compares
variants of the rules on the same fights:

    python examples/games/vaults/fight_lab/lab.py --players reckless,careful,tactical --n 4 --by-kind \
        --variant "no bash stagger: bash_stagger=False"
