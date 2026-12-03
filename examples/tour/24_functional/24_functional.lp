% 24 - A small functional language, evaluated in parallel
%
% Recursive functions over integers: fun(Name, Parameters, Body) defines a function;
% expressions are numbers, variable names, plus, minus, times, div, mod, lt, eq (true is 1,
% false 0), if(C, Then, Else), let(X, E, In) and call(Function, Arguments).
%
% The semantics is big-step: eval(E, Env, V) - expression E has value V in environment Env,
% a list of v(Name, Value). The rules say what the value is, not in which order to compute
% it: a call's arguments, the two operands of plus, the two recursive calls of a divide and
% conquer, are independent. Read bottom-up, set-at-a-time, everything that is needed is
% computed at once - for free:
%
%   * in parallel: all the calls at one depth of the call tree are evaluated together, in
%     the same iterations (as tensor operations), so the iterations follow the depth of the
%     computation, not its size. The sum of the squares one by one, seq(1, 400), takes
%     8,036 iterations (20 per call, one call after another); by halves, sum(1, 400) takes
%     270 - and sum(1, 40000), 100 times the calls, 452 (26 per level of the call tree);
%   * shared: an expression in an environment is one fact, computed once - naive fib(25)
%     makes 242,785 calls, here 26.
%
% The one order the semantics does fix, it fixes on purpose: if evaluates its condition, then
% only the branch it picks (eagerly, both branches of a recursion would never stop). As in
% 23_interpreter.lp, need(E, Env) is the demand: only what a program's main expression
% needs is evaluated.

% the picture (pdl web): the call tree of sum(1, 16), a row per depth
%! view graph calls name=args nodes=leaf layout=layers
%! app 24_functional.view

% fib, naively: two recursive calls
fun(fib, [n], if(lt(n, 2), n, plus(call(fib, [minus(n, 1)]), call(fib, [minus(n, 2)])))).

% the sum of the squares lo^2 + ... + hi^2: by halves (divide and conquer), and one by one
fun(sum, [lo, hi], if(eq(lo, hi), times(lo, lo),
                      plus(call(sum, [lo, div(plus(lo, hi), 2)]),
                           call(sum, [plus(div(plus(lo, hi), 2), 1), hi])))).
fun(seq, [lo, hi], if(lt(hi, lo), 0, plus(times(lo, lo), call(seq, [plus(lo, 1), hi])))).

% Euclid's algorithm, and a let
fun(gcd, [a, b], if(eq(b, 0), a, call(gcd, [b, mod(a, b)]))).
fun(pow, [x, k], if(eq(k, 0), 1,
                    let(h, call(pow, [x, div(k, 2)]),
                        if(eq(mod(k, 2), 0), times(h, h), times(x, times(h, h)))))).

main(fib25, call(fib, [25])).
main(squares, call(sum, [1, 1000])).
main(squares_seq, call(seq, [1, 100])).
main(gcd, call(gcd, [1071, 462])).
main(pow, call(pow, [3, 13])).
main(tree, call(sum, [1, 16])).

% ---------------------------------------------------------------- the semantics
% @manual funEval   (an excerpt in the manual)
need(E, []) :- main(_, E).
result(M, V) :- main(M, E), eval(E, [], V).

eval(N, Env, N) :- need(N, Env), integer(N).
eval(X, Env, V) :- need(X, Env), atom(X), at(Env, X, V).

% operators: both operands are needed - and evaluated - at once
two(plus(A, B), A, B) :- need(plus(A, B), _).
two(minus(A, B), A, B) :- need(minus(A, B), _).
two(times(A, B), A, B) :- need(times(A, B), _).
two(div(A, B), A, B) :- need(div(A, B), _).
two(mod(A, B), A, B) :- need(mod(A, B), _).
two(lt(A, B), A, B) :- need(lt(A, B), _).
two(eq(A, B), A, B) :- need(eq(A, B), _).
need(A, Env) :- need(E, Env), two(E, A, _).
need(B, Env) :- need(E, Env), two(E, _, B).
eval(plus(A, B), Env, V) :- need(plus(A, B), Env), eval(A, Env, X), eval(B, Env, Y), V is X + Y.
eval(minus(A, B), Env, V) :- need(minus(A, B), Env), eval(A, Env, X), eval(B, Env, Y), V is X - Y.
eval(times(A, B), Env, V) :- need(times(A, B), Env), eval(A, Env, X), eval(B, Env, Y), V is X * Y.
eval(div(A, B), Env, V) :- need(div(A, B), Env), eval(A, Env, X), eval(B, Env, Y), V is X div Y.
eval(mod(A, B), Env, V) :- need(mod(A, B), Env), eval(A, Env, X), eval(B, Env, Y), V is X mod Y.
eval(lt(A, B), Env, 1) :- need(lt(A, B), Env), eval(A, Env, X), eval(B, Env, Y), X < Y.
eval(lt(A, B), Env, 0) :- need(lt(A, B), Env), eval(A, Env, X), eval(B, Env, Y), X >= Y.
eval(eq(A, B), Env, 1) :- need(eq(A, B), Env), eval(A, Env, X), eval(B, Env, X).
eval(eq(A, B), Env, 0) :- need(eq(A, B), Env), eval(A, Env, X), eval(B, Env, Y), X \= Y.

