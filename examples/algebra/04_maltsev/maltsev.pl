/*  Deciding strong Maltsev conditions: does a finite structure have polymorphisms that
    satisfy given height-1 identities (a minority, majority or Maltsev operation, a Siggers
    term, a weak near-unanimity operation, a chain of Jonsson terms, ...)?

    The problem is the indicator CSP: one variable per entry of each operation, the
    identities identify entries or fix their values, and an operation f of arity n preserves
    a relation R of arity k iff for all rows r1, ..., rn of R the k entries
    f(r1[j], ..., rn[j]) form a tuple of R. The two halves of the work are split:

      GPU (Datalog): the identities as equivalence classes of entries (label propagation:
          the least code of a class names it) with their fixed values - the text file
          04_maltsev.lp - and every constraint scope - one per choice of n rows of R, |R|^n of
          them, deduplicated as a set.
      Prolog (CLP(FD)): one variable per class, tuples_in/2 per scope, and search - with
          library(fastfd) (a C solver, clpfd-compatible) by default, or library(clpfd):
          set_mc_solver(clpfd, [ff]).

    The scope rules depend on the arities, so Prolog writes them (metaprogramming) and adds
    them to 04_maltsev.lp's. The page, maltsev.view, runs 04_maltsev.lp with the scope rules of one
    fixed family (a ternary operation, a binary or ternary relation, D = 2 or 3) and searches
    with rules: click a relation's tuples, choose the identities, see a witness at once.

        ?- has_polymorphism(minority, 3, [[[0,1],[1,2],[2,0]]], W).
        W = [[m, [0,0,0], 0], [m, [1,0,0], 1], ...].

    Start with  pdl-swipl examples/algebra/04_maltsev/maltsev.pl  (or python -m pdl.swi ...).
*/
%! app maltsev.view
:- use_module(library(gpu)).
:- use_module(library(clpfd), []).                       % the search: clpfd or fastfd
:- use_module('../../../fastfd/fastfd', []).
:- op(450, xfx, ..).

%!  mc_solver(?Module, ?LabelingOptions)
%   The CLP(FD) library that searches (set_mc_solver/2 changes it).
:- dynamic mc_solver/2.
mc_solver(fastfd, [dom_wdeg]).
set_mc_solver(M, Opts) :- retractall(mc_solver(_, _)), assertz(mc_solver(M, Opts)).
:- use_module(library(assoc)).
:- use_module(library(lists)).
:- use_module(library(apply)).

% (large structures post hundreds of thousands of table constraints)
:- set_prolog_flag(stack_limit, 8_000_000_000).

%!  condition(?Name, -Symbols, -Identities)
%
%   Symbols: Name/Arity of the operation symbols. Identities: height-1 identities between
%   terms f(Vars) and variables; their variables are universally quantified.

condition(minority, [m/3], [m(X,X,Y) = Y, m(X,Y,X) = Y, m(Y,X,X) = Y]).
condition(majority, [m/3], [m(X,X,Y) = X, m(X,Y,X) = X, m(Y,X,X) = X]).
condition(maltsev,  [p/3], [p(X,X,Y) = Y, p(Y,X,X) = Y]).
condition(siggers,  [s/4], [s(A,R,E,A) = s(R,A,R,E), s(X,X,X,X) = X]).          % (idempotent)
condition(wnu3,     [w/3], [w(X,X,Y) = w(X,Y,X), w(X,Y,X) = w(Y,X,X), w(X,X,X) = X]).
condition(jonsson2, [j0/3, j1/3, j2/3],                  % Jonsson terms, n = 2: congruence distributivity
          [ j0(X,Y,Z) = X, j2(X,Y,Z) = Z,
            j0(X,Y,X) = X, j1(X,Y,X) = X, j2(X,Y,X) = X,
            j0(X,X,Z) = j1(X,X,Z), j1(X,Z,Z) = j2(X,Z,Z) ]).

%!  has_polymorphism(+Condition, +D, +Relations, -Witness) is semidet.
%
%   Relations: a list of relations over {0..D-1}, each a list of tuples (lists). Witness: the
%   operations' tables, as a list of [Symbol, Args, Value]. Fails if there are none.

has_polymorphism(Cond, D, Rels, Witness) :-
    has_polymorphism(Cond, D, Rels, Witness, _).

%!  has_polymorphism(+Condition, +D, +Relations, -Witness, -Stats) is semidet.
%
%   Stats: stats(ClassesOfEntries, DistinctScopes, GpuMs, SearchMs).

