/*  swipl run.pl clpfd|fastfd [Name...]: Name<TAB>Seconds (or error/fail/timeout) per benchmark. */
:- initialization(main, main).
main :-
    current_prolog_flag(argv, [Lib|Names]),
    load_lib(Lib), load_files(problems, [if(true)]),
    forall(( clause(b(N, G), true), ( Names == [] ; memberchk(N, Names) ) ),
           run_one(N, G)).
load_lib(clpfd) :- use_module(library(clpfd)).
load_lib(fastfd) :-
    source_file(main, F), file_directory_name(F, D),
    atomic_list_concat([D, '/../../fastfd/fastfd'], P), use_module(P).
run_one(N, G) :-
    garbage_collect,
    statistics(cputime, T0),
    catch(call_with_time_limit(10, (G -> R = ok ; R = fail)), E, (E = time_limit_exceeded -> R = timeout ; R = error(E))),
    statistics(cputime, T1),
    T is T1 - T0,
    format("~w\t~3f\t~q~n", [N, T, R]), flush_output.
