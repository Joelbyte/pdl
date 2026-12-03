"""Figures (pdl/figure.py, pdl/views/figure.view): parts laid down in order - fill, join, cut,
behind - and Ember Vaults' heroes as such facts (examples/games/vaults/figures.view); the PLATO kit
(pdl/views/plato.view: the theme, the look, the tiles of pdl/views/walls.view, a board) and its test page
(tests/pages/figures_gallery.view)."""
from pathlib import Path

from pdl.figure import figures, load, render, screen

ROOT = Path(__file__).resolve().parents[1]


def fig(*parts, grid=16):
    """A figure from (id, op, shape) parts, in order."""
    db = {"fig_grid": {("f", grid)}, "fig_part": set(), "fig_oval": set(), "fig_limb": set(), "fig_pt": set(),
          "fig_line": set(), "fig_fine": set()}
    for k, (i, op, shape) in enumerate(parts):
        db["fig_part"].add(("f", i, k, op))
        if shape[0] == "oval":
            db["fig_oval"].add(("f", i) + shape[1:])
        elif shape[0] == "line":
            db["fig_line"].add(("f", i, shape[2]))
            db["fig_pt"].update(("f", i, j, x, y) for j, (x, y) in enumerate(shape[1]))
    return figures(db)["f"]


def test_a_fill_clears_a_gap_round_itself_and_a_join_does_not():
    big, small = ("oval", 8, 8, 6, 6), ("oval", 8, 8, 2, 2)
    filled = screen(fig(("a", "join", big), ("b", "fill", small)), 16)
    joined = screen(fig(("a", "join", big), ("b", "join", small)), 16)
    assert filled[8, 8] and joined[8, 8]
    assert not filled[8, 10] and joined[8, 10]     # (the ring round b, a dot wide: cleared)
    assert filled[8, 11]                           # (beyond the gap: a is still there)


def test_a_cut_takes_out_and_behind_keeps_a_gap():
    body = ("oval", 8, 8, 4, 4)
    cut = screen(fig(("a", "join", body), ("c", "cut", ("line", [(4, 8), (12, 8)], 1))), 16)
    assert not cut[8, 8] and cut[6, 8]
    behind = screen(fig(("a", "join", ("oval", 5, 8, 3, 3)), ("h", "behind", ("oval", 11, 8, 4, 4))), 16)
    assert behind[8, 5] and behind[8, 13]
    assert behind[8, 7] and not behind[8, 8] and behind[8, 9]   # (h only where empty, and a dot away from a)


def test_a_bend_is_a_curved_tapering_limb():
    db = {"fig_grid": {("f", 16)}, "fig_part": {("f", "t", 1, "join")}, "fig_bend": {("f", "t", 2, 8, 8, 0, 14, 8, 1.5, 1)}}
    lit = screen(figures(db)["f"], 16)
    assert lit[8, 2] and lit[8, 13]            # (its ends)
    assert lit[4, 8] and not lit[8, 8]         # (it bows towards its control point, not straight across)


def test_fine_parts_only_on_a_fine_screen():
    f = fig(("a", "join", ("oval", 8, 8, 6, 6)), ("d", "cut", ("oval", 8, 8, 1, 1)))
    f.parts[1].fine = True
    assert screen(f, 16)[8, 8] and not screen(f, 32)[16, 16]


def test_the_barbarian_is_facts():
    figs = load(ROOT / "examples/games/vaults/figures.view")
    b = figs["barbarian"]
    assert len(b.parts) == 67 and {p.op for p in b.parts} == {"fill", "join", "cut", "behind"}
    rows = render(b, 64)
    lit = sum(r.count("#") for r in rows)
    assert 900 < lit < 1500                        # (a figure, not a blank or a block)
    assert rows[0] == "." * 64 and rows[-1] == "." * 64


def test_the_knight_and_the_wizard_are_facts_and_the_mail_a_rule():
    figs = load(ROOT / "examples/games/vaults/figures.view")
    k, w = figs["knight"], figs["wizard"]
    rings = [p for p in k.parts if isinstance(p.id, int)]
    assert len(rings) == 21 and {p.op for p in rings} == {"cut"} and len(k.parts) == 79
    assert len(w.parts) == 60 and any(p.op == "behind" for p in w.parts)
    for f in (k, w):
        assert 800 < sum(r.count("#") for r in render(f, 64)) < 1800


