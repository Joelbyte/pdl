% A neural network in Datalog, in four parts: evaluated, trained (a step, a whole run), verified.
%
% The tour, a program a part, all in this folder, each with its page beside it (NAME.view):
%
%   1  neural.lp            the network evaluated, layer by layer (this file)
%   2  neural_2_step.lp     training it: one step of gradient descent, the gradients derived by
%                           pdl (:- gradient)
%   3  neural_3_descent.lp  the whole training run as one fixpoint, a step a stage, the
%                           backward pass by hand
%   4  neural_4_verify.lp   verifying it: interval bounds over whole boxes of the plane
%
% pdl web lists this file; the other parts are its file tabs (the files menu), and each part's
% page is a play tab of this one (the %! app lines below). neural_train.py (PyTorch) learns
% the weights at the end of this file and writes the facts the other parts start from.
%
% Part 1: evaluating the network, as stage-indexed recursion.
%
% A small multilayer perceptron tells the two arms of a spiral apart: 2 inputs (a point's x
% and y), two hidden layers of 12 tanh units, one sigmoid output (the chance that the point
% is on arm 1). Evaluating it is its definition, written as rules: a unit's input is the sum,
% over the units of the layer before, of weight times activation, plus its bias (a sum
% aggregate); its activation a function of that. The layer is every predicate's first
% argument, so pdl computes each layer in full - all its units, for every sample at once -
% from the finished layer before, and that is the next layer's input (an aggregate inside the
% recursion is fine stage by stage, as in life.lp and kmeans.lp). A batch of samples is just a
% relation: the training points, and the corners of a grid over the plane, whose outputs
% make the picture - contour lines, found by marching squares, in rules too.
%
% The weights at the end were learnt by neural_train.py (PyTorch, on the points these rules
% make; run it again to retrain); pdl only evaluates the network here - part 2,
% neural_2_step.lp, trains it in Datalog too, a step of gradient descent per run. From the
% page (neural.view): off(L, J) silences unit J of layer L (its activation 0), show(L, J)
% picks the field drawn, and while it trains, w and b are the weights neural_2_step.lp has
% reached (replacing these).

% Pictures for pdl web (python -m pdl.web examples/gpu; see pdl/web/views.py), and the four
% parts' pages, a play tab each:
%! device mps
%! view grid field x=1 y=2 value=3
%! app neural.view
%! app neural_2_step.view
%! app neural_3_descent.view
%! app neural_4_verify.view

:- use_module(library(aggregate)).   % (aggregate_all: built in)

% given by the page: silenced units, and the unit whose field is drawn
:- dynamic off/2, show/2.

% ---------------------------------------------------------------- the data: two spirals
n(80).               % points per arm
turns(1.25).         % how far each arm winds
noise(0.035).        % how far a point strays from its arm
% train(S, X, Y, Arm): point I of arm C, at radius 0.1..1, the arms half a turn apart; the
% noise is a hash of S (two uniform offsets in -noise..noise)
train(S, X, Y, C) :- between(0, 1, C), n(N), N1 is N - 1, between(0, N1, I), S is C * N + I,
    turns(T), noise(E), F is I / N, R is 0.1 + 0.9 * F, A is 2 * pi * T * F + C * pi,
    H1 is (S * 40503 + 12345) mod 1000003, H2 is (S * 69069 + 777) mod 999983,
    X is R * cos(A) + E * ((H1 mod 1001) / 500 - 1), Y is R * sin(A) + E * ((H2 mod 1001) / 500 - 1).

% the grid: (res + 1) x (res + 1) corners over -extent..extent
res(40).
extent(1.2).
corner(GX, GY, S, X, Y) :- res(R), extent(E), between(0, R, GX), between(0, R, GY),
    S is 10000 + GY * 100 + GX, X is (2 * GX / R - 1) * E, Y is (2 * GY / R - 1) * E.

% the batch: every sample the network is evaluated on
sample(S, X, Y) :- train(S, X, Y, _).
sample(S, X, Y) :- corner(_, _, S, X, Y).

% ---------------------------------------------------------------- the network
% layer 0 is the input; layers 1 and 2 hidden (tanh); layer 3 the output (sigmoid).
% w(L, I, J, W): the weight from unit I of layer L - 1 to unit J of layer L; b(L, J, B) the
% bias of unit J of layer L (both at the end of the file)
hidden(1). hidden(2).
output(3).
unit(0, 0). unit(0, 1).
unit(L, J) :- b(L, J, _).

