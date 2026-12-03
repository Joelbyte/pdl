"""The talk read against the conversation (examples/games/vaults/talk_discourse.lp): what the character
names in his replies is remembered; a pronoun goes to the latest thing that fits it and steers
his memory to it; "you said ..." finds the line of his it means; a claim he never made he
denies."""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("PDL_LLM", "off")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
from talk_chat import Character  # noqa: E402


@pytest.fixture(scope="module")
def brannoc():
    return Character("brannoc.lp")


def talk(c, *lines):
    c.reset()
    return [c.say(x) for x in lines]


def mem_group(r):
    (m,) = r["move"]
    return m.args[0] if getattr(m, "functor", None) == "mem" else str(m)


def test_he_stays_the_one_talked_of(brannoc):
    r = talk(brannoc, "tell me about your brother", "how old was he?", "where did he die?", "was he brave?")
    assert all("brother" in str(mem_group(x)) for x in r[1:])   # (not the cat, not the lord)


def test_you_said_finds_his_line(brannoc):
    r = talk(brannoc, "what would you do with the ember?", "do you have a cat?", "you said it should go in the sea. why?")
    assert "sea" in r[0]["reply"][0].lower()                     # (he said it: "The sea. ...")
    assert "sea" in str(mem_group(r[2]))                         # ("you said ... the sea": his line, not the cat's)


def test_what_he_never_said_he_denies(brannoc):
    r = talk(brannoc, "what is the ember?", "you said something about a unicorn")
    assert str(r[1]["move"][0]) == "not_said"
