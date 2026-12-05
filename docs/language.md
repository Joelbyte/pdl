# The pdl language

This file is the definition of pdl's language and of the tools' built-in commands. Every
construct has an entry here. The reference appendix of the manual is generated from it
(`python docs/build.py`), and the tests run every example in it (`tests/test_reference.py`).
To add something to the language, add its entry here.

Conventions of this file, which the generator relies on:
- `##` starts a section and `###` an entry.
- A code block marked `syntax` is grammar. In grammar, `[x]` is optional, `x ...` repeats,
  `a | b` is a choice, and other words are placeholders.
- A code block marked `pdl` is an example program. Under a query `% ?- goal.` the lines
  starting with `%    ` are the toplevel's answer, and the tests check it
  (`python tests/test_reference.py --write` fills the answers in).
- Other code blocks (`sh`, `text`) are shown, not run.
- Tables, lists, `code`, **bold** and *emphasis* are plain Markdown.

## Lexical structure

pdl reads programs as SWI-Prolog does: the same tokens, the same terms, the same operators.
What is read is then restricted to pdl's language (see Programs and Body literals).

### Characters and layout

A program is UTF-8 text. Spaces, tabs and newlines separate tokens and are otherwise
ignored. Clauses end with a full stop: a `.` followed by layout, `%` or the end of the text.

### Comments

```syntax
% text to the end of the line
/* text, over any number of lines */
```

A comment that starts `%!` is a hint for `pdl web` (see Page hints). A comment of the form
`% ?- goal.` is a query that the toplevel, the tests and `pdl web` answer (see Queries in
program files).

### Atoms

```syntax
atom ::= lowercase letter, then letters, digits and _
       | ' characters '
       | symbol characters (+ - * / \ ^ < > = ~ : . ? @ # & $)
       | [] | {} | ! | ;
```

