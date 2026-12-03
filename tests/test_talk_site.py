"""The characters' rule versions for the static site (bench/talk_site.py): written from the full
programs and up to date with them; chosen by the page in a visitor's browser (`%! in_browser NAME
FILE`), the full ones on your own machine; and the large files left out of the site's pdl.zip
(`%! local_files ...`)."""
import importlib.util
import io
import sys
import zipfile
from pathlib import Path

import pytest

from pdl.web import export, server

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / "examples" / "games" / "vaults"
_spec = importlib.util.spec_from_file_location("talk_site", ROOT / "bench" / "talk_site.py")
talk_site = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(talk_site)


@pytest.mark.parametrize("char", talk_site.CHARS)
def test_the_site_versions_are_up_to_date(char):
    assert (GAME / f"{char}_site.lp").read_text() == talk_site.site_program(char), "run python bench/talk_site.py"
    assert (GAME / f"{char}_weights_site.lp").read_text() == talk_site.site_weights(char), "run python bench/talk_site.py"
    site = (GAME / f"{char}_site.lp").read_text()
    assert f"{char}_memory.lp" not in site and f"'{char}_weights_site.lp'" in site
    assert f"'{char}_weights.lp'" not in site


def test_the_view_names_the_site_versions_and_the_local_files():
    view = (GAME / "vaults.view").read_text()
    assert dict(server.BROWSER_FILE.findall(view)) == {"brannoc": "brannoc_site.lp", "lydia": "lydia_site.lp"}
    local = {n for line in server.LOCAL_FILES.findall(view) for n in line.split()}
    assert {"brannoc_memory.lp", "lydia_memory.lp", "brannoc_weights.lp", "lydia_weights.lp"} <= local
    assert all((GAME / n).is_file() for n in local)


SMALL = """\
:- program(pal, 'pal.lp', [], []).
%! in_browser pal pal_small.lp
%! local_files pal_big.lp
says(X) :- pal:word(X).
"""


@pytest.fixture
def small(tmp_path):
    d = tmp_path / "ex"
    (d / "pal").mkdir(parents=True)
    (d / "pal" / "pal.lp").write_text("%! app pal.view\n:- include('pal_big.lp').\n")
    (d / "pal" / "pal_big.lp").write_text("word(big).\n")
    (d / "pal" / "pal_small.lp").write_text("word(small).\n")
    (d / "pal" / "pal.view").write_text(SMALL)
    return d


def said(ws, info):
    return ws.run_session(info["id"], {}, ["says/1"], once=info["events"], settle=info["state"])["answers"]["says"]


def test_the_browser_runs_the_smaller_file(small, monkeypatch):
    ws = server.Workspace([small], "cpu")
    assert said(ws, ws.open_view("pal/pal.view")) == [["big"]]   # (on your own machine: the full program)
    monkeypatch.setattr("sys.platform", "emscripten")
    ws = server.Workspace([small], "cpu")
    assert said(ws, ws.open_view("pal/pal.view")) == [["small"]]


def test_the_site_leaves_the_local_files_out(small, tmp_path):
    site = export.export(tmp_path / "site", [small], log=lambda *_: None)
    names = set(zipfile.ZipFile(io.BytesIO((site / "pdl.zip").read_bytes())).namelist())
    assert any(n.endswith("pal/pal_small.lp") for n in names) and any(n.endswith("pal/pal.lp") for n in names)
    assert not any(n.endswith("pal_big.lp") for n in names)


@pytest.mark.skipif(sys.platform == "emscripten", reason="")
def test_brannoc_by_his_rules_alone_still_talks():
    sys.path.insert(0, str(ROOT / "bench"))
    from talk_chat import Character
    c = Character("brannoc_site.lp")
    c.no_memory()
    for line, want in (("hello", "greet"), ("what do you sell?", "ask_wares"), ("bye", "bye")):
        c.reset()
        r = c.say(line)
        assert (r["meant"] or [None])[0] == want, (line, r)
        assert r["reply"], r
