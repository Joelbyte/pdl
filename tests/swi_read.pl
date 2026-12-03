% Can SWI-Prolog read a pdl file? (Goal G1 of the Prolog compatibility plan.)
%
%   swipl tests/swi_read.pl FILE
%
% Reads every clause with read_term/2, as consulting would: op/3 directives,
% use_module(library(clpfd)) (its operators) and set_prolog_flag(double_quotes, _) take
% effect for the clauses after them; other directives are only read. Prints
% "ok FILE" or "BAD FILE: message" and exits with 0 or 1.

:- initialization(main, main).

main :-
    current_prolog_flag(argv, [File]),
    (   catch(read_file(File), E, (message_to_codes(E, Text), format("BAD ~w: ~s~n", [File, Text]), halt(1)))
    ->  format("ok ~w~n", [File])
    ;   format("BAD ~w~n", [File]), halt(1)
    ).

message_to_codes(error(syntax_error(What), stream(_, Line, _, _)), Codes) :- !,
    format(codes(Codes), "line ~w: syntax error: ~w", [Line, What]).
message_to_codes(E, Codes) :-
    format(codes(Codes), "~q", [E]).

read_file(File) :-
    setup_call_cleanup(open(File, read, S), read_all(S), close(S)).

read_all(S) :-
    read_term(S, T, [syntax_errors(error)]),
    (   T == end_of_file
    ->  true
    ;   directive(T),
        read_all(S)
    ).

directive((:- op(P, Type, Names))) :- !, op(P, Type, Names).
directive((:- use_module(library(clpfd)))) :- !, use_module(library(clpfd)).
directive((:- set_prolog_flag(double_quotes, V))) :- !, set_prolog_flag(double_quotes, V).
directive(_).
