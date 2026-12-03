torch 2.15.0; times in seconds (evaluation only; MPS: second run) (CPU column: the run before the overhead cuts; that path is unchanged)

| problem | family | semiring / theory | size | answer | pdl cpu s | pdl mps s | Python s | Python solution | GPU-resident strata |
|---|---|---|---|---|---|---|---|---|---|
| 0/1 knapsack (tables) | semiring tables | (max, +) × FD | 300, 5000 | 8789 | 0.363 | 0.035 | 0.002 | numpy DP | 1/2 |
| #subset sum (tables) | semiring tables | counting × FD | 40, 3000 | 77704975 | 0.045 | 0.010 | 0.001 | numpy DP | 1/2 |
| change making (tables) | semiring tables | (min, +) × FD | 40, 100000 | 251 | 5.061 | 0.049 | 0.060 | list DP | 1/2 |
| max independent set (tables) | semiring tables | (max, +) × FD | 20000, 10, 0.4 | 6319 | 226.4 | 0.112 | 0.089 | numpy DP over all window states | 1/2 |
| max cut (tables) | semiring tables | (max, +) × FD | 20000, 10, 0.4 | 57669 | 251.9 | 0.146 | 0.150 | numpy DP over all window states | 1/2 |
