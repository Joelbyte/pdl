"""The talk model (examples/games/vaults/talk_core.lp): a general "symbolic language model" for game
characters - words, senses, naive-Bayes intents, abduction, moves, templates - and its
fine-tunes (brannoc.lp: Ember Vaults' shopkeeper; here also a baker made on the spot)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench"))
from talk_chat import Character  # noqa: E402

GAMES = ROOT / "examples" / "games"


@pytest.fixture(scope="module")
def brannoc():
    c = Character("brannoc.lp")
    c.no_memory()   # (the rules alone; the case memory has a test of its own)
    return c


def talk(c, *lines, pc=("knight", 12, 12, 50, 1)):
    c.reset(pc)
    return [c.say(t) for t in lines]


def kind(i):
    return i["move"][0].name if hasattr(i["move"][0], "name") else str(i["move"][0]).split("(")[0]


def test_a_sale_haggled_down(brannoc):
    r = talk(brannoc, "hello", "how much for a potoin?", "too pricey", "fine, deal")
    assert [x["meant"][0] for x in r] == ["greet", "ask_price", "haggle", "accept"]
    assert ("potoin", "potion") in r[1]["mended"]           # (a letter swapped: mended)
    quote, counter = r[1]["move"][0], r[2]["move"][0]
    assert kind(r[1]) == "quote" and kind(r[2]) == "counter" and counter.args[2] < quote.args[2]
    assert r[3]["deal"] == ("potion", 1, counter.args[2])    # (sold at the counter-offer: the game takes it)
    assert brannoc.pc[3] == 50 - counter.args[2]


def test_what_is_not_said_but_meant(brannoc):
    r = talk(brannoc, "i'll buy one", pc=("knight", 3, 12, 50, 1))   # (hurt: a potion, though none was named)
    assert kind(r[0]) == "quote" and r[0]["item"] == ("potion",) and r[0]["cost"] == (2,)
    r = talk(brannoc, "a rat bit me", pc=("knight", 3, 12, 50, 1))   # (hurt, and said so: a potion, now)
    assert kind(r[0]) == "patch_up" and "potion" in r[0]["reply"][0]
    r = talk(brannoc, "how much is the blade?", "and two potions?", "i'll take them")
    assert r[1]["move"][0].args[:2] == ("potion", 2)
    assert kind(r[2]) == "sold" and r[2]["deal"][:2] == ("potion", 2)   # ("i'll take them": yes to the offer)
    r = talk(brannoc, "how much?")                                       # (two wares, none meant: ask)
    assert kind(r[0]) == "clarify"


def test_rudeness_costs_and_poverty_refuses(brannoc):
    polite = talk(brannoc, "how much is a potion?")[0]["move"][0].args[2]
    rude = talk(brannoc, "you old crook", "how much is a potion?")[1]["move"][0].args[2]
    assert rude > polite
    r = talk(brannoc, "a blade please", "yes", pc=("knight", 12, 12, 5, 1))
    assert kind(r[1]) == "short" and r[1]["deal"] is None


def test_clauses_and_phrases(brannoc):
    r = talk(brannoc, "hi", "thank you, goodbye", "so long")
    assert kind(r[1]) == "farewell" and kind(r[2]) == "farewell"
    r = talk(brannoc, "how much is a potion?", "no, thanks")
    assert r[1]["meant"] == ("decline",)


def test_what_he_knows_and_what_he_does_not(brannoc):
    r = talk(brannoc, "tell me about the wraith", "have you heard of the unicorn?")
    assert "wraith" in str(r[0]["move"][0]) and "eye" in r[0]["reply"][0]
    assert kind(r[1]) == "no_idea" and "unicorn" in r[1]["reply"][0]
    r = talk(brannoc, "how do i beat the warden?")                       # (a secret, for friends)
    assert "side" not in r[0]["reply"][0]


def test_he_does_not_repeat_himself(brannoc):
    r = talk(brannoc, "hello", "nice weather", "lovely weather", "quiet day")
    smalls = [x["reply"][0] for x in r[1:]]
    assert len(set(smalls)) == 3


def test_the_general_model_fine_tuned_to_another_character(tmp_path):
    (tmp_path / "baker.lp").write_text(f""":- include('{GAMES / "vaults" / "talk_core.lp"}').