An atom names a predicate or is a symbol constant: `edge`, `max_flow`, `'New York'`, `+`.
In a quoted atom, `''` is a quote and backslash escapes are as in Prolog (`\n`, `\t`, `\\`,
`\'`, `\x41\`). `'abc'` and `abc` are the same atom. There are no reserved words: operator
names such as `mod`, `in` and `not` are atoms too.

```pdl
city('New York'). city(paris).
% ?- city(X).
%    X = 'New York' ;
%    X = paris.
```

### Variables

```syntax
variable ::= uppercase letter or _, then letters, digits and _
```

A variable is local to its clause. `_` alone is anonymous: each occurrence is a new
variable. Other names that start with `_` are ordinary variables.

### Numbers

```syntax
integer ::= digits  |  0'character  |  0x hexdigits  |  0o octdigits  |  0b bits
float   ::= digits . digits [e [+|-] digits]  |  digits e [+|-] digits
```

Integers are -2^61 <= n < 2^61 (Prolog's are unbounded). `0'a` is the character code of `a`
(97); digits may be grouped with `_` (`1_000_000`). Floats are stored as 32-bit floats
(float32), on the CPU and on the GPU alike. A literal with an exponent is a float: `1e3` is
`1000.0`. A minus sign directly before a number makes it negative (`-3`, `-1.5`).

```pdl
n(7). n(-3). n(0'a). n(0x10). f(0.25). f(-1.5). f(2e3).
% ?- n(N).
%    N = -3 ;
%    N = 7 ;
%    N = 16 ;
%    N = 97.
% ?- f(F).
%    F = -1.5 ;
%    F = 0.25 ;
%    F = 2000.0.
```

### Strings

```syntax
string ::= " characters "   |   ` characters `
```

A double-quoted string is a string, as in SWI-Prolog 7: a value of its own type, not an
atom (`"abc" == abc` fails; see Values). The directive
`:- set_prolog_flag(double_quotes, codes).` (or `chars`, `atom`) makes later strings lists
of character codes (or of one-character atoms, or atoms), as in ISO Prolog. A back-quoted
string is a list of codes.

### Operators

Terms are written with operators as in Prolog: `X - 1`, `\+ p(X)`, `a :- b`. These are the
operators, with their priorities and types; `:- op(Priority, Type, Name).` adds one (or,
with priority 0, removes one).

| priority | type | operators |
|---|---|---|
| 1200 | xfx | `:-` `-->` |
| 1200 | fx | `:-` `?-` |
| 1150 | fx | `dynamic` `discontiguous` `multifile` `table` `initialization` |
| 1105 | xfy | `\|` |
| 1100 | xfy | `;` |
| 1050 | xfy | `->` `*->` |
| 1000 | xfy | `,` |
| 900 | fy | `\+` `not` |
| 700 | xfx | `=` `\=` `==` `\==` `<` `>` `=<` `>=` `=:=` `=\=` `is` `@<` `@>` `@=<` `@>=` `=..` `in` `notin` `subset` `!=` `<=` and clpfd's `#=` ... |
| 600 | xfy | `:` |
| 500 | yfx | `+` `-` `\/` `/\` `\` `xor` |
| 450 | xfx | `..` |
| 400 | yfx | `*` `/` `//` `div` `mod` `rem` `<<` `>>` |
| 200 | xfx | `**` |
| 200 | xfy | `^` |
| 200 | fy | `-` `+` `\` |

`!=` and `<=` are older pdl spellings of `\=` and `=<`; `\` between two sets is their
difference. The other punctuation: `( )` for arguments and grouping, `[ ]` and `|` for
lists, `{ }` for sets, `.` to end a clause.

### Reading pdl with SWI-Prolog

A pdl program written with Prolog's spellings is a text SWI-Prolog can read
(`read_term/2`): `\=`, `=<`, `\+`, `:-` directives, linear constraints in braces,
clpfd's comparisons after `:- use_module(library(clpfd)).`, tabled aggregates, and, for the set operators SWI-Prolog
does not have, `:- op(450, xfx, ..).` (and `in`, `notin`, `subset`, binary `\`) lines,
which pdl reads too. `python -m pdl.migrate --prolog FILE ...` rewrites a program into these
spellings, a pass at a time, keeping a pass only if the program parses to the same rules
after it; `tests/swi_read.pl` checks a file with SWI-Prolog.

## Programs

### Facts

```syntax
atom .
```

A fact states that a tuple is in a relation. Arguments are constants, ground compound terms,
lists and sets. As in Prolog, an argument is never evaluated: `size(3 + 4)` holds the term
`3 + 4`, not the number 7.

```pdl
edge(a, b). edge(b, c).
size(3 + 4).
% ?- size(N).
%    N = 3+4.
```

### Rules

```syntax
head :- goal, ..., goal .
```

A rule derives its head for every binding of its variables that makes all body goals
true. The rules and facts of a predicate are read as a disjunction. A head argument may be
an arithmetic expression over body variables. A goal is a body literal (see Body literals),
`true`, a disjunction `(Goal ; Goal)`, or a negation `\+ Goal`.

```pdl
edge(a, b). edge(b, c). edge(c, d).
path(X, Y) :- edge(X, Y).
path(X, Z) :- path(X, Y), edge(Y, Z).
next(X, N) :- edge(X, _), N = 1, X \= d.
% ?- path(a, X).
%    X = b ;
%    X = c ;
%    X = d.
```

### Predicates and atoms

```syntax
atom ::= identifier  |  identifier ( term, ..., term )  |  identifier ( term, ...; term, ... )
```

A predicate is a name and an arity: `edge/2`. The same name with two arities is two
predicates, as in Prolog. An atom without arguments is propositional: `ready`,
`ready :- p(1).`

```pdl
edge(a, b). edge(b, c).
path(X, Y) :- edge(X, Y).
path(X, Z) :- edge(X, Y), path(Y, Z).
path(X, Y, [X, Y]) :- edge(X, Y).
path(X, Z, [X | P]) :- edge(X, Y), path(Y, Z, P).
% ?- path(a, X).
%    X = b ;
%    X = c.
% ?- path(a, c, P).
%    P = [a, b, c].
```

### Disjunction

```syntax
( goal, ... ; goal, ... )
```

A disjunction in a body splits the rule into one rule per alternative, as Prolog reads it.

```pdl
p(1). p(2). p(3).
odd(X) :- p(X), (X = 1 ; X = 3).
% ?- odd(X).
%    X = 1 ;
%    X = 3.
```

### What is not in the language

pdl is pure: its programs have no control and no side effects. The cut `!`, if-then-else
(`->`, `*->`), `call/1` with a variable goal, `catch/3`, and input and output are refused
with an error. A query in a program file is written as a comment (`% ?- goal.`), not as a
`?-` clause. A rule that needs if-then-else is written as one clause per case, with the
condition and its negation.

### Safety

Every variable of a rule must be bound: by a positive body atom, by `X = t` or `X is E`
whose other variables are bound, or (in a rule that takes a term apart) by an equation with
a bound compound term. Variables of negated atoms and of comparisons must be bound
elsewhere. A rule that breaks this is refused with an error naming the variable.

### Unknown procedures

As in Prolog, a rule that calls a predicate with no rules and no facts is an error when the
program runs: `Unknown procedure: p/2`. A predicate whose facts come later (from the
toplevel's `assert/1`, from `library(gpu)` or from the Python API) is declared with
`:- dynamic p/2.` (The Python API's `Engine(..., unknown="fail")` makes such predicates empty
instead.)

### Queries in program files

```syntax
% ?- literal, ..., literal.
%    answer line
```

A comment that is a query documents the program. The toplevel answers it when asked, the
tests check the answer lines written under it, and `pdl web` lists it on the page with a
mark when the answer is still the one written.

## Values

### Types of values

| type | written | notes |
|---|---|---|
| integer | `0`, `42`, `-7` | -2^61 <= n < 2^61 |
| float | `0.5`, `-1.5`, `2e3` | float32, signed |
| atom | `edge`, `'New York'`, `[]` | identifiers |
| string | `"New York"` | text that is not an atom |
| compound term | `f(a, 1)`, `point(X, Y)` | ground when stored |
| list | `[]`, `[a, b]`, `[H\|T]` | compound terms with functor `[\|]` |
| set | `{}`, `{1, 3}`, `{2..5}` | sets of integers 0..60, stored as integers |

Every column of a relation holds one id per value. Facts, rules and the engine treat all
types alike: any value can be joined on, compared, negated over and aggregated by.

### Equality and order

`=` is structural, as in Prolog: `3` is not `3.0`, `f(1)` is `f(1)`. `<`, `>`, `=<` and
`>=` compare numbers (an integer and a float numerically too); with an atom or a term they
fail. `@<`, `@>`, `@=<`, `@>=`, `==`, `\==` and `compare/3` use SWI-Prolog's standard order
of terms: numbers < atoms < strings < compound terms; numbers by value (`1.0` before `1`),
atoms and strings alphabetically, compound terms by arity, then name, then arguments.

```pdl
v(1). v(3). w(2.5). n(bob). n(alice). n("carol").
small(X) :- v(X), w(Y), X < Y.
before(X, Y) :- n(X), n(Y), X @< Y.
% ?- small(X).
%    X = 1.
% ?- before(X, Y).
%    X = alice, Y = "carol" ;
%    X = alice, Y = bob ;
%    X = bob, Y = "carol".
```

### Float columns

A column that can hold a float (from facts, float constants, or arithmetic with a float)
holds only floats: integers stored in it become floats. The type tests below see the stored
value.

```pdl
w(1). w(0.5).
% ?- w(X).
%    X = 0.5 ;
%    X = 1.0.
```

### Type tests

```syntax
integer(X)   float(X)   number(X)   atom(X)   string(X)   atomic(X)   compound(X)
```

A type test is a body literal that holds when the bound value has the type. `atom` holds
for atoms (`[]` too), `string` for strings, `atomic` for atoms, strings and numbers,
`number` for integers and floats, `compound` for compound terms and non-empty lists.
`callable/1`, `is_list/1`, `ground/1` and `nonvar/1` are built-in predicates (every stored
value is ground; `var/1` would never hold).

```pdl
v(1). v(x). v(f(1)). v([a]).
c(X) :- v(X), compound(X).
a(X) :- v(X), atom(X).
% ?- c(X).
%    X = [a] ;
%    X = f(1).
% ?- a(X).
%    X = x.
```

## Body literals

### Positive atoms

A body atom is true for the bindings that match a tuple of its relation. Constants and
repeated variables in it are selections: `edge(X, X)` matches loops.

### Negation

```syntax
\+ goal   |   not goal
```

A negated goal holds when the goal has no solution, as Prolog's negation as failure. Its
variables must be bound by the other goals (an anonymous `_` in it, and any variable that
occurs only inside it, is local to the negation). The negation of a conjunction or of a
disjunction is the negation of an auxiliary predicate defined by it. Negation must be
stratified: a predicate cannot depend on its own negation, except through stage-indexed
recursion.

```pdl
node(a). node(b). node(c). edge(a, b).
isolated(X) :- node(X), \+ edge(X, _), \+ edge(_, X).
leaf(X) :- node(X), \+ (edge(X, Y), Y \= X).
% ?- isolated(X).
%    X = c.
% ?- leaf(X).
%    X = b ;
%    X = c.
```

### Unification

```syntax
term = term   |   term \= term   |   term == term   |   term \== term
```

As in Prolog, `=` unifies terms and never evaluates: `P = K - V` makes the pair `K-V`. One
side bound binds the variables of the other; with a compound term it builds the term (its
arguments bound), takes it apart (the term bound: rows of another shape drop out) or
compares (both bound). `\=` holds when the two sides differ. (`!=` is pdl's spelling of
`\=`; on ground values `==` and `\==` are `=` and `\=`.)

```pdl
a(k, 1). a(j, 2).
pair(P) :- a(K, V), P = K - V.
% ?- pair(P).
%    P = j-2 ;
%    P = k-1.
```

### Evaluation and arithmetic comparison

```syntax
X is E      E =:= E   E =\= E   E < E   E =< E   E > E   E >= E      E #= E  (and #<, ...)
```

`X is E` evaluates `E` and unifies `X` with the value. `=:=` and `=\=` compare numbers (`1 =:= 1.0`
holds), and so do `<`, `=<` (also written `<=`), `>` and `>=`: both sides are evaluated. A
variable in an arithmetic comparison must be bound elsewhere.

Unlike Prolog, `is` is also solved for one unbound variable that occurs once under `+` and
`-`: `I0 is I - 1` with `I0` bound binds `I` to `I0 + 1`. clpfd's `#=` says the same with both
sides expressions (`I0 #= I - 1`), and `#<`, `#=<`, `#>`, `#>=`, `#\=` compare as `<` ... do. A
union of disjoint sets is undone too: with `I notin A` (or `A /\ S =:= 0`) in the body,
`B is A \/ {I}` with `B` bound binds `A` to `B \ {I}`, and fails unless `I in B`.

```pdl
n(5).
prev(I) :- n(I0), I0 is I - 1.
% ?- prev(I).
%    I = 6.
```

## Arithmetic

### Arithmetic operators

| function | meaning |
|---|---|
| `A + B`, `A - B`, `A * B`, `-A` | integers if both are integers, else float32 |
| `A / B` | division, always a float (as in ISO): `7 / 2` is `3.5`, `6 / 2` is `3.0` |
| `A // B`, `A div B`, `A rem B`, `A mod B` | integer division and remainder |
| `min(A, B)`, `max(A, B)`, `abs(A)`, `sign(A)` | of either type |
| `A ^ B` | power: an integer for integers (`2 ^ 10` is 1024), else a float |
| `A ** B`, `sqrt`, `exp`, `log`, `log(B, X)`, `log2`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2(Y, X)`, `atan(Y, X)`, `sinh` ... | float32 |
| `floor`, `ceiling`, `round`, `truncate`, `integer` | to an integer (`round(2.5)` is 3) |
| `float`, `float_integer_part`, `float_fractional_part` | to a float |
| `gcd(A, B)`, `A << B`, `A >> B`, `A xor B`, `msb(A)`, `A /\ B`, `A \/ B` | on integers (bits) |
| `pi`, `e`, `epsilon`, `max_tagged_integer` | constants |

The operators bind as in Prolog (see Operators): `*`, `/`, `//`, `div`, `mod`, `rem` tighter
than `+` and `-`, `**` and `^` tighter still. Arithmetic is evaluated by `is` and in the
comparisons, never by `=` or in arguments. `random`, `cputime` and other impure functions are
refused.

```pdl
a(7, 2).
r(S, D, M, Q, L) :- a(X, Y), S is X - Y, D is X div Y, M is X mod Y, Q is X / Y, L is min(X, Y) * 10.
% ?- r(S, D, M, Q, L).
%    S = 5, D = 3, M = 1, Q = 3.5, L = 20.
```

### Failing arithmetic

An arithmetic term fails, and with it the rule instance, when an integer result would leave
the range (integers never wrap around), a float result is not finite (`sqrt(-1.0)`), a
divisor is 0, an integer function gets a float, or an operand is not a number. Unlike Prolog,
a failing term is not an error: the binding simply has no result.

```pdl
a(1). a(5). s(abc).
d(X, Y) :- a(X), Y is X - 3.
e(Y) :- s(X), Y is X + 1.
% ?- d(X, Y).
%    X = 1, Y = -2 ;
%    X = 5, Y = 2.
% ?- e(Y).
%    false.
```

## Sets

### Set values

```syntax
{}   |   { term, ..., term }   |   { term .. term }
```

A set is a set of integers 0..60, stored as the integer whose bits are its elements: it is
printed that way, and it is a value like any integer (a key, joined on, aggregated by).
`{A..B}` is the range A to B. Constant sets may appear in facts.

```pdl
s({1, 3}).
% ?- s(S).
%    S = 10.
```

### Set operations

| operation | meaning |
|---|---|
| `S \/ T` | union |
| `S /\ T` | intersection |
| `S \ T` | difference |
| `card(S)` | the number of elements |
| `min(S)`, `max(S)` | the least and the greatest element (fails on `{}`) |
| `X in S`, `X notin S` | membership tests |
| `S subset T` | inclusion test |

```pdl
s({1, 3}).
t(U, N, L) :- s(S), U is S \/ {5}, N is card(U), L is max(U).
in3 :- s(S), 3 in S.
% ?- t(U, N, L).
%    U = 42, N = 3, L = 5.
% ?- in3.
%    true.
```

## Compound terms and lists

### Compound terms

```syntax
identifier ( term, ..., term )
```

A ground compound term is a value. It is interned like a symbol: one id per distinct term,
so a column of terms joins and compares like any other column. In a rule, a compound term
with variables stands for an equation that builds or takes apart terms (see Equations).

```pdl
item(1). item(2).
pair(f(X, g(X))) :- item(X).
first(X) :- pair(f(X, _)).
% ?- first(X).
%    X = 1 ;
%    X = 2.
```

### Lists

```syntax
[]   |   [ term, ..., term ]   |   [ term, ..., term | term ]
```

Lists are compound terms built from `[]` and `[H|T]`, as in Prolog.

```pdl
l([a, b, c]).
suffix(L) :- l(L).
suffix(T) :- suffix([_|T]).
size([], 0).
size(T, N) :- suffix(T), T = [_|R], size(R, M), N is M + 1.
% ?- size([a, b, c], N).
%    N = 3.
```

### Termination with terms

A rule that builds ever larger terms has no finite model. Evaluation stops after a number
of iterations (10,000 by default; `--max-iterations`, the toplevel flag `max_iterations`)
with an error that names the terms that keep growing. Demand-driven evaluation, where a
query's bindings bound the terms, makes many such programs finite.

## Built-in predicates

SWI-Prolog's pure built-in predicates, computed on the host, once per distinct input, for
every row that has that input. A program's own predicate of the same name and arity wins.

| group | predicates |
|---|---|
| numbers | `between/3`, `succ/2`, `plus/3` |
| lists | `length/2`, `member/2`, `memberchk/2`, `append/3`, `reverse/2`, `nth0/3`, `nth1/3`, `last/2`, `select/3`, `msort/2`, `sort/2`, `sort/4`, `keysort/2`, `list_to_set/2`, `sum_list/2`, `max_list/2`, `min_list/2`, `max_member/2`, `min_member/2`, `numlist/3`, `subtract/3`, `intersection/3`, `union/3`, `delete/3`, `pairs_keys_values/3`, `pairs_keys/2`, `pairs_values/2`, `is_list/1` |
| atoms | `atom_length/2`, `atom_concat/3`, `sub_atom/5`, `atom_chars/2`, `atom_codes/2`, `char_code/2`, `atom_number/2`, `number_codes/2`, `number_chars/2`, `upcase_atom/2`, `downcase_atom/2`, `term_to_atom/2` |
| strings | `string_concat/3`, `string_length/2`, `string_chars/2`, `string_codes/2`, `string_code/3`, `string_to_atom/2`, `atom_string/2`, `number_string/2`, `term_string/2`, `string_lower/2`, `string_upper/2`, `sub_string/5`, `split_string/4`, `text_concat/3`, `atomics_to_string/2`, `atomic_list_concat/2,3` |
| terms | `functor/3`, `arg/3`, `=../2`, `copy_term/2`, `compare/3`, `callable/1`, `ground/1`, `nonvar/1` |

A built-in predicate runs when the arguments one of its modes needs are bound (`length(L,
N)`: L; `append(X, Y, Z)`: X and Y, or Z; `between(L, H, X)`: L and H), and binds the others,
one row per solution. A built-in does not evaluate arithmetic, as in Prolog: in
`between(-R, R, X)` the bound `-R` is the term `-(R)`, an error naming the line (write
`N is -R, between(N, R, X)`); so for `succ/2`, `plus/3` and `numlist/3`. A rule in which no mode of a call is ever bound is an instantiation
error, as calling it would be in Prolog; so are modes that would make non-ground values
(`length(L, 3)` with L unbound). `\+` of a built-in call holds when it has no solution.

```pdl
l([c, a, b]). l([]).
info(L, N, S) :- l(L), length(L, N), msort(L, S).
split(X, Y) :- l(L), L \= [], append(X, Y, L), X \= [], Y \= [].
word(W, N) :- member(W, [hello, "hi"]), atom_length(W, N).
% ?- info(L, N, S).
%    L = [], N = 0, S = [] ;
%    L = [c, a, b], N = 3, S = [a, b, c].
% ?- split(X, Y).
%    X = [c, a], Y = [b] ;
%    X = [c], Y = [a, b].
% ?- word(W, N).
%    W = "hi", N = 2 ;
%    W = hello, N = 5.
```

## External predicates

A relation computed by Python - a neural network, a language model, any function - used by
rules like any other (neurosymbolic programming: the rules decide what may be asked and what
follows from the answers). The program declares the predicate's mode and names the Python
file that implements it:

```syntax
:- use_python(File).              % a Python file of external predicates, relative to the program
:- external Name(Mode, ...).      % Mode: + (bound when called) or - (given), maybe with a type: +int, -float
```

```prolog
:- use_python('llm_external.py').
:- external chat(+list, -string), choose(+list, +list, -term, -float).
may(sell(X)) :- price(X, P), purse(G), G >= P.
may(talk).
options(Os) :- findall(M, may(M), Os).
belief(M, P) :- heard(L), options(Os), choose([user(L)], Os, M, P).
:- table best(max).
best(P) :- belief(_, P).
does(M) :- belief(M, P), best(P).
says(R) :- heard(L), chat([system("You are Brannoc."), user(L)], R).
```

```python
from pdl.external import external, Atom, Term

@external("chat/2")                  # the + arguments in, a tuple of the - ones per solution
def chat(messages):
    yield (model.reply(messages),)

@external("choose/4", batch=True)    # every distinct input of a rule's evaluation in one call
def choose(calls):
    return [[(o, p) for o, p in model.rank(msgs, opts)] for msgs, opts in calls]
```

The function takes the `+` arguments in order and yields a tuple of the `-` arguments per
solution: none, the call fails; several, the predicate is a relation. It is called once per
distinct input of a rule's evaluation (with `batch=True`, all of them in one call: a model's
batched forward pass) and its answers are kept for the engine's life (`cache=False`: asked
again each time), so an external must be a function of its inputs. An output given in the
call (`p(1, 14)`) keeps the solutions that agree; `\+ p(...)` holds when there is none.

