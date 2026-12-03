"""A character's attitude to the player (examples/games/vaults/talk_attitude.lp, vaults.view's attitude
section): what a line does to it, how the level colours the talk, and the page's level, curve
and music while you talk."""
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("PDL_LLM", "off")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))

from talk_chat import Character  # noqa: E402


@pytest.fixture(scope="module")
def brannoc():
    return Character("brannoc.lp")


@pytest.fixture(scope="module")
def lydia():
    return Character("lydia.lp")


def talk(c, *lines, level=4):
    c.reset(seed=7)
    c.e.set_facts("att", [(7, level, 0.0)], arity=3)   # (kept for this game: its seed, 7)
    out = []
    for line in lines:
        r = c.say(line)
        ev = {}
        for reason, d in c.e.tuples("att_event") if "att_event" in c.e.rels else []:
            ev[str(reason)] = round(float(d), 3)
        out.append({"reply": str(r["reply"][0]) if r["reply"] else "", "move": r["move"][0] if r["move"] else None,
                    "events": ev, "asks": bool(list(c.e.tuples("asks#0"))) if "asks#0" in c.e.rels else False,
                    "face": [str(f[0]) for f in c.e.tuples("face")] if "face" in c.e.rels else []})
    return out


def test_insult_thanks_and_an_insulting_offer(brannoc):
    r = talk(brannoc, "you old crook", "thanks for your help", "how much is a blade?", "I'll give you 5 gold")
    assert r[0]["events"].get("insult", 0) < -0.3
    assert r[1]["events"].get("thanks", 0) > 0
    assert r[3]["events"].get("lowball", 0) < 0          # (less than half his lowest price)


def test_the_same_insult_again_and_again_costs_more_and_angers_more(brannoc):
    r = talk(brannoc, "you suck", "you suck", "you suck", "you suck")
    costs = [x["events"].get("insult", 0) for x in r]
    assert all(c < 0 for c in costs) and costs == sorted(costs, reverse=True) and costs[3] < costs[0]
    assert [str(x["move"]) for x in r] == ["rebuke(first)", "rebuke(again)", "rebuke(last)", "rebuke(last)"]
    assert len({x["reply"] for x in r}) == 4 and not any(x["reply"].startswith('"') for x in r)


def test_each_character_answers_insults_in_its_own_way(brannoc, lydia):
    from talk_chat import Character  # noqa: F401
    b = [x["reply"] for x in talk(brannoc, "you suck", "you suck", "you suck")]
    l = [x["reply"] for x in talk(lydia, "you suck", "you are an idiot", "you stink")]
    blines = {str(t).strip('"') for _, _, t in brannoc.e.tuples("insult_line")}
    llines = {str(t).strip('"') for _, _, t in lydia.e.tuples("insult_line")}
    assert len(blines) >= 24 and len(llines) >= 24 and not blines & llines
    assert any(t in x for x in b[1:] for t in blines) and any(t in x for x in l[1:] for t in llines)


def test_despised_the_second_insult_is_the_last_warning(brannoc):
    r = talk(brannoc, "you suck", "you suck", level=2)
    assert str(r[1]["move"]) == "rebuke(last)"


def test_kind_words_count_less_each_time_and_flattery_costs(brannoc, lydia):
    r = talk(brannoc, "you have a fine shop", "you are very wise", "you are the best shopkeeper", "you are great")
    praise = [x["events"].get("praise") for x in r]
    assert praise[0] > praise[1] > 0 and praise[2] == 0 and praise[3] < 0   # (varied words: still the same kind)
    assert "flow" not in r[2]["events"] and str(r[3]["move"]) == "flatter"
    blines = {str(t).strip('"') for _, t in brannoc.e.tuples("flattery_line")}
    assert r[3]["reply"] in blines
    t = talk(lydia, "thank you", "thank you", "thank you", "thank you")
    assert t[0]["events"].get("thanks", 0) > 0 and t[3]["events"].get("thanks", 0) < 0 and str(t[3]["move"]) == "flatter"


def test_the_character_carries_its_own_attitude(brannoc):
    talk(brannoc, "you old crook", "you're a coward, corwin was a fool")
    (_, level, h), = brannoc.e.tuples("att1")
    assert level == 3 and float(h) < 0                          # (down a level, still rough)
    assert [str(d) for _, d, _ in brannoc.e.tuples("att_shift1")] == ["down"]


def test_another_game_another_stranger(brannoc):
    brannoc.reset(seed=7)
    brannoc.e.set_facts("att", [(7, 2, 0.0)], arity=3)        # (despised, in the game of seed 7)
    brannoc.say("hello")
    assert {int(L) for s, L, _ in brannoc.e.tuples("att1") if int(s) == 7} == {2}
    brannoc.e.set_facts("chat_seed", [(8,)], arity=1)         # (a new game)
    brannoc.say("hello")
    assert {int(L) for s, L, _ in brannoc.e.tuples("att1") if int(s) == 8} == {4}


