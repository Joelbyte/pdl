# Pages: drawing a program in pdl's look

A program can have a page of its own, a game, a simulation or a picture that you interact
with, shown by `pdl web` beside its source (`%! app NAME.html` in the program). Every such page and
every picture of pdl web draws with the same small engine, `pdl/web/static/vec.js`, in the
same look, `pdl/web/static/theme.css`. A new example only describes *what* to draw. The look,
the glyphs, the bloom and the label placement come with the engine.

Start the server with `pdl web DIR` (it prints the address, http://127.0.0.1:8765/), or from the
toplevel with the program loaded: `?- web.` serves its folder in the background and prints its
page's address (`?- web(open).` opens it, `?- web(stop).` stops it). With no program loaded,
`?- web.` serves all the examples, as `pdl web` does.

To make a page in PLATO IV's look (one-bit orange on black, Game & Watch figures, tiles and
microfiche slides), start with [plato.md](plato.md): a guide from an empty folder, and the PLATO kit.

## Views: a page as rules

A page can also be written as rules, with no JavaScript: a *view*, `NAME.view` beside the
program (`%! app NAME.view` in the program). Post's lattice (`examples/algebra/02_post/post.view`) is
one. A view is a pdl program that includes the program it shows (`:- include('02_post.lp').`)
and derives a **scene**; `pdl/web/static/view.js`, which knows no app, draws it.