Values cross as Python's: integers and floats; a list as a list; an atom as `Atom` (a `str`);
a string as a plain `str`; another compound term as `Term(name, args)`. Back, a `str` is a
string and an `Atom` an atom - an atom handed back as it came stays an atom. The type of a
`-float` argument is stored as a float: a model's belief, a probability per value of a domain
the rules give (DeepProbLog's neural predicates), combined exactly by sum heads:

```prolog
:- external digit(+int, -int, -float).      % an image's digit, and the network's probability
:- table sum2(_, _, _, sum).
sum2(A, B, S, P) :- img(A), img(B), digit(A, X, P1), digit(B, Y, P2), S is X + Y, P is P1 * P2.
```

`external` is a prefix operator, as `dynamic` and `table` are; `:- external((p(+, -), q(+, -))).`
says the same in a form any Prolog reads. An external may not also have clauses. `llm/neurosym` (parked) has a language model as two
external predicates.

## Aggregates

### Aggregated heads

```syntax
head with one argument min(V) | max(V) | sum(V)
```

A head argument `min(V)`, `max(V)` or `sum(V)` makes the predicate aggregated: it holds one
tuple per value of its other arguments (the group), and the tuple's value is the least, the
greatest, or the sum of `V` over all derivations. All rules of the predicate aggregate the
same way, and facts of an aggregated predicate are aggregated too. A head has at most one
aggregate, and the aggregated variable occurs once in it.

```pdl
edge(a, b, 2). edge(b, c, 3). edge(a, c, 9).
dist(X, Y, min(D)) :- edge(X, Y, D).
dist(X, Z, min(D)) :- dist(X, Y, D1), edge(Y, Z, D2), D is D1 + D2.
% ?- dist(a, c, D).
%    D = 5.
```

### Mode-directed tabling

```syntax
:- table name(mode, ..., mode).        mode ::= _ | index | min | max | sum
```

SWI-Prolog's way to write an aggregated head: the argument moded `min`, `max` or `sum` is
aggregated in every rule and fact of the predicate, as if it were written `min(V)` there,
and the others are its group. At most one argument has such a mode; `first`, `last` and
`lattice` are not supported (answers have no order).

```pdl
:- table cost(_, _, min).
link(a, b, 2). link(b, c, 3). link(a, c, 9).
cost(X, Y, D) :- link(X, Y, D).
cost(X, Z, D) :- cost(X, Y, D1), link(Y, Z, D2), D is D1 + D2.
% ?- cost(a, c, D).
%    D = 5.
```

### Semirings

With an aggregated head, the head is the semiring's sum and the body's arithmetic its
product:

| semiring | head | body | use |
|---|---|---|---|
| Boolean | (none) | conjunction | reachability |
| tropical (min, +) | `min(V)` | `V is V1 + V2` | shortest paths |
| max-plus (max, +) | `max(V)` | `V is V1 + V2` | longest paths, scheduling |
| bottleneck (max, min) | `max(V)` | `V is min(V1, V2)` | widest paths |
| Viterbi (max, ×) | `max(P)` | `P is P1 * P2` | most likely path |
| counting (N, +, ×) | `sum(N)` | `N is N1 * N2` | number of paths |
| sum-product | `sum(P)` (floats) | `P is P1 * P2` | probabilities |

### Sums

`sum(V)` adds `V` over every derivation: every combination of matching body tuples. In
recursion this is the least fixpoint of the counting semiring; derivations through a cycle
give an infinite count, which is reported as an error. Float sums over cyclic data
converge only in the limit: an increment below a tolerance (relative 1e-6) is added but not
propagated further. A group whose total is exactly 0 has no tuple, as a count of 0.

```pdl
edge(a, b). edge(a, c). edge(b, d). edge(c, d).
paths(X, Y, sum(N)) :- edge(X, Y), N = 1.
paths(X, Z, sum(N)) :- paths(X, Y, N1), edge(Y, Z), N = N1.
% ?- paths(a, d, N).
%    N = 2.
```

### Body aggregates

```syntax
min(term : literal, ..., literal)  |  max(term : ...)  |  sum(term : ...)
```

A body aggregate is a term: the minimum, maximum or sum of the term over the bindings of
its literals. It may appear wherever a term may: in comparisons, in arithmetic, nested, and
in recursive rules. Its variables that also occur in the head or in the rule's other
literals are group variables; the others are local. An empty aggregate fails (it is the
semiring's zero): a count over nothing fails rather than giving 0.

```pdl
edge(a, b). edge(a, c). edge(b, c).
node(a). node(b). node(c).
hub(X) :- node(X), sum(1 : edge(X, _)) >= 2.
% ?- hub(X).
%    X = a.
```

### Collecting answers: findall, aggregate_all, bagof, setof

```syntax
findall(Template, Goal, List)        aggregate_all(Spec, Goal, Result)
bagof(Template, V^...^Goal, List)    setof(Template, V^...^Goal, List)
```

As in SWI-Prolog, with the answers sorted (a set has no order of solutions): `findall` and
`aggregate_all(bag(T))` give every solution's template, sorted in the standard order with
duplicates kept; `setof` and `aggregate_all(set(T))` without duplicates. `aggregate_all`
takes `count`, `sum(E)`, `max(E)`, `min(E)`, `max(E, W)`, `min(E, W)` (`max(Value,
Witness)`), `bag(T)` and `set(T)`; over no solutions `count` and `sum` give 0, `bag` and
`set` (and `findall`) `[]`, and `max`, `min` fail. `bagof` and `setof` fail over no
solutions, and give one answer per binding of Goal's free variables (those not in
Template, not marked `V^`, and not bound by the rest of the clause).

Goal's variables that the rest of the clause binds are fixed for each call; the others are
local. Solutions are distinct bindings of Goal's variables (`_` included): `count` counts
those. Goal is evaluated completely first, as for negation (stratification), so a
predicate cannot collect over itself; recursion goes through body aggregates.

```pdl
e(a, b). e(a, c). e(b, c). w(a, 3). w(b, 5). w(c, 5).
node(X) :- e(X, _).
node(X) :- e(_, X).
succs(X, L) :- node(X), findall(Y, e(X, Y), L).
outdeg(X, N) :- node(X), aggregate_all(count, e(X, _), N).
byweight(W, L) :- bagof(X, w(X, W), L).
heaviest(M) :- aggregate_all(max(W, X), w(X, W), M).
% ?- succs(X, L).
%    X = a, L = [b, c] ;
%    X = b, L = [c] ;
%    X = c, L = [].
% ?- outdeg(c, N).
%    N = 0.
% ?- byweight(W, L).
%    W = 3, L = [a] ;
%    W = 5, L = [b, c].
% ?- heaviest(M).
%    M = max(5, b).
```

### Monotone recursion through min and max

A recursive `min` (or `max`) predicate keeps the best value per group while it runs. That is
right only if the values reaching the head move the same way: a min head fed by values that
decrease through `+`, `*`, `min`, `max`. A min head fed by a `max` value of the same
recursion, or by a value subtracted from, is refused with an error. Such programs are
written with stage-indexed recursion.

## Recursion and stratification

### Stratification

The program is split into strata: groups of mutually recursive predicates, ordered so that
each stratum reads only finished strata through negation and through aggregates. Positive
recursion, and recursion through `min`, `max` and `sum` heads in the cases above, is
evaluated inside a stratum (semi-naively). A program in which a predicate depends on its own
negation, other than through stages, is refused.

### Stage-indexed recursion

```syntax
p(T1, ...) :- ..., q(T, ...), ..., T1 is T + 1.
```

If every predicate of a recursive component takes a round as its first argument, and every
rule reads either its own round or the round before (`T1 is T + 1`), the component is
evaluated round after round. Each round is an ordinary stratified program over the finished
previous round, so negation and aggregates - tabled ones, and `findall/3`, `aggregate_all/3` and the
like over a goal whose first argument is the round - may go through the recursion (XY-stratification).
Rounds start at the smallest round of the facts and exit rules and stop when a round derives
nothing. If the rules only step the round (no bound on it), rounds also stop when a round
derives exactly what the round before derived. Inside a round, negation and aggregates must
be stratified.

```pdl
cell(1). cell(2). cell(3). cell(4).
nb(X, Y) :- cell(X), cell(Y), 1 is max(X, Y) - min(X, Y).
alive(0, 1). alive(0, 2). alive(0, 3).
count(T, X, sum(N)) :- alive(T, Y), nb(X, Y), N = 1.
alive(T1, X) :- alive(T, X), count(T, X, 1), T < 3, T1 is T + 1.       % survives
alive(T1, X) :- count(T, X, 2), \+ alive(T, X), T < 3, T1 is T + 1.   % is born
% ?- alive(1, X).
%    X = 1 ;
%    X = 3.
% ?- alive(2, X).
%    X = 2.
```

## Constraints

### Constrained atoms

```syntax
identifier ( key, ..., key, variable, ..., variable )
identifier ( key, ..., key ; variable, ..., variable )
```

A constrained argument stands for a constraint instead of a value: a stored tuple is a ground
key and a constraint over the constrained arguments, standing for every integer assignment
that satisfies it. The constrained arguments of a predicate come last (before a tabled
`min`, `max` or `sum` argument). Which arguments are constrained follows from the
constraints the clauses write (below): a variable that a constraint relates, and that no
atom binds, is constrained; so is a head argument that is such a variable, and then every
atom of the predicate has a constrained argument there (to a fixpoint over the program).
The older form writes the constrained arguments after `;`.

### Constraint syntax

```syntax
{ comparison, ..., comparison }                 linear: dbm, oct
expression #= expression   (and #\=, #<, #>, #=<, #>=)   clpfd: fd
```

Constraints are written as Prolog's constraint libraries write them, and each domain reads
one family:

- **Linear constraints** (difference bounds, octagons) are written in braces, as with
  SWI-Prolog's `library(clpq)`: `{T >= 2, T - R =< 5, X + Y =:= 10}`, with `=:=` (or `=`),
  `=\=`, `<`, `=<`, `>`, `>=`. A variable inside braces that no atom binds is constrained,
  even when an equation determines it: `{I =:= 0}` is the constraint `I = 0`.
- **Finite-domain constraints** are clpfd's comparisons, `#=`, `#\=`, `#<`, `#>`, `#=<`,
  `#>=`, with clpfd's meaning: an equation from bound values binds (`X #= 0` binds `X`), so
  a variable is constrained only if nothing determines it. (In a program without
  constrained arguments, `#=` is an equation solved either way; see Evaluation.)

A program whose constraints are not in its domain's family is an error that says which to
write. (Clauses in the older form, with `;`, say themselves which arguments are constrained,
and take any comparisons.) (The families are a table, `parser.CONSTRAINT_FAMILIES`, and each domain names those
it reads: a new kind of constraint, clp(Q) over rationals say, is an entry in each.)

```syntax
:- constrained(name(mark, ..., mark)).        mark ::= # | _
```

A declaration makes the arguments marked `#` constrained whatever the clauses would make of
them: in a finite-domain program, a weighted table `best(0, W, V) :- W #= 0, V = 0.` needs
`W` constrained, which `W #= 0` alone would bind. Other atoms of the predicate need no `;`.

A comparison that mentions a constrained variable is a constraint and must belong to the
program's constraint domain. Constrained variables that do not reach the head are projected
away; constants and ground variables may appear in constraints, and a constant in a
constrained argument stands for a variable equal to it. A query over constrained predicates
prints the constraint of each answer.

```pdl
:- domain(dbm).
start(job, T) :- {T >= 2, T =< 5}.
later(job, T) :- start(job, T0), {T =:= T0 + 3}.
% ?- later(job, T).
%    {T>=5}.
% ?- start(job, T), {T > 3}.
%    {4<=T<=5}.
% ?- start(job, 3).
%    true.
```

### Constraint domains

| domain | constraints | directive |
|---|---|---|
| difference bounds | `{X - Y =< c}`, `{X =< c}`, `{X >= c}`, equalities of these | `:- domain(dbm).` |
| octagons | `{±X ± Y =< c}` | `:- domain(oct).` |
| finite domains | `#=` ... : any integer arithmetic over 0..D-1, stored as the set of solutions | `:- domain(fd(D)).` |

In difference bounds and octagons, a disequality `{e =\= c}` splits its rule in two (`e < c`,
`e > c`). Recursion over difference bounds and octagons terminates by extrapolation: a bound
beyond the largest constant of the program and data is widened.

### Weighted constrained atoms

```syntax
identifier ( key, ..., variable, ..., min(V) | max(V) | sum(V) )
```

An aggregate (or a tabled `min`, `max` or `sum` argument) as the last argument of a
constrained head makes the predicate weighted: each
tuple is a key and a table of semiring values, one per assignment of the constrained
variables (finite domains only). In a body, the last argument of a weighted atom is its
value at the atom's assignment. Constrained variables that the head drops are summed out
with the head's aggregate.

```pdl
:- domain(fd(4)).
pick(a ; X, sum(N)) :- X >= 1, N = 1.
count(K, sum(N)) :- pick(K ; X, V), N = V.
% ?- count(a, N).
%    N = 3.
```

## Directives

A directive is a clause `:- Directive.` (`:- external` and `:- use_python` are under External
predicates.) Those that act on files and on the text (include, ensure_loaded, const, show,
domain) may also be written in clingo's style, `#include "file".`,
`#const n = 3.`, `#show p/2.`, `#domain dbm.`

### include

```syntax
:- include(File).   |   :- ensure_loaded(File).
```

Inserts the text of another file, relative to the including file. Each file is read once.
A name without an extension also tries `.lp` and `.pl`.

### const

```syntax
:- const(name = value).
```

Defines a named constant: the atom `name` is replaced by the value (a number, an atom or a
string) throughout the program. A value given on the command line (`-c name=value`) wins.

```pdl
:- const(n = 3).
limit(n).
% ?- limit(X).
%    X = 3.
```

### show

```syntax
:- show(Name/Arity).   |   :- show([Name/Arity, ...]).   |   :- show.
```

Restricts the printed model to the listed predicates. `:- show.` alone prints nothing but
what other show directives name.

### domain

```syntax
:- domain(dbm).  |  :- domain(oct).  |  :- domain(fd(Size)).  |  :- domain(fd(Size, Limit)).
```

Chooses the constraint domain. `fd(Size, Limit)` allows at most `Limit` assignments per
rule. The command line's `--domain`, `--fd-size` and `--fd-limit` win.

### gradient

```syntax
:- gradient(Objective/N, Parameter/M, Gradient/M).
```

Derives the rules of `Gradient`: the derivative of the objective (the sum of `Objective`'s
values) by each value of `Parameter`, whose last argument is its value and the others its keys.
pdl differentiates the rules that compute the objective from the parameter: reverse mode, the
chain rule over the program's derivations. For each such rule and each atom in its body whose
value the head's value depends on, it adds a rule summing the head's adjoint times the
derivative of the head's expression; the adjoints are relations `adj__p` (the derivative of
the objective by each value of `p`), from the objective back to the parameter.