:- include('{GAMES / "vaults" / "talk_weights.lp"}').
persona(name, "Mira").
ware(bread). base_price(bread, 3). item_name(bread, "loaf", "loaves").
lex(bread, item(bread)). lex(loaf, item(bread)). lex(loaves, item(bread)).
lex(oven, topic(oven)). knows(oven, "The oven is older than me, and hotter.").
char_tpl(name, 1, 1, "Mira, the baker.").
""")
    mira = Character(tmp_path / "baker.lp")
    r = talk(mira, "hello", "who are you?", "two loaves please", "deal", "tell me about the oven")
    assert r[1]["reply"][0] == "Mira, the baker."                         # (her own words)
    assert r[2]["move"][0].args[:2] == ("bread", 2) and "loaves" in r[2]["reply"][0]   # (the core's words)
    assert r[3]["deal"] == ("bread", 2, 6) and "older" in r[4]["reply"][0]
    r = talk(mira, "how much?")    # (one ware: what else would be meant)
    assert r[0]["item"] == ("bread",) and r[0]["cost"] == (3,)


def test_the_core_defaults_a_character_need_not_write(tmp_path):
    """No wares: the core refuses trade in its own words; a ware that heals (heal_ware/1) is offered to the
    hurt; the personal shrug is the character's personal template (talk_core.lp, talk_qa.lp)."""
    (tmp_path / "hermit.lp").write_text(f""":- include('{GAMES / "vaults" / "talk_core.lp"}').
:- include('{GAMES / "vaults" / "talk_weights.lp"}').
persona(name, "Odo").
char_tpl(personal, 1, 1, "Old bones keep old secrets.").
""")
    odo = Character(tmp_path / "hermit.lp")
    r = talk(odo, "how much for your staff?", "i want to buy something")
    assert all("I do not trade" in x["reply"][0] for x in r)
    assert "Old bones keep old secrets." in talk(odo, "did you ever marry?")[0]["reply"][0]
    (tmp_path / "herbalist.lp").write_text(f""":- include('{GAMES / "vaults" / "talk_core.lp"}').
:- include('{GAMES / "vaults" / "talk_weights.lp"}').
persona(name, "Wynn").
ware(salve). base_price(salve, 8). item_name(salve, "healing salve", "healing salves"). heal_ware(salve).
lex(salve, item(salve)).
""")
    wynn = Character(tmp_path / "herbalist.lp")
    r = talk(wynn, "a rat bit me", pc=("knight", 3, 12, 50, 1))
    assert kind(r[0]) == "patch_up" and "healing salve" in r[0]["reply"][0]


def test_questions_answered_from_facts_and_rules(brannoc):
    r = talk(brannoc, "what are you doing here?", "isn't it dangerous?", "why?")
    assert r[1]["move"][0].args[0].args[0].args == ("shop", "dangerous")     # ("it": here, the shop)
    assert r[1]["reply"][0].startswith(("No", "Not")) and "safe" in r[1]["reply"][0]
    r = talk(brannoc, "are kobolds dangerous?", "and rats?")
    assert "Like any monster" in r[0]["reply"][0] and "nothing to fear" in r[1]["reply"][0]   # (inherited; the exception)
    r = talk(brannoc, "which monster is the worst?", "and the easiest?", "is an ogre worse than a spider?")
    assert "The warden is the worst" in r[0]["reply"][0] and r[1]["reply"][0].startswith("Rats")
    assert "Ogres are worse than spiders" in r[2]["reply"][0] and r[2]["reply"][0].startswith(("Yes", "Aye", "That"))
    r = talk(brannoc, "where is the ember?", "and the warden?", "who guards the ember?", "how many levels are there?")
    assert "lies on level 5" in r[0]["reply"][0] and "lives on level 5" in r[1]["reply"][0]
    assert "warden guards" in r[2]["reply"][0] and "five levels" in r[3]["reply"][0].lower()


def test_who_is_who_and_the_players_name(brannoc):
    r = talk(brannoc, "hello, i'm Ana", "tell me about your cat", "what's his name?", "what's my name?")
    assert "Ana" in r[0]["reply"][0] and "His name is Wick" in r[2]["reply"][0] and "Ana" in r[3]["reply"][0]
    r = talk(brannoc, "what's my name?")
    assert "Ana" not in r[0]["reply"][0]