- **The scene.** pdl/web/static/view.js lists every relation it draws; in short:
  - *the page:* `title/1`, `subtitle/1`, `status/1`, and the look: `theme(Name)` (`pdl`, the
    default: this document's look; `plato`: a PLATO IV terminal, as Post's lattice has it) and
    `theme_token(Var, Value)`, any of theme.css's variables for this app (`theme_token('p-hi',
    "#ffd9a0")`). `tween(Ms)`: how long a move takes (1500 ms; 0: none). A single
    move eases in and out; moves that come one after another (units walking a cell a tick:
    a `tween` as long as the timer's period) glide on at an even speed, each over the time
    since the last, so nothing stops between cells.
  - *one bit:* `theme(plato1)` is `plato` with PLATO IV's one bit a dot: a dot is lit or it is
    not. A raster (`cells`, any ramp) is ordered dither (Bayer 8 x 8) of the orange on black, as
    many dots lit as the value says, crisp and fixed to the page so that neighbouring cells join;
    `signed` lights dots above 0 and dashes below. A series `s0`..`s6` is a fill pattern in a fill
    (solid, checker, hatched / and \, rows, columns, sparse dots) and a dash in a line; text,
    outlines and panels keep the plain orange, and any other fill (a tint) is dithered by its
    strength. `alpha` and `flicker` thin the dots; `blend add` blooms but is not added; `smooth`,
    `soften` and `fade` are ignored; slides, figures, swarms and curtains are as in `plato`. Without
    `plato1` nothing changes. `examples/playground/03_plato/onebit.view` shows it.
  - *regions:* `region(R, X0, Y0, X1, Y1)`, a drawing area with its own coordinates (Y1 < Y0:
    y up), `region_order/2`; they share the stage in rows (or columns), in their order, as fits
    best. Without
    one there is `main`, 0..1000 both ways. `camera(R, X, Y, W, H)`: R shows a W x H window
    around (X, Y), following it smoothly; `point_size(R, D)`: a point of size 1 is D wide.
  - *points:* `node(Id, X, Y)` (in main) or `node(R, Id, X, Y)`, `layer(Id, Y, Hint)` (placed
    on row Y by the page), `with(Id, Other)`; their looks `label/2`, `sublabel/2` (a second,
    smaller line under the label: `age 42`), `size/2`, `shape/2`,
    `color/2`, `glyph/2` (vec.js's glyphs, or the view's own: `glyph_path(Name, SvgPath)`, or a
    picture of plasma dots, `dots(Name, Row, Text)` a row of text a row of dots, `#` lit: the
    Vaults' map, two of PLATO's 8 x 16 characters a tile),
    `fill/1`, `dim/1`, `halo/1`, `dot/1`, `mark/2`,
    `hide/1`, and marks `cursor/1`, `pulse/1`, `frame/1`, `flash/1`, `countdown(Id, T0, T1)`.
    Points and their names keep a steady size on screen, as pdl's built-in graph draws them,
    whatever the region's scale (`point_size/2` makes them the region's own).
  - *edges:* `edge(A, B)`, `edge_style/3` (`lit`, `dotted`, `straight`, `arrow`), `edge_mark/3`.
  - *shapes:* `line/6`, `polyline(R, Id, I, X, Y)` (`closed/1`), `curve/7`, `arc/7`, `box/6`,
    `text/5`, `arrow/1`; `style(Id, Key, Value)` styles anything by its id: `tone`, `width`,
    `dash`, `fill`, `alpha`, `size`, `glow`.
  - *rasters:* `cells(R, Layer, X, Y, V)`, a cell per (X, Y), V through `ramp(Layer, heat |
    signed | glow | tint(Tone))` or a colour; `style(Layer, blend, add)` adds it as light,
    `smooth` scales it smoothly, `fade` eases one picture into the next, `flicker` (0..1) makes its
    strength waver as firelight does (Ember Vaults' light layers); sent as typed columns.
  - *curtains:* `curtain(R, Id, X0, Y, X1, H)`, an aurora's light: thin rays hanging from the line
    Y between X0 and X1, H high, swaying and brightening in slow waves, the foot's colour (`tone`)
    fading into the top's (`tone2`), `alpha`, `speed`; drawn frame by frame, added as light.
  - *slides:* `slide(R, Id, X0, Y0, X1, Y1, File)`, a picture (a PNG beside the view) projected
    behind everything else, as PLATO IV's microfiche selector projected colour slides onto the back
    of its plasma panel; `style(Id, alpha, A)` dims it. `slide_doll/7` (pdl/views/sketch.view)
    shows a body as a slide, the things it wears drawn over it in plasma lines at the slide's own
    anchors (`slide_file/2`, `slide_geom/6`, `slide_anchor/4`, `slide_painted/2`).
  - *swarms:* `swarm(R, Id, Max)`: particles the page moves frame by frame along
    `swarm_field(Id, X, Y, VX, VY)`, appearing at `swarm_source/4`, ending at `swarm_sink/3`
    (`swarm_life/2`, `swarm_drift/3`, `swarm_jitter/2`, `swarm_wrap/1`; `swarm_still/1`: they stay where they are, as a paused simulation does): Flow's units, Fire's embers.
  - *3-D:* `view3(R, Yaw, Pitch)` makes R's `poly3(R, Id, I, X, Y, Z)` polygons a scene in
    space (a drag in R turns it about, a double click turns it back); `solid(Id, S)` groups
    polygons into solids drawn far to near; `style(Id, lit, true)`: brighter where the light
    falls; `turn3(Key, S, AX, AY, AZ, Deg, Ms)`: solid S comes to its place turning about an
    axis, once (the pocket cube's turns). `region_scale(R, F)` gives a region more or less room;
    `region_overlay(R)` lays R out alone, large, over the others, which are drawn out of focus
    and darker behind it (the Vaults' pack).
  - *effects:* `effect(Key, Kind, Id)` (or at a place: `effect(Key, Kind, R, X, Y)`), played
    once, when Key appears. Kinds: `burst` (a ring), `shake`, `float(Text)` (rising words),
    `slash`, `slash(Tone)` or `slash(Tone, DelayMs)` (an arc swept across it: a blow), `zap(X,
    Y)` or `zap(X, Y, DelayMs)` (a flickering bolt from it to X, Y: a spell; a delay a dart
    each), `ring(Tone)` (rings and rising sparks: healing), `block` (a shield's flash). Key it by
    the turn (`fx(T, swing, Id)`) and each plays once a turn. Vaults' blows, sparks and mends.
  - *panels:* `panel(P, Title, Order)` beside the stage, `bar(P)` in the header, `card(P)`
    over the stage; each a list of lines by `O`, each line its pieces by `I`: `span/5`,
    `tag/5`, `icon/5`, `link/5`, `button/5`, `cell/6`, `option/4`, `field/5` (a text field),
    `range/7` (a slider), `meter/5` (a bar), with `on/2`, `off/2`, `button_note/3`, `tip/3`.
    A span's style may be a tone (`bad`, `ok`, `s1`). A list as a text is joined by ", ",
    `join(Sep, List)` by Sep.
  - *input:* `key(K)` (the keys it takes, atoms: `g`, `'G'`, `space`, `arrowleft`, `'alt+u'`),
    `pointer(R)` (presses and drags in R are events), `hover(R)` (so is the pointer's place).
- **Events.** What the user does is a fact for one step: `clicked(P, Id)` (a button, cell or
  link of panel P; `clicked(node, Id)` a node, `clicked(node, none)` none), `chose(P, Id)`,
  `typed(P, Id, Text)` (a string), `slid(P, Id, V)`, `pressed(K)`, and in region coordinates
  `down(R, X, Y)`, `drag(R, X, Y)` (a row per point since the last step), `up(R, X, Y)`,
  `point(R, X, Y)` (X, Y always floats: `floor/1` makes a cell of them); the clock's `ticked(Id)` and `rang(Id)` (below). The page sends them one
  step each, in order; a timer's tick, the pointer's place and a drag's points wait only once.
- **Time.** Every step has `now(T)` (the page's clock, ms) and `seed(S)` (a random number).
  `timer(Id, Ms)` in the scene makes the page send `ticked(Id)` every Ms ms while it holds (4 ms
  at least; a tick that finds one still waiting is dropped, so a clock faster than the steps runs
  as fast as they do - `examples/games/rush` ticks at up to ~190 a second);
  `alarm(Id, T)` sends `rang(Id)` once, at time T (keep T in a state: an alarm is withdrawn
  when it no longer holds).
- **State.** Relations kept from step to step, changed by
  `add p(...) :- Body.` and `del p(...) :- Body.` (the next state is p minus del plus add);
  their facts in the view are the start; `:- state p/n.` declares one that no rule changes
  yet. A state the program reads (an input it declares dynamic, as `ask_fun/3`) is the
  program's input: the view asks the program by changing it. A state the program gives by
  facts alone is a *parameter* (Life's `side/1`): its facts in the view, else the program's,
  are the start, and the view's state replaces them. One the program derives by rules is an
  error.
- **In the browser.** On the static site (`pdl web --export`, GitHub Pages) pdl runs in the
  visitor's browser: one Python of a few GB at most, no GPU. A view sees `in_browser` there (and
  nowhere else), so a page can offer what fits: the philosophers seat at most 13
  (`seated(N) :- seats(S), in_browser, N is min(S, 13).`). A view's `%! local_only NAME` line
  leaves its program beside NAME out there: its answers are none and what the view gives it goes
  nowhere, so the page says what needs pdl on one's own machine (the pocket cube: the cube turns,
  its distances and Solve need the search over every position, which does not fit). `%! in_browser
  NAME FILE` runs FILE for NAME there instead - a smaller version (Ember Vaults' characters: their
  rules without the case memory, bench/talk_site.py) - and `%! local_files F ...` leaves files only
  the local programs read out of the site's `pdl.zip`, which every page's visitor downloads.
- **Where the time goes.** `?perf=1` after a page's address shows a meter: frames a second and
  the drawing's cost, and each kind of step (keys, the clock, clicks) over its last 20 - its wait in
  the queue, its round trip, and how that splits into Python's run (set, run, read), JSON, the
  hand-over to the browser's worker (or the network) and the page's own build. `copy(pdlSteps)` in
  the browser's console copies every step's times.
- **Programs beside.** `:- program(trainer, 'neural_2_step.lp', [w - w1, b - b1]).` runs
  another program in an engine of its own, its names apart: the view reads its `p` as
  `trainer:p`, and a view rule with the head `trainer:q` gives it `q`'s facts (when it derives
  rows different from those it gave last; none leave them). It runs again when what it is
  given changes. `run(trainer, MaxSteps, Ms)` makes it take up to MaxSteps steps (at least
  one) within Ms ms, its carry list moving its state after each (`w`'s facts become `w1`'s
  rows); `ran(trainer, K)` then holds in the view's next run, once, as an event does. `reset(trainer)` starts it
  over; `refresh(trainer)` runs it again without a step (after its steps: its answers for
  the state they left - King's Siege: `refresh(game) :- ran(game, _).`). An action runs when it holds in a step's first run, or comes to hold later in the
  step (Ember Vaults: `run(game, 1, 1) :- game:again.`, one more step down the stairs). A
  fourth list names its *once* inputs: `:- program(game, 'vaults.lp', [hero - hero1, ...],
  [act]).` - what the view gives `act` holds for the game's next step only. Read a carried
  relation by its next state (`game:hero1`): the carried one is a step behind.
  **Time limits.** `time_limit(trainer, Ms)` cuts each run of the program beside at Ms ms (pdl's
  engine stops between iterations, stages and strata: `Engine.run(timeout=...)`), and
  `memory_limit(trainer, MB)` stops one whose join would take more; a run cut short gives the view
  none of its answers (its relations are partial), and `timed_out(trainer, Ms)`, `too_large(trainer)`
  or `failed(trainer, Text)` (an error) holds in the view's next run, as an event. `last_ms(trainer,
  Ms)` is its last run's time. A program beside with a time limit runs *apart*: in a thread of its
  own, outside the server's lock, so the page and other pages stay live while it works; the view
  asks for what it finds with a timer of its own (`timer(jobs, 40) :- busy.`), what the view gives
  it is held back meanwhile, and a change cancels the run (`Engine.stop`: it stops at its next
  check, an external predicate too, through `pdl.external.deadline()`) and runs it again on the
  new input. The algebra toolbox (`examples/algebra/03_algebra/algebra.view`) schedules its tasks
  this way, one at a time, each under the limit its slider sets.
  A large program beside (over a megabyte of text: Ember Vaults' Brannoc) is built in the
  background when the view first gives it something (Brannoc: when play begins), not before, and
  on the CPU in a worker process of its own, where it then lives and runs (pdl/web/worker.py: the
  server holds a stand-in, and only what the view gives it and what it answers cross, as tuples):
  the page and its menu show at once, the game plays on at its own speed while it is built and
  while it thinks, on its own core; the view's steps leave it out until it is ready, and only a
  step that runs it waits for it. Live workers are capped (`PDL_WORKERS`, default 4; 0: in the
  server's process, as before): beyond it, the least recently used one closes, and is built again
  if it is needed.
- **The examples' pages are views:** every example program has one beside it (`NAME.view`,
  named by its `%! app` line), from the tour's family tree to the games and the language model,
  except a few that a view cannot include: the tour's demand-only program (11), whose
  rules are safe only when called, and `20_swi.pl`, whose Datalog is kept in Prolog. (12's
  `d/3` is demand-only too: its page restates it bottom-up over the subterms of the one term it
  is given, as the lesson's simplifier works, and its test checks it against the program's
  own answers.) The
  SWI-Prolog programs (`examples/lp`, `examples/algebra/04_maltsev`) keep their Datalog in `.lp` files their pages
  include too: `exams`, `route`, `knapsack_bound` (the
  bound table, the optimum, and the branches the bound keeps or cuts) and `maltsev` (a relation
  clicked tuple by tuple, the identities' classes, and a witness found by rules - or the rows
  that rule one out). The tests
  `tests/test_views_*.py` play each one; `bench/bench_views.py` drives some as their pages do
  and times the steps (`bench/results_views.md`).
- **Keeping it smooth.** A step the user makes should answer at once, so the machinery does
  several things on its own:
  - A view runs only what it reads: the program's predicates that no view rule depends on are
    not evaluated (they are there for the program's own queries).
  - A program beside whose runs take long (over 60 ms, ever) does not hold up a click: the step
    answers with its last results and the page asks again at once for the new ones, showing a
    thin "working" bar meanwhile. The step's rules see what the page showed when the user acted.
    So do the steps (`run/3`) of a program beside that calls an external predicate (a language
    model: seconds), or that the view names in `respond_later(P)` (a character answering - the
    player sees their line first, then the answer): the step answers with what the view made of the user's act - a line typed
    shows at once - and the program's steps come in the page's next request (`ran/2` then). A
    panel's `span(P, O, I, cursor, T)` shows T and a glowing cursor meanwhile: someone answering.
    (`mark` and `mark_told` pieces are words marked in a sentence - glowing, or quieter - and a
    line with one flows as running text: Ember Vaults marks the words of what Brannoc knows.)
  - Every engine keeps its last few results per stratum, by the content of what they read: a
    setting seen before (a slider moved back, a toggle) is instant.
  - The page's clock and random seed, and its pointer's coordinates, are typed from the start
    (wide values, floats), and a view's engine has room for negative numbers from the start, so
    none of them makes a run start over with its cache dropped.
  - A state's next value, (rows − del) ∪ add, is made by the server from the rows' hashes, and
    keeps its content's version: a state that did not change makes no stratum run again.
  - A program can carry its own work forward: the language model's key-value cache is two
    states (`kcache`, `vcache`) the view grows a piece at a time, so a step computes only the
    new piece; a unit silenced in layer L keeps the cache of the layers before it, and the
    program resumes at L from that layer's cached input (`resume/4`). Pictures that would grow
    with the story show a window of the last pieces.
  - A state's columns are typed (floats, wide values) at the first step, to a fixpoint (a
    state whose additions read another state): a state first filled later does not change the
    run's signature and drop its cache. An integer shown as text is best made a float
    (`float_integer_part(V * 1000.0) / 1000.0`, not `round(V * 1000) / 1000`): a large
    negative integer widens the engine's ids, and that too drops the cache.
  - A heavy change can also be split in the view itself: show the choice at once (a state), and
    give it to the program at an `alarm` (Flow's goal), or when a stroke ends (Flow's walls).
  - A program whose heavy runs are many small rounds - a wavefront over a map, a hundred rounds
    or more - is best given `%! device mps`: the GPU-resident loop runs many rounds per launch.
    Flow's new orders recompute every squad's field in 40-55 ms there, 230-250 ms on the CPU, a
    pause its walking units showed; its ticks are as fast either way. (Without the device, the
    server's is used.)
  - A simulation that ticks takes strokes the same way: kept as the view's state and drawn at
    once, given to the program at its next tick, cleared when it has run (`ran/2`) - Fire's
    brushes: a stroke answers in under 10 ms, not after a physics step of its own.
  - The page makes its panels again only when they changed, and never while a button is held
    (a ticking page made its buttons anew every frame, and a click - a press and a release on
    one element - could be lost); a scene's regions are placed when it comes, not at the next
    frame, so a press finds them.
  `bench/audit_views.py` drives every example page as a user would - its buttons, options,
  sliders, keys, nodes, pointer regions and timers, read from the scene - and reports each
  step's time, the deferred results apart, and any error (`bench/results_audit.md`).
- **Constraint domains.** A program's `:- domain(fd(N))` or `:- domain(oct)` holds in the view
  that includes it and in a program run beside.
- **Ember Vaults** (`examples/games/vaults/vaults.view`) is the example of a game: keys and taps
  become `act`, the map follows the hero (`camera`), the log's sentences and the floating
  numbers are rules over the game's events. Its choice of a hero draws three portraits as
  PLATO drew: polylines of one glowing colour (outlines bright, details softer, a few hot or
  filled accents) and stippled dots (`box`es a point wide) for shading - the chosen one bright
  in corner marks, the others dim. The strokes are facts (`art_stroke`, `art_pt`, `art_dot`)
  that `examples/games/vaults/vaults_art.py` writes into the view from its drawings.
- **Files beside.** In pdl web a program whose page is a view shows a tab for the program,
  one for the view, and one for each file of a program the view runs beside (`:- program(N,
  'file.lp', ...)`) and each file that one includes: Ember Vaults shows `brannoc.lp`,
  `talk_core.lp` and `brannoc_distilled.lp`. Save writes the file and the page loads its
  programs again (Run is for the program and the view).
- **A step.** The events are set and the rules run; then the state moves on and the rules run
  again until it stays (an add may wait for what the program derives from the new state: the
  clone a function generates, touched once known). The scene is read from that last run, and
  only what changed since the last step is sent (as rows, or as typed columns for those the
  page asks so): a relation that changed in a few of its rows is sent as those rows, gone and
  new (Neural's crosshair: 2 lines, not the 1,465 of the contours with them). A step that changes only the view's state reruns only the
  view's rules (Post's lattice: about 50 ms; a question to the program, 0.2-0.3 s).
- **Device, edits.** A view runs on the device it or the program it includes names
  (`%! device mps`), else the server's; a program beside on the page's choice, else the
  view's own `%! device`, else its file's (the pocket cube's search on the GPU, Neural's small
  trainer on the CPU). A program beside first runs at the view's first step, with what the
  view gives it. In pdl web the editor has a tab for the program and one for its view
  (`post.view` beside `02_post.lp`): Run plays either as edited in the page, Save writes it,
  Revert goes back to the file. The view opens on the new rules and its state goes on (the
  programs beside keep their carried state too).
- **View libraries.** `:- use_view(sketch).` adds a library's rules to the view: a NAME.view
  next to it, else pdl's own (`pdl/views/`). **sketch** draws drawings that are data: a
  sketch is strokes on its own grid (`sketch_stroke(Name, S, Kind)`, `sketch_pt(Name, S, I, X,
  Y)`, `sketch_closed`, `sketch_dot` for a stipple), and `draw(R, Id, Name, X, Y, Scale, lit |
  dim)` puts it on the page, each kind's tone lit or dim (`sketch_kind(Kind, Lit, Dim, Width)`:
  out, det, acc, fill, glow - or the view's own). A paper doll: `doll(R, Id, Body, X, Y, Scale,
  Look)` and `wear(Id, Slot, Item)` draw each item with its grip (`sketch_grip`) on the body's
  anchor for the slot (`sketch_anchor`). The sketches are drawn in Python with `pdl/sketch.py`
  (strokes, arcs, mirrors, stipples, anchors), which writes their facts into the view.
  `wear_look(Id, Slot, Look)` lights or dims one worn item. **inventory** (it uses sketch) is a
  grid as games have it: `inventory(R, Id, X, Y, Cols, Rows, Cell)`, `stow(Id, K, Item, Count)`
  for item K (a sketch, drawn scaled to fit its cell by its `sketch_bounds`; a stack's count on
  it), a click chooses one (again: none), `inv_selected(Id, K, Item)`; what the choice does is
  the view's. Vaults' heroes are sketches: the class choice draws three dolls with their
  weapons, and the pack (key I) is a grid of what the hero carries beside the hero as a doll:
  the chosen thing shown on the body - the weapon in hand, the shield on the arm, potions on the
  belt, the gold's pouch, the wizard's spell stars, a finer blade's glints - the rest dim.
  **figure** is the figure language (below, "Figures"); **walls** its tile set: `wall_h`,
  `wall_v` (an LCD segment along a square's side), `door_h`, `door_v` (a slab across a passage)
  and `floor` (a small square a tile). **plato** is the PLATO kit, everything that makes Ember
  Vaults look like a PLATO IV terminal, for any page: `:- use_view(plato).` brings figure and
  walls, `theme(plato)` (`plato_theme(plato1)` in the view: one bit a dot), the molten look for
  every figure the page shows (`plato_look(L)`: another for all; `fig_look(Id, L)`: one point's
  own - with plato, not `style(Id, fig_look, L)`), and a board laid with the tiles:
  `board(R, B, X0, Y0, Cell)` puts board B in region R, square X, Y (y down) at `X0 + X * Cell`,
  `Y0 + Y * Cell`; `board_floor(B, X, Y)` and `board_door(B, X, Y)` say what is open, a wall
  segment stands on each side of an open square that meets none, and `board_piece(B, Id, X, Y,
  F)` stands figure F on a square as point Id (moved by a new X, Y). The ground is quiet (flat,
  still, under all else, walls in `line`, doors `mid`, floor `faint`); a tile is a square wide
  when `point_size(R, 1)`. [plato.md](plato.md) is its guide, `examples/playground/03_plato` its example.
- **Apart from the program.** Every predicate the view defines is its own (renamed `view:p`),
  so a scene's `size/2` is not the program's `size/2`; the view reads the program's
  predicates by their names. A state the program defines is an error.
- **What the renderer does.** It moves the nodes when their places change (an animated
  move; old edges fade, new ones are drawn in), bends an edge that would pass through a
  node around it, spreads `layer` rows, plots the first scene from the top, and keeps the
  look (docs above). pdl/view.py compiles a view; the server's `/api/view/open` opens one,
  and `run_session(settle=...)` runs its steps; `pdl.view(name)` in pdl.js.

## Figures

A figure is a picture as data, in the manner of Game & Watch: parts laid down in order, as an
LCD's segments are, drawn by the page sharp at the screen's own resolution (a shader in view.js)
and in Python by `pdl/figure.py` (`load`, `render`, `screen`: sheets and tests). The language is
`pdl/views/figure.view` (`:- use_view(figure).`; the PLATO kit brings it); its header says it all,
in short:

- **A figure** is `fig_grid(Name, N)` (N units a side, y down) and its parts,
  `fig_part(Name, Id, Order, Op)`, laid in Order. Op: `fill` (a solid part, a gap cleared round it
  first, so separate things never touch), `join` (no gap: a limb on a body), `cut` (taken out: an
  eye, a seam) or `behind` (only where the canvas is empty, a gap from the rest: hair, a cloak).
  `fig_gap(Name, G)` sets the gap (0.8 units).
- **A part's shape:** `fig_limb(Name, Id, X1, Y1, X2, Y2, R1, R2, Bulge)` (tapered, swelling at its
  middle), `fig_bend(Name, Id, X1, Y1, CX, CY, X2, Y2, R1, R2)` (curved towards CX, CY: a tail, a
  horn), `fig_oval(Name, Id, X, Y, RX, RY)`, or an outline `fig_pt(Name, Id, I, X, Y)` -
  a polygon, rounded by `fig_round(Name, Id, K)`, or an open line `W` wide by
  `fig_line(Name, Id, W)`. `fig_fine(Name, Id)`: shown only on a fine screen.
- **Built on others:** `fig_like(New, Old)` draws New as Old (and may add parts),
  `fig_drop(New, Id)` leaves one of Old's out (a dropped part comes back under a new id), and
  `fig_moved(New, Old, DX, DY, SX, SY)` is Old moved and stretched whole (a leap, a crouch).
- **Drawn:** a point shows it as any glyph, `glyph(Id, Name)`, at `size/2` and in its tone
  (`color/2`, `style(Id, tone, T)`); `fig_dots(Name, D)` shows it as a picture of D x D plasma
  dots instead; `fig_ghost(Name, Other)`: Other's segments faint behind Name's, as a Game &
  Watch's glass shows every pose. A new figure for a point that had another fades between them,
  as an LCD answers.
- **The looks:** `style(Id, fig_look, L)` (`FIG_LOOKS` in view.js) - `glow` (the default: the
  segments' light round them, flickering a little), `night` (PLATO's colours on Game & Watch's
  glass: each segment's shadow on what lies behind), `lcd` (dark segments on a grey-green panel),
  `amber` (dark segments, an amber backlight round the figure), `bloom` (a picture, the page's
  bloom over it: flat, cheap) and `molten` (Ember Vaults' look: the depth inside a segment is its
  heat, white-hot in thick parts, dark red in thin; `fig_amb` the light on its square, `fig_heat`
  the ground's, `fig_foe` 1 a foe's crimson metal, the pulse on the music's beat or `beat`).
  `style(Id, fig_P, V)` sets one thing of a look (`fig_glow`, `fig_flicker`, `fig_ink`,
  `fig_back`...). A figure whose look does not change (flicker 0, not molten) is drawn once and then
  from its picture; give quiet things (walls, floor) `fig_flicker 0`.
- **Moves:** `fig_seq(Seq, Step, Pose, Ms)` - a few poses in turn: a point showing G, given
  `style(Id, fig_play, Seq)` and a new `style(Id, fig_play_at, T)` (a turn), shows `G_Pose` for Ms
  at each step, then G again, each switch the LCD's quick fade.
- **Loops:** `style(Id, fig_loop, Seq)` plays a `fig_seq` round and round while the point shows,
  each point at a phase of its own; the pose `rest` is G itself. The loops every page has, in
  figure.view: `flicker` (140 / 120 / 130 ms: a flame), `spin` (170 ms a frame: a vortex),
  `spin_fast` (80 ms) and `life` (420 / 380 / 400 ms: water, a fish, lava), over the frames
  `G_f1` and `G_f2`.

`tests/pages/figures_gallery.view` (`pdl web tests/pages`) shows one figure in the six looks, the loops
running, and the tiles on a board; Ember Vaults' figures (`examples/games/vaults/figures.view`,
`monsters/`, `things/`) are the worked examples, and `examples/games/vaults/ART.md` the procedure
for drawing one.

## The look

Luminous vectors on true black, after PLATO's plasma panels, without imitating them:

- **One light.** An amber phosphor in a few intensities draws everything. These are the tones
  `hot` (selected, a cursor), `hi` (what matters), `line` (outlines, edges), `mid`
  (secondary lines), `dim` (structure: frames, ticks), `faint` (a lattice) and `ghost` (a
  tint). Text uses `text`, `soft` and `muted`.
- **A second hue only for data.** The series `s0`..`s6` (amber, teal, sky, rose, lime, lilac,
  sand) tell kinds apart: the swarm against your pieces, two curves, the faces of a cube.
  Never use them as decoration. `ok` and `bad` are for success and danger.
- **Thin crisp strokes with a soft bloom.** Lines are about 1 to 1.6 px wide. The bloom is
  the engine's: a blurred copy of the strokes underneath, drawn by the compositor. Fills are
  faint tints (`fillAlpha` up to about 0.2), or the heat ramp `vec.heat(t)` for fields of
  values. Don't use gradients, glows painted by hand, raster sprites or emoji - except a slide: a
  picture projected behind the panel (as PLATO's microfiche was), never drawn on it.
- **Type.** Titles use `font: "title"` (Space Grotesk) in sentence case, numbers and code
  `font: "mono"` (IBM Plex Mono), and other UI text `font: "sans"`. Never use all caps.
- **Touch keys.** HTML controls take the theme's components: `.g-bar` (a toolbar), `.g-btn`
  (an outlined, rounded key; `.on` lights it), `.g-seg`, `.g-chip` (a labelled number),
  `.g-panel`.

## Nothing overlaps

Text never lands on lines, shapes or other text:

- `pen.label(text, x, y, style)` places a label near a point at the first free spot around
  it (right, above, left, below and the corners, then a ring farther out). Only if all are
  taken does it use the least covered spot, with a dark halo. Everything the pen draws is
  noted for this: in SVG, every shape; on a canvas, what you draw with `{block: true}` and
  what you note with `pen.placer.block(x, y, w, h)`.
- `vec.placer()` does the same for drawings made without a pen (pdl web's graph and chart
  views use it).
- A heads-up display measures its text (`vec.measure(text, style)`), wraps long lines, and
  stacks its parts on narrow pages. Pages run both full-window and in a narrow frame beside
  the source in pdl web, about 430 px wide, so check both.

## The engine

```html
<link rel="stylesheet" href="../../static/theme.css">
<div id="stage" style="position:absolute; inset:0"></div>
<script src="../../static/pdl.js"></script>
<script src="../../static/vec.js"></script>
<script src="mygame.js"></script>
```

```js
const pen = vec.canvas(document.getElementById("stage"));   // or vec.svg(container): the same calls
let A = { move: [] };
pdl.open("games/mygame.lp").then(async (rules) => {
  A = await rules.run({ piece: [[0, 3, 4]] }, ["move"]);    // the rules' answers
});

pen.frame((t, dt) => {                                      // once per display frame
  pen.clear();
  pen.text(20, 34, "My game", { font: "title", size: 22, tone: "hi" });
  pen.box(40, 60, 300, 300, { tone: "dim", r: 8 });                // a frame
  for (const [x, y] of A.move) pen.circle(55 + x * 30, 75 + y * 30, 3, { tone: "hot", fill: "hot" });
  pen.glyph("knight", 145, 195, 22, { tone: "hi" });               // a stroke glyph
  pen.placer.block(134, 184, 22, 22);                              // (keep labels off it)
  pen.label("ready", 145, 195, { tone: "soft", r: 12 });           // placed clear of the rest
  pen.touch("piece-0", { x: 145, y: 195, r: 14 });                 // pen.hit(x, y) -> "piece-0"
});
pen.canvas.addEventListener("click", (ev) => { const [x, y] = pen.at(ev); console.log(pen.hit(x, y)); });
```

- **Pens.** `vec.canvas(container)` is for scenes that move: two canvases, the drawing and its
  bloom, sized to the container and to the screen's pixel density. `vec.svg(container)` is
  for pictures: the same calls draw SVG elements, and the bloom is an SVG filter.
- **Drawing.** `line`, `poly(points)`, `path(svgPathData)`, `circle`, `box` (`r` rounds it),
  `glyph(name, x, y, size)`, `text`, `label`.
- **Style.** Every call takes a style object: `tone`, `fill`, `fillAlpha`, `width`, `dash`,
  `alpha` and `glow`. Text also takes `size`, `font`, `weight`, `anchor`, `base` and `halo`.
- **Glyphs.** A 24-unit stroke library, `vec.GLYPHS`: the chess pieces, `enemy`, `flag`, `tower`,
  `tree`, `flame`, `drop`, `person`, `monster`, `star`, `heart`, `gem`, `cube`, `skull`,
  `house`, `sword`, `shield`, `arrow`, `plus`, `cross`, `target`, `sun` and `key`. Add your own
  with `vec.glyph(name, pathData)`, as an SVG path centred on 0.
- **Dense drawing.** Thousands of cells or particles draw straight onto `pen.ctx` (and
  `pen.glowCtx` for bloom) in one path per colour, using `vec.heat` and `vec.color(tone)`.
- **Theme and input.** `vec.theme()` gives the tones, series and fonts read from the CSS, so
  a page follows the theme. `pen.at(event)` turns a mouse event into page coordinates.

The views' renderer (`pdl/web/static/view.js`) draws every example's page with it, and pdl
web's built-in pictures use it too: the graph, chart, histogram and grid views
(`pdl/web/static/app.js`).
