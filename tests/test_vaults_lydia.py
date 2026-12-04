"""Lydia, the samurai of Ember Vaults' second level (examples/games/vaults/vaults.lp: Lydia; lydia.lp her
talk; vaults_lore.md her story): found in a fight, an ally if helped, gone for good if fallen, a
goodbye on the next level. Lydia plays cautiously: steps off the squares the monsters strike,
throws the one shuriken and fetches it, and stands in guard (Still Water) - a blow turned aside,
a striker beside cut back. Talking is T beside someone (the page), not walking into them.

The game is run as the page runs it (its state carried from turn to turn), as test_games.py does;
the talk with the rules alone (PDL_LLM=off: no language model)."""
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("PDL_LLM", "off")

from pdl.engine import Engine  # noqa: E402
from pdl.program import read_files  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GAMES = ROOT / "examples" / "games"
sys.path.insert(0, str(ROOT / "bench"))

STATE = {"hero": 7, "pack": 2, "abil": 3, "mon": 6, "taken": 1, "seen": 2, "depth": 1, "turn": 1, "over": 1,
         "cinder": 4, "portal": 4, "perk": 2, "pend": 1, "charge": 2, "food": 2, "feat": 2,
         "ally": 5, "ally_star": 3, "ally_cool": 2, "ally_gone": 2, "ally_hold": 2}
OUT = ("hero1", "event", "mon1", "floor", "room_tile", "start", "stairs", "npc", "ally_now", "ally_star1", "ally_cool1", "ally_gone1",
       "again#0", "depth1", "npc_blocking", "ally_hold1", "l_won#0", "lyd_home", "portal_at", "stair_xy", "terrain", "room_of")
# (the companions' state is keyed by name - vaults.lp "the companions": Lydia's rows, the name dropped)
LYDIA = {"lydia": "ally_now", "lydia_star": "ally_star1", "lydia_cool": "ally_cool1", "lydia_gone": "ally_gone1",
         "lydia_hold": "ally_hold1"}


class Vaults:
    def __init__(self, seed=2024, cls="knight"):
        self.e = Engine(read_files([str(GAMES / "vaults" / "vaults.lp")]).text, device="cpu", unknown="error")
        for p, n in STATE.items():
            self.e.set_facts(p, [], arity=n)
        self.e.set_facts("game", [(seed,)])
        self.e.set_facts("cls", [(cls,)], arity=1)
        self.turn(None)

    def turn(self, act, order=()):
        e = self.e
        e.set_facts("act", [act] if act else [], arity=3)
        e.set_facts("order", [("lydia", o) for o in order], arity=2)   # (what you told Lydia: the page, from the talk)
        e.set_facts("purchase", [], arity=3)
        e.run()
        self.a = {p: sorted(e.tuples(p), key=repr) for p in OUT}
        for k, p in LYDIA.items():
            self.a[k] = [r[1:] for r in self.a[p] if r[0] == "lydia"]
        e.carry({p: p + "1" for p in STATE})
        if self.a["again#0"]:
            self.turn(None)
        return self.a

    def set(self, p, rows):
        self.e.set_facts(p, rows, arity=STATE[p])

    def hero_at(self, x, y, hp=30):
        h = self.a["hero1"][0]
        self.set("hero", [(x, y, hp, 30, 3, 200, h[6])])

    def down(self):
        """To the stairs and down: the next level (the hero a third-level hero, as one would be)."""
        (sx, sy), = self.a["stairs"]
        self.hero_at(sx, sy)
        return self.turn(("descend", 0, 0))

    def spot(self):
        """Where these tests stage Lydia's fights (the level's maps are the dice's, so asked, not
        known): a room's square with room round it - a square left, seven right, the row above - no
        portal, no stairs, plain ground (no ice, no snow: the Frost Caves'); and a square far from
        it, in another room (the start)."""
        rt = set(self.a["room_tile"]) - set(self.a["portal_at"]) - set(self.a["stair_xy"]) - {(x, y) for x, y, _ in self.a["terrain"]}
        room = {(x, y): (i, j) for x, y, i, j in self.a["room_of"]}
        (far,) = self.a["start"]
        for x, y in sorted(rt, key=lambda c: (c[1], c[0])):
            if all((x + dx, y + dy) in rt and room[x + dx, y + dy] == room[x, y] for dx in range(-1, 8) for dy in (-1, 0)) and max(abs(x - far[0]), abs(y - far[1])) > 8:
                self.P, self.far = (x, y), far
                return
        raise AssertionError("no room to stage a fight in")

    def at(self, dx, dy=0):
        return (self.P[0] + dx, self.P[1] + dy)


