"""pdl: set-at-a-time Datalog on GPU tensors (PyTorch: CPU / MPS / CUDA).

    from pdl import Engine
    e = Engine("path(X, Y) :- edge(X, Y).\\npath(X, Z) :- path(X, Y), edge(Y, Z).\\n"
               "edge(1, 2). edge(2, 3).", device="cpu")
    e.run()
    sorted(e.tuples("path"))

The command line is pdl/cli.py (python -m pdl), the interactive toplevel pdl/repl.py
(python -m pdl -i), the SWI-Prolog bridge pdl/swi.py with pdl/prolog/gpu.pl, and the C/C++
bindings pdl/capi.py with bindings/.
"""
__all__ = ["Engine", "parse", "stratify"]

# PDL was called gdl before: its settings were GDL_* (GDL_LLM, GDL_WORKERS, GDL_COLOR, ...). Each
# PDL_X not set takes an old GDL_X's value, so scripts and habits from then keep working - set
# here, on first import, before any module reads one (child processes inherit them).
def _old_settings():
    import os
    for k, v in list(os.environ.items()):
        if k.startswith("GDL_") and "PDL_" + k[4:] not in os.environ:
            os.environ["PDL_" + k[4:]] = v


_old_settings()


def __getattr__(name):
    """Engine, parse and stratify, imported on first use: importing the package (or a module
    of it such as pdl.numpy_torch) does not import PyTorch."""
    if name in ("Engine", "stratify"):
        from . import engine
        return getattr(engine, name)
    if name == "parse":
        from .parser import parse
        return parse
    raise AttributeError(f"module 'pdl' has no attribute {name!r}")
