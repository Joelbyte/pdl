% Strong Maltsev conditions, the fixed half of the GPU program (examples/algebra/04_maltsev/maltsev.pl):
% the identities as equivalence classes of operation entries, by label propagation - the
% least code of a class names it - with the values the identities fix. An entry is a code,
% Off + A1 + D * A2 + D^2 * A3 + ... for f(A1, A2, A3, ...); mc_eqv(A, B): the identities make
% entries A and B equal; mc_fix(A, V): they make entry A equal to V. maltsev.pl adds the rules
% that depend on the arities (one scope rule per relation and symbol) and searches in Prolog;
% the page, maltsev.view, adds them for ternary operations and a binary or ternary relation.
% SWI-Prolog, on your own machine: pdl-swipl examples/algebra/04_maltsev/maltsev.pl runs the
% whole program - Prolog searches with CLP(FD) or fastfd, these rules compute what it asks
% (library(gpu)). The page, here and in a browser, runs only these rules and needs no Prolog.
%! app maltsev.view
:- dynamic mc_entry/1, mc_eqv/2, mc_fix/2.   % (given by maltsev.pl, or by the page)
:- table mc_rep(_, min).
mc_link(A, B) :- mc_eqv(A, B).
mc_link(B, A) :- mc_eqv(A, B).
mc_rep(C, C) :- mc_entry(C).                        % the least code of a class
mc_rep(C, R) :- mc_link(C, B), mc_rep(B, R).
mc_fixed(R, V) :- mc_fix(C, V), mc_rep(C, R).
mc_clash :- mc_fixed(R, V), mc_fixed(R, W), V \== W.
mc_class(R) :- mc_rep(_, R).
