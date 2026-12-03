"""Generate the manual's generated parts, and build the PDF.

    python docs/build.py            generate docs/manual/generated/*.tex
    python docs/build.py --pdf      ... and build docs/manual/pdl-manual.pdf (latexmk)

Generated:
  reference.tex   the reference appendix, from docs/language.md (the language's definition:
                  one entry per construct; tests/test_reference.py runs its examples)
  snippets/       the manual's excerpts of example programs: a region between the comment
                  lines `% @manual NAME` and `% @end` in a .lp or .pl file under examples/
                  becomes snippets/NAME.lp (or .pl), shown by \\snippet{NAME}. Regions of one
                  NAME in one file are its parts, joined (the lesson's queries can sit between).
                  `% @manual NAME model p/2 q/1` marks a snippet that is a program of its own:
                  its model is made too (the parts run alone, showing p/2 and q/1; with no
                  predicates named, every atom)
  models/         the model `pdl` prints for each examples/lp/NAME/NAME.lp and for each snippet
                  marked `model`, shown by \\model{NAME}

Nothing here needs more than Python's standard library; the PDF needs a LaTeX installation
with latexmk.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUT = DOCS / "manual" / "generated"


# ---------------------------------------------------------------- Markdown subset -> LaTeX
_TEX = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#",
        "%": r"\%", "_": r"\_", "^": r"\^{}", "~": r"\textasciitilde{}"}


def tex(s: str) -> str:
    """Plain text with LaTeX's special characters escaped."""
    return "".join(_TEX.get(c, c) for c in s)


def inline(s: str) -> str:
    """A line of Markdown text: `code`, **bold**, *emphasis*, [text](url)."""
    out = []
    for i, part in enumerate(re.split(r"(`[^`]+`)", s)):
        if i % 2:
            out.append(r"\code{" + tex(part[1:-1]) + "}")
            continue
        t = tex(part)
        t = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", t)
        t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\\emph{\1}", t)
        t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", t)
        out.append(t)
    return "".join(out)


def cells(line: str) -> list[str]:
    """The cells of a table row (a `\\|` inside a cell is a literal bar)."""
    line = line.strip().strip("|").replace(r"\|", "\0")
    return [c.strip().replace("\0", "|") for c in line.split("|")]


def table(rows: list[str]) -> str:
    head, body = cells(rows[0]), [cells(r) for r in rows[2:]]
    spec = "@{}" + "l" * (len(head) - 1) + "X@{}"
    lines = [r"\begin{center}\small", r"\begin{tabularx}{\linewidth}{" + spec + "}", r"\toprule",
             " & ".join(r"\textbf{" + inline(c) + "}" if c else "" for c in head) + r" \\", r"\midrule"]
    lines += [" & ".join(inline(c) for c in r) + r" \\" for r in body]
    lines += [r"\bottomrule", r"\end{tabularx}", r"\end{center}"]
    return "\n".join(lines)


def code(kind: str, src: str) -> str:
    if kind == "pdl":
        return "\\begin{lstlisting}\n" + src + "\\end{lstlisting}"
    if kind == "syntax":
        return "\\begin{lstlisting}[style=grammar]\n" + src + "\\end{lstlisting}"
    return "\\begin{lstlisting}[language={}]\n" + src + "\\end{lstlisting}"


