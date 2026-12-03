% Verifying a neural network in Datalog - interval bounds, layer by layer.
%
% Part 4 of the neural network tour (neural.lp lists the parts; this one's page is
% neural_4_verify.view). Part 1's network, neural.lp's, tells two spirals apart; it answers for
% the points we ask about. This asks about whole boxes of the plane at once: for every point
% (x, y) in a box, which arm can the network say? Interval arithmetic answers soundly: each
% unit gets a lower and an upper bound, valid for every point of the box - through a weight W
% the bounds of W * V are min(W lo, W hi) and max(W lo, W hi), sums of bounds bound the sum,
% and tanh and the sigmoid are increasing, so the bounds go through them. If the output's lower
% bound is above one half, every point of the box is arm 1: certified. (Abstract interpretation
% with the interval domain, as verifiers of networks do - AI2, DeepPoly - with richer domains.)
%
% The layer is the stage, as in neural.lp, and the boxes are a batch: a quadtree over the
% plane (every square to depth 6, 5,461 of them, all at once), plus a box around every
% training point - of width 0 (that is the network evaluated there: an interval of one value)
% and nudged by 0.02 in every direction. A square of the plane is decided by its largest
% certified ancestor; near the boundary nothing is certified, however small.
%
% Sound up to float32 rounding: certified needs the output's bound beyond a margin (1e-3, far
% above the rounding of these sums).

%! device mps
%! view grid picture x=1 y=2 value=3
%! view grid depth x=1 y=2 value=3
%! app neural_4_verify.view
:- use_module(library(aggregate)).   % (aggregate_all: built in)

depth_max(6).
extent(1.2).          % the plane: -extent..extent, as neural.lp's picture
nudge(0.02).          % how far a training point is pushed
margin(0.001).        % the output's input (a logit) must be beyond it: certified

hidden(1). hidden(2).
output(3).
unit(L, J) :- b(L, J, _).

% ---------------------------------------------------------------- the boxes
% box(B, X0, X1, Y0, Y1). The squares of the quadtree: depth D, column I, row J (from the
% bottom left), B = D * 1000000 + I * 1000 + J
square(D, I, J) :- depth_max(M), between(0, M, D), K is (1 << D) - 1, between(0, K, I), between(0, K, J).
box(B, X0, X1, Y0, Y1) :- square(D, I, J), B is D * 1000000 + I * 1000 + J, extent(E),
    S is 2 * E / (1 << D), X0 is I * S - E, X1 is X0 + S, Y0 is J * S - E, Y1 is Y0 + S.
% each training point S as it is (8000000 + S) and nudged (9000000 + S)
box(B, X, X, Y, Y) :- train(S, X, Y, _), B is 8000000 + S.
box(B, X0, X1, Y0, Y1) :- train(S, X, Y, _), nudge(E), B is 9000000 + S,
    X0 is X - E, X1 is X + E, Y0 is Y - E, Y1 is Y + E.

% ---------------------------------------------------------------- bounds, layer by layer
% lo(L, B, J, V), hi(L, B, J, V): unit J of layer L over box B is in [lo, hi]
lo(0, B, 0, X0) :- box(B, X0, _, _, _).
lo(0, B, 1, Y0) :- box(B, _, _, Y0, _).
lo(L, B, J, V) :- zb(L, B, J, Lo, _), hidden(L), V is tanh(Lo).
hi(0, B, 0, X1) :- box(B, _, X1, _, _).
hi(0, B, 1, Y1) :- box(B, _, _, _, Y1).
hi(L, B, J, V) :- zb(L, B, J, _, Hi), hidden(L), V is tanh(Hi).
% the input of a unit: bias + the sum of each weight's least (greatest) product with its input
:- table zlo(_, _, _, sum), zhi(_, _, _, sum).
zlo(L, B, J, P) :- lo(K, B, I, A), hi(K, B, I, C), L is K + 1, w(L, I, J, W), P is min(W * A, W * C).
zlo(L, B, J, X) :- lo(K, B, 0, _), L is K + 1, b(L, J, X).
zhi(L, B, J, P) :- lo(K, B, I, A), hi(K, B, I, C), L is K + 1, w(L, I, J, W), P is max(W * A, W * C).
zhi(L, B, J, X) :- lo(K, B, 0, _), L is K + 1, b(L, J, X).
% (a sum of exactly 0 has no row: it is 0 then - so every unit of every box has its bounds)
fed(L, B, J) :- lo(K, B, 0, _), L is K + 1, unit(L, J).
zb(L, B, J, Lo, Hi) :- fed(L, B, J), lo_in(L, B, J, Lo), hi_in(L, B, J, Hi).
lo_in(L, B, J, Z) :- zlo(L, B, J, Z).
lo_in(L, B, J, 0.0) :- fed(L, B, J), \+ has_lo(L, B, J).
has_lo(L, B, J) :- zlo(L, B, J, _).
hi_in(L, B, J, Z) :- zhi(L, B, J, Z).
hi_in(L, B, J, 0.0) :- fed(L, B, J), \+ has_hi(L, B, J).
has_hi(L, B, J) :- zhi(L, B, J, _).

