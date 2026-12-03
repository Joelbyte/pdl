# NP-complete problems in pdl

How NP-complete (and #P-complete) problems are written in pdl's language: Datalog with stratified
negation, aggregates over semirings (`min`, `max`, `sum` heads), finite sets, and constraints
(CLP over difference bounds, octagons, finite domains). Every program here is exact. None is a
heuristic or a search with pruning. Each one is a **dynamic program** that Datalog evaluates
bottom-up: the relation holds the DP table and the rules hold the recurrence. That is where the
GPU fits. It is also the limit: a problem is "efficient" here only on instances where some DP
state space is small.

Problems marked ✅ are implemented in [`bench/np_problems.py`](../bench/np_problems.py). They are
tested against a standard Python solution on every evaluation path (`tests/test_np.py`) and
benchmarked by [`bench/bench_np.py`](../bench/bench_np.py); the results are in
[`bench/results_np.md`](../bench/results_np.md).

## Four ways to write an NP-complete problem

| family | DP state | language features | efficient when |
|---|---|---|---|
| **A. numbers** (pseudo-polynomial) | (item index, partial sum) | `min`/`max`/`sum` heads, arithmetic | the numbers are small (weights, capacities, times) |
| **B. subsets** | (set of elements done, last element) | finite sets `{X}`, `\/`, `/\`, `\`, `notin`, `card` | the universe is small (≤ ~25 elements; at most 62) |
| **C. path decompositions** | (position, state of a window of w elements) | a set as the window (`S * 2` shifts it), or one CLP(FD) constraint | the elements can be ordered so that related ones are at most w apart (bandwidth w) |
| **D. guess and check** | a whole candidate witness, as a set | sets, negation | the witness space is tiny (Fagin: every NP property is "exists a relation such that …") |

Family D is a completeness argument, not a technique. Every NP problem can be written by
enumerating witnesses, but only A–C give speed-ups.

### Syntax used below

```prolog
S2 = S \/ {W}             % union with a singleton (sets are values: key columns, joinable)
W notin S                 % also: X in S, A subset B, S /\ T = {}, card(S), {A..B}
U = {0..N - 1} \ S        % complement within a universe
L = U \ (U - 1)           % the smallest element of U, as a singleton (sets are integers)
S2 = (S * 2) /\ {1..W}    % shift a window: bit d (vertex I - d) becomes bit d + 1
p(X + 1) :- q(X).         % expressions in head arguments
Q = A div B, R = A mod B  % integer division
```

## The catalogue

### Karp's 21 problems

| # | problem | family | formulation | status |
|---|---|---|---|---|
| 1 | **SAT** | C / D | Bandwidth w: states are the truth values of the last w variables; a clause is checked at its last variable (negation `\+ bad(I, S)`); see [the SAT program](#example-sat-with-a-window) below. Small n: enumerate assignments as sets. | ✅ SAT and #SAT (bandwidth w) |
| 2 | **0-1 integer programming** | A / CLP(FD) | One constraint: knapsack DP over (index, partial sum). Several constraints: one partial-sum column each. Few bounded variables: a CLP(FD) constraint holds every solution at once. | via knapsack ✅ |
| 3 | **Clique** | B | Grow cliques in increasing vertex order: `clq(S2, W) :- clq(S, V), nbrs(W, N), W > V, S subset N, S2 is S \/ {W}`; then `max(K)` over `card(S)`. | expressible |
| 4 | **Set packing** | B | DP over the covered set with disjoint sets: `S /\ F = {}`; `max` of the number of sets. | expressible (like exact cover) |
| 5 | **Vertex cover** | C / B | Complement of a maximum independent set (C: window DP). Small n: B. | ✅ via max independent set |
| 6 | **Set covering** | B | Shortest path over covered sets: `cov(C2, min(K)) :- cov(C, K0), fam(_, F), C2 is C \/ F, K is K0 + 1`. | ✅ set cover |
| 7 | **Feedback node set** | D | Guess the removed set S, check acyclicity of the rest by transitive closure (`reach(S, X, Y)`). | expressible (small n) |
| 8 | **Feedback arc set** | B | Minimum backward arcs over vertex orders, a DP over placed sets: `fas(S2, min(C)) :- fas(S, C0), out(V, O), V notin S, S2 is S \/ {V}, C is C0 + card(O /\ S)`. | expressible |
| 9 | **Directed Hamiltonian cycle** | B | Held–Karp reachability over (visited set, end). | ✅ #Hamiltonian paths |
| 10 | **Undirected Hamiltonian cycle** | B | The same with both arc directions. | ✅ (same program) |
| 11 | **3-SAT** | C / D | As SAT. | ✅ SAT (bandwidth w) |
| 12 | **Chromatic number** | C / B | Bandwidth w: k-colouring as one CLP(FD) constraint per window. Small n: DP over coloured sets, one independent set per colour. | ✅ 3-colouring (bandwidth w) |
| 13 | **Clique cover** | B | Chromatic number of the complement. | expressible |
| 14 | **Exact cover** | B | Cover the smallest uncovered element first (`L is U \ (U - 1)`, `L subset F`), so each cover is counted once. | ✅ #exact cover |
| 15 | **Hitting set** | B | Dual of set cover: DP over hit sets, or set cover of the transposed incidence. | expressible |
| 16 | **Steiner tree** | B | Dreyfus–Wagner: `st(S, V)` grows by edges (shortest paths) and merges disjoint terminal sets at a node (`S1 /\ S2 = {}`). | ✅ Steiner tree |
| 17 | **3-dimensional matching** | B | Exact cover with triples. | via exact cover ✅ |
| 18 | **Knapsack** | A | (max, +) over (item, weight). | ✅ 0/1 knapsack |
| 19 | **Job sequencing** | A | Lawler–Moore: jobs in due-date order, (max, +) over (job, on-time load). | ✅ weighted late jobs |
| 20 | **Partition** | A | Subset sum to half the total. | ✅ partition |
| 21 | **Max cut** | C | Window of sides; a vertex gains `card` of its neighbours on the other side. | ✅ max cut (bandwidth w) |

### Further classics (Garey & Johnson)

| problem | family | formulation | status |
|---|---|---|---|
| **Subset sum** | A | Boolean reachability over (item, sum). | ✅ |
| **#Subset sum** (#P) | A | The same rules with `sum(N)` (counting semiring). | ✅ |
| **Change making / unbounded knapsack** | A | `mc(V, min(K)) :- mc(V0, K0), coin(C), V is V0 + C, …` | ✅ |
| **Multiprocessor scheduling** (makespan, m machines) | A | One load column per machine (m = 2 is partition). | expressible (columns grow with m) |
| **Bin packing** | B | (packed set, load of the open bin), `min` bins: put the item in the open bin if it fits, else open a new one. | expressible |
| **Travelling salesman** | B | Held–Karp: `hp(S2, W, min(C)) :- hp(S, V, C0), d(V, W, D), W notin S, S2 is S \/ {W}, C is C0 + D`. | ✅ TSP |
| **Longest path / longest cycle** | B | Held–Karp with `max`. | expressible |
| **Sequencing with release times and deadlines** | B | `done(S, min(T))`: `T is max(T0, R) + P, T <= D`. | ✅ |
| **Precedence-constrained scheduling** | B | Add `pre(J, P), P subset S` (all predecessors done). | expressible |
| **Shortest common superstring** | B | TSP over strings with overlap weights. | expressible |
| **Independent set / vertex cover / dominating set** (bandwidth w) | C | Window of chosen vertices. Domination needs a second set (dominated-but-unchosen), which fits in the same 62 bits. | ✅ independent set; others expressible |
| **Max 2-SAT** | C | Window DP with `max` over satisfied clauses. | expressible |
| **k-path / subgraph isomorphism for paths** | B | Colour coding: random colours, DP over (colour set, end) — exact for each colouring. | expressible |
| **Graph colouring with k colours** (bandwidth w) | C | CLP(FD): the window's colourings as one constraint, `!=` for edges. | ✅ |
| **Integer feasibility, few variables** | CLP(FD) | Linear constraints with coefficients and `!=` over {0..D−1}. | expressible (≤ 65,536 assignments) |
| **Timed-automaton reachability** (PSPACE) | CLP(DBM) | Zones as difference-bound constraints. | ✅ (Fischer) |

### Windows, bandwidth and decompositions

The family C programs use a **sliding window**: the elements are numbered so that every
constraint (clause, edge) relates elements at most w apart, and the state remembers the last
w of them. That is a path decomposition whose bags are w consecutive elements; the smallest
such w over all orderings is the **bandwidth** (an upper bound on the pathwidth). The ordering
is part of the instance: it is computed beforehand (e.g. by Cuthill–McKee), and a worse
ordering only costs time (2^w states), never correctness. Formulas or graphs with small
pathwidth but large bandwidth need general bags — expressible by giving each position's bag
as data and mapping elements to slots, but not what these programs do.

### Semiring tables: the DP array as one tuple

Families A and C store one tuple per DP entry: `best(I, W, V)` has a row for every reachable
capacity W of every stage I. With **weighted finite-domain constraints** the entries of a stage
become one tuple: a ground key (the stage) and a table of semiring values over the constrained
variables after `;`.

```prolog
best(I ; W, max(V)) :- item(I, WI, VI), I0 is I - 1, best(I0 ; W0, V0), W is W0 + WI, V is V0 + VI.

% max independent set, bandwidth 3: X1..X3 = are vertices I, I-1, I-2 chosen?
% E1..E3: is vertex I adjacent to vertex I-1, I-2, I-3?
mis(I ; C, X1, X2, max(K)) :- mis(I0 ; X1, X2, X3, K0), vert(I, E1, E2, E3), I0 is I - 1,
                              C + E1 * X1 =< 1, C + E2 * X2 =< 1, C + E3 * X3 =< 1, K is K0 + C.
```

On the GPU (`pdl/wgpu.py`) a stage's whole table is computed in one parallel pass, one
thread per edge and assignment, with atomic ⊕ into the head's table. The window is now
constrained variables, not a set value, so the program for width w has w variables. The
generators are `mis_table_program(w)` and `maxcut_table_program(w)` in
[`bench/np_problems.py`](../bench/np_problems.py). The "(tables)" entries there are 0/1
knapsack, #subset sum, change making, max independent set and max cut.

### Example: SAT with a window

A complete program: the instance is `n`, `w` and the clauses; `var` and `slot` are derived.

```prolog
% (x1 v x2) & (~x1 v x3) & (~x2 v ~x3 v x4) & (~x4 v x3), window 3
n(4).  w(3).
cl(2, {0, 1}, {}).        % x1 v x2          ends at x2: x2 is offset 0, x1 offset 1
cl(3, {0}, {2}).          % ~x1 v x3         ends at x3: x3 offset 0, x1 offset 2
cl(4, {0}, {1, 2}).       % ~x2 v ~x3 v x4   ends at x4
cl(4, {1}, {0}).          % ~x4 v x3         ends at x4

var(1).
var(J) :- var(I), n(N), I < N, J is I + 1.
slot(0).
slot(J) :- slot(I), w(W), J is I + 1, J < W.
win({}).
win(S2) :- win(S), slot(X), S2 is S \/ {X}.

bad(I, S) :- cl(I, P, N), win(S), S /\ P #= {}, N \ S #= {}.
sat(0, {}).
sat(I, S2) :- sat(I0, S), var(I), I0 is I - 1, w(W), S2 is (S * 2) /\ {1..W - 1}, \+ bad(I, S2).
sat(I, S2) :- sat(I0, S), var(I), I0 is I - 1, w(W), S2 is ((S * 2) /\ {1..W - 1}) \/ {0}, \+ bad(I, S2).
satisfiable(N) :- n(N), sat(N, _).
```

`sat(I, S)`: some assignment of x1..xI satisfies every clause ending at or before I and has
window S (bit d: x(I−d)). `S * 2` shifts the window, `/\ {1..W - 1}` forgets x(I−w), and bit 0
is the new variable. A clause ending at I has all its variables in the window, so `!bad(I, S2)`
(stratified: `bad` does not depend on `sat`) checks it. With `sum(K)` in the head the same
rules count models; with `max` they solve Max-SAT.

### What does not fit

* **Large instances without small structure.** Random 3-SAT with 200 variables, colouring a
  random graph with 1,000 vertices, or a TSP with 100 cities have no small DP state. A DP
  materializes its whole table, and pdl has no search or pruning (no branch and bound, no
  conflict learning), so a SAT/MIP solver is the right tool for them.
* **Universes beyond 62 elements** (families B and D): sets are 62-bit integers. A larger
  universe needs another encoding (several set columns), and its state space would be
  hopeless anyway.
* **Non-integer optimization** (quadratic or continuous objectives): only integer arithmetic,
  float32 sums, and integer constraint domains are available.

## Theories added for these problems

* **Finite sets** (ground values): `{}`, `{X, Y}`, `{A..B}`, `\/`, `/\`, `\`, `card(S)`,
  `X in S`, `X notin S`, `A subset B`. A set over 0..61 is a bitmask integer. It is a value
  like any other: a key column, joined on, grouped by, aggregated over. Every evaluation path
  supports it, GPU kernels included. The parser turns the comparisons into integer
  operations (`X in S` is `{X} /\ S != 0`). Sets are values, not constrained variables: subset
  DPs need ground sets as keys, and a ground bitmask costs one machine word per tuple.
* **`div` and `mod`**, integers only; division by 0 fails.
* **Expressions in head arguments** (`hp({V}, V) :- node(V).`): bound by `=` in the body.

The existing constraint theories carry over: CLP(FD) for the colourings of a window, and DBM /
octagons for timing.