A relation's value is the argument its `sum` (or `min`, `max`) aggregates, or - in a plain
rule - the head argument whose expression reads a value made from the parameter. Values must
be functions of the other arguments. Other atoms (data, filters), negations and comparisons
are constants of the derivative. `+`, `-`, `*`, `/`, `**` with a constant exponent, `exp`,
`log`, `sqrt`, `tanh`, `sin`, `cos`, `sinh`, `cosh`, `atan` are differentiated; `min`, `max`
and `abs` by their subgradients (half of each at a tie); anything else on the way is an
error. The derived rules are ordinary rules: dense, recursive (a layer recursion forward is
one backward), on the GPU. `examples/gpu/neural/neural_2_step.lp` trains a network with them.

```pdl
:- table loss(sum).
w(a, 2.0). w(b, -1.0).
x(a, 3.0). x(b, 0.5).
loss(E) :- w(K, W), x(K, X), E is (W * X - 1.0) * (W * X - 1.0).
:- gradient(loss/1, w/2, gw/2).
% ?- gw(K, G).
%    K = a, G = 30.0 ;
%    K = b, G = -1.5.
```

### op

```syntax
:- op(Priority, Type, Name).   |   :- op(Priority, Type, [Name, ...]).
```

Defines an operator for the clauses after it, as in Prolog: `Type` is one of `xfx`, `xfy`,
`yfx`, `fy`, `fx`, `xf`, `yf`, and priority 0 removes the operator.

