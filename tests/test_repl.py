"""The interactive toplevel (pdl -i, pdl/repl.py) and its Emacs mode (emacs/pdl-mode.el)."""
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pdl import repl

ROOT = Path(__file__).resolve().parents[1]

TC = """% transitive closure
edge(a, b). edge(b, c). edge(c, d).
path(X, Y) :- edge(X, Y).
path(X, Z) :- path(X, Y), edge(Y, Z).
cost(a, 3). cost(b, 5).
"""
LISTS = "app([], L, L).\napp([H|T], L, [H|R]) :- app(T, L, R).\n"
TIMED = """#domain dbm.
reach(L ; T, R) :- init(L), T = 0, R = 0.
reach(L ; T2, R) :- reach(L ; T1, R), T2 >= T1, T2 <= R + 4.
reach(L2 ; T, R2) :- reach(L1 ; T, R1), tr(L1, L2, G), T >= R1 + G, R2 = T.
init(idle). tr(idle, busy, 2).
"""


def session(tmp_path, goals, files=("tc.lp",)):
    for name, text in (("tc.lp", TC), ("lists.lp", LISTS), ("timed.lp", TIMED),
                       ("bad.lp", "p(1).\n\nq(X) :- p(X), X 2.\n")):
        (tmp_path / name).write_text(text)
    cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        out = io.StringIO()
        repl.main([str(tmp_path / f) for f in files], device="cpu", inp=io.StringIO("\n".join(goals) + "\n"),
                  out=out)
    finally:
        os.chdir(cwd)
    text = out.getvalue()
    blocks = [blk.strip() for blk in text.split("\n?- ")[1:]]   # the output of each goal
    return [b for b in blocks if b != "% halt"]


def test_queries(tmp_path):
    out = session(tmp_path, ["path(a, X).", "path(X, Y), X != a.", "path(a, d).", "path(d, _).",
                             "path(a,\n  X), X = c.", "foo(X)."])
    assert out[0] == "X = b ;\nX = c ;\nX = d."
    assert out[1] == "X = b, Y = c ;\nX = b, Y = d ;\nX = c, Y = d."
    assert out[2:4] == ["true.", "false."]
    assert out[4].endswith("X = c.")                    # (a goal over two lines)
    assert out[5] == "ERROR: Unknown procedure: foo/1"



def test_a_goal_with_its_prompt_and_a_bad_goal(tmp_path):
    # a goal typed (or pasted) with its own ?- is the goal; a goal that does not read is an
    # error, and the shell goes on (it once ended with a traceback)
    out = session(tmp_path, ["?- path(a, X).", "?-path(a, d).", "path(a, (.", "path(a, b) X.", "path(a, b)."])
    assert out[:2] == ["X = b ;\nX = c ;\nX = d.", "true."]
    assert out[2:] == ["ERROR: the clause ended too early", "ERROR: operator expected, got 'X'", "true."]

def test_integer_division_is_no_comment(tmp_path):
    # // divides (it once began a comment here: the rest of the line was lost, and the
    # singleton check saw variables that occur twice once)
    (tmp_path / "half.lp").write_text("n(7).\nhalf(H) :- n(N), H is N // 2.\n")
    out = session(tmp_path, ["X is 7 // 2.", "Y = 1.", "half(H)."], files=("half.lp",))
    assert out == ["X = 3.", "Y = 1.", "H = 3."]


def test_all_solutions_and_aggregates(tmp_path):
    out = session(tmp_path, ["findall(X-Y, path(X, Y), L).", "findall(X, path(X, _), L).",
                             "aggregate_all(count, path(_, _), N).", "aggregate_all(sum(C), cost(_, C), S).",
                             "aggregate_all(max(C), cost(_, C), M).", "aggregate_all(set(f(X)), path(X, _), S).",
                             "forall(edge(X, _), path(X, _)).", "forall(path(X, _), edge(X, c))."])
    assert out == ["L = [a-b, a-c, a-d, b-c, b-d, c-d].", "L = [a, a, a, b, b, c].", "N = 6.", "S = 8.", "M = 5.",
                   "S = [f(a), f(b), f(c)].", "true.", "false."]


