"""Test configuration. PDL_TORCH=numpy runs the tests on pdl/numpy_torch.py, the NumPy
stand-in for PyTorch that runs pdl in a browser (Pyodide): CPU only, no PyTorch needed.

    PDL_TORCH=numpy python -m pytest -q tests/test_engine.py
"""
import gc
import os
import sys

import pytest

# (no language model in the tests unless one asks for it: a program that loads
# llm/neurosym/llm_external.py, parked - then answers by its rules alone)
os.environ.setdefault("PDL_LLM", "off")

if os.environ.get("PDL_TORCH") == "numpy":
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import pdl.numpy_torch
    sys.modules["torch"] = pdl.numpy_torch


def _trim():
    """Freed memory given back to the system (Linux: glibc keeps it, the process stays as large
    as its largest test - on CI's runner, with the talk workers, more than its 16 GB)."""
    gc.collect()
    if sys.platform.startswith("linux"):
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass


@pytest.fixture(autouse=True, scope="module")
def _release_after_module():
    """After each test file: the worker processes its pages started (a talking character's
    engine, a gigabyte or more each) closed - their owners build them again if ever asked - and
    the memory its tests freed given back."""
    yield
    w = sys.modules.get("pdl.web.worker")
    if w is not None:
        with w._LIVE_LOCK:
            live = list(w._LIVE)
        for p in live:
            try:
                p.close(evicted=True)
            except Exception:
                pass
    _trim()
