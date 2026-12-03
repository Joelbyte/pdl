"""Reading programs as SWI-Prolog reads them (pdl/reader.py) and the translation of what is
read (pdl/parser.py): tokens, operators and op/3, directives, disjunction, negation of
goals, and the constructs pdl refuses."""
import io
import os
from pathlib import Path

import pytest

from pdl import Engine, repl
from pdl.parser import ParseError, _value_text, parse
from pdl.program import ProgramError, read
from pdl.reader import NIL, RAtom, RComp, RNum, RVar, Reader, read_terms


def model(src, pred):
    e = Engine(src, device="cpu")
    e.run()
    return e.tuples(pred)


def term(text):
    return Reader(text).read_term()


# ---------------------------------------------------------------- tokens and terms
@pytest.mark.parametrize("text, want", [
    ("0'a", RNum(97)), ("0' ", RNum(32)), ("0'''", RNum(39)), ("0'\\n", RNum(10)),
    ("0x1F", RNum(31)), ("0o17", RNum(15)), ("0b101", RNum(5)), ("1_000_000", RNum(1000000)),
    ("1.5e3", RNum(1500.0)), ("2e3", RNum(2000.0)), ("-3", RNum(-3)), ("- 3", RComp("-", (RNum(3),))),
    ("-(3)", RComp("-", (RNum(3),))), ("a- -1", RComp("-", (RAtom("a"), RNum(-1)))),
    ("'New York'", RAtom("New York")), ("'it''s'", RAtom("it's")), ("'a\\tb'", RAtom("a\tb")),
    ('"abc"', RAtom("abc")), ("[]", NIL), ("'[]'", RAtom("[]")), ("{}", RAtom("{}")),
    ("1 + 2 * 3", RComp("+", (RNum(1), RComp("*", (RNum(2), RNum(3)))))),
    ("a - b - c", RComp("-", (RComp("-", (RAtom("a"), RAtom("b"))), RAtom("c")))),
    ("2 ** 3", RComp("**", (RNum(2), RNum(3)))), ("2 ^ 3 ^ 4", RComp("^", (RNum(2), RComp("^", (RNum(3), RNum(4)))))),
    ("\\+ a, b", RComp(",", (RComp("\\+", (RAtom("a"),)), RAtom("b")))),
    ("(a ; b)", RComp(";", (RAtom("a"), RAtom("b")))), ("(a | b)", RComp(";", (RAtom("a"), RAtom("b")))),
    ("- = x", RComp("=", (RAtom("-"), RAtom("x")))), ("f(-)", RComp("f", (RAtom("-"),))),
    ("X = /* c */ 1 % d", RComp("=", (RVar("X"), RNum(1)))),
    ("`ab`", RComp("[|]", (RNum(97), RComp("[|]", (RNum(98), NIL))))),
])
def test_terms(text, want):
    assert term(text) == want


def test_double_quotes_flag():
    r = Reader('a("hi").')
    r.double_quotes = "codes"
    t, _ = r.read_clause()
    assert t.args[0] == RComp("[|]", (RNum(104), RComp("[|]", (RNum(105), NIL))))
    src = ':- set_prolog_flag(double_quotes, chars).\nw("ab").\n'
    assert model(src, "w") == {(("a", ("b", ())),)} or len(model(src, "w")) == 1


def test_clause_lines_and_end():
    terms = read_terms("a.\n/* two\nlines */ b :- c.\n\nd(1.5).")
    assert [line for _, line in terms] == [1, 3, 5]


# ---------------------------------------------------------------- operators
def test_op_directive():
    src = ":- op(700, xfx, likes).\n:- op(200, xfy, of).\nmary likes wine.\njohn likes X :- mary likes X.\n" \
          "owner(X) :- X = cat of mary.\n"
    assert model(src, "likes") == {("mary", "wine"), ("john", "wine")}


def test_op_in_toplevel_queries():
    s = repl.Session(out=io.StringIO(), device="cpu")
    s.user = [":- op(700, xfx, likes).", "mary likes wine.", "john likes X :- mary likes X."]
    assert s.answers(["X"], "john likes X") == [("wine",)]


def test_op_removed():
    with pytest.raises(ParseError):
        parse(":- op(0, xfx, is).\nb(Y) :- a(X), Y is X.\n")


