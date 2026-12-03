"""library(fastfd) (fastfd/: an incremental C constraint store behind a clpfd-compatible front
end) against library(clpfd).

  - random models (linear and non-linear arithmetic, reification, tables, all_different,
    all_distinct, element, global_cardinality, sum, scalar_product) against a brute-force
    oracle with clpfd's semantics (tests/fastfd_random.py): the full labeling must give
    exactly the solutions, in order; a partial labeling must contain every assignment that
    extends to a solution; the propagated domains must contain every solution value.
    (clpfd is not the oracle: the random tests found models where it returns non-solutions;
    test_clpfd_bugs keeps two);
  - the programs of tests/fastfd_compat/programs.pl (the clpfd documentation's examples and
    classic models): the same answers.
"""
import ast
import os
import re
import random
import shutil
import subprocess

import pytest

from fastfd_random import model

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FASTFD = os.path.join(ROOT, "fastfd")
COMPAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fastfd_compat")

pytestmark = pytest.mark.skipif(shutil.which("swipl") is None or
                                not os.path.exists(os.path.join(FASTFD, "fastfd.so")),
                                reason="swipl or fastfd.so missing (build: cd fastfd && make)")

RUNNER = r"""
res(G, R) :- catch((G -> R = yes ; R = no), error(E, _), (functor(E, F, _), R = err(F))).
full(I, L) :- catch((findall(V, (m(I, V, _), label(V)), L0), L = ok(L0)), error(E, _), (functor(E, F, _), L = err(F))).
part(I, L) :- catch((findall(P, (m(I, _, P), label(P)), L0), sort(L0, L1), L = ok(L1)), error(E, _), (functor(E, F, _), L = err(F))).
doms(I, L) :- catch((findall(Ds, (m(I, V, _), maplist(dom_list, V, Ds)), L0), L = ok(L0)), error(E, _), (functor(E, F, _), L = err(F))).
dom_list(X, L) :- ( integer(X) -> L = [X] ; fd_dom(X, D), dom_vals(D, L) ).
dom_vals(A \/ B, L) :- !, dom_vals(A, LA), dom_vals(B, LB), append(LA, LB, L).
dom_vals(A..B, L) :- !, numlist(A, B, L).
dom_vals(A, [A]).
"""


def run_models(models, tmp_path):
    """For each model: [full, partial, domains] under clpfd and under fastfd."""
    body = []
    for i, (vs, lines, k) in enumerate(models):
        V = "[" + ",".join(vs) + "]"
        P = "[" + ",".join(vs[:k]) + "]"
        body.append(f"m({i}, {V}, {P}) :- {', '.join(lines)}.")
    prog = "\n".join(body)
    for lib, mod in (("clpfd", "mc"), ("fastfd", "mf")):
        use = "library(clpfd)" if lib == "clpfd" else f"'{os.path.join(FASTFD, 'fastfd')}'"
        (tmp_path / f"{mod}.pl").write_text(
            f":- module({mod}, [full/2, part/2, doms/2]).\n:- use_module({use}).\n"
            f":- style_check(-singleton).\n{prog}\n{RUNNER}\n")
    (tmp_path / "run.pl").write_text(
        ":- use_module(mc, []).\n:- use_module(mf, []).\n"
        f"run :- forall(between(0, {len(models) - 1}, I), "
        "(mc:full(I, A), mf:full(I, B), mc:part(I, C), mf:part(I, D), mc:doms(I, E), mf:doms(I, F), "
        "print([A, B, C, D, E, F]), nl)).\n")
    out = subprocess.run(["swipl", "-q", "-g", "run", "-t", "halt", str(tmp_path / "run.pl")],
                         capture_output=True, text=True, cwd=tmp_path, timeout=900)
    assert out.returncode == 0, out.stderr[-3000:]
    lines = [line for line in out.stdout.splitlines() if line.startswith("[")]
    conv = lambda s: ast.literal_eval(re.sub(r"err\((\w+)\)", r"('err','\1')", s).replace("ok(", "('ok',"))
    return [conv(line) for line in lines]


