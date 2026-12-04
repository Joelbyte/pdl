"""Views: an app's page written as rules (NAME.view), beside the program it shows.

A view is a pdl program - it includes the program (:- include('rules.lp').) and adds rules
that derive a scene: what the page shows (node/3, edge/2, label/2, panel/3, button/5, ...;
pdl/web/static/view.js lists them all and draws them). Two more things make it a page:

  events   clicked(Widget, Id) and chose(Widget, Id) hold during the step after a touch: the
           node touched, the button pressed, the option chosen; so do pressed(Key), down/drag/
           up/point(Region, X, Y), typed(P, Id, Text), slid(P, Id, V) (pdl/web/static/view.js).
           They are facts for one step's first run.
  state    relations that keep their rows from step to step. A view changes them with
               add p(Args) :- Body.     a row p gains in the next step
               del p(Args) :- Body.     a row p loses (Args may leave parts open: _)
           A state's rows at the start are the view's facts for it (mode(incl).). The next
           state is (p \\ del) ∪ add. Any relation can be a state, the program's inputs too
           (Post's lattice: the functions asked about are the state ask_fun/3).

           :- state p/n. declares a state that no add/del changes (yet). A state may be a
           program's input (dynamic there) or a parameter: a relation the program gives by
           facts alone (Life's side/1); the view's facts for it, else the program's, are the
           start, and the state replaces them.
  time     now(T) (the page's clock, ms) and seed(S) (a random number) hold in every step;
           timer(Id, Ms) in the scene makes the page send ticked(Id) every Ms ms while it holds,
           alarm(Id, T) sends rang(Id) once, at the page's time T. ticked/rang are events.
  programs :- program(trainer, 'neural_2_step.lp', [w - w1, b - b1]). runs another program in
           an engine of its own (its names apart: the view reads its p as trainer:p, and a
           view rule with the head trainer:q gives it its q facts). It runs again when what the
           view gives it changes; run(trainer, MaxSteps, Ms) makes it take up to MaxSteps steps
           (at least one) within Ms ms, its carry list moving its state each step ([w - w1]:
           w's facts become w1's rows); ran(trainer, K) then holds in the view's next run (K:
           the steps taken; as an event: once). reset(trainer): it starts over, as its file has it. refresh(trainer):
           it runs again, without a step (after its steps: its answers for the state they left). An action runs
           when it holds in a step's first run, or comes to hold later in the step. A fourth
           list names its once inputs (:- program(game, 'vaults.lp', [hero - hero1], [act]).):
           what the view gives those holds for the program's next step only.
           time_limit(trainer, Ms): each of its runs is cut at Ms ms, and runs apart (a thread
           of its own, the page live meanwhile; a change of what it is given cancels it);
           memory_limit(trainer, MB); a run cut short gives none of its answers, and
           timed_out(trainer, Ms), too_large(trainer) or failed(trainer, Text) holds in the
           view's next run (an event); last_ms(trainer, Ms): its last run's time.
           :- carries(Name, [p - p1, ...]). names a carry list, for programs alike: in place of
           the list, :- program(lydia, 'lydia.lp', Name, [heard]).
  casts    :- cast(npc, [brannoc, lydia]). - programs alike, written for once: a clause with
           npc:p(W, Args) stands for one clause per member m, npc:p(W, Args) becoming m:p(Args)
           (npc:p(W) becomes m:p) and W becoming m everywhere in the clause - in its head or its
           body, the first argument of each npc: atom the same variable (or one member's name).
           ran(W, K), run(W, ...), respond_later(W) already take the program's name as a value.

A step: the events are set, the program and the view run, then the state moves on and the
rules run again until the state no longer changes (an answer the view waits for: an add that
depends on what the program derives from the new state); the scene is read from that last run.
The server does this (run_session, settle=); this module only rewrites the text:

    add p(A, B) :- Body.  ->  p__add(A, B) :- Body.
    del p(A, _) :- Body.  ->  p__del(S__1, S__2) :- p(S__1, S__2), S__1 = A, Body.
    and per state p/n:        p__next(S..) :- p(S..), \\+ p__del(S..).   p__next(S..) :- p__add(S..).

compile_view(text) -> (program text, {"state": {p: "p__next"}, "events": [...]}).
"""
from __future__ import annotations

import re

EVENTS = {"clicked": 2, "chose": 2, "ticked": 1, "rang": 1,     # (facts for a step's first run: what the
          "pressed": 1, "down": 3, "drag": 3, "up": 3, "point": 3,  #  user did - static/view.js says when)
          "typed": 3, "slid": 3}
