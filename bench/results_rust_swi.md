pdl's tuple path in Rust vs. SWI-Prolog version 10.0.2 for arm64-darwin (tabling), arm64 Darwin; milliseconds, evaluation only, best of 5 (`python bench/bench_rust_swi.py`).

| benchmark | answer | same in SWI | strata in Rust | pdl (Rust) ms | SWI-Prolog ms | pdl vs SWI |
|---|---|---|---|---|---|---|
| transitive closure, random graph (400 nodes, 800 edges) | 101,810 | ✓ | 1/1 | 9.1 | 34.4 | 3.8x faster |
| same generation, binary tree (depth 9, 1023 nodes) | 348,502 | ✓ | 1/1 | 16.9 | 1677.3 | 99.0x faster |
| flow field: walking distance on a grid (120 x 80, 7710 open cells), min | 779,795 | ✓ | 1/1 | 3.4 | 18.8 | 5.5x faster |
| all-pairs shortest paths, random weighted graph (150 nodes, 600 edges), min | 667,132 | ✓ | 1/1 | 14.9 | 62.2 | 4.2x faster |
| all-pairs path counts, layered DAG (12 x 60, out-degree 3, 1980 edges), sum | 23,913,720 | ✓ | 1/1 | 36.9 | 1341.1 | 36.3x faster |
| every path as a list, layered DAG (9 x 12, out-degree 3, 288 edges), terms | 176,976 | ✓ | 1/1 | 118.7 | 125.9 | 1.1x faster |
| Fibonacci numbers mod 1000003, up to 20000 (arithmetic, two recursive atoms) | 174,568 | ✓ | 2/2 | 6.5 | 36.1 | 5.6x faster |

**A game's loop: 1000 steps** (monsters chase a hero round a cave with walls; a caught one goes back to its start). pdl evaluates every step - the step's rules derive the next state, which becomes the state - two ways: `Engine.steps(carry, n)`, the loop in Rust (each step's strata there, the states moved there; nothing declared: Rust takes the loop when every stratum the carried states reach runs there), and a call a step, `Engine.carry` then `Engine.run()` from Python, as Ember Vaults steps (the strata in Rust, the loop and the carry here). SWI-Prolog: a recursive loop carrying the state as a term, `foldl` over the monster list. Python: the same game in plain Python (a list of tuples, the cave a set; no pdl). Best of 5; the same final state in all four.

| cave, monsters | pdl, loop in Rust | pdl, a call a step | SWI-Prolog | Python | pdl (Rust loop) vs SWI | vs Python | same |
|---|---|---|---|---|---|---|---|
| 32 x 20, 25 | 0.0068 ms | 0.0616 ms | 0.0044 ms | 0.0036 ms | 1.5x slower | 1.9x slower | ✓ |
| 64 x 40, 400 | 0.0537 ms | 0.1317 ms | 0.0759 ms | 0.0601 ms | 1.4x faster | 1.1x faster | ✓ |
| 96 x 60, 1500 | 0.1874 ms | 0.3079 ms | 0.2884 ms | 0.2391 ms | 1.5x faster | 1.3x faster | ✓ |

pdl's fixed cost a step - a program of one rule (`tick_next(T) :- tick(T0), T is T0 + 1.`): 0.0005 ms a step with the loop in Rust; 0.020 ms a call a step (0.014 the run, 0.006 the carry).
