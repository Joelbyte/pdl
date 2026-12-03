"""The command line (python -m pdl): directives, output formats, and the model of random
stratified programs against clingo's (a stratified program has one answer set: its model)."""
import io
import json
import random
import shutil
import subprocess

import pytest

from pdl import cli
from test_engine import DEVICES, random_program


def run(capsys, *args):
    code = cli.main(list(args))
    out = capsys.readouterr()
    return code, out.out, out.err


def model(capsys, path, *extra):
    code, out, _ = run(capsys, str(path), "--outf=2", *extra)
    assert code == 10
    return set(json.loads(out)["Call"][0]["Witnesses"][0]["Value"])


def clingo_model(path):
    out = subprocess.run(["clingo", str(path), "--outf=2", "-n", "1"], capture_output=True, text=True).stdout
    return set(json.loads(out)["Call"][0]["Witnesses"][0]["Value"])


@pytest.mark.skipif(shutil.which("clingo") is None, reason="clingo not installed")
@pytest.mark.parametrize("device", [d for d in DEVICES if d in ("cpu", "mps")])
@pytest.mark.parametrize("seed", range(25))
def test_same_model_as_clingo(seed, device, tmp_path, capsys):
    rng = random.Random(500 + seed)
    rules = random_program(rng).replace("\\+ e(", "not e(")
    facts = [f"e({rng.randrange(8)},{rng.randrange(8)})." for _ in range(14)] + \
            [f"f({rng.randrange(8)},{rng.randrange(8)})." for _ in range(10)] + \
            [f"g({rng.randrange(8)})." for _ in range(4)]
    f = tmp_path / "p.lp"
    f.write_text("\n".join(facts) + "\n" + rules + "\n")
    assert model(capsys, f, "--device", device) == clingo_model(f)


def test_directives(tmp_path, capsys):
    (tmp_path / "facts.lp").write_text("edge(a,b). edge(b,c). edge(c,d).\n")
    f = tmp_path / "main.lp"
    f.write_text('#include "facts.lp".\n#const src = a.\n#const k = 2.\n'
                 "hop(src, 0).\nhop(Y, N) :- hop(X, M), edge(X, Y), N is M + 1, N <= k.\n"
                 "far :- hop(_, k).\n#show hop/2.\n#show far/0.\n")
    assert model(capsys, f) == {"hop(a,0)", "hop(b,1)", "hop(c,2)", "far"}
    assert model(capsys, f, "-c", "k=1", "-c", "src=b") == {"hop(b,0)", "hop(c,1)", "far"}


def test_text_output_and_exit_code(tmp_path, capsys):
    f = tmp_path / "p.lp"
    f.write_text("p(1). p(2). q(X) :- p(X), X > 1. r :- q(_). s :- not r.\n")
    code, out, _ = run(capsys, str(f), "--device", "cpu")
    lines = out.splitlines()
    assert code == 10
    assert lines[3] == "Answer: 1" and set(lines[4].split()) == {"p(1)", "p(2)", "q(2)", "r"}
    assert "SATISFIABLE" in lines


def test_errors(tmp_path, capsys):
    f = tmp_path / "bad.lp"
    f.write_text("p(X) :- .\n")
    code, _, err = run(capsys, str(f))
    assert code == 1 and "ERROR" in err


def test_constrained_output(tmp_path, capsys):
    f = tmp_path / "timed.lp"
    f.write_text("#domain dbm.\n"
                 "at(l0 ; T, R) :- T = 0, R = 0.\n"
                 "at(l0 ; T, R) :- at(l0 ; T0, R), T >= T0, T - R <= 5.\n"
                 "at(l1 ; T, R) :- at(l0 ; T, R0), R = T, T >= 1.\n"
                 "at(l1 ; T, R) :- at(l1 ; T0, R), T >= T0, T - R <= 3.\n")
    assert model(capsys, f) == {"at(l0;X1,X2|0<=X1<=5,X2=0)", "at(l1;X1,X2|1<=X2<=5,0<=X1-X2<=3)"}
    pts = model(capsys, f, "--points", "0..3")
    assert pts == {"at(l0,0,0)", "at(l0,1,0)", "at(l0,2,0)", "at(l0,3,0)", "at(l1,1,1)", "at(l1,2,1)",
                   "at(l1,2,2)", "at(l1,3,1)", "at(l1,3,2)", "at(l1,3,3)"}


def test_weighted_and_finite_domain_output(tmp_path, capsys):
    f = tmp_path / "w.lp"
    f.write_text("#domain fd(4).\nv(a ; X) :- X <= 1.\n"
                 "w(K ; X, max(V)) :- v(K ; X), V is X + 10.\n")
    assert model(capsys, f) == {"v(a,0)", "v(a,1)", "w(a,0,10)", "w(a,1,11)"}


def test_bare_pdl_at_a_terminal_is_the_toplevel(monkeypatch, capsys):
    # with no files, pdl reads a program from standard input when it is piped (as clingo), but at a
    # terminal it starts the toplevel (as swipl) instead of waiting silently for a program
    calls = []
    monkeypatch.setattr("pdl.repl.main", lambda files, **kw: calls.append(files) or 0)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    assert cli.main(["--device", "cpu"]) == 0 and calls == [[]]
    monkeypatch.setattr("sys.stdin", io.StringIO("p(1). q(X) :- p(X).\n"))
    assert cli.main(["--device", "cpu"]) == 10 and calls == [[]]
    assert "p(1) q(1)" in capsys.readouterr().out
