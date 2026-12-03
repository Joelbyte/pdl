"""Brannoc's quests and his life down here (examples/games/vaults/brannoc_quest.lp): what he says and
understands, and what the game hears (quest_move/2). The game's side is played here as vaults.lp
plays it: gfact stolen, q_kobolds, q_reward, has, gang, q_corwin."""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("PDL_LLM", "off")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
from talk_chat import Character  # noqa: E402


class Game:
    """Brannoc and the game's side of the quests, as the page gives them to him."""

    def __init__(self, ch, item="copper_coil", cls="knight", att=None):
        self.c = ch
        ch.reset(pc=(cls, 12, 12, 40, 1), seed=5)
        ch.e.set_facts("met#0", [(0,)], arity=1)   # (the talk opened: his opener shown)
        self.item, self.cls = item, cls
        self.q = {"kobolds": "untold", "corwin": "untold"}
        self.has, self.reward, self.slain = set(), None, False
        if att is not None:
            ch.e.set_facts("att", [(5, att, 0.0)], arity=3)
        self.facts()

    def facts(self):
        f = [("stolen", self.item), ("q_kobolds", self.q["kobolds"]), ("q_corwin", self.q["corwin"]), ("class", self.cls)]
        f += [("has", h) for h in sorted(self.has)]
        if self.reward is not None:
            f.append(("q_reward", self.reward))
        if self.slain:
            f.append(("gang", "slain"))
        self.c.e.set_facts("gfact", f, arity=2)

    def opener(self):
        self.facts()
        e = self.c.e
        e.set_facts("heard", [], arity=1)
        e.run()
        return next(iter(e.tuples("opener")))[0]

    def level(self):
        """His attitude level after the last line (att1: what the line made of it)."""
        e = self.c.e
        rows = list(e.tuples("att1")) if "att1" in e.rels else []
        return (rows or list(e.tuples("att")))[0][1]

    def say(self, text):
        self.facts()
        i = self.c.say(text)
        e = self.c.e
        moves = sorted((str(q), str(m)) for q, m in e.tuples("quest_move")) if "quest_move" in e.rels else []
        for q, m in moves:
            if m == "told" and self.q[q] == "untold":
                self.q[q] = "told"
            elif m.startswith("agreed("):
                self.reward = int(m[7:-1])
            elif m == "handed":
                thing = self.item if q == "kobolds" else "corwin_remains"
                if thing in self.has:
                    self.has.discard(thing)
                    self.q[q] = "done"
        return i["reply"][0], str(i["move"][0]), moves


@pytest.fixture(scope="module")
def brannoc():
    return Character("brannoc.lp")


def test_the_kobolds_hinted_told_and_the_gear_for_it(brannoc):
    g = Game(brannoc, item="shop_bell")
    o = g.opener()
    assert "kobold" in o.lower()
    r, m, q = g.say("what happened?")
    assert m == "q_k_story" and "bell over my door" in r and ("kobolds", "told") in q
    r, m, q = g.say("what's in it for me?")
    assert m == "q_k_reward(corwin_plate)" and "plate" in r and not q   # (a dead delver's gear, by class; no coin)
    r, m, q = g.say("could you make it 65 gold, please?")
    assert m == "q_k_nohaggle" and not q   # (no haggling over a gift)
    r, m, q = g.say("fine, deal")
    assert m == "q_k_accept"
    assert "bell" in g.opener()   # (back: did you find it?)
    r, m, q = g.say("yes, here it is")
    assert m == "q_k_lie" and not q   # (not in the pack: a lie, nothing handed)
    g.has.add("shop_bell")
    level = g.level()
    r, m, q = g.say("actually i have your bell")
    assert m == "q_k_handed(corwin_plate)" and ("kobolds", "handed") in q and "plate" in r
    g.say("thanks")
    assert g.level() == level + 1   # (a quest done: he likes you a level more)


def test_found_before_he_asked(brannoc):
    g = Game(brannoc, item="tally_book", cls="wizard")
    g.has.add("tally_book")
    assert "tally book" in g.opener()
    r, m, q = g.say("yes, found it on a kobold")
    assert m == "q_k_surprise(summon)" and ("kobolds", "handed") in q and "page" in r


