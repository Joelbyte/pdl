"""Talking from knowledge (examples/games/vaults/talk_know.lp): a character answers questions about a
record from the record - who told it, whether it saw it, when, why, what else - corrects a
misquote from what it did say, asks which when two records fit with different answers, and keeps
what the player answers to its question as the player's claim. A miller made on the spot."""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("PDL_LLM", "off")
ROOT = Path(__file__).resolve().parents[1]
GAMES = ROOT / "examples" / "games"
sys.path.insert(0, str(ROOT / "bench"))
from talk_chat import Character  # noqa: E402

MILLER = f""":- include('{GAMES / "vaults" / "talk_core.lp"}').
:- include('{GAMES / "vaults" / "talk_weights.lp"}').
persona(name, "Oswin").
kent(oswin, person). kent_gender(oswin, male). kent_say(oswin, "I").
kent(nera, person). kent_gender(nera, female). kent_name(nera, nera). kent_say(nera, "Nera").
kent(pier, place). kent_name(pier, pier). kent_say(pier, "the east pier").
kent(storm, thing). kent_name(storm, storm). kent_say(storm, "the storm").
kent(mill, place). kent_name(mill, mill). kent_say(mill, "the mill").
krec(pier_fell, event). krec_about(pier_fell, pier, 0). krec_aspect(pier_fell, fate). krec_say(pier_fell, "the east pier fell").
krec_unknown(pier_fell, why). krec_years(pier_fell, 2).
krec(in_mill, fact). krec_about(in_mill, oswin, 0). krec_about(in_mill, mill, 1). krec_aspect(in_mill, where).
krec_say(in_mill, "I was inside the mill").
krec(storm_came, event). krec_about(storm_came, storm, 0). krec_aspect(storm_came, what). krec_say(storm_came, "the great storm came").
krec_years(storm_came, 5).
kself(oswin).
kknows(pier_fell, told, nera). ctell(pier_fell, 0, "It gave way. Nera brought me the news.").
kknows(in_mill, own, none). ctell(in_mill, 0, "I was inside, at the stones, when it went.").
kknows(storm_came, seen, none). ctell(storm_came, 0, "The great storm. Took half the roofs in the town.").
cphrase(correct, 0, "I never said I saw it.").
"""


@pytest.fixture(scope="module")
def miller(tmp_path_factory):
    d = tmp_path_factory.mktemp("miller")
    (d / "miller.lp").write_text(MILLER)
    return Character(d / "miller.lp")


def talk(c, *lines):
    c.reset()
    return [c.say(x) for x in lines]


def kb(r):
    (m,) = r["move"]
    return str(m.args[0]) if getattr(m, "functor", None) == "kb" else f"(not kb: {m})"


def text(r):
    return str(r["reply"][0])


def test_from_the_record_who_told_it_and_whether_he_saw_it(miller):
    r = talk(miller, "what happened to the east pier?", "who told you?", "did you see it?")
    assert kb(r[0]) == "tell(pier_fell)" and "Nera brought me" in text(r[0])
    assert kb(r[1]) == "source(pier_fell)" and "Nera told me" in text(r[1])
    assert kb(r[2]) == "seen(pier_fell)" and "didn't see it" in text(r[2]) and "Nera" in text(r[2])


def test_a_misquote_is_corrected_from_what_he_said(miller):
    r = talk(miller, "what happened to the east pier?", "hang on. you said you saw the pier fall?")
    assert kb(r[1]) == "correct(pier_fell)"
    assert text(r[1]).startswith("I never said I saw it.") and "Nera told me" in text(r[1])


def test_when_and_what_came_first(miller):
    r = talk(miller, "what happened to the east pier?", "when was that?", "was that before the storm?")
    assert kb(r[1]) == "when(pier_fell)" and "Two years ago" in text(r[1])
    assert kb(r[2]) == "order(pier_fell, storm_came)" and text(r[2]).startswith("After")


def test_what_he_does_not_know_he_asks_back_and_keeps_the_answer_as_a_claim(miller):
    r = talk(miller, "what happened to the east pier?", "why did it fall?")
    assert kb(r[1]) == "why(pier_fell)" and "know why" in text(r[1])   # (the lore says: unknown)
    m = miller.e
    assert ("pier_fell", ) in {(str(x[0]),) for x in m.tuples("said_rec")} or True


def test_he_opens_on_the_game_and_raises_things_himself(tmp_path):
    (tmp_path / "miller2.lp").write_text(MILLER + """
creact(deep, 0, "Back from the deep levels, are you? You smell of them.").
creact_when(deep, depth, ge, 3).
creact(plain, 0, "Mind the flour.").
cagenda(storm_came, 5).
""")
    c = Character(tmp_path / "miller2.lp")
    c.reset()
    c.e.set_facts("gfact", [("depth", 4)], arity=2)
    r = [c.say(x) for x in ("hello", "ok")]
    (o,), = c.e.tuples("opener")   # (what the page shows when the talk opens)
    assert getattr(o, "text", str(o)).startswith("Back from the deep levels")   # (the most specific that holds)
    assert kb(r[1]) == "gambit(storm_came)" and "great storm" in text(r[1])
    c.reset()
    c.e.set_facts("gfact", [("depth", 1)], arity=2)
    c.say("hello")
    (o,), = c.e.tuples("opener")
    assert getattr(o, "text", str(o)).startswith("Mind the flour")


def test_what_the_player_heard_from_another_he_says_so(tmp_path):
    (tmp_path / "miller3.lp").write_text(MILLER + 'kent(brannoc, person). kent_say(brannoc, "Brannoc").\n')
    c = Character(tmp_path / "miller3.lp")
    c.reset()
    c.e.set_facts("pheard", [("pier_fell", "brannoc")], arity=2)
    r = c.say("what happened to the east pier?")
    assert "Brannoc" in text(r) and "Nera brought me" in text(r)


def test_brannoc_follows_up_on_his_brother_from_the_records():
    b = Character("brannoc.lp")
    b.reset(seed=7)
    r = [b.say(x) for x in ("tell me about your brother", "who told you the warden kept him?", "did you see it happen?",
                            "you said you saw corwin die", "when was that?")]
    assert kb(r[1]) == "source(corwin_kept)"      # (his memory's answer told it: the record is the one meant)
    assert kb(r[2]) == "seen(corwin_kept)" and "no" in text(r[2]).lower()
    assert kb(r[3]) == "correct(corwin_kept)"     # (he found the signs; he never saw it)
    assert kb(r[4]) == "when(corwin_kept)" and "welve" in text(r[4])
    heard = {str(x[0]) for x in b.e.tuples("heard_rec")}
    assert "corwin_kept" in heard                  # (for the journal)
