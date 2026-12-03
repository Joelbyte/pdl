# Making a page in PLATO's look

PLATO IV (1972) was a teaching terminal with a 512 x 512 plasma panel: every dot orange or black,
nothing between. Its lessons drew in lines and in characters the program designed itself, and
showed colour only on microfiche slides projected behind the glass. Ember Vaults draws in that look,
and so can any page: pdl has a **PLATO kit** for it.

This guide builds a small page from an empty folder, then lists what the kit gives you. It assumes
you know what a view is: a page written as rules, `NAME.view` beside the program
([pages.md](pages.md), "Views"). Background on the terminal and on the choices made for Ember
Vaults: [plato_display.md](plato_display.md).

![Lamplight: a room of wall tiles, a lamp whose light is dithered across the floor, a walker](plato_lamplight.jpg)

## 1. A first page in five minutes

The finished example is [`examples/playground/03_plato`](../examples/playground/03_plato): a
room, a lamp whose light falls off across the floor, and a walker going round the walls.

**The program** (`03_plato.lp`) says what the world is. Nothing in it knows about drawing:

```prolog
%! app lamplight.view
room(X, Y) :- between(0, 9, X), between(0, 6, Y).
lamp(6, 3).
light(X, Y, V) :- room(X, Y), lamp(LX, LY), D2 is (X - LX) * (X - LX) + (Y - LY) * (Y - LY),
    V is 0.8 / (1.0 + 0.3 * D2).
round(K, X, 0) :- between(0, 9, X), K is X.          % (and three more rules: the round)
laps(N) :- aggregate_all(count, round(_, _, _), N).
```

`%! app lamplight.view` names the page. `pdl web` lists the program once, and the page is its
first tab.

**The view** (`lamplight.view`) starts with the kit and the program:

```prolog
:- use_view(plato).            % the kit: theme, figure language, tiles, board
:- include('03_plato.lp').

plato_theme(plato1).           % one bit a dot (leave it out for PLATO's orange with shades)
title("Lamplight").
region(room, 0, 0, 10, 7).     % a drawing area: 10 x 7 units, y down
point_size(room, 1).           % a figure of size 1 is one unit wide
```

**The room** is a board: say which squares are open, and the kit lays a floor tile on each and a
wall segment on every side that meets no open square.

```prolog
board(room, room, 0, 0, 1).                  % board `room` in region `room`, corner 0, 0, a square a unit
board_floor(room, X, Y) :- room(X, Y).
```

**The light** is a raster. In one-bit mode a value from 0 to 1 becomes that share of lit dots
(ordered dither), fixed to the page so neighbouring squares join:

```prolog
cells(room, light, X, Y, V) :- light(X, Y, V).
ramp(light, heat).
```

**The figures.** A figure is a picture as data: parts laid down in order, the way a Game &
Watch's LCD segments are. Each part is an oval, a tapered limb, a bend or an outline, on a grid
(16 units a side here, y down):

```prolog
fig_grid(walker, 16).
fig_part(walker, head, 1, fill).  fig_oval(walker, head, 8, 3.5, 2.2, 2.2).
fig_part(walker, body, 2, fill).  fig_limb(walker, body, 8, 6.5, 8, 10.5, 2.2, 1.8, 0.3).
fig_part(walker, leg_l, 5, fill). fig_limb(walker, leg_l, 7.2, 11, 6, 15, 0.9, 0.7, 0).
% ... arms, the other leg
```

`fill` parts get a thin gap cleared round them, so separate parts never touch. `join` attaches a
part with no gap (an arm to a body), and `cut` takes a part out (an eye).

**Standing it on the board.** `board_piece(B, Id, X, Y, Figure)` puts a figure on a square. It is
drawn in the kit's look, `molten`: white-hot where a part is thick, dark red where it is thin.
Give it a new X, Y and it glides there.

```prolog
board_piece(room, walker, X, Y, walker) :- step(K), round(K, X, Y).
board_piece(room, lamp, X, Y, lamp) :- lamp(X, Y).
style(lamp, fig_loop, flicker).              % play lamp, lamp_f1, lamp_f2 round and round
```

A **loop** plays a figure's frames over and over. `flicker` shows `lamp`, then `lamp_f1`, then
`lamp_f2`. Make the extra frames from the first: `fig_like(lamp_f1, lamp)` copies it,
`fig_drop(lamp_f1, flame)` removes the flame, and the new frame then draws its flame a little
differently.

**The clock.** State the page keeps, and a timer that changes it:

```prolog
:- state step/1.
step(0).
timer(walk, 450).                            % the page sends ticked(walk) every 450 ms
tween(450).                                  % each move glides for as long as a tick lasts
add step(K1) :- ticked(walk), step(K), laps(N), K1 is (K + 1) mod N.
del step(K) :- ticked(walk), step(K).
```

