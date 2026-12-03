"""The Python side of the C/C++ bindings (bindings/include/pdl.h, pdl.hpp).

A host program describes a relation's columns over its own memory - a column is a base
address, an element type and a stride, so a field of an array of structs is a column without
being copied out (stride = sizeof the struct; stride 0: one value for every row) - or as an
index column (row / div % mod: the x and y of the cells of a grid). Here each column becomes a
numpy view of that memory (no copy), the engine turns the views into ids a column at a time
(vectorized), and answers are written back through writable views, converted to each
column's type. Programs are numbered handles.

bindings/src/pdl.c calls these functions with the GIL held, one call at a time; a Python
exception becomes the C error message (pdl_error()).
"""
from __future__ import annotations

import builtins
import ctypes
import time

import numpy as np

from .engine import Engine

# element types: pdl_type in pdl.h (same order)
TYPES = [np.int8, np.int16, np.int32, np.int64, np.uint8, np.uint16, np.uint32, np.uint64,
         np.float32, np.float64]
INDEX = len(TYPES)   # PDL_INDEX: (row / div) % mod, no memory

_programs: dict[int, dict] = {}   # handle -> {"engine", "seconds" (the last run), "ran"}
_next = [1]


def _view(n: int, spec, writable: bool = False) -> np.ndarray:
    """A numpy view of a column of n rows: spec = (address, type, stride, div, mod)."""
    addr, typ, stride, div, mod = spec
    if typ == INDEX:
        if writable:
            raise ValueError("an index column cannot receive answers")
        v = np.arange(n, dtype=np.int64) // max(1, div)
        return v % mod if mod > 0 else v
    dt = np.dtype(TYPES[typ])
    if n == 0:
        return np.empty(0, dt)
    if not addr:
        raise ValueError("a column without memory")
    size = dt.itemsize + (n - 1) * abs(stride)
    buf = (ctypes.c_char * size).from_address(addr if stride >= 0 else addr - (n - 1) * -stride)
    offset = 0 if stride >= 0 else (n - 1) * -stride
    a = np.ndarray(shape=(n,), dtype=dt, buffer=buf, offset=offset, strides=(stride,))
    if not writable:
        a.flags.writeable = False
    return a


def _mps() -> bool:
    import torch
    return torch.backends.mps.is_available()


def open(source: str, device: str) -> int:
    """Compile a program (pdl source text) on device ("": MPS where there is one, else the
    CPU); returns its handle. (Shadows the builtin open here: see open_file.)"""
    e = Engine(source, device=device or ("mps" if _mps() else "cpu"))
    h = _next[0]
    _next[0] += 1
    _programs[h] = {"engine": e, "seconds": 0.0, "ran": False}
    return h


def open_file(path: str, device: str) -> int:
    """open() for the program in a file."""
    with builtins.open(path) as f:
        return open(f.read(), device)


def close(h: int):
    _programs.pop(h, None)


def set_columns(h: int, pred: str, n: int, specs: list, add: bool = False):
    """Replace (add: extend) the facts of pred with n rows read from the columns (specs as
    for _view; None: an empty column). The next count / get runs the program again."""
    p = _programs[h]
    cols = [_view(n, s) if s is not None else np.empty(0, np.int64) for s in specs]
    (p["engine"].add_columns if add else p["engine"].set_columns)(pred, cols)
    p["ran"] = False


def _run(p):
    t = time.perf_counter()
    p["engine"].run()
    p["seconds"] = time.perf_counter() - t
    p["ran"] = True


def run(h: int):
    _run(_programs[h])


def _ensure(p):
    if not p["ran"]:   # (facts changed since the last run: run first)
        _run(p)


def count(h: int, pred: str) -> int:
    """The number of answers of pred (running first if the facts changed)."""
    p = _programs[h]
    _ensure(p)
    return p["engine"].size(pred)


def get(h: int, pred: str, capacity: int, specs: list) -> int:
    """Write up to capacity answers of pred into the columns (each converted to its type)."""
    p = _programs[h]
    _ensure(p)
    cols = p["engine"].columns(pred)
    if len(specs) != len(cols):
        raise ValueError(f"{pred} has {len(cols)} columns, not {len(specs)}")
    n = min(capacity, len(cols[0]) if cols else 0)
    for col, spec in zip(cols, specs):
        if spec is None or spec[1] == INDEX or not spec[0]:
            continue   # (a column the caller does not want)
        out = _view(n, spec, writable=True)
        out[...] = col[:n].astype(out.dtype, copy=False)
    return n


def seconds(h: int) -> float:
    """The last run's time."""
    return _programs[h]["seconds"]