has_polymorphism(Cond, D, Rels, Witness, stats(NClasses, NScopes, GpuMs, SearchMs)) :-
    statistics(walltime, [T0, _]),
    condition(Cond, Symbols0, Ids0),
    copy_term(Symbols0-Ids0, Symbols-Ids),
    offsets(Symbols, D, 0, Syms, NCodes),
    program_clauses(Syms, D, Rels, Clauses),
    mc_classes_file(File),
    gpu_program(mc, [File, Clauses]),
    numlist_codes(NCodes, Entries),
    gpu_load(mc, mc_entry/1, Entries),
    identity_facts(Ids, Syms, D, Eqs, Fixes),
    gpu_load(mc, mc_eqv/2, Eqs),
    gpu_load(mc, mc_fix/2, Fixes),
    forall(nth0(I, Rels, R), (relation_pred(I, Rn), gpu_load(mc, Rn/_, R))),
    \+ mc_clash,
    solve(Syms, D, Rels, T0, Witness, NClasses, NScopes, GpuMs, SearchMs).

offsets([], _, Off, [], Off).
offsets([F/N|Fs], D, Off0, [sym(F, N, Off0)|Ss], Off) :-
    Off1 is Off0 + D^N,
    offsets(Fs, D, Off1, Ss, Off).

numlist_codes(N, Es) :- N1 is N - 1, findall([C], between(0, N1, C), Es).

relation_pred(I, Name) :- format(atom(Name), 'mc_r~w', [I]).
scope_pred(I, F, Name) :- format(atom(Name), 'mc_scope_~w_~w', [I, F]).

% ----------------------------------------------------------------------------- the GPU program
% The classes: the text file 04_maltsev.lp, beside this one (mc_link/2, mc_rep/2 - the least code
% of a class -, mc_fixed/2, mc_clash/0, mc_class/1, from mc_entry/1, mc_eqv/2, mc_fix/2).
:- dynamic mc_classes_file/1.
:- prolog_load_context(directory, Dir), directory_file_path(Dir, '04_maltsev.lp', F),
   retractall(mc_classes_file(_)), assertz(mc_classes_file(F)).

% The scopes: a clause list, built as terms (no program text, nothing parsed).
program_clauses(Syms, D, Rels, Clauses) :-
    findall(Rule, ( nth0(I, Rels, [T|_]), length(T, K), member(sym(F, N, Off), Syms),
                    scope_rule(I, F, N, Off, K, D, Rule) ), Clauses).

%   mc_scope_I_F(R1, ..., Rk) :- r(A_1_1..A_1_k), ..., r(A_n_1..A_n_k),
%       Cj is Off + A_1_j + D * A_2_j + D^2 * A_3_j + ..., mc_rep(Cj, Rj)   (j = 1..k)
scope_rule(I, F, N, Off, K, D, (Head :- Body)) :-
    relation_pred(I, RP), scope_pred(I, F, SP),
    length(Rows, N),
    maplist(row_atom(RP, K), Rows, Atoms),                  % Rows: the n rows' argument lists
    length(Rs, K),
    numlist(1, K, Js),
    maplist(column_code(Rows, Off, D), Js, Rs, Codes),
    append(Codes, CodeGoals),
    append(Atoms, CodeGoals, Goals),
    list_conj(Goals, Body),
    Head =.. [SP|Rs].

row_atom(RP, K, Row, Atom) :- length(Row, K), Atom =.. [RP|Row].

column_code(Rows, Off, D, J, R, [C is Sum, mc_rep(C, R)]) :-
    foldl(digit(J, D), Rows, 1-Off, _-Sum).

digit(J, D, Row, P-S0, P1-(S0 + P * A)) :- nth1(J, Row, A), P1 is P * D.

list_conj([G], G) :- !.
list_conj([G|Gs], (G, C)) :- list_conj(Gs, C).

% ----------------------------------------------------------------------------- the identities
entry_code(sym(_, _, Off), D, Args, Code) :-     % Off + A1 + D * A2 + D^2 * A3 + ...
    digits_code(Args, D, 1, 0, C1),
    Code is Off + C1.

digits_code([], _, _, C, C).
digits_code([A|As], D, P, C0, C) :-
    C1 is C0 + A * P, P1 is P * D,
    digits_code(As, D, P1, C1, C).

term_code(T, Syms, D, Code) :-
    T =.. [F|Args], memberchk(sym(F, _, Off), Syms),
    entry_code(sym(F, _, Off), D, Args, Code).

