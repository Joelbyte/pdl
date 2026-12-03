"""library(gpu) for SWI-Prolog (pdl/prolog/gpu.pl): a program is loaded from a list of sources -
text files in pdl's syntax and clause lists, sent to the engine as structured rules (no program
text). The same clause lists, loaded into SWI-Prolog as ordinary tabled Prolog, must give the same
answers; the translation is checked directly; and the knapsack example runs through the library.

(The `:- gpu Pred/Arity` declarations and the gpu_backend flag were removed on 2026-11-21: the
user chose the simpler interface, a list of sources. This file replaces test_gpu_declarations.py,
whose tests of them were left behind and failed.)"""
import os
import random
import subprocess
import sys
import textwrap

import pytest

janus_swi = pytest.importorskip("janus_swi")
from pdl import swi  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

# clause lists, each valid Prolog (goal order) and Datalog
PROGRAMS = {
    "tc": """[ (:- table path/2),
               (path(X, Y) :- e(X, Y)),
               (path(X, Z) :- path(X, Y), e(Y, Z)) ]""",
    "shortest": """[ (:- table d(_, _, min)),
                     (d(X, Y, W) :- w(X, Y, W)),
                     (d(X, Z, W) :- d(X, Y, W0), w(Y, Z, W1), W is W0 + W1) ]""",
    "widest": """[ (:- table c(_, _, max)),
                   (c(X, Y, W) :- w(X, Y, W)),
                   (c(X, Z, W) :- c(X, Y, W0), w(Y, Z, W1), W is min(W0, W1)) ]""",
    "headmodes": """[ (d(X, Y, min(W)) :- w(X, Y, W)),
                      (d(X, Z, min(W)) :- d(X, Y, W0), w(Y, Z, W1), W is W0 + W1) ]""",
    "negation": """[ (:- table r/1, n/1, un/1),
                     (n(X) :- e(X, _)), (n(Y) :- e(_, Y)),
                     (r(X) :- e(0, X)), (r(Y) :- r(X), e(X, Y)),
                     (un(X) :- n(X), \\+ r(X), X \\== 0) ]""",
    "aggregates": """[ (:- table outdeg/2, total/1, top/1),
                       (outdeg(X, N) :- e(X, _), aggregate_all(count, e(X, _), N)),
                       (total(S) :- aggregate_all(sum(W), w(_, _, W), S)),
                       (top(M) :- aggregate_all(max(W), w(_, _, W), M)) ]""",
    "disjunction": """[ (:- table both/2),
                        (both(X, Y) :- ( e(X, Y) ; w(X, Y, _) ), X < Y) ]""",
    "constants": """[ (:- table lbl/2, far/2),
                      (lbl(X, small) :- w(X, _, W), W < 4),
                      (lbl(X, "big one") :- w(X, _, W), W >= 4),
                      (far(X, 5) :- e(0, X)) ]""",
}
QUERIES = {"tc": ["path(_X, _Y)"], "shortest": ["d(_X, _Y, _W)"], "widest": ["c(_X, _Y, _W)"],
           "headmodes": ["d(_X, _Y, _W)"], "negation": ["un(_X)", "r(_X)"],
           "aggregates": ["outdeg(_X, _N)", "total(_S)", "top(_M)"], "disjunction": ["both(_X, _Y)"],
           "constants": ["lbl(_X, _L)", "far(_X, _F)"]}
# a head-mode program (min(W) in a head) is pdl's syntax, not Prolog's: tabled Prolog runs its
# equivalent with a table directive instead
AS_PROLOG = {"headmodes": "shortest"}


@pytest.fixture(scope="module")
def pl():
    janus = swi.init_prolog()
    janus.query_once("use_module(library(gpu))")
    janus.query_once("dynamic(user:e/2), dynamic(user:w/3)")
    return janus


def answers(pl, goal):
    args = goal.split("(", 1)[1][:-1]
    return sorted(map(repr, pl.query_once(f"findall([{args}], {goal}, L)")["L"]))


