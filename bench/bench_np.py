"""Benchmark: NP-complete problems (bench/np_problems.py) — pdl on CPU and MPS against a
standard Python / numpy solution of the same problem. Writes bench/results_np.md.

    python bench/bench_np.py [--only NAME ...] [--devices cpu mps]

MPS times are of a second run (the first compiles the kernels). Every answer is checked
against the Python solution.
"""
from __future__ import annotations

import argparse
import gc
import sys
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdl import Engine  # noqa: E402
import np_problems as NP  # noqa: E402


def run(name, size, facts, device):
    prob = NP.PROBLEMS[name]
    if device == "mps":
        gc.collect()
        torch.mps.empty_cache()
    eng = Engine(NP.program_of(name, size), device=device, **NP.engine_of(name, size))
    for p, rows in facts.items():
        eng.add_facts(p, rows)
    t0 = time.perf_counter()
    eng.run()
    return time.perf_counter() - t0, eng


def fmt(t):
    return f"{t:.3f}" if t < 10 else f"{t:.1f}"


def describe(size):
    return ", ".join(str(x) for x in size) if isinstance(size, tuple) else str(size)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--devices", nargs="*", default=["cpu", "mps"] if torch.backends.mps.is_available() else ["cpu"])
    ap.add_argument("--large", action="store_true", help="the large sizes (problems that have one)")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    tier = "large" if args.large else "bench"
    args.out = args.out or str(Path(__file__).parent / ("results_np_large.md" if args.large else "results_np.md"))
    names = [n for n in NP.PROBLEMS if (not args.only or n in args.only) and tier in NP.PROBLEMS[n]["sizes"]]
    head = ("| problem | family | semiring / theory | size | answer | " + " | ".join(f"pdl {d} s" for d in args.devices) +
            " | Python s | Python solution | GPU-resident strata |")
    lines = [f"torch {torch.__version__}; times in seconds (evaluation only; MPS: second run)", "", head,
             "|" + "---|" * (head.count("|") - 1)]
    print("\n".join(lines), flush=True)
    for name in names:
        prob = NP.PROBLEMS[name]
        size = prob["sizes"][tier]
        facts, data = prob["instance"](size, 1)
        t0 = time.perf_counter()
        want = prob["baseline"](data)
        tp = time.perf_counter() - t0
        times, res = [], "–"
        for dev in args.devices:
            if dev == "mps":
                run(name, size, facts, dev)  # warm-up: kernel compilation
            t, eng = run(name, size, facts, dev)
            got = prob["answer"](eng)
            assert got == want, (name, dev, got, want)
            times.append(fmt(t))
            if dev == "mps":
                res = f"{eng.resident_strata + eng.weighted_gpu_strata}/{len(eng.stats)}"
            del eng
        line = (f"| {name} | {prob['family']} | {prob['semiring']} | {describe(size)} | {want} | " +
                " | ".join(times) + f" | {fmt(tp)} | {prob['python']} | {res} |")
        lines.append(line)
        print(line, flush=True)
    Path(args.out).write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
