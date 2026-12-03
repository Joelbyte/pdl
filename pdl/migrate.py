"""Rewrite programs from pdl's old arithmetic to Prolog's: in the old language '=' evaluated
arithmetic and head arguments were evaluated; now, as in Prolog, '=' unifies terms and is/2
evaluates.

    N = M + 1          ->  N is M + 1
    M + 1 = N          ->  N is M + 1
    A + B = C * D      ->  A + B #= C * D
    X != Y + 1         ->  X =\\= Y + 1
    p(X + 1) :- q(X).  ->  p(V1) :- q(X), V1 is X + 1.
    size(3 + 4).       ->  size(V1) :- V1 is 3 + 4.

Only what was arithmetic in the old language changes: an operator term (+ - * / div mod
\\/ /\\ \\ in operator notation), min / max / card, a body aggregate sum(T : G), or a set with
variables. Everything else - comments, layout - is left as it is.

    python -m pdl.migrate FILE ...           rewrite in place (.lp and .pl files whole;
                                             pdl code blocks of .md, lstlisting blocks of
                                             .tex, string literals of .py)
    python -m pdl.migrate --check FILE ...   only list what would change

With --prolog, it rewrites pdl's own spellings into Prolog's instead (step 6 of the Prolog
compatibility plan), so that SWI-Prolog can read every file (read_term/2), in three passes,
each kept only if the program parses to the same rules after it:

    #include "f". #const n = 3.   ->  :- include('f'). :- const(n = 3).   (#show, #domain too)
    X != Y   X <= Y   not p(X)     ->  X \\= Y   X =< Y   \\+ p(X)          (also in % ?- queries)
    {0..N}, notin, subset, A \\ B ->  the same, after :- op(...) lines declaring them
    p(k ; X) :- X >= 2.            ->  p(k, X) :- X #>= 2.     (constrained arguments, inferred)
    d(X, min(D)) :- e(X, D).       ->  :- table d(_, min).  d(X, D) :- e(X, D).
"""
from __future__ import annotations

import io
import re
import sys
import tokenize as pytokenize

from .reader import RAtom, RComp, ReadError, Reader, RNum, RVar

_INFIX = {"+", "-", "*", "/", "div", "mod", "\\/", "/\\", "\\"}
_TERM_EQ = {"=": "is", "!=": "=\\=", "\\=": "=\\=", "==": "=:=", "\\==": "=\\="}


def _has_colon(t) -> bool:
    if not isinstance(t, RComp):
        return False
    if t.name == ":" and len(t.args) == 2:
        return True
    return t.op and any(_has_colon(a) for a in t.args)


def _vars(t, out):
    if isinstance(t, RVar):
        out.add(t.name)
    elif isinstance(t, RComp):
        for a in t.args:
            _vars(a, out)
    return out


def arithmetic(t) -> bool:
    """Was t arithmetic in the old language (evaluated on a side of = and in a head)?"""
    if not isinstance(t, RComp):
        return False
    if t.op and len(t.args) == 2 and t.name in _INFIX:
        return True
    if t.name in ("min", "max") and len(t.args) == 2:
        return True
    if t.name in ("min", "max", "card") and len(t.args) == 1:
        return True
    if t.name in ("sum", "min", "max") and t.args and _has_colon(t.args[0]):
        return True
    if t.name == "{}" and len(t.args) == 1 and _vars(t, set()):
        return True
    return False


class _Edits:
    def __init__(self, src: str, escape: bool):
        self.src, self.escape, self.list = src, escape, []

    def text(self, span) -> str:
        return self.src[span[0]:span[1]]

    def add(self, start, end, new, literal: bool = True):
        """Replace src[start:end] by new (literal: new text of ours, escaped for a Python
        string that is not raw; else text taken from src, already escaped)."""
        if self.escape and literal:
            new = new.replace("\\", "\\\\")
        self.list.append((start, end, new))

    def apply(self) -> str:
        out, j = [], 0
        for start, end, new in sorted(self.list):
            if start < j:
                continue   # (overlapping: the outer edit wins)
            out.append(self.src[j:start])
            out.append(new)
            j = end
        out.append(self.src[j:])
        return "".join(out)


