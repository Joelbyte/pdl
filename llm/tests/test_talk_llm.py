"""Brannoc with a language model as his agent (llm/talk/talk_llm.lp), the model scripted:
the rules list the readings it may choose and, for its reading, the moves that fit; the words it
proposes are checked, by rule and by the judge; the likeliest that passes is done, and the game
acts on its move as on the rules' own."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]   # (gpu_datalog: this is llm/tests/, parked with the model)
sys.path.insert(0, str(ROOT / "bench"))
from talk_chat import Character  # noqa: E402


class Scripted:
    """A stand-in for the model: a reading per line (one of the lines it is given), replies
    written for the moves it is given, a judge that doubts dragons."""

    def __init__(self, readings, replies):
        self.readings, self.replies = readings, replies
        self.offered, self.read_from = [], []

    @staticmethod
    def heard(ms):
        return ms[-1][1].split("]\n")[-1]

    def pick(self, ms, lines, k=4):
        self.read_from.append(lines)
        want = self.readings[self.heard(ms)]
        assert want in lines
        return [(want, -0.1)] + [(x, -5.0) for x in lines if x != want][:k - 1]

    def generate(self, ms, lines, k=1, **kw):
        self.offered.append(lines)
        out = []
        for i, words in enumerate(self.replies.get(self.heard(ms), [])):
            for line in lines:
                m = re.match(r"move: (.*)\nsay:", line)
                nums = [int(x) for x in re.findall(r"\d+", m.group(1))]
                if re.findall(r"\{(\d+)\}", words) and max(map(int, re.findall(r"\{(\d+)\}", words))) >= len(nums):
                    continue   # (words for a move with more numbers than this one)
                out.append((f"{line} {words.format(*nums)}", -0.5 - 0.1 * i))
        return out

    def judge(self, ms):   # (does the reply claim what the notes do not? yes, of a dragon)
        return 0.95 if "dragon" in ms[-1][1].split("Reply:")[1].split("\n")[0] else 0.1


@pytest.fixture
def agent(monkeypatch):
    c = Character(str(ROOT / "llm" / "talk" / "brannoc_llm.lp"))
    c.no_memory()
    mod = next(m for k, m in sys.modules.items() if k.startswith("pdl_external_") and hasattr(m, "answers"))

    def use(readings, replies):
        fake = Scripted(readings, replies)
        monkeypatch.setattr(mod, "model", lambda: fake)
        return fake
    return c, use


def test_the_model_reads_and_answers_within_the_rules(agent):
    c, use = agent
    fake = use({"How much for 2 potions?": "ask_price(potion, 2)", "Yes.": "accept"},
               {"How much for 2 potions?": ["Two healing potions, 99 gold.", "Two healing potions, {1} gold. Deal?"],
                "Yes.": ["Done: two healing potions for {1} gold."]})
    i = c.say("How much for 2 potions?")
    assert "ask_price(potion, 2)" in fake.read_from[-1] and "haggle(2)" in fake.read_from[-1]   # (a number said: a bid it may be)
    (offered,) = fake.offered[-1:]
    assert len(offered) == 1 and offered[0].startswith("move: quote(potion, 2, ")   # (the move that fits, at the rules' price)
    (m,) = i["move"]
    price = m.args[2]
    assert i["reply"][0].text == f"Two healing potions, {price} gold. Deal?"   # (99 gold: no number in play - refused)
    faults = {str(w) for _, t, w in c.e.tuples("llm_fault") if "99" in str(t)}
    assert any("99" in f for f in faults)
    i = c.say("Yes.")
    assert str(i["move"][0]) == f"sold(potion, 2, {price})"
    assert i["deals"] == [("potion", 2, price)]   # (the game takes the gold)


def test_what_he_says_of_the_world_is_judged(agent):
    c, use = agent
    use({"Tell me about the warden.": "ask_about(warden)"},
        {"Tell me about the warden.": ["The warden is a dragon that breathes fire.",
                                       "It guards the ember, and it does not sleep. That is all I will say."]})
    i = c.say("Tell me about the warden.")
    assert str(i["move"][0]) == "tell(warden)"
    assert "does not sleep" in i["reply"][0].text
    assert c.e.tuples("meant") == {("ask_about",)}   # (the model's reading is the rules' too)


def test_a_reading_with_no_reply_that_passes_leaves_the_rules(agent):
    c, use = agent
    fake = use({"Give me one on credit.": "ask_credit"}, {"Give me one on credit.": ["Sure, 7 gold later, by the dragon's word."]})
    i = c.say("Give me one on credit.")
    assert fake.offered[0] == ["move: refuse(credit)\nsay:"]
    assert len(fake.offered) == 2          # (asked again, told why)
    assert not c.e.tuples("llm_move")      # (none passed: the rules answer)
    assert i["reply"]


def test_a_bid_for_more_of_them_is_a_bid_for_that_many(agent):
    c, use = agent
    fake = use({"How much is a potion?": "ask_price(potion, 1)", "Would you take 20 for two?": "haggle(20)",
                "OK, 24 then.": "haggle(24)"},
               {"How much is a potion?": ["A healing potion, {1} gold."],
                "Would you take 20 for two?": ["Too low for two healing potions."],
                "OK, 24 then.": ["Two healing potions for {2} gold."]})
    c.say("How much is a potion?")
    i = c.say("Would you take 20 for two?")   # (two potions at 28: not one at 14, more than asked)
    moves = {re.match(r"move: (.*)\n", x).group(1) for x in fake.offered[-1]}
    assert moves and all("agree" not in m for m in moves)
    assert "refuse(too_low)" in moves and any(m.startswith("counter(potion, 2, ") for m in moves)
    assert c.e.tuples("offer1") and all(q == 2 for _, q, _ in c.e.tuples("offer1"))   # (turned down: two, at their price, stand)
    i = c.say("OK, 24 then.")
    assert str(i["move"][0]) == "agree(potion, 2, 24)"
