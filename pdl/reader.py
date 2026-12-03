r"""Reading Prolog text: tokens and terms as ISO and SWI-Prolog read them, with an operator
table that op/3 changes. pdl/parser.py turns the terms read into rules.

Tokens
    layout      spaces, % comments to the end of the line, /* block comments */
    names       letters, digits and _ starting with a lowercase letter; 'quoted atoms' (with
                escapes \n \t \\ \' \xHH\ \NNN\ ..., and '' for a quote); runs of the symbol
                characters + - * / \ ^ < > = ~ : . ? @ # & $; the solo names ! ; [] {}
    variables   an uppercase letter or _, then letters, digits and _
    numbers     12, 1_000_000, 0x1F, 0o17, 0b101, 0'c (a character code), 1.5, 1.5e3, 1e3
    strings     "text" (read as the double_quotes flag says) and `text` (a list of codes)
    punctuation ( ) [ ] { } , |
    end         a . followed by layout, % or the end of the text

Terms (the operator-precedence grammar of ISO 13211-1, with SWI-Prolog's operator table):
    RVar, RNum, RStr, RAtom, RComp (also '[|]'(H, T) for lists, NIL for [], '{}'(T) for {T}).
A - directly followed by a number is a negative number. Arguments are read at priority 999.
pdl extension: inside an argument list, ';' separates the ground arguments from the
constrained ones (p(k ; X), p(; X)); RComp.split records where.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


class ReadError(Exception):
    """A syntax error, with its line."""


# ----------------------------------------------------------------------------- terms
@dataclass(frozen=True)
class RVar:
    name: str


@dataclass(frozen=True)
class RNum:
    value: int | float


@dataclass(frozen=True)
class RStr:
    """A double-quoted string (double_quotes = string)."""
    text: str


@dataclass(frozen=True)
class RAtom:
    name: str


@dataclass(frozen=True)
class RComp:
    name: str
    args: tuple
    split: int | None = None   # pdl: the constrained arguments start here (p(k ; X))
    op: bool = field(default=False, compare=False)   # written with an operator (a div b)


NIL = RComp("[]", ())   # the empty list ([] is not the atom '[]', as in SWI-Prolog 7)
CURLY = RAtom("{}")


def rlist(items, tail=NIL):
    for x in reversed(items):
        tail = RComp("[|]", (x, tail))
    return tail


# ----------------------------------------------------------------------------- operators
# SWI-Prolog's operators (those of ISO and the usual extensions), clpfd's, and pdl's own:
# != and <= (spellings of \= and =<), in / notin / subset (sets), \ as set difference, not.
DEFAULT_OPS = [
    (1200, "xfx", ":-"), (1200, "xfx", "-->"), (1200, "fx", ":-"), (1200, "fx", "?-"),
    (1150, "fx", "dynamic"), (1150, "fx", "discontiguous"), (1150, "fx", "initialization"),
    (1150, "fx", "multifile"), (1150, "fx", "table"), (1150, "fx", "public"), (1150, "fx", "external"),
    (1150, "fx", "meta_predicate"), (1150, "fx", "module_transparent"), (1150, "fx", "thread_local"),
    (1105, "xfy", "|"), (1100, "xfy", ";"), (1050, "xfy", "->"), (1050, "xfy", "*->"),
    (1000, "xfy", ","), (990, "xfx", ":="), (900, "fy", "\\+"), (900, "fy", "not"),
    (760, "yfx", "#<==>"), (750, "xfy", "#==>"), (750, "yfx", "#<=="), (740, "yfx", "#\\/"),
    (730, "yfx", "#\\"), (720, "yfx", "#/\\"), (710, "fy", "#\\"),
] + [(700, "xfx", op) for op in (
    "=", "\\=", "==", "\\==", "@<", "@>", "@=<", "@>=", "=..", "is", "=:=", "=\\=", "<", ">", "=<",
    ">=", ">:<", ":<", "as", "#=", "#\\=", "#<", "#>", "#=<", "#>=", "in", "ins",
    "!=", "<=", "notin", "subset")] + [
    (600, "xfy", ":"), (500, "yfx", "+"), (500, "yfx", "-"), (500, "yfx", "/\\"),
    (500, "yfx", "\\/"), (500, "yfx", "xor"), (500, "yfx", "\\"), (450, "xfx", ".."),
    (400, "yfx", "*"), (400, "yfx", "/"), (400, "yfx", "//"), (400, "yfx", "rem"),
    (400, "yfx", "mod"), (400, "yfx", "div"), (400, "yfx", "<<"), (400, "yfx", ">>"),
    (400, "yfx", "divmod"), (400, "yfx", "rdiv"),
    (200, "xfx", "**"), (200, "xfy", "^"), (200, "fy", "-"), (200, "fy", "+"), (200, "fy", "\\"),
]

_PREFIX, _INFIX, _POSTFIX = ("fx", "fy"), ("xfx", "xfy", "yfx"), ("xf", "yf")


class Ops:
    """An operator table: name -> (priority, type), per kind."""

    def __init__(self):
        self.prefix: dict = {}
        self.infix: dict = {}
        self.postfix: dict = {}
        for p, t, n in DEFAULT_OPS:
            (self.prefix if t in _PREFIX else self.infix if t in _INFIX else self.postfix)[n] = (p, t)

    def add(self, priority: int, kind: str, name: str):
        """op/3: priority 0 removes the operator."""
        if kind not in _PREFIX + _INFIX + _POSTFIX:
            raise ReadError(f"op/3: unknown operator type {kind}")
        if not 0 <= priority <= 1200:
            raise ReadError(f"op/3: priority must be 0..1200: {priority}")
        if name == ",":
            raise ReadError("op/3: ',' cannot be changed")
        table = self.prefix if kind in _PREFIX else self.infix if kind in _INFIX else self.postfix
        if priority == 0:
            table.pop(name, None)
        else:
            table[name] = (priority, kind)


# ----------------------------------------------------------------------------- tokens
SYMBOL_CHARS = "+-*/\\^<>=~:.?@#&$"
_ESC = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "0": "\0",
        "\\": "\\", "'": "'", '"': '"', "`": "`", "e": "\x1b", "s": " ", "z": ""}
_NUM = re.compile(r"(\d+(?:_\d+)*)(\.\d+(?:_\d+)*)?([eE][+-]?\d+)?")
_RADIX = re.compile(r"0(?:x([0-9a-fA-F]+)|o([0-7]+)|b([01]+))")


@dataclass
class Tok:
    kind: str        # name qname var int float str bq punct end eof
    text: object     # the name, number, string, ...
    line: int
    layout: bool     # layout (or a comment) right before the token
    start: int       # offsets in the text
    end: int


def _escape(text: str, i: int, quote: str, line: int):
    """The character of the escape sequence at text[i] (after the backslash): (char, next i)."""
    c = text[i] if i < len(text) else ""
    if c in _ESC:
        return _ESC[c], i + 1
    if c == "\n":                  # a continued line
        return "", i + 1
    if c == "x":
        m = re.compile(r"([0-9a-fA-F]+)\\?").match(text, i + 1)
        if m:
            return chr(int(m.group(1), 16)), m.end()
    if c.isdigit():
        m = re.compile(r"([0-7]+)\\?").match(text, i)
        if m:
            return chr(int(m.group(1), 8)), m.end()
    raise ReadError(f"line {line}: unknown escape \\{c} in a quoted text")


def _quoted(text: str, i: int, quote: str, line: int):
    """The text of a quoted item starting at text[i] (the opening quote): (text, next i, line)."""
    out, j = [], i + 1
    while True:
        if j >= len(text):
            raise ReadError(f"line {line}: unterminated quoted text")
        c = text[j]
        if c == quote:
            if text[j + 1:j + 2] == quote:   # '' inside '...'
                out.append(quote)
                j += 2
                continue
            return "".join(out), j + 1, line
        if c == "\\":
            ch, j = _escape(text, j + 1, quote, line)
            out.append(ch)
            continue
        if c == "\n":
            line += 1
        out.append(c)
        j += 1


# the common tokens, in one match: layout, names, variables, plain numbers, punctuation
_FAST = re.compile(r"""
    (?P<ws>(?:[ \t\r\f\v\n]|%[^\n]*)+)
  | (?P<name>[a-z][A-Za-z0-9_]*)(?![^\W\d_])
  | (?P<var>[A-Z_][A-Za-z0-9_]*)(?![^\W\d_])
  | (?P<num>[1-9][0-9]*|0(?![0-9'xob_.eE]))(?![0-9_.eE])
  | (?P<punct>[()\[\]{},]|\|(?!\|))
""", re.VERBOSE)


def tokenize(text: str) -> list[Tok]:
    """The tokens of a text, ending with an eof token."""
    out: list[Tok] = []
    i, n, line, layout = 0, len(text), 1, True
    fast = _FAST.match
    while True:
        m = fast(text, i) if i < n else None
        if m:
            kind, val = m.lastgroup, m.group()
            if kind == "ws":
                line += val.count("\n")
                layout = True
            else:
                if kind == "num":
                    out.append(Tok("int", int(val), line, layout, i, m.end()))
                else:
                    out.append(Tok(kind, val, line, layout, i, m.end()))
                layout = False
            i = m.end()
            continue
        # layout and comments
        while i < n:
            c = text[i]
            if c in " \t\r\f\v":
                i += 1
            elif c == "\n":
                line += 1
                i += 1
            elif c == "%":
                j = text.find("\n", i)
                i = n if j < 0 else j
            elif c == "/" and text[i + 1:i + 2] == "*":
                j = text.find("*/", i + 2)
                if j < 0:
                    raise ReadError(f"line {line}: unterminated /* comment")
                line += text.count("\n", i, j)
                i = j + 2
            else:
                break
            layout = True
        if i >= n:
            out.append(Tok("eof", "", line, layout, n, n))
            return out
        c, start, tline = text[i], i, line
        if c == "." and (i + 1 >= n or text[i + 1] in " \t\r\n\f\v%"):
            out.append(Tok("end", ".", line, layout, i, i + 1))
            i += 1
        elif c.isdigit():
            if c == "0" and text[i + 1:i + 2] == "'":          # 0'c: a character code
                j = i + 2
                if text[j:j + 2] == "''":
                    val, i = 39, j + 2
                elif text[j:j + 1] == "\\":
                    ch, i = _escape(text, j + 1, "'", line)
                    if len(ch) != 1:
                        raise ReadError(f"line {line}: bad character code literal")
                    val = ord(ch)
                elif j < n:
                    val, i = ord(text[j]), j + 1
                else:
                    raise ReadError(f"line {line}: bad character code literal")
                out.append(Tok("int", val, line, layout, start, i))
            else:
                m = _RADIX.match(text, i)
                if m:
                    base = 16 if m.group(1) else 8 if m.group(2) else 2
                    out.append(Tok("int", int(m.group(m.lastindex), base), line, layout, start, m.end()))
                    i = m.end()
                else:
                    m = _NUM.match(text, i)
                    whole, frac, exp = m.groups()
                    if frac or exp:
                        val = float(whole.replace("_", "") + (frac or "").replace("_", "") + (exp or ""))
                        out.append(Tok("float", val, line, layout, start, m.end()))
                    else:
                        out.append(Tok("int", int(whole.replace("_", "")), line, layout, start, m.end()))
                    i = m.end()
        elif c == "_" or c.isupper():
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            out.append(Tok("var", text[i:j], line, layout, i, j))
            i = j
        elif c.isalpha():
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            out.append(Tok("name", text[i:j], line, layout, i, j))
            i = j
        elif c == "'":
            s, i, line = _quoted(text, i, "'", line)
            out.append(Tok("qname", s, tline, layout, start, i))
        elif c == '"':
            s, i, line = _quoted(text, i, '"', line)
            out.append(Tok("str", s, tline, layout, start, i))
        elif c == "`":
            s, i, line = _quoted(text, i, "`", line)
            out.append(Tok("bq", s, tline, layout, start, i))
        elif c in "()[]{},|":
            if c == "|" and text[i + 1:i + 2] == "|":
                out.append(Tok("name", "||", line, layout, i, i + 2))
                i += 2
            else:
                out.append(Tok("punct", c, line, layout, i, i + 1))
                i += 1
        elif c == "!":
            if text[i + 1:i + 2] == "=" and text[i + 2:i + 3] != "=":   # pdl: != (\=)
                out.append(Tok("name", "!=", line, layout, i, i + 2))
                i += 2
            else:
                out.append(Tok("name", "!", line, layout, i, i + 1))
                i += 1
        elif c == ";":
            out.append(Tok("name", ";", line, layout, i, i + 1))
            i += 1
        elif c in SYMBOL_CHARS:
            j = i + 1
            while j < n and text[j] in SYMBOL_CHARS:
                if text[j] == "." and (j + 1 >= n or text[j + 1] in " \t\r\n\f\v%") and \
                        text[i:j + 1] != "=..":
                    break           # (an end: 'X = a+.' is a+ then the end; but T =.. L)
                j += 1
            out.append(Tok("name", text[i:j], line, layout, i, j))
            i = j
        else:
            raise ReadError(f"line {line}: unexpected character {c!r}")
        layout = False


# ----------------------------------------------------------------------------- terms
_STOP = {")", "]", "}", ",", "|"}


class Reader:
    """Clauses of a text, one at a time (read_clause), with a changeable operator table and
    double_quotes flag: op/3 and set_prolog_flag/2 directives take effect for the clauses
    after them."""

    def __init__(self, text: str, ops: Ops | None = None, double_quotes: str = "atom",
                 spans: bool = False):
        self.toks = tokenize(text)
        self.i = 0
        # spans: where each term read lies in the text, (start, end) by id(term), and where the
        # operator of each operator term lies (for tools that edit the text: pdl/migrate.py)
        self.spans: dict | None = {} if spans else None
        self.opspans: dict | None = {} if spans else None
        self.ops = ops or Ops()
        self.double_quotes = double_quotes   # atom | codes | chars | string

    # -- tokens
    def peek(self, k: int = 0) -> Tok:
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def next(self) -> Tok:
        t = self.toks[self.i]
        if t.kind != "eof":
            self.i += 1
        return t

    def error(self, msg: str, tok: Tok | None = None):
        tok = tok or self.peek()
        raise ReadError(f"line {tok.line}: {msg}")

    def expect(self, punct: str):
        t = self.next()
        if t.kind != "punct" or t.text != punct:
            self.error(f"expected {punct!r}, got {self._show(t)}", t)

    @staticmethod
    def _show(t: Tok) -> str:
        return {"eof": "the end of the text", "end": "the end of the clause"}.get(t.kind, repr(t.text))

    # -- clauses
    def read_clause(self):
        """(term, line) of the next clause, or None at the end of the text."""
        t = self.peek()
        if t.kind == "eof":
            return None
        term, _ = self.parse(1200)
        e = self.next()
        if e.kind != "end":
            if e.kind == "name" and e.text == "!" or (term == RAtom("!")):
                self.error("'!' (cut) is not supported; for negation write \\+ Goal", e)
            self.error(f"operator expected, got {self._show(e)}", e)
        return term, t.line

    def read_term(self):
        """The one term of a text (a goal or a directive's argument), without the end."""
        term, _ = self.parse(1200)
        if self.peek().kind == "end":
            self.next()
        if self.peek().kind != "eof":
            self.error(f"operator expected, got {self._show(self.peek())}")
        return term

    # -- the operator-precedence parser
    def _is_term_start(self, t: Tok) -> bool:
        if t.kind in ("eof", "end"):
            return False
        if t.kind == "punct":
            return t.text in "([{"
        return True

    def parse(self, maxp: int, arg: bool = False):
        """A term of priority at most maxp: (term, its priority). arg: inside an argument or
        list element, where ',' and '|' end the term."""
        start = self.peek().start
        left, lp = self.primary(maxp, arg)
        spans = self.spans
        if spans is not None:
            spans[id(left)] = (start, self.toks[self.i - 1].end)
        while True:
            t = self.peek()
            if t.kind == "punct" and t.text == "," and not arg:
                name = ","
            elif t.kind == "punct" and t.text == "|" and not arg:
                name = "|"
            elif t.kind in ("name", "qname"):
                name = t.text
            else:
                break
            done = True
            if name in self.ops.infix:
                p, kind = self.ops.infix[name]
                la = p - 1 if kind in ("xfx", "xfy") else p
                ra = p - 1 if kind in ("xfx", "yfx") else p
                if p <= maxp and lp <= la:
                    self.next()
                    right, _ = self.parse(ra, arg)
                    if name == "|":           # (a | b) in a body is (a ; b)
                        name = ";"
                    left, lp, done = RComp(name, (left, right), op=True), p, False
                    if spans is not None:
                        spans[id(left)] = (start, self.toks[self.i - 1].end)
                        self.opspans[id(left)] = (t.start, t.end)
            if done and name in self.ops.postfix:
                p, kind = self.ops.postfix[name]
                la = p - 1 if kind == "xf" else p
                if p <= maxp and lp <= la:
                    self.next()
                    left, lp, done = RComp(name, (left,), op=True), p, False
            if done:
                break
        if left == RAtom("!") and self._is_term_start(self.peek()) and not (
                self.peek().kind == "punct" and self.peek().text in _STOP):
            self.error("'!' (cut) is not supported; for negation write \\+ Goal")
        return left, lp

    def primary(self, maxp: int, arg: bool):
        t = self.next()
        k = t.kind
        if k in ("int", "float"):
            return RNum(t.text), 0
        if k == "var":
            return RVar(t.text), 0
        if k == "str":
            return self._string(t.text), 0
        if k == "bq":
            return rlist([RNum(ord(c)) for c in t.text]), 0
        if k == "punct":
            if t.text == "(":
                term, _ = self.parse(1200)
                self.expect(")")
                return term, 0
            if t.text == "[":
                if self.peek().kind == "punct" and self.peek().text == "]":
                    self.next()
                    return NIL, 0
                items = [self.parse(999, True)[0]]
                while self.peek().kind == "punct" and self.peek().text == ",":
                    self.next()
                    items.append(self.parse(999, True)[0])
                tail = NIL
                if self.peek().kind == "punct" and self.peek().text == "|":
                    self.next()
                    tail = self.parse(999, True)[0]
                self.expect("]")
                return rlist(items, tail), 0
            if t.text == "{":
                if self.peek().kind == "punct" and self.peek().text == "}":
                    self.next()
                    return self._after_name("{}", t, maxp)
                term, _ = self.parse(1200)
                self.expect("}")
                return RComp("{}", (term,)), 0
            self.error(f"unexpected {t.text!r}", t)
        if k in ("name", "qname"):
            return self._after_name(t.text, t, maxp, quoted=k == "qname")
        self.error({"end": "the clause ended too early", "eof": "the text ended too early"}.get(t.kind)
                   or f"unexpected {self._show(t)}", t)

    def _string(self, s: str):
        dq = self.double_quotes
        if dq == "codes":
            return rlist([RNum(ord(c)) for c in s])
        if dq == "chars":
            return rlist([RAtom(c) for c in s])
        if dq == "string":
            return RStr(s)
        return RAtom(s)

    def _after_name(self, name: str, t: Tok, maxp: int, quoted: bool = False):
        """A name read: a compound term name(...), a negative number, a prefix operator
        applied to its operand, or an atom."""
        nxt = self.peek()
        if nxt.kind == "punct" and nxt.text == "(" and not nxt.layout:
            self.next()
            args, split = [], None
            if self.peek().kind == "name" and self.peek().text == ";":   # pdl: p(; X)
                self.next()
                split = 0
            while True:
                args.append(self.parse(999, True)[0])
                nxt = self.peek()
                if nxt.kind == "punct" and nxt.text == ",":
                    self.next()
                    continue
                if nxt.kind == "name" and nxt.text == ";":        # pdl: p(k ; X)
                    if split is not None:
                        self.error(f"more than one ';' in {name}(...)", nxt)
                    self.next()
                    split = len(args)
                    continue
                break
            self.expect(")")
            return RComp(name, tuple(args), split), 0
        if not quoted and name in ("-", "+") and nxt.kind in ("int", "float") and not nxt.layout:
            self.next()
            return RNum(-nxt.text if name == "-" else nxt.text), 0
        if not quoted and name in self.ops.prefix:
            p, kind = self.ops.prefix[name]
            # an atom when nothing can follow as its operand
            operand = self._is_term_start(nxt) and not (nxt.kind == "punct" and nxt.text in _STOP)
            if operand and nxt.kind == "name" and nxt.text in self.ops.infix \
                    and nxt.text not in self.ops.prefix and not (
                        self.peek(1).kind == "punct" and self.peek(1).text == "(" and not self.peek(1).layout):
                operand = False   # (- = x: the atom -, then the infix =)
            if operand and p <= maxp:
                arg, _ = self.parse(p if kind == "fy" else p - 1)
                return RComp(name, (arg,), op=True), p
        return RAtom(name), 0


def read_terms(text: str):
    """Every clause of a text: [(term, line), ...] (with the default operator table)."""
    r = Reader(text)
    out = []
    while (c := r.read_clause()) is not None:
        out.append(c)
    return out
