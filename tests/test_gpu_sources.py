"""library(gpu) programs from lists of sources (pdl/prolog/gpu.pl): text files in pdl's syntax
and clause lists (sent as structured rules, not parsed), mixed freely. The clause-list
translation is checked against SWI-Prolog's own (moded) tabling of the same clauses."""
import os
import random

import pytest

janus_swi = pytest.importorskip("janus_swi")
from pdl import swi  # noqa: E402

# clause lists, each valid Prolog (goal order) and Datalog
PROGRAMS = {
    "tc": """[ (path(X, Y) :- e(X, Y)),
               (path(X, Z) :- path(X, Y), e(Y, Z)) ]""",
    "shortest": """[ (:- table d(_, _, min)),
                     (d(X, Y, W) :- w(X, Y, W)),
                     (d(X, Z, W) :- d(X, Y, W0), w(Y, Z, W1), W is W0 + W1) ]""",
    "widest": """[ (:- table c(_, _, max)),
                   (c(X, Y, W) :- w(X, Y, W)),
                   (c(X, Z, W) :- c(X, Y, W0), w(Y, Z, W1), W is min(W0, W1)) ]""",
    "headmodes": """[ (d(X, Y, min(W)) :- w(X, Y, W)),
                      (d(X, Z, min(W)) :- d(X, Y, W0), w(Y, Z, W1), W is W0 + W1) ]""",
    "negation": """[ (n(X) :- e(X, _)), (n(Y) :- e(_, Y)),
                     (r(X) :- e(0, X)), (r(Y) :- r(X), e(X, Y)),
                     (un(X) :- n(X), \\+ r(X), X \\== 0) ]""",
    "aggregates": """[ (outdeg(X, N) :- e(X, _), aggregate_all(count, e(X, _), N)),
                       (total(S) :- aggregate_all(sum(W), w(_, _, W), S)),
                       (top(M) :- aggregate_all(max(W), w(_, _, W), M)) ]""",
    "disjunction": """[ (both(X, Y) :- ( e(X, Y) ; w(X, Y, _) ), X < Y) ]""",
    "constants": """[ (lbl(X, small) :- w(X, _, W), W < 4),
                      (lbl(X, "big one") :- w(X, _, W), W >= 4),
                      (far(X, 5) :- e(0, X)) ]""",
}
QUERIES = {"tc": ["path(_X, _Y)"], "shortest": ["d(_X, _Y, _W)"], "widest": ["c(_X, _Y, _W)"],
           "headmodes": ["d(_X, _Y, _W)"], "negation": ["un(_X)", "r(_X)"],
           "aggregates": ["outdeg(_X, _N)", "total(_S)", "top(_M)"], "disjunction": ["both(_X, _Y)"],
           "constants": ["lbl(_X, _L)", "far(_X, _F)"]}

# the reference: the same clauses as tabled Prolog (head notation min(V) -> a table mode)
REFERENCE = r"""
reference(M, Clauses) :-
    findall(C, ( member(C0, Clauses), ref_clause(C0, C) ), Cs0),
    findall((:- table S), ( member(C0, Clauses), head_mode(C0, S) ), Ts0), sort(Ts0, Ts),
    findall((:- table P/N), ( member(C, Cs0), C \= (:- _), clause_head(C, H), functor(H, P, N),
                             \+ ( member((:- table S), Ts), functor(S, P, N) ) ), Ps0), sort(Ps0, Ps),
    append([Ts, Ps, Cs0], All),
    with_output_to(string(Str), forall(member(C, All), portray_clause(C))),
    setup_call_cleanup(open_string(Str, In), (format(atom(Id), "reference_~w", [M]), load_files(M:Id, [stream(In), silent(true)])), close(In)).
ref_clause((H0 :- B), (H :- B)) :- !, plain_head(H0, H).
ref_clause(H0, H) :- H0 \= (:- _), plain_head(H0, H).
ref_clause((:- table S), (:- table S)).
plain_head(H0, H) :- H0 =.. [P|As0], maplist(plain_arg, As0, As), H =.. [P|As].
plain_arg(A, V) :- compound(A), A =.. [Op, V], memberchk(Op, [min, max, sum]), !.
plain_arg(A, A).
head_mode(C, S) :- clause_head(C, H), H =.. [P|As],
    nth1(I, As, A), compound(A), A =.. [Op, _], memberchk(Op, [min, max, sum]),
    length(As, N), length(Ms, N), nth1(I, Ms, Op), S =.. [P|Ms].
clause_head((H :- _), H) :- !.
clause_head(H, H).
"""