def _goals(t):
    """The goals of a body (through , ; -> \\+ not and the goals inside body aggregates)."""
    if isinstance(t, RComp):
        if t.name in (",", ";", "->", "*->") and len(t.args) == 2:
            yield from _goals(t.args[0])
            yield from _goals(t.args[1])
            return
        if t.name in ("\\+", "not") and len(t.args) == 1:
            yield from _goals(t.args[0])
            return
        yield t
        for side in t.args:
            yield from _agg_goals(side)


def _agg_goals(t):
    if not isinstance(t, RComp):
        return
    if t.name in ("sum", "min", "max") and t.args and _has_colon(t.args[0]):
        from .parser import _split_colon
        sp = _split_colon(t.args[0], None)
        for g in [sp[1]] + list(t.args[1:]):
            yield from _goals(g)
        return
    if t.op:
        for a in t.args:
            yield from _agg_goals(a)


def migrate_text(shadow: str, src: str | None = None, escape: bool = False) -> tuple[str, int]:
    """Rewrite the clauses of a text: (new text, number of changes). shadow: the text as pdl
    reads it, of the same length as src, the text edited (they differ for a Python string
    literal, whose escapes the shadow spells out)."""
    src = shadow if src is None else src
    try:
        r = Reader(shadow, spans=True)
    except ReadError:
        return src, 0
    ed = _Edits(src, escape)
    while True:
        try:
            c = r.read_clause()
        except ReadError:
            while r.peek().kind not in ("end", "eof"):   # (skip to the next clause)
                r.i += 1
            if r.peek().kind == "eof":
                break
            r.i += 1
            continue
        if c is None:
            break
        t, _ = c
        end_tok = r.toks[r.i - 1]
        if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 1:
            d = t.args[0]
            if isinstance(d, RComp) and d.name == "op" and len(d.args) == 3 and isinstance(d.args[0], RNum):
                names = d.args[2]
                for nm in ([names] if isinstance(names, RAtom) else []):
                    try:
                        r.ops.add(d.args[0].value, d.args[1].name, nm.name)
                    except ReadError:
                        pass
            continue
        rule = isinstance(t, RComp) and t.name == ":-" and len(t.args) == 2
        head, body = (t.args if rule else (t, None))
        names = _vars(t, set())
        if body is not None:
            for g in _goals(body):
                if not (isinstance(g, RComp) and len(g.args) == 2 and g.name in _TERM_EQ and id(g) in r.opspans):
                    continue
                L, R = g.args
                al, ar = arithmetic(L), arithmetic(R)
                if not (al or ar):
                    continue
                if g.name == "=":
                    if ar and not al and isinstance(L, (RVar, RNum)):
                        ed.add(*r.opspans[id(g)], "is")
                    elif al and not ar and isinstance(R, (RVar, RNum)) and not any(True for _ in _agg_goals(L)):
                        ed.add(*r.spans[id(g)], f"{ed.text(r.spans[id(R)])} is {ed.text(r.spans[id(L)])}",
                               literal=False)
                    else:
                        ed.add(*r.opspans[id(g)], "#=")
                else:
                    ed.add(*r.opspans[id(g)], _TERM_EQ[g.name])
        if isinstance(head, RComp) and head.name not in (":-", "-->"):
            k, extra = 0, []
            for a in head.args:
                if isinstance(a, RComp) and a.name in ("min", "max", "sum") and len(a.args) == 1 \
                        and isinstance(a.args[0], RVar):
                    continue   # (an aggregated head)
                if arithmetic(a) and id(a) in r.spans:
                    k += 1
                    while f"V{k}" in names:
                        k += 1
                    v = f"V{k}"
                    names.add(v)
                    extra.append(f"{v} is {ed.text(r.spans[id(a)])}")
                    ed.add(*r.spans[id(a)], v)
            if extra:
                ed.add(end_tok.start, end_tok.start, (", " if rule else " :- ") + ", ".join(extra), literal=False)
    return ed.apply(), len(ed.list)