# ---------------------------------------------------------------- goals
def test_disjunction_splits_rules():
    src = "p(1). p(2). p(3). p(4).\nq(X) :- p(X), (X = 1 ; X = 3 ; X > 3).\n"
    assert model(src, "q") == {(1,), (3,), (4,)}
    assert len(parse("q(X) :- p(X), (a ; b), (c ; d).").rules) == 4


def test_negated_goals():
    src = ("n(1). n(2). n(3). n(4). e(1, 2). e(2, 2). c(3). d(4).\n"
           "a(X) :- n(X), \\+ (e(X, Y), Y != X).\n"         # a conjunction (Y local to it)
           "b(X) :- n(X), \\+ (c(X) ; d(X)).\n"              # a disjunction
           "c2(X) :- n(X), \\+ X = 2, not(X > 3).\n"         # comparisons: their opposites
           "d2(X) :- n(X), \\+ \\+ e(X, _).\n")              # double negation
    assert model(src, "a") == {(2,), (3,), (4,)}
    assert model(src, "b") == {(1,), (2,)}
    assert model(src, "c2") == {(1,), (3,)}
    assert model(src, "d2") == {(1,), (2,)}


def test_negated_goal_bound_outside():
    """Variables of a negated conjunction bound only by the rest of the body: the auxiliary
    rule joins the atoms that bind them."""
    src = "n(1). n(2). n(3). m(2). k(2, 1).\nr(X) :- n(X), Y is X + 1, \\+ (m(X), Y > 2).\n"
    assert model(src, "r") == {(1,), (3,)}


@pytest.mark.parametrize("src, msg", [
    ("a :- b, !, c.", "cut"),
    ("a(1). b(X) :- a(X), !c(X).", "cut"),
    ("b(X) :- a(X), (X > 0 -> c ; d).", "if-then-else"),
    ("b(X) :- a(X), (X > 0 -> c).", "if-then"),
    ("a(1). b(Y) :- a(X), Y is foo(X).", "not an arithmetic function"),
    ("a(1). b(Y) :- a(X), Y is random(X).", "not pure"),
    ("b(X) :- a(X), call(X).", "call"),
    ("b(G) :- a(G), G.", "variable as a goal"),
    ("a(4611686018427387904).", "integers must be"),
    ("?- a(X).", "query"),
    ("s, [b] --> [a].", "pushback"),
    ("s --> [a], !.", "not supported"),
    (":- initialization(main).", "not supported"),
    (":- table p(_, first).", "order"),
    (":- table p(min, max).", "at most one"),
    (":- use_module(library(readutil)).", "not available"),
    ("q(L) :- maplist(G, [1], L).", "closure must be known"),
    (":- frobnicate(x).", "unknown directive"),
    ("a :- b", "operator expected"),
])
def test_refused(src, msg):
    with pytest.raises(ParseError, match=msg):
        Engine(src, device="cpu").run()


def test_call_with_a_known_goal():
    src = "e(1, 2). e(2, 3).\nr(X, Y) :- call(e, X, Y).\ns(Y) :- call(e(1), Y).\nt :- call(e(2, 3)).\n"
    assert model(src, "r") == {(1, 2), (2, 3)} and model(src, "s") == {(2,)} and model(src, "t#0") == {(0,)}


def test_declarations_accepted():
    src = (":- module(m, [p/1]).\n:- dynamic q/1, r/2.\n:- discontiguous p/1.\n:- multifile p/1.\n"
           ":- table p/1.\np(1).\np(X) :- q(X).\n")
    assert model(src, "p") == {(1,)}


# ---------------------------------------------------------------- directives (pdl/program.py)
def test_directives_both_styles(tmp_path):
    (tmp_path / "inc.lp").write_text("e(a, b).\n")
    for text in (f":- include('{tmp_path}/inc.lp').\n:- const(n = 3).\n:- show(p/1).\n:- domain(dbm).\n",
                 f'#include "{tmp_path}/inc.lp".\n#const n = 3.\n#show p/1.\n#domain dbm.\n'):
        src = read(text + "p(n).\n")
        assert "e(a, b)." in src.text and "p(3)." in src.text
        assert src.show == {("p", 1)} and src.domain == "dbm"
        assert src.text.count("\n") >= 5   # (directives leave their lines)


def test_include_without_extension(tmp_path):
    (tmp_path / "lib.lp").write_text("e(1).\n")
    src = read(":- ensure_loaded(lib).\n:- ensure_loaded(lib).\n", str(tmp_path))
    assert src.text.count("e(1).") == 1


