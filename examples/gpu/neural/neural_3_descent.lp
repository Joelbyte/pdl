% Training a neural network entirely in Datalog - every step of gradient descent, one program.
%
% Part 3 of the neural network tour (neural.lp lists the parts; this one's page is
% neural_3_descent.view). Part 2, neural_2_step.lp, is one step: the weights in, the next
% weights out, and something outside (the engine's carry) makes the next weights the weights
% and runs it again. Here the step number T is every predicate's first argument, so the whole
% training run is one fixpoint: pdl evaluates it step after step (stage-indexed recursion, as
% kmeans.lp does Lloyd's iterations), each step an ordinary program over the finished step
% before. The weights of step T + 1 come from those of step T and their gradients; training
% stops by a rule - once every training point is on the right side of the boundary, no next
% weights are derived, and a step that derives nothing ends the recursion.
%
% The network and data are neural_2_step.lp's: 2 inputs, two hidden layers of 12 tanh units, a
% sigmoid output, 160 points of two spirals, plain gradient descent on the mean cross-entropy
% plus a small penalty on the squared weights. A stage is one argument, so the layers are
% written out (z1, a1, z2, a2, z3; then d3, d2, d1 back), not a recursion over the layer as
% in neural.lp - and the backward pass by hand: neural_2_step.lp derives it (:- gradient), but
% here the weights are themselves computed, step from step, and a derivation would go back
% through the training loop. Every step is kept - the model is the whole run: loss(T, E) is the loss curve,
% w(T, L, I, J, W) the weights at any step (memory grows with the steps: about 1,000 of them).

% Pictures for pdl web (python -m pdl.web examples/gpu)
%! device mps
%! view chart loss x=1 y=2
%! view chart nright x=1 y=2
%! app neural_3_descent.view
:- use_module(library(aggregate)).   % (aggregate_all: built in)
:- discontiguous w/5, b/4.             % (the start here, the steps further down)

rate(1.0).            % the learning rate
penalty(0.0003).      % on the squared weights (not the biases)
steps(3000).          % a bound, in case it never gets every point right

n(N) :- aggregate_all(count, train(_, _, _, _), N).
input(S, 0, X) :- train(S, X, _, _).
input(S, 1, Y) :- train(S, _, Y, _).

% ---------------------------------------------------------------- the start
w(0, L, I, J, W) :- w0(L, I, J, W).
b(0, L, J, B) :- b0(L, J, B).

% ---------------------------------------------------------------- forward, at step T
% zK(T, S, J, Z): the input of unit J of layer K for point S - weight times activation summed
% over the layer before, plus the bias; aK its tanh; z3 the output's input (one unit)
:- table z1(_, _, _, sum), z2(_, _, _, sum), z3(_, _, sum).
z1(T, S, J, P) :- w(T, 1, I, J, W), input(S, I, V), P is W * V.
z1(T, S, J, B) :- b(T, 1, J, B), train(S, _, _, _).
a1(T, S, J, V) :- z1(T, S, J, Z), V is tanh(Z).
z2(T, S, J, P) :- w(T, 2, I, J, W), a1(T, S, I, V), P is W * V.
z2(T, S, J, B) :- b(T, 2, J, B), train(S, _, _, _).
a2(T, S, J, V) :- z2(T, S, J, Z), V is tanh(Z).
z3(T, S, P) :- w(T, 3, I, 0, W), a2(T, S, I, V), P is W * V.
z3(T, S, B) :- b(T, 3, 0, B), train(S, _, _, _).

% ---------------------------------------------------------------- backward, at step T
% dK: the derivative of the loss by the inputs of layer K - at the output (sigmoid(Z) - C) / N,
% one layer down the weight times it times tanh's derivative 1 - V^2, summed over the units fed
d3(T, S, D) :- z3(T, S, Z), train(S, _, _, C), n(N), D is (1 / (1 + exp(-Z)) - C) / N.
d2(T, S, J, D) :- d3(T, S, G), w(T, 3, J, 0, W), a2(T, S, J, V), D is W * G * (1 - V * V).
:- table d1(_, _, _, sum).
d1(T, S, J, D) :- d2(T, S, M, G), w(T, 2, J, M, W), a1(T, S, J, V), D is W * G * (1 - V * V).

% the gradients: per weight, the sum over the points of the derivative at its unit times the
% activation it carries (+ the penalty's); per bias, the sum of the derivatives
:- table gw(_, _, _, _, sum), gb(_, _, _, sum).
gw(T, 1, I, J, G) :- d1(T, S, J, D), input(S, I, V), G is D * V.
gw(T, 2, I, J, G) :- d2(T, S, J, D), a1(T, S, I, V), G is D * V.
gw(T, 3, I, 0, G) :- d3(T, S, D), a2(T, S, I, V), G is D * V.
gw(T, L, I, J, G) :- w(T, L, I, J, W), penalty(P), G is 2 * P * W.
gb(T, 1, J, G) :- d1(T, _, J, G).
gb(T, 2, J, G) :- d2(T, _, J, G).
gb(T, 3, 0, G) :- d3(T, _, G).

% ---------------------------------------------------------------- how it does, at step T
:- table cross(_, sum), squares(_, sum), nright(_, sum).
cross(T, E) :- z3(T, S, Z), train(S, _, _, C), n(N), E is (max(Z, 0) - Z * C + log(1 + exp(-abs(Z)))) / N.
squares(T, Q) :- w(T, _, _, _, W), Q is W * W.
loss(T, E) :- cross(T, X), squares(T, Q), penalty(P), E is X + P * Q.
right(T, S) :- z3(T, S, Z), train(S, _, _, 1), Z >= 0.
right(T, S) :- z3(T, S, Z), train(S, _, _, 0), Z < 0.
nright(T, 1) :- right(T, _).
done(T) :- nright(T, K), n(K).

% ---------------------------------------------------------------- the next step
% the weights move against their gradients - unless every point is right already (or the
% bound is reached): then nothing more is derived, and training is over
go(T) :- w(T, 1, 0, 0, _), \+ done(T), steps(M), T < M.
w(T1, L, I, J, W1) :- go(T), w(T, L, I, J, W), gw(T, L, I, J, G), rate(R), T1 is T + 1, W1 is W - R * G.
w(T1, L, I, J, W) :- go(T), w(T, L, I, J, W), \+ moved(T, L, I, J), T1 is T + 1.   % (a gradient of exactly 0)
moved(T, L, I, J) :- gw(T, L, I, J, _).
b(T1, L, J, B1) :- go(T), b(T, L, J, B), gb(T, L, J, G), rate(R), T1 is T + 1, B1 is B - R * G.
b(T1, L, J, B) :- go(T), b(T, L, J, B), \+ bmoved(T, L, J), T1 is T + 1.
bmoved(T, L, J) :- gb(T, L, J, _).

% ---------------------------------------------------------------- after training
:- table last(max).
last(T) :- w(T, _, _, _, _).
trained(L, I, J, W) :- last(T), w(T, L, I, J, W).   % (the weights it learnt: neural.lp's w/4)
learnt :- last(T), done(T).

% at the start, half the points are right (a coin); at the end, all of them:
% ?- nright(0, K).
%    K = 80.
% ?- learnt.
%    true.

% ---------------------------------------------------------------- the data and the start
% (written by neural_train.py --descent: neural_2_step.lp's points and starting weights)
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
w0(1, 0, 0, -0.0053). w0(1, 1, 0, 0.3793). w0(1, 0, 1, -0.5820). w0(1, 1, 1, -0.5204). w0(1, 0, 2, -0.2723). w0(1, 1, 2, 0.1896).
w0(1, 0, 3, -0.0140). w0(1, 1, 3, 0.5607). w0(1, 0, 4, -0.0628). w0(1, 1, 4, 0.1871). w0(1, 0, 5, -0.2137). w0(1, 1, 5, -0.1390).
w0(1, 0, 6, -0.6755). w0(1, 1, 6, -0.4683). w0(1, 0, 7, -0.2915). w0(1, 1, 7, 0.0262). w0(1, 0, 8, 0.2795). w0(1, 1, 8, 0.4243).
w0(1, 0, 9, -0.4794). w0(1, 1, 9, -0.3079). w0(1, 0, 10, 0.2568). w0(1, 1, 10, 0.5872). w0(1, 0, 11, -0.1455). w0(1, 1, 11, 0.5291).
w0(2, 0, 0, -0.1685). w0(2, 1, 0, 0.2481). w0(2, 2, 0, 0.1288). w0(2, 3, 0, 0.1399). w0(2, 4, 0, 0.0152). w0(2, 5, 0, -0.1480).
w0(2, 6, 0, 0.0488). w0(2, 7, 0, -0.2695). w0(2, 8, 0, -0.2086). w0(2, 9, 0, -0.1488). w0(2, 10, 0, 0.1821). w0(2, 11, 0, 0.1693).
w0(2, 0, 1, -0.1280). w0(2, 1, 1, -0.0104). w0(2, 2, 1, 0.1846). w0(2, 3, 1, 0.2870). w0(2, 4, 1, 0.1146). w0(2, 5, 1, 0.0390).
w0(2, 6, 1, 0.1936). w0(2, 7, 1, -0.1700). w0(2, 8, 1, 0.0538). w0(2, 9, 1, -0.2238). w0(2, 10, 1, -0.2001). w0(2, 11, 1, -0.1491).
w0(2, 0, 2, 0.1306). w0(2, 1, 2, 0.1161). w0(2, 2, 2, -0.1710). w0(2, 3, 2, 0.0872). w0(2, 4, 2, 0.1585). w0(2, 5, 2, -0.0364).
w0(2, 6, 2, 0.0110). w0(2, 7, 2, 0.0669). w0(2, 8, 2, 0.1791). w0(2, 9, 2, 0.2772). w0(2, 10, 2, -0.2225). w0(2, 11, 2, -0.1058).
w0(2, 0, 3, 0.1135). w0(2, 1, 3, 0.2392). w0(2, 2, 3, 0.2512). w0(2, 3, 3, 0.2547). w0(2, 4, 3, 0.0575). w0(2, 5, 3, -0.2510).
w0(2, 6, 3, 0.0266). w0(2, 7, 3, -0.1806). w0(2, 8, 3, -0.2690). w0(2, 9, 3, 0.2565). w0(2, 10, 3, 0.2195). w0(2, 11, 3, -0.2880).
w0(2, 0, 4, 0.0540). w0(2, 1, 4, -0.0486). w0(2, 2, 4, -0.0475). w0(2, 3, 4, -0.1321). w0(2, 4, 4, 0.1110). w0(2, 5, 4, -0.1710).
w0(2, 6, 4, 0.1058). w0(2, 7, 4, 0.1460). w0(2, 8, 4, 0.2067). w0(2, 9, 4, 0.1079). w0(2, 10, 4, -0.2857). w0(2, 11, 4, -0.1873).
w0(2, 0, 5, 0.1441). w0(2, 1, 5, 0.0604). w0(2, 2, 5, -0.2252). w0(2, 3, 5, -0.1662). w0(2, 4, 5, 0.2716). w0(2, 5, 5, 0.1945).
w0(2, 6, 5, -0.1259). w0(2, 7, 5, -0.0727). w0(2, 8, 5, -0.2750). w0(2, 9, 5, -0.0052). w0(2, 10, 5, -0.2174). w0(2, 11, 5, -0.2227).
w0(2, 0, 6, -0.0159). w0(2, 1, 6, 0.0433). w0(2, 2, 6, -0.1182). w0(2, 3, 6, 0.1713). w0(2, 4, 6, -0.1757). w0(2, 5, 6, 0.2619).
w0(2, 6, 6, 0.1978). w0(2, 7, 6, -0.2434). w0(2, 8, 6, -0.0718). w0(2, 9, 6, 0.0130). w0(2, 10, 6, 0.0421). w0(2, 11, 6, 0.0685).
w0(2, 0, 7, 0.1133). w0(2, 1, 7, 0.0173). w0(2, 2, 7, -0.1409). w0(2, 3, 7, 0.1366). w0(2, 4, 7, -0.2769). w0(2, 5, 7, -0.1711).
w0(2, 6, 7, -0.0723). w0(2, 7, 7, -0.1406). w0(2, 8, 7, -0.1010). w0(2, 9, 7, -0.2366). w0(2, 10, 7, -0.0614). w0(2, 11, 7, 0.0617).
w0(2, 0, 8, -0.1881). w0(2, 1, 8, -0.0148). w0(2, 2, 8, 0.2066). w0(2, 3, 8, -0.0297). w0(2, 4, 8, 0.0080). w0(2, 5, 8, -0.0249).
w0(2, 6, 8, 0.0584). w0(2, 7, 8, 0.1836). w0(2, 8, 8, 0.2734). w0(2, 9, 8, 0.1833). w0(2, 10, 8, 0.2741). w0(2, 11, 8, -0.0209).
w0(2, 0, 9, -0.2593). w0(2, 1, 9, -0.1369). w0(2, 2, 9, 0.1966). w0(2, 3, 9, -0.0019). w0(2, 4, 9, -0.1435). w0(2, 5, 9, -0.2212).
w0(2, 6, 9, -0.2702). w0(2, 7, 9, -0.2436). w0(2, 8, 9, -0.0586). w0(2, 9, 9, 0.1583). w0(2, 10, 9, 0.1561). w0(2, 11, 9, -0.2784).
w0(2, 0, 10, 0.1801). w0(2, 1, 10, -0.2259). w0(2, 2, 10, -0.0610). w0(2, 3, 10, -0.1170). w0(2, 4, 10, -0.0556). w0(2, 5, 10, -0.0567).
w0(2, 6, 10, -0.2590). w0(2, 7, 10, -0.2493). w0(2, 8, 10, -0.0452). w0(2, 9, 10, 0.0037). w0(2, 10, 10, -0.1311). w0(2, 11, 10, 0.1087).
w0(2, 0, 11, -0.2598). w0(2, 1, 11, -0.0195). w0(2, 2, 11, 0.2539). w0(2, 3, 11, -0.1177). w0(2, 4, 11, 0.2607). w0(2, 5, 11, 0.1045).
w0(2, 6, 11, -0.2605). w0(2, 7, 11, 0.1826). w0(2, 8, 11, -0.0333). w0(2, 9, 11, -0.1289). w0(2, 10, 11, 0.2308). w0(2, 11, 11, -0.2333).
w0(3, 0, 0, -0.2036). w0(3, 1, 0, 0.0129). w0(3, 2, 0, -0.2035). w0(3, 3, 0, -0.1589). w0(3, 4, 0, -0.1682). w0(3, 5, 0, 0.0987).
w0(3, 6, 0, -0.1720). w0(3, 7, 0, -0.0063). w0(3, 8, 0, 0.0121). w0(3, 9, 0, 0.1861). w0(3, 10, 0, -0.2182). w0(3, 11, 0, -0.1982).
b0(1, 0, -0.1140). b0(1, 1, 0.0748). b0(1, 2, 0.6403). b0(1, 3, -0.6560). b0(1, 4, -0.4452). b0(1, 5, -0.1790).
b0(1, 6, -0.2756). b0(1, 7, 0.6109). b0(1, 8, -0.4583). b0(1, 9, -0.3255). b0(1, 10, -0.4940). b0(1, 11, -0.6622).
b0(2, 0, 0.0310). b0(2, 1, -0.0604). b0(2, 2, 0.2061). b0(2, 3, 0.0806). b0(2, 4, 0.1387). b0(2, 5, 0.1019).
b0(2, 6, -0.0694). b0(2, 7, -0.0607). b0(2, 8, -0.2379). b0(2, 9, 0.1564). b0(2, 10, 0.2292). b0(2, 11, 0.1975).
b0(3, 0, -0.1676).
