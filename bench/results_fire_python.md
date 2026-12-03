# Fire in Datalog against Fire in Python

`python bench/fire_python.py` (see its docstring): `examples/games/fire/fire.lp` (a lattice Boltzmann fluid
with heat, smoke and burning fuel) written again with NumPy arrays and with plain Python loops,
rule for rule, run on the page's campfire scene. Apple Silicon, CPU unless noted.

**The same simulation.** After 31 steps all three hold the same populations (41 760 flow, 5 407
heat and smoke, 72 fuel - no row in one and not another) and values within 7e-7 (float32 rounding).

**Time per step** (after the first step and a warm-up). Rows on the tensor path (`PDL_STENCILS=0`)
against dense tables (the default since Fire runs on them: the manual's "Dense tables"):

| grid | populations | pdl, rows (CPU) | pdl, tables (CPU) | pdl, tables (MPS) | NumPy | plain Python |
|---|---|---|---|---|---|---|
| 80x60 | 41 760 | 29.2 ms | 14.4 ms | 64 ms | 0.53 ms | 35.6 ms |
| 160x120 | 170 640 | 57.9 ms | 27.0 ms | 64 ms | 1.52 ms | - |
| 320x240 | 689 760 | 174.8 ms | 78.2 ms | 55 ms | 5.87 ms | - |

(The first measurements, before the tables and the earlier engine work, were 36.3 / 72.4 ms on
the CPU. Their 320x240 row was wrong: fire.lp made its columns from 16 x 16 digits, so the
program held at most 256 columns - a 256-wide lattice that wrapped at 320. Now 32 x 32: up to
1024; checked against NumPy at 320x240 too.)

- On tables the engine is 2 to 2.5 times faster than on rows, and 2.5 times faster than plain
  Python; NumPy is still 13 to 27 times faster. What remains is the engine's cost per operation
  (a rule is several small array operations in Python, each 0.05-0.2 ms) and per stratum, not
  the arrays: at 80x60 the strata take 7 ms of a step's 14, the run's setup, the carry (the
  state's rows made for the facts) and setting the page's facts the rest.
- On the page (fire.view: two steps a tick, and the page's own rules), a tick takes 28 ms,
  against 63 ms on rows.
- Where a step went on rows (80x60, 36 ms then): `post` (collision: f joined with u, four rules
  summed) 12.7 ms, `f1` (streaming: a join with `link`) 4.5, `u` 3.5, `gpost` 3.2, the five
  per-cell sums 6. On tables: `post` 2.1, `gpost` 1.9, `f1` 0.8, the rest 0.1-0.5 each.
- Why NumPy still wins: it knows the data is one grid - a population's neighbour is an array
  shift (`np.roll`), a cell's sum is an axis sum, and the whole step is a few dozen array
  operations. The engine evaluates rules: each a box made, inputs aligned to it, masks, a head
  table - general, and a few hundred operations a step.

## Other grid programs: what array operations would give

`python bench/grid_estimate.py`: two more programs whose rules read neighbours at fixed offsets,
against NumPy versions of the same rules (checked: the same populations, the same scores).

| program | engine | NumPy | |
|---|---|---|---|
| Life, 256x256, one generation (as the page runs it) | 23.3 ms (CPU) | 0.19 ms | 120x |
| Alignment, 300 pairs x 100 x 120 cells, once | 6.8 s (CPU), 0.86 s (MPS, the page's device) | 24 ms (anti-diagonal sweep) | 35x (MPS) |
| ... the same, whole arrays until nothing changes | | 1.29 s (124 rounds) | none |

- Life is Fire's case: every cell, every step, a stencil. Array operations would make a
  generation a fraction of a millisecond (today `cnt` and `alive` take 18 of the 23 ms).
- The alignment is a recursion: a cell's value needs its neighbours' final values. Array
  operations alone gain nothing - every cell recomputed each round until nothing changes is
  as slow as the engine on the GPU now. The gain needs the order of the recurrence (one
  anti-diagonal at a time), which the engine's semi-naive iteration follows only as a sparse
  frontier. The distance fields (swarm3d/flow, gpu/flow_field) are like this too.