def test_corwin_home_for_nothing_two_levels_then_the_back_room(brannoc):
    g = Game(brannoc, item="pewter_measure", cls="barbarian")
    r, m, q = g.say("can i help you find your brother?")
    assert m == "q_c_early" and not q
    g.q["kobolds"] = "done"
    g.c.e.set_facts("att", [(5, 5, 0.0)], arity=3)
    r, m, q = g.say("what really happened to your brother?")
    assert m == "q_c_story" and ("corwin", "told") in q and "fifth level" in r
    r, m, q = g.say("i found him")
    assert m == "q_c_lie" and not q
    g.has.add("corwin_remains")
    o = g.opener()
    assert "Corwin" in o or "him" in o or "brother" in o
    r, m, q = g.say("yes, it's him")
    assert m == "q_c_handed" and ("corwin", "handed") in q and ("corwin", "agreed(50)") not in q
    assert g.level() == 6
    g.say("i'm sorry for your loss")
    assert g.level() == 7   # (two levels for his brother home, the second on the next line)
    r, m, q = g.say("how much for an armour upgrade?")
    assert m == "q_special_locked"   # (not before a good talk or two)
    for line in ("thank you", "what was he like?", "you're a good man", "how is business?", "what's in the stew?", "tell me about wick"):
        r, m, q = g.say(line)
        if m == "q_unlock":
            break
    assert m == "q_unlock" and ("shop", "unlocked") in q and "Corwin" in r
    r, m, q = g.say("how much for an armour upgrade?")
    assert m.startswith("quote(armour_up")


def test_corwin_haggled_fifty_and_no_friendship(brannoc):
    g = Game(brannoc, item="cask_tap", cls="knight")
    g.q["kobolds"] = "done"
    g.c.e.set_facts("att", [(5, 5, 0.0)], arity=3)
    g.say("tell me about your brother")
    r, m, q = g.say("what do i get for bringing him?")
    assert m == "q_c_reward" and ("corwin", "agreed(50)") in q and "Fifty" in r
    r, m, q = g.say("I want 100")
    assert m == "q_c_nohaggle"
    g.has.add("corwin_remains")
    level = g.level()
    r, m, q = g.say("here is Corwin")
    assert m == "q_c_handed" and "fifty" in r.lower()
    g.say("ok")
    assert g.level() <= level   # (paid: no friendship for it)


def test_food_from_the_start(brannoc):
    g = Game(brannoc, item="shop_bell")
    r, m, q = g.say("how much for a waterskin?")
    assert m.startswith("quote(waterskin, 1, ")
    r, m, q = g.say("how much is the dried meat?")
    assert m.startswith("quote(dried_meat")


def test_the_gear_described_a_dead_delvers_then_corwins(brannoc):
    g = Game(brannoc, item="cask_tap", cls="barbarian")
    g.say("what happened?")
    g.say("what do i get?")
    for line in ("what's the javelin like?", "tell me about the spear", "how does the javelin work?", "is the javelin any good?"):
        r, m, q = g.say(line)
        assert m == "q_k_gift_desc(corwin_spear)" and "spear" in r.lower() and "Corwin" not in r, (line, m, r)
    g.c.e.set_facts("bq", list(g.c.e.tuples("bq")) + [(5, "unlocked", "yes")], arity=3)   # (the back room open)
    r, m, q = g.say("what's the javelin like?")
    assert m == "q_k_gift_desc(corwin_spear)" and "Corwin" in r


@pytest.mark.parametrize("line,bread,water", [
    ("can I just get some bread and water", 1, 1), ("bread and water please", 1, 1), ("some food and drink", 1, 1),
    ("a loaf and a skin of water", 1, 1), ("2 loaves and 3 waterskins", 2, 3),
])
def test_bread_and_water_quoted_together(brannoc, line, bread, water):
    g = Game(brannoc)
    r, m, q = g.say(line)
    assert m.startswith(f"q_meal({bread}, {water}, "), (line, m, r)
    r, m, q = g.say("yes")
    deals = sorted((str(x), n) for x, n, _ in g.c.e.tuples("deal"))
    assert deals == [("stale_bread", bread), ("waterskin", water)], (line, deals)


@pytest.mark.parametrize("line,move", [
    ("how do I get out of here?", "a_exit"), ("is there an exit?", "a_exit"), ("how do i leave the vaults", "a_exit"),
    ("how do you make a living?", "a_living"), ("who pays you?", "a_living"), ("how is business?", "a_living"),
    ("where does the meat come from?", "a_meat"), ("is this rat?", "a_meat"), ("what's in the stew?", "a_meat"),
    ("what's in this ale?", "a_drink"), ("where do you get your water?", "a_drink"), ("how do you make potions?", "a_drink"),
    ("don't you want to get out?", "a_leave"), ("are you happy down here?", "a_leave"), ("why do you stay here?", "a_leave"),
])
def test_his_life_down_here(brannoc, line, move):
    g = Game(brannoc)
    r, m, q = g.say(line)
    assert m == move, (line, m, r)
    assert not q
