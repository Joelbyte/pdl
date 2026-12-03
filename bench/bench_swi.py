"""Phase-2 measurements: GPU predicates used from SWI-Prolog vs. SWI-Prolog tabling.

    python bench/bench_swi.py

Everything is driven from Prolog (timings taken inside Prolog with statistics/2), facts live
in the Prolog database first, and the GPU program is defined with library(gpu).
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bench"))
import bench  # noqa: E402
from pdl import swi  # noqa: E402

PROLOG = r"""
:- use_module(library(gpu)).
:- dynamic edge/2, alloc/2, assign/2, load/3, store/3.

:- table r_path/2, r_pts/2, r_hpts/3.
:- discontiguous r_pts/2.
r_path(X, Y) :- edge(X, Y).
r_path(X, Z) :- r_path(X, Y), edge(Y, Z).
r_pts(V, O) :- alloc(V, O).
r_pts(V, O) :- assign(V, U), r_pts(U, O).
r_hpts(O1, F, O2) :- store(U, F, V), r_pts(U, O1), r_pts(V, O2).
r_pts(V, O2) :- load(V, U, F), r_pts(U, O1), r_hpts(O1, F, O2).

ms(Goal, Ms) :- statistics(walltime, [T0, _]), once(Goal), statistics(walltime, [T1, _]), Ms is T1 - T0.
msf(Goal, Ms) :- get_time(T0), once(Goal), get_time(T1), Ms is (T1 - T0) * 1000.
first(G) :- (G -> true ; true).

% average microseconds per call of Goal over the list Vs (Goal = V^G)
per_call(V^G, Vs, Us) :-
    length(Vs, N),
    get_time(T0), forall(member(V, Vs), (G -> true ; true)), get_time(T1),
    Us is (T1 - T0) * 1e6 / N.