# ----------------------------------------------------------------------------- files
def _mask_fields(body: str) -> str:
    """An f-string's text with each replacement field {...} as an atom of the same length
    (xxx), and {{ }} as one brace each (padded): what pdl reads around the fields."""
    out, i, n = [], 0, len(body)
    while i < n:
        if body.startswith("{{", i):
            out.append(" {")
            i += 2
        elif body.startswith("}}", i):
            out.append("} ")
            i += 2
        elif body[i] == "{":
            depth, j = 1, i + 1
            while j < n and depth:
                depth += {"{": 1, "}": -1}.get(body[j], 0)
                j += 1
            alone = (i == 0 or body[i - 1] == "\n") and (j == n or body[j] == "\n")
            # (a field alone on its line stands for clauses: masked as a fact, xxx.)
            out.append("x" * (j - i - 1) + "." if alone else "x" * (j - i))
            i = j
        else:
            out.append(body[i])
            i += 1
    return "".join(out)


def _python(src: str) -> tuple[str, int]:
    """Rewrite the string literals (f-strings too) of Python source that hold pdl clauses."""
    edits, n = [], 0
    offs = [0]
    for ln in src.splitlines(keepends=True):
        offs.append(offs[-1] + len(ln))

    def pos(rc):
        return offs[rc[0] - 1] + rc[1]

    literals, fstack = [], []
    for tok in pytokenize.generate_tokens(io.StringIO(src).readline):
        kind = pytokenize.tok_name.get(tok.type, "")
        if tok.type == pytokenize.STRING:
            literals.append((pos(tok.start), pos(tok.end)))
        elif kind == "FSTRING_START":
            fstack.append(pos(tok.start))
        elif kind == "FSTRING_END" and fstack:
            start = fstack.pop()
            if not fstack:
                literals.append((start, pos(tok.end)))
    for a, b in literals:
        text = src[a:b]
        m = re.match(r"([rRbBuUfF]*)('''|\"\"\"|'|\")", text)
        if not m:
            continue
        prefix, q = m.group(1).lower(), m.group(2)
        if "b" in prefix or not text.endswith(q) or len(text) < len(prefix) + 2 * len(q):
            continue
        body = text[len(prefix) + len(q):len(text) - len(q)]
        shadow = _mask_fields(body) if "f" in prefix else body
        raw = "r" in prefix
        if not raw:   # the shadow: escapes as the characters they stand for, same length
            shadow = re.sub(r"\\(.)", lambda mm: " " + {"n": "\n", "t": " "}.get(mm.group(1), mm.group(1)),
                            shadow, flags=re.S)
        if "=" not in shadow and not re.search(r"\w\([^)]*[-+*/]", shadow):
            continue
        new, k = migrate_text(shadow, body, escape=not raw)
        if k:
            start = a + len(prefix) + len(q)
            edits.append((start, start + len(body), new))
            n += k
    out, j = [], 0
    for s, e, new in sorted(edits):
        out.append(src[j:s])
        out.append(new)
        j = e
    out.append(src[j:])
    return "".join(out), n


def _blocks(src: str, start: str, end: str) -> tuple[str, int]:
    out, n, j = [], 0, 0
    for m in re.finditer(start + r"(.*?)" + end, src, re.S):
        new, k = migrate_text(m.group(1))
        out.append(src[j:m.start(1)])
        out.append(new)
        j = m.end(1)
        n += k
    out.append(src[j:])
    return "".join(out), n


def _clike(src: str) -> tuple[str, int]:
    """Rewrite the pdl clauses in the string literals of C, C++ or JavaScript source (one
    clause per literal or several; escapes as in Python's)."""
    edits, n = [], 0
    for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"', src):
        body = m.group(1)
        shadow = re.sub(r"\\(.)", lambda mm: " " + {"n": "\n", "t": " "}.get(mm.group(1), mm.group(1)), body)
        if ":-" not in shadow:
            continue
        new, k = migrate_text(shadow, body, escape=True)
        if k:
            edits.append((m.start(1), m.end(1), new))
            n += k
    out, j = [], 0
    for s0, e, new in edits:
        out.append(src[j:s0])
        out.append(new)
        j = e
    out.append(src[j:])
    return "".join(out), n