Run it with `pdl web` (or `python -m pdl.web`) and pick `playground/03_plato` from the list. Edit
the view or the program on the page, or in your editor, and the page follows.

## 2. What the kit gives you

`:- use_view(plato).` (in [`pdl/views/plato.view`](../pdl/views/plato.view)) brings:

| | what | how |
|---|---|---|
| **theme** | PLATO's tones for the whole page: orange on black, a monospaced face, square corners | on by default; `plato_theme(plato1)` for one bit a dot |
| **figures** | the figure language ([`figure.view`](../pdl/views/figure.view)): `fig_grid`, `fig_part`, `fig_oval`, `fig_limb`, `fig_bend`, `fig_pt`, `fig_like`, `fig_drop`, `fig_moved` | [pages.md](pages.md), "Figures" |
| **the look** | every figure molten | `plato_look(L)` for another look on the whole page (`glow`, `night`, `lcd`, `amber`, `bloom`, `molten`); `fig_look(Id, L)` for one point. With the kit, use `fig_look`, not `style(Id, fig_look, L)` |
| **loops** | `flicker` (a flame), `spin` and `spin_fast` (a vortex), `life` (water, a fish, lava) over frames `F`, `F_f1`, `F_f2` | `style(Id, fig_loop, flicker)` |
| **moves** | a few poses in turn, once: a blow, a step | `fig_seq(Seq, Step, Pose, Ms)`, then `style(Id, fig_play, Seq)` and a new `style(Id, fig_play_at, T)` |
| **tiles** | `wall_h`, `wall_v`, `door_h`, `door_v`, `floor` ([`walls.view`](../pdl/views/walls.view)) | as glyphs, or through the board |
| **board** | a grid of squares drawn with the tiles, walls where open meets closed, pieces on it | `board(R, B, X0, Y0, Cell)`, `board_floor(B, X, Y)`, `board_door(B, X, Y)`, `board_piece(B, Id, X, Y, F)` |

`board_piece` takes a dot picture's name as well as a figure's: a piece is whatever glyph it names.

The rest of the scene works as on any page ([pages.md](pages.md)): `node`, `label`, `text`, `box`,
`polyline`, `cells`, `slide`, `swarm`, `button`, `key`, `timer`, state. Give everything one of the
theme's tones: `line` (the orange), `hi` and `hot` (brighter), `mid`, `dim` and `faint` (dimmer).
Other tones a page may already use are not part of the scheme: `muted` and `soft` are pdl's, and
in plain `plato` the series `s1`..`s6` and `ok` / `bad` become brightnesses of the orange (pale,
mid, hot...), so they no longer tell things apart by hue - replace them with the tones above, a
pattern (one bit) or a word.

The example's second tab (`onebit.view`) shows how one-bit mode draws ramps, series and tints
side by side. `pdl web tests/pages` opens a test page with one figure in all six looks, a board and
every loop running.

## 3. One bit a dot

`plato_theme(plato1)` (or `theme(plato1)` without the kit) draws every dot either lit or dark,
as the plasma did:

