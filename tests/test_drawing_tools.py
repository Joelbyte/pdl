"""The drawing tools: pdl/dots.py (dot pictures as dots/3 facts in a view file), pdl/slides.py
(microfiche plates) and pdl/figure_preview.py (figure sheets) - and Ember Vaults' use of them
(examples/games/vaults/vaults_dots.py, vaults_slides.py)."""
import re
import runpy
from pathlib import Path

import pytest

from pdl import dots, slides

ROOT = Path(__file__).resolve().parents[1]
VAULTS = ROOT / "examples" / "games" / "vaults"
KEY = """
..##....
.#..#...
..##....
...#....
...##...
...#....
...##...
........"""


def read_back(block, pred="dots"):
    """name -> rows, from a block of facts."""
    pics = {}
    for name, i, text in re.findall(rf'{pred}\((\w+), (\d+), "([#.]*)"\)\.', block):
        pics.setdefault(name, {})[int(i)] = text
    return {n: [r[i] for i in sorted(r)] for n, r in pics.items()}


def test_a_picture_round_trips_through_its_facts_and_the_view(tmp_path):
    pics = {"key": KEY, "blank": "\n".join(["." * 8] * 8)}
    block = dots.facts(pics, w=8, h=8, note="(a test)")
    assert block.startswith(dots.BEGIN + " (a test)\n") and block.endswith(dots.END)
    assert read_back(block) == {n: dots.rows(t, 8, 8) for n, t in pics.items()}
    view = tmp_path / "t.view"
    view.write_text("a(1).\n")
    assert dots.write_view(view, block)                     # (no markers yet: put at the end)
    assert view.read_text() == "a(1).\n\n" + block + "\n"
    view.write_text("a(1).\n" + dots.facts({"old": KEY}, 8, 8) + "\nb(2).\n")
    assert dots.write_view(view, block)                     # (the old block replaced, the rest kept)
    assert view.read_text() == "a(1).\n" + block + "\nb(2).\n"
    assert not dots.write_view(view, block)                 # (the same again: the file is not touched)


def test_rows_are_checked_and_characters_counted():
    r = dots.rows(KEY, 8, 8)
    assert len(r) == 8 and dots.characters(r) == 1
    assert dots.characters(["." * 8 + "#" + "." * 7]) == 1 and dots.characters(["#" * 16]) == 2
    with pytest.raises(AssertionError):
        dots.rows(KEY, 16, 8)
    with pytest.raises(AssertionError):
        dots.rows(KEY.replace("#", "x"), 8, 8)


def test_vaults_dots_block_is_what_vaults_view_holds(tmp_path):
    ns = runpy.run_path(str(VAULTS / "vaults_dots.py"))
    block = dots.facts(ns["SPRITES"], ns["W"], ns["H"], note=ns["NOTE"])
    view = (VAULTS / "vaults.view").read_text()
    a, b = view.find(dots.BEGIN), view.find(dots.END)
    assert view[a:b + len(dots.END)] == block
    copy = tmp_path / "vaults.view"                          # (and the command line writes the same)
    copy.write_text(view)
    dots.main(["write", str(VAULTS / "vaults_dots.py"), str(copy)])
    assert copy.read_text() == view


def test_vaults_slides_keeps_its_plates_and_uses_pdl_slides():
    src = (VAULTS / "vaults_slides.py").read_text()
    assert "from pdl import slides" in src and "def project" not in src and "def page(" in src
    assert slides.SIZE == (480, 672)


def test_the_plates_font_falls_back_when_missing(monkeypatch):
    assert slides.serif(__file__) == __file__                # (a file that is there: used)
    monkeypatch.setattr(slides, "SERIFS", ("/no/such.ttf",))
    assert slides.serif("/no/other.ttf") is None             # (none: Pillow's own font)


def test_a_plate_is_made_and_projected():
    pytest.importorskip("PIL")
    from PIL import Image
    ink = Image.new("L", (100, 60), 0)
    ink.paste(255, (20, 10, 80, 50))
    plate = slides.page(ink, "PLATE I.  A BOX", "A box, drawn.", "FICHE 1   A1", font="/no/such.ttf")
    assert plate.size == slides.SIZE
    out = slides.project(plate, seed=2)
    assert out.size == slides.SIZE and out.mode == "RGB"


def test_figure_preview_picks_a_figure_and_its_poses():
    from pdl.figure_preview import compute
    data = compute(VAULTS / "monsters" / "rat.view", ["rat"], 64)
    assert list(data) == sorted(data) and "rat" in data and {"rat_coil", "rat_strike", "rat_step"} <= set(data)
    assert all(len(r) == 64 and len(r[0]) == 64 for r in data.values())
    with pytest.raises(SystemExit):
        compute(VAULTS / "monsters" / "rat.view", ["no_such_figure"], 64)
