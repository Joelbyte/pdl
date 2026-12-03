"""Oaths in a character's replies (examples/games/vaults/talk_swear.lp, Brannoc's lexicon
brannoc_swear.lp): the two dials (density, insult level), the places an oath goes and where it never
goes, the attitude moving both, nothing excluded ever said, no oath twice running."""
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

import pytest

os.environ.setdefault("PDL_LLM", "off")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))

from talk_chat import Character  # noqa: E402

LINES = ["hello", "who are you?", "tell me about the kobolds", "how much is a potion?", "tell me about the warden",
         "where are the stairs?", "what do you sell?", "tell me about your brother", "any advice?", "what happened?",
         "how are you", "is it dangerous down there?", "do you have a cat?", "I'll buy a torch", "yes", "thanks",
         "what lives on the third level?", "tell me about the ember", "not for sale? what about your eye patch", "bye"]


@pytest.fixture(scope="module")
def brannoc():
    c = Character("brannoc.lp")
    c.say("hello")
    c.dials = {p: [tuple(x) for x in c.e.tuples(p)] for p in ("swear_density", "swear_insult")}   # (his own, put back each talk)
    return c


def talk(c, lines, level=4, density=None, insult=None, seed=7):
    c.reset(seed=seed)
    c.e.set_facts("gfact", [("stolen", "copper_coil"), ("q_kobolds", "untold")], arity=2)
    c.e.set_facts("att", [(seed, level, 0.0)], arity=3)
    c.e.set_facts("swear_density", [(density,)] if density is not None else c.dials["swear_density"], arity=1)
    c.e.set_facts("swear_insult", [(insult,)] if insult is not None else c.dials["swear_insult"], arity=1)
    out = []
    for line in lines:
        r = c.say(line)
        one = lambda p: [tuple(x) for x in c.e.tuples(p)] if p in c.e.rels else []
        out.append({"line": line, "reply": str(r["reply"][0]).strip('"') if r["reply"] else "",
                    "plain": str(one("plain_reply")[0][0]).strip('"') if one("plain_reply") else "",
                    "move": str(r["move"][0]) if r["move"] else "", "sworn": sorted((str(p), int(i)) for p, i in one("sworn")),
                    "turn": int(one("turn_now")[0][0]) if one("turn_now") else 0})
    return out


@lru_cache(maxsize=None)
def lexicon():
    c = Character("brannoc.lp")
    c.say("hello")
    rows = {int(i): (str(t).strip('"'), str(k), int(lv), str(d)) for i, t, k, lv, d, _ in c.e.tuples("swear")}
    excluded = {int(i) for i, _ in c.e.tuples("swear_excluded")}
    nouns = {str(n) for (n,) in c.e.tuples("swear_noun")}
    pools = {(int(lv), str(s), int(i)) for lv, s, i in c.e.tuples("sw_pool_at")}
    return rows, excluded, nouns, pools


def test_the_lexicon_is_large_kinded_levelled_and_sourced():
    rows, excluded, _, _ = lexicon()
    kinds = {k for _, k, _, _ in rows.values()}
    assert len(rows) - len(excluded) >= 300 and len(excluded) >= 20
    assert kinds == {"excl", "oath", "person", "person_adj", "thing"}
    assert {lv for _, _, lv, _ in rows.values()} == {0, 1, 2, 3}
    for kind in kinds:   # (every kind has warm and mean words)
        assert {lv for _, k, lv, _ in rows.values() if k == kind} >= {0, 2}
    text = (ROOT / "examples/games/vaults/brannoc_swear.lp").read_text()
    assert all(re.search(r'^swear\(\d+, "[^"]+", \w+, [0-3], (yes|no), "[^"]{4,}"\)\.$', ln)
               for ln in text.splitlines() if ln.startswith("swear("))


def test_density_zero_puts_nothing_in(brannoc):
    for level in (2, 4, 6):
        r = talk(brannoc, LINES[:12], level=level, density=0)
        assert all(not x["sworn"] and x["reply"] == x["plain"] for x in r)


def test_the_oaths_go_in_their_places(brannoc):
    rows, _, nouns, _ = lexicon()
    seen = set()
    for level in (2, 4, 6):
        for x in talk(brannoc, LINES, level=level, density=100):
            reply, plain = x["reply"], x["plain"]
            if not x["sworn"]:
                assert reply == plain
                continue
            places = dict(x["sworn"])
            seen |= set(places)
            if "lead" in places:                   # ("Zounds! ..." or "Egad, yes ...")
                t = rows[places["lead"]][0]
                head = re.match(r"^('?)(\w)", t)
                cap = head.group(1) + head.group(2).upper() + t[len(head.group(0)):]
                assert reply.startswith(cap + "! ") or reply.startswith(cap + ", "), reply
            if "trail" in places:                  # ("..., confound it.")
                assert reply.endswith(", " + rows[places["trail"]][0] + ".") and plain.endswith("."), reply
            if "voc" in places or "friend" in places:   # ("..., you scurvy knave.")
                noun = rows[places.get("voc", places.get("friend"))][0]
                adj = rows[places["adj"]][0] + " " if "adj" in places else ""
                said = noun if noun.startswith("my ") else "you " + adj + noun
                assert re.search(", " + re.escape(said) + r"[.?!]", reply), reply
            if "intens" in places:                 # ("the blasted kobolds": a noun of his, small, after the/those ...)
                m = re.search(r"\b([Tt]he|[Tt]hose|[Tt]hese|[Tt]hat|[Tt]his) " + re.escape(rows[places["intens"]][0]) + r" (\w+)", reply)
                assert m and m.group(2) in nouns, reply
            # (the rest of the reply is his own words, untouched)
            for w in re.findall(r"[A-Z][a-z]+|\d+", plain[1:]):
                assert w in reply
    assert {"lead", "trail", "voc", "intens"} <= seen


