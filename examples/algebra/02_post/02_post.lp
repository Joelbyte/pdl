% Post's lattice: every clone of Boolean functions, ordered - and modulo pp-interpretations and pp-constructions
%
% A clone is a set of Boolean functions that contains the projections and is closed under
% composition. Post (1941) found them all: countably many, a lattice under inclusion, with
% two infinite descending chains on each side. Each clone here is given by a base (Böhler,
% Creignou, Reith, Vollmer: Playing with Boolean blocks I, 2003); the rules do the rest.
%   signatures  which of Post's properties a function has - 0- and 1-reproducing, monotone,
%               self-dual, affine, a disjunction (or constant), a conjunction, essentially
%               unary - and how far it is 0- and 1-separating (every k of its zeros share a
%               0 argument: degree k). A clone is the set of all functions with the properties
%               of its base, so its signature is its name: C ⊆ D iff C has every property D
%               has. The order, its covers and the lattice come from that.
%   questions   the smallest clone that contains some functions: the clone with the meet of
%               their signatures; the co-clone some relations generate, Inv(Pol(Γ)): the
%               largest clone whose base preserves Γ (each base function applied to all
%               choices of Γ's tuples, column by column).
%   co-clones   each clone's co-clone Inv(C), the relations it preserves, with a relational
%               base (Böhler, Reith, Schnoor, Vollmer: Bases for Boolean co-clones, 2005).
%   quotients   Post's lattice modulo a construction: pp-definitions (inclusion itself),
%               pp-interpretations (clone homomorphisms), pp-constructions (minion, or height-1,
%               homomorphisms; Barto, Opršal, Pinsker 2018). A construction is inclusion plus
%               collapses - pairs of clones it makes equivalent, each with its reason; the
%               rules close them into a preorder, its classes and their order, and check them
%               against identities the construction's maps keep: an identity that holds in C
%               and not in D proves that no map goes from C to D. Up to minion homomorphisms
%               the result is Bodirsky and Vucaj's lattice (2020); up to clone homomorphisms no
%               classification is known (Barto, Kapytka 2024): its collapses here are the ones
%               proved below.
%   congruences the algebra ({0,1}; C) is simple; tame congruence theory types its one prime
%               quotient by its polynomial clone (1 unary ... 5 semilattice); the variety it
%               generates is classified by Maltsev conditions - permutable, n-permutable,
%               modular, distributive, Taylor, SD(∧) - each a search among the clone's ternary
%               (and 4-ary) terms, with the shortest Jónsson and Hagemann-Mitschke chains.
%   complexity  SAT, #SAT, QBF, surjective SAT and two abduction problems over Γ, by Pol(Γ):
%               each classification as conditions on the clone (sources below). SAT's is kept
%               by pp-interpretations and pp-constructions - the rules check that every class
%               of both is of one complexity - the others only by pp-definitions.
% The page is a view, post.view: rules that say what is shown and how a touch changes it (the
% lattice, the clone clicked with its base, co-clone, relational base and properties, the
% answers to questions typed there, the collapse from one construction to the next). It reads
% this program's relations and feeds it ask_fun/3 and ask_rel/3; pdl/web/static/view.js draws it.

%! app post.view
%! view hasse cover at name

:- use_module(library(aggregate)).
% given by the page: functions (an id, the arity, the truth table: bit X is the value on X)
% and relations (an id, the arity, one tuple each: bit j is coordinate j+1); verify(C) asks for
% a check of C's relational base (tests/test_order.py)
:- dynamic ask_fun/3, ask_rel/3, verify/1.

kmax(6).     % the infinite families S0^k, ... are computed for k = 2..kmax
kshow(4).    % ... and drawn for k = 2..kshow, then ⋯ and their limit
k(K) :- kmax(M), between(2, M, K).

% ---------------------------------------------------------------- functions
% F's arity, and val(F, X, V): its value V on input X (argument i+1 is bit i of X). The named
% functions are their formulas; t(N, Code) is the N-ary function with truth table Code - the
% page's, and every function of arity 1 to 3 (for the identities below)
bits1(X, A) :- between(0, 1, X), A is X.
bits2(X, A, B) :- between(0, 3, X), A is X /\ 1, B is (X >> 1) /\ 1.
bits3(X, A, B, C) :- between(0, 7, X), A is X /\ 1, B is (X >> 1) /\ 1, C is (X >> 2) /\ 1.
input(N, X) :- between(1, 7, N), M is (1 << N) - 1, between(0, M, X).
ones(0, 0).
ones(X, P) :- input(7, X), X > 0, Y is X >> 1, ones(Y, Q), P is Q + (X /\ 1).

fn(c0, 1, "0"). fn(c1, 1, "1"). fn(id, 1, "x"). fn(neg, 1, "¬x").
fn(and, 2, "x∧y"). fn(or, 2, "x∨y"). fn(xor, 2, "x⊕y"). fn(eqv, 2, "x↔y").
fn(imp, 2, "x→y"). fn(nimp, 2, "x∧¬y").
fn(and_eqv, 3, "x∧(y↔z)"). fn(or_andn, 3, "x∨(y∧¬z)"). fn(or_and, 3, "x∨(y∧z)").
fn(and_orn, 3, "x∧(y∨¬z)"). fn(and_or, 3, "x∧(y∨z)").
fn(maj, 3, "maj(x,y,z)"). fn(majn, 3, "maj(x,y,¬z)"). fn(majnn, 3, "maj(x,¬y,¬z)").
fn(xor3, 3, "x⊕y⊕z"). fn(xor3n, 3, "x⊕y⊕z⊕1").
% h_k: at least k of its k+1 arguments are 1; its dual: at least 2 are
fn(h(K), A, T) :- k(K), A is K + 1, low(K, L), string_concat("h", L, T).
fn(dh(K), A, T) :- k(K), A is K + 1, low(K, L), string_concat("h", L, H), string_concat(H, "ᵈ", T).

val(c0, X, 0) :- bits1(X, _).
val(c1, X, 1) :- bits1(X, _).
val(id, X, A) :- bits1(X, A).
val(neg, X, V) :- bits1(X, A), V is 1 - A.
val(and, X, V) :- bits2(X, A, B), V is A * B.
val(or, X, V) :- bits2(X, A, B), V is max(A, B).
val(xor, X, V) :- bits2(X, A, B), V is A xor B.
val(eqv, X, V) :- bits2(X, A, B), V is 1 - (A xor B).
val(imp, X, V) :- bits2(X, A, B), V is max(1 - A, B).
val(nimp, X, V) :- bits2(X, A, B), V is A * (1 - B).
val(and_eqv, X, V) :- bits3(X, A, B, C), V is A * (1 - (B xor C)).
val(or_andn, X, V) :- bits3(X, A, B, C), V is max(A, B * (1 - C)).
val(or_and, X, V) :- bits3(X, A, B, C), V is max(A, B * C).
val(and_orn, X, V) :- bits3(X, A, B, C), V is A * max(B, 1 - C).
val(and_or, X, V) :- bits3(X, A, B, C), V is A * max(B, C).
val(maj, X, V) :- bits3(X, A, B, C), V is (A + B + C) // 2.
val(majn, X, V) :- bits3(X, A, B, C), V is (A + B + 1 - C) // 2.
val(majnn, X, V) :- bits3(X, A, B, C), V is (A + 2 - B - C) // 2.
val(xor3, X, V) :- bits3(X, A, B, C), V is A xor B xor C.
val(xor3n, X, V) :- bits3(X, A, B, C), V is 1 - (A xor B xor C).
val(h(K), X, V) :- fn(h(K), N, _), input(N, X), ones(X, P), V is min(1, P // K).
val(dh(K), X, V) :- fn(dh(K), N, _), input(N, X), ones(X, P), V is min(1, P // 2).
val(t(N, C), X, V) :- tt(N, C), input(N, X), V is (C >> X) /\ 1.

tt(N, C) :- between(1, 3, N), M is (1 << (1 << N)) - 1, between(0, M, C).
tt(N, C) :- ask_fun(_, N, C).
func(F) :- fn(F, _, _).
func(t(N, C)) :- tt(N, C).
arity(F, N) :- fn(F, N, _).
arity(t(N, C), N) :- tt(N, C).
full(F, M) :- arity(F, N), M is (1 << N) - 1.

% ---------------------------------------------------------------- Post's properties
prop(r0, "0-reproducing"). prop(r1, "1-reproducing"). prop(mono, "monotone").
prop(selfdual, "self-dual"). prop(affine, "affine"). prop(join, "a disjunction or a constant").
prop(meet, "a conjunction or a constant"). prop(unary, "essentially unary").
has(F, r0) :- val(F, 0, 0).
has(F, r1) :- full(F, M), val(F, M, 1).
has(F, mono) :- func(F), \+ unmono(F).
unmono(F) :- val(F, X, 1), val(F, Y, 0), X /\ Y =:= X.
has(F, selfdual) :- func(F), \+ unselfdual(F).
unselfdual(F) :- full(F, M), val(F, X, V), Y is M - X, val(F, Y, V).
has(F, affine) :- func(F), \+ unaffine(F).
unaffine(F) :- val(F, 0, C), val(F, X, A), val(F, Y, B), Z is X xor Y, val(F, Z, D), D =\= A xor B xor C.
has(F, join) :- func(F), \+ unjoin(F).          % f(x ∨ y) = f(x) ∨ f(y): ∨ of some arguments, or a constant
unjoin(F) :- val(F, X, A), val(F, Y, B), Z is X \/ Y, val(F, Z, D), D =\= max(A, B).
has(F, meet) :- func(F), \+ unmeet(F).
unmeet(F) :- val(F, X, A), val(F, Y, B), Z is X /\ Y, val(F, Z, D), D =\= min(A, B).
has(F, unary) :- func(F), \+ ununary(F).
ununary(F) :- essential(F, I), essential(F, J), I < J.
essential(F, I) :- arity(F, N), val(F, X, A), Top is N - 1, between(0, Top, I), Y is X xor (1 << I), val(F, Y, B), A =\= B.
% sep0(F, D): every D zeros of F share a 0 argument, not every D+1: the fewest zeros that
% cover all arguments (their bitwise or: all ones), less one; 99: no zeros do (F is
% 0-separating). sep1 alike, with the ones and and.
reach0(F, 1, X) :- val(F, X, 0).
reach0(F, J1, Z) :- reach0(F, J, Y), arity(F, N), J < N, val(F, X, 0), Z is Y \/ X, J1 is J + 1.
reach1(F, 1, X) :- val(F, X, 1).
reach1(F, J1, Z) :- reach1(F, J, Y), arity(F, N), J < N, val(F, X, 1), Z is Y /\ X, J1 is J + 1.
:- table cover0(_, min), cover1(_, min).
cover0(F, J) :- reach0(F, J, M), full(F, M).
cover1(F, J) :- reach1(F, J, 0).
sep0(F, D) :- cover0(F, J), D is J - 1.
sep0(F, 99) :- func(F), \+ covered0(F).
covered0(F) :- cover0(F, _).
sep1(F, D) :- cover1(F, J), D is J - 1.
sep1(F, 99) :- func(F), \+ covered1(F).
covered1(F) :- cover1(F, _).

% ---------------------------------------------------------------- the clones and their bases
base(bf, and). base(bf, neg).
base(r0, and). base(r0, xor).
base(r1, or). base(r1, eqv).
base(r2, or). base(r2, and_eqv).
base(m, and). base(m, or). base(m, c0). base(m, c1).
base(m0, and). base(m0, or). base(m0, c0).
base(m1, and). base(m1, or). base(m1, c1).
base(m2, and). base(m2, or).
base(s0, imp).        base(s0(K), imp) :- k(K).      base(s0(K), dh(K)) :- k(K).
base(s02, or_andn).   base(s02(K), or_andn) :- k(K). base(s02(K), dh(K)) :- k(K).
base(s01, or_and). base(s01, c1).                    base(s01(K), dh(K)) :- k(K). base(s01(K), c1) :- k(K).
base(s00, or_and).    base(s00(K), or_and) :- k(K).  base(s00(K), dh(K)) :- k(K).
base(s1, nimp).       base(s1(K), nimp) :- k(K).     base(s1(K), h(K)) :- k(K).
base(s12, and_orn).   base(s12(K), and_orn) :- k(K). base(s12(K), h(K)) :- k(K).
base(s11, and_or). base(s11, c0).                    base(s11(K), h(K)) :- k(K). base(s11(K), c0) :- k(K).
base(s10, and_or).    base(s10(K), and_or) :- k(K).  base(s10(K), h(K)) :- k(K).
base(d, majnn). base(d1, majn). base(d2, maj).
base(l, xor). base(l, c1). base(l0, xor). base(l1, eqv). base(l2, xor3). base(l3, xor3n).
base(v, or). base(v, c0). base(v, c1). base(v0, or). base(v0, c0). base(v1, or). base(v1, c1). base(v2, or).
base(e, and). base(e, c0). base(e, c1). base(e0, and). base(e0, c0). base(e1, and). base(e1, c1). base(e2, and).
base(n, neg). base(n, c1). base(n2, neg).
base(i, id). base(i, c0). base(i, c1). base(i0, id). base(i0, c0). base(i1, id). base(i1, c1). base(i2, id).
clone(C) :- base(C, _).

% the families: S0^k and its limit S0 (the intersection of the chain), ...
family(s0, "S₀"). family(s02, "S₀₂"). family(s01, "S₀₁"). family(s00, "S₀₀").
family(s1, "S₁"). family(s12, "S₁₂"). family(s11, "S₁₁"). family(s10, "S₁₀").
member_of(s0(K), s0, K) :- k(K).   member_of(s02(K), s02, K) :- k(K).
member_of(s01(K), s01, K) :- k(K). member_of(s00(K), s00, K) :- k(K).
member_of(s1(K), s1, K) :- k(K).   member_of(s12(K), s12, K) :- k(K).
member_of(s11(K), s11, K) :- k(K). member_of(s10(K), s10, K) :- k(K).
shown(C) :- clone(C), \+ hidden(C).
hidden(C) :- member_of(C, _, K), kshow(S), K > S.

% names: Unicode sub- and superscripts
name(bf, "BF"). name(r0, "R₀"). name(r1, "R₁"). name(r2, "R₂").
name(m, "M"). name(m0, "M₀"). name(m1, "M₁"). name(m2, "M₂").
name(d, "D"). name(d1, "D₁"). name(d2, "D₂").
name(l, "L"). name(l0, "L₀"). name(l1, "L₁"). name(l2, "L₂"). name(l3, "L₃").
name(v, "V"). name(v0, "V₀"). name(v1, "V₁"). name(v2, "V₂").
name(e, "E"). name(e0, "E₀"). name(e1, "E₁"). name(e2, "E₂").
name(n, "N"). name(n2, "N₂"). name(i, "I"). name(i0, "I₀"). name(i1, "I₁"). name(i2, "I₂").
name(F, T) :- family(F, T).
name(C, T) :- member_of(C, F, K), family(F, S), high(K, U), string_concat(S, U, T).
high(2, "²"). high(3, "³"). high(4, "⁴"). high(5, "⁵"). high(6, "⁶"). high(7, "⁷"). high(8, "⁸"). high(9, "⁹").
low(2, "₂"). low(3, "₃"). low(4, "₄"). low(5, "₅"). low(6, "₆"). low(7, "₇"). low(8, "₈"). low(9, "₉").
coname(C, T) :- name(C, N), string_concat("I", N, T).   % its co-clone, Inv(C)

% a clone's signature: the properties all its base functions have, its least degrees
cprop(C, P) :- clone(C), prop(P, _), \+ lacks(C, P).
lacks(C, P) :- base(C, F), prop(P, _), \+ has(F, P).
:- table cdeg0(_, min), cdeg1(_, min).
cdeg0(C, D) :- base(C, F), sep0(F, D).
cdeg1(C, D) :- base(C, F), sep1(F, D).
% inside(F, C): F is in the clone C - it has C's signature
inside(F, C) :- func(F), clone(C), \+ excludes(F, C).
excludes(F, C) :- cprop(C, P), func(F), \+ has(F, P).
excludes(F, C) :- cdeg0(C, A), sep0(F, B), B < A.
excludes(F, C) :- cdeg1(C, A), sep1(F, B), B < A.
has_constant(C) :- inside(c0, C).
has_constant(C) :- inside(c1, C).

% ---------------------------------------------------------------- the order
% C ⊆ D iff C has every property of D (and degrees at least D's)
notsub(C, D) :- cprop(D, P), clone(C), \+ cprop(C, P).
notsub(C, D) :- cdeg0(C, A), cdeg0(D, B), A < B.
notsub(C, D) :- cdeg1(C, A), cdeg1(D, B), A < B.
sub(C, D) :- clone(C), clone(D), \+ notsub(C, D).
lt(C, D) :- sub(C, D), C \== D.
twins(C, D) :- lt(C, D), sub(D, C).          % (none: every clone has a signature of its own)
cover(C, D) :- shown(C), shown(D), lt(C, D), \+ between_shown(C, D).
between_shown(C, D) :- lt(C, E), lt(E, D), shown(E).
% the dual clone: f ↦ ¬f(¬x) swaps 0 and 1 (r0 and r1, ∨ and ∧, the two separations)
swap(r0, r1). swap(r1, r0). swap(join, meet). swap(meet, join).
swap(mono, mono). swap(selfdual, selfdual). swap(affine, affine). swap(unary, unary).
dual(C, D) :- clone(C), clone(D), \+ undual(C, D), cdeg0(C, A), cdeg1(D, A), cdeg1(C, B), cdeg0(D, B).
undual(C, D) :- cprop(C, P), swap(P, Q), clone(D), \+ cprop(D, Q).
undual(C, D) :- cprop(D, Q), swap(P, Q), clone(C), \+ cprop(C, P).

% ---------------------------------------------------------------- questions
% the smallest clone containing a function, or all the page's functions
smallest(F, C) :- inside(F, C), \+ below_in(F, C).
below_in(F, C) :- inside(F, C), inside(F, D), lt(D, C).
asked_fn(t(N, C)) :- ask_fun(_, N, C).
asking :- ask_fun(_, _, _).
outside(C) :- asked_fn(F), excludes(F, C).
contains_asked(C) :- asking, clone(C), \+ outside(C).
generated(C) :- contains_asked(C), \+ smaller_asked(C).
smaller_asked(C) :- contains_asked(C), contains_asked(D), lt(D, C).

% ---------------------------------------------------------------- relations and co-clones
% rel(R, Arity, Text), tup(R, Mask): bit j of Mask is coordinate j+1 of the tuple
rel(eq, 2, "x = y"). tup(eq, 0). tup(eq, 3).
rel(f0, 1, "F = {0}"). tup(f0, 0).
rel(t1, 1, "T = {1}"). tup(t1, 1).
rel(imp, 2, "x → y"). tup(imp, 0). tup(imp, 2). tup(imp, 3).
rel(neq, 2, "x ≠ y"). tup(neq, 1). tup(neq, 2).
rel(or(K), K, T) :- k(K), high(K, U), string_concat("OR", U, T).
rel(nand(K), K, T) :- k(K), high(K, U), string_concat("NAND", U, T).
tup(or(K), M) :- k(K), Top is (1 << K) - 1, between(1, Top, M).
tup(nand(K), M) :- k(K), Top is (1 << K) - 2, between(0, Top, M).
rel(orall, 0, "ORᵏ, every k ≥ 2"). rel(nandall, 0, "NANDᵏ, every k ≥ 2").
rel(even4, 4, "EVEN⁴: x₁⊕x₂⊕x₃⊕x₄ = 0"). tup(even4, M) :- between(0, 15, M), ones(M, P), P mod 2 =:= 0.
rel(dhorn, 3, "x ∨ y ∨ ¬z"). tup(dhorn, M) :- between(0, 7, M), M =\= 4.
rel(horn, 3, "¬x ∨ ¬y ∨ z"). tup(horn, M) :- between(0, 7, M), M =\= 3.
rel(dup3, 3, "DUP³: all but 010, 101"). tup(dup3, M) :- between(0, 7, M), M =\= 2, M =\= 5.
rel(nae3, 3, "NAE³: not all equal"). tup(nae3, M) :- between(1, 6, M).
rel(r13, 3, "1-in-3: x + y + z = 1"). tup(r13, 1). tup(r13, 2). tup(r13, 4).
rel(q(I), M, "the page's") :- ask_rel(I, M, _).
tup(q(I), T) :- ask_rel(I, _, T).
rarity(R, M) :- rel(R, M, _).

% rbase(C, R): Inv(C) is generated by the relations R (Böhler, Reith, Schnoor, Vollmer 2005)
rbase(bf, eq). rbase(r0, f0). rbase(r1, t1). rbase(r2, f0). rbase(r2, t1).
rbase(m, imp). rbase(m0, imp). rbase(m0, f0). rbase(m1, imp). rbase(m1, t1). rbase(m2, imp). rbase(m2, f0). rbase(m2, t1).
rbase(s0(K), or(K)) :- k(K).   rbase(s0, orall).
rbase(s02(K), or(K)) :- k(K).  rbase(s02(K), f0) :- k(K).  rbase(s02, orall). rbase(s02, f0).
rbase(s01(K), or(K)) :- k(K).  rbase(s01(K), imp) :- k(K). rbase(s01, orall). rbase(s01, imp).
rbase(s00(K), or(K)) :- k(K).  rbase(s00(K), f0) :- k(K).  rbase(s00(K), imp) :- k(K).
rbase(s00, orall). rbase(s00, f0). rbase(s00, imp).
rbase(s1(K), nand(K)) :- k(K). rbase(s1, nandall).
rbase(s12(K), nand(K)) :- k(K). rbase(s12(K), t1) :- k(K). rbase(s12, nandall). rbase(s12, t1).
rbase(s11(K), nand(K)) :- k(K). rbase(s11(K), imp) :- k(K). rbase(s11, nandall). rbase(s11, imp).
rbase(s10(K), nand(K)) :- k(K). rbase(s10(K), t1) :- k(K). rbase(s10(K), imp) :- k(K).
rbase(s10, nandall). rbase(s10, t1). rbase(s10, imp).
rbase(d, neq). rbase(d1, neq). rbase(d1, t1). rbase(d2, or(2)). rbase(d2, nand(2)). rbase(d2, imp).
rbase(l, even4). rbase(l0, even4). rbase(l0, f0). rbase(l1, even4). rbase(l1, t1).
rbase(l2, even4). rbase(l2, f0). rbase(l2, t1). rbase(l3, even4). rbase(l3, neq).
rbase(v, dhorn). rbase(v0, dhorn). rbase(v0, f0). rbase(v1, dhorn). rbase(v1, t1).
rbase(v2, dhorn). rbase(v2, f0). rbase(v2, t1).
rbase(e, horn). rbase(e0, horn). rbase(e0, f0). rbase(e1, horn). rbase(e1, t1).
rbase(e2, horn). rbase(e2, f0). rbase(e2, t1).
rbase(n, dup3). rbase(n2, nae3).
rbase(i, even4). rbase(i, imp). rbase(i0, even4). rbase(i0, imp). rbase(i0, f0).
rbase(i1, even4). rbase(i1, imp). rbase(i1, t1). rbase(i2, r13).

% does F preserve R? Every choice of A tuples of R (A: F's arity), F applied column by column,
% gives a tuple of R. The choices are packed: column j's A bits at bits j*A.. of P (relations
% of arity up to 4). Thresholds (h_k, its dual: any arity) count instead: per column, how many
% of the chosen tuples have a 1 there, up to the threshold.
gamma(asked, q(I)) :- ask_rel(I, _, _).
gamma(example(R), R) :- example(R).
gamma(check(C), R) :- verify(C), rbase(C, R), tup(R, _).
example(nae3). example(r13). example(horn). example(or(3)). example(neq). example(even4).
want(F, R) :- gamma(_, R), base(_, F).
counting(h(K), K) :- k(K).
counting(dh(K), 2) :- k(K).
packed(F) :- fn(F, A, _), A =< 3.
pk(F, R, 0, 0) :- want(F, R), packed(F).
pk(F, R, I1, P1) :- pk(F, R, I, P), arity(F, A), I < A, tup(R, T), I1 is I + 1,
    P1 is P + ((T /\ 1) << I) + (((T >> 1) /\ 1) << (A + I)) + (((T >> 2) /\ 1) << (2 * A + I))
         + (((T >> 3) /\ 1) << (3 * A + I)).
image(F, R, O) :- pk(F, R, A, P), arity(F, A), rarity(R, M), W is (1 << A) - 1,
    X0 is P /\ W, X1 is (P >> A) /\ W, X2 is (P >> (2 * A)) /\ W, X3 is (P >> (3 * A)) /\ W,
    val(F, X0, B0), val(F, X1, B1), val(F, X2, B2), val(F, X3, B3),
    O is (B0 + 2 * B1 + 4 * B2 + 8 * B3) /\ ((1 << M) - 1).
ct(F, R, 0, 0) :- want(F, R), counting(F, _).
ct(F, R, I1, S1) :- ct(F, R, I, S), arity(F, A), I < A, tup(R, T), counting(F, H), I1 is I + 1, B is H + 1,
    S1 is min((S mod B) + (T /\ 1), H) + B * min(((S // B) mod B) + ((T >> 1) /\ 1), H)
         + B * B * min(((S // (B * B)) mod B) + ((T >> 2) /\ 1), H)
         + B * B * B * min(((S // (B * B * B)) mod B) + ((T >> 3) /\ 1), H).
image(F, R, O) :- ct(F, R, A, S), arity(F, A), counting(F, H), rarity(R, M), B is H + 1,
    O is (((S mod B) // H) + 2 * (((S // B) mod B) // H) + 4 * (((S // (B * B)) mod B) // H)
         + 8 * (((S // (B * B * B)) mod B) // H)) /\ ((1 << M) - 1).
violates(F, R) :- image(F, R, O), \+ tup(R, O).
preserves(F, R) :- want(F, R), \+ violates(F, R).
% Pol(Γ): the largest clone whose base preserves every relation of Γ; Inv of it: the co-clone
% Γ generates
broken(G, C) :- gamma(G, R), base(C, F), \+ preserves(F, R).
fine(G, C) :- gamma(G, _), clone(C), \+ broken(G, C).
pol(G, C) :- fine(G, C), \+ larger_fine(G, C).
larger_fine(G, C) :- fine(G, C), fine(G, D), lt(C, D).
% a relational base checked: its polymorphisms are the clone again
checked(C) :- verify(C), pol(check(C), C).
wrong(C, D) :- verify(C), pol(check(C), D), D \== C.

% ---------------------------------------------------------------- the constructions
% construction(K, Maps, Relational, Text)
construction(incl, "inclusion", "pp-definitions", "C below D iff C ⊆ D: Post's lattice itself").
construction(chom, "clone homomorphisms", "pp-interpretations", "C below D iff a clone homomorphism maps C to D").
construction(minion, "minion homomorphisms", "pp-constructions", "C below D iff a minion (height-1) homomorphism maps C to D").
finer(incl, chom). finer(chom, minion).
% collapse(K, C, D, Why): K's maps go both ways between C and D (and every inclusion one way)
why(dual, "duality: ¬f(¬x) is an isomorphism of C onto its dual").
why(unary, "x, ¬x ↦ x (and 0, 1 ↦ 0) is a clone homomorphism onto the projections and 0").
why(constants, "0, 1 ↦ 0 is a clone homomorphism I → I₀").
why(affine, "x₁⊕…⊕xₙ⊕c ↦ x₁⊕…⊕xₙ is a clone homomorphism onto the linear part").
why(idempotent, "a clone without constants that contains ¬ is equivalent to its idempotent part (Bodirsky, Vucaj 2020, Lemma 3.5)").
why(constant, "a clone with a constant satisfies every height-1 identity: every clone maps to it (ibid., Prop. 3.2)").
why(bv, "M₂ ≡ S₀₀² (ibid., Prop. 3.4)").
collapse(chom, C, D, dual) :- dual(C, D), C \== D.
collapse(chom, n2, i2, unary). collapse(chom, n, i, unary). collapse(chom, i, i0, constants).
collapse(chom, l3, l2, affine). collapse(chom, l, l0, affine).
collapse(minion, C, D, idempotent) :- clone(C), \+ has_constant(C), inside(neg, C), idem(C, D).
collapse(minion, C, bf, constant) :- has_constant(C), C \== bf.
collapse(minion, m2, s00(2), bv).
collapse(K, C, D, W) :- finer(J, K), collapse(J, C, D, W).
idem(C, D) :- clone(C), sub(D, C), sub(D, r2), \+ larger_idem(C, D).   % C ∩ R₂
larger_idem(C, D) :- sub(D, C), sub(E, C), sub(E, r2), lt(D, E).
% le(K, C, D): K maps C to D - inclusion and the collapses, closed
le(K, C, D) :- construction(K, _, _, _), sub(C, D).
le(K, C, D) :- collapse(K, C, D, _).
le(K, D, C) :- collapse(K, C, D, _).
le(K, C, E) :- le(K, C, D), le(K, D, E).
same(K, C, D) :- le(K, C, D), le(K, D, C).
% a class is drawn where its representative is: its largest clone, then its leftmost
size(C, S) :- clone(C), aggregate_all(count, sub(_, C), N), at(C, X, _), S is N * 10000 - X.
:- table top_size(_, _, max).
top_size(K, C, S) :- same(K, C, D), size(D, S).
rep(K, C, R) :- same(K, C, R), size(R, S), top_size(K, C, S).
class(K, R) :- rep(K, _, R).
qlt(K, A, B) :- class(K, A), class(K, B), le(K, A, B), \+ le(K, B, A).
qcover(K, A, B) :- qlt(K, A, B), shown(A), shown(B), \+ qbetween(K, A, B).
qbetween(K, A, B) :- qlt(K, A, E), qlt(K, E, B), shown(E).
% a drawn cover that stands for infinitely many: from a chain's limit to its last drawn member
qendless(K, A, B) :- qcover(K, A, B), family(A, _), member_of(B, A, _).

% ---------------------------------------------------------------- identities
% cond(Name, Kind, Text): an identity; a clone satisfies it if one of its functions does.
% Minion homomorphisms keep the height-1 ones (h1: no variable alone on a side), clone
% homomorphisms all. An identity of C that D lacks separates them: no map from C to D.
cond(constant, h1, "f(x) ≈ f(y)").
cond(commutative, h1, "f(x,y) ≈ f(y,x)").
cond(quasi_majority, h1, "f(x,x,y) ≈ f(x,y,x) ≈ f(y,x,x) ≈ f(x,x,x)").
cond(quasi_minority, h1, "f(x,y,y) ≈ f(y,x,y) ≈ f(y,y,x) ≈ f(x,x,x)").
cond(majority, full, "m(x,x,y) ≈ m(x,y,x) ≈ m(y,x,x) ≈ x").
cond(minority, full, "m(x,y,y) ≈ m(y,x,y) ≈ m(y,y,x) ≈ x").
cond(semilattice, full, "f(x,x) ≈ x, f(x,y) ≈ f(y,x), f(f(x,y),z) ≈ f(x,f(y,z))").
b(C, X, V) :- tt(_, C), between(0, 7, X), V is (C >> X) /\ 1.
sat(constant, t(1, C)) :- tt(1, C), b(C, 0, V), b(C, 1, V).
sat(commutative, t(2, C)) :- tt(2, C), b(C, 1, V), b(C, 2, V).
sat(quasi_majority, t(3, C)) :- tt(3, C), b(C, 0, U), b(C, 1, U), b(C, 2, U), b(C, 4, U),
    b(C, 7, V), b(C, 3, V), b(C, 5, V), b(C, 6, V).
sat(quasi_minority, t(3, C)) :- tt(3, C), b(C, 0, U), b(C, 3, U), b(C, 5, U), b(C, 6, U),
    b(C, 7, V), b(C, 1, V), b(C, 2, V), b(C, 4, V).
sat(majority, t(3, C)) :- sat(quasi_majority, t(3, C)), b(C, 0, 0), b(C, 7, 1).
sat(minority, t(3, C)) :- sat(quasi_minority, t(3, C)), b(C, 0, 0), b(C, 7, 1).
sat(semilattice, t(2, C)) :- sat(commutative, t(2, C)), b(C, 0, 0), b(C, 3, 1), \+ unassociative(C).
unassociative(C) :- tt(2, C), bits3(_, X, Y, Z), I is X + 2 * Y, b(C, I, U), J is U + 2 * Z, b(C, J, L),
    K is Y + 2 * Z, b(C, K, W), M is X + 2 * W, b(C, M, R), L =\= R.
holds(Cond, C) :- sat(Cond, F), inside(F, C).
keeps(incl, Cond) :- cond(Cond, _, _).
keeps(chom, Cond) :- cond(Cond, _, _).
keeps(minion, Cond) :- cond(Cond, h1, _).
separates(K, C, D, Cond) :- keeps(K, Cond), holds(Cond, C), clone(D), \+ holds(Cond, D).
% (none: no collapse contradicts an identity its maps keep)
clash(K, C, D, Cond) :- le(K, C, D), separates(K, C, D, Cond).

% ---------------------------------------------------------------- congruences: tame congruence theory
% The algebra A = ({0,1}; C) is simple - its only congruences are 0 and 1 - so it has one prime
% quotient, 0 ≺ 1. Its type (Hobby, McKenzie 1988) is that of its polynomial clone, C with the
% constants: 1 unary (N or I), 2 affine (L), 3 Boolean (BF), 4 lattice (M), 5 semilattice (V, E).
tct_name(1, "unary"). tct_name(2, "affine"). tct_name(3, "Boolean"). tct_name(4, "lattice"). tct_name(5, "semilattice").
join(C, D, E) :- clone(C), clone(D), sub(C, E), sub(D, E), \+ smaller_join(C, D, E).
smaller_join(C, D, E) :- sub(C, E), sub(D, E), sub(C, F), sub(D, F), lt(F, E).
polys(C, P) :- join(C, i, P).
poly_type(i, 1). poly_type(n, 1). poly_type(l, 2). poly_type(bf, 3). poly_type(m, 4). poly_type(v, 5). poly_type(e, 5).
tct(C, T) :- polys(C, P), poly_type(P, T).

% The variety A generates, HSP(A), has C's functions as its terms: Maltsev conditions on terms
% decide its congruences. Each is a search among C's ternary functions (all in tt/2, with
% membership). Bits of a ternary truth table: input X = x + 2y + 4z, so f(x,x,y) is f at 4 (x=0,
% y=1) and 3 (x=1, y=0); f(x,y,y) at 6 and 1; f(x,y,x) at 2 and 5.
tern(K, C) :- inside(t(3, C), K).
idem(C) :- b(C, 0, 0), b(C, 7, 1).
% congruence permutable: a Maltsev term, p(x,x,y) = y, p(x,y,y) = x
cp(K) :- tern(K, P), idem(P), b(P, 4, 1), b(P, 3, 0), b(P, 6, 0), b(P, 1, 1).
% congruence distributive: Jónsson terms - d0 = x, dn = z, each di(x,y,x) = x, and di(x,x,y) =
% di+1(x,x,y) for even i, di(x,y,y) = di+1(x,y,y) for odd i: the shortest chain, found as a
% shortest path from x (170: the truth table of x) to z (240)
jon(C) :- idem(C), b(C, 2, 0), b(C, 5, 1).
:- table jlen(_, _, _, min), jonsson(_, min).
jlen(K, 170, 0, 0) :- clone(K).
jlen(K, D, Q, N1) :- jlen(K, C, P, N), tern(K, D), jon(D), link(P, C, D), Q is 1 - P, N1 is N + 1.
link(0, C, D) :- b(C, 4, U), b(D, 4, U), b(C, 3, V), b(D, 3, V).
link(1, C, D) :- b(C, 6, U), b(D, 6, U), b(C, 1, V), b(D, 1, V).
jonsson(K, N) :- jlen(K, 240, _, N).
cd(K) :- jonsson(K, _).
% congruence modular: Gumm terms - Jónsson's from x, ending in dn(x,y,y) = p(x,y,y), p(x,x,y) = y
cm(K) :- jlen(K, D, _, _), tern(K, P), idem(P), b(P, 4, 1), b(P, 3, 0), b(D, 6, U), b(P, 6, U), b(D, 1, V), b(P, 1, V).
% congruence n-permutable: Hagemann-Mitschke terms - p1(x,y,y) = x, pi(x,x,y) = pi+1(x,y,y),
% pn-1(x,x,y) = y: the least n (2: permutable, a Maltsev term)
:- table hmlen(_, _, min), permutable(_, min).
hmlen(K, P, 1) :- tern(K, P), idem(P), b(P, 6, 0), b(P, 1, 1).
hmlen(K, Q, N1) :- hmlen(K, P, N), tern(K, Q), idem(Q), b(P, 4, U), b(Q, 6, U), b(P, 3, V), b(Q, 1, V), N1 is N + 1.
permutable(K, N) :- hmlen(K, P, M), b(P, 4, 1), b(P, 3, 0), N is M + 1.
npermutable(K) :- permutable(K, _).
% a Taylor term (HSP(A) omits type 1): on two elements, an idempotent cyclic ternary term
% f(x,y,z) = f(y,z,x) (Barto, Kozik 2012)
cyclic(C) :- tt(3, C), idem(C), \+ uncyclic(C).
uncyclic(C) :- tt(3, C), bits3(X, A, B, D), Y is B + 2 * D + 4 * A, b(C, X, U), b(C, Y, V), U =\= V.
taylor(K) :- tern(K, C), cyclic(C).
% SD(∧) (omits types 1 and 2): weak near-unanimity terms w3, w4 with w3(y,x,x) = w4(y,x,x,x)
% (Kozik, Krokhin, Valeriote, Willard 2015). A WNU is idempotent and has one value, A, where one
% argument differs from the rest (B where it is 1 among 0s ... the other way round); w4 is free
% on the six inputs with two 1s.
wnu3(C, A, B) :- between(0, 1, A), between(0, 1, B), C is A * 22 + B * 104 + 128.
wnu4(C, A, B) :- between(0, 1, A), between(0, 1, B), between(0, 63, F),
    C is A * 278 + B * 26752 + 32768 + ((F /\ 1) << 3) + (((F >> 1) /\ 1) << 5) + (((F >> 2) /\ 1) << 6)
       + (((F >> 3) /\ 1) << 9) + (((F >> 4) /\ 1) << 10) + (((F >> 5) /\ 1) << 12).
tt(4, C) :- wnu4(C, _, _).
sdmeet(K) :- wnu3(C3, A, B), inside(t(3, C3), K), wnu4(C4, A, B), inside(t(4, C4), K).
% variety(Cond, Short, Text) and satisfies(K, Cond): the conditions, as the page lists them
variety(taylor, "Taylor", "a Taylor term: omits type 1").
variety(sdmeet, "SD(∧)", "congruence meet-semidistributive: omits types 1, 2").
variety(npermutable, "n-permutable", "congruence n-permutable for some n: omits 1, 4, 5").
variety(cp, "permutable", "congruence permutable: a Maltsev term").
variety(cm, "modular", "congruence modular (Gumm terms): omits 1, 5").
variety(cd, "distributive", "congruence distributive (Jónsson terms): omits 1, 2, 5").
satisfies(K, taylor) :- taylor(K).
satisfies(K, sdmeet) :- sdmeet(K).
satisfies(K, npermutable) :- npermutable(K).
satisfies(K, cp) :- cp(K).
satisfies(K, cm) :- cm(K).
satisfies(K, cd) :- cd(K).
% typ{HSP(A)}: A's own type is in it; the conditions rule types out (Hobby, McKenzie, Ch. 9)
omits(K, 1) :- taylor(K).
omits(K, 2) :- sdmeet(K).
omits(K, 5) :- cm(K).
omits(K, 4) :- npermutable(K).
omits(K, 5) :- npermutable(K).
may_type(K, T) :- clone(K), between(1, 5, T), \+ omits(K, T).
type_clash(K, T) :- tct(K, T), omits(K, T).   % (none: A's own type is never ruled out)

% the conditions' numbers: the least n of n-permutability, of a Jónsson chain
measure(K, npermutable, N) :- permutable(K, N).
measure(K, cd, N) :- jonsson(K, N).

% ---------------------------------------------------------------- complexity
% How hard problems over a finite constraint language Γ are, by Pol(Γ) = C: each classification
% as its source states it, as conditions on C. (A limit clone - S₀, S₀₂, ... - is the Pol of no
% finite Γ; it gets the class the source gives for infinite Γ, or the one its conditions give.)
% problem(P, Name, What, Source)
problem(sat, "SAT(Γ)", "is a conjunction of Γ-constraints satisfiable?",
    "Allender, Bauland, Immerman, Schnoor, Vollmer 2009 (refining Schaefer 1978); complete under AC⁰ reductions").
problem(count, "#SAT(Γ)", "how many solutions?", "Creignou, Hermann 1996").
problem(qbf, "QBF(Γ)", "is a quantified Γ-formula true?", "Schaefer 1978; Creignou, Khanna, Sudan 2001").
problem(surj, "SURJ-SAT(Γ)", "is there a solution taking both values 0 and 1?",
    "Creignou, Hébrard 1997 (Bodirsky, Kára, Martin 2012, Thm 3)").
problem(pabd, "P-ABD(Γ)", "abduction: positive hypotheses, a set of positive atoms to explain",
    "Nordh, Zanuttini 2008, Table 3 (P-Abd, PosTerms)").
problem(symabd, "SYM-ABD(Γ)", "abduction: hypotheses closed under complement, a set of positive atoms to explain",
    "Nordh, Zanuttini 2008, Table 3 (V-Abd, PosTerms)").
% cclass(X, Name, Hardness): a complexity class (hardness orders them, for the legend)
cclass(trivial, "trivial: always satisfiable", 0).
cclass(aczero, "coNLOGTIME (in AC⁰)", 1).
cclass(logspace, "L-complete", 2).
cclass(nl, "NL-complete", 3).
cclass(parityl, "⊕L-complete", 3).
cclass(ptime_c, "P-complete", 4).
cclass(ptime, "in P", 4).
cclass(fp, "in FP", 4).
cclass(np, "NP-complete", 5).
cclass(conp, "coNP-complete", 5).
cclass(sharpp, "#P-complete", 6).
cclass(sigma2, "Σ₂P-complete", 6).
cclass(pspace, "PSPACE-complete", 7).
% the four tractable cases of Schaefer's theorem without the trivial ones: Horn (∧), dual Horn
% (∨), bijunctive (majority), affine (minority)
schaefer(C) :- sub(e2, C).
schaefer(C) :- sub(v2, C).
schaefer(C) :- sub(d2, C).
schaefer(C) :- sub(l2, C).
% SAT: the refined Schaefer theorem
complexity(sat, C, trivial) :- has_constant(C).
complexity(sat, C, np) :- clone(C), sub(C, n2).
complexity(sat, C, X) :- sat_at(C, X).
sat_at(e2, ptime_c). sat_at(v2, ptime_c).        % Horn, dual Horn
sat_at(l2, parityl). sat_at(l3, parityl).        % affine
sat_at(d2, nl). sat_at(m2, nl).                  % bijunctive; implicative with constants
sat_at(d1, logspace). sat_at(d, logspace).       % width-2 affine
complexity(sat, C, nl) :- sub(s00, C), sub(C, s00(2)).    % IHS-B
complexity(sat, C, nl) :- sub(s10, C), sub(C, s10(2)).
complexity(sat, C, aczero) :- sub(s02, C), sub(C, r2).    % essentially positive / negative
complexity(sat, C, aczero) :- sub(s12, C), sub(C, r2).
% #SAT: FP for affine Γ, else #P-complete
complexity(count, C, fp) :- sub(l2, C).
complexity(count, C, sharpp) :- clone(C), \+ sub(l2, C).
% QBF and surjective SAT: the four Schaefer cases are easy (constants do not help)
complexity(qbf, C, ptime) :- schaefer(C).
complexity(qbf, C, pspace) :- clone(C), \+ schaefer(C).
complexity(surj, C, ptime) :- schaefer(C).
complexity(surj, C, np) :- clone(C), \+ schaefer(C).
% positive abduction, the manifestation a set of positive atoms (a positive term): P for
% essentially negative (IS₁₂), affine of width 2 (ID₁), dual Horn, 1-valid affine (IL₁), definite
% Horn (IE₁); NP-complete for bijunctive, affine, Horn; coNP-complete for 1-valid (II₁); else Σ₂P.
% (With a single atom, bijunctive, affine and IHS-B⁻ would be easy: a set makes them NP-hard.)
pabd_easy(C) :- sub(s12, C).
pabd_easy(C) :- sub(d1, C).
pabd_easy(C) :- sub(v2, C).
pabd_easy(C) :- sub(l1, C).
pabd_easy(C) :- sub(e1, C).
pabd_np(C) :- sub(d2, C).
pabd_np(C) :- sub(l2, C).
pabd_np(C) :- sub(e2, C).
complexity(pabd, C, ptime) :- pabd_easy(C).
complexity(pabd, C, np) :- pabd_np(C), \+ pabd_easy(C).
complexity(pabd, C, conp) :- sub(i1, C), \+ pabd_easy(C), \+ pabd_np(C).
complexity(pabd, C, sigma2) :- clone(C), \+ pabd_easy(C), \+ pabd_np(C), \+ sub(i1, C).
% symmetric abduction, the manifestation a set of positive atoms: P for implicative (IM₂),
% essentially negative (IS₁₂), affine, definite Horn; NP-complete for bijunctive, Horn, dual Horn;
% else Σ₂P. (No exception among infinite languages for positive terms, NZ Section 13.2.)
symabd_easy(C) :- sub(m2, C).
symabd_easy(C) :- sub(s12, C).
symabd_easy(C) :- sub(l2, C).
symabd_easy(C) :- sub(e1, C).
symabd_np(C) :- sub(d2, C).
symabd_np(C) :- sub(v2, C).
symabd_np(C) :- sub(e2, C).
complexity(symabd, C, ptime) :- symabd_easy(C).
complexity(symabd, C, np) :- symabd_np(C), \+ symabd_easy(C).
complexity(symabd, C, sigma2) :- clone(C), \+ symabd_easy(C), \+ symabd_np(C).
% the constructions that keep a problem's complexity: pp-definitions all; pp-interpretations and
% pp-constructions only SAT (they give reductions between CSPs - log-space ones)
keeps_complexity(incl, P) :- problem(P, _, _, _).
keeps_complexity(chom, sat).
keeps_complexity(minion, sat).
unclassified(P, C) :- problem(P, _, _, _), clone(C), \+ classified(P, C).   % (none)
classified(P, C) :- complexity(P, C, _).
ambiguous(P, C) :- complexity(P, C, X), complexity(P, C, Y), X \== Y.          % (none)
% (and the classes of a construction keep it: every clone of a class is as hard)
mixed(K, P, C, D) :- keeps_complexity(K, P), same(K, C, D), complexity(P, C, X), complexity(P, D, Y), X \== Y.

% ---------------------------------------------------------------- the drawing
% at(C, X, Y) in a 1000 x 1000 square, symmetric: the left half and the axis are placed, the
% right half is their mirror image under duality (0 <-> 1, an automorphism of the lattice), and the
% self-dual clones are on the axis. The clones come in groups, each drawn together: a top, a row of
% middles (at -1, 0 or 1 times the row's half width W), a bottom (two rows' gaps H below the top).
% So R, M, V, E and I are diamonds, L a fan of three, D and N straight chains.
group(bf, r2, 500, 40, 97, 50).   mid(bf, r1, -1).
group(m, m2, 500, 220, 97, 40).   mid(m, m1, -1).
group(d, d2, 500, 507, 0, 41).    mid(d, d1, 0).
group(l, l2, 500, 651, 76, 39).   mid(l, l1, -1). mid(l, l3, 0).
group(n, n2, 500, 773, 0, 21).
group(v, v2, 283, 651, 71, 39).   mid(v, v1, -1). mid(v, v0, 1).
group(i, i2, 500, 895, 76, 40).   mid(i, i1, -1).
% the families by level: S0^k over S02^k and S01^k over S00^k, a diamond, the levels falling
% towards the limits' diamond below
famx(s0, 67, -50). famx(s02, 119, -20). famx(s01, 189, -30). famx(s00, 243, 0).
level(K, Y) :- k(K), Y is 596 - 196 * 0.64 ** (K - 2).
placed(T, X, Y) :- group(T, _, X, Y, _, _).
placed(B, X, Y) :- group(_, B, X, Y0, _, H), Y is Y0 + 2 * H.
placed(C, X, Y) :- mid(T, C, I), group(T, _, X0, Y0, W, H), X is X0 + I * W, Y is Y0 + H.
placed(C, X, Y) :- member_of(C, F, K), famx(F, X, DY), level(K, Y0), Y is Y0 + DY.
placed(F, X, Y) :- famx(F, X, DY), Y is 615 + DY.
at(C, X, Y) :- placed(C, X, Y).
at(D, X, Y) :- placed(C, X0, Y), dual(C, D), C \== D, X is 1000 - X0.
scale(C, S) :- member_of(C, _, K), S is 0.86 ** (K - 2).
% a construction's classes as a Hasse diagram of their own (Post's drawing is inclusion's): a
% class one level above the highest class below it (the page spreads each level out, in the
% left-to-right order of the classes' representatives in Post's drawing)
:- table qheight(_, _, max), qtop(_, max).
qheight(K, A, 0) :- class(K, A), shown(A).
qheight(K, B, H) :- qcover(K, A, B), qheight(K, A, H0), H is H0 + 1.
qtop(K, H) :- qheight(K, _, H).
qlevel(K, R, Y) :- qheight(K, R, H), qtop(K, T), T > 0, Y is 40 + (T - H) * 935 / T.

% ---------------------------------------------------------------- queries
% (asked of the program as it stands: no functions or relations from the page)
% ?- smallest(maj, C), name(C, N).
%    C = d2, N = "D₂".
% ?- smallest(imp, C), name(C, N).
%    C = s0, N = "S₀".
% ?- smallest(t(2, 6), C), name(C, N).
%    C = l0, N = "L₀".
% ?- smallest(dh(3), C), name(C, N).
%    C = s00(3), N = "S₀₀³".
% ?- pol(example(nae3), C), coname(C, N).
%    C = n2, N = "IN₂".
% ?- pol(example(r13), C), coname(C, N).
%    C = i2, N = "II₂".
% ?- pol(example(or(3)), C), coname(C, N).
%    C = s0(3), N = "IS₀³".
% ?- same(minion, m2, C), name(C, N).
%    C = m2, N = "M₂" ;
%    C = s00(2), N = "S₀₀²" ;
%    C = s10(2), N = "S₁₀²".
% ?- same(minion, d1, C), name(C, N).
%    C = d, N = "D" ;
%    C = d1, N = "D₁".
% ?- same(chom, d1, C), name(C, N).
%    C = d1, N = "D₁".
% ?- separates(minion, d2, e2, W).
%    W = quasi_majority.
% ?- complexity(sat, d2, X), cclass(X, N, _).
%    X = nl, N = "NL-complete".
% ?- complexity(pabd, n, X), cclass(X, N, _).
%    X = conp, N = "coNP-complete".
% ?- complexity(pabd, d2, X), complexity(symabd, d2, Y).
%    X = np, Y = np.
% ?- aggregate_all(count, mixed(_, _, _, _), N).
%    N = 0.
% ?- tct(d2, T), tct_name(T, N).
%    T = 4, N = "lattice".
% ?- permutable(s0, N).
%    N = 3.
% ?- jonsson(s10, N).
%    N = 4.
% ?- aggregate_all(count, twins(_, _), N).
%    N = 0.
% ?- aggregate_all(count, clash(_, _, _, _), N).
%    N = 0.
