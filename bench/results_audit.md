# Every example's page, driven as a user would

`python bench/audit_views.py` (see its docstring). Times in ms on the server (CPU); a step over 100 ms,
or a timer's step over its period, is listed under its view. First steps (opening, the first run) apart.

| view | open | first step | steps | median | slowest (step) | over the limit | cache drops | errors |
|---|---|---|---|---|---|---|---|---|
| gpu/neural_descent/neural_descent.view | 24 | 57 | 34 | 34 | 4821 (result of first) | 4 | 1 | 0 |
| gpu/chomp/chomp.view | 15 | 22 | 38 | 4 | 2523 (result of first) | 1 | 0 | 0 |
| gpu/kmeans/kmeans.view | 9 | 6 | 49 | 24 | 1222 (result of option) | 4 | 1 | 0 |
| gpu/philosophers/philosophers.view | 11 | 18 | 45 | 10 | 829 (result of first) | 3 | 1 | 0 |
| gpu/neural_verify/neural_verify.view | 19 | 11 | 30 | 7 | 759 (result of slider) | 9 | 1 | 0 |
| gpu/alignment/alignment.view | 12 | 12 | 28 | 47 | 727 (result of first) | 2 | 1 | 0 |
| gpu/graph500/graph500.view | 10 | 9 | 31 | 3 | 575 (result of button) | 2 | 1 | 0 |
| gpu/pocket_cube/cube.view | 14 | 24 | 66 | 12 | 440 (result of first) | 1 | 0 | 0 |
| swarm3d/flow/flow.view | 14 | 223 | 119 | 9 | 267 (result of slider) | 17 | 0 | 0 |
| prolog/route/route.view | 8 | 34 | 38 | 2 | 144 (result of slider) | 2 | 2 | 0 |
| gpu/flow_field/flow.view | 8 | 1081 | 42 | 2 | 135 (alarm) | 5 | 0 | 0 |
| gpu/llm/llm.view | 1221 | 432 | 79 | 68 | 125 (button again) | 41 | 0 | 0 |
| swarm3d/fire/fire.view | 11 | 10 | 47 | 6 | 113 (result of first) | 3 | 1 | 0 |
| gpu/neural/neural.view | 28 | 147 | 71 | 80 | 102 (tick) | 38 | 2 | 0 |
| algebra/02_post/post.view | 35 | 221 | 50 | 9 | 86 (button again) | 0 | 0 | 0 |
| games/fire/fire.view | 12 | 10 | 98 | 45 | 78 (tick) | 57 | 4 | 0 |
| gpu/life/life.view | 10 | 34 | 47 | 5 | 71 (tick) | 0 | 1 | 0 |
| algebra/01_divisors/divisors.view | 10 | 15 | 21 | 12 | 68 (button) | 0 | 0 | 0 |
| games/vaults/vaults.view | 30 | 19 | 52 | 25 | 64 (button) | 0 | 0 | 0 |
| tour/18_puzzle/18_puzzle.view | 6 | 151 | 39 | 9 | 61 (slider) | 0 | 0 | 0 |
| prolog/knapsack/knapsack.view | 18 | 73 | 98 | 27 | 56 (slider) | 0 | 0 | 0 |
| lp/tsp/tsp.view | 8 | 27 | 22 | 2 | 54 (button again) | 0 | 0 | 0 |
| prolog/maltsev/maltsev.view | 27 | 115 | 64 | 17 | 50 (press) | 0 | 0 | 0 |
| tour/24_functional/24_functional.view | 9 | 27 | 14 | 25 | 50 (slider) | 0 | 0 | 0 |
| swarm3d/swarm/swarm.view | 9 | 42 | 81 | 24 | 47 (tick) | 0 | 0 | 0 |
| games/siege/siege.view | 18 | 8 | 72 | 2 | 40 (key) | 0 | 2 | 0 |
| tour/23_interpreter/23_interpreter.view | 12 | 39 | 8 | 13 | 30 (button) | 0 | 0 | 0 |
| tour/21_adventure/21_adventure.view | 16 | 32 | 21 | 8 | 25 (field) | 0 | 0 | 0 |
| gpu/neural_step/neural_step.view | 14 | 39 | 45 | 13 | 20 (hover) | 0 | 1 | 0 |
| tour/15_finite_domains/15_finite_domains.view | 6 | 40 | 32 | 8 | 18 (button) | 0 | 0 | 0 |
| lp/walk/walk.view | 7 | 29 | 53 | 8 | 17 (button) | 0 | 0 | 0 |
| prolog/exams/exams.view | 8 | 18 | 52 | 4 | 14 (cell) | 0 | 0 | 0 |
| tour/16_tables/16_tables.view | 8 | 34 | 41 | 11 | 14 (button again) | 0 | 0 | 0 |
| prolog/constraints/constraints.view | 13 | 45 | 91 | 9 | 14 (button) | 0 | 0 | 0 |
| lp/critical/critical.view | 6 | 15 | 27 | 12 | 13 (slider again) | 0 | 0 | 0 |
| lp/tables/tables.view | 8 | 23 | 38 | 8 | 13 (button again) | 0 | 0 | 0 |
| lp/knapsack/knapsack.view | 7 | 15 | 34 | 11 | 13 (slider) | 0 | 0 | 0 |
| lp/colouring/colouring.view | 8 | 16 | 24 | 5 | 12 (node) | 0 | 0 | 0 |
| lp/delivery/delivery.view | 7 | 15 | 26 | 10 | 11 (slider again) | 0 | 0 | 0 |
| tour/05_arithmetic/05_arithmetic.view | 7 | 22 | 17 | 4 | 11 (button) | 0 | 0 | 0 |
| lp/markov/markov.view | 7 | 20 | 53 | 6 | 10 (slider) | 0 | 0 | 0 |
| lp/sets/sets.view | 7 | 11 | 26 | 3 | 10 (node) | 0 | 0 | 0 |
| tour/22_stages/22_stages.view | 6 | 30 | 28 | 6 | 9 (tick) | 0 | 0 | 0 |
| tour/08_floats/08_floats.view | 6 | 11 | 23 | 4 | 9 (slider) | 0 | 0 | 0 |
| tour/06_semirings/06_semirings.view | 6 | 11 | 25 | 1 | 8 (button) | 0 | 0 | 0 |
| tour/17_queens/17_queens.view | 6 | 89 | 29 | 1 | 8 (press) | 0 | 0 | 0 |
| lp/aggregates/aggregates.view | 6 | 10 | 26 | 7 | 8 (slider) | 0 | 0 | 0 |
| tour/19_points_to/19_points_to.view | 7 | 13 | 19 | 4 | 7 (button) | 0 | 0 | 0 |
| lp/reliable/reliable.view | 5 | 15 | 26 | 6 | 7 (slider again) | 0 | 0 | 0 |
| tour/07_body_aggregates/07_body_aggregates.view | 5 | 7 | 25 | 4 | 7 (button) | 0 | 0 | 0 |
| lp/shortest/shortest.view | 4 | 9 | 29 | 6 | 6 (slider) | 0 | 0 | 0 |
| tour/10_terms/10_terms.view | 6 | 10 | 12 | 4 | 6 (node) | 0 | 0 | 0 |
| lp/count/count.view | 6 | 7 | 43 | 3 | 6 (cell) | 0 | 0 | 0 |
| lp/widest/widest.view | 5 | 7 | 26 | 5 | 6 (slider) | 0 | 0 | 0 |
| lp/octagon/octagon.view | 7 | 11 | 14 | 5 | 5 (node) | 0 | 0 | 0 |
| tour/01_facts/01_facts.view | 6 | 9 | 24 | 2 | 5 (slider) | 0 | 0 | 0 |
| lp/reach/reach.view | 4 | 7 | 14 | 3 | 5 (node) | 0 | 0 | 0 |
| tour/09_sets/09_sets.view | 7 | 16 | 25 | 3 | 5 (slider) | 0 | 0 | 0 |
| tour/14_octagons/14_octagons.view | 6 | 22 | 21 | 2 | 4 (press) | 0 | 0 | 0 |
| tour/03_recursion/03_recursion.view | 6 | 10 | 22 | 3 | 4 (button) | 0 | 0 | 0 |
| tour/13_timed/13_timed.view | 7 | 20 | 22 | 1 | 4 (press) | 0 | 0 | 0 |
| lp/timed/timed.view | 8 | 23 | 12 | 2 | 4 (hover) | 0 | 0 | 0 |
| tour/04_negation/04_negation.view | 4 | 6 | 22 | 3 | 4 (button) | 0 | 0 | 0 |
| playground/02_debug_me/debug_me.view | 5 | 8 | 12 | 1 | 3 (button) | 0 | 0 | 0 |
| tour/02_rules/02_rules.view | 6 | 9 | 18 | 3 | 3 (node) | 0 | 0 | 0 |
| playground/01_start/start.view | 4 | 6 | 0 | 0 | 6 (first) | 0 | 0 | 0 |

