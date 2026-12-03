"""An interactive toplevel for pdl, modelled on SWI-Prolog's:

    pdl -i [files ...]          (or: python -m pdl -i ...)

    ?- consult('tc.lp').
    true.

    ?- path(a, X).
    X = b ;
    X = c.

A query is a goal in pdl's syntax (a conjunction of literals, comparisons, negations and body
aggregates). A complete program is evaluated once (on its first query) and kept; a query then
runs as a small program over that model. A program with rules that are only safe on demand
(Prolog-style list predicates such as app/3, facts with variables) is queried on demand
(magic sets), as Prolog would. help/0 lists the built-in commands; emacs/pdl-mode.el runs this
toplevel from Emacs, like prolog-mode does SWI-Prolog.

Built-in commands are the functions cmd_* (COMMANDS maps name and arity to them). They get
their arguments as text (split with clause_end, split_args, as_call) and return True / False
(print true. / false.) or None (they printed their answer). Any other goal is a query, run
as the body of a rule query__(Vars) :- Goal.
"""
from __future__ import annotations

import os
import re
import sys
import time

from .parser import ParseError, parse
from .program import ProgramError, Source, read
from .reader import ReadError
from .render import value_text
from .parser import _value_text

BANNER = """PLATO Datalog  {version}
device {device}  ·  sets at a time, on tensors
the built-in commands: ?- help.
"""   # (the same words as the coloured banner beside the logo: pdl/term.py Style.intro)

HELP = """Built-in commands (goals at the ?- prompt):
  consult(File), [File, ...]   load program files (again: replace them); ensure_loaded(File)
  unload_file(File)            forget a file
  load_program(File)           consult File as the whole program (unload the others; Emacs's C-c C-b)
  make                         reload the files that changed on disk
  [user]                       type clauses, ended by end_of_file. or Ctrl-D
  listing, listing(Name), listing(Name/Arity)
                               the clauses of the program (files and asserted ones)
  assert(C), asserta(C), assertz(C), retract(C), retractall(Head)
                               change the asserted clauses (not those of files)
  forall(Cond, Action)         true if every answer of Cond is an answer of Action
  time(Goal)                   answer Goal and print the time it took
  model                        print the whole model (as pdl prints it; #show applies)
  check                        list predicates that are used but defined nowhere
  why(Goal)                    Goal's answers, each with its proof: the rules (and their lines)
                               and the facts that derive it
  why_not(Atom)                why Atom (_ for any value) is not derived: for each rule, how far
                               its body gets, literal by literal
  statistics                   strata, iterations and relation sizes of the last evaluation
  set_prolog_flag(Flag, Value), current_prolog_flag(Flag, Value)
                               flags: device (cpu | mps | cuda), domain (dbm | oct | fd),
                               demand (auto | true | false), max_iterations, answers (how
                               many answers to print), fd_size, profile (true | false:
                               after each goal, print time, CPU, memory and GPU use)
  pwd, cd(Dir), ls             the working directory
  web, web(Port), web(open), web(stop)
                               serve the program's folder as pages (pdl web), in the background,
                               or with no program, all the examples: on 8765 or the next free
                               port; open: in the browser too
  help, halt
Any other goal is a query: path(a, X).   path(X, Y), X != Y.   cost(X, C), C > 3.
Answers are sets: each distinct one is printed once."""


class Halt(Exception):
    """halt/0: leave the toplevel."""


class QueryError(Exception):
    """An error in a goal (reported as ERROR: ..., like the parser's)."""


# ----------------------------------------------------------------------------- reading clauses
def clause_end(text: str, start: int = 0) -> int | None:
    """The index of the '.' that ends the first clause of text (from index start), or None if
    it is incomplete. A full stop is a '.' followed by white space or the end, outside strings,
    quoted atoms and comments, and not part of '..' or a number."""
    i, n = start, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if c == "%":   # (// is integer division, not a comment)
            j = text.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        if c == "." and (i + 1 == n or text[i + 1].isspace()) and (i == start or text[i - 1] != "."):
            return i
        i += 1
    return None


def split_args(text: str) -> list[str]:
    """Top-level comma-separated arguments (outside brackets, strings and quoted atoms)."""
    out, depth, cur, i = [], 0, [], 0
    while i < len(text):
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < len(text) and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            cur.append(text[i:j + 1])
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


def as_call(goal: str):
    """(name, [argument texts]) if goal is one call name or name(...), else None."""
    m = re.fullmatch(r"\s*([a-z][A-Za-z0-9_]*)\s*(?:\((.*)\))?\s*", goal, re.S)
    if not m:
        return None
    if m.group(2) is not None:  # the parenthesis must close at the end
        depth = 0
        for k, c in enumerate(goal[goal.index("(", m.start(1)):]):
            depth += c == "("
            depth -= c == ")"
            if depth == 0 and goal[goal.index("(", m.start(1)) + k + 1:].strip():
                return None
    return m.group(1), (split_args(m.group(2)) if m.group(2) is not None else [])


def unquote(a: str) -> str:
    """An argument text without its quotes ('tc.lp' -> tc.lp)."""
    a = a.strip()
    if len(a) >= 2 and a[0] == a[-1] and a[0] in "'\"":
        return a[1:-1]
    return a


# a variable (group 2), or a string, quoted atom or comment (group 1) to skip over
_VAR = re.compile(r"""("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|%[^\n]*)|\b([A-Z_][A-Za-z0-9_]*)\b""")


def goal_vars(goal: str) -> list[str]:
    """The named variables of a goal, in order of first occurrence (not _ or _Name)."""
    out = []
    for m in _VAR.finditer(goal):
        v = m.group(2)
        if v and not v.startswith("_") and v not in out:
            out.append(v)
    if any(w in goal for w in ("findall", "aggregate_all", "bagof", "setof")):
        from .parser import collect_locals
        local = collect_locals(goal)   # (left unbound by Prolog: not part of an answer)
        out = [v for v in out if v not in local]
    return out


