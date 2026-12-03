"""examples/tour: every query written in a file (% ?- goal.) still gives the answer written
under it (lines '%    ...'). The .lp files run in pdl's toplevel, 20_swi.pl in SWI-Prolog
with library(gpu).

    python tests/test_tour.py --write     fill in / refresh the answers in the files
"""
import io
import os
import re
import sys
from pathlib import Path

import pytest

from example_dirs import programs  # noqa: E402
ROOT = Path(__file__).resolve().parents[1]
TOUR = ROOT / "examples" / "tour"
QUERY = re.compile(r"^% \?- (.*)$")
ANSWER = "%    "


def queries(path: Path) -> list[tuple[int, str, list[str]]]:
    """(line index, goal, the answer lines written under it)."""
    lines = path.read_text().splitlines()
    out = []
    for i, line in enumerate(lines):
        m = QUERY.match(line)
        if m:
            ans, j = [], i + 1
            while j < len(lines) and lines[j].startswith(ANSWER):
                ans.append(lines[j][len(ANSWER):])
                j += 1
            out.append((i, m.group(1).strip(), ans))
    return out


def run_lp(path: Path, goals: list[str], device: str = "cpu") -> list[list[str]]:
    """The toplevel's output for each goal, after consulting the file."""
    from pdl import repl
    out = io.StringIO()
    cwd = os.getcwd()
    os.chdir(path.parent)
    try:
        repl.main([str(path)], device=device, inp=io.StringIO("\n".join(goals) + "\n"), out=out)
    finally:
        os.chdir(cwd)
    blocks = out.getvalue().split("\n?- ")[1:]
    res = [[ln for ln in b.strip().splitlines()] for b in blocks]
    res = [b for b in res if b != ["% halt"]]
    # (timings differ from run to run)
    return [[re.sub(r"\d+\.\d+ sec", "N.NNN sec", ln) for ln in b] for b in res]


from pdl.swi import SWI_ANSWERS  # noqa: E402  (the toplevel's answers as text: pdl/swi.py)


def run_swi(path: Path, goals: list[str]) -> list[list[str]]:
    """SWI-Prolog's answers for each goal (as the toplevel would print them, all answers)."""
    from pdl import swi
    pl = swi.init_prolog()
    cwd = os.getcwd()
    os.chdir(path.parent)
    try:
        pl.consult(str(path))
        pl.consult("tour_answers", SWI_ANSWERS)
        return [list(pl.query_once("tour_answers(T, L)", {"T": g})["L"]) for g in goals]
    finally:
        os.chdir(cwd)


def answers_of(path: Path, goals: list[str], device: str = "cpu") -> list[list[str]]:
    return run_swi(path, goals) if path.suffix == ".pl" else run_lp(path, goals, device)


FILES = programs(TOUR)   # (DIR/FILE: each step of the tour an example of its own; not lock files .#name)


@pytest.mark.parametrize("name", FILES)
def test_tour(name):
    path = TOUR / name
    if path.suffix == ".pl":
        pytest.importorskip("janus_swi")
    qs = queries(path)
    assert qs, f"{name} has no queries"
    got = answers_of(path, [g for _, g, _ in qs])
    for (i, goal, want), ans in zip(qs, got):
        assert ans == want, f"{name}:{i + 1}: ?- {goal}"


def write(folder: Path = TOUR, device: str = "cpu"):
    """Fill in the answers under each query of every file (python tests/test_tour.py --write)."""
    for name in programs(folder):
        path = folder / name
        qs = queries(path)
        if not qs:
            continue
        got = answers_of(path, [g for _, g, _ in qs], device)
        lines = path.read_text().splitlines()
        for (i, _, want), ans in sorted(zip(qs, got), key=lambda x: -x[0][0]):
            lines[i + 1:i + 1 + len(want)] = [ANSWER + a for a in ans]
        path.write_text("\n".join(lines) + "\n")
        print(f"{name}: {len(qs)} queries")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if "--write" in sys.argv:
        write()
