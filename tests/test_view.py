"""Views (pdl/view.py): an app's page as rules beside its program. A view's state changes by
add/del rules, its events are facts for one step, a step runs until the state stays, and the
view's own predicates are apart from the program's (view:p). Post's lattice is the example:
examples/algebra/02_post/post.view, drawn by pdl/web/static/view.js."""
import json
from pathlib import Path

import pytest

from pdl.figure import load
from pdl.view import PREFIX, build, compile_view
from pdl.web.server import Workspace
from vaults_walk import key_to, level_one, nearest, where

ROOT = Path(__file__).resolve().parents[1]
ORDER = ROOT / "examples" / "algebra"


def test_add_and_del_become_rules_of_the_next_state():
    text, meta = compile_view("""
        mode(incl).
        % a comment before the rule
        add mode(M) :- clicked(modes, M).
        del mode(_) :- clicked(modes, _).
        t(X, L) :- X =.. L.
    """)
    assert "mode__add(M) :- clicked(modes, M)." in text
    assert "mode__del(S__1) :- mode(S__1), clicked(modes, _)." in text
    assert "mode__next(S__1) :- mode(S__1), \\+ mode__del(S__1)." in text
    assert "t(X, L) :- X =.. L." in text   # (=.. is no full stop)
    assert meta["state"] == {"mode": "mode__next"} and meta["arity"] == {"mode": 1}
    assert text.count("\n") >= 6   # (the view's lines stay where they were: errors name them)


def test_a_state_has_one_arity():
    with pytest.raises(ValueError, match="arity"):
        compile_view("add p(X) :- q(X).\nadd p(X, Y) :- q(X), q(Y).")


def run(ws, info, events=None):
    r = ws.run_session(info["id"], events or {}, ["node/3", "cursor/1", "span/5", "size/2", "link/5", "layer/3", "with/2"],
                       once=info["events"], settle=info["state"])
    return r["answers"], r["ms"]["steps"]


def test_the_view_keeps_apart_from_the_program(tmp_path):
    # the program has size/2 and link/3; the view's scene has size/2 and link/5 of its own
    (tmp_path / "p.lp").write_text(":- dynamic want/1.\nsize(a, 1). size(b, 2).\nbig(X) :- size(X, N), N > 1.\n"
                                   "link(a, b, c).\ngot(X) :- want(X), size(X, _).\n")
    (tmp_path / "p.view").write_text(":- include('p.lp').\nsize(a, 9).\nnode(X, 0, 0) :- size(X, _).\n"
                                     "link(x, 1, a, a, \"A\").\nspan(s, 1, 1, plain, T) :- big(T).\n"
                                     "add want(X) :- clicked(node, X).\n")
    program, names = build((tmp_path / "p.view").read_text(), str(tmp_path))
    assert names["names"]["size/2"] == PREFIX + "size" and names["names"]["node/3"] == PREFIX + "node"
    assert names["state"] == {"want": PREFIX + "want__next"}   # (the program's input keeps its name)
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("p.view")
    a, _ = run(ws, info)
    assert [r[4] for r in a["span"]] == ["b"]               # (the program's size/2: a 9 of the view's is not it)
    assert {r[0] for r in a["node"]} == {"a"} and a["size"] == [["a", 9]] and len(a["link"]) == 1
    run(ws, info, {"clicked": [["node", "b"]]})
    e = ws.sessions[info["id"]]["engine"]   # (got/1: the program's, which the view does not read - run on demand)
    e.wanted = None
    e.run()
    assert e.tuples("got") == {("b",)}   # (the state, the program's input)


def test_a_state_the_program_gives_by_facts_is_a_parameter(tmp_path):
    (tmp_path / "p.lp").write_text("mode(x).\nshown(M) :- mode(M).\n")
    program, names = build(":- include('p.lp').\nadd mode(M) :- clicked(m, M).\ndel mode(_) :- clicked(m, _).\n",
                           str(tmp_path))
    assert names["state"] == {"mode": PREFIX + "mode__next"}   # (the program's name: its input now)
    assert sum(1 for r in program.rules if r.head.pred == "mode" and not r.body) == 1   # (its fact: the start)


@pytest.fixture(scope="module")
def post():
    ws = Workspace([ORDER, ROOT / "examples" / "tour"], "cpu")
    return ws, ws.open_view("algebra/02_post/post.view")


def test_post_view_draws_and_answers_touches(post):
    ws, info = post
    a, steps = run(ws, info)
    assert len(a["node"]) == 62 and not a["cursor"] and steps == 1
    a, steps = run(ws, info, {"clicked": [["node", "d2"]]})
    assert a["cursor"] == [["d2"]] and any(r[0] == "clone" and r[3:] == ["big", "D₂"] for r in a["span"])
    assert {r[4] for r in a["link"]} >= {"I₂", "D₁"}         # (its neighbours: link/5, the program has link/3)
    a, _ = run(ws, info, {"clicked": [["modes", "chom"]]})   # (pp-interpretations: classes, on layers)
    assert not a["node"] and len(a["layer"]) == 33 and len(a["layer"]) + len(a["with"]) == 62


def test_post_view_asks_the_program(post):
    ws, info = post
    run(ws, info, {"clicked": [["modes", "incl"]]})
    run(ws, info, {"clicked": [["fun", {"t": "arity", "a": [3]}]]})
    for x in (3, 5, 6, 7):   # (majority)
        run(ws, info, {"clicked": [["fun", {"t": "x", "a": [x]}]]})
    a, steps = run(ws, info, {"clicked": [["fun", "add"]]})
    assert a["cursor"] == [["d2"]] and steps == 3   # (the answer, then the clone it names touched)
    e = ws.sessions[info["id"]]["engine"]
    assert e.tuples("ask_fun") == {(1, 3, 232)} and e.tuples("generated") == {("d2",)}


# ----------------------------------------------------------------------------- phase 1: the step model
COUNT = "n(0).\nn1(M) :- n(N), M is N + 1.\ndouble(D) :- n(N), D is 2 * N.\n"
APP = """:- include('p.lp').
:- program(counter, 'count.lp', [n - n1]).
add side(S) :- clicked(size, S).
del side(_) :- clicked(size, _).
:- state seen/1.
run(counter, 5, 1000) :- clicked(go, _).
add seen(K) :- ran(counter, K).
:- state rung/0.
add rung :- rang(bell).
'counter:n'(0) :- clicked(reset, _).
span(p, 1, 1, plain, N) :- counter:double(N).
span(p, 2, 1, plain, T) :- now(T).
cells(N) :- aggregate_all(count, cell(_), N).
timer(clock, 500) :- side(S), S > 4.
"""


@pytest.fixture()
def app(tmp_path):
    (tmp_path / "p.lp").write_text("%! device cpu\nside(4).\ncell(X) :- side(S), between(1, S, X).\n")
    (tmp_path / "count.lp").write_text(COUNT)
    (tmp_path / "a.view").write_text(APP)
    ws = Workspace(tmp_path, "cpu")
    return ws, ws.open_view("a.view")


def step(ws, info, events, want=("span/5", "cells/1", "timer/2", "seen/1"), **kw):
    r = ws.run_session(info["id"], events, list(want), once=info["events"], settle=info["state"], **kw)
    return r["answers"]


def spans(a):
    return {r[1]: r[4] for r in a["span"]}


def test_a_parameter_replaces_the_programs_facts(app):
    ws, info = app
    assert step(ws, info, {})["cells"] == [[4]]                                  # (the program's fact: the start)
    a = step(ws, info, {"clicked": [["size", 9]]})
    assert a["cells"] == [[9]] and a["timer"] == [["clock", 500]]


def test_a_rule_defined_state_is_still_an_error(tmp_path):
    (tmp_path / "p.lp").write_text("side(S) :- S = 4.\n")
    with pytest.raises(ValueError, match="rules"):
        build(":- include('p.lp').\nadd side(S) :- clicked(size, S).\n", str(tmp_path))