def all_vars(goal: str) -> tuple[str, list[str]]:
    """The goal with each anonymous _ renamed apart, and all its variables (also _Name ones):
    under set semantics, a solution of the goal is a distinct binding of all of them."""
    k = [0]

    def ren(m):
        if m.group(2) == "_":
            k[0] += 1
            return f"_Anon{k[0]}"
        return m.group(0)
    goal = _VAR.sub(ren, goal)
    names = []
    for m in _VAR.finditer(goal):
        if m.group(2) and m.group(2) not in names:
            names.append(m.group(2))
    return goal, names


def head_of(clause: str) -> tuple[str, int] | None:
    """(name, arity) of a clause's head, from its text."""
    head = clause.split(":-", 1)[0].strip()
    c = as_call(head.replace(";", ","))
    if c is None:
        return None
    return c[0], len(c[1])


# ----------------------------------------------------------------------------- the session
class Session:
    """The state of a toplevel: the consulted files and asserted clauses (the program), the
    flags, and the evaluated model, kept until the program or a flag changes (dirty())."""

    def __init__(self, out=None, device: str = "auto", **flags):
        from .cli import _device
        self.out = out or sys.stdout
        self.files: list[str] = []          # consulted files, in order
        self.mtimes: dict[str, float] = {}
        self.user: list[str] = []           # asserted clauses (and those of [user])
        self.flags = {"device": _device(device), "domain": None, "demand": "auto",
                      "max_iterations": None, "answers": 100, "fd_size": None, "profile": "false"}
        self.flags.update({k: v for k, v in flags.items() if v is not None})
        self.engine = None                  # the evaluated model (complete mode)
        self.loaded = None                  # the engine check_program loaded (the model's, once run)
        self.parsed = None                  # the program parsed (conditional), once per change
        self.src: Source | None = None
        self.last_time = 0.0
        self.evaluated: float | None = None  # seconds evaluating the program in this goal
        self.last_demand = None             # (engine, stats, goal) of the last query on demand
        self.style = None                   # a person's terminal: colours (pdl/term.py; set by Toplevel)
        self.web = None                     # pdl web serving in the background (web/0; pdl/web/server.py)
        self.on_say = None                  # (called before output: a goal's busy shimmer stops)

    # -- output
    def say(self, *lines, raw: bool = False):
        if self.on_say:
            self.on_say()
        for line in lines:
            if self.style and not raw:
                line = "\n".join(self.style.paint(x) for x in str(line).split("\n"))
            print(line, file=self.out)
        self.out.flush()

    # -- the program
    def source(self) -> Source:
        """The program: the consulted files, then the asserted clauses (read once per change)."""
        if self.src is None:
            src = Source("")
            seen: set = set()
            for f in self.files:
                with open(f) as fh:
                    read(fh.read(), os.path.dirname(os.path.abspath(f)), src, None, seen)
                src.files.append(f)
            if self.user:
                read("\n".join(self.user) + "\n", os.getcwd(), src, None, seen)
            self.src = src
        return self.src

    def dirty(self):
        """The program or a flag changed: forget the program and its model."""
        self.engine, self.src, self.last_demand, self.loaded, self.parsed = None, None, None, None, None

    def engine_kw(self) -> dict:
        src = self.source()
        domain = self.flags["domain"] or src.domain or "dbm"
        kw = {"domain": domain, "max_iterations": self.flags["max_iterations"], "unknown": "error"}
        if domain == "fd":
            kw["fd_size"] = self.flags["fd_size"] or src.fd_size or 8
            kw["fd_limit"] = src.fd_limit
        return kw

    def make_engine(self, text):
        from .engine import Engine
        return Engine(text, device=self.flags["device"], **self.engine_kw())

    def demand_mode(self) -> bool:
        """Are queries answered on demand (flag demand, or auto: some rule needs it)?"""
        if self.flags["demand"] in (True, "true"):
            return True
        if self.flags["demand"] in (False, "false"):
            return False
        return any(r.demand_only for r in self.program().rules)

    def program(self):
        """The program parsed (conditional: rules safe on demand only accepted), once per change."""
        if self.parsed is None:
            self.parsed = parse(self.source().text, conditional=True)
        return self.parsed

    def model(self):
        """The evaluated program (complete mode), evaluated on first use."""
        if self.engine is None:
            e = self.loaded or self.make_engine(self.source().text)
            self.loaded = None
            t = time.perf_counter()
            e.run()
            self.last_time = time.perf_counter() - t
            self.evaluated = (self.evaluated or 0.0) + self.last_time
            self.engine = e
        return self.engine

    def check_program(self):
        """Parse and load the program (no evaluation): report errors at consult time."""
        if not self.demand_mode():   # (else parsed: demand_mode parses it)
            self.loaded = self.make_engine(self.source().text)

    # -- queries
    def answers(self, head_args: list[str], goal: str) -> list[tuple]:
        """The distinct answers (decoded values of head_args) of goal, sorted. On demand, by
        magic sets over the program and the query rule; else the query rule runs as a program
        of its own over the model's relations that it uses."""
        if head_args:
            qhead = f"query__({', '.join(head_args)})"
            qpred = "query__"
        else:
            qhead, qpred = "query__", "query__#0"
        qrule = f"{qhead} :- {goal}."
        if self.demand_mode():
            from .magic import Demand
            made = []

            def make(text):
                made.append(self.make_engine(text))
                return made[-1]
            d = Demand(self.source().text + "\n" + qrule + "\n", make)
            arity = max(1, len(head_args))
            t = time.perf_counter()
            rows = d.answers(qpred, [[None] * arity])[0]
            self.last_time = time.perf_counter() - t
            self.last_demand = (made[-1] if made else None, dict(d.stats), goal)
            from .swi import to_value
            rows = [tuple(to_value(x) for x in r) for r in rows]
        else:
            e = self.model()
            from .parser import by_arity
            text = self.source().text
            if getattr(self, "_ops_for", None) != text:     # (the program's operators, for the goal)
                from .parser import program_ops
                self._ops, self._ops_for = program_ops(text), text
            defined = set()
            for p, n in e.arity.items():   # (the program's predicates win over built-ins)
                name = p.split("#")[0]
                if "/" in name:
                    name, _, k = name.rpartition("/")
                    n = int(k)
                defined.add((name, n))
            prog = by_arity(parse(qrule, ops=self._ops, defined=defined),
                            {p.rpartition("/")[0] for p in e.arity if "/" in p})
            used = {a.pred for r in prog.rules for l in r.body
                    for a in ([l] if hasattr(l, "pred") else [getattr(l, "atom", None)]) if a is not None}
            defined = {r.head.pred for r in prog.rules}
            for p in sorted(used - defined):
                if p in e.clp:
                    raise QueryError(f"{p.split('#')[0]} is a constrained predicate: query it alone, as one atom")
                if p not in e.arity:
                    name = p.split("#")[0].rpartition("/")[0] or p.split("#")[0]
                    raise QueryError(f"Unknown procedure: {name}/{0 if p.endswith('#0') else _arity(prog, p)}")
            q = self.make_engine(prog)
            for p in sorted(used - defined):
                rows = e.tuples(p)
                if rows:
                    q.add_facts(p, sorted(rows, key=repr))
            t = time.perf_counter()
            q.run()
            self.last_time = time.perf_counter() - t
            rows = list(q.tuples(qpred)) if qpred in q.rels else []
        if not head_args:
            return [()] if rows else []
        return sorted(set(rows), key=_order)

    def constrained_atom(self, goal: str):
        """A query that is one atom of a constrained predicate: ((name, [argument texts]),
        the model), else None."""
        e = None if self.demand_mode() else self.model()
        m = re.fullmatch(r"\s*([a-z][A-Za-z0-9_]*)\((.*?);(.*)\)\s*", goal, re.S) if ";" in goal else None
        if m:   # p(G1, .. ; C1, ..), the ground part possibly empty: p(; C1, ..)
            c = (m.group(1), (split_args(m.group(2)) if m.group(2).strip() else []) + split_args(m.group(3)))
        else:
            c = as_call(goal)
        if e is None or c is None or c[0] not in e.clp:
            return None
        return c, e


