/*  CLP(FD) benchmarks, run under library(clpfd) or library(fastfd) by run.pl.
    b(Name, Goal): Goal is run once; its time is measured. */

queens(N, Qs) :- length(Qs, N), Qs ins 1..N, safe_queens(Qs).
safe_queens([]).
safe_queens([Q|Qs]) :- safe_queens(Qs, Q, 1), safe_queens(Qs).
safe_queens([], _, _).
safe_queens([Q|Qs], Q0, D0) :-
    Q0 #\= Q, abs(Q0 - Q) #\= D0, D1 #= D0 + 1, safe_queens(Qs, Q0, D1).

queens_all(N, C) :- findall(x, (queens(N, Qs), label(Qs)), L), length(L, C).
queens_ff(N) :- queens(N, Qs), once(labeling([ff], Qs)).

sudoku(Rows) :-
    length(Rows, 9), maplist(same_length(Rows), Rows),
    append(Rows, Vs), Vs ins 1..9,
    maplist(all_distinct, Rows),
    transpose(Rows, Columns),
    maplist(all_distinct, Columns),
    Rows = [As,Bs,Cs,Ds,Es,Fs,Gs,Hs,Is],
    blocks(As, Bs, Cs), blocks(Ds, Es, Fs), blocks(Gs, Hs, Is).
blocks([], [], []).
blocks([N1,N2,N3|Ns1], [N4,N5,N6|Ns2], [N7,N8,N9|Ns3]) :-
    all_distinct([N1,N2,N3,N4,N5,N6,N7,N8,N9]), blocks(Ns1, Ns2, Ns3).

% "platinum blonde" (hard for propagation-only solvers)
hard([[_,_,_,_,_,_,_,1,2],
      [_,_,_,_,_,_,_,_,3],
      [_,_,2,3,_,_,4,_,_],
      [_,_,1,8,_,_,_,_,5],
      [_,6,_,_,7,_,8,_,_],
      [_,_,_,_,_,_,_,9,_],
      [_,_,8,5,_,_,_,_,_],
      [9,_,_,_,4,_,5,_,_],
      [4,7,_,_,_,6,_,_,_]]).
sudoku_hard :- hard(Rows), sudoku(Rows), append(Rows, Vs), labeling([ff], Vs).

puzzle([S,E,N,D] + [M,O,R,E] = [M,O,N,E,Y]) :-
    Vars = [S,E,N,D,M,O,R,Y], Vars ins 0..9, all_different(Vars),
    S*1000 + E*100 + N*10 + D + M*1000 + O*100 + R*10 + E #=
    M*10000 + O*1000 + N*100 + E*10 + Y, M #\= 0, S #\= 0.
sendmore(K) :- forall(between(1, K, _), (puzzle(As+Bs=Cs), append([As,Bs,Cs], Vs), label(Vs))).

magic(N) :-
    length(Rows, N), maplist(same_length(Rows), Rows),
    append(Rows, Vs), NN is N * N, Vs ins 1..NN, all_different(Vs),
    S is N * (NN + 1) // 2,
    maplist(sum_is(S), Rows), transpose(Rows, Cols), maplist(sum_is(S), Cols),
    diag(Rows, 0, D1), sum_is(S, D1), maplist(reverse, Rows, RR), diag(RR, 0, D2), sum_is(S, D2),
    once(labeling([ff], Vs)).
