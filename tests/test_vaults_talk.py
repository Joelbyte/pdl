"""Talking to Brannoc in Ember Vaults' page (examples/games/vaults/vaults.view, pdl/web/server.py): the
line typed shows at once, with a cursor where his answer will be; his program (the view says
respond_later(talk)) steps in the page's next request, and his answer comes then."""
import os
import time
from pathlib import Path

os.environ.setdefault("PDL_LLM", "off")   # (his rules answer: the model is not needed here)

from pdl.web.server import Workspace

ROOT = Path(__file__).resolve().parents[1]


def test_your_line_at_once_his_answer_next():
    ws = Workspace([ROOT / "examples" / "games"], "cpu")
    info = ws.open_view("vaults.view")

    def play(ev, later=True):
        r = ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), ["span/5"], once=info["events"],
                           settle=info["state"], later=later)
        spans = sorted((s for s in r["answers"].get("span", []) if s[0] == "talkbox"), key=lambda s: (s[1], s[2]))
        lines = {}   # (his lines come word by word - some marked: each line's pieces joined, as "hot")
        for s in spans:
            st = "hot" if s[3] in ("mark", "mark_told") else s[3]
            if s[1] in lines and lines[s[1]][0] == st:
                lines[s[1]] = (st, lines[s[1]][1] + s[4])
            else:
                lines[s[1]] = (st, s[4])
        return r.get("later", False), [lines[k] for k in sorted(lines)]

    play({})
    play({"pressed": [["enter"]]})
    play({"talking": [["brannoc"]]}, later=False)   # (at his counter)
    for _ in range(600):   # (his program is built beside, in the background: his opener when it is -
                           # 2 minutes at most, for a slow machine's build)
        later, lines = play({}, later=False)
        if any(style == "hot" for style, _ in lines):
            break
        time.sleep(0.2)
    opener = [t for style, t in lines if style == "hot"]
    assert len(opener) == 1

    later, lines = play({"typed": [["talkbox", "say", {"s": "how much for a healing potion?"}]]})
    assert later   # (his step: in the next request)
    assert ("soft", "you: how much for a healing potion?") in lines and ("cursor", "") in lines
    assert [t for style, t in lines if style == "hot"] == opener

    later, lines = play({}, later=False)   # (the page's next request: his step, his answer)
    said = [t for style, t in lines if style == "hot"]
    assert not later and ("cursor", "") not in lines
    assert len(said) == 2 and "potion" in said[1] and any(c.isdigit() for c in said[1])

    later, lines = play({"typed": [["talkbox", "say", {"s": "thanks, bye"}]]}, later=False)
    assert not later and ("cursor", "") not in lines   # (a request that may not wait: his step in it)


def test_what_he_knows_of_is_marked_in_his_words():
    ws = Workspace([ROOT / "examples" / "games"], "cpu")
    info = ws.open_view("vaults.view")

    def play(ev):
        r = ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), ["span/5"], once=info["events"], settle=info["state"])
        return sorted((s[1], s[2], s[3], s[4]) for s in r["answers"].get("span", []) if s[0] == "talkbox")

    play({})
    play({"pressed": [["enter"]]})
    play({"talking": [["brannoc"]]})
    for _ in range(600):   # (2 minutes at most: a slow machine's build)
        if any(st == "hot" for _, _, st, _ in play({})):
            break
        time.sleep(0.2)
    spans = play({"typed": [["talkbox", "say", {"s": "tell me about the warden"}]]})
    last = max(k for k, _, st, _ in spans if st in ("hot", "mark", "mark_told"))
    line = [(st, t) for k, _, st, t in spans if k == last]
    text = "".join(t for _, t in line)
    marks = {(st, t.lower()) for st, t in line if st.startswith("mark")}
    assert marks and " ".join(text.split()) == text.strip()   # (the pieces: his sentence again, spaced as it was)
    assert all(st == "mark_told" for st, t in marks if t == "warden")   # (just told of: marked, quieter)
    assert all(st == "mark" for st, t in marks if t in ("ember", "corwin", "brother"))   # (not yet: worth asking)
    assert all(t not in ("guards", "sleep", "the", "and") for _, t in marks)
