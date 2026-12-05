"""Built-in predicates (step 4 of the Prolog compatibility plan): SWI-Prolog's pure ones,
computed on the host per distinct input (pdl/builtins.py), and findall/aggregate_all/bagof/
setof over an auxiliary predicate (parser.Collect). The tensor path (cpu, mps) and the
reference agree; the toplevel answers them as SWI-Prolog does (sorted, ground answers)."""
import io

import pytest
import torch

from pdl import Engine, repl
from pdl.builtins import BuiltinError
from pdl.parser import String, parse
from pdl.reference import evaluate

DEVICES = ["cpu"] + (["mps"] if torch.backends.mps.is_available() else [])

PROGRAMS = {
    "numbers": "n(3). n(5).\nr(X, Y) :- n(X), between(1, X, Y).\ns(X, Y) :- n(X), succ(Y, X).\n"
               "p(Z) :- n(X), plus(X, Z, 10).\nt(N) :- between(-3, 2, N).\n",
    "lists": "l([1, 2, 3]). l([a]). l([]). l([b, a, b]).\n"
             "len(L, N) :- l(L), length(L, N).\nm(X) :- l(L), member(X, L).\n"
             "ap(A, B) :- l(L), append(A, B, L).\ncat(C) :- l(A), l(B), append(A, B, C), length(C, 2).\n"
             "rev(R) :- l(L), reverse(L, R).\nnth(I, E) :- l(L), nth1(I, L, E).\nlst(X) :- l(L), last(L, X).\n"
             "srt(S) :- l(L), sort(L, S).\nms(S) :- l(L), msort(L, S).\nsel(X, R) :- l(L), select(X, L, R).\n"
             "set(S) :- l(L), list_to_set(L, S).\nsum(S) :- l(L), sum_list(L, S).\nmx(M) :- l(L), max_list(L, M).\n"
             "nm(L) :- l(L), \\+ memberchk(a, L).\nnum(L) :- numlist(2, 5, L).\n"
             "sub(D) :- l(L), subtract(L, [a, 2], D).\nks(S) :- keysort([b-1, a-2, b-0], S).\n"
             "s4(S) :- l(L), sort(0, @>=, L, S).\npkv(K, V) :- pairs_keys_values([a-1, b-2], K, V).\n",
    "atoms": "w(hello). w(ab). w('').\nal(W, N) :- w(W), atom_length(W, N).\n"
             "ac(X, Y) :- atom_concat(X, Y, abc).\ncc(A) :- w(W), atom_concat(W, '!', A).\n"
             "ch(C) :- w(W), atom_chars(W, C).\nco(A) :- atom_codes(A, [0'o, 0'k]).\n"
             "up(U) :- w(W), upcase_atom(W, U).\nsa(S) :- sub_atom(hello, 1, 3, _, S).\n"
             "an(N) :- atom_number('42', N).\nnc(C) :- number_codes(12, C).\nchc(C) :- char_code(C, 0'z).\n"
             "occ(B) :- sub_atom(abcabc, B, _, _, bc).\n",
    "terms": "t(f(a, b)). t(g(1)). t(c). t([1, 2]).\nfu(T, N, A) :- t(T), functor(T, N, A).\n"
             "ar(T, I, X) :- t(T), arg(I, T, X).\nun(T, L) :- t(T), T =.. L.\nmk(T) :- T =.. [h, 1, x].\n"
             "cmp(O, A, B) :- t(A), t(B), compare(O, A, B).\ncl(T) :- t(T), callable(T).\nil(T) :- t(T), is_list(T).\n"
             "tta(A) :- t(T), term_to_atom(T, A).\nfrom(T) :- term_to_atom(T, 'p(x1, [q])').\n",
    "collect": "e(a, b). e(a, c). e(b, c). e(c, a). e(d, d).\nw(a, 3). w(b, 5). w(c, 5). w(d, -1).\n"
               "node(X) :- e(X, _).\nnode(Y) :- e(_, Y).\nsuccs(X, L) :- node(X), findall(Y, e(X, Y), L).\n"
               "outdeg(X, N) :- node(X), aggregate_all(count, e(X, _), N).\n"
               "total(S) :- aggregate_all(sum(W), w(_, W), S).\nbest(M) :- aggregate_all(max(W), w(_, W), M).\n"
               "low(M) :- aggregate_all(min(W * 2), w(_, W), M).\n"
               "bestw(R) :- aggregate_all(max(W, X), w(X, W), R).\nnone(C) :- aggregate_all(count, e(z, _), C).\n"
               "nones(S) :- aggregate_all(sum(W), w(z, W), S).\nnonel(L) :- findall(X, e(z, X), L).\n"
               "nomax(M) :- aggregate_all(max(W), w(z, W), M).\n"
               "byw(W, L) :- bagof(X, w(X, W), L).\nallw(L) :- setof(W, X^w(X, W), L).\n"
               "pairs(L) :- setof(X-Y, e(X, Y), L).\nbag(L) :- aggregate_all(bag(W), w(_, W), L).\n"
               "set(L) :- aggregate_all(set(W), w(_, W), L).\nleaf(X) :- node(X), findall(Y, e(X, Y), []).\n"
               "alt(L) :- findall(X, (e(X, c) ; w(X, 5)), L).\n"
               "span(Lo, Hi) :- aggregate_all(min(W), w(_, W), Lo), aggregate_all(max(W), w(_, W), Hi).\n",
}


