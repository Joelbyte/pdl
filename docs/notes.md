# pdl: design and engineering notes

These notes record how pdl was built: each feature as it was added, with the reasoning, the
measurements of the time and the comparisons with other systems. They are the long companion
of the manual ([`docs/manual/pdl-manual.pdf`](manual/pdl-manual.pdf)), which describes the
system as it is, and of [`docs/language.md`](language.md), which defines the language. Where
they disagree, the manual and the language definition are current. Paths below are relative
to the repository root.

## Setup (macOS, Apple Silicon)

```bash
python3 -m venv .venv && . .venv/bin/activate
```

```bash
pip install numpy torch pytest
```

## Command line

```bash
pip install -e .      # once: the pdl and pdl-swipl commands
```

```bash
pdl examples/lp/shortest/shortest.lp
```

```bash
pdl --outf=2 --device cpu -c k=3 prog.lp facts.lp
```

The model is printed like clingo's first answer, or as clingo's JSON with `--outf=2`. A
stratified program has exactly one, and the exit code is 10, as with clingo.

* **Directives:** `#show p/n.`, `#const n = 10.` (overridden by `-c n=20`),
  `#include "f.lp".`, and `#domain dbm | oct | fd(D) | fd(D, Limit).`
* **Constrained atoms** print as `p(g;X1,X2|0<=X1-X2<=3,X2<=5)`, or as their integer points
  with `--points 0..9`.
* **Weighted atoms** print as the atoms of their ground program.
* **Negation:** clingo's `not p(X)` works, as do propositional atoms (`t.`, `s :- not r.`).

`tests/test_cli.py` checks the models of random stratified programs against clingo.

### Interactive toplevel, and Emacs

`pdl -i [files ...]` starts a toplevel like SWI-Prolog's ([`pdl/repl.py`](../pdl/repl.py)):

```
?- consult(tc).
% tc.lp compiled, 7 clauses, 0.002 sec
true.

?- path(a, X).
X = b ;
X = c ;
X = d.

?- aggregate_all(count, path(_, _), N).
N = 6.
```

* **Queries** are goals in pdl's syntax: conjunctions, comparisons, negation, body aggregates.
  A complete program is evaluated on its first query and kept, and each query then runs as a
  small program over the model. Answers are sets, so each distinct answer prints once. A
  query on one atom of a constrained predicate prints its constraints, for example
  `L = busy, {2<=R<=5, 0<=T-R<=3}`.
* **On demand:** a program with rules that are safe only on demand (Prolog's list
  predicates such as `app/3`, facts with variables) is queried on demand through magic sets.
  So `app(X, Y, [1, 2])` answers as in Prolog.
* **Built-ins** (`help.` lists them):
  * loading: `consult/1`, `[F, ...]`, `[user]`, `ensure_loaded/1`, `unload_file/1`, `make/0`,
    and `load_program/1` (consult a file as the whole program, unloading the others);
  * the program: `listing/0,1`, `check/0` (predicates used but defined nowhere), `model/0`;
  * changing facts: `assert/1`, `asserta/1`, `assertz/1`, `retract/1`, `retractall/1` (on
    asserted clauses);
  * all solutions: `findall/3`, `aggregate_all/3` (`count`, `sum`, `max`, `min`, `bag`,
    `set`), `forall/2`;
  * timing and flags: `time/1`, `statistics/0`, `set_prolog_flag/2` and `current_prolog_flag/2`
    (`device`, `domain`, `demand`, `max_iterations`, `answers`, `fd_size`, `profile`);
  * the session: `pwd/0`, `cd/1`, `ls/0`, `halt/0`.
* **Messages:** consulting reports errors as `ERROR: file:line: ...` and singleton
  variables as warnings, as SWI-Prolog does.
* **Profiling:** `pdl -i --profile` (or `set_prolog_flag(profile, true)` at the prompt)
  prints after each goal what it cost: wall and CPU time (user + system), time spent
  evaluating the program, the process's peak memory, and on a GPU its allocated memory, the
  memory its driver holds, and the number of reads from the device (each waits for the
  queued work: the tensor path's latency):

  ```
  ?- path(a, X).
  X = b ;
  X = c.
  % 0.248 s wall, 0.065 s CPU (0.054 user + 0.011 sys), 0.212 s evaluating the program | RAM peak 365 MB (+131 MB) | GPU (mps) 0.0 MB allocated, 41 MB held by the driver, 0 device reads
  ```

  `pdl --profile prog.lp` prints the same for one evaluation (`"Profile"` in `--outf=2`).

[`emacs/pdl-mode.el`](../emacs/pdl-mode.el) is `pdl-mode`, derived from Emacs's `prolog-mode`
(indentation, syntax; it is used for `.lp` files), with the REPL in a comint buffer `*pdl*`.
The keys are those of `prolog-mode`:

| key | action |
|---|---|
| `C-c C-b` | save the buffer and load it as the program (`load_program/1`: files loaded before are unloaded), starting the REPL if needed |
| `C-c C-f`, `C-c C-l` / `C-c C-r` / `C-c C-p` | consult a file / the region / the predicate at point |
| `C-c C-c b`, `f`, `r`, `p` | the same |
| `C-c C-z`, `C-c C-m` | switch to the REPL (`C-c C-z` there switches back) |
| `C-c C-q` / `C-c C-k` / `C-c C-o` | type a query / `make` / list the predicate at point |
| `C-c C-e` | run the query written after `?-` on this line (e.g. in a comment), consulting the buffer first if it changed; then go to the next such line |

In the REPL, `RET` on an `ERROR: file:line:` line jumps to the line. Setup:

```elisp
(add-to-list 'load-path "/path/to/gpu_datalog/emacs")
(require 'pdl-mode)
(setq pdl-program "pdl"                               ; or a venv's bin/pdl
      pdl-program-args '("-i" "--device" "cpu"))        ; options of the toplevel
```

[`examples/tour`](../examples/tour) is a tour of the language in 21 small, gradually larger
programs, meant to be read in Emacs: each shows its queries as comments, with the answers
under them (`C-c C-e` steps through them), from facts and rules through semirings, sets,
terms, demand and constraints to N-queens, the 8-puzzle, a points-to analysis and the
SWI-Prolog interface, and, for fun, a probabilistic parser for a text adventure's commands.
`tests/test_tour.py` checks every answer written there.

`tests/test_repl.py` checks the toplevel, and runs the Emacs mode in batch Emacs.
`tests/test_examples.py` checks every example in `examples/lp`, on CPU and GPU, also against
independent Python computations.

## Usage

```python
from pdl import Engine

e = Engine("""
    path(X, Y) :- edge(X, Y).
    path(X, Z) :- path(X, Y), edge(Y, Z).
""", device="mps")                 # or "cpu" / "cuda"
e.add_ints("edge", edges)          # [n, 2] numpy/torch array of non-negative ints (fast path)
e.add_facts("edge", [(1, "a")])    # arbitrary ints/strings (interned)
e.run()
e.size("path"); e.tuples("path"); e.tensor("path")   # count / decoded set / raw id tensor
e.add_ints("edge", more_edges)
e.update()                         # incremental: continue semi-naive from the new facts
e.last_update                      # {"mode": "incremental", "recomputed": [...], "new_tuples": {...}, ...}
```

**Incremental updates** (`Engine.update()`, insert-only). After `run()`, facts added with
`add_facts`/`add_ints` are deduplicated against the base, inserted, and propagated stratum by
stratum: a stratum whose positive body relations gained tuples runs one pass of the rule
variants that read those new tuples (every other atom reads the updated relation), then the
usual semi-naive loop; a stratum that *negates* a relation that grew (or depends on a
recomputed one) is re-evaluated from scratch, because its result may shrink; untouched strata
are skipped. If a new constant does not fit the key width (`run()` reserves one bit of headroom,
so constants up to about twice the original range fit), `update()` falls back to `run()`.
Updates run on the host loop (fused kernels), not in the GPU-resident loop. Deletions are not
incremental for `update()` (they would need DRed or counting).

**Min / max strata from their last run** (`run()` after `set_facts`; `Engine.incremental_min`,
`PDL_INCREMENTAL=0` to turn it off). A stratum of one min (or max) predicate, with no facts of
its own, whose rules read it at most once each and add to the value they read (`D is D0 + C`:
the head value is the recursive value plus terms free of it, through equations; it is used
nowhere else), whose negated inputs did not change and whose changed input rows are fewer than
a quarter of its table, starts from its last table instead of from scratch - flow_field.lp's
`dist` when the page paints a wall or moves the goal. From the rows its inputs lost and gained
(diffed against the relations it read last time, kept with the run cache): DRed for a monotone
aggregate. A group is *suspect* if a derivation that gives its stored value (a tight one) used a
lost row or a suspect's value; suspects are dropped, the rest keep their values (each got its
value in the last run from groups that had theirs already, the head value rising strictly with
the recursive one, so a non-suspect's tight derivation avoids every lost row), and the suspects
and what the gained rows give are derived again, then propagated to the fixpoint.
  With integer values (`pdl/minpath.py`) the recursion is kept as a weighted graph: a group is a
node, a recursive derivation an edge whose weight the rules give when evaluated with the
recursive value 0 (each rule's head extended with its source's columns), a non-recursive rule's
row a start. The edges are kept from run to run; only the sources whose derivations read changed
rows get theirs anew. Suspects are a breadth-first search along tight edges, the new values a
label-correcting loop over the edges out of what improved - a dozen tensor operations a round,
where a semi-naive iteration joins with `cost` again (0.4-0.7 ms a round on the CPU). Otherwise
(floats) the suspects are found and the values propagated by the rules themselves (and a stratum
whose suspects pass a third of its table is evaluated from scratch). flow_field.lp, 256 x 256 on
the CPU, `dist` alone: a 5-cell wall 13-40 ms, a wall shadowing a large area 50 ms, a goal moved
70-80 ms, against 420-490 ms from scratch (the first change after a full evaluation also builds
the graph, about 100 ms). Flow's page: a wall stroke 0.6 s -> 0.19 s, the goal 1.3 s -> 0.24 s (the
rest of a stroke is flow_field.lp's other strata - the arrows, the units' routes - and the
scene). `tests/test_incremental_min.py` checks every change against evaluation from scratch:
random walls and goals on a flow field, shortest paths with zero weights and cycles (integer and
float weights), longest paths (max), and the strata that must be evaluated from scratch.

**What a run makes from the rules, kept** (`Engine.memo`, `PDL_MEMO=0` to make it all again
every run, to compare). A page's step is one or two runs over a program of a hundred or more
strata, most of them small: what a run made from the rules alone - the strata in order with
each one's rules and what it reads, the predicates the page needs, the columns that hold floats
(made again when the rules, the float columns of the facts or the marked columns change) - was
made again every run, about 17 ms of a language model's step. And a stratum evaluated again
because an input changed, whose rows come out exactly as before, keeps its relation and its
version (early cutoff, as a build system has it), so what reads it is a cache hit, not run
again; constrained and weighted predicates excepted (their rows name tables made each run).
Measured (`bench/compare_ivm.py --flag PDL_MEMO`, the audit's steps both ways, the same results):
Post's lattice 1.69 s -> 0.73 s, Ember Vaults 2.22 -> 1.24, the Maltsev page 1.76 -> 1.09, Life
0.82 -> 0.68, the language model 2.89 -> 2.54, Fire 2.01 -> 1.86. Over every page's audit, the
steps over 100 ms went from 125 to 58 (since the start of this work), the median page's median
step from 9 to 6 ms.

What a run pays for the strata it skips (most of them, a cache hit each) was not the check of
their inputs (a µs a stratum) but three things before it: every derived predicate's relation of
its base facts, made for each run (about 70 a run on Fire) though a stratum reused never reads
it - now made when its stratum is evaluated; the key width's scan of every chunk of facts - now a
chunk's largest id is kept with it; and the float columns made again whenever an event's facts
(`point`, `drag`, `up`) came or went (24 of 54 runs on the language model) - the signature now
counts only columns the sticky ones do not have already. The language model's step 16.7 ->
13.5 ms. And a simulation's carried state (Fire's `f`, 40 743 rows) was deduplicated as facts
each tick, 3 ms, though a relation's rows are distinct and come in key order already: every key
`Codec.encode` makes (packed, packed with the data's widths, ranked) sorts the rows
lexicographically by their ids, so rows found strictly increasing (`_strictly_sorted`, a few
comparisons a column) are their own `_dedup` - checked for facts a carry set, not taken on
trust. Now 1 ms a tick (the float columns' ranking was most of it); Fire's step 36 -> 31 ms.

**Any stratum from its last run** (incremental view maintenance; `run()` after facts change;
`Engine.ivm`, `PDL_IVM=1` to turn it on - it is off by default, see the measurements below). A page's step changes a few rows - a click, a tick,
one more piece of a story - and a stratum whose inputs changed was evaluated from scratch, at
the cost of everything it derives rather than of what changed. Now (`Engine._eval_ivm`), from the
stratum's last result and the rows its inputs lost and gained (diffed by the rows' hashes, each
match checked row for row; or handed on by a stratum before it brought up to date the same way):
- *Non-recursive strata* (one predicate that does not read itself; sets, sums, min / max): the
  candidates are the head rows of the derivations that used a changed row - each rule evaluated
  with one atom reading only the rows it lost (the rest as they were) or gained (the rest as they
  are), a negated atom's changes read as one more atom beside its negation (with anonymous
  variables of its own: `\+ e(X, _)` is not `\+ e(X, 10)`). A set keeps its rows but those that
  may be gone, derived again (the rules restricted to them by an atom of them read first; a rule
  whose head's key variables no body atom has - `B is D * 1000 + I` - is evaluated whole and its
  rows restricted, as that atom would make a cross product), and adds the new ones (DRed: Gupta,
  Mumick and Subrahmanian 1993). An aggregate computes the groups of all candidates again, whole.
- *Stage-indexed recursion* (generations, layers): each stage's strata the same way, from the
  last run's rows of that stage and of the stage before (`Engine._ivm_stages`). Off unless
  `PDL_IVM_STAGES=1`: on the examples it was slower than from scratch (neural_verify's bounds
  layer by layer: 3.3 s against 2.2 s over its audit) - a stage's strata are cheap one by one,
  their dense tables become rows, and rows in their place slow what reads them.
- *Recursion whose inputs only gained rows* (an edge added; negated inputs unchanged): the last
  result continued semi-naively from what the new rows derive, as `update()` does
  (`Engine._eval_ivm_grow`). Lost rows in a recursion: from scratch (DRed's over-deletion is
  not done yet).
It is tried where it pays: a stratum that took over 2 ms from scratch (a stage's: always), with
changes and candidates under a quarter of its relations; where it declined, or took longer than
from scratch, it waits 1, 2, 4 ... 64 runs before the next try. Dense tables (the einsum path),
facts of the stratum's own, constraints and weighted strata are evaluated from scratch, as before.
Floats summed again in another order are equal up to rounding.
  Measured on the example pages (`bench/compare_ivm.py`, the audit's steps, both ways): the same
results, step for step, on all 63; the time within a few per cent either way on most, Post's
lattice 9-13 % faster, the dining philosophers 13 % slower, Fire 6 % slower. A page's step is
spread over many small strata, and the few costly ones are dense (einsums), stage-indexed, or
change whole with their input (a slider at the root, a new state space): keeping track of the
changes costs about what it saves. Hence off by default; on for a program with large relations
that a step changes a little. `tests/test_ivm.py` checks it
against evaluation from scratch on random small changes (joins, negation, sums, min / max,
findall, terms, stages, recursion); `bench/compare_ivm.py` drives every example page both ways
and compares every relation of every engine after every step.

Language: positive Datalog + stratified negation (`!p(X)` or `\+ p(X)`), comparisons
`= != < <= > >=` (`=` may bind a variable; Prolog's `=<`, `==`, `\==`, `\=` are accepted too), constants (non-negative ints, signed floats, lowercase
atoms, "strings"),
anonymous `_`. Integers compare numerically; strings compare by interning order.
Arithmetic `+ - * min(A, B) max(A, B)` over non-negative integers and signed floats, `/` (always a float), in comparisons and on the
right of `=`; aggregated heads `min(V)` / `max(V)` and counting heads `sum(V)` (next sections). Recursion
through negation and aggregates in rounds: stage-indexed recursion (below).

### Aggregates: the (min, +) and (max, min) semirings

```
dist(X, Y, min(D)) :- wedge(X, Y, D).                                  % shortest paths
dist(X, Z, min(D)) :- dist(X, Y, D1), wedge(Y, Z, D2), D = D1 + D2.
wide(X, Y, max(W)) :- wedge(X, Y, W).                                  % widest (bottleneck) paths
wide(X, Z, max(W)) :- wide(X, Y, W1), wedge(Y, Z, W2), W = min(W1, W2).
```

**Semantics.** A head argument `min(V)` / `max(V)` makes the predicate aggregated: one tuple
per value of its other arguments (the *group*), carrying the least / greatest `V` derivable.
All rules and facts of the predicate are aggregated the same way. This is SWI-Prolog's
mode-directed tabling (`:- table dist(_,_,min)`) and Soufflé's subsumption
(`dist(x,y,d1) <= dist(x,y,d2) :- d2 <= d1.`). In semiring terms ⊕ is the head's min / max
and ⊗ is whatever the body computes (`+` for the tropical semiring, `min` for the bottleneck
one). Downstream strata see one row per group, and can negate or filter it like any relation.

**Evaluation.** Semi-naive evaluation, with a different delta:
* every aggregated relation keeps a `best` map: the best row per group, sorted by group key;
* each iteration's candidates are reduced per group (sort by value, then a stable sort by
  group key, keep the first), then kept only if they strictly improve on `best`. The
  improvements are the delta;
* improvements are also appended to the relation, so it stays insert-only during the stratum
  and the joins and LSM runs need no changes. Joins may therefore also see superseded values.
  For bodies that are monotone in the value this cannot change the result. At the end of the
  stratum the relation is replaced by `best`.

**Restriction: values must move the head's way.** In a recursion, a `min` value only shrinks
and a `max` value only grows as evaluation proceeds. Superseded values stay visible to the joins, so a
head must only receive values that move its own way: a `min` head computed from a recursive
`min` value (through `+`, `*`, `min`, `max`), or from `C - V` / `C div V` of a recursive `max`
value, and the reverse for `max`. Otherwise an early best would never be replaced. The engine
refuses such a stratum with a `ValueError` (it follows values through `=` and through plain
predicates of the same recursion). Minimax is the typical case:

```
vx(P, max(V)) :- move(P, Q), vo(Q, V).   % a max of mins and
vo(P, min(V)) :- move(P, Q), vx(Q, V).   % a min of maxes: refused
```

So is `d(Y, max(D)) :- d(X, D0), e(X, Y), D = 200 - D0.`. Such programs need one stratum per
level (game depth), or an alternating fixpoint outside the engine. Values flowing in other
ways (through `mod`, terms, or into group columns) are not checked.

With `min` over the naturals every group can improve only finitely often, so evaluation
terminates. `max` over a cycle that keeps increasing does not; `Engine(max_iterations=N)`
turns that into an error.

**Arithmetic and key width.** Results can exceed every constant in the data (distances grow
past the largest weight), so packed keys could overflow. Any binding produced by arithmetic
is checked against the key width; on overflow the engine re-runs with wider keys (2 bits of
headroom). `update()` falls back to `run()` in that case. A stratum with an aggregated head
that receives new facts is recomputed by `update()`, because its values can change, not just
grow.

**Per-column key widths (GPU-resident loop).** The tensor path packs every column with one
width B, the widest value in the program. The GPU-resident loop gives each column its own
width instead (`Layout` in `pdl/resident.py`), so a 51-bit set column beside a 7-bit vertex
column packs into 58 bits, where uniform widths would need 102.
* **Width classes:** columns that a rule variable joins, or that an `=` equates, form one
  class (union-find). A join key packed for one relation therefore matches the other's
  stored keys, and no value is ever packed into a narrower column than it came from.
* **A class's width:** the largest value it holds (facts, constants in atoms; float columns
  hold ranks), plus one bit of headroom.
* **Computed variables:** their width is bounded statically from the operands, to a
  fixpoint. Bounds per operation:

  | operation | result width |
  |---|---|
  | `+` | max + 1 |
  | `*` | sum of the widths |
  | `{X}` | 2^(width of X − 1) + 1 |
  | `card(S)` | 7 bits |

  A class that keeps growing (a recursive sum) gets the uniform B.
* **Restarts:** a result that still outgrows its class restarts the run with only that
  class widened (the kernel reports which class). Values derived outside the loop are
  checked when loaded. Results that reach the uniform B widen it in place between strata,
  because the tensor path packs them later (updates, host strata). Relations keep their rows
  and rebuild their keys on demand, so no restart is needed.
* **Constraint payload columns** are never packed, so they belong to no class.

Every packing site (orderings, range-table prefixes, group keys, payload splits, constraint
keys, counting tables) uses the widths of its own column order. Narrower keys also speed up
programs with mixed columns: TSP's `hp(S, V, C)` packs as 18 + 6 + 14 bits (0.057 → 0.031 s)
and sequencing's `done(S, T)` as 34 + 18 bits (0.065 → 0.041 s).

**Where it runs.** On every path the plain rules use:
* **Tensor path** (CPU, or MPS with `fused=False`): sort-based reduction per group and a
  merge into `best` per iteration.
* **Host loop with whole-rule kernels** (`resident=False`): arithmetic compiles to inline
  functions on ids that return -1 on failure. Instead of "drop if already known", an
  aggregated head's kernel drops a candidate unless it beats its group's best: a binary search
  in the sorted best keys, then a value compare. The host reduces the survivors.
* **GPU-resident loop** (default on MPS): the relation stays insert-only in its body and head,
  and a **best map** sits next to it. The map is an open-addressing hash table from group key
  to the best value, as uint32 updated with atomic min / max, so it needs ids below 2³¹
  (otherwise the stratum uses the host loop). One iteration runs as follows:
  1. Rule kernels emit only candidates that beat their group's best.
  2. A **relax** kernel folds every candidate into the map: it claims a slot for a new group
     by compare-and-swap, then applies the atomic min.
  3. **claim** finishes the new slots, then keeps only candidates equal to their group's
     final best.
  4. The usual dedup, commit and advance run.

  So a group gains at most one row per iteration, and the delta is the set of improved
  groups. Overflow of the map, like any other overflow, rolls back to the checkpoint. The map
  is then rebuilt from the relation's rows, because it may hold values of candidates that were
  never committed. The map is grown at checkpoints to stay at most a third full. An arithmetic
  result wider than the key encoding sets a state word, and the engine re-runs with wider keys.
  At the end of the stratum the body is compacted to one row per group.

**Tests.** `tests/test_semiring.py` (309 cases):
* 11 programs checked against the reference evaluator on all four paths: shortest paths
  (linear and doubling rules), widest paths, single-source paths, hop counts, global and
  per-group aggregates, negation downstream of an aggregate, mutual recursion through
  aggregates, arithmetic filters, aggregated base facts, and bounded max;
* string-valued groups and keys too wide to pack into 63 bits;
* forced key widening and incremental updates;
* divergence detection, arithmetic failure (strings, negative results) and parse errors;
* refusal of non-monotone min/max recursion (minimax, `C - V` of a value of the head's own
  direction), and acceptance of the monotone variants.
* GPU-resident runs with 16-entry buffers (candidate, head and best-map overflows, rollback
  with best-map rebuild, iterations in pieces) and with a 32-row head budget (synchronous
  pieces with merges between them), for 10 programs.

`tests/test_swi.py` checks library(gpu) against SWI's moded tabling.

The benchmark is `bench/bench_semiring.py` (results in `bench/results_semiring.md`):

| benchmark | input | output | iters | pdl cpu | pdl mps-unfused | pdl mps-host | pdl mps | SWI moded tabling | Souffle 1T | Souffle 15T |
|---|---|---|---|---|---|---|---|---|---|---|
| APSP, random graph (min, +) | 3,995 | 2,613,860 | 38 | 0.905 | 0.316 | 0.260 | 0.101 | 4.630 | 3.617 | 0.856 |
| Widest paths, random graph (max, min) | 3,995 | 2,613,860 | 88 | 2.115 | 0.769 | 0.669 | 0.194 | 12.047 | 8.693 | 2.034 |
| SSSP, SF.cedge undirected (random weights) | 443,604 | 174,956 | 446 | 1.781 | 1.461 | 1.114 | 0.202 | 2.436 | 2.394 | 0.979 |
| SSSP, usroads undirected (random weights) | 330,870 | 126,146 | 617 | 2.159 | 2.009 | 1.542 | 0.245 | 2.945 | 3.015 | 1.306 |

Same machine as the other results; times in seconds, evaluation only. All systems agree on
the result sizes. `mps-unfused` is the tensor path, `mps-host` the host loop with whole-rule
kernels, and `mps` the GPU-resident loop (the default).

* **The GPU-resident loop is what matters, especially for many small iterations.**
  - All-pairs shortest paths: 0.10 s, 8.5× faster than 15-thread Soufflé and 46× faster
    than SWI's moded tabling.
  - Widest paths: 0.19 s, 10× faster than Soufflé.
  - Single-source shortest paths on road networks: 450–620 Bellman-Ford-style iterations of
    a few hundred tuples each. On the tensor path or host loop each iteration costs 2–3 ms of
    Python dispatch and host reads, so 15-thread Soufflé was 1.2–1.5× faster. With the
    iterations enqueued in batches on the GPU it takes 0.20–0.25 s, 4.8–5.3× faster than
    Soufflé.
* **Kernels on the host loop gain little** (1.2–1.3× over the tensor path): the per-iteration
  host round trip dominates, not the joins.
* A priority-ordered (Dijkstra-like) evaluation would need far fewer iterations for single
  sources, but does not fit set-at-a-time evaluation; batching the iterations recovers most
  of the difference.
* Soufflé's compiled subsumption occasionally segfaults with 15 threads (1 in 12 runs on
  usroads in a separate test, once in this benchmark; 1 thread never crashed). The benchmark
  retries a run that segfaults and reports the count.

### Counting: the semiring (ℕ, +, ×)

```
np(X, Y, sum(N)) :- e(X, Y), N = 1.                         % number of paths
np(X, Z, sum(N)) :- np(X, Y, N1), e(Y, Z), N = N1.
wp(X, Z, sum(N)) :- wp(X, Y, N1), we(Y, Z, W), N = N1 * W.  % sum over paths of weight products
dt(X, Z, sum(N)) :- dt(X, Y, N1), dt(Y, Z, N2), N = N1 * N2.  % non-linear: counts derivation trees
```

**Semantics.** A head argument `sum(V)` gives each group (the other arguments) the sum of `V`
over all *derivations*, i.e. every combination of matching body tuples. Ordinary relations
count as annotation 1, and distinct facts of the predicate add up. Recursion is the least
fixpoint of V = facts + F(V), reached by Kleene iteration from 0. This is semiring provenance
in the counting semiring, so it counts derivations, not answers. The doubling rule `dt` counts
binary derivation trees (a path of length k is counted once per bracketing), not paths. Cycles
give infinite counts. The engine reports them as an error after `max_iterations` (default
10,000 for counting strata), and reports a count beyond int64 as `OverflowError`.

**Restrictions (checked).** These keep evaluation a semiring computation:
* A stratum with a `sum` head may recurse only through `sum` predicates.
* In each rule, the count of every recursive body atom must be a named variable.
* That variable may only be used as one factor of a product that defines the head's count
  (`N = N1 * N2 * W`, or the head count itself).
* No comparisons on recursive counts and no `N1 + 1`.

Counts of predicates from lower strata are ordinary data.

**Evaluation (semi-naive on values).** A counting relation holds one row per group (its
current total). Each iteration carries Δ = V_t − V_(t−1) per group. For a rule with recursive
atoms A_1..A_k, the next increment is the product rule
Σ_j (A_1..A_(j−1) at V_t) · ΔA_j · (A_(j+1)..A_k at V_(t−1)): atoms before the delta read
the new totals, atoms after it the old ones, so no derivation is counted twice. This matters
for non-linear rules; for linear ones it is the usual delta variant. Contributions are summed
per group with `unique` and `index_add`.
* **Key width.** Counts may exceed the key width (they grow exponentially), and they are never
  part of a packed key during the stratum. If a later stratum reads them, the engine re-runs
  with wider keys.
* **Updates.** `update()` recomputes a counting stratum that sees new facts.
* **Where it runs.** On MPS, counting strata run in the GPU-resident loop: linear rules (path
  counts, weighted sums, mutual recursion) and non-linear ones (derivation trees, products of
  several recursive counts). On CPU, and when a rule cannot be compiled (a cross product, too
  many joins), they use the tensor path.