def test_a_program_beside_runs_in_steps(app):
    ws, info = app
    assert spans(step(ws, info, {"now": [[100]]})) == {1: 0, 2: 100}
    a = step(ws, info, {"clicked": [["go", "x"]]})
    assert spans(a)[1] == 8 and a["seen"] == [[5]]      # (5 steps, its carry n <- n1; double: the last run's)
    assert spans(step(ws, info, {"clicked": [["go", "x"]]}))[1] == 18
    assert spans(step(ws, info, {"clicked": [["reset", "x"]]}))[1] == 0   # (counter:n given: its n facts)
    assert spans(step(ws, info, {"clicked": [["go", "x"]]}))[1] == 8      # (given again after its carry)


def test_events_of_time_and_a_state_without_arguments(app):
    ws, info = app
    step(ws, info, {})
    step(ws, info, {"rang": [["bell"]]})
    assert ws.sessions[info["id"]]["engine"].tuples("view:rung#0")


def test_answers_that_did_not_change_stay_out(app):
    ws, info = app
    step(ws, info, {}, delta=True)
    a = step(ws, info, {"now": [[7]]}, delta=True)
    assert set(a) == {"span"} and spans(a)[2] == 7
    c = step(ws, info, {"now": [[8]]}, delta=True, columns=["span"])
    assert c["span"]["n"] == 2 and "columns" in c["span"]


def test_a_large_program_beside_is_built_when_first_needed(tmp_path, monkeypatch):
    # (a large one - over server.BACKGROUND_SIZE: Ember Vaults' Brannoc - is not built when the
    # view opens; the view goes on without it, and a step that runs it waits for it, built in a
    # process of its own)
    from pdl.web import server
    monkeypatch.setattr(server, "BACKGROUND_SIZE", 0)
    (tmp_path / "p.lp").write_text("%! device cpu\nside(4).\ncell(X) :- side(S), between(1, S, X).\n")
    (tmp_path / "count.lp").write_text(COUNT)
    (tmp_path / "a.view").write_text(APP)
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("a.view")
    sub = ws.sessions[info["id"]]["view"]["subs"]["counter"]
    a = step(ws, info, {})
    assert sub["engine"] is None and "builder" in sub and a["cells"] == [[4]] and 1 not in spans(a)
    a = step(ws, info, {"clicked": [["go", "x"]]})
    assert sub["engine"] is not None and a["seen"] == [[5]] and spans(a)[1] == 8   # (as built at once)


def test_the_state_goes_on_in_new_rules(app):
    ws, info = app
    step(ws, info, {"clicked": [["size", 9]]})
    step(ws, info, {"clicked": [["go", "x"]]})
    new = ws.open_view("a.view", keep=info["id"])
    a = step(ws, new, {})
    assert a["cells"] == [[9]] and a["seen"] == [[5]] and spans(a)[1] == 10   # (counter's n: 5, run again)


def test_the_programs_device_hint(app):
    ws, info = app
    assert info["device"] == "cpu" and ws.open_view("a.view", device="cpu")["device"] == "cpu"


# ----------------------------------------------------------------------------- phase 2: what the page sends
def test_the_pages_events_reach_the_rules(tmp_path):
    (tmp_path / "v.view").write_text(
        ":- state got/2.\n"
        "add got(key, K) :- pressed(K).\n"
        "add got(word, T) :- typed(p, say, T).\n"
        "add got(at, X-Y) :- down(board, X, Y).\n"
        "add got(drag, N) :- aggregate_all(count, drag(board, _, _), N), N > 0.\n"
        "add got(slid, V) :- slid(p, speed, V).\n")
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("v.view")
    for ev in ({"pressed": [["g"]]}, {"typed": [["p", "say", {"s": "hello world"}]]}, {"down": [["board", 2.5, 3]]},
               {"drag": [["board", 1, 1], ["board", 1.5, 1], ["board", 2, 1]]}, {"slid": [["p", "speed", 7]]}):
        ws.run_session(info["id"], ev, [], once=info["events"], settle=info["state"])
    got = {(k, str(getattr(v, "text", v))) for k, v in ws.sessions[info["id"]]["engine"].tuples("view:got")}
    assert got == {("key", "g"), ("word", "hello world"), ("at", "2.5-3.0"), ("drag", "3"), ("slid", "7")}   # (coordinates: floats)
    assert any(type(v).__name__ == "String" for k, v in ws.sessions[info["id"]]["engine"].tuples("view:got") if k == "word")


def test_answers_of_one_name_and_two_arities(tmp_path):
    (tmp_path / "v.view").write_text("node(a, 1, 2).\nnode(main, b, 3, 4).\n")
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("v.view")
    a = ws.run_session(info["id"], {}, ["node/3", "node/4"], once=info["events"], settle=info["state"])["answers"]
    assert a["node/3"] == [["a", 1, 2]] and a["node/4"] == [["main", "b", 3, 4]]


# ----------------------------------------------------------------------------- phase 3: a game beside the page
def test_once_inputs_actions_that_come_later_and_reset(tmp_path):
    # go/1 holds for one step of the program; a step that ends at 5 asks for one more (as vaults.lp's
    # again does after the stairs: run(game, 1, 1) :- game:again); reset starts it over
    (tmp_path / "c.lp").write_text(":- dynamic go/1.\nn(0).\nn1(M) :- n(N), go(K), M is N + K.\n"
                                   "n1(M) :- n(N), \\+ go(_), M is N + 100.\nagain :- n1(5).\n")
    (tmp_path / "v.view").write_text(":- program(c, 'c.lp', [n - n1], [go]).\n"
                                     "'c:go'(5) :- clicked(b, five).\nrun(c, 1, 0) :- clicked(b, five).\n"
                                     "run(c, 1, 0) :- clicked(b, ping).\nrun(c, 1, 1) :- c:again.\n"
                                     "reset(c) :- clicked(b, reset).\nshown(N) :- c:n1(N).\n")
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("v.view")
    show = lambda ev: ws.run_session(info["id"], ev, ["shown/1"], once=info["events"], settle=info["state"])["answers"]["shown"]
    assert show({"clicked": [["b", "five"]]}) == [[105]]   # (0 + 5: again, so one more step, without go: + 100)
    assert show({"clicked": [["b", "ping"]]}) == [[205]]   # (go held for that one step only)
    assert show({"clicked": [["b", "reset"]]}) == [[100]]  # (from the start: n(0), no go)


def test_vaults_plays_as_a_view():
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["span/5", "panel/3", "node/4", "subtitle/1", "camera/5", "button/5", "on/2", "polyline/5", "slide/7"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[12345]]), want, once=info["events"], settle=info["state"])["answers"]
    a = play({})
    assert sorted(r[0] for r in a["panel"]) == ["choose", "story"] and not a["node"]   # (the choice of a hero)
    assert {r[3] for r in a["button"] if r[0] == "choose"} == {"knight", "wizard", "barbarian", "begin"}
    plates = {r[6] for r in a["slide"] if r[0] == "gallery"}
    assert a["on"] == [["choose", "knight"]] and plates == {"slide_knight_bare.png", "slide_knight_hand.png", "slide_knight_arm.png",
                                                             "slide_wizard.png", "slide_barbarian.png"}   # (three plates: the chosen one in parts)
    a = play({"pressed": [["2"]]})                                          # (the wizard)
    assert a["on"] == [["choose", "wizard"]]
    a = play({"pressed": [["enter"]]})                                      # (a new game: its seed, its first step)
    assert a["subtitle"] == [["The Cellars · level 1 of 5 · turn 1"]] and any(r[1] == "hero" for r in a["node"])
    for k in ("arrowright", "arrowright", "r", "escape", "2"):                # (R: the camp opened - no turn - and shut)
        a = play({"pressed": [[k]]})
    log = [r[4] for r in sorted((r for r in a["span"] if r[0] == "logbook"), key=lambda r: r[1]["a"])]   # (by s(Turn, Order))
    assert log[0] == "You finally reach the ember vaults. There is no way back." and "Lightning: nothing stands in a straight line from you (the spell is kept)." in log
    assert a["subtitle"] == [["The Cellars · level 1 of 5 · turn 4"]] and a["camera"]
    sheet = {r[1]: r[4] for r in a["span"] if r[0] == "heroes" and r[2] == 1}
    assert sheet[1].startswith("Wizard, level 1") and sheet[2].startswith("Hit points")



