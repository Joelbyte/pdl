torch 2.15.0; scale=1.0; times in seconds (evaluation only)

| benchmark | input | output | iters | pdl cpu | pdl mps-unfused | pdl mps-host | pdl mps | SWI tabling | Souffle 1T | Souffle 15T | MPS vs host loop | MPS vs SWI | MPS vs Souffle 15T |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TC random graph | 3,995 | 2,613,860 | 35 | 0.208 | 0.058 | 0.040 | 0.037 | 1.051 | 0.761 | 0.261 | 1.1x | 28.1x | 7.0x |
| TC chain (linear rule) | 999 | 499,500 | 1000 | 0.476 | 0.868 | 0.608 | 0.159 | 0.144 | 0.094 | 0.225 | 3.8x | 0.9x | 1.4x |
| TC chain (doubling rule) | 999 | 499,500 | 12 | 5.291 | 0.772 | 0.346 | 0.087 | 14.579 | 3.043 | 0.310 | 4.0x | 168.5x | 3.6x |
| Same generation, binary tree | 2,046 | 1,396,054 | 11 | 0.065 | 0.025 | 0.015 | 0.015 | 0.266 | 0.124 | 0.064 | 1.0x | 18.0x | 4.3x |
| Andersen points-to (synthetic) | 1,033,904 | 3,779,695 | 106 | 7.723 | 1.971 | 1.024 | 0.541 | timeout >120s | 8.433 | 1.526 | 1.9x | – | 2.8x |
| Triangles (non-recursive) | 599,504 | 4,628 | 1 | 0.069 | 0.025 | 0.011 | 0.010 | 2.235 | 0.099 | 0.009 | 1.1x | 216.3x | 0.9x |

MPS cold (first run, incl. kernel compilation): TC random graph [mps-unfused]: 0.28 s; TC random graph [mps-host]: 0.08 s; TC random graph [mps]: 0.06 s; TC chain (linear rule) [mps-unfused]: 0.91 s; TC chain (linear rule) [mps-host]: 0.61 s; TC chain (linear rule) [mps]: 0.17 s; TC chain (doubling rule) [mps-unfused]: 1.09 s; TC chain (doubling rule) [mps-host]: 0.42 s; TC chain (doubling rule) [mps]: 0.16 s; Same generation, binary tree [mps-unfused]: 0.08 s; Same generation, binary tree [mps-host]: 0.04 s; Same generation, binary tree [mps]: 0.04 s; Andersen points-to (synthetic) [mps-unfused]: 2.09 s; Andersen points-to (synthetic) [mps-host]: 1.07 s; Andersen points-to (synthetic) [mps]: 0.68 s; Triangles (non-recursive) [mps-unfused]: 0.06 s; Triangles (non-recursive) [mps-host]: 0.02 s; Triangles (non-recursive) [mps]: 0.05 s
