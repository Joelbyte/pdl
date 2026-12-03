# A tour of pdl, in 24 small programs

Each file shows one part of the language, starting small; later files use what earlier ones
introduced. The queries are written in the files as comments (`% ?- goal.`) with the answer
the toplevel prints under each, so a file can be read on its own, or stepped through in Emacs.
`tests/test_tour.py` runs every query and checks that the answers are still the ones written
down.

| file | shows |
|---|---|
| [01_facts.lp](01_facts/01_facts.lp) | facts, constants, queries, conjunctions, `_`, comparisons, `findall` / `aggregate_all` at the prompt |
| [02_rules.lp](02_rules/02_rules.lp) | rules as joins, `\=`, several rules for one predicate, `listing` |
| [03_recursion.lp](03_recursion/03_recursion.lp) | recursion to a fixpoint (semi-naive), left recursion, cycles, same generation, `statistics` |
| [04_negation.lp](04_negation/04_negation.lp) | stratified negation (`not`, `\+`, `!`), Prolog's spellings of comparisons, `check` |
| [05_arithmetic.lp](05_arithmetic/05_arithmetic.lp) | `+ - * div mod min max`, `=` solved for one unknown, bounded recursion over numbers (Fibonacci, Collatz, Euclid) |
| [06_semirings.lp](06_semirings/06_semirings.lp) | aggregated predicates (`:- table d(_, _, min)`, or `min(V)` heads): shortest, widest and counted paths |
| [07_body_aggregates.lp](07_body_aggregates/07_body_aggregates.lp) | `sum` / `min` / `max` over literals in a rule body |
| [08_floats.lp](08_floats/08_floats.lp) | floats; the sum-product (probabilities) and Viterbi (most likely path) semirings |
| [09_sets.lp](09_sets/09_sets.lp) | finite sets as values: cliques, Held–Karp for the travelling salesman |
| [10_terms.lp](10_terms/10_terms.lp) | compound terms and lists, evaluated completely: routes as lists, taking terms apart, type tests |
| [11_demand.lp](11_demand/11_demand.lp) | Prolog list programs (`append`, `reverse`, N-queens) answered on demand (magic sets) |
| [12_symbolic.lp](12_symbolic/12_symbolic.lp) | symbolic differentiation on demand; simplification bottom-up over the subterms of a term |
| [13_timed.lp](13_timed/13_timed.lp) | constraints over difference bounds (`:- domain(dbm)`): a timed automaton, a schedule |
| [14_octagons.lp](14_octagons/14_octagons.lp) | octagon constraints (`:- domain(oct)`): `{X + Y =:= 10}`, a loop invariant |
| [15_finite_domains.lp](15_finite_domains/15_finite_domains.lp) | finite-domain constraints (`:- domain(fd(N))`): graph colouring, counting colourings |
| [16_tables.lp](16_tables/16_tables.lp) | weighted tables: knapsack, counting subsets, fewest coins |
| [17_queens.lp](17_queens/17_queens.lp) | a larger problem in three encodings: N-queens by sets + counting, by lists, and on demand (11) |
| [18_puzzle.lp](18_puzzle/18_puzzle.lp) | a larger problem: BFS over the 8-puzzle's 181,440 boards (one integer per board) |
| [19_points_to.lp](19_points_to/19_points_to.lp) | a real analysis: context-sensitive points-to for Java, contexts as lists of call sites |
| [20_swi.pl](20_swi/20_swi.pl) | pdl inside SWI-Prolog (`library(gpu)`): Prolog clauses, text files, search on top, demand, clpfd |
| [21_adventure.lp](21_adventure/21_adventure.lp) | fun: a probabilistic parser for a text adventure's commands - CKY in two semirings (best parse, total probability), parse trees as terms, ambiguity resolved by probabilities |
| [22_stages.lp](22_stages/22_stages.lp) | stage-indexed recursion: rounds through negation and aggregates - the Game of Life (a glider) and value iteration (a sum under a max), a round at a time |
| [23_interpreter.lp](23_interpreter/23_interpreter.lp) | an interpreter for a small imperative language with threads: its small-step semantics as rules over terms (the rest of the program, the store); every interleaving at once - a lost update, a naive lock, Peterson's algorithm |
| [24_functional.lp](24_functional/24_functional.lp) | a small functional language: its big-step semantics as rules; evaluated in parallel and shared for free - a divide and conquer in as many rounds as its call tree is deep, naive fib(25) in 26 calls |