def test_vaults_title_tells_who_each_hero_is_and_the_keys_are_one_two_three():
    """The choice of a hero: each one's line (class_tale/3), no instructions; in play the
    hero's own moves are 1 and 2, the potion 3, and Q E Z C step diagonally."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["span/5", "text/5", "status/1", "button/5", "game:hero1/7", "game:floor/2"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[12345]]), want, once=info["events"], settle=info["state"])["answers"]
    a = play({})
    tales = {(r[1]["a"][0], r[1]["a"][1]): r[4] for r in a["text"] if r[0] == "gallery" and isinstance(r[1], dict) and r[1]["t"] == "tr"}
    assert tales[("knight", 1)] == "Iron on the shoulders," and len(tales) == 6
    assert [r[4] for r in a["span"] if r[0] == "story"] and not any("Enter" in r[4] or "Datalog" in r[4] for r in a["span"] if r[0] == "story")
    a = play({"pressed": [["enter"]]})                                      # (the knight)
    assert "1 block · 2 shield bash · 3 potion · R make camp · > < stairs · T talk · M map" in a["status"][0][0]
    notes = {r[3]: r[4] for r in a["button"] if r[0] == "acts"}
    assert notes["block"] == "Block" and notes["quaff"] == "Potion"
    a = play({"pressed": [["3"]]})
    log = [r[4] for r in a["span"] if r[0] == "logbook"]
    assert any(t.startswith("You drink a potion") or t == "You have no potion." for t in log), log
    x, y = a["game:hero1"][0][:2]
    floor = {tuple(f) for f in a["game:floor"]}
    for k, (dx, dy) in {"q": (-1, -1), "e": (1, -1), "z": (-1, 1), "c": (1, 1)}.items():
        if (x + dx, y + dy) in floor:
            a = play({"pressed": [[k]]})
            assert tuple(a["game:hero1"][0][:2]) in {(x + dx, y + dy), (x, y)}   # (a step that way, or a blow there)
            break


def test_vaults_shows_what_you_face_in_a_fight():
    """A fight is a board: where each monster in sight will strike next turn is marked on the map
    (a box a square), and the nearest one's plate is in a card beside the map - not over it, the
    card there all through play (the map keeps its size)."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["region/5", "region_overlay/1", "slide/7", "text/5", "box/6", "game:hpos1/2", "game:floor/2", "game:mon/6"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), want, once=info["events"], settle=info["state"])["answers"]
    play({"pressed": [["3"]]})                                              # (the barbarian)
    a = play({"pressed": [["enter"]]})
    assert any(r[0] == "foe" for r in a["region"]) and not a.get("region_overlay")
    # (nothing faces the hero yet: the card holds the plate of where they stand - the start room's
    # stairs up, on the first level fallen in: no way back)
    assert {r[1]: r[4] for r in a["text"] if r[0] == "foe"} == {"place_name": "NO WAY BACK", "place_note": "nothing faces you"}
    assert [r[6] for r in a["slide"] if r[0] == "foe"] == ["slide_room_torch_stair_up.png"]   # (the start room has its wall torch)
    places, spawns = set(), level_one(1073741823, "spawn")["spawn"]
    for _ in range(40):                                                     # (out along a passage, to the nearest monster)
        hero, floor = where(a)
        foe = nearest(floor, hero, [(m[2], m[3]) for m in a["game:mon"]] or [(x, y) for _, _, x, y, _ in spawns])
        a = play({"pressed": [[key_to(floor, hero, foe)]]})
        places |= {r[4] for r in a["text"] if r[1] == "place_name"}
        if any(r[1] == "foe_name" for r in a["text"]):
            break
    assert "A PASSAGE" in places
    said = {r[1]: r[4] for r in a["text"] if r[0] == "foe"}
    faces = {"slide_kobold.png": ("KOBOLD", "10 / 10  ·  stabs for 4"), "slide_rat.png": ("GIANT RAT", "6 / 6  ·  bites for 3"),
             "slide_beetle.png": ("FIRE BEETLE", "5 / 5  ·  nips for 2")}
    plate, = [r[6] for r in a["slide"] if r[0] == "foe"]
    assert (said["foe_name"], said["foe_hp"]) == faces[plate] and not a.get("region_overlay")
    marked = [r for r in a["box"] if r[0] == "map" and isinstance(r[1], dict) and r[1]["t"] == "danger"]
    assert marked   # (where it strikes)


def test_vaults_draws_a_portal_and_where_it_will_send_from():
    """A portal on the map: an arch of dots, its vortex turning inside it (faster the turn before
    it sends), and a dashed square where the next one will step out; its plate in the card when
    no monster faces you. The hero's moves glide - the window follows her as drawn - and hop."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["node/4", "glyph/2", "style/3", "box/6", "slide/7", "camera_on/2", "tween_ease/1", "game:hpos1/2", "game:floor/2",
            "game:room_tile/2"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1]]), want, once=info["events"], settle=info["state"])["answers"]
    a = play({"pressed": [["enter"]]})                                       # (the knight, the game of seed 1)
    assert a["camera_on"] == [["map", "hero"]] and a["tween_ease"] == [["out"]]
    style = lambda a: {(str(r[0]), r[1]): r[2] for r in a["style"]}
    hop = style(a)[("hero", "hop")]
    assert (hop["f"] if isinstance(hop, dict) else hop) > 0 and style(a)[("hero", "dust")] in (True, "true")
    hero, floor = where(a)                                                  # (to the nearest portal's room: two squares in front of it)
    px, py = nearest(floor, hero, level_one(1, "portal_at")["portal_at"])
    room = {tuple(t) for t in a["game:room_tile"]}
    goal = (px, py + 2) if (px, py + 2) in room else (px, py + 1)
    for _ in range(40):
        hero, floor = where(a)
        if hero == goal:
            break
        a = play({"pressed": [[key_to(floor, hero, goal)]]})
    nodes = {r[1]["t"]: r[1]["a"] for r in a["node"] if r[0] == "map" and isinstance(r[1], dict) and r[1]["t"] in ("portal", "vortex")}
    assert nodes["portal"] == nodes["vortex"] == [px, py]
    assert {r[0]["t"]: r[1] for r in a["glyph"] if isinstance(r[0], dict) and r[0]["t"] in ("portal", "vortex")} == {"portal": "portal", "vortex": "vortex"}
    spins, mouths = [], []
    for _ in range(4):                                                      # (wait: it sends every third turn)
        a = play({"pressed": [["."]]})
        spin = next(r[2] for r in a["style"] if isinstance(r[0], dict) and r[0]["t"] == "vortex" and r[1] == "spin")
        spins.append(spin["f"] if isinstance(spin, dict) else spin)
        mouths.append([r[1]["a"] for r in a["box"] if r[0] == "map" and isinstance(r[1], dict) and r[1]["t"] == "mouth"])
    assert any(mouths) and all((s == -420) == bool(m) for s, m in zip(spins, mouths)), (spins, mouths)


def test_the_spellbook_is_browsed_page_by_page_and_shows_a_plate_only_when_chosen():
    """A wizard's spellbook: the spells' symbols in a grid of pages, their uses under them; the
    arrows turn from one to the next, and only the chosen one's plate is projected; Enter
    casts it and shuts the book."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["region_overlay/1", "slide/7", "text/5", "node/4", "glyph/2", "span/5"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[12345]]), want, once=info["events"], settle=info["state"])["answers"]
    play({"pressed": [["2"]]})                                              # (the wizard)
    play({"pressed": [["enter"]]})
    a = play({"pressed": [["g"]]})
    said = lambda a: {r[1] if isinstance(r[1], str) else r[1]["t"]: r[4] for r in a["text"] if r[0] == "book"}
    assert a["region_overlay"] == [["book"]] and not [r for r in a["slide"] if r[0] == "book"]
    assert said(a)["bk_none"] == "choose a spell to read of it" and said(a)["bpips"] in ("●●●", "●")   # (lightning: three uses at the first level; heal: one)
    syms = {r[1]: r[1] for r in a["glyph"] if isinstance(r[0], dict) and r[0]["t"] == "bsym"}
    assert set(syms) == {"sp_lightning", "sp_heal"}
    a = play({"pressed": [["arrowright"]]})                                 # (the first page: lightning)
    assert [r[6] for r in a["slide"] if r[0] == "book"] == ["slide_spell_lightning.png"] and said(a)["bk_name"] == "LIGHTNING"
    a = play({"pressed": [["arrowright"]]})                                 # (the next: heal)
    assert [r[6] for r in a["slide"] if r[0] == "book"] == ["slide_spell_heal.png"] and said(a)["bk_name"] == "HEAL"
    assert said(a)["bk_uses"].startswith("1 of 1 left")
    a = play({"pressed": [["enter"]]})                                      # (cast: the book shut)
    assert not a.get("region_overlay") and any("Heal:" in r[4] for r in a["span"] if r[0] == "logbook")


