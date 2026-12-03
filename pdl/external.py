"""External predicates: relations computed by Python - a neural network, a language model, any
function - and used by rules like any other relation (neurosymbolic programming: the logic
decides what may be asked and what follows; the model answers).

A program declares an external predicate with its mode, and names the Python file that
implements it:

    :- use_python('llm_external.py').        % (read with the program: pdl/program.py)
    :- external chat(+, -).                  % chat(+Messages, -Reply)
    :- external choose(+, +, -, -float).     % choose(+Messages, +Options, -Option, -P)

    reply(R) :- heard(L), chat([system("You are Brannoc."), user(L)], R).

A `+` argument must be bound when the predicate is called; the `-` arguments are what it
gives. An argument may name its type (+atom, -float, ...: int, float, number, atom, string,
list, term); a float one is stored as a float - a probability summed by a sum head. The Python function takes the + arguments (in order) and yields a tuple of the -
arguments per solution - none: the call fails; several: a relation, not a function:

    from pdl.external import external

    @external("chat/2")
    def chat(messages):
        yield (model.reply(messages),)

    @external("choose/4", batch=True)        # every distinct input of a rule's evaluation at once
    def choose(calls):
        return [[(o, p) for o, p in model.rank(msgs, opts)] for msgs, opts in calls]

As in DeepProbLog's neural predicates (Manhaeve et al. 2018) and Scallop's foreign predicates
(Li et al. 2023), a model's belief is a relation over a domain the logic gives, the belief its
last argument: choose/4 yields each option with its probability, and the program's
sum-product heads (`:- table p(_, sum)`, `P is P1 * P2`) combine probabilities as exact
inference does - on the dense path when the domain is a table.

An external is a function of its inputs: the engine calls it once per distinct input of a
rule's evaluation (batch=True: all of them in one call, for a model's batched forward pass)
and remembers the answers for the engine's life (cache=False: asks again every time). Values
cross as Python's: integers, floats, a list as a list, an atom as Atom (a str), a string as
a plain str, a compound term as Term(name, args); back, a str is a string, an Atom an atom
(an atom given back as it came stays the atom it was), a list a list, a Term a term.

A long external (a search) reads the calling run's deadline with deadline() and stops when it
has passed: a run cut by a time limit, or stopped (pdl web cancels a run whose input changed),
does not wait for it.

What a function needs for its whole life - a model's weights - it keeps with resident(key,
make): made once per process, in the background if asked, and shared by every program that
loads a file asking for it (each character of a game, each feature: the same model, other
contexts).
"""
from __future__ import annotations

import importlib.util
import itertools
import sys
import threading
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path

MAX_SOLUTIONS = 1 << 24


class ExternalError(ValueError):
    """An external predicate declared but not implemented, or implemented wrongly."""


class Atom(str):
    """An atom, as Python sees it: a str (given back as it came, it stays an atom)."""
    __slots__ = ()

    def __repr__(self):
        return f"Atom({str.__repr__(self)})"


@dataclass(frozen=True)
class Term:
    """A compound term other than a list: its name and arguments (Python values)."""
    name: str
    args: tuple


@dataclass
class External:
    """A Python implementation: the function, whether it takes every input at once, whether
    its answers are remembered."""
    fn: object
    batch: bool = False
    cache: bool = True


REGISTRY: dict = {}   # (name, arity) -> External: what @external registered (process-wide)
CURRENT = threading.local()   # (the engine calling an external now, in this thread: see deadline())


def deadline():
    """The deadline of the run calling this external (a time.perf_counter() value), as it is
    now - a long external (a search) checks it and stops when it has passed - or None."""
    e = getattr(CURRENT, "engine", None)
    if e is None:
        return None
    return 0.0 if getattr(e, "stop", False) else getattr(e, "deadline", None)


def external(indicator: str, *, batch: bool = False, cache: bool = True):
    """Register the decorated function as the external predicate Name/Arity."""
    name, _, arity = indicator.rpartition("/")
    if not name or not arity.isdigit():
        raise ExternalError(f"external: Name/Arity expected, got {indicator!r}")

    def deco(fn):
        REGISTRY[(name, int(arity))] = External(fn, batch, cache)
        return fn
    return deco


_RESIDENT: dict = {}   # key -> Future: what resident() keeps (process-wide)
_RESIDENT_LOCK = threading.Lock()


def resident(key, make, wait: bool = True):
    """An object kept for the process's life, made once - a model loaded once and shared by
    every program, every character and every engine that asks for it by the same key (its
    file's module reloaded or not). wait=False starts making it in the background and returns
    at once (a file can begin loading its model when it is read, before the first call)."""
    with _RESIDENT_LOCK:
        fut = _RESIDENT.get(key)
        if fut is None:
            fut = _RESIDENT[key] = Future()
            if sys.platform == "emscripten":   # (a browser: no threads - made here and now)
                _make(fut, make)
            else:
                threading.Thread(target=_make, args=(fut, make), daemon=True, name=f"resident {key}").start()
    return fut.result() if wait else None


