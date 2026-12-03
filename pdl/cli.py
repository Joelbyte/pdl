"""pdl on the command line, used like clingo:

    pdl [options] [files ...]           (or python -m pdl; '-', or no files and piped: standard input)
    pdl                                 at a terminal: the interactive toplevel
    pdl -i [files ...]                  the interactive toplevel (pdl/repl.py)
    pdl web [dirs or files ...]         programs as web pages (pdl/web/server.py)

A stratified program has exactly one model; it is printed like clingo's first answer:

    pdl version 0.4
    Reading from tc.lp
    Solving...
    Answer: 1
    edge(a,b) path(a,b) ...
    SATISFIABLE

    Models       : 1
    Time         : 0.012s (Load: 0.001s, Evaluation: 0.011s)

The exit code is 10 (satisfiable), as with clingo; 1 on an error. --outf=2 prints clingo's
JSON format. See pdl/program.py for the directives (#show, #const, #include, #domain) and
pdl/render.py for how constrained and weighted atoms are printed.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from .parser import ParseError
from .program import ProgramError

VERSION = "0.4"


def _device(name: str) -> str:
    """The device to evaluate on: name, or for "auto" the GPU if there is one (MPS, then CUDA)."""
    import torch
    if name != "auto":
        return name
    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def _points(s: str):
    """--points LO..HI as (lo, hi)."""
    lo, _, hi = s.partition("..")
    try:
        return int(lo), int(hi)
    except ValueError:
        raise argparse.ArgumentTypeError("expected LO..HI, e.g. 0..10") from None


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="pdl", description="Datalog with semirings and constraints, "
                                 "evaluated on the GPU (Apple MPS / CUDA) or the CPU.")
    ap.add_argument("files", nargs="*", help="program files ('-', or none when piped: standard input; none at a terminal: the toplevel)")
    ap.add_argument("-c", "--const", action="append", default=[], metavar="NAME=VALUE",
                    help="replace #const NAME (overrides the program)")
    ap.add_argument("--device", default="auto", choices=["auto", "cpu", "mps", "cuda"],
                    help="where to evaluate (default: the GPU if there is one)")
    ap.add_argument("--domain", choices=["dbm", "oct", "fd"], help="constraint domain (overrides #domain)")
    ap.add_argument("--fd-size", type=int, help="finite domains {0..N-1} (overrides #domain fd(N))")
    ap.add_argument("--fd-limit", type=int, help="most assignments per rule in finite domains")
    ap.add_argument("--points", type=_points, metavar="LO..HI",
                    help="print difference-bound / octagon atoms as their integer instances in LO..HI")
    ap.add_argument("--outf", default="0", choices=["0", "2", "text", "json"],
                    help="0/text: clingo-style text; 2/json: clingo's JSON format")
    ap.add_argument("-q", "--quiet", action="store_true", help="do not print the model")
    ap.add_argument("--stats", action="store_true", help="print strata, iterations and sizes")
    ap.add_argument("--profile", action="store_true",
                    help="print time, CPU, memory and GPU use (with -i: after each query)")
    ap.add_argument("--text", action="store_true", help="print the program as parsed (after directives "
                    "and body-aggregate lifting) and stop")
    ap.add_argument("--max-iterations", type=int, help="stop a stratum after this many iterations")
    ap.add_argument("--time-limit", type=float, metavar="SECONDS",
                    help="stop the evaluation after this long (between iterations; exit status 1)")
    ap.add_argument("-i", "--interactive", "--repl", action="store_true",
                    help="an interactive toplevel, like SWI-Prolog's (consult/1, listing/1, queries, ...)")
    ap.add_argument("--version", action="version", version=f"pdl {VERSION}")
    return ap


def _const(s: str):
    """-c NAME=VALUE as (name, value), the value read as in #const."""
    from .program import _value
    name, eq, val = s.partition("=")
    if not eq:
        raise SystemExit(f"pdl: -c expects NAME=VALUE, got {s!r}")
    return name.strip(), _value(val)