INPUTS = {"now": 1, "seed": 1, "ran": 2,                        # (facts for a whole step; timed_out(P, Ms)
          "timed_out": 2, "too_large": 1, "failed": 2, "last_ms": 2}           #  and too_large(P): a program beside cut short;
                                                                 #  last_ms(P, Ms): its last run's time)
_STATE = re.compile(r":-\s*state\s+(.*?)\.\s*$", re.S)
_PROGRAM = re.compile(r":-\s*program\(\s*([a-z]\w*)\s*,\s*'([^']+)'\s*(?:,\s*(?:\[(.*?)\]|([a-z]\w*)))?\s*(?:,\s*\[(.*?)\])?\s*\)\s*\.\s*$", re.S)
_CARRIES = re.compile(r":-\s*carries\(\s*([a-z]\w*)\s*,\s*\[(.*?)\]\s*\)\s*\.\s*$", re.S)
_CAST = re.compile(r":-\s*cast\(\s*([a-z]\w*)\s*,\s*\[(.*?)\]\s*\)\s*\.\s*$", re.S)
_KEY = re.compile(r"\s*(add|del)\s+([a-z][A-Za-z0-9_]*)\s*(\(|:-|\.)")
_LEAD = re.compile(r"(?:\s+|%[^\n]*|/\*.*?\*/)*", re.S)


def clauses(text: str):
    """Split a program text into (start, end) spans of clauses and of the text between them
    (comments, blank lines): every span ends after a clause's full stop, or at the text's end."""
    i, n, start, depth = 0, len(text), 0, 0
    out = []
    while i < n:
        c = text[i]
        if c == "%":
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if c == "/" and text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if c in "\"'`":
            if c == "'" and i > 0 and text[i - 1] == "0" and (i < 2 or not text[i - 2].isalnum()):
                i += 2   # (0'c: a character code)
                continue
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif c == "." and depth <= 0 and (i + 1 >= n or text[i + 1].isspace() or text[i + 1] == "%") \
                and not (i > 0 and text[i - 1] == "."):   # (not =..)
            out.append((start, i + 1))
            start, depth = i + 1, 0
        i += 1
    if start < n:
        out.append((start, n))
    return out


def split_args(s: str) -> list[str]:
    """The arguments in an argument list's text, split at its top-level commas."""
    out, depth, cur, i = [], 0, [], 0
    while i < len(s):
        c = s[i]
        if c in "\"'`":
            j = i + 1
            while j < len(s) and s[j] != c:
                j += 2 if s[j] == "\\" else 1
            cur.append(s[i:j + 1])
            i = j + 1
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    if "".join(cur).strip():
        out.append("".join(cur).strip())
    return out


def _head(rest: str):
    """The head's arguments and the body of `p(args) :- body.` (rest: from the '(' or ':-')."""
    args, i = [], 0
    if rest.startswith("("):
        depth, j = 0, 0
        while j < len(rest):
            c = rest[j]
            if c in "\"'`":
                k = j + 1
                while k < len(rest) and rest[k] != c:
                    k += 2 if rest[k] == "\\" else 1
                j = k + 1
                continue
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        args, i = split_args(rest[1:j]), j + 1
    tail = rest[i:].strip()
    body = tail[2:].strip() if tail.startswith(":-") else ""
    return args, body.rstrip(".").rstrip()


def _code_spans(t: str):
    """The parts of a clause's text that are code: (start, end) spans outside comments, strings
    and quoted atoms."""
    out, i, n, start = [], 0, len(t), 0
    while i < n:
        c = t[i]
        if c == "%" or t.startswith("/*", i) or c in "\"'`":
            out.append((start, i))
            if c == "%":
                j = t.find("\n", i)
                i = n if j < 0 else j
            elif c == "/":
                j = t.find("*/", i + 2)
                i = n if j < 0 else j + 2
            else:
                j = i + 1
                while j < n and t[j] != c:
                    j += 2 if t[j] == "\\" else 1
                i = j + 1
            start = i
            continue
        i += 1
    out.append((start, n))
    return out