@pytest.fixture(scope="module")
def pl(tmp_path_factory):
    janus = swi.init_prolog()
    janus.query_once("use_module(library(gpu))")
    f = tmp_path_factory.mktemp("ref") / "reference.pl"
    f.write_text(REFERENCE)
    janus.consult(str(f))
    return janus


def answers(pl, goal):
    args = goal.split("(", 1)[1][:-1]
    return sorted(map(repr, pl.query_once(f"findall([{args}], {goal}, L)")["L"]))


def graph(rng):
    n = rng.randint(3, 9)
    pairs = {(rng.randrange(n), rng.randrange(n)) for _ in range(rng.randint(2, 18))}
    return [(a, b, rng.randint(1, 9)) for a, b in sorted(pairs)]


@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_clause_lists_agree_with_tabling(pl, name):
    """A clause list plus an instance list on the GPU, against SWI's tabling."""
    rng = random.Random(len(name))
    for trial in range(6):
        g = graph(rng)
        facts = "[" + ",".join(f"e({a},{b}),w({a},{b},{w})" for a, b, w in g) + "]"
        gm, rm = f"g_{name}", f"r_{name}_{trial}"
        pl.query_once(f"term_string(_P, S), term_string(_F, F), gpu_program({gm}:p_{name}, [_P, _F])",
                      {"S": PROGRAMS[name], "F": facts})
        pl.query_once(f"term_string(_P, S), term_string(_F, F), "
                      f"forall(member(_X, _F), assertz({rm}:_X)), reference({rm}, _P), abolish_all_tables",
                      {"S": PROGRAMS[name], "F": facts})
        for q in QUERIES[name]:
            assert answers(pl, f"{gm}:{q}") == answers(pl, f"{rm}:{q}"), (name, trial, q)


def test_mixed_sources(pl, tmp_path):
    """Files, inline text and clause lists in any combination give one program; a relative
    file name is found next to the file that defines the calling module."""
    (tmp_path / "tc.lp").write_text("path(X, Y) :- edge(X, Y).\npath(X, Z) :- path(X, Y), edge(Y, Z).\n")
    (tmp_path / "g1.lp").write_text("edge(a, b). edge(b, c).\n")
    (tmp_path / "caller.pl").write_text(
        "run(L) :- gpu_program(mix, ['tc', [edge(c, d)], text(\"edge(d, e).\"), 'g1.lp']),\n"
        "          findall(X-Y, path(X, Y), L0), msort(L0, L).\n")
    pl.consult(str(tmp_path / "caller.pl"), module="mixcaller")
    got = pl.query_once("mixcaller:run(L)")["L"]
    want = sorted((x, y) for i, x in enumerate("abcde") for y in "abcde"[i + 1:])
    assert [tuple(p) for p in got] == want


def test_translation(pl):
    r = pl.query_once("term_string(_P, S), gpu_datalog(_P, T)",
                      {"S": """[(:- table p(_, _, min)), (p(X, X, 0) :- q(X)),
                                (s(X) :- q(X), \\+ t(X, _)),
                                (c(N) :- aggregate_all(count, q(_), N))]"""})
    text = r["T"]
    assert "p(V0, V0, min(V1)) :- q(V0), V1 = 0." in text           # mode var bound in the body
    assert "\\+ t(V0, _)" in text                                          # anonymous in negation
    assert "sum(" in text                                               # count: a sum aggregate