**The GPU-resident counting loop.** Each counting relation is a hash table from group key to
three values: its total, the current delta (the last iteration's increment) and the next
delta being accumulated. Lists of the slots with a nonzero current or next delta sit next to
it. One iteration runs as follows:
1. Rule kernels scan the current delta list, with the recursive atom's count bound to the
   delta, join the ordinary relations as in every resident kernel, and append
   (group key, contribution) candidates.
2. **fold** finds or claims each group's slot (compare-and-swap, as for min/max).
3. **accumulate** writes the keys of new slots and adds the contributions to the next delta.
   64-bit adds are two 32-bit atomics plus a carry, which is exact for concurrent adds,
   because Metal has no 64-bit atomic add.
4. Once every piece is done, **advance** moves the next delta into the total and the current
   delta.

**Non-linear rules** read their other recursive atoms at the new total (atoms before the
delta atom) or the old one (after it), as the product rule requires. The old total is
total − current delta, so it needs no extra storage, but a group's current delta is cleared
when the group leaves the delta list. A join on all of a counting relation's group columns
probes its table. A join on fewer goes through a **chain index** per key position: bucket
heads and a next-slot array over the table, rebuilt after a load or rehash, into which
accumulate links each new group. A group created during the iteration has total 0, so it
contributes nothing until the next one.

Unlike min/max, additions cannot be undone, so overflow is handled without rollback. A full
table, or more candidates than the buffer holds, sets a **halt** flag. Every kernel of the
rest of the batch then does nothing, and nothing of the halted piece has been added. The host
grows the candidate buffer, rehashes the table (remapping both delta lists) or shrinks the
piece size, then resumes at the same piece. If a single delta row yields more candidates than
the cap, the buffer grows past the cap (a soft cap). Pieces are absolute ranges of the delta list, so
a smaller piece size takes effect mid-iteration. Counts reaching 2⁶² are reported as
overflow, and cycles hit the iteration cap.

**library(gpu).** `sum(N)` heads translate like `min`/`max`. Counts wider than every other id
are handled in the CPU snapshot (per-predicate key width). SWI-Prolog's own
`:- table p(_,_,sum)` is no reference for recursive sums: on random DAGs it over-counts (for
example 3 paths where depth-first search finds 2). It seems to re-derive from answers whose
sums were updated later. The tests therefore check against depth-first path counts.

**Tests.** `tests/test_counting.py` (252 cases):
* 12 programs on all four paths: path counts with left and right recursion, derivation trees,
  weighted products, single-source counts, group sums, even/odd mutual recursion, non-linear rules (a join on the full group key, mutual
  non-linear recursion), downstream
  filters and negation on counts, facts and non-integer values, and a 3-way product rule;
* string nodes and keys too wide to pack into 63 bits;
* grid path counts against binomial coefficients, including forced key widening;
* cycle and overflow reporting, rejection of non-semiring rules, and incremental updates;
* GPU-resident counting with 16-entry candidate buffers and tables, for all 11 linear and
  non-linear recursive programs (halts, rehashes, smaller pieces and the soft cap, with exact
  counts checked), plus cycle and overflow detection in the resident loop.

The benchmark is `bench/bench_counting.py` (results in `bench/results_counting.md`):

| benchmark | edges | groups | sum of counts | iters | pdl cpu | pdl mps-unfused | pdl mps | SWI tabled DP |
|---|---|---|---|---|---|---|---|---|
| All-pairs path counts, 12 layers × 400, out-degree 3 | 13,173 | 3,692,049 | 156,368,401 | 12 | 0.505 | 0.150 | 0.064 | 55.576 |
| Single-source path counts, 40 layers × 20,000, out-degree 2 | 1,559,969 | 412,196 | 1,098,955,268,761 | 40 | 0.148 | 0.091 | 0.025 | 3.384 |
| Derivation trees (non-linear doubling rule), 10 layers × 300, out-degree 3 | 8,076 | 1,198,895 | 10,157,588,633 | 10 | 3.729 | 0.730 | 0.300 | timeout >600s |

Same machine; times in seconds, evaluation only. `mps-unfused` is the tensor path on the GPU
and `mps` the GPU-resident loop. Where SWI finished, its counts equal pdl's. Soufflé cannot
express recursive sums (its aggregates are stratified), and SWI's `:- table p(_,_,sum)` gives
wrong counts. So the Prolog baseline is the usual tabled top-down program: a count is the sum
over successors (for derivation trees, over intermediate nodes), memoized, with reachability
tabled as subsumptive so a check with both arguments bound is a lookup.

* **The GPU-resident loop is 2.3× (all pairs), 3.6× (single source) and 2.4× (non-linear
  derivation trees) faster than the GPU tensor path.**
* **Against tabled Prolog: 870× (all pairs) and 135× (single source).** The derivation-tree
  program, which sums over every intermediate node of every pair, did not finish in 600 s.

### Stage-indexed recursion: rounds through negation and aggregates

Many computations go in rounds - compute all solutions, combine, compute all solutions,
combine, ... - where combining compares a count, negates, or keeps the best value of the
previous round: the Game of Life (the next generation counts the current one), retrograde
analysis (a position is lost once all its moves lead to won ones), minimax by depth, value
iteration, rounds of k-means. In one recursion that is not stratified Datalog, and pdl
refused it (or, for min of max, gave wrong values). Now, if every predicate of a recursive
component takes the round as its **first argument**, and every rule reads either its own
round or the one before (`T1 = T + 1`), the component is evaluated round after round, each an
ordinary stratified program over the finished previous one (XY-stratification; Dedalus's
"next"):

```prolog
cnt(T, X, Y, sum(N)) :- alive(T, X0, Y0), nb(DX, DY), X is X0 + DX - 1, Y is Y0 + DY - 1, N = 1.
alive(T1, X, Y) :- cnt(T, X, Y, 3), T < 100, T1 is T + 1.
alive(T1, X, Y) :- alive(T, X, Y), cnt(T, X, Y, 2), T < 100, T1 is T + 1.
```

* Rounds start at the smallest round of the facts and exit rules (rules without an atom of
  the component), and stop when a round derives nothing - or, if the rules only step the
  round (no `T < 100`, no other use of it), when a round derives exactly what the one
  before did (then every later round would too): retrograde analysis needs no bound.
* Inside a round, negations and aggregates must be stratified (reading an earlier stratum
  of the round or the previous round); otherwise the program is refused with an error.
* Plain positive recursion with a round argument is evaluated as before (semi-naive across
  rounds is right, and faster). Each round's strata run as usual, on the GPU (GPU-resident
  where they qualify); `update()` re-runs a program with stage-indexed recursion in full.
* Stages run where they are fastest: while a stage is small (a wildfire's front) the whole
  component runs on the CPU - the relations its stages read are copied there once - and moves
  to the GPU when stages grow (a Life board), as strata do per iteration. Inside a stage,
  strata without recursion skip the GPU-resident loop, a pass's filters compact the rows once
  (not once per comparison), a cross product is repeated blocks, and counts over a grid are
  summed in a dense table: Life went from 1.41 to 0.47 s (256 x 256, 100 generations) and from
  3.34 to 2.22 s (1024 x 1024, 50); a hand-written stencil is still far faster (a generation
  is dense work).
* Implementation: each predicate p of the component gets stage copies `p@cur` (this round:
  the rules, atoms of the same round reading `p@cur`, of the previous one `p@prev`), `p@prev`
  (the previous round: plain facts) and `p@seed` (the exit rules); the driver collects the
  rounds into p.

Examples: [`examples/tour/22_stages/22_stages.lp`](../examples/tour/22_stages/22_stages.lp) (a glider; value
iteration), [`examples/gpu/life/life.lp`](../examples/gpu/life/life.lp) (a 256 x 256 board for 100
generations: 0.47 s on MPS, every population checked against numpy) and
[`examples/gpu/chomp/chomp.lp`](../examples/gpu/chomp/chomp.lp): **Chomp solved by retrograde analysis**, a
round per move from the end. On the 10 x 10 board: 184,755 positions, 2,612 of them lost for
the player to move, the game lasts 19 moves with perfect play, and the only winning first
move is the square diagonally next to the poison (as the theorem for square boards says);
1.9 s on MPS (5.9 s on the CPU; a memoized Python solver: 8.6 s). Written the way tablebase
builders do it - each round looks only at the moves into positions decided by the round
before, and carries a count per position - it is 3x faster than carrying every decision
through every round.

### Floats and the sum-product semiring

```
pr(X, Y, sum(P)) :- pe(X, Y, P).                            % probability mass over all paths
pr(X, Z, sum(P)) :- pr(X, Y, P1), pe(Y, Z, P2), P = P1 * P2.
visit(Y, sum(P)) :- visit(X, P1), t(X, Y, W), P = P1 * W.   % Markov chain / damped walk (cyclic)
best(X, Z, max(P)) :- best(X, Y, P1), t(Y, Z, P2), P = P1 * P2.  % Viterbi: most likely path
```

**Values.** Floats are signed **float32** on every device, because Metal GPUs (and PyTorch on
MPS) have no float64, and one precision keeps CPU and GPU results the same. Constants look like
`0.5`, `-1.0` and `1.5e-3`. Ids encode the type in their low bits:
* integers stay `2v` (integers are non-negative);
* atoms are `4j+1`;
* floats are `4·key+3`, where key is the float32 bit pattern made order-preserving (the sign
  bit flipped for non-negative values, all bits flipped for negative ones).

So ints and floats each compare numerically by id (min, max and comparisons need no decoding),
and arithmetic needs no lookup table. `+ - * min max` with a float operand compute in float32,
and so does `/` always (`7 / 2` is `3.5`; by zero it fails). A non-finite result fails, and so
does a negative integer result. `< <= > >=` between an int and a float compare numerically.
`=` is structural, as in Prolog unification: `3` is not `3.0`. A `sum` whose total is exactly 0
has no row, as a count of 0 has none.

An arithmetic term is evaluated as a whole on the tensor path: its leaves are decoded once
(one device read checks that each holds only integers or only floats), each operation is one
tensor operation, and the result is encoded once. Rows with float columns pack into 63-bit keys
when the columns' widths fit (a float id has at most 34 bits); otherwise they are ranked.

**Float columns.** Float ids (~2³³) do not fit packed keys. Type inference therefore marks
every predicate column that can hold a float: from the data, from float constants, and through
rules (a variable bound from such a column, or arithmetic with a float operand).
* Such a column holds only floats; integers stored there become floats.
* It is excluded from the key width.
* Its relation has no packed full-row keys, and indexes never pack it.
* Wherever keys would be packed, a float among the values switches to joint dense ranking
  (the path that keys too wide for 63 bits already use).

**Where floats run.**
* **GPU-resident loop (MPS):**
  - **Sum-product strata**, linear or not. A count table in float mode keeps float32 bits in
    the low half of its int64 slots and adds contributions with Metal's atomic float add.
    The tolerance cut happens in the advance kernel: a group enters the next delta list only
    if its increment exceeds max(tolerance · total, abs_tolerance).
  - **Rules that read float columns without joining on them**, e.g. `W > 0.2` or
    `P = P1 * W`. A relation is fixed while a stratum reads it, so its float columns are
    stored as dense ranks in the packed key, and kernels map a rank back to its float id
    through a small table. The key width grows at startup to fit the ranks of the input
    data's float columns.
  - Kernel arithmetic is float32 when an operand is a float, and `< <= > >=` compare an int
    with a float numerically.
* **Tensor path (CPU or MPS):** everything else, i.e.
  - `min`/`max` over floats (Viterbi, float shortest paths), whose best values are uint32;
  - rules whose heads store floats outside a `sum`;
  - joins on a float column;
  - float columns of derived relations with more distinct values than the key width can
    rank-encode.

**Sum-product.** A `sum(P)` head over a float column is the semiring (ℝ≥0, +, ×), with the same
rules and semi-naive evaluation on values as counting, summed in float32. On acyclic data
Kleene iteration ends exactly. On cyclic data it converges only in the limit (Markov chains,
damped walks), so an increment that is at most `tolerance` × the group's new total (default
1e-6), or at most `abs_tolerance` (default 0), is added to the total but not propagated
further. The result is an approximate least fixpoint. On large graphs the absolute floor
matters: without it, a wave of tiny first-time increments keeps spreading until float32
underflows. Sums that diverge hit the iteration cap, or overflow float32, and are reported.
`min`/`max` work on floats unchanged (float ids are ordered), which gives Viterbi
(max, ×) and float shortest paths.

**library(gpu).** Float facts load from the Prolog database (the integer fast path no longer
truncates floats), float constants translate, and answers come back as Prolog floats.

**Tests.** `tests/test_floats.py` (159 cases) checks 9 programs against the reference
evaluator, within a relative tolerance:
* path probabilities, Markov absorption, damped ranking, float shortest paths, Viterbi,
  mixed int/float arithmetic, float facts;
* all four paths, string nodes, and keys too wide to pack;
* incremental updates and divergence;
* a cyclic absorption program against `numpy.linalg.solve`;
* that sum-product strata and float-reading rules run in the GPU-resident loop, including a
  non-linear float sum;
* GPU-resident runs with 16-entry buffers (halts, rehashes and smaller pieces in float mode).

The reference computes float32 per operation and sums in float64. `tests/test_swi.py` runs a
Markov chain written in Prolog against the same linear solve.

The benchmark is `bench/bench_floats.py` (results in `bench/results_floats.md`):

| benchmark | edges | results | iters | pdl cpu | pdl mps-unfused | pdl mps | PyTorch baseline | max rel. difference |
|---|---|---|---|---|---|---|---|---|
| Damped-walk visit probabilities, SF.cedge (single source, cyclic) | 443,604 | 1,325 | 99 | 0.107 | 0.435 | 0.051 | 0.060 (sparse power iteration, CPU, 106 iters) | 4.7e-05 (entries > 1e-4·max) |
| Damped-walk visit probabilities, usroads (single source, cyclic) | 330,870 | 850 | 100 | 0.083 | 0.433 | 0.049 | 0.055 (sparse power iteration, CPU, 106 iters) | 4.8e-05 (entries > 1e-4·max) |
| Path probabilities, layered DAG 12 × 400, out-degree 3 (all pairs) | 13,166 | 3,689,615 | 12 | 0.708 | 0.288 | 0.068 | 1.400 (dense solve A(I−A)⁻¹, float64, CPU) | 3.5e-07 |

Same machine; times in seconds, evaluation only. `mps-unfused` is the tensor path on the GPU
and `mps` the GPU-resident loop.

* **Single-source damped walks on road networks** need ~100 small iterations, with probability
  mass around a few thousand nodes. The resident loop takes 0.05 s: 8.5× faster than the GPU
  tensor path (which pays a host round trip per iteration) and slightly faster than sparse
  power iteration (one CSR mat-vec per iteration, CPU).
* **All-pairs path probabilities** take 0.068 s: 4.2× faster than the tensor path and 21×
  faster than the closed form A(I−A)⁻¹ as one dense float64 solve, agreeing to 4·10⁻⁷.

### Dense relations: a network's layers as tensors

A neural network's layer (`examples/gpu/neural/neural.lp`, `neural_step.lp`) is a sum over a join:

```
:- table z(_, _, _, sum).
z(L, S, J, P) :- a(K, S, I, V), L is K + 1, w(L, I, J, W), P is W * V.
a(L, S, J, V) :- z(L, S, J, Z), hidden(L), \+ off(L, J), V is tanh(Z).
```