def run(args) -> int:
    """Evaluate the program of the parsed arguments and print its model (or start the
    toplevel, with -i). Returns the exit code."""
    from .program import read_files
    from . import render
    if not args.files and sys.stdin.isatty() and not (args.text or args.outf in ("2", "json")):
        args.interactive = True   # (a bare pdl at a terminal: the toplevel, as swipl; pdl - reads a program)
    if args.interactive:
        from . import repl
        return repl.main(args.files, device=args.device, domain=args.domain, fd_size=args.fd_size,
                         max_iterations=args.max_iterations, profile="true" if args.profile else None)
    if args.profile:
        from .usage import report, snapshot
        before = snapshot(_device(args.device), start=True)
    t0 = time.perf_counter()
    src = read_files(args.files or ["-"], dict(_const(c) for c in args.const))
    if args.text:
        from .parser import parse
        print("\n".join(str(r) for r in parse(src.text).rules))
        return 0
    from .engine import Engine
    domain = args.domain or src.domain or "dbm"
    kw = dict(domain=domain)
    if domain == "fd":
        kw["fd_size"] = args.fd_size or src.fd_size or 8
        kw["fd_limit"] = args.fd_limit or src.fd_limit
    device = _device(args.device)
    e = Engine(src.text, device=device, max_iterations=args.max_iterations, unknown="error", **kw)
    t1 = time.perf_counter()
    try:
        e.run(timeout=args.time_limit)
    except Exception as x:
        from .engine import Timeout
        if not isinstance(x, Timeout):
            raise
        print(f"*** time limit: the evaluation stopped after {time.perf_counter() - t1:.2f} s "
              f"(--time-limit {args.time_limit:g})", file=sys.stderr)
        return 1
    t2 = time.perf_counter()
    mod = render.model(e, src.show, args.points)
    t3 = time.perf_counter()
    atoms = [a for p in mod for a in mod[p]]
    times = {"Total": t3 - t0, "Load": t1 - t0, "Evaluation": t2 - t1, "Output": t3 - t2}
    names = args.files or ["stdin"]
    prof = report(before, snapshot(device), times["Evaluation"])[2:] if args.profile else None
    if args.outf in ("2", "json"):
        out = {"Solver": f"pdl version {VERSION}", "Input": names,
               "Call": [{"Witnesses": [] if args.quiet else [{"Value": atoms}]}],
               "Result": "SATISFIABLE", "Models": {"Number": 1, "More": "no"}, "Calls": 1,
               "Time": times, "Device": device}
        if args.stats:
            out["Stats"] = _stats(e)
        if prof:
            out["Profile"] = prof
        print(json.dumps(out, indent=2))
        return 10
    print(f"pdl version {VERSION}")
    print("Reading from " + (names[0] + (" ..." if len(names) > 1 else "")))
    print("Solving...")
    if not args.quiet:
        print("Answer: 1")
        print(" ".join(atoms))
    print("SATISFIABLE")
    print()
    print("Models       : 1")
    print("Calls        : 1")
    print(f"Time         : {times['Total']:.3f}s (Load: {times['Load']:.3f}s, "
          f"Evaluation: {times['Evaluation']:.3f}s, Output: {times['Output']:.3f}s)")
    print(f"Device       : {device}" + (f" (domain {domain})" if e.clp else ""))
    if prof:
        print(f"Profile      : {prof}")
    if args.stats:
        st = _stats(e)
        print(f"Strata       : {st['Strata']} (GPU-resident {st['GPU-resident']}, GPU tables {st['GPU tables']})")
        print(f"Iterations   : {st['Iterations']}")
        for p, n in st["Sizes"].items():
            print(f"  {p:<20} {n}")
    return 10


def _stats(e) -> dict:
    """Strata, iterations and the sizes of the shown relations of an evaluated engine (for
    --stats and the toplevel's statistics/0)."""
    from .render import internal
    return {"Strata": len(e.stats), "GPU-resident": e.resident_strata,
            "GPU tables": e.weighted_gpu_strata,
            "Iterations": sum(s.iterations for s in e.stats),
            "Sizes": {p: e.size(p) for p in sorted(e.rels) if not internal(p) and e.size(p)}}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["web"]:   # pdl web [DIRS or FILES]: programs as pages (pdl/web/server.py)
        from .web import main as web
        return web(argv[1:])
    args = parser().parse_args(argv)
    try:
        return run(args)
    except (OSError, ValueError, RuntimeError, MemoryError, ParseError, ProgramError) as ex:
        print(f"*** ERROR: {ex}", file=sys.stderr)
        return 1


def main_exit():
    """Console-script entry point (pdl): exit with clingo's codes."""
    sys.exit(main())


if __name__ == "__main__":
    main_exit()