def _arity(prog, p):
    """The arity of p where it is used in a body of prog ("?" if it is not)."""
    for r in prog.rules:
        for l in r.body:
            a = getattr(l, "atom", l)
            if getattr(a, "pred", None) == p:
                return len(a.args)
    return "?"


def _order(row):
    """Sort key of an answer: numbers before symbols and terms."""
    return tuple((0, x) if isinstance(x, (int, float)) else (1, str(x)) for x in row)


# ----------------------------------------------------------------------------- the toplevel
class Toplevel:
    """Reads goals from inp (a terminal: with line editing) and runs them in a session."""

    def __init__(self, session: Session, inp=None):
        self.s = session
        self.inp = inp or sys.stdin
        self.pending = ""   # input read after the last full stop
        self.tty = self.inp.isatty() and sys.stdout.isatty()
        if session.out is sys.stdout:   # (a person at a terminal, or PDL_COLOR: pdl's colours)
            from .term import Style
            session.style = Style.detect(self.inp, sys.stdout)
        if self.tty:
            try:
                import readline  # noqa: F401  (line editing and history)
            except ImportError:
                pass

    def readline(self, prompt: str) -> str | None:
        if self.s.on_say:   # (a goal that reads input, [user]: no shimmer over the prompt)
            self.s.on_say()
        if self.tty:
            try:
                return input(self.s.style.prompt(prompt) if self.s.style else prompt) + "\n"
            except EOFError:
                return None
        self.s.out.write(prompt)
        self.s.out.flush()
        line = self.inp.readline()
        return line if line else None

    def read_clause(self, prompt="?- ") -> str | None:
        """The next clause (without its full stop), or None at the end of input."""
        buf, self.pending = self.pending, ""
        p = prompt
        while True:
            end = clause_end(buf)
            if end is not None:
                self.pending = buf[end + 1:].lstrip()
                return buf[:end].strip()
            line = self.readline(p)
            if line is None:
                return None if not buf.strip() else buf.strip()
            buf += line
            if clause_end(buf) is not None:
                continue
            if not buf.strip():
                buf = ""
                continue
            p = "|    "

    def loop(self, banner: bool = True):
        """Read and run goals until halt or the end of input. banner: greet first (main shows
        a terminal's animated logo itself, before consulting the files)."""
        if banner and self.s.style:   # (the logo lights up, the banner is typed beside it)
            self.s.style.intro(self.s.out, _version(), self.s.flags["device"])
        elif banner:
            self.s.say(BANNER.format(version=_version(), device=self.s.flags["device"]).rstrip(), "")
        self.pending = ""
        while True:
            try:
                goal = self.read_clause()
            except KeyboardInterrupt:       # (C-c C-c in Emacs: drop the input, new prompt)
                self.pending = ""
                self.s.say("", "% Interrupted", "")
                continue
            if goal is None:
                self.s.say("", "% halt")
                return
            if goal.startswith("?-"):       # (a goal typed or pasted with its prompt: as SWI does)
                goal = goal[2:].strip()
            if not goal:
                continue
            try:
                self.run(goal)
            except Halt:
                return
            except KeyboardInterrupt:
                self.s.say("% Interrupted")
            self.s.say("")

    def run(self, goal: str):
        """Run one goal, printing its answer or error (and, with the profile flag, its
        resource use)."""
        s = self.s
        if s.style:   # (a shimmer while it runs, gone before the first line of output)
            with s.style.busy(s.out, s.flags["device"]) as busy:
                s.on_say = busy.stop
                try:
                    return self._run_profiled(goal)
                finally:
                    s.on_say = None
        return self._run_profiled(goal)

    def _run_profiled(self, goal: str):
        s = self.s
        if s.flags["profile"] not in (True, "true"):
            return self._run(goal)
        from .usage import report, snapshot
        s.evaluated = None
        before = snapshot(s.flags["device"], start=True)
        try:
            self._run(goal)
        finally:
            s.say(report(before, snapshot(s.flags["device"]), s.evaluated))

    def _run(self, goal: str):
        try:
            ok = command(self, goal)
        except Halt:
            raise
        except (ParseError, ReadError, ProgramError, QueryError, ValueError, RuntimeError, MemoryError,
                OSError, TypeError) as ex:
            msg = str(ex).replace("query__ :- ", "").replace("query__", "query")
            msg = re.sub(r"^line \d+: ", "", msg)   # (a goal's own line: a file's error names the file)
            self.s.say(f"ERROR: {msg}")
            return
        if ok is not None:
            self.s.say("true." if ok else "false.")