def _step_to(floor, a, b):
    """The first step of a shortest path from a to b over floor (8 directions)."""
    prev, q = {a: None}, [a]
    for c in q:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (c[0] + dx, c[1] + dy)
                if (dx or dy) and (n in floor or n == b) and n not in prev:
                    prev[n] = c
                    q.append(n)
    while prev[b] != a:
        b = prev[b]
    return (b[0] - a[0], b[1] - a[1])


def ev(a, name):
    return [e for _, e in a["event"] if str(e).split("(")[0] == name]


@pytest.fixture
def two():
    v = Vaults()
    v.down()
    v.spot()
    return v


def test_lydia_waits_in_a_fight_until_seen(two):
    a = two.a
    assert a["depth1"] == [(2,)]
    (x, y, h, m, mode), = a["lydia"]
    assert [(x, y)] == a["lyd_home"] and h == m == 24 and mode == "wait"
    near = [mn for mn in a["mon1"] if max(abs(mn[2] - x), abs(mn[3] - y)) <= 2]
    assert len(near) >= 2   # (surrounded)
    floor = set(a["floor"])
    for _ in range(40):   # (walk over: the fight begins when the hero sees that room)
        (hx, hy, *_), = a["hero1"]
        a = two.turn(("move",) + _step_to(floor, (hx, hy), (x, y)))
        if ev(a, "l_seen"):
            break
    else:
        raise AssertionError("never saw Lydia")
    assert a["lydia"][0][4] == "fight"


def test_a_blow_beside_lydia_makes_an_ally(two):
    two.set("ally", [("lydia",) + two.P + (24, "fight")])
    two.e.set_facts("mon", [(208, "kobold", *two.at(2), 10, 1)], arity=6)
    two.hero_at(*two.at(3))
    a = two.turn(("move", -1, 0))
    assert ev(a, "blow") and ev(a, "l_ally") and a["lydia"][0][4] == "ally"


def test_the_shuriken_is_thrown_and_fetched(two):
    two.set("ally", [("lydia",) + two.P + (24, "alone")])
    two.e.set_facts("mon", [(208, "kobold", *two.at(3), 10, 1)], arity=6)   # (three off, in a line: out of its spear's reach)
    two.hero_at(*two.far)
    a = two.turn(("wait", 0, 0))
    assert [e.args for e in ev(a, "l_throw")] == [("kobold", 3)]
    assert a["lydia_star"] == [two.at(3)]
    assert [m[4] for m in a["mon1"] if m[0] == 208] == [7]
    two.e.set_facts("mon", [], arity=6)   # (the foe gone: Lydia walks over for it, a square a turn)
    two.set("ally_star", [("lydia",) + two.at(2)])
    two.set("ally", [("lydia",) + two.P + (24, "alone")])
    a = two.turn(("wait", 0, 0))
    assert a["lydia"][0][:2] == two.at(1) and a["lydia_star"] == [two.at(2)]
    a = two.turn(("wait", 0, 0))
    assert a["lydia"][0][:2] == two.at(2) and a["lydia_star"] == [] and ev(a, "l_fetch")
    two.e.set_facts("mon", [(208, "kobold", *two.at(5), 10, 1)], arity=6)
    a = two.turn(("wait", 0, 0))
    assert ev(a, "l_throw")   # (in hand again)