@pytest.mark.parametrize("device", DEVICES)
@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_agrees_with_reference(name, device):
    src = PROGRAMS[name]
    ref = evaluate(parse(src))
    e = Engine(src, device=device)
    e.run()
    for p in ref:
        if "__" not in p and "#" not in p:
            assert e.tuples(p) == {tuple(t) for t in ref[p]}, (name, device, p)


def values(src, pred):
    e = Engine(src, device="cpu")
    e.run()
    return sorted(str(t[0]) if len(t) == 1 else str(t) for t in e.tuples(pred))


def test_values():
    assert values(PROGRAMS["lists"], "ms") == ["[1, 2, 3]", "[]", "[a, b, b]", "[a]"]
    assert values(PROGRAMS["lists"], "srt") == ["[1, 2, 3]", "[]", "[a, b]", "[a]"]
    assert values(PROGRAMS["lists"], "s4") == ["[3, 2, 1]", "[]", "[a]", "[b, b, a]"]
    assert values(PROGRAMS["lists"], "ks") == ["[a-2, b-1, b-0]"]
    assert values(PROGRAMS["lists"], "sum") == ["0", "6"]        # (sums of numbers only)
    assert values(PROGRAMS["atoms"], "ac") == ["('', 'abc')", "('a', 'bc')", "('ab', 'c')", "('abc', '')"]
    assert values(PROGRAMS["atoms"], "occ") == ["1", "4"]
    assert values(PROGRAMS["terms"], "from") == ["p(x1, [q])"]
    assert values(PROGRAMS["collect"], "succs") == ["('a', [b, c])", "('b', [c])", "('c', [a])", "('d', [d])"]
    assert values(PROGRAMS["collect"], "byw") == ["(-1, [d])", "(3, [a])", "(5, [b, c])"]
    assert values(PROGRAMS["collect"], "bag") == ["[-1, 3, 5, 5]"]   # (a bag: sorted, duplicates kept)
    assert values(PROGRAMS["collect"], "bestw") == ["max(5, b)"]
    assert values(PROGRAMS["collect"], "none") == ["0"] and values(PROGRAMS["collect"], "nonel") == ["[]"]
    assert values(PROGRAMS["collect"], "nomax") == []
    assert values(PROGRAMS["collect"], "low") == ["-2"]
    assert values(PROGRAMS["collect"], "span") == ["(-1, 5)"]