def _version():
    from .cli import VERSION
    return VERSION


# ----------------------------------------------------------------------------- commands
def command(top: Toplevel, goal: str):
    """Run one goal. Returns True / False to print true. / false., or None if the goal
    printed its own answer."""
    s = top.s
    g = goal.strip()
    if g.startswith("[") and g.endswith("]"):
        items = split_args(g[1:-1])
        if items == ["user"]:
            return consult_user(top)
        for f in items:
            consult(s, unquote(f))
        return True
    c = as_call(g)
    name, args = c if c else (None, [])
    if name in COMMANDS and len(args) in COMMANDS[name][0]:
        return COMMANDS[name][1](top, *args)
    return query(s, g)


def find_file(name: str) -> str:
    """The file name, else name.lp, else name.pl."""
    for cand in (name, name + ".lp", name + ".pl"):
        if os.path.isfile(cand):
            return cand
    raise OSError(f"source_sink `{name}' does not exist")


def consult(s: Session, name: str):
    """Load (or reload) a file into the program, as SWI-Prolog does, warning of singleton
    variables. If the program does not load with it, the file is left out again."""
    path = os.path.abspath(find_file(name))
    t = time.perf_counter()
    if path not in s.files:
        s.files.append(path)
    s.mtimes[path] = os.path.getmtime(path)
    s.dirty()
    try:
        s.check_program()
    except Exception as ex:
        s.files.remove(path)  # (SWI keeps what loaded; a program here is all or nothing)
        s.dirty()
        raise _located(path, ex) from None
    with open(path) as f:
        text = f.read()
    n = 0
    for line, c in _clauses_at(text):
        n += 1
        # variables that occur once (outside strings, quoted atoms and comments)
        once = [v for v in set(re.findall(r"\b([A-Z][A-Za-z0-9_]*)\b", _VAR.sub(
            lambda m: m.group(0) if m.group(2) else " ", c))) if len(re.findall(rf"\b{v}\b", c)) == 1]
        if once:
            s.say(f"Warning: {path}:{line}: Singleton variables: [{','.join(sorted(once))}]")
    if s.flags["demand"] == "auto" and s.demand_mode():
        s.say("% (some rules are safe only on demand: queries are answered on demand, by magic sets)")
    rel = os.path.relpath(path)
    s.say(f"% {path if rel.startswith('..') else rel} compiled, {n} clauses, {time.perf_counter() - t:.3f} sec")


def _located(path: str, ex: Exception) -> Exception:
    """The error of loading a program, as path:LINE: message if it is in that file (the line
    of the file itself, found by parsing the file alone)."""
    try:
        with open(path) as f:
            text = f.read()
        parse(read(text, os.path.dirname(path)).text, conditional=True)
    except (ParseError, ProgramError) as own:
        m = re.search(r"line (\d+): ?(.*)", str(own), re.S)
        if m:
            return ParseError(f"{path}:{m.group(1)}: {m.group(2)}")
        return ParseError(f"{path}: {own}")
    except Exception:
        pass
    return type(ex)(f"{path}: {ex}") if isinstance(ex, (ParseError, ProgramError, ValueError, RuntimeError)) else ex


def consult_user(top: Toplevel):
    """[user]: read clauses up to end_of_file (or the end of input) and assert them."""
    s = top.s
    lines = []
    while True:
        c = top.read_clause("|: ")
        if c is None or c == "end_of_file":
            break
        lines.append(c + ".")
    s.user += lines
    s.dirty()
    s.check_program()
    s.say(f"% user://1 compiled, {len(lines)} clauses")
    return True


def _clauses_at(text: str):
    """(line, clause) for the clauses of a program text (directives and comments skipped)."""
    line, at = 1, 0
    while True:   # (an index into the text: slicing off each clause would copy the rest, n^2)
        end = clause_end(text, at)
        if end is None:
            return
        raw = text[at:end]
        c = re.sub(r"%[^\n]*", "", raw).strip()
        start = line   # (the clause's first line: not the blank and comment lines before it)
        for ln in raw.split("\n"):
            if ln.strip() and not ln.strip().startswith("%"):
                break
            start += 1
        line += raw.count("\n")
        at = end + 1
        if c and not c.startswith("#"):
            yield start, c


def _clauses(text: str):
    """The clauses of a program text (directives and comments skipped)."""
    return (c for _, c in _clauses_at(text))


def cmd_ensure_loaded(top, f):
    path = os.path.abspath(find_file(unquote(f)))
    if path not in top.s.files:
        consult(top.s, unquote(f))
    return True