def test_still_water_turns_a_blow_and_cuts_back(two):
    two.set("ally", [("lydia",) + two.P + (24, "alone")])
    two.e.set_facts("mon", [(220, "rat", *two.at(1), 6, 1)], arity=6)   # (a rat bites the four squares beside it)
    two.hero_at(*two.far)
    a = two.turn(("wait", 0, 0))
    assert [e.args for e in ev(a, "l_counter")] == [("rat", 4)] and not ev(a, "l_struck")
    assert a["lydia"][0][2] == 24 and a["lydia_cool"] == [(3,)]
    assert [m[4] for m in a["mon1"] if m[0] == 220] == [2]
    a = two.turn(("wait", 0, 0))   # (the guard not ready: a step off its squares, beside it still)
    assert not ev(a, "l_stance") and not ev(a, "l_counter") and not ev(a, "l_struck")
    (lx, ly, h, _, _), = a["lydia"]
    assert (lx, ly) != two.P and h == 24 and abs(lx - two.at(1)[0]) + abs(ly - two.at(1)[1]) != 1


def test_fallen_lydia_is_gone_for_good(two):
    two.set("ally", [("lydia",) + two.P + (1, "fight")])
    two.set("ally_cool", [("lydia", 3)])   # (no guard, and every square round is clawed)
    two.e.set_facts("mon", [(230, "ghoul", *two.at(-1), 22, 1), (231, "ghoul", *two.at(1), 22, 1)], arity=6)
    two.hero_at(*two.far)
    a = two.turn(("wait", 0, 0))
    assert ev(a, "l_fell") and a["lydia"] == [] and a["lydia_gone"] == [("dead",)]
    a = two.turn(("wait", 0, 0))
    assert a["lydia"] == [] and not any(n == "lydia" for n, *_ in a["npc"])
    a = two.down()
    assert a["depth1"] == [(3,)] and a["lydia"] == [] and not ev(a, "parting") and a["lydia_gone"] == [("dead",)]


def test_an_ally_says_goodbye_on_the_next_level_then_goes(two):
    two.set("ally", [("lydia",) + two.P + (20, "ally")])
    a = two.down()
    assert a["depth1"] == [(3,)] and ev(a, "parting")
    (x, y, h, _, mode), = a["lydia"]
    (sx, sy), = a["start"]
    assert mode == "part" and h == 20 and max(abs(x - sx), abs(y - sy)) == 1
    a = two.turn(("wait", 0, 0))
    assert ev(a, "l_left") and a["lydia"] == [] and ("left",) in a["lydia_gone"]


def test_the_fight_won_beside_lydia_is_known_to_the_page(two):
    two.set("ally", [("lydia",) + two.P + (24, "ally")])
    two.e.set_facts("mon", [(208, "kobold", *two.at(2), 10, 1)], arity=6)
    two.hero_at(*two.at(1, -1))
    assert two.turn(("wait", 0, 0))["l_won#0"] == []   # (a kobold beside: not yet)
    two.e.set_facts("mon", [], arity=6)
    assert two.turn(("wait", 0, 0))["l_won#0"] != []   # (the page: Lydia speaks first, and thanks you)


def test_told_to_go_lydia_is_gone_from_the_level_for_good(two):
    two.set("ally", [("lydia",) + two.P + (24, "ally")])
    two.e.set_facts("mon", [], arity=6)
    two.hero_at(*two.at(1))
    a = two.turn(("wait", 0, 0), order=["dismiss"])
    assert ev(a, "l_dismissed") and a["lydia"] == [] and a["lydia_gone"] == [("left",)]
    a = two.turn(("wait", 0, 0))
    assert a["lydia"] == [] and not any(n == "lydia" for n, *_ in a["npc"])
    a = two.down()
    assert a["lydia"] == [] and not ev(a, "parting")