def markdown(text: str, levels=("section", "subsection", "subsubsection")) -> str:
    """The Markdown subset of docs/language.md as LaTeX. '#' headings map to `levels`."""
    lines = text.splitlines()
    out, para, i = [], [], 0

    def flush():
        if para:
            out.append(inline(" ".join(para)))
            out.append("")
            para.clear()
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^(#{1,3}) (.*)$", ln)
        if m:
            flush()
            level = levels[len(m.group(1)) - 1]
            title = m.group(2).strip()
            out.append(f"\\{level}{{{inline(title)}}}\\label{{ref:{re.sub(r'[^a-z0-9]+', '-', title.lower())}}}")
            i += 1
            continue
        if ln.startswith("```"):
            flush()
            kind, j = ln[3:].strip(), i + 1
            while not lines[j].startswith("```"):
                j += 1
            out.append(code(kind, "\n".join(lines[i + 1:j]) + "\n"))
            i = j + 1
            continue
        if ln.startswith("|"):
            flush()
            j = i
            while j < len(lines) and lines[j].startswith("|"):
                j += 1
            out.append(table(lines[i:j]))
            i = j
            continue
        if re.match(r"^- ", ln):
            flush()
            items = []
            while i < len(lines) and (lines[i].startswith("- ") or (lines[i].startswith("  ") and items)):
                if lines[i].startswith("- "):
                    items.append(lines[i][2:].strip())
                else:
                    items[-1] += " " + lines[i].strip()
                i += 1
            out.append("\\begin{itemize}\n" + "\n".join(r"\item " + inline(it) for it in items) + "\n\\end{itemize}")
            continue
        if not ln.strip():
            flush()
        else:
            para.append(ln.strip())
        i += 1
    flush()
    return "\n".join(out).strip() + "\n"


def reference() -> str:
    """The reference appendix from docs/language.md (its preamble, the conventions of the
    file, is replaced by an introduction for readers of the manual)."""
    text = (DOCS / "language.md").read_text()
    body = text[text.index("\n## "):]
    intro = (r"\section{Reference manual}\label{app:reference}" "\n\n"
             "This appendix defines the language construct by construct, and the built-in commands of "
             r"the toplevel and the command line. In grammar, \code{[x]} is optional, \code{x ...} "
             r"repeats and \code{a | b} is a choice. Examples show the toplevel's answers under each "
             r"query \code{\% ?- goal.} The appendix is generated from \code{docs/language.md}, "
             "the language's definition, whose examples are run by the tests.\n\n")
    return intro + markdown(body, levels=("section", "subsection", "subsubsection"))


# ---------------------------------------------------------------- snippets and models
SNIP = re.compile(r"^%+ @manual (\w+)([^\n]*)\n(.*?)^%+ @end[^\n]*$", re.S | re.M)
MODEL = re.compile(r"\s+model\b([^(]*)")       # (after the name: model p/2 q/1 ... (a comment))


def snippet_regions(root: Path = ROOT) -> dict:
    """{NAME: (path, suffix, text, shown)}: the regions marked in the example files, a NAME's
    parts in one file joined. shown: None (not a program of its own), [] (its model: every
    atom) or the predicates its model shows, as ["p/2", ...]."""
    out = {}
    for p in sorted((root / "examples").rglob("*.*")):
        if p.suffix not in (".lp", ".pl"):
            continue
        for m in SNIP.finditer(p.read_text()):
            name, rest, text = m.group(1), m.group(2), m.group(3)
            if not name.isalpha():
                raise SystemExit(f"{p}: snippet names are letters only (LaTeX macro names): {name}")
            if name in out and out[name][0] != p:
                raise SystemExit(f"{p}: snippet {name} is also in {out[name][0]}")
            mm = MODEL.match(rest)
            shown = re.findall(r"\w+/\d+", mm.group(1)) if mm else None
            if name in out:             # (a further part)
                _, _, text0, shown0 = out[name]
                text = text0 + "\n" + text     # (a blank line between parts)
                shown = shown0 if shown is None else (shown0 or []) + shown
            out[name] = (p, p.suffix, text, shown)
    return out


def snippets() -> str:
    """The regions marked in the example files (% @manual NAME ... % @end) as files
    generated/snippets/NAME.lp, and \\snippetsrcNAME macros naming their source files."""
    d = OUT / "snippets"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    out = []
    for name, (p, suffix, text, _) in snippet_regions().items():
        (d / f"{name}{suffix}").write_text(text)
        rel = p.relative_to(ROOT).as_posix()
        out.append(f"\\expandafter\\def\\csname snippetsrc{name}\\endcsname{{{tex(rel)}}}"
                   f"\\expandafter\\def\\csname snippetext{name}\\endcsname{{{suffix[1:]}}}")
    return "\n".join(out) + "\n"


def model_atoms(path: Path, device: str = "cpu") -> list[str]:
    """The atoms of the model `pdl FILE` prints, sorted."""
    import io
    import json
    from contextlib import redirect_stdout
    sys.path.insert(0, str(ROOT))
    from pdl import cli
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.main([str(path), "--outf=2", "--device", device])
    return sorted(json.loads(buf.getvalue())["Call"][0]["Witnesses"][0]["Value"])


def snippet_model(text: str, shown: list[str], device: str = "cpu") -> list[str]:
    """The model of a snippet's text run alone (its :- show directives: the predicates named)."""
    with tempfile.TemporaryDirectory() as d:
        f = Path(d, "snippet.lp")
        f.write_text(text + "".join(f":- show({s}).\n" for s in shown))
        return model_atoms(f, device)


def snippet_models(root: Path = ROOT, device: str = "cpu") -> dict:
    """{NAME: atoms}: the model of each snippet marked `model`."""
    return {name: snippet_model(text, shown, device)
            for name, (_, _, text, shown) in snippet_regions(root).items() if shown is not None}


def models():
    """generated/models/NAME.txt: the model `pdl` prints for each examples/lp/NAME/NAME.lp and
    for each snippet marked `model`, atoms sorted and wrapped (the manual's example outputs;
    tests/test_examples.py checks them)."""
    d = OUT / "models"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    found = {p.stem: model_atoms(p)
             for p in sorted(q for q in (ROOT / "examples" / "lp").glob("*/*.lp") if q.stem == q.parent.name and not q.with_suffix(".pl").is_file())}   # (each example: lp/NAME/NAME.lp; not one SWI-Prolog feeds)
    for name, atoms in snippet_models().items():
        if name in found:
            raise SystemExit(f"snippet {name}: examples/lp/{name} has that name too (one model each)")
        found[name] = atoms
    for name, atoms in found.items():
        lines, cur = [], ""
        for a in atoms:
            if cur and len(cur) + 1 + len(a) > 100:
                lines.append(cur)
                cur = a
            else:
                cur = f"{cur} {a}" if cur else a
        lines.append(cur)
        (d / f"{name}.txt").write_text("\n".join(lines) + "\n")


def generate():
    OUT.mkdir(parents=True, exist_ok=True)
    head = "% generated by docs/build.py - do not edit\n"
    (OUT / "reference.tex").write_text(head + reference())
    (OUT / "snippets.tex").write_text(head + snippets())
    version = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)
    (OUT / "version.tex").write_text(head + f"\\def\\pdlversion{{{version}}}\n")
    models()


def pdf():
    """Build the PDF in a temporary directory (latexmk's files stay out of the repository)."""
    if not shutil.which("latexmk"):
        raise SystemExit("latexmk not found: install a LaTeX distribution to build the PDF")
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", f"-outdir={d}",
                            "pdl-manual.tex"], cwd=DOCS / "manual", capture_output=True, text=True)
        if r.returncode:
            log = Path(d, "pdl-manual.log")
            sys.stderr.write(log.read_text()[-3000:] if log.exists() else r.stdout[-3000:])
            raise SystemExit("LaTeX failed")
        shutil.copy(Path(d, "pdl-manual.pdf"), DOCS / "manual" / "pdl-manual.pdf")


if __name__ == "__main__":
    generate()
    if "--pdf" in sys.argv:
        pdf()
