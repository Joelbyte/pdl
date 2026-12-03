0/1 knapsack (`bench_knapsack.py`), wall seconds, 120 s limit. PLATO Datalog: `examples/lp/knapsack/knapsack.lp`, the (max, +) dynamic program (building the engine and evaluating). fastfd: `labeling([max(V)], Xs)`. CP-SAT: OR-tools 9.15. Every optimum is checked against a numpy dynamic program. Uncorrelated: the clpfd benchmark's formula; strongly correlated (Pisinger): profit = weight + 100, weights random in 1..1000; capacity half the total weight.

| instance | items | capacity | DP states | optimum | PLATO Datalog (mps) | PLATO Datalog (cpu) | fastfd | CP-SAT, 1 worker | CP-SAT, all cores |
|---|---|---|---|---|---|---|---|---|---|
| uncorrelated | 30 | 150 | 4,681 | 332 | 0.02 | 0.02 | 1.27 | 0.00 | 0.00 |
| uncorrelated | 100 | 500 | 50,601 | 1,114 | 0.04 | 0.13 | > 120 | 0.00 | 0.00 |
| uncorrelated | 300 | 1,500 | 451,801 | 3,326 | 0.09 | 0.33 | > 120 | 0.00 | 0.00 |
| uncorrelated | 1000 | 5,000 | 5,006,001 | 11,146 | 0.29 | 2.86 | — | 0.01 | 0.01 |
| strongly correlated | 30 | 7,416 | 229,927 | 9,416 | 0.05 | 0.06 | 43.56 | 0.00 | 0.00 |
| strongly correlated | 50 | 12,522 | 638,673 | 16,022 | 0.43 | 0.18 | > 120 | 0.00 | 0.00 |
| strongly correlated | 100 | 26,899 | 2,716,900 | 33,799 | 0.50 | 0.70 | > 120 | 0.01 | 0.01 |
| strongly correlated | 200 | 54,905 | 11,036,106 | 68,605 | 0.79 | 2.89 | > 120 | 0.03 | 0.02 |