def migrate_file(path: str) -> tuple[str, int]:
    src = open(path).read()
    if path.endswith(".py"):
        return _python(src)
    if path.endswith((".c", ".cpp", ".h", ".hpp", ".js")):
        return _clike(src)
    if path.endswith(".md"):
        return _blocks(src, r"```(?:pdl|prolog|lp)\n", r"```")
    if path.endswith(".tex"):
        return _blocks(src, r"\\begin\{lstlisting\}(?:\[[^\]]*\])?\n", r"\\end\{lstlisting\}")
    if path.endswith(".pl"):   # (pdl text inside Prolog strings: text("..."))
        return _blocks(src, r'text\("', r'"\)')
    return migrate_text(src)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    check = "--check" in argv
    prolog = "--prolog" in argv
    files = [a for a in argv if a not in ("--check", "--prolog")]
    total = 0
    for f in files:
        new, n = prolog_file(f) if prolog else migrate_file(f)
        if n:
            total += n
            print(f"{f}: {n} change{'s' if n > 1 else ''}")
            if not check:
                open(f, "w").write(new)
    print(f"{total} changes in all")


# ----------------------------------------------------------------------------- Prolog spellings
_HASH = re.compile(r"(?:^|(?<=\.)[ \t]+)#(include|const|show|domain)\b[ \t]*(.*?)[ \t]*\.(?=\s|$)", re.M)
_SPELL = {"!=": "\\=", "<=": "=<"}
_CLP_OP = {"=": "#=", "is": "#=", "=:=": "#=", "#=": "#=", "\\=": "#\\=", "!=": "#\\=", "=\\=": "#\\=",
           "#\\=": "#\\=", "<": "#<", ">": "#>", "=<": "#=<", "<=": "#=<", ">=": "#>=", "#<": "#<", "#>": "#>",
           "#=<": "#=<", "#>=": "#>="}
_SET_OPS = {"..": ":- op(450, xfx, ..).", "in": ":- op(700, xfx, in).", "notin": ":- op(700, xfx, notin).",
            "subset": ":- op(700, xfx, subset).", "\\": ":- op(500, yfx, \\)."}


def _hash_directives(src: str) -> tuple[str, int]:
    """#include "f". #const n = 3. #show p/2. #domain dbm.  ->  :- name(argument)."""
    def rep(m):
        name, arg = m.group(1), m.group(2).strip()
        if name == "include" and len(arg) > 1 and arg[0] == arg[-1] == '"':
            arg = "'" + arg[1:-1].replace("\\", "\\\\").replace("'", "\\'") + "'"
        lead = m.group(0)[:len(m.group(0)) - len(m.group(0).lstrip(" \t"))]
        return lead + (f":- {name}({arg})." if arg else f":- {name}.")
    return _HASH.subn(rep, src)


def _clauses(text):
    """(term, reader) for each clause of a text that reads (spans kept; op/3 directives obeyed)."""
    try:
        r = Reader(text, spans=True, double_quotes="string")
    except ReadError:
        return
    while True:
        try:
            c = r.read_clause()
        except ReadError:
            while r.peek().kind not in ("end", "eof"):
                r.i += 1
            if r.peek().kind == "eof":
                return
            r.i += 1
            continue
        if c is None:
            return
        t = c[0]
        if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 1:
            d = t.args[0]
            if isinstance(d, RComp) and d.name == "op" and len(d.args) == 3 and isinstance(d.args[0], RNum):
                for nm in ([d.args[2]] if isinstance(d.args[2], RAtom) else []):
                    try:
                        r.ops.add(d.args[0].value, d.args[1].name, nm.name)
                    except ReadError:
                        pass
        yield t, r


def _subterms(t):
    stack = [t]
    while stack:
        x = stack.pop()
        if isinstance(x, RComp):
            yield x
            stack.extend(x.args)


