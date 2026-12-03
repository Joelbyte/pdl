/*  Programs from the library(clpfd) documentation and common CLP(FD) usage, run under both
    library(clpfd) and library(fastfd) by run.pl (tests/test_fastfd_compat.py compares).

    t(Name, Mode, Template, Goal): the answers are findall(Template, Goal, _).
    Mode: eq   the same answers in the same order
          set  the same answers, in any order (labeling heuristics that depend on domain
               sizes, which fastfd's stronger propagation may change)
          dom  Template is a list of domains: fastfd's are subsets of clpfd's (stronger
               propagation), and equal where noted by eq
          err  both raise the same error (formal term)
*/

% ---------------------------------------------------------------------------- doc programs
puzzle([S,E,N,D] + [M,O,R,E] = [M,O,N,E,Y]) :-
    Vars = [S,E,N,D,M,O,R,Y],
    Vars ins 0..9,
    all_different(Vars),
    S*1000 + E*100 + N*10 + D + M*1000 + O*100 + R*10 + E #=
    M*10000 + O*1000 + N*100 + E*10 + Y,
    M #\= 0, S #\= 0.

n_factorial(0, 1).
n_factorial(N, F) :- N #> 0, N1 #= N - 1, F #= N * F1, n_factorial(N1, F1).

n_queens(N, Qs) :- length(Qs, N), Qs ins 1..N, safe_queens(Qs).
safe_queens([]).
safe_queens([Q|Qs]) :- safe_queens(Qs, Q, 1), safe_queens(Qs).
safe_queens([], _, _).
safe_queens([Q|Qs], Q0, D0) :-
    Q0 #\= Q, abs(Q0 - Q) #\= D0, D1 #= D0 + 1, safe_queens(Qs, Q0, D1).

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

problem(1, [[_,_,_,_,_,_,_,_,_],
            [_,_,_,_,_,3,_,8,5],
            [_,_,1,_,2,_,_,_,_],
            [_,_,_,5,_,7,_,_,_],
            [_,_,4,_,_,_,1,_,_],
            [_,9,_,_,_,_,_,_,_],
            [5,_,_,_,_,_,_,7,3],
            [_,_,2,_,1,_,_,_,_],
            [_,_,_,_,4,_,_,_,9]]).

