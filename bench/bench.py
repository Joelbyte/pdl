"""Benchmarks: pdl on CPU and MPS (same algorithm) vs. SWI-Prolog tabling and Souffle.

    python bench/bench.py [--only NAME ...] [--scale S] [--no-swi] [--no-souffle]

Times are wall-clock for evaluation only (data already loaded; for SWI: facts consulted,
time of the tabled query; for Souffle: compiled binary run time minus the run time of a
load-only binary on the same facts, best of --reps). pdl numbers are the best of --reps warm runs; the first MPS run
in a process additionally pays one-off Metal kernel compilation, which is reported as 'cold'.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdl import Engine, parse  # noqa: E402

TC_LINEAR = """
path(X, Y) :- edge(X, Y).
path(X, Z) :- path(X, Y), edge(Y, Z).
"""
TC_DOUBLING = """
path(X, Y) :- edge(X, Y).
path(X, Z) :- path(X, Y), path(Y, Z).
"""
SG = """
sg(X, Y) :- par(X, P), par(Y, P), X != Y.
sg(X, Y) :- par(X, A), sg(A, B), par(Y, B).
"""
PTA = """
pts(V, O)       :- alloc(V, O).
pts(V, O)       :- assign(V, U), pts(U, O).
hpts(O1, F, O2) :- store(U, F, V), pts(U, O1), pts(V, O2).
pts(V, O2)      :- load(V, U, F), pts(U, O1), hpts(O1, F, O2).
"""
TRI = """
tri(A, B, C) :- edge(A, B), edge(B, C), edge(A, C), A < B, B < C.
"""

# The same programs for SWI-Prolog (tabled where recursive).
SWI = {
    "tc_linear": (":- table path/2.\npath(X,Y) :- edge(X,Y).\npath(X,Z) :- path(X,Y), edge(Y,Z).\n",
                  "path(_,_)"),
    "tc_doubling": (":- table path/2.\npath(X,Y) :- edge(X,Y).\npath(X,Z) :- path(X,Y), path(Y,Z).\n",
                    "path(_,_)"),
    "sg": (":- table sg/2.\nsg(X,Y) :- par(X,P), par(Y,P), X \\== Y.\n"
           "sg(X,Y) :- par(X,A), sg(A,B), par(Y,B).\n", "sg(_,_)"),
    "pta": (":- table pts/2, hpts/3.\npts(V,O) :- alloc(V,O).\npts(V,O) :- assign(V,U), pts(U,O).\n"
            "hpts(O1,F,O2) :- store(U,F,V), pts(U,O1), pts(V,O2).\n"
            "pts(V,O2) :- load(V,U,F), pts(U,O1), hpts(O1,F,O2).\n", "pts(_,_)"),
    "tri": ("tri(A,B,C) :- edge(A,B), edge(B,C), edge(A,C), A < B, B < C.\n", "tri(_,_,_)"),
}


# ----------------------------------------------------------------------------- data
def random_graph(n, m, rng):
    e = rng.integers(0, n, size=(m, 2))
    return np.unique(e[e[:, 0] != e[:, 1]], axis=0)


def chain(n):
    a = np.arange(n - 1)
    return np.stack([a, a + 1], 1)


def binary_tree(depth):
    child = np.arange(1, 2 ** (depth + 1) - 1)
    return np.stack([child, (child - 1) // 2], 1)  # par(child, parent)


def points_to(nblocks, rng, bv=64, bo=12, nf=8):
    """Modular synthetic program: nblocks 'methods' of bv variables / bo objects each,
    dense flow inside a method, sparse cross-method assigns (kept below percolation)."""
    nv = nblocks * bv
    blk = lambda n: rng.integers(0, nblocks, n)
    def local(b, size):  # random id inside block b
        return b * size + rng.integers(0, size, len(b))
    b = blk(nv // 2)
    alloc = np.stack([local(b, bv), local(b, bo)], 1)
    b = blk(int(nv * 1.2))
    assign = np.stack([local(b, bv), local(b, bv)], 1)
    b1, b2 = blk(nblocks // 2), blk(nblocks // 2)
    cross = np.stack([local(b1, bv), local(b2, bv)], 1)
    b = blk(nv // 6)
    load = np.stack([local(b, bv), local(b, bv), rng.integers(0, nf, len(b))], 1)
    b = blk(nv // 6)
    store = np.stack([local(b, bv), rng.integers(0, nf, len(b)), local(b, bv)], 1)
    u = lambda a: np.unique(a, axis=0)
    return {"alloc": u(alloc), "assign": u(np.concatenate([assign, cross])), "load": u(load), "store": u(store)}


def undirected(n, m, rng):
    e = random_graph(n, m, rng)
    return np.unique(np.concatenate([e, e[:, ::-1]]), axis=0)


def benchmarks(scale, rng):
    s = scale
    return [
        ("tc_linear", "TC random graph", TC_LINEAR, {"edge": random_graph(int(2500 * s), int(4000 * s), rng)}, "path"),
        ("tc_linear", "TC chain (linear rule)", TC_LINEAR, {"edge": chain(int(1000 * s))}, "path"),
        ("tc_doubling", "TC chain (doubling rule)", TC_DOUBLING, {"edge": chain(int(1000 * s))}, "path"),
        ("sg", "Same generation, binary tree", SG, {"par": binary_tree(int(10 + np.log2(s)))}, "sg"),
        ("pta", "Andersen points-to (synthetic)", PTA, points_to(int(8000 * s), rng), "pts"),
        ("tri", "Triangles (non-recursive)", TRI, {"edge": undirected(int(20000 * s), int(300000 * s), rng)}, "tri"),
    ]


# ----------------------------------------------------------------------------- runners
def run_pdl(src, data, out_pred, device, reps):
    times, cold = [], None
    kw = {}
    if device == "mps-unfused":
        device, kw = "mps", {"fused": False}
    elif device == "mps-host":
        device, kw = "mps", {"resident": False}
    for i in range(reps + (1 if device == "mps" else 0)):
        e = Engine(src, device=device, **kw)
        for p, a in data.items():
            e.add_ints(p, a)
        if device == "mps":
            torch.mps.synchronize()
        t0 = time.perf_counter()
        e.run()
        dt = time.perf_counter() - t0
        size, iters = e.size(out_pred), max(s.iterations for s in e.stats)
        del e
        gc.collect()
        if device == "mps" and i == 0:
            cold = dt
            continue
        times.append(dt)
    # Release cached GPU memory only between benchmarks: emptying the allocator between
    # repetitions would charge every warm run for re-allocating its Metal buffers.
    if device == "mps":
        torch.mps.empty_cache()
    return min(times), cold, size, iters


def run_swi(key, data, timeout):
    if not shutil.which("swipl"):
        return None, None, "swipl not found"
    prog, goal = SWI[key]
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "b.pl"
        with open(f, "w") as fh:
            for p, a in data.items():
                fh.write(f":- dynamic {p}/{a.shape[1]}.\n")
            for p, a in data.items():
                fh.write("\n".join(f"{p}({','.join(map(str, r))})." for r in a.tolist()))
                fh.write("\n")
            fh.write(prog)
            fh.write(f"""
