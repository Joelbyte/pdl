# gpu_datalog

## Examples

Every example is a directory of its own, `examples/GROUP/NAME/`, its main program `NAME/NAME.lp`
(else `.pl`), its page and helpers beside it; `pdl web` lists the main program and shows the rest
as file tabs and a files menu. A new example: a new directory, its main program named after it. A
file two examples share lives in one and is named from the other by a relative path. Tests list
examples with `tests/example_dirs.py` (`mains`, `programs`), never by globbing a group's top level.

## Talking characters (Ember Vaults: Brannoc, Lydia, and any new one)

Before adding, changing or retraining a character, read
[examples/games/vaults/CHARACTERS.md](examples/games/vaults/CHARACTERS.md): the engine's architecture, the
step-by-step checklist for a new character (records, character file, intent weights, case
memory, the page, tests, stress rounds, A/B), and what to re-run after each kind of change.
Every generated `.lp` has a command that makes it; a stale one fails silently.

Before drawing a monster or a character - its plate, its figure on the map, its molten look and its
animated moves - read [examples/games/vaults/ART.md](examples/games/vaults/ART.md): the procedure, step by step.

Before adding a character, companion, class, monster kind, spell, effect, music mood, or changing
how a level is made (a world, a parameter, a constraint: levels.lp), read
[examples/games/vaults/EXTENDING.md](examples/games/vaults/EXTENDING.md): what is already shared (the `carries`
list and the `cast` of characters in vaults.view, the page's tables, the game's helpers) and which
abstraction to make first when that content arrives.

- Run the talk and the game's agents with `PDL_LLM=off`; the language model is parked in `llm/`
  (keep it, do not wire it back unless asked).
- One memory-heavy job at a time (a trainer, the full test suite, a stress round); never the
  full suite under `PDL_TORCH=numpy`.
- After changing a shared `examples/games/vaults/talk_*.lp`, run every character's talk tests.
- Ember Vaults is for adults: plain words about death are fine; no gore, nothing extreme.