def _cast(piece: str, casts: dict[str, list[str]]) -> str:
    """A clause with group:p(W, Args) atoms (:- cast(group, [m, ...])): one copy per member."""
    code = _code_spans(piece)
    found = []   # (start, end, group, pred, member term, the rest of the arguments)
    for a, b in code:
        for m in re.finditer(r"(?<![\w'])(" + "|".join(map(re.escape, casts)) + r"):([a-z]\w*)\(", piece[a:b]):
            s0, k, depth = a + m.start(), a + m.end(), 1
            while k < len(piece) and depth:   # (its arguments: to the matching parenthesis)
                if piece[k] in "\"'":
                    q = piece[k]; k += 1
                    while k < len(piece) and piece[k] != q:
                        k += 2 if piece[k] == "\\" else 1
                elif piece[k] in "([{":
                    depth += 1
                elif piece[k] in ")]}":
                    depth -= 1
                k += 1
            args = split_args(piece[a + m.end():k - 1])
            found.append((s0, k, m.group(1), m.group(2), args[0].strip(), [x.strip() for x in args[1:]]))
    if not found:
        return piece
    groups = {f[2] for f in found}
    terms = {f[4] for f in found}
    if len(groups) > 1 or len(terms) > 1:
        raise ValueError(f"a cast's atoms in one clause: one group, one member term each: {piece.strip()}")
    group, term = groups.pop(), terms.pop()
    var = term[:1].isupper() or term.startswith("_")
    copies = []
    for mem in casts[group]:
        if not var and term != mem:
            continue
        out, last = [], 0
        for s0, k, _, pred, _, rest in found:
            out.append(piece[last:s0])
            out.append(f"{mem}:{pred}({', '.join(rest)})" if rest else f"{mem}:{pred}")
            last = k
        out.append(piece[last:])
        t = "".join(out)
        if var:   # (the member's variable: the member, in the code)
            t = _subst_code(t, term, mem)
        copies.append(t.rstrip("\n"))
    return "\n".join(copies) + "\n" * piece.endswith("\n")


def _subst_code(t: str, var: str, mem: str) -> str:
    """t with the variable var replaced by mem, in its code only (not in comments or strings)."""
    out, last = [], 0
    for a, b in _code_spans(t):
        out.append(t[last:a])
        out.append(re.sub(r"(?<![\w'])" + re.escape(var) + r"(?!\w)", mem, t[a:b]))
        last = b
    out.append(t[last:])
    return "".join(out)


def compile_view(text: str):
    states: dict[str, int] = {}
    programs: dict[str, dict] = {}
    carries: dict[str, str] = {}
    casts: dict[str, list[str]] = {}
    for a, b in clauses(text):   # (named carry lists and casts first: they are used anywhere)
        piece = re.sub(r"%[^\n]*", lambda c: " " * len(c.group(0)), text[a:b])   # (its comments blanked)
        at = _LEAD.match(piece).end()
        if (d := _CARRIES.match(piece, at)):
            carries[d.group(1)] = d.group(2)
        elif (d := _CAST.match(piece, at)):
            casts[d.group(1)] = [x.strip() for x in split_args(d.group(2))]
    if casts:   # (a cast's clauses: one copy per member, before anything else is read)
        text = "".join(_cast(text[a:b], casts) for a, b in clauses(text))
    out = []
    for a, b in clauses(text):
        piece = text[a:b]
        at = _LEAD.match(piece).end()
        # (a directive's lists may carry % comments - commas in them are no list items: matched on
        # the piece with its comments blanked, the lines kept)
        bare = re.sub(r"%[^\n]*", lambda c: " " * len(c.group(0)), piece)
        d = _STATE.match(bare, at) or _PROGRAM.match(bare, at) or _CARRIES.match(bare, at) or _CAST.match(bare, at)
        if d:   # (a view's directive: gone from the program, its lines kept)
            if d.re is _STATE:
                for pi in split_args(d.group(1)):
                    nm, _, ar = pi.partition("/")
                    states[nm.strip()] = int(ar)
            elif d.re is _PROGRAM:
                if d.group(4) and d.group(4) not in carries:
                    raise ValueError(f"no carries({d.group(4)}, [...]) for the program {d.group(1)}")
                lst = carries[d.group(4)] if d.group(4) else (d.group(3) or "")
                carry = dict(tuple(x.strip() for x in it.split("-", 1)) for it in split_args(lst))
                programs[d.group(1)] = {"file": d.group(2), "carry": carry,
                                        "once": [x.strip() for x in split_args(d.group(5) or "")]}
            out.append(piece[:at] + "\n" * piece[at:].count("\n"))
            continue
        m = _KEY.match(piece, at)   # (after the comments before the clause)
        if not m:
            out.append(piece)
            continue
        lead = piece[:m.start(1)]
        kind, pred = m.group(1), m.group(2)
        args, body = _head(piece[m.start(3):])
        if states.setdefault(pred, len(args)) != len(args):
            raise ValueError(f"{pred}: a state of arity {states[pred]}, here {len(args)}: {piece.strip()}")
        if kind == "add":
            head = f"{pred}__add({', '.join(args)})" if args else f"{pred}__add"
            out.append(f"{lead}{head}" + (f" :- {body}." if body else "."))
        else:
            vs = [f"S__{k + 1}" for k in range(len(args))]
            goals = [f"{pred}({', '.join(vs)})" if vs else pred]
            goals += [f"{v} = {x}" for v, x in zip(vs, args) if x != "_"]
            if body:
                goals.append(body)
            head = f"{pred}__del({', '.join(vs)})" if vs else f"{pred}__del"
            out.append(f"{lead}{head} :- {', '.join(goals)}.")
    tail = ["", "% (the view's state, events: pdl.view)"]
    decl = [f"{p}/{n}" for p, n in {**EVENTS, **INPUTS}.items()]
    for p, n in states.items():
        decl += [f"{p}/{n}", f"{p}__add/{n}", f"{p}__del/{n}"]
        vs = ", ".join(f"S__{k + 1}" for k in range(n))
        call = lambda q: f"{q}({vs})" if n else q
        tail.append(f"{call(p + '__next')} :- {call(p)}, \\+ {call(p + '__del')}.")
        tail.append(f"{call(p + '__next')} :- {call(p + '__add')}.")
    # in_browser: holds when pdl runs in the visitor's browser (the static site, Pyodide: one Python
    # of a few GB at most, no GPU) - a page then offers what fits there (the philosophers: fewer seats)
    decl.append("in_browser/0")
    if __import__("sys").platform == "emscripten":
        tail.append("in_browser.")
    tail.insert(2, f":- dynamic {', '.join(decl)}.")
    meta = {"state": {p: p + "__next" for p in states}, "arity": dict(states), "events": list(EVENTS),
            "programs": programs}
    body = "".join(out)
    for nm in programs:   # (trainer:p, its program's p: one name, quoted)
        body = re.sub(r"(?<![\w'])" + nm + r":([a-z]\w*)", lambda m: f"'{nm}:{m.group(1)}'", body)
    return body + "\n".join(tail) + "\n", meta