def cmd_consult(top, f):
    f = f.strip()
    for x in (split_args(f[1:-1]) if f.startswith("[") else [f]):
        consult(top.s, unquote(x))
    return True


def cmd_load_program(top, f):
    """Consult File as the whole program: the other consulted files are unloaded (if File
    loads; otherwise the program stays as it was). Asserted clauses are kept."""
    s = top.s
    path = os.path.abspath(find_file(unquote(f)))
    old = list(s.files)
    s.files = [x for x in s.files if x == path]
    try:
        consult(s, unquote(f))
    except Exception:
        s.files = old
        s.dirty()
        raise
    gone = [x for x in old if x != path]
    for x in gone:
        rel = os.path.relpath(x)
        s.say(f"% {x if rel.startswith('..') else rel} unloaded")
    if gone and s.user:
        s.say(f"% ({len(s.user)} asserted clause{'s' if len(s.user) > 1 else ''} kept: retractall/1 removes them)")
    return True


def cmd_unload(top, f):
    path = os.path.abspath(find_file(unquote(f)))
    if path in top.s.files:
        top.s.files.remove(path)
        top.s.dirty()
    return True


def cmd_make(top):
    s = top.s
    changed = [f for f in s.files if os.path.exists(f) and os.path.getmtime(f) != s.mtimes.get(f)]
    for f in changed:
        consult(s, f)
    if not changed:
        s.say("% Nothing to reload")
    return True


def cmd_listing(top, spec=None):
    s = top.s
    want = None
    if spec is not None:
        m = re.fullmatch(r"\s*([a-z][A-Za-z0-9_]*)\s*(?:/\s*(\d+))?\s*", unquote(spec))
        if not m:
            raise QueryError(f"listing/1: Name or Name/Arity expected: {spec}")
        want = (m.group(1), int(m.group(2)) if m.group(2) else None)
    groups: dict = {}
    sources = []
    for f in s.files:
        with open(f) as fh:
            sources.append((f, fh.read()))
    sources.append(("user", "\n".join(s.user)))
    for origin, text in sources:
        for c in _clauses(text):
            h = head_of(c)
            if h is None:
                continue
            if want and (h[0] != want[0] or (want[1] is not None and h[1] != want[1])):
                continue
            groups.setdefault(h, []).append((origin, c))
    if want and not groups:
        raise QueryError(f"listing/1: no predicate {want[0]}" + (f"/{want[1]}" if want[1] is not None else ""))
    for (name, ar), cs in groups.items():
        if any(o == "user" for o, _ in cs):
            s.say(f":- dynamic {name}/{ar}.", "")
        for _, c in cs:
            s.say(_pretty(c) + ".")
        s.say("")
    return True


def _pretty(clause: str) -> str:
    """A clause as listing/1 prints it: one body literal per line."""
    c = re.sub(r"\s+", " ", clause).strip()
    if ":-" not in c:
        return c
    head, body = c.split(":-", 1)
    return head.strip() + " :-\n    " + ",\n    ".join(split_args(body.strip()))


def _clause_text(c: str) -> str:
    """The clause of assert((H :- B)) without its parentheses."""
    c = c.strip()
    if c.startswith("(") and c.endswith(")"):
        c = c[1:-1].strip()
    return c


def cmd_assert(top, c, at=None):
    """assert/1, assertz/1 (at the end) and asserta/1 (at=0: first)."""
    s = top.s
    c = _clause_text(c)
    parse(c + ".", conditional=True)  # (a syntax error is reported now)
    s.user.insert(len(s.user) if at is None else at, c + ".")
    s.dirty()
    return True


def cmd_asserta(top, c):
    return cmd_assert(top, c, 0)


def _matches(pattern: str, clause: str) -> bool:
    """Does an asserted clause match a pattern (variables match anything)?"""
    norm = lambda x: re.sub(r"\s+", "", x.rstrip("."))  # noqa: E731
    p, c = norm(pattern), norm(clause)
    if p == c:
        return True
    pc, cc = as_call(p.split(":-")[0]), as_call(c.split(":-")[0])
    if not pc or not cc or pc[0] != cc[0] or len(pc[1]) != len(cc[1]) or ":-" in p or ":-" in c:
        return False
    return all(re.fullmatch(r"[A-Z_][A-Za-z0-9_]*", a) or a == b for a, b in zip(pc[1], cc[1]))


def cmd_retract(top, c):
    s = top.s
    c = _clause_text(c)
    for i, u in enumerate(s.user):
        if _matches(c, u):
            del s.user[i]
            s.dirty()
            return True
    return False


def cmd_retractall(top, h):
    s = top.s
    before = len(s.user)
    s.user = [u for u in s.user if not _matches(_clause_text(h), u)]
    if len(s.user) != before:
        s.dirty()
    return True


def _bindings(s: Session, names: list[str], rows: list[tuple]):
    """Print answers like SWI-Prolog: X = a, Y = b ;  ...  ending with a full stop."""
    limit = s.flags["answers"]
    shown = rows[:limit] if limit else rows
    for i, row in enumerate(shown):
        text = ", ".join(f"{n} = {_value_text(v)}" for n, v in zip(names, row) if not n.startswith("_"))
        last = i == len(shown) - 1
        s.say(text + ("." if last and len(shown) == len(rows) else " ;"))
    if len(shown) < len(rows):
        s.say(f"% ... {len(rows) - len(shown)} more answers ({len(rows)} in all); "
              f"set_prolog_flag(answers, N) to show more")


