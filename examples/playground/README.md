# The playground

A place for your own programs in `pdl web` (`python -m pdl.web`, then the playground group):
edit a program on its page (Run: Ctrl/Cmd-Enter, Save writes the file), or make a new one with
**+ new program** (`untitled-N.lp` here). Every page has these tools after the program's own
pictures. They need nothing from the program:

| tab | what it shows |
|---|---|
| program map | the predicates and which feed which: negation dashed, aggregates Σ, recursion teal, rows counted; an empty derived predicate red (click: why is it empty?) |
| rule profile | what each rule derives in the model, and how much only it derives: rules that never fire, or add nothing, stand out (also beside the source) |
| why · why not | a query's answers, each with its proof - the rules, their lines and bindings, down to the facts - and the rules used marked in the source; no answer: each rule's funnel, literal by literal, with what each literal drops and the question to ask next |
| changes | after a Run: the tuples each relation gained and lost |
| + view | a picture of any relation (graph, grid, chart, histogram, tree, table), written into the source as a `%! view` line |

A row of a relation table is a question too: click it for its proof. The same explanations are
in the toplevel: `?- why(path(a, X)).` and `?- why_not(path(d, _)).`

- `01_start.lp`: the tools on a family tree.
- `02_debug_me.lp`: a course planner with two wrong rules. Its queries' written answers are
  the right ones, so the page marks them ≠ until you find and fix the rules with the tools.
  The fixes are at the end of the file.

Each has a page too (`%! app`: a view, rules beside the program), in PLATO's one-bit look:
`start.view` draws the family tree in plain brackets and writes under each name what the rules
say about the person you touch; `debug_me.view` draws the courses as boxes and the prerequisites
(the facts) as square lines between them, each box with what the rules derive for it, and every
row of a derived relation, so the wrong rules show - it fixes nothing. Fix a rule, Run, and the
page follows.

- `03_plato.lp`: a page in PLATO's look, made with the PLATO kit - a room of wall tiles, a lamp
  whose light is dithered across the floor, a walker going round (`lamplight.view`). The guide
  [docs/plato.md](../../docs/plato.md) builds it step by step.
