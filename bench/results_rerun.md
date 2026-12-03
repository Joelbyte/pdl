# Re-run of the recorded benchmarks (2026-11-22)

Every pdl time in the recorded results (`bench/results*.md`, `results_paradigms.jsonl`) measured
again on the same machine after the flow-field work (dense best tables, log-only relations,
merged launches, the run cache) and the web pages, and compared row by row. The recorded
files are kept as they were (they carry the SWI-Prolog, Soufflé, clingo and CP-SAT columns,
not re-run here); this file has the new pdl times. 218 times: 61 faster by more than
10%, 3 slower by more than 10% (+5 ms) - each of those a step of 0.01 s in a file that
prints two decimals (the first knapsack instance of a process also pays its start-up), within
the run-to-run spread.

The first re-run found regressions, all fixed before this one:

| what was slower | cause | fix |
|---|---|---|
| host-loop modes (`resident=False`, `fused=False`): TC 0.040 → 0.097 s, points-to 1.02 → 1.74 s | hybrid placement moved strata with millions of rows to the CPU at their tail (copying them) | a stratum moves down only while its relations hold at most 2^18 rows |
| TC doubling, host loop: 0.35 → 0.52 s | the insertion looked up every candidate in the relation, the fused kernels' rows (new already) too; and unpacked all candidates before dropping repeats | only other rows are looked up (once, distinct); many candidates compacted before unpacking |
| knapsack on MPS: 0.29 → 1.87 s (1000 items) | stage-indexed recursion (st(I, ..) from st(I - 1, ..)) split a monotone max recursion into 1000 stages, none GPU-resident | stages only where needed: negation, mixed aggregates, or counts that are read as values |
| 10-queens with sets, Steiner tree (CPU): 13-queens 0.69 → 1.10 s | a pass of filters compacted once at its end, so set and arithmetic operators ran on rows the filters had dropped | rows compacted before an operator if the filters dropped a quarter or more |
| SAT (bandwidth 10), MPS: 0.30 → 0.36 s | a one-pass stratum with a cross product was declined (threads would starve), though starting it from the other relation was fine | the planner tries the other first relations before declining; a large relation already resident costs nothing to load |
| #subset sum / #exact cover / #Hamiltonian paths, MPS | counting strata started on the CPU (hybrid) though the GPU-resident counting loop takes them | they start where that loop runs (asked before anything is loaded) |
| subset sum, partition, SAT, MPS (+10-20%) | heads sized for whole batches (the flow-field change) made hash lookups less cache-friendly | heads sized for a batch only after a batch has overflowed (or for log-only relations) |
| Fischer's zones (6 processes), MPS: 9.8 → 12.6 s | merged launches of heavy constraint kernels | rule kernels merged only in strata without constrained relations |
| SSSP benchmark crashed (index out of bounds) | a host-loop dense min table was sized from new candidates only, not the bests so far | sized over both (`tests/test_dense_best.py`) |
| `bench_maltsev.py` failed | janus does not return unbound variables: a "no" left the witness unbound | every output bound in every branch |