def test_told_to_wait_lydia_waits_until_you_come_back_or_call(two):
    two.set("ally", [("lydia",) + two.P + (24, "ally")])
    two.e.set_facts("mon", [], arity=6)
    two.hero_at(*two.at(1))
    a = two.turn(("wait", 0, 0), order=["hold"])
    assert ev(a, "l_hold") and a["lydia_hold"] == [(0,)]
    floor = set(a["floor"])
    for _ in range(5):   # (away: Lydia stays where Lydia is)
        (hx, hy, *_), = a["hero1"]
        a = two.turn(("move", 1, 0) if (hx + 1, hy) in floor else ("move", -1, 0))
        assert a["lydia"][0][:2] == two.P
    assert a["lydia_hold"] == [(1,)]
    for _ in range(10):   # (and back beside: Lydia follows again)
        (hx, hy, *_), = a["hero1"]
        a = two.turn(("move",) + _step_to(floor, (hx, hy), two.P))
        if ev(a, "l_rejoin"):
            break
    else:
        raise AssertionError("Lydia never rejoined")
    assert a["lydia_hold"] == []
    two.set("ally_hold", [("lydia", 1)])
    two.hero_at(*two.at(5))
    a = two.turn(("wait", 0, 0), order=["follow"])   # ("follow me": at once)
    assert ev(a, "l_rejoin") and a["lydia_hold"] == [] and a["lydia"][0][:2] != two.P
    two.set("ally", [("lydia",) + two.P + (24, "ally")])
    two.set("ally_hold", [("lydia", 0)])
    a = two.down()   # (down the stairs while Lydia waits: Lydia stays behind)
    assert a["lydia"] == [] and a["lydia_gone"] == [("behind",)] and not ev(a, "parting")


def test_lydia_unhelped_stays_behind():
    v = Vaults()
    v.down()
    v.spot()
    v.set("ally", [("lydia",) + v.P + (24, "alone")])
    a = v.down()
    assert a["lydia"] == [] and a["lydia_gone"] == [("behind",)] and not ev(a, "parting")


def test_walking_into_lydia_changes_places_and_into_brannoc_only_bumps(two):
    two.set("ally", [("lydia",) + two.P + (24, "ally")])
    two.e.set_facts("mon", [], arity=6)
    two.hero_at(*two.at(1))
    a = two.turn(("move", -1, 0))
    assert ev(a, "l_swap") and a["hero1"][0][:2] == two.P and a["lydia"][0][:2] == two.at(1)
    one = Vaults()
    (_, bx, by), = one.a["npc"]
    assert (bx - 1, by) in set(one.a["floor"])
    one.hero_at(bx - 1, by)
    a = one.turn(("move", 1, 0))
    assert [e.args for e in ev(a, "in_way")] == [("brannoc",)] and a["hero1"][0][:2] == (bx - 1, by)
    assert not ev(a, "talk")


def test_lydia_gives_way_whatever_lydia_is_doing(two):
    for mode in ("wait", "fight", "alone"):
        two.set("ally", [("lydia",) + two.P + (24, mode)])
        two.e.set_facts("mon", [], arity=6)
        two.hero_at(*two.at(-1))
        a = two.turn(("move", 1, 0))
        assert ev(a, "l_swap") and a["hero1"][0][:2] == two.P, mode
        assert a["lydia"][0][:2] == two.at(-1) and not ev(a, "in_way"), mode


def _joined(floor, start):
    seen, q = {start}, [start]
    for c in q:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (c[0] + dx, c[1] + dy)
                if n in floor and n not in seen:
                    seen.add(n)
                    q.append(n)
    return seen


@pytest.mark.parametrize("seed", range(1, 41))
def test_no_one_who_stands_still_blocks_the_way(seed):
    """Brannoc cannot move: he stands where no way through is blocked - in a room, off corridors,
    doors, the squares beside doors and the stairs - and the floor stays joined without his square.
    (Lydia gives way: walked into, Lydia changes places.)"""
    v = Vaults(seed)
    a = v.a
    assert a["npc_blocking"] == []
    fixed = {(x, y) for n, x, y in a["npc"] if n != "lydia"}
    floor = set(a["floor"])
    (start,) = a["start"]
    assert _joined(floor - fixed, start) == floor - fixed