def test_never_in_a_price_a_trade_or_a_name(brannoc):
    for level in (2, 4, 6):
        for x in talk(brannoc, ["how much is a potion?", "I'll buy a torch", "yes", "how much for two potions?",
                                "what do you sell?", "tell me about your brother", "who are you?"], level=level, density=100):
            plain, reply = x["plain"], x["reply"]
            for price in re.findall(r"\d+ gold", plain):   # (the numbers and what they count, as they were)
                assert price in reply
            if x["move"].startswith(("quote", "sold", "wares", "short", "agree", "counter")):
                assert {p for p, _ in x["sworn"]} <= {"lead"} and reply.endswith(plain[1:])
            for name in ("Corwin", "Wick", "Brannoc", "Ashby", "Hollin"):   # (no word put before a name)
                for m in re.finditer(r"(\w+) " + name, reply):
                    assert re.search(r"\b" + re.escape(m.group(0)), plain), reply


def test_the_insult_level_follows_the_attitude(brannoc):
    rows, _, _, pools = lexicon()
    mean = {}
    for level in (2, 4, 6):
        lv = [rows[i][2] for x in talk(brannoc, LINES, level=level, density=100) for _, i in x["sworn"]]
        assert lv
        mean[level] = sum(lv) / len(lv)
        if level >= 5:
            assert set(lv) == {0}                                          # (glad: warm words only)
        if level <= 2:
            assert min(lv) >= 2                                            # (an enemy: no terms of affection)
    assert mean[2] > mean[4] > mean[6]
    # the pools: oaths aimed at the player only when cross; the dial moves the ceiling
    assert not [i for lv, s, i in pools if lv >= 4 and rows[i][3] == "yes" and rows[i][1] in ("excl", "oath")]
    assert max(rows[i][2] for lv, _, i in pools if lv == 4) == 1 and max(rows[i][2] for lv, _, i in pools if lv == 2) == 3
    r = talk(brannoc, LINES[:10], level=4, density=100, insult=3)
    assert max(rows[i][2] for x in r for _, i in x["sworn"]) == 3


def test_cross_swears_more_often(brannoc):
    n = {level: sum(bool(x["sworn"]) for s in (7, 11) for x in talk(brannoc, LINES, level=level, seed=s)) for level in (2, 4)}
    assert n[2] > n[4] > 0


def test_nothing_excluded_is_ever_said(brannoc):
    rows, excluded, _, pools = lexicon()
    assert not {i for _, _, i in pools} & excluded                       # (in no pool, at any attitude)
    for level in (1, 3, 5, 7):
        for x in talk(brannoc, LINES, level=level, density=100, insult=3, seed=11):
            assert not {i for _, i in x["sworn"]} & excluded
            added = x["reply"].lower()
            for i in excluded:
                w = rows[i][0].lower()
                if not re.search(r"\b" + re.escape(w) + r"\b", x["plain"].lower()):
                    assert not re.search(r"\b" + re.escape(w) + r"\b", added), (w, x["reply"])


def test_his_own_oaths_are_not_doubled_and_no_oath_twice_running(brannoc):
    r = talk(brannoc, ["you suck", "you suck", "you are wonderful", "you are the best", "you are so wise", "you are great"],
             density=100)
    for x in r:
        if x["move"].startswith(("rebuke", "flatter")):
            assert not x["sworn"] and x["reply"] == x["plain"]
    for level in (2, 6):
        said = [(x["turn"], i) for x in talk(brannoc, LINES, level=level, density=100) for _, i in x["sworn"]]
        assert len(said) > 10
        for (t1, i1) in said:
            assert not [t2 for t2, i2 in said if i2 == i1 and 0 < t2 - t1 <= 10]


def test_another_character_without_a_lexicon_is_untouched():
    c = Character("lydia.lp")
    c.reset(seed=7)
    r = c.say("hello")
    assert "swears#0" not in c.e.rels or not list(c.e.tuples("swears#0"))
    assert str(r["reply"][0]) == str(next(iter(c.e.tuples("plain_reply")))[0])
