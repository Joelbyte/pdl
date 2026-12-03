# Large examples: problems usually solved with GPU assistance

Seconds (MPS: the second run, without compilation); ✓: the answer agrees with the
reference (known values, heapq Dijkstra, a Python DP, networkx). The reference's own time
is its Python run. bench/bench_gpu_examples.py; examples/gpu.

| problem | size | system | device | s | ok |
|---|---|---|---|---|---|
| 2x2x2 cube, all positions (BFS) |  | pdl | cpu | 3.527 | ✓ |
| 2x2x2 cube, all positions (BFS) |  | pdl | mps | 0.280 | ✓ |
| 2x2x2 cube, all positions (BFS) |  | PyTorch by hand | cpu | 2.127 | ✓ |
| 2x2x2 cube, all positions (BFS) |  | PyTorch by hand | mps | 0.311 | ✓ |
| 2x2x2 cube, all positions (BFS) |  | reference | cpu | 0.000 | ✓ |
| RTS flow field, side x side map | 1024 | pdl | cpu | 4.947 | ✓ |
| RTS flow field, side x side map | 1024 | pdl | mps | 0.480 | ✓ |
| RTS flow field, side x side map | 1024 | PyTorch by hand | cpu | 2.022 | ✓ |
| RTS flow field, side x side map | 1024 | PyTorch by hand | mps | 1.057 | ✓ |
| RTS flow field, side x side map | 1024 | reference | cpu | 1.078 | ✓ |
| RTS flow field, side x side map | 512 | pdl | cpu | 1.467 | ✓ |
| RTS flow field, side x side map | 512 | pdl | mps | 0.186 | ✓ |
| RTS flow field, side x side map | 512 | PyTorch by hand | cpu | 0.367 | ✓ |
| RTS flow field, side x side map | 512 | PyTorch by hand | mps | 0.144 | ✓ |
| RTS flow field, side x side map | 512 | reference | cpu | 0.238 | ✓ |
| Smith-Waterman, read/window pairs | 100 | pdl | cpu | 2.772 | ✓ |
| Smith-Waterman, read/window pairs | 100 | pdl | mps | 0.162 | ✓ |
| Smith-Waterman, read/window pairs | 100 | PyTorch by hand | cpu | 0.029 | ✓ |
| Smith-Waterman, read/window pairs | 100 | PyTorch by hand | mps | 0.024 | ✓ |
| Smith-Waterman, read/window pairs | 100 | reference | cpu | 0.095 | ✓ |
| Smith-Waterman, read/window pairs | 300 | pdl | cpu | 7.193 | ✓ |
| Smith-Waterman, read/window pairs | 300 | pdl | mps | 0.377 | ✓ |
| Smith-Waterman, read/window pairs | 300 | PyTorch by hand | cpu | 0.046 | ✓ |
| Smith-Waterman, read/window pairs | 300 | PyTorch by hand | mps | 0.025 | ✓ |
| Smith-Waterman, read/window pairs | 300 | reference | cpu | 0.283 | ✓ |
| Graph500 kernels, R-MAT scale | 14 | pdl | cpu | 0.258 | ✓ |
| Graph500 kernels, R-MAT scale | 14 | pdl | mps | 0.119 | ✓ |
| Graph500 kernels, R-MAT scale | 14 | PyTorch by hand | cpu | 0.124 | ✓ |
| Graph500 kernels, R-MAT scale | 14 | PyTorch by hand | mps | 0.033 | ✓ |
| Graph500 kernels, R-MAT scale | 14 | reference | cpu | 0.627 | ✓ |
| Graph500 kernels, R-MAT scale | 16 | pdl | cpu | 1.496 | ✓ |
| Graph500 kernels, R-MAT scale | 16 | pdl | mps | 0.272 | ✓ |
| Graph500 kernels, R-MAT scale | 16 | PyTorch by hand | cpu | 0.665 | ✓ |
| Graph500 kernels, R-MAT scale | 16 | PyTorch by hand | mps | 0.157 | ✓ |
| Graph500 kernels, R-MAT scale | 16 | reference | cpu | 4.186 | ✓ |
| Game of Life, side x side (stages) | 1024 | pdl | cpu | 4.034 | ✓ |
| Game of Life, side x side (stages) | 1024 | pdl | mps | 2.188 | ✓ |
| Game of Life, side x side (stages) | 1024 | PyTorch by hand | cpu | 0.128 | ✓ |
| Game of Life, side x side (stages) | 1024 | PyTorch by hand | mps | 0.079 | ✓ |
| Game of Life, side x side (stages) | 1024 | reference | cpu | 0.252 | ✓ |
| Game of Life, side x side (stages) | 256 | pdl | cpu | 0.693 | ✓ |
| Game of Life, side x side (stages) | 256 | pdl | mps | 0.457 | ✓ |
| Game of Life, side x side (stages) | 256 | PyTorch by hand | cpu | 0.076 | ✓ |
| Game of Life, side x side (stages) | 256 | PyTorch by hand | mps | 0.017 | ✓ |
| Game of Life, side x side (stages) | 256 | reference | cpu | 0.034 | ✓ |
| Chomp solved, n x n board (stages) | 10 | pdl | cpu | 5.643 | ✓ |
| Chomp solved, n x n board (stages) | 10 | pdl | mps | 2.023 | ✓ |
| Chomp solved, n x n board (stages) | 10 | PyTorch by hand | cpu | - |  |
| Chomp solved, n x n board (stages) | 10 | PyTorch by hand | mps | - |  |
| Chomp solved, n x n board (stages) | 10 | reference | cpu | 8.139 | ✓ |
| Chomp solved, n x n board (stages) | 8 | pdl | cpu | 0.415 | ✓ |
| Chomp solved, n x n board (stages) | 8 | pdl | mps | 0.330 | ✓ |
| Chomp solved, n x n board (stages) | 8 | PyTorch by hand | cpu | - |  |
| Chomp solved, n x n board (stages) | 8 | PyTorch by hand | mps | - |  |
| Chomp solved, n x n board (stages) | 8 | reference | cpu | 0.317 | ✓ |
| k-means (k = 8), points per blob (8 blobs; stages) | 125000 | pdl | cpu | 4.507 | ✓ |
| k-means (k = 8), points per blob (8 blobs; stages) | 125000 | pdl | mps | 1.972 | ✓ |
| k-means (k = 8), points per blob (8 blobs; stages) | 125000 | PyTorch by hand | cpu | 0.060 | ✓ |
| k-means (k = 8), points per blob (8 blobs; stages) | 125000 | PyTorch by hand | mps | 0.033 | ✓ |
| k-means (k = 8), points per blob (8 blobs; stages) | 125000 | reference | cpu | 0.130 | ✓ |
| k-means (k = 8), points per blob (8 blobs; stages) | 20000 | pdl | cpu | 0.833 | ✓ |
| k-means (k = 8), points per blob (8 blobs; stages) | 20000 | pdl | mps | 0.450 | ✓ |
| k-means (k = 8), points per blob (8 blobs; stages) | 20000 | PyTorch by hand | cpu | 0.018 | ✓ |
| k-means (k = 8), points per blob (8 blobs; stages) | 20000 | PyTorch by hand | mps | 0.013 | ✓ |
| k-means (k = 8), points per blob (8 blobs; stages) | 20000 | reference | cpu | 0.026 | ✓ |