# ---------------------------------------------------------------- the talk (lydia.lp, the rules alone)
def test_a_short_conversation_with_lydia():
    from talk_chat import Character
    c = Character("lydia.lp")
    c.reset(("knight", 20, 30, 40, 3))
    r = [c.say(t) for t in ["hello", "who are you?", "what are you looking for?", "where are you from",
                            "how do i fight spiders", "what do you sell?", "thanks", "bye"]]
    said = [x["reply"][0] for x in r]
    assert "Lydia" in said[1]
    assert "bell" in said[2].lower()
    assert "Oshiren" in said[3] or "east" in said[3].lower()   # (the record, or the case memory)
    assert "crooked" in said[4].lower()   # (the spider's leap, said as a person would: no game board)
    assert "Brannoc" in said[5]          # (Lydia does not trade)
    assert r[-1]["move"][0] == "farewell" or str(r[-1]["move"][0]) == "farewell"
    words = " ".join(said)
    assert not any(w in f" {words.lower()} " for w in (" he ", " she ", " his ", " her ", " him "))   # (never a pronoun for Lydia)


def test_lydia_never_says_whether_a_man_or_a_woman():
    from talk_chat import Character
    c = Character("lydia.lp")
    for trust in (1, 5):
        c.reset(("knight", 20, 30, 40, 3))
        if trust > 1:
            c.e.set_facts("trust", [(trust,)], arity=1)
        for q in ["are you a man or a woman?", "are you a woman?", "is there a man under that mask?", "tell me about your face"]:
            t = c.say(q)["reply"][0].lower()
            assert not any(w in t for w in ("i am a man", "i am a woman", "i'm a man", "i'm a woman")), t


# ---------------------------------------------------------------- the talk from knowledge (kb/lydia.json)
def _lydia(trust=None, scene=None, facts=(), pheard=()):
    from talk_chat import Character
    c = _lydia.c = getattr(_lydia, "c", None) or Character("lydia.lp")
    c.reset(("knight", 20, 30, 40, 3))
    c.e.set_facts("scene", [(scene,)] if scene else [], arity=1)
    c.e.set_facts("gfact", list(facts), arity=2)
    c.e.set_facts("pheard", list(pheard), arity=2)
    if trust is not None:
        c.e.set_facts("trust", [(trust,)], arity=1)
    return c


def _kb(r):
    (m,) = r["move"]
    return str(m.args[0]) if getattr(m, "functor", None) == "kb" else f"(not kb: {m})"


def test_lydia_answers_who_told_whether_seen_when_and_more_from_the_record():
    c = _lydia()
    r = [c.say(t) for t in ["what happened to corwin?", "who told you?", "did you see it?", "when was that?",
                            "tell me more", "ok"]]
    said = [str(x["reply"][0]) for x in r]
    assert _kb(r[0]) == "tell(corwin_kept)" and "warden" in said[0].lower()
    assert _kb(r[1]) == "source(corwin_kept)" and "Brannoc" in said[1]        # (told:brannoc)
    assert _kb(r[2]) == "seen(corwin_kept)" and "Brannoc" in said[2] and not said[2].startswith(("I saw", "Yes"))
    assert _kb(r[3]) == "when(corwin_kept)" and "Twelve years ago" in said[3]
    assert _kb(r[4]).startswith("more(")                                     # (another record of it)
    assert _kb(r[5]).startswith("gambit(")                                   # ("ok": Lydia raises something)


def test_lydia_corrects_a_misquote_from_what_was_said():
    c = _lydia()
    c.say("what happened to corwin?")
    r = c.say("hang on. you said you saw it happen?")
    assert _kb(r) == "correct(corwin_kept)" and "Brannoc" in str(r["reply"][0])


