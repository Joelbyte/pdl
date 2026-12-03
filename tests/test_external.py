"""External predicates (pdl/external.py): relations computed by Python, declared with their
mode (:- external p(+, -float)), loaded with :- use_python('file.py'); called once per
distinct input (all of them at once with batch=True), remembered, their values crossing as
Python's; a -float argument summed exactly by sum heads (a neural predicate's beliefs)."""
import sys
from pathlib import Path

import pytest

from pdl import external
from pdl.engine import Engine
from pdl.parser import ParseError, String, parse
from pdl.program import ProgramError, read

ROOT = Path(__file__).resolve().parents[1]

PY = '''
from pdl.external import external, Atom, Term
seen = []

@external("double/2")
def double(x):
    seen.append(x)
    yield (2 * x,)

@external("words/2")
def words(s):
    for w in s.split():
        yield (w,)

@external("digit/3", batch=True)
def digit(batch):
    seen.append(("digit", len(batch)))
    return [[(Atom("even"), 0.75), (Atom("odd"), 0.25)] if x % 2 == 0 else [(Atom("even"), 0.5), (Atom("odd"), 0.5)]
            for (x,) in batch]

@external("echo/2")
def echo(t):
    yield (t,)

@external("shape/2")
def shape(t):
    yield (Term("box", (Atom(t.name), t.name, len(t.args), [Atom("a"), "s", 1.5])),)   # (a str: a string)

@external("bad/2")
def bad(x):
    yield (x, x)

@external("live/2", cache=False)
def live(x):
    seen.append(("live", x))
    yield (x,)
'''


@pytest.fixture()
def prog(tmp_path):
    (tmp_path / "ext.py").write_text(PY)

    def make(text, facts=None):
        src = read(":- use_python('ext.py').\n" + text, base=str(tmp_path))
        e = Engine(src.text, device="cpu")
        for p, rows in (facts or {}).items():
            e.set_facts(p, rows)
        e.run()
        mod = next(m for k, m in sys.modules.items() if k.startswith("pdl_external_") and hasattr(m, "seen")
                   and getattr(m, "__file__", "") == str((tmp_path / "ext.py").resolve()))
        return e, mod
    return make


def test_a_function_and_a_relation(prog):
    e, mod = prog(":- external double(+, -), words(+, -).\nn(1). n(2). n(7). n(2).\n"
                  "d(X, Y) :- n(X), double(X, Y).\nw(W) :- words(\"the quick fox\", W).\n"
                  "big(X) :- n(X), double(X, 14).\n")
    assert e.tuples("d") == {(1, 2), (2, 4), (7, 14)}
    assert e.tuples("w") == {(String("the"),), (String("quick"),), (String("fox"),)}
    assert e.tuples("big") == {(7,)}            # (an output given: the solutions that agree)
    assert sorted(x for x in mod.seen if isinstance(x, int)) == [1, 2, 7]   # (once per distinct input)


def test_values_cross_as_python_values(prog):
    e, _ = prog(":- external echo(+, -), shape(+, -term).\n"
                "e(T) :- echo([a, \"b\", f(1, c), 2.5], T).\ns(T) :- shape(f(x, y), T).\nsame(yes) :- echo(a, a). same(no) :- echo(a, b).\n")
    (t,), = e.tuples("e")
    assert str(t) == '[a, "b", f(1, c), 2.5]'   # (atoms stay atoms, strings strings, terms terms)
    (s,), = e.tuples("s")
    assert str(s) == 'box(f, "f", 2, [a, "s", 1.5])'
    assert e.tuples("same") == {("yes",)}


def test_a_neural_predicate_and_sums(prog):
    """digit/3 gives a belief over a domain; sum heads combine beliefs exactly (P is P1 * P2),
    and every distinct input is asked in one batch, once."""
    e, mod = prog(":- external digit(+int, -atom, -float).\n:- dynamic img/1.\n"
                  ":- table parity(_, sum), pair(_, _, sum).\n"
                  "parity(K, P) :- img(X), digit(X, K, P).\n"
                  "pair(A, B, P) :- img(X), img(Y), X < Y, digit(X, A, P1), digit(Y, B, P2), P is P1 * P2.\n",
                  {"img": [(1,), (2,), (4,)]})
    got = {k: round(v, 6) for k, v in e.tuples("parity")}
    assert got == {"even": 2.0, "odd": 1.0}
    pair = {(a, b): round(v, 6) for a, b, v in e.tuples("pair")}
    assert pair[("even", "even")] == round(0.5 * 0.75 + 0.5 * 0.75 + 0.75 * 0.75, 6)
    assert [x for x in mod.seen if isinstance(x, tuple)] == [("digit", 3)]
    e.add_facts("img", [(9,)])
    e.run()
    assert [x for x in mod.seen if isinstance(x, tuple)] == [("digit", 3), ("digit", 1)]   # (only the new input)


def test_negation_and_no_cache(prog):
    e, mod = prog(":- external digit(+, -, -float), live(+, -).\nn(1). n(2).\n"
                  "certain(X) :- n(X), \\+ digit(X, odd, 0.5).\nl(Y) :- n(X), live(X, Y).\n")
    assert e.tuples("certain") == {(2,)}
    e.run()
    e.set_facts("n", [(1,), (2,), (3,)])
    e.run()
    assert sum(1 for x in mod.seen if isinstance(x, tuple) and x[0] == "live") >= 5   # (asked again)


def test_errors(prog, tmp_path):
    with pytest.raises(external.ExternalError, match="no Python implements"):
        prog(":- external nothing(+, -).\nr(Y) :- nothing(1, Y).\n")
    with pytest.raises(external.ExternalError, match="must give 1 value"):
        prog(":- external bad(+, -).\nr(Y) :- bad(1, Y).\n")
    with pytest.raises(ParseError, match="external"):
        parse(":- external p(x, -).\n")
    with pytest.raises(ParseError, match="also has clauses"):
        parse(":- external p(+, -).\np(1, 2).\n")
    with pytest.raises(Exception, match="instantiation"):
        parse(":- external p(+, -).\nr(Y) :- p(X, Y).\n")
    with pytest.raises(ProgramError, match="no file"):
        read(":- use_python('missing.py').\n", base=str(tmp_path))
    with pytest.raises(ParseError, match="use_python"):
        parse(":- use_python('ext.py').\n")
