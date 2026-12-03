"""Program files: the directives that act on files and on the text, handled before parsing.

    :- include('other.lp').      textual inclusion, relative to the including file (each file
    :- ensure_loaded(other).     once; a name without an extension also tries .lp and .pl)
    :- const(n = 10).            a named constant: the atom n is replaced by 10
    :- show(path/2).             print only these predicates (also show([p/1, q/2]); any number)
    :- show.                     print nothing but what show directives name (here: nothing)
    :- domain(fd(12)).           constrained variables over finite domains {0..11}
    :- domain(fd(12, 1000000)).  ... with at most 10^6 assignments per rule
    :- domain(dbm).  :- domain(oct).   difference bounds / octagons over the integers
    :- use_python('llm.py').     a Python file of external predicates (pdl/external.py),
                                 relative to the file, imported when the program is read

The same in clingo's style: #include "other.lp".  #const n = 10.  #show path/2.  #show.
#domain fd(12).  Both forms are directives only at the start of a clause. Command-line
options override the domain; constants given on the command line (-c n=20) override those
in the file, as in clingo. Other directives (op/3, dynamic/1, ...) belong to the parser.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field

from .reader import NIL, RAtom, RComp, ReadError, Reader, RNum, RStr, tokenize

_NAMES = ("include", "ensure_loaded", "const", "show", "domain", "use_python")
# a quick test: could the text hold a directive of this layer?
_MAYBE = re.compile(r"#\s*(?:include|const|show|domain)\b|:-\s*(?:include|ensure_loaded|const|show|domain|use_python)\b")


class ProgramError(Exception):
    """A malformed or unknown directive."""


@dataclass
class Source:
    """A program after directives: its text and what the directives asked for."""
    text: str
    show: set | None = None            # {(pred, arity)}; None: show every predicate
    domain: str | None = None          # dbm | oct | fd
    fd_size: int | None = None         # fd: values 0..fd_size-1
    fd_limit: int | None = None        # fd: most assignments per rule
    consts: dict = field(default_factory=dict)   # name -> value (file and command line)
    files: list = field(default_factory=list)    # the files read, includes too
    python: list = field(default_factory=list)   # the Python files of external predicates (use_python)


def maybe_directives(text: str) -> bool:
    """Might the text hold directives handled here (else read() would return it unchanged)?"""
    return bool(_MAYBE.search(text))


def _atom_text(name: str) -> str:
    """An atom as Prolog writes it (quoted when needed)."""
    if re.fullmatch(r"[a-z][A-Za-z0-9_]*", name):
        return name
    return "'" + name.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _const_text(t) -> object:
    """A constant's value: an int, a float, or the text substituted for an atom or string."""
    if isinstance(t, RNum):
        return t.value
    if isinstance(t, RAtom):
        return _atom_text(t.name)
    if isinstance(t, RStr):
        return '"' + t.text.replace("\\", "\\\\").replace('"', '\\"') + '"'
    raise ProgramError(f"a constant's value must be a number, an atom or a string: {t}")


def _value(s: str):
    """A constant's value given as text (-c name=value on the command line)."""
    try:
        return _const_text(Reader(s).read_term())
    except ReadError as e:
        raise ProgramError(f"bad constant value {s!r}: {e}") from None


def _items(t) -> list:
    out = []
    while isinstance(t, RComp) and t.name in (",", "[|]") and len(t.args) == 2:
        out.append(t.args[0])
        t = t.args[1]
    return out if t == NIL else out + [t]


def _substitute(text: str, consts: dict) -> str:
    """Replace the atoms naming constants (unquoted names, not functors)."""
    if not consts:
        return text
    toks = tokenize(text)
    out, j = [], 0
    for k, t in enumerate(toks):
        if t.kind == "name" and t.text in consts:
            nxt = toks[k + 1]
            if nxt.kind == "punct" and nxt.text == "(" and not nxt.layout:
                continue   # (a functor of that name)
            out.append(text[j:t.start])
            out.append(str(consts[t.text]))
            j = t.end
    out.append(text[j:])
    return "".join(out)


def _include_path(base: str | None, name: str) -> str:
    path = os.path.join(base or ".", name)
    if not os.path.exists(path) and not os.path.splitext(name)[1]:
        for ext in (".lp", ".pl"):
            if os.path.exists(path + ext):
                return path + ext
    return path


