"""The heroes for vaults.view - its class choice and its inventory - drawn as PLATO drew: thin glowing
strokes of one colour (outlines bright, details softer, a few hot accents), small solid
shapes, and stippled dots for shading, like the plasma panel's own.

    python examples/games/vaults/vaults_art.py      # rewrites the art section of vaults.view

Each figure is on a 100 x 150 grid (y down, the feet at 146). Strokes are polylines:
art_stroke(Figure, S, Kind) with art_pt(Figure, S, I, X, Y) its points (art_closed: a
polygon); art_dot(Figure, I, X, Y) the stipple. Kinds: out (outline), det (detail), acc
(an accent, hot), fill (a closed shape, filled), glow (filled and hot)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parent))   # (barbarian_variants beside it)
from pdl.sketch import Sketch, arc, write_section   # noqa: E402

VIEW = Path(__file__).with_name("vaults.view")


class Fig(Sketch):
    both = Sketch.mirrored


def star(f, x, y, r, kind="acc"):
    f.star(x, y, r, kind)


# ---------------------------------------------------------------- the knight
def knight():
    f = Fig("knight")
    # the great helm: flat-topped, rounded at the crown, an eye slit and a nose bar; a plume
    f.s("out", [(38, 34), (38, 20)] + arc(50, 20, 12, 6, 180, 360, 10)[1:] + [(62, 34)])
    f.s("out", [(37, 34), (63, 34)])
    f.s("det", [(40, 24), (60, 24)])
    f.s("det", [(40, 26.5), (60, 26.5)])
    f.s("det", [(50, 15), (50, 33)])
    for y in (29, 31):
        for x in (54, 56.5, 59):
            f.dot(x, y)
    f.s("acc", [(50, 14), (52, 9), (57, 5), (64, 4), (70, 7), (73, 12), (71, 17)])
    f.s("acc", [(53, 12), (58, 8), (64, 8), (68, 11)])
    # gorget and pauldrons (layered plates)
    f.s("det", [(41, 34), (40, 39), (60, 39), (59, 34)])
    f.both("out", arc(36, 47, 11, 8, 180, 330, 10))
    f.both("det", arc(36, 49, 10, 6, 190, 320, 8))
    f.both("det", [(25.5, 49), (25, 54), (32, 56)])
    # the breastplate under a surcoat with the cross
    f.s("out", [(34, 44), (36, 62), (38, 78), (62, 78), (64, 62), (66, 44)])
    f.s("fill", [(47.5, 47), (52.5, 47), (52.5, 53), (58, 53), (58, 58), (52.5, 58), (52.5, 73),
                 (47.5, 73), (47.5, 58), (42, 58), (42, 53), (47.5, 53)], True)
    f.s("det", [(40, 46), (44, 76)])
    f.s("det", [(60, 46), (56, 76)])
    # the belt and the surcoat's skirt, split in front
    f.s("out", [(37, 78), (63, 78)])
    f.s("out", [(37, 82), (63, 82)])
    f.s("fill", [(47, 77), (53, 77), (53, 83), (47, 83)], True)
    f.s("out", [(37, 82), (33, 101), (67, 101), (63, 82)])
    f.s("det", [(50, 83), (50, 101)])
    f.stipple([(38, 84), (35, 99), (48, 99), (48, 84)], 3.2, True)
    f.stipple([(52, 84), (52, 99), (65, 99), (62, 84)], 3.2, True)
    # the sword arm, down and out to the hilt: upper arm, couter, vambrace, gauntlet
    f.s("out", [(25.5, 52), (22, 61), (18, 70)])
    f.s("out", [(33, 55), (29, 63), (25, 71)])
    f.s("det", arc(23.5, 63, 3.6, 2.4, 0, 360, 12))
    f.s("det", [(20, 66), (26.5, 68)])
    f.s("out", [(15, 70), (26, 70), (26, 78), (15, 78)], True)
    f.s("det", [(15, 73), (26, 73)])
    sw = Fig("longsword")
    sw.grip = (20.5, 74)
    # the sword, upright beside him: blade (a fuller down it), crossguard, grip, pommel
    sw.s("out", [(18, 69), (18, 22), (20.5, 15), (23, 22), (23, 69)])
    sw.s("det", [(20.5, 22), (20.5, 66)])
    sw.s("out", [(10, 68.5), (31, 68.5), (31, 70.5), (10, 70.5)], True)
    sw.s("det", [(20.5, 78), (20.5, 82)])
    sw.s("glow", arc(20.5, 84.5, 2.3, 2.3, 0, 360, 10), True)
    sh = Fig("shield")
    sh.grip = (70, 72)
    # the shield (a kite) on the other arm: a rim, two chevrons, the arm's pauldron behind
    shield = [(57, 50), (83, 50), (86, 60), (82, 80), (70, 98), (58, 80), (54, 60)]
    sh.s("out", shield, True)
    sh.s("det", [(59, 53), (81, 53), (83.5, 60.5), (80, 78.5), (70, 94), (60, 78.5), (56.5, 60.5)], True)
    sh.s("acc", [(60, 70), (70, 61), (80, 70)])
    sh.s("acc", [(60, 77), (70, 68), (80, 77)])
    sh.stipple([(60, 79), (70, 70), (80, 79), (70, 92)], 2.6)
    # the legs: cuisses, knee cops, greaves, sabatons
    for x0, x1 in ((39, 48), (52, 61)):
        f.s("out", [(x0, 101), (x0, 140)])
        f.s("out", [(x1, 101), (x1, 140)])
        cx = (x0 + x1) / 2
        f.s("det", arc(cx, 118, 5, 3.5, 0, 360, 12))
        f.s("det", [(x0, 128), (x1, 128)])
    f.s("out", [(39, 140), (33, 145), (48, 146), (48, 140)])
    f.s("out", [(61, 140), (67, 145), (52, 146), (52, 140)])
    for x in range(22, 80, 4):   # (the floor: a dotted line)
        f.dot(x, 149)
    # where it holds things (the inventory's doll: pdl/views/sketch.view)
    f.anchor("hand", 20.5, 74)
    f.anchor("arm", 70, 72)
    f.anchor(("belt", 1), 39.5, 83)
    f.anchor(("belt", 2), 43.5, 83)
    f.anchor(("belt", 3), 56.5, 83)
    f.anchor(("belt", 4), 60.5, 83)
    f.anchor("pouch", 65.5, 79)
    f.anchor(("glint", 1), 20.5, 30)
    f.anchor(("glint", 2), 20.5, 42)
    f.anchor(("glint", 3), 20.5, 54)
    return [f, sw, sh]


# ---------------------------------------------------------------- the wizard
def wizard():
    f = Fig("wizard")
    # the hat: a wide brim, a tall cone whose tip bends over, a band, stars
    f.s("out", arc(50, 34, 24, 4.5, 0, 360, 24), True)
    f.s("out", [(38, 33), (42, 24), (46, 15), (52, 7), (60, 3), (66, 5), (62, 8)])
    f.s("out", [(62, 33), (59, 24), (56, 15), (57, 10), (62, 8)])
    f.s("det", [(39.5, 30), (60.5, 30)])
    f.s("det", [(40.5, 27.5), (59.5, 27.5)])
    star(f, 47, 20, 1.6)
    star(f, 54, 13, 1.2)
    f.dot(51, 24)
    f.dot(56, 21)
    # the face under the brim: brows, eyes, nose; a long beard and moustache
    f.s("det", [(43, 39), (47, 38.5)])
    f.s("det", [(53, 38.5), (57, 39)])
    f.s("acc", [(44.5, 41), (46, 41)])
    f.s("acc", [(54, 41), (55.5, 41)])
    f.s("det", [(50, 40), (49, 45), (51, 45.5)])
    f.s("out", [(40, 38), (39, 48), (41, 60), (45, 72), (50, 84), (55, 72), (59, 60), (61, 48), (60, 38)])
    f.s("det", [(44, 47), (47, 46), (50, 47.5), (53, 46), (56, 47)])
    f.s("det", [(44, 47), (42, 51)])
    f.s("det", [(56, 47), (58, 51)])
    for x0 in (45, 50, 55):
        f.s("det", [(x0, 53), (x0 - 1, 62), (x0 + 0.5, 70)])
    # the robe: from the shoulders, flaring to the ground; folds; a rope belt
    f.s("out", [(40, 44), (33, 46), (29, 62), (25, 92), (21, 120), (18, 145)])
    f.s("out", [(60, 44), (67, 46), (71, 62), (75, 92), (79, 120), (82, 145)])
    f.s("out", [(18, 145), (26, 143), (34, 146), (42, 143), (50, 146), (58, 143), (66, 146), (74, 143), (82, 145)])
    f.s("det", [(36, 88), (33, 112), (31, 142)])
    f.s("det", [(50, 88), (50, 144)])
    f.s("det", [(64, 88), (67, 112), (69, 142)])
    f.s("out", [(31, 86), (40, 88), (50, 89), (60, 88), (69, 86)])
    f.s("det", [(56, 89), (57, 99), (55, 104)])
    f.s("det", [(58, 89), (61, 98)])
    for x, y in ((30, 100), (40, 112), (60, 105), (70, 124), (27, 128), (45, 132), (64, 136), (38, 97), (73, 102)):
        star(f, x, y, 1.1, "det")
    # the staff arm: a bell sleeve, the hand round the staff
    f.s("out", [(33, 47), (27, 58), (20, 70), (14, 80), (24, 86), (29, 76), (34, 64)])
    f.stipple([(30, 52), (22, 68), (16, 79), (23, 84), (28, 74)], 2.6, True)
    f.s("out", arc(17, 72, 3.2, 3.2, 0, 360, 10), True)
    st = Fig("staff")
    st.grip = (17.5, 72)
    # the staff: knotted, a claw round the orb, the orb hot; sparks
    st.s("out", [(16, 20), (15.5, 60), (16.5, 100), (15.5, 146)])
    st.s("out", [(19, 20), (18.5, 60), (19.5, 100), (18.5, 146)])
    st.s("det", [(15.5, 104), (19.5, 106)])
    st.s("det", [(16, 40), (19, 42)])
    st.s("out", [(16, 20), (11, 14), (12, 7)])
    st.s("out", [(19, 20), (24, 14), (23, 7)])
    st.s("glow", arc(17.5, 11, 4.2, 4.2, 0, 360, 14), True)
    for x, y, r in ((9, 4, 1.6), (27, 6, 1.3), (6, 16, 1), (29, 17, 1.1)):
        star(st, x, y, r)
    # the other hand, raised, a flame above it
    f.s("out", [(67, 47), (73, 56), (79, 62), (86, 58), (80, 50), (72, 44)])
    f.stipple([(70, 48), (76, 57), (83, 57), (78, 51)], 2.6, True)
    f.s("out", arc(84, 56, 3, 3, 180, 360, 8))
    f.s("acc", [(84, 51), (81, 46), (83, 41), (85, 44), (86, 38), (88, 44), (87, 49)])
    f.s("acc", [(84, 49), (83.5, 45.5), (85, 44)])
    for x in range(14, 88, 4):
        f.dot(x, 149)
    # where it holds things (the inventory's doll: pdl/views/sketch.view)
    f.anchor("hand", 17.5, 72)
    f.anchor(("belt", 1), 36, 89)
    f.anchor(("belt", 2), 40, 90)
    f.anchor(("belt", 3), 60, 90)
    f.anchor(("belt", 4), 64, 89)
    f.anchor("pouch", 68.5, 86.5)
    f.anchor(("glint", 1), 17.5, 36)
    f.anchor(("glint", 2), 17.5, 52)
    f.anchor(("glint", 3), 17.5, 96)
    f.anchor(("spell", 1), 80, 34)
    f.anchor(("spell", 2), 93, 38)
    f.anchor(("spell", 3), 75, 40)
    f.anchor(("spell", 4), 94, 48)
    f.anchor(("spell", 5), 89, 29)
    f.anchor(("spell", 6), 71, 33)
    return [f, st]


# ---------------------------------------------------------------- the barbarian
def barbarian():
    """The warrior queen, strong (barbarian_variants.py's queen at muscle 3 of 5, the one
    chosen): a circlet, braids, a cape, a long leather skirt, the greataxe on her shoulder."""
    from barbarian_variants import queen
    f, ax = queen(2, split=("barbarian", "greataxe"))
    ax.grip = (64, 44)
    # where she holds things (the inventory's doll: pdl/views/sketch.view)
    f.anchor("hand", 64, 44)
    for i, x in enumerate((42, 46, 54, 58)):
        f.anchor(("belt", i + 1), x, 86.5)
    f.anchor("pouch", 61.5, 83)
    for i, (x, y) in enumerate(((90, 27), (71.5, 15), (70, 37))):
        f.anchor(("glint", i + 1), x, y)
    return [f, ax]


# ---------------------------------------------------------------- what the hero carries
def items():
    """The things a doll wears at its anchors: a potion (its grip: the neck), a gold pouch, a
    blade's glint (each +1), a spell slot's star."""
    pot = Fig("potion")
    pot.s("out", [(1.8, 0), (3.2, 0), (3.2, 2.2)] + arc(2.5, 5.6, 2.6, 3, -70, 250, 12)[1:] + [(1.8, 2.2)], True)
    pot.s("glow", [(1.6, -1), (3.4, -1), (3.4, 0.3), (1.6, 0.3)], True)
    pot.s("det", [(0.6, 5.8), (4.4, 5.8)])
    pot.grip = (2.5, 0)
    bag = Fig("pouch")
    bag.s("out", [(2, 0), (5, 0), (4, 2)] + arc(3.5, 6, 3.4, 3.6, -50, 230, 12)[1:] + [(3, 2)], True)
    bag.s("det", [(1.6, 2.6), (5.4, 2.6)])
    bag.s("acc", [(3.5, 4.8), (3.5, 7.8)])
    bag.grip = (3.5, 0)
    glint = Fig("glint")
    glint.star(0, 0, 2.4)
    glint.s("acc", [(-1.2, -1.2), (1.2, 1.2)])
    glint.s("acc", [(-1.2, 1.2), (1.2, -1.2)])
    glint.grip = (0, 0)
    spell = Fig("spell_star")
    spell.star(0, 0, 1.8)
    spell.s("glow", arc(0, 0, 0.8, 0.8, 0, 360, 8), True)
    spell.grip = (0, 0)
    return [pot, bag, glint, spell]


# ---------------------------------------------------------------- Brannoc, the shopkeeper
def brannoc():
    """A bust: a bald crown and grey sides, an eye patch, a short beard, a leather apron over a
    shirt; his face (brows and mouth) worn at the anchor "face", one for each mood."""
    f = Fig("brannoc")
    f.s("out", arc(50, 40, 19, 23, 0, 360, 28), True)                       # (the head)
    f.s("det", arc(50, 30, 15, 9, 200, 340, 8))                              # (the crown's shine)
    for s_ in (1, -1):
        f.s("out", [(50 + 18 * s_, 32), (50 + 21 * s_, 38), (50 + 20 * s_, 48)])   # (grey hair at the sides)
        f.s("det", [(50 + 17 * s_, 34), (50 + 19 * s_, 44)])
        f.s("out", arc(50 + 20 * s_, 42, 3, 5, 0, 360, 8), True)           # (ears)
    f.s("fill", arc(42, 37, 5, 4, 0, 360, 12), True)                         # (the patch)
    f.s("out", [(31, 30), (42, 35), (56, 30), (69, 24)])                     # (its strap)
    f.s("acc", arc(58, 37, 2, 1.4, 0, 360, 8), True)                         # (the eye)
    f.s("det", [(50, 38), (48, 47), (52, 48)])                               # (the nose)
    f.s("out", [(33, 50), (36, 60), (43, 68), (50, 70), (57, 68), (64, 60), (67, 50)])   # (the beard)
    f.stipple([(35, 52), (38, 60), (44, 66), (50, 68), (56, 66), (62, 60), (65, 52), (60, 56), (50, 58), (40, 56)], 2.4, True)
    f.s("out", [(43, 67), (42, 76)])
    f.s("out", [(57, 67), (58, 76)])                                          # (the neck)
    f.s("out", [(42, 76), (22, 82), (10, 96), (6, 118)])
    f.s("out", [(58, 76), (78, 82), (90, 96), (94, 118)])                     # (the shoulders)
    f.s("out", [(30, 84), (32, 118)])
    f.s("out", [(70, 84), (68, 118)])
    f.s("out", [(30, 84), (40, 80)])
    f.s("out", [(70, 84), (60, 80)])                                          # (the apron's straps)
    f.stipple([(32, 90), (33, 116), (67, 116), (68, 90)], 3.0, True)
    f.s("det", [(40, 98), (60, 98), (60, 108), (40, 108)], True)             # (its pocket)
    f.s("acc", [(44, 96), (44, 92)])
    f.s("acc", [(47, 96), (48, 91)])                                          # (a vial in it)
    f.anchor("face", 50, 46)
    faces = []
    for mood, brows, mouth in (("glad", ((-2, -9), (1, -10)), [(-6, 9), (-3, 12), (3, 12), (6, 9)]),
                               ("calm", ((-2, -9), (1, -9)), [(-5, 11), (5, 11)]),
                               ("cross", ((-1, -8), (2, -11)), [(-6, 13), (-3, 10.5), (3, 10.5), (6, 13)])):
        m = Fig("face_" + mood)
        m.s("det", [(4, -12 + (1 if mood == "cross" else 0)), (13, -12 - (2 if mood == "cross" else 0))])   # (the brow over the eye)
        m.s("det", [(brows[0][0] - 8, brows[0][1]), (brows[1][0] - 6, brows[1][1])])                       # (and over the patch)
        m.s("out", mouth)
        m.grip = (0, 0)
        faces.append(m)
    return [f] + faces


def main():
    sketches = knight() + wizard() + barbarian() + items() + brannoc()
    art = write_section(VIEW, sketches, "examples/games/vaults/vaults_art.py writes it: the heroes and what they carry")
    print(f"{VIEW.name}: {len(sketches)} sketches, {art.count('sketch_stroke')} strokes, {art.count('sketch_dot')} dots")


if __name__ == "__main__":
    main()