def test_a_hero_holding_a_torch_is_the_hero_less_some_parts_and_a_torch_by_rules():
    figs = load(ROOT / "examples/games/vaults/figures.view")
    shield = {"shield", "shield_rim", "bend", "roundel_1", "roundel_2"} | {f"rivet_{i}" for i in range(1, 8)}
    hand = {"hand_r", "thumb"} | {f"finger_{i}" for i in range(1, 5)} | {f"spark_{i}" for i in range(1, 8)} | {f"bolt_{i}" for i in range(1, 4)}
    for hero, dropped in (("knight", shield), ("wizard", hand), ("barbarian", {"fist_r", "arm_r_fore", "bracer_r"})):
        ids = {p.id for p in figs[hero + "_torch"].parts}
        assert not dropped & ids and {"torch_haft", "torch_flame", "torch_heart"} <= ids
        assert {p.id for p in figs[hero].parts} - dropped <= ids
    assert "shield_back" in {p.id for p in figs["knight_torch"].parts}


def test_the_rat_is_a_figure():
    figs = load(ROOT / "examples/games/vaults/figures.view")
    r = figs["rat"]
    assert {p.shape[0] for p in r.parts} >= {"bend", "limb", "oval", "poly", "line"} and any(p.op == "behind" for p in r.parts)
    assert 500 < sum(row.count("#") for row in render(r, 64)) < 1600


def test_the_heroes_have_raise_and_strike_poses_for_a_blow():
    figs = load(ROOT / "examples/games/vaults/figures.view")
    for hero in ("knight", "wizard", "barbarian"):
        for base in (hero, hero + "_torch"):
            rest = render(figs[base], 64)
            for pose in ("raise", "strike"):
                f = figs[f"{base}_{pose}"]
                assert any(str(p.id).startswith("p_") for p in f.parts) and render(f, 64) != rest
        assert "p_swoosh" in {p.id for p in figs[hero + "_strike"].parts}
    for move in ("knight_brace", "knight_bash", "knight_block", "wizard_aim", "wizard_cast", "barbarian_crouch", "barbarian_air",
                 "barbarian_whirl_1", "barbarian_whirl_2", "barbarian_whirl_3", "wizard_torch_cast", "barbarian_torch_air"):
        assert render(figs[move], 64) != render(figs[move.split("_")[0]], 64), move
    assert "knight_torch_bash" not in figs   # (the shield on his back: no bash, no block)
    view = (ROOT / "examples/games/vaults/figures.view").read_text()
    for s in ("fig_seq(swing, 1, raise, ", "fig_seq(bash, 2, bash, ", "fig_seq(block, 1, block, ", "fig_seq(bolt, 2, cast, ",
              "fig_seq(leap, 2, air, ", "fig_seq(whirl, 6, whirl_3, "):
        assert s in view


def test_every_monster_and_character_is_a_figure_with_its_poses():
    figs = load(ROOT / "examples/games/vaults/figures.view")
    for k in ("rat", "kobold", "spider", "beetle", "skeleton", "ghoul", "ogre", "wraith", "warden", "keeper", "samurai"):
        rest = render(figs[k], 64)
        assert 300 < sum(r.count("#") for r in rest), k
        for pose in ("coil", "strike", "step"):
            assert render(figs[f"{k}_{pose}"], 64) != rest, (k, pose)