% ---------------------------------------------------------------- what is certain
% certain(B, Arm): every point of box B is that arm (the output's input beyond the margin)
certain(B, 1) :- output(L), zb(L, B, 0, Lo, _), margin(M), Lo > M.
certain(B, 0) :- output(L), zb(L, B, 0, _, Hi), margin(M), Hi < -M.
% p(B, PLo, PHi): the chance of arm 1 over the box, as an interval
p(B, PLo, PHi) :- output(L), zb(L, B, 0, Lo, Hi), PLo is 1 / (1 + exp(-Lo)), PHi is 1 / (1 + exp(-Hi)).

% the plane at the finest squares: decided by the largest certified square holding it
cell(I, J) :- depth_max(M), K is (1 << M) - 1, between(0, K, I), between(0, K, J).
holds(I, J, D, B) :- cell(I, J), depth_max(M), between(0, M, D), Sh is M - D,
    P is I >> Sh, Q is J >> Sh, B is D * 1000000 + P * 1000 + Q.
:- table at_depth(_, _, min).
at_depth(I, J, D) :- holds(I, J, D, B), certain(B, _).
decided(I, J, A) :- at_depth(I, J, D), holds(I, J, D, B), certain(B, A).
settled(I, J) :- at_depth(I, J, _).
picture(I, J, V) :- decided(I, J, A), V is float(A).
picture(I, J, 0.5) :- cell(I, J), \+ settled(I, J).        % (undecided: drawn between)
depth(I, J, D) :- at_depth(I, J, D).

% ---------------------------------------------------------------- fun queries
% Is any quarter of the plane (or the whole of it) one arm, everywhere?
quarter(B, A) :- certain(B, A), B < 2000000.
% How much of the plane is decided (finest squares, of 4,096)?
share(K) :- aggregate_all(count, settled(_, _), K).
% The largest certified squares: their depth, and how many there are at it
:- table largest(min).
largest(D) :- certain(B, _), B < 8000000, D is B // 1000000.
how_many_largest(D, K) :- largest(D), aggregate_all(count, (certain(B, _), B // 1000000 =:= D, B < 8000000), K).
% The origin: which arm, decided at which depth?
origin(A, D) :- depth_max(M), H is 1 << (M - 1), decided(H, H, A), at_depth(H, H, D).
% Width-0 boxes are the network itself: every training point on its arm
exact_right(K) :- aggregate_all(count, (train(S, _, _, C), B is 8000000 + S, certain(B, C)), K).
% Soundness: no training point inside a square certified for the other arm
contradiction(S, B) :- train(S, X, Y, C), certain(B, A), A =\= C, B < 8000000,
    box(B, X0, X1, Y0, Y1), X0 =< X, X =< X1, Y0 =< Y, Y =< Y1.
% Robust: still certainly its arm when nudged 0.02 in any direction
robust(S) :- train(S, _, _, C), B is 9000000 + S, certain(B, C).
robust_count(K) :- aggregate_all(count, robust(_), K).
% Fragile: right where it is, but a nudge could flip it - the most fragile: the widest doubt
% (the chance of arm 1 over its nudged box spans the most)
fragile(S) :- train(S, _, _, C), B is 8000000 + S, certain(B, C), \+ robust(S).
spread(S, W) :- fragile(S), B is 9000000 + S, p(B, PLo, PHi), W is PHi - PLo.
:- table widest(max).
widest(W) :- spread(_, W).
most_fragile(S, W) :- widest(W), spread(S, W).
% Which arm owns more of the certain plane (finest squares)?
area(A, K) :- between(0, 1, A), aggregate_all(count, decided(_, _, A), K).
% Steadfast units: hidden units whose sign is the same over the whole plane
steadfast(L, J, plus) :- hidden(L), lo(L, 0, J, V), V > 0.
steadfast(L, J, minus) :- hidden(L), hi(L, 0, J, V), V < 0.

% No quarter of the plane is one arm everywhere - the spirals wind through all of them:
% ?- quarter(B, A).
%    false.
% Most of the plane is decided (of 4,096 finest squares), the rest hugs the boundary:
% ?- share(K).
%    K = 3374.
% ?- area(A, K).
%    A = 0, K = 1703 ;
%    A = 1, K = 1671.
% The largest certified square is a sixteenth of the plane, and there is one:
% ?- how_many_largest(D, K).
%    D = 2, K = 1.
% The origin is not decided: the boundary passes right by it:
% ?- origin(A, D).
%    false.
% Width-0 boxes are the network itself - every training point on its arm - and no point lies
% in a square certified for the other arm (were there one, the bounds would be unsound):
% ?- exact_right(K).
%    K = 160.
% ?- contradiction(S, B).
%    false.
% Nudged by 0.02 in any direction, 140 points stay certainly theirs; the most fragile is the
% innermost point of arm 1, where the arms start:
% ?- robust_count(K).
%    K = 140.
% ?- most_fragile(S, _).
%    S = 80.
% No hidden unit keeps its sign over the whole plane:
% ?- steadfast(L, J, Sign).
%    false.

% ---------------------------------------------------------------- the network and its data
% (written by neural_train.py --verify: neural.lp's weights and training points)
w(1, 0, 0, -2.2891). w(1, 1, 0, -4.0710). w(1, 0, 1, -3.1451). w(1, 1, 1, 1.3703). w(1, 0, 2, -0.6104). w(1, 1, 2, -0.0417).
w(1, 0, 3, -0.9700). w(1, 1, 3, 3.2741). w(1, 0, 4, -0.6572). w(1, 1, 4, -3.1836). w(1, 0, 5, -0.5557). w(1, 1, 5, -0.0321).
w(1, 0, 6, -2.8526). w(1, 1, 6, -2.1579). w(1, 0, 7, -0.5398). w(1, 1, 7, -0.0296). w(1, 0, 8, 2.6627). w(1, 1, 8, 0.8334).
w(1, 0, 9, -0.5535). w(1, 1, 9, -0.0318). w(1, 0, 10, 2.8651). w(1, 1, 10, 0.8340). w(1, 0, 11, -0.5113). w(1, 1, 11, -0.0146).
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
train(0, 0.088310, 0.019390, 0). train(1, 0.131434, 0.030294, 0). train(2, 0.103206, 0.043289, 0).
train(3, 0.143461, 0.058216, 0). train(4, 0.111773, 0.074879, 0). train(5, 0.148020, 0.093046, 0).
train(6, 0.111831, 0.112448, 0). train(7, 0.143146, 0.132788, 0). train(8, 0.101660, 0.153740, 0).
train(9, 0.127392, 0.174958, 0). train(10, 0.150189, 0.196077, 0). train(11, 0.099945, 0.216720, 0).
train(12, 0.116811, 0.236502, 0). train(13, 0.060703, 0.255037, 0). train(14, 0.071866, 0.271942, 0).
train(15, 0.010312, 0.287966, 0). train(16, 0.016380, 0.300510, 0). train(17, -0.049828, 0.310358, 0).
train(18, -0.047885, 0.317198, 0). train(19, -0.117607, 0.320750, 0). train(20, -0.118492, 0.320771, 0).
train(21, -0.190287, 0.317056, 0). train(22, -0.192431, 0.309446, 0). train(23, -0.194549, 0.297827, 0).
train(24, -0.266250, 0.282139, 0). train(25, -0.267200, 0.262372, 0). train(26, -0.336502, 0.238571, 0).
train(27, -0.333816, 0.210836, 0). train(28, -0.398810, 0.179324, 0). train(29, -0.390886, 0.145364, 0).
train(30, -0.449744, 0.106982, 0). train(31, -0.434829, 0.065615, 0). train(32, -0.485900, 0.021630, 0).
train(33, -0.462471, -0.024561, 0). train(34, -0.504379, -0.072501, 0). train(35, -0.471229, -0.121698, 0).
train(36, -0.432889, -0.171625, 0). train(37, -0.459282, -0.221729, 0). train(38, -0.410180, -0.271433, 0).
train(39, -0.425699, -0.320150, 0). train(40, -0.365739, -0.367279, 0). train(41, -0.370543, -0.412222, 0).
train(42, -0.300144, -0.454386, 0). train(43, -0.294918, -0.493192, 0). train(44, -0.215026, -0.526958, 0).
train(45, -0.200975, -0.557395, 0). train(46, -0.113048, -0.582885, 0). train(47, -0.091868, -0.602972, 0).
train(48, 0.002170, -0.617250, 0). train(49, 0.098414, -0.625364, 0). train(50, 0.125887, -0.627020, 0).
train(51, 0.224629, -0.621989, 0). train(52, 0.253528, -0.610107, 0). train(53, 0.352010, -0.591288, 0).
train(54, 0.379206, -0.565515, 0). train(55, 0.474520, -0.532851, 0). train(56, 0.497078, -0.493438, 0).
train(57, 0.586294, -0.447494, 0). train(58, 0.601321, -0.394196, 0). train(59, 0.681617, -0.336159, 0).
train(60, 0.686397, -0.272709, 0). train(61, 0.755194, -0.204366, 0). train(62, 0.747316, -0.131714, 0).
train(63, 0.802406, -0.055401, 0). train(64, 0.849960, 0.023870, 0). train(65, 0.819547, 0.105347, 0).
train(66, 0.851022, 0.188234, 0). train(67, 0.804038, 0.271701, 0). train(68, 0.818616, 0.354891, 0).
train(69, 0.754583, 0.436932, 0). train(70, 0.752139, 0.516939, 0). train(71, 0.671293, 0.594031, 0).
train(72, 0.652427, 0.667337, 0). train(73, 0.555735, 0.737126, 0). train(74, 0.521499, 0.800336, 0).
train(75, 0.410650, 0.857303, 0). train(76, 0.363642, 0.907295, 0). train(77, 0.311078, 0.949634, 0).
train(78, 0.183630, 0.983708, 0). train(79, 0.122254, 1.008979, 0). train(80, -0.112320, 0.024990, 1).
train(81, -0.090624, 0.014086, 1). train(82, -0.137716, 0.001091, 1). train(83, -0.113151, -0.013836, 1).
train(84, -0.156783, -0.030499, 1). train(85, -0.128210, -0.048666, 1). train(86, -0.167341, -0.068068, 1).
train(87, -0.133836, -0.087288, 1). train(88, -0.167670, -0.108240, 1). train(89, -0.128582, -0.129458, 1).
train(90, -0.086559, -0.150577, 1). train(91, -0.111635, -0.171220, 1). train(92, -0.063681, -0.191002, 1).
train(93, -0.082893, -0.209537, 1). train(94, -0.029236, -0.226442, 1). train(95, -0.043002, -0.241346, 1).
train(96, 0.015750, -0.253890, 1). train(97, 0.006638, -0.263738, 1). train(98, 0.069515, -0.270578, 1).
train(99, 0.063637, -0.274130, 1). train(100, 0.129342, -0.274151, 1). train(101, 0.125817, -0.270436, 1).
train(102, 0.192781, -0.261706, 1). train(103, 0.259719, -0.250087, 1). train(104, 0.256100, -0.234399, 1).
train(105, 0.321590, -0.214632, 1). train(106, 0.315572, -0.190831, 1). train(107, 0.377706, -0.163096, 1).
train(108, 0.367380, -0.131583, 1). train(109, 0.424276, -0.096504, 1). train(110, 0.407814, -0.058122, 1).
train(111, 0.457719, -0.016755, 1). train(112, 0.433470, 0.027230, 1). train(113, 0.474861, 0.073421, 1).
train(114, 0.441449, 0.121361, 1). train(115, 0.473119, 0.170558, 1). train(116, 0.499599, 0.221605, 1).
train(117, 0.450672, 0.271709, 1). train(118, 0.466390, 0.321413, 1). train(119, 0.406589, 0.370130, 1).
train(120, 0.411449, 0.417259, 1). train(121, 0.340933, 0.462202, 1). train(122, 0.335354, 0.504366, 1).
train(123, 0.254807, 0.543172, 1). train(124, 0.239457, 0.578058, 1). train(125, 0.150085, 0.608495, 1).
train(126, 0.126978, 0.633985, 1). train(127, 0.030478, 0.654072, 1). train(128, 0.001260, 0.668350, 1).
train(129, -0.030164, 0.676464, 1). train(130, -0.133237, 0.678120, 1). train(131, -0.167159, 0.674209, 1).
train(132, -0.271378, 0.662327, 1). train(133, -0.305040, 0.643507, 1). train(134, -0.407556, 0.617735, 1).
train(135, -0.438050, 0.585071, 1). train(136, -0.535928, 0.545658, 1). train(137, -0.560324, 0.499714, 1).
train(138, -0.650671, 0.447536, 1). train(139, -0.666148, 0.389499, 1). train(140, -0.746247, 0.326049, 1).
train(141, -0.750224, 0.257706, 1). train(142, -0.747596, 0.185054, 1). train(143, -0.807936, 0.108741, 1).
train(144, -0.790670, 0.029470, 1). train(145, -0.835577, -0.050887, 1). train(146, -0.802231, -0.133774, 1).
train(147, -0.830568, -0.217240, 1). train(148, -0.780606, -0.300431, 1). train(149, -0.791893, -0.382472, 1).
train(150, -0.724629, -0.462479, 1). train(151, -0.719103, -0.539571, 1). train(152, -0.635417, -0.612877, 1).
train(153, -0.614044, -0.681546, 1). train(154, -0.515269, -0.744756, 1). train(155, -0.479741, -0.801723, 1).
train(156, -0.367912, -0.851715, 1). train(157, -0.250528, -0.894054, 1). train(158, -0.198400, -0.928128, 1).
train(159, -0.072204, -0.953399, 1).
