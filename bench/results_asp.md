clingo version 5.8.2 (single-threaded, default configuration, time limit 300 s) against pdl on
the same instances (`bench/bench_asp.py`, generators of `bench/np_problems.py`, seed 1). Times
in seconds; pdl: evaluation time, MPS second run (from `bench/results_np.md` where the instance
is a benchmark instance, else from the bench_asp run); clingo: wall clock including grounding.
Every finished answer agrees with the Python solution.

| problem | size | answer | pdl MPS | pdl CPU | ASP formulation | clingo | clingo result |
|---|---|---|---|---|---|---|---|
| subset sum | 300 items | True | 0.158 | 1.262 | guess & check (`#sum`) | 0.018 | ok |
| subset sum | 300 items | True | 0.158 | 1.262 | same DP, evaluated by gringo | 3.28 | ok |
| 0/1 knapsack | 300 items, capacity 5,000 | 8789 | 0.090 | 0.804 | guess & check (`#maximize`) | > 300 | best found 7,316, not proven |
| weighted late jobs | 300 jobs | 11761 | 0.076 | 0.526 | guess & check (`#maximize`) | > 300 | best found 10,840, not proven |
| TSP | 16 cities | 3842 | 0.057 | 0.150 | guess & check (`#minimize`) | > 300 | best found 4,025, not proven |
| TSP | 12 cities | 3620 | 0.029 | 0.021 | guess & check (`#minimize`) | 1.81 | ok |
| #Hamiltonian paths | 11 nodes | 19,760 | 0.021 | 0.008 | enumerate models | 0.108 | ok |
| #Hamiltonian paths | 15 nodes | 39,542,575 | 0.050 | 0.087 | enumerate models | > 300 | 4,215,257 counted |
| set cover | 20 elements, 80 sets | 5 | 0.227 | 3.829 | guess & check (`#minimize`) | 0.070 | ok |
| 3-colouring (bandwidth 5) | 20,000 vertices | colourable | 0.688 | 6.756 | guess & check | 0.234 | ok |
| 3-colouring (bandwidth 5) | 5,000 vertices | not colourable | 0.071 | 0.502 | guess & check | 0.067 | ok |
| max independent set (bandwidth 10) | 20,000 vertices | 6319 | 1.241 | 13.8 | guess & check (`#maximize`) | > 300 | best found 953, not proven |
| SAT (bandwidth 10) | 5,000 variables | satisfiable | 0.321 | 7.104 | guess & check | 0.080 | ok |
| SAT (bandwidth 10) | 5,000 variables | satisfiable | 0.321 | 7.104 | same DP, evaluated by gringo | 2.55 | ok |
