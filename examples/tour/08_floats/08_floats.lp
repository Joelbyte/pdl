% 08 - Floats and probabilities
%
% Floats (32-bit on the device, signed) mix with integers in arithmetic and
% comparisons. With sum(V) and * they give the sum-product semiring (probabilities of
% reaching a state); with max(V) and * the Viterbi semiring (the most likely path).
%! app 08_floats.view

% a Markov chain without cycles: where does a game starting at start end?
% @manual markov model prob/2   (the manual prints these lines, and their model)
step(start, a, 0.5). step(start, b, 0.5).
step(a, win, 0.3). step(a, b, 0.7).
step(b, win, 0.4). step(b, lose, 0.6).

:- table prob(_, sum).
prob(start, P) :- P = 1.0.
prob(Y, P) :- prob(X, P0), step(X, Y, Q), P is P0 * Q.
% @end

% ?- prob(win, P).
%    P = 0.49.

% ?- prob(lose, P).
%    P = 0.51.

% the most reliable route: links fail independently
% @manual reliable model best/3   (the manual prints these lines, and their model)
link(s, a, 0.9). link(s, b, 0.5). link(a, b, 0.8). link(a, t, 0.6). link(b, t, 0.95).
:- table best(_, _, max).
best(X, Y, P) :- link(X, Y, P).
best(X, Z, P) :- best(X, Y, P1), link(Y, Z, P2), P is P1 * P2.
% @end

% ?- best(s, t, P).
%    P = 0.684.

% integers and floats compare by value
% ?- link(X, Y, P), P >= 0.8.
%    X = a, Y = b, P = 0.8 ;
%    X = b, Y = t, P = 0.95 ;
%    X = s, Y = a, P = 0.9.
