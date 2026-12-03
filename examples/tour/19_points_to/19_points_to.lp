% 19 - A real-world analysis: context-sensitive points-to (Doop style)
%
% Which objects can each variable of a Java program point to? Doop's analyses are
% Datalog; their precision comes from contexts: a method is analysed separately per
% call site (k-call-site sensitivity), and an object per allocation context (heap
% context). Contexts are lists of call sites here, cut to their k most recent ones by
% take/3, so k is a parameter (Doop generates one program per k with fixed-width
% columns instead; bench/results_paradigms.md compares the two encodings).
%
% The program analysed:
%
%   class Box { Object f;
%               void set(Object v) { this.f = v; }
%               Object get() { return this.f; } }
%   class Factory { Box make() { return new Box(); } }          // allocation h_made
%   main() { Box b1 = new Box(); Box b2 = new Box();             // h_box1, h_box2
%            Object a = new A(); Object c = new C();             // h_a, h_c
%            b1.set(a);   /* s1 */      b2.set(c);   /* s2 */
%            Object x = b1.get();  /* s3 */  Object y = b2.get();  /* s4 */
%            Factory fac = new Factory();                        // h_fac
%            Box p = fac.make();  /* s5 */   Box q = fac.make();  /* s6 */
%            p.set(a);    /* s7 */      q.set(c);    /* s8 */
%            Object u = p.get();   /* s9 */  Object w = q.get();  /* s10 */
%            Object z = x; }

k(2).     % call-site depth: 0 = context-insensitive; try 0, 1, 2 (then C-c C-b again)
h(1).     % heap-context depth: 0 merges the two boxes made by make()
len(0). len(1). len(2).

entry(main).
alloc(b1, h_box1, main). alloc(b2, h_box2, main). alloc(a, h_a, main). alloc(c, h_c, main).
alloc(fac, h_fac, main). alloc(make_r, h_made, fac_make).
htype(h_box1, box). htype(h_box2, box). htype(h_made, box). htype(h_a, a). htype(h_c, c).
htype(h_fac, factory).
lookup(box, set, box_set). lookup(box, get, box_get). lookup(factory, make, fac_make).
this(box_set, set_this). formal(box_set, 1, set_v). store(set_this, f, set_v).
this(box_get, get_this). load(get_r, get_this, f). ret(box_get, get_r).
this(fac_make, make_this). ret(fac_make, make_r).
vcall(s1, b1, set, main). actual(s1, 1, a).    vcall(s2, b2, set, main). actual(s2, 1, c).
vcall(s3, b1, get, main). callret(s3, x).      vcall(s4, b2, get, main). callret(s4, y).
vcall(s5, fac, make, main). callret(s5, p).    vcall(s6, fac, make, main). callret(s6, q).
vcall(s7, p, set, main). actual(s7, 1, a).     vcall(s8, q, set, main). actual(s8, 1, c).
vcall(s9, p, get, main). callret(s9, u).       vcall(s10, q, get, main). callret(s10, w).
move(z, x).

% pt(V, C, H, HC): in context C, variable V may point to object H made in context HC
reach(M, []) :- entry(M).
pt(V, C, H, HC) :- alloc(V, H, M), reach(M, C), hctx(C, HC).
pt(To, C, H, HC) :- move(To, From), pt(From, C, H, HC).
pt(To, C, H, HC) :- load(To, B, F), pt(B, C, BH, BHC), hpt(BH, BHC, F, H, HC).
hpt(BH, BHC, F, H, HC) :- store(B, F, From), pt(B, C, BH, BHC), pt(From, C, H, HC).
dispatch(I, C, M, H, HC) :- vcall(I, R, S, _), pt(R, C, H, HC), htype(H, T), lookup(T, S, M).
calls(I, C, M) :- dispatch(I, C, M, _, _).
callee(I, C, M, C2) :- calls(I, C, M), push(I, C, C2).
reach(M, C2) :- callee(_, _, M, C2).
pt(This, C2, H, HC) :- dispatch(I, C, M, H, HC), push(I, C, C2), this(M, This).
pt(F, C2, H, HC) :- callee(I, C, M, C2), actual(I, K, A), formal(M, K, F), pt(A, C, H, HC).
pt(V, C, H, HC) :- callee(I, C, M, C2), callret(I, V), ret(M, R), pt(R, C2, H, HC).

% contexts: a call at I pushes I and keeps the k most recent sites; heap contexts keep h
ctx(C) :- reach(_, C).
ctx(C) :- ctx([_|C]).
push(I, C, [I|T]) :- calls(I, C, _), k(K), K1 is K - 1, take(K1, C, T).
hctx(C, HC) :- ctx(C), h(N), take(N, C, HC).
take(0, C, []) :- ctx(C).
take(N, [], []) :- len(N), N > 0.
take(N, [X|C], [X|T]) :- ctx([X|C]), len(N), N > 0, N1 is N - 1, take(N1, C, T).

vpt(V, H) :- pt(V, _, H, _).      % context-insensitive view of the result

% the picture (pdl web): the points-to graph - variables to the objects they may point to,
% and objects to the objects their fields may hold
%! view graph vpt field shown=vpt,field nodes=object layout=columns
%! app 19_points_to.view
object(H) :- htype(H, _).
field(B, H) :- hpt(B, _, _, H, _).

% the call-site contexts separate set() for b1 and b2: x sees only a, y only c
% ?- vpt(x, H).
%    H = h_a.

% ?- vpt(y, H).
%    H = h_c.

% the heap contexts separate the two boxes made by make(): u sees only a
% ?- vpt(u, H).
%    H = h_a.

% the parameter v of Box.set, per context
% ?- pt(set_v, C, H, _).
%    C = [s1], H = h_a ;
%    C = [s2], H = h_c ;
%    C = [s7], H = h_a ;
%    C = [s8], H = h_c.

% ?- aggregate_all(count, pt(_, _, _, _), N).
%    N = 32.
