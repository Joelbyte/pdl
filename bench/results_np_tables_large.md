torch 2.15.0; times in seconds (evaluation only; MPS: second run)

| problem | family | semiring / theory | size | answer | pdl mps s | Python s | Python solution | GPU-resident strata |
|---|---|---|---|---|---|---|---|---|
| 0/1 knapsack (tables) | semiring tables | (max, +) × FD | 200, 400000 | 10131 | 0.034 | 0.068 | numpy DP | 1/2 |
| #subset sum (tables) | semiring tables | counting × FD | 60, 40000 | 2800570175714 | 0.041 | 0.015 | numpy DP | 1/2 |
| max independent set (tables) | semiring tables | (max, +) × FD | 400, 18, 0.3 | 115 | 0.060 | 0.126 | numpy DP over all window states | 1/2 |
| max cut (tables) | semiring tables | (max, +) × FD | 400, 18, 0.3 | 1477 | 0.088 | 0.312 | numpy DP over all window states | 1/2 |