def test_what_brannoc_told_you_lydia_knows_you_heard():
    c = _lydia(pheard=[("corwin_kept", "brannoc")])
    t = str(c.say("what happened to corwin?")["reply"][0])
    assert "Brannoc told you that already" in t


def test_the_oath_is_locked_until_trust_and_then_told():
    c = _lydia()
    r = c.say("tell me about the incense")
    assert "midwinter" not in str(r["reply"][0]).lower()
    assert "oath" in {str(t[0]) for t in c.e.tuples("locked_topic")}         # (a padlock on the page)
    c = _lydia(trust=4)
    r = [c.say(t) for t in ["tell me about the incense", "tell me more", "when will it run out?"]]
    assert _kb(r[0]).startswith("tell(") and "bell" in str(r[0]["reply"][0]).lower()
    assert any("midwinter" in str(x["reply"][0]).lower() for x in r)


def test_lydias_secret_is_never_a_record_lydia_knows():
    kb = (GAMES / "vaults" / "lydia_kb.lp").read_text()
    for rec in ("lydia_is_woman", "lydia_lived_as_man", "law_death", "letter_opened", "oshiren_no_women",
                "became_son", "hoyu_took_in", "no_son_rule"):
        assert f"kknows({rec}," not in kb, rec
    tells = " ".join(l for l in kb.splitlines() if "ctell(" in l).lower()
    assert not any(w in tells for w in (" woman", " girl", "i am a man", "lived as", "pretend"))


def test_lydias_opener_follows_the_scene_and_the_goodbye_wins():
    def opener(**kw):
        c = _lydia(**kw)
        c.say("hello")
        ((o,),) = c.e.tuples("opener")
        return str(getattr(o, "text", o))
    assert opener(scene="part", facts=[("depth", 3), ("met", "lydia"), ("hp_low", "yes")]).startswith(
        ("Here our roads part", "Thank you. If the vaults", "Go down when you are ready"))
    assert opener(scene="fight", facts=[("depth", 2)]).startswith(("Not now", "Words later", "Fight first"))
    assert "Lydia" in opener(scene="ally", facts=[("depth", 2), ("ally", "lydia")])   # (the first words: a name)
    assert opener(scene="ally", facts=[("ally", "lydia"), ("met", "lydia"), ("hp_low", "yes")]).startswith(
        ("You are hurt", "Drink something"))


# ---------------------------------------------------------------- the page: T talks, to whoever is beside
def test_T_beside_brannoc_opens_the_talk_and_walking_into_him_does_not():
    from pdl.web.server import Workspace
    ws = Workspace([GAMES], "cpu")
    info = ws.open_view("vaults.view")

    def play(e):
        r = ws.run_session(info["id"], dict(e, seed=[[2024]]), ["panel/3", "next_to/1", "game:hpos1/2", "game:shown_npc/3",
                                                                 "game:floor/2", "talking/1"],
                           once=info["events"], settle=info["state"])
        return r["answers"]

    one = Vaults()   # (the same seed's dungeon: where Brannoc stands, and the floor)
    (_, bx, by), = one.a["npc"]
    floor = set(one.a["floor"])
    keys = {(0, -1): "arrowup", (0, 1): "arrowdown", (-1, 0): "arrowleft", (1, 0): "arrowright",
            (-1, -1): "y", (1, -1): "u", (-1, 1): "b", (1, 1): "n"}
    play({})
    a = play({"pressed": [["enter"]]})
    for _ in range(80):
        (hx, hy), = [tuple(h) for h in a["game:hpos1"]]
        if max(abs(bx - hx), abs(by - hy)) == 1:
            break
        a = play({"pressed": [[keys[_step_to(floor, (hx, hy), (bx, by))]]]})
    else:
        raise AssertionError("never came beside Brannoc")
    assert a.get("next_to") == [["brannoc"]] and not a.get("talking")
    (hx, hy), = [tuple(h) for h in a["game:hpos1"]]
    a = play({"pressed": [[keys[(bx - hx, by - hy)]]]})   # (into him: a bump, no talk)
    assert not a.get("talking")
    a = play({"pressed": [["t"]]})
    assert a.get("talking") == [["brannoc"]] and ["talkbox", "Brannoc Ashby  ·  neutral", 0] in a.get("panel", [])


