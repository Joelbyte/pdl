"""Ember Vaults' sound and music (examples/games/vaults/vaults.view, played by pdl/web/static/sound.js):
the rules only report, each step, what happened (sound/3) and how things stand (music/1,
music_level/2); the page makes the sound of it."""
import os
from pathlib import Path

os.environ.setdefault("PDL_LLM", "off")   # (Brannoc's language model: not needed here)

from pdl.web.server import Workspace
from vaults_walk import key_to, level_one, nearest, where

ROOT = Path(__file__).resolve().parents[1]


def num(v):
    return v if isinstance(v, (int, float)) else v["f"]


def test_vaults_reports_its_sounds_and_the_danger():
    ws = Workspace([ROOT / "examples" / "games"], "cpu")
    info = ws.open_view("vaults.view")
    want = ["sound/3", "music/1", "music_level/2", "game:hpos1/2", "game:floor/2", "game:mon/6", "game:cinder/4"]

    def play(ev):
        a = ws.run_session(info["id"], dict(ev, seed=[[18]]), want, once=info["events"], settle=info["state"])["answers"]
        return a, {r[1] for r in a.get("sound", [])}, {r[0]: num(r[1]) for r in a.get("music_level", [])}

    a, names, _ = play({})
    assert a["music"] == [["title"]] and names == {"select"}            # (the hero chosen: a sound as the choice changes)
    play({"pressed": [["3"]]})                                            # (the barbarian)
    a, names, lv = play({"pressed": [["enter"]]})
    assert a["music"] == [["vaults"]] and names == {"begin"} and lv == {"health": 1.0, "depth": 0.0}
    a, names, lv = play({"pressed": [["arrowdown"]]})
    assert "step" in names and "danger" not in lv                        # (nothing awake in sight: no danger)
    seen, peak, spawns = set(), 0.0, level_one(18, "spawn")["spawn"]
    for _ in range(60):                                                   # (to the nearest monster: it wakes, comes, is slain; its cinders gathered)
        hero, floor = where(a)
        cinders = [(c[0], c[1]) for c in a["game:cinder"]]
        foes = [(m[2], m[3]) for m in a["game:mon"]] or [(x, y) for _, _, x, y, _ in spawns]
        a, names, lv = play({"pressed": [[key_to(floor, hero, nearest(floor, hero, cinders or foes))]]})
        seen |= names
        peak = max(peak, lv.get("danger", 0.0))
        if "gather" in seen:
            break
    assert {"notice", "hit", "slain", "gather"} <= seen and peak >= 0.85
    assert "danger" not in lv                                             # (the rat slain: the danger gone - the page eases off)
    keys = [r[0] for r in a["sound"]]
    _, _, _ = play({})                                                    # (a step without a turn: the same keys, nothing new)
    assert [r[0] for r in play({})[0]["sound"]] == keys


def test_each_world_has_its_music():
    """Each level a world of its own (levels.lp), and each world its own mood (vaults.view:
    world_mood/2; sound.js: MOODS) - reached by the title's debug menu (d e b u g, then a level)."""
    ws = Workspace([ROOT / "examples" / "games"], "cpu")
    for level, mood in zip("12345", ["vaults", "frost", "forest", "drowned", "ember"]):
        info = ws.open_view("vaults.view")

        def play(ev):
            return ws.run_session(info["id"], dict(ev, seed=[[10]]), ["music/1"], once=info["events"], settle=info["state"])["answers"]

        play({})
        for k in ["d", "e", "b", "u", "g", level]:
            play({"pressed": [[k]]})
        assert play({})["music"] == [[mood]], level