| element | in one bit |
|---|---|
| `cells` with a ramp (`heat`, `glow`, `tint`, a colour) | ordered dither (Bayer 8 x 8): a value of 0.3 lights 30 % of the dots |
| `cells` with `ramp(L, signed)` | dots above 0, dashes below |
| a series `s0` .. `s6` as a fill | a pattern: solid, checker, hatched `/`, hatched `\`, rows, columns, sparse dots |
| a series as a line | a dash pattern |
| `cells` with a value `"s0"` .. `"s6"` | that series' pattern |
| a tint (a fill with `fill_alpha`) | dithered by its strength |
| a series fill with `fill_alpha` | the pattern, whole: the alpha is ignored (mark a chosen bar with a frame or a `hot` label instead) |
| strokes, outlines, text, panels | **not** dithered: drawn in their tone, so `dim`, `faint`, `hi` keep their shades of orange |
| `alpha`, `flicker` on a raster | fewer dots |
| `smooth`, `soften`, `fade` | ignored |
| figures, slides, swarms, curtains | as in `plato` |

Patterns and dither are fixed to the page, not to the shape: a face of a 3D object (`poly3`)
takes a series pattern, but the pattern does not follow its perspective.

Tips:
- **Keep a raster below 1 where something stands on it.** A fully lit square is solid orange, and
  an orange figure on it disappears. Lamplight's light peaks at 0.8.
- **Keep a raster sparse where lines are drawn on it.** An even mid-level dither hides the lines
  over it: King's Siege maps its flow field to at most a third of the dots, fading to none.
- **Dither needs room.** A value is a share of the dots in a cell, so a cell a few dots wide can
  only show a few levels; a cell smaller than a dot gets one dot (lit or not by the pattern).
  Fine rasters (Life at 256 x 256) read best as plain lit / dark.
- **Numbers on dither are unreadable.** A table of values in one bit: write the numbers, brighter as
  larger (`hi`, `line`, `mid`), and leave the ground dark.
- **`signed` in one bit:** its dashes fill whole rows above about 0.12, so keep |V| at 0.1 or below
  where lines are drawn over it (neural.view: at most 8 % of the dots).
- **Textures from names:** a `cells` layer whose values are tones or series is a fixed texture;
  `style(L, alpha, A)` then sets the share of its dots lit. Keep one layer's values all names or
  all numbers.
- **`fade` is gone in one bit.** For an afterglow (Life's dying cells), draw it as a layer of its
  own: the cells that just changed, at a lower value.
- **Categories become series.** Seven categories at most can be told apart: `s0`..`s6` are seven
  patterns. Need more, or need them told apart at a glance? Use labels, or figures.
- **Without `plato1`** the same rules draw PLATO's orange in shades. This is a fair choice for
  pages where a value's exact strength matters more than the period look.

## 4. Pictures of your own

Three kinds, from cheapest to richest. The tools that make them need Pillow:
`pip install -e ".[art]"`.

**Figures** (sections 1-2) are the default for anything that moves or animates. In the molten
look a figure's `tone` does nothing: its colour is its heat. Show a piece's state with
`style(Id, fig_heat, H)` instead (King's Siege: 1.5 chosen, 1.15 the king, 1.0 ready, 0.5 cooling
down - dull red), and a foe with `style(Id, fig_foe, 1)` (crimson metal). To draw one well
(a silhouette first, thick parts where the heat should show, poses from the same parts), follow
[`examples/games/vaults/ART.md`](../examples/games/vaults/ART.md); its figures are the worked
examples. To check one at the size it will be seen:

```bash
python -m pdl.figure preview examples/playground/03_plato/lamplight.view walker --out walker.png
```

The preview evaluates the whole view, the program it includes too: for a page with a heavy program,
keep the figures in a small file of their own (`pieces.view`, as King's Siege does, loaded with
`:- use_view(pieces).`) and preview that.

**Dot pictures** are PLATO's loadable characters: a 16 x 16 picture is two of its 8 x 16
characters. Draw them as text in a Python file beside the view (`NAME_dots.py`):

```python
# my_pictures.py
PICTURES = {"key": """
................
.....####.......
....#....#......
....#....#......
.....####.......
.......#........
.......#........
.......###......
.......#........
.......##.......
................
................
................
................
................
................"""}
```

```bash
python -m pdl.dots write my_pictures.py my_page.view      # dots(Name, Row, Text) facts, between markers
python -m pdl.dots preview my_pictures.py pictures.png         # needs Pillow (see above)
```

If the Python you run pdl with has no Pillow, run `preview` with one that has (e.g. the system's
`python3 -m pdl.dots preview ...`, from the repository's root); `write` needs none.

The view needs `% @dots begin` and `% @dots end` lines. `write` replaces what is between them,
and leaves the file alone if nothing changed. Then `glyph(Id, key)` draws the point as that
picture, each dot round with the panel's glow. Ember Vaults' map tiles are made this way
(`examples/games/vaults/vaults_dots.py`).

**Slide plates** are the only colour PLATO had: a microfiche slide projected behind the panel.
They suit a portrait, a place, or a thing worth a close look. Start from an ink drawing (black on
white, any size). The tool sets it on a cream plate with a title, caption and frame code, then
projects it: soft focus, grain, dust, the dot mesh across it.

```bash
python -m pdl.slides drawing.png slide_key.png --title "PLATE I.  THE KEY" --caption "Cold iron." --code "FICHE 1   A1"
```

```prolog
slide(room, key_plate, 11, 0, 16, 7, 'slide_key.png').     % in region room, behind everything else
```

From Python: `pdl.slides.page(...)` and `project(...)` (the module's docstring has the details).

## 5. Keeping it PLATO

- **One orange.** Use the theme's tones (`line`, `mid`, `dim`, `faint`), never a hex colour: a
  page then stays right in one bit and with the theme changed.
- **Lines and characters, not paintings.** PLATO drew lines quickly and dots slowly. Outlines,
  segments and small dot pictures read as PLATO; large filled areas don't, unless dithered.
- **Colour only on slides.**
- **Ground stays quiet.** Floors faint, walls lit, and what matters drawn on top (the board does
  this for you: its ground sits under everything and does not flicker).
- **Motion is sparse.** A loop on the things that live, a glide for what moves, and nothing else
  moving. A loop on a wall is noise.
- **One texture per square.** Don't lay dither, a pattern and a picture on the same square; let
  the thing on top have clear ground.

## 6. Things that catch you out

- **Sizes scale with the region.** `text/5` sizes, labels and `cursor/1` are in the region's
  units, so a small region (or `region_scale(R, 0.6)`) needs larger sizes: charts in the converted
  pages use 13 to 18.
- **A label shows only on a point of size 0.75 or more.** Make a point bigger with `size/2` and
  smaller units with `point_size(R, D)`, rather than shrinking it.
- **Clear ground under a picture.** A figure or dot picture over dither or lines is hard to read.
  Put a box in `bg` under it (`style(Id, z, -1)`), as PLATO's rewrite mode cleared a character's
  cell (Queens, TSP).
- **Write names yourself where lines are dense.** A point's `label` and `sublabel`, and
  `edge_mark`, are placed by the renderer without avoiding lines, and `mark/2` is drawn on the
  node. On a ring or a tree, write names with `text/5` outside the ring or beside the bracket
  (tour 01-10, prolog/exams).
- **Order of drawing.** `z` orders points only; boxes, lines and texts are each drawn in the
  order their rows arrive, which a page cannot count on. A `bg` plate covers the lines under it,
  but not reliably another box: to clear ground over a box, use a point (a node with
  `style(Id, z, ...)`) or leave room instead. A plain node has
  a `bg` fill: over a raster, give it `style(Id, fill, none)`.
- **Regions keep their aspect ratio**, and text keeps its size when the window grows: leave
  margins, and give a flat chart its own region with a sensible height.
- **No negative integers with weighted tables.** A program with weighted `sum(...)` tables or
  finite domains takes no negative integer anywhere on its page, view included: write a float
  (`style(Id, z, -1.0)`). The kit itself brings none.
- **Prefer a tone to `alpha` on strokes.** `dim` and `faint` are the period's way to step a line
  back; an alpha'd line is a colour PLATO had no way to show.
- **Screenshots:** a page draws its first scene in from the top over about two seconds; wait before
  judging it.
- **Starting the server:** `pdl web` from a terminal, or `?- web.` in pdl's shell (`pdl -i FILE`):
  it serves the loaded program's folder and prints the page's address; `web(stop)` stops it.
- **Opening a page.** `pdl web DIR` serves `http://localhost:8765/app/GROUP/NAME/NAME.view.html`;
  served one program alone (`pdl web path/NAME.lp`), it is `/app/NAME.view.html`.

