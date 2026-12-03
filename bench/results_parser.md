# Batched probabilistic parsing (CKY) of text-adventure commands

The grammar of `examples/tour/21_adventure/21_adventure.lp` (12 nonterminals, 9 binary rules, 28 words);
commands sampled from it (at most 14 words). Each system computes, for every command, the
probability of its best parse (Viterbi) and its total probability (inside algorithm); every
answer is checked against plain Python CKY. Seconds; MPS and PyTorch: a second run.

| commands | words | ambiguous | system | device | s | ok |
|---|---|---|---|---|---|---|
| 2000 | 11133 | 835 | pdl | cpu | 0.062 | ✓ |
| 2000 | 11133 | 835 | pdl | mps | 0.127 | ✓ |
| 2000 | 11133 | 835 | PyTorch by hand | cpu | 0.132 | ✓ |
| 2000 | 11133 | 835 | PyTorch by hand | mps | 0.336 | ✓ |
| 2000 | 11133 | 835 | Python CKY | cpu | 0.085 | ✓ |
| 8000 | 44662 | 3323 | pdl | cpu | 0.171 | ✓ |
| 8000 | 44662 | 3323 | pdl | mps | 0.213 | ✓ |
| 8000 | 44662 | 3323 | PyTorch by hand | cpu | 0.521 | ✓ |
| 8000 | 44662 | 3323 | PyTorch by hand | mps | 0.736 | ✓ |
| 8000 | 44662 | 3323 | Python CKY | cpu | 0.327 | ✓ |
| 32000 | 178700 | 13296 | pdl | cpu | 0.559 | ✓ |
| 32000 | 178700 | 13296 | pdl | mps | 0.333 | ✓ |
| 32000 | 178700 | 13296 | PyTorch by hand | cpu | 2.007 | ✓ |
| 32000 | 178700 | 13296 | PyTorch by hand | mps | 2.353 | ✓ |
| 32000 | 178700 | 13296 | Python CKY | cpu | 1.327 | ✓ |
