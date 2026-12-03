# Pictures of Ember Vaults: adding a monster or a character

Every creature in the game has two pictures:

- its **plate** (the microfiche card beside the map): a pen-and-ink drawing, projected as a plate;
- its **figure** (on the map): Datalog facts drawn by the page as Game & Watch segments, in the
  game's **molten** look, with **poses** that animate its moves.

This is the procedure for a new monster kind or a new character (NPC); everything else - items,
gear, food, spells, gifts, the ground - is drawn the same way (section 6). For a talking character,
also follow [CHARACTERS.md](CHARACTERS.md); for what is shared in the game's rules,
[EXTENDING.md](EXTENDING.md).

House rules that apply throughout:

- Run every Python with `PDL_LLM=off`, and one memory-heavy job at a time (an image model is one).
- Don't open the game page in a browser unless asked: it plays music aloud. To check the look in
  the game, mute first (below).
- Ember Vaults is for adults: menace is fine, gore is not.
- Lydia: never "he" or "she", in code, comments or reports.

---

## 1. The plate (microfiche)

1. **Draw the portrait** with the local image model (`imagegen.py`, FLUX.2 klein, guarded):

   ```bash
   ~/.venvs/imagegen/bin/python examples/games/vaults/imagegen.py --model klein \
       --prompt "A ... (what it is, its pose, what it holds)" \
       --ref examples/games/vaults/portraits/ghoul.png --size 1376x768 --seed 1 \
       --out examples/games/vaults/imagegen_trials/NAME_1.png
   ```

   - Give one or two existing portraits as `--ref`, so the house style (pen and ink, hatching,
     white ground) is kept. The script adds the style text itself.
   - Make two to four seeds and pick the best. Keep the candidates under `imagegen_trials/`.
   - Size: 1376x768 for a beast seen side on, 896x1200 or 768x1024 for an upright figure.
   - Several pictures at once go in a JSON job list (see the script's docstring); the model loads
     once.
2. **Copy the chosen picture** to `portraits/NAME.png`.
3. **Add a row to `SLIDES` in `vaults_slides.py`:**
   `"NAME": ("NAME", "PLATE N.  THE NAME", "A one-line caption, in the voice of the others.", "FICHE 12   Cn", PAPER)`.
   - A character turned foe has its plate named in `npc_plate/2` (vaults.view).
   - Its moods (`_calm`, `_glad`, `_cross`) are rows too, as Brannoc's and Lydia's are.
4. **Run** `python3 vaults_slides.py` from `examples/games/vaults/`. It writes every `slide_*.png`
   and the `slide_file`/`slide_geom` facts into vaults.view, between `% @slides begin` and
   `% @slides end`. Look at the new `slide_NAME.png`. `python3 vaults_slides.py NAME ...` makes only
   those plates and leaves vaults.view alone; `python3 vaults_slides.py --rows` makes no plate and
   only writes the block (the rows of everything, items included). A place that shows another's
   picture (`room_entrance`) is a row of `SHARED` in the script: never add rows to the block by
   hand, the next run drops them. (The page, the projection and the tools for
   taking a drawing apart are `pdl/slides.py`; the game's file holds its plates and its face,
   Georgia. `python -m pdl.slides DRAWING.png OUT.png --title ... --caption ... --code ...` makes
   one plate by itself, to try a drawing.)

## 2. The figure (the map's picture)

### What a figure is

A figure is parts laid down in order on a 64 x 64 grid, with y running down. The language is
described in [pdl/views/figure.view](../../../pdl/views/figure.view); read its header first.

- **Operations:**
  - `fill`: a solid part with a gap cleared round it, so separate things never touch;
  - `join`: a part with no gap (limbs on one body);
  - `cut`: details taken out of what's there, such as eyes, mouths, ribs and seams;
  - `behind`: drawn only into empty space, with a gap (hair, a cloak, a crest).
- **Shapes:** `fig_limb` (a tapered limb with a bulge), `fig_bend` (a curved tapering limb: tails,
  horns, claws), `fig_oval`, `fig_pt` (a polygon; add `fig_round` to round it or `fig_line` to make
  it an open line), and `fig_fine` (a detail shown only at large sizes).
- **Building on other figures:** `fig_like` (draw as another figure does), `fig_drop` (leave out
  one of its parts) and `fig_moved` (move or squash a whole figure, with all it holds).

### Where it goes

- One file per creature: `monsters/NAME.view`, starting with `:- use_view(figure).` and
  `fig_grid(NAME, 64).`
- Add one line to `figures.view`: `:- use_view('monsters/NAME').`
- The figure's name is the name the map draws:
  - **a monster:** its kind, as in `kind/7` in vaults.lp (the map's `mon_glyph`);
  - **a character:** its `npc_glyph/2` name, e.g. `brannoc` -> `keeper`, `lydia` -> `samurai`. The
    same figure serves the friendly character and the character turned foe.
- Follow the worked examples: `monsters/rat.view` (a beast, with its poses), the other files in
  `monsters/`, and the heroes in `figures.view`.

### Rules of the style

- **Facing:** a beast on four legs is drawn side on, facing right. An upright creature faces the
  viewer, a little turned, like the heroes.
- **Fill the box:** feet near y 60-63, top near 2-6. It must read at a glance at about 40-50 px
  (a map tile). A big monster (`big/1` in vaults.lp, like the ogre) uses the same grid and is shown
  about twice the size (`size(m(Id), 1.9)` in vaults.view).
- **Masses must be thick.** The molten look turns the depth inside a segment into its heat: thin
  parts come out dark red, thick ones white-hot. Give the body radius 2 or more; keep thin
  strokes for details (shafts, strings, whiskers).
- **Details are cuts** inside solid parts. **Separate things are `fill`**, parts of one body are
  `join`, and things behind are `behind`.
- **Order numbers** set what is drawn over what. Lay what is behind first (a tail, far legs).
- **Size:** about 30-90 parts.

### Check it

Draw a preview sheet (pdl/figure_preview.py):

```bash
PDL_LLM=off ~/.venvs/gpu-datalog/bin/python -m pdl.figure preview examples/games/vaults/monsters/NAME.view NAME \
    --out examples/games/vaults/imagegen_trials/monsters/NAME.png
```

Then look at `imagegen_trials/monsters/NAME.png`. It shows the figure NAME and its poses (`NAME_*`)
large, in a molten-like colouring, and at 48 px both molten and flat. Iterate until it reads at
48 px. With no NAME it shows every figure in the file. The sheet is drawn with Pillow; the
gpu-datalog venv has none, so the tool hands the drawing to a `python3` that has it (or
`$PDL_PIL_PYTHON`). Python can also load it: `from pdl.figure import load` (or `render`, `screen`).
(The old `imagegen_trials/monsters/preview.py NAME` still works.)

The old 16 x 16-dot picture (`vaults_dots.py`'s `SPRITES`, written into vaults.view by
`python3 vaults_dots.py` with `pdl/dots.py`) is only a fallback. A figure of the same name
replaces it on the map.

## 3. The molten look (automatic)

Every figure on the map is drawn by the page's shader (`pdl/web/static/view.js`, `FIG_LOOKS`)
in the look picked in the debug menu. Molten is the default; type `debug` on the title screen,
then 6-9 to switch. Nothing needs adding for a new creature:

- **Light and ground:** each figure takes in the light on its square (`fig_amb`, from
  `light_rgb` and the hero's own light) and the ground's heat (`fig_heat`: ice and snow cool the
  metal, lava heats it). These are the `amb_sq`/`sq_amb`/`heat_at` rules in vaults.view; a figure
  on a new kind of square (an NPC's, a new node) needs only an `amb_sq` rule and its two styles.
- **Foe or friend:** a monster gets the foe's crimson metal (`fig_foe`); a friendly character
  gets the hero's amber. A dazed monster keeps its sky-blue glow.
- **The beat:** the pulse follows the music's heartbeat (`pdlSound.pulse()`), or the view's own
  `beat` style when no music is playing.

## 4. Animation: poses and moves

A move is a few poses played in turn, as on a Game & Watch screen. The page shows `G_Pose` for so
many ms, then the figure at rest, with the LCD's quick fade between poses. The unlit poses show
faintly behind as ghosts.

### A monster

In its `monsters/NAME.view`, beside the rest figure, add three poses, each a figure of its own
built from the rest figure:

- `NAME_coil`: the wind-up of its attack;
- `NAME_strike`: the blow, with a motion mark (a thin `fig_bend` swoosh, or two or three short
  `fig_line` speed lines, op `fill`);
- `NAME_step`: a walking frame (the legs in the other phase).

Build each as `fig_like(NAME_P, NAME).`, then `fig_drop(NAME_P, Id)` for the parts that move,
then new parts with new ids (prefix `p_`). Or start from `fig_moved(NAME_P, NAME, DX, DY, SX, SY)`
to move the whole figure. A dropped part must come back under a new id; re-using the old id
clashes with the copied shape. `monsters/rat.view` shows all three.

The rest is already wired:
- the moves `fig_seq(attack, ...)` (coil 100 ms, strike 220 ms) and `fig_seq(step, ...)` (170 ms)
  are in figures.view;
- the triggers are in vaults.view: `mon_move` (attack when it strikes the hero or Lydia, step when
  it moves) and the ghosts (`mon_fig`).

To change a timing, edit `fig_seq`. A new kind of move needs a `fig_seq` and a `mon_move` rule.

The wizard's summons (`ember_imp`, `stone_hound`, `bone_archer`, `frost_wisp`, `moss_troll`) have the same three poses,
and three moves of their own in figures.view: `dart` (coil, strike, then `ember_imp_back`: in, bite, out again),
`guard` (`stone_hound_guard`: standing square, the hackles up) and `heavy` (the troll's slow coil and strike). Their
files are written by `imagegen_trials/brannoc_quests/summons.py`; change the script and re-run it, not the files.

### A character (NPC)

Draw the same three poses in its file (`monsters/GLYPH.view`). Then write its triggers in
vaults.view by name, as Lydia's are (`npc_move(lydia, attack)` on `game:l_cut_id`, `step` when
`lpos` changes). A character that never moves (Brannoc behind his counter) needs none.

### A hero, or a new hero move

The heroes' poses are generated: `vaults_poses.py` writes `pose_*` facts into `figures.view`
(between `% @poses begin` and `% @poses end`). A pose can turn the weapon group about the grip
(the arm follows), move a group of parts (the knight's shield), or add motion segments.
`fig_moved` makes whole-body poses (the leap). After changing a hero's figure, re-run:

```bash
PDL_LLM=off ~/.venvs/gpu-datalog/bin/python examples/games/vaults/vaults_poses.py
```

A new move needs:
- its poses, in `vaults_poses.py` (or as `fig_moved` facts);
- its `fig_seq`, in figures.view;
- a `hero_move` rule in vaults.view, on the game fact that marks the move.

The `hero_pose` rule names every pose for every hero, with or without the torch.

## 5. Checking it in the game

1. **Rules, without a browser:** open a view session in Python (`Workspace.open_view` /
   `run_session`, as in tests/test_view.py). Ask for `fig_part/4`, `style/3` and `fig_ghost/2`
   to see that the figure and its styles reach the page. Use the debug menu (`debug`, then a
   level key) to reach a level.
2. **The look, in the game** (only to check how it looks; the page plays music):
   - mute it first: in the browser pane, on the page's origin, run
     `localStorage.setItem("pdl-sound", JSON.stringify({vol: 0.6, muted: true}))`, then open
     `app/games/vaults/vaults.view.html` and check the "♪ off" button;
   - walk to the creature: the page's session `V` can be asked for `game:floor/2`, `game:mon/6`
     and `game:hpos1/2` (POST `api/session/run`), and keys sent with `KeyboardEvent`;
   - capture the canvas at device resolution, not the scaled screenshot;
   - if the browser pane is hidden, the browser throttles it to a few frames a second. Check poses
     by drawing frames at chosen moments (set `figPlays` and call `draw()`), not in real time;
   - close the tab, or stop the preview server, when done.
   - **Speed:** add `?perf=1` to the page's address for a meter in the corner. It shows frames a
     second, ms a frame and where they go (slides, cells, points, effects), and how many figures are
     drawn: rendered on the GPU, drawn from a still picture, and in how many batches. `?bloom=0`
     turns the bloom off, to compare. A figure whose look doesn't change over time (`fig_flicker` 0,
     not molten) is rendered once and then drawn from its picture, so give quiet things
     `fig_flicker 0`. The others are rendered together on one atlas and copied in one batch; each
     WebGL-to-page copy is a stall in Safari.
3. **Tests:** add the new figure to `tests/test_figure.py` (its poses load and differ from rest),
   then run:

   ```bash
   PDL_LLM=off ~/.venvs/gpu-datalog/bin/python -m pytest -q tests/test_figure.py tests/test_view.py tests/test_vaults_light_art.py
   ```

## 6. Things: items, gear, food, spells, gifts, the ground, the walls

Every other picture in the game is a figure in the same style and look: what lies on the map, the
pack, the spell book, the gift emblems, the ground, and the walls, doors and floor. They live in
`things/`, one file per group, each loaded by a `:- use_view('things/GROUP')` line in `figures.view` -
except the walls, doors and floor, which are generic: the PLATO kit's tile set, in pdl's own view
libraries (`pdl/views/walls.view`, loaded by `:- use_view(walls).`):

| File | Figures | Shown |
|---|---|---|
| `things/map.view` | `potion`, `gold`, `sword`, `flame` (the ember), `stairs`, `portal`, `vortex`, `cinder`, `shuriken` (Lydia's star), `t_torch` (a wall torch), `t_fish` | on the map: `thing/3` in vaults.view |
| `things/gear.view` | `staff`, `greataxe`, `chain_mail`, `robes`, `shield`, `pouch`, `torch` | the pack: `inv_glyph/2` |
| `things/food.view` | `fd_FOOD`, one for each `food_def` in vaults.lp | the map (`look/2`) and the pack |
| `things/spells.view` | `sp_SPELL`, one for each spell | the spell book (`bsym`) |
| `things/emblems.view` | `em_GIFT` (and `em_level`, the star) | the level-up gifts (`emblem/2`) |
| `things/terrain.view` | `t_ice`, `t_snow`, `t_rubble`, `t_tree`, `t_undergrowth`, `t_water`, `t_bridge`, `t_lava` | the ground (`ground_at`, `glyph(ground(X, Y), t_K)`) |
| `things/quest.view` | `copper_coil`, `cask_tap`, `tally_book`, `shop_bell`, `pewter_measure` (Brannoc's stolen things), `corwin_remains`, `corwin_plate`, `corwin_spear`; `spear_fly_e` ... `spear_fly_ne`, the spear in flight eight ways (`spear_fly(DX, DY, Fig)`) | the map and the pack, by their ids (written by `imagegen_trials/brannoc_quests/quest_things.py`) |
| `things/wares.view` | `hide` (the barbarian's hide armour), `armour_up` (the smith's work: a plate on an anvil), `strong_potion` (a strong healing draught), `blade_fine` (a master's edge: sword, whetstone, oil) | the pack, by their ids (written by `imagegen_trials/gear/wares.py`) |
| `pdl/views/walls.view` | `wall_h`, `wall_v` (a segment a side), `door_h`, `door_v` (a slab across the passage), `floor` (a small square a tile) | the map: `wseg(X, Y, S)` centred on side S of floor square X, Y; `door(X, Y)`; `flr(X, Y)` |

### Drawing a new thing

- Same rules as a creature (section 2): grid 64, thick masses, details as cuts, `fill` for
  separate parts. A thing is often shown smaller than a creature (a pack cell, a book page), so keep it to one
  clear silhouette and 10-40 parts.
- Name it by what shows it: a new item needs a `look/2` row (on the map) and an `inv_glyph/2` row
  (in the pack); a new spell is just `sp_NAME`; a new gift needs an `emblem/2` row; a new kind of
  ground is `t_KIND`; `pictured/1` in vaults.view also asks for its old dot picture
  (`vaults_dots.py`), the fallback.
- Preview a whole file: `python -m pdl.figure preview examples/games/vaults/things/spells.view
  --out examples/games/vaults/imagegen_trials/monsters/things_spells.png` (no NAME: every figure).

### The look

- On the map, a thing takes the heroes' look (`style(T, fig_look, L) :- thing(T, _, _), look_now(L)`)
  and the light on its square (`fig_amb`). Remembered things, out of sight, stay dim in the plain glow.
- On the panels (pack, book, gifts) the `invg`, `bsym`, `gift_em` and `gift_star` points take
  the same look. They get no ambient light, so they show the bare amber metal.
- The walls, doors and floor stay quiet, so what stands on them reads first: plain segments,
  no molten heat. Where you see now, walls glow in the `line` tone and the floor shows in `faint`.
  Remembered walls and doors are flat and dim (`fig_look` `bloom`: one cached picture, cheap
  however many there are). They have `style(Id, z, -1)`, so the page draws them under everything else.
  The segments are pointed at both ends, as an LCD digit's are, and leave a gap at every corner.

### Living things: loops

A thing that lives cycles through frames, as a Game & Watch screen does: `NAME` (rest), `NAME_f1`,
`NAME_f2`, each a figure of its own (often `fig_like` the rest with a few parts dropped and redrawn).
It is set going with a `fig_loop` style naming a loop, a `fig_seq` of the figure library
(`pdl/views/figure.view`: every page that uses figures has these):

| Loop | Frames | Used by |
|---|---|---|
| `flicker` | 140 / 120 / 130 ms | wall torches, the ember |
| `spin`, `spin_fast` | 170 ms each, 80 ms each | the portal's vortex (fast when it is about to send) |
| `life` | 420 / 380 / 400 ms | fish, water, lava (`ground_lives/1`) |

Each point loops at its own phase, so a row of torches or a lake of water doesn't pulse as one. A
new living thing needs its two frames, a `fig_loop` style rule in vaults.view, and a line in the
loop test in `tests/test_figure.py`.

## Where things are

| What | Where |
|---|---|
| Figure language, library rules | `pdl/views/figure.view` |
| Python renderer | `pdl/figure.py` |
| The page's drawing (shader, looks, poses, ghosts) | `pdl/web/static/view.js` (`drawFig`, `FIG_LOOKS`, `figField`, `figPlays`) |
| The heroes' figures and poses, and the moves (`fig_seq`) | `figures.view` |
| Hero poses generator | `vaults_poses.py` |
| Monsters and characters | `monsters/NAME.view` |
| Items, gear, food, spells, gifts, ground | `things/GROUP.view` (section 6) |
| Walls, doors, floor (the tile set) | `pdl/views/walls.view` |
| Living things' loops | `fig_seq` in `pdl/views/figure.view`, `fig_loop` styles in `vaults.view` |
| Preview tool | `python -m pdl.figure preview` (`pdl/figure_preview.py`) |
| On the map: looks, light, triggers | `vaults.view` (`look_now`, `sq_amb`, `hero_move`, `mon_move`, `npc_move`) |
| Plates | `portraits/`, `vaults_slides.py` (the game's plates; the projection: `pdl/slides.py`), `imagegen.py` |
| Dot pictures (the fallback) | `vaults_dots.py` (`SPRITES`; written by `pdl/dots.py`) |
| The PLATO kit (theme, the molten look by default, tiles, `board/5`) | `pdl/views/plato.view` (docs/pages.md, "Figures") |
| The looks side by side (a test page: `pdl web tests/pages`) | `tests/pages/figures_gallery.view` |