def test_changing_the_program(tmp_path):
    out = session(tmp_path, ["assert(edge(d, e)).", "path(a, e).", "retract(edge(d, e)).", "path(a, e).",
                             "[user].", "edge(z, a).", "end_of_file.", "path(z, d).", "listing(edge/2).",
                             "consult(bad).", "path(a, d)."])
    assert out[:4] == ["true.", "true.", "true.", "false."]
    assert "path(z, d)" not in out[5] and out[5] == "true."
    assert out[6].startswith(":- dynamic edge/2.") and "edge(z, a)." in out[6] and "edge(a, b)." in out[6]
    assert out[7].startswith("ERROR: ") and "bad.lp:3: " in out[7]
    assert out[8] == "true."                           # (the program before the failed consult)


def test_demand_and_constraints(tmp_path):
    out = session(tmp_path, ["consult(lists).", "app(X, Y, [1, 2]).", "app([1], [2, 3], L).",
                             "unload_file(lists).", "consult(timed).", "reach(L ; T, R).", "reach(busy ; T, R)."])
    assert "answered on demand" in out[0]
    assert out[1] == "X = [1, 2], Y = [] ;\nX = [1], Y = [2] ;\nX = [], Y = [1, 2]."
    assert out[2] == "L = [1, 2, 3]."
    assert out[5].startswith("L = idle, {") and "L = busy, {" in out[5] and out[5].endswith("}.")
    busy = out[5].split("L = busy, ")[1].rstrip(" ;.")
    assert out[6] == busy + "."                         # (the ground argument bound in the call)


def test_flags_and_information(tmp_path):
    out = session(tmp_path, ["current_prolog_flag(device, D).", "set_prolog_flag(answers, 1).", "path(a, X).",
                             "set_prolog_flag(colour, red).", "statistics.", "check.", "help."])
    assert out[0] == "D = cpu."
    assert out[2].startswith("X = b ;\n% ... 2 more answers")
    assert out[3].startswith("ERROR: set_prolog_flag/2: unknown flag colour")
    assert out[4].startswith("% device cpu") and "path" in out[4]
    assert out[5].startswith("% No undefined predicates")
    assert "consult(File)" in out[6]


def test_statistics_on_demand(tmp_path):
    out = session(tmp_path, ["statistics.", "app(X, Y, [1, 2]).", "statistics."], files=("lists.lp",))
    assert out[0].startswith("% Nothing evaluated yet")
    assert out[2].startswith("% the last query (app(X, Y, [1, 2])) was answered on demand")
    assert "app__ffb" in out[2] and "m__app__ffb" in out[2]


def test_load_program(tmp_path):
    out = session(tmp_path, ["path(a, d).", "assert(edge(z, a)).", "load_program(lists).", "path(a, d).",
                             "app([1], [2], L).", "load_program(bad).", "app([1], [2], L)."])
    assert out[0] == "true."
    assert "lists.lp compiled" in out[2] and "tc.lp unloaded" in out[2] and "1 asserted clause kept" in out[2]
    assert out[3] in ("false.", "ERROR: Unknown procedure: path/2")  # (tc.lp is gone)
    assert out[4] == "L = [1, 2]."
    assert out[5].startswith("ERROR: ") and "bad.lp:3: " in out[5]
    assert out[6] == "L = [1, 2]."                      # (a failed load keeps the program)


def test_profile_flag(tmp_path):
    out = session(tmp_path, ["set_prolog_flag(profile, true).", "path(a, d).", "path(a, b).",
                             "set_prolog_flag(profile, false).", "path(a, c)."])
    assert out[0] == "true."
    first, again = out[1].split("\n"), out[2].split("\n")
    assert first[0] == "true." and first[1].startswith("% ") and " s wall, " in first[1]
    assert "s evaluating the program" in first[1] and "RAM peak" in first[1]
    assert "evaluating" not in again[1]                # (the model was evaluated by the goal before)
    assert out[4] == "true."                           # (off again: no report)


