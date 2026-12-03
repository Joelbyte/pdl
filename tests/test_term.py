"""The toplevel's look in a terminal (pdl/term.py): colours that change no text, plain output
everywhere else, and animations that leave nothing behind."""
import io
import re
import time

from pdl import term
from pdl.repl import HELP

ESC = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|[\x01\x02]")


def plain(s):
    return ESC.sub("", s)


def test_not_a_terminal_is_plain():
    assert term.Style.detect(io.StringIO(), io.StringIO()) is None


def test_no_color_is_plain(monkeypatch):
    class Tty(io.StringIO):
        def isatty(self):
            return True
    monkeypatch.setenv("TERM", "xterm-256color")
    assert term.Style.detect(Tty(), Tty()) is not None
    monkeypatch.setenv("NO_COLOR", "1")
    assert term.Style.detect(Tty(), Tty()) is None
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setenv("TERM", "dumb")
    assert term.Style.detect(Tty(), Tty()) is None


def test_paint_changes_no_text():
    for truecolor in (True, False):
        st = term.Style(truecolor=truecolor, animate=False)
        for line in ["X = b ;", 'X = [1,2,3], Y = "a b", Z = f(a, 2.5).', "true.", "false.",
                     "ERROR: tc.lp:3: unsafe rule", "Warning: x", "% 0.01 seconds", "edge(a, b, 2).",
                     "path(X, Z) :- edge(X, Y), \\+ path(Y, Z).", "", "N = -3.5e-07."]:
            assert plain(st.paint(line)) == line
        assert plain(st.help(HELP)) == HELP


def test_prompt_escapes_are_hidden_from_readline():
    st = term.Style()
    p = st.prompt("?- ")
    assert plain(p) == "?- "
    assert all(seg.startswith("\x1b") for seg in re.findall(r"\x01(.*?)\x02", p))
    assert "\x1b" not in re.sub(r"\x01.*?\x02", "", p)


def test_intro_without_animation():
    out = io.StringIO()
    term.Style(animate=False).intro(out, "9.9", "cpu", width=120)
    text = plain(out.getvalue())
    assert "PLATO Datalog  9.9" in text and "device cpu" in text and "?- help." in text
    assert "█" in text or "▀" in text
    out = io.StringIO()   # (a narrow terminal: no logo)
    term.Style(animate=False).intro(out, "9.9", "cpu", width=40)
    assert "█" not in out.getvalue() and "PLATO Datalog" in plain(out.getvalue())


def test_busy_wipes_itself():
    out = io.StringIO()
    st = term.Style()
    term._Busy.DELAY = 0.01
    with st.busy(out, "cpu") as b:
        time.sleep(0.15)
        b.stop()
        drawn = out.getvalue()
    assert "evaluating" in plain(drawn).replace("\r", "")
    assert drawn.endswith("\r\x1b[2K\x1b[?25h")
    out = io.StringIO()   # (a quick goal: nothing at all)
    term._Busy.DELAY = 0.3
    with st.busy(out, "cpu"):
        pass
    assert out.getvalue() == ""


def test_pdl_color_without_a_terminal(monkeypatch):
    """PDL_COLOR (Emacs's pdl-mode sets it): colours through a pipe, no animations, a plain prompt."""
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("PDL_COLOR", "truecolor")
    st = term.Style.detect(io.StringIO(), io.StringIO())
    assert st is not None and st.truecolor and not st.animate
    assert st.prompt("?- ") == "?- " and st.prompt("|    ") == "|    "
    monkeypatch.setenv("PDL_COLOR", "256")
    assert not term.Style.detect(io.StringIO(), io.StringIO()).truecolor
    monkeypatch.setenv("NO_COLOR", "")
    assert term.Style.detect(io.StringIO(), io.StringIO()) is None


def test_one_orange(monkeypatch):
    """PLATO's look: every colour is of one orange family (r >= g >= b, warm), in 24 bits and in
    xterm's 256; an error is marked by inverse video, not by a second hue."""
    lines = ['X = b, Y = f(a, "s", 2.5) ;', "true.", "false.", "ERROR: Unknown procedure: foo/1",
             "Warning: x", "% 0.01 seconds", "path(X, Z) :- edge(X, Y), \\+ path(Y, Z)."]
    st = term.Style(truecolor=True, animate=False)
    text = "".join(st.paint(x) for x in lines) + st.help(HELP) + st.prompt("?- ") + st.prompt("|    ")
    rgbs = {tuple(map(int, m)) for m in re.findall(r"\x1b\[[34]8;2;(\d+);(\d+);(\d+)m", text)}
    assert rgbs and all(r >= g >= b and r >= 96 for r, g, b in rgbs), rgbs
    assert "\x1b[48;2;" in st.paint("ERROR: x") and "\x1b[48;" not in st.paint("Warning: x")
    st256 = term.Style(truecolor=False, animate=False)
    codes = {int(c) for c in re.findall(r"\x1b\[[34]8;5;(\d+)m", "".join(st256.paint(x) for x in lines))}
    orange = {16, 94, 130, 166, 172, 178, 202, 208, 214, 215, 216, 220, 222, 223, 224, 230}
    assert codes and codes <= orange, codes - orange


def test_plain_unless_the_terminal_has_the_colours(monkeypatch):
    class Tty(io.StringIO):
        def isatty(self):
            return True
    for v in ("NO_COLOR", "PDL_COLOR", "COLORTERM", "TERM_PROGRAM", "INSIDE_EMACS"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    st = term.Style.detect(Tty(), Tty())
    assert st is not None and not st.truecolor
    monkeypatch.setenv("COLORTERM", "truecolor")
    assert term.Style.detect(Tty(), Tty()).truecolor
    monkeypatch.setenv("PDL_COLOR", "0")                 # (asked for none)
    assert term.Style.detect(Tty(), Tty()) is None
    monkeypatch.delenv("PDL_COLOR")
    monkeypatch.delenv("COLORTERM")
    monkeypatch.setenv("TERM", "xterm")                  # (16 colours: no orange)
    assert term.Style.detect(Tty(), Tty()) is None
    monkeypatch.delenv("TERM")                           # (Windows's consoles set no TERM)
    assert term.Style.detect(Tty(), Tty()) is None
