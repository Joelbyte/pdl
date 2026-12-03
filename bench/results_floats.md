torch 2.15.0; times in seconds (evaluation only)

| benchmark | edges | results | iters | pdl mps | PyTorch baseline | max rel. difference |
|---|---|---|---|---|---|---|
| Damped-walk visit probabilities, SF.cedge (single source, cyclic) | 443,604 | 1,325 | 99 | 0.038 | 0.061 (sparse power iteration, CPU, 106 iters) | 4.7e-05 (entries > 1e-4·max) |
| Damped-walk visit probabilities, usroads (single source, cyclic) | 330,870 | 850 | 100 | 0.039 | 0.057 (sparse power iteration, CPU, 106 iters) | 4.8e-05 (entries > 1e-4·max) |
| Path probabilities, layered DAG 12 × 400, out-degree 3 (all pairs) | 13,166 | 3,689,615 | 12 | 0.072 | 1.420 (dense solve A(I−A)⁻¹, float64, CPU) | 3.2e-07 |