def test_profile_option(tmp_path):
    (tmp_path / "tc.lp").write_text(TC)
    r = subprocess.run([sys.executable, "-m", "pdl", "--profile", "--device", "cpu", "tc.lp"],
                       capture_output=True, text=True, cwd=tmp_path, timeout=120)
    assert "Profile      : " in r.stdout and "s CPU (" in r.stdout


def test_reader():
    assert repl.clause_end("p(1). q") == 4
    assert repl.clause_end("s({1..3}). ") == 9
    assert repl.clause_end("p('a. b') ") is None
    assert repl.clause_end("p(1.5)") is None
    assert repl.goal_vars("p(X, _Y, _), q('Z', X, W)") == ["X", "W"]


def test_command_line(tmp_path):
    (tmp_path / "tc.lp").write_text(TC)
    r = subprocess.run([sys.executable, "-m", "pdl", "-i", "--device", "cpu", "tc.lp"], input="path(a, X).\nhalt.\n",
                       capture_output=True, text=True, cwd=tmp_path, timeout=120)
    assert "X = b ;\nX = c ;\nX = d." in r.stdout


@pytest.mark.skipif(shutil.which("emacs") is None, reason="no emacs")
def test_emacs_mode(tmp_path):
    (tmp_path / "tc.lp").write_text(TC + "% ?- path(X, d).\n%    (answers)\n% ?- cost(b, C).\n")
    script = tmp_path / "drive.el"
    script.write_text(f"""
(add-to-list 'load-path "{ROOT / 'emacs'}")
(require 'pdl-mode)
(setq pdl-program "{sys.executable}")
(setq pdl-program-args '("-m" "pdl" "-i" "--device" "cpu"))
(defun wait-prompt () (let ((p (pdl-process)) (n 0))
  (accept-process-output p 0.3)
  (while (and (< n 300) (not (pdl--at-prompt-p p))) (accept-process-output p 0.1) (setq n (1+ n)))))
(find-file "{tmp_path / 'tc.lp'}")
(princ (format "mode=%s key=%s\\n" major-mode (key-binding (kbd "C-c C-b"))))
(execute-kbd-macro (kbd "C-c C-b"))
(wait-prompt)
(pdl-query "path(a, X)") (wait-prompt)
(goto-char (point-min))
(execute-kbd-macro (kbd "C-c C-e")) (wait-prompt)
(princ (format "next=%s\\n" (buffer-substring-no-properties (point) (line-end-position))))
(execute-kbd-macro (kbd "C-c C-e")) (wait-prompt)
(princ (with-current-buffer pdl-repl-buffer-name (buffer-substring-no-properties (point-min) (point-max))))
(kill-process (pdl-process))
""")
    r = subprocess.run(["emacs", "-Q", "--batch", "-l", str(script)], capture_output=True, text=True,
                       cwd=ROOT, timeout=180, env={**os.environ, "PYTHONPATH": str(ROOT)})
    out = r.stdout
    assert "mode=pdl-mode key=pdl-consult-buffer" in out
    assert "tc.lp compiled, 7 clauses" in out
    assert "?- path(a, X).\nX = b ;\nX = c ;\nX = d." in out
    assert out.count("path(a, X).") == 1                # (no echo of the input)
    assert "?- path(X, d).\nX = a ;\nX = b ;\nX = c." in out   # (C-c C-e: the query on a comment line)
    assert "next=% ?- cost(b, C)." in out and "?- cost(b, C).\nC = 5." in out
    assert out.count("compiled") == 1                   # (not consulted again: unchanged)


def _free_port():
    import socket
    with socket.socket() as k:
        k.bind(("127.0.0.1", 0))
        return k.getsockname()[1]


def _up(port):
    import urllib.request
    try:
        return urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).status
    except OSError:
        return None


