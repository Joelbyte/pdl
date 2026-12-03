# pdl from Python

Programs built and run from Python (`pdl.Engine`), larger than the pages can show: each one makes
its instances, runs them, and prints the timings. Run them from the repository's root.

| example | |
|---|---|
| [`coloring/coloring.py`](coloring/coloring.py) | graph 3-colouring of bounded pathwidth, as constrained Datalog (`python examples/python/coloring/coloring.py [WIDTH]`); the small version with a page is the tour's [`15_finite_domains`](../tour/15_finite_domains) |
| [`fischer/fischer.py`](fischer/fischer.py) | Fischer's mutual-exclusion protocol as a timed automaton: its reachable zones (`python examples/python/fischer/fischer.py [N ...]`); a smaller timed automaton with a page: [`tour/13_timed`](../tour/13_timed) |
| [`knapsack/knapsack.py`](knapsack/knapsack.py) | 0/1 knapsack by the pseudo-polynomial dynamic program (`python examples/python/knapsack/knapsack.py [N] [CAPACITY]`); with a page: [`lp/knapsack`](../lp/knapsack) |