def _spell_text(text: str) -> tuple[str, int, set]:
    """!= <= and prefix not as \\= =< \\+ in a text's clauses: (new text, changes, the set
    operators it uses that SWI-Prolog does not know)."""
    from .parser import _goal_leaves
    ed, used = _Edits(text, False), set()
    for t, r in _clauses(text):
        for x in _subterms(t):
            if id(x) not in r.opspans:
                continue
            if x.name in _SPELL and len(x.args) == 2:
                ed.add(*r.opspans[id(x)], _SPELL[x.name])
            elif x.name in _SET_OPS and len(x.args) == 2:
                used.add(x.name)
        body = t.args[1] if isinstance(t, RComp) and t.name in (":-", "-->") and len(t.args) == 2 else \
            t if not (isinstance(t, RComp) and t.name == ":-") else None
        stack = [body] if body is not None else []
        while stack:   # (not as a goal, written as a prefix operator: not p(X))
            g = stack.pop()
            if isinstance(g, RComp) and g.name in (",", ";", "->", "*->", "\\+") and len(g.args) in (1, 2):
                stack.extend(g.args)
            elif isinstance(g, RComp) and g.name == "not" and len(g.args) == 1:
                stack.append(g.args[0])
                sp = r.spans.get(id(g))
                if sp is not None and text[sp[0]:sp[0] + 3] == "not" and text[sp[0] + 3:sp[0] + 4] in (" ", "\t", "\n"):
                    ed.add(sp[0], sp[0] + 3, "\\+")
    return ed.apply(), len(ed.list), used


def _queries(src: str) -> tuple[str, int]:
    """The goals of % ?- comment lines, spelled as Prolog (and without ';' in atoms)."""
    n = 0

    def rep(m):
        nonlocal n
        goal = m.group(2)
        new, k, _ = _spell_text(goal + " .")
        new, k2 = _drop_split_text(new)
        n += k + k2
        return m.group(1) + new[:-2]
    return re.sub(r"^(%\s*\?-\s*)(.*?)$", rep, src, flags=re.M), n


def _split_semicolon(text: str, span) -> int | None:
    """The position of the ';' that splits an atom's arguments (depth 1 of its parentheses)."""
    depth, i, q = 0, span[0], None
    while i < span[1]:
        c = text[i]
        if q:
            if c == "\\":
                i += 1
            elif c == q:
                q = None
        elif c in "'\"`":
            q = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == ";" and depth == 1:
            return i
        i += 1
    return None


def _drop_semicolon(ed, text, span):
    k = _split_semicolon(text, span)
    if k is None:
        return
    j = k + 1
    while j < len(text) and text[j] in " \t":
        j += 1
    before = text[:k].rstrip()
    if before.endswith("("):                 # p(; X)  ->  p(X)
        ed.add(len(before), j, "")
    else:                                    # p(k ; X)  ->  p(k, X)
        ed.add(len(before), j, ", ")


def _drop_split_text(text: str) -> tuple[str, int]:
    """Constrained atoms without ';' (a query's goal: its atoms only)."""
    ed = _Edits(text, False)
    for t, r in _clauses(text):
        for x in _subterms(t):
            if x.split is not None and id(x) in r.spans:
                _drop_semicolon(ed, text, r.spans[id(x)])
    return ed.apply(), len(ed.list)


_LINEAR = {"=": "=:=", "is": "=:=", "#=": "=:=", "=:=": "=:=", "\\=": "=\\=", "!=": "=\\=", "=\\=": "=\\=",
           "#\\=": "=\\=", "<": "<", "#<": "<", ">": ">", "#>": ">", "=<": "=<", "<=": "=<", "#=<": "=<",
           ">=": ">=", "#>=": ">="}


def _domain_of(text: str, base) -> tuple[dict | None, str]:
    """(the constrained argument positions of each predicate, as the parser reads the text;
    the program's domain: dbm, oct or fd)."""
    from .parser import _Parser
    from .program import read
    try:
        src = read(text, base if base is not None else ".")
        p = _Parser(src.text, True)
        p.program()
    except Exception:
        return None, "dbm"
    return {k: set(v) for k, v in getattr(p, "inferred", {}).items()}, (src.domain or "dbm")


