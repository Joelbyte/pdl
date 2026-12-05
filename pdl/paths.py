"""Which path evaluates a stratum: one choice per stratum and run, made in one place.

The paths:
  tuple    a tuple at a time - in Rust (pdl/core.py) where it can, else in Python (pdl/small.py):
           a game's step, Prolog-like recursion, relations of a few rows, where an array
           operation's fixed cost is everything
  tensor   semi-naive iterations on arrays (NumPy / torch; on a GPU, the program's device - its
           small strata placed on the CPU, its loops resident on the GPU): large parallel work
  gpu      the same, said for the GPU: never the tuple path
Strata of weighted sums, constraints or aggregates the tuple path does not take keep their own
evaluators whatever is asked.

The choice, first that applies:
  PDL_PATH=tuple|tensor|gpu|auto     for every stratum (tests, measurements)
  %! path tuple|tensor|gpu  p/2, q   the strata of those predicates (a hint at the top of a file)
  %! path tuple|tensor|gpu|auto      the program's other strata
  %! realtime                        latency first: as `%! path tuple` (and no GPU round trips)
  auto                               the cheaper path, by a cost model (Costs): a prior per path
                                     (a fixed cost per rule, a cost per row), replaced by what the
                                     stratum's runs measured, the other path tried again now and
                                     then while its estimate is close
A hint the path cannot follow (the tuple path and a recursive sum with two atoms of its stratum in
one rule, say: pdl/core_ir.py:why_not) falls back to tensors;
Engine.stats says, per stratum, which path ran it and why (StratumStats.path, .why)."""
from __future__ import annotations

import os
import re

PATHS = ("auto", "tuple", "tensor", "gpu")
HINT = re.compile(r"^%!\s*(path|realtime)\b[ \t]*([^\n]*)$", re.M)


def scan(text: str) -> tuple:
    """The path hints of a program's text: (("path", name, (pred, ...)), ("realtime",)...).
    Raises ValueError for a path name it does not know."""
    out = []
    for kind, rest in HINT.findall(text):
        if kind == "realtime":
            out.append(("realtime",))
            continue
        words = rest.split("%")[0].replace(",", " ").split()
        if not words:
            raise ValueError("%! path: which path? (auto, tuple, tensor, gpu)")
        if words[0] not in PATHS:
            raise ValueError(f"%! path {words[0]}: no such path (auto, tuple, tensor, gpu)")
        out.append(("path", words[0], tuple(words[1:])))
    return tuple(out)


def _matches(item: str, pred: str, arity) -> bool:
    """Does a hint's item (name, or name/arity) name the engine's predicate pred (a name with
    several arities is name/arity there)?"""
    name, _, n = item.partition("/")
    base, _, own = pred.partition("/")
    if base != name:
        return False
    if not n:
        return True
    return (own or str(arity)) == n


class Policy:
    """The path hints an engine was given (Engine.paths): what each stratum is asked to use."""

    def __init__(self):
        self.env = os.environ.get("PDL_PATH") or None   # (read once, as the engine is made)
        if self.env is not None and self.env not in PATHS:
            raise ValueError(f"PDL_PATH={self.env}: no such path (auto, tuple, tensor, gpu)")
        self.default = None      # (the program's: "%! path X" without predicates)
        self.per = []            # [(item, path)]: per predicate
        self.realtime = False
        self._memo = {}

    def add(self, hints):
        for h in hints:
            if h[0] == "realtime":
                self.realtime = True
            elif h[2]:
                self.per += [(item, h[1]) for item in h[2]]
            else:
                self.default = h[1]
        self._memo = {}

    def of(self, scc, arity) -> tuple[str, str]:
        """(path, why) asked for a stratum."""
        if self.env is not None:
            return self.env, "PDL_PATH"
        key = frozenset(scc)
        got = self._memo.get(key)
        if got is None:
            got = None
            for item, path in self.per:
                if any(_matches(item, p, arity.get(p)) for p in scc):
                    got = (path, f"%! path {path} {item}")
                    break
            if got is None:
                if self.default is not None:
                    got = (self.default, f"%! path {self.default}")
                elif self.realtime:
                    got = ("tuple", "%! realtime")
                else:
                    got = ("auto", "auto")
            self._memo[key] = got
        return got


