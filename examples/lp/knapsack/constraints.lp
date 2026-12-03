% Weighted finite domains: a 0/1 knapsack table (loaded by examples/lp/knapsack/constraints.pl).
% best(I ; W, V): V is the best value of a choice among items 1..I of total weight W. W is
% constrained (after the semicolon, values 0..10), so a stage's whole table is one tuple.
% SWI-Prolog, on your own machine: pdl-swipl examples/lp/knapsack/constraints.pl runs the whole
% program - Prolog loads the items and reads the table, these rules compute what it asks
% (library(gpu)). No page: knapsack.lp's is the same table.
:- domain(fd(11)).              % (as constraints.pl's options say: domain(fd), fd_size(11))
:- dynamic item/3.              % item(I, Weight, Value): given by constraints.pl
:- table best(_, _, max).
best(0 ; W, V) :- W = 0, V = 0.
best(I ; W, V) :- item(I, _, _), I0 is I - 1, best(I0 ; W, V).
best(I ; W, V) :- item(I, WI, VI), I0 is I - 1, best(I0 ; W0, V0),
                  W is W0 + WI, V is V0 + VI.
