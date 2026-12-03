# The PLATO IV display, and what it means for Ember Vaults' pictures

Notes for choosing a character style that is richer than the current vector drawings but still
reads as PLATO, aiming at classic-Macintosh-level pixel art.

## What the terminal could do

| | PLATO IV student terminal |
|---|---|
| Screen | a neon plasma panel, **512 x 512** dots, each **orange or black** - nothing between |
| Memory | the panel *is* the memory: a lit dot stays lit with no refresh, so a picture costs only the data that draws it |
| Text | characters **8 x 16** dots, so a 64 x 32 grid; **4 sets of 63 characters**, two fixed in the terminal and two **loadable** by the program (126 user-designed characters) |
| Drawing | hardware point plotting and line drawing; TUTOR's `-draw-` (with `skip` to lift the pen) and `-circle-`; an erase mode |
| Speed | **1260 baud**: 60 words a second, about **60 lines or 180 characters a second** |
| Other | a 16 x 16 infrared touch panel; a microfiche selector projecting colour slides on the back of the screen; a random-access audio disk |

The speed decides the style. A dot plotted alone costs a word, so a dithered figure of 2,600 lit
dots takes about 43 seconds to appear. Lines are cheap (60 a second, any length), which is why
PLATO pictures were line drawings. Characters are cheaper still per dot: one 8 x 16 cell is 128
dots for a third of a word. So the way to put a *detailed, movable* picture on PLATO was to design
custom characters and print them: a 64 x 128 figure is 8 x 8 cells, 64 characters, about a third
of a second, and moving it means reprinting a handful of cells. The catch is the budget: 126
loadable characters for everything on screen at once.

The classic Macintosh (512 x 342 at 72 dpi, 1 bit, black on white) sits close: the same width in
dots, also one bit deep. The difference is that its screen is a frame buffer in RAM, so any
dot is free, and MacPaint's 8 x 8 fill patterns stand in for grey. That is the aesthetic the
request points at; on PLATO it would be "custom characters, dithered by hand".

## What was chosen

The portraits (the heroes, Brannoc, the monsters met in a fight) are microfiche plates
(`vaults_slides.py`): the slide selector's colour pictures, projected behind the panel. Each is
an ink drawing (`examples/games/vaults/portraits/`) set on a cream page in one common frame - title,
caption, frame code - and then put through the projection (soft focus, grain, faded dyes, the
lamp's hot spot, dust, the electrode mesh); a monster with no drawing gets a plate of a question
mark. The pack shows the hero on a plate of their own, without weapons, with what is worn in
slots round them; a thing with a picture (`portraits/items/`) is a little plate in its slot.
The map is style A: each thing on it
16 x 16 dots, two characters, a tile (`vaults_dots.py`); there is no budget of 126 loadable
characters to keep to (52 pictures take 104: the portal's arch, the level-up gifts' emblems,
the spells' symbols and every thing carried among them - the pack shows symbols only - a spellbook shows a spell's symbol, and its plate only when
it is chosen). What moves on the map - a step's glide and hop, a portal's turning vortex, rays
flung out at a new level - is drawn by the page, as PLATO's own lessons replotted characters and
lines.

## Emulators

- **pterm** (Cyber1): the terminal emulator for the preserved PLATO system on cyber1.org (the
  last CYBIS release on the Desktop Cyber emulator of the CDC hardware). Source available under a
  license held by Paul Koning, Joe Stanton and Dale Sinder; supports microTutor from version 6.
- **PLATOTerm** (Thomas Cherryhomes): terminal programs for 8-bit and other machines that render
  the PLATO protocol, including the Amiga.
- Worth borrowing from either: the exact 8 x 16 ROM character set (M0/M1), the plasma dot's look
  (round, slightly bloomed), and how the protocol draws characters and lines.

## The styles proposed (examples/games/vaults/style_study.py: run it to draw style_study.png)

From most PLATO-like to least, one figure rendered four ways:

- **A - PLATO character mosaic.** 1-bit orange dots at the panel's own scale, the figure built
  from 8 x 16 cells (64 x 128 dots, 8 x 8 cells). Authentic and cheap to move; the budget is the
  catch: this figure alone uses 38 of the 126 loadable characters, so three heroes, a monster
  and the map would not all fit at once without sharing cells.
- **B - plasma bitmap.** 1-bit orange dots, twice the size (96 x 192), dithered freely. The
  panel could show it; plotting it would take most of a minute, so it is PLATO's screen without
  PLATO's line. Best for portraits that do not move (the class choice, the shopkeeper's face).
- **C - classic Macintosh.** 1 bit, black on white, 112 x 224 at 72 dpi, black outlines and
  MacPaint-style fills per material (dithered skin, hatched cloth, flecked fur, speckled stone).
  Richest of the one-bit styles; it leaves the orange glow behind (an orange-on-black variant
  of it is the same pixels, inverted and tinted).
- **D - sword-and-sorcery palette.** A small palette (eleven materials, three shades each,
  ordered dithering). Least PLATO: colour, the look of late-1980s fantasy games.

Sources: [RFC 296](https://www.rfc-editor.org/rfc/rfc296.html),
[TUTOR (Wikipedia)](https://en.wikipedia.org/wiki/TUTOR),
[PLATO (Wikipedia)](https://en.wikipedia.org/wiki/PLATO_(computer_system)),
[Douglas W. Jones's PLATO pages](https://homepage.cs.uiowa.edu/~dwjones/plato),
[cyber1 pterm](https://www.cyber1.org/pterm.asp),
[PLATOTerm for the Amiga](https://github.com/tschak909/platotermamiga/wiki),
[Princeton paper on a PLATO IV BASIC](https://www.cs.princeton.edu/~appel/papers/MabryCAI.pdf).
