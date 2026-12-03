% 05 - Arithmetic
%
% is evaluates, as in Prolog: + - * // div mod min(A, B) max(A, B) on 62-bit signed
% integers (a result out of range makes the rule fail for that row). It is also solved for
% one unknown under + and -: with N bound, N1 is N - 1 binds N1, and with N1 bound it binds N.
% Recursion that computes new numbers must be bounded (here by a comparison), or the
% fixpoint never comes (max_iterations stops it).

% Pictures for pdl web (python -m pdl.web; see pdl/web/views.py):
%! view chart fib x=1 y=2
%! view chart collatz x=2 y=1
%! view table pair euclid gcd
%! app 05_arithmetic.view

% Fibonacci numbers up to the 30th
fib(0, 0).
fib(1, 1).
fib(N, F) :- fib(N1, F1), fib(N2, F2), N1 is N2 + 1, N is N1 + 1, F is F1 + F2.

% ?- X =< 30, fib(30, F).
%    ERROR: near line 1: unsafe variable(s) ['X'] in rule query(X, F) :- X =< 30, fib(30, F).

% the Collatz sequence of 27: steps until it reaches 1, and how high it climbs
collatz(27, 0).
collatz(M, S1) :- collatz(N, S), N > 1, 0 is N mod 2, M is N div 2, S1 is S + 1.
collatz(M, S1) :- collatz(N, S), N > 1, 1 is N mod 2, M is 3 * N + 1, S1 is S + 1.
steps(S) :- collatz(1, S).
peak(P) :- collatz(P, _), \+ above(P).
above(P) :- collatz(P, _), collatz(Q, _), Q > P.

% ?- steps(S).
%    S = 111.

% ?- peak(P).
%    P = 9232.

% greatest common divisors by Euclid's algorithm, for some pairs
pair(1071, 462). pair(270, 192). pair(17, 5).
euclid(A, B, A, B) :- pair(A, B).
euclid(A, B, Y, R) :- euclid(A, B, X, Y), Y > 0, R is X mod Y.
gcd(A, B, G) :- euclid(A, B, G, 0).

% ?- gcd(A, B, G).
%    A = 17, B = 5, G = 1 ;
%    A = 270, B = 192, G = 6 ;
%    A = 1071, B = 462, G = 21.

% min and max of two values
% ?- pair(A, B), M is min(A, B) + max(A, B) mod 7.
%    A = 17, B = 5, M = 8 ;
%    A = 270, B = 192, M = 196 ;
%    A = 1071, B = 462, M = 462.
