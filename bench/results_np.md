torch 2.15.0; times in seconds (evaluation only; MPS: second run)

| problem | family | semiring / theory | size | answer | pdl cpu s | pdl mps s | Python s | Python solution | GPU-resident strata |
|---|---|---|---|---|---|---|---|---|---|
| subset sum | pseudo-polynomial | Boolean | 300, 400 | True | 1.254 | 0.157 | 0.000 | big-integer bitset DP | 2/2 |
| partition | pseudo-polynomial | Boolean | 300, 400 | True | 1.532 | 0.170 | 0.000 | big-integer bitset DP | 2/2 |
| #subset sum | pseudo-polynomial | counting | 40, 3000 | 77704975 | 0.200 | 0.050 | 0.018 | list DP | 1/2 |
| 0/1 knapsack | pseudo-polynomial | (max, +) | 300, 5000 | 8789 | 0.836 | 0.093 | 0.002 | numpy DP | 2/2 |
| change making | pseudo-polynomial | (min, +) | 40, 100000 | 251 | 0.427 | 0.062 | 0.061 | list DP | 2/2 |
| weighted late jobs | pseudo-polynomial | (max, +) | 300, 60 | 11761 | 0.525 | 0.074 | 0.001 | numpy DP | 2/2 |
| TSP | subsets | (min, +) | 16 | 3842 | 0.155 | 0.054 | 0.091 | numpy Held–Karp | 2/2 |
| #Hamiltonian paths | subsets | counting | 15, 0.5 | 39542575 | 0.088 | 0.049 | 0.009 | numpy DP over (set, end) | 1/2 |
| Steiner tree | subsets | (min, +) | 300, 8, 4 | 284 | 5.843 | 0.136 | 0.066 | Dreyfus–Wagner + Dijkstra | 2/2 |
| set cover | subsets | (min, +) | 20, 60, 0.15 | 5 | 3.846 | 0.215 | 0.201 | numpy BFS over covered sets | 2/2 |
| #exact cover | subsets | counting | 20, 300, 4 | 514749929 | 0.372 | 0.024 | 0.031 | numpy DP over covered sets | 1/2 |
| sequencing with release times and deadlines | subsets | (min, max-plus) | 18 | 161 | 0.250 | 0.060 | 0.011 | numpy DP over job sets | 2/2 |
| 3-colouring (bandwidth w) | path decomposition | CLP(FD) | 20000, 5, 0.12 | True | 6.723 | 0.671 | 3.449 | dict DP over window colourings | 2/2 |
| max independent set (bandwidth w) | path decomposition | (max, +) | 20000, 10, 0.4 | 6319 | 16.0 | 1.275 | 0.173 | dict DP over window states | 2/2 |
| max cut (bandwidth w) | path decomposition | (max, +) | 20000, 10, 0.4 | 57669 | 48.6 | 18.5 | 8.403 | dict DP over window states | 2/2 |
| SAT (bandwidth w) | path decomposition | Boolean | 5000, 10, 1.0 | True | 4.403 | 0.329 | 0.605 | set DP over window assignments | 4/4 |
| #SAT (bandwidth w) | path decomposition | counting | 60, 10, 1.0 | 9313731012256 | 0.059 | 0.032 | 0.008 | dict DP over window assignments | 3/4 |