def query(s: Session, goal: str):
    """Any goal that is not a command: print its answers (bindings of its named variables)."""
    atom = s.constrained_atom(goal)
    if atom is not None and (atom[1].dom.name == "fd" or atom[0][0] in atom[1].wclp or (
            all(re.fullmatch(r"[A-Z_][A-Za-z0-9_]*", a) for a in atom[0][1])
            and len(set(atom[0][1]) - {"_"}) == len([a for a in atom[0][1] if a != "_"]))):
        return constrained_query(s, *atom)   # (finite domains: its solutions, matched one by one)
    names = goal_vars(goal)
    if not s.demand_mode():
        from .parser import constrained_query_vars
        clp = constrained_query_vars(s.source().text, names, goal)
        if clp or atom is not None or _uses_constrained(s, goal):
            return constrained_goal(s, names, clp, goal)
    rows = s.answers(names, goal)
    if not names or not rows:
        return bool(rows)
    _bindings(s, names, rows)
    return None


def _uses_constrained(s: Session, goal: str) -> bool:
    """Does a goal call a constrained predicate (by name)?"""
    clp = s.model().clp
    return any(re.search(rf"\b{re.escape(p)}\s*\(", goal) for p in clp if "__" not in p)


def constrained_goal(s: Session, names: list, clp: set, goal: str):
    """A goal over constrained predicates (constants in their constrained arguments, more
    constraints, several atoms): answered by a rule query__(ground ; constrained) :- goal in
    the program, whose constrained variables the constraints of its answers bound."""
    ground = [n for n in names if n not in clp]
    cvars = [n for n in names if n in clp]
    head = f"query__({', '.join(ground)}{' ; ' + ', '.join(cvars) if cvars else ''})"
    if not names:
        head = "query__"
    e = s.make_engine(s.source().text + f"\n{head} :- {goal}.\n")
    e.run()
    if cvars:
        return constrained_query(s, ("query__", ground + cvars), e)
    pred = "query__" if names else "query__#0"
    rows = sorted(set(e.tuples(pred)), key=_order) if pred in e.rels else []
    if not names or not rows:
        return bool(rows)
    _bindings(s, names, rows)
    return None


def constrained_query(s: Session, call, e):
    """One atom of a constrained predicate: its stored tuples matching the ground arguments,
    each with its constraint over the constrained arguments (named as in the query)."""
    from .render import constraint_bounds, bounds_text
    name, args = call
    m, k = e.clp[name]
    weighted = name in e.wclp   # (and its value, last)
    if len(args) != m + k + weighted:
        raise QueryError(f"{name} has {m} ground and {k} constrained arguments" + (", and a value" if weighted else ""))
    if e.dom.name == "fd" or name in e.wclp:
        rows = sorted(e.solutions(name, 0, e.dom.D - 1), key=_order)
        names = [a if re.fullmatch(r"[A-Z][A-Za-z0-9_]*", a) else f"_{i}" for i, a in enumerate(args)]
        rows = [r for r in rows if all(not re.fullmatch(r"[a-z0-9].*", a) or value_text(v) == a
                                       for a, v in zip(args, r))]
        if not rows:
            return False
        _bindings(s, names, rows)
        return None
    cnames = [a if re.fullmatch(r"[A-Z][A-Za-z0-9_]*", a) else f"X{i + 1}" for i, a in enumerate(args[m:])]
    out = []
    for g, b in constraint_bounds(e, name):
        if all(re.fullmatch(r"[A-Z_][A-Za-z0-9_]*", a) or value_text(v) == a for a, v in zip(args[:m], g)):
            binds = [f"{a} = {value_text(v)}" for a, v in zip(args[:m], g) if re.fullmatch(r"[A-Z][A-Za-z0-9_]*", a)]
            cs = bounds_text(b, cnames)
            out.append(", ".join(binds + ([("{" + ", ".join(cs) + "}")] if cs else [])) or "true")
    if not out:
        return False
    for i, t in enumerate(out):
        s.say(t + ("." if i == len(out) - 1 else " ;"))
    return None










def cmd_forall(top, cond, action):
    s = top.s
    names = goal_vars(cond)
    a = set(s.answers(names, f"{cond}, {action}"))
    c = set(s.answers(names, cond))
    return c <= a


def cmd_time(top, goal):
    t = time.perf_counter()
    r = command(top, goal)
    if r is not None:
        top.s.say("true." if r else "false.")
    top.s.say(f"% {time.perf_counter() - t:.3f} seconds ({top.s.last_time:.3f} evaluation, "
              f"device {top.s.flags['device']})")
    return None


def cmd_model(top):
    from .render import model
    s = top.s
    if s.demand_mode():
        raise QueryError("the program is evaluated on demand: it has no complete model to print")
    e = s.model()
    mod = model(e, s.source().show)
    s.say(" ".join(a for p in mod for a in mod[p]))
    return True


def cmd_check(top):
    """check/0: warn of predicates used in bodies but defined nowhere."""
    s = top.s
    prog = s.program()
    defined = {r.head.pred for r in prog.rules}
    used = {}
    for r in prog.rules:
        for l in r.body:
            a = getattr(l, "atom", l)
            if hasattr(a, "pred") and a.pred not in defined:
                used.setdefault(a.pred, set()).add(f"{r.head.pred.split('#')[0]}/{len(r.head.args)}")
    for p, by in sorted(used.items()):
        name = p.split("#")[0]
        s.say(f"Warning: {name}/{0 if p.endswith('#0') else _arity(prog, p)}, which is referenced by "
              f"{', '.join(sorted(by))}, is not defined (no rules, no facts)")
    if not used:
        s.say("% No undefined predicates")
    return True


