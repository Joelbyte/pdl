% 23 - An interpreter: a small imperative language with threads
%
% Plain Datalog cannot run a program: its values are fixed constants, and a running program
% makes new ones - stores, the rest of the program. With terms, an interpreter is a few
% rules: the language's small-step semantics, read as Datalog. A configuration is
% conf(Program, K, Store): K is the continuation - the commands still to run, as a list -
% and the store is a list of v(Name, Value). Running is reachability: conf(...) holds for
% every configuration the program reaches.
%
% The language: commands set(X, E), if(B, Then, Else), while(B, Body), await(B) (waits
% until B holds) and par(Thread1, Thread2); a block is a list of commands. Expressions:
% numbers, variable names, plus, minus, times, lt, eq, and, or, not (true is 1, false 0).
%
% Because the evaluation is bottom-up and set-at-a-time, par is explored in every
% interleaving at once: the interpreter is also a model checker. It finds the lost update
% of two unsynchronised increments, and shows that Peterson's algorithm keeps two threads
% out of their critical sections at the same time while a naive lock does not. (The same
% idea at GPU scale - a language whose whole state is one integer - is
% examples/gpu/philosophers/philosophers.lp.)
%
% Termination: the programs must reach finitely many configurations (a loop that counts
% for ever would not).

% the picture (pdl web): the race's configurations and steps, and the programs as trees
%! view graph trans name=state nodes=finished layout=layers
%! view tree prog
%! app 23_interpreter.view

prog(fact, [set(n, 5), set(f, 1),
            while(lt(0, n), [set(f, times(f, n)), set(n, minus(n, 1))])]).
store(fact, [v(n, 0), v(f, 0)]).

% two threads add 1 to x, each through a local copy (a register)
prog(race, [par([set(a, x), set(x, plus(a, 1))],
                [set(b, x), set(x, plus(b, 1))])]).
store(race, [v(x, 0), v(a, 0), v(b, 0)]).

% a lock taken by testing it, then setting it
prog(naive, [par([await(eq(lock, 0)), set(lock, 1), set(cs, plus(cs, 1)), set(cs, minus(cs, 1)), set(lock, 0)],
                 [await(eq(lock, 0)), set(lock, 1), set(cs, plus(cs, 1)), set(cs, minus(cs, 1)), set(lock, 0)])]).
store(naive, [v(lock, 0), v(cs, 0)]).

% Peterson's mutual exclusion: cs counts the threads in their critical sections
prog(peterson, [par([set(f1, 1), set(turn, 2), await(or(eq(f2, 0), eq(turn, 1))),
                     set(cs, plus(cs, 1)), set(cs, minus(cs, 1)), set(f1, 0)],
                    [set(f2, 1), set(turn, 1), await(or(eq(f1, 0), eq(turn, 2))),
                     set(cs, plus(cs, 1)), set(cs, minus(cs, 1)), set(f2, 0)])]).
store(peterson, [v(f1, 0), v(f2, 0), v(turn, 1), v(cs, 0)]).

% ---------------------------------------------------------------- configurations
% @manual interpConf   (an excerpt in the manual)
conf(P, [C], S) :- prog(P, C), store(P, S).
conf(P, K2, S2) :- conf(P, K, S), step(K, S, K2, S2).

% the continuations to step (in a store): those of configurations, and what they step as -
% a block steps as its first command, a thread of a par on its own
on(K, S) :- conf(_, K, S).
on([C, Cs | K], S) :- on([[C | Cs] | K], S).
on(K, S) :- on([[] | K], S).
on(T, S) :- on([par(T, _) | _], S).
on(T, S) :- on([par(_, T) | _], S).
on(K, S) :- on([par([], []) | K], S).

% step(K, S, K2, S2): one step of continuation K in store S
step([[C | Cs] | K], S, K2, S2) :- on([[C | Cs] | K], S), step([C, Cs | K], S, K2, S2).
step([[] | K], S, K2, S2) :- on([[] | K], S), step(K, S, K2, S2).
step([set(X, E) | K], S, K, S2) :- on([set(X, E) | K], S), val(E, S, V), put(S, X, V, S2).
step([if(B, T, E) | K], S, [T | K], S) :- on([if(B, T, E) | K], S), val(B, S, 1).
step([if(B, T, E) | K], S, [E | K], S) :- on([if(B, T, E) | K], S), val(B, S, 0).
step([while(B, D) | K], S, [D, while(B, D) | K], S) :- on([while(B, D) | K], S), val(B, S, 1).
step([while(B, D) | K], S, K, S) :- on([while(B, D) | K], S), val(B, S, 0).
step([await(B) | K], S, K, S) :- on([await(B) | K], S), val(B, S, 1).
step([par(T, U) | K], S, [par(T2, U) | K], S2) :- on([par(T, U) | K], S), step(T, S, T2, S2).
step([par(T, U) | K], S, [par(T, U2) | K], S2) :- on([par(T, U) | K], S), step(U, S, U2, S2).
step([par([], []) | K], S, K2, S2) :- on([par([], []) | K], S), step(K, S, K2, S2).
% @end