### gpu/neural_descent/neural_descent.view

- 4821 ms, 3 runs, 191 KB: result of first `{}` [cache dropped: float columns, wide columns]
- 106 ms, 3 runs, 76 KB: drag `{"drag": [["curves", 2.041999950632453, 0.5200000032782555], ["curves", 2.0839999496936796, 0.5200000032782555], ["curve`
- 100 ms, 3 runs, 54 KB: drag `{"drag": [["curves", 1.201999969407916, 0.4000000029802323], ["curves", 1.243999968469143, 0.4000000029802323], ["curves`
- 105 ms, 3 runs, 92 KB: drag `{"drag": [["curves", 2.8819999318569898, 0.7000000037252903], ["curves", 2.9239999309182165, 0.7000000037252903], ["curv`

### gpu/chomp/chomp.view

- 2523 ms, 2 runs, 17 KB: result of first `{}`

### gpu/kmeans/kmeans.view

- 601 ms, 2 runs, 313 KB: result of first `{}` [cache dropped: key width 14->31]
- 1222 ms, 1 runs, 317 KB: result of option `{}`
- 123 ms, 1 runs, 317 KB: result of key `{}`
- 131 ms, 2 runs, 312 KB: tick `{"ticked": [["play"]]}`

### gpu/philosophers/philosophers.view