def cmd_why(top, goal):
    """why/1: a goal's answers, each with its proof tree (pdl/explain.py)."""
    from .explain import Explainer, tree_text
    s = top.s
    if s.demand_mode():
        raise QueryError("the program is evaluated on demand: it has no complete model to explain")
    r = Explainer(s).query(goal, limit=s.flags["answers"])
    if not r["count"]:
        s.say("% no answers")
        _say_why_not(s, r["why_not"])
        return False
    for a in r["answers"]:
        if r["names"]:
            s.say("% " + ", ".join(f"{n} = {_value_text(v)}" for n, v in zip(r["names"], a["row"])))
        for line in tree_text(a["proof"])[1:] or tree_text(a["proof"]):
            s.say(line)
    if r["count"] > len(r["answers"]):
        s.say(f"% ... {r['count'] - len(r['answers'])} more answers")
    s.say(f"% rules used: lines {', '.join(r['used'])}" if r["used"] else "% (facts only)")
    return True


def cmd_why_not(top, atom):
    """why_not/1: why an atom (with _ for any value) is not derived."""
    from .explain import Explainer
    from .parser import Atom, Const
    s = top.s
    if s.demand_mode():
        raise QueryError("the program is evaluated on demand: it has no complete model to explain")
    ex = Explainer(s)
    defined = {(p.split("#")[0].rsplit("/", 1)[0] if "/" in p else p.split("#")[0], n) for p, n in ex.e.arity.items()}
    prog = parse(f"x__ :- {atom}.", defined=defined)
    a = next((l for l in prog.rules[-1].body if isinstance(l, Atom)), None)
    if a is None:
        raise QueryError("why_not/1 takes an atom: why_not(path(d, a)), why_not(path(d, _))")
    n = len(a.args)
    pred = next((p for p in (a.pred, f"{a.pred}/{n}") if ex.e.arity.get(p) == n), a.pred)
    _say_why_not(s, ex.why_not(pred, [t.value if isinstance(t, Const) else None for t in a.args]))
    return True


def _say_why_not(s, r):
    if r.get("holds"):
        s.say(f"% {r['atom']} holds: ask why({r['atom']})")
        return
    s.say(f"% why not {r['atom']}:")
    if r.get("note"):
        s.say(f"%   {r['note']}")
    for x in r["rules"]:
        where = f"line {x['line']}: " if x.get("line") else ""
        s.say(f"%   {where}{x['rule']}")
        for st in x.get("steps", []):
            if st["count"] is None:
                continue
            drops = ", ".join(d["instance"] for d in st["dropped"]) + (f", ... {st['more']} more" if st.get("more") else "")
            s.say(f"%      {st['literal']:<28} {st['count']} binding{'s' if st['count'] != 1 else ''}"
                  + (f"   (dropped: {drops})" if drops else ""))
        if x.get("fails") is not None and x["fails"] >= 0:
            s.say(f"%      fails at {x['instance']}: {x['reason']}")
        elif x.get("fails") is not None:
            s.say(f"%      {x['reason']}")


def cmd_statistics(top):
    s = top.s
    from .cli import _stats
    if s.engine is None and s.last_demand is not None and s.last_demand[0] is not None:
        e, ds, goal = s.last_demand
        st = _stats(e)
        s.say(f"% the last query ({goal}) was answered on demand: {ds['engines']} magic-set program(s), "
              f"{ds['rounds']} round(s), {ds['seeds']} seed(s)",
              f"% device {s.flags['device']}, {st['Strata']} strata, {st['Iterations']} iterations, "
              f"{s.last_time:.3f} sec; its relations (with the rewritten and magic ones):")
        for p in sorted(e.rels):
            if e.size(p):
                s.say(f"%   {p:<24} {e.size(p):>10,}")
        return True
    if s.engine is None:
        s.say("% Nothing evaluated yet (the program is evaluated by its first query)")
        return True
    st = _stats(s.engine)
    s.say(f"% device {s.flags['device']}, {st['Strata']} strata ({st['GPU-resident']} GPU-resident), "
          f"{st['Iterations']} iterations, last evaluation {s.last_time:.3f} sec")
    for p, n in st["Sizes"].items():
        s.say(f"%   {p:<24} {n:>10,}")
    return True


_FLAG_VALUES = {"device": ("cpu", "mps", "cuda"), "domain": ("dbm", "oct", "fd"),
                "demand": ("auto", "true", "false"), "profile": ("true", "false")}


def cmd_set_flag(top, flag, value):
    s = top.s
    flag, value = unquote(flag), unquote(value)
    if flag not in s.flags:
        raise QueryError(f"set_prolog_flag/2: unknown flag {flag} (flags: {', '.join(s.flags)})")
    if flag in _FLAG_VALUES:
        if value not in _FLAG_VALUES[flag]:
            raise QueryError(f"set_prolog_flag/2: {flag} is one of {', '.join(_FLAG_VALUES[flag])}")
        s.flags[flag] = value
    else:
        s.flags[flag] = None if value in ("none", "default") else int(value)
    if flag != "profile":   # (the program's evaluation does not depend on it)
        s.dirty()
    return True


def cmd_current_flag(top, flag, value):
    """current_prolog_flag/2: a flag (or, for a variable, every flag) and its value."""
    s = top.s
    flag = unquote(flag)
    names = [flag] if flag in s.flags else list(s.flags) if re.fullmatch(r"[A-Z_].*", flag) else []
    if not names:
        return False
    for i, n in enumerate(names):
        v = s.flags[n]
        sep = "." if i == len(names) - 1 else " ;"
        vt = "default" if v is None else str(v)
        if re.fullmatch(r"[A-Z][A-Za-z0-9_]*", value.strip()):
            s.say((f"{flag} = {n}, " if len(names) > 1 or flag != n else "") + f"{value.strip()} = {vt}{sep}")
        else:
            return unquote(value) == vt
    return None


def cmd_pwd(top):
    top.s.say(f"% {os.getcwd()}/")
    return True


def cmd_cd(top, d="~"):
    os.chdir(os.path.expanduser(unquote(d)))
    return True


