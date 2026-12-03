% k-means clustering - machine learning as stage-indexed recursion.
%
% Lloyd's algorithm: every point joins its nearest centre, every centre moves to the mean of
% its points, again, until no point changes its centre. On a GPU it is a distance matrix and
% a segmented sum per iteration. Here each iteration is a stage T (every predicate of the
% recursion takes it as its first argument): the nearest centre is a min aggregate, the means
% are sum aggregates - aggregates inside the recursion, which plain Datalog cannot have, are
% fine stage by stage. The stage is only ever stepped (T1 = T + 1), so the stages stop by
% themselves when one derives exactly what the one before did: the clustering has converged.
%
% The data come from rules too: blob(B, X, Y) centres, and per blob n(N) points scattered
% around it - each coordinate the sum of three uniform hashes (bell-shaped, the central
% limit theorem in miniature). All coordinates are integers in 0..255; a centre's mean is the
% integer one (div).

% Pictures for pdl web (python -m pdl.web examples/gpu; see pdl/web/views.py):
%! device mps
%! view grid label t=1 x=2 y=3 value=4
%! view chart inertia x=1 y=2
%! view grid moved t=1 x=2 y=3 value=4
%! app kmeans.view

n(20000).                       % points per blob (up to 1,048,576): 8 blobs, 160,000 points
blob(0, 60, 60).   blob(1, 190, 50).  blob(2, 125, 120). blob(3, 50, 185).
blob(4, 200, 190). blob(5, 120, 210). blob(6, 215, 120). blob(7, 45, 120).

dig(0). dig(1). dig(2). dig(3). dig(4). dig(5). dig(6). dig(7). dig(8). dig(9). dig(10).
dig(11). dig(12). dig(13). dig(14). dig(15). dig(16). dig(17). dig(18). dig(19). dig(20).
dig(21). dig(22). dig(23). dig(24). dig(25). dig(26). dig(27). dig(28). dig(29). dig(30). dig(31).
idx(I) :- n(N), dig(A), dig(B), dig(C), dig(D), I is 32768 * A + 1024 * B + 32 * C + D, I < N.

% point P = B * 1000000 + I of blob B: three hashes per coordinate, each 0..22 (sum 0..66)
point(P, X, Y, B) :- blob(B, BX, BY), idx(I), P is B * 1000000 + I,
    H is (P * 40503 + 12345) mod 1000003, H2 is H * H mod 1000003, H3 is H2 * H mod 1000003,
    G is (P * 69069 + 777) mod 999983, G2 is G * G mod 999983, G3 is G2 * G mod 999983,
    X is BX + H mod 23 + H2 mod 23 + H3 mod 23 - 33,
    Y is BY + G mod 23 + G2 mod 23 + G3 mod 23 - 33.
pt(P, X, Y) :- point(P, X, Y, _).

% The k = 8 initial centres. start(maximin): farthest-point seeding (a deterministic cousin of
% k-means++), itself a stage-indexed recursion over K: seed K + 1 is the point farthest from
% the seeds chosen so far (the largest distance to its nearest seed). start(poor): 8 fixed
% points, all from blobs 0 and 2 - k-means then ends in a local optimum (two centres share a
% blob, one serves two). Change the fact and run again.
start(maximin).
first(17).
pick(0, P) :- start(maximin), first(P).
chosen(K, S) :- pick(K, S).
chosen(K1, S) :- chosen(K, S), K < 7, K1 is K + 1.
:- table gap(_, _, min).
gap(K, P, D) :- chosen(K, S), pt(S, SX, SY), pt(P, X, Y),
    DX is max(X, SX) - min(X, SX), DY is max(Y, SY) - min(Y, SY), D is DX * DX + DY * DY.
:- table far(_, max).
far(K, Q) :- gap(K, P, D), Q is D * 10000000 + P.
pick(K1, P) :- far(K, Q), K < 7, P is Q mod 10000000, K1 is K + 1.
seed(K, P) :- start(maximin), pick(K, P).
fixed(0, 17). fixed(1, 424). fixed(2, 901). fixed(3, 13). fixed(4, 2000017).
fixed(5, 2000424). fixed(6, 2000901). fixed(7, 2000013).
seed(C, P) :- start(poor), fixed(C, P).
centre(0, C, X, Y) :- seed(C, P), pt(P, X, Y).

% each point's nearest centre at iteration T: the least D * 16 + C (squared distance first,
% then the lower centre: no ties)
:- table near(_, _, min).
near(T, P, Q) :- pt(P, X, Y), centre(T, C, CX, CY),
    DX is max(X, CX) - min(X, CX), DY is max(Y, CY) - min(Y, CY),
    Q is (DX * DX + DY * DY) * 16 + C.
member(T, C, P) :- near(T, P, Q), C is Q mod 16.

% the new centres: the means of their points
:- table sx(_, _, sum).
sx(T, C, X) :- member(T, C, P), pt(P, X, _).
:- table sy(_, _, sum).
sy(T, C, Y) :- member(T, C, P), pt(P, _, Y).
:- table size(_, _, sum).
size(T, C, N) :- member(T, C, _), N = 1.
centre(T1, C, X, Y) :- sx(T, C, SX), sy(T, C, SY), size(T, C, N), X is SX div N, Y is SY div N, T1 is T + 1.

% for the pictures and the queries: each point's cluster per iteration, the sum of squared
% distances (what k-means minimises), the centres' moves, and how well the clusters match the
% blobs the points came from
label(T, X, Y, C) :- member(T, C, P), pt(P, X, Y).
:- table inertia(_, sum).
inertia(T, D) :- near(T, P, Q), D is Q div 16.
moved(T, X, Y, C) :- centre(T, C, X, Y).
:- table iterations(max).
iterations(T) :- centre(T, _, _, _).
final(C, X, Y) :- iterations(T), centre(T, C, X, Y).
:- table agree(_, _, sum).
agree(C, B, N) :- iterations(T), member(T, C, P), point(P, _, _, B), N = 1.
:- table majority(_, max).
majority(C, N) :- agree(C, _, N).
:- table correct(sum).
correct(N) :- majority(_, N).          % points in their cluster's majority blob

% Converged after four iterations (stage 4 derives what stage 3 did), with every centre
% on a blob (the blob centres: 60 60, 190 50, 125 120, ...):
% ?- iterations(T).
%    T = 4.
% ?- final(C, X, Y).
%    C = 0, X = 60, Y = 60 ;
%    C = 1, X = 200, Y = 190 ;
%    C = 2, X = 190, Y = 50 ;
%    C = 3, X = 50, Y = 185 ;
%    C = 4, X = 125, Y = 120 ;
%    C = 5, X = 215, Y = 120 ;
%    C = 6, X = 120, Y = 210 ;
%    C = 7, X = 45, Y = 120.
% 99.97% of the 160,000 points are in the cluster of their own blob (blobs overlap a little):
% ?- correct(N).
%    N = 159949.
% the sum of squared distances at the start (the inertia chart shows it fall):
% ?- inertia(0, D).
%    D = 214356435.