def test_making_camp_eats_food_auto_or_by_hand():
    """R opens the camp: the food's supplies, three rests and what each would eat (auto); M lets
    the food be set out by hand, a click a portion; 1 2 3 makes camp and shuts it."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["region_overlay/1", "text/5", "span/5", "node/4", "glyph/2"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[12345]]), want, once=info["events"], settle=info["state"])["answers"]
    play({"pressed": [["enter"]]})                                          # (the knight)
    a = play({"pressed": [["r"]]})
    said = lambda a: {(r[1] if isinstance(r[1], str) else (r[1]["t"], r[1]["a"][0])): r[4] for r in a["text"] if r[0] == "camp"}
    assert a["region_overlay"] == [["camp"]] and said(a)["camp_food"] == "your food makes 8 supplies"
    eats = str(said(a)[("reats", 3)])                                       # (a full rest: 7 of the 8, none to spare)
    assert "2 hardtack" in eats and "1 dried meat" in eats and "waterskin" not in eats
    a = play({"pressed": [["m"]]})                                          # (by hand: nothing set out)
    assert said(a)["camp_meal"].startswith("set out: 0 supplies")
    glyphs = {r[1] for r in a["glyph"] if isinstance(r[0], dict) and r[0]["t"] == "invg" and r[0]["a"][0] == "larder"}
    assert glyphs == {"fd_hardtack", "fd_waterskin", "fd_dried_meat"}
    a = play({"down": [["camp", 13 + 20 * 1 + 10, 120]]})                  # (the second cell: hardtack, one portion)
    assert said(a)["camp_meal"].startswith("set out: 2 supplies")
    a = play({"pressed": [["1"]]})                                          # (a small rest on it)
    log = [r[4] for r in a["span"] if r[0] == "logbook"]
    assert not a.get("region_overlay") and any("small rest, on 2 supplies" in t for t in log), log


def test_the_walls_and_floor_are_figures_under_what_stands():
    """The map's walls are LCD segments, one a side of the floor (wall_h, wall_v, centred on the
    side), the floor a small square a tile, a door a slab across its passage: figures
    (pdl/views/walls.view, the PLATO kit's tile set), drawn under all that stands (style z)."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), ["node/4", "glyph/2", "box/6", "line/6"],
                                     once=info["events"], settle=info["state"])["answers"]
    play({"pressed": [["enter"]]})
    a = play({"pressed": [["ArrowRight"]]})
    kind = lambda r: r[0]["t"] if isinstance(r[0], dict) else str(r[0])
    glyphs = {}
    for r in a["glyph"]:
        glyphs.setdefault(kind(r), set()).add(r[1])
    assert glyphs["flr"] == {"floor"} and glyphs["wseg"] == {"wall_h", "wall_v"}
    assert not glyphs.get("door") or glyphs["door"] <= {"door_h", "door_v"}
    for r in a["node"]:   # (a wall segment sits on the side of its square: a whole x or y, the other half-way)
        if isinstance(r[1], dict) and r[1]["t"] == "wseg":
            x, y = (float(v["f"]) if isinstance(v, dict) else float(v) for v in r[2:4])
            assert (x % 1, y % 1) in ((0.5, 0.0), (0.0, 0.5)), r
    assert not [r for r in a.get("line", []) if r[0] == "map"] and not [r for r in a.get("box", []) if r[0] == "map" and str(r[1]) in ("floor", "door")]
    figs = load(ROOT / "examples/games/vaults/figures.view")
    assert {"floor", "wall_h", "wall_v", "door_h", "door_v"} <= set(figs)


def test_a_plain_step_is_foreseen_so_the_hero_sets_off_at_once():
    """foresee(Key, hero, X, Y): each key that walks the hero onto open floor names the square,
    one step that way - the page sets off before the turn's answer comes; none into a wall."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), ["foresee/4", "node/4", "game:floor/2"],
                                     once=info["events"], settle=info["state"])["answers"]
    a = play({"pressed": [["enter"]]})
    f = lambda v: float(v["f"]) if isinstance(v, dict) else float(v)
    hx, hy = next((f(r[2]), f(r[3])) for r in a["node"] if r[1] == "hero")
    floor = {(int(x), int(y)) for x, y in a["game:floor"]}
    seen = {}
    for k, who, x, y in a["foresee"]:
        assert who == "hero"
        dx, dy = f(x) - hx, f(y) - hy
        assert max(abs(dx), abs(dy)) == 1 and (int(f(x)), int(f(y))) in floor, (k, dx, dy)
        seen[k] = (dx, dy)
    assert seen and seen.get("arrowright", (1, 0)) == (1, 0) and seen.get("w", (0, -1)) == (0, -1)
    walls = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy) and (int(hx - 0.5 + dx), int(hy - 0.5 + dy)) not in floor]
    assert not [k for k, d in seen.items() if d in walls]


def test_a_blow_is_foreseen_the_swing_at_once_and_the_turn_swings_it():
    """Beside a monster, the key into it foresees the swing and the lunge (foresee_play/3,
    foresee_effect/3) - no step that way - and the turn it makes is that swing."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["foresee/4", "foresee_play/3", "foresee_effect/3", "style/3", "game:hpos1/2", "game:floor/2", "game:shown_mon/6"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), want, once=info["events"], settle=info["state"])["answers"]
    a = play({"pressed": [["enter"]]})
    spawns = level_one(1073741823, "spawn")["spawn"]
    for _ in range(60):   # (to the nearest monster, till it stands beside the hero, seen)
        hero, floor = where(a)
        seen = [(m[2], m[3]) for m in a["game:shown_mon"]]
        near = [m for m in seen if max(abs(m[0] - hero[0]), abs(m[1] - hero[1])) == 1]
        if near:
            break
        a = play({"pressed": [[key_to(floor, hero, nearest(floor, hero, seen or [(x, y) for _, _, x, y, _ in spawns]))]]})
    assert near, "never beside a monster"
    foe = near[0]
    key = key_to(floor | {foe}, hero, foe)
    f = lambda v: float(v["f"]) if isinstance(v, dict) else float(v)
    assert [key, "hero", "swing"] in [list(r) for r in a["foresee_play"]]
    (lunge,) = [r for r in a["foresee_effect"] if r[0] == key]
    assert lunge[2] == "hero" and lunge[1]["t"] == "lunge" and (f(lunge[1]["a"][0]), f(lunge[1]["a"][1])) == (foe[0] + 0.5, foe[1] + 0.5)
    assert key not in {r[0] for r in a["foresee"]}   # (no step into it)
    a = play({"pressed": [[key]]})
    assert ["hero", "fig_play", "swing"] in [list(r) for r in a["style"]]