def test_web(tmp_path, monkeypatch):
    """web/1 starts pdl web in the background on a port, serving the program's folder (an
    example's: its group); a second web says it runs; web(stop) frees the port."""
    import json
    import urllib.request
    ex = tmp_path / "group" / "tc"
    ex.mkdir(parents=True)
    (ex / "tc.lp").write_text(TC)
    (ex / "notes.md").write_text("notes\n")
    monkeypatch.chdir(tmp_path)
    out = io.StringIO()
    s = repl.Session(out=out, device="cpu")
    top = repl.Toplevel(s, io.StringIO(""))
    repl.consult(s, str(ex / "tc.lp"))
    port = _free_port()
    try:
        top.run(f"web({port})")
        text = out.getvalue()
        assert f"% pdl web: http://127.0.0.1:{port}/#tc/tc.lp" in text and text.rstrip().endswith("true.")
        assert _up(port) == 200
        d = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/programs", timeout=5))
        assert [p["name"] for p in d["programs"]] == ["tc/tc.lp"]
        f = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/files?name=tc/tc.lp", timeout=5))
        assert [x["name"] for x in f["files"]] == ["tc/notes.md"]
        top.run("web")
        assert "% pdl web is already running: " in out.getvalue()
        top.run("web(stop)")
        assert "% pdl web stopped" in out.getvalue() and s.web is None
    finally:
        repl.stop_web(s)
    assert _up(port) is None
    import socket
    with socket.socket() as k:   # (the port is free again: a server binds it, as pdl web does)
        k.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        k.bind(("127.0.0.1", port))
    top.run("web(stop)")
    top.run("web(here)")
    assert out.getvalue().rstrip().endswith("% pdl web is not running\ntrue.\nERROR: web/1: a port, open or stop: here")


def test_web_ends_with_the_toplevel(tmp_path):
    port = _free_port()
    out = session(tmp_path, [f"web({port}).", "path(a, d)."])
    assert out[0].startswith(f"% pdl web: http://127.0.0.1:{port}/#tc.lp") and out[1] == "true."
    assert _up(port) is None   # (halted: stopped)


@pytest.mark.parametrize("where", ["empty", "pdl"])
def test_web_without_a_program_shows_the_examples(tmp_path, monkeypatch, where):
    """With no program consulted, web/1 serves the examples, as pdl web does: from a folder with no
    programs, and from pdl's own folder (whose top has one program, fastfd/, beside examples/)."""
    import json
    import urllib.request
    monkeypatch.chdir(tmp_path if where == "empty" else ROOT)
    out = io.StringIO()
    s = repl.Session(out=out, device="cpu")
    top = repl.Toplevel(s, io.StringIO(""))
    port = _free_port()
    try:
        top.run(f"web({port})")
        assert f"% pdl web: http://127.0.0.1:{port}/\n% (serving the examples; web(stop) stops it)" in out.getvalue()
        d = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/programs", timeout=10))
        names = {p["name"] for p in d["programs"]}
        assert "tour/03_recursion/03_recursion.lp" in names and "games/vaults/vaults.lp" in names
    finally:
        repl.stop_web(s)


def test_web_without_programs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("pdl.web.server.example_roots", lambda here=False: [])   # (installed, no examples anywhere)
    out = io.StringIO()
    top = repl.Toplevel(repl.Session(out=out, device="cpu"), io.StringIO(""))
    top.run("web")
    assert out.getvalue() == f"% no programs in {tmp_path} for pdl web (.lp or .pl files): consult one first, or cd(Dir)\nfalse.\n"


def test_a_dropped_connection_is_no_error(capsys):
    """A browser that drops a connection (a reload, a closed tab) prints nothing in the toplevel's
    terminal; any other error of a request is still shown."""
    from pdl.web.server import Server
    srv = Server(("127.0.0.1", 0), None)
    try:
        for ex in (ConnectionResetError(54, "reset"), BrokenPipeError(32, "pipe")):
            try:
                raise ex
            except OSError:
                srv.handle_error(None, ("127.0.0.1", 1))
        assert capsys.readouterr().err == ""
        try:
            raise ValueError("a real one")
        except ValueError:
            srv.handle_error(None, ("127.0.0.1", 1))
        assert "ValueError: a real one" in capsys.readouterr().err
    finally:
        srv.server_close()