def _constraint_text(text: str, base=".") -> tuple[str, int]:
    """Constraints in the family of the program's domain (parser.CONSTRAINT_FAMILIES): the
    comparisons over constrained variables as clpfd's (#>=, #=; is stays) in a finite-domain
    program, in braces otherwise ({X >= 2, Y =:= X + 1}: adjacent ones in one pair, the
    layout kept); and constrained atoms without ';'."""
    from .parser import _goal_leaves, constraint_family
    pos, dom = _domain_of(text, base)
    if not pos:
        return text, 0
    fd = dom.startswith("fd")
    ed = _Edits(text, False)
    for t, r in _clauses(text):
        if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 1:
            continue
        rule = isinstance(t, RComp) and t.name == ":-" and len(t.args) == 2
        head, body = (t.args if rule else (t, None))
        leaves = [g for g, _ in (_goal_leaves(body) if body is not None else [])]
        cvars = set()
        for a in [head] + leaves:
            if isinstance(a, RComp) and constraint_family(a) is None:
                for i in pos.get((a.name, len(a.args)), ()):
                    if i < len(a.args):
                        cvars |= _vars(a.args[i], set())
        cmps = [g for g in leaves if isinstance(g, RComp) and len(g.args) == 2 and g.name in _LINEAR]
        grew = True
        while grew:
            grew = False
            for g in cmps:
                vs = _vars(g, set())
                if vs & cvars and vs - cvars:
                    cvars |= vs
                    grew = True
        mine = [g for g in cmps if _vars(g, set()) & cvars and id(g) in r.opspans and id(g) in r.spans]
        if fd:
            for g in mine:   # (is stays: a value computed per assignment, as in a weighted rule)
                if g.name != "is" and g.name != _CLP_OP[g.name]:
                    ed.add(*r.opspans[id(g)], _CLP_OP[g.name])
        else:
            ids, runs = {id(g) for g in mine}, []
            for g in leaves:   # runs of adjacent constraints: one pair of braces each
                if id(g) not in ids:
                    runs.append([])
                elif runs and runs[-1] and re.fullmatch(r"\s*,\s*", text[r.spans[id(runs[-1][-1])][1]:r.spans[id(g)][0]]):
                    runs[-1].append(g)
                else:
                    runs.append([g])
            for run in runs:
                if not run:
                    continue
                ed.add(r.spans[id(run[0])][0], r.spans[id(run[0])][0], "{")
                for x in run:
                    if _LINEAR[x.name] != x.name:
                        ed.add(*r.opspans[id(x)], _LINEAR[x.name])
                ed.add(r.spans[id(run[-1])][1], r.spans[id(run[-1])][1], "}")
        for a in [head] + leaves:
            if isinstance(a, RComp) and a.split is not None and id(a) in r.spans:
                _drop_semicolon(ed, text, r.spans[id(a)])
    return ed.apply(), len(ed.list)


def _drop_declarations(text: str) -> tuple[str, int]:
    """The text without its :- constrained(...) lines."""
    return re.subn(r"^:-\s*constrained\(.*\)\.[ \t]*\n", "", text, flags=re.M)


def _valued(clauses) -> set:
    """Weighted predicates: a min/max/sum head argument last, or tabled with that mode last
    (their last argument is a value, not a constrained one)."""
    out = set()
    for t, r in clauses:
        if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 1:
            d = t.args[0]
            if isinstance(d, RComp) and d.name == "table" and d.args:
                for x in _subterms(d.args[0]):
                    if x.name not in (",", "/", ":") and x.args and x.args[-1] in (RAtom("min"), RAtom("max"),
                                                                                   RAtom("sum")):
                        out.add((x.name, len(x.args)))
            continue
        h = t.args[0] if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 2 else t
        if isinstance(h, RComp) and h.args and isinstance(h.args[-1], RComp) and \
                h.args[-1].name in ("min", "max", "sum") and len(h.args[-1].args) == 1:
            out.add((h.name, len(h.args)))
    return out


