# PDL: PLATO Datalog

**Datalog with semirings and constraints on the GPU.** PDL - PLATO Datalog, `pdl` on the command
line - is named after PLATO IV, the 1970s teaching terminal whose one-bit orange plasma panel its
pages are drawn in ([docs/plato.md](docs/plato.md)).

pdl is a Datalog engine that evaluates programs bottom-up and set-at-a-time on tensors, with a
fixpoint loop that runs entirely on the GPU (Apple Metal through PyTorch's MPS back end) and a
portable path for the CPU and CUDA. Its language extends Datalog with what usually lives in
separate systems:

- **semiring aggregation** in rule heads and bodies: shortest and widest paths, counting,
  probabilities, Viterbi (`dist(X, Y, min(D))`, `sum(1 : edge(X, _))`);
- **recursion in rounds** through negation and aggregates (stage-indexed recursion): the Game
  of Life, retrograde analysis, value iteration, k-means;
- **compound terms, lists, sets and signed floats** as values;
- **constraints** over the integers (difference bounds, octagons, finite domains), and
  constrained atoms carrying a **semiring value per assignment** (a whole DP table as one tuple).

It is a command-line tool used like clingo, a toplevel and Emacs mode used like SWI-Prolog's,
a Python library, a SWI-Prolog library whose predicates return CLP(FD) constraints, C and C++
bindings, and a web server that shows every program as an interactive page: a picture of its
model beside its editable source. The same pages run as a static site, with pdl in the
visitor's browser, which is how this repository's GitHub Pages site works.

```prolog
edge(a, b, 2). edge(b, c, 3). edge(a, c, 9).
dist(X, Y, min(D)) :- edge(X, Y, D).
dist(X, Z, min(D)) :- dist(X, Y, D1), edge(Y, Z, D2), D is D1 + D2.
% ?- dist(a, c, D).
%    D = 5.
```

## Install

Python 3.10 or later, PyTorch and NumPy:

```bash
python3 -m venv .venv && . .venv/bin/activate
```

```bash
pip install -e .            # pdl, its pdl and pdl-swipl commands, torch and numpy
```

The GPU path needs an Apple Silicon Mac (MPS); elsewhere pdl runs on the CPU (or CUDA, on the
tensor path). Optional parts:

- **SWI-Prolog integration:** SWI-Prolog 9 or later, and `pip install -e ".[prolog]"` (Janus).
- **`library(fastfd)`**, a clpfd-compatible solver in C: `make -C fastfd`.
- **C/C++ bindings:** `make -C bindings` (see [`bindings/README.md`](bindings/README.md)).
- **The manual's PDF:** a LaTeX installation with latexmk; `python docs/build.py --pdf`.

## Use

```bash
pdl examples/tour/06_semirings/06_semirings.lp  # print the model, as clingo prints its first answer
```

```bash
pdl -i examples/tour/03_recursion/03_recursion.lp # an interactive toplevel: ?- path(a, X).
```

`--time-limit SECONDS` stops an evaluation that runs longer (between iterations; from Python,
`Engine.run(timeout=SECONDS)` raises `pdl.engine.Timeout`, and `Engine.stop` stops a run from
another thread).

In the toplevel, `?- web.` serves the program as a page (pdl web, in the background) and prints its address; with no program loaded it serves all the examples. `?- web(open).` opens the page too; `?- web(stop).` stops it.

```bash
pdl web --open                       # the examples as interactive pages, at http://127.0.0.1:8765/
```

```python
from pdl import Engine
e = Engine(open("examples/tour/06_semirings/06_semirings.lp").read(), device="mps")   # or "cpu"
e.run()
e.tuples("dist")
```

From SWI-Prolog (`pdl-swipl file.pl`), `gpu_program/2,3` loads a program whose predicates
become Prolog predicates; constrained answers arrive as CLP(FD) constraints, and
`gpu_batch/1` answers many demand-driven calls in one GPU round.

## Settings

Environment variables, all optional. (PDL was called gdl before: the old `GDL_*` names are still
read, each where its `PDL_*` name is not set.)

| variable | what it does |
|---|---|
| `PDL_COLOR` | `0` turns the shell's colours off, `1` / `256` asks for them through a pipe (`NO_COLOR` is honoured too) |
| `PDL_NO_ANIM=1` | the shell's colours without its animations |
| `PDL_WORKERS` | live worker processes for programs beside a page (default 4; `0`: in the server's own process) |
| `PDL_TORCH=numpy` | run on the NumPy stand-in for PyTorch (the browser's engine) |
| `PDL_LLM` | `off`: Ember Vaults' characters talk by rules only (the language model is parked in `llm/`) |
| `PDL_SMALL`, `PDL_MEMO`, `PDL_INCREMENTAL`, `PDL_DENSE_SUMS`, `PDL_STENCILS`, `PDL_DENSE_KERNELS` | `0` switches one of the engine's optimisations off (to compare; all on by default) |
| `PDL_IVM`, `PDL_IVM_STAGES` | `1` switches incremental view maintenance on (off by default) |
| `PDL_TRACE` | print the GPU-resident loop's steps |
| `PDL_PYTHON`, `PDL_ROOT` | for the C and C++ bindings: the Python to embed and the folder holding the `pdl` package |
| `PDL_PIL_PYTHON` | a Python with Pillow, for `python -m pdl.figure preview` when the running one has none |

## Documentation

- [`docs/manual/pdl-manual.pdf`](docs/manual/pdl-manual.pdf): the manual. It covers the
  language and its semantics, how evaluation works, the front ends, an application in depth
  (a real-time game whose rules are Datalog), worked examples of every semiring and constraint
  domain, and performance. Appendix A is the reference manual.
- [`docs/language.md`](docs/language.md): the definition of the language, one entry per
  construct. The reference appendix is generated from it, and the tests run its examples.
- [`examples/tour`](examples/tour): the language in 24 small programs, with their queries and
  answers as comments.
- [`docs/pages.md`](docs/pages.md): pages written as rules (views): the scene, events, state, figures.
- [`docs/plato.md`](docs/plato.md): making a page in PLATO's look - one-bit orange on black,
  figures, tiles and slides - with the PLATO kit, step by step from an empty folder.
- [`docs/notes.md`](docs/notes.md): design and engineering notes, with the measurements behind
  the design.

## Examples

Each example is a directory of its own (`examples/GROUP/NAME/`) whose main program is named after
it (`NAME/NAME.lp`, or `NAME.pl`); its page (`%! app NAME.view`), the programs the page runs beside
it and any other helpers live in the same directory. `pdl web` lists one entry per example - the
main program - and shows the rest as file tabs over the editor: the program, its page, the programs
it runs beside, and a **files** menu with every other Datalog file and note of the example (a large
generated file, such as trained weights, opens as its first lines, read only). A file an example
shares with another is kept in one of them and named from the other by a relative path
(`'../wildfire/terrain.lp'`, from `examples/simulation/squads/squads.view`).

| directory | what |
|---|---|
| [`examples/tour`](examples/tour) | the language step by step |
| [`examples/algebra`](examples/algebra) | orders and algebra: lattices as Hasse diagrams; Post's lattice (every Boolean clone, its co-clone, the clone some functions generate, the co-clone of some relations) modulo pp-interpretations and pp-constructions; and the algebra toolbox - relations or operations on up to four elements, the Maltsev conditions their clone satisfies, what follows (types, the complexity of CSP(Γ)), a base - each task under a time limit, on PLATO-style pages; and strong Maltsev conditions decided by a search in rules (from SWI-Prolog on your own machine: `04_maltsev/maltsev.pl`) |
| [`examples/playground`](examples/playground) | your own programs in `pdl web`, with tools for debugging: a program map, a rule profile, why and why-not explanations, and a run's changes; an exercise with two bugs |
| [`examples/lp`](examples/lp) | larger programs that combine semirings, constraints and negation: a critical path, a delivery plan, knapsack, the travelling salesman, a random walk (the manual's other examples are marked lines of the tour's lessons); and three run from SWI-Prolog on your own machine, Prolog searching and pdl computing (`route`, `exams`, `knapsack_bound`: each `NAME.pl` beside its `NAME.lp`; their pages run only the Datalog) |
| [`examples/gpu`](examples/gpu) | problems usually solved with GPU assistance: the 2x2x2 cube, read alignment, Graph500, Chomp, k-means, a neural network, language models (a small story model with a page, and a chat model run from Python) |
| [`examples/simulation`](examples/simulation) | worlds run tick by tick, with pages to watch and draw on: Fire (a fluid with heat and combustion), Life, a flow field of thousands of units, a wildfire, squads walking their flow fields, flocks |
| [`examples/games`](examples/games) | King's Siege, a real-time strategy game, and Ember Vaults, a dungeon crawl whose levels are made from data (`vaults/levels.lp`: each level's world, parameters and constraints) - with their rules in pdl and their own pages |
| [`examples/python`](examples/python) | larger programs built and run from Python: colouring, Fischer's protocol, knapsack |

## The web pages, and GitHub Pages

`pdl web [directories or files]` serves programs as pages. The pictures are inferred from the
shapes of the relations: graphs, grids, charts, trees, constraint regions and tables. The
queries written in a file are answered on a click, and editing a file in any editor redraws
its page. A program can bring its own page, written as rules too: a *view* (`%! app NAME.view`,
see [docs/pages.md](docs/pages.md)) derives what the page draws and does, and a generic renderer
draws it - every example has one. A page may also be JavaScript that uses the program through
[`pdl.js`](pdl/web/static/pdl.js).

```bash
python -m pdl.web --export site      # the pages as a static site in site/
```

The static site holds every page's evaluation, computed when it is built. When a visitor edits
and runs a program, asks a query or plays a game, pdl runs in the browser: Pyodide (Python in
WebAssembly), with [`pdl/numpy_torch.py`](pdl/numpy_torch.py), a NumPy stand-in for the parts
of PyTorch that pdl uses on the CPU. The workflow
[`.github/workflows/pages.yml`](.github/workflows/pages.yml) builds the site and publishes it
with GitHub Pages: enable Pages for the repository, with GitHub Actions as its source.

In the browser pdl has one Python of a few GB at most, no GPU, and no SWI-Prolog:
- every example's page runs there, mostly as it does locally; the GPU examples are slower
  (the sequence alignment takes about half a minute to open);
- the dining philosophers seat at most 13 there (15 seats' deadlock check joins 46 million rows);
- the pocket cube turns and scrambles, but its distances and Solve need pdl on one's own machine
  (its search covers all 3,674,160 positions);
- the queries of the SWI-Prolog examples (`.pl` files) need a local SWI-Prolog with
  `library(gpu)`; their pages, which run the `.lp` programs, work.

A view tells the two apart by `in_browser` (it holds in the browser only); a `%! local_only
NAME` line leaves its program beside NAME out there, `%! in_browser NAME FILE` runs a smaller
FILE for it there, and `%! local_files` keeps large files off the site ([docs/pages.md](docs/pages.md)).

## Tests and benchmarks

```bash
pip install pytest
```

```bash
python -m pytest -q tests            # about 2,700 tests; GPU variants run on Apple Silicon
```

```bash
PDL_TORCH=numpy python -m pytest -q tests/test_engine.py     # the same engine on the NumPy stand-in
```

The tests compare the engine with an independent evaluator, with clingo and with SWI-Prolog
(when installed), check weighted predicates against their grounding, and check every example's
answers. [`bench/`](bench) holds the benchmark scripts and their recorded results
(`bench/results*.md`); the manual's performance section summarises them.

## Repository layout

| path | |
|---|---|
| `pdl/` | the engine (`engine.py`, `resident.py` for the GPU-resident loop, `parser.py`, ...), the front ends, `web/` |
| `pdl/prolog/` | `library(gpu)` for SWI-Prolog (`gpu.pl`, and `example.pl` to start from) |
| `pdl/dots.py`, `pdl/slides.py`, `pdl/figure_preview.py` | drawing tools for pages in the PLATO manner: dot pictures as `dots/3` facts, microfiche plates, figure preview sheets (`python -m pdl.dots`, `python -m pdl.slides`, `python -m pdl.figure preview`; Pillow: `pip install 'pdl[art]'`) |
| `fastfd/` | `library(fastfd)` |
| `bindings/` | C and C++ bindings |
| `emacs/` | `pdl-mode` |
| `docs/` | the manual, the language definition, `build.py` (generates the manual's reference appendix, examples and models) |
| `examples/`, `tests/`, `bench/` | |

## License

MIT; see [`LICENSE`](LICENSE).
