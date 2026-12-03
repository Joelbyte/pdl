"""Benchmark: library(fastfd) against SWI-Prolog's library(clpfd) on the problems of
problems.pl (CPU seconds, 120 s limit each). Writes results.md next to this file.

    python bench/fastfd/bench.py
"""
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent

DESCRIPTIONS = {
    "queens8_all": "8 queens, all 92 solutions",
    "queens10_all": "10 queens, all 724 solutions",
    "queens12_all": "12 queens, all 14,200 solutions",
    "queens13_all": "13 queens, all 73,712 solutions",
    "queens30_ff": "30 queens, first solution (ff)",
    "queens100_ff": "100 queens, first solution (ff)",
    "sudoku_hard": "sudoku \"platinum blonde\" (all_distinct)",
    "sendmore_x200": "SEND+MORE=MONEY, 200 times",
    "magic4": "magic square 4x4 (ff)",
    "magic5": "magic square 5x5 (ff)",
    "golomb7": "Golomb ruler, 7 marks, optimal (min)",
    "golomb8": "Golomb ruler, 8 marks, optimal (min)",
    "langford8_all": "Langford pairs n = 8, all 300",
    "knapsack30": "0/1 knapsack, 30 items, optimal (max)",
    "jobshop_ft06": "job shop ft06, optimal makespan 55 (cumulative)",
}


def run(lib):
    out = subprocess.run(["swipl", str(HERE / "run.pl"), lib], capture_output=True, text=True,
                         cwd=HERE, timeout=300).stdout
    res = {}
    for line in out.splitlines():
        name, secs, status = line.split("\t")
        res[name] = (float(secs), status)
    return res


def cell(r):
    secs, status = r
    if status == "ok":
        return f"{secs:.3f}"
    return "> 10" if status == "timeout" or secs >= 9.9 else status


def main():
    c, f = run("clpfd"), run("fastfd")
    lines = ["| problem | clpfd s | fastfd s | speedup |", "|---|---|---|---|"]
    for name in c:
        cs, fs = c[name], f[name]
        if cs[1] == "ok" and fs[1] == "ok":
            sp = f"{cs[0] / max(fs[0], 0.0005):.0f}×" if fs[0] > 0 else "—"
        elif fs[1] == "ok":
            sp = "clpfd: " + ("no answer in 120 s" if cs[1] in ("timeout", "fail") else cs[1])
        else:
            sp = ""
        lines.append(f"| {DESCRIPTIONS.get(name, name)} | {cell(cs)} | **{cell(fs)}** | {sp} |")
    text = "\n".join(lines) + "\n"
    (HERE / "results.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
