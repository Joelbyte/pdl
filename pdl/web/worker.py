"""A program beside a view in a process of its own (pdl web): a talking character's engine -
seconds of Python to build, a gigabyte of tables, a run each time it is spoken to - lives in a
worker process, on a core of its own, and the server holds an EngineProxy in its place.

The proxy offers what the server does with a program's engine (pdl/web/server.py: _build_sub,
_give, _sync, _advance, _restart): arity, set_facts, tuples, run, carry, set_from (the view's
rows given to it), version (a fingerprint of a relation: has it changed?), advance (the steps of
a deferred run, the loop done in the worker), restart, asks (does it call a model?). Each call is
one message over a pipe; rows cross as tuples of pdl values.

Live workers are capped (PDL_WORKERS, default 4: two pages' characters): a new one beyond it
closes the one least recently used - its owner (the server's sub) is told, and builds it again if
it is ever needed. A worker ends with its proxy (garbage collected, or the server's exit)."""
from __future__ import annotations

import multiprocessing
import os
import threading
import time
import weakref

_LIVE: list = []                      # (proxies alive, least recently used first)
_LIVE_LOCK = threading.Lock()


def _cap() -> int:
    try:
        return max(1, int(os.environ.get("PDL_WORKERS", "4")))
    except ValueError:
        return 4


def _fingerprint(e, p):
    """A relation's rows as a value that changes when they do (sets: in any order)."""
    if p not in e.arity:
        return None
    rows = e.tuples(p)
    return (len(rows), hash(frozenset(map(repr, rows))))


def _serve(conn, text, device, negatives, domain):
    """(the worker) Build the engine, run it once (its strata planned), then answer messages."""
    from ..engine import Engine
    from ..parser import parse
    from ..program import maybe_directives

    def build():
        e = Engine(text if maybe_directives(text) else parse(text), device=device, negatives=negatives, **domain)
        e.run()
        return e

    try:
        e = build()
        asks = any(getattr(lit, "modes", None) is not None for r in e.rules for lit in r.body)
        conn.send(("ok", (dict(e.arity), asks)))
    except Exception as x:   # (it could not be built: the server goes on without it)
        conn.send(("error", f"{type(x).__name__}: {x}"))
        return
    while True:
        try:
            msg = conn.recv()
        except (EOFError, OSError):
            return
        op, args = msg[0], msg[1:]
        try:
            if op == "stop":
                return
            if op == "set_facts":
                p, rows, arity = args
                e.set_facts(p, rows, arity=arity)
                out = None
            elif op == "tuples":
                out = list(e.tuples(args[0])) if args[0] in e.arity else []
            elif op == "run":   # (args: the run's time limit in seconds, or none)
                t = time.perf_counter()
                e.run(timeout=args[0] if args else None)
                out = (dict(e.arity), (time.perf_counter() - t) * 1000)
            elif op == "carry":
                e.carry(args[0])
                out = None
            elif op == "version":
                out = [_fingerprint(e, p) for p in args[0]]
            elif op == "advance":   # (server._advance, here: up to most runs within ms, its carry after each)
                most, ms, once, carry = args
                t0, n, first = time.perf_counter(), 0, 0.0
                while n < most and (n == 0 or (time.perf_counter() - t0) * 1000 < float(ms)):
                    e.run()
                    if n == 0:
                        first = (time.perf_counter() - t0) * 1000
                        for q in once:
                            if q in e.arity:
                                e.set_facts(q, [], arity=e.arity[q])
                    if carry:
                        e.carry(carry)
                    n += 1
                out = (n, first, dict(e.arity))
            elif op == "restart":   # (as its file has it, its symbols kept: server._restart)
                old = e
                e = Engine(text if maybe_directives(text) else parse(text), device=device, negatives=negatives, **domain)
                e.learn_from(old)
                out = dict(e.arity)
            else:
                raise ValueError(f"unknown message {op}")
            conn.send(("ok", out))
        except Exception as x:
            conn.send(("error", f"{type(x).__name__}: {x}"))


def _stop(conn, proc):
    try:
        conn.send(("stop",))
    except Exception:
        pass
    proc.join(2)
    if proc.is_alive():
        proc.kill()


class EngineProxy:
    """An engine in a worker process (see the module's note). owner: the server's sub, told
    (on_evict) when the cap closes this worker."""

    def __init__(self, text: str, device: str, negatives: int, domain: dict, on_evict=None):
        ctx = multiprocessing.get_context("spawn")
        self._conn, child = ctx.Pipe()
        self._proc = ctx.Process(target=_serve, args=(child, text, device, negatives, domain), daemon=True)
        self._proc.start()
        child.close()
        self._lock = threading.Lock()
        self._on_evict = on_evict
        self.closed = False
        status, val = self._conn.recv()   # (its build: seconds - the server's builder thread waits here)
        if status != "ok":
            _stop(self._conn, self._proc)
            raise RuntimeError(val)
        self.arity, self.asks = val
        self._finalizer = weakref.finalize(self, _stop, self._conn, self._proc)
        self._register()

    # ---------------------------------------------------------------- the cap
    def _register(self):
        with _LIVE_LOCK:
            _LIVE.append(self)
            evict = []
            while len(_LIVE) > _cap():
                evict.append(_LIVE.pop(0))
        for p in evict:
            p.close(evicted=True)

    def _touch(self):
        with _LIVE_LOCK:
            if self in _LIVE:
                _LIVE.remove(self)
                _LIVE.append(self)

    def close(self, evicted: bool = False):
        if self.closed:
            return
        self.closed = True
        with _LIVE_LOCK:
            if self in _LIVE:
                _LIVE.remove(self)
        self._finalizer()
        if evicted and self._on_evict:
            self._on_evict(self)

    # ---------------------------------------------------------------- the engine's calls
    def _call(self, *msg):
        if self.closed:
            raise RuntimeError("the worker was closed")
        self._touch()
        with self._lock:
            self._conn.send(msg)
            status, val = self._conn.recv()
        if status != "ok":   # (a run cut short crosses as itself: server._run_sub tells them apart)
            if str(val).startswith("Timeout:"):
                from ..engine import Timeout
                raise Timeout(str(val)[len("Timeout:"):].strip())
            if str(val).startswith("MemoryError:"):
                raise MemoryError(str(val)[len("MemoryError:"):].strip())
            raise RuntimeError(val)
        return val

    def set_facts(self, pred: str, rows, arity: int | None = None):
        rows = [tuple(r) for r in rows]
        k = len(rows[0]) if rows else self.arity.get(pred, arity)
        self._call("set_facts", pred, rows, k)
        self.arity.setdefault(pred, k)

    def tuples(self, pred: str) -> set:
        return set(map(tuple, self._call("tuples", pred)))

    def run(self, timeout: float | None = None):
        arity, self.last_ms = self._call("run", timeout)
        self.arity = arity

    def carry(self, mapping: dict):
        self._call("carry", dict(mapping))

    def set_from(self, pred: str, other, src: str):
        """The view's relation src given to this one as pred (rows decoded, sent as tuples)."""
        self.set_facts(pred, list(other.tuples(src)) if src in other.arity else [], arity=other.arity.get(src, self.arity.get(pred)))

    def versions(self, preds: list) -> list:
        return self._call("version", list(preds))

    def advance(self, most: int, ms: float, once, carry) -> tuple:
        n, first, self.arity = self._call("advance", int(most), float(ms), list(once), dict(carry or {}))
        return n, first

    def restart(self):
        self.arity = self._call("restart")
