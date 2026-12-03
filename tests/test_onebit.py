"""One bit (theme(plato1), pdl/web/static/view.js): PLATO IV's dots lit or dark - rasters as ordered
dither, the series as fill patterns and dashes. What can be checked without a browser: the theme
reaches the page through theme/1 (no relation of its own), the demo page (examples/playground/03_plato/
onebit.view) derives what it shows, and view.js keeps the mode apart - drawn only when it is on."""
import re
from pathlib import Path

from test_views_misc import JS, SCENE, Page, one

ROOT = Path(__file__).resolve().parents[1]


def test_one_bit_is_a_theme_with_no_relation_of_its_own():
    assert "theme/1" in SCENE and not any(r.startswith("bits/") for r in SCENE)
    assert re.search(r'const ONE_BIT = \{ plato1: "plato" \}', JS)          # (plato1: plato's look, in one bit)
    assert 'const PLATO = "#ff9a1f"' in JS and "p: PLATO," in JS             # (one PLATO orange)


def test_the_one_bit_drawing_runs_only_when_the_theme_asks():
    # (the hooks into the usual drawing, each guarded: without plato1 every page draws as before)
    assert "if (ONEBIT) return drawCellsOneBit();" in JS
    assert "if (ONEBIT) oneBitPen(pen);" in JS
    assert "ONEBIT = S.bits === 1;" in JS
    start = JS.index("// ------------------------------------------------------------------ one bit")
    end = JS.index("// ------------------------------------------------------------------ drawing")
    rest = JS[:start] + JS[end:]   # (the one-bit code is a section of its own; outside it, only the two guarded calls)
    assert re.findall(r"\b(?:oneBitPen|drawCellsOneBit|bit[A-Z]\w*)\(", rest) == ["oneBitPen(", "drawCellsOneBit("]


def test_the_one_bit_demo_page():
    p = Page("playground", "onebit.view")
    a = p.step()
    assert one(a, "theme") == "plato1" and one(a, "title") == "One bit"
    heat = sorted(r[4] for r in a["cells"] if r[1] == "heat")
    signed = sorted(r[4] for r in a["cells"] if r[1] == "signed")
    assert heat[0] == 0 and heat[-1] == 1 and signed[0] == -1 and signed[-1] == 1
    assert dict(a["ramp"]) == {"heat": "heat", "signed": "signed"}
    fills = {r[0][1]: r[2] for r in a["style"] if r[0][0] == "bar" and r[1] == "fill"}
    tones = {r[0][1]: r[2] for r in a["style"] if r[0][0] == "trace" and r[1] == "tone"}
    assert fills == tones == {i: f"s{i}" for i in range(7)}                  # (seven bars, seven lines)
    assert {r[1][1] for r in a["polyline"]} == set(range(7)) and len(a["box"]) == 8


def test_the_demo_is_a_second_tab_of_the_plato_guides_example():
    lp = (ROOT / "examples" / "playground" / "03_plato" / "03_plato.lp").read_text()
    assert "%! app lamplight.view\n%! app onebit.view\n" in lp