```pdl
:- op(700, xfx, likes).
mary likes wine. john likes X :- mary likes X.
% ?- john likes X.
%    X = wine.
```

### Declarations

```syntax
:- dynamic(Name/Arity, ...).   :- discontiguous(...).   :- multifile(...).   :- table(...).
:- module(Name, Exports).   :- set_prolog_flag(double_quotes, codes | chars | atom | string).
```

`dynamic` declares predicates whose facts come later (see Unknown procedures). `table` with
modes aggregates (see Mode-directed tabling); with `Name/Arity` indicators it declares
nothing, like the others, which are accepted for Prolog programs: in pdl every predicate is
tabled, the order of clauses never matters, and there is one name space. `double_quotes`
sets how later strings are read (see Strings).

```syntax
:- use_module(library(Name)).   :- use_module(library(Name), Imports).
```

The pure libraries are built in: `lists`, `apply`, `aggregate`, `pairs`, `ordsets`,
`strings`, `clpfd`, `apply_macros`, `tabling`, `error`. Any other library is an error, and so
is a module file (pdl has one name space: load it with `ensure_loaded`).

### Grammar rules

```syntax
head --> body.        phrase(Body, List)        phrase(Body, List, Rest)
```

Definite clause grammars, translated as SWI-Prolog translates them: a rule `h --> b` is
`h(S0, S) :- b` over the list difference `S0 - S`. A body has terminal lists (`[a, b]`; a
string is its codes), nonterminals, `{Goal}`, `,`, `;`, `\+`, `call//N` and `[]`; pushback
and `!` are not supported. Grammar rules recurse over a list that a call binds, so they are
evaluated on demand.