@pytest.mark.parametrize("hero, aim, move", [("1", "1", "block"), ("1", "2", "bash"), ("2", "1", "bolt"), ("3", "1", "leap")])
def test_each_heros_own_moves_are_foreseen(hero, aim, move):
    """Aimed (1 or 2), a side's key foresees the hero's own move (foresee_play/3; the leap its
    landing too, foresee/4) - and the turn it makes plays that move. The whirlwind, not charged
    yet, is not foreseen."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["foresee/4", "foresee_play/3", "foresee_effect/3", "style/3"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), want, once=info["events"], settle=info["state"])["answers"]
    play({"pressed": [[hero]]})
    a = play({"pressed": [["enter"]]})
    assert not [r for r in a["foresee_play"] if r[2] == "whirl"]
    a = play({"pressed": [[aim]]})
    keys = [r[0] for r in a["foresee_play"] if r[1] == "hero" and r[2] == move]
    assert keys, (move, a["foresee_play"])
    if move == "leap":
        assert {r[0] for r in a["foresee"]} >= set(keys)   # (where she lands: foreseen as a step is)
    a = play({"pressed": [[keys[0]]]})
    assert ["hero", "fig_play", move] in [list(r) for r in a["style"]]



def test_a_torch_bought_is_in_the_pack():
    """A torch bought from Brannoc (gear(torch, off) in the game) is in the pack's grid, lit or
    not, and said when chosen (it once showed nowhere: the gold went, the pack looked the same)."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), ["glyph/2", "node/4", "button/5"],
                                     once=info["events"], settle=info["state"])["answers"]
    play({"pressed": [["enter"]]})
    game = ws.sessions[info["id"]]["view"]["subs"]["game"]["engine"]
    game.set_facts("gear", [("torch", "off")], arity=2)                   # (as a deal leaves it)
    play({"clicked": [["acts", "wait"]]})
    a = play({"pressed": [["i"]]})
    shown = {str(r[1]) for r in a["node"] if r[0] == "pack"}
    assert "torch" in {r[1] for r in a["glyph"] if isinstance(r[0], dict) and r[0]["t"] == "invg" and str(r[0]) in shown}
    assert [r[4] for r in a["button"] if r[3] == "torch"] == ["Torch up"]

def test_the_pack_is_the_hero_with_what_is_worn_in_slots_round_her():
    """The pack as role-playing games have it: the hero's own plate, without weapons; the
    armour, the weapon and the off hand in slots of their own; the rest in a grid beside. One
    thing chosen at a time, wherever it is, and said under the hero."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), ["slide/7", "text/5", "draw/7", "node/4", "glyph/2", "box/6"],
                                     once=info["events"], settle=info["state"])["answers"]
    play({"pressed": [["enter"]]})                                           # (the knight)
    a = play({"pressed": [["i"]]})
    assert [r[6] for r in a["slide"] if r[0] == "pack"] == ["slide_knight_pack.png"]
    where = lambda c: c["a"][0] if isinstance(c, dict) else c              # (slot(weapon): weapon; bag: bag)
    shown = {str(r[1]) for r in a["node"] if r[0] == "pack"}
    symbols = sorted((where(r[0]["a"][0]), r[1]) for r in a["glyph"] if isinstance(r[0], dict) and r[0]["t"] == "invg" and str(r[0]) in shown)
    assert symbols == [("armour", "chain_mail"), ("bag", "fd_dried_meat"), ("bag", "fd_hardtack"), ("bag", "fd_waterskin"), ("bag", "gold"),
                       ("bag", "potion"), ("off_hand", "shield"), ("weapon", "sword")]   # (every thing a figure of its own)
    assert not [r for r in a["draw"] if r[0] == "pack" and r[1]["t"] == "invi"]   # (no sketches)
    said = lambda a: {r[1]: r[4] for r in a["text"] if r[0] == "pack" and r[1] in ("about0", "about1", "about2")}
    assert said(a) == {}                                                     # (nothing chosen: nothing said)
    num = lambda v: float(v["f"]) if isinstance(v, dict) else float(v)
    cells = {(where(r[1]["a"][0]), r[1]["a"][1]): [num(v) for v in r[2:]] for r in a["box"] if r[0] == "pack" and isinstance(r[1], dict) and r[1]["t"] == "invc"}
    assert cells[("off_hand", 1)][2] < min(x for (g, _), (x, _, _, _) in cells.items() if g == "bag")   # (the grid clear of the off hand)
    a = play({"down": [["pack", 134, 88]]})                                  # (the off hand: the shield)
    assert said(a)["about1"] == "SHIELD" and [r[6] for r in a["slide"] if r[0] == "pack"] == ["slide_item_shield.png"]
    a = play({"down": [["pack", 157, 35]]})                                  # (the potions, in the grid: the shield let go)
    assert said(a) == {"about1": "2 POTIONS", "about2": "drink one: 3"}
    assert [r[6] for r in a["slide"] if r[0] == "pack"] == ["slide_item_potion.png"]   # (every thing has a plate now)
    a = play({"down": [["pack", 157, 56]]})                                  # (food: its plate projected in the hero's place)
    assert [r[6] for r in a["slide"] if r[0] == "pack"] == ["slide_food_hardtack.png"] and said(a)["about1"] == "2 HARDTACK"
    a = play({"down": [["pack", 157, 56]]})                                  # (let go: the hero again)
    assert [r[6] for r in a["slide"] if r[0] == "pack"] == ["slide_knight_pack.png"]
    a = play({"down": [["pack", 20, 40]]})                                   # (the armour)
    assert said(a) == {"about1": "CHAIN MAIL", "about2": "your guard: 2 off every blow"}
    assert [r[6] for r in a["slide"] if r[0] == "pack"] == ["slide_item_chain_mail.png"]


def test_the_hide_and_a_strong_draught_show_their_own_plates_in_the_pack():
    """The barbarian's hide armour and Brannoc's strong healing draught: chosen in the pack, each
    projects a plate of its own (their slide rows once were missing from the view's block)."""
    plate = lambda a: [r[6] for r in a["slide"] if r[0] == "pack"]
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), ["slide/7"], once=info["events"], settle=info["state"])["answers"]
    play({"pressed": [["3"]]})                                              # (the barbarian)
    play({"pressed": [["enter"]]})
    play({"pressed": [["i"]]})
    assert plate(play({"down": [["pack", 20, 40]]})) == ["slide_item_hide.png"]   # (the armour slot)
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), ["slide/7"], once=info["events"], settle=info["state"])["answers"]
    play({"pressed": [["enter"]]})                                          # (the knight, two strong draughts bought)
    ws.sessions[info["id"]]["view"]["subs"]["game"]["engine"].set_facts("goods", [("strong_potion", 2)], arity=2)
    play({"clicked": [["acts", "wait"]]})
    play({"pressed": [["i"]]})
    assert plate(play({"down": [["pack", 176, 35]]})) == ["slide_item_strong_potion.png"]   # (after the potions)


