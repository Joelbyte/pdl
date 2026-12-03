% 14 - Constraints: octagons
%
% :- domain(oct): bounds +-X +- Y =< c. One stored tuple stands for all pairs with
% X + Y = 10, which difference bounds cannot express (try set_prolog_flag(domain, dbm)).
%! app 14_octagons.view

% @manual octagon model   (the manual prints these lines, and their model)
:- domain(oct).

split(X, Y) :- {10 =:= X + Y, X >= 0, Y >= 0}.
% move one unit from Y to X while Y >= 4: X + Y = 10 is kept
moved(X, Y) :- split(X0, Y0), {Y0 >= 4, X =:= X0 + 1, Y =:= Y0 - 1}.
% what is X when Y >= 7 after the move?
small(X) :- moved(X, Y), {Y >= 7}.
% @end

% ?- split(X, Y).
%    {0<=Y<=10, 0<=X<=10, X+Y=10}.

% ?- moved(X, Y).
%    {3<=Y<=9, 1<=X<=7, X+Y=10}.

% ?- small(X).
%    {1<=X<=3}.

% a loop invariant: a counter pair (i, j) starts at (0, 10) and steps (+1, -1) while
% i < j; the octagon i + j = 10 is found by the fixpoint (with widening)
loop(I, J) :- {I =:= 0, J =:= 10}.
loop(I, J) :- loop(I0, J0), {I0 < J0, I =:= I0 + 1, J =:= J0 - 1}.
stop(I, J) :- loop(I, J), {I >= J}.

% ?- stop(I, J).
%    {J=5, I=5, I+J>=10}.
