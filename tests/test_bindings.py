"""The C/C++ bindings (bindings/, pdl/capi.py): columns over a host program's memory (struct
fields with strides, plain arrays, index columns, constants), answers written back into it;
then the C and C++ examples, built with the system compiler."""
import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from pdl import capi

ROOT = Path(__file__).resolve().parents[1]
TYPE = {np.int8: 0, np.int16: 1, np.int32: 2, np.int64: 3, np.uint8: 4, np.uint16: 5, np.uint32: 6,
        np.uint64: 7, np.float32: 8, np.float64: 9}


class Road(ctypes.Structure):
    _fields_ = [("a", ctypes.c_int32), ("pad", ctypes.c_uint8), ("b", ctypes.c_uint16), ("cost", ctypes.c_float)]


class Out(ctypes.Structure):
    _fields_ = [("town", ctypes.c_int64), ("dist", ctypes.c_double)]


def field(array, name, typ):
    return (ctypes.addressof(array) + getattr(type(array[0]), name).offset, TYPE[typ], ctypes.sizeof(array[0]), 0, 0)


PROGRAM = "dist(T, min(D)) :- home(T), D = 0.0.\ndist(B, min(D)) :- dist(A, D0), road(A, B, C), D is D0 + C.\n"


@pytest.mark.parametrize("device", ["cpu", "mps"])
def test_struct_columns_in_and_out(device):
    if device == "mps":
        import torch
        if not torch.backends.mps.is_available():
            pytest.skip("needs MPS")
    roads = (Road * 4)(Road(0, 9, 1, 2.5), Road(1, 9, 2, 1.0), Road(0, 9, 2, 4.0), Road(2, 9, 3, 0.5))
    h = capi.open(PROGRAM, device)
    capi.set_columns(h, "road", 4, [field(roads, "a", np.int32), field(roads, "b", np.uint16),
                                    field(roads, "cost", np.float32)])
    home = ctypes.c_int32(0)
    capi.set_columns(h, "home", 1, [(ctypes.addressof(home), TYPE[np.int32], 0, 0, 0)])   # stride 0
    out = (Out * 8)()
    n = capi.get(h, "dist", 8, [field(out, "town", np.int64), field(out, "dist", np.float64)])
    assert sorted((out[i].town, out[i].dist) for i in range(n)) == [(0, 0.0), (1, 2.5), (2, 3.5), (3, 4.0)]
    roads[2].cost = 1.0   # replace the facts from the changed memory: the next answer runs again
    capi.set_columns(h, "road", 4, [field(roads, "a", np.int32), field(roads, "b", np.uint16),
                                    field(roads, "cost", np.float32)])
    n = capi.get(h, "dist", 8, [None, field(out, "dist", np.float64)])   # (one column skipped)
    assert sorted(out[i].dist for i in range(n)) == [0.0, 1.0, 1.5, 2.5]
    capi.close(h)


def test_grid_index_columns():
    land = np.array([[1, 1, 0, 0], [0, 1, 0, 1], [1, 0, 0, 1]], np.uint8)   # 4 wide, 3 high
    h = capi.open("land(X, Y) :- map(X, Y, 1).", "cpu")
    capi.set_columns(h, "map", land.size, [(0, capi.INDEX, 0, 1, 4), (0, capi.INDEX, 0, 4, 0),
                                           (land.ctypes.data, TYPE[np.uint8], 1, 0, 0)])
    assert capi.count(h, "land") == 6
    xs, ys = np.zeros(6, np.int16), np.zeros(6, np.int16)
    capi.get(h, "land", 6, [(xs.ctypes.data, TYPE[np.int16], 2, 0, 0), (ys.ctypes.data, TYPE[np.int16], 2, 0, 0)])
    assert {(int(x), int(y)) for x, y in zip(xs, ys)} == {(x, y) for y in range(3) for x in range(4) if land[y, x]}


def test_errors_and_empty_columns():
    with pytest.raises(Exception):
        capi.open("p(X :- q(X).", "cpu")
    h = capi.open("q(X) :- p(X), \\+ r(X).", "cpu")
    a = np.array([1, 2, 3], np.int32)
    capi.set_columns(h, "p", 3, [(a.ctypes.data, TYPE[np.int32], 4, 0, 0)])
    capi.set_columns(h, "r", 0, [None])   # no rows: no memory needed
    assert capi.count(h, "q") == 3
    neg = np.array([-1], np.int32)   # (integers are signed)
    capi.set_columns(h, "p", 1, [(neg.ctypes.data, TYPE[np.int32], 4, 0, 0)])
    assert capi.count(h, "q") == 1


def run(cmd, cwd, timeout=300):
    env = dict(os.environ, PDL_PYTHON=sys.executable, PDL_ROOT=str(ROOT))
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)


@pytest.mark.skipif(not shutil.which("cc") or not shutil.which("make"), reason="needs a C compiler and make")
def test_c_and_cpp_examples():
    r = run(["make", "test", f"PYTHON={sys.executable}"], ROOT / "bindings")
    assert r.returncode == 0, r.stderr
    assert "town 3 at 4.00" in r.stdout and "after the new road: town 3 at 1.50" in r.stdout
    assert "5 regions of land" in r.stdout and "4 towns reached" in r.stdout
    assert "a syntax error is an exception" in r.stdout