def cmd_ls(top):
    names = sorted(os.listdir("."))
    top.s.say("   ".join(n + ("/" if os.path.isdir(n) else "") for n in names if not n.startswith(".")))
    return True


WEB_PORTS = (8765, 8766, 8767, 8768)   # (web/0's ports, the first free one; then any the system gives)


def cmd_web(top, arg=None):
    """web/0, web/1: pdl web (pdl/web/server.py) in a thread of the toplevel, serving the folder of
    the program (its first file's; an example's main program: its group's, so the page has its
    files) or else the working directory; web(Port), web(open) (the browser too), web(stop)."""
    s = top.s
    a = unquote(arg) if arg is not None else None
    if a == "stop":
        if s.web is None:
            s.say("% pdl web is not running")
        else:
            stop_web(s)
            s.say("% pdl web stopped")
        return True
    if a not in (None, "open") and not re.fullmatch(r"\d+", a):
        raise QueryError(f"web/1: a port, open or stop: {arg}")
    if s.web is not None:
        if a == "open":
            _browse(s.web.page)
        s.say(f"% pdl web is already running: {s.web.page} (web(stop) stops it)")
        return True
    try:
        from .web.server import Background, TYPES, Workspace, example_roots
    except ImportError as ex:
        raise QueryError(f"pdl web cannot start here: {ex}") from None
    root, name = _web_root(s.files, TYPES, Workspace.main_of)
    if not s.files and (example_roots(here=True) or root is None):
        # (no program: the examples, as pdl web shows them - those of ./examples first, so in pdl's
        # folder its examples, not the one program at its top, fastfd/)
        root = [str(r) for r in example_roots()] or root
    if root is None:
        s.say(f"% no programs in {os.getcwd()} for pdl web (.lp or .pl files): consult one first, or cd(Dir)")
        return False
    ports = WEB_PORTS + (0,) if a in (None, "open") else (int(a),)
    for port in ports:
        if port and _answers(port):   # (something is there: never ours to take)
            continue
        try:
            web = Background(root, port, "cpu")
            break
        except OSError:
            continue
    else:
        s.say(f"% port {ports[0]} is in use: web. picks a free one")
        return False
    from urllib.parse import quote
    web.page = web.url + (f"#{quote(name)}" if name else "")
    s.web = web
    if isinstance(root, list):
        where = "the examples"
    else:
        rel = os.path.relpath(root)
        where = root if rel.startswith("..") else rel
    s.say(f"% pdl web: {web.page}", f"% (serving {where}; web(stop) stops it)")
    if a == "open":
        _browse(web.page)
    return True


def _web_root(files, types, main_of):
    """The folder web/0 serves and the program's name there (None: no program to show)."""
    from pathlib import Path
    if files:
        f = Path(files[0])
        group = f.parent.parent
        if main_of(f.parent) == f and group not in (Path.home(), Path(group.anchor)):
            return str(group), f"{f.parent.name}/{f.name}"   # (an example, GROUP/NAME/NAME.lp: its group)
        return str(f.parent), f.name
    d = Path.cwd()
    try:
        found = any((p.is_file() and p.suffix in types) or (p.is_dir() and main_of(p) is not None)
                    for p in d.iterdir() if not p.name.startswith("."))
    except OSError:
        found = False
    return (str(d), None) if found else (None, None)


def _answers(port: int) -> bool:
    """Does something answer on this port of this machine?"""
    import socket
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


def _browse(url: str):
    import webbrowser
    webbrowser.open(url)


def stop_web(s: Session):
    """Stop pdl web if web/0 started it (web(stop), and when the toplevel ends)."""
    if s.web is not None:
        web, s.web = s.web, None
        web.stop()


def cmd_help(top, _topic=None):
    top.s.say(top.s.style.help(HELP) if top.s.style else HELP, raw=bool(top.s.style))
    return True


def cmd_halt(top, _code=None):
    raise Halt


COMMANDS = {
    "consult": ((1,), cmd_consult), "ensure_loaded": ((1,), cmd_ensure_loaded),
    "load_files": ((1, 2), lambda t, f, *_: cmd_consult(t, f)), "unload_file": ((1,), cmd_unload),
    "make": ((0,), cmd_make), "listing": ((0, 1), cmd_listing), "load_program": ((1,), cmd_load_program),
    "assert": ((1,), cmd_assert), "assertz": ((1,), cmd_assert), "asserta": ((1,), cmd_asserta),
    "retract": ((1,), cmd_retract), "retractall": ((1,), cmd_retractall),
    "forall": ((2,), cmd_forall), "time": ((1,), cmd_time), "model": ((0,), cmd_model),
    "check": ((0,), cmd_check), "statistics": ((0,), cmd_statistics),
    "why": ((1,), cmd_why), "why_not": ((1,), cmd_why_not),
    "set_prolog_flag": ((2,), cmd_set_flag), "current_prolog_flag": ((2,), cmd_current_flag),
    "pwd": ((0,), cmd_pwd), "cd": ((0, 1), cmd_cd), "ls": ((0,), cmd_ls),
    "web": ((0, 1), cmd_web), "help": ((0, 1), cmd_help), "halt": ((0, 1), cmd_halt),
}


def main(files=(), device="auto", inp=None, out=None, **flags) -> int:
    """Consult files, then read goals from inp (default: standard input) until halt or its end."""
    s = Session(out=out, device=device, **flags)
    top = Toplevel(s, inp)
    if s.style:   # (a terminal: the logo first, then what the files say)
        s.style.intro(s.out, _version(), s.flags["device"])
    for f in files:
        try:
            consult(s, f)
        except (ParseError, ProgramError, OSError, ValueError, RuntimeError) as ex:
            s.say(f"ERROR: {ex}")
    try:
        top.loop(banner=not s.style)
    finally:
        stop_web(s)   # (quitting stops it)
    return 0