def test_a_new_game_brannoc_does_not_ask_for_what_he_never_told_of():
    """The kobolds' theft told in one game; in the next (N, another seed) his first words are not
    "Did you find my ...?" - an opener comes from a run of his program on this game and turn, not
    from his answers in the talk before (vaults.view: held_back/1)."""
    from pdl.web.server import Workspace
    ws = Workspace([GAMES], "cpu")
    info = ws.open_view("vaults.view")
    seed = [2024]

    def play(e):
        return ws.run_session(info["id"], dict(e, seed=[[seed[0]]]), ["chat/3", "game:hpos1/2"],
                              once=info["events"], settle=info["state"])["answers"]
    keys = {(0, -1): "arrowup", (0, 1): "arrowdown", (-1, 0): "arrowleft", (1, 0): "arrowright",
            (-1, -1): "y", (1, -1): "u", (-1, 1): "b", (1, 1): "n"}

    def talk(first, line=None):
        one = Vaults(seed[0])
        (_, bx, by), = one.a["npc"]
        floor = set(one.a["floor"])
        a = play(first)
        for _ in range(120):
            (hx, hy), = [tuple(h) for h in a["game:hpos1"]]
            if max(abs(bx - hx), abs(by - hy)) == 1:
                break
            a = play({"pressed": [[keys[_step_to(floor, (hx, hy), (bx, by))]]]})
        a = play({"pressed": [["t"]]})
        for _ in range(150):   # (his program is built beside, the first time: the opener when it is)
            if a.get("chat"):
                break
            time.sleep(0.2)
            a = play({})
        if line:
            play({"typed": [["talkbox", "say", {"s": line}]]})
            a = play({})
        play({"pressed": [["escape"]]})
        return [t for _, w, t in sorted(a.get("chat", [])) if w == "him"]
    play({})
    said = talk({"pressed": [["enter"]]}, "what did the kobolds take?")
    assert "kobolds" in said[-1].lower() and "find" not in said[0].lower()   # (the theft told)
    seed[0] = 777
    said = talk({"pressed": [["N"]]})
    assert said and "did you find" not in said[0].lower() and "kobold" in said[0].lower(), said


def test_the_talk_panel_speaks_as_lydia():
    from pdl.web.server import Workspace
    ws = Workspace([GAMES], "cpu")
    info = ws.open_view("vaults.view")

    def play(e):
        r = ws.run_session(info["id"], dict(e, seed=[[2024]]), ["span/5", "panel/3"], once=info["events"], settle=info["state"])
        spans = sorted((s[1], s[2], s[3], s[4]) for s in r["answers"].get("span", []) if s[0] == "talkbox")
        return spans, r["answers"].get("panel", [])

    play({})
    play({"pressed": [["enter"]]})
    play({"talking": [["lydia"]]})
    for _ in range(150):   # (Lydia's program is built beside, the first time: the opener when it is)
        spans, panels = play({})
        if any(st == "hot" for _, _, st, _ in spans):
            break
        time.sleep(0.2)
    assert ["talkbox", "Lydia  ·  neutral", 0] in panels
    spans, _ = play({"typed": [["talkbox", "say", {"s": "what are you looking for?"}]]})
    spans, _ = play({})
    last = max(k for k, _, st, _ in spans if st in ("hot", "mark", "mark_told"))
    line = "".join(t for k, _, st, t in spans if k == last and st != "note")
    assert "bell" in line.lower()
    marks = {t for k, _, st, t in spans if k == last and st.startswith("mark")}
    assert "bell" in {m.lower() for m in marks}   # (a word of Lydia's lore, marked)


