"""The toplevel in a terminal: pdl's look - PLATO IV's orange on black, in a few intensities
(as the pages in the plato theme: view.js's PLATO, #ff9a1f; docs/plato.md) - and its animations:
the logo lighting up when it starts, a shimmer while a goal is evaluated.

One hue, no other: what must be told apart is told by brightness (variables white-hot, atoms
and numbers pale, punctuation and comments dim) and by a mark - an error's ERROR: is inverse
video, as PLATO wrote in inverse, a warning's Warning: bold.

Only for a person at a terminal: when standard input and output are both terminals, and not
with NO_COLOR set, PDL_COLOR=0, TERM=dumb (or unset: Windows's old consoles - Windows Terminal,
WT_SESSION, gets 24-bit colour), inside Emacs, or on a terminal of fewer than 256 colours. 24-bit colour where the terminal says it has it
(COLORTERM=truecolor or 24bit, or a terminal known for it), else the nearest of xterm's 256.
PDL_NO_ANIM=1: colours, but no animations.
Everything else - pipes, tests, the web pages' sessions - gets the plain text, unchanged,
unless PDL_COLOR asks for colours: PDL_COLOR=1 (or truecolor) or 256 gives them, without
animations and with a plain prompt, also through a pipe - Emacs's pdl-mode sets it (its REPL
buffer shows them: ansi-color). NO_COLOR still wins.

    style = term.Style.detect(sys.stdin, sys.stdout)    # None: plain text
    style.intro(out, version, device)                   # the logo and the banner
    style.paint(line)                                   # a line of output, coloured
    with style.busy(out, device): ...                   # a shimmer while this runs
"""
from __future__ import annotations

import math
import os
import re
import sys
import threading
import time

# the colours: PLATO's orange (view.js's plato theme) from white-hot to a ghost of itself
PLATO = (255, 154, 31)        # the line itself: the prompt, ; and :-, functors, strings, headings
HOT = (255, 243, 220)         # white-hot: variables, true, errors and warnings
HI = (255, 217, 160)          # pale: atoms, numbers, the commands in help
MID = (214, 124, 26)          # punctuation, descriptions in help
LOW = (168, 92, 18)           # comments (% lines), operators, the full stop
DIM, FAINT = (138, 74, 12), (96, 52, 10)   # the continuation prompt, the shimmer at rest; its trough
DEEP, EMBER = (201, 112, 15), (61, 29, 6)  # the logo's foot; a dot not yet lit

# the logo, at double vertical resolution (two pixel rows per line of text: ▀ ▄ █)
LOGO = """\
....................###...###..
....................###...###..
....................###...###..
....................###...###..
#########.....#########...###..
##########...##########...###..
###....###...###....###...###..
###....###...###....###...###..
###....###...###....###...###..
###....###...###....###...###..
##########...##########...#####
#########.....#########....####
###............................
###............................
###............................
###............................""".splitlines()
LOGO_W = max(len(r) for r in LOGO)


def _mix(a, b, t):
    t = min(1.0, max(0.0, t))
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _xterm256(rgb):
    """The nearest colour of xterm's 256 (for terminals without 24-bit colour)."""
    r, g, b = rgb
    if abs(r - g) < 10 and abs(g - b) < 10:   # (a grey: the grey ramp)
        return 16 if r < 8 else 231 if r > 246 else 232 + (r - 8) // 10
    q = lambda v: 0 if v < 48 else 1 if v < 115 else (v - 35) // 40   # noqa: E731
    return 16 + 36 * q(r) + 6 * q(g) + q(b)



def _windows_vt() -> bool:
    """Windows: switch the console's output to read ANSI sequences (Windows 10 and later, as
    Windows Terminal hosts it); elsewhere nothing to do. False if it cannot be switched."""
    if os.name != "nt":
        return True
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-11)                       # (standard output)
        mode = ctypes.c_uint32()
        if not k.GetConsoleMode(h, ctypes.byref(mode)):
            return False
        return bool(k.SetConsoleMode(h, mode.value | 0x0004))   # (ENABLE_VIRTUAL_TERMINAL_PROCESSING)
    except Exception:
        return False