# ----------------------------------------------------------------------------- the cost model
# Priors (seconds): a fixed cost per rule and a cost per row of the relations a stratum reads
# and writes, natively. Rough on purpose: measured runs replace them. (A tensor rule is dozens
# of array operations, ~0.15 ms on the CPU whatever the rows; a rule in Rust a few microseconds;
# in Python's small path tens of microseconds, and microseconds per row.)
PRIOR = {"tensor": (150e-6, 1e-6), "rust": (3e-6, 0.3e-6), "python": (30e-6, 4e-6)}
RETRY = 64        # runs on one path before the other is tried again (if its estimate is close: a
                  # switch gives the rows in another order, and a page sends them again)
CLOSE = 4.0       # (close: within this factor)


class Costs:
    """A stratum's measured costs per path: seconds per run (the cheap recent ones) at the
    rows it had then; an estimate scales with the rows now. A path's first run is cold (it
    copies and indexes what later runs find ready): measured again before it counts."""
    __slots__ = ("seen", "runs", "wait", "est")

    def __init__(self):
        self.est = None
        self.seen = {}   # path -> (seconds, rows, runs measured)
        self.runs = 0    # (on the chosen path since the other was last tried)
        self.wait = 0    # (runs to stay off the tuple path: it ran over its budget)

    def note(self, path: str, seconds: float, rows: int):
        old = self.seen.get(path)
        n = 1 if old is None else old[2] + 1
        if old is not None and old[2] > 1:   # (the cold first run is replaced; then the cheap runs
            seconds = min(seconds, 1.25 * old[0])   # count: a slow one - a collection, a cold cache -
                                                    # raises the estimate a quarter at most)
        self.seen[path] = (seconds, rows, n)

    def estimate(self, path: str, kind: str, nrules: int, rows: int, copy: int) -> float:
        """Seconds a run on path would take: as measured, scaled by the rows now; else the
        prior - for the tuple path, the rows it copies (copy: the relations it reads are kept
        indexed from run to run, and a probe touches few rows), for tensors all of them."""
        got = self.seen.get(path)
        if got is not None:
            return got[0] * max(1.0, rows / max(got[1], 1))
        fixed, per = PRIOR[kind]
        return fixed * nrules + per * (copy if path == "tuple" else rows)

    def choose(self, kind: str, nrules: int, rows: int, copy: int) -> tuple[str, str]:
        """auto: "tuple" or "tensor" (kind: the tuple path's, "rust" or "python"), and why.
        rows: all the rows the stratum reads and writes; copy: those the tuple path would copy.
        The prior picks the first path; the other is tried once; then the measured one wins,
        the other tried again every RETRY runs while it is close."""
        if self.wait > 0:
            self.wait -= 1
            return "tensor", "auto: the tuple path ran over its budget"
        t = self.estimate("tuple", kind, nrules, rows, copy)
        a = self.estimate("tensor", "tensor", nrules, rows, copy)
        best, other = ("tuple", "tensor") if t <= a else ("tensor", "tuple")
        self.est = (t, a)   # (the estimates: Engine.stats says only why, briefly)
        for p, e, o in (("tuple", t, a), ("tensor", a, t)):
            got = self.seen.get(p)
            if got is not None and got[2] == 1 and e < CLOSE * o:
                return p, "auto: measured again, its first run was cold"
        if self.seen and other not in self.seen:
            return other, "auto: tried once"
        self.runs += 1
        if self.runs > RETRY and max(t, a) < CLOSE * min(t, a):
            self.runs = 0
            return other, "auto: tried again"
        return best, "auto: the cheaper"