- 829 ms, 3 runs, 3 KB: result of first `{}` [cache dropped: key width 14->46]
- 299 ms, 1 runs, 2 KB: result of button `{}`
- 509 ms, 1 runs, 1 KB: result of button `{}`

### gpu/neural_verify/neural_verify.view

- 347 ms, 2 runs, 380 KB: result of first `{}` [cache dropped: float columns, wide columns, key width 14->27]
- 280 ms, 1 runs, 1 KB: result of slider `{}`
- 265 ms, 1 runs, 0 KB: result of slider `{}`
- 271 ms, 1 runs, 1 KB: result of slider `{}`
- 759 ms, 1 runs, 926 KB: result of slider `{}`
- 190 ms, 1 runs, 38 KB: result of slider `{}`
- 219 ms, 1 runs, 106 KB: result of slider `{}`
- 193 ms, 1 runs, 1 KB: result of slider again `{}`
- 191 ms, 1 runs, 0 KB: result of slider again `{}`

### gpu/alignment/alignment.view

- 727 ms, 2 runs, 157 KB: result of first `{}` [cache dropped: integer offset]
- 104 ms, 2 runs, 137 KB: option `{"chose": [["pairs", "best"]]}`

### gpu/graph500/graph500.view

- 212 ms, 2 runs, 251 KB: result of first `{}` [cache dropped: key width 14->20]
- 575 ms, 1 runs, 917 KB: result of button `{}`

### gpu/pocket_cube/cube.view

- 440 ms, 2 runs, 0 KB: result of first `{}`

### swarm3d/flow/flow.view

- 211 ms, 2 runs, 82 KB: result of first `{}`
- 227 ms, 1 runs, 82 KB: result of button `{}`
- 267 ms, 1 runs, 105 KB: result of slider `{}`
- 124 ms, 1 runs, 88 KB: result of slider `{}`
- 218 ms, 1 runs, 104 KB: result of slider `{}`
- 228 ms, 1 runs, 104 KB: result of slider `{}`
- 231 ms, 1 runs, 104 KB: result of slider `{}`
- 204 ms, 1 runs, 90 KB: result of slider `{}`
- 201 ms, 1 runs, 82 KB: result of key `{}`
- 202 ms, 1 runs, 1 KB: result of press `{}`
- 202 ms, 1 runs, 1 KB: result of drag `{}`
- 202 ms, 1 runs, 1 KB: result of press `{}`

### prolog/route/route.view

- 144 ms, 2 runs, 8 KB: result of slider `{}`
- 138 ms, 2 runs, 8 KB: result of slider again `{}`
- (cache dropped: key width 14->18) in button, 27 ms
- (cache dropped: key width 18->21) in slider, 58 ms

### gpu/flow_field/flow.view

- 135 ms, 2 runs, 2 KB: alarm `{"rang": [["commit"]]}`
- 121 ms, 2 runs, 15 KB: alarm `{"rang": [["commit"]]}`
- 130 ms, 2 runs, 2 KB: alarm `{"rang": [["commit"]]}`
- 135 ms, 2 runs, 2 KB: alarm `{"rang": [["commit"]]}`
- 122 ms, 2 runs, 21 KB: button again `{"clicked": [["tools", "clear"]]}`

