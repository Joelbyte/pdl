% Graph analytics on a Graph500-style graph: a Kronecker (R-MAT) graph is made in rules,
% then the kernels GPU graph libraries (Gunrock, cuGraph) are measured with: breadth-first
% search, shortest paths, connected components, triangle counting. Each is a few rules.
%
% R-MAT: edge K picks, at each of scale(S) levels, a quadrant of the adjacency matrix with
% probabilities 57 / 19 / 19 / 5 %, i.e. a bit of its source and of its target, so a few
% vertices get huge degrees.

% Pictures for pdl web (python -m pdl.web examples/gpu; see pdl/web/views.py):
%! device mps
%! view histogram bfs col=2
%! view histogram sssp col=2
%! view histogram degree col=2
%! app graph500.view

scale(14).
edgefactor(16).
dig(0). dig(1). dig(2). dig(3). dig(4). dig(5). dig(6). dig(7). dig(8). dig(9). dig(10).
dig(11). dig(12). dig(13). dig(14). dig(15). dig(16). dig(17). dig(18). dig(19). dig(20).
dig(21). dig(22). dig(23). dig(24). dig(25). dig(26). dig(27). dig(28). dig(29). dig(30). dig(31).
num(N) :- dig(A), dig(B), dig(C), dig(D), N is 32768 * A + 1024 * B + 32 * C + D.
pow2(0, 1).
pow2(L, P) :- pow2(L0, P0), L0 < 24, L is L0 + 1, P is 2 * P0.
edge_id(K) :- scale(S), pow2(S, P), edgefactor(F), num(K), K < F * P.

% r(K, L, U, V, H): the first L bits of edge K's endpoints; H, a random state carried along
% (Park and Miller's generator: H := H * 48271 mod (2^31 - 1)), decides the next bits
r(K, 0, 0, 0, H) :- edge_id(K), H is (K * 16807 + 12345) mod 2147483647.
r(K, L, U, V, H) :- r(K, L0, U0, V0, H0), scale(S), L0 < S, L is L0 + 1,
                    H is H0 * 48271 mod 2147483647, P is H * 100 div 2147483647,
                    quadrant(P, BU, BV), U is 2 * U0 + BU, V is 2 * V0 + BV.
quadrant(P, 0, 0) :- num(P), P < 57.
quadrant(P, 0, 1) :- num(P), P >= 57, P < 76.
quadrant(P, 1, 0) :- num(P), P >= 76, P < 95.
quadrant(P, 1, 1) :- num(P), P >= 95, P < 100.

% the undirected simple graph (no self loops)
e(U, V) :- scale(S), r(_, S, U, V, _), U \= V.
e(V, U) :- scale(S), r(_, S, U, V, _), U \= V.

% ---------------------------------------------------------------- the kernels (from e/2)
% a weight 1..10 per edge, for shortest paths
w(U, V, W) :- e(U, V), W is (min(U, V) * 7919 + max(U, V) * 104729) mod 10 + 1.
vertex(V) :- e(V, _).
:- table degree(_, sum).
degree(V, N) :- e(V, _), N = 1.

% 1. breadth-first search from the vertex of highest degree
:- table top(max).
top(D) :- degree(_, D).
:- table root(min).
root(V) :- top(D), degree(V, D).
:- table bfs(_, min).
bfs(V, D) :- root(V), D = 0.
bfs(W, D) :- bfs(V, D0), e(V, W), D is D0 + 1.

% 2. single-source shortest paths from the same root (the (min, +) semiring)
:- table sssp(_, min).
sssp(V, D) :- root(V), D = 0.
sssp(W, D) :- sssp(V, D0), w(V, W, X), D is D0 + X.

% 3. connected components: every vertex takes the smallest label it can reach
:- table cc(_, min).
cc(V, L) :- vertex(V), L = V.
cc(W, L) :- cc(V, L), e(V, W).

% 4. triangles: edges oriented from the lower to the higher (degree, id), so that each
%    triangle is found once and wedges at hubs are not enumerated
up(U, V) :- e(U, V), degree(U, DU), degree(V, DV), DU < DV.
up(U, V) :- e(U, V), degree(U, D), degree(V, D), U < V.
:- table triangles(sum).
triangles(N) :- up(A, B), up(A, C), up(B, C), N = 1.

:- table edges(sum).
edges(N) :- e(_, _), N = 1.
:- table vertices(sum).
vertices(N) :- vertex(_), N = 1.
:- table reached(sum).
reached(N) :- bfs(_, _), N = 1.
:- table depth(max).
depth(D) :- bfs(_, D).
:- table components(sum).
components(N) :- cc(V, V), N = 1.
:- table giant(max).
giant(N) :- component_size(_, N).
:- table component_size(_, sum).
component_size(L, N) :- cc(_, L), N = 1.
:- table farthest(max).
farthest(D) :- sssp(_, D).

% ?- vertices(N).
%    N = 12565.
% ?- edges(N).
%    N = 424700.
% the hub: its degree (R-MAT's skew)
% ?- top(D).
%    D = 3546.
% ?- reached(N).
%    N = 12561.
% ?- depth(D).
%    D = 4.
% ?- components(N).
%    N = 3.
% ?- giant(N).
%    N = 12561.
% ?- farthest(D).
%    D = 23.
% ?- triangles(N).
%    N = 2814905.
