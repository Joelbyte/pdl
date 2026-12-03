"""Resource use of one query (or one run): wall and CPU time, memory, GPU memory and device
reads. Used by the toplevel's profile flag (pdl -i --profile, set_prolog_flag(profile, true))
and by pdl --profile.

    before = snapshot(device); ...; print(report(before, snapshot(device), evaluation=secs))
"""
from __future__ import annotations

import resource
import sys
import time

from . import hostio

MB = 2 ** 20


def _torch_device(device: str):
    """torch, if device is a GPU (whose counters are read); else None (no torch import)."""
    if device not in ("mps", "cuda"):
        return None
    import torch
    return torch


def snapshot(device: str, start: bool = False) -> dict:
    """The counters now. On a GPU, waits for the queued work first (so it is counted in the
    wall time). start=True also resets the GPU's peak-memory counter where there is one."""
    torch = _torch_device(device)
    snap = {"device": device}
    if torch is not None:
        if device == "mps":
            torch.mps.synchronize()
            snap["gpu"] = torch.mps.current_allocated_memory()
            snap["driver"] = torch.mps.driver_allocated_memory()
        else:
            torch.cuda.synchronize()
            if start:
                torch.cuda.reset_peak_memory_stats()
            snap["gpu"] = torch.cuda.memory_allocated()
            snap["peak"] = torch.cuda.max_memory_allocated()
            snap["driver"] = torch.cuda.memory_reserved()
    ru = resource.getrusage(resource.RUSAGE_SELF)
    snap.update(wall=time.perf_counter(), user=ru.ru_utime, sys=ru.ru_stime,
                # (ru_maxrss: bytes on macOS, kilobytes on Linux)
                maxrss=ru.ru_maxrss if sys.platform == "darwin" else ru.ru_maxrss * 1024,
                reads=hostio.STATS["reads"])
    return snap


def report(a: dict, b: dict, evaluation: float | None = None) -> str:
    """One line (a Prolog comment) on what happened between snapshots a and b."""
    user, sys_ = b["user"] - a["user"], b["sys"] - a["sys"]
    parts = [f"{b['wall'] - a['wall']:.3f} s wall, {user + sys_:.3f} s CPU ({user:.3f} user + {sys_:.3f} sys)"]
    if evaluation is not None:
        parts[0] += f", {evaluation:.3f} s evaluating the program"
    grew = b["maxrss"] - a["maxrss"]
    parts.append(f"RAM peak {b['maxrss'] / MB:,.0f} MB" + (f" (+{grew / MB:,.0f} MB)" if grew >= MB else ""))
    if "gpu" in b:
        g = f"GPU ({b['device']}) {b['gpu'] / MB:,.1f} MB allocated"
        if "peak" in b:
            g += f", peak {b['peak'] / MB:,.1f} MB"
        g += f", {b['driver'] / MB:,.0f} MB held by the driver, {b['reads'] - a['reads']:,} device reads"
        parts.append(g)
    return "% " + " | ".join(parts)