def test_lydia_warms_to_fights_won_beside_you_once_each(lydia):
    lydia.reset(seed=7)
    lydia.e.set_facts("gfact", [("fights_won", 2)], arity=2)
    lydia.say("hello")
    first = {str(r): float(d) for r, d in lydia.e.tuples("att_event")}
    lydia.say("what is your oath?")
    again = {str(r): float(d) for r, d in lydia.e.tuples("att_event")}
    assert first.get("game(fights_won)") == pytest.approx(0.24) and "game(fights_won)" not in again


def test_his_own_dislikes_and_likes(brannoc):
    r = talk(brannoc, "you're a coward, corwin was a fool", "can I pet the cat?")
    assert r[0]["events"].get("dislike(corwin_mocked)", 0) < 0 and r[0]["events"].get("dislike(coward)", 0) < 0
    assert r[1]["events"].get("like(wick_kind)", 0) > 0


def test_not_understood_costs_only_when_it_goes_on(brannoc):
    r = talk(brannoc, "blorp flarg zub", "blorp flarg zub", "blorp flarg zub")
    assert all(d >= 0 for d in r[0]["events"].values()) and all(d >= 0 for d in r[1]["events"].values())
    assert r[2]["events"].get("strain", 0) < 0 and r[2]["events"].get("pushed", 0) < 0   # (the third time)


def test_his_question_answered_or_ignored(brannoc):
    asked = talk(brannoc, "Evening, Brannoc. Rough day?")
    assert asked[0]["asks"] and asked[0]["reply"].endswith("?")
    ignored = talk(brannoc, "Evening, Brannoc. Rough day?", "where is the ember?")
    assert ignored[1]["events"].get("ignored", 0) < 0
    answered = talk(brannoc, "Evening, Brannoc. Rough day?", "a long one, but I am alive")
    assert answered[1]["events"].get("answered", 0) > 0 and "ignored" not in answered[1]["events"]


def test_an_offer_is_not_his_question(brannoc):
    r = talk(brannoc, "how much is a potion?")
    assert r[0]["reply"].endswith("?") and not r[0]["asks"]   # ("Shall I wrap it?": trade)


def test_despised_dearer_a_jab_and_a_cross_face(brannoc):
    neutral = talk(brannoc, "how much is a potion?")[0]["move"].args[2]
    r = talk(brannoc, "hello", "how much is a potion?", level=2)
    assert r[1]["move"].args[2] > neutral
    assert r[0]["face"] == ["cross"]
    assert any(j in r[1]["reply"] for j in ("Mind your tongue.", "Make it quick.", "Don't touch the shelves.",
                                             "I'll answer. I won't enjoy it."))


def test_a_friend_is_trusted_with_more(lydia):
    cold = str(talk(lydia, "are you a woman?", level=4)[0]["move"])
    warm = str(talk(lydia, "are you a woman?", level=6)[0]["move"])
    assert "trusted" in warm and "trusted" not in cold   # (trust 1 + 2 for friendship: the group for trust 3)


def test_lydia_minds_prying_and_trade_and_values_the_bell(lydia):
    r = talk(lydia, "are you a woman?", "how much for your sword?", "tell me about the bell")
    assert r[0]["events"].get("dislike(pry)", 0) < 0
    assert r[1]["events"].get("dislike(haggler)", 0) < 0
    assert r[2]["events"].get("like(bell_asked)", 0) > 0


# ------------------------------------------------------------------ the page
def num(v):   # (the page's numbers: an int, or a float as {"f": x})
    return float(v["f"]) if isinstance(v, dict) else float(v)


def test_the_page_keeps_the_attitude_and_shows_it():
    from pdl.web.server import Workspace
    ws = Workspace([ROOT / "examples" / "games"], "cpu")
    info = ws.open_view("vaults.view")

    def play(ev, later=False):
        r = ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), ["panel/3", "style/3", "music_level/2"],
                           once=info["events"], settle=info["state"], later=later)
        a = r["answers"]
        title = next((p[1] for p in a.get("panel", []) if p[0] == "talkbox"), None)
        wave = next((num(s[2]) for s in a.get("style", []) if s[0] == "keeper" and s[1] == "wave"), None)
        music = {m[0]: num(m[1]) for m in a.get("music_level", [])}
        return title, wave, music

    play({})
    play({"pressed": [["enter"]]})
    title, wave, music = play({"talking": [["brannoc"]]})
    for _ in range(100):   # (his program is built beside: until it answers)
        title, wave, music = play({})
        if title:
            break
        time.sleep(0.2)
    assert title == "Brannoc Ashby  ·  neutral" and wave == pytest.approx(0.5)
    assert music.get("talk") == 1 and music.get("harmony") == pytest.approx(0.5)
    play({"typed": [["talkbox", "say", {"s": "you old crook"}]]})
    title, wave, music = play({})
    assert wave < 0.5 and music["harmony"] == pytest.approx(wave)   # (worse: the curve towards a sawtooth)
    play({"typed": [["talkbox", "say", {"s": "you're a coward, corwin was a fool"}]]})
    title, wave, music = play({})
    assert title == "Brannoc Ashby  ·  slight dislike"              # (past -1: a level down)
    assert wave < 0.5                                                # (and the curve still rough after the fall)