def _declarations(text: str) -> tuple[str, int]:
    """:- constrained(p(_, #, #)) before the first clause of each predicate written with ';'
    (where clpfd's reading alone would bind a constrained variable: X #= 0)."""
    from .parser import _goal_leaves
    ed, first, pos = _Edits(text, False), {}, {}
    clauses = list(_clauses(text))
    weighted = _valued(clauses)
    for t, r in clauses:
        if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 1:
            continue
        rule = isinstance(t, RComp) and t.name == ":-" and len(t.args) == 2
        head, body = (t.args if rule else (t, None))
        if isinstance(head, RComp) and (head.name, len(head.args)) not in first and id(t) in r.spans:
            first[(head.name, len(head.args))] = r.spans[id(t)][0]
        for a in [head] + [g for g, _ in (_goal_leaves(body) if body is not None else [])]:
            if isinstance(a, RComp) and a.split is not None:
                key = (a.name, len(a.args))
                pos.setdefault(key, set()).update(range(a.split, len(a.args) - (key in weighted)))
    for key, ps in pos.items():
        if key not in first:
            continue
        spec = ", ".join("#" if j in ps else "_" for j in range(key[1]))
        start = text.rfind("\n", 0, first[key]) + 1
        ed.add(start, start, f":- constrained({key[0]}({spec})).\n")
    return ed.apply(), len(ed.list)


def _table_text(text: str) -> tuple[str, int]:
    """Aggregated heads p(X, min(D)) as SWI-Prolog's mode-directed tabling: :- table p(_, min).
    before the predicate's first clause, and p(X, D) in its heads."""
    ed, first, modes, tabled = _Edits(text, False), {}, {}, set()
    for t, r in _clauses(text):
        if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 1:
            d = t.args[0]
            if isinstance(d, RComp) and d.name == "table":
                for x in _subterms(d.args[0]) if d.args else ():
                    if x.name not in (",", "/"):
                        tabled.add((x.name, len(x.args)))
            continue
        head = t.args[0] if isinstance(t, RComp) and t.name == ":-" and len(t.args) == 2 else t
        if not isinstance(head, RComp) or head.name in ("-->",):
            continue
        key = (head.name, len(head.args))
        if key not in first and id(t) in r.spans:
            first[key] = r.spans[id(t)][0]
        for i, a in enumerate(head.args):
            if isinstance(a, RComp) and a.name in ("min", "max", "sum") and len(a.args) == 1 \
                    and isinstance(a.args[0], RVar) and id(a) in r.spans and id(a.args[0]) in r.spans:
                if modes.setdefault(key, (i, a.name)) != (i, a.name):
                    return text, 0   # (inconsistent: left for the parser to report)
                ed.add(*r.spans[id(a)], ed.text(r.spans[id(a.args[0])]), literal=False)
    for key, (i, op) in modes.items():
        if key in tabled or key not in first:
            continue
        spec = ", ".join(op if j == i else "_" for j in range(key[1]))
        start = text.rfind("\n", 0, first[key]) + 1
        ed.add(start, start, f":- table {key[0]}({spec}).\n")
    return ed.apply(), len(ed.list)


def _set_op_lines(text: str, used: set) -> tuple[str, int]:
    """:- op(...) lines for the set operators a text uses (after its first comment block)."""
    have = set(re.findall(r":-\s*op\(\s*\d+\s*,\s*\w+\s*,\s*([^)\s]+)\s*\)", text))
    need = [_SET_OPS[o] for o in ("..", "in", "notin", "subset", "\\") if o in used and o not in have]
    if not need:
        return text, 0
    m = re.match(r"(?:[ \t]*%[^\n]*\n|[ \t]*\n)*", text)
    k = m.end() if m else 0
    sep = "" if k == 0 or text[k - 2:k] == "\n\n" else "\n"
    return text[:k] + sep + "\n".join(need) + "\n\n" + text[k:], len(need)


_CLPFD = {"#=", "#\\=", "#<", "#>", "#=<", "#>="}


def _clpfd_line(text: str) -> tuple[str, int]:
    """:- use_module(library(clpfd)). in a program that uses clpfd's comparisons (SWI-Prolog
    knows their operators from it; pdl has them built in), and not in one that does not."""
    uses = any(x.name in _CLPFD and len(x.args) == 2 for t, _ in _clauses(text) for x in _subterms(t))
    if re.search(r":-\s*use_module\(\s*library\(\s*clpfd\s*\)", text):
        if uses:
            return text, 0   # (no clpfd comparison left: the line goes)
        return re.subn(r"^:-\s*use_module\(\s*library\(\s*clpfd\s*\)\s*\)\.[ \t]*\n(\n(?=:- op\())?", "", text,
                       count=1, flags=re.M)
    if not uses:
        return text, 0
    m = re.match(r"(?:[ \t]*%[^\n]*\n|[ \t]*\n)*", text)
    k = m.end() if m else 0
    sep = "" if k == 0 or text[k - 2:k] == "\n\n" else "\n"
    rest = text[k:]
    return text[:k] + sep + ":- use_module(library(clpfd)).\n" + ("" if rest.startswith(":- op(") else "\n") + rest, 1


