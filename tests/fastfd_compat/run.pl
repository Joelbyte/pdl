/*  swipl run.pl clpfd|fastfd [Name...]: runs the tests of programs.pl under the library;
    one line per test: Name<TAB>Millis<TAB>Result (printed with ~q, variables numbered). */
:- initialization(main, main).

main :-
    current_prolog_flag(argv, [Lib|Names]),
    load_lib(Lib),
    load_files(programs, [if(true)]),
    forall(( clause(t(N, M, T, G), true), ( Names == [] ; memberchk(N, Names) ) ),
           run_one(N, M, T, G)).

load_lib(clpfd) :- use_module(library(clpfd)).
load_lib(fastfd) :-
    source_file(main, F), file_directory_name(F, D),
    atomic_list_concat([D, '/../../fastfd/fastfd'], P),
    use_module(P).

run_one(N, M, T, G) :-
    statistics(cputime, T0),
    catch(( findall(T, G, L0), R0 = ok(L0) ), E, ( E = error(F, _) -> R0 = error(F) ; R0 = error(E) )),
    statistics(cputime, T1),
    Ms is round((T1 - T0) * 1000),
    copy_term(R0, R, _),
    numbervars(R, 0, _),
    format("~w\t~w\t~w\t~q~n", [N, M, Ms, R]),
    flush_output.