def test_collect_variables_are_local():
    """A variable that occurs only inside one aggregate is local to it, so two aggregates in a
    rule may use the same name (as in SWI-Prolog); a result variable is still shared."""
    src = """c(r, l, 1, 5). c(r, l, 3, 2).
    box(R, L, X0, X1) :- c(R, L, _, _), aggregate_all(min(X), c(R, L, X, _), X0),
                         aggregate_all(max(X), c(R, L, X, _), X1).
    both(A, B) :- findall(X, c(_, _, X, _), A), findall(X, c(_, _, _, X), B).
    k(N, M) :- aggregate_all(count, c(_, _, _, _), N), aggregate_all(count, c(_, _, N, _), M)."""
    assert values(src, "box") == ["('r', 'l', 1, 3)"]
    assert values(src, "both") == ["([1, 3], [2, 5])"]   # (bags sorted)
    assert values(src, "k") == ["(2, 0)"]


def test_text_from_parts():
    # atomics_to_string/2 and atomic_list_concat/2,3 (SWI's): text built from atoms, strings and numbers
    src = """n(3). w(quasi_majority).
    t(T) :- n(N), atomics_to_string([N, " clones · ", abc, " ", 2.5], T).
    a(A) :- atomic_list_concat([x, 1, "y"], A).
    j(J) :- atomic_list_concat([a, b, c], ", ", J).
    e(J) :- atomic_list_concat([], ", ", J).
    s(T) :- w(W), atomic_list_concat(Ps, "_", W), atomic_list_concat(Ps, " ", T).
    p(Ps) :- w(W), atomic_list_concat(Ps, "_", W).
    """
    assert values(src, "t") == ['"3 clones · abc 2.5"'] and values(src, "a") == ["x1y"]   # (a string; an atom)
    assert values(src, "j") == ["a, b, c"] and values(src, "e") == [""]
    assert values(src, "s") == ["quasi majority"] and values(src, "p") == ["[quasi, majority]"]


def test_user_definitions_win():
    src = "v(7).\nmember(X, box(X)) :- v(X).\nm(X) :- member(X, box(7)).\nn(X) :- member(X, [1, 2]).\n"
    assert values(src, "m") == ["7"] and values(src, "n") == []


def test_instantiation_errors():
    with pytest.raises(BuiltinError, match="instantiation"):
        parse("p(N) :- length(_L, N).")
    with pytest.raises(BuiltinError, match="instantiation"):
        parse("p(X) :- q(Y), plus(X, _Z, Y).\nq(1).")


def test_infinite_between_is_an_error():
    with pytest.raises(BuiltinError, match="infinite"):
        Engine("p(X) :- between(1, inf, X).", device="cpu").run()


def test_an_arithmetic_term_where_a_number_belongs_is_an_error_not_nothing():
    """between(-R, R, X): -R is the term -(R), as Prolog reads it (SWI-Prolog: a type error) - an
    error naming the line and the fix, never a silent empty relation."""
    with pytest.raises(BuiltinError, match=r"line 2: between/3 is given the term -\(R\).*N is -\(R\)"):
        parse("r(3).\np(D) :- r(R), between(-R, R, D).")
    for src in ("r(3). p(L) :- r(R), numlist(1, R + 1, L).", "r(3). p(X) :- r(R), succ(R * 2, X).",
                "r(3). p(X) :- r(R), plus(R - 1, 2, X)."):
        with pytest.raises(BuiltinError, match="where a number belongs"):
            parse(src)
    with pytest.raises(BuiltinError, match="2\\+1 is a term, not a number"):   # (a ground term: found as it runs)
        Engine("p(D) :- between(0, 2+1, D).", device="cpu").run()
    e = Engine("r(3). p(D) :- r(R), N is -R, between(N, R, D). q(D) :- between(-2, 1, D).", device="cpu")
    e.run()
    assert sorted(e.tuples("p")) == [(d,) for d in range(-3, 4)] and sorted(e.tuples("q")) == [(d,) for d in range(-2, 2)]