def _rules_of(text: str, base: str):
    """A program's rules, normalised for comparing two spellings (None: it does not parse)."""
    from .parser import ParseError, parse
    from .program import ProgramError, read
    try:
        src = read(text, base) if base is not None else None
        prog = parse(src.text if src is not None else text, conditional=True)
    except (ParseError, ProgramError, ValueError, OSError, RecursionError):
        return None
    out = []
    for rule in prog.rules:
        x = re.sub(r"\b_(T|S|E|A|V|Val|Anon)\d+(_\d+)?\b|_#\d+", "_", str(rule))
        x = re.sub(r"^(\w+)\((.*), (min|max|sum)\(_\)\) :- _ = (.*)\.$", r"\1(\2, \4).", x)
        out.append(x)
    return sorted(out)


def prolog_text(text: str, base: str | None = ".", whole: bool = True) -> tuple[str, int, list]:
    """A program text in Prolog's spellings: (new text, changes, notes on passes left out
    because the program would not mean the same after them). whole: a complete program
    (verified; op lines added), else a fragment (a code block of a document)."""
    notes = []
    before = _rules_of(text, base) if whole else None
    if whole and before is None:
        return text, 0, ["does not parse as it is: left as it was"]
    new, n1 = _hash_directives(text)
    new, n2, used = _spell_text(new)
    new, n3 = _queries(new)
    if whole:
        new, n4 = _set_op_lines(new, used)
    else:
        n4 = 0
    total = n1 + n2 + n3 + n4
    if whole and before is not None and _rules_of(new, base) != before:
        return text, 0, ["the spellings changed what the program means: left as it was"]
    def constraints(text):
        return _constraint_text(text, base)

    def declared(text):   # (the constrained predicates declared, then their constraints)
        decl, k1 = _declarations(text)
        cand, k2 = _constraint_text(decl, base)
        return cand, k1 + k2
    steps = (("constrained atoms", constraints, declared), ("tabled aggregates", _table_text, None),
             ("declarations", _drop_declarations, None))
    for name, step, fallback in (steps if whole else ()):   # (a fragment: the spellings only)
        for f in (step, fallback):
            if f is None:
                if name != "declarations":
                    notes.append(f"{name}: kept (written without them the program would mean something else)")
                break
            cand, k = f(new)
            if not k:
                break
            if whole and before is not None and _rules_of(cand, base) != before:
                continue
            new, total = cand, total + k
            break
    if whole:
        new, k = _clpfd_line(new)
        total += k
    return new, total, notes


def prolog_file(path: str) -> tuple[str, int]:
    """prolog_text on a file: .lp whole; pdl code blocks of .md, lstlistings of .tex, Python
    string literals (directives and spellings only)."""
    import os
    src = open(path).read()
    base = os.path.dirname(os.path.abspath(path))
    if path.endswith(".lp"):
        new, n, notes = prolog_text(src, base)
    elif path.endswith((".md", ".tex")):
        pat = (r"(```(?:pdl|prolog|lp)\n)(.*?)(```)" if path.endswith(".md") else
               r"(\\begin\{lstlisting\}(?:\[[^\]]*\])?\n)(.*?)(\\end\{lstlisting\})")
        n, notes = 0, []

        def rep(m):
            nonlocal n
            new_b, k, _ = prolog_text(m.group(2), base, whole=False)
            n += k
            return m.group(1) + new_b + m.group(3)
        new = re.sub(pat, rep, src, flags=re.S)
    else:
        return src, 0
    for note in notes:
        print(f"{path}: {note}")
    return new, n


if __name__ == "__main__":
    main()
