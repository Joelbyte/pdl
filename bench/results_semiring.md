torch 2.15.0; times in seconds (evaluation only)

| benchmark | input | output | iters | pdl mps | SWI moded tabling | Souffle 1T | Souffle 15T |
|---|---|---|---|---|---|---|---|
| APSP, random graph (min, +) | 3,995 | 2,613,860 | 38 | 0.072 | skipped | 3.610 | 0.829 |
| Widest paths, random graph (max, min) | 3,995 | 2,613,860 | 88 | 0.148 | skipped | 8.669 | 2.052 |
| SSSP, SF.cedge undirected (random weights) | 443,604 | 174,956 | 446 | 0.111 | skipped | 2.373 | 0.977 |
| SSSP, usroads undirected (random weights) | 330,870 | 126,146 | 617 | 0.093 | skipped | 3.005 | 1.285 |

Souffle segfaults (retried): none