def test_the_things_of_the_game_are_figures():
    figs = load(ROOT / "examples/games/vaults/figures.view")
    things = ["potion", "gold", "sword", "flame", "stairs", "portal", "vortex", "cinder", "shuriken", "t_torch", "t_fish",
              "staff", "greataxe", "chain_mail", "robes", "shield", "pouch", "torch",
              "hide", "armour_up", "strong_potion", "blade_fine",
              "em_might", "em_tough", "em_pull", "em_bulwark", "em_slam", "em_whirl", "em_thirst", "em_well", "em_level",
              "t_ice", "t_snow", "t_rubble", "t_tree", "t_undergrowth", "t_water", "t_bridge", "t_lava",
              "wall_h", "wall_v", "door_h", "door_v"]
    things += [f"sp_{s}" for s in ("fireball", "lightning", "mend", "heal", "frost", "arcane_shield", "poison_cloud", "teleport",
                                   "summon", "darkness", "light")]
    things += [f"fd_{f}" for f in ("dried_meat", "stale_bread", "coarse_cheese", "salted_fish", "waterskin", "sausage", "roast_game",
                                   "hardtack", "wineskin", "iron_rations")]
    for k in things:
        assert 60 < sum(r.count("#") for r in render(figs[k], 64)), k
    for k in ("flame", "t_torch", "vortex", "t_fish", "t_water", "t_lava"):   # (the living: their loop frames)
        assert render(figs[k + "_f1"], 64) != render(figs[k], 64) != render(figs[k + "_f2"], 64), k
    h, v = render(figs["wall_h"], 64), render(figs["wall_v"], 64)   # (a wall: one segment, across or upright)
    assert h[32][4:60] == "#" * 56 and h[0] == h[63] == "." * 64 and [r[32] for r in v][4:60] == ["#"] * 56
    assert 10 < sum(r.count("#") for r in render(figs["floor"], 64)) < 80   # (the floor: a small square)


def test_the_summons_and_the_quest_things_are_figures():
    """The wizard's five summons (monsters/*.view) with their poses - the imp's dart back, the hound's guard -
    and Brannoc's quests' things (things/quest.view), the spear in flight eight ways."""
    figs = load(ROOT / "examples/games/vaults/figures.view")
    poses = {"ember_imp": ("coil", "strike", "step", "back"), "stone_hound": ("coil", "strike", "step", "guard"),
             "bone_archer": ("coil", "strike", "step"), "frost_wisp": ("coil", "strike", "step"), "moss_troll": ("coil", "strike", "step")}
    for k, ps in poses.items():
        rest = render(figs[k], 64)
        assert 300 < sum(r.count("#") for r in rest), k
        for pose in ps:
            assert render(figs[f"{k}_{pose}"], 64) != rest, (k, pose)
    for k in ("copper_coil", "cask_tap", "tally_book", "shop_bell", "pewter_measure", "corwin_plate", "corwin_spear", "corwin_remains"):
        assert 300 < sum(r.count("#") for r in render(figs[k], 64)), k
    ways = [render(figs[f"spear_fly_{w}"], 64) for w in ("e", "se", "s", "sw", "w", "nw", "n", "ne")]
    assert all(60 < sum(r.count("#") for r in f) for f in ways) and len({tuple(f) for f in ways}) == 8
    view = (ROOT / "examples/games/vaults/figures.view").read_text()
    for s in ("fig_seq(dart, 3, back, ", "fig_seq(guard, 1, guard, ", "fig_seq(heavy, 2, strike, "):
        assert s in view


def test_fig_like_draws_one_as_another():
    figs = load(ROOT / "tests/pages/figures_gallery.view")
    assert render(figs["barbarian_dots"], 64) == render(figs["barbarian"], 64)


def test_the_page_reads_the_figures():
    js = (ROOT / "pdl/web/static/view.js").read_text()
    for rel in ("fig_grid/2", "fig_part/4", "fig_limb/9", "fig_oval/6", "fig_pt/5", "fig_round/3", "fig_line/3",
                "fig_fine/2", "fig_gap/2", "fig_dots/2"):
        assert f'"{rel}"' in js


def test_the_loops_are_the_librarys_and_vaults_has_them():
    from pdl.reference import evaluate
    from pdl.view import use_views
    lib = (ROOT / "pdl/views/figure.view").read_text()
    for s in ("fig_seq(flicker, 1, rest, 140)", "fig_seq(spin, 3, f2, 170)", "fig_seq(spin_fast, 2, f1, 80)", "fig_seq(life, 3, f2, 400)"):
        assert s in lib
    vaults = ROOT / "examples/games/vaults/figures.view"
    assert "fig_seq(flicker" not in vaults.read_text() and not (ROOT / "examples/games/vaults/things/walls.view").exists()
    seqs = evaluate(use_views(vaults.read_text(), str(vaults.parent)))["fig_seq"]
    assert {(q, i) for q, i, _, _ in seqs} >= {(q, i) for q in ("flicker", "spin", "spin_fast", "life") for i in (1, 2, 3)}