| results file | case | column | recorded | now | |
|---|---|---|---|---|---|
| results.md | TC random graph / 3,995 / 2,613,860 / 35 | pdl cpu | 0.208 | 0.207 |  |
| results.md | TC random graph / 3,995 / 2,613,860 / 35 | pdl mps-unfused | 0.058 | 0.049 |  |
| results.md | TC random graph / 3,995 / 2,613,860 / 35 | pdl mps-host | 0.04 | 0.038 |  |
| results.md | TC random graph / 3,995 / 2,613,860 / 35 | pdl mps | 0.037 | 0.028 | faster |
| results.md | TC chain (linear rule) / 999 / 499,500 / 1000 | pdl cpu | 0.476 | 0.511 |  |
| results.md | TC chain (linear rule) / 999 / 499,500 / 1000 | pdl mps-unfused | 0.868 | 0.514 | faster |
| results.md | TC chain (linear rule) / 999 / 499,500 / 1000 | pdl mps-host | 0.608 | 0.512 | faster |
| results.md | TC chain (linear rule) / 999 / 499,500 / 1000 | pdl mps | 0.159 | 0.036 | faster |
| results.md | TC chain (doubling rule) / 999 / 499,500 / 12 | pdl cpu | 5.291 | 5.351 |  |
| results.md | TC chain (doubling rule) / 999 / 499,500 / 12 | pdl mps-unfused | 0.772 | 0.832 |  |
| results.md | TC chain (doubling rule) / 999 / 499,500 / 12 | pdl mps-host | 0.346 | 0.367 |  |
| results.md | TC chain (doubling rule) / 999 / 499,500 / 12 | pdl mps | 0.087 | 0.084 |  |
| results.md | Same generation, binary tree / 2,046 / 1,396,054 / 11 | pdl cpu | 0.065 | 0.066 |  |
| results.md | Same generation, binary tree / 2,046 / 1,396,054 / 11 | pdl mps-unfused | 0.025 | 0.022 |  |
| results.md | Same generation, binary tree / 2,046 / 1,396,054 / 11 | pdl mps-host | 0.015 | 0.018 |  |
| results.md | Same generation, binary tree / 2,046 / 1,396,054 / 11 | pdl mps | 0.015 | 0.011 |  |
| results.md | Andersen points-to (synthetic) / 1,033,904 / 3,779,695 / 106 | pdl cpu | 7.723 | 7.461 |  |
| results.md | Andersen points-to (synthetic) / 1,033,904 / 3,779,695 / 106 | pdl mps-unfused | 1.971 | 1.805 |  |
| results.md | Andersen points-to (synthetic) / 1,033,904 / 3,779,695 / 106 | pdl mps-host | 1.024 | 0.932 |  |
| results.md | Andersen points-to (synthetic) / 1,033,904 / 3,779,695 / 106 | pdl mps | 0.541 | 0.52 |  |
| results.md | Triangles (non-recursive) / 599,504 / 4,628 / 1 | pdl cpu | 0.069 | 0.068 |  |
| results.md | Triangles (non-recursive) / 599,504 / 4,628 / 1 | pdl mps-unfused | 0.025 | 0.029 |  |
| results.md | Triangles (non-recursive) / 599,504 / 4,628 / 1 | pdl mps-host | 0.011 | 0.011 |  |
| results.md | Triangles (non-recursive) / 599,504 / 4,628 / 1 | pdl mps | 0.01 | 0.013 |  |
| results_counting.md | All-pairs path counts, 12 layers × 400, out-degree 3 / 13,173 / 3,692, | pdl mps | 0.067 | 0.064 |  |
| results_counting.md | Single-source path counts, 40 layers × 20,000, out-degree 2 / 1,559,96 | pdl mps | 0.031 | 0.027 |  |
| results_counting.md | Derivation trees (non-linear doubling rule), 10 layers × 300, out-degr | pdl mps | 0.292 | 0.281 |  |
| results_floats.md | Damped-walk visit probabilities, SF.cedge (single source, cyclic) / 44 | pdl mps | 0.038 | 0.034 |  |
| results_floats.md | Damped-walk visit probabilities, usroads (single source, cyclic) / 330 | pdl mps | 0.039 | 0.03 | faster |
| results_floats.md | Path probabilities, layered DAG 12 × 400, out-degree 3 (all pairs) / 1 | pdl mps | 0.072 | 0.066 |  |
| results_semiring.md | APSP, random graph (min, +) / 3,995 / 2,613,860 / 38 | pdl mps | 0.072 | 0.022 | faster |
| results_semiring.md | Widest paths, random graph (max, min) / 3,995 / 2,613,860 / 88 | pdl mps | 0.148 | 0.148 |  |
| results_semiring.md | SSSP, SF.cedge undirected (random weights) / 443,604 / 174,956 / 446 | pdl mps | 0.111 | 0.075 | faster |
| results_semiring.md | SSSP, usroads undirected (random weights) / 330,870 / 126,146 / 617 | pdl mps | 0.093 | 0.05 | faster |
| results_np.md | subset sum / pseudo-polynomial / Boolean / 300, 400 | pdl cpu s | 1.254 | 1.186 |  |
| results_np.md | subset sum / pseudo-polynomial / Boolean / 300, 400 | pdl mps s | 0.157 | 0.166 |  |
| results_np.md | partition / pseudo-polynomial / Boolean / 300, 400 | pdl cpu s | 1.532 | 1.407 |  |
| results_np.md | partition / pseudo-polynomial / Boolean / 300, 400 | pdl mps s | 0.17 | 0.172 |  |
| results_np.md | #subset sum / pseudo-polynomial / counting / 40, 3000 | pdl cpu s | 0.2 | 0.173 | faster |
| results_np.md | #subset sum / pseudo-polynomial / counting / 40, 3000 | pdl mps s | 0.05 | 0.043 |  |
| results_np.md | 0/1 knapsack / pseudo-polynomial / (max, +) / 300, 5000 | pdl cpu s | 0.836 | 0.687 | faster |
| results_np.md | 0/1 knapsack / pseudo-polynomial / (max, +) / 300, 5000 | pdl mps s | 0.093 | 0.088 |  |
| results_np.md | change making / pseudo-polynomial / (min, +) / 40, 100000 | pdl cpu s | 0.427 | 0.139 | faster |
| results_np.md | change making / pseudo-polynomial / (min, +) / 40, 100000 | pdl mps s | 0.062 | 0.038 | faster |
| results_np.md | weighted late jobs / pseudo-polynomial / (max, +) / 300, 60 | pdl cpu s | 0.525 | 0.456 | faster |
| results_np.md | weighted late jobs / pseudo-polynomial / (max, +) / 300, 60 | pdl mps s | 0.074 | 0.069 |  |
| results_np.md | TSP / subsets / (min, +) / 16 | pdl cpu s | 0.155 | 0.134 | faster |
| results_np.md | TSP / subsets / (min, +) / 16 | pdl mps s | 0.054 | 0.058 |  |
| results_np.md | #Hamiltonian paths / subsets / counting / 15, 0.5 | pdl cpu s | 0.088 | 0.087 |  |
| results_np.md | #Hamiltonian paths / subsets / counting / 15, 0.5 | pdl mps s | 0.049 | 0.042 |  |
| results_np.md | Steiner tree / subsets / (min, +) / 300, 8, 4 | pdl cpu s | 5.843 | 4.973 | faster |
| results_np.md | Steiner tree / subsets / (min, +) / 300, 8, 4 | pdl mps s | 0.136 | 0.135 |  |
| results_np.md | set cover / subsets / (min, +) / 20, 60, 0.15 | pdl cpu s | 3.846 | 0.569 | faster |
| results_np.md | set cover / subsets / (min, +) / 20, 60, 0.15 | pdl mps s | 0.215 | 0.142 | faster |
| results_np.md | #exact cover / subsets / counting / 20, 300, 4 | pdl cpu s | 0.372 | 0.296 | faster |
| results_np.md | #exact cover / subsets / counting / 20, 300, 4 | pdl mps s | 0.024 | 0.019 |  |
| results_np.md | sequencing with release times and deadlines / subsets / (min, max-plus | pdl cpu s | 0.25 | 0.107 | faster |
| results_np.md | sequencing with release times and deadlines / subsets / (min, max-plus | pdl mps s | 0.06 | 0.048 | faster |
| results_np.md | 3-colouring (bandwidth w) / path decomposition / CLP(FD) / 20000, 5, 0 | pdl cpu s | 6.723 | 7.064 |  |
| results_np.md | 3-colouring (bandwidth w) / path decomposition / CLP(FD) / 20000, 5, 0 | pdl mps s | 0.671 | 0.668 |  |
| results_np.md | max independent set (bandwidth w) / path decomposition / (max, +) / 20 | pdl cpu s | 16 | 14.3 | faster |
| results_np.md | max independent set (bandwidth w) / path decomposition / (max, +) / 20 | pdl mps s | 1.275 | 0.966 | faster |
| results_np.md | max cut (bandwidth w) / path decomposition / (max, +) / 20000, 10, 0.4 | pdl cpu s | 48.6 | 42.9 | faster |
| results_np.md | max cut (bandwidth w) / path decomposition / (max, +) / 20000, 10, 0.4 | pdl mps s | 18.5 | 2.887 | faster |
| results_np.md | SAT (bandwidth w) / path decomposition / Boolean / 5000, 10, 1.0 | pdl cpu s | 4.403 | 4.519 |  |
| results_np.md | SAT (bandwidth w) / path decomposition / Boolean / 5000, 10, 1.0 | pdl mps s | 0.329 | 0.322 |  |
| results_np.md | #SAT (bandwidth w) / path decomposition / counting / 60, 10, 1.0 | pdl cpu s | 0.059 | 0.054 |  |
| results_np.md | #SAT (bandwidth w) / path decomposition / counting / 60, 10, 1.0 | pdl mps s | 0.032 | 0.022 | faster |
| results_np_large.md | TSP / subsets / (min, +) / 18 | pdl mps s | 0.166 | 0.175 |  |
| results_np_large.md | #Hamiltonian paths / subsets / counting / 18, 0.5 | pdl mps s | 0.118 | 0.109 |  |
| results_np_large.md | set cover / subsets / (min, +) / 23, 150, 0.12 | pdl mps s | 8.72 | 5.752 | faster |
| results_np_large.md | #exact cover / subsets / counting / 28, 1500, 4 | pdl mps s | 5.309 | 5.215 |  |
| results_np_large.md | SAT (bandwidth w) / path decomposition / Boolean / 2000, 16, 1.0 | pdl mps s | 4.071 | 3.705 |  |
| results_parser.md | 2000 / 11133 / 835 / pdl / cpu | s | 0.062 | 0.063 |  |
| results_parser.md | 2000 / 11133 / 835 / pdl / mps | s | 0.127 | 0.117 |  |
| results_parser.md | 8000 / 44662 / 3323 / pdl / cpu | s | 0.171 | 0.16 |  |
| results_parser.md | 8000 / 44662 / 3323 / pdl / mps | s | 0.213 | 0.187 |  |
| results_parser.md | 32000 / 178700 / 13296 / pdl / cpu | s | 0.559 | 0.54 |  |
| results_parser.md | 32000 / 178700 / 13296 / pdl / mps | s | 0.333 | 0.303 |  |
| results_demand.md | 2000 nodes, 2600 edges / 20 | complete model (ms) | 119 | 123 |  |
| results_demand.md | 2000 nodes, 2600 edges / 20 | demand, one call at a time (ms) | 282 | 219 | faster |
| results_demand.md | 2000 nodes, 2600 edges / 20 | demand, gpu_batch (ms) | 15 | 14 |  |
| results_demand.md | 20000 nodes, 22000 edges / 50 | complete model (ms) | 264 | 267 |  |
| results_demand.md | 20000 nodes, 22000 edges / 50 | demand, one call at a time (ms) | 579 | 464 | faster |
| results_demand.md | 20000 nodes, 22000 edges / 50 | demand, gpu_batch (ms) | 31 | 33 |  |
| results_demand.md | 20000 nodes, 22000 edges / 500 | complete model (ms) | 292 | 307 |  |
| results_demand.md | 20000 nodes, 22000 edges / 500 | demand, one call at a time (ms) | 6979 | 5542 | faster |
| results_demand.md | 20000 nodes, 22000 edges / 500 | demand, gpu_batch (ms) | 228 | 241 |  |
| results_demand.md | binary, depth 12 (4,095 nodes) / 200 | complete model (ms) | 98 | 68 | faster |
| results_demand.md | binary, depth 12 (4,095 nodes) / 200 | demand, gpu_batch (ms) | 28 | 28 |  |
| results_demand.md | binary, depth 15 (32,767 nodes) / 500 | demand, gpu_batch (ms) | 235 | 227 |  |
| results_demand.md | binary, depth 17 (131,071 nodes) / 500 | demand, gpu_batch (ms) | 1065 | 861 | faster |
| results_knapsack.md | uncorrelated / 30 / 150 / 4,681 | PLATO Datalog (mps) | 0.02 | 0.03 | slower |
| results_knapsack.md | uncorrelated / 30 / 150 / 4,681 | PLATO Datalog (cpu) | 0.02 | 0.02 |  |
| results_knapsack.md | uncorrelated / 100 / 500 / 50,601 | PLATO Datalog (mps) | 0.04 | 0.05 | slower |
| results_knapsack.md | uncorrelated / 100 / 500 / 50,601 | PLATO Datalog (cpu) | 0.13 | 0.07 | faster |
| results_knapsack.md | uncorrelated / 300 / 1,500 / 451,801 | PLATO Datalog (mps) | 0.09 | 0.09 |  |
| results_knapsack.md | uncorrelated / 300 / 1,500 / 451,801 | PLATO Datalog (cpu) | 0.33 | 0.31 |  |
| results_knapsack.md | uncorrelated / 1000 / 5,000 / 5,006,001 | PLATO Datalog (mps) | 0.29 | 0.26 |  |
| results_knapsack.md | uncorrelated / 1000 / 5,000 / 5,006,001 | PLATO Datalog (cpu) | 2.86 | 2.47 | faster |
| results_knapsack.md | strongly correlated / 30 / 7,416 / 229,927 | PLATO Datalog (mps) | 0.05 | 0.05 |  |
| results_knapsack.md | strongly correlated / 30 / 7,416 / 229,927 | PLATO Datalog (cpu) | 0.06 | 0.06 |  |
| results_knapsack.md | strongly correlated / 50 / 12,522 / 638,673 | PLATO Datalog (mps) | 0.43 | 0.06 | faster |
| results_knapsack.md | strongly correlated / 50 / 12,522 / 638,673 | PLATO Datalog (cpu) | 0.18 | 0.15 | faster |
| results_knapsack.md | strongly correlated / 100 / 26,899 / 2,716,900 | PLATO Datalog (mps) | 0.5 | 0.14 | faster |
| results_knapsack.md | strongly correlated / 100 / 26,899 / 2,716,900 | PLATO Datalog (cpu) | 0.7 | 0.59 | faster |
| results_knapsack.md | strongly correlated / 200 / 54,905 / 11,036,106 | PLATO Datalog (mps) | 0.79 | 0.3 | faster |
| results_knapsack.md | strongly correlated / 200 / 54,905 / 11,036,106 | PLATO Datalog (cpu) | 2.89 | 2.56 | faster |
| results_maltsev.md | siggers / x <= y, D = 5 / 50,625 / 505 | GPU build s | 0.06 | 0.05 |  |
| results_maltsev.md | wnu3 / x <= y, D = 5 / 3,375 / 85 | GPU build s | 0.03 | 0.02 | faster |
| results_maltsev.md | majority / x <= y, D = 5 / 3,375 / 125 | GPU build s | 0.03 | 0.02 | faster |
| results_maltsev.md | siggers / x <= y, D = 7 / 614,656 / 2,065 | GPU build s | 0.34 | 0.27 | faster |
| results_maltsev.md | wnu3 / x <= y, D = 7 / 21,952 / 259 | GPU build s | 0.04 | 0.03 | faster |
| results_maltsev.md | majority / x <= y, D = 7 / 21,952 / 343 | GPU build s | 0.03 | 0.04 | slower |
| results_maltsev.md | minority / x + y = z over (Z_2)^2 / 4,096 / 64 | GPU build s | 0.03 | 0.02 | faster |
| results_maltsev.md | maltsev / x + y = z over (Z_2)^2 / 4,096 / 64 | GPU build s | 0.03 | 0.02 | faster |
| results_maltsev.md | majority / x + y = z over (Z_2)^2 / 4,096 / 64 | GPU build s | 0.03 | 0.02 | faster |
| results_maltsev.md | siggers / binary, D = 4, 8 tuples / 4,096 / 196 | GPU build s | 0.04 | 0.03 | faster |
| results_maltsev.md | siggers / binary, D = 4, 12 tuples / 20,736 / 196 | GPU build s | 0.04 | 0.04 |  |
| results_maltsev.md | siggers / binary, D = 5, 15 tuples / 50,625 / 505 | GPU build s | 0.06 | 0.05 |  |
| results_maltsev.md | siggers / binary, D = 6, 20 tuples / 160,000 / 1,086 | GPU build s | 0.1 | 0.1 |  |
| results_maltsev.md | siggers / binary, D = 6, 30 tuples / 810,000 / 1,086 | GPU build s | 0.42 | 0.32 | faster |
| results_maltsev.md | wnu3 / ternary, D = 3, 14 tuples / 2,744 / 15 | GPU build s | 0.03 | 0.02 | faster |
| results_maltsev.md | majority / ternary, D = 3, 14 tuples / 2,744 / 27 | GPU build s | 0.03 | 0.02 | faster |
| results_maltsev.md | wnu3 / ternary, D = 4, 30 tuples / 27,000 / 40 | GPU build s | 0.05 | 0.03 | faster |
| results_maltsev.md | majority / ternary, D = 4, 30 tuples / 27,000 / 64 | GPU build s | 0.03 | 0.03 |  |
| results_maltsev.md | wnu3 / ternary, D = 5, 60 tuples / 216,000 / 85 | GPU build s | 0.1 | 0.09 |  |
| results_maltsev.md | majority / ternary, D = 5, 60 tuples / 216,000 / 125 | GPU build s | 0.13 | 0.11 | faster |
| results_paradigms.jsonl | count all solutions / 10 / sets + counting semiring | pdl cpu | 0.0309345 | 0.0248146 |  |
| results_paradigms.jsonl | count all solutions / 10 / sets + counting semiring | pdl mps | 0.0363389 | 0.0350832 |  |
| results_paradigms.jsonl | count all solutions / 10 / list terms, complete | pdl cpu | 0.0869404 | 0.074697 |  |
| results_paradigms.jsonl | count all solutions / 10 / list terms, complete | pdl mps | 0.0514934 | 0.0489881 |  |
| results_paradigms.jsonl | count all solutions / 10 / list terms, on demand | pdl cpu | 0.317583 | 0.289918 |  |
| results_paradigms.jsonl | count all solutions / 10 / list terms, on demand | pdl mps | 0.243825 | 0.21581 |  |
| results_paradigms.jsonl | count all solutions / 12 / sets + counting semiring | pdl cpu | 0.312613 | 0.262457 | faster |
| results_paradigms.jsonl | count all solutions / 12 / sets + counting semiring | pdl mps | 0.138801 | 0.139423 |  |
| results_paradigms.jsonl | count all solutions / 12 / list terms, complete | pdl cpu | 1.4721 | 1.43391 |  |
| results_paradigms.jsonl | count all solutions / 12 / list terms, complete | pdl mps | 0.434605 | 0.42609 |  |
| results_paradigms.jsonl | count all solutions / 12 / list terms, on demand | pdl cpu | 7.09012 | 6.64848 |  |
| results_paradigms.jsonl | count all solutions / 13 / sets + counting semiring | pdl cpu | 1.88815 | 1.68939 | faster |
| results_paradigms.jsonl | count all solutions / 13 / sets + counting semiring | pdl mps | 0.687209 | 0.656086 |  |
| results_paradigms.jsonl | count all solutions / 13 / list terms, complete | pdl cpu | 9.21872 | 8.89954 |  |
| results_paradigms.jsonl | count all solutions / 13 / list terms, complete | pdl mps | 3.10677 | 2.87251 |  |
| results_paradigms.jsonl | BFS distances, whole space / 9!/2 / integer state (div/mod) | pdl cpu | 0.106354 | 0.0972317 |  |
| results_paradigms.jsonl | BFS distances, whole space / 9!/2 / 9 columns, 24 rules | pdl cpu | 0.140369 | 0.136914 |  |
| results_paradigms.jsonl | BFS distances, whole space / 9!/2 / integer state (div/mod) | pdl mps | 0.0998201 | 0.0975262 |  |
| results_paradigms.jsonl | BFS distances, whole space / 9!/2 / 9 columns, 24 rules | pdl mps | 0.0641593 | 0.0600416 |  |
| results_paradigms.jsonl | BFS distances, depth 14 / 14 / integer state (div/mod) | pdl cpu | 0.0120512 | 0.0122764 |  |
| results_paradigms.jsonl | BFS distances, depth 14 / 14 / list terms | pdl cpu | 1.08906 | 1.05548 |  |
| results_paradigms.jsonl | BFS distances, depth 17 / 17 / integer state (div/mod) | pdl cpu | 0.0195267 | 0.0184531 |  |
| results_paradigms.jsonl | BFS distances, depth 17 / 17 / list terms | pdl cpu | 2.82995 | 2.74534 |  |
| results_paradigms.jsonl | BFS distances, depth 17 / 17 / list terms | pdl mps | 1.60418 | 1.5799 |  |
| results_paradigms.jsonl | BFS distances, depth 20 / 20 / integer state (div/mod) | pdl cpu | 0.0329787 | 0.0315494 |  |
| results_paradigms.jsonl | BFS distances, depth 20 / 20 / list terms | pdl cpu | 9.47863 | 9.07908 |  |
| results_paradigms.jsonl | BFS distances, depth 20 / 20 / list terms | pdl mps | 3.48715 | 3.41982 |  |
| results_paradigms.jsonl | BFS distances, depth 22 / 22 / integer state (div/mod) | pdl cpu | 0.0488605 | 0.0461289 |  |
| results_paradigms.jsonl | BFS distances, depth 22 / 22 / list terms | pdl cpu | 16.3737 | 15.9537 |  |
| results_paradigms.jsonl | 2-call-site, 1-heap / 100 / contexts as columns | pdl cpu | 0.223198 | 0.218587 |  |
| results_paradigms.jsonl | 2-call-site, 1-heap / 100 / contexts as list terms | pdl cpu | 0.614352 | 0.590861 |  |
| results_paradigms.jsonl | 2-call-site, 1-heap / 100 / contexts as columns | pdl mps | 0.246325 | 0.231348 |  |
| results_paradigms.jsonl | 2-call-site, 1-heap / 100 / contexts as list terms | pdl mps | 0.629149 | 0.612239 |  |
| results_paradigms.jsonl | 2-call-site, 1-heap / 200 / contexts as columns | pdl cpu | 0.732793 | 0.725162 |  |
| results_paradigms.jsonl | 2-call-site, 1-heap / 200 / contexts as list terms | pdl cpu | 1.64354 | 1.60742 |  |
| results_paradigms.jsonl | 2-call-site, 1-heap / 200 / contexts as columns | pdl mps | 0.738064 | 0.725944 |  |
| results_paradigms.jsonl | 2-call-site, 1-heap / 200 / contexts as list terms | pdl mps | 1.66219 | 1.6336 |  |
| results_paradigms.jsonl | 3-call-site, 1-heap / 100 / contexts as list terms | pdl cpu | 0.778508 | 0.771847 |  |
| results_paradigms.jsonl | 3-call-site, 1-heap / 100 / contexts as list terms | pdl mps | 0.797333 | 0.783711 |  |
| results_paradigms.jsonl | nrev / 30 / list terms, on demand | pdl cpu | 0.253393 | 0.25165 |  |
| results_paradigms.jsonl | nrev / 30 / list terms, on demand | pdl mps | 0.317638 | 0.318784 |  |
| results_paradigms.jsonl | nrev / 60 / list terms, on demand | pdl cpu | 0.977208 | 0.950156 |  |
| results_paradigms.jsonl | nrev / 60 / list terms, on demand | pdl mps | 1.03363 | 1.02428 |  |
| results_paradigms.jsonl | hanoi with move list / 8 / list terms, on demand | pdl cpu | 0.299858 | 0.294897 |  |
| results_paradigms.jsonl | hanoi with move list / 11 / list terms, on demand | pdl cpu | 2.21273 | 2.16046 |  |
| results_paradigms.jsonl | hanoi with move list / 11 / list terms, on demand | pdl mps | 2.28678 | 2.30587 |  |
| results_paradigms.jsonl | tak(18, 12, 6) /  / integers, on demand | pdl cpu | 0.6242 | 0.589047 |  |
| results_paradigms.jsonl | deriv (van Roy) /  / terms + type tests, on demand | pdl cpu | 0.0213115 | 0.0209437 |  |
| results_paradigms.jsonl | strings reachable, length <= L / 12 / list terms, on demand (app/3) | pdl cpu | 0.614204 | 0.607656 |  |
| results_paradigms.jsonl | strings reachable, length <= L / 12 / list terms, complete (hand-made  | pdl cpu | 0.490464 | 0.487441 |  |
| results_paradigms.jsonl | strings reachable, length <= L / 16 / list terms, on demand (app/3) | pdl cpu | 1.63492 | 1.64908 |  |
| results_paradigms.jsonl | strings reachable, length <= L / 16 / list terms, complete (hand-made  | pdl cpu | 1.30631 | 1.29909 |  |
| results_paradigms.jsonl | strings reachable, length <= L / 20 / list terms, on demand (app/3) | pdl cpu | 4.36647 | 4.40599 |  |
| results_paradigms.jsonl | strings reachable, length <= L / 20 / list terms, complete (hand-made  | pdl cpu | 3.69032 | 3.69516 |  |
| results_paradigms.jsonl | counter /  / CLP dbm | pdl cpu | 0.0212618 | 0.0211342 |  |
| results_paradigms.jsonl | counter /  / CLP oct | pdl cpu | 0.0277648 | 0.0292625 |  |
| results_paradigms.jsonl | sync /  / CLP dbm | pdl cpu | 0.00230233 | 0.00227733 |  |
| results_paradigms.jsonl | sync /  / CLP oct | pdl cpu | 0.00306 | 0.00306671 |  |
| results_paradigms.jsonl | octagon /  / CLP oct | pdl cpu | 0.0420255 | 0.0428286 |  |
| results_paradigms.jsonl | wrap /  / CLP dbm | pdl cpu | 0.00432067 | 0.00426692 |  |
| results_paradigms.jsonl | wrap /  / CLP oct | pdl cpu | 0.00575796 | 0.00618575 |  |
| results_paradigms.jsonl | lock /  / CLP dbm | pdl cpu | 0.00205738 | 0.00218075 |  |
| results_paradigms.jsonl | lock /  / CLP oct | pdl cpu | 0.00276546 | 0.00287967 |  |
| results_paradigms.jsonl | zones, safety / 4 / CLP dbm | pdl cpu | 0.271054 | 0.279197 |  |
| results_paradigms.jsonl | zones, safety / 4 / CLP dbm | pdl mps | 0.0669034 | 0.0684394 |  |
| results_paradigms.jsonl | zones, safety / 5 / CLP dbm | pdl cpu | 6.8563 | 6.17275 |  |
| results_paradigms.jsonl | zones, safety / 5 / CLP dbm | pdl mps | 0.320449 | 0.323269 |  |
| results_paradigms.jsonl | zones, safety / 6 / CLP dbm | pdl mps | 9.79963 | 9.79574 |  |
| results_gpu_examples.md | 2x2x2 cube, all positions (BFS) /  / pdl / cpu | s | 3.527 | 3.275 |  |
| results_gpu_examples.md | 2x2x2 cube, all positions (BFS) /  / pdl / mps | s | 0.28 | 0.265 |  |
| results_gpu_examples.md | RTS flow field, side x side map / 1024 / pdl / cpu | s | 4.947 | 4.393 | faster |
| results_gpu_examples.md | RTS flow field, side x side map / 1024 / pdl / mps | s | 0.48 | 0.52 |  |
| results_gpu_examples.md | RTS flow field, side x side map / 512 / pdl / cpu | s | 1.467 | 1.335 |  |
| results_gpu_examples.md | RTS flow field, side x side map / 512 / pdl / mps | s | 0.186 | 0.142 | faster |
| results_gpu_examples.md | Smith-Waterman, read/window pairs / 100 / pdl / cpu | s | 2.772 | 2.16 | faster |
| results_gpu_examples.md | Smith-Waterman, read/window pairs / 100 / pdl / mps | s | 0.162 | 0.155 |  |
| results_gpu_examples.md | Smith-Waterman, read/window pairs / 300 / pdl / cpu | s | 7.193 | 5.546 | faster |
| results_gpu_examples.md | Smith-Waterman, read/window pairs / 300 / pdl / mps | s | 0.377 | 0.375 |  |
| results_gpu_examples.md | Graph500 kernels, R-MAT scale / 14 / pdl / cpu | s | 0.258 | 0.24 |  |
| results_gpu_examples.md | Graph500 kernels, R-MAT scale / 14 / pdl / mps | s | 0.119 | 0.094 | faster |
| results_gpu_examples.md | Graph500 kernels, R-MAT scale / 16 / pdl / cpu | s | 1.496 | 1.267 | faster |
| results_gpu_examples.md | Graph500 kernels, R-MAT scale / 16 / pdl / mps | s | 0.272 | 0.264 |  |
| results_gpu_examples.md | Game of Life, side x side (stages) / 1024 / pdl / cpu | s | 4.034 | 3.974 |  |
| results_gpu_examples.md | Game of Life, side x side (stages) / 1024 / pdl / mps | s | 2.188 | 2.165 |  |
| results_gpu_examples.md | Game of Life, side x side (stages) / 256 / pdl / cpu | s | 0.693 | 0.691 |  |
| results_gpu_examples.md | Game of Life, side x side (stages) / 256 / pdl / mps | s | 0.457 | 0.459 |  |
| results_gpu_examples.md | Chomp solved, n x n board (stages) / 10 / pdl / cpu | s | 5.643 | 5.203 |  |
| results_gpu_examples.md | Chomp solved, n x n board (stages) / 10 / pdl / mps | s | 2.023 | 2.016 |  |
| results_gpu_examples.md | Chomp solved, n x n board (stages) / 8 / pdl / cpu | s | 0.415 | 0.29 | faster |
| results_gpu_examples.md | Chomp solved, n x n board (stages) / 8 / pdl / mps | s | 0.33 | 0.327 |  |

