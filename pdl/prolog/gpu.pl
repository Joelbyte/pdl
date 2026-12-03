/*  library(gpu) — GPU-evaluated Datalog predicates for SWI-Prolog.

    Load through the launcher, which embeds SWI-Prolog in the Python process that owns the
    GPU engine (the janus-swi package) and puts this directory on the library path:

        pdl-swipl myprog.pl
        python -m pdl.swi myprog.pl         (the same, with the Python pdl is installed in)

    A program is a list of sources: text files in pdl's syntax (the rules, and possibly the
    facts of an instance) and clause lists (Prolog clauses, sent to the engine as structured
    rules, without parsing). Their rules and facts together form one program:

        :- use_module(library(gpu)).

        ?- gpu_program(tc, ['tc.lp', 'graph.lp']).                  % two text files
        ?- gpu_program(tc, ['tc.lp', [edge(a, b), edge(b, c)]]).     % a file and an instance
        ?- gpu_program(tc, [[ (path(X, Y) :- edge(X, Y)),            % a clause list
                              (path(X, Z) :- path(X, Y), edge(Y, Z)) ], 'graph.lp']).
        ?- path(a, X).

    Derived predicates (rule heads) become ordinary Prolog predicates in the module that
    defines the program. More base facts come from gpu_load/2,3 (bulk), gpu_assert/2 and
    gpu_retract/2; changes are applied lazily, at the next call: added facts incrementally
    (semi-naive from the new facts; a stratum that negates a changed predicate is
    recomputed), a retract or clear by re-evaluating from scratch. Each call enumerates the
    snapshot current at call time (logical update view), from a CPU-side index.

    Clause lists: atoms, \+ Atom, comparisons < > =< >= = == \= \== =:= =\=, X is Expr with
    + - * // div mod min/2 max/2, aggregate_all/3 (count, sum, min, max) in bodies,
    disjunction (split into rules); constants: atoms, strings, non-negative numbers;
    compound terms and lists (ground values). Constrained arguments follow ';' as in text
    files - word([C|W] ; N), or n((;), X) with no ground argument - and constraints on them
    use clpfd's operators: N #= M + 1, N #=< 3 (#= #\= #< #> #=< #>=).
    Aggregated heads: an argument min(V), max(V) or sum(V) (keep the least / greatest value
    per group, or add over all derivations), or equivalently a table directive in the list,
    (:- table dist(_, _, min)). Text files may use all of pdl's language (constrained and
    weighted atoms, sets, directives such as #domain and #show).
*/
:- module(gpu,
          [ gpu_program/2,          % +Name, +Sources
            gpu_program/3,          % +Name, +Source, +Options
            gpu_consult/2,          % +Name, +File              (a program file, native syntax)
            gpu_consult/3,          % +Name, +File, +Options
            gpu_batch/1,            % :Goal                     (GPU calls of all branches batched)
            gpu_batch_stats/1,      % -Dict
            gpu_load/2,             % +Name, +Pred/Arity        (bulk, from the Prolog database)
            gpu_load/3,             % +Name, +Pred/Arity, +Tuples (list of lists)
            gpu_assert/2,           % +Name, +Fact
            gpu_retract/2,          % +Name, +Fact
            gpu_clear/2,            % +Name, +Pred/Arity
            gpu_count/3,            % +Name, +Goal, -Count      (count without enumerating)
            gpu_evaluate/1,         % +Name                     (force evaluation now)
            gpu_stats/2,            % +Name, -Dict
            gpu_datalog/2,          % +Rules, -Text             (translation, for inspection)
            gpu_rules/2             % +Clauses, -Rules          (the structured form sent to the engine)
          ]).
:- use_module(library(janus)).
:- use_module(library(lists)).
:- use_module(library(apply)).
:- use_module(library(clpfd)).

:- meta_predicate gpu_program(:, +), gpu_program(:, +, +), gpu_consult(:, +), gpu_consult(:, +, +),
                  gpu_batch(0).