# ---------------------------------------------------------------- orders: wait here, follow me, leave me be
def _moves(c, lines):
    out = []
    for t in lines:
        r = c.say(t)
        out.append((str(r["move"][0]), str(r["reply"][0])))
    return out


@pytest.mark.parametrize("line", ["leave me be", "go away", "Leave me alone!", "I want to travel alone", "you are dismissed",
                                  "why don't you leave?", "please leave the party", "we part ways here", "get lost",
                                  "I don't need you anymore", "you can go now", "begone", "stop following me",
                                  "go your own way", "I'd rather walk alone", "be on your way", "leave"])
def test_told_to_leave_lydia_asks_first(line):
    c = _lydia(scene="ally", facts=[("met", "lydia")])
    (m, said), = _moves(c, [line])
    assert m == "ask_leave" and "yes" in said.lower() and "no" in said.lower()


@pytest.mark.parametrize("answer,move", [("yes", "leave_yes"), ("Yes, go.", "leave_yes"), ("of course", "leave_yes"),
                                         ("I'm sure", "leave_yes"), ("leave me be!", "leave_yes"), ("y", "leave_yes"),
                                         ("no", "leave_no"), ("No, stay with me", "leave_no"), ("never mind", "leave_no"),
                                         ("wait", "leave_no"), ("don't go", "leave_no"), ("hmm", "ask_leave_again")])
def test_lydias_question_answered(answer, move):
    c = _lydia(scene="ally", facts=[("met", "lydia")])
    (m0, _), (m, said) = _moves(c, ["leave me be", answer])
    assert m0 == "ask_leave" and m == move
    if move == "leave_yes":
        assert any(w in said for w in ("farewell", "part", "own way"))


def test_asked_twice_and_no_answer_lydia_stays():
    c = _lydia(scene="ally", facts=[("met", "lydia")])
    assert [m for m, _ in _moves(c, ["go away", "what?", "tell me about the bell"])] == ["ask_leave", "ask_leave_again", "leave_unsure"]


@pytest.mark.parametrize("line", ["wait here", "Stay here.", "stay put", "hold this room", "wait for me", "stay",
                                  "guard the door", "stay right here until I return", "don't follow me", "I'll be back, wait here"])
def test_told_to_wait_lydia_stays(line):
    c = _lydia(scene="ally", facts=[("met", "lydia")])
    (m, said), = _moves(c, [line])
    assert m == "stay_here" and "wait" in said.lower() or "hold" in said.lower()


@pytest.mark.parametrize("line", ["follow me", "come along", "let's go", "come with me", "come", "stay with me", "don't leave me"])
def test_waiting_and_told_to_follow_lydia_comes(line):
    c = _lydia(scene="ally", facts=[("met", "lydia"), ("hold", "lydia")])
    (m, _), = _moves(c, [line])
    assert m == "follow_me"


def test_orders_only_to_an_ally_and_not_heard_in_questions():
    c = _lydia(scene="ally", facts=[("met", "lydia")])
    for line in ["should I wait here?", "why did you leave home?", "where did the miners go away to?"]:
        (m, _), = _moves(c, [line])
        assert m not in ("ask_leave", "stay_here", "follow_already"), line
    (m, _), = _moves(_lydia(scene="alone"), ["leave me alone"])
    assert m == "not_ally"
    (m, _), = _moves(_lydia(scene="fight"), ["wait here"])
    assert m == "not_ally_fight"


def test_the_fight_won_lydia_opens_with_thanks():
    c = _lydia(scene="ally")
    c.e.set_facts("thanks", [("yes",)], arity=1)
    c.e.run()
    (o,), = c.e.tuples("opener")
    c.e.set_facts("thanks", [], arity=1)
    assert str(o).strip('"').startswith("Thank you for helping me, stranger.")

