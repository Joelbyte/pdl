"""docs/language.md, the definition of the language: every example program in it (a code
block marked pdl) loads without error, and every query written in it (% ?- goal.) still gives
the answer written under it (lines '%    ...'), as in examples/tour.

    python tests/test_reference.py --write     fill in / refresh the answers in the file
"""
import io
import re
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_tour import ANSWER, QUERY, run_lp   # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "docs" / "language.md"
BLOCK = re.compile(r"^```pdl\n(.*?)^```", re.S | re.M)


def examples(text: str):
    """(line number, source) of every pdl block."""
    return [(text[:m.start()].count("\n") + 2, m.group(1)) for m in BLOCK.finditer(text)]


def queries(src: str):
    """(line index in the block, goal, the answer lines written under it)."""
    lines = src.splitlines()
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


def answer(src: str, goals: list[str]) -> tuple[list[list[str]], str]:
    """The toplevel's answers for each goal, and what it said while loading."""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "example.lp"
        p.write_text(src)
        from pdl import repl
        out = io.StringIO()
        try:
            repl.main([str(p)], device="cpu", inp=io.StringIO(""), out=out)
            return run_lp(p, goals) if goals else [], out.getvalue()
        except Exception as ex:   # (an engine failure, not a program error: reported, not raised)
            return [[f"ERROR: {type(ex).__name__}: {ex}"] for _ in goals], f"ERROR: {type(ex).__name__}: {ex}"


CASES = examples(SPEC.read_text())


@pytest.mark.parametrize("line,src", CASES, ids=[f"line{n}" for n, _ in CASES])
def test_reference_example(line, src):
    qs = queries(src)
    got, loading = answer(src, [g for _, g, _ in qs])
    assert "ERROR" not in loading, f"docs/language.md:{line}: {loading}"
    for (i, goal, want), have in zip(qs, got):
        assert have == want, f"docs/language.md:{line + i}: ?- {goal}\n  written: {want}\n  now:     {have}"
        assert not any(ln.startswith("ERROR") for ln in have), f"docs/language.md:{line + i}: {have}"


def write():
    text = SPEC.read_text()
    out, pos = [], 0
    for m in BLOCK.finditer(text):
        src = m.group(1)
        qs = queries(src)
        got, _ = answer(src, [g for _, g, _ in qs])
        lines = src.splitlines()
        new, skip = [], set()
        for (i, _, want), have in zip(qs, got):
            skip.update(range(i + 1, i + 1 + len(want)))
        by_line = {i: have for (i, _, _), have in zip(qs, got)}
        for i, ln in enumerate(lines):
            if i in skip:
                continue
            new.append(ln)
            if i in by_line:
                new.extend(ANSWER + a for a in by_line[i])
        out.append(text[pos:m.start(1)] + "\n".join(new) + "\n")
        pos = m.end(1)
    out.append(text[pos:])
    SPEC.write_text("".join(out))


if __name__ == "__main__":
    if "--write" in sys.argv:
        write()
    else:
        sys.exit(pytest.main([__file__, "-q"]))