% a(L, S, J, V): the activation of unit J of layer L for sample S - the input, or the
% activation function of the unit's input (a silenced unit has none: it adds nothing to the
% next layer, as 0 would)
a(0, S, 0, X) :- sample(S, X, _).
a(0, S, 1, Y) :- sample(S, _, Y).
a(L, S, J, V) :- z(L, S, J, Z), hidden(L), \+ off(L, J), V is tanh(Z).
% z(L, S, J, Z): a unit's input - weight times activation, summed over the layer before, + bias
:- table z(_, _, _, sum).
z(L, S, J, P) :- a(K, S, I, V), L is K + 1, w(L, I, J, W), P is W * V.
z(L, S, J, B) :- sample(S, _, _), b(L, J, B).
out(S, P) :- z(L, S, 0, Z), output(L), P is 1 / (1 + exp(-Z)).

% ---------------------------------------------------------------- how well it does
arm(S, 1) :- out(S, P), P >= 0.5.
arm(S, 0) :- out(S, P), P < 0.5.
right(S) :- train(S, _, _, C), arm(S, C).
wrong(S) :- train(S, _, _, C), \+ arm(S, C).
accuracy(K, N) :- aggregate_all(count, right(_), K), aggregate_all(count, train(_, _, _, _), N).

% ---------------------------------------------------------------- the picture
% the field drawn: the output (the default), or a hidden unit's activation scaled to 0..1
shown(L, J) :- show(L, J).
shown(3, 0) :- \+ chosen.
chosen :- show(_, _).
u(S, P) :- shown(L, 0), output(L), out(S, P).
u(S, U) :- shown(L, J), hidden(L), a(L, S, J, V), U is (V + 1) / 2.
field(GX, GY, U) :- corner(GX, GY, S, _, _), u(S, U).

% contour lines by marching squares: level K / 10 (K = 1..9; 5 is the decision boundary).
% A line crosses a grid edge whose corners lie on either side of the level, at the linearly
% interpolated point: hx on the edge from (GX, GY) to (GX + 1, GY), vx on the one up from it.
level(K, V) :- between(1, 9, K), V is K / 10.
hx(K, GX, GY, X) :- level(K, V), field(GX, GY, U0), GX1 is GX + 1, field(GX1, GY, U1),
    (U0 - V) * (U1 - V) < 0, X is GX + (V - U0) / (U1 - U0).
vx(K, GX, GY, Y) :- level(K, V), field(GX, GY, U0), GY1 is GY + 1, field(GX, GY1, U1),
    (U0 - V) * (U1 - V) < 0, Y is GY + (V - U0) / (U1 - U0).
% the crossings on the sides of cell (CX, CY): 0 bottom, 1 right, 2 top, 3 left
cross(K, CX, CY, 0, X, CY) :- hx(K, CX, CY, X).
cross(K, CX, CY, 2, X, GY) :- hx(K, CX, GY, X), GY > 0, CY is GY - 1.
cross(K, CX, CY, 3, CX, Y) :- vx(K, CX, CY, Y).
cross(K, CX, CY, 1, GX, Y) :- vx(K, GX, CY, Y), GX > 0, CX is GX - 1.
:- table crossings(_, _, _, sum).
crossings(K, CX, CY, 1) :- cross(K, CX, CY, _, _, _).
% two crossings: one segment. Four (a saddle): two, and the value at the cell's centre (the
% mean of its corners) decides which: if it is on the bottom-left corner's side, the
% bottom-right and top-left corners are cut off (sides 0-1 and 2-3), else the other two.
joins(K, CX, CY, E1, E2) :- crossings(K, CX, CY, 2), cross(K, CX, CY, E1, _, _), cross(K, CX, CY, E2, _, _), E1 < E2.
joins(K, CX, CY, E1, E2) :- crossings(K, CX, CY, 4), saddle(K, CX, CY, Side), cut(Side, E1, E2).
centre(K, CX, CY, M, A, V) :- crossings(K, CX, CY, 4), level(K, V), field(CX, CY, A), CX1 is CX + 1,
    CY1 is CY + 1, field(CX1, CY, B), field(CX1, CY1, C), field(CX, CY1, D), M is (A + B + C + D) / 4.
saddle(K, CX, CY, bl) :- centre(K, CX, CY, M, A, V), (M - V) * (A - V) > 0.
saddle(K, CX, CY, br) :- centre(K, CX, CY, M, A, V), (M - V) * (A - V) =< 0.
cut(bl, 0, 1). cut(bl, 2, 3). cut(br, 0, 3). cut(br, 1, 2).
% the segments, in the plane's coordinates
contour(K, X1, Y1, X2, Y2) :- joins(K, CX, CY, E1, E2), cross(K, CX, CY, E1, GX1, GY1), cross(K, CX, CY, E2, GX2, GY2),
    res(R), extent(E), X1 is (2 * GX1 / R - 1) * E, Y1 is (2 * GY1 / R - 1) * E,
    X2 is (2 * GX2 / R - 1) * E, Y2 is (2 * GY2 / R - 1) * E.