def test_a_worn_thing_dragged_out_of_its_slot_stays_on_and_says_so():
    """What is worn cannot be taken off; a try - a press on it dragged out of its cell - shakes
    it, "IT STAYS ON" rises off it, a bump sounds, and its cell beats red a few times, then stops.
    A drag inside the cell, or out of the bag's grid, is no try; one try a press."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[1073741823]]), ["box/6", "effect/3", "sound/2", "timer/2", "style/3"],
                                     once=info["events"], settle=info["state"])["answers"]
    play({"pressed": [["enter"]]})                                           # (the knight)
    play({"pressed": [["i"]]})
    red = lambda a: [r for r in a["box"] if r[1] == "refuse_cell"]
    tries = lambda a: sorted(str(r[1]) for r in a["effect"] if "refuse" in str(r[0]))
    pulse = lambda a: [float(r[2]["f"]) if isinstance(r[2], dict) else float(r[2]) for r in a["style"]
                       if r[0] == "refuse_cell" and r[1] == "fill_alpha"]
    a = play({"down": [["pack", 20, 40]]})                                   # (a press on the armour)
    a = play({"drag": [["pack", 25, 40], ["pack", 30, 41]]})                 # (still in its cell: no try)
    assert not red(a) and not tries(a)
    a = play({"drag": [["pack", 60, 40], ["pack", 90, 40]]})                 # (out of it: refused)
    assert red(a) and tries(a) == ["shake", str({"t": "float", "a": ["IT STAYS ON"]})]
    assert [r[1] for r in a["sound"] if "refuse" in str(r[0])] == ["bump"] and ["refuse_beat", 110] in a["timer"]
    beats = []
    for _ in range(9):                                                       # (the beat: bright, dim, ... then done)
        a = play({"ticked": [["refuse_beat"]]})
        beats.append(pulse(a)[0] if red(a) else None)
    assert [round(b, 2) for b in beats[:6]] == [0.1, 0.45, 0.1, 0.45, 0.1, 0.45]
    assert beats[6:] == [None, None, None] and not [r for r in a["timer"] if r[0] == "refuse_beat"]
    a = play({"up": [["pack", 90, 40]]})
    a = play({"down": [["pack", 157, 35]]})                                  # (the potions, in the bag: no try)
    a = play({"drag": [["pack", 90, 35]]})
    assert not red(a)


def test_the_editor_reads_saves_and_runs_a_view_as_edited(tmp_path):
    from pdl.web.server import api
    (tmp_path / "v.view").write_text('title("one").\n')
    ws = Workspace(tmp_path, "cpu")
    assert api(ws, "GET", "/api/view", {"name": "v.view"}, {}) == (200, {"name": "v.view", "source": 'title("one").\n'})
    info = ws.open_view("v.view", sources={"v.view": 'title("two").\n'})   # (Run: the view as edited)
    a = ws.run_session(info["id"], {}, ["title/1"], once=info["events"], settle=info["state"])["answers"]
    assert a["title"] == [["two"]]
    assert api(ws, "POST", "/api/view/save", {}, {"name": "v.view", "source": 'title("three").\n'})[0] == 200
    assert (tmp_path / "v.view").read_text() == 'title("three").\n'


GPU = ROOT / "examples" / "gpu"


def _player(ws, info, want, **kw):
    return lambda ev={}: ws.run_session(info["id"], dict(ev, seed=[[777]]), want, once=info["events"],
                                        settle=info["state"], **kw)["answers"]


def test_a_program_beside_runs_first_with_what_the_view_gives_it(tmp_path):
    (tmp_path / "p.lp").write_text("n(100).\n:- dynamic k/1.\nm(X) :- n(N), between(1, N, X).\nc(N) :- aggregate_all(count, m(_), N).\n")
    (tmp_path / "v.view").write_text(":- program(p, 'p.lp', [], []).\n'p:n'(3).\nspan(s, 1, 1, plain, N) :- p:c(N).\n")
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("v.view")
    sub = ws.sessions[info["id"]]["view"]["subs"]["p"]
    assert sub["stale"]   # (not run at opening: its first run comes with the view's n)
    assert _player(ws, info, ["span/5"])()["span"] == [["s", 1, 1, "plain", 3]] and not sub["stale"]


def test_set_from_copies_rows_between_engines():
    from pdl.engine import Engine
    a = Engine('p(1, foo, 2.5). p(-7, f(x, [1, 2]), "s"). p(3, bar, 1.5).', device="cpu")
    a.run()
    b = Engine(":- dynamic r/3.\nq(X, Y, Z) :- r(X, Y, Z).", device="cpu")
    b.set_from("r", a, "p")
    b.run()
    assert b.tuples("q") == a.tuples("p")


def test_a_scene_sends_few_changed_rows_as_a_diff(tmp_path):
    (tmp_path / "v.view").write_text("""
        :- state at/1.
        at(0).
        line(main, l(I), I, 0, I, 1) :- between(1, 200, I).
        line(main, hair, X, 0, X, 1) :- at(X).
        add at(X) :- clicked(b, X).
        del at(X0) :- clicked(b, _), at(X0).
    """)
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("v.view")
    play = _player(ws, info, ["line/6"], delta=True)
    assert len(play()["line"]) == 201
    d = play({"clicked": [["b", 7]]})["line"]   # (one line of 201 moved: it alone goes, and comes)
    assert d["diff"] == 1 and d["add"] == [["main", "hair", 7, 0, 7, 1]] and d["del"] == [["main", "hair", 0, 0, 0, 1]]
    assert "line" not in play({"clicked": [["b", 7]]})   # (the same again: nothing)


def test_columns_take_the_smallest_type_that_holds_them():
    from pdl.engine import Engine
    from pdl.web.server import col_json
    e = Engine("c(a, 1, 300, 70000, 0.5). c(b, -2, 5, 1, 1.5).", device="cpu")
    e.run()
    kinds = [c["t"] for c in col_json(e, "c")["columns"]]
    assert kinds == ["sym", "i8", "i16", "i32", "f32"] and col_json(e, "c")["columns"][0]["ix"] == "u8"


def test_life_plays_as_a_view():
    ws = Workspace([GPU.parent / "simulation"], "cpu")
    info = ws.open_view("life.view")
    play = _player(ws, info, ["status/1", "cells/5"])
    pop = lambda a: int(a["status"][0][0].split(" · ")[1].split()[0])
    gen = lambda a: int(a["status"][0][0].split(" · ")[0].split()[1])
    a = play()
    assert gen(a) == 0 and pop(a) == 21854 == len(a["cells"])   # (life.lp's own board: own/2)
    a = play({"ticked": [["clock"]]})
    assert gen(a) == 1 and pop(a) == 20916                     # (life.lp's population(1, N) of it)
    a = play({"clicked": [["boards", "clear"]]})
    assert pop(a) == 0
    for ev in ({"down": [["board", 10.5, 10.5]]}, {"drag": [["board", 11.5, 10.5], ["board", 12.5, 10.5]]}, {"up": [["board", 12.5, 10.5]]}):
        a = play(ev)
    assert pop(a) == 3                                        # (a blinker drawn)
    a = play({"ticked": [["clock"]]})
    layer = lambda a, k: {(r[2], r[3]) for r in a["cells"] if r[1] == k}
    assert pop(a) == 3 and layer(a, "born") | layer(a, "live") == {(11, 9), (11, 10), (11, 11)}   # (it turned)
    assert layer(a, "born") == {(11, 9), (11, 11)} and layer(a, "dead") == {(10, 10), (12, 10)}   # (one bit: the newborn, the dead fading)
    a = play({"ticked": [["clock"]]})
    assert pop(a) == 3 and gen(a) == 2
    assert layer(a, "dead") == {(11, 9), (11, 11)}


def test_the_pocket_cube_solves_itself_as_a_view():
    ws = Workspace([GPU], "cpu")
    info = ws.open_view("cube.view", device="cpu")
    play = _player(ws, info, ["span/5", "poly3/6", "turn3/7"])
    far = lambda a: next(r[4] for r in a["span"] if r[0] == "distance" and r[1] == 1)
    a = play()
    assert far(a) == 0 and len(a["poly3"]) == 8 * 6 * 4 + 24 * 4
    for m, d in (("r", 1), ("u", 2), ("f_", 3), ("u", 4)):
        a = play({"clicked": [["moves", m]]})
        assert far(a) == d and len(a["turn3"]) == 4             # (the layer turning: its 4 cubies)
    play({"clicked": [["controls", "solve"]]})
    for _ in range(4):
        a = play({"ticked": [["solve"]]})
    assert far(a) == 0 and len([r for r in a["span"] if r[0] == "solution"]) == 4



def test_the_pocket_cube_in_a_browser_turns_but_does_not_search(monkeypatch):
    """%! local_only cube: in the visitor's browser (Pyodide: sys.platform "emscripten") the search
    over every position is not run - it does not fit there; the cube turns and scrambles, the page
    says the distance and Solve need pdl on one's own machine, and offers no Solve."""
    monkeypatch.setattr("sys.platform", "emscripten")
    ws = Workspace([GPU], "cpu")
    info = ws.open_view("cube.view", device="cpu")
    assert "cube" not in ws.sessions[info["id"]]["view"]["subs"]
    play = _player(ws, info, ["span/5", "poly3/6", "turn3/7", "button/5"])
    a = play()
    distance = {r[1]: r[4] for r in a["span"] if r[0] == "distance"}
    assert distance[1] == "distance: on your own machine" and "browser" in distance[2]
    assert "solve" not in {r[3] for r in a["button"]}
    a = play({"clicked": [["moves", "r"]]})
    assert len(a["poly3"]) == 8 * 6 * 4 + 24 * 4 and len(a["turn3"]) == 4         # (it turns all the same)
    a = play({"pressed": [["enter"]]})
    assert not [r for r in a["span"] if r[0] == "solution" and r[2] != 0]