%!  gpu_program(+Name, +Sources) is det.
%!  gpu_program(+Name, +Sources, +Options) is det.
%
%   Define (or redefine) program Name from a list of sources, in order:
%
%     File                   a text file in pdl's syntax (an atom or string; extensions
%                            .lp, .pdl, .dl may be left out; relative to the loading file)
%     [Clause, ...]          a list of Prolog clauses (see gpu_rules/2), facts included
%     text(Text)             pdl's syntax, inline
%
%   For compatibility, Sources may also be one clause list, text(Text) or file(File).
%   Options:
%
%     device(Dev)            mps | cpu | cuda
%     domain(D)              dbm | oct | fd     (constrained predicates; default: #domain, dbm)
%     fd_size(N), fd_limit(N)
%     clp_bound(K)           widening constant of dbm / oct constraints: bounds beyond K are
%                            extrapolated (default: the largest constant of the program, the
%                            data and the calls' constraints)
%     const(Name = Value)    as #const, overriding the files
%     max_iterations(N)      fixpoint iterations per stratum before giving up (default
%                            10,000 for programs with terms or counts): bottom-up evaluation
%                            needs one iteration per step of the longest derivation, e.g.
%                            the length of the longest list built
%     demand(true)           answer derived predicates on demand (magic sets): a call
%                            computes only what its bound arguments need - and, for a
%                            constrained predicate, what its constraint allows (the bounds of
%                            the clpfd domains of its constrained arguments)
%
%   Each derived predicate P/N becomes a Prolog predicate in the calling module. Plain and
%   weighted predicates enumerate their (ground) answers; a weighted atom's value is its last
%   argument. Constrained predicates over difference bounds, octagons and finite domains give
%   their ground arguments and post their constraint on the constrained ones with
%   library(clpfd): scalar_product/4 per bound, tuples_in/2 for finite domains.

gpu_program(Spec, Sources) :-
    gpu_program(Spec, Sources, []).
gpu_program(Module:Name, Sources0, Options) :-
    must_be(nonvar, Sources0),
    source_list(Sources0, Sources),
    maplist(source_spec(Module), Sources, Specs),
    option_device(Options, Dev),
    engine_options(Options, Opts),
    py_call('pdl.swi':define_sources(Name, Specs, Dev, Opts), Preds),
    forall(member([P, N, Kind, M], Preds), define_wrapper(Module, Name, P, N, Kind, M)).

% the old forms: one clause list, text(T), file(F)
source_list(text(T), [text(T)]) :- !.
source_list(file(F), [F]) :- !.
source_list(L, [L]) :- clause_list(L), !.
source_list(L, L) :- must_be(list, L).

clause_list([C|_]) :- compound(C), \+ is_list(C), \+ C = text(_), \+ C = file(_).

source_spec(_, text(T0), [text, T]) :- !, text_to_string(T0, T).
source_spec(M, file(F), Spec) :- !, source_spec(M, F, Spec).
source_spec(_, L, [rules, Rules]) :- is_list(L), !, gpu_rules(L, Rules).
source_spec(M, F, [file, Abs]) :-
    (   atom(F) ; string(F) ), !,
    Opts = [access(read), extensions(['', lp, pdl, dl])],
    (   module_directory(M, Dir),
        absolute_file_name(F, Abs, [relative_to(Dir), file_errors(fail)|Opts])
    ->  true
    ;   absolute_file_name(F, Abs, Opts)
    ).
source_spec(_, S, _) :- domain_error(gpu_source, S).

% relative file names: from the file being loaded, else the file defining the module
module_directory(_, Dir) :- prolog_load_context(directory, Dir), !.
module_directory(M, Dir) :- module_property(M, file(F)), !, file_directory_name(F, Dir).
module_directory(M, Dir) :-
    predicate_property(M:H, file(F)), \+ predicate_property(M:H, imported_from(_)), !,
    file_directory_name(F, Dir).

%!  gpu_consult(+Name, +File) is det.
%!  gpu_consult(+Name, +File, +Options) is det.
%
%   gpu_program(Name, file(File), Options): a program file in pdl's syntax (as for the
%   command line, python -m pdl File).

gpu_consult(Spec, File) :-
    gpu_consult(Spec, File, []).
gpu_consult(Spec, File, Options) :-
    gpu_program(Spec, [File], Options).

option_device(Options, Dev) :- memberchk(device(Dev), Options), !.
option_device(_, @(none)).

engine_options(Options, Opts) :-
    findall(O, (member(X, Options), engine_option(X, O)), Opts).
engine_option(domain(D), [domain, D]).
engine_option(fd_size(N), [fd_size, N]).
engine_option(fd_limit(N), [fd_limit, N]).
engine_option(clp_bound(K), [clp_bound, K]).
engine_option(max_iterations(N), [max_iterations, N]).
engine_option(const(K = V), [const, K, V]).
engine_option(demand(B), [demand, B]).

%   define_wrapper(+Module, +Name, +P, +N, +Kind, +M): (re)define Module:P/N as a call of
%   program Name's predicate P (Kind and M, the number of ground arguments, from define/4)
define_wrapper(Module, Name, P, N, Kind, M) :-
    atom_string(PA, P),                       % the engine's name: Name, or Name/N if overloaded
    (   sub_atom(PA, Before, _, _, '/') -> sub_atom(PA, 0, Before, _, PN) ; PN = PA ),
    functor(Head, PN, N),
    Head =.. [_|Args],
    dynamic(Module:PN/N),
    retractall(Module:Head),
    wrapper_body(Kind, Name, PA, M, Args, Body),
    assertz((Module:Head :- Body)).

wrapper_body(prop, Name, PA, _, [], gpu:gpu_prop(Name, PA)) :- !.
wrapper_body(demand, Name, PA, _, Args, gpu:gpu_dcall(Name, PA, Args)) :- !.
wrapper_body(Kind, Name, PA, M, Args, gpu:gpu_ccall(Kind, Name, PA, G, Xs)) :-
    memberchk(Kind, [fd, dbm, oct]), !,
    length(G, M), append(G, Xs, Args).
wrapper_body(_, Name, PA, _, Args, gpu:gpu_call(Name, PA, Args)).   % plain, weighted

%!  gpu_call(+Name, +Pred, ?Args) is nondet.
%
%   Enumerate the tuples of Pred matching Args. Bound atomic arguments select through a
%   CPU-side index; a compound argument can never match a Datalog constant.

gpu_call(Name, Pred, Args) :-
    maplist(pattern_arg, Args, Pattern),
    py_call('pdl.swi':query(Name, Pred, Pattern), It, [py_object(true)]),
    py_iter(It, Row0, [py_string_as(atom)]),
    maplist(dec, Row0, Args).

% a bound argument selects through the index; a partly bound compound term is matched after
pattern_arg(A, @(none)) :- var(A), !.
pattern_arg(A, A) :- atomic(A), !.
pattern_arg(A, E) :- ground(A), !, enc(A, E).
pattern_arg(_, @(none)).

%   Compound terms between Prolog and the engine: a list as a list, another compound term
%   as Functor-Args (pdl.swi converts both to and from the engine's terms).
enc(X, X) :- atomic(X), !.
enc(L, E) :- is_list(L), !, maplist(enc, L, E).
enc(T, F-Es) :- compound(T), !, compound_name_arguments(T, F, As), maplist(enc, As, Es).
enc(X, _) :- instantiation_error(X).

dec(X, Y) :- atomic(X), !, Y = X.
dec(L, T) :- is_list(L), !, maplist(dec, L, T).
dec(F-Es, T) :- atom(F), is_list(Es), !, maplist(dec, Es, As), compound_name_arguments(T, F, As).
dec(X, X).

enc_args(Args, Es) :- maplist(enc, Args, Es).

%!  gpu_ccall(+Kind, +Name, +Pred, ?Ground, ?Xs) is nondet.
%
%   A constrained predicate: per stored tuple, unify the ground arguments and constrain the
%   others (clpfd). Integer arguments are checked by the constraint; free ones stay variables
%   with the constraint attached. The call's constraint - the bounds of the clpfd domains of
%   Xs, a box: a sound abstraction of the store - goes with the call: only tuples consistent
%   with it are answered, and in demand mode it is pushed into the recursion (constraint
%   magic), so  N #=< 3, word(W, N)  is finite where word(W, N) alone is not.

gpu_ccall(Kind, Name, Pred, G, Xs) :-
    maplist(pattern_arg, G, P0),
    length(Xs, K), length(Free, K), maplist(=(@(none)), Free),
    append(P0, Free, Pattern),
    call_box(Xs, Box),
    py_call('pdl.swi':query(Name, Pred, Pattern, Box), It, [py_object(true)]),
    py_iter(It, [G0, C], [py_string_as(atom)]),
    maplist(dec, G0, G),
    post(Kind, C, Xs).

%   call_box(+Xs, -Bounds): [Coeffs, C] per finite bound of each X (Coeffs·Xs =< C)
call_box(Xs, Bounds) :-
    length(Xs, K),
    findall([Cs, C], ( nth1(I, Xs, X), box_bound(X, S, C0), unit(K, I, S, Cs), C = C0 ), Bounds).

box_bound(X, 1, Hi) :- fd_sup(X, Hi), integer(Hi).
box_bound(X, -1, NLo) :- fd_inf(X, Lo), integer(Lo), NLo is -Lo.

unit(K, I, S, Cs) :- length(Cs, K), foldl(unit_(I, S), Cs, 1, _).
unit_(I, S, C, J, J1) :- ( J =:= I -> C = S ; C = 0 ), J1 is J + 1.

post(fd, Tuples, Xs) :- !, tuples_in([Xs], Tuples).
post(_, Bounds, Xs) :- maplist(post_bound(Xs), Bounds).

post_bound(Xs, [Cs, C]) :- scalar_product(Cs, Xs, #=<, C).

% a propositional atom (no arguments): true or false
gpu_prop(Name, P) :-
    py_call('pdl.swi':prop(Name, P), @(true)).

%!  gpu_count(+Name, +Goal, -Count) is det.
%
%   Number of tuples matching Goal (a call to a derived predicate) without enumerating them.

gpu_count(Name, Goal, Count) :-
    strip_module(Goal, _, G),
    G =.. [P|Args],
    (   maplist(pattern_arg, Args, Pattern)
    ->  py_call('pdl.swi':count(Name, P, Pattern), Count)
    ;   Count = 0
    ).

%!  gpu_load(+Name, +Pred/Arity) is det.
%!  gpu_load(+Name, +Pred/Arity, +Tuples) is det.
%
%   Bulk-load base facts: all current solutions of Pred/Arity in the Prolog database, or an
%   explicit list of argument lists.

gpu_load(Name, Spec) :-
    strip_module(Spec, M, P/N),
    functor(G, P, N),
    G =.. [_|Args],
    findall(Args, M:G, Tuples),
    gpu_load(Name, P/N, Tuples).
gpu_load(Name, P/_, Tuples) :-
    (   ground_atomic_rows(Tuples) -> Rows = Tuples
    ;   maplist(enc_args, Tuples, Rows)
    ),
    py_call('pdl.swi':load(Name, P, Rows), _).

ground_atomic_rows(Rows) :- \+ ( member(R, Rows), member(X, R), \+ atomic(X) ).

%!  gpu_assert(+Name, +Fact) is det.
%!  gpu_retract(+Name, +Fact) is det.
%!  gpu_clear(+Name, +Pred/Arity) is det.
%
%   Add one base fact, remove one, or remove all facts of Pred loaded or asserted from
%   Prolog (whatever the arity). Added facts are applied incrementally at the next call; a
%   retract or clear re-evaluates the program from scratch.

gpu_assert(Name, Fact) :-
    strip_module(Fact, _, F),
    F =.. [P|Args],
    enc_args(Args, Es),
    py_call('pdl.swi':assert_fact(Name, P, Es), _).

gpu_retract(Name, Fact) :-
    strip_module(Fact, _, F),
    F =.. [P|Args],
    enc_args(Args, Es),
    py_call('pdl.swi':retract_fact(Name, P, Es), _).

gpu_clear(Name, P/_) :-
    py_call('pdl.swi':clear(Name, P), _).

%!  gpu_evaluate(+Name) is det.
%
%   Evaluate the program now (with the changes made since the last evaluation), rather
%   than at the next call.

gpu_evaluate(Name) :-
    py_call('pdl.swi':evaluate(Name), _).

%!  gpu_stats(+Name, -Dict) is det.
%
%   The last evaluation: mode (full | incremental | ...), load and run time, strata,
%   iterations, relation sizes, the counts of evaluations and updates and, in demand mode,
%   those of the magic-set engines (demand).

gpu_stats(Name, Stats) :-
    py_call('pdl.swi':stats(Name), Stats).

%!  gpu_datalog(+Clauses, -Text) is det.
%
%   The program of a clause list in the engine's syntax, for inspection (the engine itself
%   gets the structured form of gpu_rules/2).

gpu_datalog(Clauses, Text) :-
    gpu_rules(Clauses, Rules),
    py_call('pdl.swi':rules_text(Rules), Text).

%!  gpu_rules(+Clauses, -Rules) is det.
%
%   The structured form of a list of Prolog clauses (with table directives) that the engine
%   builds its syntax tree from (see pdl/structured.py):
%
%     rule     [Head, Body]               atom     [a, Pred, Args]
%     literal  atom | [neg, Atom] | [cmp, Op, T1, T2]
%     term     [v, Name] | [c, Constant] | [e, Op, [T1, T2]] | [agg, Op, Name] (head)
%              | [bagg, Op, Term, Literals] (body aggregate)

gpu_rules(Clauses, Rules) :-
    normalize_clauses(Clauses, Modes, Plain),
    findall(R, ( member(C, Plain), clause_rules(C, Modes, Rs), member(R, Rs) ), Rules).

%   the table modes (from (:- table Spec) items and min/max/sum head arguments) and the
%   clauses with plain heads
normalize_clauses(Clauses, Modes, Plain) :-
    must_be(list, Clauses),
    findall(M, ( member(C, Clauses), nonvar(C), C = (:- table Spec), table_spec(Spec, M) ), Modes0),
    findall(C, ( member(C, Clauses), \+ ( nonvar(C), C = (:- _) ) ), Clauses1),
    maplist(head_modes, Clauses1, Plain, HeadModes),
    append(Modes0, HeadModes, Modes1),
    exclude(==(none), Modes1, Modes2),
    sort(Modes2, Modes).

table_spec((A, B), M) :- !, ( table_spec(A, M) ; table_spec(B, M) ).
table_spec(_:S, M) :- !, table_spec(S, M).
table_spec(S, M) :- compound(S), \+ S = _/_, S =.. [P|As], maplist(mode_arg, As, Ms), M =.. [P|Ms].
table_spec(P/N, M) :- length(Ms, N), maplist(=('_'), Ms), M =.. [P|Ms].   % (no modes)

head_modes(C, Plain, Mode) :-
    ( C = (H :- B) -> true ; H = C, B = true ),
    (   compound(H), H =.. [P|Args], nth1(I, Args, A), compound(A), A =.. [Op, V],
        memberchk(Op, [min, max, sum]), \+ arith_term(A)
    ->  length(Args, N), length(Ms, N), nth1(I, Ms, Op), maplist(default_mode, Ms),
        Mode =.. [P|Ms],
        nth1(I, Args, _, Rest), nth1(I, Args1, V, Rest), H1 =.. [P|Args1],
        ( B == true -> Plain = H1 ; Plain = (H1 :- B) )
    ;   Plain = C, Mode = none
    ).

default_mode(M) :- ( var(M) -> M = '_' ; true ).
mode_arg(A, M) :- ( var(A) -> M = '_' ; M = A ).
arith_term(min(_, _)).
arith_term(max(_, _)).

%   a clause -> rules (a disjunctive body gives one rule per disjunct). Variables are
%   numbered: '$VAR'(K) becomes the engine variable VK; End is the first unused number.
clause_rules(C0, Modes, Rules) :-
    copy_term(C0, C),
    ( C = (H :- B) -> true ; H = C, B = true ),
    numbervars(C, 0, End, [singletons(true)]),      % (singletons: '$VAR'('_'), anonymous)
    findall(Rule, ( body_disjunct(B, Lits), head_rule(H, Lits, Modes, End, Rule) ), Rules).

body_disjunct((A ; B), L) :- !, ( body_disjunct(A, L) ; body_disjunct(B, L) ).
body_disjunct((A , B), L) :- !, body_disjunct(A, LA), body_disjunct(B, LB), append(LA, LB, L).
body_disjunct(true, []) :- !.
body_disjunct((_ -> _), _) :- !, domain_error(gpu_literal, if_then_else).
body_disjunct(G, [G]).

head_rule(H, Lits, Modes, End, [HeadS, BodyS]) :-
    H =.. [P|Args0],
    ( split_args(Args0, Args, M) -> Split = [M] ; Args = Args0, Split = [] ),
    length(Args, N), functor(T, P, N),
    (   memberchk(T, Modes), T =.. [_|Ms], nth1(I, Ms, Op), atom(Op), memberchk(Op, [min, max, sum])
    ->  nth1(I, Args, A),
        (   A = '$VAR'(K), integer(K), \+ ( nth1(J, Args, B), J \== I, occurs_in(A, B) )
        ->  var_name(K, VN), Extra = []
        ;   var_name(End, VN), Extra = [[cmp, =, [v, VN], AT]], term_s(A, AT)
        ),
        maplist(head_arg, Args, ArgsS0),
        nth1(I, ArgsS0, _, Rest), nth1(I, ArgsS, [agg, Op, VN], Rest)
    ;   maplist(head_arg, Args, ArgsS), Extra = []
    ),
    HeadS = [a, P, ArgsS|Split],
    maplist(lit_s, Lits, BodyS0),
    append(BodyS0, Extra, BodyS).

occurs_in(V, T) :- V == T, !.
occurs_in(V, T) :- compound(T), T \= '$VAR'(_), arg(_, T, A), occurs_in(V, A), !.

head_arg(A, S) :- term_s(A, S).

var_name(K, N) :- format(atom(N), 'V~w', [K]).

lit_s(\+ A, [neg, AS]) :- !, atom_s(A, AS).
lit_s(aggregate_all(Spec, Goal, Res), [cmp, =, RS, [bagg, Op, ES, GS]]) :-
    agg_spec(Spec, Op, E), !,
    term_s(Res, RS), term_s(arith, E, ES),
    body_disjunct(Goal, Ls), maplist(lit_s, Ls, GS).
lit_s(C, [cmp, DOp, AS, BS]) :-
    compound(C), C =.. [Op, A, B], cmp_op(Op, DOp), !,
    side_mode(Op, left, ML), side_mode(Op, right, MR),
    term_s(ML, A, AS), term_s(MR, B, BS).
lit_s(A, AS) :- atom_s(A, AS).

%   arithmetic where Prolog evaluates it (is/2, arithmetic comparison); elsewhere + - * ...
%   build terms, as in Prolog (p(a-b) holds a term; X = f(Y) builds or takes apart one)
side_mode(is, left, term) :- !.
side_mode(Op, _, arith) :- memberchk(Op, [is, =:=, =\=, <, >, =<, >=, #=, #\=, #<, #>, #=<, #>=]), !.
side_mode(_, _, term).

atom_s(A, AS) :-
    callable(A), A \= '$VAR'(_), !,
    A =.. [P|Args0],
    (   split_args(Args0, Args, M)
    ->  maplist(term_s, Args, ArgsS), AS = [a, P, ArgsS, M]
    ;   maplist(term_s, Args0, ArgsS), AS = [a, P, ArgsS]
    ).
atom_s(A, _) :- domain_error(gpu_literal, A).

%   constrained arguments follow ';', as in pdl's syntax: p(X, Y ; Z) (Prolog reads the
%   argument Y ; Z) or, with no ground argument, p((;), Z)
split_args(Args0, Args, M) :-
    append(Before, [S|After], Args0), split_arg(S, Mid), !,
    append([Before, Mid, After], Args),
    length(Before, B),
    ( Mid == [] -> M = B ; M is B + 1 ).

split_arg(S, []) :- S == (;).
split_arg(S, [L, R]) :- compound(S), S = (L ; R).

cmp_op(<, <).    cmp_op(>, >).    cmp_op(=<, '<=').   cmp_op(>=, '>=').
cmp_op(==, =).   cmp_op(=, =).    cmp_op(=:=, =).   cmp_op(is, =).
cmp_op(\==, '!='). cmp_op(\=, '!=').  cmp_op(=\=, '!=').
cmp_op(#=, =).   cmp_op(#\=, '!=').  cmp_op(#<, <).   cmp_op(#>, >).   % (constraints)
cmp_op(#=<, '<='). cmp_op(#>=, '>=').

agg_spec(count, sum, 1).
agg_spec(sum(E), sum, E).
agg_spec(max(E), max, E).
agg_spec(min(E), min, E).

term_s(X, S) :- term_s(term, X, S).

term_s(_, '$VAR'('_'), [v, N]) :- !, gensym('_#a', N).   % anonymous (existential in negation)
term_s(_, '$VAR'(K), [v, N]) :- !, var_name(K, N).
term_s(_, X, [c, X]) :- number(X), !.
term_s(_, X, [c, X]) :- atom(X), !.
term_s(_, X, [c, X]) :- string(X), !.
term_s(_, [], [nil]) :- !.
term_s(arith, E, [e, DOp, [AS, BS]]) :-
    compound(E), E =.. [Op, A, B], arith(Op, DOp), !,
    term_s(arith, A, AS), term_s(arith, B, BS).
term_s(arith, X, _) :- !, domain_error(arithmetic_expression, X).
term_s(term, T, [f, F, ArgsS]) :-
    compound(T), !,
    compound_name_arguments(T, F, Args),
    maplist(term_s(term), Args, ArgsS).
term_s(_, X, _) :- domain_error(datalog_term, X).

arith(+, +). arith(-, -). arith(*, *). arith(//, div). arith(div, div). arith(mod, mod).
arith(min, min). arith(max, max).

%!  gpu_dcall(+Name, +Pred, ?Args) is nondet.
%
%   A derived predicate of a program in demand mode. Alone, a call is one demand round on
%   the GPU (its bindings become a magic seed; the engine for this call pattern is updated
%   incrementally). Inside gpu_batch/1 the call suspends instead, and is answered together
%   with the calls of all other branches.

gpu_dcall(Name, Pred, Args) :-
    maplist(pattern_arg, Args, Pattern),
    (   b_getval_default(Depth), Depth > 0
    ->  shift(gpu_req(Name, Pred, Pattern, Answers))
    ;   py_call('pdl.swi':demand_many([[Name, Pred, Pattern]]), [Answers], [py_string_as(atom)])
    ),
    member(Row, Answers),
    maplist(dec, Row, Args).

%!  gpu_batch(:Goal) is nondet.
%
%   All solutions of Goal, as findall/3 followed by member/2, but with the GPU calls of all
%   of Goal's branches batched. Goal runs depth-first until each branch either succeeds,
%   fails, or calls a demand-mode GPU predicate. There the branch suspends: its delimited
%   continuation is kept (reset/3, shift/1). Then all pending calls go to the GPU as one
%   round (one engine update per program, predicate and call pattern), every continuation
%   resumes with its answers, and so on until no branch is waiting. The solutions are those
%   of Goal (as a multiset); only their order differs. For pure Goals.

gpu_batch(Goal) :-
    term_variables(Goal, Vs),
    batch_rounds([Vs-Goal], [], Sols),
    member(Vs, Sols).

batch_rounds([], Sols, Sols) :- !.
batch_rounds(Tasks, Sols0, Sols) :-
    findall(R, (member(T-G, Tasks), batch_step(T, G, R)), Rs),
    findall(T, member(sol(T), Rs), New),
    append(Sols0, New, Sols1),
    findall(w(N, P, Pat, Ans, T, K), member(wait(N, P, Pat, Ans, T, K), Rs), Waits),
    (   Waits == []
    ->  Sols = Sols1
    ;   findall([N, P, Pat], member(w(N, P, Pat, _, _, _), Waits), Reqs),
        py_call('pdl.swi':demand_many(Reqs), Answers, [py_string_as(atom)]),
        bind_answers(Waits, Answers, Tasks1),
        batch_rounds(Tasks1, Sols1, Sols)
    ).

batch_step(T, G, R) :-
    b_getval_default(Depth0),
    Depth is Depth0 + 1,
    b_setval('$gpu_batching', Depth),
    reset(G, gpu_req(N, P, Pat, Ans), Cont),
    b_setval('$gpu_batching', Depth0),
    (   Cont == 0
    ->  R = sol(T)
    ;   R = wait(N, P, Pat, Ans, T, Cont)
    ).

% the nesting depth of gpu_batch/1 (0: not inside one)
b_getval_default(D) :-
    (   nb_current('$gpu_batching', D0), integer(D0) -> D = D0 ; D = 0 ).

bind_answers([], [], []).
bind_answers([w(_, _, _, Ans, T, K)|Ws], [Ans|As], [T-K|Ts]) :-   % (K is callable)
    bind_answers(Ws, As, Ts).

%!  gpu_batch_stats(-Dict) is det.
%
%   rounds: GPU rounds made by gpu_batch/1 (and single demand calls); requests: calls answered.

gpu_batch_stats(Stats) :-
    py_call('pdl.swi':batch_stats(), Stats).