identity_facts(Ids, Syms, D, Eqs, Fixes) :-
    D1 is D - 1,
    findall(E, ( member(L = R, Ids), term_variables(L = R, Vs),
                 args_in(Vs, D1),
                 term_code(L, Syms, D, CL),
                 (   integer(R) -> E = fix(CL, R)
                 ;   term_code(R, Syms, D, CR), E = eqv(CL, CR) ) ), Es),
    findall([A, B], member(eqv(A, B), Es), Eqs0), sort(Eqs0, Eqs),
    findall([A, V], member(fix(A, V), Es), Fixes0), sort(Fixes0, Fixes).

% ----------------------------------------------------------------------------- the search
% (no forall/2 or yall lambdas here: both would undo or copy the CLP(FD) variables)
solve(Syms, D, Rels, T0, Witness, NClasses, NScopes, GpuMs, SearchMs) :-
    findall(R, mc_class(R), Classes),
    length(Classes, NClasses),
    findall(R-_, member(R, Classes), Pairs),
    list_to_assoc(Pairs, Var),
    pairs_values(Pairs, Vars),
    D1 is D - 1,
    mc_solver(M, LOpts),
    M:ins(Vars, 0..D1),
    findall(R-V, mc_fixed(R, V), Fixed),
    fix_values(Fixed, Var),
    findall(Rel-Scopes, ( nth0(I, Rels, Rel), Rel = [T|_], length(T, K),
                          member(sym(F, _, _), Syms), scope_pred(I, F, SP),
                          length(Args, K), G =.. [SP|Args], findall(Args, G, Scopes) ), Groups),
    statistics(walltime, [T1, _]),
    GpuMs is T1 - T0,
    findall(N, (member(_-Sc, Groups), length(Sc, N)), Ns), sum_list(Ns, NScopes),
    post_groups(Groups, Var, M),
    M:labeling(LOpts, Vars),
    statistics(walltime, [T2, _]),
    SearchMs is T2 - T1,
    findall([F, Args, Value],
            ( member(sym(F, N, Off), Syms), length(Args, N), args_in(Args, D1),
              entry_code(sym(F, N, Off), D, Args, Code), mc_rep(Code, R),
              get_assoc(R, Var, Value) ),
            Witness).

fix_values([], _).
fix_values([R-V|Fs], Var) :- get_assoc(R, Var, V), fix_values(Fs, Var).

post_groups([], _, _).
post_groups([Rel-Scopes|Gs], Var, M) :-
    scope_vars(Scopes, Var, XLists),
    M:tuples_in(XLists, Rel),
    post_groups(Gs, Var, M).

scope_vars([], _, []).
scope_vars([S|Ss], Var, [Xs|Xss]) :- classes_vars(S, Var, Xs), scope_vars(Ss, Var, Xss).

classes_vars([], _, []).
classes_vars([C|Cs], Var, [X|Xs]) :- get_assoc(C, Var, X), classes_vars(Cs, Var, Xs).

args_in([], _).
args_in([A|As], D1) :- between(0, D1, A), args_in(As, D1).

%!  has_polymorphism_build(+Condition, +D, +Relations, -Classes, -Scopes, -GpuMs) is det.
%
%   Only the GPU half: the indicator CSP's size and the time to build it.

has_polymorphism_build(Cond, D, Rels, NClasses, NScopes, GpuMs) :-
    statistics(walltime, [T0, _]),
    condition(Cond, Symbols0, Ids0),
    copy_term(Symbols0-Ids0, Symbols-Ids),
    offsets(Symbols, D, 0, Syms, NCodes),
    program_clauses(Syms, D, Rels, Clauses),
    mc_classes_file(File),
    gpu_program(mc, [File, Clauses]),
    numlist_codes(NCodes, Entries),
    gpu_load(mc, mc_entry/1, Entries),
    identity_facts(Ids, Syms, D, Eqs, Fixes),
    gpu_load(mc, mc_eqv/2, Eqs),
    gpu_load(mc, mc_fix/2, Fixes),
    forall(nth0(I, Rels, R), (relation_pred(I, Rn), gpu_load(mc, Rn/_, R))),
    aggregate_all(count, mc_class(_), NClasses),
    aggregate_all(count, ( nth0(I, Rels, [T|_]), length(T, K), member(sym(F, _, _), Syms),
                           scope_pred(I, F, SP), length(As, K), G =.. [SP|As], call(G) ), NScopes),
    statistics(walltime, [T1, _]),
    GpuMs is T1 - T0.