main :- statistics(walltime, _), aggregate_all(count, {goal}, N),
        statistics(walltime, [_, T]), format("~w ~w~n", [N, T]).
:- initialization(main, main).
""")
        try:
            r = subprocess.run(["swipl", "--stack-limit=16g", "--table-space=16g", str(f)],
                               capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, None, f"timeout >{timeout}s"
        if r.returncode != 0:
            return None, None, (r.stderr.strip().splitlines() or ["error"])[-1][:80]
        n, ms = r.stdout.split()
        return int(ms) / 1000, int(n), ""


# ----------------------------------------------------------------------------- Souffle
SOUFFLE_CACHE = Path(tempfile.gettempdir()) / "pdl-bench-souffle"


def _brew_prefix(pkg):
    try:
        return subprocess.run(["brew", "--prefix", pkg], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def souffle_compile(dl_text: str) -> Path:
    """Compile a Souffle program to a native OpenMP binary (cached by content hash).

    Built by hand because the Homebrew bottle (2.5) ships without OpenMP and its
    souffle-compile.py does not find its own headers."""
    key = hashlib.sha1(("v2-parallel\n" + dl_text).encode()).hexdigest()[:16]
    d = SOUFFLE_CACHE / key
    exe = d / "prog"
    if exe.exists():
        return exe
    d.mkdir(parents=True, exist_ok=True)
    (d / "prog.dl").write_text(dl_text)
    # '-j' at generation time is what makes Souffle emit parallel loops (the bottle warns that
    # it "does not support concurrent jobs", but that only concerns its own interpreter).
    subprocess.run(["souffle", "-j", str(os.cpu_count() or 2), "-g", str(d / "prog.cpp"), str(d / "prog.dl")],
                   check=True, capture_output=True)
    inc = Path(_brew_prefix("souffle") or "/usr/local") / "include"
    if (inc / "souffle" / "souffle" / "CompiledSouffle.h").exists():
        inc = inc / "souffle"  # Homebrew ships a nested duplicate; use one copy consistently
    omp = _brew_prefix("libomp")
    cmd = ["c++", "-std=c++17", "-O3", "-w", "-DRAM_DOMAIN_SIZE=64", f"-I{inc}"]
    if omp:
        cmd += ["-Xpreprocessor", "-fopenmp", f"-I{omp}/include"]
    cmd += [str(d / "prog.cpp"), "-o", str(exe)]
    if omp:
        cmd += [f"-L{omp}/lib", "-lomp"]
    cmd += ["-lz", "-lsqlite3"]
    subprocess.run(cmd, check=True)
    return exe


def souffle_program(src: str, data: dict, out_pred: str, load_only=False) -> str:
    prog = parse(src)
    arity = {}
    for r in prog.rules:
        for a in [r.head] + [getattr(l, "atom", l) for l in r.body if not hasattr(l, "op")]:
            arity[a.pred] = a.arity
    for p, a in data.items():
        arity[p] = a.shape[1]
    lines = []
    for p, k in arity.items():
        if load_only and p not in data:
            continue
        lines.append(f".decl {p}(" + ", ".join(f"c{i}:number" for i in range(k)) + ")")
    lines += [f".input {p}" for p in data]
    if load_only:
        lines += [f".printsize {p}" for p in data]
    else:
        lines += [str(r) for r in prog.rules]
        lines.append(f".printsize {out_pred}")
    return "\n".join(lines) + "\n"


SOUFFLE_CRASHES: dict[int, int] = {}  # threads -> segfaults retried (see timed() below)


def run_souffle(src, data, out_pred, threads, reps, timeout):
    if not shutil.which("souffle"):
        return {t: None for t in threads}, None, "souffle not found"
    exe = souffle_compile(souffle_program(src, data, out_pred))
    load_exe = souffle_compile(souffle_program(src, data, out_pred, load_only=True))
    with tempfile.TemporaryDirectory() as d:
        for p, a in data.items():
            np.savetxt(Path(d) / f"{p}.facts", a, fmt="%d", delimiter="\t")

        def timed(exe_path, j):
            best, out = None, None
            for _ in range(reps):
                for attempt in range(4):  # Souffle's parallel subsumption occasionally segfaults
                    t0 = time.perf_counter()
                    r = subprocess.run([str(exe_path), f"-F{d}", f"-D{d}", "-j", str(j)],
                                       capture_output=True, text=True, timeout=timeout)
                    dt = time.perf_counter() - t0
                    if r.returncode == 0 or "Segmentation" not in r.stderr or attempt == 3:
                        break
                    SOUFFLE_CRASHES[j] = SOUFFLE_CRASHES.get(j, 0) + 1
                if r.returncode != 0:
                    raise RuntimeError(r.stderr[-300:])
                best, out = (dt if best is None else min(best, dt)), r.stdout
            return best, out

        res, count = {}, None
        for j in threads:
            try:
                total, out = timed(exe, j)
                load, _ = timed(load_exe, j)
            except subprocess.TimeoutExpired:
                res[j] = None
                continue
            res[j] = max(total - load, 0.0)
            for line in out.splitlines():
                name, _, n = line.partition("\t")
                if name == out_pred:
                    count = int(n)
        return res, count, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--no-swi", action="store_true")
    ap.add_argument("--no-souffle", action="store_true")
    ap.add_argument("--souffle-threads", nargs="*", type=int, default=[1, os.cpu_count() or 1])
    ap.add_argument("--swi-timeout", type=int, default=300)
    ap.add_argument("--devices", nargs="*",
                    default=["cpu"] + (["mps-unfused", "mps-host", "mps"] if torch.backends.mps.is_available() else []))
    ap.add_argument("--out", default=str(Path(__file__).with_name("results.md")))
    args = ap.parse_args()
    rng = np.random.default_rng(42)
    torch.set_num_threads(os.cpu_count() or 1)

    def fmt(t):
        return f"{t:.3f}" if t is not None else "–"

    st = args.souffle_threads
    hdr = ("| benchmark | input | output | iters | " + " | ".join(f"pdl {d}" for d in args.devices)
           + " | SWI tabling | " + " | ".join(f"Souffle {j}T" for j in st)
           + " | MPS vs host loop | MPS vs SWI | MPS vs Souffle {}T |".format(st[-1]))
    sep = "|" + "---|" * (hdr.count("|") - 1)
    print(hdr)
    print(sep)
    rows, colds = [], []
    for key, title, src, data, out_pred in benchmarks(args.scale, rng):
        if args.only and key not in args.only and title not in args.only:
            continue
        nin = sum(len(a) for a in data.values())
        res, n, iters = {}, None, None
        for d in args.devices:
            t, c, size, iters = run_pdl(src, data, out_pred, d, args.reps)
            res[d] = t
            if c is not None:
                colds.append(f"{title} [{d}]: {c:.2f} s")
            if n is not None and size != n:
                raise SystemExit(f"{title}: devices disagree ({n} vs {size})")
            n = size
        swi_t, swi_n, swi_note = (None, None, "skipped") if args.no_swi else run_swi(key, data, args.swi_timeout)
        if swi_n is not None and swi_n != n:
            swi_note, swi_t = f"COUNT MISMATCH {swi_n}", None
        if args.no_souffle:
            sf, sf_note = {j: None for j in st}, "skipped"
        else:
            sf, sf_n, sf_note = run_souffle(src, data, out_pred, st, args.reps, args.swi_timeout)
            if sf_n is not None and sf_n != n:
                raise SystemExit(f"{title}: Souffle count {sf_n} != {n}")
        mps = res.get("mps")

        def sp(base):
            return f"{base / mps:.1f}x" if base and mps else "–"

        line = (f"| {title} | {nin:,} | {n:,} | {iters} | " + " | ".join(fmt(res[d]) for d in args.devices)
                + f" | {fmt(swi_t) if swi_t is not None else swi_note} | "
                + " | ".join(fmt(sf[j]) if sf[j] is not None else (sf_note or "timeout") for j in st)
                + f" | {sp(res.get('mps-host'))} | {sp(swi_t)} | {sp(sf[st[-1]])} |")
        print(line, flush=True)
        rows.append(line)
    with open(args.out, "w") as fh:
        fh.write(f"torch {torch.__version__}; scale={args.scale}; times in seconds (evaluation only)\n\n"
                 f"{hdr}\n{sep}\n" + "\n".join(rows) + "\n\nMPS cold (first run, incl. kernel compilation): "
                 + "; ".join(colds) + "\n")


if __name__ == "__main__":
    main()
