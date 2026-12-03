% Read mapping by local alignment (Smith-Waterman), batched: does each short DNA read occur,
% with a few errors, in its stretch of the genome? Sequencing pipelines align millions of
% reads on GPUs (CUDASW++, AnySeq/GPU), sweeping each scoring matrix by anti-diagonals.
% Here: the recurrence as five rules in the (max, +) semiring, all pairs at once.
%
%   H(i, j) = max(0, H(i-1, j-1) + 2 if the bases match, H(i-1, j-1) - 1 if not,
%                    H(i-1, j) - 2, H(i, j-1) - 2)                  (linear gaps)
%
% Every cell is derived, zeros included (max(H, k) - k: a natural-number H - k, floored at
% 0), starting from the matrix borders: a cell first appears when its inputs have their
% final values, so it is seldom revised (a formulation that starts every match at 2 revises
% cells each time a longer run of matches reaches them: 5x slower). The instance is made
% procedurally (a quadratic hash for random bases): pairs(P) pairs of a 100-base read and a 120-base
% window; in the even pairs the read was copied from the window (at an offset, with 10% of
% its bases changed), in the odd ones it is random.

% Pictures for pdl web (python -m pdl.web examples/gpu; see pdl/web/views.py):
%! device mps
%! view grid h t=1 x=3 y=2 value=4
%! view grid a x=2 y=1 value=3
%! view chart score x=1 y=2
%! app alignment.view

pairs(300).
dig(0). dig(1). dig(2). dig(3). dig(4). dig(5). dig(6). dig(7). dig(8). dig(9). dig(10).
dig(11). dig(12). dig(13). dig(14). dig(15). dig(16). dig(17). dig(18). dig(19). dig(20).
dig(21). dig(22). dig(23). dig(24). dig(25). dig(26). dig(27). dig(28). dig(29). dig(30). dig(31).
num(N) :- dig(A), dig(B), N is 32 * A + B.
pair(S) :- pairs(P), num(S), S < P.

% b(S, J, C): base J of window S (C: 0..3);  a(S, I, C): base I of read S
b(S, J, C) :- pair(S), num(J), J < 120, Q is ((S * 1000 + J) * 40503 + 12345) mod 1000003,
              C is Q * Q mod 1000003 div 7 mod 4.
copied(S, I, C0, M) :- b(S, J, C0), 0 is S mod 2, I is J - S mod 17, I < 100,
                      M is (S * 1000 + I) * 40503 mod 65521 div 64 mod 10.
a(S, I, C) :- copied(S, I, C, M), M \= 0.
a(S, I, C) :- copied(S, I, C0, 0), C is (C0 + 1) mod 4.        % (10%: a changed base)
a(S, I, C) :- pair(S), 1 is S mod 2, num(I), I < 100, Q is ((S * 1000 + I) * 30011 + 12345) mod 1000003,
              C is Q * Q mod 1000003 div 7 mod 4.

% h(S, I, J, V): H(I, J) of pair S, I bases of the read and J of the window consumed
:- table h(_, _, _, max).
h(S, 0, J, V) :- pair(S), num(J), J =< 120, V = 0.
h(S, I, 0, V) :- pair(S), num(I), I =< 100, V = 0.
h(S, I, J, V) :- h(S, I0, J0, H), a(S, I0, C), b(S, J0, C), I is I0 + 1, J is J0 + 1, V is H + 2.
h(S, I, J, V) :- h(S, I0, J0, H), a(S, I0, C), b(S, J0, D), C \= D, I is I0 + 1, J is J0 + 1,
                      V is max(H, 1) - 1.
h(S, I, J, V) :- h(S, I0, J, H), a(S, I0, _), J > 0, I is I0 + 1, V is max(H, 2) - 2.
h(S, I, J, V) :- h(S, I, J0, H), b(S, J0, _), I > 0, J is J0 + 1, V is max(H, 2) - 2.

:- table score(_, max).
score(S, V) :- h(S, _, _, V).
mapped(S) :- score(S, V), V >= 100.
:- table mapped_pairs(sum).
mapped_pairs(N) :- mapped(_), N = 1.
:- table false_hits(sum).
false_hits(N) :- mapped(S), 1 is S mod 2, N = 1.

% every copied read is found, no random one is
% ?- mapped_pairs(N).
%    N = 150.
% ?- false_hits(N).
%    false.
% a copied read and a random one
% ?- score(0, V).
%    V = 174.
% ?- score(1, V).
%    V = 49.
