"""pdl web --export DIR: the pages as a static site (GitHub Pages; any web server).

    python -m pdl.web --export site                 # the tour, the GPU examples, the games
    python -m pdl.web --export site examples/tour   # some directories only

The site holds what the server would send for every program, computed now (programs.json and
programs/*.json: the pictures, the queries' places), and pdl itself for the browser: pdl.zip
(pdl's Python package and the program files), which static/worker.js runs in Pyodide, with
pdl/numpy_torch.py for PyTorch, when the visitor edits and runs a program, asks a query, or
plays a program's own page (a game, a simulation). Nothing is saved: the files are the site's.

Layout (as the server's URLs, relative to the site root):
    index.html, static/*          the page (static/site.js says: no server)
    programs.json, programs/      the listing, each program's evaluation
    app/DIR/*                     the programs' own pages (%! app NAME.html) and their scripts
    pdl.zip                       for the browser
"""
from __future__ import annotations

import io
import json
import re
import shutil
import zipfile
from pathlib import Path

from .server import APP_TYPES, LOCAL_FILES, STATIC, Workspace

PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/"
USE_PYTHON = re.compile(r":-\s*use_python\(\s*'([^']+)'")
PACKAGE = Path(__file__).resolve().parents[1]          # pdl/


def file_name(name: str) -> str:
    """programs/<this>: a program's name as a file name (as pdl.js computes it)."""
    return "".join(c if c.isalnum() or c in "_.-" else "--" for c in name) + ".json"


def export(out: Path, roots: list[Path], device: str = "cpu", pyodide: str = PYODIDE, log=print) -> Path:
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    (out / "static").mkdir(parents=True)
    (out / "programs").mkdir()
    for f in STATIC.iterdir():
        if f.is_file():
            shutil.copy(f, out / ("index.html" if f.name == "index.html" else f"static/{f.name}"))
    ws = Workspace(roots, device)
    names = [d.name for d, _ in ws.sources]
    rels = [Path("examples") / n for n in names]   # (where the worker finds them, in pdl.zip)
    (out / "static" / "site.js").write_text(
        "// the static site (pdl web --export): no server; pdl runs in the browser (static/worker.js)\n"
        f"window.PDL_STATIC = {json.dumps({'pyodide': pyodide, 'roots': [r.as_posix() for r in rels]})};\n")
    listing = ws.listing()
    (out / "programs.json").write_text(json.dumps({"roots": [r.as_posix() for r in rels], "programs": listing,
                                                    "version": 0, "static": True}))
    for p in listing:
        data = ws.evaluation(p["name"]).data
        data["devices"] = ["cpu"]   # (in the browser: the CPU only)
        (out / "programs" / file_name(p["name"])).write_text(json.dumps(data, allow_nan=False, default=str))
        log(f"  {p['name']}" + (f"  ({data['eval_seconds']:.2f} s)" if data.get("eval_seconds") else ""))
    # the programs' own pages, under app/DIR/ as the server serves them
    for (d, _), n in zip(ws.sources, names):
        dest = out / "app" / n if len(ws.sources) > 1 else out / "app"
        for f in sorted(d.rglob("*")):   # (each example in its directory: the same paths under app/)
            rel = f.relative_to(d)
            if not f.is_file() or len(rel.parts) > 2 or any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
                continue   # (loose files and an example's own: not its working folders - trials, drafts)
            to = dest / f.relative_to(d).parent
            if f.suffix in APP_TYPES:
                to.mkdir(parents=True, exist_ok=True)
                shutil.copy(f, to / f.name)
            if f.suffix == ".view":   # (a view's page: static/view.html, pdl/view.py)
                to.mkdir(parents=True, exist_ok=True)
                up = "../" * len((to / f.name).relative_to(out).parts[:-1])   # (from app/GROUP/NAME/ to the root)
                page = (STATIC / "view.html").read_text().replace('"../../static/', f'"{up}static/')
                (to / (f.name + ".html")).write_text(page)
    # pdl for the browser: the package (no PyTorch-only parts are needed, but they are small and
    # imported lazily) and the program files, as the worker unpacks them
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted([*PACKAGE.rglob("*.py"), *PACKAGE.rglob("views/*.view")]):   # (and pdl's view libraries)
            z.write(f, Path("pdl") / f.relative_to(PACKAGE))
        python = set()
        for (d, _), r in zip(ws.sources, rels):
            local = {(v.parent / n).resolve() for v in d.rglob("*.view")   # (%! local_files: read only by the local
                     for line in LOCAL_FILES.findall(v.read_text(errors="replace")) for n in line.split()}   # programs)
            for f in sorted(d.rglob("*")):
                if f.resolve() in local:
                    continue
                parts = f.relative_to(d).parts[:-1]
                if any(q.startswith(".") or q == "__pycache__" or q.endswith("_trials") for q in parts):
                    continue   # (working folders: trials, caches - not the pages' data)
                if f.is_file() and f.suffix in (".lp", ".pl", ".view", ".txt", ".csv", ".json"):
                    z.write(f, r / f.relative_to(d))
                    if f.suffix in (".lp", ".pl", ".view"):   # (the Python files its external predicates are in, beside it as read)
                        for ref in USE_PYTHON.findall(f.read_text(errors="replace")):
                            py = (f.parent / ref).resolve()
                            try:
                                arc = r.parent / py.relative_to(d.parent.resolve())
                            except ValueError:
                                continue
                            if py.is_file() and arc not in python:
                                python.add(arc)
                                z.write(py, arc)
    (out / "pdl.zip").write_bytes(buf.getvalue())
    # pdl's Rust core for Pyodide, if it was built (core/: pyodide build - the site's workflow does):
    # the worker loads the wheel it names (static/worker.js); without it, the tuple path in Python
    wheels = sorted((PACKAGE.parent / "core" / "dist").glob("pdl_core-*-pyodide_*wasm32.whl"))
    for old in out.glob("pdl_core*"):
        old.unlink()
    if wheels:
        shutil.copy(wheels[-1], out / wheels[-1].name)
        (out / "pdl_core.json").write_text(json.dumps({"wheel": wheels[-1].name}))
        log(f"pdl web: with pdl's Rust core ({wheels[-1].name})")
    (out / ".nojekyll").write_text("")   # (GitHub Pages: serve the files as they are)
    log(f"pdl web: the site is in {out} ({len(listing)} programs, pdl.zip {len(buf.getvalue()) // 1024} KB)")
    return out