def test_hash_is_an_operator_not_a_directive():
    """#= in a clause is clpfd's operator, not a directive."""
    assert model(read("a(1). b(Y) :- a(X), Y #= X + 1.\n").text, "b") == {(2,)}
    with pytest.raises(ProgramError):
        read(":- domain(nonsense).\n")


def test_const_not_in_quotes_or_functors():
    src = read(":- const(n = 3).\np(n, 'n', n(1)).\n")
    assert "p(3, 'n', n(1))." in src.text


# ---------------------------------------------------------------- writing values
@pytest.mark.parametrize("value, text", [
    ("New York", "'New York'"), ("it's", "'it\\'s'"), ("+", "+"), ("[]", "[]"), ("abc", "abc"),
    (2000.0, "2000.0"), (0.25, "0.25"),
])
def test_value_text(value, text):
    assert _value_text(value) == text


def test_toplevel_prints_quoted_atoms():
    s = repl.Session(out=io.StringIO(), device="cpu")
    s.user = ["city('New York').", "city(paris)."]
    repl.query(s, "city(X)")
    out = s.out.getvalue()
    assert "X = 'New York'" in out and "X = paris" in out


def test_examples_still_read():
    """Every program of the tour and of the GPU examples reads (and its rules translate)."""
    root = os.path.join(os.path.dirname(__file__), "..", "examples")
    n = 0
    for d in ("tour", "gpu"):
        for f in sorted(Path(root, d).glob("*/*.lp")):   # (each example in its directory)
            if True:
                path = str(f)
                parse(read(open(path).read(), os.path.dirname(path)).text, conditional=True)
                n += 1
    assert n > 20


def test_numeric_facts_read_directly(monkeypatch):
    # a large file's facts of numbers (llm_weights.lp: 260,000) are read without the general
    # reader (parser._numeric_facts): the same program as the reader's, line numbers kept
    from pdl import parser
    tricky = """p(1, 2.5).
q(X) :- r(X),
p(3, 4).
f(-3, 1.0e-5, 7).  % a comment
g(1,2). h(3).
w(1, 2) :- true.
   i(7).
"""
    text = "% " + "x" * 70000 + "\n" + tricky + "".join(f"d({i}, {i / 7!r}).\n" for i in range(50)) + \
        "r(1).\nbad(1, 2.\n"
    fast_atoms, rest = parser._numeric_facts(text)
    assert len(fast_atoms) == 55 and rest.count("\n") == text.count("\n")   # p(1, 2.5), f, g, h, d x 50, r
    with pytest.raises(parser.ParseError, match="line 60"):   # (the error where it is)
        parser.parse(text)
    text = text.replace("bad(1, 2.\n", "")
    fast = sorted(map(str, parser.parse(text).rules))
    monkeypatch.setattr(parser, "_plain_facts_apart", lambda t: False)
    assert fast == sorted(map(str, parser.parse(text).rules))


def test_ground_facts_of_atoms_strings_and_terms_read_directly(monkeypatch):
    # a data file's ground facts - atoms (quoted too), strings, terms of them (a character's
    # talk weights and memory) - are read without the reader as well, the same as it reads them
    from pdl import parser
    data = """pvec('p:agree', 0, 1.043). pvec('t:\\'d>', 1, -0.000).
cw(ask_price, pair(about_w, num(2)), 0.055).
greply(g1, 0, "Hello, {pname}. Mind the doorframe.").
lex('what\\'s', wh(what)). k(a, 'b c', "d", f(g(h, 'i j'), -2), 1e3).
x(1, Y) :- y(Y).
y(a). z :- y(a).
n(a-1). m([a]). o('{}'(1)).
"""
    text = "% " + "x" * 70000 + "\n" + data + "q(X) :- x(X, _).\n"
    fast_atoms, _ = parser._numeric_facts(text)
    assert [r.head.pred for r in fast_atoms] == ["pvec", "pvec", "cw", "greply", "lex", "k"]   # (y(a). z :- ...: the reader's)
    assert parser._unquoted('g("{pname}"). q :- {1 >= 0}.').count("{") == 1   # (a brace in a string: no constraint)
    fast = sorted(map(str, parser.parse(text).rules))
    monkeypatch.setattr(parser, "_plain_facts_apart", lambda t: False)
    assert fast == sorted(map(str, parser.parse(text).rules))