vs_n_num(Vs, N, Num) :- maplist(eq_b(N), Vs, Bs), sum(Bs, #=, Num).
eq_b(X, Y, B) :- X #= Y #<==> B.

trains([[1,2,0,1], [2,3,4,5], [2,3,0,1], [3,4,5,6], [3,4,2,3], [3,4,8,9]]).
threepath(A, D, Ps) :-
    Ps = [[A,B,_T0,T1],[B,C,T2,T3],[C,D,T4,_T5]],
    T2 #> T1, T4 #> T3, trains(Ts), tuples_in(Ps, Ts).

tasks_starts(Tasks, [S1,S2,S3]) :-
    Tasks = [task(S1,3,_,1,_), task(S2,2,_,1,_), task(S3,2,_,1,_)].

two_consecutive_ones(Vs) :-
    automaton(Vs, [source(a),sink(c)],
              [arc(a,0,a), arc(a,1,b), arc(b,0,a), arc(b,1,c), arc(c,0,c), arc(c,1,c)]).

sequence_inflexions(Vs, N) :-
    variables_signature(Vs, Sigs),
    automaton(Sigs, _, Sigs,
              [source(s),sink(i),sink(j),sink(s)],
              [arc(s,0,s), arc(s,1,j), arc(s,2,i),
               arc(i,0,i), arc(i,1,j,[C+1]), arc(i,2,i),
               arc(j,0,j), arc(j,1,j), arc(j,2,i,[C+1])],
              [C], [0], [N]).
variables_signature([], []).
variables_signature([V|Vs], Sigs) :- variables_signature_(Vs, V, Sigs).
variables_signature_([], _, []).
variables_signature_([V|Vs], Prev, [S|Sigs]) :-
    V #= Prev #<==> S #= 0,
    Prev #< V #<==> S #= 1,
    Prev #> V #<==> S #= 2,
    variables_signature_(Vs, V, Sigs).

% ---------------------------------------------------------------------------- classic models
magic_square(N, Rows) :-
    length(Rows, N), maplist(same_length(Rows), Rows),
    append(Rows, Vs), NN is N * N, Vs ins 1..NN, all_different(Vs),
    S is N * (NN + 1) // 2,
    maplist(sum_is(S), Rows),
    transpose(Rows, Cols), maplist(sum_is(S), Cols),
    diag(Rows, 0, D1), sum_is(S, D1),
    maplist(reverse, Rows, RR), diag(RR, 0, D2), sum_is(S, D2),
    label(Vs).
sum_is(S, L) :- sum(L, #=, S).
diag([], _, []).
diag([R|Rs], I, [X|Xs]) :- nth0(I, R, X), I1 is I + 1, diag(Rs, I1, Xs).

knapsack(Take, Value) :-
    Take = [A,B,C,D], Take ins 0..3,
    3*A + 4*B + 5*C + 8*D #=< 20,
    Value #= 4*A + 5*B + 7*C + 11*D,
    labeling([max(Value)], Take).

golomb(N, Ms) :-
    length(Ms, N), Ms = [0|_], Max is N * N, Ms ins 0..Max,
    chain(Ms, #<), diffs(Ms, Ds), all_different(Ds),
    last(Ms, L), labeling([min(L)], Ms).
diffs([], []).
diffs([X|Xs], Ds) :- findall(D, (member(Y, Xs), D #= Y - X), _), diffs_(Xs, X, Ds0), diffs(Xs, Ds1), append(Ds0, Ds1, Ds).
diffs_([], _, []).
diffs_([Y|Ys], X, [D|Ds]) :- D #= Y - X, diffs_(Ys, X, Ds).

coins(Total, Cs) :- Cs = [A,B,C], Cs ins 0..20, A + 5*B + 10*C #= Total, label(Cs).

langford(N, Ps) :-                        % positions of 1..N, twice each, k apart
    M is 2 * N, length(Fs, N), length(Ss, N), Fs ins 1..M, Ss ins 1..M,
    lang(Fs, Ss, 1), append(Fs, Ss, Ps), all_distinct(Ps), label(Ps).
lang([], [], _).
lang([F|Fs], [S|Ss], K) :- S #= F + K + 1, K1 is K + 1, lang(Fs, Ss, K1).

graph_colouring(Cs) :-
    Cs = [A,B,C,D,E], Cs ins 1..3,
    A #\= B, A #\= C, B #\= C, B #\= D, C #\= D, D #\= E, C #\= E,
    label(Cs).

% ---------------------------------------------------------------------------- the tests
t(sendmore_propagate, eq, As+Bs=Cs, puzzle(As+Bs=Cs)).
t(sendmore_label, eq, As+Bs=Cs, (puzzle(As+Bs=Cs), label(As))).
t(factorial_fwd, eq, F, n_factorial(10, F)).
t(factorial_bwd, eq, N, n_factorial(N, 3628800)).
t(factorial_none, eq, N, n_factorial(N, 3)).
t(factorial_enum, eq, N-F, (N in 0..6, n_factorial(N, F))).
t(queens6_all, eq, Qs, (n_queens(6, Qs), label(Qs))).
t(queens8_all, eq, Qs, (n_queens(8, Qs), label(Qs))).
t(queens8_ff, set, Qs, (n_queens(8, Qs), labeling([ff], Qs))).
t(queens12_first, eq, Qs, once((n_queens(12, Qs), label(Qs)))).
t(sudoku1, eq, Rows, (problem(1, Rows), sudoku(Rows), append(Rows, Vs), label(Vs))).
t(lin_system, eq, X-Y, (4*X + 2*Y #= 24, X + Y #= 9, [X,Y] ins 0..sup)).
t(lin_bind, eq, X, X #= 1 + 2).
t(lin_bind2, eq, Y, 3 #= Y + 2).
t(lin_late, eq, X, (X #= Y + 2, Y = 3)).
t(reif_neg, eq, B, (X #= Y #<==> B, X in 0..3, Y in 4..5)).
t(reif_dom, dom, [D], (#\ X in -3..0\/10..80, fd_dom(X, D))).
t(reif_eq4, eq, B-D, (X #= 4 #<==> B, X #\= 4, fd_dom(X, D))).
t(vs_n_num1, eq, Num, (Vs = [_,_,_], Vs ins 0..1, vs_n_num(Vs, 4, Num))).
t(vs_n_num2, eq, [X,Y,Z], vs_n_num([X,Y,Z], 2, 3)).
t(vs_n_num3, eq, Vs, (Vs = [_,_,_,_], Vs ins 0..3, vs_n_num(Vs, 2, 2), label(Vs))).
t(mult35, eq, Sum, (findall(N, (N mod 3 #= 0 #\/ N mod 5 #= 0, N in 0..999, indomain(N)), Ns), sum_list(Ns, Sum))).
t(tuples_bind, dom, [D], (tuples_in([[X,Y]], [[1,2],[1,5],[4,0],[4,3]]), X = 4, fd_dom(Y, D))).
t(threepath, eq, Ps, threepath(1, 4, Ps)).
t(matches, eq, Ms, (Vs = [A,B,C,D], Vs ins 1..4, all_different(Vs), A #< B, C #< D, A #< C,
                     findall(pair(A,B)-pair(C,D), label(Vs), Ms))).
t(gcc_doc, eq, Vs, (Vs = [_,_,_], global_cardinality(Vs, [1-2,3-_]), label(Vs))).
t(gcc_counts, eq, Vs-Cs, (Vs = [_,_,_,_], Vs ins 1..3, global_cardinality(Vs, [1-A,2-B,3-C]), Cs = [A,B,C], A #= 2, label(Vs))).
t(circuit4, eq, Vs, (length(Vs, 4), circuit(Vs), label(Vs))).
t(circuit5_count, eq, N, (length(Vs, 5), circuit(Vs), findall(Vs, label(Vs), L), length(L, N))).
t(circuit_part, eq, Vs, (Vs = [2,_,_,_], circuit(Vs), label(Vs))).
t(cumulative_doc, eq, Starts, (tasks_starts(Tasks, Starts), Starts ins 0..10, cumulative(Tasks, [limit(2)]), label(Starts))).
t(cumulative_lim1, eq, Starts, (tasks_starts(Tasks, Starts), Starts ins 0..6, cumulative(Tasks), label(Starts))).
t(serialized_doc, eq, Vs, (length(Vs, 3), Vs ins 0..3, serialized(Vs, [1,2,3]), label(Vs))).
t(automaton_doc, eq, Vs, (length(Vs, 3), two_consecutive_ones(Vs), label(Vs))).
t(inflexions_count, eq, N, sequence_inflexions([1,2,3,3,2,1,3,0], N)).
t(inflexions_label, eq, Ls, (length(Ls, 5), Ls ins 0..1, sequence_inflexions(Ls, 3), label(Ls))).
t(element_idx, eq, I, (element(I, [1,2,3,2], 2), label([I]))).
t(element_var, eq, I-V, (element(I, [3,1,4], V), V #> 2, label([I,V]))).
t(element_vars, eq, I-[X,Y], (element(I, [X,Y], 5), [X,Y] ins 4..6, X #\= 5, label([I,X,Y]))).
t(lex_chain, eq, [X,Y], ([X,Y] ins 0..2, lex_chain([[X,Y],[1,1]]), label([X,Y]))).
t(lex_chain3, eq, Ls, (Ls = [[A,B],[C,D],[E,F]], append(Ls, Vs), Vs ins 0..1, lex_chain(Ls), all_different([A,C,E]) #<==> _, label(Vs))).
t(chain, eq, [X,Y,Z], ([X,Y,Z] ins 1..3, chain([X,Y,Z], #>=), label([X,Y,Z]))).
t(chain_lt, eq, [X,Y,Z], ([X,Y,Z] ins 1..4, chain([X,Y,Z], #<), label([X,Y,Z]))).
t(transpose, eq, Ts, transpose([[1,2,3],[4,5,6],[7,8,9]], Ts)).
t(zcompare, eq, O, zcompare(O, 1, 2)).
t(zcompare_var, eq, O-X, (X in 0..2, zcompare(O, X, 1), label([X]))).
t(zcompare_order, eq, X, (X in 0..5, zcompare(>, X, 3), label([X]))).
t(sum_ops, eq, [A,B,C], ([A,B,C] ins 0..3, sum([A,B,C], #>=, 7), sum([A,B], #<, 4), label([A,B,C]))).
t(scalar, eq, [A,B,C], ([A,B,C] ins 0..3, scalar_product([2,-1,3], [A,B,C], #=, 5), label([A,B,C]))).
t(scalar_ne, eq, [A,B], ([A,B] ins 0..2, scalar_product([1,1], [A,B], #\=, 2), label([A,B]))).
t(times, eq, X-Y, ([X,Y] ins 1..12, X*Y #= 12, label([X,Y]))).
t(times_neg, eq, X-Y, ([X,Y] ins -4..4, X*Y #= -4, label([X,Y]))).
t(square, eq, X, (X in 0..10, X*X #= 49)).
t(square_dom, dom, [D], (X*X #= 144, fd_dom(X, D))).
t(div, eq, X-Y, (X in -7..7, Y in -3..3, X // Y #= 2, label([X,Y]))).
t(fdiv, eq, X-Y, (X in -7..7, Y in -3..3, X div Y #= -2, label([X,Y]))).
t(mod, eq, X, (X in -10..10, X mod 3 #= 1, label([X]))).
t(mod_neg, eq, X, (X in -10..10, X mod -3 #= -1, label([X]))).
t(rem, eq, X, (X in -10..10, X rem 3 #= -1, label([X]))).
t(minmax, eq, X-Y, ([X,Y] ins 0..4, min(X,Y) #= 2, max(X,Y) #= 3, label([X,Y]))).
t(abs, eq, X, (X in -5..5, abs(X) #= 3, label([X]))).
t(abs_expr, eq, X-Y, ([X,Y] ins 0..4, abs(X - Y) #= 3, label([X,Y]))).
t(pow, eq, X, (X in 0..10, 2^X #= 16)).
t(pow_base, eq, X, (X in -5..5, X^3 #= -27)).
t(pow_label, eq, X-Y, (X in 0..4, Y in 0..3, X^Y #= 4, label([X,Y]))).
t(nonlin_mix, eq, [X,Y,Z], ([X,Y,Z] ins 0..5, X*Y + Z #= 7, X #> Y, label([X,Y,Z]))).
t(reif_or, eq, X, (X in 0..10, X #< 2 #\/ X #> 8, label([X]))).
t(reif_and, eq, X-Y, ([X,Y] ins 0..3, (X #= 1) #/\ (Y #\= 2) #<==> B, B = 1, label([X,Y]))).
t(reif_impl, eq, X-Y, ([X,Y] ins 0..2, X #= 0 #==> Y #= 2, label([X,Y]))).
t(reif_rimpl, eq, X-Y, ([X,Y] ins 0..2, X #= 0 #<== Y #= 2, label([X,Y]))).
t(reif_xor, eq, X-Y, ([X,Y] ins 0..1, X #= 1 #\ Y #= 1, label([X,Y]))).
t(reif_count, eq, Vs, (Vs = [A,B,C], Vs ins 0..2, (A #= 1) + (B #= 1) + (C #= 1) #= 2, label(Vs))).
t(reif_in, eq, X-B, (X in 0..6, B #<==> X in 2..4, label([X]))).
t(reif_not_in, eq, X, (X in 0..6, #\ X in 2..4, label([X]))).
t(reif_nested, eq, [X,Y,Z], ([X,Y,Z] ins 0..2, (X #= Y) #==> ((Y #< Z) #\/ (X #= 2)), label([X,Y,Z]))).
t(reif_bool_vars, eq, [P,Q,R], ([P,Q,R] ins 0..1, P #<==> (Q #/\ R), #\ P #\/ Q, label([P,Q,R]))).
t(magic3, eq, Rows, magic_square(3, Rows)).
t(knapsack, eq, T-V, knapsack(T, V)).
t(golomb5, eq, Ms, once(golomb(5, Ms))).
t(coins, eq, Cs, coins(17, Cs)).
t(langford4, eq, Ps, langford(4, Ps)).
t(colouring, eq, Cs, graph_colouring(Cs)).
t(label_down, eq, [X,Y], ([X,Y] ins 1..3, X #< Y, labeling([down], [X,Y]))).
t(label_bisect, eq, [X,Y], ([X,Y] ins 1..4, X + Y #= 5, labeling([bisect], [X,Y]))).
t(label_bisect_down, eq, [X,Y], ([X,Y] ins 1..4, X #\= Y, labeling([bisect, down], [X,Y]))).
t(label_enum, eq, [X,Y], ([X,Y] ins 1..3, X #\= Y, labeling([enum], [X,Y]))).
t(label_min_sel, set, [X,Y,Z], (X in 3..5, Y in 1..4, Z in 2..3, labeling([min], [X,Y,Z]))).
t(label_max_sel, set, [X,Y,Z], (X in 3..5, Y in 1..4, Z in 2..3, labeling([max], [X,Y,Z]))).
t(label_ffc, set, [X,Y,Z], ([X,Y,Z] ins 1..3, X #< Y, labeling([ffc], [X,Y,Z]))).
t(label_maxmin, eq, X-Y, ([X,Y] ins 10..12, labeling([max(X), min(Y)], [X,Y]))).
t(label_min_expr, eq, X-Y, ([X,Y] ins 0..3, X + Y #>= 3, labeling([min(X*2 + Y)], [X,Y]))).
t(label_partial, eq, X, (X in 0..3, Y in 0..3, X + Y #= 3, X #\= 1, label([X]))).
t(label_ints, eq, L, (L = [1, X], X in 2..3, label(L))).
t(indomain, eq, X, (X in 1..3, indomain(X))).
t(dom_bounds, dom, [D], (X #> 3, X #< 6, fd_dom(X, D))).
t(dom_hole, dom, [D], (X in 1..10, X #\= 5, X #\= 1, fd_dom(X, D))).
t(dom_lin, dom, [DX, DY], (X in 0..10, Y in 0..10, X + Y #= 10, X #> 7, fd_dom(X, DX), fd_dom(Y, DY))).
t(dom_infsup, eq, [I, S, Z], (X #> 3, fd_inf(X, I), fd_sup(X, S), fd_size(X, Z))).
t(dom_int, eq, D, fd_dom(5, D)).
t(fd_size, eq, S, (X in 1..10, X #\= 4, fd_size(X, S))).
t(fd_var, eq, [A,B], (X in 1..3, ( fd_var(X) -> A = y ; A = n ), ( fd_var(_) -> B = y ; B = n ))).
t(unify_vars, eq, X, (X in 1..5, Y in 3..9, X = Y, X #\= 4, X #\= 3, label([X]))).
t(unify_int, eq, X, (X in 1..5, X = 3)).
t(unify_out, eq, X, (X in 1..5, X = 7)).
t(ins_list, eq, Vs, (Vs = [A,B], Vs ins 1..2, A #< B)).
t(in_union, eq, X, (X in 1..2 \/ 5 \/ 7..8, label([X]))).
t(empty_dom, eq, X, X in 3..1).
t(backtrack_store, eq, X-Y, (X in 1..3, Y in 1..3, ( X #= 1 ; X #= 2 ), Y #> X, label([Y]))).
t(findall_inner, eq, L, (X in 1..3, findall(X, label([X]), L), X #> 1)).
t(cut_label, eq, X, (X in 1..5, once(label([X])), X > 0)).
t(err_inst, err, X, label([X])).
t(err_type, err, X, label([a, X])).
t(err_option, err, X, (X in 1..2, labeling([foo], [X]))).
t(err_expr, err, X, X #= foo).
t(err_unify, err, X, (X in 1..3, X = a)).
t(err_domain, err, X, X in a..b).
t(div_zero, eq, X, X #= 3 // 0).
t(pow_neg, eq, X, X #= 2 ^ (-1)).
