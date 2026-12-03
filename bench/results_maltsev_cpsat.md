Deciding strong Maltsev conditions (`bench_maltsev_cpsat.py`), wall seconds. GPU + fastfd: the whole pipeline of `examples/algebra/04_maltsev/maltsev.pl`. CP-SAT (OR-tools 9.15): the indicator CSP built directly in Python (build + solve). GPU + CP-SAT: the instance built by the GPU, read from the engine and given to CP-SAT (GPU, reading and model building + solve). clingo: from `results_maltsev.md`. Every answer agrees; CP-SAT's witnesses are checked.

| condition | structure | answer | GPU + fastfd | CP-SAT (build + 1 worker) | CP-SAT (all cores) | GPU + CP-SAT (1 worker) | GPU + CP-SAT (all cores) | clingo |
|---|---|---|---|---|---|---|---|---|
| siggers | x <= y, D = 5 | exists | 0.12 | 0.12 + 0.60 | 0.12 + 0.60 | 0.13 + 0.53 | 0.13 + 0.53 | 0.38 |
| wnu3 | x <= y, D = 5 | exists | 0.03 | 0.01 + 0.02 | 0.01 + 0.02 | 0.03 + 0.02 | 0.03 + 0.02 | 0.03 |
| majority | x <= y, D = 5 | exists | 0.02 | 0.01 + 0.00 | 0.01 + 0.00 | 0.03 + 0.00 | 0.03 + 0.00 | 0.03 |
| siggers | x <= y, D = 7 | exists | 1.50 | 1.99 + 13.56 | 1.99 + 13.75 | 1.61 + 11.90 | 1.61 + 11.90 | 14.49 |
| wnu3 | x <= y, D = 7 | exists | 0.07 | 0.07 + 0.30 | 0.07 + 0.30 | 0.08 + 0.24 | 0.08 + 0.24 | 0.35 |
| majority | x <= y, D = 7 | exists | 0.06 | 0.07 + 0.02 | 0.07 + 0.02 | 0.10 + 0.02 | 0.10 + 0.02 | 0.32 |
| minority | x + y = z over (Z_2)^2 | exists | 0.03 | 0.01 + 0.00 | 0.01 + 0.00 | 0.04 + 0.00 | 0.04 + 0.00 | 0.06 |
| maltsev | x + y = z over (Z_2)^2 | exists | 0.03 | 0.01 + 0.00 | 0.01 + 0.00 | 0.03 + 0.00 | 0.03 + 0.00 | 0.06 |
| majority | x + y = z over (Z_2)^2 | none | 0.03 | 0.01 + 0.00 | 0.01 + 0.00 | 0.03 + 0.00 | 0.03 + 0.00 | 0.06 |
| siggers | binary, D = 4, 8 tuples | none | 0.03 | 0.01 + 0.00 | 0.01 + 0.00 | 0.03 + 0.00 | 0.03 + 0.00 | 0.03 |
| siggers | binary, D = 4, 12 tuples | none | 0.04 | 0.05 + 0.01 | 0.05 + 0.01 | 0.07 + 0.01 | 0.07 + 0.01 | 0.07 |
| siggers | binary, D = 5, 15 tuples | none | 0.09 | 0.13 + 0.03 | 0.13 + 0.03 | 0.13 + 0.04 | 0.13 + 0.04 | 0.40 |
| siggers | binary, D = 6, 20 tuples | none | 0.29 | 0.46 + 0.09 | 0.46 + 0.09 | 0.42 + 0.06 | 0.42 + 0.06 | 2.35 |
| siggers | binary, D = 6, 30 tuples | none | 1.51 | 2.73 + 3.87 | 2.73 + 3.74 | 2.09 + 2.89 | 2.09 + 2.89 | 5.84 |
| wnu3 | ternary, D = 3, 14 tuples | none | 0.02 | 0.01 + 0.00 | 0.01 + 0.00 | 0.03 + 0.00 | 0.03 + 0.00 | 0.03 |
| majority | ternary, D = 3, 14 tuples | none | 0.02 | 0.01 + 0.00 | 0.01 + 0.00 | 0.18 + 0.00 | 0.18 + 0.00 | 0.02 |
| wnu3 | ternary, D = 4, 30 tuples | none | 0.03 | 0.11 + 0.01 | 0.11 + 0.01 | 0.09 + 0.01 | 0.09 + 0.01 | 0.91 |
| majority | ternary, D = 4, 30 tuples | none | 0.04 | 0.11 + 0.01 | 0.11 + 0.01 | 0.12 + 0.01 | 0.12 + 0.01 | 0.43 |
| wnu3 | ternary, D = 5, 60 tuples | none | 0.15 | 1.26 + 0.12 | 1.26 + 0.10 | 0.81 + 0.07 | 0.81 + 0.06 | 71.51 |
| majority | ternary, D = 5, 60 tuples | none | 0.19 | 1.28 + 0.11 | 1.28 + 0.10 | 1.22 + 0.09 | 1.22 + 0.09 | 9.62 |