% if: the condition, then only the branch it picks
need(C, Env) :- need(if(C, _, _), Env).
need(T, Env) :- need(if(C, T, _), Env), eval(C, Env, 1).
need(E, Env) :- need(if(C, _, E), Env), eval(C, Env, 0).
eval(if(C, T, E), Env, V) :- need(if(C, T, E), Env), eval(C, Env, 1), eval(T, Env, V).
eval(if(C, T, E), Env, V) :- need(if(C, T, E), Env), eval(C, Env, 0), eval(E, Env, V).

% let: the bound expression, then the body with the variable bound
need(E, Env) :- need(let(_, E, _), Env).
need(In, [v(X, W) | Env]) :- need(let(X, E, In), Env), eval(E, Env, W).
eval(let(X, E, In), Env, V) :- need(let(X, E, In), Env), eval(E, Env, W), eval(In, [v(X, W) | Env], V).

% calls: all the arguments at once; the body in an environment of the parameters only - so
% equal calls are one (fib(23) is needed by fib(25) and fib(24): computed once)
need(As, Env) :- need(call(_, As), Env).
need(A, Env) :- need([A | _], Env).
need(As, Env) :- need([_ | As], Env).
evals([], Env, []) :- need([], Env).
evals([A | As], Env, [V | Vs]) :- need([A | As], Env), eval(A, Env, V), evals(As, Env, Vs).
frame(F, Vs, Bind) :- need(call(F, As), Env), evals(As, Env, Vs), fun(F, Ps, _), bind(Ps, Vs, Bind).
need(B, Bind) :- frame(F, _, Bind), fun(F, _, B).
eval(call(F, As), Env, V) :- need(call(F, As), Env), evals(As, Env, Vs), frame(F, Vs, Bind),
                             fun(F, _, B), eval(B, Bind, V).
% @end

% the environment: bind(Parameters, Values, Env), and looking a name up (the innermost first)
pv(Ps, Vs) :- need(call(F, As), Env), evals(As, Env, Vs), fun(F, Ps, _).
pv(Ps, Vs) :- pv([_ | Ps], [_ | Vs]).
bind([], [], []) :- pv([], []).
bind([P | Ps], [V | Vs], [v(P, V) | E]) :- pv([P | Ps], [V | Vs]), bind(Ps, Vs, E).
at([v(X, V) | T], X, V) :- need(X, [v(X, V) | T]).
at([v(Y, W) | T], X, V) :- need(X, [v(Y, W) | T]), Y \= X, at(T, X, V).
need(X, T) :- need(X, [v(Y, _) | T]), atom(X), Y \= X.

% how much work: the distinct calls each function was evaluated for
:- table calls_made(_, sum).
calls_made(F, N) :- frame(F, _, _), N = 1.

% the picture: the calls of the tree's sum(1, 16), each named by its arguments
calls(c(F, Vs), c(G, Ws)) :- in_tree(F, Vs), frame(F, Vs, Bind), need(call(G, As), Bind), evals(As, Bind, Ws).
in_tree(sum, [1, 16]).
in_tree(G, Ws) :- calls(_, c(G, Ws)).
args(c(F, Vs), Vs) :- in_tree(F, Vs).
leaf(c(sum, [K, K])) :- in_tree(sum, [K, K]).

% ?- result(M, V).
%    M = fib25, V = 75025 ;
%    M = gcd, V = 21 ;
%    M = pow, V = 1594323 ;
%    M = squares, V = 333833500 ;
%    M = squares_seq, V = 338350 ;
%    M = tree, V = 1496.

% the distinct calls: fib(25) needs 26 (a naive evaluator makes 242,785), sum(1, 1000) the
% 1,999 of its call tree (sum(1, 16) is one of them: shared)
% ?- calls_made(F, N).
%    F = fib, N = 26 ;
%    F = gcd, N = 4 ;
%    F = pow, N = 5 ;
%    F = seq, N = 101 ;
%    F = sum, N = 1999.
