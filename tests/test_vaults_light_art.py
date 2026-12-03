"""Ember Vaults' light, as the page shows it (examples/games/vaults/vaults.view): a torch on the
wall of a lit room (t_torch), and the place's plate with its torch burning (room_torch_K)."""
import os
from pathlib import Path

os.environ.setdefault("PDL_LLM", "off")   # (Brannoc's language model: not needed here)

from pdl.web.server import Workspace

ROOT = Path(__file__).resolve().parents[1]
VAULTS = ROOT / "examples" / "games" / "vaults"


def test_the_light_has_its_pictures_and_plates():
    view = (VAULTS / "vaults.view").read_text()
    for g in ("t_torch", "t_fish", "sp_light"):
        assert f"dots({g}, 15, " in view
    for p in ("room_torch_room", "room_torch_hallway", "room_torch_stair_up", "room_torch_stair_down", "place_fish",
              "aurora_frost_caves", "spell_light", "item_torch"):
        assert f'slide_file({p}, "slide_{p}.png")' in view and (VAULTS / f"slide_{p}.png").is_file()


def test_the_start_has_its_torch_on_the_map_and_the_card():
    ws = Workspace([ROOT / "examples" / "games"], "cpu")
    info = ws.open_view("vaults.view")
    want = ["slide/7", "node/4", "glyph/2", "game:wall_torch/2", "game:start_cell/2"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[10]]), want, once=info["events"], settle=info["state"])["answers"]
    play({})
    play({"pressed": [["1"]]})
    a = play({"pressed": [["enter"]]})
    assert [s[6] for s in a["slide"] if s[1] == "foe_face"] == ["slide_room_torch_stair_up.png"]   # (the start: always a torch)
    torches = [n for n in a["node"] if n[0] == "map" and "torch" in str(n[1])]
    assert torches and all(g[1] == "t_torch" for g in a["glyph"] if "torch" in str(g[0]))