sum_is(S, L) :- sum(L, #=, S).
diag([], _, []).
diag([R|Rs], I, [X|Xs]) :- nth0(I, R, X), I1 is I + 1, diag(Rs, I1, Xs).

golomb(N, Len) :-
    length(Ms, N), Ms = [0|_], Max is N * N, Ms ins 0..Max,
    chain(Ms, #<), diffs(Ms, Ds), all_different(Ds),
    last(Ms, L), Ds = [D1|_], last(Ds, DL), D1 #< DL,
    once(labeling([min(L)], Ms)),
    L =:= Len.
diffs([], []).
diffs([X|Xs], Ds) :- diffs_(Xs, X, Ds0), diffs(Xs, Ds1), append(Ds0, Ds1, Ds).
diffs_([], _, []).
diffs_([Y|Ys], X, [D|Ds]) :- D #= Y - X, diffs_(Ys, X, Ds).

langford(N, C) :-
    M is 2 * N,
    findall(x, ( length(Fs, N), length(Ss, N), Fs ins 1..M, Ss ins 1..M,
                 lang(Fs, Ss, 1), append(Fs, Ss, Ps), all_distinct(Ps), label(Ps) ), L),
    length(L, C).
lang([], [], _).
lang([F|Fs], [S|Ss], K) :- S #= F + K + 1, K1 is K + 1, lang(Fs, Ss, K1).

knapsack(N, V) :-                         % N items, weights/values pseudo-random
    numlist(1, N, Is),
    maplist([I, W]>>(W is 3 + (I * 37) mod 17), Is, Ws),
    maplist([I, U]>>(U is 5 + (I * 53) mod 23), Is, Us),
    length(Xs, N), Xs ins 0..1,
    Cap is 5 * N, scalar_product(Ws, Xs, #=<, Cap),
    scalar_product(Us, Xs, #=, V),
    once(labeling([max(V)], Xs)).

% ft06 (Fisher and Thompson 1963): 6 jobs x 6 machines, optimal makespan 55
ft06([[3-1, 1-3, 2-6, 4-7, 6-3, 5-6], [2-8, 3-5, 5-10, 6-10, 1-10, 4-4],
      [3-5, 4-4, 6-8, 1-9, 2-1, 5-7], [2-5, 1-5, 3-5, 4-3, 5-8, 6-9],
      [3-9, 2-3, 5-5, 6-4, 1-3, 4-1], [2-3, 4-3, 6-9, 1-10, 5-4, 3-1]]).

jobshop(Jobs, Makespan) :-
    maplist(job_tasks, Jobs, TaskLists, Ends),
    append(TaskLists, Tasks),
    length(Jobs, NJ), numlist(1, NJ, _),
    Tasks = [t(_, _, _)|_],
    findall(M, member(t(M, _, _), Tasks), Ms0), sort(Ms0, Ms),
    machines(Ms, Tasks),
    MS in 0..100, ends_before(Ends, MS),
    task_starts(Tasks, Starts),
    once(labeling([ff, min(MS)], [MS|Starts])),
    Makespan = MS.
job_tasks(Ops, Tasks, End) :-
    job_tasks_(Ops, 0, Tasks, End).
job_tasks_([], T, [], T).
job_tasks_([M-D|Ops], T0, [t(M, S, D)|Ts], End) :-
    S in 0..100, S #>= T0, T1 #= S + D, job_tasks_(Ops, T1, Ts, End).
machines([], _).
machines([M|Ms], Tasks) :- machine(M, Tasks), machines(Ms, Tasks).
machine(M, Tasks) :- machine_tasks(Tasks, M, Cs), cumulative(Cs, [limit(1)]).
machine_tasks([], _, []).
machine_tasks([t(M1, S, D)|Ts], M, Cs) :-
    ( M1 == M -> Cs = [task(S, D, _, 1, 0)|Cs1] ; Cs = Cs1 ), machine_tasks(Ts, M, Cs1).
ends_before([], _).
ends_before([E|Es], MS) :- E #=< MS, ends_before(Es, MS).
task_starts([], []).
task_starts([t(_, S, _)|Ts], [S|Ss]) :- task_starts(Ts, Ss).

b(queens8_all, queens_all(8, 92)).
b(queens13_all, queens_all(13, 73712)).
b(queens10_all, queens_all(10, 724)).
b(queens12_all, queens_all(12, 14200)).
b(queens30_ff, queens_ff(30)).
b(queens100_ff, queens_ff(100)).
b(sudoku_hard, sudoku_hard).
b(sendmore_x200, sendmore(200)).
b(magic4, magic(4)).
b(magic5, magic(5)).
b(golomb7, golomb(7, 25)).
b(golomb8, golomb(8, 34)).
b(langford8_all, langford(8, 300)).
b(knapsack30, knapsack(30, _)).
b(jobshop_ft06, (ft06(J), jobshop(J, 55))).
