% Dining philosophers - an interpreter for a language whose whole state is one integer.
%
% examples/tour/23_interpreter/23_interpreter.lp interprets a structured language: its configurations are
% terms (the rest of the program, a store), and every step walks them - elegant, but each
% step takes several iterations over few rows, so it does not get faster on a GPU. This
% language is made for the other end: boolean guarded commands (as in model checkers; it
% is also a 1-safe Petri net). A program is a set of commands
%
%     cmd(Program, Need, Forbid, Off, On)     when the variables in Need are true and
%                                             those in Forbid false: make Off false, On true
%
% over boolean variables 0..60, so a state is the set of the true ones - one integer - and
% the whole interpreter is one rule of set operations (below). Every step of every state of
% a breadth-first level is one join, and the recursion runs in the GPU-resident loop: the
% 1,022,446 states of both protocols for 15 philosophers take 0.45 s on MPS, 1.1 s on the
% CPU; with the deadlock check (one join of every state with every command), 0.7 s and 1.8 s.
% (Larger tables grow fast - 16 philosophers have 2.5 million states, 17 have 6 million - and
% run short of GPU memory: pdl's memory budget counts the machine's memory, not the GPU's.)
%
% The program: n philosophers around a table, a fork between each two. Each picks up a first
% fork, then a second, eats, and puts both down. Variables: philosopher I holds its first
% fork 3I, eats 3I+1; fork J lies on the table 3J+2. Two protocols: naive (everyone takes
% the left fork first) deadlocks - all hold one fork and wait for ever; ordered (philosopher
% 0 takes its right fork first) does not.

% Pictures for pdl web (python -m pdl.web examples/gpu; see pdl/web/views.py):
%! device mps
%! view chart level x=2 y=3 key=1
%! view table deadlocks holding
%! app philosophers.view

:- use_module(library(clpfd)).
:- op(700, xfx, in).
:- op(700, xfx, subset).
:- op(500, yfx, \).

n(15).
protocol(naive). protocol(ordered).
dig(0). dig(1). dig(2). dig(3). dig(4). dig(5). dig(6). dig(7). dig(8). dig(9).
dig(10). dig(11). dig(12). dig(13). dig(14). dig(15). dig(16). dig(17). dig(18). dig(19).
phil(I) :- n(N), dig(I), I < N.

% the forks a philosopher takes first and second (their variables)
forks(naive, I, F, G) :- phil(I), n(N), F is 3 * I + 2, G is 3 * ((I + 1) mod N) + 2.
forks(ordered, I, F, G) :- forks(naive, I, F, G), I > 0.
forks(ordered, 0, G, F) :- forks(naive, 0, F, G).

% the program: take the first fork (thinking: holding nothing), the second, put both down
cmd(P, V1, V2, V3, V4) :- forks(P, I, F, _), H is 3 * I, E is H + 1, V1 is {F}, V2 is {H, E}, V3 is {F}, V4 is {H}.
cmd(P, V1, {}, V2, V3) :- forks(P, I, _, G), H is 3 * I, E is H + 1, V1 is {H, G}, V2 is {H, G}, V3 is {E}.
cmd(P, V1, {}, V2, V3) :- forks(P, I, F, G), E is 3 * I + 1, V1 is {E}, V2 is {E}, V3 is {F, G}.
:- table start(_, sum).
start(P, B) :- protocol(P), phil(J), F is 3 * J + 2, B is {F}.   % (all forks on the table)

% @manual philInterp   (an excerpt in the manual)
% the interpreter: every state the program reaches, and how many steps from the start
:- table depth(_, _, min).
depth(P, M, D) :- start(P, M), D = 0.
depth(P, M2, D) :- depth(P, M, D0), cmd(P, Need, Forbid, Off, On),
                        Need subset M, M /\ Forbid #= {}, M2 is (M \ Off) \/ On, D is D0 + 1.
% @end
% a deadlock: a state where no command can run
enabled(P, M) :- depth(P, M, _), cmd(P, Need, Forbid, _, _), Need subset M, M /\ Forbid #= {}.
deadlock(P, M) :- depth(P, M, _), \+ enabled(P, M).

:- table states(_, sum).
states(P, K) :- depth(P, _, _), K = 1.
:- table level(_, _, sum).
level(P, D, K) :- depth(P, _, D), K = 1.
:- table deadlocks(_, sum).
deadlocks(P, K) :- deadlock(P, _), K = 1.
holding(P, I) :- deadlock(P, M), phil(I), H is 3 * I, H in M.    % (who holds a fork there)

% ?- states(P, N).
%    P = naive, N = 551614 ;
%    P = ordered, N = 470832.
% ?- deadlocks(P, N).
%    P = naive, N = 1.
% ?- aggregate_all(count, holding(naive, _), N).
%    N = 15.
