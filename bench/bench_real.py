"""Benchmarks on the published GPU-Datalog workloads (GPUlog/GDlog, ASPLOS'25; FVlog, AAAI'25).

    python bench/bench_real.py [--only reach sg cspa] [--datasets NAME ...]

Datasets (see README for provenance) are expected in $PDL_DATASETS (default ~/pdl-datasets):
  graphs/*.bin              int32 edge pairs (from github.com/harp-lab/mnmgDatalog, data/)
  cspa/cspa-*/{Assign,Dereference}.csv   Graspan CSPA inputs (FlowLog benchmark on Hugging Face)

Every run is a separate process with a timeout and a resident-memory watchdog, so runs that
exceed this machine's memory fail cleanly. Results are appended to bench/results_real.jsonl and
rendered to bench/results_real.md.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.path.expanduser(os.environ.get("PDL_DATASETS", "~/pdl-datasets")))
RSS_LIMIT_GB = 14.0
TIMEOUT_S = 600

GRAPHS = {  # file stem -> paper name
    "data_49152": "fe_sphere", "data_51971": "CA-HepTh", "data_88234": "ego-Facebook",
    "data_147892": "Gnutella31", "data_163734": "fe_body", "data_165435": "usroads",
    "data_214078": "loc-Brightkite", "data_223001": "SF.cedge", "data_409593": "fe_ocean",
    "vsp_finan512_scagr7-2c_rlfddd": "vsp_finan", "com-dblpungraph": "com-dblp",
}
REACH = """
reach(X, Y) :- edge(X, Y).
reach(X, Z) :- reach(X, Y), edge(Y, Z).
"""
SG = """
sg(X, Y) :- edge(P, X), edge(P, Y), X != Y.
sg(X, Y) :- edge(A, X), sg(A, B), edge(B, Y).
"""
# exactly the rules of harp-lab/gdlog test/souffle/cspa.dl (predicate names lower-cased)
CSPA = """
valueflow(X, Y) :- valueflow(X, Z), valueflow(Z, Y).
valuealias(X, Y) :- valueflow(Z, X), valueflow(Z, Y).
valueflow(X, Y) :- assign(X, Z), memoryalias(Z, Y).
memoryalias(X, W) :- dereference(Y, X), valuealias(Y, Z), dereference(Z, W).
valuealias(X, Y) :- valueflow(Z, X), memoryalias(Z, W), valueflow(W, Y).
valueflow(Y, X) :- assign(Y, X).
valueflow(X, X) :- assign(X, Y).
valueflow(X, X) :- assign(Y, X).
memoryalias(X, X) :- assign(Y, X).
memoryalias(X, X) :- assign(X, Y).
"""
WORKLOADS = {
    "reach": (REACH, ["reach"], list(GRAPHS)),
    "sg": (SG, ["sg"], ["data_49152", "data_51971", "data_88234", "data_147892", "data_163734",
                        "data_165435", "data_214078", "data_223001", "data_409593"]),
    "cspa": (CSPA, ["valueflow", "valuealias", "memoryalias"], ["httpd", "linux", "postgresql"]),
}


def load(workload: str, dataset: str) -> dict:
    if workload == "cspa":
        d = DATA / "cspa" / f"cspa-{dataset}"
        return {r.lower(): np.loadtxt(d / f"{r}.csv", delimiter=",", dtype=np.int64).reshape(-1, 2)
                for r in ("Assign", "Dereference")}
    a = np.fromfile(DATA / "graphs" / f"{dataset}.bin", dtype=np.int32).astype(np.int64).reshape(-1, 2)
    return {"edge": np.unique(a, axis=0)}


# ----------------------------------------------------------------------------- workers
def worker(spec: dict) -> dict:
    """Runs inside a fresh process: one engine on one workload/dataset."""
    src, outs, _ = WORKLOADS[spec["workload"]]
    t = time.perf_counter()
    data = load(spec["workload"], spec["dataset"])
    load_s = time.perf_counter() - t
    if spec["engine"] == "souffle":
        sys.path.insert(0, str(ROOT / "bench"))
        import bench as B
        prog = src
        res, count, note = B.run_souffle(prog, data, outs[0], [os.cpu_count()], 1, TIMEOUT_S)
        if note or res[os.cpu_count()] is None:
            return {"error": note or "timeout"}
        return {"seconds": res[os.cpu_count()], "sizes": {outs[0]: count}, "load_s": load_s}
    sys.path.insert(0, str(ROOT))
    import torch
    from pdl import Engine
    kw = {"mps": {}, "mps-host": {"resident": False}}[spec["engine"]]
    runs = []
    for rep in range(2):
        e = Engine(src, device="mps", **kw)
        for p, a in data.items():
            e.add_ints(p, a)
        t = time.perf_counter()
        e.run()
        runs.append(time.perf_counter() - t)
        sizes = {p: e.size(p) for p in outs}
        iters = max(s.iterations for s in e.stats)
        info = dict(getattr(e, "resident_info", {}))
        del e
        import gc
        gc.collect()
        torch.mps.empty_cache()
        if runs[-1] > 20:  # long runs: compilation is noise, skip the second repetition
            break
    return {"seconds": min(runs), "first_run_s": runs[0], "sizes": sizes, "iterations": iters,
            "load_s": load_s, **info}


def rss_gb(pid: int) -> float:
    """Resident set size of pid and its children (GB)."""
    out = subprocess.run(["ps", "-o", "rss=", "-g", str(os.getpgid(pid))], capture_output=True, text=True).stdout
    return sum(int(x) for x in out.split() if x.strip().isdigit()) / 1e6


def run_isolated(spec: dict) -> dict:
    env = dict(os.environ, PYTORCH_MPS_HIGH_WATERMARK_RATIO="1.0", PYTORCH_MPS_LOW_WATERMARK_RATIO="0.9")
    p = subprocess.Popen([sys.executable, __file__, "--worker", json.dumps(spec)], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, env=env, start_new_session=True)
    peak, killed = [0.0], [None]

    def watch():
        while p.poll() is None:
            try:
                g = rss_gb(p.pid)
            except Exception:
                break
            peak[0] = max(peak[0], g)
            if g > RSS_LIMIT_GB:
                killed[0] = f"memory > {RSS_LIMIT_GB:.0f} GB"
                os.killpg(p.pid, 9)
                break
            time.sleep(0.25)

    threading.Thread(target=watch, daemon=True).start()
    try:
        out, err = p.communicate(timeout=TIMEOUT_S + 120)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, 9)
        out, err = p.communicate()
        return {"error": f"timeout > {TIMEOUT_S} s", "peak_rss_gb": peak[0]}
    if killed[0]:
        return {"error": killed[0], "peak_rss_gb": peak[0]}
    lines = [l for l in out.splitlines() if l.startswith("{")]
    if p.returncode != 0 or not lines:
        msg = (err.strip().splitlines() or ["?"])[-1]
        return {"error": msg[:160], "peak_rss_gb": peak[0]}
    r = json.loads(lines[-1])
    r["peak_rss_gb"] = peak[0]
    return r


# ----------------------------------------------------------------------------- report
def render(results: list[dict]) -> str:
    def fmt(r):
        if r is None:
            return "–"
        if "error" in r:
            e = r["error"]
            return "OOM" if "memory" in e.lower() or "MemoryError" in e else ("timeout" if "timeout" in e else "error")
        return f"{r['seconds']:.2f}"

    by = {}
    for r in results:
        by[(r["workload"], r["dataset"], r["engine"])] = r
    lines = ["| workload | dataset | input | output | iters | pdl MPS (s) | pdl MPS host loop (s) | Soufflé 15T (s) | pdl vs Soufflé |",
             "|---|---|---|---|---|---|---|---|---|"]
    for w, (_, outs, dsets) in WORKLOADS.items():
        for d in dsets:
            m, h, s = by.get((w, d, "mps")), by.get((w, d, "mps-host")), by.get((w, d, "souffle"))
            if not (m or h or s):
                continue
            ok = m if m and "error" not in m else (h if h and "error" not in h else None)
            size = ok["sizes"][outs[0]] if ok else (s["sizes"][outs[0]] if s and "error" not in s else None)
            iters = ok.get("iterations", "") if ok else ""
            sp = (f"{s['seconds'] / m['seconds']:.1f}×" if m and s and "error" not in m and "error" not in s else "–")
            name = GRAPHS.get(d, d)
            inp = (m or h or s or {}).get("input", "")
            lines.append(f"| {w} | {name} | {inp} | {size:,} | {iters} | {fmt(m)} | {fmt(h)} | {fmt(s)} | {sp} |"
                         if size is not None else
                         f"| {w} | {name} | {inp} | – | {iters} | {fmt(m)} | {fmt(h)} | {fmt(s)} | {sp} |")
    return "\n".join(lines) + "\n"


def retry(fn, attempts=60):
    """(a file-sync client, e.g. a cloud drive, may briefly lock files it uploads: try again)"""
    for i in range(attempts):
        try:
            return fn()
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker")
    ap.add_argument("--only", nargs="*", default=list(WORKLOADS))
    ap.add_argument("--datasets", nargs="*")
    ap.add_argument("--engines", nargs="*", default=["mps", "mps-host", "souffle"])
    args = ap.parse_args()
    if args.worker:
        print(json.dumps(worker(json.loads(args.worker))), flush=True)
        return
    jsonl = ROOT / "bench" / "results_real.jsonl"
    results = retry(lambda: [json.loads(l) for l in open(jsonl)]) if jsonl.exists() else []
    done = {(r["workload"], r["dataset"], r["engine"]) for r in results}
    for w in args.only:
        for d in WORKLOADS[w][2]:
            if args.datasets and d not in args.datasets and GRAPHS.get(d) not in args.datasets:
                continue
            n_in = sum(len(a) for a in load(w, d).values())
            for eng in args.engines:
                if (w, d, eng) in done:
                    continue
                t = time.perf_counter()  # the RSS watchdog protects the machine from oversized runs
                r = run_isolated({"workload": w, "dataset": d, "engine": eng})
                r["wall_s"] = time.perf_counter() - t
                r.update(workload=w, dataset=d, engine=eng, input=f"{n_in:,}")
                print(json.dumps(r), flush=True)
                retry(lambda: open(jsonl, "a").write(json.dumps(r) + "\n"))
                results.append(r)
            retry(lambda: (ROOT / "bench" / "results_real.md").write_text(render(results)))
    retry(lambda: (ROOT / "bench" / "results_real.md").write_text(render(results)))


if __name__ == "__main__":
    main()
