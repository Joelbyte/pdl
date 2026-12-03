"""Fischer's mutual-exclusion protocol as a timed automaton, checked with constrained Datalog.

    python examples/python/fischer/fischer.py [N ...]

Process i:  idle --(id = 0, x_i := 0)--> req --(x_i <= k, id := i, x_i := 0)--> wait
            wait --(id = 0, x_i := 0)--> req,   wait --(x_i > k, id = i)--> cs --(id := 0)--> idle
            invariant of req: x_i <= k
Clocks use difference constraints only: T is the current time and R_i the time of x_i's last
reset (x_i = T - R_i). A state is (locations, id ; T, R_1..R_n) — a zone per discrete state.
Mutual exclusion holds iff no reachable state has two processes in cs. The "broken" variant
lets wait -> cs fire at x_i >= k: then two processes can enter (integer time).
"""
from __future__ import annotations

import gc
import sys
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # (the repository: pdl)
from pdl import Engine  # noqa: E402

K = 2  # the protocol constant
NO_INV = 50


def program(n: int, broken: bool = False) -> str:
    L = [f"L{i}" for i in range(n)]
    R = [f"R{i}" for i in range(n)]

    def state(locs, ident, t, rs):
        return f"state({', '.join(locs)}, {ident} ; {t}, {', '.join(rs)})"

    # all clocks start at 0: R_i = T. No absolute time is fixed (no T = 0), so every zone is
    # invariant under translation — only clock values (differences) are kept, as in TA tools
    lines = [state(["idle"] * n, 0, "T", R) + " :- " + ", ".join(f"{r} = T" for r in R) + "."]
    # time passes: T grows; every process in req keeps x_i <= k (inv(req, k); others unbounded)
    lines.append(state(L, "Id", "T2", R) + " :- " + state(L, "Id", "T1", R) + ", T2 >= T1, " +
                 ", ".join(f"inv({L[i]}, C{i}), T2 =< {R[i]} + C{i}" for i in range(n)) + ".")
    guard = f"T >= R{{i}} + {K}" if broken else f"T >= R{{i}} + {K + 1}"
    for i in range(n):
        def at(loc, locs=L):
            return [loc if j == i else locs[j] for j in range(n)]

        def reset(rs=R):
            return [("T" if j == i else rs[j]) for j in range(n)]
        lines += [
            state(at("req"), 0, "T", reset()) + " :- " + state(at("idle"), 0, "T", R) + ".",
            state(at("wait"), i + 1, "T", reset()) + " :- " + state(at("req"), "Id", "T", R) + f", T =< R{i} + {K}.",
            state(at("req"), 0, "T", reset()) + " :- " + state(at("wait"), 0, "T", R) + ".",
            state(at("cs"), i + 1, "T", R) + " :- " + state(at("wait"), i + 1, "T", R) + ", " + guard.format(i=i) + ".",
            state(at("idle"), 0, "T", R) + " :- " + state(at("cs"), "Id", "T", R) + ".",
        ]
    for i in range(n):
        for j in range(i + 1, n):
            locs = ["cs" if k in (i, j) else f"_" for k in range(n)]
            lines.append(f"violation({i}, {j}) :- " + state(locs, "_", "_", ["_"] * n) + ".")
    lines.append("discrete(" + ", ".join(L) + ", Id) :- " + state(L, "Id", "_", ["_"] * n) + ".")
    return "\n".join(lines)


def run(n, device, broken=False):
    if device == "mps":
        gc.collect()             # engines hold reference cycles: free earlier runs' tensors,
        torch.mps.empty_cache()  # then their cached buffers (they would count against this run)
    eng = Engine(program(n, broken), device=device, clp_bound=K + 1)
    # "no invariant": any bound above the widening constant K + 1 acts as +inf; a small one keeps
    # the key width small (a 1000 would make 7 ground columns too wide for one packed key)
    eng.add_facts("inv", [("req", K), ("idle", NO_INV), ("wait", NO_INV), ("cs", NO_INV)])
    t0 = time.perf_counter()
    eng.run()
    return time.perf_counter() - t0, eng


def main():
    sizes = [int(a) for a in sys.argv[1:]] or [2, 3, 4, 5, 6]
    print("| processes | discrete states | zones | iterations | mutual exclusion | broken variant | CPU s | MPS s |",
          flush=True)
    print("|---|---|---|---|---|---|---|---|", flush=True)
    gpu = "mps" if torch.backends.mps.is_available() else "cpu"
    for n in sizes:
        tm, e = run(n, gpu)
        it, disc, zones = max(s.iterations for s in e.stats), e.size("discrete"), e.size("state")
        ok = "holds" if not e.tuples("violation") else f"VIOLATED {sorted(e.tuples('violation'))}"
        del e  # free its GPU memory before the next run
        tc = run(n, "cpu")[0] if n <= 5 else None   # 6 processes take minutes on the CPU
        if n <= 5:  # broken, the protocol reaches far more states (6 processes: > 1.8M zones)
            _, b = run(n, gpu, broken=True)
            bad = f"violated ({len(b.tuples('violation'))} pairs)" if b.tuples("violation") else "holds"
            del b
        else:
            bad = "–"
        print(f"| {n} | {disc:,} | {zones:,} | {it} | {ok} | {bad} | "
              f"{f'{tc:.2f}' if tc is not None else '–'} | {tm:.2f} |",
              flush=True)


if __name__ == "__main__":
    main()
