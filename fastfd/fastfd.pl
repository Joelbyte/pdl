/*  library(fastfd): finite-domain constraints over the integers, compatible with
    library(clpfd), propagated by an incremental constraint store in C (fastfd.c).

        :- use_module(library(fastfd)).
        ?- X #= Y + 2, Y in 0..5, X #> 5.          % X in 6..7, Y in 4..5
        ?- puzzle([S,E,N,D] + [M,O,R,E] = [M,O,N,E,Y]), label([S,E,N,D,M,O,R,Y]).

    Constraints are propagated when they are posted and when their variables are bound,
    as with clpfd. Supported: in/2, ins/2, #= #\= #< #> #=< #>= over expressions with
    + - * // div mod rem min max abs ^ (and ground subexpressions), reification (#<==>,
    #==>, #<==, #\/, #/\, #\, and in/2 inside), sum/3, scalar_product/4, all_different/1,
    all_distinct/1 (domain consistent), tuples_in/2, element/3, global_cardinality/2,3,
    circuit/1, cumulative/1,2, serialized/2, disjoint2/1, automaton/3, automaton/8,
    lex_chain/1, chain/2, zcompare/3, transpose/2, label/1, labeling/2 (leftmost, ff, ffc,
    min, max, dom_wdeg; up, down; step, enum, bisect; min(Expr), max(Expr)), indomain/1,
    fd_var/1, fd_dom/2, fd_inf/2, fd_sup/2, fd_size/2, fd_degree/2, residual goals
    (copy_term/3 and the toplevel).

    Differences from clpfd: integers are 64-bit and bounded by +-2^60 (inf and sup are the
    bounds); propagation is usually stronger, so labeling options that depend on domain
    sizes (ff, ffc) may visit solutions in another order; constrained variables copied out
    of their branch (findall/3, copy_term/2) lose their constraints and raise an error when
    used in a constraint; the bitwise operations and the fd_set API are not provided.
*/
:- module(fastfd,
          [ (#=)/2, (#\=)/2, (#<)/2, (#>)/2, (#=<)/2, (#>=)/2,
            (#<==>)/2, (#==>)/2, (#<==)/2, (#\/)/2, (#\)/2, (#/\)/2, (#\)/1,
            (in)/2, (ins)/2,
            all_different/1, all_distinct/1, sum/3, scalar_product/4, tuples_in/2,
            labeling/2, label/1, indomain/1,
            lex_chain/1, serialized/2, global_cardinality/2, global_cardinality/3,
            circuit/1, cumulative/1, cumulative/2, disjoint2/1, element/3,
            automaton/3, automaton/8, transpose/2, zcompare/3, chain/2,
            fd_var/1, fd_inf/2, fd_sup/2, fd_size/2, fd_dom/2, fd_degree/2,
            fastfd_stats/1,
            op(760, yfx, #<==>), op(750, xfy, #==>), op(750, yfx, #<==), op(740, yfx, #\/),
            op(730, yfx, #\), op(720, yfx, #/\), op(710, fy, #\),
            op(700, xfx, #>), op(700, xfx, #<), op(700, xfx, #>=), op(700, xfx, #=<),
            op(700, xfx, #=), op(700, xfx, #\=), op(700, xfx, in), op(700, xfx, ins),
            op(450, xfx, ..), op(150, fx, #)
          ]).
:- set_prolog_flag(optimise, true).            % (compiled arithmetic)
:- use_module(library(lists)).
:- use_module(library(apply)).
:- use_module(library(pairs)).
:- use_module(library(error)).

load_solver :-                                % fastfd.so next to this file
    source_file(fastfd:load_solver, File),
    file_directory_name(File, Dir),
    atom_concat(Dir, '/fastfd', Lib),
    use_foreign_library(Lib).

:- initialization(load_solver, now).

big(1152921504606846976).                     % 2^60: inf / sup

% ============================================================================ the store
% The depth: how many levels of the C store this branch has made; the registry: index ->
% variable, so that the variables the store fixes can be bound. Both backtrack.

depth(D) :- ( nb_current('$fastfd_depth', D0) -> D = D0 ; D = 0 ).

done(D, Evs) :-
    b_setval('$fastfd_depth', D),
    bind_events(Evs).

registry(R) :- ( nb_current('$fastfd_reg', R0) -> R = R0 ; R = r ).

bind_events([]).
bind_events([E|Es]) :-
    registry(R),
    bind_events([E|Es], R).

bind_events([], _).
bind_events([K-V|Es], R) :-
    I is (K /\ 0xffffffff) + 1,
    arg(I, R, X),
    (   var(X)
    ->  (   get_attr(X, fastfd, v(K))
        ->  del_attr(X, fastfd), X = V        % (the store knows already)
        ;   X = V
        )
    ;   true
    ),
    bind_events(Es, R).

register([], []).
register([X|Xs], [K|Ks]) :-
    registry(R0),
    functor(R0, _, Cap),
    I is (K /\ 0xffffffff) + 1,
    (   I =< Cap -> R = R0
    ;   NewCap is max(I * 2, 256),
        R0 =.. [_|As],
        Pad is NewCap - Cap,
        length(Ps, Pad),
        append(As, Ps, As1),
        R =.. [r|As1],
        b_setval('$fastfd_reg', R)
    ),
    setarg(I, R, X),
    register(Xs, Ks).

% keys(+Terms, -Keys): the store keys of variables and integers (integers become fixed
% store variables; new variables get inf..sup)
keys(Xs, Ks) :-
    keys_(Xs, Ks, New, []),
    (   New == [] -> true
    ;   big(B), NB is -B,
        maplist(new_spec(NB, B), New, Specs),
        depth(D0),
        ffd_new(D0, Specs, D1, NKs),
        b_setval('$fastfd_depth', D1),
        attach(New, NKs)
    ).

keys_([], [], N, N).
keys_([X|Xs], [K|Ks], N0, N) :-
    (   var(X)
    ->  (   get_attr(X, fastfd, v(K0)) -> K = K0, N0 = N1 ; N0 = [new(X, K)|N1] )
    ;   integer(X) -> N0 = [const(X, K)|N1]
    ;   type_error(integer, X)
    ),
    keys_(Xs, Ks, N1, N).

new_spec(NB, B, new(_, _), NB-B).
new_spec(_, _, const(V, _), V-V).

attach([], []).
attach([new(X, K)|Ns], [NK|NKs]) :- !,
    (   get_attr(X, fastfd, v(K1)) -> K = K1          % (the same variable twice)
    ;   K = NK, put_attr(X, fastfd, v(K)), register([X], [K])
    ),
    attach(Ns, NKs).
attach([const(_, NK)|Ns], [NK|NKs]) :-
    attach(Ns, NKs).

key(X, K) :- keys([X], [K]).

post(Spec) :-
    depth(D0),
    ffd_post(D0, Spec, D1, Evs),
    done(D1, Evs).

% the goals posted, for residual goals
record(G) :- record(G, G).

record(G, VarsIn) :-                          % (only goals left with two variables or more)
    (   term_variables(VarsIn, [_, _|_])
    ->  (   nb_current('$fastfd_goals', Gs) -> true ; Gs = [] ),
        b_setval('$fastfd_goals', [G|Gs])
    ;   true
    ).

% ============================================================================ domains
X in Dom :-
    parse_dom(Dom, Ivs),
    restrict(X, Ivs).

Xs ins Dom :-
    must_be(list, Xs),
    parse_dom(Dom, Ivs),
    restrict_all(Xs, Ivs).

restrict_all([], _).
restrict_all([X|Xs], Ivs) :- restrict(X, Ivs), restrict_all(Xs, Ivs).

restrict(X, Ivs) :-
    (   var(X)
    ->  (   get_attr(X, fastfd, v(K))
        ->  depth(D0), ffd_in(D0, K, Ivs, D1, Evs), done(D1, Evs)
        ;   Ivs = [L-H]
        ->  (   L =:= H -> X = L
            ;   depth(D0), ffd_new(D0, [L-H], D1, [K]), b_setval('$fastfd_depth', D1),
                put_attr(X, fastfd, v(K)), register([X], [K])
            )
        ;   Ivs = [_|_],
            key(X, K), depth(D0), ffd_in(D0, K, Ivs, D1, Evs), done(D1, Evs)
        )
    ;   integer(X) -> in_ivs(X, Ivs)
    ;   type_error(integer, X)
    ).

in_ivs(X, [L-H|Ivs]) :- ( X < L -> fail ; X =< H -> true ; in_ivs(X, Ivs) ).

parse_dom(Dom, Ivs) :-
    must_be(nonvar, Dom),
    catch(dom_ivs(Dom, Ivs0, []), error(type_error(_, _), _), domain_error(clpfd_domain, Dom)),
    norm(Ivs0, Ivs).

dom_ivs(D, _, _) :- var(D), !, instantiation_error(D).
dom_ivs(L..H, [L1-H1|T], T) :- !, bound(L, L1), bound(H, H1).
dom_ivs(A \/ B, Ivs, T) :- !, dom_ivs(A, Ivs, T1), dom_ivs(B, T1, T).
dom_ivs(N, [N-N|T], T) :- integer(N), !, in_range(N).
dom_ivs(D, _, _) :- type_error(clpfd_domain, D).

bound(X, _) :- var(X), !, instantiation_error(X).
bound(inf, L) :- !, big(B), L is -B.
bound(sup, H) :- !, big(H).
bound(N, N) :- integer(N), !, in_range(N).
bound(X, _) :- type_error(integer, X).

in_range(N) :- big(B), ( N > -B, N < B -> true ; representation_error(fastfd_integer) ).

norm(Ivs0, Ivs) :-
    exclude(empty_iv, Ivs0, Ivs1),
    msort(Ivs1, Ivs2),
    merge_ivs(Ivs2, Ivs).

empty_iv(L-H) :- L > H.

merge_ivs([], []).
merge_ivs([I], [I]) :- !.
merge_ivs([L1-H1, L2-H2|T], D) :-
    (   L2 =< H1 + 1
    ->  H is max(H1, H2), merge_ivs([L1-H|T], D)
    ;   D = [L1-H1|D1], merge_ivs([L2-H2|T], D1)
    ).

ivs_term([L-H|Ivs], T) :- iv_term(L, H, T0), ivs_term(Ivs, T0, T).
ivs_term([], T, T).
ivs_term([L-H|Ivs], T0, T) :- iv_term(L, H, T1), ivs_term(Ivs, T0 \/ T1, T).

iv_term(L, L, L) :- !.
iv_term(L, H, L1..H1) :- big(B), ( L =< -B -> L1 = inf ; L1 = L ), ( H >= B -> H1 = sup ; H1 = H ).

var_ivs(X, Ivs) :-
    (   integer(X) -> Ivs = [X-X]
    ;   get_attr(X, fastfd, v(K)) -> depth(D), ffd_dom(D, K, Ivs)
    ;   var(X) -> big(B), NB is -B, Ivs = [NB-B]
    ;   type_error(integer, X)
    ).

fd_var(X) :- var(X), get_attr(X, fastfd, _).

fd_dom(X, Dom) :-
    (   integer(X) -> Dom = X..X
    ;   var_ivs(X, Ivs), ivs_term(Ivs, Dom)
    ).

fd_inf(X, Inf) :-
    var_ivs(X, [L-_|_]), big(B),
    ( L =< -B -> Inf = inf ; Inf = L ).

fd_sup(X, Sup) :-
    var_ivs(X, Ivs), last(Ivs, _-H), big(B),
    ( H >= B -> Sup = sup ; Sup = H ).

fd_size(X, S) :-
    (   integer(X) -> S = 1
    ;   get_attr(X, fastfd, v(K))
    ->  depth(D), ffd_bounds(D, K, Min, Max, S0, _), big(B),
        ( ( Min =< -B ; Max >= B ) -> S = sup ; S = S0 )
    ;   var(X) -> S = sup
    ;   type_error(integer, X)
    ).

fd_degree(X, N) :-
    (   integer(X) -> N = 0
    ;   get_attr(X, fastfd, v(K)) -> depth(D), ffd_bounds(D, K, _, _, _, N)
    ;   var(X) -> N = 0
    ;   type_error(integer, X)
    ).

% ============================================================================ unification
attr_unify_hook(v(K), Other) :-
    (   integer(Other)
    ->  depth(D0), ffd_assign(D0, K, Other, D1, Evs), done(D1, Evs)
    ;   var(Other)
    ->  (   get_attr(Other, fastfd, v(K2))
        ->  ( K == K2 -> true ; post(lin(eq, [1, -1], [K, K2], 0)) )
        ;   put_attr(Other, fastfd, v(K))
        )
    ;   type_error(integer, Other)
    ).

attribute_goals(X) -->
    { get_attr(X, fastfd, v(K)), depth(D),
      catch(ffd_dom(D, K, Ivs), error(fastfd_error(_), _), fail),   % (copied out of its branch)
      big(B), NB is -B },
    (   { Ivs == [NB-B] } -> [] ; { ivs_term(Ivs, Dom) }, [X in Dom] ),
    { (   nb_current('$fastfd_goals', Gs) -> true ; Gs = [] ),
      include(first_var(X), Gs, Rs0),
      reverse(Rs0, Rs)
    },
    list(Rs).

first_var(X, G) :-
    term_variables(G, [V, _|_]),
    V == X.

list([]) --> [].
list([G|Gs]) --> [G], list(Gs).

% ============================================================================ arithmetic
L #= R  :- cmp(eq, L, R), record(L #= R).
L #\= R :- cmp(ne, L, R), record(L #\= R).
L #=< R :- cmp(le, L, R), record(L #=< R).
L #< R  :- cmp(lt, L, R), record(L #< R).
L #>= R :- cmp(le, R, L), record(L #>= R).
L #> R  :- cmp(lt, R, L), record(L #> R).

cmp(Op, L, R) :-
    (   var(L), var(R)
    ->  var_var(Op, L, R)
    ;   shortcut(Op, L, R, G)
    ->  call(G)
    ;   linearize(L - R, Ps, K),
        (   Op == lt -> K1 is K + 1, lin_post_(le, Ps, K1)
        ;   lin_post_(Op, Ps, K)
        )
    ).

var_var(Op, L, R) :-                                   % L - R Op 0 (fast path)
    (   L == R -> ( Op == lt -> fail ; Op \== ne )
    ;   get_attr(L, fastfd, v(KL)), get_attr(R, fastfd, v(KR))
    ->  (   Op == lt -> post(lin(le, [1, -1], [KL, KR], -1))
        ;   post(lin(Op, [1, -1], [KL, KR], 0))
        )
    ;   ( Op == lt -> lin_post_(le, [L-1, R-(-1)], 1) ; lin_post_(Op, [L-1, R-(-1)], 0) )
    ).

shortcut(Op, L, R, int_test(Op, L, R)) :- integer(L), integer(R).
shortcut(eq, L, R, (eval(R, V), L = V)) :- var(L), ground(R).
shortcut(eq, L, R, (eval(L, V), R = V)) :- var(R), ground(L).
shortcut(eq, L, R, fun_into(R, L)) :- ( var(L) ; integer(L) ), nonlinear(R).
shortcut(eq, L, R, fun_into(L, R)) :- ( var(R) ; integer(R) ), nonlinear(L).
shortcut(ne, L, R, abs_ne(E, R)) :- nonvar(L), L = abs(E), integer(R), R >= 0.
shortcut(ne, L, R, abs_ne(E, L)) :- nonvar(R), R = abs(E), integer(L), L >= 0.

abs_ne(E, K) :- cmp(ne, E, K), NK is -K, cmp(ne, E, NK).          % |E| #\= K, K >= 0

int_test(eq, L, R) :- L =:= R.
int_test(ne, L, R) :- L =\= R.
int_test(le, L, R) :- L =< R.
int_test(lt, L, R) :- L < R.

nonlinear(E) :-
    compound(E),
    functor(E, F, A),
    nonlinear_functor(F, A),
    \+ ground(E).

nonlinear_functor(*, 2).
nonlinear_functor(//, 2).
nonlinear_functor(div, 2).
nonlinear_functor(mod, 2).
nonlinear_functor(rem, 2).
nonlinear_functor(min, 2).
nonlinear_functor(max, 2).
nonlinear_functor(^, 2).
nonlinear_functor(abs, 1).

% a ground expression's value (fails when undefined, as division by zero)
eval(E, V) :-
    (   valid_expr(E) -> true ; domain_error(clpfd_expression, E) ),
    catch(V0 is E, error(_, _), fail),
    integer(V0),
    in_range(V0),
    V = V0.

valid_expr(E) :- integer(E), !.
valid_expr(E) :-
    compound(E), functor(E, F, A), arith_functor(F, A),
    forall(arg(_, E, X), valid_expr(X)).

arith_functor(+, 2).
arith_functor(-, 2).
arith_functor(-, 1).
arith_functor(F, A) :- nonlinear_functor(F, A).

% linearize(+Expr, -Pairs, -K): Expr = sum of C*X over Pairs (X-C) + K
linearize(E, Ps, K) :-
    lin(E, 1, [], Ps0, 0, K),
    merge_terms(Ps0, Ps).

% (reified: partial functions // div mod rem do not constrain their divisors; Ds collects
% the divisors, which must be non-zero for the comparison to be defined, as in clpfd)
linearize_partial(E, Ps, K, Ds) :-
    lin(E, 1, [], Ps0, 0, K, partial, Ds, []),
    merge_terms(Ps0, Ps).

lin(E, M, Ps0, Ps, K0, K) :- lin(E, M, Ps0, Ps, K0, K, total, _, []).

lin(X, M, Ps, [X-M|Ps], K, K, _, Ds, Ds) :- var(X), !.
lin(N, M, Ps, Ps, K0, K, _, Ds, Ds) :- integer(N), !, K is K0 + M * N.
lin(?(X), M, Ps0, Ps, K0, K, Md, Ds0, Ds) :- !, lin(X, M, Ps0, Ps, K0, K, Md, Ds0, Ds).
lin(#(X), M, Ps0, Ps, K0, K, Md, Ds0, Ds) :- !, lin(X, M, Ps0, Ps, K0, K, Md, Ds0, Ds).
lin(A + B, M, Ps0, Ps, K0, K, Md, Ds0, Ds) :- !,
    lin(A, M, Ps0, Ps1, K0, K1, Md, Ds0, Ds1), lin(B, M, Ps1, Ps, K1, K, Md, Ds1, Ds).
lin(A - B, M, Ps0, Ps, K0, K, Md, Ds0, Ds) :- !,
    lin(A, M, Ps0, Ps1, K0, K1, Md, Ds0, Ds1), M1 is -M, lin(B, M1, Ps1, Ps, K1, K, Md, Ds1, Ds).
lin(-A, M, Ps0, Ps, K0, K, Md, Ds0, Ds) :- !, M1 is -M, lin(A, M1, Ps0, Ps, K0, K, Md, Ds0, Ds).
lin(A * B, M, Ps0, Ps, K0, K, Md, Ds0, Ds) :- !,
    lin(A, 1, [], PA, 0, KA, Md, Ds0, Ds1),
    lin(B, 1, [], PB, 0, KB, Md, Ds1, Ds),
    (   PA == [] -> M1 is M * KA, scale(PB, M1, Ps0, Ps), K is K0 + M1 * KB
    ;   PB == [] -> M1 is M * KB, scale(PA, M1, Ps0, Ps), K is K0 + M1 * KA
    ;   lin_var(PA, KA, X), lin_var(PB, KB, Y), aux(times, X, Y, Z),
        Ps = [Z-M|Ps0], K = K0
    ).
lin(E, M, Ps0, Ps, K0, K, Md, Ds0, Ds) :-
    compound(E), functor(E, F, Ar), nonlinear_functor(F, Ar), !,
    (   ground(E)
    ->  (   Md == total -> eval(E, V), K is K0 + M * V, Ps = Ps0, Ds0 = Ds
        ;   ground_value(E, R),
            (   R = value(V) -> K is K0 + M * V, Ps = Ps0, Ds0 = Ds
            ;   Ds0 = [0|Ds], Ps = [_-M|Ps0], K = K0         % undefined: the comparison is false
            )
        )
    ;   Ar =:= 1
    ->  arg(1, E, A), expr_var(A, X, Md, Ds0, Ds), aux(abs, X, X, Z), Ps = [Z-M|Ps0], K = K0
    ;   arg(1, E, A), arg(2, E, B),
        expr_var(A, X, Md, Ds0, Ds1), expr_var(B, Y, Md, Ds1, Ds2),
        fun_name(F, Op0),
        (   Md == partial, partial_functor(F)
        ->  atom_concat(p, Op0, Op), Ds2 = [Y|Ds]
        ;   Op = Op0, Ds2 = Ds
        ),
        aux(Op, X, Y, Z), Ps = [Z-M|Ps0], K = K0
    ).
lin(E, _, _, _, _, _, _, _, _) :- domain_error(clpfd_expression, E).

partial_functor(//).
partial_functor(div).
partial_functor(mod).
partial_functor(rem).

% value(V), or undefined (a division by zero), of a ground expression; fails if not an integer
ground_value(E, R) :-
    (   valid_expr(E) -> true ; domain_error(clpfd_expression, E) ),
    catch(V is E, error(Err, _), true),
    (   nonvar(Err) -> Err = evaluation_error(zero_divisor), R = undefined
    ;   integer(V), in_range(V), R = value(V)
    ).

fun_name(*, times).
fun_name(//, div).
fun_name(div, fdiv).
fun_name(mod, mod).
fun_name(rem, rem).
fun_name(min, min).
fun_name(max, max).
fun_name(^, pow).
fun_name(abs, abs).

scale([], _, Ps, Ps).
scale([X-C|T], M, Ps0, Ps) :- C1 is C * M, scale(T, M, [X-C1|Ps0], Ps).

% a variable (or integer) equal to Expr
expr_var(E, X) :- expr_var(E, X, total, _, []).

expr_var(E, X, Md, Ds0, Ds) :-
    (   var(E) -> X = E, Ds0 = Ds
    ;   integer(E) -> X = E, Ds0 = Ds
    ;   lin(E, 1, [], Ps0, 0, K, Md, Ds0, Ds), merge_terms(Ps0, Ps), lin_var(Ps, K, X)
    ).

lin_var(Ps0, K, X) :-
    merge_terms(Ps0, Ps),
    (   Ps == [] -> X = K
    ;   Ps = [V-1], K =:= 0 -> X = V
    ;   lin_post(eq, [X-(-1)|Ps], K)                    % X = sum Ps + K
    ).

% Z = Op(X, Y), X, Y variables or integers
aux(Op, X, Y, Z) :-
    keys([X, Y, Z], [KX, KY, KZ]),
    post(fun(Op, KX, KY, KZ)).

% Z #= F(A, B) with F non-linear: no auxiliary for the result
fun_into(E, Z) :-
    functor(E, F, Ar),
    (   Ar =:= 1 -> arg(1, E, A), expr_var(A, X), aux(abs, X, X, Z)
    ;   arg(1, E, A), arg(2, E, B), expr_var(A, X), expr_var(B, Y),
        fun_name(F, Op), aux(Op, X, Y, Z)
    ).

merge_terms(Ps0, Ps) :-                       % the same variable once (==), no zero coefficients
    (   Ps0 = [_-A]
    ->  ( A =:= 0 -> Ps = [] ; Ps = Ps0 )
    ;   Ps0 = [X-A, Y-B], X \== Y, A =\= 0, B =\= 0
    ->  Ps = Ps0
    ;   msort(Ps0, Ps1),
        merge_sorted(Ps1, Ps)
    ).

merge_sorted([], []).
merge_sorted([X-A|T], Ps) :- merge_same(T, X, A, Ps).

merge_same([Y-B|T], X, A, Ps) :- Y == X, !, C is A + B, merge_same(T, X, C, Ps).
merge_same(T, X, A, Ps) :-
    (   A =:= 0 -> Ps = Ps1 ; Ps = [X-A|Ps1] ),
    merge_sorted(T, Ps1).

% lin_post(+Op, +Pairs, +K): sum Pairs + K Op 0 (Op: eq, ne, le)
lin_post(Op, Ps0, K0) :-
    fold_ints(Ps0, Ps1, K0, K),
    merge_terms(Ps1, Ps),
    lin_post_(Op, Ps, K).

fold_ints([], [], K, K).
fold_ints([X-A|T], Ps, K0, K) :-
    (   integer(X) -> K1 is K0 + A * X, fold_ints(T, Ps, K1, K)
    ;   Ps = [X-A|Ps1], fold_ints(T, Ps1, K0, K)
    ).

lin_post_(Op, [], K) :- !, test(Op, K).
lin_post_(Op, [X-A], K) :- !, unary(Op, X, A, K).
lin_post_(Op, Ps, K) :-
    pairs_keys_values(Ps, Xs, As),
    keys(Xs, Ks),
    C is -K,
    post(lin(Op, As, Ks, C)).

test(eq, K) :- K =:= 0.
test(ne, K) :- K =\= 0.
test(le, K) :- K =< 0.

unary(eq, X, A, K) :- 0 =:= K mod A, V is -K // A, in_range(V), X = V.
unary(ne, X, A, K) :-
    (   0 =:= K mod A
    ->  V is -K // A, big(B), NB is -B, V1 is V - 1, V2 is V + 1,
        restrict(X, [NB-V1, V2-B])
    ;   true
    ).
unary(le, X, A, K) :-                                 % A X + K =< 0
    big(B), NB is -B,
    (   A > 0 -> H is min(B, -K div A), restrict(X, [NB-H])
    ;   L is max(NB, -((-K) div (-A))), restrict(X, [L-B])   % X >= ceil(-K / A)
    ).

sum(Vs, Op, Value) :-
    must_be(list, Vs),
    record(sum(Vs, Op, Value)),
    maplist(one_pair, Vs, Ps0),
    sum_post(Op, Ps0, Value).

one_pair(V, V-1).

scalar_product(Cs, Vs, Op, Value) :-
    must_be(list(integer), Cs), must_be(list, Vs),
    record(scalar_product(Cs, Vs, Op, Value)),
    pairs_keys_values(Ps0, Vs, Cs),
    sum_post(Op, Ps0, Value).

% sum of C*X over Ps0 (X variables, integers or expressions) Op Value
sum_post(Op, Ps0, Value) :-
    lin_pairs(Ps0, [], Ps1, 0, K0),
    lin(Value, -1, Ps1, Ps2, K0, K),
    merge_terms(Ps2, Ps),
    (   Op == #= -> lin_post(eq, Ps, K)
    ;   Op == #\= -> lin_post(ne, Ps, K)
    ;   Op == #=< -> lin_post(le, Ps, K)
    ;   Op == #< -> K1 is K + 1, lin_post(le, Ps, K1)
    ;   Op == #>= -> neg(Ps, NPs), NK is -K, lin_post(le, NPs, NK)
    ;   Op == #> -> neg(Ps, NPs), NK is 1 - K, lin_post(le, NPs, NK)
    ;   domain_error(scalar_product_relation, Op)
    ).

lin_pairs([], Ps, Ps, K, K).
lin_pairs([X-C|T], Ps0, Ps, K0, K) :-
    (   var(X) -> Ps1 = [X-C|Ps0], K1 = K0
    ;   integer(X) -> Ps1 = Ps0, K1 is K0 + C * X
    ;   lin(X, C, Ps0, Ps1, K0, K1)
    ),
    lin_pairs(T, Ps1, Ps, K1, K).

neg([], []).
neg([X-C|T], [X-N|NT]) :- N is -C, neg(T, NT).

% ============================================================================ reification
#\ Q :- record(#\ Q), bool(#\ Q).
L #<==> R :- record(L #<==> R), bool(L #<==> R).
L #==> R :- record(L #==> R), bool(L #==> R).
L #<== R :- record(L #<== R), bool(R #==> L).
L #\/ R :- record(L #\/ R), bool(L #\/ R).
L #/\ R :- record(L #/\ R), bool(L #/\ R).
L #\ R :- record(L #\ R), bool(L #\ R).

% bool(+Formula): post Formula as true
bool(F) :- var(F), !, F = 1.
bool(F) :- integer(F), !, F =:= 1.
bool(A #/\ B) :- !, bool(A), bool(B).
bool(#\ A) :- !, reify(A, 0).
bool(A #<==> B) :- !,
    (   boolvar(A) -> reify(B, A)
    ;   boolvar(B) -> reify(A, B)
    ;   reify(A, BA), reify(B, BA)
    ).
bool(A #==> B) :- !, reify(A, BA), reify(B, BB), cmp(le, BA, BB).
bool(A #<== B) :- !, bool(B #==> A).
bool(A #\/ B) :- !, reify(A, BA), reify(B, BB), lin_post(le, [BA-(-1), BB-(-1)], 1).
bool(A #\ B) :- !, reify(A, BA), reify(B, BB), lin_post(eq, [BA-1, BB-1], -1).
bool(C) :- reifiable(C), !, call_cmp(C).
bool(F) :- domain_error(clpfd_reifiable_expression, F).

boolvar(B) :- var(B) ; integer(B).

call_cmp(L #= R) :- cmp(eq, L, R).
call_cmp(L #\= R) :- cmp(ne, L, R).
call_cmp(L #=< R) :- cmp(le, L, R).
call_cmp(L #< R) :- cmp(lt, L, R).
call_cmp(L #>= R) :- cmp(le, R, L).
call_cmp(L #> R) :- cmp(lt, R, L).
call_cmp(X in D) :- X in D.

reifiable(_ #= _).
reifiable(_ #\= _).
reifiable(_ #=< _).
reifiable(_ #< _).
reifiable(_ #>= _).
reifiable(_ #> _).
reifiable(_ in _).

% reify(+Formula, ?B): B (0/1) is the truth value of Formula
reify(F, B) :- var(F), !, F in 0..1, B = F, B in 0..1.
reify(F, B) :- integer(F), !, F >= 0, F =< 1, B = F.
reify(#\ A, B) :- !, B in 0..1, reify(A, BA), lin_post(eq, [B-1, BA-1], -1).
reify(A #/\ C, B) :- !,
    B in 0..1, reify(A, BA), reify(C, BC),
    lin_post(le, [B-1, BA-(-1)], 0), lin_post(le, [B-1, BC-(-1)], 0),
    lin_post(le, [BA-1, BC-1, B-(-1)], -1).
reify(A #\/ C, B) :- !,
    B in 0..1, reify(A, BA), reify(C, BC),
    lin_post(le, [BA-1, B-(-1)], 0), lin_post(le, [BC-1, B-(-1)], 0),
    lin_post(le, [B-1, BA-(-1), BC-(-1)], 0).
reify(A #==> C, B) :- !, reify((#\ A) #\/ C, B).
reify(A #<== C, B) :- !, reify((#\ C) #\/ A, B).
reify(A #<==> C, B) :- !, B in 0..1, reify(A, BA), reify(C, BC), reif_lin(eq, [BA-1, BC-(-1)], 0, B).
reify(A #\ C, B) :- !, B in 0..1, reify(A, BA), reify(C, BC), reif_lin(ne, [BA-1, BC-(-1)], 0, B).
reify(X in D, B) :- !,
    B in 0..1,
    parse_dom(D, Ivs),
    (   integer(X) -> ( in_ivs(X, Ivs) -> B = 1 ; B = 0 )
    ;   var(X) -> keys([X, B], [KX, KB]), post(rin(KX, Ivs, KB))
    ;   type_error(integer, X)
    ).
reify(L #= R, B) :- !, reif_cmp(eq, L, R, B).
reify(L #\= R, B) :- !, reif_cmp(ne, L, R, B).
reify(L #=< R, B) :- !, reif_cmp(le, L, R, B).
reify(L #< R, B) :- !, reif_cmp(lt, L, R, B).
reify(L #>= R, B) :- !, reif_cmp(le, R, L, B).
reify(L #> R, B) :- !, reif_cmp(lt, R, L, B).
reify(F, _) :- domain_error(clpfd_reifiable_expression, F).

reif_cmp(Op, L, R, B) :-
    B in 0..1,
    linearize_partial(L - R, Ps, K, Ds),
    (   Op == lt -> Op1 = le, K1 is K + 1 ; Op1 = Op, K1 = K ),
    (   Ds == [] -> reif_lin(Op1, Ps, K1, B)
    ;   reif_lin(Op1, Ps, K1, BC),                 % B <=> C /\ all divisors non-zero
        maplist(nonzero_bool, Ds, BDs),
        and_bools([BC|BDs], B)
    ).

nonzero_bool(Y, BY) :- BY in 0..1, reif_lin(ne, [Y-1], 0, BY).

and_bools(Bs, B) :-                               % B = min(Bs) over 0/1
    maplist(le_bool(B), Bs),
    length(Bs, N),
    findall(X-1, member(X, Bs), Ps),
    N1 is 1 - N,
    lin_post(le, [B-(-1)|Ps], N1).                % sum Bs - B =< N - 1

le_bool(B, X) :- lin_post(le, [B-1, X-(-1)], 0).

% B <=> (sum Ps + K Op 0)
reif_lin(Op, Ps0, K0, B) :-
    fold_ints(Ps0, Ps1, K0, K),
    merge_terms(Ps1, Ps),
    (   Ps == [] -> ( test(Op, K) -> B = 1 ; B = 0 )
    ;   integer(B) -> ( B =:= 1 -> lin_post(Op, Ps, K) ; negate(Op, Ps, K) )
    ;   pairs_keys_values(Ps, Xs, As),
        keys([B|Xs], [KB|Ks]),
        C is -K,
        post(reif(Op, As, Ks, C, KB))
    ).

negate(eq, Ps, K) :- lin_post(ne, Ps, K).
negate(ne, Ps, K) :- lin_post(eq, Ps, K).
negate(le, Ps, K) :- neg(Ps, NPs), NK is 1 - K, lin_post(le, NPs, NK).   % sum >= -K + 1

% ============================================================================ global constraints
all_different(Xs) :-
    must_be(list, Xs),
    record(all_different(Xs)),
    keys(Xs, Ks),
    post(alldiff(Ks)).

all_distinct(Xs) :-
    must_be(list, Xs),
    record(all_distinct(Xs)),
    keys(Xs, Ks),
    post(distinct(Ks)).

tuples_in(Lists, Tuples) :-
    must_be(list(list), Lists),
    must_be(list(list(integer)), Tuples),
    maplist(tuple_in(Tuples), Lists),
    record(tuples_in(Lists, Tuples), Lists).

tuple_in(Tuples, Xs) :-
    (   ground(Xs) -> memberchk(Xs, Tuples)
    ;   Tuples == [] -> fail
    ;   distinct_columns(Xs, Tuples, Xs1, Tuples1),
        (   Tuples1 == [] -> fail
        ;   table_id(Tuples1, Id),
            keys(Xs1, Ks),
            post(t(Id, Ks))
        )
    ).

% repeated variables: only the tuples that agree there, the column once
distinct_columns(Xs, Tuples, Xs1, Tuples1) :-
    (   has_repeats(Xs)
    ->  numlist_for(Xs, Is),
        pairs_keys_values(Ps, Xs, Is),
        first_positions(Ps, [], Keep, Same),
        include(agrees(Same), Tuples, T0),
        maplist(project(Keep), T0, T1),
        sort(T1, Tuples1),
        maplist(nth_of(Xs), Keep, Xs1)
    ;   Xs1 = Xs, Tuples1 = Tuples
    ).

has_repeats(Xs) :- term_variables(Xs, Vs), include(var, Xs, Ys), length(Vs, N), length(Ys, M), N < M.

numlist_for(Xs, Is) :- length(Xs, N), numlist(1, N, Is).

first_positions([], _, [], []).
first_positions([X-I|T], Seen, Keep, Same) :-
    (   var(X), member(Y-J, Seen), Y == X
    ->  Keep = Keep1, Same = [I-J|Same1]
    ;   Keep = [I|Keep1], Same = Same1
    ),
    first_positions(T, [X-I|Seen], Keep1, Same1).

agrees(Same, T) :- forall(member(I-J, Same), (nth1(I, T, A), nth1(J, T, B), A =:= B)).
project(Keep, T, P) :- maplist(nth_of(T), Keep, P).
nth_of(L, I, X) :- nth1(I, L, X).

% the relations, registered once each in the store (cached per term in this branch)
table_id(Tuples, Id) :-
    (   nb_current('$fastfd_tables', C) -> true ; C = [] ),
    (   member(T-Id0, C), T == Tuples -> Id = Id0
    ;   Tuples = [Row|_], length(Row, K),
        (   maplist(same_length(Row), Tuples) -> true ; domain_error(tuples, Tuples) ),
        append(Tuples, Flat),
        ffd_table(K, Flat, Id),
        b_setval('$fastfd_tables', [Tuples-Id|C])
    ).

element(I, Xs, V) :-
    must_be(list, Xs),
    record(element(I, Xs, V)),
    length(Xs, N),
    N > 0,
    I in 1..N,
    keys([I, V|Xs], [KI, KV|Ks]),
    post(element(KI, KV, Ks)).

global_cardinality(Vs, Pairs) :- global_cardinality(Vs, Pairs, []).

global_cardinality(Vs, Pairs, Options) :-
    must_be(list, Vs), must_be(list(pair), Pairs), must_be(list, Options),
    record(global_cardinality(Vs, Pairs, Options)),
    pairs_keys_values(Pairs, Keys, Counts),
    must_be(list(integer), Keys),
    msort(Keys, Sorted),
    (   sort(Keys, Sorted) -> true ; domain_error(gcc_unique_key_pairs, Pairs) ),
    maplist(key_iv, Sorted, Ivs0), norm(Ivs0, Ivs),
    restrict_all(Vs, Ivs),
    length(Vs, N),
    Counts ins 0..N,
    maplist(one_pair, Counts, CPs),
    sum_post(#=, CPs, N),
    keys(Vs, KVs), keys(Counts, KCs),
    post(gcc(KVs, Keys, KCs)).

key_iv(K, K-K).

circuit(Vs) :-
    must_be(list, Vs),
    record(circuit(Vs)),
    length(Vs, N),
    (   N =:= 0 -> true
    ;   N =:= 1 -> Vs = [1]
    ;   Vs ins 1..N,
        not_self(Vs, 1),
        keys(Vs, Ks),
        post(distinct(Ks)),
        post(circuit(Ks))
    ).

not_self([], _).
not_self([V|Vs], I) :- cmp(ne, V, I), I1 is I + 1, not_self(Vs, I1).

cumulative(Tasks) :- cumulative(Tasks, [limit(1)]).

cumulative(Tasks, Options) :-
    must_be(list, Tasks), must_be(list, Options),
    record(cumulative(Tasks, Options)),
    (   memberchk(limit(L), Options) -> must_be(integer, L) ; L = 1 ),
    maplist(task_parts, Tasks, Ss, Ds, Cs),
    Ds ins 0..sup, Cs ins 0..sup,
    keys(Ss, KS), keys(Ds, KD), keys(Cs, KC),
    post(cumul(KS, KD, KC, L)).

task_parts(task(S, D, E, C, _), S, D, C) :- !, cmp(eq, E, S + D).
task_parts(T, _, _, _) :- domain_error(cumulative_task, T).

% S_i + D_i #=< S_j #\/ S_j + D_j #=< S_i for all i < j: a unary resource for the tasks with
% positive durations, a disjunction for each pair with one zero duration (as clpfd)
serialized(Starts, Durations) :-
    must_be(list, Starts), must_be(list(integer), Durations),
    record(serialized(Starts, Durations)),
    pairs_keys_values(Ps, Starts, Durations),
    include(positive_duration, Ps, Pos),
    maplist(ser_task, Pos, Tasks),
    cumulative(Tasks, [limit(1)]),
    zero_pairs(Ps).

positive_duration(_-D) :- D > 0.
ser_task(S-D, task(S, D, _, 1, _)).

zero_pairs([]).
zero_pairs([S-D|Ps]) :- maplist(zero_pair(S-D), Ps), zero_pairs(Ps).

zero_pair(S1-D1, S2-D2) :-
    (   D1 =:= 0, D2 > 0 -> bool(S1 #=< S2 #\/ S2 + D2 #=< S1)
    ;   D2 =:= 0, D1 > 0 -> bool(S2 #=< S1 #\/ S1 + D1 #=< S2)
    ;   true
    ).

disjoint2(Rects) :-
    must_be(list, Rects),
    record(disjoint2(Rects)),
    disjoint_pairs(Rects).

disjoint_pairs([]).
disjoint_pairs([R|Rs]) :- maplist(no_overlap(R), Rs), disjoint_pairs(Rs).

no_overlap(R1, R2) :-
    R1 =.. [_, X1, W1, Y1, H1], R2 =.. [_, X2, W2, Y2, H2],
    bool(X1 + W1 #=< X2 #\/ X2 + W2 #=< X1 #\/ Y1 + H1 #=< Y2 #\/ Y2 + H2 #=< Y1).

lex_chain(Lss) :-
    must_be(list(list), Lss),
    record(lex_chain(Lss)),
    lex_pairs(Lss).

lex_pairs([]).
lex_pairs([_]) :- !.
lex_pairs([A, B|T]) :- lex_le(A, B, 1), lex_pairs([B|T]).

% E: the prefixes so far are equal
lex_le([], [], _) :- !.
lex_le([X|Xs], [Y|Ys], E) :- !,
    (   E == 1, integer(X), integer(Y)
    ->  ( X < Y -> true ; X =:= Y, lex_le(Xs, Ys, 1) )
    ;   bool(E #==> X #=< Y),
        E1 in 0..1,
        bool(E1 #<==> (E #/\ X #= Y)),
        lex_le(Xs, Ys, E1)
    ).
lex_le(_, _, _) :- domain_error(lex_chain_same_length, lists).

chain(Zs, Rel) :-
    must_be(list, Zs),
    (   memberchk(Rel, [#=, #<, #>, #=<, #>=]) -> true ; domain_error(chain_relation, Rel) ),
    record(chain(Zs, Rel)),
    chain_(Zs, Rel).

chain_([], _).
chain_([_], _) :- !.
chain_([A, B|T], Rel) :- G =.. [Rel, A, B], call_cmp(G), chain_([B|T], Rel).

zcompare(Order, A, B) :-
    (   nonvar(Order) -> zcompare_(Order, A, B)
    ;   integer(A), integer(B) -> compare(Order, A, B)
    ;   reify(A #< B, Lt), reify(A #= B, Eq),
        freeze(Order, zcompare_(Order, A, B)),
        when((nonvar(Lt) ; nonvar(Eq)), z_order(Lt, Eq, Order))
    ).

zcompare_(<, A, B) :- cmp(lt, A, B).
zcompare_(=, A, B) :- cmp(eq, A, B).
zcompare_(>, A, B) :- cmp(lt, B, A).

z_order(Lt, Eq, Order) :-
    (   Lt == 1 -> Order = (<)
    ;   Eq == 1 -> Order = (=)
    ;   Lt == 0, Eq == 0 -> Order = (>)
    ;   var(Lt) -> when(nonvar(Lt), z_order(Lt, Eq, Order))
    ;   when(nonvar(Eq), z_order(Lt, Eq, Order))
    ).

automaton(Sigs, Nodes, Arcs) :-
    must_be(list, Sigs), must_be(list, Nodes), must_be(list, Arcs),
    record(automaton(Sigs, Nodes, Arcs)),
    automaton(Sigs, _, Sigs, Nodes, Arcs, [], [], []).

automaton(Seqs, Template, Sigs, Nodes, Arcs, Counters, Initials, Finals) :-
    must_be(list, Sigs), must_be(list, Nodes), must_be(list, Arcs),
    must_be(list, Seqs), ( var(Template) -> true ; true ),
    findall(N, ( member(A, Arcs), arc_nodes(A, N0, N1), member(N, [N0, N1]) ), Ns0),
    findall(N, ( member(source(N), Nodes) ; member(sink(N), Nodes) ), Ns1),
    append(Ns0, Ns1, Ns2), sort(Ns2, NodeNames),
    findall(I, ( member(source(N), Nodes), nth0(I, NodeNames, N) ), Src),
    findall(I, ( member(sink(N), Nodes), nth0(I, NodeNames, N) ), Snk),
    length(Arcs, NA),
    findall([Q0, L, Q1, AI], ( nth1(AI, Arcs, A), arc_nodes(A, N0, N1), arc_label(A, L),
                               nth0(Q0, NodeNames, N0), nth0(Q1, NodeNames, N1) ), Rel),
    length(Sigs, Len), Len1 is Len + 1,
    length(Qs, Len1),
    Qs = [QFirst|_], last(Qs, QLast),
    elements_in(QFirst, Src), elements_in(QLast, Snk),
    findall([A, B, C], member([A, B, C, _], Rel), R30), sort(R30, Rel3),
    auto_steps(Sigs, Qs, Rel-Rel3, Arcs, NA, Counters, Initials, Finals).

arc_nodes(arc(N0, _, N1), N0, N1).
arc_nodes(arc(N0, _, N1, _), N0, N1).
arc_label(arc(_, L, _), L).
arc_label(arc(_, L, _, _), L).

elements_in(Q, Is) :- maplist(key_iv, Is, Ivs0), norm(Ivs0, Ivs), Ivs \== [], restrict(Q, Ivs).

auto_steps([], [_], _, _, _, Counters, Cs, Finals) :- !,
    ( Counters == [] -> true ; Cs = Finals ).
auto_steps([S|Ss], [Q0, Q1|Qs], Rel-Rel3, Arcs, NA, Counters, Cs0, Finals) :-
    (   Counters == []
    ->  tuple_in(Rel3, [Q0, S, Q1]), Cs1 = Cs0
    ;   AI in 1..NA,
        tuple_in(Rel, [Q0, S, Q1, AI]),
        length(Counters, NC), length(Cs1, NC),
        counter_updates(Arcs, 1, AI, Counters, Cs0, Cs1)
    ),
    auto_steps(Ss, [Q1|Qs], Rel-Rel3, Arcs, NA, Counters, Cs1, Finals).

counter_updates([], _, _, _, _, _).
counter_updates([A|As], I, AI, Counters, Cs0, Cs1) :-
    (   A = arc(_, _, _, Exprs) -> true ; Exprs = Counters ),
    copy_term(Counters-Exprs, Cs0-Es),
    maplist(counter_update(AI, I), Es, Cs1),
    I1 is I + 1,
    counter_updates(As, I1, AI, Counters, Cs0, Cs1).

counter_update(AI, I, E, C) :- bool((AI #= I) #==> (C #= E)).

transpose(Ls, Ts) :-
    must_be(list(list), Ls),
    (   Ls = [] -> Ts = []
    ;   Ls = [F|_], transpose_(F, Ls, Ts)
    ).

transpose_([], _, []).
transpose_([_|Rs], Ms, [Ts|Tss]) :-
    lists_firsts_rests(Ms, Ts, Ms1),
    transpose_(Rs, Ms1, Tss).

lists_firsts_rests([], [], []).
lists_firsts_rests([[F|Os]|Rest], [F|Fs], [Os|Oss]) :- lists_firsts_rests(Rest, Fs, Oss).

% ============================================================================ labeling
indomain(X) :- label([X]).

label(Vs) :- labeling([], Vs).

labeling(Opts, Vs) :-
    must_be(list, Opts), must_be(list, Vs),
    maplist(must_be_fd, Vs),
    label_options(Opts, 0-0-0, o(VS, Dn, Br), Objs),
    (   Objs == [] -> label_c(Vs, o(VS, Dn, Br))
    ;   optimise(Objs, Vs, o(VS, Dn, Br))
    ).

must_be_fd(X) :- ( var(X) -> true ; integer(X) -> true ; type_error(integer, X) ).

label_options([], VS-Dn-Br, o(VS, Dn, Br), []).
label_options([O|Os], S0, R, Objs) :-
    (   var(O) -> instantiation_error(O)
    ;   label_option(O, S0, S1) -> label_options(Os, S1, R, Objs)
    ;   O = min(E) -> Objs = [min(E)|Objs1], label_options(Os, S0, R, Objs1)
    ;   O = max(E) -> Objs = [max(E)|Objs1], label_options(Os, S0, R, Objs1)
    ;   domain_error(labeling_option, O)
    ).

label_option(leftmost, _-D-B, 0-D-B).
label_option(ff, _-D-B, 1-D-B).
label_option(ffc, _-D-B, 2-D-B).
label_option(min, _-D-B, 3-D-B).
label_option(max, _-D-B, 4-D-B).
label_option(dom_wdeg, _-D-B, 5-D-B).
label_option(up, V-_-B, V-0-B).
label_option(down, V-_-B, V-1-B).
label_option(step, V-D-_, V-D-0).
label_option(enum, V-D-_, V-D-1).
label_option(bisect, V-D-_, V-D-2).

label_c(Vs, O) :-
    include(var, Vs, Xs),
    (   Xs == [] -> true
    ;   keys(Xs, Ks),
        depth(D0),
        ffd_label(D0, Ks, O, D1, Evs),
        done(D1, Evs)
    ).

% branch and bound for the first objective, then the rest among the optimal solutions; on
% backtracking the next best values (clpfd's order)
optimise([], Vs, O) :- label_c(Vs, O).
optimise([Obj|Objs], Vs, O) :-
    Obj =.. [Dir, E],
    expr_var(E, Z),
    (   integer(Z) -> optimise(Objs, Vs, O)
    ;   include(var, Vs, Xs),
        keys([Z|Xs], [KZ|Ks]),
        ( Dir == min -> Min = 1 ; Min = 0 ),
        depth(D0),
        ffd_optimize(D0, Ks, O, KZ, Min, Best),
        (   Z = Best, optimise(Objs, Vs, O)
        ;   ( Min =:= 1 -> cmp(lt, Best, Z) ; cmp(lt, Z, Best) ),
            optimise([Obj|Objs], Vs, O)
        )
    ).

:- multifile prolog:error_message//1.
prolog:error_message(fastfd_error(stale_variable)) -->
    [ 'fastfd: a constrained variable was copied out of its branch (findall/3, copy_term/2); its constraints are not copied' ].

% ============================================================================ statistics
%!  fastfd_stats(-Stats) is det.
%   Stats = stats(Nodes, Failures, Propagations, Variables, Constraints): search nodes,
%   failures and propagator runs so far; variables and constraints in the store now.
fastfd_stats(S) :- ffd_stats(S).