## Pages

Most programs have a page written as rules beside them, `NAME.view` (`%! app NAME.view` in the
program; see docs/pages.md, *Views*), which `pdl web` shows: the family tree with the queries
lit (01) and the rules' facts as a grid beside it, a square's join lit in the tree (02); the graph
lighting what a node reaches, round by round (03); the strata as you move the start or toggle
edges (04); Fibonacci, Collatz and Euclid's squares (05); shortest, widest and counted paths with
editable weights (06, 07); a Markov chain with sliders, its states dithered as likely as they are
reached, and the most reliable route (08); cliques and Held-Karp's subsets (09); routes as lists
(10) - 01 to 10 in PLATO's one-bit look, trees as plain brackets and every name placed clear of
the lines; a timed automaton's zones, probed point by point, each location a fill pattern (13);
octagons point by point, the chosen relation's points dithered dense (14); a colouring's stage
tables, with edges to toggle, its three colours three patterns (15); the knapsack's table, traced
back, with items and coins to change, a heat map in PLATO's orange shades (16); the eight queens, with pins, on a
PLATO chessboard (dithered dark squares, molten queens) (17); the 8-puzzle, its tiles PLATO
characters (dot digits), played and solved on its 181,440 distances (18); points-to sets as k
and h change, each object a dot picture of its class (19); a text adventure that parses what you type, with its parse tree and CKY chart, drawn as a
PLATO lesson - the map a board of tiles and dot pictures, the chart in one-bit dither (21); Life
and value iteration a stage at a time, live cells lit with their counts in inverse video, the
values' curves four dash patterns (22); every interleaving of the threaded programs, the lock's
flaw framed (23); the shared call graph of a functional program (24) - 13 to 24 in PLATO's look,
one bit a dot but for 16. 11 and 12 (demand programs) have none yet:
a view cannot run them; 20 is SWI-Prolog. `tests/test_views_tour.py` steps each page.

## In Emacs

With `emacs/pdl-mode.el` set up (see the main README, *Interactive toplevel, and Emacs*), open a
file and:

* `C-c C-b` loads the buffer as the program (the file loaded before is unloaded), starting
  pdl's toplevel (`*pdl*`) if it is not running;
* `C-c C-e` runs the query on the current line (after `?-`) and moves to the next one, so
  pressing it repeatedly steps through a file's examples (the buffer is loaded first if it
  changed);
* `C-c C-z` switches between the file and the toplevel, where any other query can be typed;
* `C-c C-o` lists the clauses of the predicate at point.

The toplevel runs on the device chosen by `pdl-program-args` (`--device cpu` / `mps`), or by
`set_prolog_flag(device, mps)` at the prompt. `set_prolog_flag(profile, true)` prints the
time, memory and GPU use of every query; `time(Goal)` reports one query's time.

The SWI-Prolog example, [20_swi.pl](20_swi/20_swi.pl), runs in SWI-Prolog with pdl embedded:
`pdl-swipl examples/tour/20_swi/20_swi.pl` from a shell, or prolog-mode's `run-prolog` with
`prolog-program-name` set to `pdl-swipl`.

## In the browser

    pdl web --open               # http://127.0.0.1:8765/ (also: python -m pdl.web)

shows each program as a page: a picture of its model (a graph, a grid, a chart, a tree,
a region, tables - inferred from its relations, or named in `%! view` comments), its source
(editable: Run, Save) and its queries (click one: the toplevel's answer, ✓ if it is still the
one written in the file, and the answer highlighted in the picture). Editing a file in any
editor redraws its page. See the main README, *Programs as pages*.

## From a shell

    pdl -i examples/tour/03_recursion/03_recursion.lp            # the toplevel, with the file loaded
    pdl -i --profile --device mps examples/tour/18_puzzle/18_puzzle.lp
    pdl examples/tour/06_semirings/06_semirings.lp               # the whole model, as clingo prints it