def test_what_is_not_for_sale_and_what_can_be_afforded(brannoc):
    r = talk(brannoc, "do you sell shields?", "can i sell you this rat tail?")
    assert "shields" in r[0]["reply"][0] and kind(r[1]) == "no_buying"
    r = talk(brannoc, "i only have 20 gold", pc=("knight", 12, 12, 20, 1))
    assert kind(r[0]) == "afford" and r[0]["move"][0].args[:2] == ("potion", 1)
    r = talk(brannoc, "i only have 5 gold", pc=("knight", 12, 12, 5, 1))
    assert kind(r[0]) == "cannot_afford" and "5 gold" in r[0]["reply"][0]
    r = talk(brannoc, "how much for a potion?", "aight peace")
    assert r[1]["deal"] is None                                            # (a goodbye buys nothing)


def test_a_torch_for_the_dark(brannoc):
    r = talk(brannoc, "how much is a torch?", "yes", pc=("wizard", 12, 12, 50, 1))
    assert r[0]["move"][0].args == ("torch", 1, 6) and r[1]["deal"] == ("torch", 1, 6)   # (the game takes it: gear(torch, off))
    r = talk(brannoc, "how much is a torch?", pc=("knight", 12, 12, 50, 1))
    assert kind(r[0]) == "quote" and "shield" in r[0]["reply"][0]        # (a knight is told: the shield goes on his back)
    r = talk(brannoc, "how much is a torch?", pc=("barbarian", 12, 12, 50, 1))
    assert kind(r[0]) == "quote" and "shield" not in r[0]["reply"][0]
    r = talk(brannoc, "what do you sell?")
    assert "torch" in r[0]["reply"][0].lower()
    r = talk(brannoc, "i only have 10 gold", pc=("knight", 12, 12, 10, 1))
    assert r[0]["move"][0].args[:2] == ("torch", 1)                       # (one is enough of it: never by the dozen)
    r = talk(brannoc, "i only have 20 gold", pc=("knight", 12, 12, 20, 1))
    assert r[0]["move"][0].args[:2] == ("potion", 1)                      # (what heals, first, if the purse reaches it)


def test_fate_advice_and_the_top_of_a_kind(brannoc):
    r = talk(brannoc, "what became of lord hathe?", "what happened to your eye?", "how do i defeat a wraith?",
             "how might i defeat the warden?", "is the warden the worst of them?")
    assert "nobody saw him again" in r[0]["reply"][0] and "wraith" in r[1]["reply"][0]
    assert "fast" in r[2]["reply"][0] and "friends" in r[3]["reply"][0]          # (the warden's weakness: for friends)
    assert r[4]["reply"][0].startswith(("Yes", "Aye", "That"))
    r = talk(brannoc, "what lives on the fourth level?", "is a ghoul more dangerous than an ogre?", "did you find his lantern?")
    assert "Ghouls, ogres and wraiths live on level 4" in r[0]["reply"][0] and r[1]["reply"][0].startswith(("No", "Not"))
    r = talk(brannoc, "tell me about corwin", "did you find his lantern?")
    assert "lantern" in r[1]["reply"][0] and r[1]["reply"][0].startswith(("Yes", "Aye", "That"))
    r = talk(brannoc, "tell me about lord hathe", "is his ghost still about?")       # (not known: said so, not his story again)
    assert "Lord Hathe built" not in r[1]["reply"][0]


def test_orders_of_several_things(brannoc):
    r = talk(brannoc, "i'd like a blade and 2 potions", "deal", pc=("knight", 12, 12, 100, 1))
    assert kind(r[0]) == "basket" and kind(r[1]) == "sold_all" and brannoc.pc[3] == 100 - 84
    r = talk(brannoc, "how much is a blade?", "and a potion besides?", "can you do 60 for both?", pc=("knight", 12, 12, 100, 1))
    assert kind(r[1]) == "add_on" and kind(r[2]) == "bundle_price"
    r = talk(brannoc, "two potions please", "actually, make that one", "ok")
    assert r[1]["move"][0].args[:2] == ("potion", 1) and r[2]["deal"] == ("potion", 1, 14)
    r = talk(brannoc, "how much is a potion?", "y")
    assert kind(r[1]) == "sold"


def test_the_case_memory_answers_talk_and_leaves_trade_to_the_rules():
    c = Character("brannoc.lp")
    if "memory_mode" not in c.e.arity:
        pytest.skip("no case memory trained")
    r = talk(c, "what was corwin like?", "how much is a potion?", "yes")
    assert kind(r[0]) == "mem" and "Corwin" not in r[0]["reply"][0][:0]
    assert kind(r[1]) == "quote" and kind(r[2]) == "sold"     # (trade: the rules)
