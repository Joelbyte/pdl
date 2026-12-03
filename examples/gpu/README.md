# Large examples: problems usually solved with GPU assistance

Each file is a whole program, with its instance made in rules (no data files - but for
`llm_weights.lp`, a pre-trained network's weights, which `llm.lp` includes), and queries
whose answers are written under them (`tests/test_gpu_examples.py` checks them, on MPS).
`bench/bench_gpu_examples.py` measures each against a hand-written PyTorch version (what one
writes to use a GPU without pdl) and checks every answer against a plain reference.

| file | the problem | usually on a GPU as | in pdl |
|---|---|---|---|
| `pocket_cube.lp` | God's number of the 2x2x2 cube: the distance of all 3,674,160 positions | BFS with perfect hashing and bit-array frontiers (Edelkamp et al.) | one rule per move, (min, +) |
| `pocket_cube.pl` | solving any scramble optimally, from SWI-Prolog | pattern databases + search | Prolog parses moves (a DCG) and walks downhill in the GPU's table |
| [`flow_field.lp`](../simulation/flow_field) (in `../simulation`) | the flow field of a real-time strategy map: every cell's distance to the goal and the way to walk | a compute shader spreading a wavefront, pass after pass | four rules, (min, +), plus the procedural map |
| `alignment.lp` | read mapping: the best local alignment (Smith-Waterman) of hundreds of read/window pairs | anti-diagonal kernels (CUDASW++, AnySeq/GPU, Hopper's DPX) | the recurrence as six rules, (max, +) |
| `graph500.lp` | an R-MAT graph (Graph500's generator) and the kernels graph libraries are measured with: BFS, shortest paths, components, triangles | Gunrock, cuGraph | a few rules per kernel |
| [`life.lp`](../simulation/life) (in `../simulation`) | Conway's Game of Life, 256 x 256, 100 generations | a stencil (a convolution per generation) | stage-indexed recursion: the next generation counts the current one |
| `chomp.lp` | solving Chomp (10 x 10) by retrograde analysis: every position won or lost, the winning first move | endgame tablebases, a stage per move from the end | stage-indexed recursion: lost once the count of moves to won positions reaches the number of moves |
| `philosophers.lp` | model checking: every state of 15 dining philosophers (two protocols, a million states), and the deadlock | explicit-state model checkers with GPU frontiers (GPUexplore, GRAPPLE) | an interpreter for boolean guarded commands: a state is one integer (a set), a step one rule of set operations |
| `neural.lp` | a neural network, a tour in four parts in one folder (`neural/`: `neural.lp` the main program, the other three its file tabs, every part's page a play tab of it) - part 1: a perceptron (2 - 12 - 12 - 1, tanh) that tells two spirals apart, evaluated on 1,841 samples at once (the training points and a grid), with the field's contour lines | a matrix product per layer (cuBLAS, every deep-learning framework) | stage-indexed recursion: the layer is the stage, a unit's input a sum over the finished layer before; the batch is a relation; marching squares in rules. The weights come from `neural_train.py` (PyTorch, on the program's own points) |
| `neural_2_step.lp` | part 2, training that network: one step of gradient descent, self-contained (the points and the starting weights are facts) | backpropagation with automatic differentiation | forward as in `neural.lp` (the layer counting up); the backward pass derived, not written: `:- gradient(loss/1, w/4, gw/4)` - pdl differentiates the forward rules (reverse mode, the chain rule over derivations) and adds the backward pass as rules, a recursion counting down; the next weights `w1`, `b1`, carried into `w`, `b` for the next step |
| `neural_3_descent.lp` | part 3, training that network entirely in Datalog: every step, one program | a training loop around backpropagation | the step is a stage (every predicate's first argument), the layers and the backward pass written out by hand; the next step's weights from this step's gradients; it stops by a rule once every point is right (step 936) - the model is the whole run: the loss curve, the weights at any step |
| `neural_4_verify.lp` | part 4, verifying that network: which squares of the plane are certainly one arm, which training points survive a nudge | abstract interpretation (interval bound propagation: AI2, DeepPoly use richer domains) | each unit's lower and upper bound over a box, layer by layer (the layer is the stage); a quadtree of 5,461 squares and 320 boxes around the training points as one batch; queries for the fun of it (how much of the plane is decided, the most fragile point, a soundness check) |
| `llm.lp` | a language model: a pre-trained transformer (Karpathy's stories260K: a Llama of 260,000 parameters, 5 layers, 8 heads, trained on TinyStories) that continues a story a piece at a time | inference in PyTorch or llama.cpp | the weights are facts (`llm_weights.lp`, 260,000 of them, written by `llm_weights.py` from the downloaded files); the rules do the rest: byte-pair tokenizing (a merge round per stage), embedding, the layers as stages (RMSNorm, rotary positions, causal softmax attention with shared key-value heads, SwiGLU), the logits, greedy decoding, decoding back to text; one run, one piece. llama2.c's tokens and story exactly (a test checks them against its forward pass in numpy) |
| `llm/smollm.lp` | a chat model, beside `llm.lp` (no page: run from Python, with the model downloaded): SmolLM2-135M-Instruct (Hugging Face, Apache 2.0; a Llama of 135M parameters, 30 layers, 9 heads sharing 3 keys, 49,152 pieces) answering a conversation | inference in PyTorch, llama.cpp or transformers.js | `smollm.py DIR` gives the downloaded model to the engine - the weights as arrays (`Engine.set_table`: no row of ids, loaded in under a second), the vocabulary and merges as facts - and chats; the rules tokenize as Hugging Face does (GPT-2's split into words, single digits, contractions, merges by rank within a word; the chat template's special tokens), run the 30 layers for the positions not in the key-value cache (the halves of each head turned, theta 100,000), and give the likeliest next piece and its text. The same pieces and logits as Hugging Face's tokenizer and forward pass rewritten in Python and NumPy (relative error 2e-6; `tests/test_smollm.py`, skipped without the model). A 40-piece prompt in 1.7 s, then 0.25-0.4 s a piece on the CPU (the GPU, MPS: 0.45-0.47 s) |
| `kmeans.lp` | machine learning: k-means clustering (Lloyd's algorithm, k = 8) of 160,000 points in 8 blobs, with farthest-point seeding | a distance matrix, an argmin and a segmented sum per iteration (cuML, faiss) | stage-indexed recursion: the nearest centre a min, the means sums; the seeding a recursion too; stops by itself when nothing changes |

`../tour/21_adventure/21_adventure.lp` (CKY parsing of a text adventure's commands, Viterbi and inside
probabilities) belongs to the same family.

## How they compare (seconds; MPS: the second run)

| problem | pdl CPU | pdl MPS | PyTorch by hand, CPU | PyTorch by hand, MPS | reference (Python) |
|---|---|---|---|---|---|
| cube, all positions | 3.53 | **0.28** | 2.13 | 0.31 | (known) |
| flow field 512 x 512 | 1.47 | 0.19 | 0.37 | **0.14** | 0.24 (heapq Dijkstra) |
| flow field 1024 x 1024 | 4.95 | **0.48** | 2.02 | 1.06 | 1.08 |
| alignment, 100 pairs | 2.77 | 0.16 | 0.029 | **0.024** | 0.095 |
| alignment, 300 pairs | 7.19 | 0.38 | 0.046 | **0.025** | 0.28 |
| Graph500 kernels, scale 14 | 0.26 | 0.12 | 0.12 | **0.033** | 0.63 (networkx) |
| Graph500 kernels, scale 16 (1.8M edges, 15.5M triangles) | 1.50 | 0.27 | 0.66 | **0.16** | 4.19 |
| Game of Life 256 x 256, 100 generations (stages) | 0.69 | 0.46 | 0.076 | **0.017** | 0.034 (numpy) |
| Game of Life 1024 x 1024, 50 generations (stages) | 4.03 | 2.19 | 0.13 | **0.079** | 0.25 (numpy) |
| Chomp 10 x 10 solved (stages) | 5.64 | **2.02** | - | - | 8.14 (memoized Python) |
| k-means, 160,000 points (stages) | 0.83 | 0.45 | 0.018 | **0.013** | 0.026 (numpy) |
| k-means, 1,000,000 points (stages) | 4.51 | 1.97 | 0.060 | **0.033** | 0.13 (numpy) |

* **State spaces and wavefronts: pdl is as fast as the hand-written GPU code or faster** (the
  cube: 0.28 s against 0.31 s; the 1024 flow field: 0.48 s against 1.06 s), and 8-12x faster
  than pdl on the CPU. The GPU-resident loop runs the 1,525 small iterations of the flow field in
  0.23 s; the hand-written version relaxes the whole grid each pass.
* **Graph kernels: 1.7x behind hand-written PyTorch at scale 16 (3.6x at scale 14), 15x
  ahead of networkx.** Triangle counting is as fast as the hand-written version (both
  enumerate the 67M wedges of the degree-oriented graph: 0.14 s); the rest is the cost of
  materialized relations (the edge weights, the oriented edges, degrees: each a deduplicated
  relation of up to 1.8M rows, where hand-written code applies a mask in place) and of a
  few ms per stratum, which dominates at scale 14. (It was 5x behind: see the README's
  "Graph kernels" section for what changed.)
* **Dense dynamic programs: hand-written code wins by 15x.** Every cell of an alignment
  matrix exists, and an anti-diagonal sweep computes each exactly once in a fixed order; a
  fixpoint has no order, so cells can be revised, and each cell is a joined row. (Writing
  the recurrence so that cells appear when their inputs are final made it 5x faster; a
  version that starts every match at score 2 revises cells along every run of matches.) The
  CKY parser of the tour beats hand-written PyTorch because its chart is sparse - only the
  spans some nonterminal derives exist; here the matrix is dense.
* **k-means: a fun example, not a fast one - 35-60x behind the hand-written version.** Each
  iteration is a stage: a fresh, ordinary program run (its strata, joins, a 1.3M-row min
  aggregate over point x centre pairs, three sums), where hand-written code is three tensor
  operations on a 160,000 x 8 matrix. The answers are exactly numpy's (the same centres, the
  same inertia every iteration). What the formalism gives: Lloyd's algorithm is four rules,
  the seeding three more, the stopping rule nothing at all (the stages end when one repeats
  the last), and switching `start(maximin)` to `start(poor)` shows the classic failure - a
  local optimum, two centres in one blob and one centre for two.
* Programs are short: the flow field is 5 rules (the PyTorch version 20 lines), the graph
  kernels about 15 rules (about 55 lines), and they give more than the measured number (the flow field's
  arrows and routes, every component's size, ...).

## Which GPU problems have a reasonable solution in pdl (or pdl + SWI-Prolog)

| problem | verdict | why |
|---|---|---|
| BFS over state spaces, God's numbers, pattern databases | **yes** (built) | a (min, +) fixpoint over moves; GPU-resident; with SWI-Prolog searching on top |
| shortest paths, flow fields, distance transforms, multi-agent navigation | **yes** (built) | (min, +) over grids or graphs |
| graph analytics: BFS, SSSP, components, triangles, k-hop, reachability | **yes** (built) | joins and min / sum aggregates; slower than specialised kernels |
| image connected-component labelling | **yes** | components on the pixel grid: `graph500.lp`'s `cc` over `../simulation/flow_field`'s neighbours |
| all-pairs shortest paths (Floyd-Warshall) | yes, up to thousands of nodes | `d(I, J, min(D))`; n^2 rows |
| CKY parsing, Viterbi / HMM forward, inside-outside | **yes** (tour 21) | the same rules in the (max, *) and (+, *) semirings; wins when the chart is sparse |
| PageRank, Markov chains, damped walks | yes, with care | float sums with a tolerance converge (`tolerance=`); the weights are a division in the rule (`W is 1 / D`: `/` always gives a float) |
| Smith-Waterman, edit distance, other dense DPs | expressible, not fast (built) | correct and short, but 15x behind an anti-diagonal sweep: dense, ordered, each cell once |
| collision detection (broad phase) | yes, one frame at a time | a join on the grid cell, then a distance check; SWI-Prolog steps the simulation |
| minimax, retrograde analysis (endgame tablebases) | **yes, with stages** (built: `chomp.lp`) | min and max of each other in one recursion is not monotone (pdl rejects it); with the depth or the move count as a stage argument, each stage reads the finished one before |
| Game of Life and other cellular automata | **yes, with stages** (built: `../simulation/life/life.lp`) | the next generation counts the previous one: with the generation as a stage argument, a stage per generation (correct, but a stencil kernel is faster: a generation is dense work) |
| value iteration (MDPs), k-means, label propagation | **yes, with stages** (built: `kmeans.lp`) | a sum under a max (or an argmin, an average) per round, from the previous round (`../tour/22_stages/22_stages.lp`); `kmeans.lp` keeps its means integers (`div`), so that they are exactly numpy's (`/` would give float means); correct, but far behind tensor code |
| neural network inference (small networks) | **yes, with stages** (built: `neural.lp`) | a layer per stage, each unit's input a sum over the layer before, for a whole batch of samples at once; exactly numpy's answers (a test checks all 1,841), in 0.1 s on the CPU. A layer is a matrix product, which tensor code does far better at scale |
| training a small network (gradient descent) | yes, a step per run (built: `neural_2_step.lp`) | backpropagation is two stage recursions and a few sums; a step is exactly PyTorch's (a test checks 25 of them), its gradients derived by `:- gradient`. Carrying the weights from run to run, 1,000 steps fit the spirals in 4.2 s on the CPU, where PyTorch takes 0.13 s. The layers are dense relations (`pdl/dense.py`: tables, sums as `einsum`): 41× faster than rows at 10,240 points, 15× behind PyTorch there; see `docs/notes.md` |
| verifying a network (interval bounds) | **yes, with stages** (built: `neural_4_verify.lp`) | a box's bounds are sums over the layer before, like the activations; 5,781 boxes in 0.4 s on the CPU; a test checks the certificates against 20,000 sampled points |
| the whole training loop | yes, with stages (built: `neural_3_descent.lp`) | the step as a stage: one evaluation trains to the end (4.6 s on the CPU, 936 steps; the carried steps of `neural_2_step.lp`: 4.2 s), and keeps every step (1.2 GB) |
| a pre-trained language model (inference) | **yes, with stages** (built: `llm.lp`) | a small transformer's forward pass is sums over joins, softmax, norms and rotations, a layer per stage; 0.1-0.3 s a piece on the CPU for stories of 10-60 pieces when each run computes the whole sequence again; with a key-value cache (`kcache/5`, `vcache/5`: the keys and values of the pieces before, which `llm.view` carries from step to step) only the new piece is computed (0.08-0.15 s a piece up to 90 pieces). The scores and the heads' mix are tensor contractions (the group of a head a table, `kv_head/2`, not `H // G`; the causal mask in the softmax): every position of a 90-piece story in 0.1 s, not 0.48 s. The 260,000 weights load in about 2 s (numeric facts are read past the general reader) |
| N-body, physics, large-scale training | no | expressible in stages, but a step is a few dense tensor operations, which hand-written tensor code does far better |
| wave function collapse, arc consistency, SAT, Sudoku | no (search) | greatest fixpoints and search: SWI-Prolog's clpfd or fastfd (as for N-queens) |
| ray tracing, rendering, Monte Carlo, hashing | no | floating geometry, randomness, bit operations |

## As web pages

    pdl web --open          # (or: python -m pdl.web --open)

shows these programs (with the tour) in the browser. Each has a page of its own, written as
rules too (`pocket_cube.pl`'s is the cube's): a view (`NAME.view`, see `docs/pages.md`) includes the program or runs it beside,
and derives what the page draws and does. (The pages of Life and the flow field are in
[`../simulation`](../simulation), with Fire: they are benchmarked here, and run there.)

- `cube.view`: the pocket cube in 3D (drag to look around) and unfolded, in PLATO's one bit a dot
  (the PLATO kit, `docs/plato.md`): each face's colour a fill pattern - solid, checker, the two
  hatches, rows, columns - so a solved face reads at a glance; the view keeps where
  each corner cubie is and where its stickers face, and turns it by rules. Scramble it and let
  it solve itself: `pocket_cube.lp`, beside the page on the GPU, gives the distance of the
  position and its 9 neighbours (`ask/8`, `at/2`), and each move is one that gets one closer;
- `neural.view` (part 1; the neural tour's pages are play tabs of `neural.lp`): the network's field as contour lines over the spirals, and the network as a
  diagram whose units fill with their activation where you point - in PLATO's one bit a dot (the
  PLATO kit, `docs/plato.md`), as parts 3 and 4 are: arm 1 dotted, arm 0 dashed (the signed
  ramp's two dithers, as many dots as the network is sure), a unit's activation the same dither
  inside its ring, a weight a line (solid positive, dashed negative). Click a unit to draw its
  own field; Silence (s) silences it: watch the boundary and the count of points on the right
  side of it change. Train runs `neural_2_step.lp` beside the page from its starting weights, a
  batch of steps a tick, and each batch's weights become those `neural.lp` draws: the
  boundary forms as you watch, the loss falling beside it, all 160 points right after about
  1,000 steps. It runs on the CPU (`%! device cpu`): at this size faster than the GPU (20
  steps: 0.08 s against 0.6 s; the GPU wins from some 20,000 points, see `docs/notes.md`);
- `llm.view`: the language model at work. Type a beginning and press Enter, then Next piece (n)
  or Write (w): each step adds `llm.lp`'s likeliest piece (`seq1` becomes the view's `seq`).
  For the piece chosen (click one, or ← →) it shows every feed-forward unit of every layer -
  amber firing positively, teal negatively (kept in pdl's look: sign and size read at a glance) - the likeliest next pieces, every piece against
  every unit of a layer, and that layer's attention heads (↑ ↓: the layer). Point at a unit
  to see where it fires and the pieces it pushes the prediction towards; click to pin it, s
  to silence it and see what the model says without it (marked at once, the predictions
  computed again a moment later, at an alarm). Each step computes only the new piece: the view
  carries the keys and values of the pieces before (`kcache`, `vcache`), each layer's input
  (`xcache`) and what it drew for them, and the map and the heads show the last 64 pieces (a
  step: about 0.08 s at piece 10, 0.15 s at piece 90). A unit silenced in layer L leaves the
  layers before it as they were: their cache stays and `llm.lp` resumes at layer L
  (`resume/4`) - 0.2 s at 90 pieces for layer 5, 0.3 s for layer 1;
- `alignment.view`: a pair's Smith-Waterman matrix as a raster, the read's and the window's
  bases along its sides, the best local alignment traced back from the highest cell and
  written out (matches, mismatches, gaps), and every pair's score below. Choose a pair with
  the slider, ← →, a click on the scores or the list (the copied read that scores least, the
  random one that scores most). `alignment.lp` runs beside the page once, on the GPU. In
  PLATO's orange with shades (the PLATO kit, not one bit: the matrix is a fine heat map), the
  bases four shades, the alignment a white-hot line cut into the heat;
- `chomp.view`: play Chomp against the tablebase, as a PLATO IV touch-panel lesson (the PLATO
  kit, one bit a dot): the bar's squares are 16 × 16 dot characters (`chomp_dots.py`), the
  poison a white-hot skull. Hints show the squares that leave the other player lost in inverse
  video; pointing at a square shows what it takes (those squares shrink to dotted edges); the
  program answers with its quickest win (else it holds out longest). Smaller bars (8 × 8,
  10 × 6, 5 × 3, …) are positions of the 10 × 10 one: no new run. Beside the board, the
  positions decided per stage, won (solid) and lost (chequered), log scale, the position's own
  stage framed;
- `graph500.view`: the R-MAT graph in rings by BFS level from the hub, each ring in its
  parents' order so the BFS tree fans out, and the vertices per level and per degree
  (log-log). Click a vertex: its edges, its way back to the hub, its degree, distance and
  component. Scales 6 to 12 (`scale(10)` by default: about 900 vertices; the file's 14, with
  12,565 vertices, is too many to draw), each a new run of `graph500.lp` beside the page. In
  PLATO's one bit a dot: lines and lit dots (a ring is a level), the charts' bars fill patterns;
- `kmeans.view`: the 160,000 points of the iteration chosen as a raster, a colour per
  cluster, the centres moving to their next places as you step (slider, ← →, Play), with
  their trails, and the inertia falling. Seeds: `start(poor)` runs the program again and
  ends in a local optimum (18 iterations, two centres in one blob). Kept in pdl's look: eight
  clusters of one-cell points are told apart by hue;
- `philosophers.view`: the table, the philosophers thinking, holding a fork or eating, the
  forks where they lie, and the last 48 states. The view runs the program's own commands
  (`cmd/5`) on a state of its own, an integer, a command at a time: click a philosopher, or
  Run (a scheduler at random, or greedy: the naive protocol then deadlocks at once, the
  ordered one never). Beside, every state both protocols reach, per BFS level; 3 to 15 seats.
  In PLATO's one bit a dot: each philosopher a seated figure (thinking, an arm raised with a fork,
  eating white-hot), the last 48 steps a strip of patterns (one fork checkered, eating solid);
- `neural_3_descent.view` (part 3): the whole training run - the loss and the points right step by
  step - and the boundary at the step chosen (slider, ← →, a click on the curves, Play):
  the view gives that step's weights to `neural.lp`, which it includes, to draw. The run
  takes about 5 s on the CPU (`%! device cpu`; 30 s on the GPU, its thousand stages small). One
  bit a dot, as part 1: the loss a solid line, the points right a dashed one;
- `neural_2_step.view` (part 2): a step of gradient descent as three pictures of every weight and bias:
  before, the gradient (derived by pdl: `:- gradient`), after. Point at a cell for its
  three values; Step (→), Train (t: a step a tick), Reset (r); the loss beside. Kept in pdl's
  look: signed weight maps, sign and size read at a glance as amber and teal;
- `neural_4_verify.view` (part 4): the plane in the quadtree's certified squares, each the largest that
  holds it, filled with its arm (one bit a dot, as part 1: arm 1 dotted, arm 0 dashed), the
  undecided ones along the boundary dark, the training points and their nudged boxes (dim:
  robust, white-hot: a nudge could flip it), the most fragile pulsing. Point at the plane: the square that decides there and the bounds over it. The
  sliders change `depth_max` (3 to 7) and `nudge`.

The other pictures: each read pair's Smith-Waterman matrix, Graph500's BFS levels and degree distribution,
the cube's positions by depth, Chomp's positions decided per round, k-means' clusters
iteration by iteration (and its falling inertia). Each file names its pictures and asks for the GPU in comments (`%! device mps`,
`%! view grid alive t=1 x=2 y=3`); edit the sizes in the page (`side(256).`, `gens(100).`,
`scale(14).`) and press Run - or edit the file in any editor: its page redraws.