```pdl
greeting --> [hello], name.
name --> [world].
name --> [bob].
% ?- phrase(greeting, [hello, X]).
%    X = bob ;
%    X = world.
```

### maplist, foldl, include, exclude

```syntax
maplist(Closure, List1, ..., Listn)   foldl(Closure, List1, ..., V0, V)
include(Closure, List, Kept)          exclude(Closure, List, Kept)
```

With a closure known when the program is read (a predicate name, possibly with its first
arguments: `maplist(add(10), L1, L2)`), each becomes a recursive auxiliary predicate over the
lists, as SWI-Prolog's `apply_macros` expands them; it runs on demand, binding the input
lists.

```pdl
double(X, Y) :- Y is 2 * X.
% ?- maplist(double, [1, 2, 3], L).
%    L = [2, 4, 6].
```

## Page hints

### %! view

```syntax
%! view kind relation ... [param=value ...]
```

Names a picture for `pdl web`, shown before the inferred ones. Kinds: `graph`, `grid`,
`chart`, `tree`, `region`, `histogram`, `table`, `hasse` (an order's covers, (lower, upper),
then optional relations giving each element a level (element, number), a label (element, text)
or a place (element, x, y)). Parameters name columns, counted from 1:
`%! view grid alive t=1 x=2 y=3`, `%! view graph road dist nodes=city labels=pop`,
`%! view chart value x=1 key=2 y=3`. `%! view hide rel ...` names relations to leave out of the
inferred pictures (a program's workings, not its subject); they stay in the table.

### %! device

```syntax
%! device cpu | mps | cuda
```

The device `pdl web` evaluates the program on, unless the page's menu says otherwise. A
device the machine lacks falls back to the server's default.

### %! path

```syntax
%! path auto | tuple | tensor | gpu
%! path tuple | tensor | gpu  pred/n, pred, ...
```

How the engine evaluates a stratum. `tuple`: a tuple at a time, in Rust where the native
module (`core/`) is built and can run the stratum, else in Python - a game's step, Prolog-like
recursion, relations of a few rows. `tensor`: semi-naive iterations on arrays - large
parallel work (on a GPU: the program's device). `gpu`: the same, never the tuple path.
`auto` (the default): the cheaper of tuple and tensor, by a cost model the stratum's own runs
correct. With predicates, the hint is for their strata only; a name alone means each of its
arities. The tuple path takes `min` and `max` heads (recursion too) and `sum` heads; a recursive
sum on it when each rule reads one atom of the stratum. A stratum the path cannot run (the tuple
path and a recursive sum with two atoms of its stratum in one rule, say) falls back to tensors; `Engine.stats` says per stratum which path ran it and why. `PDL_PATH=...` overrides
the hints, for every stratum; `PDL_CORE=python` leaves Rust out.

### %! realtime

```syntax
%! realtime
```

The program is a loop of small steps - a fixpoint, a few facts changed, again: latency comes
first. As `%! path tuple` for every stratum without a hint of its own.

### %! queries off

```syntax
%! queries off
```

`pdl web` lists the file's `% ?- ` queries beside the source, to click. A program whose page
asks its queries itself (the tour's first lesson) leaves that list empty with this line; the
box for typing a query of one's own stays, and the queries stay in the file (the toplevel and
the tests read them).

### %! app

```syntax
%! app file.html
```

The program has its own page, served from the program's directory and shown as the first tab
of its page in `pdl web`. The page uses the program through `pdl.js`. Several `%! app` lines
give several pages, a tab each in the order written: an example in parts names every part's
page in its main program (`examples/gpu/neural/neural.lp`, a tour in four parts).

## The toplevel

### Starting the toplevel

```sh
pdl -i [file ...]
```

An interactive toplevel in the style of SWI-Prolog. Any goal that is not a command is a
query: `path(a, X).`, `path(X, Y), X \= Y.` Answers are sets: each distinct answer is
printed once. Files are evaluated when a query needs the model, again only after a change.

In a terminal the toplevel is in colour, its logo lights up when it starts, and a goal that
takes a while shows that it is being evaluated. The colours are those of the pages' PLATO
look: one orange in a few intensities, variables brightest, comments dimmest, and an error's
`ERROR:` in inverse video. They are 24-bit where the terminal says it has them
(`COLORTERM=truecolor`), else the nearest of 256; a terminal of fewer colours gets plain
text. `NO_COLOR` (any value), `PDL_COLOR=0` or `TERM=dumb` turns the colours off, and
`PDL_NO_ANIM=1` turns the animations off. Read through a pipe (scripts), the toplevel prints
plain text; `PDL_COLOR=1` (or `256`) asks for the colours there too, without animations.
Emacs's pdl-mode does so: its REPL buffer shows the colours (`pdl-repl-colors`).

### Toplevel commands

| command | effect |
|---|---|
| `consult(File)`, `[File, ...]` | load program files (again: replace them) |
| `ensure_loaded(File)` | load a file unless loaded |
| `unload_file(File)` | forget a file |
| `load_program(File)` | load File as the whole program (unload the others) |
| `make` | reload the files that changed on disk |
| `[user]` | type clauses, ended by `end_of_file.` or Ctrl-D |
| `listing`, `listing(Name)`, `listing(Name/Arity)` | print the program's clauses |
| `assert(C)`, `asserta(C)`, `assertz(C)` | add a clause (not to the files) |
| `retract(C)`, `retractall(Head)` | remove asserted clauses |
| `forall(Cond, Action)` | every answer of Cond is an answer of Action |
| `time(Goal)` | answer Goal and print the time it took |
| `model` | print the whole model (show directives apply) |
| `check` | list predicates that are used but defined nowhere |
| `why(Goal)` | Goal's answers, each with its proof: the rules (and their lines) and facts that derive it |
| `why_not(Atom)` | why Atom (`_` for any value) is not derived: each rule's body, literal by literal, with the bindings that get past each literal and those it drops |
| `statistics` | strata, iterations and relation sizes of the last evaluation |
| `set_prolog_flag(F, V)`, `current_prolog_flag(F, V)` | set and read flags |
| `pwd`, `cd(Dir)`, `ls` | the working directory |
| `web`, `web(Port)`, `web(open)`, `web(stop)` | serve the program's folder as pages (`pdl web`) in the background (with no program loaded: all the examples), on port 8765 or the next free one, and print the program's page; `open`: open it in the browser too; `stop` (or `halt`): stop serving |
| `help`, `halt` | |

### Toplevel flags

| flag | values |
|---|---|
| `device` | `cpu`, `mps`, `cuda` |
| `domain` | `dbm`, `oct`, `fd` |
| `demand` | `auto`, `true`, `false`: demand-driven evaluation of queries |
| `max_iterations` | iterations per stratum before an error (`default`: 10,000) |
| `answers` | how many answers to print (default 100) |
| `fd_size` | finite domain size |
| `profile` | `true`, `false`: print time, CPU, memory and GPU use after each goal |

## The command line

### pdl

```sh
pdl [options] [file ...]
```

Evaluates the program in the files (`-`, or none when piped: standard input) and prints its
model, like clingo. A bare `pdl` at a terminal starts the interactive toplevel, as `pdl -i` does.

| option | meaning |
|---|---|
| `-c NAME=VALUE` | set the constant `NAME` (`:- const`) |
| `--device auto\|cpu\|mps\|cuda` | where to evaluate (default: the GPU if there is one) |
| `--domain dbm\|oct\|fd`, `--fd-size N`, `--fd-limit N` | the constraint domain |
| `--points LO..HI` | print constrained atoms as their integer instances in LO..HI |
| `--outf 0\|text\|2\|json` | clingo-style text, or clingo's JSON format |
| `-q` | do not print the model |
| `--stats` | print strata, iterations and sizes |
| `--profile` | print time, CPU, memory and GPU use |
| `--text` | print the program as parsed (after directives and lifting) and stop |
| `--max-iterations N` | stop a stratum after N iterations |
| `-i` | the interactive toplevel |
| `--version` | print the version |

### pdl web

```sh
pdl web [directory or file ...] [--port 8765] [--device cpu|mps|cuda|auto] [--open]
pdl web [directory or file ...] --export DIR [--pyodide URL]
```

Serves programs as interactive pages: a picture of each program's model beside its
editable source and its queries, redrawn when a file changes. With no arguments it serves
all the examples (`examples/tour`, `playground`, `order`, `lp`, `gpu`, `simulation`, `games`,
`prolog`). In the toplevel, `web.` serves the loaded program's folder in the background, or
with no program loaded, all the examples (Toplevel commands). `--export` writes the pages as a static site
instead: every page's evaluation computed then, and pdl itself for the visitor's browser
(Pyodide), which runs edits, queries and the programs' own pages.

### python -m pdl.swi

```sh
python -m pdl.swi [file.pl ...]
```

SWI-Prolog with `library(gpu)` loaded, which evaluates Datalog programs on pdl from Prolog.
