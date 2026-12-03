"""Step 6 of the Prolog compatibility plan: programs in Prolog's spellings. Every example
program can be read by SWI-Prolog (goal G1: tests/swi_read.pl), and pdl.migrate --prolog
rewrites the older spellings, keeping a pass only if the program means the same after it."""
import glob
import os
import shutil
import subprocess

import pytest

from pdl.migrate import _rules_of, prolog_text
from pdl.parser import parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAMS = sorted(glob.glob(os.path.join(ROOT, "examples", "**", "*.lp"), recursive=True))


@pytest.mark.skipif(shutil.which("swipl") is None, reason="SWI-Prolog is not installed")
@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: os.path.relpath(p, ROOT))
def test_swi_prolog_reads_every_example(path):
    r = subprocess.run(["swipl", os.path.join(ROOT, "tests", "swi_read.pl"), path],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout.startswith("ok"), r.stdout + r.stderr


OLD = """% a program in pdl's older spellings
#const n = 3.
edge(a, b, 2). edge(b, c, 3). edge(a, c, 9).
node(X) :- edge(X, _, _). node(Y) :- edge(_, Y, _).
dist(X, Y, min(D)) :- edge(X, Y, D).
dist(X, Z, min(D)) :- dist(X, Y, D1), edge(Y, Z, D2), D is D1 + D2.
far(X, Y) :- dist(X, Y, D), D <= n * 3, X != Y, not edge(X, Y, _).
small(S) :- S is {0..2}, 1 notin S.
start(job ; T) :- T >= 2, T <= 5.
#show dist/3.
% ?- far(X, Y), X != a.
"""


def test_rewrites():
    new, n, notes = prolog_text(OLD, ".")
    assert not notes and n > 0
    for s in (":- const(n = 3).", ":- show(dist/3).", ":- table dist(_, _, min).", "dist(X, Y, D) :- edge(X, Y, D).",
              "D =< n * 3, X \\= Y, \\+ edge(X, Y, _)", ":- op(450, xfx, ..).", ":- op(700, xfx, notin).",
              "start(job, T) :- {T >= 2, T =< 5}.", "% ?- far(X, Y), X \\= a."):
        assert s in new, s
    assert _rules_of(new, ".") == _rules_of(OLD, ".")
    assert prolog_text(new, ".")[1] == 0          # (once is enough)


def test_constraints_in_the_domains_syntax():
    """Difference bounds and octagons get braces, where an equation stays a constraint;
    finite domains get clpfd's operators, where X #= 0 binds X, so a predicate that needs X
    constrained is declared."""
    old = "loop(; I, J) :- I = 0, J = 10.\nloop(; I, J) :- loop(; I0, J0), I0 < J0, I is I0 + 1, J is J0 - 1.\n"
    new, n, notes = prolog_text(old, ".")
    assert "loop(I, J) :- {I =:= 0, J =:= 10}." in new and "constrained(" not in new
    assert "{I0 < J0, I =:= I0 + 1, J =:= J0 - 1}" in new
    old = ":- domain(fd(4)).\np(; X) :- X = 0.\nq(; X) :- p(; X), X < 3.\n"
    new, n, notes = prolog_text(old, ".")
    assert ":- constrained(p(#))." in new and "p(X) :- X #= 0." in new and "q(X) :- p(X), X #< 3." in new
    assert ":- use_module(library(clpfd))." in new
