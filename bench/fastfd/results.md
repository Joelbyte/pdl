Seconds, 120 s limit. clpfd and fastfd: CPU time (SWI-Prolog 10.0.2, `run.pl`). CP-SAT: OR-tools 9.15 (`ortools_bench.py`), wall time including building the model, with one worker and with the default (all 15 cores; enumerating all solutions needs one worker). Same formulations in all three.

| problem | clpfd | **fastfd** | CP-SAT, 1 worker | CP-SAT, 15 workers |
|---|---|---|---|---|
| 8 queens, all 92 solutions | 0.012 | **0.001** | 0.048 | — |
| 10 queens, all 724 solutions | 0.198 | **0.007** | 0.700 | — |
| 12 queens, all 14,200 solutions | 4.911 | **0.177** | 15.2 | — |
| 13 queens, all 73,712 solutions | 26.891 | **0.986** | 100.8 | — |
| 30 queens, first solution (ff) | 0.006 | **0.002** | 0.048 | 0.063 |
| 100 queens, first solution (ff) | 0.066 | **0.027** | 2.756 | 1.542 |
| sudoku "platinum blonde" (all_distinct) | 0.021 | **0.001** | 0.006 | 0.019 |
| SEND+MORE=MONEY, 200 times | 0.035 | **0.004** | 0.070 | 0.427 |
| magic square 4x4 (ff) | 0.002 | **0.000** | 0.018 | 0.015 |
| magic square 5x5 (ff) | 0.112 | **0.002** | 0.046 | 0.020 |
| Golomb ruler, 7 marks, optimal (min) | 0.110 | **0.003** | 0.007 | 0.005 |
| Golomb ruler, 8 marks, optimal (min) | 1.206 | **0.027** | 0.032 | 0.037 |
| Langford pairs n = 8, all 300 | 0.495 | **0.009** | 0.040 | — |
| 0/1 knapsack, 30 items, optimal (max) | 99.123 | **1.326** | 0.001 | 0.002 |
| job shop ft06, optimal makespan 55 (cumulative) | > 120 | **0.002** | 0.003 | 0.004 |
