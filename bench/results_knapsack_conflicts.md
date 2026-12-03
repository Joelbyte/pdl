0/1 knapsack with n/2 random conflicting pairs (`bench_knapsack_conflicts.py`), wall seconds, 120 s limit. GPU bound + fastfd: `examples/lp/knapsack_bound/knapsack_bound.pl` (the GPU's dynamic program without the conflicts bounds fastfd's branch and bound through element/3). Every solution is checked for feasibility, and all solvers that finish agree on the optimum.

| instance | items | conflicts | capacity | optimum | GPU bound + fastfd | fastfd alone | CP-SAT, 1 worker | CP-SAT, all cores |
|---|---|---|---|---|---|---|---|---|
| uncorrelated | 30 | 15 | 150 | 324 | 0.35 | 0.03 | 0.00 | 0.00 |
| uncorrelated | 60 | 30 | 300 | 634 | 94.46 | > 120 | 0.01 | 0.02 |
| uncorrelated | 100 | 50 | 500 | 1,040 | > 120 | > 120 | 0.01 | 0.01 |
| uncorrelated | 200 | 100 | 1,000 | 2,055 | > 120 | > 120 | 0.03 | 0.02 |
| strongly correlated | 20 | 10 | 4,748 | 5,947 | 0.90 | 0.01 | 0.00 | 0.00 |
| strongly correlated | 30 | 15 | 7,416 | 9,307 | 7.21 | 1.91 | 0.00 | 0.00 |
| strongly correlated | 40 | 20 | 9,806 | 12,306 | 104.04 | 70.04 | 0.01 | 0.04 |
| strongly correlated | 50 | 25 | 12,522 | 15,722 | > 120 | > 120 | 0.02 | 0.04 |