def test_toplevel():
    s = repl.Session(out=io.StringIO(), device="cpu")
    s.user = ["e(a, b).", "e(a, c).", "e(b, c).", "w(a, 3).", "w(b, 5).", "w(c, 5).",
              "succs(X, L) :- findall(Y, e(X, Y), L).", "byw(W, L) :- bagof(X, w(X, W), L)."]
    assert s.answers(["X"], "member(X, [c, a, b])") == [("a",), ("b",), ("c",)]
    assert s.answers(["N"], "length([a, b], N)") == [(2,)]
    assert repl.goal_vars("findall(X, e(a, X), L)") == ["L"]
    assert repl.goal_vars("bagof(X, e(X, Y), L)") == ["Y", "L"]
    assert [str(r[0]) for r in s.answers(["L"], "findall(X, e(a, X), L)")] == ["[b, c]"]
    assert [str(r[0]) for r in s.answers(["L"], "succs(a, L)")] == ["[b, c]"]
    assert [(r[0], str(r[1])) for r in s.answers(["W", "L"], "byw(W, L)")] == [(3, "[a]"), (5, "[b, c]")]
    assert s.answers(["L"], "bagof(X, e(z, X), L)") == []
    assert s.answers([], "\\+ member(4, [1, 2])") == [()]
    repl.query(s, "X = f(a, b), X =.. L")
    assert "L = [f, a, b]" in s.out.getvalue()


STRINGS = r'''
s("hello"). s("a b,c"). s(abc).
str(X) :- s(X), string(X).
at(X) :- s(X), atom(X).
atc(X) :- s(X), atomic(X).
len(X, N) :- s(X), string_length(X, N).
cat(C) :- s(X), string_concat(X, "!", C).
split(L) :- split_string("a b,c", " ,", "", L).
up(U) :- s(X), string_upper(X, U).
sa(A) :- s(X), string_to_atom(X, A).
ord(X, Y) :- s(X), s(Y), X @< Y.
eq(X) :- s(X), X == "hello".
ns(N) :- number_string(N, " 42").
sub(S) :- sub_string("hello", 1, 3, _, S).
chars(C) :- string_chars(S, [h, i]), string_codes(S, C).
'''


@pytest.mark.parametrize("device", DEVICES)
def test_strings_agree_with_reference(device):
    ref = evaluate(parse(STRINGS))
    e = Engine(STRINGS, device=device)
    e.run()
    for p in ref:
        if "__" not in p:
            assert e.tuples(p) == {tuple(t) for t in ref[p]}, (device, p)


def test_strings():
    """"text" is a string (double_quotes=string, as in SWI-Prolog 7): not an atom, ordered
    after the atoms, written with double quotes."""
    assert values(STRINGS, "str") == ['"a b,c"', '"hello"'] and values(STRINGS, "at") == ["abc"]
    assert len(values(STRINGS, "atc")) == 3
    assert values(STRINGS, "split") == ['["a", "b", "c"]']
    assert values(STRINGS, "ord") == ["(\"a b,c\", \"hello\")", "('abc', \"a b,c\")", "('abc', \"hello\")"]
    assert values(STRINGS, "sa") == ["a b,c", "abc", "hello"]
    assert values(":- set_prolog_flag(double_quotes, codes).\nc(X) :- X = \"ab\".", "c") == ["[97, 98]"]


def test_collecting_on_demand():
    """A collection whose goal needs a call's bindings (rules safe only on demand) is answered
    on demand, the clause's bound variables seeding it; others are evaluated completely."""
    s = repl.Session(out=io.StringIO(), device="cpu")
    s.flags["demand"] = True
    s.user = ["e(a, b). e(b, c). e(c, d).", "w(b, 2). w(b, 3). w(c, 7).",
              "p(a, 0).", "p(Y, S) :- p(X, _), e(X, Y), aggregate_all(sum(V), w(Y, V), S).",
              "app([], L, L).", "app([H|T], L, [H|R]) :- app(T, L, R)."]
    assert s.answers(["Y", "S"], "p(Y, S)") == [("a", 0), ("b", 5), ("c", 7), ("d", 0)]
    assert s.answers(["N"], "aggregate_all(count, app(_, _, [1, 2, 3]), N)") == [(4,)]
    assert [str(r[0]) for r in s.answers(["L"], "findall(X-Y, app(X, Y, [1, 2]), L)")] == \
        ["[[]-[1, 2], [1]-[2], [1, 2]-[]]"]