# ----------------------------------------------------------------------------- the view's name space
PREFIX = "view:"   # (the view's own predicates, apart from the program's: no name is shared by accident)
_INCLUDE = re.compile(r":-\s*include\(\s*'?([^')\s]+)'?\s*\)\s*\.|#include\s+\"([^\"]+)\"\s*\.?")
_USE = re.compile(r":-\s*use_view\(\s*'?([\w./-]+?)'?\s*\)\s*\.")
VIEWS = __import__("pathlib").Path(__file__).with_name("views")   # (pdl's own view libraries: sketch.view, ...)


def use_views(text: str, base: str | None, seen: set | None = None) -> str:
    """The view with the libraries it uses (:- use_view(sketch).) appended, each once: rules
    for the page that any view may share - a NAME.view next to the view, else pdl/views'.
    (Appended: the view's own lines keep their numbers.)"""
    from pathlib import Path
    seen = set() if seen is None else seen
    libs = []

    def cut(m):
        name = m.group(1)
        name = name if name.endswith(".view") else name + ".view"
        if name not in seen:
            seen.add(name)
            here = Path(base) / name if base else None
            f = here if here is not None and here.is_file() else VIEWS / name
            if not f.is_file():
                raise ValueError(f"use_view: no view library {name} (next to the view, or in pdl/views)")
            libs.append(use_views(f.read_text(), str(f.parent), seen))
        return ""
    body = _USE.sub(cut, text)
    return body + "".join("\n" + t for t in libs)