"""


def main():
    janus = swi.init_prolog()
    tmp = Path(tempfile.mkdtemp(prefix="pdl-swi-"))
    (tmp / "b.pl").write_text(PROLOG)
    janus.consult(str(tmp / "b.pl"))
    q = lambda goal, **kw: janus.query_once(goal, kw)
    rng = np.random.default_rng(42)
    benches = {t: (d, out) for key, t, src, d, out in bench.benchmarks(1.0, rng)}
    rows = []

    def facts_file(data):
        f = tmp / f"facts_{len(rows)}.pl"
        with open(f, "w") as fh:
            for p, a in data.items():
                fh.write("\n".join(f"{p}({','.join(map(str, r))})." for r in a.tolist()) + "\n")
        return f

    # ---------------------------------------------------------------- TC random graph
    data, _ = benches["TC random graph"]
    q("retractall(edge(_,_))")
    janus.consult(str(facts_file(data)))
    n_nodes = int(data["edge"].max()) + 1
    tc = "gpu_program(tc, [(path(_X, _Y) :- edge(_X, _Y)), (path(_X, _Z) :- path(_X, _Y), edge(_Y, _Z))])"
    q(tc)
    q("gpu_load(tc, edge/2), gpu_evaluate(tc)")  # warm (kernel compilation at this size)
    q(tc)  # fresh program: the measured evaluation below is a full one
    load_ms = q("ms(gpu_load(tc, edge/2), Ms)")["Ms"]
    eval_ms = q("ms(gpu_evaluate(tc), Ms)")["Ms"]
    st = q("gpu_stats(tc, S)")["S"]
    swi_ms = q("abolish_all_tables, ms(aggregate_all(count, r_path(_, _), _), Ms)")["Ms"]
    vs = [int(v) for v in np.random.default_rng(1).integers(0, n_nodes, 2000)]
    ws = [int(v) for v in np.random.default_rng(2).integers(0, n_nodes, 2000)]
    pairs = [[a, b] for a, b in zip(vs, ws)]
    idx_ms = q("ms((path(0, _) -> true ; true), A), ms((path(_, 0) -> true ; true), B), Ms is A + B")["Ms"]
    gpu_first = q("per_call(_V^path(_V, _), Vs, Us)", Vs=vs)["Us"]
    swi_first = q("per_call(_V^r_path(_V, _), Vs, Us)", Vs=vs)["Us"]
    gpu_all = q("per_call(_V^(forall(path(_V, _), true)), Vs, Us)", Vs=vs[:300])["Us"]
    swi_all = q("per_call(_V^(forall(r_path(_V, _), true)), Vs, Us)", Vs=vs[:300])["Us"]
    gpu_mem = q("per_call([_A,_B]^path(_A, _B), Ps, Us)", Ps=pairs)["Us"]
    swi_mem = q("per_call([_A,_B]^r_path(_A, _B), Ps, Us)", Ps=pairs)["Us"]
    gpu_enum = q("ms(aggregate_all(count, path(_, _), _), Ms)")["Ms"]
    swi_enum = q("ms(aggregate_all(count, r_path(_, _), _), Ms)")["Ms"]
    gpu_cnt = q("ms(gpu_count(tc, path(_, _), _), Ms)")["Ms"]
    avg_answers = st["sizes"][0][1] / n_nodes

    # updates: insert, then ask path(0, _) (the evaluation is triggered by the query)
    present = set(map(tuple, data["edge"].tolist()))
    urng = np.random.default_rng(7)

    def fresh_edges(k, new_sink=False):
        out = []
        while len(out) < k:
            a, b = int(urng.integers(0, n_nodes)), int(urng.integers(0, n_nodes))
            if new_sink:
                b = n_nodes + len(out) + 1000 * new_sink
            if (a, b) not in present:
                present.add((a, b))
                out.append([a, b])
        return out

    def path_size():
        return dict(map(tuple, q("gpu_stats(tc, S)")["S"]["sizes"]))["path"]

    def gpu_update(goal, **kw):
        before = path_size()
        ms = q(f"msf(({goal}, first(path(0, _))), Ms)", **kw)["Ms"]
        s = q("gpu_stats(tc, S)")["S"]
        return ms, 1000 * s["run_s"], s["mode"], path_size() - before

    def summarize(rs):
        ms = np.median([r[0] for r in rs]); run = np.median([r[1] for r in rs])
        new = np.median([r[3] for r in rs]); modes = {r[2] for r in rs}
        return f"{ms:.1f} ms (engine update {run:.1f} ms; median {new:,.0f} new answers; {'/'.join(sorted(modes))})"

    q("first(path(0, _)), first(path(_, 0))")  # both indexes exist: updates must maintain them
    upd_one = [gpu_update("gpu_assert(tc, edge(A, B))", A=a, B=b) for a, b in fresh_edges(15)]
    upd_sink = [gpu_update("gpu_assert(tc, edge(A, B))", A=a, B=b) for a, b in fresh_edges(15, new_sink=1)]
    upd_batch = [gpu_update("gpu_load(tc, edge/2, T)", T=fresh_edges(100)) for _ in range(5)]
    upd_full = [gpu_update("gpu_retract(tc, edge(999999, 999999))") for _ in range(3)]  # forces from-scratch
    swi_upd = [q("msf((assertz(edge(A, B)), abolish_all_tables, first(r_path(0, _))), Ms)", A=a, B=b)["Ms"]
               for a, b in fresh_edges(15)]
    a, b = fresh_edges(1)[0]
    swi_full = q("msf((assertz(edge(A, B)), abolish_all_tables, aggregate_all(count, r_path(_, _), _)), Ms)",
                 A=a, B=b)["Ms"]
    swi_upd = f"{np.median(swi_upd):.1f} ms re-tabling path(0,_) only; {swi_full:.0f} ms for all of path"
    rows += [
        ("TC random graph (2.6M answers)", "bulk load 4k facts from Prolog DB", f"{load_ms} ms", "–"),
        ("", "full evaluation", f"{eval_ms} ms (run {1000 * st['run_s']:.0f} ms)", f"{swi_ms} ms"),
        ("", "build CPU index for path(+,-) and path(-,+) (once per evaluation)", f"{idx_ms} ms", "–"),
        ("", "point query path(+,-), first answer", f"{gpu_first:.1f} µs", f"{swi_first:.1f} µs (new table per call)"),
        ("", f"point query path(+,-), all ≈{avg_answers:.0f} answers", f"{gpu_all:.0f} µs", f"{swi_all:.0f} µs"),
        ("", "membership path(+,+)", f"{gpu_mem:.1f} µs", f"{swi_mem:.1f} µs"),
        ("", "enumerate all answers into Prolog", f"{gpu_enum} ms", f"{swi_enum} ms"),
        ("", "count all answers (gpu_count/3)", f"{gpu_cnt} ms", "–"),
        ("", "assert 1 new edge, then path(0,_) — incremental", summarize(upd_one), swi_upd),
        ("", "assert 1 edge to a new node, then path(0,_) — incremental", summarize(upd_sink), "–"),
        ("", "gpu_load 100 new edges, then path(0,_) — incremental", summarize(upd_batch), "–"),
        ("", "any retract, then path(0,_) — full re-evaluation", summarize(upd_full), "–"),
    ]

    # ---------------------------------------------------------------- points-to
    data, _ = benches["Andersen points-to (synthetic)"]
    q("retractall(alloc(_,_)), retractall(assign(_,_)), retractall(load(_,_,_)), retractall(store(_,_,_))")
    t = time.perf_counter()
    janus.consult(str(facts_file(data)))
    consult_s = time.perf_counter() - t
    q("gpu_program(pta, [(pts(_V, _O) :- alloc(_V, _O)), (pts(_V, _O) :- assign(_V, _U), pts(_U, _O)),"
      " (hpts(_O1, _F, _O2) :- store(_U, _F, _V), pts(_U, _O1), pts(_V, _O2)),"
      " (pts(_V, _O2) :- load(_V, _U, _F), pts(_U, _O1), hpts(_O1, _F, _O2))])")
    load_ms = q("ms(forall(member(_P, [alloc/2, assign/2, load/3, store/3]), gpu_load(pta, _P)), Ms)")["Ms"]
    q("gpu_evaluate(pta)")
    q("gpu_assert(pta, alloc(0, 0)), gpu_retract(pta, alloc(0, 0))")  # force a second, warm evaluation
    eval_ms = q("ms(gpu_evaluate(pta), Ms)")["Ms"]
    st = q("gpu_stats(pta, S)")["S"]
    nv = int(data["assign"].max()) + 1
    vs = [int(v) for v in np.random.default_rng(3).integers(0, nv, 2000)]
    q("(pts(0, _) -> true ; true)")
    gpu_first = q("per_call(_V^pts(_V, _), Vs, Us)", Vs=vs)["Us"]
    gpu_all = q("per_call(_V^(forall(pts(_V, _), true)), Vs, Us)", Vs=vs[:300])["Us"]
    gpu_enum = q("ms(aggregate_all(count, pts(_, _), _), Ms)")["Ms"]
    q("first(pts(0, _)), first(pts(_, 0))")
    prng = np.random.default_rng(11)
    pta_upd = []
    for _ in range(10):
        before = dict(map(tuple, q("gpu_stats(pta, S)")["S"]["sizes"]))["pts"]
        ms = q("msf((gpu_assert(pta, assign(A, B)), first(pts(0, _))), Ms)",
               A=int(prng.integers(0, nv)), B=int(prng.integers(0, nv)))["Ms"]
        s = q("gpu_stats(pta, S)")["S"]
        pta_upd.append((ms, 1000 * s["run_s"], s["mode"], dict(map(tuple, s["sizes"]))["pts"] - before))
    rows += [
        ("Points-to (3.8M answers)", f"bulk load 1.0M facts from Prolog DB (consult: {consult_s:.1f} s)", f"{load_ms} ms", "–"),
        ("", "full evaluation", f"{eval_ms} ms (run {1000 * st['run_s']:.0f} ms)", "> 120 s (did not finish)"),
        ("", "point query pts(+,-), first answer", f"{gpu_first:.1f} µs", "–"),
        ("", "point query pts(+,-), all answers", f"{gpu_all:.0f} µs", "–"),
        ("", "enumerate all answers into Prolog", f"{gpu_enum} ms", "–"),
        ("", "assert 1 assign/2 fact, then pts(0,_) — incremental", summarize(pta_upd), "–"),
    ]

    hdr = "| workload | operation | library(gpu) | SWI-Prolog tabling |\n|---|---|---|---|"
    lines = [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in rows]
    print(hdr)
    print("\n".join(lines))
    out = ROOT / "bench" / "results_swi.md"
    out.write_text(hdr + "\n" + "\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