On the tensor path this costs about 100 ns per multiply-add (PyTorch's matrix product: 0.14):
a row per derivation - per (sample, input unit, output unit) - built, grouped and summed, and
every activation then a sorted row of 64-bit ids. A training step of the network on 160
points was 90× slower than PyTorch, on 40,960 points 760×: the gap grew with the size, the
fixed cost per run being only some 5 ms.

`pdl/dense.py` keeps such relations as **tables**: per key column a range of values, per value
column a float32 (or int64) tensor of the box's shape, and a mask of the cells present. The
engine holds a table as an ordinary `Relation` whose rows are made only when something asks
for them (`set_lazy`), the table beside it (`Relation.dense`; any insert drops it). Code that
knows tables reads them; everything else reads rows, as before. `PDL_DENSE_SUMS=0` turns it
all off.

* **Sum-products as contractions.** A float `sum` head over atoms - index arithmetic
  (`L is K + 1`), comparisons with constants, the sum a product of factors each over one
  atom's columns (`W * G * (1 - V * V)`), or an atom's value as it is - is one `torch.einsum`
  (sum-products over a semiring are tensor contractions: Green, Karvounarakis and Tannen 2007;
  FAQ, Abo Khamis, Ngo and Rudra 2016). Its inputs are tables, or rows made into a table once
  per contents (`Relation.dense_cache`: the weights, read by every layer's rule; the training
  points, by every step), and its result is a table.
* **Maps.** A rule with a table among its atoms runs elementwise over that table's box: other
  atoms looked up by its dimensions (their values gathered, their absence a hole), negations
  and comparisons as masks, arithmetic on tensors; dimensions the head drops are summed (a
  sum head: the loss), or-ed (a set: the points on the right side) or must be single.
  `a = tanh(z)`, the output layer's derivative, the update `w1 = w - r * gw` run so.
* **Where.** Counting strata (their base, every rule's part, a linear recursion's deltas and
  totals - backpropagation, layer by layer down), plain non-recursive strata (when every rule
  is a map), and stage-indexed components (each stage a table, its seeds sliced from a
  table, the collected relation one table).
* **When.** Every input a function of its dimensions (one row per cell), the box dense (at
  most 2^24 cells, an eighth filled) and at least `MIN_WORK` = 1,024 cells: smaller rules keep
  the tensor path - and their float sums bit for bit (the dense path sums in another order:
  equal up to rounding). Else, per rule or stratum, the tensor path.

A training step of `neural_step.lp` (CPU; PyTorch on one thread; the 160 points repeated):

| points | tensor path | dense relations | PyTorch | dense / PyTorch |
|---|---|---|---|---|
| 160 | 14.7 ms | 4.2 ms | 0.10 ms | 44× |
| 640 | 38.8 ms | 4.9 ms | 0.15 ms | 32× |
| 2,560 | 137 ms | 6.7 ms | 0.30 ms | 23× |
| 10,240 | 568 ms | 13.5 ms | 0.89 ms | 15× |
| 40,960 | ≈ 2,400 ms | 39.5 ms | 3.1 ms | 13× |

(Dense sum-products alone - contractions, but every result still made into rows - gave
177 ms at 10,240 points: the rows, not the products, had become the cost.) What is left is
fixed: 16 strata a step, each a few dozen small tensor operations and their Python, about
4 ms at 160 points, of which planning a run is only 0.5 ms. Closing that needs a step
compiled as a whole (one graph: `torch.compile`, CUDA graphs), not reused plans.

**On the GPU (MPS).** At first a step cost about 110 ms whatever the size: the dense path
read small values back to the host - a range's ends, whether a mask was full, a count, a
column's type - 265 times a step, and every read waits for the GPU's queue. Now:

* ranges, types and fullness come from the plan and the host (a range dimension's numbers are
  `lo + arange(n)`; a relation's column types and its densified tables are made once per
  contents and kept; masks are always kept, so nothing asks whether one is full; unions of
  disjoint boxes are not checked; a relation of a table counts its rows only when asked);
* the reads that steer - is a stage empty, the same as the last, is a recursion's increment
  empty - are one batched read per stage or iteration; whether a dense float sum stayed
  finite is one read at the end of the run (an `OverflowError`, as on the tensor path);
* a stratum that reads tables stays on the GPU (hybrid placement moved small ones to the CPU:
  a copy is a read); the GPU-resident loop chooses its key widths from tables' ranges instead
  of making their rows (that alone cost 50 ms at 163,840 points); a `count` over a table
  reads one number per group, not the rows;
* on the GPU there is no work threshold (`MIN_WORK_GPU` = 0: the tensor path's small rules
  cost more there) - except that a recursion the GPU-resident counting loop runs whole, over
  rows, stays there;
* a rule the dense path declined is not tried again in the same run (a damped walk on a road
  network: once, not every iteration), and only base facts - densified once and kept - may
  drive a map without a table in the rule.

A step reads 35-45 values instead of 265 (`tests/test_dense_sums.py` keeps a budget of 60).
The step's times:

| points | CPU | GPU (MPS) | PyTorch (CPU, one thread) |
|---|---|---|---|
| 160 | 3.2 ms | 25 ms | 0.10 ms |
| 2,560 | 8.8 ms | 30 ms | 0.31 ms |
| 10,240 | 15 ms | 18 ms | 0.87 ms |
| 40,960 | 37 ms | 24 ms | 3.2 ms |
| 163,840 | 70 ms | 34 ms | 12.9 ms |

The GPU wins from some 20,000 points; below, its fixed cost - some 1,800 kernel launches a
step and the remaining reads - is the step. (655,360 points ran out of GPU memory on this
24 GB machine.)

The other benchmarks (`bench.py` core, floats, the GPU examples, semiring, counting,
paradigms), each run on the code before dense relations (`PDL_DENSE_SUMS=0`) and after:
nothing slower beyond the run-to-run spread. A first comparison found two regressions, both
fixed: damped walks 3.5× slower (the dense path tried, and gave up on, a sparse graph in
every iteration: now once per run, its density checked before anything else) and Life on the
GPU 1.4× (every stage's rows densified to drive a map: now only base facts). (The paradigms
benchmark's Doop-style points-to had stopped parsing earlier, when `call/N` became Prolog's
meta-call: its predicate `call/6` is `invoke/6` now, and the Soufflé translation writes `=`
for `is` - the same answers as recorded.)

**All of training in Datalog** (`examples/gpu/neural_descent/neural_descent.lp`). `neural_step.lp` is one
step, and the engine's carry runs it again; here the step number T is every predicate's
first argument, so one evaluation is the whole training run - the weights of step T + 1 from
step T's and their gradients, a step after step (stage-indexed recursion), until a rule stops
it: once every point is right, no next weights are derived (step 936, as PyTorch's plain
gradient descent: 935). pdl takes one stage argument, so the layers are written out (z1, a1,
z2, ...), not a recursion over the layer. It reaches the carried steps' weights (a test: 20
steps, within 1e-5), in 4.6 s on the CPU (the carried steps: 4.2 s; the GPU: 28 s, a fixed
cost per stage), and keeps every step: 1.2 GB, with the loss curve and the weights at any
step as relations. (It took 8.6 s at first: the stage-indexed relations were collected one
union after another, each copying the growing table - quadratic in the steps, 3.2 s of it.
`Table.union_all` copies each stage's table once into the box of them all.)

**Verifying the network** (`examples/gpu/neural_verify/neural_verify.lp`). Interval bound propagation -
abstract interpretation with the interval domain - is the forward pass over bounds: a unit's
lower bound is its bias plus the sum, over the layer before, of min(W lo, W hi), its upper
bound the same with max, and tanh and the sigmoid carry bounds through (they increase). The
layer is the stage again; the boxes are a batch: a quadtree of the plane to depth 6 (5,461
squares), every training point as a box of width 0 (the network itself) and nudged by 0.02.
In 0.4 s on the CPU (1.3 s on MPS): 82% of the plane is certified (squares decided by their
largest certified ancestor), the largest certified square is a sixteenth of it, 140 of the
160 points survive the nudge. A sum of exactly 0 has no row in pdl (a `sum` table drops zero
totals), so a missing bound is read as 0 by an explicit rule - else a unit would vanish from
the next layer's bounds, which would be unsound. Certificates need the output's bound beyond
a margin (1e-3) against float32 rounding; a test checks them on 20,000 sampled points.

**Gradients derived from the rules** (`:- gradient(loss/1, w/4, gw/4)`, `pdl/autodiff.py`). A
derivative is a sum over derivations of products of local derivatives - semiring provenance
(Green, Karvounarakis and Tannen), the chain rule over a program's derivations. So reverse
mode is a program transformation: for each rule on a way from the parameter to the objective
and each body atom whose value the head's value reads, a rule summing the head's adjoint times
the symbolic derivative of the head's expression. `z(L,S,J,P) :- a(K,S,I,V), L is K+1,
w(L,I,J,W), P is W*V` gives `adj__a(K,S,I) += adj__z(L,S,J) * W` and `adj__w(L,I,J) +=
adj__z(L,S,J) * V`; `a = tanh(z)` gives `adj__z += adj__a * (1 - tanh(Z)^2)`. A relation's value
is its aggregated argument, or the head argument computed from an active value; other atoms,
negations and comparisons stay in the derived rules as they are (a derivation is kept or
dropped as it is), and assignments the derived rule does not need are dropped (else the dense
path's planner would not take it). The derived rules are ordinary rules - dense contractions, a
layer recursion backward. `examples/gpu/neural_step/neural_step.lp` derives its backward pass so: two
directives where its hand-written rules were (kept in `tests/test_autodiff.py`, which checks
that the steps are the same, within 1e-7). A step costs 4.2 ms against 3.0 ms by hand on the
CPU (the general derivative of the stable cross-entropy, where the hand-written one simplifies
it to sigmoid(Z) - C; and the inputs' adjoints, which nothing reads). The test also checks
five activations and losses against PyTorch's autograd.

**A pre-trained language model** (`examples/gpu/llm/llm.lp`, its page `llm.html`). Karpathy's
stories260K (a Llama: 5 layers, 8 heads sharing 4 key-value heads, 64 dimensions, a
512-piece vocabulary; MIT licence) runs in Datalog with its weights as facts:
`llm_weights.py` reads llama2.c's files (downloaded outside the repository) and writes
`llm_weights.lp`, 260,000 facts, 7 MB. The rules do all the rest - tokenizing by byte-pair
merges (a round per stage: the best-scoring neighbours merge, the leftmost of equals), the
embedding, five layers as stages (RMSNorm; queries, keys and values by head; rotary
positions; causal softmax, less the largest score; SwiGLU), the logits through the tied
embedding, the five likeliest next pieces (a max per rank, a stage per rank), greedy
decoding and the text. One run predicts one piece; the next run gets the sequence back as
facts (`seq1` as `seq`). The tokens, logits (within 1e-4) and a 24-piece greedy story are
llama2.c's (a test, against its forward pass in numpy on the weights read back from the
facts). A run takes 0.1-0.3 s on the CPU for 5-60 pieces, all positions computed again each
time (no key-value cache). Two costs outside the model: the 260,000 facts took 6 s to parse,
most of it the general reader's tokens, so lines that are a fact of numbers alone (after a
finished clause, in a large file with no block comments or operators) are now read directly
(`parser._numeric_facts`: 2 s, the engine's interning included); and the toplevel parsed the
program again for every question it asked of it (on demand? constrained?), a dozen times for
two queries: it now keeps the parse, and the engine it loaded at consult time (48 s for the
file's six queries, now 4 s). The toplevel's reader also took `//` for a comment, cutting a
goal or clause short after an integer division; it is Prolog's integer division again.

### A language model's size: weights as arrays, lookups at values

`examples/gpu/llm/llm.lp` runs stories260K (260K parameters) at 0.034 s a token on the CPU. A chat
model is 500 times larger: SmolLM2-135M has 30 layers of 576 dimensions, 9 heads sharing 3
keys, a vocabulary of 49,152. Measured with llm.lp itself and random weights of that shape
(checked against llm_weights.py's NumPy forward pass: relative error 2·10⁻⁶):

* **Loading.** 135M weights as text facts would be some 3.5 GB to parse, and as rows of
  64-bit ids 4 GB to build and sort. `Engine.set_table(pred, array, lo)` takes the facts as the
  array itself: a dense table from the start, rows only if a rule reads them so (`layer(L) :-
  rms_att(L, 0, _)` does: 30 rows). The weights load in 0.5 s - the time to make them.
* **The products** were never the problem once written as `:- table y(_, sum)` sum-products:
  a 1536 × 576 matrix times a vector is 0.4 ms (2 G multiply-adds a second; as
  `aggregate_all(sum(...))` over rows it was 260 ms). Tables beyond the 2^24-cell limit work
  when given whole (the embedding: 28M cells); the limit is for tables made from rows.
* **The rest of a layer** was not: the RMSNorms, their sums of squares, the rotary positions,
  the embedding lookup ran on rows - 0.56 s of a 0.62 s token. Maps now try their drivers in
  turn (the largest table, the gains of every layer, made no map of one layer's norm); look
  an atom up at a value of the box (`emb(T, D, V)` at each position's piece: a gather); let a
  table's key add a dimension when nothing else binds it (the smallest driver first: the
  positions, then the embedding's `D`); and divide integers by constants (`D mod 2`,
  `O // N`). Products read an absent cell as a zero by selecting, not multiplying (`exp` of a
  score where `Q =< P` fails is inf: times the mask's 0 it was NaN).

| SmolLM2-135M shape, CPU | before | after |
|---|---|---|
| a token (the whole sequence again, 10 positions) | 0.62 s | 0.28-0.33 s |
| of which the rules | 0.70 s (rows: 0.56) | 0.22 s (products: 0.08) |

What is left: about 600 rule evaluations a token at a few tenths of a millisecond each, and
llm.lp's top five guesses at every position (80 ms, over rows - a chat needs only the next
piece). On the GPU (MPS) a token is 3.6 s: per-operation overhead, so the CPU is the device.

The real model (`examples/gpu/smollm/smollm.lp`, `smollm.py`): SmolLM2-135M-Instruct's weights read
from its safetensors (bfloat16 to float32) into tables in 0.9 s; its pieces and logits those
of Hugging Face's tokenizer and Llama (relative error 2·10⁻⁶) on the CPU and on MPS. With the
key-value cache carried, a piece is one position:

| SmolLM2-135M-Instruct | CPU | GPU (MPS) |
|---|---|---|
| a 42-piece chat prompt (tokenizing, all positions, the next piece) | 1.7 s | 1.6 s |
| a piece, early in a reply | 0.25 s (first: 0.39 s) | 0.45 s (0.63 s) |
| a piece at 100-150 positions | 0.38 s (0.68 s) | 0.47 s (0.72 s) |

(In brackets: before the second round below.) The CPU is the faster: each piece is some 600
rule evaluations of small tensors, and on the GPU every operation is a launch. "What is the
capital of France?" - "The capital of France is Paris." in 5.5 s, prompt included.

The second round, a piece's own costs:
* a piece grew dearer with the conversation: each run ranked the key widths of every wide
  column of the base facts (`torch.unique` over them) - the carried cache too, 30 x P x 192
  values. Facts that are tables (set_table, carried from a table) are never keyed by rank:
  skipped (0.8 s a piece at 109 positions became 0.46);
* a product's operand that is a table's value as it is was multiplied by a tensor of ones (a
  copy of a weight matrix, every layer): now the table's own tensor;
* min and max heads are maps too (one rule each: the dropped dimensions reduced by amax and
  amin over the cells present) - the softmax's `top_score` left the rows;
* a stage's control flow asks whether a table has rows, not how many (`Table.nonempty`);
* smollm.lp turns a head with one map (each dimension's partner looked up: a gather), not two
  and their union.

### Constraints: CLP over the integers (difference bounds)

```
% a timed automaton with one clock x = T - R (T: the current time, R: the last reset)
reach(L ; T, R)   :- init(L), T = 0, R = 0.
reach(L ; T2, R)  :- reach(L ; T1, R), T2 >= T1, inv(L, C), T2 <= R + C.  % time passes
reach(L2 ; T, R2) :- reach(L1 ; T, R1), tr(L1, L2, G), T >= R1 + G, R2 = T.  % guard x >= G, reset
late(L)           :- reach(L ; T, R), T >= R + 3.
```

**Semantics.** Arguments after `;` are *constrained*. A stored tuple is a ground key plus a
constraint over those arguments, and it stands for every integer assignment that satisfies
the constraint. Every atom of a constrained predicate puts its `;` in the same place.
* Comparisons that involve constrained variables are constraints, of the forms `X - Y <= c`,
  `X <= c`, `X >= c`, `X = Y + c` (and `<`, `>`, `=` of these), where `c` is built from
  integer constants and ground variables (per-tuple constants such as `C` and `G` above).
* Body variables that do not reach the head are projected away (∃).
* A rule with a ground head reading constrained atoms (`late` above) derives the head when
  the conjunction is satisfiable.
* This is bottom-up CLP(D) / constraint-database semantics. Each domain checks at load time
  that it can represent every constraint exactly, and rejects the rule otherwise. A
  disequality over constrained variables (`X != Y + 1`) is a disjunction; difference bounds
  and octagons split its rule into two, one per side (exact: a predicate's rules are a
  disjunction anyway). Always
  rejected: negated constrained atoms (their complement is a disjunction) and aggregates over
  constrained predicates.

**The domain interface** (`pdl/clp.py`). Every comparison involving constrained variables
becomes a linear constraint Σ aᵢ·vᵢ + c op 0, with op one of ≤, = and ≠. The constant c is
built from integer constants and ground values, so it can differ per tuple; `*` by a
constant gives coefficients, and `<` becomes ≤ with c + 1. A domain provides a fixed-size
canonical form with batched operations:
* `accepts`: can it represent a constraint exactly? (checked at load time);
* `embed`: conjoin a stored constraint, renamed into the rule's variables;
* `add`: conjoin a linear constraint;
* `close`, `empty`, `project`, `widen`;
* `pack`/`unpack` to payload columns, and `entails`;
* integer points in a box (for tests).

Choose the domain with `Engine(domain=...)`; it applies to the whole program.

| domain | constraints | representation | canonical form | entailment |
|---|---|---|---|---|
| `dbm` (default): difference bounds | `x − y ≤ c`, `x ≤ c`, `x ≥ c` | (k+1)² bounds on vᵢ − vⱼ | shortest-path closure (Floyd–Warshall) | elementwise ≤ |
| `oct`: octagons | also `x + y ≤ c`, `−x − y ≤ c` | (2k)² bounds over ±xᵢ, unary bounds doubled | integer **tight closure**: closure, tightening (unary bounds made even), strengthening (Bagnara, Hill and Zaffanella) | elementwise ≤ |
| `fd`: finite domains, values {0..D−1} (`fd_size=D`) | **any** linear constraint, with coefficients, and **≠** | bitset of the satisfying assignments (D^k bits) | the set itself | a & ~b = 0 |

* **Difference bounds:** the cheapest; enough for clocks, timing and intervals.
* **Octagons:** add sums of two variables, e.g. budgets (`X + Y <= B`), the classic
  program-analysis domain.
* **Finite domains:** can represent every constraint of its range, including disjunctions such
  as `X != Y` that no convex domain can. Variables, existential ones included, range over
  {0..D−1}. Recursion terminates without widening, but the size grows as D^v, so a rule may
  have at most 65,536 assignments (8 values and 5 variables, for example).

The Metal kernels speed up the constraint step for `dbm` and entailment for `dbm` and `oct`.

**Evaluation.** Each rule that touches constrained predicates is split in two:
* **The join rule.** Constrained atoms become physical atoms whose extra columns are the
  stored matrix entries ("wide" payload columns, never packed). Only purely ground
  comparisons stay as filters, so ground joins, LSM runs and semi-naive evaluation are
  unchanged.
* **The constraint step**, on the join rows, batched over all rows:
  1. build the rule's matrix (each atom's matrix, renamed, plus the rule's constraints, with
     ground values as per-row constants);
  2. close it and drop unsatisfiable rows;
  3. project onto the head, widen, and close again.

The semantics is **exact (disjunctive)**: a key can hold several constraints.
* A new constraint enters the delta only if no stored constraint with the same key, and no
  other new one, entails it.
* New constraints can also entail old ones, so the relation is compacted whenever it has
  doubled.
* Every stratum ends with an antichain.

Pairwise checks run in chunks within the memory budget.

**Metal kernels (MPS).** On the GPU, the tensor version of these steps was dominated by launch
overhead: dozens of small operations per step, such as one per Floyd–Warshall round and one
`unique` per column for deduplication. Two kernels replace them:
* **The constraint step**, generated per rule: one thread per join row builds the rule's
  matrix in thread memory, closes it, checks emptiness, projects, widens, closes again and
  writes the head row.
* **Entailment:** each candidate walks the stored constraints of its key (sorted by key) and
  stops at the first that contains it, so no pair tensors are materialized. Of two equal
  constraints only the later counts as entailed, which also removes exact duplicates; the
  separate deduplication is gone. The CPU keeps its cheap exact dedup and the chunked pairwise
  check.

**GPU-resident constraints (MPS).** Recursive constrained strata also run in the
GPU-resident loop (below), for all three domains. A constrained relation is a resident
relation whose rows carry **payload** words (the packed constraint) next to the packed ground
key:
* the rule kernel does the constraint step for each join row in thread memory. For finite
  domains, the 32 lanes of a SIMD group share one row's assignments (a strided share each,
  combined with `simd_or`), since one row can have hundreds of assignments;
* each candidate is linked into a chain by key as it is written;
* a check kernel keeps a candidate unless a stored constraint of its key, or another
  candidate, entails it. Large iterations (≥ 32k candidates) first sort the candidates and
  the new head rows by key on the GPU, so each check scans contiguous runs instead of
  walking long chains;
* when a head is merged into the sorted body, the body is compacted (constraints entailed
  by another of their key are dropped) whenever it has doubled, as on the host loop.

Ground constrained facts (rules without atoms) are evaluated once on the host. A relation
with no ground key column keeps the host loop.

**Termination.** Recursion can produce ever-larger bounds (absolute times above). **Widening**
by k-normalization (bounds above K become +∞, below −K become −K) leaves finitely many
canonical matrices, so evaluation terminates. By default K is the largest constant in the
program's constraints and integer data; set it with `Engine(clp_bound=K)`. For timed automata
with K at least the largest clock constant this is the standard extrapolation, which preserves
location reachability. Programs whose constraints stay within K are evaluated exactly.

**Output.** `Engine.constraints(p)` gives (ground key, canonical matrix) pairs.
`Engine.solutions(p, lo, hi)` gives the integer points in a box.

**Tests.** `tests/test_clp.py` (217 cases) uses a **grounding oracle**. Each program gets box
constraints 0 ≤ V ≤ N on every constrained variable, and its ground version (every constrained
variable ranging over `dom(0..N)`, constraints as filters) is evaluated by the ordinary
engine. The integer points of the zones must equal the ground tuples exactly.
* **Difference bounds:** 6 programs on all four paths: one and two clocks, intervals and their
  overlaps, orders and chains, constrained facts with constants and repeated variables, and
  recursive gaps.
* **Octagons:** the same 6 programs (octagons contain difference bounds) plus budgets
  (`X + Y <= B`), an anti-diagonal walk (`X + Y = 3`, then both + 1), and sums chained across
  atoms.
* **Finite domains** over {0..5}: colouring with `!=`, linear equations with coefficients
  (`2 * X + Y = 7`), a recursive counter, and joins with `!=` across atoms, plus 3 of the
  difference-bound programs.
* Also: antichain results, termination of a cyclic automaton by widening, and what each
  domain rejects (a sum for `dbm`; a coefficient, `!=` or three variables for `oct`; too many
  assignments for `fd`), as well as negated constrained atoms and aggregates.

**Example: Fischer's mutual-exclusion protocol** (`examples/fischer.py`), the classic
timed-automaton benchmark. The product automaton of n processes becomes a constrained
program: a state is (locations, shared id ; T, R₁..Rₙ), with clock xᵢ = T − Rᵢ. Mutual exclusion is the absence of
`violation(i, j)`. A broken variant (the guard `x > k` weakened to `x ≥ k`) must violate it.

| processes | discrete states | zones | iterations | mutual exclusion | broken variant | CPU s | MPS s |
|---|---|---|---|---|---|---|---|
| 2 | 18 | 27 | 13 | holds | violated (1 pairs) | 0.02 | 0.12 |
| 3 | 65 | 253 | 20 | holds | violated (3 pairs) | 0.06 | 0.06 |
| 4 | 220 | 3,077 | 27 | holds | violated (6 pairs) | 0.26 | 0.07 |
| 5 | 727 | 46,361 | 34 | holds | violated (10 pairs) | 6.09 | 0.28 |
| 6 | 2,378 | 835,735 | 41 | holds | – | – | 10.30 |

Times in seconds for the whole evaluation (Metal's shader cache warm; a cold first run adds
~1.3 s of compilation); the broken variant was checked on the GPU.
* **The kernels make the GPU worthwhile for large state spaces.** With 5 processes, MPS
  takes 0.28 s against 6.1 s on the CPU. The zone graph runs GPU-resident at every size: with
  the host loop it took 0.43 / 0.98 / 18.5 s with 4 / 5 / 6 processes. The delay rule joins
  `inv` once per process (7 atoms with 6 processes); a resident kernel binds each distinct
  buffer once, so repeated atoms of one relation do not count against Metal's 31 buffers.
* **The broken variant with 5 processes** (223k zones, up to 8,000 candidates per key and
  iteration) takes 14.6 s GPU-resident against 28 s on the host loop. The pairwise entailment
  checks dominate; they run in key order, so the threads of a SIMD group scan the same
  stored zones in step.
* **Zones are translation-invariant.** All clocks start equal to the current time
  (`R_i = T`), with no absolute time fixed, so only clock values (differences) are stored, as
  in timed-automaton tools. Fixing `T = 0` also works, but keeps absolute time in every zone:
  61k instead of 46k zones with 5 processes.
* **Keep ground values small.** The "no invariant" bound is 50, not 1000. Anything above the
  widening constant acts as +∞, and a large value would widen every key column, until 7
  ground columns no longer fit one packed key.
* **Not yet competitive with timed-automaton tools.** The zone count grows quickly (~350
  maximal zones per discrete state with 6 processes), and entailment checks walk all zones of
  a key. With 6 processes the broken variant passes 1.8M zones and exceeds GPU memory, so it
  is only checked up to 5. A dedicated tool explores Fischer far faster; this example tests
  the CLP machinery at scale, not a model checker.

`PDL_TRACE=1` prints per-iteration delta sizes.

### NP-complete problems by dynamic programming

Two NP-complete problems that the semirings and constraints solve by a dynamic program,
efficient on the instances where that program is small. Both are written as plain Datalog and
checked against an independent implementation.

**0/1 knapsack** (`examples/knapsack.py`): `best(I, W, max(V))` is the best value of a
subset of items 1..I with total weight exactly W. The two rules skip item I or take it; this
is the (max, +) semiring. The same rules with `sum` count the subsets of each weight
(counting semiring). Time grows with items × capacity, not 2ⁿ.

```prolog
best(I, W, max(V)) :- start(I, W, V).
best(I, W, max(V)) :- item(I, _, _), I0 is I - 1, best(I0, W, V).
best(I, W, max(V)) :- item(I, WI, VI), I0 is I - 1, best(I0, W0, V0),
                      W is W0 + WI, cap(C), W =< C, V is V0 + VI.
opt(max(V)) :- last(I), best(I, _, V).
```

| problem | size | CPU | MPS | numpy DP |
|---|---|---|---|---|
| knapsack (max, +) | 300 items, capacity 5,000 | 2.04 s | 0.23 s | 0.02 s |
| count subsets (+, ×) | 40 items, capacity 1,500 | 0.03 s | 0.02 s | 0.001 s |

**3-colouring of graphs of bounded pathwidth** (`examples/coloring.py`): the vertices are
ordered so that every edge joins vertices at most w apart. `st(I ; A1..Aw)` is one
finite-domain constraint: every proper colouring of the vertices up to I, as seen through its
last w vertices. Each step adds a vertex B that must differ from each earlier vertex it has an
edge to. Whether an edge exists is data: the flag F in `B + 3 - 3 * F != A` is 1 for an edge
(B ≠ A) and 0 otherwise (B + 3 ≠ A always holds for colours 0..2). Time is linear in the
number of vertices and exponential only in w (3^(w+1) assignments per step). Width 5,
checked against a Python DP over colourings of the last w vertices:

| vertices | edges | colourable | CPU | MPS | Python DP |
|---|---|---|---|---|---|
| 500 | 372 | yes | 0.16 s | 0.20 s | 0.07 s |
| 2,000 | 1,434 | yes | 0.65 s | 0.09 s | 0.30 s |
| 2,000 | 1,765 | yes | 0.64 s | 0.09 s | 0.27 s |
| 5,000 | 3,738 | no | 0.71 s | 0.10 s | 0.33 s |
| 20,000 | 11,984 | yes | 6.78 s | 0.67 s | 3.34 s |

The first MPS row includes kernel compilation. Each instance runs one iteration per vertex
(20,000 sequential iterations for the last row), so the per-iteration cost decides. Before the
improvements below, the same program took 59 s on MPS.

### Making more programs GPU-resident

Knapsack and colouring first ran on the host loop (colouring: 59 s at 20,000 vertices). None
of the changes that brought them into the GPU-resident loop is specific to them; each widens
what the loop accepts or lowers its per-iteration cost:

| change | what it enables | effect |
|---|---|---|
| **Equations solved for a variable** (`solve_eq`): an `=` with one side known and one unknown occurring once under + and − is solved for it (`I0 = I - 1` with I0 known binds `I = I0 + 1`) | joins on `I0 = I - 1` get a key in every join order and evaluator (rule kernels, tensor path, reference) | knapsack: the rule joins on I0 instead of filtering a cross product |
| **Keyless join levels**: a level may scan a whole small relation, the smallest one chosen | parameter tables such as `cap(C)` or `lim(L)` in recursive rules | knapsack resident (MPS 5 s → 0.25 s; CPU 6 → 2.1 s) |
| **Wide columns** for counts: sum values (and anything they flow into) stay out of packed keys | without it, a count widened the key until nothing packed | count subsets resident (0.51 → 0.02 s) |
| **Payload relations**: rows too wide for one 63-bit key keep the leading columns that fit as the key and the rest as payload words | 6- and 7-column EDB relations (colouring's edge flags) in resident strata | |
| **Resident constrained strata**: constraint step in the rule kernel, entailment by a check kernel, payload-carrying merges, compaction | CLP in the GPU-resident loop, all three domains | colouring 59 → 10.3 s; Fischer (5 processes) 0.98 → 0.28 s |
| **Adaptive grid**: per-iteration kernels launch 4× the work seen at the last checkpoint (4k–64k threads) instead of 64k | many small iterations stop paying for idle threads (0.19 → 0.05 ms per iteration) | colouring 10.3 → 7.5 s |
| **SIMD-cooperative finite-domain step**: one row's assignments split over 32 lanes (ballot, shuffle, `simd_or`) | a long per-row loop no longer serializes a SIMD group | colouring 7.1 → 1.1 s |
| **Fewer launches and compilations**: kernel sources cached per relation, candidates linked into chains while being written, one kernel for "end of iteration + advance" | fewer launches per iteration | colouring 1.1 → 0.67 s |
| **Sorted checks** for large constrained iterations (≥ 32k candidates): candidates and new head rows sorted by key on the GPU, checked in key order | contiguous scans instead of chains thousands long; a SIMD group's threads share rows | broken Fischer (5 processes, 223k zones): 79 → 14.6 s |
| **Buffers bound once per kernel**: the join-slot limit (4) is lifted for resident kernels, which instead check Metal's 31 distinct buffers | rules joining one relation many times (Fischer's delay rule: 7 atoms) | Fischer (6 processes) resident: 18.5 → 10.3 s |

Equation solving and keyless levels also apply on the host loop and the tensor path. The
other benchmarks are unchanged or faster (SSSP on SF.cedge 0.20 → 0.17 s, on usroads
0.25 → 0.16 s; damped walks 0.05 → 0.04 s). `tests/test_resident_general.py` checks the new
paths against the reference evaluator and the grounding oracle, also with tiny buffers that
force overflow, rollback, pieces and merges of payload-carrying heads.

### Semiring operators in rule bodies, and semirings with constraints

**Body aggregates.** `sum(T : literals)`, `min(T : literals)` and `max(T : literals)` may
appear anywhere a term may: inside expressions and comparisons, nested in each other, and
recursively. They write a semiring sum ⊕ over part of a rule body, as in the sum-product
rules of Datalog over semirings (Zhao, Deep, Koutris, Roy, Tannen, *Evaluating Datalog over
Semirings: A Grounding-based Approach*, PODS 2024):

```prolog
sp(X, Y, min(D)) :- e(X, Y, D).
sp(X, Y, min(D)) :- node(X), D is min(D1 + D2 : sp(X, Z, D1), e(Z, Y, D2)).   % ⊕_z sp ⊗ e
two(X, Z, sum(N)) :- node(X), node(Z), N is sum(W1 * W2 : e(X, Y, W1), e(Y, Z, W2)).
heavy(X, max(S)) :- node(X), S is sum(W : e(X, Y, W)).                       % max of sums
hub(X) :- node(X), sum(1 : e(X, _, _)) >= 3.
```

* **Grouping:** a variable of the aggregate that also occurs in the head or in an ordinary
  body literal belongs to the group, as in ASP. The others are summed out.
* **Empty aggregates:** an empty aggregate is the semiring's zero, so the literal fails, as
  for a K-relation tuple annotated with 0.
* **Implementation:** the parser lifts each aggregate into an auxiliary predicate
  `<head>__agg<n>` with that aggregate in its head. Every path evaluates it, recursion
  included (`tests/test_body_aggregates.py`).

**Weighted constraints** (`pdl/weighted.py`, finite domains). An aggregate as the last
argument of a constrained head gives a semiring value per assignment of the constrained
variables:

```prolog
best(I ; W, max(V)) :- start(I), W = 0, V = 0.
best(I ; W, max(V)) :- item(I, _, _), I0 is I - 1, best(I0 ; W, V).
best(I ; W, max(V)) :- item(I, WI, VI), I0 is I - 1, best(I0 ; W0, V0), W is W0 + WI, V is V0 + VI.
opt(max(V)) :- last(I), best(I ; W, V).        % ⊕ over all assignments into an ordinary aggregate
rich(I ; W) :- best(I ; W, V), V >= 50.        % a value filter into a Boolean constrained head
```

* **Body atoms:** the last argument of a weighted body atom is its value at the atom's
  assignment.
* **Values and filters:** a variable defined by `=` from values or constrained variables is a
  value too, and may depend on the assignment (`K = K0 + B`, B constrained). Comparisons that
  involve values are per-assignment filters.
* **Projection and merging:** variables the head drops are summed out with ⊕ (max, min, sum or
  float sum-product): counting solutions is `n(K, sum(N)) :- p(K ; X), N = 1.` Tuples with the
  same key merge pointwise, so a key holds one table, exactly.
* **Meaning:** the ground program with every constrained variable over `dom(0..D−1)`.
  `tests/test_weighted.py` checks every key, assignment and value against that ground
  program on every path, for max, min, counting, float sums, values over constrained
  variables, nonlinear products and value filters.
* **Equations solved per assignment:** an equation determines a constrained variable that
  occurs once in it under + and − (`W = W0 + WI`). Only the remaining variables are
  enumerated, so a knapsack layer costs D assignments, not D². Other constraints may use any
  integer arithmetic, including products of a ground value and a constrained variable.
* **Storage:** a weighted tuple is its key plus a table id; the tables (D^k entries) live in an
  append-only store.
* **Domains:** other domains reject semiring values. Counting or optimizing over overlapping
  zones has no exact representation.

**GPU tables** (`pdl/wgpu.py`). On MPS, a stratum whose heads are all weighted runs as
table kernels over a fixed key graph. There are two phases:

1. **Skeleton.** Ordinary Datalog works out which keys can exist (`p__wk`) and which rule
   instances connect them (`__wjN`: join rows). Each join row is an edge, from its weighted
   body atoms' keys to its head key. An atom of the stratum whose key the other atoms already
   bind (`I0 = I - 1` with `item(I, …)`) is left out of the skeleton. A stage DP's skeleton is
   then one join per rule, not one iteration per stage.
2. **Tables.** Keys are processed by level, the longest path from keys without weighted
   inputs. An edge runs once, when its inputs are final. That is exact for every semiring and
   needs no delta tables. A thread handles one edge and one assignment:
   * it runs the rule's constraint step, compiled to Metal: free variables, solved ones,
     constraints, table and bitset lookups, values and filters;
   * it ⊕-s the value into the head's table with an atomic: 64-bit max / min; sums as two
     32-bit halves with carry; float atomics for sum-product.

Launches and optimizations:

* **Launches:** large levels get one launch each, and runs of small levels share a
  single-threadgroup launch.
* **In-thread reduction:** variables the head drops (the vertex leaving a window) are
  reduced inside the thread, which halves the threads and the atomic writes.
* **No floats:** without floats, value arithmetic skips the float branches.

Keys on or after a cycle form one last block:

* **max / min:** in-place rounds until nothing improves.
* **Counting:** delta rounds, for linear rules.

What declines to the tensor path:

* a head key computed by arithmetic, because its skeleton could be infinite;
* counting through a nonlinear cycle;
* float sums through a cycle.

`tests/test_weighted.py` checks the GPU tables against the ground program. It covers fused
levels, one launch per level, in-thread reduction, both cyclic modes, mutual recursion and a
declined stratum.

Benchmarks: [`bench/results_np_tables.md`](../bench/results_np_tables.md) and
[`bench/results_np_tables_large.md`](../bench/results_np_tables_large.md). Times are in seconds;
MPS is a second run, with fresh GPU memory. The originals are the one-tuple-per-entry programs
of the table below.

| problem (tables) | size | pdl MPS | before (original program, MPS) | Python | Python solution |
|---|---|---|---|---|---|
| max cut, bandwidth 10 | 20,000 vertices | **0.146** | 18.5 | 0.150 / 8.4 | numpy / dict DP |
| max independent set, bandwidth 10 | 20,000 vertices | 0.112 | 1.28 | 0.089 / 0.17 | numpy / dict DP |
| change making | 40 coins, 100,000 | **0.049** | 0.062 | 0.060 | list DP |
| 0/1 knapsack | 300 items, 5,000 | 0.035 | 0.093 | 0.002 | numpy DP |
| #subset sum | 40 items, 3,000 | 0.010 | 0.050 | 0.001 | numpy DP |
| max cut, bandwidth 18 | 400 vertices | **0.088** | – | 0.312 | numpy DP |
| max independent set, bandwidth 18 | 400 vertices | **0.060** | – | 0.126 | numpy DP |
| 0/1 knapsack | 200 items, 400,000 | **0.034** | – | 0.068 | numpy DP |
| #subset sum | 60 items, 40,000 | 0.041 | – | 0.015 | numpy DP |

* **Tables are what make the window DPs fast.** Max cut is 125× faster than its
  one-tuple-per-entry version, and MIS 11× faster.
* **Large tables beat numpy:** a stage of 2^18 window states, or 400,000 capacities, is one
  parallel pass. Max cut is 3.5× faster than numpy, MIS 2.1× and knapsack 2.0×.
* **Small tables are a close call or lose.**
  * With 20,000 stages of 2^10 states, pdl is level-bound at about 4–6 µs per stage in one
    threadgroup. That is even with numpy.
  * About 10 ms of each run is fixed: the skeleton joins, engine setup and reading the
    answer. Numpy's 1–2 ms answers stay out of reach.
* **What cut the fixed cost (20 ms → 10 ms):**
  * statistics of loaded facts are taken on the host when they are added, and small fact
    sets are deduplicated there, so a run no longer reads them back from the GPU;
  * width checks are batched into one device read;
  * keys come straight from the skeleton's join rows;
  * an aggregate over a whole stored table reduces the stored rows;
  * GPU max tables keep their v + 1 encoding, decoded per read rather than in a pass over
    all of them.
* **The CPU tensor path does not scale here.** It is far slower (MIS: 226 s), because it pays
  per-iteration overhead on every stage.
* **Memory:** every stage's table is kept. A Datalog relation never forgets, so MIS at
  bandwidth 18 stores 400 tables of 2^18 values (0.8 GB).

### Finite sets, and NP-complete problems as dynamic programs

**Finite sets** are values: integers 0..61 stored as a bitmask, usable as key columns, join
keys and aggregation groups on every evaluation path (GPU kernels included).
* Set terms: `{}`, `{X, Y}`, `{A..B}`.
* Operators: `S \/ T` (union), `S /\ T` (intersection), `S \ T` (difference), `card(S)`.
* Comparisons: `X in S`, `X notin S`, `A subset B`; `min(S)` / `max(S)` give the smallest /
  largest element.

Also new:
* integer `div` and `mod`;
* expressions in head arguments (`hp({V}, V) :- node(V).`);
* constant sets in facts.

Subset dynamic programs become direct, for example Held–Karp:

```prolog
hp({0}, 0, min(C)) :- start(_), C = 0.
hp(S2, W, min(C)) :- hp(S, V, C0), d(V, W, D), W notin S, S2 is S \/ {W}, C is C0 + D.
tour(min(C)) :- n(N), hp(S, V, C0), S is {0..N - 1}, d(V, 0, D), C is C0 + D.
```

[`docs/np-complete.md`](../docs/np-complete.md) catalogues NP-complete problems (Karp's 21 and
other classics) by how they are written. There are three families:
* **numbers:** pseudo-polynomial DPs over semirings;
* **subsets:** DPs over set values;
* **path decompositions:** a window of the last w elements, kept as a set or as one CLP(FD)
  constraint; the input must be ordered with small bandwidth.

The catalogue also covers what does not fit (large instances without small structure: use a
SAT/MIP solver).

[`bench/np_problems.py`](../bench/np_problems.py) implements 17 of these problems, and 5 of them again as semiring tables (see *GPU tables* above). Each has an
instance generator and a standard Python solution; `tests/test_np.py` checks every one on every
path, and `bench/bench_np.py` benchmarks them ([`bench/results_np.md`](../bench/results_np.md)):

| problem | size | pdl MPS | pdl CPU | Python | Python solution |
|---|---|---|---|---|---|
| #exact cover | 20 elements, 300 sets | **0.022** | 0.40 | 0.039 | numpy DP over covered sets |
| 3-colouring (bandwidth 5) | 20,000 vertices | **0.69** | 6.8 | 3.4 | dict DP over window colourings |
| SAT (bandwidth 10) | 5,000 variables | **0.32** | 7.1 | 0.60 | set DP over window assignments |
| #Hamiltonian paths | 15 nodes | 0.051 | 0.095 | 0.009 | numpy DP over (set, end) |
| TSP | 16 cities | **0.057** | 0.15 | 0.091 | numpy Held–Karp |
| change making | 40 coins, 100,000 | **0.059** | 0.43 | 0.061 | list DP |
| set cover | 20 elements, 80 sets | 0.23 | 3.8 | 0.19 | numpy BFS over covered sets |
| Steiner tree | 300 nodes, 8 terminals | 0.14 | 6.0 | 0.066 | Dreyfus–Wagner + Dijkstra |
| sequencing (release times, deadlines) | 18 jobs | 0.065 | 0.21 | 0.011 | numpy DP over job sets |
| #subset sum | 40 items, 3,000 | 0.051 | 0.21 | 0.018 | list DP |
| #SAT (bandwidth 10) | 60 variables | 0.030 | 0.059 | 0.008 | dict DP |
| weighted late jobs | 300 jobs | 0.076 | 0.53 | 0.001 | numpy DP |
| 0/1 knapsack | 300 items, 5,000 | 0.090 | 0.80 | 0.002 | numpy DP |
| subset sum / partition | 300 items | 0.16 / 0.18 | 1.3 / 1.5 | 0.000 | big-integer bitset DP |
| max independent set (bandwidth 10) | 20,000 vertices | 1.24 | 13.8 | 0.17 | dict DP over window states |
| max cut (bandwidth 10) | 20,000 vertices | 18.4 | 48.9 | 8.2 | dict DP over window states |

Seconds; MPS is a second run (no compilation).

* **pdl is fastest where an iteration has a lot of parallel work:** exact cover, colouring,
  SAT, TSP, change making.
* **The CPU wins in three cases:**
  1. *Bit-parallel or vectorized numpy solutions* (subset sum, knapsack, scheduling) do a
     whole DP layer in a few vector instructions.
  2. *Thousands of tiny iterations* (independent set: ~100 states per vertex) cost the GPU
     ~50 µs each in memory latency, while Python's dict does ~9 µs.
  3. *Max cut keeps every DP layer.* A Datalog relation never forgets: 41 million tuples,
     where Python keeps one layer of 2,048.

**Large instances** (`bench/bench_np.py --large`, [`bench/results_np_large.md`](../bench/results_np_large.md);
MPS only, since the CPU engine exceeds its memory budget on set cover):

| problem | size | DP states | pdl MPS | Python | Python solution |
|---|---|---|---|---|---|
| #exact cover | 28 elements, 1,500 sets | 12.5 M | **5.3** | 40.0 | numpy DP over covered sets |
| SAT (bandwidth 16) | 2,000 variables | 24.7 M | **4.1** | 8.4 | set DP over window assignments |
| TSP | 18 cities | 1.1 M | **0.16** | 0.41 | numpy Held–Karp (vectorized over the last city) |
| set cover | 23 elements, 150 sets | 8.4 M | **8.3** | 10.6 | numpy BFS over covered sets |
| #Hamiltonian paths | 18 nodes | 2.3 M | 0.11 | 0.066 | numpy DP over (set, end) |

**How large the GPU's lead gets** depends on the baseline.
* **#exact cover is the best case,** since its frontier is irregular and every state needs
  heavy filtering. At 28 elements pdl takes 5.3 s; the same DP vectorized with numpy
  takes 40 s (7.5×), and memoized Algorithm X 123 s (23×).
* **Dense, regular DP tables favour numpy.** For Hamiltonian paths a dense numpy array
  indexed by (set, end) is faster.
* **Bit-parallel recursions favour Python.** Counting cliques with a big-integer bitset
  recursion costs Python about two operations per clique. On a 60-vertex graph with 3.1 M
  cliques, Python takes 0.27 s and numpy 0.05 s; pdl takes 0.59 s. Per-column key widths make
  this program GPU-resident (`cl(S, V)` packs as 53 + 8 bits), but not faster than Python.
* **The general limit:** a generic relational DP spends hashing, atomics and duplicate
  merging on every tuple. That costs most of the GPU's 20–40× bandwidth advantage over a
  single CPU core, so roughly 5–10× over good vectorized code is the ceiling here.

**Against clingo** (`bench/bench_asp.py`, [`bench/results_asp.md`](../bench/results_asp.md);
clingo 5.8.2, single-threaded, 300 s limit), the two systems are complementary:
* **clingo's search wins where a solution is easy to find or refute:**
  * subset sum: 0.018 s;
  * SAT: 0.08 s;
  * 3-colouring, colourable and uncolourable: 0.23 and 0.07 s;
  * set cover: 0.07 s.
* **pdl's dynamic programs win where optimality must be proven or solutions counted.** In
  300 s clingo found only these values:

  | problem | clingo best value | optimum | pdl time |
  |---|---|---|---|
  | 0/1 knapsack | 7,316 | 8,789 | 0.09 s |
  | TSP, 16 cities | 4,025 | 3,842 | 0.06 s |
  | max independent set | 953 | 6,319 | 1.2 s |

  Counting 39.5 million Hamiltonian paths: clingo enumerated 4.2 million; pdl counts them in
  0.05 s.
* **The same DP evaluated by gringo** (stratified Datalog is evaluated at grounding time):
  subset sum takes 3.3 s and SAT 2.5 s, against pdl's 0.16 s and 0.32 s on MPS.

**Engine improvements from this suite.** All are general; none targets one problem:

| change | effect |
|---|---|
| CPU path: the best value per group of a `min`/`max` relation is kept as sorted runs (like relations) instead of one table re-keyed and copied every iteration; one sort per reduction | long DPs linear instead of quadratic (max cut, 2,000 vertices: 61 → 6.8 s) |
| GPU-resident: kernels bind each distinct buffer once, so up to 16 joins/probes per rule within Metal's 31 buffers (was 4) | Fischer, 6 processes, GPU-resident: 18.5 → 10.3 s |
| GPU-resident: probes (existence checks) on relations too wide for one key | weighted late jobs fully resident: 2.6 → 0.08 s |
| best map: `best_rows` with one sort or none (a sorted body); sized from the next batch's predicted growth; grown by a GPU rehash instead of a rebuild | fewer rollbacks; Steiner 0.15 → 0.14 s, TSP 0.068 → 0.057 s |
| head buffers grow (doubling) instead of merging into the body when they fill, while small next to it | set cover 0.33 → 0.23 s; no quadratic merging in long DPs |
| **fused loops**: iterations of 1k–16k candidates run many at a time in one launch of one threadgroup. Every per-iteration kernel becomes a function, separated by device-memory barriers; the loop stops itself before any buffer could overflow | fused off → on, best of two runs: knapsack 0.157 → 0.068 s, subset sum 0.247 → 0.139 s, late jobs 0.073 → 0.049 s (the table above is one run each) |
| constrained checks in key order (sorted candidates, threads of a SIMD group share rows) | broken Fischer (5 processes): 28 → 14.6 s |
| **per-column key widths** in the GPU-resident loop (width classes by unification, static bounds for computed values) | sets over 50–60 elements beside small columns stay GPU-resident (cliques of 60-vertex graphs); APSP 0.101 → 0.072 s, SSSP 0.17 → 0.11 s, TSP 0.057 → 0.054 s |

Fused loops are not used for tiny iterations (fewer than 1,024 candidates). There, each
phase's chain of dependent memory loads costs the same on one threadgroup as on the full grid,
so fusing gains nothing (measured on independent set and colouring).

## Which features matter: one problem, several encodings

[`bench/bench_paradigms.py`](../bench/bench_paradigms.py) ([`bench/results_paradigms.md`](../bench/results_paradigms.md))
takes problems from established suites and writes each several ways: plain Datalog (columns,
integers), finite sets, compound terms (complete or on demand), constraints, and Prolog search
with `fastfd`. It compares them with Soufflé, SWI-Prolog and plain Python. Every answer is
checked, and every case runs in its own process with a 60 s limit. Seconds; MPS is a second
run.

| problem (suite) | best pdl encoding | s | terms | s | elsewhere | s |
|---|---|---|---|---|---|---|
| 13-queens, all 73,712 (CSPLib 54) | sets + counting, MPS | **0.70** | lists, MPS | 9.4 | fastfd | 0.85 |
| 8-puzzle, all 181,440 states | 9 columns, MPS | **0.06** | lists (whole space: 72 s) | 27 at depth 22 | Python BFS | 0.12 |
| points-to, 2-call-site (Doop style), 200 types | columns, CPU | 0.72 | lists, CPU | 1.6 | Soufflé columns / records | **0.46** / 0.79 |
| Fischer, 5 processes, 46,361 zones | CLP dbm, MPS | **0.32** | – | | CPU | 6.2 |
| MU puzzle, length ≤ 20 | – | | lists, on demand (`app/3`) | 4.4 | SWI tabling | **0.21** |
| nrev 60 / hanoi 11 / tak | – | | on demand, CPU | 0.97 / 2.2 / 0.62 | SWI | **< 0.001** |
| CHC loops (5 programs) | CLP dbm / oct | < 0.05 | – | | – | |

What this says:
* **Terms are a clean way to write things, not a fast path.** Where a state has a fixed shape,
  columns, integers or sets are 3–500× faster than lists: N-queens with sets is 12× faster than
  with lists, and the 8-puzzle to depth 22 as one integer is 500× faster than as a list. Terms pay three
  costs:
  * interning on the CPU;
  * the tensor path rather than the GPU-resident loop;
  * one fixpoint iteration per step of a list recursion (rebuilding a 9-element list takes 9).
* **Where terms are the clean solution:**
  * contexts of a k-call-site analysis (k becomes a parameter, where columns fix it: 3× the
    cost of columns, against Soufflé's records at 1.7×);
  * the MU puzzle and `deriv`, written exactly as in Prolog;
  * lists of unbounded length.
  Demand mode is what makes this work: the MU puzzle with `app/3` runs as written, while
  complete evaluation needs hand-made `split`/`want` predicates (magic sets by hand).
* **Prolog's own territory stays Prolog's.** nrev, hanoi and tak are deep derivations over tiny
  relations, so bottom-up evaluation needs one iteration per derivation step, 0.1–1 ms each
  (nrev 60: 0.97 s; SWI-Prolog: under a millisecond). On MPS such strata run on the CPU by
  themselves (see below), so the device no longer matters for them.
* **Search problems belong to search.** fastfd enumerates all 73,712 13-queens solutions about
  as fast as the best GPU dynamic program, and the list encoding is 11× slower. The GPU wins
  where an iteration has much parallel work: Fischer's zones are 20× faster on MPS than on the
  CPU, and the 8-puzzle's BFS layers 5× faster.
* **Constraints:** every CHC verdict is right; octagons prove what difference bounds cannot
  state.

**Bugs and bottlenecks found by this suite, and fixed:**
* *Joins through terms:* `p(_, [Y|L])` was joined unconnected or by building `[Y|L]` and looking
  it up, so term 10-queens exceeded the 12 GB join budget. It now joins through a view of `p`
  with `Y` and `L` as columns: 0.2 s.
* *Wide relations* (several term columns) were re-encoded with `torch.unique` and re-sorted at
  every use. They now keep keys and indexes under their own per-column widths, and wide keys
  pack with per-column data widths before resorting to ranking (term 8-puzzle at depth 17:
  14.5 → 5.4 s).
* *Keys over 63 bits even with exact widths* (two term columns of ~22 bits plus four small
  ones): the widest columns of such a relation are dictionary-coded, with dense codes in
  order of arrival that stay stable as rows are inserted. Own keys and indexes are built for
  each new run and merged, not re-sorted, when runs merge. The term 8-puzzle's whole state
  space now finishes (72 s; depth 20: 79 → 23 s). Getting there exposed a bug in the
  per-column widths: a column growing into its headroom bit went unrecorded, so a later
  growth elsewhere, which dropped the headroom, shrank it under its data. Keys aliased and a
  BFS layer was lost.
* *Free calls:* a call that binds nothing made its whole cone complete, so `app/3` (safe only
  on demand) was rejected. It now gets a nullary magic predicate.
* *Missing builtins:* Prolog's type tests (`atomic/1`, `integer/1`, ...) silently became empty
  predicates, so `deriv` had no answer. They are now comparisons on an id's type.
* *Smaller fixes:*
  * a disequality over constrained variables is split into two rules (dbm/oct) instead of
    rejected;
  * `=<`, `==`, `\==` and `\=` are accepted in text programs;
  * `max_iterations(N)` is an option of `gpu_program`;
  * `gpu_datalog/2` shows rules that are safe only on demand;
  * `Demand` accepts program text with such rules;
  * magic rules no longer build terms they do not use;
  * taking terms apart stays on the device;
  * join-size probes share one device sync.

**Term rules on MPS: from ~100,000 device reads per run to a few per iteration.** The
tensor path (terms, arithmetic heads, demand programs) read a value back from the GPU for
every data-dependent size: a join's output, a filter's count, the arguments of terms to
intern on the host, and every boolean-mask index (`rows[keep]`). On MPS each read waits for
all queued work, ~0.3 ms, and term points-to made ~115 per iteration. Changes, all general:
* **Batched reads** ([`pdl/hostio.py`](../pdl/hostio.py)): rule evaluation and inserts are
  generators that yield the device values they need next; the rules of an iteration run in
  lockstep and share one transfer per round, so an iteration waits about as often as its
  longest rule does (~5 rounds), not as often as all its rules together.
* **Masks instead of compaction:** filters, negation, arithmetic and terms taken apart narrow
  a mask of live rows; the next join's probe counts nothing for the others, so no read is
  needed to drop them. (Where reads are free, on the CPU, or for a rule run on its own, rows
  are compacted at once, so later steps work on fewer rows.)
* **One read per insert:** dedup, column widths and the rows of term views are computed on
  the candidate rows and read together; copies to the device no longer wait (the source is
  kept until the next read).
* **Fewer term builds:** a term that was just taken apart is reused instead of interned
  again (`take(N, [X|C], [X|T])` rebuilds `[X|C]`), and all terms ready at a step are
  interned in one read.
* **No restarts when term ids outgrow the key width:** the run started over (40% of term
  points-to's time). Keys and indexes depend on the width but rows do not, so the keys are now
  widened in place and the iteration redone.
* **A wide-key regression,** found on the way: a term view too wide for one key (9 columns of
  term ids) dropped its own column widths at every insert, so each probe re-ranked the whole
  relation (MU puzzle, length 20: 4.9 s had become 39 s; now 4.4 s).

| case | before (CPU / MPS) | now (CPU / MPS) |
|---|---|---|
| points-to with list contexts, 100 types | 1.13 / 28.5 | 0.61 / **1.20** |
| points-to with list contexts, 200 types | 2.6 / > 60 | 1.64 / 9.1 |
| 12-queens, lists | 3.75 / 2.31 | 2.18 / 1.34 |
| 13-queens, sets + counting | 2.38 / 0.95 | 1.88 / 0.70 |
| nrev 30 / 60, on demand | 0.24 / 5.3, 0.87 / 20.0 | 0.26 / 1.18, 0.97 / 4.3 |
| hanoi 11, on demand | 3.3 / – | 2.19 / 9.5 |
| 8-puzzle, lists, depth 22 | 33.9 / – | 27.0 / – |

(nrev on the CPU is ~10% slower: generator overhead on tiny iterations.)

**Small term workloads on MPS: as fast as on the CPU.** A GPU iteration still has a fixed
cost (kernel launches, a few reads), which small iterations never earn back, however few
the reads. So a stratum on the tensor path (plain or min / max) now runs where it is faster
for its current size: on the CPU while its deltas are small (below 2,048 rows for 8 iterations
in a row), on the GPU once they grow (above 8,192: `Engine(..., hybrid_rows=(2048, 8192))`,
`hybrid=False` to stay on the GPU). Moving copies the rows of the relations the stratum reads
and writes (and a min / max head's best rows); keys, indexes and term views are rebuilt
where they are used. Two more restarts went on the way: min / max strata now widen their keys
in place too (their best rows re-keyed), and a GPU-resident stratum whose layout no longer
fits values derived since (term ids) gets a new layout and is retried, instead of the run
starting over (the term 8-puzzle at depth 20: 18 → 11 s on the CPU).

| case (seconds) | CPU | MPS before | MPS now |
|---|---|---|---|
| points-to with list contexts, 100 / 200 types | 0.60 / 1.62 | 1.20 / 9.1 | **0.62 / 1.64** |
| nrev 60 / hanoi 11, on demand | 0.97 / 2.18 | 4.3 / 9.5 | **1.03 / 2.26** |
| 8-puzzle with lists, depth 17 / 20 | 3.4 / 11.3 | 9.3 / 21.4 | **2.7 / 6.3** |
| 12- / 13-queens with lists | 2.15 / 13.2 | 1.34 / 9.4 | **1.32 / 8.8** |
| 10-queens on demand | 0.33 | 0.40 | **0.26** |

**Counting strata move too.** A stratum of sum heads starts on the CPU when its inputs are
small. If its deltas grow, it goes back to the GPU, where the GPU-resident loop starts over
from the stratum's first values (it cannot take over halfway: the derivations counted so far
would be counted again; only the small iterations are lost), or, where that loop declines,
the host loop goes on there. N-queens with sets: 10 queens 0.076 → 0.043 s on MPS (CPU
0.030), 11 queens 0.065 s (CPU 0.078), and 13 queens 0.70 s as before (CPU 1.85).

**Small counting strata on MPS: as fast as on the CPU.** The last 13 ms of 10-queens went
to fixed costs, none of them work:

* *A restart.* The diagonal sets outgrow the key width; counting strata could not widen
  their keys in place, so the run started over. Now they do (their group keys are made
  afresh each time; the relations' keys are dropped and the iteration redone), on the CPU too.
* *Device reads.* Summing a delta took about six hidden reads (a mask, `torch.unique`, the
  float check, encoding the 4 group columns, the zero filter, the overflow check). On a
  GPU, below `Engine.small_rows` (2^18) rows, it is now one: the group columns are packed
  with widths remembered from earlier calls (with the spare bits of 63 spread over them, so
  growing sets rarely outgrow them), groups are found by one sort, and the delta's sums and
  the new totals come out of the same sort. The rules' masked rows and their last
  key-width checks ride along with that read too. Below `small_rows` a rule run alone also
  keeps filtered rows masked (the next join drops them) instead of compacting after every
  filter. 39 → 9 reads.
* *Setup.* The GPU-resident loop is built when a stratum first asks for it, not at the
  start of every run; base facts keep their host copy, so a stratum placed on the CPU and
  the resident layout read them there instead of from the GPU.

| N-queens with sets (seconds) | CPU | MPS before | MPS now |
|---|---|---|---|
| 10 | 0.030 | 0.044 | **0.030** (median of 40) |
| 11 | 0.078 | 0.065 | **0.049** |
| 12 | 0.27 | 0.152 | **0.134** |
| 13 | 1.81 | 0.691 | 0.691 |

**Programs that build terms: interning in bulk.** Building a term interns it: its id is
its entry in the symbol table. That was a dict lookup per distinct term, in Python, and
it took half the time of 10-queens with lists on either device. Terms of arity 1-3
whose arguments fit 63 // arity bits each now live in a sorted table per functor, keyed
by their packed arguments. Interning a column of terms is then one `np.unique` and a
binary search, and new terms are added in bulk: to a small sorted recent part, merged
into the main one when it outgrows an eighth of it. A few rows at a time (on-demand
programs intern 1-8 terms per call) go row by row on the same tables, so they cost no more
than before. Other terms keep the dict. The per-entry functor and argument arrays, which
take terms apart on the device, are filled as entries are made instead of from a list
afterwards. Also, a stratum that reads and writes no wide or float column (counts,
floats, constraint payloads) and has no float constants no longer checks before every
probe whether its key columns hold wide values. On a GPU each check was a host sync (117 of
them in 10-queens with lists); there the key-width checks already keep every value
within the width, widening the keys before anything is inserted. The gain grows with the
problem:

| list terms, complete evaluation (seconds) | CPU before → now | MPS before → now |
|---|---|---|
| 10-queens | 0.105 → 0.087 | 0.092 → **0.051** |
| 12-queens | 2.26 → 1.47 | 1.34 → **0.44** |
| 13-queens | 14.0 → 9.2 | 8.7 → **3.1** |
| 8-puzzle, depth 17 | 3.39 → 2.83 | 2.67 → **1.60** |
| 8-puzzle, depth 20 | 11.3 → 9.5 | 6.3 → **3.5** |

On-demand programs (nrev, hanoi, MU, on-demand queens) and points-to are unchanged
(within 1%, measured old against new in one process).

## Fun: a GPU parser for a text adventure

The player types `attack the troll with the sword`; the game has to understand it. A
probabilistic context-free grammar says how commands are built, and parsing finds the most
likely tree. That is CKY parsing, a workhorse of statistical NLP and of training grammars
(the inside algorithm). On a GPU it is normally a page of batched tensor code: a padded
chart, masks for different lengths, a loop over span lengths, einsums over split points and
rules, and a loop over parents for the maxima. In pdl
([`examples/tour/21_adventure/21_adventure.lp`](../examples/tour/21_adventure/21_adventure.lp)) it is two rules per
semiring, and the parse trees come out as terms:

```prolog
best(S, I, J, A, max(P)) :- word(S, I, W), lex(A, W, P), J is I + 1.
best(S, I, K, A, max(P)) :- best(S, I, J, B, P1), best(S, J, K, C, P2), bin(A, B, C, Q), P is P1 * P2 * Q.
inside(S, I, J, A, sum(P)) :- word(S, I, W), lex(A, W, P), J is I + 1.
inside(S, I, K, A, sum(P)) :- inside(S, I, J, B, P1), inside(S, J, K, C, P2), bin(A, B, C, Q), P is P1 * P2 * Q.
```

```
?- parse(2, T).        % attack the troll with the sword: the weapon, not the troll's sword
T = [cmd,[cmd,[v,attack],[np,[det,the],[nom,troll]]],[pp,[p,with],[np,[det,the],[nom,sword]]]].
```

[`bench/bench_parser.py`](../bench/bench_parser.py) ([`bench/results_parser.md`](../bench/results_parser.md))
parses thousands of commands sampled from the grammar, with every answer checked against
plain Python CKY. Seconds, for each command's best and total probability:

| commands | pdl CPU | pdl MPS | PyTorch by hand, CPU / MPS | Python CKY |
|---|---|---|---|---|
| 2,000 | **0.06** | 0.13 | 0.13 / 0.34 | 0.09 |
| 8,000 | **0.17** | 0.21 | 0.52 / 0.74 | 0.33 |
| 32,000 | 0.56 | **0.33** | 2.0 / 2.35 | 1.33 |

The obvious GPU code is slower than plain Python here: its dense chart computes every span
for every nonterminal, almost all of them zero, while pdl's joins touch only the chart
entries that exist.

## Large examples: problems usually solved with GPU assistance

[`examples/gpu`](../examples/gpu) has seven, each a whole program whose instance is made in
rules, measured against hand-written PyTorch and checked against a plain reference
(`bench/bench_gpu_examples.py`, `bench/results_gpu_examples.md`):

| problem (seconds) | pdl CPU | pdl MPS | PyTorch by hand, MPS |
|---|---|---|---|
| the 2x2x2 cube: distances of all 3,674,160 positions (God's number 11) | 3.53 | **0.28** | 0.31 |
| an RTS flow field, 1024 x 1024 map (distance + direction per cell) | 4.95 | **0.48** | 1.06 |
| Smith-Waterman read mapping, 300 pairs of 100 x 120 | 7.19 | 0.38 | **0.025** |
| Graph500 kernels (BFS, SSSP, components, triangles), R-MAT scale 16 | 1.50 | 0.27 | **0.16** |
| Game of Life, 256 x 256, 100 generations (stages) | 0.69 | 0.46 | **0.017** |
| Chomp 10 x 10 solved by retrograde analysis (stages) | 5.64 | **2.02** | - |
| machine learning: k-means (k = 8) on 160,000 points, farthest-point seeding (stages) | 0.83 | 0.45 | **0.013** |

State spaces and wavefronts run as fast as hand-written GPU code or faster; the graph
kernels are 1.7x behind specialised hand-written ones (and 15x ahead of networkx); a dense
dynamic program, where
an anti-diagonal sweep computes each cell once, is 15x behind. `pocket_cube.pl` adds
SWI-Prolog: it reads move notation with a DCG and solves any scramble optimally by walking
downhill in the distance table the GPU computed. [`examples/gpu/README.md`](../examples/gpu/README.md)
goes through which GPU problems have a reasonable pdl solution and which do not. Rounds
(cellular automata, retrograde analysis, k-means) work with stage-indexed recursion, correct
but behind tensor code where a round is dense work; physics, neural networks and search do
not fit.

The k-means example is machine learning in four rules: every point's nearest centre is a min
aggregate, the new centres are sums and an integer `div`, each iteration a stage; the
seeding (farthest point) is a recursion too, and the iterations stop by themselves when one
repeats the last. On the web page the clusters settle iteration by iteration and the inertia
falls; switching `start(maximin)` to `start(poor)` shows the classic local optimum. It gives
numpy's answers exactly - 35x slower than three tensor operations per iteration, a fun
example of the formalism rather than a fast one.

Making them fast fixed three things in the GPU-resident loop, which every program gains from:

* A width class of its layout outgrown while a stratum runs (`best`'s value `D2 * 4 + Dir`
  in the flow field) now gets a wider class and a new layout, and the stratum is retried;
  the whole run started over before (the 1024 flow field: 2.13 -> 1.34 s).
* A rule whose first relation is small and whose rows each match many (a cross product of
  the map's coordinates with five lakes, a key shared by a million rows) left a handful of
  threads each looping over millions of rows (9x slower than the CPU); such rules now go to
  the tensor path, which materializes them in parallel (1.34 -> 0.77 s).
* Buffers that grow by odd sizes are seldom reused by PyTorch's caching allocator, whose
  cache grew past the machine's 24 GB (700 alignment pairs: 25 GB, swapping): freed buffers
  are now handed back before larger ones are allocated (2 GB; 1,000 pairs 42 -> 14 s).

**Graph kernels: from 5x to 1.7x behind hand-written PyTorch** (R-MAT scale 16: 0.76 -> 0.27 s;
hand-written 0.16 s; triangle counting alone is as fast, 0.14 s each). Graph500's graphs
have hubs (a vertex of 9,563 edges among 46,719), and that is what the changes are about:

* **Skewed joins leave the GPU-resident loop.** It runs a thread per delta row through all
  the rows that row matches: the thread at a hub runs thousands of times longer than the
  rest (BFS 133 ms; on the tensor path, whose joins spread the matches over threads, 20 ms).
  A recursive stratum that joins a relation on a key whose busiest value has more than 512
  rows and 32x the average now goes to the tensor path. The check (one unique with counts,
  remembered per run) comes before the relation is loaded into the resident form, which
  for 1.8M edges costs more than the check. The same skew is why the host loop beat the
  resident one on the social graphs of `bench/results_real.md`.
* **One pass over a large relation is not resident either**: a stratum without recursion
  that reads 32k rows or more (`w`, `vertex`, `up`) - loading it costs more than the pass.
* **Dense tables of bests.** A min / max predicate of two columns (a group id and its value)
  whose ids are small keeps its best values in a table indexed by the id, as hand-written
  kernels do: an iteration is a scatter-min of the candidates and a comparison with the table,
  instead of sorting candidates by group and binary-searching runs of best rows (components:
  24 -> 12 ms). It stays dense until the stratum ends (or update() recomputes it).
* **A total without groups** (`triangles(sum(N))`) is a sum, not a sort of 15.5M rows into one
  group (50 -> 11 ms); and a counted head's own count column no longer makes its stratum
  check every probe for wide values (156 ms in the triangles).
* Emptying PyTorch's cache, which the alignment example needed, takes tens of ms: it now
  happens only before large allocations, while the driver holds over half of what the
  device should use.

The flow field gained too (0.85 -> 0.48 s: its map's large one-pass strata). The rest of the
gap at scale 16 is materialized relations - the edge weights, the oriented edges, the degrees
are each a deduplicated relation of up to 1.8M rows, where hand-written code applies a mask in
place - and a few ms per stratum, which dominate at scale 14 (0.12 s against 0.033 s).

## Programs as pages: `pdl web`

    pdl web                        # the tour, the playground, the GPU examples, the games: open http://127.0.0.1:8765/
    pdl web --open                 # ... and open the page in the browser
    pdl web my/programs a.lp       # other directories of programs, or single files
    pdl web --port 9000 --device mps

(`pdl` is the command `pip install -e .` installs; `python -m pdl.web` is the
same.) Ctrl-C stops the server. Programs run on the CPU unless a program asks for the GPU with
a `%! device mps` comment (the GPU examples do) or the device menu on its page says otherwise.

The server shows every program of its directories as an interactive page: a picture of its model beside its
source. The source panel is highlighted and editable (▶ Run evaluates the edited text,
Save writes it back); the queries written in the file (`% ?- goal.`) are listed and answered
by the toplevel on a click, marked ✓ when the answer is still the one written under them,
and their answers light up in the picture. Any other query can be typed.

**The pictures come from the model, not from the example.** The server evaluates the program
and describes each relation by its columns' types, ranges and distinct values, and by which
columns the rules join (a variable in two places: one kind of value). From that
(`pdl/web/views.py`):

| view | from | e.g. |
|---|---|---|
| graph | binary relations over one kind of value (a third numeric column: edge labels); unary relations colour the nodes, (node, number) relations label them; relations over the same kind of node are layers of one graph | family trees, paths, shortest paths, points-to |
| grid | two integer columns with small ranges (a third: colour); a leading stage column is a slider with ▶ | the Game of Life, a CKY chart per sentence |
| chart | a number as a function of an integer; per key over rounds | Fibonacci, value iteration |
| tree | compound terms: lists, formulas, `[label, child, ...]` parse trees | routes as lists, parse trees |
| region | a constrained relation over two variables: its integer points | difference bounds, octagons |
| histogram | many rows of a small integer column (counted over all rows) | the 8-puzzle's 181,440 boards by depth |
| table | every relation | |

Axes, legends and table headers take their names from the rules (`value(T1, S, max(V))`:
T, S, V). A program can name its views in comments, which then come first:
`%! view grid alive t=1 x=2 y=3`, `%! view graph road dist nodes=city labels=pop`,
`%! view chart value x=1 key=2 y=3`, `%! view tree parse` (columns counted from 1). Five of
the tour's programs name some; the rest are inferred.

**The page follows the file.** The server watches the directory and tells the pages
(server-sent events) when a file changes: an edit in any editor re-evaluates the program and
redraws its page (an unsaved edit in the page is kept, with a notice). Nothing is generated
per example: a new program in the directory is a new page.

Large models stay where they are: a relation of millions of rows (the 2x2x2 cube's 3.7M
positions, Life's generations) is described from its tensor on the device - types, ranges,
distinct values, value counts - and only the rows a picture draws are decoded and sent; a
stage-indexed relation is sent a stage at a time as the slider moves.

It uses only Python's standard library (`http.server`) and plain JavaScript with SVG and
canvas - no packages to install, no network. `tests/test_web.py` loads every tour program,
checks the inferred views, the queries, the HTTP API and the change notices.

**Tools for debugging, for any program** (`pdl/explain.py`, `pdl/web/static/debug.js`). After a
program's own views, every page has five tabs that need nothing from the program:
- *program map*: the predicates and which feed which (a rule's body to its head). Each
  predicate is drawn right of what it is made from, a recursion in one column. Negated edges
  are dashed, edges through an aggregate marked Σ, recursion teal. A derived predicate with
  no rows is red; click it for "why is it empty?".
- *rule profile*: each rule's body evaluated again over the model, with the tuples of its
  head it derives and how many only it derives. A rule that never fires, or adds nothing the
  others do not, is flagged, and its count is written beside its line in the source.
- *why · why not*: a query's answers, each with its proof.
  - **why:** the rule (its line, its bindings) that derives the tuple, and the tuples, facts,
    negations and tests it used, down to the facts.
  - **Rules used:** marked in the source, and listed under the toplevel's answer (any query
    asked on the page is explained, for models under 200,000 rows).
  - **why not:** no answer, or a tuple that is not derived (with _ for any value), gives each
    rule's funnel. Literal by literal in the source's order, it shows how many bindings get
    past and which ones each drops; a dropped binding asks the next question (why not the atom
    it needed, why the atom whose negation failed).
  - **Tables:** a row of any relation table is a question too.
- *changes*: after a Run, each relation's tuples gained and lost against the run before.
- *+ view*: a picture of any relation, chosen from the kinds above. It is written into the
  source as a `%! view` line, so the source still says what is shown.

The toplevel's singleton warnings (often a misspelt variable) are marked on their lines.

**How an explanation is computed.** Everything comes from the model the program already has.
To explain a tuple, a rule's body is evaluated again with the head's values bound: a program
of one rule over the model's relations, as the toplevel answers a query. A proof is
well-founded: a tuple on the way from the root is not used again, so a recursive relation gets
a derivation, not a loop. The search is bounded by a budget of rule evaluations and a cap on
nodes, and says when it was cut.
- **Aggregates:** a min or max shows the contributions that reach its value, a sum some of its
  contributions, and a body aggregate its value.
- **Lines:** rules carry their clause's line (`Rule.line`) through the parser's rewrites
  (disjunctions, auxiliary rules for aggregates, the table modes' rules, `by_arity`).
- **The toplevel:** the same explanations are `why(Goal)` and `why_not(Atom)`.

**Orders and algebra** (`examples/algebra`): Hasse diagrams, as the view `%! view hasse covers [level]
[label] [place]`, and Post's lattice in Datalog.
- **The lattice:** each clone is given by a base, and the rules compute each function's
  signature (Post's properties and its degrees of 0- and 1-separation). A clone is the set of
  all functions with its base's properties, so inclusion is signature comparison, and the clone
  some functions generate is the meet of their signatures.
- **Co-clones:** the co-clone some relations generate is Inv(Pol(Γ)), where Pol(Γ) is the
  largest clone whose base preserves Γ. Preservation is computed by packing the column inputs,
  or by counting for threshold functions of any arity.
- **Relational bases:** each of the 54 finite ones is checked (its Pol is the clone), and so are
  the signatures, against brute-force preservation in NumPy on all functions of arity ≤ 3.
- **Constructions:** a construction is inclusion plus justified collapses, closed into a
  preorder in Datalog and checked against identities its maps keep (height-1 ones for minion
  homomorphisms, all for clone homomorphisms).
  - *Minion homomorphisms:* four collapse rules reproduce Bodirsky and Vucaj's classification
    of two-element structures up to pp-constructability.
  - *Clone homomorphisms:* for these no classification is known, so only proved collapses are
    used (duality; affine and essentially unary clones onto their linear parts).
- **Congruences:** the tame-congruence-theory type of ({0,1}; C) comes from its polynomial
  clone, and the variety's Maltsev conditions (permutable, n-permutable, modular, distributive,
  Taylor, SD(∧)) from searches among the clone's ternary terms. The shortest Jónsson and
  Hagemann–Mitschke chains are found as shortest paths. Tests check each condition against the
  known Boolean facts, among them that x∧(y∨z) is CD without an NU term and that implication
  algebras are 3-permutable.
- **Complexity:** six classifications over Γ, written as conditions on Pol(Γ): SAT (refined
  Schaefer, Allender et al. 2009), #SAT, QBF, surjective SAT, and positive and symmetric
  abduction with a set of positive atoms to explain (Nordh–Zanuttini 2008, Table 3, the
  PosTerms row; with a single atom, bijunctive, affine and IHS-B⁻ would be easy for P-ABD and
  bijunctive and most IHS-B co-clones for SYM-ABD; a set makes them NP-hard). The rules check that every clone
  has exactly one class per problem, and that SAT's class is constant on every class of both
  constructions, as pp-interpretations and pp-constructions give reductions.
- **Post's drawing:** after the usual picture of the co-clone lattice, turned upside down. The
  self-dual clones are on one axis, and the right half is the dual image of the left half. The
  program states only the left half, as groups: a top, a row of middles and a bottom, e.g. the
  V diamond or the L fan; `dual/2` mirrors it. Clones on one axis make some covers pass through
  others (BF–L through R₂, M, M₂, D, ...), so the page bends exactly those. The bend is the least
  that clears every clone, and it goes on the side with fewer crossings.
- **Quotient drawings:** each quotient is drawn as its own Hasse diagram, its levels computed
  from the quotient order. Placing each class at its representative's spot in Post's drawing
  made the quotients look like a Hasse diagram when they weren't one.
- **The page:** a PLATO-style panel that animates the move from one construction to the next.

**The playground** (`examples/playground`) is a category for one's own programs. `+ new
program` makes `untitled-N.lp` there (the server writes new files only in a directory named
`playground`), and it opens on the program map.
- `01_start.lp` introduces the tools on a family tree.
- `02_debug_me.lp` is an exercise: a course planner with two wrong rules, under queries whose
  written answers are the right ones, so the page marks them ≠. The funnel of
  `can_take(ada, _)` drops `compilers` at `\+ missing(S, C)`, and the proof of
  `missing(ada, compilers)` shows the negation of the wrong atom (the toplevel's singleton
  warning on that line agrees). The proof of the wrong answer `needs(thesis, thesis)` shows
  `requires` with its arguments swapped.

`tests/test_explain.py` checks the proofs (well-founded, with their lines), the funnels,
profiles and graph, that the tools find both bugs, and the API.

### A game on Datalog rules: King's Siege

[`examples/games/siege/siege.lp`](../examples/games/README.md) is a real-time strategy game played in
the browser. You move chess pieces, each as in chess and each with a cool-down, to protect
your king from swarms that come in from the edges. The rules are Datalog: move generation
(sliders as recursion through empty squares), threats, the swarm's flow field to the king
((min, +), with costlier squares where your pieces threaten), conflict-free steps (a min
aggregate per square), swarms as connected components, where the computer attacks next (a
multi-source BFS from your pieces), and a hint. `siege.js` holds only the clock, the input
and the drawing. Its page is the program's first tab (`%! app siege.html`). Edit a rule
there, press ▶ Run, and the running game plays by the new rule.

Any page can use a program this way through `pdl.js`. The program is compiled once into a
session on the server, then each call replaces some facts, evaluates and returns the relations
asked for:

```js
const rules = await pdl.open("games/siege/siege.lp");
const a = await rules.run({ piece: [[0, "king", 7, 7]], enemy: [] }, ["move", "go"]);
```

A game tick (45 rules, three recursions) takes 12 ms on the CPU, or about 22 ms in the
browser including HTTP. (It takes 59 ms on MPS, where launch overhead dominates a board this
small, so `pdl web` keeps programs on the CPU unless they ask otherwise.)

### A simulation in Datalog: Fire

[`examples/games/fire/fire.lp`](../examples/games/README.md#fire-fluid-dynamics-heat-and-combustion-in-datalog)
is a lattice Boltzmann fluid with heat, buoyancy and combustion: density and velocity as sums
over each cell's nine populations, collision as one equilibrium formula, streaming and
bounce-back as one join with a `link` table, heat and smoke as two more lattices carried by the
flow, and fuel that burns where it is hot enough. That is about 30 rules, and mass is conserved
exactly. The page lays fuel, lights it, draws walls and smoke sources and sets the wind, and
draws the fields with embers carried along pdl's velocity field. Scenes include a campfire, a
chimney and a wind tunnel. Each request evaluates 2 steps, about 34 ms each on the CPU at 80 x 60.

The state never leaves the engine. The rules derive the next state from the state, and the
session's `carry` makes it the state for the next step:

```js
const a = await sim.run({ spark: [[40, 3, 1.0]] }, ["u", "amount"],
                        { carry: { f: "f1", g: "g1", fuel: "fuel1" }, steps: 2, once: ["spark"], columns: true });
```

`steps` evaluates several steps per request. `once` facts hold for the first step only. With
`columns`, answers come back as typed arrays (base64 on the wire) instead of a JSON value per
cell. In Python, it is `Engine.carry({"f": "f1"})`.

## C and C++ bindings, and a 3D demo

[`bindings/`](../bindings/README.md): `pdl.h` (C) and `pdl.hpp` (C++, header-only) let a C or
C++ program use pdl on its own data. A column is a pointer, an element type and a stride, so
a field of the program's array of structs is a column as it stands (`&Unit::cx` in C++); the
engine reads the columns in place, converts each in one vectorized step, and writes answers
back into the program's structs, converted to their field types - no conversion code, no
copies on the host. Index columns give a grid's cell coordinates without memory; `set`
replaces a relation's facts per frame. pdl runs in an embedded Python (PyTorch, MPS).

```cpp
pdl::program flow = pdl::program::file("flow.lp");
flow.set_columns("terrain", cells.size(), {pdl::grid_x(W), pdl::grid_y(W),
                 pdl::field(cells.data(), &Cell::kind), pdl::field(cells.data(), &Cell::level)});
flow.set_columns("goal", 1, {pdl::constant(gx), pdl::constant(gy)});
flow.get("dist", answers, &XYV::x, &XYV::y, &XYV::v);   // runs, then reads
```

[`examples/swarm3d`](../examples/swarm3d/README.md) is an interactive 3D demo on them (OpenGL +
GLUT): squads of units cross a procedural terrain, each squad to its own beacon, keep apart,
form flocks and flee wildfires you start. pdl computes the flow fields of all squads at once
and each unit's next step (only the steps come back), the neighbour pairs and flocks (a
spatial-hash join and connected components) and the wildfire forecast (stage-indexed
recursion, a stage per tick until the fire is out); the game walks, separates and draws.
A checkbox switches to hand-written C++ for the same algorithms (K binary-heap Dijkstras, a
bucket grid with union-find, a breadth-first search); both give the same answers
(`--check`). The map size (128-512 cells square), squads (8-256) and units (3k-30k) are
settings, and a table shows each algorithm's time in both engines:

| flow fields | squads | pdl (MPS) | C++ |
|---|---|---|---|
| 128² | 16 | 48 ms | 11 ms |
| 256² | 32 | 239 ms | 90 ms |
| 256² | 128 | 340 ms | 360 ms |
| 256² | 256 | 447 ms | 722 ms |
| 512² | 32 | 476 ms | 408 ms |
| 512² | 64 | 568 ms | 925 ms |
| 512² | 128 | 858 ms | 1,685 ms |

Plain C++ wins small maps and the light algorithms (neighbours and the fire take well under a
millisecond in C++, tens of milliseconds in pdl). pdl wins the flow fields from about 128
squads on a 256² map and between 32 and 64 on a 512² map: its K wavefronts advance side by side on the GPU,
so its cost grows with the number of wavefront steps, not with the squads.

### Multi-source flow fields: what the GPU-resident loop needed

The flow fields first ran 3-5x slower than the C++ (256² map, 256 squads: 2.3 s against
0.76 s). A trace of the GPU-resident loop showed batches rolled back on head overflows,
superseded rows merged into the body, and a hash probe per candidate. The changes are general
(any min aggregate over small integer groups; any program run repeatedly):

| change | effect (256², 256 squads, MPS) |
|---|---|
| **Heads sized for the whole batch**: a batch of k iterations gets room for k iterations' rows (and k shrinks to what the head budget holds), so batches are no longer rolled back on overflow | 2.3 → 1.6 s |
| **Dense best tables**: a min aggregate whose group columns hold integers below the facts' largest values gets a table with one word per group, indexed by the values (`v << 1 \| uncommitted`): an atomic min per candidate, and a compare-and-swap commits one winner per improvement. A value outside the index (a symbol, or larger than the facts') runs the stratum again with the hash map | with log-only: 1.6 → 0.39 s |
| **Log-only relations**: such a relation that its stratum reads only as a delta keeps no head hash set and no body; a checkpoint drops the rows before the delta (their values live on in the table; a snapshot of it serves rollbacks), and the results are the table's entries | (as above) |
| **Fewer launches**: the rule kernels of an iteration run as one launch (they are independent), and a log-only claim and its commit as another | 0.39 → 0.35 s |
| **Sorted results**: the loop's results are sorted, so an index on their leading columns needs no sort | each unit's step after a re-plan: 100 → 53 ms |
| **The run cache**: a run keeps the strata whose inputs did not change (on the device, with their keys and indexes), and a run after one that widened its keys starts at that width | the units' steps alone: 11 ms |

`tests/test_dense_best.py` checks these against the tensor path, also with tiny buffers
(rollbacks restore the table from its snapshot), with a group value beyond the index, and
with symbols in a group column.

## Tests and benchmarks

```bash
python -m pytest -q tests
```

```bash
python bench/bench.py --scale 1
```

The tests compare the engine against an independent naive evaluator (`pdl/reference.py`) on
hand-written programs (TC, same-generation, Andersen points-to, negation, triangles, mutual
recursion, cross products) and 60 random stratified programs, on CPU and MPS, including a
forced fallback path for keys that do not fit in 63 bits. On MPS three configurations are tested —
GPU-resident (`mps`), host loop with kernels (`mps-host`) and the plain tensor path (`mps-unfused`) —
plus GPU-resident runs with 16-entry buffers that force the overflow → rollback → grow path.
`tests/test_resident_general.py` covers equation solving, parameter tables, payload rows and
GPU-resident constrained strata (also under tiny buffers), and the knapsack and colouring
examples against their DP implementations.

The benchmark compares pdl on CPU vs. MPS (identical algorithm) against SWI-Prolog tabling and
Soufflé (compiled, 1 and 15 threads); results are written to `bench/results.md`. Needs
`brew install souffle libomp` for the Soufflé columns (`--no-souffle` / `--no-swi` to skip).

`bench/results_rerun.md` has every recorded pdl time measured again (2026-11-22) beside the
recorded one: 223 times, none slower beyond the run-to-run spread, after fixing the
regressions the first re-run found (listed there with their causes: hybrid placement copying
large relations, stage-indexed recursion splitting monotone recursions, compaction before
operators, the resident planner, head sizing, merged launches of constraint kernels).

## Phase 2: SWI-Prolog integration (`library(gpu)`)

GPU-evaluated Datalog predicates that ordinary Prolog code calls, backtracks into, and updates.

**Setup.** Homebrew's SWI-Prolog Janus module is linked against an Xcode Python 3.9 and cannot
load PyTorch, so SWI-Prolog is embedded the other way round, via the `janus-swi` package, in
the Python process that owns the GPU:

```bash
pip install janus-swi
```

```bash
python -m pdl.swi prolog/example.pl
```

The launcher opens the normal SWI-Prolog toplevel with `library(gpu)` on the library path.

**Programs are lists of sources.** `gpu_program(Name, Sources)` takes a list whose elements
are text files in pdl's syntax (the rules, and possibly the facts of an instance) and clause
lists. A clause list is sent to the engine as structured rules, so nothing is parsed. All
sources together form one program, so an instance can be a file or a list the program builds:

```prolog
:- use_module(library(gpu)).

?- gpu_program(tc, ['tc.lp', 'graph.lp']).                 % two text files
?- gpu_program(tc, ['tc.lp', [edge(a, b), edge(b, c)]]).    % rules from a file, instance as a list
?- gpu_program(tc, [[ (path(X, Y) :- edge(X, Y)),           % rules as a clause list
                      (path(X, Z) :- path(X, Y), edge(Y, Z)) ], 'graph.lp']).
?- path(a, X).                                             % X = b ; X = c
```

* **Each derived predicate** becomes an ordinary Prolog predicate in the calling module.
* **Relative file names** are found next to the file that defines the calling module (or
  the file being loaded); the extensions `.lp`, `.pdl`, `.dl` may be left out.
* **Facts can also be added later:** `gpu_load/2,3` in bulk, `gpu_assert/2`,
  `gpu_retract/2`. The next call brings the program up to date, incrementally for inserts.
* **Clause lists:**
  * atoms, `\+`, comparisons `< > =< >= = == \= \== =:= =\=`;
  * `is` with `+ - * // div mod min max`;
  * `aggregate_all(count | sum(E) | max(E) | min(E), Goal, R)` (a body aggregate);
  * disjunction (split into rules);
  * constants: atoms, strings and non-negative numbers;
  * aggregated heads: an argument `min(V)`, `max(V)` or `sum(V)`, or equivalently a table
    directive in the list, `(:- table dist(_, _, min))`.
* **Text files** may use all of pdl's language: constrained and weighted atoms, sets,
  `#domain`, `#show`, `#const`.
* **Checking:** `tests/test_gpu_sources.py` compares eight clause-list programs with SWI's own
  moded tabling of the same clauses, and mixes files, inline text and lists.
* **Examples:** [`exams.pl`](../examples/prolog/exams/exams.pl) (rules in [`exams.lp`](../examples/prolog/exams/exams.lp),
  the instance as a list), [`route.pl`](../examples/prolog/route/route.pl) (a rules file, the data
  loaded in bulk), [`knapsack.pl`](../examples/prolog/knapsack/knapsack.pl) (rules and instance as
  lists), and [`maltsev.pl`](../examples/prolog/maltsev/maltsev.pl) (a clause list built as terms).

| predicate | meaning |
|---|---|
| `gpu_program(+Name, +Sources[, +Options])` | a program from text files, clause lists and `text(T)`; options `device(D)`, `demand(true)`, `domain(D)`, `fd_size(N)`, `fd_limit(N)`, `clp_bound(K)`, `max_iterations(N)`, `const(Name = Value)` |
| `gpu_rules(+Clauses, -Rules)`, `gpu_datalog(+Clauses, -Text)` | the structured form sent to the engine; the same in pdl's syntax, for inspection |
| `gpu_load(+Name, +Pred/Arity)` / `gpu_load(+Name, +P/N, +Tuples)` | bulk-load base facts from the Prolog database / a list |
| `gpu_assert/2`, `gpu_retract/2`, `gpu_clear/2` | change base facts; the next call brings the program up to date (incrementally for inserts) |
| `gpu_count(+Name, +Goal, -N)` | number of answers without enumerating them |
| `gpu_evaluate/1`, `gpu_stats/2` | force evaluation; statistics (`mode`: `full`/`incremental`, `recomputed`, `evaluations`, `updates`, sizes, times) |
| `gpu_consult(+Name, +File[, +Options])` | `gpu_program(Name, [File], Options)` |

**The whole language from Prolog.** A program given as text or a file may use everything
the command line accepts.

* **Constrained predicates:** the constrained arguments get **CLP(FD) constraints**, not
  enumerated answers. Difference bounds and octagons post `scalar_product/4` per bound, and
  finite domains post `tuples_in/2`. So `at(busy, T, R), T #= 6` answers `R in 2..5`.
* **Weighted predicates** enumerate (key, assignment, value).
* **Translated clauses** additionally accept `aggregate_all(count | sum(E) | max(E) | min(E),
  Goal, R)`, which becomes a body aggregate (an empty group fails, the semiring's zero), as
  well as `//`, `div`, `mod` and propositional atoms.
* **Compound terms and lists** are values, as in Prolog. A ground term is interned like a
  string, and an equation `V = f(A, B)` builds it, takes it apart or compares. As in Prolog,
  `+ - *` build terms except under `is/2` and arithmetic comparisons, so `p(a-b)` holds a term.
  Building ever larger terms has no finite model: such programs stop after 10,000 iterations
  with an error, unless demand bounds them (below). The option `max_iterations(N)` changes
  the limit: bottom-up evaluation takes one iteration per step of the longest derivation
  (`hanoi(11, ...)` with its list of 2,047 moves needs about 8,000).
* **Type tests** `integer/1`, `atom/1`, `atomic/1`, `compound/1`, `number/1`, `float/1` (and
  their negations) are comparisons on an id's type: its tag bits, plus one table lookup for a
  compound. So van Roy's `deriv` runs unchanged.
* **Joins through terms:** in `p(_, [Y|L]), q(X, L)`, `p` joins through a view of its relation
  that has `Y` and `L` as columns, kept up to date like an index. The join keys on `L` instead
  of building `[Y|L]` from bound values and looking it up (which interned terms needed nowhere
  else) or joining `p` unconnected. Relations too wide for the shared key width (several term
  columns) keep keys and indexes under their own per-column widths, dictionary-coding the widest
  columns when even exact widths exceed 63 bits.
* **Constrained arguments in clause lists** follow `;` as in text files: `word([C|W] ; N)`,
  or `n((;), X)` with no ground argument. Constraints on them use clpfd's operators
  (`#= #\= #< #> #=< #>=`), for example `N #= M + 1`. A constrained variable never occurs
  inside a term (two sorts, checked by the parser).

See [`examples/prolog/constraints/constraints.pl`](../examples/prolog/constraints/constraints.pl).

**Demand-driven evaluation and `gpu_batch/1`.** With the option `demand(true)`, derived
predicates are answered on demand rather than from the complete model.

* **Magic sets** (`pdl/magic.py`): a call's bound arguments become a seed fact of the
  program transformed for that call pattern, so the GPU derives only what the call needs.
  Each pattern has one engine, and new calls add seeds that are applied incrementally.
* **Through terms:** bindings pass through term equations. So `len([_|T], N) :- len(T, M),
  N is M + 1`, which has no finite model, is finite when called with its first argument bound.
  A call that binds too little (`len(L, N)` with `L` free) is reported, not evaluated forever.
* **Calls that bind nothing** get a nullary magic predicate: the predicate is computed whole,
  but the bindings its rules pass to their subgoals still flow. So the MU puzzle written with
  `app/3`, `str(S, N) :- str(S0, N0), app(X, [i], S0), app(S0, [u], S), ...`, works when
  `str/2` is called with both arguments free, although `app/3` is safe only on demand.
* **Constraint magic** (Mumick et al. 1990; Srivastava & Ramakrishnan 1993): a call of a
  constrained predicate also passes the bounds of its constrained arguments' clpfd domains,
  and these are pushed into the recursion.
  * Magic predicates of constrained predicates are themselves constrained. A call is a
    stored generalized tuple: subsumed by earlier calls, and widened.
  * The magic rule of a body atom carries every constraint of the rule it can evaluate,
    wherever the rule writes it.
  * So `N #=< 3, word(W, N)` derives exactly the words of length at most 3, where `word(W, N)`
    alone has infinitely many answers.
  * The constraint must be present at the call. Answers are the tuples consistent with the
    call's constraint, in complete mode too.
* **What stays complete:** predicates under negation, and weighted predicates and constrained
  ones with aggregated heads, are evaluated in full (with what they depend on), which keeps
  the program stratified. Demand selects
  groups of aggregated predicates and never binds the aggregated value.
* **Batching:** `gpu_batch(Goal)` returns the solutions of `Goal`, as `findall/3` + `member/2`
  would.
  * Each branch runs until it calls a demand-mode predicate, and is then suspended with its
    delimited continuation (`reset/3`, `shift/1`).
  * All pending calls go to the GPU as one round, and every branch resumes with its answers.
  * A search whose branches each make k GPU calls one after another takes k rounds, however
    many branches it has. Only the order of solutions changes, which requires a pure `Goal`.

```prolog
:- gpu_program(g, text("path(X, Y) :- e(X, Y).  path(X, Z) :- path(X, Y), e(Y, Z)."), [demand(true)]).
?- gpu_batch((member(V, [1, 10, 20]), path(V, W))).      % one GPU round for the three calls

:- gpu_program(w, [[ letter(a), letter(b),
                     (word([] ; N) :- N #= 0),
                     (word([C|W] ; N) :- word(W ; M), letter(C), N #= M + 1) ]],
               [demand(true), clp_bound(8)]).
?- N #=< 3, word(W, N).                                    % 15 answers, N their lengths
?- word([a, b, a], N).                                     % N = 3
```

`clp_bound(K)` sets the widening constant. By default it is the largest constant of the
program, the data and the calls, so above, `word([a,b,a], N)` would otherwise answer the
widened `N #>= 1`.

Point queries from Prolog ([`bench/results_demand.md`](../bench/results_demand.md), ms):

| workload | complete model | one demand call at a time | `gpu_batch` | SWI tabling |
|---|---|---|---|---|
| `path(V, _)`, 20,000-node sparse graph, 50 queries | 264 | 579 | 31 | **11** |
| ... 500 queries | 292 | 6,979 | 228 | **93** |
| count of `sg(V, _)`, binary tree of depth 12, 200 queries | 98 | – | **28** | 98 |
| ... depth 15, 500 queries | out of GPU memory | – | **235** | 2,133 |
| ... depth 17, 500 queries | out of GPU memory | – | **1,065** | out of table space |

* **Batching is what makes demand pay.** One round costs ~10–30 ms of fixed overhead, so 500
  separate calls take 7 s but one batch takes 0.23 s.
* **Tabling wins when each query touches little.** For sparse reachability, SWI's tabling
  does exactly the needed work in C, for 2–100 ms in total.
* **The GPU wins when derivations are heavy and answers are small.** Counting same-generation
  pairs is 3.5–9× faster than tabling. At depth 17 it is the only method that finishes:
  the complete model has ~6·10^9 pairs, and tabling runs out of table space.
* **Many answers are the weak spot.** `gpu_batch/1` hands every answer to Prolog as a list,
  and millions of answers exceed Prolog's stack. Aggregate on the GPU side, or count with
  `gpu_count/3`.

**Applications: Prolog search over PLATO Datalog.** There are two patterns, each with a tested
example.

* **The GPU builds, Prolog searches:** [`examples/prolog/maltsev/maltsev.pl`](../examples/prolog/maltsev/maltsev.pl)
  decides strong Maltsev conditions. The question is whether a structure has polymorphisms
  satisfying given height-1 identities (minority, majority, Maltsev, Siggers, ternary WNU,
  Jónsson terms), and is answered by `has_polymorphism(siggers, D, Relations, Witness)`.
  * Prolog writes the Datalog program for the arities at hand.
  * The GPU builds Jeavons' indicator CSP: the identities as classes of operation entries (a
    `min` aggregate in recursion), and every choice of n rows of each relation joined into
    deduplicated constraint scopes.
  * CLP(FD) searches, with `tuples_in/2` and labelling, and returns the operation tables or
    fails.
  * Checks: `tests/test_maltsev.py` compares 36 random structures with clingo and verifies
    every witness.
  * Speed (`bench/results_maltsev.md`): the GPU part takes at most 0.7 s, even for 810,000
    row combinations. Where clingo's grounding of those combinations dominates (ternary WNU,
    majority), the hybrid is 16× (WNU) and 29× (majority) faster on the largest instances. Where search dominates (Siggers), clingo's
    conflict-driven search is 2–4× faster than CLP(FD).
**`library(fastfd)`: a fast, clpfd-compatible solver** ([`fastfd/`](../fastfd), build with
`make -C fastfd`). The search half of these examples was SWI-Prolog's `library(clpfd)`,
which is slow on large instances. `fastfd` is a drop-in replacement: the same predicates
and the same answers, with propagation and search in C.

* **Interface (clpfd's):** `in/2`, `ins/2`, `#=` `#\=` `#<` `#>` `#=<` `#>=` over
  expressions with `+ - * // div mod rem min max abs ^`; reification (`#<==>`, `#==>`,
  `#<==`, `#\/`, `#/\`, `#\`, with `in/2` inside); `sum/3`, `scalar_product/4`,
  `all_different/1`, `all_distinct/1`, `tuples_in/2`, `element/3`,
  `global_cardinality/2,3`, `circuit/1`, `cumulative/1,2`, `serialized/2`, `disjoint2/1`,
  `automaton/3,8`, `lex_chain/1`, `chain/2`, `zcompare/3`, `transpose/2`; `label/1`,
  `labeling/2` with every clpfd option (`leftmost ff ffc min max`, `up down`,
  `step enum bisect`, `min(Expr) max(Expr)`) plus `dom_wdeg`; `indomain/1`, `fd_var/1`,
  `fd_dom/2`, `fd_inf/2`, `fd_sup/2`, `fd_size/2`, `fd_degree/2`; residual goals at the
  toplevel and in `copy_term/3`.
* **An incremental store in C.** Constraints propagate when posted and when their
  variables are bound, as with clpfd (`X #= Y + 2, Y = 3` binds `X`). Prolog keeps the
  number of store levels its branch has made in a backtrackable global variable; every
  call pops the store back to that depth first, so the C trail follows Prolog's
  backtracking. Labeling runs entirely in C and returns one solution per redo.
* **Propagators:** linear constraints (bounds; domain consistent when binary), functional
  constraints (domain consistent on small domains, bounds otherwise; partial functions get
  clpfd's semantics inside reification), reified comparisons and memberships,
  `all_distinct` (Régin's matching-based algorithm), `all_different` (forward checking),
  compact tables with support bitsets shared per relation, `element`, `global_cardinality`,
  `circuit` (no subtours), `cumulative` (time tables plus edge finding for tasks that
  cannot overlap). Variables have bitset domains up to 2^16 values wide, else bounds with a
  list of holes; infinite bounds stay infinite through arithmetic.
* **Differences from clpfd:** integers are 64-bit, below 2^60 in magnitude; propagation is
  often stronger, so `ff`/`ffc` labelings may meet solutions in another order (the set is
  the same, and `leftmost` orders agree); a constrained variable copied by `findall/3` or
  `copy_term/2` loses its constraints and raises an error if it is constrained later; no
  bitwise operations or fd_set API.
* **Checking** (`tests/test_fastfd.py`):
  * the 118 programs of [`tests/fastfd_compat/programs.pl`](../tests/fastfd_compat/programs.pl)
    (the clpfd documentation's examples and classic puzzles, every global constraint,
    reification, every labeling option, error cases) give exactly clpfd's answers;
  * random models are checked against a brute-force oracle with clpfd's semantics
    ([`tests/fastfd_random.py`](../tests/fastfd_random.py)), not against clpfd: over 50,000
    random models agree. The random tests also found two clpfd 10.0.2 bugs, both
    returning non-solutions: `tuples_in/2` with a repeated variable, and `tuples_in/2`
    combined with `all_distinct/1` (`test_clpfd_bugs`).
* **Speed** ([`bench/fastfd/results.md`](../bench/fastfd/results.md), seconds), against clpfd
  and Google OR-tools' CP-SAT 9.15 (an award-winning lazy-clause-generation solver), with
  the same formulations; CP-SAT with one worker (wall time, including building the model):

  | problem | clpfd | fastfd | CP-SAT |
  |---|---|---|---|
  | 13 queens, all 73,712 solutions | 26.9 | **0.99** | 100.8 |
  | 100 queens, first solution | 0.066 | **0.027** | 2.76 |
  | sudoku "platinum blonde" | 0.021 | **0.001** | 0.006 |
  | magic square 5×5 | 0.112 | **0.002** | 0.046 |
  | Golomb ruler, 8 marks, optimal | 1.21 | **0.027** | 0.032 |
  | Langford pairs n = 8, all | 0.495 | **0.009** | 0.040 |
  | job shop ft06, optimal makespan 55 | > 120 | **0.002** | 0.003 |
  | 0/1 knapsack, 30 items, optimal | 99.1 | 1.33 | **0.001** |

  * **Against clpfd:** fastfd is 2–75× faster on every problem. The least gain is where
    posting dominates (100 queens), at about 0.6 µs per binary constraint.
  * **Against CP-SAT:** fastfd is faster on 14 of the 15 problems, even against all 15 of
    CP-SAT's workers: 4–100× on the satisfaction and enumeration problems, 1.2–1.7× on the
    optimisation problems (Golomb, ft06). On millisecond problems part of the gap is
    CP-SAT's fixed cost per solve, and its enumeration pays a Python callback per solution.
    The exception is the knapsack, where CP-SAT's linear relaxation proves the optimum at
    once and fastfd's propagation must search: a gap only an LP bound closes.

The Maltsev solver uses `fastfd` by default (`set_mc_solver(clpfd, [ff])` switches back):

| condition, structure | GPU build | `fastfd` search | `clpfd` search | clingo |
|---|---|---|---|---|
| Siggers, x ≤ y on 7 elements (exists) | 0.34 | **1.06** | 36.7 | 14.5 |
| Siggers, random binary, 6 elements, 30 tuples (none) | 0.42 | **1.10** | 24.0 | 5.8 |
| ternary WNU, random, 5 elements, 60 tuples (none) | 0.10 | **0.10** | 4.4 | 71.5 |

With `fastfd`, the hybrid is 3–350× faster than clingo on every instance of
[`bench/results_maltsev.md`](../bench/results_maltsev.md) where clingo needs more than 0.3 s. On
the tiny ones, both finish in well under 0.1 s.

**Against CP-SAT** ([`bench/results_maltsev_cpsat.md`](../bench/results_maltsev_cpsat.md), wall
seconds, build + search). Three ways to answer the same question: the GPU pipeline above;
OR-tools' CP-SAT on the indicator CSP written directly in Python; and a combination, CP-SAT
searching the instance the GPU built:

| condition, structure | GPU + fastfd | CP-SAT | GPU + CP-SAT | clingo |
|---|---|---|---|---|
| Siggers, x ≤ y on 7 elements (exists) | **1.50** | 1.99 + 13.6 | 1.61 + 11.9 | 14.5 |
| Siggers, random binary, 6 elements, 30 tuples (none) | **1.51** | 2.73 + 3.87 | 2.09 + 2.89 | 5.8 |
| ternary WNU, random, 5 elements, 60 tuples (none) | **0.15** | 1.26 + 0.12 | 0.81 + 0.07 | 71.5 |
| majority, random ternary, 5 elements, 60 tuples (none) | **0.19** | 1.28 + 0.11 | 1.22 + 0.09 | 9.6 |

* **GPU + fastfd is the fastest on every instance that takes more than 0.1 s:** 1.5–9×
  ahead of both CP-SAT configurations, and 3–9× on the four largest. All the answers agree.
* **Where search dominates (Siggers),** fastfd's search is about 10× faster than CP-SAT's
  on the same GPU-built instance (1.1 s against 11.9 s). CP-SAT's 15 workers don't help
  here: its time goes into presolving hundreds of thousands of table constraints.
* **Where building the instance dominates (ternary WNU, majority),** CP-SAT itself takes
  only 0.1 s. Its cost is constructing |R|^3 = 216,000 row combinations in Python, 1.3 s.
* **The combination helps CP-SAT only a little.** The GPU deduplicates the scopes and merges
  the identified entries, which saves CP-SAT 6–36% of building and solving. Most of what
  remains is CP-SAT's model construction: one Python call per table constraint.
* **On tiny instances** (under 0.1 s) all three are about equal.

**0/1 knapsack** ([`bench/results_knapsack.md`](../bench/results_knapsack.md),
[`bench/results_knapsack_conflicts.md`](../bench/results_knapsack_conflicts.md), wall seconds):

* **As a PLATO Datalog program** ([`examples/lp/knapsack/knapsack.lp`](../examples/lp/knapsack/knapsack.lp)):
  knapsack is a dynamic program in the (max, +) semiring, three rules. The GPU derives
  every reachable (item, weight) state in one recursive weighted stratum:

  | instance | DP states | PLATO Datalog | fastfd | CP-SAT |
  |---|---|---|---|---|
  | uncorrelated, 100 items | 50,601 | **0.04** | > 120 | **0.00** |
  | uncorrelated, 1,000 items | 5,006,001 | 0.29 | — | **0.01** |
  | strongly correlated, 30 items | 229,927 | 0.05 | 43.6 | **0.00** |
  | strongly correlated, 200 items | 11,036,106 | 0.79 | > 120 | **0.03** |

  The GPU program solves every instance, 10× faster than the same engine on the CPU at 5
  million states. It is 1,000× ahead of fastfd's branch and bound, which has no relaxation
  to prune with. But CP-SAT is fastest everywhere. Its linear relaxation and knapsack
  cuts make even Pisinger's strongly correlated instances, designed against relaxation
  bounds, take milliseconds. The dynamic program's pseudo-polynomial table cannot compete
  with that.
* **Combined, with side constraints** ([`examples/prolog/knapsack/knapsack.pl`](../examples/prolog/knapsack/knapsack.pl)).
  Conflicts (pairs of items not both taken) break the dynamic program but not its use as
  a bound. The GPU computes `bound(I, C)`, the best value of items I..n within capacity C
  without the conflicts. fastfd's branch and bound then requires
  `P_I + bound(I, R_I) #>= Value` at every item, through `element/3`. Correct on all
  tests, but not fast:

  | instance (n/2 conflicts) | GPU bound + fastfd | fastfd alone | CP-SAT |
  |---|---|---|---|
  | uncorrelated, 30 items | 0.35 | 0.03 | **0.00** |
  | uncorrelated, 60 items | 94.5 | > 120 | **0.01** |
  | strongly correlated, 30 items | 7.2 | 1.9 | **0.00** |
  | strongly correlated, 50 items | > 120 | > 120 | **0.02** |

  The relaxation without conflicts is weak when half the items conflict, and evaluating
  `element/3` over capacity-sized tables costs more than the pruning saves. **For
  knapsack-like optimisation, an LP-based solver is the right tool.** The GPU's strength
  is deriving large tables (all states, all pairs, all scopes), as in the Maltsev
  instances, not proving optimality with bounds.

* **Prolog searches, the GPU answers on demand:** [`examples/prolog/route/route.pl`](../examples/prolog/route/route.pl)
  finds the cheapest order to visit sites on a large road grid. The (min, +) distances from
  the sites come from one `gpu_batch/1` round with magic sets, and Prolog enumerates the
  orders. It is checked against Dijkstra (`tests/test_paradigm.py`).

**Semantics.** A derived predicate behaves like a completely evaluated tabled predicate:

* answers are a set (no duplicates; order unspecified);
* every call enumerates the snapshot current at call time — ISO's *logical update view*: an
  open call does not see `gpu_assert`/`gpu_retract` made while it is being enumerated;
* changes are applied lazily, by the next call. The program keeps its engine: facts added
  since the last evaluation (`gpu_assert`, `gpu_load`) are propagated with `Engine.update()`;
  a `gpu_retract` or `gpu_clear` makes the next evaluation start from scratch;
* answers are mirrored to a CPU-side table; each pattern of bound arguments gets a lazily built
  sorted index, so point queries and membership tests never touch the GPU. After an incremental
  update the new snapshot reuses the previous tables and indexes and merges only the new
  answers into them (an O(n) copy instead of an O(n log n) sort per index). Snapshots are
  frozen (they hold the relation's immutable runs), so an open call keeps its view even when
  another call evaluates an update meanwhile;
* arguments are non-negative integers and atoms. Integers compare numerically; atoms compare by
  interning order (Prolog's `<` would raise a type error). A compound or negative argument fails.

**Tests.** `tests/test_swi.py` checks every derived predicate against SWI-Prolog's own tabled
evaluation of the same rules: random graphs (transitive closure, negation, comparisons) and
points-to with atom constants, under all call patterns, plus the logical update view (also
with an update evaluated while a call is open), retraction of asserted and bulk-loaded facts,
that queries do not trigger re-evaluation, interleaved `gpu_assert`/`gpu_load` sequences that
must stay incremental (and recompute the negation stratum exactly when its input grew), the
fallback for constants beyond the key width, and inherited snapshot indexes against freshly
built ones for every bound/free pattern. `tests/test_engine.py` checks `Engine.update()`
against the reference evaluator on the program suite and random programs.

**Measurements** (`bench/bench_swi.py`; timed inside Prolog; same machine as above):

| workload | operation | library(gpu) | SWI-Prolog tabling |
|---|---|---|---|
| TC random graph (2.6M answers) | bulk load 4k facts from Prolog DB | 1 ms | – |
|  | full evaluation | 39 ms (run 39 ms) | 1020 ms |
|  | build CPU index for path(+,-) and path(-,+) (once per evaluation) | 119 ms | – |
|  | point query path(+,-), first answer | 15.1 µs | 204.4 µs (new table per call) |
|  | point query path(+,-), all ≈1046 answers | 210 µs | 34 µs |
|  | membership path(+,+) | 9.3 µs | 26.8 µs |
|  | enumerate all answers into Prolog | 712 ms | 85 ms |
|  | count all answers (gpu_count/3) | 0 ms | – |
|  | assert 1 new edge, then path(0,_) — incremental | 13.3 ms (engine update 3.0 ms; median 1 new answers; incremental) | 0.5 ms re-tabling path(0,_) only; 1047 ms for all of path |
|  | assert 1 edge to a new node, then path(0,_) — incremental | 17.5 ms (engine update 3.4 ms; median 2 new answers; incremental) | – |
|  | gpu_load 100 new edges, then path(0,_) — incremental | 76.3 ms (engine update 39.8 ms; median 145,024 new answers; incremental) | – |
|  | any retract, then path(0,_) — full re-evaluation | 57.2 ms (engine update 42.6 ms; median 0 new answers; full) | – |
| Points-to (3.8M answers) | bulk load 1.0M facts from Prolog DB (consult: 4.3 s) | 531 ms | – |
|  | full evaluation | 535 ms (run 507 ms) | > 120 s (did not finish) |
|  | point query pts(+,-), first answer | 8.0 µs | – |
|  | point query pts(+,-), all answers | 8 µs | – |
|  | enumerate all answers into Prolog | 999 ms | – |
|  | assert 1 assign/2 fact, then pts(0,_) — incremental | 40.2 ms (engine update 31.3 ms; median 22 new answers; incremental) | – |

* **Evaluation** is 25× faster than SWI tabling on transitive closure, and points-to — which
  tabling does not finish in 120 s — evaluates in under half a second.
* **Point queries** are fast once the CPU index for that call pattern exists (~60 ms to build
  per pattern per evaluation): 16–18 µs for a first answer, ~10 µs for a membership test.
  Tabling pays ~200 µs per new call variant, because each one gets its own table.
* **Enumerating many answers is the weak spot**: ~0.25 µs per answer, versus ~0.03 µs from an
  SWI answer table. The cost is Janus's per-answer conversion of Python values into Prolog
  terms. Transferring chunks of rows as Prolog lists made no difference, so `gpu_count/3`
  exists for counting, and bulk consumers should aggregate on the GPU side.
* **Updates are incremental.** One new edge, then a query: 13–18 ms in total, of which the
  engine update is ~3 ms and the rest is refreshing the CPU snapshot (both indexes merged).
  That is 4× faster than re-evaluating from scratch (57 ms) and 80× faster than SWI re-tabling
  all of `path` (~1 s). On points-to, one new `assign/2` fact costs 40 ms instead of a 0.5 s
  re-evaluation. The gain shrinks as the change grows: 100 new edges that add 145k answers
  take 76 ms, more than a full re-evaluation, because updates use the host loop rather than the
  GPU-resident one and every existing index is merged eagerly.
* **Demand matters for point queries after an update.** SWI re-tables just `path(0,_)` in
  0.5 ms — tabling evaluates only what the call needs. library(gpu) always brings the whole
  program up to date (unless it uses the demand mode below: magic sets).

## Results on the published GPU-Datalog workloads

The workloads of the GPUlog/GDlog paper (*Optimizing Datalog for the GPU*, ASPLOS'25): REACH
(transitive closure, linear rule), Same Generation (SG) and context-sensitive points-to analysis
(CSPA, the exact rules of `harp-lab/gdlog/test/souffle/cspa.dl`).

**Data provenance.** `harp-lab/gdlog` keeps its data in Git LFS, which GitHub has disabled for
that repository. The graphs come from `github.com/harp-lab/mnmgDatalog` (`data/*.bin`: int32
edge pairs named by edge count; every graph's node and edge counts were checked against the
published statistics). The CSPA inputs come from the FlowLog benchmark on Hugging Face
(`NemoYuu/flowlog_benchmark`). Their file sizes are byte-identical to the LFS-recorded sizes in
`harp-lab/gdlog`, and our result sizes match the paper's (e.g. SG fe_sphere 205M, SG
loc-Brightkite 92.3M, REACH fe_body 156M, REACH SF.cedge 80M). Files are verified against
their published SHA-256 / git blob hashes and stored in `~/pdl-datasets` (or `$PDL_DATASETS`).

```bash
python bench/bench_real.py      # results: bench/results_real.{md,jsonl}
```

Each run is a separate process with a 600 s timeout and a 14 GB resident-memory watchdog; OOM
means the run exceeded this 24 GB machine (for Soufflé: the watchdog; for pdl: the engine's
memory budget or the Metal allocator limit of 17.8 GB).

**This machine** (M5 Pro, 24 GB, Soufflé on 15 threads) next to **the paper** (GPUlog on an
H100 80 GB, Soufflé on a 32-core EPYC 7543P). Seconds; "pdl" is the faster of our two
loops (GPU-resident / host loop).

| workload | result tuples | pdl | Soufflé 15T | **speedup here** | GPUlog H100 | Soufflé 32c | speedup in paper |
|---|---|---|---|---|---|---|---|
| REACH fe_body | 156M | 2.87 | 18.18 | **6.3×** | 3.76 | 23.40 | 6.2× |
| REACH SF.cedge | 80M | 1.06 | 8.13 | **7.7×** | 1.63 | 33.27 | 20.4× |
| REACH fe_sphere | 79M | 1.11 | 12.22 | **11.0×** | – | – | – |
| REACH loc-Brightkite | 138M | 2.30 | 15.82 | **6.9×** | – | – | – |
| REACH CA-HepTh | 75M | 2.68 | 10.64 | **4.0×** | – | – | – |
| REACH com-dblp, fe_ocean, vsp_finan, Gnutella31 | 0.9–1.9B | OOM | OOM | – | 5.6–23.4 | 97–292 | 6–17× |
| SG fe_sphere | 206M | 4.58 | 31.34 | **6.8×** | 2.36 | 48.12 | 20.4× |
| SG loc-Brightkite | 92M | 11.56 | 50.31 | **4.4×** | 3.42 | 48.18 | 14.1× |
| SG CA-HepTh | 75M | 11.04 | 20.39 | **1.8×** | 2.79 | 20.12 | 7.2× |
| SG ego-Facebook | 15M | 6.34 | 21.17 | **3.3×** | 1.23 | 17.01 | 13.8× |
| SG fe_ocean | 66M | 1.06 | 9.81 | **9.3×** | – | – | – |
| SG fe_body | 408M | 43.62 | 53.19 | **1.2×** | 5.05 | 74.26 | 14.7× |
| SG SF.cedge | 382M | 8.68 | 37.66 | **4.3×** | 5.54 | 68.88 | 12.4× |
| SG Gnutella31 / usroads | ≈ 3.7B / 2.6B (estimated) | OOM | OOM | – | – | – | – |
| CSPA linux | VF 5.5M, VA 31M, MA 14M | 0.90 | 5.01 | **5.6×** | 0.39 | 13.44 | 34.5× |
| CSPA postgresql | VF 3.7M, VA 224M, MA 89M | 7.83 | 26.61 | **3.4×** | 1.27 | 57.82 | 44.9× |
| CSPA httpd | VA ≈ 234M | OOM | 22.54 | – | 1.33 | 49.48 | 37.2× |

Full per-engine table: `bench/results_real.md`.

**What this says.**

* **Where it fits in memory, the laptop GPU beats 15-thread Soufflé by 2–11×.** On REACH it
  roughly matches GPUlog on an H100 in absolute time: fe_body 2.87 s vs 3.76 s, SF.cedge 1.06 s
  vs 1.63 s. On the join-heavy SG and CSPA workloads it is 2–5× slower than the H100.
* **Part of the relative gap to the paper is the baseline:** Soufflé on 15 M5 Pro cores is
  mostly faster than the paper's 32-core EPYC numbers. It ranges from 0.8× (SG ego-Facebook)
  to 4.1× (REACH SF.cedge), e.g. CSPA linux 5.0 s vs 13.4 s, so the same absolute GPU time gives
  a smaller speedup here. On the join-heavy workloads the GPU side is also genuinely slower.
* **Memory is the binding constraint.** With compact storage and merges inside iterations,
  results up to ~4·10⁸ tuples now complete (SG fe_body, SG SF.cedge, CSPA postgresql). The
  REACH instances of 0.9–1.9·10⁹ tuples and SG on Gnutella31 / usroads (2.6–3.7·10⁹, estimated)
  exceed this machine for every engine; see *Feasibility on a 24 GB machine* below.
* **Two fixes came out of this benchmark:**
  * *Bounded candidate buffers*: iterations whose derivations exceed the buffer are split into
    pieces, each committed before the next, so later pieces filter duplicates of earlier ones.
    This made SG CA-HepTh, ego-Facebook, loc-Brightkite and REACH loc-Brightkite run (SG's first
    rule derives 2.4·10⁹ candidates in one iteration for 7.5·10⁷ distinct tuples).
  * *Deterministic release of GPU memory* after `run()`: a reference cycle kept every finished
    run's hash tables alive, so a second run failed.
* **Neither loop wins everywhere.** The host-driven loop, with sorted runs, sort-based dedup and
  bandwidth-friendly scans (essentially GPUlog's design), wins most large wide-iteration
  workloads (CSPA linux 0.90 s vs 4.98 s). The GPU-resident loop wins the many-small-iterations
  regime and, with compact storage, REACH CA-HepTh (2.89 s vs 5.45 s) and SG CA-HepTh (where the
  host loop runs out of memory).

### Compact storage for the GPU-resident loop (head/body)

The GPU-resident loop first kept every tuple in hash structures (~35 bytes per tuple). It now
splits each relation like SRDatalog does:

* **Body:** sorted packed keys, 8 bytes per tuple per column ordering (the primary ordering
  serves membership and prefix lookups; a join on other columns adds one ordering), plus
  HISA-style range tables with one 16-byte (start, count, tag) slot per *distinct* key prefix.
  Membership = range of the first column + binary search inside it.
* **Head:** tuples since the last merge, in the lock-free hash structures. Merges (sort + a
  merge-path kernel that allocates only its output) happen at checkpoints, only when the head
  is large relative to the body, so a body is rewritten O(log n) times. Rollbacks only reset
  the head.
* **Merges inside an iteration.** An iteration whose output exceeds the head budget runs as
  *synchronous pieces*: the host syncs after each slice of the delta and merges the head into
  the body when it fills. Each merge keeps the current delta *and* every tuple committed in
  this iteration as scan-only copies at the start of the head log, so the next delta stays
  complete and later pieces' slices stay aligned. A piece that overflows is redone after
  merging or growing (earlier pieces' results are already in the body; re-deriving only
  produces duplicates). During the initial pass a full scan over a relation of the current
  stratum would see its body shift, so mid-iteration merges are disabled in exactly that case.

Lessons from tuning it:

* **Probe length matters more on a GPU than on a CPU.** A SIMD group waits for its *longest*
  probe, so range tables at load factor ⅔ made points-to 1.8× slower than at ¼. Tagging slots
  (so probes compare tags before touching the array) helped, but a low load factor is what
  restored speed; that is affordable because tables have one slot per distinct prefix, not
  per tuple.
* **Merge temporaries, not stored data, set the peak.** The first merge (`searchsorted` +
  `arange` + scatter) and range-table build needed several full-size int64 temporaries; a
  merge-path kernel and a two-kernel table build removed them.

Effect (GPU-resident engine, seconds; OOM = out of memory):

| workload | hash-only layout | head/body layout |
|---|---|---|
| SG fe_sphere (206M) | OOM | **17.37** |
| REACH CA-HepTh | 9.20 | **2.89** |
| REACH fe_sphere / fe_body / loc-Brightkite | **1.14 / 2.72 / 4.10** | 2.03 / 5.35 / 6.43 |
| SG CA-HepTh / ego-Facebook / loc-Brightkite | **8.79 / 9.69 / 13.84** | 11.01 / 17.89 / 26.94 |
| CSPA linux | 4.99 | 4.98 |
| synthetic points-to / random TC / 1000-step chain | **0.39 / 0.02 / 0.12** | 0.54 / 0.04 / 0.16 |

With merges inside iterations (plus lazily unpacked result rows and released working
buffers at the end of a stratum), three more large workloads complete:

| workload | result | GPU-resident | Soufflé 15T | GPUlog H100 (paper) |
|---|---|---|---|---|
| SG SF.cedge | 382,418,182 | **8.68** | 37.66 | 5.54 |
| SG fe_body | 408,443,204 | **43.62** | 53.19 | 5.05 |
| CSPA postgresql | VF 3.7M, VA 224M, MA 89M | **7.83** | 26.61 | 1.27 |

So the layout trades some speed on mid-sized workloads (1.2–2×: duplicate checks and joins
consult both a body and a head) for fitting the large ones. CSPA httpd still fails in a merge
at ~16.4 GB in use, from transient working-set peaks rather than the result size (see below).

### Feasibility on a 24 GB machine

Is it even possible to finish the remaining large instances here? A sorted array of packed
keys (8 bytes per tuple) is the most compact representation any of the engines here uses, and
a merge needs the old and the new array at once (~2×). Result sizes come from the paper where
it gives them and otherwise from `bench/estimate_sizes.py`, which runs REACH/SG from 256
random sources on the GPU and scales up (it reproduces every known size within 1–2 standard
errors, e.g. SG fe_sphere 206.4M estimated vs 205.8M exact).

| workload | result tuples | nodes | density | packed keys | merge peak | dense bit matrix (n²/8) |
|---|---|---|---|---|---|---|
| REACH Gnutella31 | 0.88B | 62,586 | 22.6% | 7.1 GB | 14.1 GB | 0.49 GB |
| REACH vsp_finan | 0.91B | 139,752 | 4.7% | 7.3 GB | 14.6 GB | 2.44 GB |
| REACH usroads | ≈ 0.95B | 129,164 | 5.7% | 7.6 GB | 15.2 GB | 2.09 GB |
| REACH fe_ocean | 1.67B | 143,437 | 8.1% | 13.4 GB | 26.7 GB | 2.57 GB |
| REACH com-dblp | 1.91B | 317,080 | 1.9% | 15.3 GB | 30.6 GB | 12.57 GB |
| SG Gnutella31 | ≈ 3.70B | 62,586 | 94.5% | 29.6 GB | 59.2 GB | 0.49 GB |
| SG usroads | ≈ 2.64B | 129,164 | 15.8% | 21.1 GB | 42.2 GB | 2.09 GB |
| CSPA httpd | ≈ 0.32B (VA + MA) | – | – | ~2.6 GB | ~5 GB | – |

The Metal allocator allows 17.8 GB of the 24 GB (25.8 GB physical) here.

* **CSPA httpd: feasible.** Its result is ~2.6 GB of keys, about the same as CSPA postgresql,
  which completes. It fails on transient peaks (candidate buffers + head + a merge's output
  array at once), so it needs tighter working-set management, not a different design.
* **REACH Gnutella31, vsp_finan, usroads (~0.9·10⁹): borderline with sorted keys.** 7–8 GB of
  keys fit, but the merge peak (14–15 GB) plus the working set does not. It would need merges
  done in chunks (or in place) and small candidate/head buffers.
* **REACH fe_ocean, com-dblp; SG Gnutella31, usroads: infeasible with any per-tuple
  representation.** The keys alone are 13–30 GB (Soufflé's B-trees, at more bytes per tuple,
  also hit the 14 GB limit). Compute time is not the issue: at the 30–45M result tuples/s
  observed on REACH/SG here, ~2·10⁹ tuples would take about a minute.
* **A dense representation changes the picture.** These are binary relations over at most
  ~3·10⁵ nodes, and their results are dense (1.9–94.5%). A bit matrix needs n²/8 bytes, which
  beats 8-byte keys whenever density exceeds 1/64 ≈ 1.6% — true for every row above. All seven
  instances would fit in 0.5–2.6 GB, except com-dblp at 12.6 GB, which is still within the
  limit. REACH can even be computed row block by row block (REACH(x, ·) for a block of
  sources is an independent BFS), and the GPU evaluates such boolean "matrix × sparse edges"
  steps very well. This is the "dense backend" from the original design notes, and on this
  machine it is the only way to finish the largest published instances.

## Results (Apple M5 Pro, 15 CPU cores, 24 GB; PyTorch 2.15 MPS; SWI-Prolog 10.0.2; Soufflé 2.5; 2026-11-17)

Evaluation time only, in seconds (best of 3; Soufflé compiled to native code with OpenMP,
fact-loading time subtracted). Output counts agree across all engines. "host loop" = whole-rule
kernels with the fixpoint loop on the CPU; **"GPU-resident"** = the default on MPS.

| benchmark | output | iters | pdl CPU | MPS tensor path | MPS host loop | **MPS GPU-resident** | SWI tabling | Soufflé 1T | Soufflé 15T | resident vs Soufflé 15T |
|---|---|---|---|---|---|---|---|---|---|---|
| TC random graph | 2,613,860 | 35 | 0.208 | 0.058 | 0.040 | **0.037** | 1.051 | 0.761 | 0.261 | **7.0×** |
| TC chain, linear rule | 499,500 | 1000 | 0.476 | 0.868 | 0.608 | 0.159 | 0.144 | **0.094** | 0.225 | **1.4×** |
| TC chain, doubling rule | 499,500 | 12 | 5.291 | 0.772 | 0.346 | **0.087** | 14.579 | 3.043 | 0.310 | **3.6×** |
| Same generation, binary tree | 1,396,054 | 11 | 0.065 | 0.025 | 0.015 | **0.015** | 0.266 | 0.124 | 0.064 | **4.3×** |
| Andersen points-to (synthetic) | 3,779,695 | 106 | 7.723 | 1.971 | 1.024 | **0.541** | >120 | 8.433 | 1.526 | **2.8×** |
| Triangles (non-recursive) | 4,628 | 1 | 0.069 | 0.025 | 0.011 | **0.010** | 2.235 | 0.099 | 0.009 | ≈1× † |

† Soufflé's triangle time varied between 0.005 and 0.014 s across runs (load-time subtraction
is noisy at this scale), so this is a tie.

### How we got here (points-to, MPS)

| version | time (s) | main cost |
|---|---|---|
| static join order | 10.9* | near-cross-product join on an 8-value key |
| adaptive join order (exact probe sizes) | 3.15 | index maintenance, materialized joins |
| + fused last-join→filter→dedup kernels | 2.85 | index maintenance: 41% (O(\|relation\|) merge per iteration) |
| + LSM runs | 1.86 | host round trips: ~15–20 size reads per iteration |
| + whole-rule kernels, cached plans, shared outputs | 1.02 | host loop: 2 reads + ~30 Python-side tensor ops per iteration |
| + GPU-resident fixpoint loop | **0.42** | — |
| + compact head/body storage (for memory) | 0.54 | duplicate checks and joins consult body *and* head |

\* measured on a 4× smaller instance.

### The GPU-resident loop

Per iteration the host only *enqueues* kernels (one per rule variant, claim + commit per
predicate, one 1-thread "advance"); it reads a small state array once per batch of k
iterations, with k adapted between 1 and 256. Points-to: 106 iterations, 11 host reads, no
rollbacks; the 1000-iteration chain: 12 host reads.

Getting there needed capacity planning, not just kernels. The first version, with small
initial buffers, was *slower* than the host loop (points-to 4.3 s, doubling TC 10.5 s):

* every buffer overflow rolled back and redid a whole batch;
* a full hash table made every claim probe the entire table before giving up (fixed:
  probes are bounded at 256 slots — beyond that counts as overflow → grow);
* growth rounded candidate buffers up to powers of two with an 8× factor, so doubling TC
  allocated 6 GB per run (fixed: size to 2× the predicted next peak, scaled by the observed
  growth rate).

Now relations of a stratum start with room for a full candidate buffer, and at every
checkpoint buffers are pre-sized for 4× the predicted growth of the next batch. k doubles
while candidate volume is stable and halves while it accelerates, so rollbacks are a rare
safety net (≤ 1 per benchmark).

### What the numbers say

* **Versus 15-thread Soufflé** the GPU engine is faster on every benchmark except
  triangles (a tie): 7.0× on random TC, 3.6–4.3× on same-generation and doubling TC, 2.8× on
  points-to, and 1.4× on the 1000-iteration chain. Single-threaded Soufflé still wins the
  chain (0.094 s vs 0.159 s — enqueue work per iteration of a few tuples). These numbers are
  with the compact head/body storage, which costs some speed here (see above); the hash-only
  layout reached 9.5×, 4.0–4.2×, 3.7× and 1.7×.
* **Keeping the loop on the GPU** was worth 2.4–4.8× on the recursive benchmarks over the
  host loop. Hash structures make joins pointer-chasing, but removing host round trips and
  materialization outweighs that here.
* **SWI-Prolog tabling** is 16–270× slower on the wide benchmarks and does not finish
  points-to (one call-variant table per bound `pts(U,_)` call inside a large mutually
  recursive SCC; subsumptive tabling does not help).
* **Benchmark hygiene**: the MPS allocator cache is released only between benchmarks
  (releasing it between repetitions charged every run for re-allocating Metal buffers).
* **Hardware caveat**: a laptop GPU against 15 fast CPU cores sharing the same memory;
  data-center GPUs have far more bandwidth relative to their host CPUs.

### Soufflé setup notes

The Homebrew bottle is built without OpenMP and its `souffle-compile.py` does not find its own
headers, so `bench.py` builds binaries itself: `souffle -j N -g` (the `-j` at generation time is
what makes it emit parallel loops), then `c++ -O3` with Homebrew's `libomp`, using the inner of
the two duplicated header directories. Binaries are cached by program hash under the system
temp dir (`pdl-bench-souffle/`).

## Design

| Piece | Implementation |
|---|---|
| Constants | int64 ids; ints `v → 2v`, strings `→ 2j+1` (no symbol table for raw int data) |
| Relation | LSM layout: up to 4 sorted runs of geometrically decreasing size (factor ≥ 8); each run holds unique rows, sorted packed full-row keys, and its indexes. Each iteration's delta becomes a new run; runs merge only when a newer one is within 8× of the older (or there are more than 4), so a tuple is copied O(log₈ n) times overall |
| Keys | k columns bit-packed into one int64 when `k·B ≤ 63`; otherwise joint dense ranking via `torch.unique` |
| Index | per (run, key columns): sorted keys + rows in key order; built eagerly for new runs, scatter-merged when runs merge |
| Join | probe = 2× `searchsorted`; output via exclusive scan + `repeat_interleave` (the GPU "expand" pattern); semi-joins/anti-joins never expand |
| Join order | **adaptive**: tensor path — before each step every connected candidate is probed and the one with the smallest *exact* output joined next; kernel path — exact sizes for the first join (one batched read), heuristic after, cached per rule variant and re-planned when the delta changes >8× or another relation >4× |
| Dedup / difference | sort + adjacent compare / `searchsorted` membership |
| Recursion | semi-naive per SCC (Tarjan); rule variants with the delta atom joined first |
| Whole-rule kernels (MPS) | `pdl/fused.py` compiles each rule variant (for its join order) into one Metal kernel, cached by source: level 0 = first atom's rows; level 1 = first join, load-balanced over a grid-stride loop (per-run prefix sums and the candidate total are computed on the GPU, never read by the host); deeper joins = nested loops over each run's matching range, with trip counts made uniform per SIMD group (`simd_max`) so collectives stay legal; comparisons, `=` aliases and semi-/anti-join probes run at the shallowest level where they are bound; head → pack → skip if already known → SIMD-group-aggregated append to a per-predicate shared output buffer. The host reads all counters once per iteration; on overflow the buffer grows and the iteration is redone. Rules that need a cross product, unpackable keys, or more than 4 inner joins + probes use the tensor path. `Engine(..., fused=False)` disables kernels. |
| GPU-resident strata (MPS, default) | `pdl/resident.py`: each relation = sorted **body** (8 B/tuple per column ordering + HISA-style range tables over distinct key prefixes) + hashed **head** (append-only log, open-addressing set, chained multimaps) for tuples since the last merge; the delta is a window of the head log kept in GPU memory. One iteration = rule kernels (body range scans + head chains in one SIMD-uniform loop; candidates already in the relation are skipped) → claim (32-bit CAS of the candidate's own index into an empty head slot; duplicates detected by comparing keys) → commit → advance. The host enqueues k iterations, reads one state array; at checkpoints it merges large heads into bodies (sort + merge-path kernel); on overflow it resets the head to the checkpoint, grows, retries. Iterations with too many candidates are split into pieces. Join levels may scan a whole small relation (parameter tables); rows too wide for one key carry payload words, as do constrained relations (constraint step in the rule kernel, entailment check, compaction at merges). Strata with unpackable keys or too many probes run on the host loop. `Engine(..., resident=False)` disables it. |
| Safety | memory budget check before materializing a join or growing an output buffer (default: half of RAM) |

## Known limitations

* GPU-resident strata: the working set (candidate buffers, head, a merge's output array) can
  still peak above the Metal limit on its own (CSPA httpd), and merges copy a whole ordering
  (peak ≈ 2× its keys). Lookups consult body and head separately, and only rows of the first
  atom are spread over threads — a skewed join keeps a SIMD group busy for its longest lane.
* Results above ~1·10⁹ tuples cannot be stored as 8-byte keys in 24 GB; dense binary
  relations would need a bit-matrix backend (not implemented).
* Join order in GPU-resident strata comes from exact fan-out estimates (n / distinct keys),
  re-planned when a relation grows 4×; there is no per-iteration re-optimization.
* Each iteration still costs ~0.1 ms of host-side enqueue work (Python + PyTorch dispatch of
  ~4 kernels), which is what single-threaded Soufflé beats on the 1000-iteration chain.
* Host-loop kernels take at most 4 inner joins + probes (their buffers are laid out per
  slot); GPU-resident kernels take up to 16, as long as the distinct buffers (body, range
  table, head, chains, payload per relation and ordering) stay within Metal's 31. Larger
  rule bodies and unpackable keys use the host loop / tensor path, as do cross products
  outside the GPU-resident loop (which scans a small relation as a keyless join level).
* Aggregates: min / max (tropical, bottleneck, Viterbi), sum over integers (counting) and
  over floats (sum-product). Integer overflow of a single product (`N1 * N2` beyond int64) is
  not detected; sums reaching 2⁶² are. Floats are float32 (signed; integers are non-negative), and float sums on
  cyclic data are approximate (tolerance-bounded). Not GPU-resident: `min`/`max` over floats,
  heads storing floats outside a `sum`, joins on float columns, and float columns with more
  distinct values than the key width can rank-encode. These use the tensor path, and the
  whole-rule kernels of the host loop never handle floats. In the GPU-resident loop, best values are uint32, so aggregated strata
  need ids below 2³¹ (otherwise they use the host loop).
* Incremental updates are insert-only: any retraction re-evaluates the program from scratch
  (no DRed / counting), and so does a stratum that negates a relation that grew. Updates run on
  the host loop, so large deltas are slower than a GPU-resident full re-evaluation; there is no
  cost model choosing between the two yet.
* Constraints (CLP): three integer domains (difference bounds, octagons, finite domains),
  one per program; no rationals / dense time and no set or list domains yet. The exact
  (disjunctive) mode only (no convex / hull mode yet), and the host loop only: Metal kernels
  do the constraint step (difference bounds) and entailment (difference bounds, octagons) on
  MPS, and constrained strata run GPU-resident when each rule fits one kernel. Entailment checks scan every stored
  constraint of a key, so keys with many zones dominate (Fischer with 6 processes: ~350 zones
  per discrete state). Through `library(gpu)` constraints reach Prolog as CLP(FD) constraints.
* `library(gpu)`'s demand mode (magic sets, `gpu_batch/1`) covers plain and constrained
  derived predicates. Weighted ones and constrained ones with aggregated heads are evaluated
  completely. A constrained call passes only the box of its arguments' clpfd domains, and
  constrained calls are not batched. Constraints implied only by later atoms are not
  inferred (no predicate constraints). An update after a demand round rebuilds that
  program's demand engines from scratch.
* Compound terms are interned on the CPU, and rules over terms run on the tensor path, not
  in the GPU-resident loop. See *Which features matter* for what that costs.
* `torch.isin` and `torch.randint(device="mps")` crash the Metal backend on this machine —
  the engine avoids both.

**Stencils on tables** (`pdl/dense.py`: `unroll_plan`, `unrolled`, `Table.add_all`;
`Engine.dense_stencils`, `PDL_STENCILS=0` to compare; the manual's section "Dense tables"). Fire in
NumPy (`bench/fire_python.py`) took 0.55 ms a step against the engine's 36 ms, Life 0.19 ms a
generation against 22.4 ms (`bench/grid_estimate.py`): a grid's neighbour is an array shift, not
a join. The dense path did contractions with constant offsets only, and float sums only; Life's
count reads its offsets from a table (`nb(DX, DY)`, 8 rows) and its bounds from one-row tables,
and counts integers. Now a rule whose index arithmetic or bounds read a small table (at most 32
rows, 32 copies in all) is copied once per row of those atoms, their variables the rows' values:
each copy a contraction with constant offsets (a shifted slice), the copies' totals added once.
And a count (`N = 1`) is a contraction, its totals integers - in a stratum without recursion
(the recursive sum iteration handles float tables only: a recursive count on a table came out
wrong on the GPU, so it keeps the tensor path), and over tables only (counts over plain rows -
chomp's game graph - cost more as tables: tried and declined, 0.75 s on its first step; an
unrolled count may read rows). Found on the way: rows summed into a table (`Table.from_rows`,
`reduce="sum"`) were float32 always - integers past 2^24 lost (graph500's ranks, 9-digit keys
from them); now int64 for integers. And `torch.isin` of int64 aborts on MPS: membership by
binary search instead (`Dom.has`, `Dom.of`). Life, 256x256, a generation on the CPU: 22.4 ->
12.0 ms; with its count limited to the generations that need one (`gens(G), T < G`, as its
`alive` rules have) 8.9 ms (15.8 without stencils). The rest is the engine's cost per operation
and per stage (three stages a run, each a few table operations of 0.1-0.3 ms), not the arrays.
Recursion over a grid (Smith-Waterman, distance fields) gains nothing from whole arrays: rounds
of every cell until nothing changes took 1.29 s in NumPy against 24 ms for its wavefront.

**Fire on tables.** On rows, a step of Fire (80x60, CPU) was 29 ms; most of its rules read the
state `f`, which arrived as rows (carried facts), and on the CPU a map is not tried over rows.
Three things put every rule on tables: a map's head key may be a looked-up value (`_scatter`:
streaming, `f1(X2, Y2, J, P) :- post(X, Y, I, P), link(...)`, each cell moved to where `link`
says); a state carried from a table is that table in the next run (`Engine._carried`: only while
the facts are the carried rows alone - facts added since and the table is not used; that also
fixes the old use, a table kept in the relation's cache that missed added facts); and the heat
and smoke lattices keyed by integers (`kind(heat, 0)`; symbols keep a rule off tables - the page
still reads `amount(heat, ...)`). Unrolling now counts the copies that agree (`w5` x `d9` on `I`:
5, not 45) and runs a copy that is no product as a map. A step: 29 -> 14 ms (80x60), 175 -> 78
(320x240); the page's tick (two steps and the page's rules) 63 -> 28 ms; NumPy 0.5 / 5.9 ms.
Found on the way: fire.lp's columns came from 16 x 16 digits - at most 256 wide, so "320x240"
was a 256-wide lattice wrapping at 320 (now 32 x 32); and pdl/numpy_torch.py (the browser's
PyTorch) lacked functions code from before needs at import (sqrt and the float functions,
add/sub/mul, lt..ne) and the dense path's einsum, permute, is_floating_point, sum over a list
of dims: added - Fire and Life pass on it; other tests still miss functions (isin,
bitwise_xor, sigmoid, ...).

**Flow (swarm3d) was choppy.** Two causes. The units are nodes that move a cell a tick (150 ms)
with `tween(150)`: each move eased in and out, so walking was stop-and-go, and a scene arriving
mid-move started the next one from rest. Now moves in a row (scenes that move nodes less than
1.6 tweens apart) glide linearly, each over the time since the last (view.js `show`/`draw`, a
single move still eased). And every 15 s the new orders recompute every squad's distance field,
a wavefront of 100+ semi-naive rounds: 230-250 ms on the CPU, during which the ticks waited (a
visible freeze). `%! device mps` in flow.lp: 40-55 ms in the GPU-resident loop (the same fields,
checked), ticks unchanged (~9 ms), slider steps 250-300 -> under 60 ms.

**A state carried to no rows came back.** Vaults: the last monster on a level, slain, was alive
again the next turn, with its HP from before the blow, every time it was killed. `carry` moved
the empty `mon1` into `mon` (`_replace_facts`, volatile), but only `_note_base` - for rows -
gives facts a new version; with none, the version stayed, and the next run took the run
cache's base relation of the old facts under it. Now facts replaced by none get a new version
too (tests/test_games.py::test_engine_carry_into_no_rows). Old code, not the day's: found by a
scripted player (four of thirty games, the level's last monster killed).

**Brannoc: a symbolic language model.** The talk model is a general core (`talk_core.lp`,
naive Bayes over senses, abduction for the item meant, ranked moves, templates) fine-tuned to
a character (`brannoc.lp`); its data distilled by language models (`bench/talk_distill.py`).
The evaluation (`bench/talk_eval.py`: 433 held-out corpus lines, 120 conversations written
apart) at first: 81.3% of lines, 74.6% of moves, 25 of 120 conversations without a slip. What
it missed, and what changed: lines of several acts ("thank you, goodbye", "yes, thank you"),
now clauses each classified, the surest by a ranking of acts; a bare sum with an offer
standing ("45 then", "9") read as goodbye or yes, now tilted to a bid, and the offer's own sum
to a yes; "i'll take it" to an offer quoted again, now a yes; questions about things nobody
knows (a unicorn, an elven tomb) answered with a topic he does know, now "never heard of it"
with the word; idioms (`so long`, `shake on it`) as phrases. Now 82.0%, 81.2%, 41 of 120.
The rest are mostly labels a reader could dispute ("hark, I am wounded" - a greeting or a
request to buy?) and a slip early in a haggle that the rest of the conversation inherits.
The clauses cost: 13 -> 23 ms a line (the whole line is scored as well as each clause).
A first try ranked every clause, sure or not, and lost (70.7%): a weak "merchant" clause
outranked a clear compliment. `phrase/3` is a DCG builtin: the phrases are `words/3,4`.

**Brannoc, stress-tested.** After "Isn't it dangerous?" (meaning the shop) got "Potion or
blade?", the talk model gained a question answerer (`talk_qa.lp`): a line read as a logical
form, answered by querying facts and rules (`brannoc_world.lp`), the proof put into words.
Then agents played players against him and logged every break. Round 1: 290 breaks in about
500 lines (58%); the patterns, nearly all general: pronouns and fragments ("it", "and the
X?"), question forms reduced to "describe" (how old, how many, which is worst, X or Y),
the mender turning real words into others (worse -> whose: now English words one letter
from a known one are never mended, `talk_english.lp` from /usr/share/dict/words), no
reading of players *telling* (name, feelings, condolence, boasts), word-for-word repeats,
trade moves on non-trade lines ("aight peace" bought a blade). Round 2 after the fixes: 284
in 529 (54%), the players going straight for what was left: fallbacks to a thing's
description and then "As I told you" of it, his introduction as the answer to every
personal question, questions taken for boasts, money said read as a bid, "do you sell
shields?". Each fixed in the core (an honest "I don't know" of the question's kind, a
personal deflection, a question never a statement, purse talk, no-stock and no-buying).

**A learned intent reader.** Three stress rounds (58%, 54%, 51% of lines broke) showed one
category on top every time: misread intents, about 100 a round - naive Bayes over 2,800 lines
and 24 intents guessed by tiny margins, and everything after it built on the guess. Rebuilt:
agents wrote 15,800 more labelled lines in five groups, aimed at the confusions found (lore
questions in thee/thou read as haggling, "what do you fear" as "what is your name",
questions mid-deal as bids, injuries as boasts, money said as offers) and a 25th intent,
purse; another labelled the 807 lines that had broken, as a test of real players' lines,
never trained on. The reader is now a softmax trained offline on the engine's own features
(`bench/talk_train.py`), written back as about 45,000 weight facts; the corpus is no longer
loaded at play. Context the corpus cannot know is added as tilts, and a sale needs a clear
yes. On the stress lines read alone: 52.8% (the old corpus, the same learner) -> 65.9% (the
new corpus); in their conversations, with the tilts, 68.4%. Held-out corpus lines 81.8%
offline. A line: about 32 ms.
Stress round 4, with the learned reader: 217 breaks in 444 lines (49%; the rounds before 58%,
54%, 51%). Misread intents 66 (15% of lines; round 3: 18%). By player: lore-seeker 53% (59%),
personal 64% (65%), trade 37% (37%), chaotic 41% (46%). What breaks now is mostly the answer,
not the reading: a question the facts cannot answer falls back to the thing's description and
then to "As I told you" of it; questions of events and fate ("what became of him?") answered
with traits; "how do I defeat it" given the generic hint; comparisons in other shapes ("which is
more dangerous, X or Y"); several things in one order; a contradicting "no" where a fact is
missing.

**The answers.** After round 4, the fixes went to the answering side: a question the facts cannot
settle gets "I don't know" in his voice, never the thing's description (and "As I told you"
only for the same question again); fate ("what became of him?"), advice ("how do I beat
it?", the warden's only for friends), "is X the worst of them?", comparisons in any phrasing;
for a question none of these fit, the fact about its subject sharing the most words with it;
fact lists in one sentence ("the warden is big, patient and strong"; "ghouls, ogres and
wraiths live on level 4"); orders of several things, add-ons, bundle bids, changed
quantities. The conversation test set: moves 81.5% -> 82.3%; along the way a regression the
set caught (an unsure "yes" dropped the offer, "y" was no yes-word, the repeat guard touched
trade lines, "good day" was a goodbye) was fixed.
Stress round 5, after the answer fixes: 239 breaks in 473 lines (50.5%; round 4: 49%). By
player: lore-seeker 59% (53%), personal 51% (64%), trade 45% (37%), chaotic 47% (41%). The
fixes moved the failures rather than removing them: the description dumps are gone, but the
honest "I don't know" now also answers things he does know under another word (warm/hot,
lives in/lives on level, "what's X like" read as "what does X like"); baskets and bundle bids
opened new trade states that break; the player's own news (a loss, a friend, a promise) is
not remembered. Five rounds: 58, 54, 51, 49, 50.5% - a plateau near half for these testers,
who probe exactly where it is weakest.

**A case memory (experiment).** The rules had plateaued near half. Retrieval in the manner of
attention went in beside them (`talk_mem.lp`): about 1,200 groups of player lines meaning the
same thing, 13,400 lines and 2,500 replies written by agents from his facts and from the
breaks logged so far; a line is a learned vector (its words, their character trigrams, the
topic just talked of) and the nearest group's prototype answers, if near enough - trade stays
with the rules. A blind judge on 200 held-out lines: the hybrid acceptable 137 times, the
rules alone 63. Stress round 6 on the hybrid: 256 breaks in 580 lines, 44.1% (round 5: 50.5%) -
lore-seeker 42% (59%), personal 45% (51%), trade 47% (45%), chaotic 43% (47%): the largest
gain since round 2, where the memory answers; trade unchanged. Found by the round: an empty
reply when a group's replies were chosen (a count over a relation that dropped its key; and
replies said lately compared as strings with atoms) - fixed. What breaks now: pronouns
resolved by the matched words rather than the topic, a "why?" attached to the wrong claim,
sibling groups answering ("are they clever?" with the danger answer), items' questions still
taken for prices. A line: about 90 ms (the 1,198 x 32 cosine is the most of it).
The loop, cycle 1 (`bench/talk_loop.workflow.js`, stress6 -> stress7): round 6's breaks became
161 groups, and an extra 120 filled the questions about his wares that are not about price
(the memory: 1,479 groups, held-out lines to the right group 43.5% -> 47.5%); retrained in
seconds. Round 7: 217 breaks in 506 lines, 42.9% (round 6: 44.1%) - lore 41%, personal 51%
(45%), trade 45%, chaotic 37%. Its top patterns were old rules firing on words rather than the
memory: "the first thing not told yet" for any question with no topic (alphabetically, his
guarded "afterward" - "If, if. Ifs are free"), now only for "any news?"; "X? Not for sale" on
any "take" or "get", now only on buy, sell, purchase, price; numbers taken for a purse ("only
need one", "1 eye"), now only with a word of money; "all five", "make it four" taken for bids,
now quantities; the mender's "serve" -> "seven" (two letters changed: the English word list now
follows the mender's own rule, 18,934 words). Seven rounds: 58, 54, 51, 49, 50.5, 44.1, 42.9%.
Cycle 2 (stress7 -> stress8): 106 groups from round 7's breaks and 126 for players telling him
about themselves (family, work, pets, food, plans); the memory 1,711 groups, held-out lines to
the right group 48.8%. Round 8: 255 breaks in 558 lines, 45.7% - worse than round 7's 42.9%:
personal 47% (51%) and chaotic 35% (37%) better, lore 48% (41%) and trade 51% (45%) worse.
Trade's breaks were mine, from the fixes after round 7: a sum at or above the agreed price was
taken for a bid ("okay, 13 it is" after 12 agreed: puzzled), and a lot of several things lost
all but one when its total was asked; both fixed. And what players told of themselves was
forgotten - or taken for their name ("his name is Pepper", "I'm twenty-two"): now "my X is Y"
is kept (pfact/2) and told back ("what's my favourite food?"), and only "my name is" names.
A round's rate moves by several points from one sample of players to the next; eight rounds:
58, 54, 51, 49, 50.5, 44.1, 42.9, 45.7%.

Loading the Vaults page took 25.6 s before its first picture: Brannoc's program is 13 MB of
text (his memory's vectors, the intent weights - 405,000 clauses), parsed by the general reader
because the fast path for data facts read only facts of numbers, and was switched off besides by
a `{pname}` inside a string (taken for a constraint brace) and by "op(" inside "shop(". Now the
fast path reads ground facts of numbers, atoms, strings and terms of them, several to a line
(parser._ground_facts), and the brace test leaves quoted text out: his parse 7.9 s -> 2.3 s,
the same rules. The general weights (talk_weights.lp) are no longer included beside his own,
fine-tuned ones: a character includes one or the other. And a program beside a view that is
over a megabyte is built in the background when the view first gives it something - for
Brannoc, when play begins - and in a process of its own, his engine sent back pickled (12.5 MB,
loaded in 0.04 s): one thread's Python runs at a time in a process, and built beside the view
it held the menu's first run back from 0.7 s to 3.3 s, and each move during the build to 1.3 s.
Now the menu is complete in 0.3 s, a move during the build takes its usual few milliseconds,
and he is ready about 6 s after play begins; his greeting waits for him (a state, greeted/0),
and a line said to him before then waits for him.

### External predicates: which neurosymbolic interface

The language model is fast in PyTorch (under 10 ms a piece) and exact but slow as rules (0.25-0.4
s a piece). So a model becomes a relation computed by Python, and the question is the interface.
The candidates:

* **Scallop** (Li, Huang and Naik, PLDI 2023): foreign predicates, Python generators with typed
  bound and free arguments, each answer tagged (a probability); plugins attach models (GPT,
  CLIP) to declared relations.
* **DeepProbLog** (Manhaeve et al., NeurIPS 2018): `nn(net, [X], Y, [0..9]) :: digit(X, Y).` - a
  network's output a distribution over a finite domain, combined by probabilistic inference.
  NeurASP the same for answer sets.
* **HEX / dlvhex** (Eiter et al.): external atoms `&f[inputs](outputs)`, Python plugins; **clingo**:
  `@f(...)` terms evaluated while grounding; **Soufflé**: user-defined functors, declared with
  types, implemented in C, required to be pure.
* **Janus** (SWI-Prolog): `py_call/2` - imperative, no declaration; its value mapping (atoms to
  Python str, Python str to Prolog strings) is SWI's.

Chosen: Scallop's shape in Prolog's notation, DeepProbLog's semantics through what the
engine already has. A predicate is declared with a mode (`:- external chat(+list, -string).`:
Prolog's +/- notation, a type where it matters) and implemented by a decorated Python function
taking the + arguments and yielding the - ones. Built-in predicates already worked so (host
functions with modes, once per distinct input: `_call_g`), so an external is a `Call` that
carries its declared mode, and the engine asks Python once per batch of distinct inputs and
remembers the answers (pure, as Soufflé requires). No tags: a belief is an ordinary `-float`
argument, and the sum-product heads the language has (`:- table p(_, sum)`, `P is P1 * P2`)
do the exact inference DeepProbLog does by knowledge compilation - for programs whose
derivations are disjoint (one image, one digit); the declared float type keeps the column
a float. `:- use_python(File)` sits with `include` (files, relative paths); values cross as
Janus maps them, with `Atom` (a str) so an atom given back stays one.

Sources: [Scallop foreign predicates](https://scallop-lang.org/doc/language/foreign_predicates.html),
[scallopy foreign predicates](https://tj800x.github.io/scallop-docs/scallopy/foreign_predicate.html),
[Scallop foundation models](https://tj800x.github.io/scallop-docs/foundation_models/foreign_predicates.html),
[DeepProbLog](https://arxiv.org/pdf/1805.10872), [Dolphin](https://arxiv.org/html/2410.03348v6),
[dlvhex](https://haendel.kr.tuwien.ac.at/systems/dlvhex/index.html),
[clingo Python API](https://potassco.org/clingo/python-api/5.5/clingo),
[Soufflé functors](https://souffle-lang.github.io/functors).

### A language model as an agent, the rules as its verifier (Ember Vaults' talk)

`examples/games/talk_llm.lp` makes a language model the talk model's agent: the model proposes,
the rules verify, in the manner of an agent that checks its arithmetic with a calculator (and
of Kambhampati et al.'s "LLM-Modulo" frameworks, 2024: generate, then test with sound critics).

- **One model, other contexts.** `pdl.external.resident` loads it once per process (pdl web's),
  in the background as soon as a program loads `llm_external.py`; every character and any later
  feature shares it and builds only its own context.
- **Structured output in the program's own terms.** A reply is two lines, `move: <term>` and
  `say: <words>`; the move is read with `term_string/2` (a ground term, else no move) and is one
  of the talk model's own (`quote/3`, `sold/3`, `tell/1`, `counter/3`, ...), so a verified move
  drives the trade, the mood and the game's deal exactly as the rules' own (`move/1` is the
  verified model move, else `rule_move/1`).
- **The context is the rules' work.** Prices now, the purse, the offer, the facts relevant to
  the line (retrieval by the rules' reading: `said_topic/1`, `about/1` - 75 facts were 3,200
  pieces of prompt, 2-7 s more a line), the rules' own move as a tool's suggestion ("your
  ledger suggests", or the case memory's answer). What stays the same for a character comes
  first and is kept (a prefix cache): a line costs 1-3 s on the GPU.
- **Hard checks, then a soft choice.** Refused: a move the rules do not allow (not their
  price, a sale of no agreed offer, a topic not asked about or not known at this trust), a move
  beside the point (none of the rules' candidates, `cand/2`, nor words alone where the rules
  would answer with words), words that disagree with the move (a number not in play, a price
  not said or said without an offer, goods not sold), unfit or out-of-character words, the
  instructions read out, the player's words back. Among the rest: the model's confidence times
  the rules' view of the move.
- **Rounds.** None passes: the likeliest reply and its faults, in words, go back to the model
  for a second round - stage-indexed rules, round 2 reading round 1's faults (this needed
  `findall`/`aggregate_all` through stage-indexed recursion, added to the engine). None then:
  the rules answer alone, as without a model.

**Trained with the rules as the judge** (`bench/talk_rl.py`, since replaced by `bench/talk_train.py`: below). GRPO (Shao et al. 2024): for a
line, 8 sampled proposals, each scored by the rules (`llm_reward/3`), the advantage its reward
less the group's mean (over their spread); LoRA adapters (rank 16, every projection of the
1.7B), a KL penalty to the untrained model (k3 estimate, 0.05), AdamW 5e-5, 300 lines (31
minutes on an M5 Pro). The characters are made up - 11 trades (baker, smith, herbalist, ...),
each with its wares, prices, words and lore, read by the same rules (`talk_agent.lp`) - and
evaluated on 3 trades and 4 names never seen in training. On those (36 lines, the final checks):

| | untrained | trained |
|---|---|---|
| a proposal passes in round 1 | 44% | 78% |
| reward of the likeliest proposal | 0.08 | 0.80 |
| the rules answer alone | 53% | 22% |
| the move made answers the line | 47% | 78% |
| seconds a line | 2.2 | 1.4 |

**A reward that checks validity alone is gamed.** The first run (reward: pass or fail, no
relevance) reached 100% passes on unseen characters - by answering most lines with the
wares (`move: wares`, the goods named, no numbers: always valid), whatever was asked, and with
all eight samples alike (nothing left to learn from). The rules know what is relevant: the
reward now counts it (`cand/2`: full reward for a move the rules had in mind, a quarter more
for theirs), the checks refuse a move beside the point, and the KL penalty keeps the model's
variety. Read the replies, not only the numbers.

**Freedom, and what the model does with it** (the third run). The bonus for the rules' own move
went; the ledger lists all the moves they consider fitting; the model got moves of its own,
bounded by the rules (`discount` between the floor and the price when the player haggles,
`recommend` when asked for advice, `refuse(Reason)` when there is something to refuse), and lore
checks (beings and ordinals from what the character knows; a `tell` carrying the substance of
what it knows). On unseen characters (29 lines): a proposal passed in round 1 97% of the time
(52% untrained), the move answered the line 97% (59%), the rules answered alone 3% (41%) - and
the move was the rules' own 93% of the time (45%), its own kinds 0% (3%). With no bonus to
copy, it copies anyway: the rules' moves are the ones most sure to pass, and its own were never
shown to it as options. Its lore turned cautious ("I'm a vault-dweller."): under the stricter
checks a short safe answer scores as well as a rich faithful one. The reward measures validity
and relevance, not informativeness.

**Speed.** The rules take 0.2-0.4 s a line; the model the rest. PyTorch on MPS launches a few
hundred small kernels a piece and reads 3.4 GB of bfloat16 weights a step (38 ms a step for four
replies). MLX (fused kernels, quantized weights; the adapter merged in before quantizing) runs
the same model about 3 times as fast with 8-bit weights - the same greedy replies as bfloat16 -
and about 4 times with 4-bit, whose words drift: a line now takes 0.5-1.6 s in the game.

**What DeepProbLog would add here.** For choosing one reply, nothing: the proposals are
disjoint, and the likeliest that passes is exact without knowledge compilation. Its learning
from the logic (gradients of a query's probability into the network) is what the GRPO loop
gives, with the verdicts as the signal, in a form that suits a 1.7B model.

### The agent redesigned: the model reads, the rules bound, the model as judge

The first design gave the model the rules' reading of the line and checked its move against what
the rules had in mind. The rules' reading (a lexicon, intent weights, abduction for the thing
meant) was the weakest part, and the model learned to copy it: 93% of its moves were the rules'
own. Redesigned (`examples/games/talk_llm.lp`, `examples/neurosym/llm_external.py`):

- **The model reads the line.** The rules list the readings they can act on, for this character
  and this line - kinds (`greet`, `accept`, `ask_credit`, ...), and kinds with its wares, its
  topics and the numbers said (`ask_price(potion, 2)`, `haggle(20)`, `ask_about(warden)`) - and
  the model picks one (`pick/4`, a beam search held to the lines). Its reading is the rules'
  (`meant/1`): mood, trust and the rules' own answer follow from it.
- **The moves it may make fit the reading** (`llm_fits/1`: the price, the purse, the offer, the
  floor, what is known at the trust there is), and decoding is held to them (`propose/5`): an
  illegal or unreadable move cannot be written, so what is checked is the words.
- **Decoding held to lines letter by letter**, not to one tokenization of them: a line is any
  sequence of pieces that spells it. Held to the canonical pieces, the model was made to write
  `(` then `ward` where it would write `(w`, and a right reading scored -30.
- **The model as judge** (`judge/2`, without its adapter) of whether a reply says anything of the
  world the notes do not; the notes are what the reading asks about (retrieval by the model's
  reading). Fine-grained word lists of beings went.
- **A larger model as teacher.** 24 characters, their customers' lines tagged with readings, and
  answers to the contexts the rules build, written by Claude; the rules kept 96% of the answers.

What training showed (Qwen3-4B-Instruct, 4-bit, LoRA rank 16; four characters never seen, 198
lines, Brannoc among them):

| | untrained | fine-tuned | then GRPO |
|---|---|---|---|
| reads the line as the teacher did | (most simple lines) | 84-100% | 81-100% |
| a reply passes in round 1 | | 95-100% | 95-100% |
| the rules answer alone | | 0-4% | 0-5% |
| how much of the notes it tells (Brannoc) | | 0.88 | 0.77 |

- **Fine-tuning one example at a time at a fixed rate does not settle.** The first run misread its
  own training examples (16 of 40): the weights chased the last examples. Gradients over 8 and a
  warmed-up, cosine-decayed rate: 96% of held-back readings right.
- **Fine-tuning can unteach.** The untrained model read `ask_credit` and `haggle(12)` right with
  an offer on the table; the unsettled fine-tune read both as `accept`.
- **GRPO after a good fine-tune made the replies blander** - shorter, many opening "Ah," - and
  told less: a short reply claims less, and the judge's reward for that outweighed the reward
  for telling more. The fine-tuned adapter is the game's; the GRPO one is kept beside it.
- **Speed.** The adapter applied as it runs - 252 small layers, a few kernels each - more than
  doubled a step (16 ms without it, 38-40 ms with it, four replies at once). Fused into the
  4-bit weights it costs nothing, but rounding back to 4 bits undoes most of what was trained
  (greedy replies changed); fused at 8 bits, a step is 24-28 ms and the replies are the same
  (on the unseen characters: the same readings and passes). Returning only what decoding needs
  from the GPU (the 40 likeliest pieces, the normalizer, the pieces on a line) instead of every
  logit saved little: the time was in the forward pass. A line now takes 1.2-1.7 s: the reading
  0.2-0.3 s, four replies 0.6-0.9 s, the judge 0.1-0.2 s, the rules 0.3 s. Fused, the judge is the
  adapted model (in training it is still the model without its adapter).
- **A reading can be right and still too coarse.** "Would you take 20 for two?", one potion at 14
  on the table, was read `haggle(20)` - as the teacher would - and the only move that fit was
  `agree(potion, 1, 14)`: 20 is more than 14. The model then wrote words around a deal no one
  asked for ("or two at that price"). The bid's quantity is the rules' to find, not the reader's:
  a small number said for how many ("for two", "the three", "both", "all five", a number before
  the thing) makes the offer haggled over that many at its price (`llm_on/3`), and a bid turned
  down leaves that offer standing. Of the 60 haggles in the data with a small number in them, it
  takes 5 as a quantity, each rightly.
- **On the page**, the line typed shows at once and a glowing cursor waits where the reply goes:
  a program beside that asks a model steps in the page's next request (`docs/pages.md`). Making
  that work showed the page losing his replies: after a step the server gave the program its
  inputs again (its carry had overwritten one, `met`) and ran it, without the line - the reply
  gone before the view read it. Given again now without a run.
- **Memory.** In a game the server grew to 19 GB, 13 GB of it MLX's freed buffers, kept for reuse
  with no limit: each line's scratch (the reading's beams, four replies, the judge) left some.
  Capped (768 MB) and handed back after each call, the server stays at 5.4-5.7 GB over 30 lines
  (the model and its kept prompts 4.5 GB on the GPU), at the same speed. Agents testing the game
  run it with `PDL_LLM=off`: the rules talk, about 1 GB.

### Back to the rules: answer pools, the talk as context, and a composition search that lost

The language model is parked (`llm/`); the characters talk by rules alone. Three things followed.

**Answer pools** (`bench/talk_pools.py`, `bench/talk_pools/brannoc/`). The case memory's groups are
equivalence classes of player lines; the staleness was in the answers - two a class. For a
character: a spec (tone, how he talks; the lore is `vaults_lore.md`), agents playing players
(more lines a class), agents roleplaying him (a dozen answers a class), and a rater who wrote none
of them, rating every candidate blind (tone, relevance, novelty against the others, 1-5; true to
the lore or not). Pilot, Brannoc's 156 classes about the warden and the ember: 2,190 candidates,
15 broke the lore (a legend told as fact, a secret to a stranger, an invented witness); kept, the
best ten a class with near-repeats dropped - 2 answers a class -> 10, 11 lines -> 19. Matching held
(held-out lines to the right class 49.7% -> 51.1%, right topic 78.1% -> 76.7%). The pick turns with
the turn *and the game's seed* (`chat_seed/1`): without it every game said the same ten lines in
the same order.

**The talk as context** (`talk_discourse.lp`). Everything fell apart when a line pointed back,
because the memory matched words alone: "tell me about your brother", then "what was his name
again?" got the cat's name, and every "he" after it stayed with the cat. The parts existed in
`talk_qa.lp` (a register of things talked of, pronouns by gender and number); what was missing:
the character's own words in the register (a memory reply's topic, the things his sentence
names - at 2t+1, after the player's at 2t), the resolution steering retrieval (groups about the
referent +0.2, about another -0.1, about a rival referent - another "he" - -0.15; and confidence
judged on the words alone, so the steer picks among groups without making a weak match sure), and
back-reference: "you said / earlier / what was that about / go back to" matched to his past line
with the most words in common (his lines kept 40 turns), pointing to what that line named; and a
claim he never made, naming nothing he knows, denied. Left: classes that do not exist ("what was
his name?" of Corwin has no group), and comparisons over a set ("which of those is the worst?").

**Composition by search: tried, removed.** An answer of up to two units - the memory's answer and
a breadcrumb toward a lore topic not yet told (138 written by a roleplay agent, rated), chosen by
a small search under constraints (untold, open at this trust, not named by the answer, not said
lately, short enough). Two blind A/B rounds against the answer alone: 38 better, 38 worse; then,
with the rater's findings as constraints (short answers only, no thread from the last turns, not
on the greeting's line, at most every third line), 13 better, 25 worse. Why, in the rater's
words: his authored answers end on their own dry twist, and a stock aside blunts it; it helped
only when it was new, tied to the question and after a short answer - rare enough that a rule
cannot pick those cases out. The breadcrumbs' data is kept (`bench/talk_pools/brannoc/hooks.jsonl`,
rated); breadcrumbs written into the answers themselves, by the roleplay agent, would be the next
form to try.

### Talking from knowledge: records with IDs, the conversation as records

The case memory answered the first question about a thing well and the second badly: "who told
you that?", "did you see it?", "when?", "you said you saw it" had nothing specific to refer to.
Redesigned around the information-state approach (Larsson and Traum) with the record design of a
dialogue planner (`examples/games/vaults/talk_know.lp`; the format in `examples/games/vaults/kb/README.md`):

- **The world as records** (`kb/world.json`, 107 entities and 250 records drawn from
  `vaults_lore.md` by an agent): events, facts, claims (with who claims them) and legends; what
  each is about (the main thing first), the question it answers, when, before what, because of
  what, what is not known. Conflicts in the lore are kept as competing claims, not resolved.
- **A character's knowledge** (`kb/brannoc.json`: 169 of the records, written by roleplay agents
  in halves): how it knows each (saw it, told by someone, found the signs, heard the talk, its own
  life), what it takes to tell it (trust, a story first, a game fact), three tellings in its voice;
  its phrases for the moves, an agenda (what it raises itself), reactions (openers keyed on the
  game). His 1,711 memory classes are linked to the records their answers state (999 of them, by
  two agents), so a memory answer is a said record too.
- **The conversation as records**: `said_rec(Record, Turn, Rank)` (the main thing a reply said
  first), `qud/2`, `pclaim/3`. A line is read for what it asks of a record and which record: the
  candidates cost (min, +) - the thing named as the record's main thing, said lately and as the
  main thing, the line's words in the record's words, a gendered pronoun's referent, the thread
  of the last turns, the aspect asked (a "when" wants a time). When two or more fit with
  different answers, or the match is weak, the line is left to the memory and the rules - a
  guess is worse than no move (he used to ask "do you mean X, or Y?" between two said records;
  that quoted the records' third-person text at the player and was removed). Only solid records answer: said in the
  last turns (the last two when nothing is named), or sharing two words with the line.

Blind A/B against the same talk without it, 40 conversations written to dig (sources, seeing,
time, misquotes, old topics after a digression), a fresh rater each round on whole
conversations: 31% preferred at first; then 50%, 50%, and 71% (12 better, 5 worse, 4 the same) as
faults were found and fixed - each round's losses read, not guessed. What the losses taught:

- **A guess is worse than silence.** The first version answered from any record that fit the
  thing named; a source question about the warden picked one of thirty warden records. The
  solid-record rule and leaving ties to the memory did most of the good.
- **Bare phrases lose to written answers.** "My own finding. Paid for in scars." lost to the
  memory's follow-up written for that very question; a source or seeing answer now adds his
  telling of the record (not again if he said it just now).
- **Side effects on the next turn.** A knowledge move must leave the conversation as a memory
  answer would: one topic for the memory (the record's main thing), and the register fed from
  the record's things, not the words of the phrase ("That's Hollin talk" put Hollin into the
  register, and the next "it" became Hollin).
- **Misquotes need the claim's own words.** "You said Hathe built the warden" matched a record
  through "warden"; only the claim's words beyond the names count.

The page keeps a journal of what each character has told you and gives each character what you
heard from the others ("Brannoc told you that already"); a lore word whose untold records are all
locked wears a padlock; the game's facts (the deepest level, kills by kind, the ember, Lydia) pick
the opener and gate what is told.

**Off-topic stock replies** (the stairs line for any question with "down" or "level" in it, a
memory group of another thing). Measured blind on the same 40 conversations, against the talk
before this work: a veto of memory groups whose lines share no word with the question lost (40%:
it handed the line to the rules' even worse fallbacks); a boost for such word support was neutral
(46%); a stress round aimed at it (162 new memory groups from three player agents' breaks, the
memory retrained to 1,873 groups) won, 19 to 13 (59%). The rater's remaining complaints were then
fixed one by one: "do you mean X, or Y?" quoting the records' third-person text (the move
removed: ties go to the memory); "level five" read as five of something, so the question counted
as trade and the rules never answered it; "level" meaning the stairs and "down" meaning the
vaults in his lexicon ("does she come down here?"); "come down here" read as haggling;
"herb-wife" not matching `herbwife` (hyphens joined in the tokenizer, and a name in his knowledge
is no stranger); "where did you hear that?" answered as a where-question; a why answered with a
record that has no cause; one fact sentence said twice; "they" unable to point to the children
(the knowledge's plurals now reach the talk's register). Against the stress-round version: 10
better, 8 worse (most of the losses the conversation taking another path through the memory).

**Attitude, a conversation mini-game** (`examples/games/vaults/talk_attitude.lp`, the view's "the attitude"
section, `view.js`'s slide `wave`). Each character has a level (1 enemy .. 4 neutral .. 7 best
friend; 8 romantic saved for later) and within it H in -1..1. The talk program says what each
line did (`att_event/2`: insult -0.45, thanks +0.1, sympathy +0.15, the character's own
dislikes 0.08-0.4 and likes 0.04-0.1, a purchase +0.08, an offer under half the floor price
-0.3, his question answered +0.1 or ignored -0.15, a failed line only from the third in a row
-0.12, the same line a third time -0.15, a line that went well +0.04); the page sums them, gains
scaled down at higher levels, and moves the level at H = +-1. About eight friendly lines lift
neutral to "likes you"; two insults drop it to "slight dislike". The level feeds back: trust
(+-1..3: secrets, prices), a 25% surcharge when despised, the face, openers by level, a jab before
every other answer when despised. Drawn as a curve under the portrait (a sine morphing to a
sawtooth with jitter, beating with the music's heartbeat, a warm or red throb on a level change);
the music side (`music_level(talk)`, `music_level(harmony)`) is sound.js's, the enemy level
(`'game:hostile'/1`: a foe with loot) vaults.lp's.

Insults, after a player said "You suck" again and again: it always counted, but a level down
restarted the curve at the middle, so the sawtooth snapped back to a sine just as things got
worse - it looked like the attitude rose. Now a new level starts a little the way it came (+0.2
up, -0.3 down), each insult in twelve lines costs 0.1 more (-0.45, -0.55, -0.65, -0.75), and is
answered by the character's own lines by stage (`insult_line/3`: first, again, last; at
"despises you" the second is already the last): thirty for Brannoc (swearing), twenty-four for
Lydia (threats), the memory's own answer to a first insult when it has one.

Flattery: praise, thanks and sympathy each counted over ten lines - the first in full, the second
half, the third nothing (and no credit for a line that went well), from the fourth a cost
(-0.08, -0.12 ...) and the character's own answer to it (`flattery_line/2`: Brannoc "Flattery's
free. Potions aren't.", Lydia "One thanks is courtesy. Five is a hook."). Varied compliments are
still compliments: the count is by kind, not by words.

The layer audit (four reviewers, one per layer: JavaScript, Python, game Datalog, talk Datalog)
found no game or conversation decision outside Datalog - JavaScript renders and plays sound, Python
is the engine, the server and offline training - but it moved one thing: the attitude, which had
been summed in the view, is now each character's own carried state (`talk_attitude.lp`:
`att(Seed, Level, H)`, scoped to the game by its seed - a reset of the program would rebuild a
10 MB engine at every new game), and a fight won beside Lydia is the game's (`vaults.lp`:
`l_fight_won`, counted in `lwin/1`, given to Lydia as a game fact). Also fixed from the audit: the
"LEVEL UP" effect never fired (it matched a `level/3` event the game emits as `level/2`), dead
sound and number rules for events that do not exist, the spell book's rest text, and the game now
checks the purse before a purchase (`paid/3`; a deal the hero cannot pay is logged `unpaid`).

**Redundancy pass** (four reviewers, then three in parallel by layer, each change behaviour-neutral
unless said). The page: `:- carries(Name, [...])` (one carry list for all characters) and
`:- cast(npc, [...])` (a rule with `npc:p(W, Args)` is one rule per character) in pdl/view.py; the
program `talk` renamed `brannoc`; all per-character glue written once; float tables; the class
count derived. The game: `still/0` for frozen/choosing pass-throughs, pure helpers for formulas that
were written twice (blow, guard, staff bolt, fury, spell uses), named constants, one rule for NPCs
that turn foe, and wider log bands (a portal newcomer's events had spilled into the next band) -
7609 replayed turns identical. The talk: one word file (`talk_words.lp`: stop words, world words,
aspect words), `bench/talk_lib.py` (tokens() mirroring tok/2, so the memory's `gword` meets the
engine on "wasn't" and hyphenated words), the shop moved out of the core (`heal_ware/1`,
`here_w/1`, `ambient_topic/1`), non-trader defaults, Lydia's general fixes in the core, and the
tools taking a character (`talk_replay.py`, `talk_mem_scene.py`, `talk_mem_dedupe.py`,
`talk_pools.py`, the loop workflow). What waits for content: examples/games/vaults/EXTENDING.md.

**Examples, one directory each** (2026-11-30). Every example is now `examples/GROUP/NAME/` with its
main program `NAME/NAME.lp` (else `.pl`): 292 files moved (Ember Vaults' 120 into
`games/vaults/`), references rewritten from the move map (paths in text, code that joins
`"examples" / GROUP / FILE`, root-relative `parents[N]` in the moved scripts, `../../static/` in the
moved HTML pages, the manual's `\exfile`, the C++ swarm's program paths). `pdl web` lists one entry
per example (Workspace.files: the main programs, and loose programs still), resolves names as paths
in their group (and a bare file name to the one so named, for old links), serves pages and app files
from example directories, and gives the page `/api/files`: the example's other Datalog files and
notes, shown as a files menu after the program and its page tabs (a file over 1.5 MB - generated
weights, a memory - as its first 2000 lines, read only, never saved back). A shared file lives in
one example and is named from the other by a relative path. Tests list examples with
`tests/example_dirs.py`. New playground programs get a directory of their own.

**Ember Vaults' worlds, step 1: levels from data** (2026-11-30). A level is now made from
`examples/games/vaults/levels.lp`: each depth's world (the Cellars, the Frost Caves, the Root
Forest, the Drowned Halls, the Ember Hall - names and arrival lines; the worlds' own landscapes and
terrain come in the next steps), named parameters with a default, per-world (`pw/3`) and per-depth
(`pd/3`, dynamic) values, fixed or `roll(Low, High)`; room shapes and their weights per world; and
`require(Depth | all, C)` constraints. vaults.lp's dungeon makes each level `attempts` times (every
roll keyed by the attempt) and keeps the first that breaks no constraint, else the one that breaks
fewest (`gen_violation/1`, the report). The rooms recipe: a grid of cells (size from the world), a
random start cell (a corner in the cellars), a spanning tree of shortest paths over randomly weighed
grid edges, loops where they save the most walking, rooms in most cells (a crossing of corridors in
the rest, never at a path's end), four shapes (rect, circle, cross, pillars), corridors bent either
way; the shop beside the start on the first level; the stairs in the room with the most rooms
before it. Everything placed in a room goes on its own squares (`spot/6`). Every name the rest of
the game read is kept; `rcell/2` is new (loop over it, not `cell/2`). About 0.06 s a level on the
CPU. Tools: `levels.py` (maps; `--stats` over seeds). The engine loaders that pass vaults.lp as text
now use `read_files` (the include); tests walk by query (`tests/vaults_walk.py`), the Lydia tests
stage fights on a queried patch of floor; the fight lab's rooms carry their own squares
(`rooms.json` regenerated; `check.py`: 0 of 238 turns differ). pdl web: `%! view hide rel ...`
keeps a program's workings out of the inferred tabs.

**Ember Vaults' worlds, step 2: the Frost Caves** (2026-11-30). Level 2 is caves (`recipe(frost_caves,
caves)`): rock opened at random, the tunnels between the cells' middles (the rooms recipe's spanning
tree and loops) and a cavern round each middle carved, then a cellular automaton (open where five of
the nine squares round it are; stage-indexed counting as life.lp does) - and the ground reached from
the start kept, as a tabled `min` distance (the engine's graph path: 0.12 s a level, against 1.5 s
for a plain flood fill). Terrain from levels.lp (`lay/5`, `terrain_def/2`, `terrain_kind/2`): ice
(slides: a step carries on, up to twelve squares; event `slid(N)`), deep snow (slow: a step into it
lost on odd turns, event `wade`; monsters in it act every other turn). A roster (`roster/3`: spiders
and kobolds, a few rats, no fire beetles). The page: the world's name in the header, its arrival line
in the log, ice and snow as 16 x 16-dot pictures (vaults_dots.py: `t_<kind>`, by the portraits
session; one for each terrain kind to come), snow falling where you see (a swarm). The fight
lab's model learned the ground (check.py: 0 of 281 turns differ); rooms.json carries it. pdl: a view
page is served with root links (`/static/...`), so `/app/GROUP/NAME/NAME.view.html` works
(play_vaults.sh's address had gone blank). Found: `between(-R, R, X)` yielded nothing in the engine.

**Arithmetic terms given to built-ins** (2026-12-01). `between(-R, R, X)` gave an empty relation:
the parser reads `-R` as the term `-(R)` (as Prolog does) and between/3 failed on a non-integer
bound, silently. SWI-Prolog raises a type error; pdl now refuses it too, with the line and the fix
(`N is -R` first): when the rule is parsed for a term with an arithmetic functor given to a numeric
built-in (`builtins.NUMERIC`: between/3, succ/2, plus/3, numlist/3; `parser._check_calls`), and as it
runs for a ground one (`builtins.numbers_only`). Other wrong types still fail, as before.
tests/test_builtins.py.

**Ice and snow, played** (2026-12-01). A slide picks up what lies on every square it crosses and
gathers the cinders near them (`crossed/2`: the move's end and the slide's squares), so sliding past
experience does not lose it. Snow packs (`terrain_kind(snow, packs)`): stepped on, it is trodden flat
for the rest of the level - a carried `trod/2` (vaults.view carries it), `laid/3` (as made),
`terrain/3` (now), `terrain1/3` (after the turn: the page draws it, so the snow goes as you step).

**The Root Forest: level 3** (2026-12-01). Glades by the caves recipe (wider caverns, rougher, a
step less of the automaton), trees in clumps (`blocks`, `opaque`: never floor, never on a path) and
undergrowth (`opaque`: walked through, not seen through). The floor is now always what is reached
from the start past blocking ground (`reached_sq/2`, a tabled `min` distance: the engine's graph
path; free where nothing blocks). Sight is a line wherever opaque ground lies (`veiled/4`: a
square strictly between viewer and square is opaque) - monsters behind trees do not see you either.
A roster: skeletons, spiders, ghouls. The page: no walls in the forest - the squares round what you
see that are not floor are drawn as trees (`edge_drawn/2`, `rim/3`, the portraits session's t_tree);
undergrowth by its picture; "The trees stand too close" on a bump. 0.28 s a level; a turn there
60-75 ms (20-30 elsewhere). The fight lab's model carries trodden snow (`State.trod`); check.py:
0 of 249 turns differ; rooms.json regenerated. A name clash (`open_sq`, already the big monsters')
made the program unstratifiable at first: a new predicate's name is worth a grep.

**The Drowned Halls: level 4** (2026-12-01). The rooms recipe on a lake: halls (pillared many of
them) as islands, the paths between them bridges (`on_paths(drowned_halls, bridge)`: every path
square outside a room; narrow by width - no ogre crosses), warm pools in the halls (water: blocks),
steam (opaque, walked through) - drawn as vapour rising (a swarm: it has no picture). A roster:
ghouls, skeletons, ogres. The page's edge is one rule now: a square beside seen floor that is not
floor is a picture of its kind - laid there, or the world's edge (forest: trees; halls: the lake;
not inside a room's box: pillars keep wall lines) - and the rest wall lines; the bump says water.
0.09 s a level, 8-25 ms a turn. Fight lab: 0 of 251 turns differ; rooms.json regenerated.

**The Ember Hall: level 5** (2026-12-01). Rooms, rock walls, and lava laid through the halls
(blocks; `burns_near`: the hero ending a move beside it is burnt for 1, no guard - `scorched/1`,
event `burnt(D)`, the page's float and fire sound; the fight lab's model too). A roster: wraiths,
ogres, a ghoul, a skeleton. What blocks is now never laid beside a cell's middle either (the warden
stands beside the ember), and ground that does not block only where the floor is reached (`laid/3`:
undergrowth had been laid in a pocket trees walled off). 0.08 s a level, 21-26 ms a turn. Fight lab:
0 of 402 turns differ; rooms.json regenerated. The five worlds now each have their landscape,
terrain, roster, plates and (four of five) music; set pieces (plan step 4) are next.

**A debug menu for Ember Vaults** (2026-12-01). On the title screen, typing the word "debug" opens
it (a word, not a key: nothing pressed by mistake, and any browser can type it): five buttons, one
per level and world, keys 1-5 (the hero keys 1-3 are off while it is open), Escape shuts it. A level
starts a new game there as a knight of level k + 1: the hit points and experience of one who got
there, a gift owed for each level gained, chosen at once (vaults.lp: `warp/1`, a once-input of the
page; `start_lvl/1`; `lvl1/1` on a fresh game, so the gifts are offered on the first step). A new
game after it is a normal one. tests/test_view.py.

**Light in Ember Vaults** (2026-12-01). Sight is limited by light (the user's choice): what is in
view is seen where at least 15 of 100 falls, else within the viewer's own light (2; Lydia 3: her
shuriken reaches 3; a hand torch 5; the Light spell 6), and monsters notice the hero the same way.
Sources are data (levels.lp `light_def/7`: radius, power, colour, flicker): wall torches in most
cellar rooms, aurora over a quarter of the Frost Caves' caverns (and its glow of ice and snow, gone
where snow is trodden), the Root Forest's fungus (undergrowth), the Drowned Halls' glowing fish (a
carried `fish/3`, swimming near home), lava, fire beetles while they live, the ember. The light map
is computed in Datalog (`lc/5` with a line of sight, summed per square: `light/3`, `light_rgb/6`)
from the turn's starting state - apart from the hero's move, which would make a cycle - and the page
draws it as additive, smooth, fading `cells` layers (view.js gained `style(Layer, flicker, F)`); a
desktop renderer can read the same numbers. A hand torch (Brannoc: the characters session adds the
ware; O holds it up - the knight's shield then on his back) and the wizard's Light spell (V; 2 a
rest; 100 turns; the weakest - rat, kobold, beetle - flee within it but strike in reach). Aurora
drawn as rising green and violet curtains (swarms). Found and fixed on the way: the debug menu's
`typed/1` broke the page event `typed/3` (the talk box): a name used with two arities is split into
name/arity predicates (parser.by_arity), and facts set by the bare name went nowhere - Engine.set_facts
and set_from now give them to the predicate of their arity (tests/test_engine.py), so a view's own
p/1 and an event p/3 live side by side, as in Prolog. tests/test_light.py.

**Sight along a line of sight** (2026-12-02). The user: a torch-lit room went completely dark the
moment the hero stepped into the corridor - sight was "the same room, or two squares", and the page
drew light only on what was seen this turn. Now a square is seen if it is lit enough (or within the
viewer's own light), at most 12 off, with a clear line of sight (rock and opaque ground block: one
`veiled/4` for both) - the lit room is seen through its door; and the page keeps a faint glow (16 %)
on what was seen but is not now. More monsters notice the hero from afar in lit places; the sound
test's walk moved to seed 18. Turns: no slower (the forest faster).

**The aurora, again** (2026-12-02). The swarm streaks looked "like balloons at a children's party";
the user wants it subtle - a nice effect that gives some light, nothing more. view.js gained
`curtain(R, Id, X0, Y, X1, H)`: thin rays from a swaying line, green at the foot fading to violet,
waves of brightness running along, added as light into the bloom; the vaults view hangs one faint
curtain (alpha 0.32, speed 0.6, 2.2 squares high) across each aurora cavern in sight, over the light
map's teal glow. Checked by rendering a frame of the same formula (PIL), not in the game page.

**Light without blocks** (2026-12-02). The user's screenshots: a bright 3x3 block in the forest,
the fish's light a hard rectangle on the shore, a dark corner square in a torch-lit cellar. Causes:
light only on floor squares (a fish in the lake lit two shore squares), only on squares bright enough
to see (the glow cut off at the threshold), seen and remembered drawn as separate layers, light
summed and capped (fungus thickets saturating), a wall torch shining from the wall (rays to the top
row rounded through rock). Fixes, general: liquid (water, lava, the lake) carries light and sight;
`glow_seen/2` - any light in line of sight - is what the page draws, remembered squares at 35 % in
the same raster, a padding ring; a soft tone curve; a wall torch's light from the square below it;
fish radius 4, power 70; the aurora spilling 4 squares past its cavern. And view.js gained
`style(Layer, soften, R)`: a raster sampled four times a cell (bilinear), box-blurred twice each way
(near a Gaussian), with a margin - light is smooth on every level. Checked by rendering the page's
own cells the same way (PIL), not in the game page. The map's camera then zoomed in a quarter
(26 x 18 squares to 21 x 14.5), as asked.

**A step, faster** (2026-12-02). The user: "very sluggish when moving quickly". Measured as the page
asks (delta, columns): 160-330 ms a step, of which the rules were ~50. The rest: (1) pdl web waited
up to 0.1 s at the end of every step for a program beside still building in the background (Lydia's
talk, ~20 s, marked wanted from level 1 on) and answered "later", so the page asked again at once -
every step ran twice. Now a building program holds nothing up (a step that needs it waits where it
uses it, _wait_sub), and a background build runs its program once (its strata planned) so the first
step that uses it does not stall (812 -> 212 ms). (2) Ember Vaults' dice were one relation, rnd/2:
each turn's new rolls changed it, and the run cache recomputed everything rolled from it - the
cave automaton five times a step. The level's rolls are now lrnd/2 (lkey_any/1), the turn's rnd/2.
Now a step: 65 ms (levels 1, 3, 4, 5) to 113 ms (level 2, with Lydia's rules), answers 4-20 KB.

**Programs beside in worker processes** (2026-12-02). Asked by the user: the talking characters'
programs (Brannoc, Lydia: 7 MB of text, ~1 GB, ~9 s to build) now live in a worker process each
(pdl/web/worker.py: EngineProxy - arity, set_facts, tuples, run, carry, set_from, versions,
advance, restart, asks; one pipe message each, rows as tuples). The server's _build_sub makes one
for a background build on the CPU; _give, _sync (fingerprints first, then only changed relations
cross), _advance (the step loop run in the worker), _restart and _asks speak to it. Live workers
are capped (PDL_WORKERS, default 4; 0: as before), the least recently used closed and its owner told
(_evicted: built again if needed). A step: ~56 ms steady; the first step that uses a new worker
~250 ms (its facts handed over). Also found: the user's "very choppy" in Safari is most likely the
figure renderer copying each figure's WebGL canvas into the 2D canvas (hundreds a frame; a GPU
readback each in Safari) - with the portraits session, which owns that renderer.

**Brannoc's quests and his life down here** (2026-12-03). The user asked for two quests and four
things he should say. `examples/games/vaults/brannoc_quest.lp` (by hand, included by brannoc.lp):
word patterns (one-, two-, three-, four-word phrases, apostrophes dropped, slang mapped: "u", "thy",
"whence"; a "not" or a promise just before a claim undoes it) choose one move a line at rank 0 by
urgency (the body or the thing in hand, a reward and the haggle, Corwin asked after, the kobolds
asked after, not yet, his life). Each move has three to ten wordings with {slots} (the stolen thing,
the sum in words, Corwin's gift by class), a fresh one each time. The game side (the quest agent's)
gives gfact stolen/q_kobolds/q_reward/has/gang/q_corwin and reads quest_move(kobolds, told |
agreed(N) | handed), quest_move(corwin, told | handed); his own haggling state is carried as bq/3.
A quest done lifts the attitude one level (att_ev 3.5); Corwin's quest opens at level 5 after the
kobolds. The memory got five groups for his life (bench/talk_memory/pa_life.jsonl) and 19 groups'
replies rewritten to the new canon (no way back up; he brews; the meat is never named); retrained:
held-out lines to the right group 51.8 %, right topic 78.0 % (was 51.1 / 76.7). The intent reader
was refined from its own weights (bench/talk_intents_refine.py, the 17,000-line corpus is gone):
heldout_brannoc 0.797 -> 0.797, heldout 0.816 -> 0.823, stress 0.659 -> 0.667. Stress: two rounds of
scripted players (26 personas, 672 lines, the game simulated between talks); round 2, written blind
after the round-1 fixes, first hit the rules with 111 of 323 lines answered wrongly and was fixed to
249 of 323 lines answered by the quest and life rules, 8 puzzled. Blind A/B on 8 round-2
conversations, old Brannoc against new: new preferred 8 of 8 (confidence 4-5). Open: the older
canon of Hollin (market day, the herb-wife's potions, bread down the hill) is still in ~40 memory
groups (vaults_lore.md, conflict 11).