### gpu/llm/llm.view

- 68 ms, 2 runs, 195 KB: tick `{"ticked": [["write"]]}`
- 67 ms, 2 runs, 188 KB: tick `{"ticked": [["write"]]}`
- 68 ms, 2 runs, 195 KB: tick `{"ticked": [["write"]]}`
- 67 ms, 2 runs, 195 KB: tick `{"ticked": [["write"]]}`
- 67 ms, 2 runs, 188 KB: tick `{"ticked": [["write"]]}`
- 69 ms, 2 runs, 189 KB: tick `{"ticked": [["write"]]}`
- 69 ms, 2 runs, 186 KB: tick `{"ticked": [["write"]]}`
- 70 ms, 2 runs, 199 KB: tick `{"ticked": [["write"]]}`
- 71 ms, 2 runs, 190 KB: tick `{"ticked": [["write"]]}`
- 72 ms, 2 runs, 201 KB: tick `{"ticked": [["write"]]}`
- 72 ms, 2 runs, 186 KB: tick `{"ticked": [["write"]]}`
- 73 ms, 2 runs, 196 KB: tick `{"ticked": [["write"]]}`

### swarm3d/fire/fire.view

- 113 ms, 3 runs, 52 KB: result of first `{}` [cache dropped: float columns, wide columns]
- 109 ms, 2 runs, 52 KB: result of button `{}`
- 108 ms, 2 runs, 52 KB: result of button again `{}`

### gpu/neural/neural.view

- 84 ms, 3 runs, 112 KB: tick `{"ticked": [["train"]]}` [cache dropped: float columns, wide columns]
- 82 ms, 3 runs, 113 KB: tick `{"ticked": [["train"]]}`
- 83 ms, 3 runs, 105 KB: tick `{"ticked": [["train"]]}`
- 83 ms, 3 runs, 114 KB: tick `{"ticked": [["train"]]}`
- 83 ms, 3 runs, 117 KB: tick `{"ticked": [["train"]]}`
- 83 ms, 3 runs, 121 KB: tick `{"ticked": [["train"]]}`
- 101 ms, 3 runs, 123 KB: tick `{"ticked": [["train"]]}`
- 82 ms, 3 runs, 124 KB: tick `{"ticked": [["train"]]}`
- 82 ms, 3 runs, 122 KB: tick `{"ticked": [["train"]]}`
- 82 ms, 3 runs, 121 KB: tick `{"ticked": [["train"]]}`
- 82 ms, 3 runs, 120 KB: tick `{"ticked": [["train"]]}`
- 82 ms, 3 runs, 120 KB: tick `{"ticked": [["train"]]}`
- (cache dropped: float columns, wide columns) in result of first, 50 ms

### games/fire/fire.view

- 61 ms, 3 runs, 68 KB: tick `{"ticked": [["loop"]]}` [cache dropped: float columns, wide columns; float columns, wide columns]
- 75 ms, 3 runs, 6 KB: tick `{"ticked": [["loop"]]}`
- 45 ms, 3 runs, 8 KB: tick `{"ticked": [["loop"]]}`
- 43 ms, 3 runs, 8 KB: tick `{"ticked": [["loop"]]}`
- 74 ms, 3 runs, 11 KB: tick `{"ticked": [["loop"]]}`
- 50 ms, 3 runs, 69 KB: tick `{"ticked": [["loop"]]}`
- 48 ms, 3 runs, 7 KB: tick `{"ticked": [["loop"]]}`
- 48 ms, 3 runs, 9 KB: tick `{"ticked": [["loop"]]}`
- 50 ms, 3 runs, 12 KB: tick `{"ticked": [["loop"]]}`
- 52 ms, 3 runs, 24 KB: tick `{"ticked": [["loop"]]}`
- 52 ms, 3 runs, 29 KB: tick `{"ticked": [["loop"]]}`
- 50 ms, 3 runs, 103 KB: tick `{"ticked": [["loop"]]}`
- (cache dropped: float columns, wide columns) in result of first, 65 ms
- (cache dropped: key width 14->17) in tick, 59 ms

### gpu/life/life.view

- (cache dropped: key width 14->18) in tick, 71 ms

### games/siege/siege.view

- (cache dropped: key width 14->19) in result of first, 28 ms
- (cache dropped: key width 19->28) in tick, 26 ms

### gpu/neural_step/neural_step.view

- (cache dropped: integer offset, key width 14->23) in hover, 20 ms