def test_the_neural_network_trains_and_answers_as_a_view():
    ws = Workspace([GPU], "cpu")
    info = ws.open_view("neural.view")
    assert info["device"] == "cpu"
    play = _player(ws, info, ["status/1", "label/2", "cells/5"])
    right = lambda a: int(a["status"][0][0].split()[0])
    assert right(play()) == 160
    play({"clicked": [["node", {"t": "u", "a": [1, 3]}]]})
    assert right(play({"pressed": [["s"]]})) < 160              # (unit 3 of layer 1 silenced)
    assert right(play({"pressed": [["r"]]})) == 160
    play({"clicked": [["controls", "train"]]})
    a = play({"ticked": [["train"]]})
    assert "step" in a["status"][0][0] and right(a) < 160        # (the trainer's weights, from its start)
    assert right(play({"clicked": [["controls", "learnt"]]})) == 160


def test_the_language_model_tells_a_story_as_a_view():
    ws = Workspace([GPU], "cpu")
    info = ws.open_view("llm.view")
    play = _player(ws, info, ["link/5"])
    story = lambda a: "".join(r[4] for r in sorted(a["link"], key=lambda r: r[2]))
    assert story(play()) == "<s>·Once·upon·a·time"
    play({"pressed": [["n"]]})
    assert story(play({"pressed": [["n"]]})) == "<s>·Once·upon·a·time,·there"   # (llama2.c's pieces)
    assert story(play({"typed": [["controls", "text", {"s": "The cat"}]]})) == "<s>·The·cat"


def test_a_setting_seen_before_comes_from_the_engines_kept_results(monkeypatch):
    """Facts set back to rows they had (a slider moved back) are the same version: the strata that
    read them take the result kept for it, nothing is evaluated again. A simulation's carried
    state (volatile) keeps none."""
    monkeypatch.setenv("PDL_RUSTLOOP", "0")   # (the engine's kept results: its loop here, not in Rust)
    from pdl.engine import Engine
    e = Engine("n(3).\nr(X) :- n(N), between(1, N, X).\nc(K) :- aggregate_all(count, r(_), K).", device="cpu")
    e.run()
    e.set_facts("n", [(5,)])
    e.run()
    e.set_facts("n", [(3,)])
    c0 = e.cached_strata
    e.run()
    assert e.tuples("c") == {(3,)} and e.cached_strata - c0 >= 2 and all(s.seconds == 0 for s in e.stats)
    s = Engine("p(0).\np1(N) :- p(M), N is M + 1.", device="cpu")
    for _ in range(3):
        s.run()
        s.carry({"p": "p1"})
    assert not any(s._run_cache.get("alt", {}).values())   # (a carried state never comes back)


def test_an_engine_has_room_for_negatives_from_the_start():
    from pdl.engine import Engine
    e = Engine("p(1).\nq(X) :- p(Y), X is Y - 5.", device="cpu", negatives=1024)
    e.run()
    c = e._run_cache
    e.set_facts("p", [(2,)])
    e.run()
    assert e.tuples("q") == {(-3,)} and e._run_cache is c   # (no new offset: the cache kept)


def test_a_view_answers_at_once_and_its_long_program_follows(tmp_path):
    """A program beside whose runs are long: the step answers with its last results ({later}),
    and the next request brings the new ones."""
    from pdl.web import server as S
    (tmp_path / "p.lp").write_text("n(3).\nr(X) :- n(N), between(1, N, X).\nc(K) :- aggregate_all(count, r(_), K).\n")
    (tmp_path / "v.view").write_text(":- program(p, 'p.lp', [], []).\nk(3).\n'p:n'(N) :- k(N).\n"
                                     "add k(N) :- slid(s, n, N).\ndel k(N) :- slid(s, n, _), k(N).\n"
                                     "span(s, 1, 1, plain, K) :- p:c(K).\n")
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("v.view")
    run = lambda ev, later: ws.run_session(info["id"], ev, ["span/5"], once=info["events"], settle=info["state"], later=later)
    first = run({}, True)
    assert first.get("later") and first["answers"]["span"] == []        # (the page at once; the program next)
    assert run({}, False)["answers"]["span"] == [["s", 1, 1, "plain", 3]]
    ws.sessions[info["id"]]["view"]["subs"]["p"]["slowest"] = S.DEFER_MS + 1   # (as if its runs were long)
    a = run({"slid": [["s", "n", 7]]}, True)
    assert a.get("later") and a["answers"]["span"] == [["s", 1, 1, "plain", 3]]   # (the click answered; old count)
    assert run({}, False)["answers"]["span"] == [["s", 1, 1, "plain", 7]]


def test_a_view_runs_only_what_it_reads(tmp_path):
    (tmp_path / "p.lp").write_text("a(1).\nb(X) :- a(X).\nslow(X) :- a(Y), between(1, 1000, X), Y > 0.\n")
    (tmp_path / "v.view").write_text(":- include('p.lp').\nspan(s, 1, 1, plain, X) :- b(X).\n")
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("v.view")
    a = ws.run_session(info["id"], {}, ["span/5"], once=info["events"], settle=info["state"])["answers"]
    e = ws.sessions[info["id"]]["engine"]
    assert a["span"] == [["s", 1, 1, "plain", 1]] and e.tuples("slow") == set()   # (nothing reads slow/1)


def test_a_view_library_draws_sketches_and_dresses_a_doll(tmp_path):
    """:- use_view(sketch). (pdl/views/sketch.view): drawings as facts, drawn where a view says,
    and a doll whose items sit at its anchors (an item's grip on the body's anchor)."""
    (tmp_path / "v.view").write_text(""":- use_view(sketch).
sketch_stroke(body, 0, out). sketch_pt(body, 0, 0, 0, 0). sketch_pt(body, 0, 1, 0, 10).
sketch_anchor(body, hand, 4, 6).
sketch_stroke(stick, 0, acc). sketch_pt(stick, 0, 0, 1, 1). sketch_pt(stick, 0, 1, 1, 5).
sketch_grip(stick, 1, 1). sketch_dot(stick, 0, 1, 3).
doll(main, me, body, 100, 200, 2, lit).
wear(me, hand, stick).
draw(main, ghost, body, 0, 0, 1, dim).
""")
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("v.view")
    a = ws.run_session(info["id"], {}, ["polyline/5", "style/3", "box/6"], once=info["events"], settle=info["state"])["answers"]
    pts = {}
    for r, sid, i, x, y in a["polyline"]:
        pts.setdefault(json.dumps(sid), []).append((i, x, y))
    got = {k: [p[1:] for p in sorted(v)] for k, v in pts.items()}
    num = lambda v: v["f"] if isinstance(v, dict) else v
    body = next(v for k, v in got.items() if '"me"' in k and "worn" not in k)
    stick = next(v for k, v in got.items() if "worn" in k)
    assert [(num(x), num(y)) for x, y in body] == [(100, 200), (100, 220)]        # (at its place, scaled 2)
    assert [(num(x), num(y)) for x, y in stick] == [(108, 212), (108, 220)]       # (its grip on the hand's anchor)
    tones = {(json.dumps(r[0]), r[1]): r[2] for r in a["style"]}
    ghost = [v for (k, key), v in tones.items() if '"ghost"' in k and key == "tone"]
    assert ghost == ["mid"]                                                       # (dim: the outline's dim tone)
    assert len(a["box"]) == 1                                                     # (the stick's stipple dot)