@pytest.mark.parametrize("batch", range(int(os.environ.get("FASTFD_FUZZ", "8"))))
def test_random_models(batch, tmp_path):
    """fastfd against the brute-force oracle (clpfd is run too: its wrong answers are only
    counted, see test_clpfd_bugs)."""
    rng = random.Random(1000 + batch + int(os.environ.get("FASTFD_SEED", "0")))
    models, oracle = [], []
    for _ in range(60):
        vs, lines, sols = model(rng)
        models.append((vs, lines, rng.randint(1, len(vs))))
        oracle.append(sols())
    res = run_models(models, tmp_path)
    assert len(res) == len(models)
    for (vs, lines, k), sols, (cf, ff, cp, fp, cd, fd) in zip(models, oracle, res):
        assert ff == ("ok", sols), lines                         # the solutions, in order
        proj = {tuple(s[:k]) for s in sols}
        got = {tuple(p) for p in fp[1]}
        assert proj <= got, lines                                 # partial labeling: sound
        if fd[1]:                                                 # domains contain the solutions
            for s in sols:
                assert all(x in d for x, d in zip(s, fd[1][0])), lines


def test_clpfd_bugs(tmp_path):
    """clpfd 10.0.2 returns non-solutions in these (found by the random tests); fastfd does not."""
    cases = [
        ("[X0,X1,X2,X3]", "X2 in 0..4, X3 in 2..4, all_distinct([X2,X0,X3,X1]), "
         "tuples_in([[X0,X1,X2]], [[-1,4,-1],[3,2,4],[3,3,1],[3,4,-1]])", "[[3,2,1,4]]"),
        ("[X0,X1,X2]", "X0 in -3..2, X1 in 2..3, X2 in -1..3, "
         "tuples_in([[X2,X2,X2]], [[-1,1,1],[-1,3,0],[2,-2,3],[3,1,-1],[3,4,3],[4,-2,-1]])", None),
    ]
    for vs, goal, clpfd_wrong in cases:
        for lib in ("clpfd", "fastfd"):
            use = "library(clpfd)" if lib == "clpfd" else f"'{os.path.join(FASTFD, 'fastfd')}'"
            (tmp_path / "t.pl").write_text(f":- use_module({use}).\n"
                                           f"run :- findall({vs}, ({goal}, label({vs})), L), print(L), nl.\n")
            out = subprocess.run(["swipl", "-q", "-g", "run", "-t", "halt", str(tmp_path / "t.pl")],
                                 capture_output=True, text=True, timeout=60).stdout.strip()
            if lib == "fastfd":
                assert out == "[]", (goal, out)
            elif clpfd_wrong:
                assert out in (clpfd_wrong, "[]"), out             # (fixed in a later clpfd: fine)


def compat_results(lib, tmp_path):
    out = subprocess.run(["swipl", os.path.join(COMPAT, "run.pl"), lib], capture_output=True, text=True,
                         cwd=COMPAT, timeout=900)
    assert out.returncode == 0, out.stderr[-3000:]
    res = {}
    for line in out.stdout.splitlines():
        name, mode, ms, r = line.split("\t", 3)
        res[name] = (mode, r)
    return res


def test_compat_programs(tmp_path):
    c = compat_results("clpfd", tmp_path)
    f = compat_results("fastfd", tmp_path)
    assert len(c) >= 100
    diffs = [(n, c[n][1], f.get(n, (None, None))[1]) for n in c if c[n][1] != f.get(n, (None, None))[1]]
    assert not diffs, diffs


