torch 2.15.0; times in seconds (evaluation only; MPS: second run)

| problem | family | semiring / theory | size | answer | pdl mps s | Python s | Python solution | GPU-resident strata |
|---|---|---|---|---|---|---|---|---|
| TSP | subsets | (min, +) | 18 | 4009 | 0.166 | 0.409 | numpy Held–Karp | 2/2 |
| #Hamiltonian paths | subsets | counting | 18, 0.5 | 46400243319 | 0.118 | 0.066 | numpy DP over (set, end) | 1/2 |
| set cover | subsets | (min, +) | 23, 150, 0.12 | 5 | 8.720 | 10.6 | numpy BFS over covered sets | 2/2 |
| #exact cover | subsets | counting | 28, 1500, 4 | 54530216284839772 | 5.309 | 39.8 | numpy DP over covered sets | 1/2 |
| SAT (bandwidth w) | path decomposition | Boolean | 2000, 16, 1.0 | True | 4.071 | 8.413 | set DP over window assignments | 4/4 |
