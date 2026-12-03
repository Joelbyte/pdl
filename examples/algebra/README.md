# Orders and algebra

Ordered structures, drawn as Hasse diagrams (`%! view hasse covers [level] [label] [place]`
in `pdl web`: covers, then optional relations giving each element its level, label or place),
and the clones and co-clones of universal algebra: Post's lattice of the Boolean ones, and a
toolbox for any small structure or algebra.

| file | what |
|---|---|
| `01_divisors.lp` | two small lattices: the divisors of 60 under divisibility, and (with `use(partitions)`) the 15 partitions of {1, 2, 3, 4} under refinement. The rules find the covers, ranks, joins and meets, atoms and join-irreducibles, and check the laws. A failing law comes with a witness: the partitions are not modular, and the rules find a pentagon. Its page is the view `divisors.view`: the Hasse diagram for any n up to 1000 (or the partitions), joins and meets of two elements touched, the laws and a failing law's witness. |
| `02_post.lp` | Post's lattice: every clone of Boolean functions, its base, its co-clone with a relational base, and the lattice modulo pp-interpretations (clone homomorphisms) and pp-constructions (minion homomorphisms). Its page is the view `post.view`: rules, drawn by pdl's view renderer. |
| `03_algebra.lp` | the algebra toolbox: relations Γ or operations F on {0..d-1} (d = 2, 3, 4) - which Maltsev conditions their clone satisfies, what follows (tame congruence types, the complexity of CSP(Γ)), its unary part, subuniverses, congruences, the sizes of its n-ary parts, and a base (of the clone's binary part, or a relational base). Closures in Datalog, polymorphisms by search (`search.py`), each task under a time limit the page's slider sets. Its page is `algebra.view`; for d = 2 it runs `02_post.lp` beside it to name the clone. |
| `04_maltsev/` | strong Maltsev conditions decided by a search in rules: does a relation on {0, 1} or {0, 1, 2} have a ternary polymorphism that is a minority, majority, Maltsev or weak near-unanimity operation? `04_maltsev.lp` groups the operation's entries into classes by the identities; the page, `maltsev.view`, finds the constraint scopes and searches with rules, two classes at a time, showing the search, a witness or the rows that rule one out. `maltsev.pl` is the same problem for any domain, arity and number of relations, run from SWI-Prolog on your own machine (`pdl-swipl examples/algebra/04_maltsev/maltsev.pl`): the GPU builds the problem, CLP(FD) or fastfd searches. |

## Post's lattice in Datalog

Each clone is given by a base. Everything else is derived:

- **Signatures.** Which of Post's properties each function has: 0- and 1-reproducing,
  monotone, self-dual, affine, a disjunction, a conjunction, essentially unary, and its degree
  of 0- and 1-separation. A clone is the set of all functions with its base's properties, so
  C ⊆ D iff C has every property of D. That gives the order, the covers, the dual clones, and
  the smallest clone containing any functions: the meet of their signatures.
- **Co-clones.** The co-clone of relations Γ is Inv(Pol(Γ)), and Pol(Γ) is the largest clone
  whose base preserves Γ. Preservation applies each base function to every choice of Γ's
  tuples, column by column; thresholds of any arity count instead. Each clone's relational base
  is checked the same way: its Pol is the clone again (`tests/test_order.py` checks every finite
  base, and also checks it against brute force in NumPy on all 276 functions of arity up to 3).
- **Quotients.** A construction is inclusion plus collapses (pairs of clones its maps make
  equivalent), each with its reason. The rules close them into a preorder, its classes and
  their covers, and check them against identities the construction's maps keep. An identity
  that holds in C and not in D proves that no map goes from C to D.
  - *pp-constructions* (minion homomorphisms): duality, a constant-free clone with ¬ ≡ its
    idempotent part, every clone with a constant ≡ BF, and M₂ ≡ S₀₀². That yields Bodirsky and
    Vucaj's lattice (2020): 19 classes for k up to 6, an infinite lattice in all.
  - *pp-interpretations* (clone homomorphisms): duality, and four homomorphisms proved in
    `02_post.lp` (affine and essentially unary clones onto their linear parts). No
    classification is known (Barto, Kapytka 2024), so this is the part that is proved. For
    example, D and D₁ stay apart: m(x, ¬x, y) ≈ y and m(x, x, y) ≈ x hold in D, and no
    idempotent clone satisfies both.

- **Congruences**, in the manner of tame congruence theory.
  - *The algebra:* ({0,1}; C) is simple (its only congruences are 0 and 1), and its one prime
    quotient's type comes from its polynomial clone C ∨ I: 1 unary (N, I), 2 affine (L),
    3 Boolean (BF), 4 lattice (M), 5 semilattice (V, E).
  - *The variety it generates:* classified by Maltsev conditions (permutable, n-permutable,
    modular, distributive, Taylor, SD(∧)). Each is a search among the clone's ternary terms, or
    its 3- and 4-ary weak near-unanimity terms for SD(∧); Jónsson and Hagemann–Mitschke chains
    are found as shortest paths, so the least n is known.
  - *Bounds:* these conditions bound typ{HSP(A)}, and A's own type is in it.
  - *What the search finds:* the S₀ and S₀₂ families and their duals are 3-permutable but not
    permutable (as implication algebras are); x∧(y∨z) (S₁₀) generates a congruence-distributive
    variety (Jónsson n = 4) with no near-unanimity term (allowed, as its co-clone is not finitely
    generated).
  - *The checks:* the tests check each condition against what is known of two-element algebras.

- **Complexity.** How hard problems over a finite Γ are, by Pol(Γ), each classification as
  conditions on the clone:

  | problem | classification | source |
  |---|---|---|
  | SAT(Γ) | trivial (a constant), coNLOGTIME (S₀₂ ⊆ C ⊆ R₂ and dual), L (D₁, D), NL (D₂, M₂, IHS-B), ⊕L (L₂, L₃), P (E₂, V₂), NP (I₂, N₂) | Allender, Bauland, Immerman, Schnoor, Vollmer 2009 |
  | #SAT(Γ) | FP if affine (L₂ ⊆ C), else #P-complete | Creignou, Hermann 1996 |
  | QBF(Γ) | P if C contains ∧, ∨, majority or minority, else PSPACE-complete | Schaefer 1978; Creignou, Khanna, Sudan 2001 |
  | SURJ-SAT(Γ) | the same four cases in P (constants do not help), else NP-complete | Creignou, Hébrard 1997 (Bodirsky, Kára, Martin 2012) |
  | P-ABD(Γ) | P (essentially negative, width-2 affine, dual Horn, 1-valid affine, definite Horn), NP (bijunctive, affine, Horn), coNP (1-valid), Σ₂P | Nordh, Zanuttini 2008, Table 3, PosTerms |
  | SYM-ABD(Γ) | P (implicative, essentially negative, affine, definite Horn), NP (bijunctive, Horn, dual Horn), Σ₂P | Nordh, Zanuttini 2008, Table 3, PosTerms |

  - *Constructions:* SAT's complexity is kept by pp-interpretations and pp-constructions. The
    rules check that every class of both constructions has one complexity, so under them the
    page offers SAT alone.
  - *Quotient drawings:* each construction's quotient is drawn as a Hasse diagram of its own.
    Each class is one level above the highest class it covers (levels from the program), and
    each level is spread out in the left-to-right order of Post's drawing.

The page is a *view* (`post.view`, see docs/pages.md): Datalog rules that include `02_post.lp`
and derive the scene (the clones as nodes, their covers as edges, the panels' lines, buttons and
tags), with the state (the construction shown, the clone touched, the questions) changed by
`add`/`del` rules on events. Nothing in it is JavaScript; `pdl/web/static/view.js`, which knows no
app, draws the scene in the manner of a PLATO IV terminal: orange plasma vectors on black, in a
512 × 512 panel, rendered at the screen's resolution (sharp full screen).
- **The drawing:** symmetric under duality (0 ↔ 1): the program places the left half and the
  axis, and the right half is their mirror image. The self-dual clones (BF, R₂, M, M₂, D, L, N,
  I, …) are on the axis. Each group is drawn together: R, M, V, E and I as diamonds, L₀ L₃ L₁ as
  a fan, D and N as straight chains. A cover that would pass through a clone is drawn as a curve
  (the page picks the smallest bend that clears every clone, on the side with fewer crossings).
- **The infinite chains:** level k of S₀ᵏ, S₀₂ᵏ, S₀₁ᵏ, S₀₀ᵏ (and their duals) is a diamond, and
  the levels descend towards their limits' diamond (k = 2..4 drawn, then ⋮).
- **A clone touched:** its base, its co-clone and relational base, its properties and the
  identities it satisfies, and its congruences: the type of 0 ≺ 1, the variety's conditions,
  and typ{HSP(A)}.
- **The COMPLEXITY panel:** colours and shapes every clone by its class for a problem (easy
  classes round and warm, harder ones sharper and redder), with a legend and the source.
- **The SHOW lens:** draws every clone's type in its node, or lights the clones whose varieties
  satisfy a condition.
- **Questions:** a truth table gives the clone it generates; a relation's tuples give the
  co-clone they generate.
- **The three construction buttons:** every clone glides to its class, and merged classes flash.

## The algebra toolbox (`03_algebra/`)

Enter relations Γ (a structure) or operations F (an algebra), or pick one of the presets; the
page finds what it can about the clone - Pol(Γ), or Clo(F) - cheap things first, each task under a
time limit you drag. BUILD takes a relation or an operation as a grid of cells, or written out
(TYPE IT): `{001, 010, 100}`, `{00->0, 01->1, 10->1, 11->0}`. The domain D = {0, .., d-1} (d ≤ 4) is
the input's: one more than the largest value of the relations, or the domain the operations'
tables cover - every operation of F on the same one, and total on it.

**Two halves.** The question has a dual answer on each side of the Galois connection, and each
side gets the tool that suits it:

- *Operations: closures, in Datalog.* The n-ary part of Clo(F) restricted to a set S of n-tuples is
  the subpower of A^S generated by the n projections (the lemma behind the Galois connection:
  Geiger 1968; Bodnarchuk, Kaluzhnin, Kotov, Romov 1969). The rules apply each operation
  coordinatewise to every choice of elements until nothing new appears (`q1`..`q3`, a chunk of
  coordinates at a time through the operation's tables on chunks; an element is two integers). A
  condition reads only its own patterns: a Maltsev term, the tuples (a,a,b) and (a,b,b). Jónsson,
  Gumm and Hagemann-Mitschke chains are shortest paths over the closure of the ternary patterns,
  as `02_post.lp` finds them over all Boolean functions: the least n at once, and a no that is a
  proof. Clone membership is EXPTIME-complete (Bergman, Juedes, Slutzki 1999; for a fixed algebra:
  Kozik 2008), so some closures are large: that is what the time limit is for.
- *Relations: search, in Python* (`search.py`, an external predicate). A polymorphism satisfying
  identities is a solution of the indicator problem - a constraint problem over the operation's
  table, m^n scopes for an n-ary symbol and a relation of m tuples, deduplicated by the classes
  the identities make - searched depth first with generalized arc consistency. A search stops at
  its first solution, which a set-at-a-time evaluation cannot do.

The identities themselves are data (`idv/6`, `idt/7`, each argument list an integer of base-10
digits naming variables) expanded by rules into fixed and equal entries (`fixe/4`, `eqe/5`): the
closure checks its elements against them and the search gets them as its constraints. The two
halves are tested against each other on Post's lattice (`tests/test_algebra.py`): for every Boolean
clone with a finite relational base, Clo(its base) and Pol(its relational base) answer every task
alike.

**The conditions** (the diagram, strong ones high): constant, semilattice, width 1, majority,
minority, Maltsev, arithmetical (a Pixley term), near-unanimity (arities 3..5), few subpowers (edge
terms; Berman, Idziak, Marković, McKenzie, Valeriote, Willard 2010), n-permutable, CD, CM, SD(∧)
(weak near-unanimity w3, w4 with w3(y,x,x) ≈ w4(y,x,x,x): Kozik, Krokhin, Valeriote, Willard 2015),
Taylor (an idempotent 4-ary Siggers term: Kearnes, Marković, McKenzie 2014), and the height-1 ones
a core does not change: bounded width (quasi weak near-unanimity) and "CSP in P" (a quasi Siggers
operation s(a,r,e,a) ≈ s(r,a,r,e): Barto, Opršal, Pinsker 2018). Width 1 is a homomorphism from
the power structure P(Γ) to Γ (Feder, Vardi 1998; Dalmau, Pearson 1999), searched directly.

**What follows.** The rules close the implications both ways - a condition found lights the
weaker ones, a condition refuted dims the stronger - and add the theorems that combine them: CM and
SD(∧) give CD; an edge term and CD give an NU term (Kazda, Zhuk); for relations - finitely related
clones - CD gives an NU term (Barto 2013) and CM few subpowers (Barto 2018); for a core, the quasi
conditions and the idempotent ones coincide. The node shows how it was decided: computed (filled),
followed (a halo), still open, or timed out; a search that found none up to some arity or length
says so. The tame congruence types of the variety (Hobby, McKenzie 1988, Ch. 9): omitting 1 is
Taylor, omitting 1 and 2 is SD(∧), omitting 1, 4 and 5 is n-permutability; CM omits 5. The
complexity of CSP(Γ) as its bounds are proved, each with its source: in P with a quasi Siggers
operation (Bulatov 2017; Zhuk 2020), NP-complete without (Bulatov, Jeavons, Krokhin 2005); bounded
width by (2,3)-consistency (Barto, Kozik 2014; Barto 2016); NL with a near-unanimity polymorphism
(Barto, Kozik, Willard 2012; majority: Dalmau, Krokhin 2008); L with a Maltsev polymorphism and
bounded width (Dalmau, Larose 2008); Mod_p L-hard without bounded width, and NL-hard for a core that
is not n-permutable (Larose, Tesson 2009). #CSP(Γ) is #P-complete without a Maltsev polymorphism
(Bulatov, Dalmau 2007). For operations F, the complexity is that of every finite Γ ⊆ Inv(F) - and
the hardness that of one such Γ: the free algebra on four generators, as a relation, whose
polymorphisms' 4-ary part is Clo(F)'s.

**Bounds.** Freese and Valeriote (2009) bound a Jónsson or Gumm chain by 2m - 2 and
n-permutability by m, where m = |Clo^(2)| (the page shows it). The least arity of a near-unanimity
term is not bounded by |D| (it is unbounded already on two elements), so the page says "none up to
arity 5" and lets the theory finish the job where it can.

**A base.** For relations: a generating set of Pol(Γ)'s binary part, a generator at a time - of the
binary polymorphisms the generators so far do not generate, the eight most promising (idempotent,
more values) are each closed over with them, in parallel, and the one that generates most is
kept. Only the binary part: a base of the whole clone may need higher arities, and Pol(Γ) need not
be finitely generated at all (Tardos 1986: on eight elements). What is true of arity is the
co-clone's side: a relation with m tuples is pp-definable from Γ iff Pol(Γ)'s m-ary part preserves
it (Jeavons, Cohen, Gyssens 1999) - which is how the subuniverses are found. For operations: the
binary invariant relations and the ∩-irreducible ones, Γ₂; if Pol(Γ₂) has as many binary
operations as Clo(F), they agree up to arity 2, and with a majority term Γ₂ is a relational base
(Baker, Pixley 1975). For d = 2, Post's lattice (`02_post.lp`, beside) names the clone, its base,
its co-clone and relational base, and decides every condition exactly.

**Time.** Each task runs in a program beside the view (the same program, `work`) with
`time_limit(work, Ms)` (pdl's, below): the slider sets Ms from 0.1 s to 30 s, a task past it is
reported timed out, and a longer limit runs what timed out again. Such a run goes on in the
background, outside the server's lock: the page stays live, and a new structure cancels it.

What it does not do yet: types 3, and 4 apart from 5, are not decided (SD(∨) and omitting {1, 5}
are not strong Maltsev conditions); FO-definability (Larose, Loten, Tardif 2007), counting beyond
the Maltsev test (strong balance: Dyer, Richerby 2013), QCSP (Zhuk, Martin 2020); the function side
for d = 4 reads at most 56 coordinates, so a 4-ary Siggers term there is "too large".
