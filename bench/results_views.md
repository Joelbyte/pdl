# The examples' pages (views), step by step

`python bench/bench_views.py` (see its docstring). Times in ms, on the server: a whole step - the view's runs
until its state settles, its programs beside, the scene read; the answer: JSON bytes to the page (only
what changed). The first step of a kind includes compiling what it needs first; the median is typical.

## flow (gpu/flow_field/flow.view, cpu)

open: 657 ms

| step | n | median ms | slowest ms | runs | answer (KB, median) |
|---|---|---|---|---|---|
| boot | 1 | 674 | 674 | 1 | 2056.4 |
| tool | 2 | 10 | 16 | 2 | 29.9 |
| units | 1 | 4 | 4 | 2 | 0.2 |
| wall tool | 1 | 4 | 4 | 2 | 0.0 |
| wall stroke | 3 | 190 | 214 | 2 | 1.4 |
| goal tool | 1 | 4 | 4 | 2 | 0.0 |
| goal | 1 | 255 | 255 | 2 | 2053.8 |