def test_examples(tmp_path):
    (tmp_path / "t.pl").write_text(f""":- use_module('{os.path.join(FASTFD, 'fastfd')}').
queens(N, Qs) :- length(Qs, N), Qs ins 1..N, safe(Qs), labeling([ff], Qs).
safe([]). safe([Q|Qs]) :- noattack(Q, Qs, 1), safe(Qs).
noattack(_, [], _).
noattack(Q, [Q1|Qs], D) :- Q #\\= Q1, Q - Q1 #\\= D, Q1 - Q #\\= D, D1 is D + 1, noattack(Q, Qs, D1).
run :- findall(Q, queens(8, Q), L), length(L, N), print(N), nl,
       X in 0..5, Y in 0..5, 2*X + 3*Y #= 12, findall(X-Y, label([X]), L2), print(L2), nl,
       ( Z in 0..3, Z #> 5, label([Z]) -> print(no) ; print(yes) ), nl,
       A #= B + 2, B in 0..5, A #> 5, fd_dom(A, DA), fd_dom(B, DB), print(DA/DB), nl,
       once(queens(60, Q60)), length(Q60, N60), print(N60), nl.
""")
    out = subprocess.run(["swipl", "-q", "-g", "run", "-t", "halt", str(tmp_path / "t.pl")],
                         capture_output=True, text=True, timeout=300)
    assert out.stdout.split() == ["92", "[0-4,3-2]", "yes", "(6..7)/(4..5)", "60"], out.stderr


def test_backtracking_and_residuals(tmp_path):
    (tmp_path / "t.pl").write_text(f""":- use_module('{os.path.join(FASTFD, 'fastfd')}').
run :- X in 1..9, ( X #> 5, fd_dom(X, D1) ; X #< 3, fd_dom(X, D1) ), print(D1), nl, fail.
run :- X #= Y + Z, X in 0..5, copy_term([X,Y,Z], [X,Y,Z], Gs), length(Gs, N), print(N), nl,
       Y = 2, fd_dom(X, D), fd_dom(Z, DZ), print(D-DZ), nl,
       findall(X-Z, (Z in 0..1, label([Z])), L), print(L), nl,
       catch((findall(W, W in 1..3, [C]), C #= 2), error(E, _), (print(E), nl)).
""")
    out = subprocess.run(["swipl", "-q", "-g", "run", "-t", "halt", str(tmp_path / "t.pl")],
                         capture_output=True, text=True, timeout=60)
    assert out.stdout.split() == ["6..9", "1..2", "2", "0..5-", "-2..3", "[2-0,3-1]",
                                  "fastfd_error(stale_variable)"], out.stdout + out.stderr


def test_repeated_variables_in_tables(tmp_path):
    """clpfd 10.0.2 accepts X2 = 3 here although [3,3,3] is not in the relation."""
    (tmp_path / "t.pl").write_text(f""":- use_module('{os.path.join(FASTFD, 'fastfd')}').
run :- findall([X0,X1,X2], (X0 in -3..2, X1 in 2..3, X2 in -1..3,
           tuples_in([[X2,X2,X2]], [[-1,1,1],[-1,3,0],[2,-2,3],[3,1,-1],[3,4,3],[4,-2,-1]]),
           label([X0,X1,X2])), L), print(L), nl,
       findall(X-Y, ([X,Y] ins 0..4, tuples_in([[X,Y,X]], [[1,2,3],[2,2,2],[4,0,4]]), label([X,Y])), L2),
       print(L2), nl.
""")
    out = subprocess.run(["swipl", "-q", "-g", "run", "-t", "halt", str(tmp_path / "t.pl")],
                         capture_output=True, text=True, timeout=60)
    assert out.stdout.split() == ["[]", "[2-2,4-0]"], out.stdout + out.stderr


def test_search_is_interruptible(tmp_path):
    """The C search polls Prolog signals: call_with_time_limit/2 stops a long labeling."""
    (tmp_path / "t.pl").write_text(f""":- use_module('{os.path.join(FASTFD, 'fastfd')}').
run :- length(Q, 28), Q ins 1..28, all_different(Q),
       catch(call_with_time_limit(0.5, (findall(x, label(Q), _), print(finished))), E, print(E)), nl,
       X in 1..3, findall(X, label([X]), L), print(L), nl.
""")
    out = subprocess.run(["swipl", "-q", "-g", "run", "-t", "halt", str(tmp_path / "t.pl")],
                         capture_output=True, text=True, timeout=60)
    assert out.stdout.split() == ["time_limit_exceeded", "[1,2,3]"], out.stdout + out.stderr