def test_use_view_plato_gives_the_theme_the_look_and_a_board():
    from pdl.reference import evaluate
    from pdl.view import compile_view, use_views
    text = """:- use_view(plato).
board(main, b, 10, 20, 2).
board_floor(b, 0, 0). board_floor(b, 1, 0). board_door(b, 2, 0). board_floor(b, 3, 0).
board_piece(b, p, 1, 0, door_h). board_piece(b, z, 3, 0, knight).
glyph(q, floor). fig_look(q, lcd).
"""
    db = evaluate(compile_view(use_views(text, None))[0])
    assert db["theme"] == {("plato",)} and {"wall_h", "wall_v", "door_h", "door_v", "floor"} <= {r[0] for r in db["fig_grid"]}
    look = {str(i): l for i, k, l in db["style"] if k == "fig_look"}
    assert look["p"] == "molten" and look["q"] == "lcd" and "z" not in look   # (the kit's look; a point's own; knight: no figure here)
    glyph = {str(i): g for i, g in db["glyph"]}
    assert glyph["bdoor(b, 2, 0)"] == "door_v" and glyph["bfloor(b, 0, 0)"] == "floor" and "bfloor(b, 2, 0)" not in glyph
    walls = {k for k in glyph if k.startswith("bwall")}
    assert walls == {f"bwall(b, {x}, 0, {s})" for x in range(4) for s in "ns"} | {"bwall(b, 0, 0, w)", "bwall(b, 3, 0, e)"}
    node = {str(i): (float(x), float(y)) for r, i, x, y in db["node"]}
    assert node["p"] == (13.0, 21.0) and node["bwall(b, 0, 0, w)"] == (10.0, 21.0)         # (a square 2 wide, from 10, 20)
    assert look["bwall(b, 0, 0, w)"] == "glow" and look["bfloor(b, 0, 0)"] == "bloom"          # (the ground: quiet)
    one = evaluate(compile_view(use_views(":- use_view(plato).\nplato_theme(plato1).\n", None))[0])
    assert one["theme"] == {("plato1",)}                                                     # (one bit a dot)


def test_the_demo_shows_the_looks_the_loops_and_the_tiles():
    from pdl.web.server import Workspace
    ws = Workspace([ROOT / "tests" / "pages"], "cpu")
    info = ws.open_view("figures_gallery.view")
    a = ws.run_session(info["id"], {"now": [[50]], "seed": [[1]]}, ["theme/1", "glyph/2", "style/3", "text/5", "fig_seq/4"],
                       once=info["events"], settle=info["state"])["answers"]
    kind = lambda i: i["t"] if isinstance(i, dict) else str(i)
    assert a["theme"] == [["plato"]]
    looks = {str(v) for i, k, v in a["style"] if k == "fig_look" and kind(i) == "big"}
    assert looks == {"bloom", "glow", "night", "lcd", "amber", "molten"}
    assert {str(v) for i, k, v in a["style"] if k == "fig_loop"} == {"flicker", "spin", "spin_fast", "life"}
    assert {"wall_h", "wall_v", "door_v", "floor"} <= {g for _, g in a["glyph"]}
    assert not [r for r in a["style"] if str(r[2]).startswith("#")]                         # (one orange: the theme's)
    assert any("use_view(plato)" in r[4] for r in a["text"])


def test_the_kit_brings_no_negative_integer():
    """A program with weighted sum(...) tables takes no negative integer anywhere (pdl/engine.py
    _rebias), so the kit must bring none: a page of such a program (tour/16_tables) can use it."""
    from pdl.reference import evaluate
    from pdl.view import compile_view, use_views
    text = use_views(":- use_view(plato).\nboard(r, b, 0, 0, 1).\n"
                     "board_floor(b, X, 0) :- between(0, 2, X).\nboard_door(b, 1, 0).\n", None)
    m = evaluate(compile_view(text)[0])
    ints = [v for rows in m.values() for row in rows for v in row if isinstance(v, int) and not isinstance(v, bool)]
    assert ints and min(ints) >= 0
    shown = [str(g) for _, g in m["glyph"]]
    assert shown.count("door_v") == 1                                    # (the door: open squares east and west)
    assert shown.count("wall_h") == 6 and shown.count("wall_v") == 2     # (a row of three: walls round it)