def random_graph(pl, rng):
    pl.query_once("retractall(e(_, _)), retractall(w(_, _, _)), abolish_all_tables")
    n = rng.randint(3, 9)
    # (no duplicate facts: Datalog relations are sets, while aggregate_all/3 in Prolog counts
    # duplicate clauses)
    for a, b in {(rng.randrange(n), rng.randrange(n)) for _ in range(rng.randint(2, 18))}:
        pl.query_once("assertz(e(A, B))", {"A": a, "B": b})
        pl.query_once("assertz(w(A, B, W))", {"A": a, "B": b, "W": rng.randint(1, 9)})


def copy_base(pl, mod):
    pl.query_once(f"{mod}:dynamic(e/2), {mod}:dynamic(w/3), "
                  f"retractall({mod}:e(_, _)), retractall({mod}:w(_, _, _)), "
                  f"forall(e(_A, _B), assertz({mod}:e(_A, _B))), "
                  f"forall(w(_A, _B, _C), assertz({mod}:w(_A, _B, _C)))")


def load_as_prolog(pl, mod, clauses):
    """The clause list as an ordinary Prolog file of module mod: tabled Prolog, no GPU."""
    pl.query_once("term_string(_L, S), with_output_to(string(T), forall(member(_C, _L), portray_clause(_C))), "
                  f"open_string(T, _St), load_files({mod}:{mod}_src, [stream(_St)]), close(_St)", {"S": clauses})


@pytest.mark.parametrize("name", sorted(PROGRAMS))
def test_gpu_agrees_with_tabled_prolog(pl, name):
    """Each clause list on the GPU (gpu_program/3) and as tabled SWI-Prolog, over random graphs."""
    rng = random.Random(len(name))
    seen = 0
    for trial in range(6):
        random_graph(pl, rng)
        gpu, plain = f"m_{name}_gpu", f"m_{name}_plain"
        copy_base(pl, gpu)
        copy_base(pl, plain)
        pl.query_once(f"term_string(_P, S), gpu_program({gpu}:p_{name}, _P, [])", {"S": PROGRAMS[name]})
        pl.query_once(f"{gpu}:gpu_load(p_{name}, e/2), {gpu}:gpu_load(p_{name}, w/3)")   # (the base facts, from its module)
        load_as_prolog(pl, plain, PROGRAMS[AS_PROLOG.get(name, name)])
        pl.query_once("abolish_all_tables")
        got = [answers(pl, f"{gpu}:{q}") for q in QUERIES[name]]
        want = [answers(pl, f"{plain}:{q}") for q in QUERIES[name]]
        assert got == want, (name, trial)
        seen += sum(map(len, got))
        assert pl.query_once(f"predicate_property({plain}:{QUERIES[name][0]}, tabled)")["truth"], name   # (really Prolog)
    assert seen > 0, name   # (not two empty answers agreeing: the old test compared the GPU with itself, on no facts)


def test_translation(pl):
    r = pl.query_once("term_string(_P, S), gpu_datalog(_P, T)",
                      {"S": """[(:- table p(_, _, min)), (p(X, X, 0) :- q(X)),
                                (s(X) :- q(X), \\+ t(X, _)),
                                (c(N) :- aggregate_all(count, q(_), N))]"""})
    text = r["T"]
    assert "p(V0, V0, min(V1)) :- q(V0), V1 = 0." in text           # mode var bound in the body
    assert "\\+ t(V0, _)" in text                                       # anonymous in negation
    assert "sum(" in text                                               # count: a sum aggregate


def test_knapsack_example():
    """examples/lp/knapsack_bound/knapsack_bound.pl, its bound/3 on the GPU through library(gpu)."""
    code = textwrap.dedent("""
        from pdl import swi
        j = swi.init_prolog()
        j.consult("examples/lp/knapsack_bound/knapsack_bound.pl")
        r = j.query_once("knapsack([3,4,5,2], [4,5,7,3], 9, [1-3], Xs, V)")
        print(r["Xs"], r["V"])
    """)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, timeout=300)
    assert out.stdout.split() == ["[0,", "1,", "1,", "0]", "12"], out.stdout + out.stderr[-2000:]