def _old_sub_atom(a, before, length, after, sub):
    """sub_atom/5 as it was before the bound modes were made direct (every substring tried):
    the reference the new one must agree with, solution for solution and in the same order."""
    from pdl.builtins import _check
    from pdl.builtins import atom_text
    t = atom_text(a)
    if t is None:
        return
    n = len(t)
    if sub is not None and atom_text(sub) is not None:
        st = atom_text(sub)
        for i in range(n - len(st) + 1):
            if t.startswith(st, i):
                s = _check((a, before, length, after, sub), (a, i, len(st), n - i - len(st), sub))
                if s is not None:
                    yield s
        return
    for i in range(n + 1):
        if before is not None and before != i:
            continue
        for k in range(n - i + 1):
            s = _check((a, before, length, after, sub), (a, i, k, n - i - k, t[i:i + k]))
            if s is not None:
                yield s


def _old_sub_string(s, before, length, after, sub):
    from pdl.builtins import _check, _text_of
    t = _text_of(s)
    if t is None:
        return
    vals = (s, before, length, after, None if sub is None else String(_text_of(sub) or ""))
    for sol in _old_sub_atom(t, before, length, after, None if sub is None else _text_of(sub)):
        res = (s, sol[1], sol[2], sol[3], String(sol[4]))
        if _check(vals, res) is not None:
            yield res if sub is None else res[:4] + (sub,)


def test_sub_atom_and_sub_string_modes_agree_with_every_substring_tried():
    """Every mode of sub_atom/5 and sub_string/5 (each of Before, Length, After, Sub bound or not,
    bound to a fitting value, one out of range, or one of the wrong type) gives the same solutions,
    in the same order, as trying every substring did."""
    import itertools
    import random
    from pdl.builtins import solutions
    rng = random.Random(7)
    for _ in range(300):
        n = rng.randrange(0, 12)
        t = "".join(rng.choice("ab ") for _ in range(n))
        def num():
            return rng.choice([rng.randrange(-1, n + 2), rng.randrange(0, n + 1), rng.randrange(0, n + 1), 1.0, "x"])
        def part():
            i = rng.randrange(0, n + 1)
            return rng.choice([t[i:i + rng.randrange(0, 4)], "".join(rng.choice("ab") for _ in range(2)), 3])
        for bound in itertools.product((False, True), repeat=4):
            b, l, a, x = (f() if on else None for f, on in zip((num, num, num, part), bound))
            for text, sub, new, old in ((t, x, "sub_atom", _old_sub_atom),
                                        (String(t), String(x) if isinstance(x, str) else x, "sub_string", _old_sub_string),
                                        (String(t), x, "sub_string", _old_sub_string)):
                vals = (text, b, l, a, sub)
                assert solutions(new, 5, vals) == list(old(*vals)), (new, vals)


def test_sub_string_with_its_place_bound_is_direct():
    """sub_string(T, B, L, _, X) on a long text computes the one substring; with X given, its
    occurrences are found, not every substring tried (a 2000-character text: well under a second)."""
    import time
    text = "".join("ember vault "[i % 12] for i in range(2000))
    src = (f't("{text}").\n'
           "bl(X) :- t(T), sub_string(T, 1000, 5, _, X).\n"
           "ba(X) :- t(T), sub_string(T, 1000, _, 995, X).\n"
           "la(B) :- t(T), sub_string(T, B, 5, 0, _).\n"
           "occ(B) :- t(T), sub_string(T, B, _, _, \"vault\").\n")
    e = Engine(src, device="cpu")
    start = time.perf_counter()
    e.run()
    took = time.perf_counter() - start
    assert e.tuples("bl") == {(String(text[1000:1005]),)} == e.tuples("ba")
    assert e.tuples("la") == {(1995,)}
    assert e.tuples("occ") == {(i,) for i in range(6, 1996, 12)}
    assert took < 1.0, took