def _make(fut, make):
    try:
        fut.set_result(make())
    except BaseException as x:   # (asked again: the error again)
        fut.set_exception(x)


_LOADED: dict = {}   # path -> (mtime, module)


def load_python(path) -> None:
    """Import a Python file that registers external predicates (again if it changed)."""
    p = Path(path).resolve()
    if not p.exists():
        raise ExternalError(f"use_python: no file {p}")
    mtime = p.stat().st_mtime
    got = _LOADED.get(str(p))
    if got and got[0] == mtime:
        return
    name = f"pdl_external_{abs(hash(str(p)))}"
    spec = importlib.util.spec_from_file_location(name, p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    if str(p.parent) not in sys.path:
        sys.path.insert(0, str(p.parent))   # (its own imports beside it)
    spec.loader.exec_module(mod)
    _LOADED[str(p)] = (mtime, mod)


# ---------------------------------------------------------------- values across
def to_python(v):
    """A pdl value as Python sees it."""
    from .parser import NIL, Compound, String
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, String):
        return v.text
    if isinstance(v, str):
        return Atom(v)
    if v == NIL:
        return []
    if isinstance(v, Compound):
        if v.functor == "[|]" and len(v.args) == 2:
            out = []
            while isinstance(v, Compound) and v.functor == "[|]" and len(v.args) == 2:
                out.append(to_python(v.args[0]))
                v = v.args[1]
            if v == NIL:
                return out
            return Term("[|]", (out[-1], to_python(v)))   # (a partial list: rare)
        return Term(v.functor, tuple(to_python(a) for a in v.args))
    return v


def from_python(x):
    """A Python value as a pdl value."""
    from .parser import NIL, Compound, String
    if isinstance(x, Atom):
        return str(x)
    if isinstance(x, str):
        return String(x)
    if isinstance(x, bool):
        return str(x).lower()
    if isinstance(x, (int, float)):
        return x
    if isinstance(x, (list, tuple)) and not isinstance(x, Term):
        tail = NIL
        for y in reversed(x):
            tail = Compound("[|]", (from_python(y), tail))
        return tail
    if isinstance(x, Term):
        return Compound(x.name, tuple(from_python(a) for a in x.args))
    try:   # (a numpy number)
        import numpy as np
        if isinstance(x, np.generic):
            return x.item()
    except ImportError:
        pass
    raise ExternalError(f"an external gave {x!r} ({type(x).__name__}): not a value of the language")


# ---------------------------------------------------------------- calling
def implementation(name: str, arity: int) -> External:
    ext = REGISTRY.get((name, arity))
    if ext is None:
        raise ExternalError(f"{name}/{arity} is declared external, but no Python implements it "
                            f"(load the file that does with :- use_python('file.py'))")
    return ext


def call(name: str, modes: frozenset, arity: int, inputs: list, memo: dict | None = None,
         floats: frozenset = frozenset()) -> list:
    """The solutions of name/arity for each input (a list of the + arguments' pdl values):
    per input, a list of full tuples (every argument, the inputs as given). floats: the
    arguments declared float (-float), given back as floats."""
    ext = implementation(name, arity)
    ins = sorted(modes)
    outs = [i for i in range(arity) if i not in modes]
    todo = [k for k, x in enumerate(inputs) if memo is None or not ext.cache or (name, arity, tuple(x)) not in memo]
    got = {}
    if todo:
        args = [tuple(to_python(v) for v in inputs[k]) for k in todo]
        if ext.batch:
            res = list(ext.fn(args))
            if len(res) != len(args):
                raise ExternalError(f"{name}/{arity}: batch=True must give one list of solutions per input "
                                    f"({len(args)} inputs, {len(res)} answers)")
        else:
            res = [list(itertools.islice(ext.fn(*a), MAX_SOLUTIONS + 1)) for a in args]
        for k, sols in zip(todo, res):
            sols = list(sols)
            if len(sols) > MAX_SOLUTIONS:
                raise ExternalError(f"{name}/{arity}: more than {MAX_SOLUTIONS} solutions for one call")
            conv = []
            for s in sols:
                s = tuple(s) if isinstance(s, (tuple, list)) else (s,)
                if len(s) != len(outs):
                    raise ExternalError(f"{name}/{arity}: a solution must give {len(outs)} value(s) "
                                        f"(its - arguments), got {s!r}")
                conv.append(tuple(float(v) if i in floats and isinstance(v, (int, float)) else from_python(v)
                                  for i, v in zip(outs, s)))
            got[k] = conv
            if memo is not None and ext.cache:
                memo[(name, arity, tuple(inputs[k]))] = conv
    out = []
    for k, x in enumerate(inputs):
        sols = got[k] if k in got else memo[(name, arity, tuple(x))]
        full = []
        for s in sols:
            row = [None] * arity
            for i, v in zip(ins, x):
                row[i] = v
            for i, v in zip(outs, s):
                row[i] = v
            full.append(tuple(row))
        out.append(full)
    return out


