"""Benchmark: point queries from Prolog, answered by the complete model, by magic sets one
call at a time, by magic sets in one gpu_batch/1 round, and by SWI-Prolog tabling.
1. path(V, _) on sparse random graphs (few answers per query: tabling's case);
2. counting same-generation pairs, cnt(V, N), on binary trees (heavy derivations, one
   answer per query: the GPU's case). Writes bench/results_demand.md.

    python bench/bench_demand.py
"""
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdl import swi  # noqa: E402

PL = r"""
:- use_module(library(gpu)).
:- dynamic e/2, q/1.
:- table tpath/2.
tpath(X, Y) :- e(X, Y).
tpath(X, Z) :- tpath(X, Y), e(Y, Z).
setup :-
    gpu_program(full, text("fpath(X, Y) :- e(X, Y). fpath(X, Z) :- fpath(X, Y), e(Y, Z).")),
    gpu_program(dem, text("path(X, Y) :- e(X, Y). path(X, Z) :- path(X, Y), e(Y, Z)."), [demand(true)]),
    gpu_load(full, e/2), gpu_load(dem, e/2).
ms(G, T, N) :- statistics(walltime, [T0, _]), aggregate_all(count, G, N), statistics(walltime, [T1, _]), T is T1 - T0.
run(Rows) :-
    findall(V, q(V), Vs),
    ms((member(V, Vs), fpath(V, _)), TF, NF),
    gpu_program(dem, text("path(X, Y) :- e(X, Y). path(X, Z) :- path(X, Y), e(Y, Z)."), [demand(true)]), gpu_load(dem, e/2),
    ms((member(V, Vs), path(V, _)), TD, ND),
    gpu_program(dem, text("path(X, Y) :- e(X, Y). path(X, Z) :- path(X, Y), e(Y, Z)."), [demand(true)]), gpu_load(dem, e/2),
    ms(gpu_batch((member(V, Vs), path(V, _))), TB, NB),
    abolish_all_tables,
    ms((member(V, Vs), tpath(V, _)), TT, NT),
    Rows = [[full, TF, NF], [demand, TD, ND], [batch, TB, NB], [tabling, TT, NT]].
"""


SG = r"""
:- use_module(library(gpu)).
:- dynamic par/2, q/1.
:- table tsg/2.
tsg(X, Y) :- par(X, P), par(Y, P), X \== Y.
tsg(X, Y) :- par(X, A), tsg(A, B), par(Y, B).
sgms(G, T, N) :- statistics(walltime, [T0, _]), aggregate_all(count, G, N), statistics(walltime, [T1, _]), T is T1 - T0.
sgprog("sg(X, Y) :- par(X, P), par(Y, P), X != Y. sg(X, Y) :- par(X, A), sg(A, B), par(Y, B). cnt(X, sum(N)) :- sg(X, Y), N = 1.").
sg_run(Full, Tab, R) :- findall(V, q(V), Vs), sgprog(T),
    ( Full == yes -> gpu_program(sgfull, text(T)), gpu_load(sgfull, par/2),
      sgms((member(V, Vs), gpu:gpu_call(sgfull, cnt, [V, _])), TF, _) ; TF = none ),
    gpu_program(sgdem, text(T), [demand(true)]), gpu_load(sgdem, par/2),
    sgms(gpu_batch((member(V, Vs), cnt(V, _))), TB, _),
    ( Tab == yes -> abolish_all_tables, sgms((member(V, Vs), aggregate_all(count, tsg(V, _), _)), TT, _) ; TT = none ),
    R = [[full, TF, 0], [batch, TB, 0], [tabling, TT, 0]].
"""


def main():
    j = swi.init_prolog()
    path = Path(__file__).parent / "_bench_demand.pl"
    path.write_text(PL)
    j.consult(str(path))
    lines = ["| graph | queries | complete model (ms) | demand, one call at a time (ms) | demand, gpu_batch (ms) | SWI tabling (ms) | answers |",
             "|---|---|---|---|---|---|---|"]
    for n, m, k in [(2000, 2600, 20), (20000, 22000, 50), (20000, 22000, 500)]:
        rng = random.Random(1)
        j.query_once("retractall(e(_, _)), retractall(q(_))")
        for _ in range(m):
            j.query_once("assertz(e(A, B))", {"A": rng.randrange(n), "B": rng.randrange(n)})
        for v in rng.sample(range(n), k):
            j.query_once("assertz(q(V))", {"V": v})
        j.query_once("setup")
        rows = j.query_once("run(Rows)")["Rows"]
        cells = {name: (t, cnt) for name, t, cnt in rows}
        assert len({c for _, c in cells.values()}) == 1, cells
        line = f"| {n} nodes, {m} edges | {k} | " + " | ".join(str(cells[x][0]) for x in ("full", "demand", "batch", "tabling")) + \
            f" | {cells['full'][1]:,} |"
        lines.append(line)
        print(line, flush=True)
    path.unlink()
    lines += ["", "| tree | queries | complete model (ms) | demand, gpu_batch (ms) | SWI tabling (ms) |", "|---|---|---|---|---|"]
    path = Path(__file__).parent / "_bench_sg.pl"
    path.write_text(SG)
    j.consult(str(path))
    for depth, k in [(12, 200), (15, 500), (17, 500)]:
        n = 2 ** depth - 1
        rng = random.Random(1)
        j.query_once("retractall(par(_, _)), retractall(q(_))")
        j.query_once("forall(between(2, N, _C), (_P is _C // 2, assertz(par(_C, _P))))", {"N": n})
        for v in rng.sample(range(n // 2, n), k):
            j.query_once("assertz(q(V))", {"V": v})
        # (the complete model: ~4^depth / 3 pairs; tabling: out of table space at depth 17)
        r = j.query_once("sg_run(F, T, R)", {"F": "yes" if depth <= 12 else "no", "T": "yes" if depth <= 15 else "no"})["R"]
        c = {name: t for name, t, _ in r}
        line = f"| binary, depth {depth} ({n:,} nodes) | {k} | " + " | ".join(
            str(c[x]) if c[x] != "none" else "out of memory" if x == "full" else "out of table space"
            for x in ("full", "batch", "tabling")) + " |"
        lines.append(line)
        print(line, flush=True)
    path.unlink()
    (Path(__file__).parent / "results_demand.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