def test_an_inventory_grid_chooses_and_a_doll_wears_the_choice(tmp_path):
    """:- use_view(inventory). (pdl/views/inventory.view): a grid of stowed items, their icons
    scaled to their cells; a click chooses one (again: none), and the view's wear/3 rules
    put the chosen one on a doll."""
    (tmp_path / "v.view").write_text(""":- use_view(inventory).
sketch_stroke(body, 0, out). sketch_pt(body, 0, 0, 0, 0). sketch_pt(body, 0, 1, 0, 10).
sketch_anchor(body, hand, 4, 6).
sketch_stroke(gem, 0, acc). sketch_pt(gem, 0, 0, 0, 0). sketch_pt(gem, 0, 1, 2, 4). sketch_bounds(gem, 0, 0, 2, 4).
sketch_stroke(coin, 0, acc). sketch_pt(coin, 0, 0, 0, 0). sketch_pt(coin, 0, 1, 1, 1). sketch_bounds(coin, 0, 0, 1, 1).
inventory(main, bag, 100, 0, 2, 2, 10).
stow(bag, 1, gem, 1).  stow(bag, 2, coin, 5).
doll(main, me, body, 0, 0, 1, lit).
wear(me, hand, I) :- inv_selected(bag, _, I).
""")
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("v.view")
    run = lambda ev: ws.run_session(info["id"], ev, ["box/6", "text/5", "polyline/5", "pointer/1"],
                                    once=info["events"], settle=info["state"])["answers"]
    a = run({})
    assert len(a["box"]) == 4 and [r[4] for r in a["text"]] == [5] and a["pointer"] == [["main"]]   # (4 cells; a stack's count)
    worn = lambda a: {json.dumps(r[1]) for r in a["polyline"] if "worn" in json.dumps(r[1])}
    assert not worn(a)
    a = run({"down": [["main", 115, 3]]})                               # (the second cell: the coins)
    assert worn(a)                                                      # (on the doll's hand)
    a = run({"down": [["main", 115, 3]]})                               # (again: let go)
    assert not worn(a)


def test_an_inventory_item_with_a_picture_shows_it_in_place_of_its_icon(tmp_path):
    (tmp_path / "v.view").write_text(""":- use_view(inventory).
sketch_stroke(gem, 0, acc). sketch_pt(gem, 0, 0, 0, 0). sketch_pt(gem, 0, 1, 2, 4). sketch_bounds(gem, 0, 0, 2, 4).
sketch_stroke(coin, 0, acc). sketch_pt(coin, 0, 0, 0, 0). sketch_pt(coin, 0, 1, 1, 1). sketch_bounds(coin, 0, 0, 1, 1).
inventory(main, bag, 100, 0, 2, 1, 10).
stow(bag, 1, gem, 1).  stow(bag, 2, coin, 1).
inv_picture(gem, "gem.png").
""")
    ws = Workspace(tmp_path, "cpu")
    info = ws.open_view("v.view")
    run = lambda ev: ws.run_session(info["id"], ev, ["slide/7", "draw/7", "style/3"], once=info["events"], settle=info["state"])["answers"]
    a = run({})
    assert [(r[1], r[6]) for r in a["slide"]] == [({"t": "invp", "a": ["bag", 1]}, "gem.png")]
    assert [r[2] for r in a["draw"]] == ["coin"]                       # (the gem's picture, not its icon)
    a = run({"down": [["main", 115, 3]]})                               # (the coin chosen: the picture faint)
    assert [round(r[2]["f"], 2) for r in a["style"] if r[1] == "alpha"] == [0.38]


def test_the_editor_reads_and_saves_the_files_a_view_runs_beside(tmp_path):
    from pdl.web.server import api
    (tmp_path / "p.lp").write_text("n(1).\n")
    (tmp_path / "v.view").write_text(":- program(p, 'p.lp', [], []).\n")
    ws = Workspace(tmp_path, "cpu")
    assert api(ws, "GET", "/api/view", {"name": "p.lp"}, {})[1]["source"] == "n(1).\n"   # (a tab of its own)
    assert api(ws, "POST", "/api/view/save", {}, {"name": "p.lp", "source": "n(2).\n"})[0] == 200
    assert (tmp_path / "p.lp").read_text() == "n(2).\n"
    assert api(ws, "GET", "/api/view", {"name": "../x.lp"}, {})[0] == 400   # (in a source directory only)


def test_named_carries_and_a_cast_write_programs_alike_once():
    """:- carries(Name, [...]). is one carry list for programs alike; :- cast(npc, [a, b]). makes a
    clause with npc:p(W, Args) one clause per member (pdl/view.py)."""
    from pdl.view import compile_view
    text = """:- carries(mind, [a - a1, b - b1]).
:- program(brannoc, 'x.lp', mind, [heard]).
:- program(lydia, 'y.lp', mind, [heard]).
:- cast(npc, [brannoc, lydia]).
% npc:p(W) in a comment, "W" in a string: left alone
t_reply(W, R) :- ran(W, _), npc:reply(W, R), W \\== "W".
npc:met(W) :- talking(W).
only(X) :- npc:thing(lydia, X).
"""
    body, meta = compile_view(text)
    assert meta["programs"]["brannoc"]["carry"] == {"a": "a1", "b": "b1"} == meta["programs"]["lydia"]["carry"]
    assert meta["programs"]["lydia"]["once"] == ["heard"]
    for m in ("brannoc", "lydia"):
        assert f"t_reply({m}, R) :- ran({m}, _), '{m}:reply'(R), {m} \\== \"W\"." in body
        assert f"'{m}:met' :- talking({m})." in body
    assert "only(X) :- 'lydia:thing'(X)." in body and "'brannoc:thing'" not in body
    assert "npc:p(W) in a comment" in body


def test_the_vaults_cast_is_complete():
    """Every talking character of Ember Vaults is a program, a cast member and a talker row."""
    import re
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "examples" / "games" / "vaults" / "vaults.view").read_text()
    cast = re.search(r":-\s*cast\(\s*npc\s*,\s*\[(.*?)\]\s*\)", text).group(1)
    members = [m.strip() for m in cast.split(",")]
    for m in members:
        assert re.search(r":-\s*program\(\s*" + m + r"\s*,\s*'" + m + r"\.lp'\s*,\s*mind\b", text), m
        assert re.search(r"^talker\(" + m + r",", text, re.M), m


def test_vaults_debug_menu_starts_a_levelled_knight_on_any_level():
    """Typing "debug" on the title screen (no single key: nothing pressed by mistake) opens a menu of
    the levels; a level's key starts a new game there - a knight of level k + 1, the gifts owed
    chosen at once - whatever hero was chosen before."""
    ws = Workspace([ROOT / "examples" / "games", ROOT / "examples" / "tour"], "cpu")
    info = ws.open_view("games/vaults/vaults.view")
    want = ["panel/3", "button/5", "region_overlay/1", "game:offer/2", "game:depth1/1", "game:hero1/7", "game:cls/1", "subtitle/1"]
    play = lambda ev: ws.run_session(info["id"], dict(ev, seed=[[5]]), want, once=info["events"], settle=info["state"])["answers"]
    play({})
    a = play({"pressed": [["2"]]})                                        # (the wizard: 2 picks a hero while the menu is shut)
    for k in "debux":                                                     # (a slip: not the word)
        a = play({"pressed": [[k]]})
    assert "debug" not in [p[0] for p in a["panel"]]
    for k in "debug":
        a = play({"pressed": [[k]]})
    assert [b[4] for b in sorted(a["button"]) if b[0] == "debug"] == \
        ["1 The Cellars", "2 The Frost Caves", "3 The Root Forest", "4 The Drowned Halls", "5 The Ember Hall"]
    a = play({"pressed": [["2"]]})                                        # (level 2: the Frost Caves)
    assert a["game:depth1"] == [[2]] and a["game:cls"] == [["knight"]] and a["game:hero1"][0][4] == 3
    assert a["subtitle"] == [["The Frost Caves · level 2 of 5 · turn 1"]] and "debug" not in [p[0] for p in a["panel"]]
    for _ in range(2):                                                    # (two gifts owed: chosen one after the other)
        assert a["region_overlay"] == [["gift"]] and len(a["game:offer"]) == 3
        a = play({"pressed": [["1"]]})
    assert not a.get("region_overlay") and a["game:hero1"][0][4] == 3
    a = play({"pressed": [["N"]]})                                        # (a new game as usual: level 1 again, a level 1 hero)
    assert a["game:depth1"] == [[1]] and a["game:hero1"][0][4] == 1
