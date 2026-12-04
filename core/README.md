# pdl-core: the tuple path in Rust

PDL evaluates each stratum on one of several paths (`pdl/paths.py`). The tuple path, a
tuple at a time, is for a game's step, Prolog-like recursion and relations of a few rows. This
crate runs it natively. The Python engine stays the reference: the same plans
(`pdl/core_ir.py`), the same ids and the same model. The engine drives it through
`pdl/core.py`, and falls back to `pdl/small.py` for what the Rust path cannot run yet (terms,
built-in calls, collect, aggregated heads). Without the module, PDL runs in Python, as before.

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