def build(text: str, base: str, sources: dict | None = None):
    """A view as a program: (parsed Program, names). The program the view includes is read
    as it is; the view's own predicates (every one its clauses define: the scene, its helpers,
    the events, its state) are renamed view:p, so they never meet the program's of the same
    name - but a state the program reads (an input: used there, defined nowhere there, as
    ask_fun/3 in Post's lattice) keeps its name, and is the program's input. The view reads
    the program's predicates by their names (one of its own shadows a program's).
    sources: {file: text}, an included file's text (as edited) in place of the file's.
    names: {"p/n": the engine's name} for the scene, the events and the state, and
    state: {p: next} and events: [...] (engine names), for run_session(settle=)."""
    from .parser import Atom, Collect, Neg, Program, Rule, parse
    from .program import read
    compiled, meta = compile_view(use_views(text, base))
    prog_parts, domain = [], {}

    def note(src):   # (the program's constraint domain: :- domain(...), kept for its engine)
        for k in ("domain", "fd_size", "fd_limit"):
            if getattr(src, k) is not None and k not in domain:
                domain[k] = getattr(src, k)
        return src.text

    def cut(m):   # (an include: the program's, apart; its lines kept blank, for the view's line numbers)
        f = m.group(1) or m.group(2)
        prog_parts.append(sources[f] if sources and f in sources else note(read(f":- include('{f}').", base=base)))
        return "\n" * m.group(0).count("\n")
    view_text = _INCLUDE.sub(cut, compiled)
    prog_text = "\n".join(prog_parts)
    from .program import maybe_directives
    if maybe_directives(prog_text):
        prog_text = note(read(prog_text, base=base))
    prog = parse(prog_text) if prog_text.strip() else Program([])
    params = {}   # (a state the program gives by facts alone: a parameter, the facts its start)
    for p, n in meta["arity"].items():
        rs = [r for r in prog.rules if (r.head.pred, len(r.head.args)) == (p, n)]
        if rs and all(not r.body for r in rs):
            params[(p, n)] = rs
    if params:
        prog = Program([r for r in prog.rules if (r.head.pred, len(r.head.args)) not in params],
                       frozenset(prog.dynamic) | set(params), prog.syntax, prog.hints)
    defined = {(r.head.pred, len(r.head.args)) for r in prog.rules}
    inputs = set(prog.dynamic)   # (what the program reads: its dynamic predicates, its bodies' atoms)
    for r in prog.rules:
        for l in r.body:
            a = l.atom if isinstance(l, Neg) else l
            if isinstance(a, Atom):
                inputs.add((a.pred, len(a.args)))
    view = parse(view_text, defined=defined | set(prog.dynamic))
    own = {(r.head.pred, len(r.head.args)) for r in view.rules} | set(view.dynamic)
    shared = set()
    for p, n in meta["arity"].items():
        if (p, n) in defined:
            raise ValueError(f"the view's state {p}/{n} is defined by the program's rules: a state is the view's "
                             f"own, an input the program reads (declared dynamic there), or a parameter (given "
                             f"there by facts alone)")
        if (p, n) in inputs or (p, n) in params:
            shared.add((p, n))
    progs = meta["programs"]
    reads = set()   # (trainer:p in a body, not given by the view: the sub-program's p, copied in)
    for r in view.rules:
        for l in r.body:
            a = l.atom if isinstance(l, Neg) else l
            if isinstance(a, Atom) and ":" in a.pred and a.pred.split(":", 1)[0] in progs:
                reads.add((a.pred, len(a.args)))
    writes = {(p, n) for p, n in own if ":" in p and p.split(":", 1)[0] in progs}
    reads -= writes
    linked = reads | writes
    private = own - shared - linked
    private_names = {p for p, _ in private}

    def name(p, n):
        mine = (p, n) in private or (p.removesuffix("#0"), 0) in private or (n == 0 and (p + "#0", 1) in private)
        return PREFIX + p if mine else p   # (p/0 is p#0(0): either way)

    def atom(a):
        return Atom(name(a.pred, len(a.args)), a.args, a.split) if isinstance(a, Atom) else a

    def lit(l):
        if isinstance(l, Atom):
            return atom(l)
        if isinstance(l, Neg):
            return Neg(atom(l.atom))
        if isinstance(l, Collect):
            return Collect(PREFIX + l.aux if l.aux in private_names else l.aux, l.kind, l.nkeys, l.args)
        return l
    rules = [Rule(atom(r.head), [lit(l) for l in r.body], r.demand_only, r.line) for r in view.rules]
    for key, facts in params.items():   # (a parameter's start: the view's facts for it, else the program's)
        if not any((r.head.pred, len(r.head.args)) == key and not r.body for r in view.rules):
            rules += facts
    merged = Program(prog.rules + rules, frozenset(prog.dynamic) | {(name(p, n), n) for p, n in view.dynamic}
                     | reads | set(params), prog.syntax | view.syntax, prog.hints + view.hints)
    names = {f"{p}/{n}": name(p, n) for p, n in own}
    for ev, n in {**EVENTS, **INPUTS}.items():
        names[f"{ev}/{n}"] = name(ev, n)
    subs = {nm: dict(d, read=sorted(p for p, _ in reads if p.startswith(nm + ":")),
                     write=sorted(p for p, _ in writes if p.startswith(nm + ":"))) for nm, d in progs.items()}
    out = {"names": names,
           "state": {name(p, n): name(p + "__next", n) for p, n in meta["arity"].items()},
           "events": [name(ev, n) for ev, n in EVENTS.items()],
           "programs": subs,
           "domain": domain,   # (Engine's domain, fd_size, fd_limit: the program's :- domain)
           "hints": text + "\n" + prog_text}   # (for %! device and the like: the view's, the program's)
    return merged, out