def read(text: str, base: str | None = None, src: Source | None = None, consts: dict | None = None,
         _seen: set | None = None) -> Source:
    """Apply and remove the directives of a program text (base: directory for includes). The
    result's text is appended to src.text when src is given (several files, one program);
    consts given here override the file's; _seen: files already included (each once).
    Removed directives leave their newlines, so line numbers stay those of the file."""
    src = src or Source("")
    seen = _seen if _seen is not None else set()
    fixed = dict(consts or {})         # command-line constants win over the file's
    file_consts: dict = {}
    pieces, j = [], 0
    if maybe_directives(text):
        try:
            toks = tokenize(text)
        except ReadError as e:
            raise ProgramError(str(e)) from None
        k, start = 0, True
        while k < len(toks):
            t = toks[k]
            if t.kind == "eof":
                break
            if start and t.kind == "name" and t.text in ("#", ":-") and toks[k + 1].kind == "name" \
                    and toks[k + 1].text in _NAMES and (t.text == ":-" or toks[k + 1].text != "ensure_loaded"):
                e = k + 1
                while toks[e].kind not in ("end", "eof"):
                    e += 1
                if toks[e].kind == "eof":
                    raise ProgramError(f"line {t.line}: unterminated directive")
                name = toks[k + 1].text
                try:
                    if t.text == "#":   # #name argument.
                        arg_text = text[toks[k + 1].end:toks[e].start].strip()
                        arg = Reader(arg_text).read_term() if arg_text else None
                    else:               # :- name(argument).  or  :- name.
                        d = Reader(text[toks[k + 1].start:toks[e].start]).read_term()
                        if isinstance(d, RComp) and len(d.args) == 1:
                            arg = d.args[0]
                        elif isinstance(d, RComp) and name == "show":
                            arg = RComp(",", d.args) if len(d.args) > 1 else d.args[0]
                        elif d == RAtom(name) and name == "show":
                            arg = None
                        else:
                            raise ProgramError(f"line {t.line}: :- {name}(...) takes one argument")
                except ReadError as err:
                    raise ProgramError(f"line {t.line}: {err}") from None
                pieces.append(text[j:t.start])
                pieces.append("\n" * text.count("\n", t.start, toks[e].end))
                j = toks[e].end
                _directive(name, arg, t.line, base, src, seen, file_consts, fixed, pieces)
                k, start = e + 1, True
                continue
            start = t.kind == "end"
            k += 1
    pieces.append(text[j:])
    allc = {**file_consts, **fixed}
    src.consts.update(allc)
    src.text = (src.text + "\n" if src.text else "") + _substitute("".join(pieces), allc)
    return src


def _directive(name, arg, line, base, src, seen, file_consts, fixed, pieces):
    where = f"line {line}: "
    if name in ("include", "ensure_loaded"):
        if not isinstance(arg, (RAtom, RStr)):
            raise ProgramError(where + f"{name} needs a file name: {arg}")
        path = _include_path(base, arg.name if isinstance(arg, RAtom) else arg.text)
        real = os.path.realpath(path)
        if real in seen:
            return
        seen.add(real)
        with open(path) as f:
            sub = read(f.read(), os.path.dirname(path), Source(""), {**file_consts, **fixed}, seen)
        pieces.append(sub.text)
        src.files.append(path)
        src.files += sub.files
        for attr in ("domain", "fd_size", "fd_limit"):
            if getattr(sub, attr) is not None and getattr(src, attr) is None:
                setattr(src, attr, getattr(sub, attr))
        if sub.show is not None:
            src.show = (src.show or set()) | sub.show
        src.python += [x for x in sub.python if x not in src.python]
    elif name == "use_python":
        if not isinstance(arg, (RAtom, RStr)):
            raise ProgramError(where + f"use_python needs a file name: {arg}")
        path = os.path.join(base or ".", arg.name if isinstance(arg, RAtom) else arg.text)
        from .external import ExternalError, load_python
        try:
            load_python(path)
        except ExternalError as err:
            raise ProgramError(where + str(err)) from None
        if path not in src.python:
            src.python.append(path)
    elif name == "const":
        if not (isinstance(arg, RComp) and arg.name == "=" and len(arg.args) == 2 and isinstance(arg.args[0], RAtom)):
            raise ProgramError(where + f"const: name = value expected: {arg}")
        file_consts[arg.args[0].name] = _const_text(arg.args[1])
    elif name == "show":
        src.show = src.show or set()
        for pi in ([] if arg is None else _items(arg)):
            if not (isinstance(pi, RComp) and pi.name == "/" and len(pi.args) == 2 and isinstance(pi.args[0], RAtom)
                    and isinstance(pi.args[1], RNum) and isinstance(pi.args[1].value, int)):
                raise ProgramError(where + f"show: pred/arity expected: {pi}")
            src.show.add((pi.args[0].name, pi.args[1].value))
    else:   # domain
        if isinstance(arg, RAtom) and arg.name in ("dbm", "oct"):
            src.domain = arg.name
        elif isinstance(arg, RComp) and arg.name == "fd" and len(arg.args) in (1, 2) and \
                all(isinstance(a, RNum) and isinstance(a.value, int) for a in arg.args):
            src.domain = "fd"
            src.fd_size = arg.args[0].value
            if len(arg.args) == 2:
                src.fd_limit = arg.args[1].value
        else:
            raise ProgramError(where + f"domain: dbm, oct, fd(Size) or fd(Size, Limit) expected: {arg}")


def read_files(paths: list[str], consts: dict | None = None) -> Source:
    """Several files (or '-' for standard input) as one program."""
    src = Source("")
    seen: set = set()
    for p in paths:
        if p == "-":
            read(sys.stdin.read(), os.getcwd(), src, consts, seen)
        else:
            seen.add(os.path.realpath(p))
            with open(p) as f:
                read(f.read(), os.path.dirname(os.path.abspath(p)), src, consts, seen)
            src.files.append(p)
    return src