class Style:
    """Colours and animations for a terminal (see the module's docstring)."""

    def __init__(self, truecolor: bool = True, animate: bool = True, plain_prompt: bool = False):
        self.truecolor, self.animate = truecolor, animate
        self.plain_prompt = plain_prompt   # (a program finds the prompt: pdl-mode's comint)

    @classmethod
    def detect(cls, inp=None, out=None) -> "Style | None":
        inp, out = inp or sys.stdin, out or sys.stdout
        env = os.environ
        force = env.get("PDL_COLOR", "").lower()
        if "NO_COLOR" in env or force in ("0", "false", "no", "never", "off"):
            return None
        if force in ("1", "true", "yes", "always", "truecolor", "24bit", "256"):   # (asked for: e.g. Emacs)
            return cls(truecolor=force != "256", animate=False, plain_prompt=True)
        try:
            tty = inp.isatty() and out.isatty()
        except (AttributeError, ValueError):
            tty = False
        if tty and "WT_SESSION" in env and "INSIDE_EMACS" not in env and _windows_vt():   # (Windows Terminal: no TERM, 24-bit colour)
            return cls(truecolor=True, animate=env.get("PDL_NO_ANIM", "") in ("", "0"))
        if not tty or "NO_COLOR" in env or env.get("TERM", "") in ("", "dumb") or "INSIDE_EMACS" in env:
            return None
        true = env.get("COLORTERM", "").lower() in ("truecolor", "24bit") or \
            env.get("TERM_PROGRAM") in ("iTerm.app", "WezTerm", "ghostty", "vscode")
        if not true and "256" not in env.get("TERM", "") and env.get("TERM_PROGRAM") != "Apple_Terminal":
            return None   # (8 or 16 colours: no orange among them - plain)
        return cls(truecolor=true, animate=env.get("PDL_NO_ANIM", "") in ("", "0"))

    # -- colour
    def fg(self, rgb) -> str:
        return f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m" if self.truecolor else f"\x1b[38;5;{_xterm256(rgb)}m"

    def c(self, text, rgb, bold=False, italic=False, inverse=False) -> str:
        """text in a colour (inverse: black on it, as PLATO's inverse mode wrote)."""
        if not text:
            return ""
        on = (("\x1b[1m" if bold else "") + ("\x1b[3m" if italic else "") +
              (self._bg(rgb) + "\x1b[38;5;16m" if inverse else self.fg(rgb)))
        return on + text + "\x1b[0m"

    def prompt(self, p: str) -> str:
        """A prompt for input(): its escapes wrapped in \\001 \\002 (readline counts its width)."""
        wrap = lambda s: "\001" + s + "\002"   # noqa: E731
        if self.plain_prompt:
            return p
        if p.startswith("?-"):
            return wrap("\x1b[1m" + self.fg(PLATO)) + "?-" + wrap("\x1b[0m") + p[2:]
        return wrap(self.fg(DIM)) + p + wrap("\x1b[0m")

    _TOKEN = re.compile(r'("(?:[^"\\]|\\.)*")|(\b\d+(?:\.\d+)?(?:e[+-]?\d+)?\b)|'
                        r'(\b[A-Z_][A-Za-z0-9_]*\b)|(\b[a-z][A-Za-z0-9_]*)(\()?|(:-|\\\+|=<|>=|!=|==|\\=|[=<>]|;)')

    def code(self, s: str) -> str:
        """Terms, clauses and answers: the colours of the web page's source."""
        out, k = [], 0
        for m in self._TOKEN.finditer(s):
            out.append(self.c(s[k:m.start()], MID))
            if m.group(1):
                out.append(self.c(m.group(1), PLATO))           # (a string: the line's own orange)
            elif m.group(2):
                out.append(self.c(m.group(2), HI))
            elif m.group(3):
                out.append(self.c(m.group(3), HOT, bold=True))   # (a variable: the brightest)
            elif m.group(4):
                out.append(self.c(m.group(4), PLATO if m.group(5) else HI) + self.c(m.group(5) or "", MID))
            else:
                out.append(self.c(m.group(6), PLATO if m.group(6) in (":-", ";") else LOW))
            k = m.end()
        out.append(self.c(s[k:], MID))
        return "".join(out)

    def paint(self, line: str) -> str:
        """A line of the toplevel's output, coloured by what it is."""
        if not line:
            return line
        if line.startswith("ERROR:"):   # (inverse: an error tells itself apart without a second hue)
            return self.c("ERROR:", PLATO, bold=True, inverse=True) + self.c(line[6:], HOT)
        if line.startswith("Warning:"):
            return self.c("Warning:", HOT, bold=True) + self.c(line[8:], HI)
        if line in ("true.", "false."):
            return self.c(line[:-1], HOT if line == "true." else PLATO, bold=True) + self.c(".", LOW)
        if line.lstrip().startswith("%"):
            return self.c(line, LOW)   # (upright: PLATO had no italics - dim tells a comment apart)
        tail = ""
        if line.endswith(" ;"):
            line, tail = line[:-2], self.c(" ;", PLATO, bold=True)
        elif line.endswith("."):
            line, tail = line[:-1], self.c(".", LOW)
        return self.code(line) + tail

    def help(self, text: str) -> str:
        """help/0: commands in the glow, their descriptions softer."""
        out = []
        for ln in text.splitlines():
            m = re.match(r"^(  )(\S.*?)(\s{2,})(.*)$", ln)
            if m:
                out.append(m.group(1) + self.c(m.group(2), HI) + m.group(3) + self.c(m.group(4), MID))
            elif ln.startswith("  ") and ln.strip():
                out.append(self.c(ln, HI) if ln.strip()[0].isalpha() and "(" in ln and not ln.strip()[0].isupper()
                           else self.c(ln, MID))
            else:
                out.append(self.c(ln, PLATO, bold=True) if ln.endswith(":") else self.c(ln, LOW))
        return "\n".join(out)

    # -- the start: the logo lights up (left to right, white-hot, cooling to the plasma's
    # orange), the banner is typed out beside it
    def _logo_colour(self, x, y, t):
        """A logo pixel's colour at time t (seconds), None while it is dark."""
        final = _mix(HI, DEEP, (y / (len(LOGO) - 1)) ** 1.2)   # (gold at the top, deep orange below)
        p = t * 90 - x * 2.0 - y * 0.5                             # (the front: ~45 columns a second)
        if p < 0:
            return None
        if p < 1.5:
            return _mix(EMBER, HOT, p / 1.5)
        return _mix(HOT, final, (p - 1.5) / 7)

    def _logo_lines(self, t, flicker=0.0):
        rows = len(LOGO) // 2
        lines = []
        for r in range(rows):
            s = []
            for x in range(LOGO_W):
                top = x < len(LOGO[2 * r]) and LOGO[2 * r][x] == "#"
                bot = x < len(LOGO[2 * r + 1]) and LOGO[2 * r + 1][x] == "#"
                ct = self._logo_colour(x, 2 * r, t) if top else None
                cb = self._logo_colour(x, 2 * r + 1, t) if bot else None
                if flicker and (ct or cb):
                    k = 1 + flicker * math.sin(37 * x + 11 * r + 90 * t)
                    ct = ct and tuple(min(255, round(v * k)) for v in ct)
                    cb = cb and tuple(min(255, round(v * k)) for v in cb)
                if ct and cb:
                    s.append(self.fg(ct) + ("█" if ct == cb else self._bg(cb) + "▀") + "\x1b[0m")
                elif ct:
                    s.append(self.fg(ct) + "▀\x1b[0m")
                elif cb:
                    s.append(self.fg(cb) + "▄\x1b[0m")
                else:
                    s.append(" ")
            lines.append("".join(s))
        return lines

    def _bg(self, rgb) -> str:
        return f"\x1b[48;2;{rgb[0]};{rgb[1]};{rgb[2]}m" if self.truecolor else f"\x1b[48;5;{_xterm256(rgb)}m"

    def intro(self, out, version: str, device: str, width: int | None = None):
        """The banner: the logo and, beside it, what this is - animated if it may be."""
        try:
            width = width or int(os.environ.get("COLUMNS") or 0) or os.get_terminal_size(out.fileno()).columns or 80
        except (OSError, ValueError, AttributeError):   # (a pipe, no COLUMNS)
            width = 80
        side = [self.c("PLATO Datalog", HI, bold=True) + self.c(f"  {version}", LOW),
                self.c("device ", LOW) + self.c(device, HI, bold=True) +
                self.c("  ·  sets at a time, on tensors", LOW),
                self.c("the built-in commands: ", LOW) + self.c("?- ", PLATO, bold=True) + self.c("help.", HI)]
        plain = ["PLATO Datalog  " + version, f"device {device}  ·  sets at a time, on tensors",
                 "the built-in commands: ?- help."]
        rows = len(LOGO) // 2
        if width < LOGO_W + 8 + max(len(p) for p in plain):   # (narrow: no logo)
            out.write("\n".join(side) + "\n\n")
            out.flush()
            return
        at = [rows // 2 - 2, rows // 2 - 1, rows // 2 + 1]   # (the side lines: beside the letters' middle)
        pad = "  " + " " * 4

        def frame(t, typed):
            lines = self._logo_lines(t, flicker=0.25 * max(0.0, 1 - t / 0.5) if self.animate else 0)
            for i, r in enumerate(at):
                if typed[i]:
                    lines[r] += pad + typed[i]
            return lines

        if not self.animate:
            out.write("\n" + "\n".join("  " + ln for ln in frame(9.0, side)) + "\n\n")
            out.flush()
            return
        with _quiet_input():
            out.write("\x1b[?25l\n" + "\n" * rows)   # (no cursor; room for the logo)
            try:
                t0 = time.perf_counter()
                end = 0.85   # (the logo lit)
                while True:
                    t = time.perf_counter() - t0
                    self._draw(out, ["  " + ln for ln in frame(min(t, end), ["", "", ""])], rows)
                    if t >= end:
                        break
                    time.sleep(1 / 60)
                # the banner, typed as a PLATO terminal drew text: a character at a time
                n = [0, 0, 0]
                while n != [len(p) for p in plain]:
                    for i in range(3):
                        if n[i] < len(plain[i]) and (i == 0 or n[i - 1] > 6):
                            n[i] = min(len(plain[i]), n[i] + 3)
                    typed = [self._typed(side[i], plain[i], n[i]) for i in range(3)]
                    self._draw(out, ["  " + ln for ln in frame(end, typed)], rows)
                    time.sleep(1 / 120)
                self._draw(out, ["  " + ln for ln in frame(end, side)], rows)
                out.write("\n")
            finally:
                out.write("\x1b[0m\x1b[?25h")
                out.flush()

    def _typed(self, styled: str, plain: str, n: int) -> str:
        """The first n characters of a styled line, the newest one glowing (a cursor of light)."""
        if n >= len(plain):
            return styled
        k = vis = 0   # (walk the styled text, skipping escapes, to the n-th visible character)
        while k < len(styled) and vis < n:
            if styled[k] == "\x1b":
                k = styled.index("m", k) + 1
                continue
            k += 1
            vis += 1
        return styled[:k] + "\x1b[0m" + self.c("▌", HOT)

    @staticmethod
    def _draw(out, lines, rows):
        out.write(f"\x1b[{rows}F" + "".join("\x1b[2K" + ln + "\n" for ln in lines))
        out.flush()

    # -- while a goal runs: after a moment, a line of light sweeping over "evaluating"
    def busy(self, out, device: str):
        return _Busy(self, out, device) if self.animate else _Nothing()


class _Nothing:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def stop(self):
        pass


class _Busy:
    """A shimmer on one line while a goal runs (from 0.3 s on); stop() wipes it - before any
    output (Session.say calls it), so answers never mix with it."""
    DELAY = 0.3

    def __init__(self, style: Style, out, device: str):
        self.style, self.out, self.device = style, out, device
        self.done = threading.Event()
        self.lock = threading.Lock()
        self.shown = False
        self.thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self):
        self.t0 = time.perf_counter()
        self.thread.start()
        return self

    def __exit__(self, *a):
        self.stop()
        return False

    def stop(self):
        with self.lock:
            if self.done.is_set():
                return
            self.done.set()
            if self.shown:
                self.out.write("\r\x1b[2K\x1b[?25h")
                self.out.flush()

    def _run(self):
        if self.done.wait(self.DELAY):
            return
        word, st = "evaluating", self.style
        while not self.done.is_set():
            t = time.perf_counter() - self.t0
            head = (t * 14) % (len(word) + 8) - 4   # (the light's place, sweeping, then a pause)
            s = "".join(st.c(ch, _mix(FAINT, HOT, max(0.0, 1 - abs(i - head) / 2.5) ** 1.5) if abs(i - head) < 2.5
                              else DIM) for i, ch in enumerate(word))
            dots = "".join(st.c("•", _mix(EMBER, PLATO, 0.5 + 0.5 * math.sin(t * 6 - i * 0.9))) for i in range(3))
            line = f"  {dots}  {s}  " + st.c(f"{t:4.1f} s", DIM) + st.c(f"  on {self.device}", DIM)
            with self.lock:
                if self.done.is_set():
                    return
                self.out.write("\x1b[?25l\r\x1b[2K" + line)
                self.out.flush()
                self.shown = True
            self.done.wait(1 / 30)


class _quiet_input:
    """No echo (and no line buffering) of what is typed during an animation; the keys stay
    queued for the prompt that follows."""

    def __enter__(self):
        self.saved = None
        try:
            import termios
            fd = sys.stdin.fileno()
            self.saved = termios.tcgetattr(fd)
            new = termios.tcgetattr(fd)
            new[3] &= ~(termios.ECHO | termios.ICANON)
            termios.tcsetattr(fd, termios.TCSANOW, new)
        except Exception:   # (not a terminal we can set: never mind)
            self.saved = None
        return self

    def __exit__(self, *a):
        if self.saved is not None:
            import termios
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSANOW, self.saved)
        return False