% finished: nothing left to run (empty blocks and threads); stuck: not finished, no step
over([]).
over([[] | K]) :- on([[] | K], _), over(K).
over([par(T, U) | K]) :- on([par(T, U) | K], _), over(T), over(U), over(K).
moves(K, S) :- step(K, S, _, _).
final(P, S) :- conf(P, K, S), over(K).
stuck(P, K, S) :- conf(P, K, S), \+ over(K), \+ moves(K, S).

% ---------------------------------------------------------------- expressions
% need(E, S): expression E is evaluated in store S (the demand: only what runs is evaluated)
need(E, S) :- on([set(_, E) | _], S).
need(B, S) :- on([if(B, _, _) | _], S).
need(B, S) :- on([while(B, _) | _], S).
need(B, S) :- on([await(B) | _], S).
two(plus(A, B), A, B) :- need(plus(A, B), _).
two(minus(A, B), A, B) :- need(minus(A, B), _).
two(times(A, B), A, B) :- need(times(A, B), _).
two(lt(A, B), A, B) :- need(lt(A, B), _).
two(eq(A, B), A, B) :- need(eq(A, B), _).
two(and(A, B), A, B) :- need(and(A, B), _).
two(or(A, B), A, B) :- need(or(A, B), _).
need(A, S) :- need(E, S), two(E, A, _).
need(B, S) :- need(E, S), two(E, _, B).
need(A, S) :- need(not(A), S).

val(N, S, N) :- need(N, S), integer(N).
val(X, S, V) :- need(X, S), atom(X), at(S, X, V).
val(plus(A, B), S, V) :- need(plus(A, B), S), val(A, S, X), val(B, S, Y), V is X + Y.
val(minus(A, B), S, V) :- need(minus(A, B), S), val(A, S, X), val(B, S, Y), V is X - Y.
val(times(A, B), S, V) :- need(times(A, B), S), val(A, S, X), val(B, S, Y), V is X * Y.
val(lt(A, B), S, 1) :- need(lt(A, B), S), val(A, S, X), val(B, S, Y), X < Y.
val(lt(A, B), S, 0) :- need(lt(A, B), S), val(A, S, X), val(B, S, Y), X >= Y.
val(eq(A, B), S, 1) :- need(eq(A, B), S), val(A, S, X), val(B, S, X).
val(eq(A, B), S, 0) :- need(eq(A, B), S), val(A, S, X), val(B, S, Y), X \= Y.
val(and(A, B), S, V) :- need(and(A, B), S), val(A, S, X), val(B, S, Y), V is min(X, Y).
val(or(A, B), S, V) :- need(or(A, B), S), val(A, S, X), val(B, S, Y), V is max(X, Y).
val(not(A), S, V) :- need(not(A), S), val(A, S, X), V is 1 - X.

% ---------------------------------------------------------------- the store
% at(S, X, V): X has value V in S; put(S, X, V, S2): S2 is S with X set to V (the same order,
% so equal stores are one value)
at([v(X, V) | T], X, V) :- need(X, [v(X, V) | T]).
at([v(Y, W) | T], X, V) :- need(X, [v(Y, W) | T]), Y \= X, at(T, X, V).
need(X, T) :- need(X, [v(Y, _) | T]), atom(X), Y \= X.
upd(S, X, V) :- on([set(X, E) | _], S), val(E, S, V).
upd(T, X, V) :- upd([v(Y, _) | T], X, V), Y \= X.
put([v(X, W) | T], X, V, [v(X, V) | T]) :- upd([v(X, W) | T], X, V).
put([v(Y, W) | T], X, V, [v(Y, W) | T2]) :- upd([v(Y, W) | T], X, V), Y \= X, put(T, X, V, T2).

% ---------------------------------------------------------------- what to ask
% a variable's values over all the configurations a program reaches
watch(naive, cs). watch(peterson, cs).
need(X, S) :- watch(P, X), conf(P, _, S).
seen(P, X, V) :- watch(P, X), conf(P, _, S), at(S, X, V).
:- table size(_, sum).
size(P, N) :- conf(P, _, _), N = 1.

% the picture: one program's configurations, each named by its store, and its steps
show(race).
trans(c(K, S), c(K2, S2)) :- show(P), conf(P, K, S), step(K, S, K2, S2).
state(c(K, S), S) :- show(P), conf(P, K, S).
finished(c(K, S)) :- show(P), final(P, S), conf(P, K, S), over(K).

% ?- final(fact, S).
%    S = [v(n, 0), v(f, 120)].

% the lost update: x can end as 1
% ?- final(race, S).
%    S = [v(x, 1), v(a, 0), v(b, 0)] ;
%    S = [v(x, 2), v(a, 0), v(b, 1)] ;
%    S = [v(x, 2), v(a, 1), v(b, 0)].

% the naive lock lets both threads in (cs = 2); Peterson's algorithm does not
% ?- seen(naive, cs, V).
%    V = 0 ;
%    V = 1 ;
%    V = 2.
% ?- seen(peterson, cs, V).
%    V = 0 ;
%    V = 1.

% how many configurations each program reaches; and no configuration is stuck (a deadlock
% would be one: not finished, and no command can run)
% ?- size(P, N).
%    P = fact, N = 19 ;
%    P = naive, N = 42 ;
%    P = peterson, N = 42 ;
%    P = race, N = 13.
% ?- stuck(P, K, S).
%    false.
