| graph | queries | complete model (ms) | demand, one call at a time (ms) | demand, gpu_batch (ms) | SWI tabling (ms) | answers |
|---|---|---|---|---|---|---|
| 2000 nodes, 2600 edges | 20 | 119 | 282 | 15 | 2 | 7,417 |
| 20000 nodes, 22000 edges | 50 | 264 | 579 | 31 | 11 | 25,768 |
| 20000 nodes, 22000 edges | 500 | 292 | 6979 | 228 | 93 | 275,315 |

| tree | queries | complete model (ms) | demand, gpu_batch (ms) | SWI tabling (ms) |
|---|---|---|---|---|
| binary, depth 12 (4,095 nodes) | 200 | 98 | 28 | 98 |
| binary, depth 15 (32,767 nodes) | 500 | out of memory | 235 | 2133 |
| binary, depth 17 (131,071 nodes) | 500 | out of memory | 1065 | out of table space |