## 7. Learn from

| page | shows |
|---|---|
| [`playground/03_plato`](../examples/playground/03_plato) | this guide's example: board, raster, two figures, a loop, a clock; and one bit's elements (`onebit.view`) |
| [`games/siege`](../examples/games/siege) | chess pieces as figures (`pieces.view`), state as heat, foes in crimson, a sparse raster under lines |
| [`simulation/life`](../examples/simulation/life) | a raster as plain lit / dark, newborn and dying cells as layers |
| [`gpu/chomp`](../examples/gpu/chomp) | a board of 16 x 16 dot pictures (`chomp_dots.py`), series patterns in a chart |
| [`tour/17_queens`](../examples/tour/17_queens) | a chessboard in dither, a queen figure on cleared ground |
| [`tour/18_puzzle`](../examples/tour/18_puzzle) | dot-picture digits, inverse video for a tile at home |
| [`tour/21_adventure`](../examples/tour/21_adventure) | a text adventure: a board of rooms, dot pictures for things, a terminal prompt, a parse tree in lines |
| [`lp/tsp`](../examples/lp/tsp) | a map: towns as dot pictures, the tour lit, other roads dotted |
| [`gpu/pocket_cube`](../examples/gpu/pocket_cube) | colours that are content, as six patterns - in 3D and on a net |
| [`gpu/philosophers`](../examples/gpu/philosophers) | figures in three poses, the state as heat |
| [`lp/delivery`](../examples/lp/delivery) | a van figure driving its route a road a tick |
| [`prolog/route`](../examples/prolog/route) | a tile-like map: a depot and numbered flags as dot pictures on cleared plates |
| [`simulation/wildfire`](../examples/simulation/wildfire), [`squads`](../examples/simulation/squads) | terrain as textures, squads as shapes instead of hues |
| [`tour/02_rules`](../examples/tour/02_rules) | a family as a bracket tree, a relation as a grid beside it |
| [`gpu/alignment`](../examples/gpu/alignment), [`tour/16_tables`](../examples/tour/16_tables) | plain `plato`: a graded heat map that one bit would lose |
| [`games/vaults`](../examples/games/vaults) | everything at full scale: map tiles, figures, slides, light, motion |