% every unit's activation at every grid corner (the page shows them where the pointer is)
probe(GX, GY, L, J, V) :- corner(GX, GY, S, _, _), a(L, S, J, V).
probe(GX, GY, L, 0, P) :- corner(GX, GY, S, _, _), output(L), out(S, P).

% every training point on the right side of the boundary:
% ?- accuracy(K, N).
%    K = 160, N = 160.
% the first point of arm 1, near the centre; the centre itself (the network puts it on arm
% 1's side, p = 0.74), and a corner on arm 0's (p = 0.12):
% ?- arm(80, C).
%    C = 1.
% ?- corner(20, 20, S, _, _), arm(S, C).
%    S = 12020, C = 1.
% ?- corner(10, 20, S, _, _), arm(S, C).
%    S = 12010, C = 0.

% ---------------------------------------------------------------- the weights
% (written by neural_train.py)
w(1, 0, 0, -2.2891). w(1, 1, 0, -4.0710).
w(1, 0, 1, -3.1451). w(1, 1, 1, 1.3703).
w(1, 0, 2, -0.6104). w(1, 1, 2, -0.0417).
w(1, 0, 3, -0.9700). w(1, 1, 3, 3.2741).
w(1, 0, 4, -0.6572). w(1, 1, 4, -3.1836).
w(1, 0, 5, -0.5557). w(1, 1, 5, -0.0321).
w(1, 0, 6, -2.8526). w(1, 1, 6, -2.1579).
w(1, 0, 7, -0.5398). w(1, 1, 7, -0.0296).
w(1, 0, 8, 2.6627). w(1, 1, 8, 0.8334).
w(1, 0, 9, -0.5535). w(1, 1, 9, -0.0318).
w(1, 0, 10, 2.8651). w(1, 1, 10, 0.8340).
w(1, 0, 11, -0.5113). w(1, 1, 11, -0.0146).
w(2, 0, 0, 0.9963). w(2, 1, 0, 1.1827). w(2, 2, 0, -0.2335). w(2, 3, 0, 0.2780). w(2, 4, 0, 1.1331). w(2, 5, 0, -0.2204).
w(2, 6, 0, -1.4277). w(2, 7, 0, -0.2177). w(2, 8, 0, 1.0233). w(2, 9, 0, -0.2200). w(2, 10, 0, 1.0634). w(2, 11, 0, -0.2148).
w(2, 0, 1, 1.3342). w(2, 1, 1, -0.5487). w(2, 2, 1, -0.0974). w(2, 3, 1, -0.3810). w(2, 4, 1, 0.3875). w(2, 5, 1, -0.0873).
w(2, 6, 1, 0.2970). w(2, 7, 1, -0.0822). w(2, 8, 1, 0.6292). w(2, 9, 1, -0.0866). w(2, 10, 1, 0.7335). w(2, 11, 1, -0.0650).
w(2, 0, 2, -1.3515). w(2, 1, 2, 0.4447). w(2, 2, 2, 0.1707). w(2, 3, 2, -1.9468). w(2, 4, 2, 0.8713). w(2, 5, 2, 0.1349).
w(2, 6, 2, -1.4154). w(2, 7, 2, 0.1273). w(2, 8, 2, -1.1623). w(2, 9, 2, 0.1338). w(2, 10, 2, -1.3336). w(2, 11, 2, 0.0925).
w(2, 0, 3, -0.2385). w(2, 1, 3, -0.0316). w(2, 2, 3, -0.0821). w(2, 3, 3, -0.1000). w(2, 4, 3, 0.0739). w(2, 5, 3, -0.0762).
w(2, 6, 3, -0.2375). w(2, 7, 3, -0.0734). w(2, 8, 3, 0.0897). w(2, 9, 3, -0.0758). w(2, 10, 3, 0.0838). w(2, 11, 3, -0.0615).
w(2, 0, 4, -1.4179). w(2, 1, 4, 0.4728). w(2, 2, 4, 0.2132). w(2, 3, 4, -2.0991). w(2, 4, 4, 0.9049). w(2, 5, 4, 0.1565).
w(2, 6, 4, -1.5462). w(2, 7, 4, 0.1432). w(2, 8, 4, -1.2428). w(2, 9, 4, 0.1547). w(2, 10, 4, -1.4169). w(2, 11, 4, 0.0664).
w(2, 0, 5, -0.8590). w(2, 1, 5, -2.1049). w(2, 2, 5, 0.1219). w(2, 3, 5, 0.1029). w(2, 4, 5, -1.6228). w(2, 5, 5, 0.1052).
w(2, 6, 5, 0.1229). w(2, 7, 5, 0.0959). w(2, 8, 5, -1.3944). w(2, 9, 5, 0.1040). w(2, 10, 5, -1.4609). w(2, 11, 5, 0.0472).
w(2, 0, 6, 1.0130). w(2, 1, 6, 1.2381). w(2, 2, 6, -0.2407). w(2, 3, 6, 0.2649). w(2, 4, 6, 1.1673). w(2, 5, 6, -0.2261).
w(2, 6, 6, -1.5019). w(2, 7, 6, -0.2241). w(2, 8, 6, 1.0448). w(2, 9, 6, -0.2259). w(2, 10, 6, 1.0875). w(2, 11, 6, -0.2253).
w(2, 0, 7, -0.4887). w(2, 1, 7, 0.0657). w(2, 2, 7, -0.1058). w(2, 3, 7, -0.3481). w(2, 4, 7, 0.2598). w(2, 5, 7, -0.0999).
w(2, 6, 7, -0.4590). w(2, 7, 7, -0.0997). w(2, 8, 7, 0.1110). w(2, 9, 7, -0.0999). w(2, 10, 7, 0.1011). w(2, 11, 7, -0.1054).
w(2, 0, 8, 1.8767). w(2, 1, 8, 1.1219). w(2, 2, 8, 0.4388). w(2, 3, 8, 0.4971). w(2, 4, 8, -0.3122). w(2, 5, 8, 0.4012).
w(2, 6, 8, 0.2256). w(2, 7, 8, 0.3916). w(2, 8, 8, -0.5278). w(2, 9, 8, 0.3999). w(2, 10, 8, -0.5478). w(2, 11, 8, 0.3781).
w(2, 0, 9, 0.4202). w(2, 1, 9, -0.0311). w(2, 2, 9, 0.1024). w(2, 3, 9, 0.2692). w(2, 4, 9, -0.2049). w(2, 5, 9, 0.0965).
w(2, 6, 9, 0.3852). w(2, 7, 9, 0.0952). w(2, 8, 9, -0.1038). w(2, 9, 9, 0.0963). w(2, 10, 9, -0.0938). w(2, 11, 9, 0.0929).
w(2, 0, 10, -0.4838). w(2, 1, 10, 0.0705). w(2, 2, 10, -0.1078). w(2, 3, 10, -0.3747). w(2, 4, 10, 0.2609). w(2, 5, 10, -0.1010).
w(2, 6, 10, -0.4754). w(2, 7, 10, -0.1008). w(2, 8, 10, 0.1241). w(2, 9, 10, -0.1010). w(2, 10, 10, 0.1159). w(2, 11, 10, -0.1052).
w(2, 0, 11, -0.4745). w(2, 1, 11, 0.0733). w(2, 2, 11, -0.1113). w(2, 3, 11, -0.3970). w(2, 4, 11, 0.2585). w(2, 5, 11, -0.1026).
w(2, 6, 11, -0.4892). w(2, 7, 11, -0.1023). w(2, 8, 11, 0.1364). w(2, 9, 11, -0.1026). w(2, 10, 11, 0.1295). w(2, 11, 11, -0.1056).
w(3, 0, 0, -2.6341). w(3, 1, 0, 1.6809). w(3, 2, 0, -3.8159). w(3, 3, 0, -0.4510). w(3, 4, 0, -4.0443). w(3, 5, 0, 3.3822).
w(3, 6, 0, -2.7492). w(3, 7, 0, -0.9167). w(3, 8, 0, 2.8467). w(3, 9, 0, 0.7728). w(3, 10, 0, -0.9405). w(3, 11, 0, -0.9615).
b(1, 0, 0.0465). b(1, 1, -0.6096). b(1, 2, 0.1020). b(1, 3, -1.8368). b(1, 4, -1.0481). b(1, 5, 0.0580).
b(1, 6, -2.5295). b(1, 7, 0.0257). b(1, 8, -1.3504). b(1, 9, 0.0538). b(1, 10, -1.3907). b(1, 11, -0.1730).
b(2, 0, 0.6114). b(2, 1, 1.3162). b(2, 2, -4.1344). b(2, 3, 0.4987). b(2, 4, -4.4732). b(2, 5, -2.7865).
b(2, 6, 0.6006). b(2, 7, 0.0126). b(2, 8, 0.0095). b(2, 9, -0.1160). b(2, 10, 0.0142). b(2, 11, 0.0203).
b(3, 0, -3.3350).
