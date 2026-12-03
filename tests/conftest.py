"""Test configuration. PDL_TORCH=numpy runs the tests on pdl/numpy_torch.py, the NumPy
stand-in for PyTorch that runs pdl in a browser (Pyodide): CPU only, no PyTorch needed.

    PDL_TORCH=numpy python -m pytest -q tests/test_engine.py
"""
import os
import sys

# (no language model in the tests unless one asks for it: a program that loads
# llm/neurosym/llm_external.py, parked - then answers by its rules alone)
os.environ.setdefault("PDL_LLM", "off")

if os.environ.get("PDL_TORCH") == "numpy":
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import pdl.numpy_torch
    sys.modules["torch"] = pdl.numpy_torch
