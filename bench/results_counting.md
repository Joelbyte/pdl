torch 2.15.0; times in seconds (evaluation only)

| benchmark | edges | groups | sum of counts | iters | pdl mps | SWI tabled DP |
|---|---|---|---|---|---|---|
| All-pairs path counts, 12 layers × 400, out-degree 3 | 13,173 | 3,692,049 | 156,368,401 | 12 | 0.067 | skipped |
| Single-source path counts, 40 layers × 20,000, out-degree 2 | 1,559,969 | 412,196 | 1,098,955,268,761 | 40 | 0.031 | skipped |
| Derivation trees (non-linear doubling rule), 10 layers × 300, out-degree 3 | 8,076 | 1,198,895 | 10,157,588,633 | 10 | 0.292 | skipped |
