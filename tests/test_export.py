"""pdl web --export (pdl/web/export.py): the static site GitHub Pages serves. Each example's own
page lands where the site's pages ask for it (app/GROUP/NAME/FILE.view.html, as app.js names it
from the program's directory) and finds the site's scripts from there; and the NumPy stand-in that
runs pdl in the browser keeps PyTorch's 64-bit integers on a 32-bit platform (WebAssembly)."""
import json
import re
from pathlib import Path

import numpy as np

from pdl import numpy_torch as nt
from pdl.web import export

ROOT = Path(__file__).resolve().parents[1]
APP_JS = (ROOT / "pdl" / "web" / "static" / "app.js").read_text()


def test_every_page_where_the_site_asks_for_it(tmp_path):
    site = export.export(tmp_path / "site", [ROOT / "examples" / "tour"], log=lambda *_: None)
    listing = json.loads((site / "programs.json").read_text())["programs"]
    assert any(p["name"] == "01_facts/01_facts.lp" for p in listing)
    # (app.js: "app/" + the program's directory + the page's file + ".html")
    assert 'S.name.slice(0, S.name.lastIndexOf("/") + 1)' in APP_JS
    pages = 0
    for p in listing:
        prog = (ROOT / "examples" / "tour" / p["name"]).read_text()
        for v in re.findall(r"^%!\s*app\s+(\S+\.view)\s*$", prog, re.M):
            page = site / "app" / Path(p["name"]).parent / (v + ".html")
            assert page.is_file(), page
            html = page.read_text()
            for src in re.findall(r'(?:src|href)="([^"]*static/[^"]+)"', html):   # (the scripts, from the page's folder)
                assert (page.parent / src).resolve().is_file(), (page, src)
            pages += 1
    assert pages >= 20


def test_the_stand_in_makes_python_integers_64_bit(monkeypatch):
    # (in a browser NumPy's default integer is int32: as_tensor(2) was int32 there, and the
    # overflow check of a product - 2 * D - compared with 2^61 - 1 wrapped round, failing it)
    real = np.asarray

    def narrow(a, dtype=None, **kw):   # (NumPy as on a 32-bit platform: Python integers int32)
        if dtype is None and not isinstance(a, np.ndarray) and isinstance(a, (int, list, tuple)) and not isinstance(a, bool):
            r = real(a)
            if r.dtype == np.int64:
                return r.astype(np.int32)
        return real(a, dtype=dtype, **kw)
    monkeypatch.setattr(np, "asarray", narrow)
    assert nt.as_tensor(2).dtype == np.int64
    assert nt.tensor([1, 2]).dtype == np.int64
    assert nt.tensor(np.array([1, 2], np.int32)).dtype == np.int32       # (an array's own type stays)
    assert nt.arange(3).dtype == np.int64
    assert nt.as_tensor(2.5).dtype == np.float32
