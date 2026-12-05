# pdl-core: the tuple path in Rust

PDL evaluates each stratum on one of several paths (`pdl/paths.py`). The tuple path, a
tuple at a time, is for a game's step, Prolog-like recursion and relations of a few rows. This
crate runs it natively. The Python engine stays the reference: the same plans
(`pdl/core_ir.py`), the same ids and the same model. The engine drives it through
`pdl/core.py`. Without the module, PDL runs in Python, as before.

What it runs: rules with terms (built and taken apart), built-in calls, findall and the body
aggregates (their tables folded here too: counts, sums, lists, sets, min and max with witnesses),
the standard order of terms (`@<` and the rest; `compare/3`, `msort/2`, `sort/2` and `keysort/2`
done here - atoms' and strings' texts mirrored from the symbol table), and aggregated heads - `min` and `max` (the best row per group, recursion too) and
`sum` (every derivation summed per group; in a recursion whose rules each read one atom of the
stratum, increments iterated to the fixpoint as the tensor path does, with its tolerance for
float sums and its error for cyclic counts). What stays on the tensor path
(`pdl/core_ir.py:why_not` says why): other head aggregates, a recursive sum with two atoms of its
stratum in one rule (derivation trees), weights and constraints, external predicates. The other
built-ins are Python's (strings and numbers formatted as Python does - duplicating them would be
large); their answers are kept from run to run (a built-in is a function of its arguments: the
same ids in, the same out, while the integer offset is the same).

A simulation's steps (`Engine.steps(carry, n)`, `CoreProgram.steps`) run here whole when every
stratum the carried states reach is Rust's: each step the states become their next states'
relations and the strata reading them run, with no Python between steps; a stratum's relation that
nobody holds any more is cleared and reused the next time it runs. A relation carried from Rust
(`Engine.carry`) stays itself: the next run's relation of those facts, no copy. New terms are made
here too: the symbol table's terms mirrored (`CoreTerms.sync`), new ones numbered here and written
to it in one batch before Python reads anything (`core.flush_terms`).

Rust is the default for what happens every step; Python keeps what happens once (parsing,
compiling, planning), the array paths (NumPy and torch, the GPU) and the built-in predicates
(they work on Python's values: duplicating them here would be large, not faster). Every step:

- A run in which only facts changed (a page's step, a game's step) skips the engine's
  preparation: the changed facts go to Rust as Rust relations and the Rust loop takes the last
  run's schedule (`Engine._quick_run`); when every stratum they reach is Rust's
  (`CoreProgram.reaches_engine`) it is one call with nothing asked of Python
  (`CoreProgram.steps` with the facts given). Detected each run: what the preparation decides -
  the strata, the facts' float and wide columns, the key width, the wanted predicates - must
  stand, else the run is the usual one.
- Facts made of a Rust relation (a carried state, a page's next state - `next_state_rel` - a
  program beside's input) view its rows (`CoreRel.view`, no copy), and the next run reads that
  relation itself. Base facts Rust asks for are handed over as Rust relations, made once a version.
- A page's scene: what changed since the last answer is found and encoded here
  (`CoreRel.diff_encoded`, `EncCache`: strings and terms encoded once).
- A program beside's facts from the view, and the view's from it (`Engine.set_from`): ids moved
  from one symbol table to the other here (`translate`, `IdMap`: each string or term met once).
- Fewer strata a step, detected: a negated projection (`\+ xm(I)` where `xm(I) :- xmove(I, _, _)`
  is xm's only rule) is a lookup in its source (`core_ir.projections`), and a Rust stratum's
  readers are what its plan reads; in a batch of steps a stratum no other reads and no next state
  is carried from is evaluated once, after the last step.

Build it into the Python environment PDL runs in (Rust from rustup, and maturin):

```bash
cd core && maturin develop --release
```

For the browser (Pyodide 0.27.7: the site's), with the toolchains Pyodide was built with -
Rust `nightly-2025-02-01` with the `wasm32-unknown-emscripten` target, Emscripten 3.1.58,
`pyodide-build` 0.30.9 and its cross-build environment 0.27.7 (`pyodide xbuildenv install 0.27.7`):

```bash
cd core && RUSTUP_TOOLCHAIN=nightly-2025-02-01 pyodide build
```

The wheel lands in `core/dist/`; `pdl web --export` puts it on the site (with `pdl_core.json`),
and the browser's worker loads it (`pdl/web/static/worker.js`). The site's workflow builds it;
without it, the site runs the tuple path in Python.

- `PDL_CORE=python`: leave the module out.
- `PDL_PATH=tuple|tensor|gpu|auto`, `%! path ...` and `%! realtime`: which path, per
  stratum (docs/language.md).
- `cargo run --release --bin spike DUMP.json`: run the strata of dumped Vaults moves
  (`python core/spike_dump.py DUMP.json 3`), check them against Python and time them.

Layout: `value.rs` (ids and arithmetic, as `pdl/small.py` and `pdl/arith.py`), `rel.rs`
(relations: flat rows, a hash set, hash indexes kept up to date), `eval.rs` (a stratum
compiled from the IR, its first passes and its worklist), `py.rs` (the Python module).
